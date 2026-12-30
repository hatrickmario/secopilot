"""G2: reextraer con la cola real y la escritura por huella en MariaDB (EBI-156).

El modelo es siempre un `ClienteSimulado`.
"""

from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.documentos import DocumentoEnProceso, Vigencia
from secopilot.dominio.publicacion import CondicionPublicacion
from secopilot.dominio.requisitos import EstadoRevision
from secopilot.dominio.revision import ResultadoValidacion
from secopilot.dominio.trabajos import Ambito, Cierre, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado
from secopilot.persistencia.requisitos import RequisitoRepositorio
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import reextraer_documento
from secopilot.servicios.publicacion import PublicacionNoPermitida, publicar_licitacion
from secopilot.servicios.trabajos import reintentar_trabajo
from secopilot.trabajos.cola import cerrar, reconciliar_documentos_sin_trabajo
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.integracion.test_lectura_mariadb import _adjuntar, _licitacion
from tests.integracion.test_lectura_mariadb import _contenedor as _contenedor_lectura
from tests.integracion.test_operar_documentos_mariadb import ADMIN, LINEA, REQUISITOS, _montaje, _requisitos
from tests.rutas import RAIZ
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

SIN_REQUISITOS: dict[str, Any] = {"requisitos": []}


def test_reextraer_conserva_la_fila_y_marca_la_que_ya_no_aparece(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(
        fabrica_cola, pliego_sint(1, LINEA), REQUISITOS, REQUISITOS, SIN_REQUISITOS
    )
    drenar(contenedor)
    (antes,) = _requisitos(contenedor, licitacion_id)

    reextraido = reextraer_documento(contenedor, licitacion_id, documento_id, owner_id=ADMIN)
    drenar(contenedor)

    assert reextraido.documento.revision == 2  # type: ignore[union-attr]
    (igual,) = _requisitos(contenedor, licitacion_id)
    assert igual.requisito.id == antes.requisito.id
    assert (igual.requisito.revision_extraccion, igual.documento_vigente) == (2, True)
    assert igual.requisito.bloque_id != antes.requisito.bloque_id

    reextraer_documento(contenedor, licitacion_id, documento_id, owner_id=ADMIN)
    drenar(contenedor)

    (ausente,) = _requisitos(contenedor, licitacion_id)
    assert ausente.requisito.id == antes.requisito.id
    assert (ausente.requisito.en_ultima_extraccion, ausente.documento_vigente) == (False, False)
    assert contenedor.requisitos.pendientes(licitacion_id, owner_id=ADMIN) == []
    assert contenedor.requisitos.listar(licitacion_id, owner_id=ADMIN, limite=50, solo_ultima=True) == ([], 0)
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert {t.estado for t in trabajos} == {EstadoTrabajo.hecho}
    assert sorted(t.revision_unidad for t in trabajos if t.etapa is Etapa.lectura) == [1, 2, 3]


def test_el_almacen_no_sube_dos_revisiones_y_la_reconciliacion_no_duplica(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, pliego_sint(1, LINEA), REQUISITOS)
    drenar(contenedor)
    lectura = NuevoTrabajo(
        TipoPropietario.administracion, ADMIN, Ambito.licitacion, licitacion_id, Etapa.lectura, documento_id
    )

    assert contenedor.trabajos.reextraer(lectura) == 2
    with pytest.raises(DocumentoEnProceso):
        contenedor.trabajos.reextraer(lectura)

    documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=ADMIN)
    assert documento is not None
    assert documento.revision == 2
    reconciliar_documentos_sin_trabajo(contenedor)
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert sorted(t.revision_unidad for t in trabajos if t.etapa is Etapa.lectura) == [1, 2]


