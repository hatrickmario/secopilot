"""Cola y worker: causas de fallo, reintentos, descarte por token, latido y encadenado (ADR-008 §3.7)."""

import importlib
import inspect
import pkgutil
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest

import secopilot
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario, Trabajo
from secopilot.ia.modelo import FalloModelo
from secopilot.servicios.contenedor import Contenedor
from secopilot.trabajos import cola
from secopilot.trabajos.etapas import Contexto, registrar_etapa
from secopilot.trabajos.worker import EnCurso, drenar, ejecutar, procesar_siguiente

OWNER = OwnerId(UUID("00000000-0000-4000-8000-0000000000f0"))
LICITACION = UUID("00000000-0000-4000-8000-0000000000c1")
DOC = UUID("00000000-0000-4000-8000-0000000000d1")


class Reloj:
    def __init__(self) -> None:
        self.ahora = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.ahora


def _encolar(
    contenedor: Contenedor, etapa: str = "lectura", unidad: UUID = DOC, ambito: Ambito = Ambito.licitacion
) -> UUID:
    return cola.encolar(
        contenedor,
        tipo_propietario="administracion",
        owner_id=OWNER,
        ambito=ambito,
        ambito_id=LICITACION,
        etapa=etapa,
        unidad_id=unidad,
    )


def _del_ambito(contenedor: Contenedor) -> list[Trabajo]:
    return contenedor.trabajos.listar_ambito(
        Ambito.licitacion, LICITACION, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER
    )


def _trabajo(contenedor: Contenedor, trabajo_id: UUID) -> Trabajo:
    trabajo = contenedor.trabajos.obtener(trabajo_id)
    assert trabajo is not None
    return trabajo


def test_un_fallo_del_modelo_pasa_directo_a_fallido_con_su_causa() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    llamadas: list[int] = []

    def funcion(contexto: Contexto, trabajo: Trabajo) -> None:
        llamadas.append(1)
        raise FalloModelo("json_invalido", prompt_id="p", huella="h", detalle="SINT-texto-del-documento")

    registrar_etapa(contenedor.etapas, "lectura", funcion)
    identificador = _encolar(contenedor)

    assert drenar(contenedor) == 1
    trabajo = _trabajo(contenedor, identificador)
    assert (trabajo.estado, trabajo.causa_fallo, trabajo.intentos) == (EstadoTrabajo.fallido, "modelo:json_invalido", 1)
    assert len(llamadas) == 1


def test_un_fallo_de_infraestructura_agota_los_intentos_sin_guardar_el_mensaje() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})

    def funcion(contexto: Contexto, trabajo: Trabajo) -> None:
        raise ConnectionError("SINT-texto-del-documento")

    registrar_etapa(contenedor.etapas, "lectura", funcion)
    identificador = _encolar(contenedor)

    assert drenar(contenedor) == contenedor.umbrales.intentos_max
    trabajo = _trabajo(contenedor, identificador)
    assert trabajo.estado is EstadoTrabajo.fallido
    assert trabajo.causa_fallo == "infraestructura:ConnectionError"
    assert trabajo.token_reclamo is None


def test_el_trabajo_de_una_etapa_no_registrada_se_queda_pendiente() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    identificador = _encolar(contenedor, "indexacion")

    assert drenar(contenedor) == 0
    assert _trabajo(contenedor, identificador).estado is EstadoTrabajo.pendiente


def test_una_etapa_registrada_pero_no_activa_no_se_ejecuta() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    registrar_etapa(contenedor.etapas, "extraccion", lambda contexto, trabajo: None)
    identificador = _encolar(contenedor, "extraccion")

    assert drenar(contenedor) == 0
    assert _trabajo(contenedor, identificador).estado is EstadoTrabajo.pendiente


def test_drenar_acepta_limitar_las_etapas() -> None:
    contenedor = Contenedor.en_memoria()
    registrar_etapa(contenedor.etapas, "lectura", lambda contexto, trabajo: None)
    registrar_etapa(contenedor.etapas, "extraccion", lambda contexto, trabajo: None)
    _encolar(contenedor, "extraccion")

    assert drenar(contenedor, etapas={"lectura"}) == 0
    assert drenar(contenedor, etapas={"extraccion"}) == 1


