"""Aceptación de `cola-trabajos` (infraestructura, sin FR). Caja negra: solo la interfaz pública del `design.md`.

Las etapas de prueba se registran desde cada prueba sobre `contenedor.etapas` (respuesta 5 del design). Todas las
importaciones del código de producto van dentro de las pruebas, así que su ausencia falla la prueba, no la colección.
"""

import importlib
import inspect
import uuid
from collections.abc import Callable
from typing import Any

import pytest

PROPIETARIO = "administracion"
OWNER_ID = uuid.UUID("00000000-0000-4000-8000-0000000000f0")
LICITACION_ID = uuid.UUID("00000000-0000-4000-8000-0000000000c1")
DOC_1 = uuid.UUID("00000000-0000-4000-8000-0000000000d1")
DOC_2 = uuid.UUID("00000000-0000-4000-8000-0000000000d2")


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _contenedor(etapas: set[str]) -> Any:
    modulo = _importar("secopilot.servicios.contenedor")
    parametros = inspect.signature(modulo.Contenedor.en_memoria).parameters
    assert "etapas" in parametros, "`Contenedor.en_memoria` debe aceptar `etapas` (cola-trabajos, respuesta 5)"
    return modulo.Contenedor.en_memoria(etapas=etapas)


def _registrar(contenedor: Any, etapa: str, funcion: Callable[[Any, Any], None]) -> None:
    _importar("secopilot.trabajos.etapas").registrar_etapa(contenedor.etapas, etapa, funcion)


def _encolar(contenedor: Any, etapa: str, unidad_id: uuid.UUID, **extra: Any) -> uuid.UUID:
    ambito = _importar("secopilot.dominio.trabajos").Ambito.licitacion
    trabajo_id: uuid.UUID = _importar("secopilot.trabajos.cola").encolar(
        contenedor,
        tipo_propietario=PROPIETARIO,
        owner_id=OWNER_ID,
        ambito=ambito,
        ambito_id=LICITACION_ID,
        etapa=etapa,
        unidad_id=unidad_id,
        **extra,
    )
    return trabajo_id


def _drenar(contenedor: Any) -> int:
    return int(_importar("secopilot.trabajos.worker").drenar(contenedor))


def _avance(contenedor: Any, si_no_coincide: str | None = None) -> Any:
    ambito = _importar("secopilot.dominio.trabajos").Ambito.licitacion
    return _importar("secopilot.servicios.avance").obtener_avance(
        contenedor, ambito, LICITACION_ID, si_no_coincide=si_no_coincide
    )


def _campo(objeto: Any, nombre: str) -> Any:
    return objeto[nombre] if isinstance(objeto, dict) else getattr(objeto, nombre)


def _valor(x: Any) -> Any:
    return getattr(x, "value", x)


def _etapa(avance: Any, nombre: str) -> Any:
    for e in _campo(avance, "etapas"):
        if _valor(_campo(e, "etapa")) == nombre:
            return e
    pytest.fail(f"el avance no incluye la etapa {nombre}")


def _estado_doc(avance: Any, documento_id: uuid.UUID) -> str:
    for d in _campo(avance, "documentos"):
        if str(_campo(d, "documento_id")) == str(documento_id):
            return str(_valor(_campo(d, "estado")))
    pytest.fail(f"el avance no incluye el documento {documento_id}")


@pytest.mark.scenario("cola-trabajos:trabajo-encolado-y-ejecutado")
def test_trabajo_encolado_y_ejecutado() -> None:
    contenedor = _contenedor({"lectura"})
    llamadas: list[Any] = []
    _registrar(contenedor, "lectura", lambda contexto, trabajo: llamadas.append(trabajo))

    _encolar(contenedor, "lectura", DOC_1)
    ejecutados = _drenar(contenedor)

    assert ejecutados == 1
    assert len(llamadas) == 1
    lectura = _etapa(_avance(contenedor).avance, "lectura")
    assert (_campo(lectura, "hecho"), _campo(lectura, "total")) == (1, 1)
    assert _campo(lectura, "fallido") == 0


@pytest.mark.scenario("cola-trabajos:encolar-dos-veces-lo-mismo")
def test_encolar_dos_veces_lo_mismo() -> None:
    contenedor = _contenedor({"lectura"})
    llamadas: list[Any] = []
    _registrar(contenedor, "lectura", lambda contexto, trabajo: llamadas.append(trabajo))

    primero = _encolar(contenedor, "lectura", DOC_1)
    segundo = _encolar(contenedor, "lectura", DOC_1)
    assert primero == segundo
    assert _campo(_etapa(_avance(contenedor).avance, "lectura"), "total") == 1

    _drenar(contenedor)
    assert len(llamadas) == 1


@pytest.mark.scenario("cola-trabajos:fallo-persistente")
def test_fallo_persistente() -> None:
    contenedor = _contenedor({"lectura"})
    llamadas: list[uuid.UUID] = []

    def funcion(contexto: Any, trabajo: Any) -> None:
        llamadas.append(trabajo.unidad_id)
        if trabajo.unidad_id == DOC_1:
            raise RuntimeError("SINT-texto-de-documento-que-no-debe-guardarse")

    _registrar(contenedor, "lectura", funcion)
    _encolar(contenedor, "lectura", DOC_1)
    _encolar(contenedor, "lectura", DOC_2)
    _drenar(contenedor)

    intentos = llamadas.count(DOC_1)
    assert intentos >= 2, "un fallo de infraestructura se reintenta hasta intentos_max"
    assert llamadas.count(DOC_2) == 1
    lectura = _etapa(_avance(contenedor).avance, "lectura")
    assert (_campo(lectura, "hecho"), _campo(lectura, "fallido")) == (1, 1)
    fallos = _campo(lectura, "fallidos")
    assert len(fallos) == 1
    assert str(_campo(fallos[0], "unidad_id")) == str(DOC_1)
    assert _campo(fallos[0], "causa") == "infraestructura:RuntimeError"
    _drenar(contenedor)
    assert llamadas.count(DOC_1) == intentos, "un trabajo fallido no se vuelve a ejecutar"


