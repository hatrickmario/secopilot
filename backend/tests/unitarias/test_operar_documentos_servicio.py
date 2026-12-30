"""Retirar, reemplazar, reintentar y reconciliar (EBI-84): lo que la aceptación no mira."""

import io
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import OperationalError

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import (
    Documento,
    DocumentoRetirado,
    ResultadoClasificacion,
    RolDocumento,
    TipoContenido,
    VersionDocumento,
    Vigencia,
)
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion, LicitacionPublicada
from secopilot.dominio.publicacion import CondicionPublicacion
from secopilot.dominio.requisitos import EtapaOmitida, huella_requisito
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario, Trabajo
from secopilot.dominio.zip import hijos_recuperables
from secopilot.persistencia.documentos import DocumentoRepositorio
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from secopilot.servicios import documentos as servicio_documentos
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import (
    ArchivoSubido,
    adjuntar,
    corregir_documento,
    listar_documentos,
    reemplazar_documento,
    retirar_documento,
)
from secopilot.servicios.precedencia import encolar_pendientes
from secopilot.servicios.publicacion import PublicacionNoPermitida, publicar_licitacion
from secopilot.servicios.trabajos import reintentar_trabajo
from secopilot.trabajos import cola
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.fabricas.zip import zip_sint
from tests.unitarias.test_persistencia_trabajos import _FabricaQueFalla, _interbloqueo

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


def _reemplazar(montaje: _Montaje, documento_id: UUID, nombre: str, contenido: bytes) -> UUID:
    archivo = ArchivoSubido(nombre, io.BytesIO(contenido))
    return reemplazar_documento(montaje.contenedor, montaje.id, documento_id, archivo, owner_id=ADMIN).documento.id


def _hijo_de(montaje: _Montaje, zip_id: UUID, ruta: str) -> Documento:
    documentos = montaje.contenedor.documentos.listar(montaje.id, owner_id=ADMIN)
    return next(d for d in documentos if d.origen_zip_id == zip_id and d.ruta_interna == ruta)


def _zip(**archivos: str) -> bytes:
    return zip_sint({f"SINT-{n}.pdf": _pdf(f"SINT {t}") for n, t in archivos.items()})


def _quitar_trabajos(montaje: _Montaje, unidad_id: UUID) -> None:
    """Como las etapas omitidas de un documento retirado: sus filas desaparecen."""
    almacen: Any = montaje.contenedor.trabajos
    for trabajo in [t for t in montaje.trabajos() if t.unidad_id == unidad_id]:
        del almacen._trabajos[trabajo.id]
        del almacen._por_huella[trabajo.huella_trabajo]


def _etapas_de(montaje: _Montaje, unidad_id: UUID) -> list[tuple[Etapa, EstadoTrabajo]]:
    return [(t.etapa, t.estado) for t in montaje.trabajos() if t.unidad_id == unidad_id]


@pytest.mark.parametrize("omitida", [Etapa.lectura, Etapa.clasificacion])
def test_el_hijo_recuperado_por_un_zip_vuelve_a_pedir_lo_que_se_omitio(omitida: Etapa) -> None:
    montaje = _Montaje("lectura", "clasificacion")
    v1 = montaje.adjuntar("SINT-v1.zip", _zip(a="a", b="b"))
    drenar(montaje.contenedor, etapas={"lectura"})
    hijo = _hijo_de(montaje, v1, "SINT-a.pdf")
    v2 = _reemplazar(montaje, v1, "SINT-v2.zip", _zip(a="a", b="c"))
    if omitida is Etapa.lectura:
        _quitar_trabajos(montaje, hijo.id)
    else:
        drenar(montaje.contenedor, etapas={"clasificacion"})  # las del ZIP retirado se omiten
        assert _etapas_de(montaje, hijo.id) == [(Etapa.lectura, EstadoTrabajo.hecho)]

    drenar(montaje.contenedor, etapas={"lectura"})

    assert _hijo_de(montaje, v2, "SINT-a.pdf").id == hijo.id
    esperadas = [(Etapa.lectura, EstadoTrabajo.hecho), (Etapa.clasificacion, EstadoTrabajo.pendiente)]
    assert _etapas_de(montaje, hijo.id) == esperadas


