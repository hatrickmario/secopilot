"""Retirar, reemplazar, reintentar y reconciliar (EBI-84): lo que la aceptación no mira."""

import io
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import Documento, DocumentoRetirado, RolDocumento, TipoContenido
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion, LicitacionPublicada
from secopilot.dominio.requisitos import huella_requisito
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario, Trabajo
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import (
    ArchivoSubido,
    adjuntar,
    listar_documentos,
    reemplazar_documento,
    retirar_documento,
)
from secopilot.servicios.precedencia import encolar_pendientes
from secopilot.servicios.publicacion import publicar_licitacion
from secopilot.servicios.trabajos import reintentar_trabajo
from secopilot.trabajos import cola
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.fabricas.zip import zip_sint

ADMIN = OWNER_ADMINISTRACION


def crear_borrador(contenedor: Contenedor, codigo: str = "SINT-OPERAR") -> UUID:
    ficha = FichaSecop(codigo, None, None, None, None, None, None, None, f"https://x/{codigo}")
    ahora = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
    licitacion = Licitacion(uuid4(), codigo, EstadoLicitacion.borrador, ficha, ahora, None)
    contenedor.licitaciones.crear(licitacion, owner_id=ADMIN)
    return licitacion.id


class _Montaje:
    def __init__(self, *etapas: str) -> None:
        self.contenedor = Contenedor.en_memoria(etapas=set(etapas or ("lectura",)))
        self.id = crear_borrador(self.contenedor)

    def adjuntar(self, nombre: str, contenido: bytes) -> UUID:
        archivo = ArchivoSubido(nombre, io.BytesIO(contenido))
        (guardado,) = adjuntar(self.contenedor, self.id, [archivo], owner_id=ADMIN).guardados
        return guardado.documento.id

    def retirar(self, documento_id: UUID) -> None:
        retirar_documento(self.contenedor, self.id, documento_id, owner_id=ADMIN)

    def trabajos(self) -> list[Trabajo]:
        return self.contenedor.trabajos.listar_ambito_global(Ambito.licitacion, self.id)

    def estado(self, documento_id: UUID) -> Any:
        documentos = listar_documentos(self.contenedor, self.id, owner_id=ADMIN)
        return next(x for x in documentos if x.documento.id == documento_id)

    def vigencia_retirada(self, documento_id: UUID) -> bool:
        documento = self.estado(documento_id).documento
        return isinstance(documento, Documento) and documento.retirado_en is not None

    def publicar(self) -> None:
        publicar_licitacion(self.contenedor, self.id, owner_id=ADMIN)

    def trabajo(self, etapa: Etapa, unidad_id: UUID) -> UUID:
        return self.contenedor.trabajos.encolar(
            NuevoTrabajo(
                tipo_propietario=TipoPropietario.administracion,
                owner_id=ADMIN,
                ambito=Ambito.licitacion,
                ambito_id=self.id,
                etapa=etapa,
                unidad_id=unidad_id,
            )
        )

    def fallar(self, etapa: Etapa) -> None:
        trabajo = self.contenedor.trabajos.reclamar({etapa})
        assert trabajo is not None
        assert trabajo.token_reclamo is not None
        self.contenedor.trabajos.cerrar(trabajo.id, trabajo.token_reclamo, EstadoTrabajo.fallido, "infraestructura:X")


def _pdf(texto: str = "SINT uno") -> bytes:
    return pliego_sint(1, texto)


def test_el_linaje_de_un_documento_sin_reemplazo_es_su_id_y_la_huella_no_cambia() -> None:
    documento = Documento(uuid4(), uuid4(), "SINT.pdf", "0" * 64, 1, None)  # type: ignore[arg-type]

    assert documento.linaje == documento.linaje_id == documento.id
    assert huella_requisito(documento.linaje, 1, "SINT") == huella_requisito(documento.id, 1, "SINT")


