"""G2: publicar y escribir a la vez contra MariaDB, con una transacción por operación (EBI-141).

Las carreras se provocan sin hilos: la envoltura de un método corre la otra sesión, que confirma sus transacciones,
antes de delegar en la original.
"""

import io
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.licitaciones import EstadoLicitacion
from secopilot.dominio.publicacion import CondicionPublicacion
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario
from secopilot.persistencia.requisitos import DecisionFila, RequisitoFila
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
    (requisito, _), _ = contenedor.requisitos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50)
    empresa = OwnerId(uuid4())
    detalle, _ = abrir_postulacion(contenedor, licitacion_id, owner_id=empresa)
    archivo = ArchivoSubido("SINT-existencia.pdf", io.BytesIO(certificado_existencia_sint_a()))
    cargar_evidencias(contenedor, detalle.postulacion.id, requisito.id, [archivo], owner_id=empresa)

    with pytest.raises(IntegrityError), fabrica_cola.begin() as sesion:
        sesion.execute(delete(RequisitoFila).where(RequisitoFila.id == requisito.id))
