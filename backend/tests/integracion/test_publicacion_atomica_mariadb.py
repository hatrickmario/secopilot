"""G2: publicar y escribir a la vez contra MariaDB, con una transacción por operación (EBI-141).

Las carreras se provocan sin hilos: la envoltura de un método corre la otra sesión, que confirma sus transacciones,
antes de delegar en la original.
"""

import io
from collections.abc import Callable
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.licitaciones import EstadoLicitacion
from secopilot.dominio.publicacion import CondicionPublicacion, ResultadoPublicar
from secopilot.dominio.trabajos import Ambito, Cierre, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario
from secopilot.persistencia.licitaciones import LicitacionRepositorio, bloquear_licitacion
from secopilot.persistencia.requisitos import DecisionFila, RequisitoFila
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.licitaciones import LicitacionPublicada
from secopilot.servicios.postulaciones import abrir_postulacion, cargar_evidencias
from secopilot.servicios.publicacion import PublicacionNoPermitida, publicar_licitacion
from secopilot.servicios.requisitos import confirmar_pendientes
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_existencia_sint_a, pliego_sint
from tests.integracion.test_extraccion_mariadb import LINEA, _salida
from tests.integracion.test_extraccion_mariadb import _contenedor as _contenedor_extraccion
from tests.integracion.test_lectura_mariadb import _adjuntar, _licitacion
from tests.integracion.test_postulaciones_mariadb import _contenedor as _contenedor_postulaciones
from tests.integracion.test_postulaciones_mariadb import _publicada
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

CUENTA = uuid4()
SI, NO = {"respalda": True, "motivo": "SINT si"}, {"respalda": False, "motivo": "SINT duda"}


def _borrador(fabrica: sessionmaker[Session], validacion: dict[str, Any]) -> tuple[Contenedor, UUID]:
    contenedor = _contenedor_extraccion(fabrica, _salida(LINEA), validacion, validar=True)
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, LINEA)))
    drenar(contenedor)
    return contenedor, licitacion_id


def _antes_de(monkeypatch: pytest.MonkeyPatch, objeto: Any, metodo: str, accion: Callable[[], object]) -> None:
    original: Callable[..., Any] = getattr(objeto, metodo)
    actuaciones: list[str] = []

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        if not actuaciones:
            actuaciones.append(metodo)
            accion()
        return original(*args, **kwargs)

    monkeypatch.setattr(objeto, metodo, envoltura)


def _publicar(contenedor: Contenedor, licitacion_id: UUID) -> None:
    publicar_licitacion(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)


def _confirmar(contenedor: Contenedor, licitacion_id: UUID) -> None:
    confirmar_pendientes(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION, cuenta_id=CUENTA)


