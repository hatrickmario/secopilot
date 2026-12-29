"""G2: la etapa `lectura` contra la cola real (MariaDB) y Versity: `cerrar` escribe los bloques con el token (EBI-66)."""

import io
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from secopilot.config import Config
from secopilot.dominio.bloques import Bloque, ResultadoLectura, ResumenLectura, TipoBloque
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.dominio.resultados import ResultadoEtapa
from secopilot.dominio.trabajos import (
    Ambito,
    Cierre,
    EstadoDocumento,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
)
from secopilot.ia.umbrales import cargar_umbrales
from secopilot.persistencia.bloques import BloqueFila, BloqueRepositorio, LecturaFila
from secopilot.persistencia.cuentas import AlmacenCuentasSql
from secopilot.persistencia.documentos import DocumentoRepositorio
from secopilot.persistencia.ejecuciones import AlmacenEjecucionesSql
from secopilot.persistencia.licitaciones import LicitacionRepositorio
from secopilot.persistencia.objetos import AlmacenObjetosS3
from secopilot.persistencia.secop import ClienteSecopReproductor
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, adjuntar, listar_bloques, listar_documentos
from secopilot.servicios.lectura import etapa_lectura
from secopilot.trabajos import cola
from secopilot.trabajos.etapas import Contexto, registrar_etapa
from secopilot.trabajos.worker import _ejecutar, drenar
from tests.fabricas.pdf import pdf_ilegible, pliego_sint
from tests.integracion.test_documentos_mariadb import CONFIG_S3
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

EMPRESA = OwnerId(uuid4())
AHORA = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)


def _contenedor(fabrica: sessionmaker[Session], reloj: Reloj, etapas: set[str] | None = None) -> Contenedor:
    return Contenedor(
        AlmacenCuentasSql(fabrica),
        AlmacenTrabajosSql(fabrica, reloj),
        LicitacionRepositorio(fabrica),
        ClienteSecopReproductor(Config().grabaciones_secop_dir),
        cargar_umbrales(),
        reloj,
        etapas or {"lectura"},
        ejecuciones=AlmacenEjecucionesSql(fabrica),
        documentos=DocumentoRepositorio(fabrica),
        bloques=BloqueRepositorio(fabrica),
        objetos=AlmacenObjetosS3.desde_config(CONFIG_S3),
    )


def _licitacion(contenedor: Contenedor) -> UUID:
    codigo = f"SINT-G2-LEC-{uuid4()}"
    ficha = FichaSecop(codigo, None, None, None, None, None, None, None, f"https://x/{codigo}")
    licitacion = Licitacion(uuid4(), codigo, EstadoLicitacion.borrador, ficha, AHORA, None)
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


def _bloque(documento_id: UUID, pagina: int, orden: int, texto: str = "SINT línea ñandú") -> Bloque:
    return Bloque(
        uuid4(), documento_id, pagina, orden, TipoBloque.texto, texto, (72.0, 90.5, 300.25, 102.125), f"p. {pagina}"
    )


def _resultado(licitacion_id: UUID, documento_id: UUID, *bloques: Bloque) -> ResultadoLectura:
    return ResultadoLectura(
        TipoPropietario.administracion,
        OWNER_ADMINISTRACION,
        licitacion_id,
        documento_id,
        ResumenLectura(3, (2,)),
        bloques,
    )


def _filas(fabrica: sessionmaker[Session], documento_id: UUID) -> tuple[int, int]:
    """Cuántas filas de `bloques` y de `lecturas` tiene el documento, sin pasar por el repositorio."""
    with fabrica() as sesion:
        bloques = sesion.execute(
            select(func.count()).select_from(BloqueFila).where(BloqueFila.documento_id == documento_id)
        ).scalar_one()
        lecturas = sesion.execute(
            select(func.count()).select_from(LecturaFila).where(LecturaFila.documento_id == documento_id)
        ).scalar_one()
        return int(bloques), int(lecturas)


def _todos(contenedor: Contenedor, licitacion_id: UUID) -> list[Trabajo]:
    return contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)


def test_la_lectura_de_un_pdf_se_guarda_y_se_lee_con_el_mismo_contenido(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola, Reloj())
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(3, paginas_sin_texto=[2])))
    assert drenar(contenedor) == 1

    bloques, total = contenedor.bloques.listar(
        documento_id, ambito_id=licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50
    )
    assert total == len(bloques) > 0
    assert {b.pagina for b in bloques} == {1, 3}
    assert any(b.texto == "Pagina 3 de 3" for b in bloques)
    assert [(b.pagina, b.orden) for b in bloques] == sorted((b.pagina, b.orden) for b in bloques)
    (documento,) = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert documento.estado is EstadoDocumento.procesado
    assert documento.lectura == ResumenLectura(3, (2,), calidades=(1.0, None, 1.0))