def test_al_cerrar_hecho_encola_la_siguiente_etapa_registrada_y_se_ejecuta() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura", "extraccion"})
    orden: list[str] = []
    registrar_etapa(contenedor.etapas, "lectura", lambda contexto, trabajo: orden.append(trabajo.etapa.value))
    registrar_etapa(contenedor.etapas, "extraccion", lambda contexto, trabajo: orden.append(trabajo.etapa.value))
    _encolar(contenedor)

    assert drenar(contenedor) == 2
    assert orden == ["lectura", "extraccion"]
    assert len(_del_ambito(contenedor)) == 2


def test_el_trabajo_encadenado_no_hereda_la_version_del_prompt_de_la_etapa_anterior() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura", "extraccion"})
    registrar_etapa(contenedor.etapas, "lectura", lambda contexto, trabajo: None)
    registrar_etapa(contenedor.etapas, "extraccion", lambda contexto, trabajo: None)
    cola.encolar(
        contenedor,
        tipo_propietario="administracion",
        owner_id=OWNER,
        ambito=Ambito.licitacion,
        ambito_id=LICITACION,
        etapa="lectura",
        unidad_id=DOC,
        version_prompt="lectura-v7",
    )

    assert drenar(contenedor) == 2
    versiones = {t.etapa: t.version_prompt for t in _del_ambito(contenedor)}
    assert versiones == {Etapa.lectura: "lectura-v7", Etapa.extraccion: "-"}


def test_un_resultado_con_el_token_vencido_se_descarta() -> None:
    reloj = Reloj()
    contenedor = Contenedor.en_memoria(reloj=reloj, etapas={"lectura", "extraccion"})
    registrar_etapa(contenedor.etapas, "extraccion", lambda contexto, trabajo: None)

    def funcion(contexto: Contexto, trabajo: Trabajo) -> None:
        # Mientras se ejecuta, el latido vence y otro proceso reencola el trabajo.
        reloj.ahora += timedelta(seconds=contexto.contenedor.umbrales.latido_vencimiento_s + 1)
        assert cola.reencolar_vencidos(contexto.contenedor) == 1

    registrar_etapa(contenedor.etapas, "lectura", funcion)
    identificador = _encolar(contenedor)

    assert procesar_siguiente(contenedor) is True
    trabajo = _trabajo(contenedor, identificador)
    assert (trabajo.estado, trabajo.intentos) == (EstadoTrabajo.pendiente, 1)
    # El resultado descartado no encoló la siguiente etapa.
    assert len(_del_ambito(contenedor)) == 1


def test_reencolar_vencidos_respeta_el_latido_y_los_intentos() -> None:
    reloj = Reloj()
    contenedor = Contenedor.en_memoria(reloj=reloj, etapas={"lectura"})
    vencimiento = contenedor.umbrales.latido_vencimiento_s
    primero = _encolar(contenedor)
    assert cola.reclamar(contenedor, {Etapa.lectura}) is not None

    reloj.ahora += timedelta(seconds=vencimiento - 1)
    assert cola.reencolar_vencidos(contenedor) == 0
    reloj.ahora += timedelta(seconds=2)
    assert cola.reencolar_vencidos(contenedor) == 1
    assert _trabajo(contenedor, primero).estado is EstadoTrabajo.pendiente

    # Segunda ejecución: con `intentos == intentos_max` el vencimiento ya no reencola.
    assert cola.reclamar(contenedor, {Etapa.lectura}) is not None
    reloj.ahora += timedelta(seconds=vencimiento + 1)
    assert cola.reencolar_vencidos(contenedor) == 1
    trabajo = _trabajo(contenedor, primero)
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "infraestructura:LatidoVencido")