@pytest.mark.parametrize("etapa", [Etapa.lectura, Etapa.clasificacion])
def test_una_etapa_de_un_documento_retirado_borra_su_trabajo_sin_encadenar(etapa: Etapa) -> None:
    montaje = _Montaje("lectura", "clasificacion")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    if etapa is Etapa.clasificacion:
        drenar(montaje.contenedor, etapas={"lectura"})
    montaje.retirar(documento)

    drenar(montaje.contenedor)

    assert [t.etapa for t in montaje.trabajos()] == ([] if etapa is Etapa.lectura else [Etapa.lectura])


def test_la_validacion_de_un_documento_retirado_no_llama_al_modelo() -> None:
    montaje = _Montaje("lectura", "validacion")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)
    requisito_id = uuid4()
    original = montaje.contenedor.requisitos.obtener
    requisito = type("_R", (), {"documento_id": documento})()
    montaje.retirar(documento)
    montaje.trabajo(Etapa.validacion, requisito_id)

    with pytest.MonkeyPatch.context() as parche:
        parche.setattr(
            montaje.contenedor.requisitos,
            "obtener",
            lambda i, **kw: requisito if i == requisito_id else original(i, **kw),
        )
        drenar(montaje.contenedor)  # sin modelo: si llamara, el trabajo quedaría `fallido`

    assert [t.etapa for t in montaje.trabajos()] == [Etapa.lectura]