def _con_validacion(
    fabrica: sessionmaker[Session], *contenidos: bytes, respuestas: tuple[dict[str, Any], ...]
) -> tuple[Contenedor, UUID, list[UUID]]:
    """Los documentos leídos y extraídos, con las `validacion` todavía pendientes."""
    contenedor = _contenedor_lectura(fabrica, Reloj(), {"lectura", "extraccion", "validacion"})
    contenedor.requisitos = RequisitoRepositorio(fabrica)
    contenedor.cliente_modelo = ClienteValidado(
        ClienteSimulado(list(respuestas)), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    licitacion_id = _licitacion(contenedor)
    archivos = [(f"SINT-{n}.pdf", contenido) for n, contenido in enumerate(contenidos)]
    documentos = _adjuntar(contenedor, licitacion_id, *archivos)
    drenar(contenedor, etapas={"lectura", "extraccion"})
    return contenedor, licitacion_id, documentos


def test_reextraer_mientras_se_comprueba_la_publicacion_impide_publicar(
    fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, pliego_sint(1, "SINT uno"), SIN_REQUISITOS)
    drenar(contenedor)
    lectura = NuevoTrabajo(
        TipoPropietario.administracion, ADMIN, Ambito.licitacion, licitacion_id, Etapa.lectura, documento_id
    )
    original = contenedor.requisitos.pendientes
    revisiones: list[int] = []

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        if not revisiones:
            revisiones.append(contenedor.trabajos.reextraer(lectura))
        return original(*args, **kwargs)

    monkeypatch.setattr(contenedor.requisitos, "pendientes", envoltura)

    with pytest.raises(PublicacionNoPermitida) as error:
        publicar_licitacion(contenedor, licitacion_id, owner_id=ADMIN)

    assert revisiones == [2]
    assert error.value.condiciones == [CondicionPublicacion.cambios_concurrentes]


def test_la_relectura_y_una_validacion_tardia_no_escriben_en_una_publicada(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor, licitacion_id, (sustituido, _) = _con_validacion(
        fabrica_cola,
        pliego_sint(1, LINEA),
        pliego_sint(1, "SINT otro"),
        respuestas=(REQUISITOS, REQUISITOS),  # el orden entre documentos no es fijo; en el otro, la cita no se verifica
    )
    validacion = contenedor.trabajos.reclamar({Etapa.validacion})
    assert validacion is not None
    (antes,) = _requisitos(contenedor, licitacion_id)
    contenedor.documentos.corregir(
        sustituido, {"vigencia": Vigencia.sustituido}, licitacion_id=licitacion_id, owner_id=ADMIN
    )
    bloques, _ = contenedor.bloques.listar(sustituido, ambito_id=licitacion_id, owner_id=ADMIN, limite=50)
    reextraer_documento(contenedor, licitacion_id, sustituido, owner_id=ADMIN)
    publicar_licitacion(contenedor, licitacion_id, owner_id=ADMIN)

    resultado = ResultadoValidacion(
        TipoPropietario.administracion,
        ADMIN,
        licitacion_id,
        sustituido,
        antes.requisito.id,
        EstadoRevision.validado_automaticamente,
        "SINT",
    )
    assert cerrar(contenedor, validacion, EstadoTrabajo.hecho, resultado=resultado) is Cierre.descartado
    drenar(contenedor)

    despues, _ = contenedor.bloques.listar(sustituido, ambito_id=licitacion_id, owner_id=ADMIN, limite=50)
    assert despues == bloques
    (igual,) = _requisitos(contenedor, licitacion_id)
    assert igual.requisito == antes.requisito
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert {t.estado for t in trabajos} == {EstadoTrabajo.hecho}
    lecturas = [t.revision_unidad for t in trabajos if t.unidad_id == sustituido and t.etapa is Etapa.lectura]
    assert sorted(lecturas) == [1, 2]


def test_reintentar_la_validacion_de_una_propuesta_que_sigue_contando(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, (documento_id,) = _con_validacion(
        fabrica_cola, pliego_sint(1, LINEA), respuestas=(REQUISITOS,)
    )
    validacion = contenedor.trabajos.reclamar({Etapa.validacion})
    assert validacion is not None
    cerrar(contenedor, validacion, EstadoTrabajo.fallido, "modelo:SINT")
    with fabrica_cola.begin() as sesion:  # como una relectura que falla: otra revisión sin otra extracción
        sesion.execute(text("UPDATE documentos SET revision = 2"))

    reabierta = reintentar_trabajo(contenedor, licitacion_id, validacion.id, owner_id=ADMIN)

    assert (reabierta.id, reabierta.estado) == (validacion.id, EstadoTrabajo.pendiente)
    assert contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=ADMIN) is not None
