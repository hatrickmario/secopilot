"""G2: `encolar_pendientes`, la extracción omitida y los códigos de aviso en la cola real y MariaDB (EBI-79).

El modelo es siempre un `ClienteSimulado`.
"""

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, Perfil
from secopilot.dominio.documentos import Vigencia
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado
from secopilot.persistencia.requisitos import RequisitoRepositorio
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import corregir_documento
from secopilot.servicios.precedencia import avisos_del_borrador, encolar_pendientes
from secopilot.servicios.requisitos import listar_requisitos
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.integracion.test_lectura_mariadb import _adjuntar, _licitacion
from tests.integracion.test_lectura_mariadb import _contenedor as _contenedor_lectura
from tests.rutas import RAIZ
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

ADMIN = OWNER_ADMINISTRACION
LINEA = "SINT El proponente puede presentarse como consorcio."
REQUISITOS: dict[str, Any] = {
    "requisitos": [{"texto_literal": LINEA, "pagina": 1, "tipo": "habilitante", "categoria": "documental"}]
}


def _montaje(fabrica: sessionmaker[Session], *respuestas: dict[str, Any]) -> tuple[Contenedor, UUID, UUID]:
    contenedor = _contenedor_lectura(fabrica, Reloj(), {"lectura", "extraccion"})
    contenedor.requisitos = RequisitoRepositorio(fabrica)
    contenedor.cliente_modelo = ClienteValidado(
        ClienteSimulado(list(respuestas)), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, LINEA)))
    return contenedor, licitacion_id, documento_id


def _extracciones(contenedor: Contenedor, licitacion_id: UUID) -> list[EstadoTrabajo]:
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    return [t.estado for t in trabajos if t.etapa is Etapa.extraccion]


def _corregir(contenedor: Contenedor, licitacion_id: UUID, documento_id: UUID, **cambios: Any) -> None:
    corregir_documento(contenedor, licitacion_id, documento_id, cambios, owner_id=ADMIN)  # type: ignore[arg-type]


def test_la_extraccion_omitida_se_borra_y_se_vuelve_a_encolar_tras_el_patch(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, REQUISITOS)
    drenar(contenedor, etapas={"lectura"})
    _corregir(contenedor, licitacion_id, documento_id, vigencia=Vigencia.sustituido)

    drenar(contenedor)

    assert _extracciones(contenedor, licitacion_id) == []

    _corregir(contenedor, licitacion_id, documento_id, vigencia=None)

    assert _extracciones(contenedor, licitacion_id) == [EstadoTrabajo.pendiente]
    assert encolar_pendientes(contenedor, licitacion_id, owner_id=ADMIN) == 0
    drenar(contenedor)
    assert _extracciones(contenedor, licitacion_id) == [EstadoTrabajo.hecho]


def test_los_codigos_se_guardan_y_los_no_vigentes_se_excluyen(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, REQUISITOS)
    drenar(contenedor)
    _corregir(contenedor, licitacion_id, documento_id, rol="pliego")

    assert [a.codigo for a in avisos_del_borrador(contenedor, licitacion_id, owner_id=ADMIN)] == [
        "proponentes_plurales"
    ]

    _corregir(contenedor, licitacion_id, documento_id, vigencia=Vigencia.sustituido)

    assert [a.codigo for a in avisos_del_borrador(contenedor, licitacion_id, owner_id=ADMIN)] == [
        "propuestas_de_documento_no_vigente"
    ]
    assert contenedor.requisitos.listar(licitacion_id, owner_id=ADMIN, limite=None, excluidos={documento_id}) == ([], 0)
    assert listar_requisitos(contenedor, Perfil.ADMINISTRACION, licitacion_id, solo_vigentes=True, limite=50) == ([], 0)