def test_un_pdf_ilegible_deja_error_lectura_con_su_causa_y_los_demas_se_leen(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor = _contenedor(fabrica_cola, Reloj())
    licitacion_id = _licitacion(contenedor)
    malo, bueno = _adjuntar(contenedor, licitacion_id, ("SINT-m.pdf", pdf_ilegible()), ("SINT-b.pdf", pliego_sint(2)))

    drenar(contenedor)

    por_id = {x.documento.id: x for x in listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)}
    assert (por_id[malo].estado, por_id[malo].causa_fallo) == (EstadoDocumento.error_lectura, "lectura:pdf_ilegible")
    assert por_id[bueno].estado is EstadoDocumento.procesado
    assert _filas(fabrica_cola, malo) == (0, 0)
    assert _filas(fabrica_cola, bueno)[1] == 1
    assert listar_bloques(contenedor, Perfil.ADMINISTRACION, licitacion_id, malo, limite=50) == ([], 0)


def test_un_worker_vencido_que_intenta_cerrar_no_deja_bloques_escritos(fabrica_cola: sessionmaker[Session]) -> None:
    reloj = Reloj()
    contenedor = _contenedor(fabrica_cola, reloj)
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(2)))

    def lenta(contexto: Contexto, trabajo: Trabajo) -> ResultadoEtapa:
        resultado = etapa_lectura(contexto, trabajo)
        reloj.ahora += timedelta(seconds=contenedor.umbrales.latido_vencimiento_s + 1)
        assert cola.reencolar_vencidos(contexto.contenedor) == 1  # otro worker la reencola mientras se ejecuta
        return resultado

    registrar_etapa(contenedor.etapas, "lectura", lenta)
    trabajo = cola.reclamar(contenedor, {Etapa.lectura})
    assert trabajo is not None
    estado, causa, resultado = _ejecutar(contenedor, trabajo)
    assert isinstance(resultado, ResultadoLectura)
    assert len(resultado.bloques) > 0  # el worker lento sí leyó el PDF

    assert cola.cerrar(contenedor, trabajo, estado, causa, resultado) is Cierre.perdido

    assert _filas(fabrica_cola, documento_id) == (0, 0)
    (pendiente,) = [t for t in _todos(contenedor, licitacion_id) if t.unidad_id == documento_id]
    assert pendiente.estado is EstadoTrabajo.pendiente  # el trabajo sigue en la cola para el otro worker
    registrar_etapa(contenedor.etapas, "lectura", etapa_lectura)
    assert drenar(contenedor) == 1
    assert _filas(fabrica_cola, documento_id)[0] > 0  # el segundo intento sí escribe, una sola vez


def test_el_resultado_de_cerrar_reemplaza_el_anterior_y_respeta_al_propietario(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor = _contenedor(fabrica_cola, Reloj())
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint()))
    primero = _resultado(licitacion_id, documento_id, _bloque(documento_id, 1, 0), _bloque(documento_id, 1, 1))
    segundo = _resultado(licitacion_id, documento_id, _bloque(documento_id, 2, 0, "SINT segundo"))
    # La primera lectura cierra el trabajo que encoló `adjuntar`; la segunda, el de una versión nueva de la licitación.
    for version, resultado in ((None, primero), (2, segundo)):
        if version is not None:
            contenedor.trabajos.encolar(_nuevo(licitacion_id, documento_id, version))
        trabajo = contenedor.trabajos.reclamar({Etapa.lectura})
        assert trabajo is not None
        assert trabajo.token_reclamo is not None
        assert (
            contenedor.trabajos.cerrar(trabajo.id, trabajo.token_reclamo, EstadoTrabajo.hecho, None, (), resultado)
            is Cierre.escrito
        )

    leidos, total = contenedor.bloques.listar(
        documento_id, ambito_id=licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50
    )
    assert (leidos, total) == (list(segundo.bloques), 1)  # ids, texto con ñ y cajas de coma flotante intactos
    assert contenedor.bloques.listar(documento_id, ambito_id=licitacion_id, owner_id=EMPRESA, limite=50) == ([], 0)
    assert contenedor.bloques.resumen(documento_id, ambito_id=licitacion_id, owner_id=EMPRESA) is None
    assert contenedor.bloques.resumenes(licitacion_id, owner_id=EMPRESA) == {}
    assert contenedor.bloques.resumen(
        documento_id, ambito_id=licitacion_id, owner_id=OWNER_ADMINISTRACION
    ) == ResumenLectura(3, (2,))


