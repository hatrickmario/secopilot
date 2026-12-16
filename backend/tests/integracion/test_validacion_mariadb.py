"""G2: la etapa `validacion` contra la cola real (MariaDB), con un `ClienteSimulado` (EBI-72)."""

from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.requisitos import EstadoRevision
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa
from secopilot.persistencia.requisitos import RequisitoRepositorio, escribir_validacion
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import consultar_ejecucion, ultima_ejecucion_id
from secopilot.trabajos import cola
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.integracion.test_extraccion_mariadb import LINEA, _salida
from tests.integracion.test_extraccion_mariadb import _contenedor as _contenedor_extraccion
from tests.integracion.test_lectura_mariadb import _adjuntar, _licitacion
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

OTRA = "SINT El proponente debe aportar la oferta."


def _preparar(contenedor: Contenedor) -> UUID:
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, f"{LINEA}\n{OTRA}")))
    return licitacion_id


def test_drenar_valida_cada_requisito_y_el_fallo_queda_pendiente(fabrica_cola: sessionmaker[Session]) -> None:
    respalda = {"respalda": True, "motivo": "SINT lo exige"}
    contenedor = _contenedor_extraccion(
        fabrica_cola, _salida(LINEA, OTRA), respalda, "SINT no es JSON", "SINT no es JSON", validar=True
    )
    licitacion_id = _preparar(contenedor)

    drenar(contenedor)

    repositorio = RequisitoRepositorio(fabrica_cola)
    requisitos, _ = repositorio.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50)
    assert {(r.estado_revision, r.motivo_revision) for r in requisitos} == {
        (EstadoRevision.validado_automaticamente, "SINT lo exige"),
        (EstadoRevision.pendiente_revision, "validación fallida"),
    }
    assert {r.fragmento_citado for r in requisitos} == {f"{LINEA}\n{OTRA}"}
    (pendiente,), total = repositorio.listar(
        licitacion_id, owner_id=OWNER_ADMINISTRACION, estado_revision=EstadoRevision.pendiente_revision, limite=50
    )
    assert total == 1
    assert repositorio.obtener(pendiente.id, ambito_id=licitacion_id, owner_id=OWNER_ADMINISTRACION) == pendiente
    ajeno = OwnerId(uuid4())
    assert repositorio.obtener(pendiente.id, ambito_id=licitacion_id, owner_id=ajeno) is None
    assert repositorio.recuento_validacion([pendiente.id], ambito_id=licitacion_id, owner_id=ajeno) == {}
    ejecucion_id = ultima_ejecucion_id(contenedor, licitacion_id)
    assert ejecucion_id is not None
    registro = consultar_ejecucion(contenedor, licitacion_id, ejecucion_id)
    assert registro is not None
    assert [e.por_estado for e in registro.etapas if e.etapa is Etapa.validacion] == [
        {EstadoRevision.validado_automaticamente: 1, EstadoRevision.pendiente_revision: 1}
    ]


def test_un_worker_muerto_sin_mas_intentos_deja_el_requisito_pendiente(fabrica_cola: sessionmaker[Session]) -> None:
    reloj = Reloj()
    contenedor = _contenedor_extraccion(fabrica_cola, _salida(LINEA), validar=True, reloj=reloj)
    licitacion_id = _preparar(contenedor)
    drenar(contenedor, etapas={"lectura", "extraccion"})

    for _ in range(contenedor.umbrales.intentos_max):
        assert cola.reclamar(contenedor, {Etapa.validacion}) is not None
        reloj.ahora += timedelta(seconds=contenedor.umbrales.latido_vencimiento_s + 1)
        assert cola.reencolar_vencidos(contenedor) == 1

    (trabajo,) = [
        t
        for t in contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
        if t.etapa is Etapa.validacion
    ]
    assert trabajo.estado is EstadoTrabajo.fallido
    (requisito,), _ = RequisitoRepositorio(fabrica_cola).listar(licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50)
    assert (requisito.estado_revision, requisito.motivo_revision) == (
        EstadoRevision.pendiente_revision,
        "validación fallida",
    )


def test_la_validacion_no_pisa_la_revision_de_una_persona(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor_extraccion(fabrica_cola, _salida(LINEA))
    licitacion_id = _preparar(contenedor)
    drenar(contenedor)
    repositorio = RequisitoRepositorio(fabrica_cola)
    (requisito,), _ = repositorio.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50)

    for estado, motivo in ((EstadoRevision.confirmado, "persona"), (EstadoRevision.pendiente_revision, "agente")):
        with fabrica_cola.begin() as sesion:
            escribir_validacion(sesion, requisito.id, owner_id=OWNER_ADMINISTRACION, estado=estado, motivo=motivo)

    final = repositorio.obtener(requisito.id, ambito_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert final is not None
    assert (final.estado_revision, final.motivo_revision) == (EstadoRevision.confirmado, "persona")
    assert final.estado_validacion is EstadoRevision.pendiente_revision