@pytest.mark.scenario("cola-trabajos:fallo-transitorio")
def test_fallo_transitorio() -> None:
    contenedor = _contenedor({"lectura"})
    llamadas: list[Any] = []

    def funcion(contexto: Any, trabajo: Any) -> None:
        llamadas.append(trabajo)
        if len(llamadas) == 1:
            raise RuntimeError("SINT-fallo-transitorio")

    _registrar(contenedor, "lectura", funcion)
    identificador = _encolar(contenedor, "lectura", DOC_1)
    _drenar(contenedor)

    assert len(llamadas) == 2
    lectura = _etapa(_avance(contenedor).avance, "lectura")
    assert (_campo(lectura, "hecho"), _campo(lectura, "fallido")) == (1, 0)
    # Supuesto: el repositorio en memoria expone `trabajos.obtener(id)` (ver hallazgo).
    trabajo = contenedor.trabajos.obtener(identificador)
    assert _valor(trabajo.estado) == "hecho"
    assert trabajo.intentos == 2


@pytest.mark.scenario("cola-trabajos:estados-derivados")
def test_estados_derivados() -> None:
    contenedor = _contenedor({"lectura"})
    vistos: list[str] = []

    def funcion(contexto: Any, trabajo: Any) -> None:
        vistos.append(_estado_doc(_avance(contenedor).avance, DOC_1))

    _registrar(contenedor, "lectura", funcion)
    _encolar(contenedor, "lectura", DOC_1)
    assert _estado_doc(_avance(contenedor).avance, DOC_1) == "en_cola"

    _drenar(contenedor)
    assert vistos == ["en_procesamiento"]
    assert _estado_doc(_avance(contenedor).avance, DOC_1) == "procesado"


@pytest.mark.scenario("cola-trabajos:documento-con-un-trabajo-fallido")
def test_documento_con_un_trabajo_fallido() -> None:
    # `indexacion` no está registrada: el worker no la reclama y su trabajo se queda `pendiente`.
    contenedor = _contenedor({"lectura"})

    def falla(contexto: Any, trabajo: Any) -> None:
        raise RuntimeError("SINT-fallo")

    _registrar(contenedor, "lectura", falla)
    _encolar(contenedor, "lectura", DOC_1)
    _encolar(contenedor, "indexacion", DOC_1)
    _drenar(contenedor)

    avance = _avance(contenedor).avance
    assert _estado_doc(avance, DOC_1) == "error_lectura"
    lectura = _etapa(avance, "lectura")
    assert _campo(_campo(lectura, "fallidos")[0], "causa") == "infraestructura:RuntimeError"
    assert _campo(_etapa(avance, "indexacion"), "pendiente") == 1


@pytest.mark.scenario("cola-trabajos:avance-por-etapa")
def test_avance_por_etapa() -> None:
    contenedor = _contenedor({"lectura"})
    instantaneas: list[tuple[Any, Any, Any]] = []

    def funcion(contexto: Any, trabajo: Any) -> None:
        avance = _avance(contenedor).avance
        lectura = _etapa(avance, "lectura")
        instantaneas.append(
            (_valor(_campo(avance, "etapa_en_curso")), _campo(lectura, "hecho"), _campo(lectura, "total"))
        )

    _registrar(contenedor, "lectura", funcion)
    _encolar(contenedor, "lectura", DOC_1)
    _encolar(contenedor, "lectura", DOC_2)

    antes = _avance(contenedor).avance
    assert _valor(_campo(antes, "etapa_en_curso")) == "lectura"
    assert _campo(_etapa(antes, "lectura"), "hecho") == 0

    _drenar(contenedor)
    assert sorted((h, t) for _, h, t in instantaneas) == [(0, 2), (1, 2)]
    assert all(etapa == "lectura" for etapa, _, _ in instantaneas)
    despues = _avance(contenedor).avance
    assert _campo(despues, "etapa_en_curso") is None
    assert _campo(_etapa(despues, "lectura"), "hecho") == 2


@pytest.mark.scenario("cola-trabajos:avance-sin-cambios")
def test_avance_sin_cambios() -> None:
    contenedor = _contenedor({"lectura"})
    _registrar(contenedor, "lectura", lambda contexto, trabajo: None)
    _encolar(contenedor, "lectura", DOC_1)

    primero = _avance(contenedor)
    assert primero.no_modificado is False
    assert primero.etag.startswith('"')
    assert primero.etag.endswith('"')
    assert len(primero.etag) == 34

    repetido = _avance(contenedor, si_no_coincide=primero.etag)
    assert repetido.no_modificado is True
    assert repetido.etag == primero.etag

    _drenar(contenedor)
    cambiado = _avance(contenedor, si_no_coincide=primero.etag)
    assert cambiado.no_modificado is False
    assert cambiado.etag != primero.etag
