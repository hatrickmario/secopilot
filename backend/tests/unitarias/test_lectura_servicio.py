"""Etapa `lectura` y bloques en el servicio, con almacenes en memoria (change `leer-pdf`)."""

import io
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from secopilot.dominio.bloques import TipoBloque
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, Perfil
from secopilot.dominio.documentos import clave_objeto
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.dominio.resultados import ResultadoEtapa
from secopilot.dominio.trabajos import Ambito, Cierre, EstadoDocumento, EstadoTrabajo, Etapa, Trabajo
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, adjuntar, listar_bloques, listar_documentos
from secopilot.servicios.lectura import etapa_lectura
from secopilot.trabajos import cola
from secopilot.trabajos.etapas import Contexto, registrar_etapa
from secopilot.trabajos.worker import _ejecutar, drenar
from tests.fabricas.pdf import pdf_cifrado, pdf_ilegible, pliego_sint
from tests.unitarias.publicar import publicar_en_almacen

AHORA = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)


class Reloj:
    def __init__(self) -> None:
        self.ahora = AHORA

    def __call__(self) -> datetime:
        return self.ahora


def _licitacion(contenedor: Contenedor, estado: EstadoLicitacion = EstadoLicitacion.borrador) -> UUID:
    ficha = FichaSecop("SINT-LEC", None, None, None, None, None, None, None, "https://x/SINT-LEC")
    licitacion = Licitacion(uuid4(), f"SINT-LEC-{uuid4()}", estado, ficha, AHORA, None)
    contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    return licitacion.id


def _adjuntar(contenedor: Contenedor, licitacion_id: UUID, *archivos: tuple[str, bytes]) -> list[UUID]:
    resultado = adjuntar(
        contenedor,
        licitacion_id,
        [ArchivoSubido(nombre, io.BytesIO(contenido)) for nombre, contenido in archivos],
        owner_id=OWNER_ADMINISTRACION,
    )
    assert resultado.rechazados == []
    return [g.documento.id for g in resultado.guardados]


def _trabajos(contenedor: Contenedor, licitacion_id: UUID) -> list[Trabajo]:
    return contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)


def _bloques(contenedor: Contenedor, licitacion_id: UUID, documento_id: UUID, **extra: Any) -> Any:
    return listar_bloques(contenedor, Perfil.ADMINISTRACION, licitacion_id, documento_id, limite=200, **extra)


def test_la_lectura_escribe_bloques_con_el_resumen_al_cerrar() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(3, paginas_sin_texto=[2])))

    assert _bloques(contenedor, licitacion_id, documento_id) == ([], 0)  # antes de leer: vacío, no 404
    assert drenar(contenedor) == 1

    bloques, total = _bloques(contenedor, licitacion_id, documento_id)
    assert total == len(bloques) > 0
    assert {b.pagina for b in bloques} == {1, 3}
    assert {b.tipo for b in bloques} == {TipoBloque.texto}
    (leido,) = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert leido.estado is EstadoDocumento.procesado
    assert leido.lectura is not None
    assert (leido.lectura.paginas, leido.lectura.paginas_requieren_ocr) == (3, (2,))
    assert leido.causa_fallo is None


def test_un_pdf_ilegible_falla_con_su_causa_sin_reintento_y_sin_afectar_a_los_demas() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _licitacion(contenedor)
    malo, bueno = _adjuntar(contenedor, licitacion_id, ("SINT-m.pdf", pdf_ilegible()), ("SINT-b.pdf", pliego_sint(2)))

    drenar(contenedor)

    por_id = {x.documento.id: x for x in listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)}
    assert por_id[malo].estado is EstadoDocumento.error_lectura
    assert por_id[malo].causa_fallo == "lectura:pdf_ilegible"
    assert por_id[malo].lectura is None
    assert por_id[bueno].estado is EstadoDocumento.procesado
    assert _bloques(contenedor, licitacion_id, malo) == ([], 0)
    fallido = next(t for t in _trabajos(contenedor, licitacion_id) if t.unidad_id == malo)
    assert (fallido.estado, fallido.intentos) == (EstadoTrabajo.fallido, 1)  # un fallo de datos no se reintenta