def test_el_hijo_recuperado_vuelve_a_pedir_la_validacion_que_falta(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje("lectura", "validacion")
    v1 = montaje.adjuntar("SINT-v1.zip", _zip(a="a"))
    drenar(montaje.contenedor)
    hijo = _hijo_de(montaje, v1, "SINT-a.pdf")
    sin_validar, validado = uuid4(), uuid4()
    requisitos = [
        type(
            "_X",
            (),
            {
                "requisito": type(
                    "_R", (), {"id": i, "documento_id": hijo.id, "estado_revision": e, "revision_extraccion": 1}
                )()
            },
        )()
        for i, e in ((sin_validar, None), (validado, "SINT"))
    ]
    _reemplazar(montaje, v1, "SINT-v2.zip", _zip(a="a", b="b"))
    monkeypatch.setattr(montaje.contenedor.requisitos, "listar", lambda *a, **kw: (requisitos, 2))

    drenar(montaje.contenedor, etapas={"lectura"})

    assert _etapas_de(montaje, sin_validar) == [(Etapa.validacion, EstadoTrabajo.pendiente)]
    assert _etapas_de(montaje, validado) == []


def test_un_zip_anidado_recupera_sus_hijos_aunque_el_intermedio_no_se_haya_expandido() -> None:
    montaje = _Montaje()
    anidado = zip_sint({"SINT-dentro.zip": _zip(a="a")})
    v1 = montaje.adjuntar("SINT-v1.zip", anidado)
    drenar(montaje.contenedor)
    hijo = _hijo_de(montaje, v1, "SINT-dentro.zip/SINT-a.pdf")
    v2 = _reemplazar(montaje, v1, "SINT-v2.zip", _zip(z="z"))
    v3 = _reemplazar(montaje, v2, "SINT-v3.zip", zip_sint({"SINT-dentro.zip": _zip(a="a", b="b")}))

    drenar(montaje.contenedor)

    recuperado = _hijo_de(montaje, v3, "SINT-dentro.zip/SINT-a.pdf")
    assert (recuperado.id, recuperado.retirado_en) == (hijo.id, None)
    assert recuperado.nombre == "SINT-v3.zip/SINT-dentro.zip/SINT-a.pdf"


def test_si_no_se_puede_deshacer_el_reemplazo_el_objeto_se_queda_y_la_reconciliacion_lo_lee(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    montaje = _Montaje()
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)

    def fallar(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("SINT")

    with pytest.MonkeyPatch.context() as parche:
        parche.setattr(montaje.contenedor.trabajos, "encolar", fallar)
        parche.setattr(montaje.contenedor.documentos, "deshacer_reemplazo", fallar)
        with pytest.raises(RuntimeError):
            _reemplazar(montaje, documento, "SINT2.pdf", _pdf("SINT dos"))
    (nuevo,) = [d for d in montaje.contenedor.documentos.listar(montaje.id, owner_id=ADMIN) if d.id != documento]

    cola.reconciliar_documentos_sin_trabajo(montaje.contenedor)
    drenar(montaje.contenedor)

    assert montaje.estado(nuevo.id).estado.value == "procesado"


def test_un_reemplazo_del_sistema_sin_clasificar_impide_publicar_aunque_herede_la_vigencia() -> None:
    montaje = _Montaje("lectura", "clasificacion")
    proyecto = montaje.adjuntar("SINT-p.pdf", _pdf("SINT p"))
    definitivo = montaje.adjuntar("SINT-d.pdf", _pdf("SINT d"))
    drenar(montaje.contenedor, etapas={"lectura"})
    almacen: Any = montaje.contenedor.trabajos
    for documento, version in ((proyecto, VersionDocumento.proyecto), (definitivo, VersionDocumento.definitivo)):
        montaje.contenedor.documentos.escribir_clasificacion(  # type: ignore[attr-defined]
            ResultadoClasificacion(
                TipoPropietario.administracion, ADMIN, montaje.id, documento, RolDocumento.pliego, version, ()
            )
        )
        trabajo = almacen.reclamar({Etapa.clasificacion})
        almacen.cerrar(trabajo.id, trabajo.token_reclamo, EstadoTrabajo.hecho)
    nuevo = _reemplazar(montaje, proyecto, "SINT-p2.pdf", _pdf("SINT p2"))
    drenar(montaje.contenedor, etapas={"lectura"})
    montaje.fallar(Etapa.clasificacion)

    assert montaje.estado(nuevo).estado.value == "sin_clasificar"
    with pytest.raises(PublicacionNoPermitida) as error:
        montaje.publicar()
    assert CondicionPublicacion.documentos_sin_clasificar in error.value.condiciones


@pytest.mark.parametrize("operacion", ["retirar", "reemplazar"])
def test_un_fallo_despues_de_confirmar_no_sale_como_error(operacion: str, monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)

    def fallar(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("SINT")

    monkeypatch.setattr(servicio_documentos, "encolar_pendientes", fallar)

    if operacion == "retirar":
        montaje.retirar(documento)
    else:
        _reemplazar(montaje, documento, "SINT2.pdf", _pdf("SINT dos"))

    assert montaje.vigencia_retirada(documento)


@pytest.mark.parametrize("intermedio", [{"a": "a"}, {"z": "z"}])
def test_un_zip_recupera_lo_retirado_por_cualquier_reemplazo_de_su_cadena(intermedio: dict[str, str]) -> None:
    montaje = _Montaje()
    v1 = montaje.adjuntar("SINT-v1.zip", _zip(a="a", b="b"))
    drenar(montaje.contenedor)
    b = _hijo_de(montaje, v1, "SINT-b.pdf")
    v2 = _reemplazar(montaje, v1, "SINT-v2.zip", _zip(**intermedio))
    drenar(montaje.contenedor)

    v3 = _reemplazar(montaje, v2, "SINT-v3.zip", _zip(a="a", b="b", c="c"))
    drenar(montaje.contenedor)

    recuperado = _hijo_de(montaje, v3, "SINT-b.pdf")
    assert (recuperado.id, recuperado.retirado_en) == (b.id, None)
    assert not montaje.estado(v3).rechazados


@pytest.mark.parametrize("saltos", [1, 2])
def test_un_zip_recupera_el_archivo_suelto_que_reemplaza(saltos: int) -> None:
    montaje = _Montaje()
    suelto = montaje.adjuntar("SINT-a.pdf", _pdf("SINT a"))
    drenar(montaje.contenedor)
    anterior = suelto
    if saltos == 2:
        anterior = _reemplazar(montaje, suelto, "SINT-otro.pdf", _pdf("SINT otro"))
        drenar(montaje.contenedor)

    zip_id = _reemplazar(montaje, anterior, "SINT.zip", _zip(a="a"))
    drenar(montaje.contenedor)

    recuperado = _hijo_de(montaje, zip_id, "SINT-a.pdf")
    assert (recuperado.id, recuperado.retirado_en, recuperado.reemplazado_por) == (suelto, None, None)
    assert not montaje.estado(zip_id).rechazados
    zip_adjunto = montaje.estado(zip_id).documento
    assert isinstance(zip_adjunto, Documento)
    assert zip_adjunto.reemplaza_a == anterior

    # reemplazado el ZIP, el archivo recuperado y retirado a mano no vuelve
    montaje.retirar(suelto)
    v2 = _reemplazar(montaje, zip_id, "SINT2.zip", _zip(a="a", z="z"))
    drenar(montaje.contenedor)
    assert [x.causa.value for x in montaje.estado(v2).rechazados] == ["duplicado"]


def test_la_cadena_de_reemplazos_con_un_ciclo_no_se_recorre_sin_fin() -> None:
    uno, dos = uuid4(), uuid4()

    def zip_de(documento_id: UUID, anterior: UUID) -> Documento:
        return Documento(
            documento_id,
            uuid4(),
            "SINT.zip",
            "0" * 64,
            1,
            datetime(2026, 12, 30, tzinfo=UTC),
            tipo_contenido=TipoContenido.zip,
            reemplaza_a=anterior,
        )

    a, b = zip_de(uno, dos), zip_de(dos, uno)

    assert hijos_recuperables(a, [a, b]) == {}


def _reemplazo_de_proyecto(*etapas: str) -> tuple[_Montaje, UUID]:
    """Un proyecto ya clasificado, con su definitivo, reemplazado; el nuevo nace `sustituido` y sin procesar."""
    montaje = _Montaje(*(etapas or ("lectura", "clasificacion")))
    proyecto = montaje.adjuntar("SINT-p.pdf", _pdf("SINT p"))
    definitivo = montaje.adjuntar("SINT-d.pdf", _pdf("SINT d"))
    drenar(montaje.contenedor, etapas={"lectura"})
    almacen: Any = montaje.contenedor.trabajos
    for documento, version in ((proyecto, VersionDocumento.proyecto), (definitivo, VersionDocumento.definitivo)):
        montaje.contenedor.documentos.escribir_clasificacion(  # type: ignore[attr-defined]
            ResultadoClasificacion(
                TipoPropietario.administracion, ADMIN, montaje.id, documento, RolDocumento.pliego, version, ()
            )
        )
    while trabajo := almacen.reclamar({Etapa.clasificacion}):
        almacen.cerrar(trabajo.id, trabajo.token_reclamo, EstadoTrabajo.hecho)
    return montaje, _reemplazar(montaje, proyecto, "SINT-p2.pdf", _pdf("SINT p2"))


def _condiciones(montaje: _Montaje) -> list[CondicionPublicacion]:
    with pytest.raises(PublicacionNoPermitida) as error:
        montaje.publicar()
    return error.value.condiciones


@pytest.mark.parametrize("momento", ["sin_leer", "leido", "clasificando", "sin_trabajo"])
def test_un_reemplazo_sin_terminar_de_clasificar_sigue_en_proceso(momento: str) -> None:
    montaje, nuevo = _reemplazo_de_proyecto()
    if momento != "sin_leer":
        drenar(montaje.contenedor, etapas={"lectura"})
    if momento == "clasificando":
        assert montaje.contenedor.trabajos.reclamar({Etapa.clasificacion}) is not None
    if momento == "sin_trabajo":
        _quitar_trabajos(montaje, nuevo)

    assert _condiciones(montaje) == [CondicionPublicacion.documentos_en_proceso]


@pytest.mark.parametrize("salida", ["retirar", "rol", "vigencia"])
def test_retirar_o_corregir_el_reemplazo_sin_clasificar_permite_publicar(salida: str) -> None:
    # con la corrección del rol, el fallo de la clasificación deja de contar cuando se pide su extracción
    montaje, nuevo = _reemplazo_de_proyecto(*(("lectura", "clasificacion", "extraccion") if salida == "rol" else ()))
    drenar(montaje.contenedor, etapas={"lectura"})
    montaje.fallar(Etapa.clasificacion)
    assert CondicionPublicacion.documentos_sin_clasificar in _condiciones(montaje)

    if salida == "retirar":
        montaje.retirar(nuevo)
    elif salida == "vigencia":
        corregir_documento(montaje.contenedor, montaje.id, nuevo, {"vigencia": Vigencia.sustituido}, owner_id=ADMIN)
    else:
        corregir_documento(montaje.contenedor, montaje.id, nuevo, {"rol": RolDocumento.otro}, owner_id=ADMIN)
        drenar(montaje.contenedor, etapas={"extraccion"})  # sin modelo: fallan, y eso no impide publicar

    montaje.publicar()


def test_un_reemplazo_cuya_lectura_fallo_no_impide_publicar_como_cualquier_documento() -> None:
    montaje, _ = _reemplazo_de_proyecto()
    montaje.fallar(Etapa.lectura)

    montaje.publicar()


def test_sin_la_clasificacion_activa_un_reemplazo_no_impide_publicar() -> None:
    montaje = _Montaje()
    documento = montaje.adjuntar("SINT.pdf", _pdf("SINT p"))
    drenar(montaje.contenedor)
    montaje.contenedor.documentos.escribir_clasificacion(  # type: ignore[attr-defined]
        ResultadoClasificacion(
            TipoPropietario.administracion,
            ADMIN,
            montaje.id,
            documento,
            RolDocumento.pliego,
            VersionDocumento.definitivo,
            (),
        )
    )
    _reemplazar(montaje, documento, "SINT2.pdf", _pdf("SINT dos"))
    drenar(montaje.contenedor)

    montaje.publicar()


@pytest.mark.parametrize("recuperado", [True, False])
def test_una_etapa_omitida_de_un_documento_recuperado_queda_pendiente(recuperado: bool) -> None:
    montaje = _Montaje()
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    trabajo = montaje.contenedor.trabajos.reclamar({Etapa.lectura})
    assert trabajo is not None
    assert trabajo.token_reclamo is not None
    if not recuperado:
        montaje.retirar(documento)
    omitida = EtapaOmitida(TipoPropietario.administracion, ADMIN, montaje.id, documento)

    cola.cerrar(montaje.contenedor, trabajo, EstadoTrabajo.hecho, resultado=omitida)

    quedan = [(t.id, t.estado, t.intentos, t.token_reclamo) for t in montaje.trabajos()]
    assert quedan == ([(trabajo.id, EstadoTrabajo.pendiente, 0, None)] if recuperado else [])


@pytest.mark.parametrize("operacion", ["retirar", "reemplazar", "reabrir"])
@pytest.mark.parametrize("fallos", [2, 99])
def test_las_escrituras_repiten_la_transaccion_ante_un_interbloqueo(operacion: str, fallos: int) -> None:
    class _Llego(Exception):
        pass

    class _Sesion:
        def execute(self, consulta: Any) -> Any:
            raise _Llego

    fabrica: Any = _FabricaQueFalla(_Sesion(), fallos=fallos, error=_interbloqueo())
    documentos = DocumentoRepositorio(fabrica, esperar=lambda _: None)
    almacen = AlmacenTrabajosSql(fabrica, lambda: datetime(2026, 12, 30, tzinfo=UTC), esperar=lambda _: None)
    ahora = datetime(2026, 12, 30, tzinfo=UTC)
    nuevo = Documento(uuid4(), uuid4(), "SINT.pdf", "0" * 64, 1, ahora, reemplaza_a=uuid4())
    llamadas: dict[str, Callable[[], object]] = {
        "retirar": lambda: documentos.retirar(uuid4(), licitacion_id=uuid4(), owner_id=ADMIN, retirado_en=ahora),
        "reemplazar": lambda: documentos.reemplazar(nuevo, owner_id=ADMIN, retirado_en=ahora),
        "reabrir": lambda: almacen.reabrir(uuid4(), ambito_id=uuid4(), documento_id=uuid4(), owner_id=ADMIN),
    }

    with pytest.raises(_Llego if fallos == 2 else OperationalError):
        llamadas[operacion]()

    assert fabrica.transacciones == 3


def test_si_no_se_puede_borrar_la_fila_de_una_subida_el_original_se_queda(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()

    def fallar(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("SINT")

    monkeypatch.setattr(montaje.contenedor.trabajos, "encolar", fallar)
    monkeypatch.setattr(montaje.contenedor.documentos, "eliminar", fallar)

    with pytest.raises(RuntimeError):
        montaje.adjuntar("SINT.pdf", _pdf())

    assert len(montaje.contenedor.documentos.listar(montaje.id, owner_id=ADMIN)) == 1
    assert len(montaje.contenedor.objetos.claves()) == 1  # type: ignore[attr-defined]