def _estado(contenedor: Contenedor, licitacion_id: UUID) -> EstadoLicitacion:
    licitacion = contenedor.licitaciones.obtener(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert licitacion is not None
    return licitacion.estado


def _decisiones(fabrica: sessionmaker[Session], licitacion_id: UUID) -> int:
    with fabrica() as sesion:
        consulta = select(func.count()).select_from(DecisionFila).where(DecisionFila.licitacion_id == licitacion_id)
        return int(sesion.execute(consulta).scalar_one())


@pytest.mark.parametrize("escritura", ["adjuntar", "decidir"])
def test_escribir_entre_la_comprobacion_y_publicar_la_rechaza(
    escritura: str, fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    contenedor, licitacion_id = _borrador(fabrica_cola, SI if escritura == "adjuntar" else NO)

    def accion() -> None:  # la otra sesión
        if escritura == "adjuntar":
            _adjuntar(contenedor, licitacion_id, ("SINT-b.pdf", pliego_sint(1, "SINT adenda")))
        else:
            _confirmar(contenedor, licitacion_id)

    _antes_de(monkeypatch, contenedor.requisitos, "pendientes", accion)

    with pytest.raises(PublicacionNoPermitida) as error:
        _publicar(contenedor, licitacion_id)

    assert error.value.condiciones == [CondicionPublicacion.cambios_concurrentes]
    assert _estado(contenedor, licitacion_id) is EstadoLicitacion.borrador
    documentos = contenedor.documentos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert len(documentos) == (2 if escritura == "adjuntar" else 1)
    assert _decisiones(fabrica_cola, licitacion_id) == (0 if escritura == "adjuntar" else 1)


def test_publicar_durante_una_subida_no_deja_la_fila(
    fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    contenedor, licitacion_id = _borrador(fabrica_cola, SI)
    _antes_de(monkeypatch, contenedor.objetos, "guardar", lambda: _publicar(contenedor, licitacion_id))

    with pytest.raises(LicitacionPublicada):
        _adjuntar(contenedor, licitacion_id, ("SINT-b.pdf", pliego_sint(1, "SINT adenda")))

    assert len(contenedor.documentos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION)) == 1
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert len([t for t in trabajos if t.etapa is Etapa.lectura]) == 1


@pytest.mark.parametrize("momento", [("licitaciones", "anotar_cambio"), ("requisitos", "decidir")])
def test_publicar_antes_de_que_la_decision_se_escriba_no_la_guarda(
    momento: tuple[str, str], fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Antes de anotar el cambio y, después, entre la anotación y la escritura de la decisión."""
    contenedor, licitacion_id = _borrador(fabrica_cola, NO)

    def otra_sesion() -> None:
        _confirmar(contenedor, licitacion_id)
        _publicar(contenedor, licitacion_id)

    _antes_de(monkeypatch, getattr(contenedor, momento[0]), momento[1], otra_sesion)

    with pytest.raises(LicitacionPublicada):
        _confirmar(contenedor, licitacion_id)

    assert _estado(contenedor, licitacion_id) is EstadoLicitacion.publicada
    assert _decisiones(fabrica_cola, licitacion_id) == 1


@pytest.mark.parametrize("etapa", [Etapa.extraccion, Etapa.validacion])
def test_el_cierre_sobre_una_publicada_no_reescribe(etapa: Etapa, fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id = _borrador(fabrica_cola, SI)
    _publicar(contenedor, licitacion_id)
    antes = contenedor.requisitos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50)
    anteriores = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    modelo = next(t for t in anteriores if t.etapa is etapa)
    contenedor.cliente_modelo = _contenedor_extraccion(
        fabrica_cola, _salida(LINEA) if etapa is Etapa.extraccion else NO
    ).cliente_modelo
    trabajo_id = contenedor.trabajos.encolar(
        NuevoTrabajo(
            tipo_propietario=TipoPropietario.administracion,
            owner_id=OwnerId(modelo.owner_id),
            ambito=Ambito.licitacion,
            ambito_id=licitacion_id,
            etapa=etapa,
            unidad_id=modelo.unidad_id,
            version_prompt=modelo.version_prompt,
            version_ambito=modelo.version_ambito + 1,
        )
    )

    drenar(contenedor)

    assert contenedor.requisitos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50) == antes
    trabajo = contenedor.trabajos.obtener(trabajo_id)
    assert trabajo is not None
    assert trabajo.estado is EstadoTrabajo.hecho
    assert len(contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)) == len(anteriores) + 1


def test_la_clave_foranea_impide_borrar_un_requisito_vinculado(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor_postulaciones(fabrica_cola)
    licitacion_id = _publicada(contenedor)
    (primero, _), _ = contenedor.requisitos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50)
    requisito = primero.requisito
    empresa = OwnerId(uuid4())
    detalle, _ = abrir_postulacion(contenedor, licitacion_id, owner_id=empresa)
    archivo = ArchivoSubido("SINT-existencia.pdf", io.BytesIO(certificado_existencia_sint_a()))
    cargar_evidencias(contenedor, detalle.postulacion.id, requisito.id, [archivo], owner_id=empresa)

    with pytest.raises(IntegrityError), fabrica_cola.begin() as sesion:
        sesion.execute(delete(RequisitoFila).where(RequisitoFila.id == requisito.id))


def _trabajo_de(licitacion_id: UUID, etapa: Etapa) -> NuevoTrabajo:
    return NuevoTrabajo(
        TipoPropietario.administracion, OWNER_ADMINISTRACION, Ambito.licitacion, licitacion_id, etapa, uuid4()
    )


def _version_cambios(licitaciones: LicitacionRepositorio, licitacion_id: UUID) -> int:
    licitacion = licitaciones.obtener(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert licitacion is not None
    return licitacion.version_cambios


@pytest.mark.parametrize(
    ("etapa", "confirma"),
    [(Etapa.lectura, "siguiente"), (Etapa.extraccion, "siguiente"), (Etapa.extraccion, "licitacion")],
)
def test_cerrar_admite_lo_que_otra_sesion_confirma_tras_la_lectura_previa(
    etapa: Etapa, confirma: str, fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regresión del error 1020: la lectura previa de `cerrar` no fija la instantánea de la transacción que escribe."""
    licitaciones = LicitacionRepositorio(fabrica_cola)
    licitacion_id = _licitacion(_contenedor_postulaciones(fabrica_cola))
    almacen = AlmacenTrabajosSql(fabrica_cola, Reloj())
    almacen.encolar(_trabajo_de(licitacion_id, etapa))
    trabajo = almacen.reclamar({etapa})
    assert trabajo is not None
    assert trabajo.token_reclamo is not None
    siguiente = _trabajo_de(licitacion_id, Etapa.validacion)
    antes = _version_cambios(licitaciones, licitacion_id)
    otras: list[object] = []
    lectura_previa = almacen._licitacion_de_requisitos

    def leer_y_dejar_que_otra_confirme(*args: Any) -> UUID | None:
        leida = lectura_previa(*args)
        if confirma == "siguiente":
            otras.append(almacen.encolar(siguiente))
        else:
            otras.append(licitaciones.anotar_cambio(licitacion_id, owner_id=OWNER_ADMINISTRACION))
        return leida

    monkeypatch.setattr(almacen, "_licitacion_de_requisitos", leer_y_dejar_que_otra_confirme)

    cierre = almacen.cerrar(trabajo.id, trabajo.token_reclamo, EstadoTrabajo.hecho, None, [siguiente])

    assert cierre is Cierre.escrito
    assert len(otras) == 1
    assert len(almacen.listar_ambito_global(Ambito.licitacion, licitacion_id)) == 2  # sin duplicar la siguiente
    propias = 1 if etapa is Etapa.extraccion else 0
    ajenas = 1 if confirma == "licitacion" else 0
    assert _version_cambios(licitaciones, licitacion_id) == antes + propias + ajenas


def test_reencolar_vencidos_admite_una_licitacion_que_cambia_tras_la_lectura_previa(
    fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    licitaciones = LicitacionRepositorio(fabrica_cola)
    licitacion_id = _licitacion(_contenedor_postulaciones(fabrica_cola))
    reloj = Reloj()
    almacen = AlmacenTrabajosSql(fabrica_cola, reloj)
    identificador = almacen.encolar(_trabajo_de(licitacion_id, Etapa.extraccion))
    assert almacen.reclamar({Etapa.extraccion}) is not None
    reloj.ahora += timedelta(seconds=61)
    antes = _version_cambios(licitaciones, licitacion_id)

    def otra_confirma_y_bloquear(sesion: Session, objetivo: UUID) -> EstadoLicitacion | None:
        assert licitaciones.anotar_cambio(objetivo, owner_id=OWNER_ADMINISTRACION)
        return bloquear_licitacion(sesion, objetivo)

    monkeypatch.setattr("secopilot.persistencia.trabajos.bloquear_licitacion", otra_confirma_y_bloquear)

    assert almacen.reencolar_vencidos(60, 1) == 1

    trabajo = almacen.obtener(identificador)
    assert trabajo is not None
    assert trabajo.estado is EstadoTrabajo.fallido
    assert _version_cambios(licitaciones, licitacion_id) == antes + 2  # la de la otra sesión y la del fallo


def test_publicar_entre_la_lectura_previa_y_el_cierre_lo_descarta(
    fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    licitaciones = LicitacionRepositorio(fabrica_cola)
    licitacion_id = _licitacion(_contenedor_postulaciones(fabrica_cola))
    almacen = AlmacenTrabajosSql(fabrica_cola, Reloj())
    identificador = almacen.encolar(_trabajo_de(licitacion_id, Etapa.extraccion))
    trabajo = almacen.reclamar({Etapa.extraccion})
    assert trabajo is not None
    assert trabajo.token_reclamo is not None
    antes = _version_cambios(licitaciones, licitacion_id)
    lectura_previa = almacen._licitacion_de_requisitos

    def leer_y_dejar_que_otra_publique(*args: Any) -> UUID | None:
        leida = lectura_previa(*args)
        resultado = licitaciones.publicar(
            licitacion_id, owner_id=OWNER_ADMINISTRACION, publicada_en=Reloj().ahora, version_cambios=antes
        )
        assert resultado is ResultadoPublicar.publicada
        return leida

    monkeypatch.setattr(almacen, "_licitacion_de_requisitos", leer_y_dejar_que_otra_publique)
    siguiente = _trabajo_de(licitacion_id, Etapa.validacion)

    cierre = almacen.cerrar(trabajo.id, trabajo.token_reclamo, EstadoTrabajo.hecho, None, [siguiente])

    assert cierre is Cierre.descartado
    cerrado = almacen.obtener(identificador)
    assert cerrado is not None
    assert cerrado.estado is EstadoTrabajo.hecho
    assert len(almacen.listar_ambito_global(Ambito.licitacion, licitacion_id)) == 1  # sin encolar la siguiente
    assert _version_cambios(licitaciones, licitacion_id) == antes
