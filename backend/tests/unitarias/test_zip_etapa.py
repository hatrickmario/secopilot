"""La etapa `lectura` de un ZIP y su cierre en el contenedor en memoria: publicada, retirado, duplicado y fallos."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any, BinaryIO
from uuid import UUID, uuid4

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import Causa, RechazadoZip, clave_objeto
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.dominio.publicacion import CondicionPublicacion, condiciones_incumplidas
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario, Trabajo
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, adjuntar, listar_documentos
from secopilot.servicios.lectura import etapa_lectura
from secopilot.servicios.memoria import AlmacenObjetosMemoria
from secopilot.servicios.publicacion import PublicacionNoPermitida, publicar_licitacion
from secopilot.servicios.repositorio import cargar
from secopilot.servicios.repositorio import listar_documentos as listar_repositorio
from secopilot.trabajos.cola import reencolar_vencidos
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.fabricas.zip import zip_corrupto, zip_sint

AHORA = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
EMPRESA = OwnerId(uuid4())
PDF = {f"SINT-{n}.pdf": pliego_sint(1, f"SINT etapa {n}") for n in ("uno", "dos")}


def _borrador(contenedor: Contenedor) -> UUID:
    ficha = FichaSecop("SINT-ZIP", None, None, None, None, None, None, None, "https://x/zip")
    licitacion = Licitacion(uuid4(), "SINT-ZIP", EstadoLicitacion.borrador, ficha, AHORA, None)
    contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    return licitacion.id


def _adjuntar(contenedor: Contenedor, licitacion_id: UUID, nombre: str, contenido: bytes) -> UUID:
    resultado = adjuntar(
        contenedor, licitacion_id, [ArchivoSubido(nombre, BytesIO(contenido))], owner_id=OWNER_ADMINISTRACION
    )
    return resultado.guardados[0].documento.id


def _antes_del_cierre(contenedor: Contenedor, accion: Callable[[], object]) -> None:
    """Ejecuta `accion` entre la expansión del ZIP y el cierre de su trabajo."""
    hecho: list[bool] = []

    def etapa(contexto: Any, trabajo: Trabajo) -> Any:
        resultado = etapa_lectura(contexto, trabajo)
        if not hecho:
            hecho.append(True)
            accion()
        return resultado

    contenedor.etapas.registrar(Etapa.lectura, etapa)


def _trabajos(contenedor: Contenedor, licitacion_id: UUID) -> list[Trabajo]:
    return contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)


def _claves(contenedor: Contenedor) -> set[str]:
    assert isinstance(contenedor.objetos, AlmacenObjetosMemoria)
    return contenedor.objetos.claves()


def test_publicada_durante_la_expansion_queda_hecho_sin_escribir_y_sin_objetos() -> None:
    exportador = InMemorySpanExporter()
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    contenedor = Contenedor.en_memoria(etapas={"lectura"}, tracer_provider=proveedor)
    licitacion_id = _borrador(contenedor)
    zip_id = _adjuntar(contenedor, licitacion_id, "SINT-a.zip", zip_sint(PDF))

    def publicar() -> None:
        borrador = contenedor.licitaciones.obtener(licitacion_id, owner_id=OWNER_ADMINISTRACION)
        assert borrador is not None
        contenedor.licitaciones.publicar(
            licitacion_id,
            owner_id=OWNER_ADMINISTRACION,
            publicada_en=AHORA,
            version_cambios=borrador.version_cambios,
        )

    _antes_del_cierre(contenedor, publicar)
    assert drenar(contenedor) == 1, "no se encola la lectura de ningún archivo"

    assert [(t.estado, t.causa_fallo) for t in _trabajos(contenedor, licitacion_id)] == [(EstadoTrabajo.hecho, None)]
    documentos = contenedor.documentos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert [d.id for d in documentos] == [zip_id]
    assert contenedor.documentos.rechazados(licitacion_id, owner_id=OWNER_ADMINISTRACION) == {}
    assert _claves(contenedor) == {clave_objeto(licitacion_id, zip_id)}
    eventos = [e.name for s in exportador.get_finished_spans() for e in s.events]
    assert "secopilot.escritura_descartada" in eventos


def test_un_zip_retirado_durante_la_expansion_falla_sin_dejar_nada() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _borrador(contenedor)
    zip_id = _adjuntar(contenedor, licitacion_id, "SINT-a.zip", zip_sint(PDF))
    _antes_del_cierre(
        contenedor,
        lambda: contenedor.documentos.eliminar(zip_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION),
    )

    drenar(contenedor)

    (trabajo,) = _trabajos(contenedor, licitacion_id)
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "lectura:documento_retirado")
    assert contenedor.documentos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION) == []
    assert _claves(contenedor) == {clave_objeto(licitacion_id, zip_id)}, "solo el original del ZIP retirado"


def test_un_duplicado_que_llega_entre_la_expansion_y_el_cierre_es_un_rechazo() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _borrador(contenedor)
    zip_id = _adjuntar(contenedor, licitacion_id, "SINT-a.zip", zip_sint(PDF))
    suelto: list[UUID] = []
    _antes_del_cierre(
        contenedor,
        lambda: suelto.append(_adjuntar(contenedor, licitacion_id, "SINT-suelto.pdf", PDF["SINT-uno.pdf"])),
    )

    drenar(contenedor)

    documentos = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert sorted(d.documento.nombre for d in documentos) == [
        "SINT-a.zip",
        "SINT-a.zip/SINT-dos.pdf",
        "SINT-suelto.pdf",
    ]
    (el_zip,) = [d for d in documentos if d.documento.id == zip_id]
    assert el_zip.rechazados is not None
    assert [(r.ruta_interna, r.causa, r.existente_id) for r in el_zip.rechazados] == [
        ("SINT-uno.pdf", Causa.duplicado, suelto[0])
    ]
    assert all(t.estado is EstadoTrabajo.hecho for t in _trabajos(contenedor, licitacion_id))
    assert len(_trabajos(contenedor, licitacion_id)) == 3, "el duplicado no deja trabajo"
    assert len(_claves(contenedor)) == 3, "el objeto del duplicado se borra"


def test_en_el_repositorio_el_duplicado_del_cierre_tambien_es_un_rechazo() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    cargar(contenedor, [ArchivoSubido("SINT-a.zip", BytesIO(zip_sint(PDF)))], owner_id=EMPRESA)
    _antes_del_cierre(
        contenedor,
        lambda: cargar(contenedor, [ArchivoSubido("SINT-suelto.pdf", BytesIO(PDF["SINT-dos.pdf"]))], owner_id=EMPRESA),
    )

    drenar(contenedor)

    documentos = listar_repositorio(contenedor, owner_id=EMPRESA)
    (el_zip,) = [d for d in documentos if d.documento.nombre == "SINT-a.zip"]
    assert el_zip.rechazados is not None
    assert [(r.ruta_interna, r.causa) for r in el_zip.rechazados] == [("SINT-dos.pdf", Causa.duplicado)]
    assert len(documentos) == 3


class _ObjetosQueFallan(AlmacenObjetosMemoria):
    """Falla una vez en la subida número `fallar_en` (contando desde que se activa)."""

    def __init__(self) -> None:
        super().__init__()
        self.fallar_en = 0

    def guardar(self, clave: str, contenido: BinaryIO, *, owner_id: OwnerId) -> None:
        self.fallar_en -= 1
        super().guardar(clave, contenido, owner_id=owner_id)
        if self.fallar_en == 0:
            raise RuntimeError("SINT fallo de S3")


def test_una_subida_a_medias_borra_lo_subido_y_el_reintento_no_duplica() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    objetos = _ObjetosQueFallan()
    contenedor.objetos = objetos
    licitacion_id = _borrador(contenedor)
    contenido = zip_sint({**PDF, "SINT-x.rar": b"SINT"})
    _adjuntar(contenedor, licitacion_id, "SINT-a.zip", contenido)
    objetos.fallar_en = 2  # la segunda de las subidas de la expansión, ya escrito el objeto

    drenar(contenedor)

    documentos = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert len(documentos) == 3
    (el_zip,) = [d for d in documentos if d.documento.nombre == "SINT-a.zip"]
    assert el_zip.rechazados is not None
    assert len(el_zip.rechazados) == 1
    assert len(_claves(contenedor)) == 3


def test_si_el_cierre_falla_se_borran_los_objetos_subidos(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _borrador(contenedor)
    zip_id = _adjuntar(contenedor, licitacion_id, "SINT-a.zip", zip_sint(PDF))

    def cerrar(*_: object) -> None:
        raise RuntimeError("SINT base caída")

    monkeypatch.setattr(contenedor.trabajos, "cerrar", cerrar)
    with pytest.raises(RuntimeError):
        drenar(contenedor)

    assert _claves(contenedor) == {clave_objeto(licitacion_id, zip_id)}


def test_un_zip_sin_documentos_no_permite_publicar() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _borrador(contenedor)
    _adjuntar(contenedor, licitacion_id, "SINT-a.zip", zip_sint({"SINT-x.rar": b"SINT"}))
    drenar(contenedor)

    with pytest.raises(PublicacionNoPermitida) as error:
        publicar_licitacion(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)

    assert error.value.condiciones == [CondicionPublicacion.sin_documentos_vigentes]


def test_un_zip_sin_expandir_sigue_en_proceso_y_no_cuenta_como_vigente() -> None:
    contenedor_zip = uuid4()

    assert condiciones_incumplidas([], [], hay_pendientes=False, contenedores=[contenedor_zip]) == [
        CondicionPublicacion.sin_documentos_vigentes,
        CondicionPublicacion.documentos_en_proceso,
    ]


def test_el_tipo_de_propietario_de_los_hijos_es_el_del_zip() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    cargar(contenedor, [ArchivoSubido("SINT-a.zip", BytesIO(zip_sint(PDF)))], owner_id=EMPRESA)
    drenar(contenedor)

    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.repositorio, EMPRESA)
    assert {t.tipo_propietario for t in trabajos} == {TipoPropietario.empresa}
    assert {t.version_ambito for t in trabajos} == {1}
    assert len(trabajos) == 3


@pytest.mark.parametrize("falla", ["listar", "eliminar"])
def test_si_la_limpieza_falla_el_cierre_sigue_en_pie(falla: str, monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _borrador(contenedor)
    zip_id = _adjuntar(contenedor, licitacion_id, "SINT-a.zip", zip_sint(PDF))

    def romper(*_: object, **__: object) -> None:
        raise RuntimeError("SINT caído")

    def retirar_y_romper() -> None:
        contenedor.documentos.eliminar(zip_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)
        if falla == "listar":
            monkeypatch.setattr(contenedor.documentos, "listar", romper)
        else:
            monkeypatch.setattr(contenedor.objetos, "eliminar", romper)

    _antes_del_cierre(contenedor, retirar_y_romper)

    assert drenar(contenedor) == 1
    (trabajo,) = _trabajos(contenedor, licitacion_id)
    assert trabajo.estado is EstadoTrabajo.fallido
    assert len(_claves(contenedor)) == 3, "quedan huérfanos, registrados en el log"


def test_un_worker_vencido_que_cierra_tarde_no_escribe_ni_deja_objetos() -> None:
    reloj = [AHORA]
    contenedor = Contenedor.en_memoria(etapas={"lectura"}, reloj=lambda: reloj[0])
    licitacion_id = _borrador(contenedor)
    _adjuntar(contenedor, licitacion_id, "SINT-a.zip", zip_sint(PDF))

    def otro_worker_lo_adelanta() -> None:
        reloj[0] = AHORA + timedelta(seconds=contenedor.umbrales.latido_vencimiento_s + 1)
        assert reencolar_vencidos(contenedor) == 1
        drenar(contenedor)

    _antes_del_cierre(contenedor, otro_worker_lo_adelanta)
    drenar(contenedor)

    documentos = contenedor.documentos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert len(documentos) == 3
    assert _claves(contenedor) == {clave_objeto(licitacion_id, d.id) for d in documentos}, "los del lento se borran"
    assert contenedor.documentos.rechazados(licitacion_id, owner_id=OWNER_ADMINISTRACION) == {}
    assert len(_trabajos(contenedor, licitacion_id)) == 3


def test_un_archivo_que_ya_estaba_dice_su_id() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _borrador(contenedor)
    suelto = _adjuntar(contenedor, licitacion_id, "SINT-suelto.pdf", PDF["SINT-uno.pdf"])
    zip_id = _adjuntar(contenedor, licitacion_id, "SINT-a.zip", zip_sint(PDF))

    drenar(contenedor)

    rechazos = contenedor.documentos.rechazados(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert rechazos == {zip_id: [RechazadoZip("SINT-uno.pdf", Causa.duplicado, suelto)]}


def test_un_zip_en_error_de_lectura_no_impide_publicar() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _borrador(contenedor)
    _adjuntar(contenedor, licitacion_id, "SINT-a.pdf", PDF["SINT-uno.pdf"])
    _adjuntar(contenedor, licitacion_id, "SINT-roto.zip", zip_corrupto())
    drenar(contenedor)

    estados = {t.estado for t in _trabajos(contenedor, licitacion_id)}
    publicada = publicar_licitacion(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)

    assert estados == {EstadoTrabajo.hecho, EstadoTrabajo.fallido}
    assert publicada.estado is EstadoLicitacion.publicada