def test_un_zip_retirado_mientras_se_expande_no_crea_documentos(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    zip_id = montaje.adjuntar("SINT.zip", zip_sint({"SINT-a.pdf": _pdf()}))
    objetos = montaje.contenedor.objetos.claves()  # type: ignore[attr-defined]
    guardar = montaje.contenedor.objetos.guardar

    def guardar_y_retirar(*args: Any, **kwargs: Any) -> None:
        guardar(*args, **kwargs)
        montaje.retirar(zip_id)

    monkeypatch.setattr(montaje.contenedor.objetos, "guardar", guardar_y_retirar)

    drenar(montaje.contenedor)

    assert [x.documento.id for x in listar_documentos(montaje.contenedor, montaje.id, owner_id=ADMIN)] == [zip_id]
    assert montaje.contenedor.objetos.claves() == objetos  # type: ignore[attr-defined]
    assert montaje.trabajos() == []


def test_los_trabajos_de_un_zip_retirado_no_impiden_publicar() -> None:
    montaje = _Montaje()
    montaje.adjuntar("SINT.pdf", _pdf("SINT otro"))
    drenar(montaje.contenedor)
    zip_id = montaje.adjuntar("SINT.zip", zip_sint({"SINT-a.pdf": _pdf()}))
    montaje.retirar(zip_id)

    montaje.publicar()


def test_retirar_un_zip_lo_devuelve_retirado() -> None:
    montaje = _Montaje()
    zip_id = montaje.adjuntar("SINT.zip", zip_sint({"SINT-a.pdf": _pdf()}))

    x = retirar_documento(montaje.contenedor, montaje.id, zip_id, owner_id=ADMIN)

    assert x.documento.tipo_contenido is TipoContenido.zip
    assert isinstance(x.documento, Documento)
    assert x.documento.retirado_en is not None


def test_subir_otra_vez_un_archivo_retirado_no_lo_vuelve_a_leer() -> None:
    montaje = _Montaje()
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    montaje.retirar(documento)
    drenar(montaje.contenedor)

    resultado = adjuntar(
        montaje.contenedor, montaje.id, [ArchivoSubido("SINT.pdf", io.BytesIO(_pdf()))], owner_id=ADMIN
    )

    assert [x.causa.value for x in resultado.rechazados] == ["duplicado"]
    assert montaje.trabajos() == []


@pytest.mark.parametrize("repetido", [False, True])
def test_la_cache_de_ocr_se_purga_si_ningun_documento_sin_retirar_tiene_la_huella(repetido: bool) -> None:
    montaje = _Montaje()
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    huella = montaje.estado(documento).documento.huella_sha256
    if repetido:  # el mismo archivo en otra licitación del mismo propietario
        otra = crear_borrador(montaje.contenedor, "SINT-OTRA")
        adjuntar(montaje.contenedor, otra, [ArchivoSubido("SINT.pdf", io.BytesIO(_pdf()))], owner_id=ADMIN)
    ocr, empresa = montaje.contenedor.ocr, OwnerId(uuid4())
    for propietario in (ADMIN, empresa):
        ocr.guardar_cache(huella, "v", 1, {"SINT": 1}, owner_id=propietario)

    montaje.retirar(documento)

    assert (ocr.cache(huella, "v", 1, owner_id=ADMIN) is not None) is repetido
    assert ocr.cache(huella, "v", 1, owner_id=empresa) is not None


def test_un_fallo_al_purgar_no_deshace_la_retirada(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    monkeypatch.setattr(montaje.contenedor.ocr, "purgar_cache", None)

    montaje.retirar(documento)

    assert montaje.vigencia_retirada(documento)


def test_el_trabajo_fallido_es_el_que_explica_el_estado() -> None:
    montaje = _Montaje("lectura", "clasificacion", "extraccion")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor, etapas={"lectura"})
    montaje.fallar(Etapa.clasificacion)
    assert montaje.estado(documento).trabajo_fallido_id == montaje.trabajos()[1].id

    montaje.contenedor.documentos.corregir(
        documento, {"rol": RolDocumento.otro}, licitacion_id=montaje.id, owner_id=ADMIN
    )
    encolar_pendientes(montaje.contenedor, montaje.id, owner_id=ADMIN)

    assert montaje.estado(documento).trabajo_fallido_id is None


def test_no_se_reintenta_el_trabajo_de_un_documento_retirado() -> None:
    montaje = _Montaje()
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    montaje.fallar(Etapa.lectura)
    trabajo_id = montaje.trabajos()[0].id
    montaje.retirar(documento)

    with pytest.raises(DocumentoRetirado):
        reintentar_trabajo(montaje.contenedor, montaje.id, trabajo_id, owner_id=ADMIN)

    assert montaje.estado(documento).trabajo_fallido_id is None


def test_la_reconciliacion_sigue_tras_un_fallo_y_no_toca_una_publicada(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    montaje.adjuntar("SINT.pdf", _pdf())
    montaje.contenedor.trabajos._trabajos.clear()  # type: ignore[attr-defined]
    montaje.contenedor.trabajos._por_huella.clear()  # type: ignore[attr-defined]

    with pytest.MonkeyPatch.context() as parche:
        parche.setattr(montaje.contenedor.trabajos, "encolar", None)
        assert cola.reconciliar_documentos_sin_trabajo(montaje.contenedor) == 0

    # publicada entre la lista y la escritura
    original = montaje.contenedor.licitaciones.anotar_cambio
    licitacion = montaje.contenedor.licitaciones.obtener(montaje.id, owner_id=ADMIN)
    assert licitacion is not None

    def publicar_antes(*args: Any, **kwargs: Any) -> bool:
        montaje.contenedor.licitaciones.publicar(
            montaje.id,
            owner_id=ADMIN,
            publicada_en=montaje.contenedor.reloj(),
            version_cambios=licitacion.version_cambios,
        )
        return original(*args, **kwargs)

    monkeypatch.setattr(montaje.contenedor.licitaciones, "anotar_cambio", publicar_antes)
    assert cola.reconciliar_documentos_sin_trabajo(montaje.contenedor) == 0
    publicada = montaje.contenedor.licitaciones.obtener(montaje.id, owner_id=ADMIN)
    assert publicada is not None
    assert publicada.estado is EstadoLicitacion.publicada
    assert cola.reconciliar_documentos_sin_trabajo(montaje.contenedor) == 0


def test_reemplazar_en_una_publicada_no_deja_nada() -> None:
    montaje = _Montaje()
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)
    montaje.publicar()

    with pytest.raises(LicitacionPublicada):
        reemplazar_documento(
            montaje.contenedor,
            montaje.id,
            documento,
            ArchivoSubido("SINT2.pdf", io.BytesIO(_pdf("SINT dos"))),
            owner_id=ADMIN,
        )