def test_un_texto_de_extraccion_de_mas_de_64_kb_se_guarda_y_se_lee_entero(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor = _contenedor(fabrica_cola, Reloj())
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint()))
    largo = "SINT Indicador: ñandú | " * 4000  # más que un `TEXT` de MariaDB (65 535 bytes)
    fila = replace(_bloque(documento_id, 1, 0), tipo=TipoBloque.fila_tabla, texto_extraccion=largo)
    trabajo = contenedor.trabajos.reclamar({Etapa.lectura})
    assert trabajo is not None
    assert trabajo.token_reclamo is not None
    resultado = _resultado(licitacion_id, documento_id, fila)
    assert (
        contenedor.trabajos.cerrar(trabajo.id, trabajo.token_reclamo, EstadoTrabajo.hecho, None, (), resultado)
        is Cierre.escrito
    )

    (leido,), _ = contenedor.bloques.listar(
        documento_id, ambito_id=licitacion_id, owner_id=OWNER_ADMINISTRACION, limite=50
    )

    assert len(largo.encode()) > 65_535
    assert leido.texto_extraccion == largo


def test_un_fallo_al_insertar_los_bloques_deja_el_trabajo_sin_cerrar(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola, Reloj())
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint()))
    # Misma `(documento_id, pagina, orden)`: viola `uq_bloques_documento_pagina_orden` en el INSERT de los bloques.
    repetido = _resultado(licitacion_id, documento_id, _bloque(documento_id, 1, 0), _bloque(documento_id, 1, 0))
    trabajo = contenedor.trabajos.reclamar({Etapa.lectura})
    assert trabajo is not None
    assert trabajo.token_reclamo is not None

    with pytest.raises(IntegrityError):
        contenedor.trabajos.cerrar(trabajo.id, trabajo.token_reclamo, EstadoTrabajo.hecho, None, (), repetido)

    (propio,) = [t for t in _todos(contenedor, licitacion_id) if t.unidad_id == documento_id]
    assert propio.estado is EstadoTrabajo.en_curso  # el cambio de estado se deshizo con los bloques
    assert propio.token_reclamo == trabajo.token_reclamo
    assert _filas(fabrica_cola, documento_id) == (0, 0)


def _nuevo(licitacion_id: UUID, documento_id: UUID, version: int) -> NuevoTrabajo:
    return NuevoTrabajo(
        TipoPropietario.administracion,
        OWNER_ADMINISTRACION,
        Ambito.licitacion,
        licitacion_id,
        Etapa.lectura,
        documento_id,
        version_ambito=version,
    )


def test_borrar_el_documento_borra_sus_bloques(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola, Reloj())
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint()))
    drenar(contenedor)
    assert _filas(fabrica_cola, documento_id)[0] > 0

    contenedor.documentos.eliminar(documento_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)

    assert _filas(fabrica_cola, documento_id) == (0, 0)


def test_un_documento_retirado_mientras_se_lee_cierra_el_trabajo_fallido_y_drenar_sigue(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor = _contenedor(fabrica_cola, Reloj())
    licitacion_id = _licitacion(contenedor)
    retirado, otro = _adjuntar(
        contenedor, licitacion_id, ("SINT-r.pdf", pliego_sint(2)), ("SINT-o.pdf", pliego_sint(3))
    )

    def retira_al_leer(ctx: Contexto, trabajo: Trabajo) -> ResultadoEtapa:
        resultado = etapa_lectura(ctx, trabajo)
        if trabajo.unidad_id == retirado:  # se borra entre reclamar y cerrar
            ctx.contenedor.documentos.eliminar(retirado, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)
        return resultado

    registrar_etapa(contenedor.etapas, "lectura", retira_al_leer)

    assert drenar(contenedor) == 2

    (trabajo_retirado,) = [t for t in _todos(contenedor, licitacion_id) if t.unidad_id == retirado]
    assert trabajo_retirado.estado is EstadoTrabajo.fallido
    assert trabajo_retirado.causa_fallo == "lectura:documento_retirado"
    assert _filas(fabrica_cola, retirado) == (0, 0)
    assert _filas(fabrica_cola, otro)[0] > 0
