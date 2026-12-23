"""`escribir_en_borrador` y el cierre sobre una publicada: lo que la API no puede provocar (EBI-141)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.dominio.publicacion import ResultadoPublicar
from secopilot.dominio.requisitos import Decision, EstadoRevision
from secopilot.dominio.trabajos import Ambito, Cierre, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario
from secopilot.servicios.borrador import escribir_en_borrador
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionPublicada
from secopilot.servicios.requisitos import confirmar_pendientes
from secopilot.trabajos import cola
from tests.unitarias.publicar import publicar_en_almacen
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

AHORA = datetime(2026, 12, 23, tzinfo=UTC)


def _con_borrador(contenedor: Contenedor) -> UUID:
    codigo = f"SINT-{uuid4()}"
    ficha = FichaSecop(codigo, None, None, None, None, None, None, None, "https://x")
    licitacion = Licitacion(uuid4(), codigo, EstadoLicitacion.borrador, ficha, AHORA, None)
    contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    return licitacion.id


def _version(contenedor: Contenedor, licitacion_id: UUID) -> int:
    licitacion = contenedor.licitaciones.obtener(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert licitacion is not None
    return licitacion.version_cambios


@pytest.mark.parametrize("orden", ["escribir_antes", "anotar_antes"])
def test_el_orden_de_escribir_y_anotar(orden: str) -> None:
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)
    vistas: list[int] = []
    deshechas: list[int] = []

    def escribir() -> int:
        vistas.append(_version(contenedor, licitacion_id))
        return 7

    resultado = escribir_en_borrador(
        contenedor,
        licitacion_id,
        owner_id=OWNER_ADMINISTRACION,
        orden=orden,  # type: ignore[arg-type]
        escribir=escribir,
        deshacer=deshechas.append,
    )

    assert (resultado, deshechas, _version(contenedor, licitacion_id)) == (7, [], 1)
    assert vistas == [0 if orden == "escribir_antes" else 1]


def test_escribir_antes_deshace_si_se_publico_mientras_escribia() -> None:
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)
    deshechas: list[int] = []

    def escribir() -> int:
        assert publicar_en_almacen(contenedor, licitacion_id, AHORA)
        return 7

    with pytest.raises(LicitacionPublicada):
        escribir_en_borrador(
            contenedor,
            licitacion_id,
            owner_id=OWNER_ADMINISTRACION,
            orden="escribir_antes",
            escribir=escribir,
            deshacer=deshechas.append,
        )

    assert deshechas == [7]


def test_escribir_antes_deshace_si_anotar_falla(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)
    deshechas: list[int] = []

    def anotar(*_: object, **__: object) -> bool:
        raise ConnectionError("SINT sin base")

    monkeypatch.setattr(contenedor.licitaciones, "anotar_cambio", anotar)

    with pytest.raises(ConnectionError):
        escribir_en_borrador(
            contenedor,
            licitacion_id,
            owner_id=OWNER_ADMINISTRACION,
            orden="escribir_antes",
            escribir=lambda: 7,
            deshacer=deshechas.append,
        )

    assert deshechas == [7]


def test_anotar_antes_no_escribe_si_la_anotacion_no_llega(monkeypatch: pytest.MonkeyPatch) -> None:
    """Publicada entre `exigir_borrador` y la anotación."""
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)
    monkeypatch.setattr(contenedor.licitaciones, "anotar_cambio", lambda *_, **__: False)
    escritas: list[int] = []

    with pytest.raises(LicitacionPublicada):
        escribir_en_borrador(
            contenedor,
            licitacion_id,
            owner_id=OWNER_ADMINISTRACION,
            orden="anotar_antes",
            escribir=lambda: escritas.append(1),
            deshacer=lambda _: None,
        )

    assert escritas == []


@pytest.mark.parametrize("publicada", [False, True])
def test_escribir_antes_no_anota_si_no_se_escribio_nada(publicada: bool) -> None:
    """Sin escritura no hay cambio que anotar, pero una publicada sigue respondiendo que lo está."""
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)
    deshechas: list[int] = []

    def escribir() -> int:
        if publicada:
            assert publicar_en_almacen(contenedor, licitacion_id, AHORA)
        return 7

    def llamar() -> int:
        return escribir_en_borrador(
            contenedor,
            licitacion_id,
            owner_id=OWNER_ADMINISTRACION,
            orden="escribir_antes",
            escribir=escribir,
            deshacer=deshechas.append,
            escribio=lambda _: False,
        )

    if publicada:
        with pytest.raises(LicitacionPublicada):
            llamar()
    else:
        assert llamar() == 7
    assert (deshechas, _version(contenedor, licitacion_id)) == ([], 0)


def test_confirmar_sin_pendientes_no_anota_un_cambio() -> None:
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)

    assert confirmar_pendientes(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION, cuenta_id=uuid4()) == 0

    assert _version(contenedor, licitacion_id) == 0


def test_confirmar_sin_pendientes_sobre_una_publicada_mientras_tanto(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)

    def publicar_y_no_devolver_nada(*_: object, **__: object) -> list[object]:
        assert publicar_en_almacen(contenedor, licitacion_id, AHORA)
        return []

    monkeypatch.setattr(contenedor.requisitos, "pendientes", publicar_y_no_devolver_nada)

    with pytest.raises(LicitacionPublicada):
        confirmar_pendientes(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION, cuenta_id=uuid4())


def test_publicar_distingue_los_cambios_de_lo_ya_publicado() -> None:
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)
    repositorio = contenedor.licitaciones
    assert repositorio.anotar_cambio(licitacion_id, owner_id=OWNER_ADMINISTRACION)

    def publicar(version: int) -> ResultadoPublicar:
        return repositorio.publicar(
            licitacion_id, owner_id=OWNER_ADMINISTRACION, publicada_en=AHORA, version_cambios=version
        )

    assert publicar(0) is ResultadoPublicar.cambios_concurrentes
    assert publicar(1) is ResultadoPublicar.publicada
    assert publicar(1) is ResultadoPublicar.no_es_borrador
    assert not repositorio.anotar_cambio(licitacion_id, owner_id=OWNER_ADMINISTRACION)


def _decision(licitacion_id: UUID, huella: str) -> Decision:
    return Decision(licitacion_id, huella, EstadoRevision.confirmado, None, uuid4(), AHORA)


def test_no_se_guarda_una_decision_en_una_publicada() -> None:
    """Otra sesión publicó entre la anotación del cambio y la escritura de la decisión."""
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)
    assert publicar_en_almacen(contenedor, licitacion_id, AHORA)

    with pytest.raises(LicitacionPublicada):
        contenedor.requisitos.decidir([_decision(licitacion_id, "a" * 64)], owner_id=OWNER_ADMINISTRACION)

    assert contenedor.requisitos._decisiones == {}  # type: ignore[attr-defined]


def test_borrar_decisiones_permite_volver_a_decidir() -> None:
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)
    decision = _decision(licitacion_id, "b" * 64)
    contenedor.requisitos.decidir([decision], owner_id=OWNER_ADMINISTRACION)

    contenedor.requisitos.borrar_decisiones(licitacion_id, [decision.huella], owner_id=OWNER_ADMINISTRACION)

    contenedor.requisitos.decidir([decision], owner_id=OWNER_ADMINISTRACION)


def _trabajo(licitacion_id: UUID, etapa: Etapa) -> NuevoTrabajo:
    return NuevoTrabajo(
        tipo_propietario=TipoPropietario.administracion,
        owner_id=OwnerId(OWNER_ADMINISTRACION),
        ambito=Ambito.licitacion,
        ambito_id=licitacion_id,
        etapa=etapa,
        unidad_id=uuid4(),
    )


@pytest.mark.parametrize("estado", [EstadoTrabajo.hecho, EstadoTrabajo.fallido])
def test_el_cierre_sobre_una_publicada_queda_hecho_y_deja_el_evento(estado: EstadoTrabajo) -> None:
    exportador = InMemorySpanExporter()
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    contenedor = Contenedor.en_memoria(tracer_provider=proveedor)
    licitacion_id = _con_borrador(contenedor)
    trabajo_id = contenedor.trabajos.encolar(_trabajo(licitacion_id, Etapa.extraccion))
    trabajo = cola.reclamar(contenedor, {Etapa.extraccion})
    assert trabajo is not None
    assert publicar_en_almacen(contenedor, licitacion_id, AHORA)

    cierre = cola.cerrar(contenedor, trabajo, estado, "modelo:x" if estado is EstadoTrabajo.fallido else None)

    cerrado = contenedor.trabajos.obtener(trabajo_id)
    assert cerrado is not None
    assert (cierre, cerrado.estado, cerrado.causa_fallo) == (Cierre.descartado, EstadoTrabajo.hecho, None)
    (span,) = exportador.get_finished_spans()
    assert [(e.name, dict(e.attributes or {})) for e in span.events] == [
        ("secopilot.escritura_descartada", {"secopilot.causa": "licitacion_publicada"})
    ]


def test_el_cierre_sobre_un_borrador_sube_la_version() -> None:
    contenedor = Contenedor.en_memoria()
    licitacion_id = _con_borrador(contenedor)
    contenedor.trabajos.encolar(_trabajo(licitacion_id, Etapa.validacion))
    trabajo = cola.reclamar(contenedor, {Etapa.validacion})
    assert trabajo is not None

    assert cola.cerrar(contenedor, trabajo, EstadoTrabajo.hecho) is Cierre.escrito

    assert _version(contenedor, licitacion_id) == 1


@pytest.mark.parametrize("publicada", [True, False])
def test_una_validacion_sin_intentos_no_escribe_en_una_publicada(publicada: bool) -> None:
    reloj = Reloj()
    contenedor = Contenedor.en_memoria(reloj=reloj)
    licitacion_id = _con_borrador(contenedor)
    trabajo_id = contenedor.trabajos.encolar(_trabajo(licitacion_id, Etapa.validacion))
    assert cola.reclamar(contenedor, {Etapa.validacion}) is not None
    if publicada:
        assert publicar_en_almacen(contenedor, licitacion_id, AHORA)
    reloj.ahora += timedelta(seconds=1000)

    assert contenedor.trabajos.reencolar_vencidos(120, 1) == 1

    cerrado = contenedor.trabajos.obtener(trabajo_id)
    assert cerrado is not None
    assert cerrado.estado is (EstadoTrabajo.hecho if publicada else EstadoTrabajo.fallido)
    assert _version(contenedor, licitacion_id) == (0 if publicada else 1)