def test_un_pdf_cifrado_falla_con_su_causa_exacta_sin_reintento() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _licitacion(contenedor)
    (cifrado,) = _adjuntar(contenedor, licitacion_id, ("SINT-c.pdf", pdf_cifrado()))

    drenar(contenedor)

    (documento,) = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert documento.documento.id == cifrado
    assert documento.estado is EstadoDocumento.error_lectura
    assert documento.causa_fallo == "lectura:pdf_cifrado"
    assert documento.lectura is None
    assert _bloques(contenedor, licitacion_id, cifrado) == ([], 0)
    (fallido,) = _trabajos(contenedor, licitacion_id)
    assert (fallido.estado, fallido.intentos, fallido.causa_fallo) == (
        EstadoTrabajo.fallido,
        1,
        "lectura:pdf_cifrado",
    )


def test_el_resultado_de_un_worker_vencido_se_descarta_entero() -> None:
    reloj = Reloj()
    contenedor = Contenedor.en_memoria(reloj=reloj, etapas={"lectura"})
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(2)))

    def lenta(contexto: Contexto, trabajo: Trabajo) -> ResultadoEtapa:
        resultado = etapa_lectura(contexto, trabajo)
        reloj.ahora += timedelta(seconds=contenedor.umbrales.latido_vencimiento_s + 1)
        assert cola.reencolar_vencidos(contexto.contenedor) == 1  # otro proceso la reencola mientras se ejecuta
        return resultado

    registrar_etapa(contenedor.etapas, "lectura", lenta)
    trabajo = cola.reclamar(contenedor, {Etapa.lectura})
    assert trabajo is not None
    estado, causa, resultado = _ejecutar(contenedor, trabajo)
    assert estado is EstadoTrabajo.hecho
    assert resultado is not None  # el worker lento sí produjo bloques...

    assert cola.cerrar(contenedor, trabajo, estado, causa, resultado) is Cierre.perdido  # ...pero no se escriben
    assert _bloques(contenedor, licitacion_id, documento_id) == ([], 0)
    assert contenedor.bloques.resumenes(licitacion_id, owner_id=OWNER_ADMINISTRACION) == {}


def test_un_documento_retirado_antes_de_leerse_no_deja_el_trabajo_en_curso() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint()))
    contenedor.objetos.eliminar(clave_objeto(licitacion_id, documento_id), owner_id=OWNER_ADMINISTRACION)

    drenar(contenedor)

    (trabajo,) = _trabajos(contenedor, licitacion_id)
    assert trabajo.estado is EstadoTrabajo.fallido
    assert trabajo.causa_fallo == "infraestructura:DocumentoSinOriginal"
    assert trabajo.intentos == contenedor.umbrales.intentos_max


def test_un_documento_borrado_de_la_base_falla_sin_reintento_ni_abrir_el_original() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint()))
    contenedor.documentos.eliminar(documento_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)

    drenar(contenedor)

    (trabajo,) = _trabajos(contenedor, licitacion_id)
    assert (trabajo.estado, trabajo.intentos) == (EstadoTrabajo.fallido, 1)
    assert trabajo.causa_fallo == "lectura:documento_retirado"


def test_una_empresa_solo_lee_los_bloques_de_licitaciones_publicadas() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    borrador = _licitacion(contenedor)
    publicada = _licitacion(contenedor)
    (en_borrador,) = _adjuntar(contenedor, borrador, ("SINT-a.pdf", pliego_sint()))
    (en_publicada,) = _adjuntar(contenedor, publicada, ("SINT-a.pdf", pliego_sint()))
    drenar(contenedor)
    publicar_en_almacen(contenedor, publicada, AHORA)

    assert listar_bloques(contenedor, Perfil.EMPRESA, borrador, en_borrador, limite=50) is None
    leidos = listar_bloques(contenedor, Perfil.EMPRESA, publicada, en_publicada, limite=50)
    assert leidos is not None
    assert leidos[1] > 0


def test_un_documento_de_otra_licitacion_o_inexistente_no_se_sirve() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    una, otra = _licitacion(contenedor), _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, una, ("SINT-a.pdf", pliego_sint()))
    drenar(contenedor)

    assert _bloques(contenedor, otra, documento_id) is None
    assert _bloques(contenedor, una, uuid4()) is None
    assert _bloques(contenedor, uuid4(), documento_id) is None