def test_el_latido_evita_el_reencolado() -> None:
    reloj = Reloj()
    contenedor = Contenedor.en_memoria(reloj=reloj, etapas={"lectura"})
    _encolar(contenedor)
    reclamado = cola.reclamar(contenedor, {Etapa.lectura})
    assert reclamado is not None
    assert reclamado.token_reclamo is not None

    reloj.ahora += timedelta(seconds=100)
    assert contenedor.trabajos.latir({reclamado.token_reclamo}) == 1
    assert contenedor.trabajos.latir(set()) == 0
    reloj.ahora += timedelta(seconds=100)
    assert cola.reencolar_vencidos(contenedor) == 0


def test_reclamar_sin_etapas_no_toma_nada() -> None:
    contenedor = Contenedor.en_memoria()
    _encolar(contenedor)

    assert cola.reclamar(contenedor, set()) is None


def test_encolar_rechaza_un_tipo_de_propietario_desconocido() -> None:
    contenedor = Contenedor.en_memoria()

    with pytest.raises(ValueError, match="TipoPropietario"):
        cola.encolar(
            contenedor,
            tipo_propietario="otro",
            owner_id=OWNER,
            ambito=Ambito.licitacion,
            ambito_id=LICITACION,
            etapa="lectura",
            unidad_id=DOC,
        )


# Lista cerrada de ADR-008 §3.4, escrita a mano: añadir una función global obliga a cambiar esta prueba (y el ADR).
FUNCIONES_DE_ACCESO_GLOBAL = {
    "secopilot.trabajos.cola.reclamar",
    "secopilot.trabajos.cola.reencolar_vencidos",
    "secopilot.trabajos.cola.reconciliar_documentos_sin_trabajo",
}


def _funciones_marcadas_en_todos_los_modulos() -> set[str]:
    """Recorre e importa todos los módulos de `secopilot` y reúne las funciones con la marca `acceso_global`."""
    marcadas: set[str] = set()
    for info in pkgutil.walk_packages(secopilot.__path__, "secopilot."):
        modulo = importlib.import_module(info.name)
        for nombre, objeto in vars(modulo).items():
            if (
                inspect.isfunction(objeto)
                and objeto.__module__ == info.name
                and getattr(objeto, "acceso_global", False)
            ):
                marcadas.add(f"{info.name}.{nombre}")
    return marcadas


def test_la_lista_de_acceso_global_esta_cerrada() -> None:
    assert _funciones_marcadas_en_todos_los_modulos() == FUNCIONES_DE_ACCESO_GLOBAL
    assert FUNCIONES_DE_ACCESO_GLOBAL == cola.ACCESO_GLOBAL


def test_ni_la_api_ni_los_servicios_leen_trabajos_sin_propietario() -> None:
    """`obtener` y `listar_ambito_global` existen para las pruebas: el código de producto no los llama."""
    raiz = Path(secopilot.__path__[0])
    permitidos = {
        raiz / "servicios" / "puertos.py",
        raiz / "servicios" / "memoria.py",
        raiz / "persistencia" / "trabajos.py",
        raiz / "servicios" / "avance.py",  # `obtener_avance` (sin propietario, como fija el design.md)
    }
    for ruta in raiz.rglob("*.py"):
        texto = ruta.read_text()
        if ruta not in permitidos:
            assert "listar_ambito_global" not in texto, ruta
            assert "trabajos.obtener(" not in texto, ruta
    assert "obtener_avance(" not in (raiz / "api" / "avance.py").read_text()


def test_en_curso_lleva_los_tokens_del_latido() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    en_curso = EnCurso()
    vistos: list[set[UUID]] = []
    registrar_etapa(contenedor.etapas, "lectura", lambda contexto, trabajo: vistos.append(en_curso.tokens()))
    _encolar(contenedor)

    assert procesar_siguiente(contenedor, en_curso=en_curso) is True
    assert len(vistos[0]) == 1
    assert en_curso.tokens() == set()
    assert procesar_siguiente(contenedor, en_curso=en_curso) is False


def test_el_worker_ejecuta_hilos_hasta_que_se_pide_parar() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    parar = threading.Event()
    hecho = threading.Event()

    def funcion(contexto: Contexto, trabajo: Trabajo) -> None:
        hecho.set()
        parar.set()

    registrar_etapa(contenedor.etapas, "lectura", funcion)
    _encolar(contenedor)
    ejecutar(contenedor, parar)

    assert hecho.is_set()
