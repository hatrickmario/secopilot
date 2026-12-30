"""G2: la etapa `clasificacion` en la cola real y sus columnas en MariaDB (EBI-78).

El modelo es siempre un `ClienteSimulado`.
"""

from typing import Any
from uuid import UUID

import pytest
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.documentos import RolDocumento, VersionDocumento, Vigencia
from secopilot.dominio.licitaciones import LicitacionPublicada
from secopilot.dominio.requisitos import CategoriaRequisito
from secopilot.dominio.trabajos import Ambito, EstadoDocumento, EstadoTrabajo, Etapa
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado
from secopilot.persistencia.requisitos import RequisitoRepositorio
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import DocumentoConEstado, corregir_documento, listar_documentos
from secopilot.servicios.publicacion import publicar_licitacion
from secopilot.trabajos import cola
from secopilot.trabajos.worker import drenar, procesar_siguiente
from tests.fabricas.pdf import pliego_sint
from tests.integracion.test_lectura_mariadb import _adjuntar, _licitacion
from tests.integracion.test_lectura_mariadb import _contenedor as _contenedor_lectura
from tests.rutas import RAIZ
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

LINEA = "SINT El proponente debe aportar el certificado de existencia."
PLIEGO: dict[str, Any] = {"rol": "pliego", "version": "proyecto", "categorias": ["juridica"], "motivo": "SINT"}
SIN_ROL: dict[str, Any] = {"rol": None, "version": None, "categorias": [], "motivo": "SINT"}
SIN_REQUISITOS: dict[str, Any] = {"requisitos": []}


def _montaje(fabrica: sessionmaker[Session], *respuestas: dict[str, Any]) -> tuple[Contenedor, UUID, UUID]:
    contenedor = _contenedor_lectura(fabrica, Reloj(), {"lectura", "clasificacion", "extraccion"})
    contenedor.requisitos = RequisitoRepositorio(fabrica)
    contenedor.cliente_modelo = ClienteValidado(
        ClienteSimulado(list(respuestas)), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, LINEA)))
    return contenedor, licitacion_id, documento_id


def _documento(contenedor: Contenedor, licitacion_id: UUID) -> DocumentoConEstado:
    (x,) = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    return x


def _extracciones(contenedor: Contenedor, licitacion_id: UUID) -> list[EstadoTrabajo]:
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    return [t.estado for t in trabajos if t.etapa is Etapa.extraccion]


def test_la_clasificacion_y_la_correccion_se_guardan(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, PLIEGO, SIN_REQUISITOS)

    assert drenar(contenedor) == 3

    corregido = corregir_documento(
        contenedor,
        licitacion_id,
        documento_id,
        {"categorias": [], "vigencia": Vigencia.sustituido},
        owner_id=OWNER_ADMINISTRACION,
    )
    clasificacion = corregido.documento.clasificacion  # type: ignore[union-attr]
    assert clasificacion.rol == (RolDocumento.pliego, None)
    assert clasificacion.version == (VersionDocumento.proyecto, None)
    assert clasificacion.categorias == ((CategoriaRequisito.juridica,), ())
    assert clasificacion.vigencia == (Vigencia.vigente, Vigencia.sustituido)


def test_fijar_el_rol_de_un_sin_clasificar_encola_una_extraccion(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, SIN_ROL)
    drenar(contenedor)
    assert _documento(contenedor, licitacion_id).estado is EstadoDocumento.sin_clasificar
    assert _extracciones(contenedor, licitacion_id) == []

    for rol in (RolDocumento.pliego, RolDocumento.otro):
        corregir_documento(contenedor, licitacion_id, documento_id, {"rol": rol}, owner_id=OWNER_ADMINISTRACION)

    assert _extracciones(contenedor, licitacion_id) == [EstadoTrabajo.pendiente]


def test_un_rol_fijado_antes_del_fallo_encola_la_extraccion_al_cerrar(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, SIN_ROL)
    assert procesar_siguiente(contenedor)  # lectura
    corregir_documento(
        contenedor, licitacion_id, documento_id, {"rol": RolDocumento.pliego}, owner_id=OWNER_ADMINISTRACION
    )

    assert procesar_siguiente(contenedor)  # clasificacion

    assert _extracciones(contenedor, licitacion_id) == [EstadoTrabajo.pendiente]


def test_en_una_publicada_no_se_corrige(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, PLIEGO, SIN_REQUISITOS)
    drenar(contenedor)
    publicar_licitacion(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)

    with pytest.raises(LicitacionPublicada):
        contenedor.documentos.corregir(
            documento_id, {"rol": RolDocumento.otro}, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION
        )

    clasificacion = _documento(contenedor, licitacion_id).documento.clasificacion  # type: ignore[union-attr]
    assert clasificacion.rol_usuario is None


def test_cada_clasificacion_se_escribe_solo_en_su_documento(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, _ = _montaje(fabrica_cola, PLIEGO, {**PLIEGO, "rol": "adenda"})
    _adjuntar(contenedor, licitacion_id, ("SINT-b.pdf", pliego_sint(1, "SINT otra linea")))

    drenar(contenedor, etapas={"lectura", "clasificacion"})

    documentos = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    roles = {x.documento.nombre: x.documento.clasificacion.rol_sistema for x in documentos}  # type: ignore[union-attr]
    assert sorted(str(rol) for rol in roles.values()) == ["adenda", "pliego"]


def test_un_latido_vencido_sin_intentos_con_rol_fijado_encola_la_extraccion(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola)
    assert procesar_siguiente(contenedor)  # lectura
    contenedor.umbrales = contenedor.umbrales.model_copy(update={"intentos_max": 1, "latido_vencimiento_s": -1})
    assert cola.reclamar(contenedor, {Etapa.clasificacion}) is not None
    corregir_documento(
        contenedor, licitacion_id, documento_id, {"rol": RolDocumento.pliego}, owner_id=OWNER_ADMINISTRACION
    )

    assert cola.reencolar_vencidos(contenedor) == 1

    assert _extracciones(contenedor, licitacion_id) == [EstadoTrabajo.pendiente]
