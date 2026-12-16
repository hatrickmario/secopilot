"""Servicio del repositorio de documentos de la empresa, almacenes en memoria (change `repositorio-empresa`)."""

import hashlib
import io
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import DocumentoEmpresa, DocumentoExistente, clave_objeto_empresa
from secopilot.dominio.trabajos import Ambito, EstadoDocumento, EstadoTrabajo, Etapa, TipoPropietario
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.etapas import EtapaFallida
from secopilot.servicios.lectura import DocumentoSinOriginal
from secopilot.servicios.memoria import DocumentoEmpresaRepositorioMemoria
from secopilot.servicios.repositorio import abrir_contenido, cargar, listar_documentos
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_existencia_sint_a, certificado_experiencia_sint_a, pdf_ilegible, pliego_sint

EMPRESA_A = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))
EMPRESA_B = OwnerId(UUID("00000000-0000-4000-8000-00000000000b"))
AHORA = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)


def _archivo(contenido: bytes, nombre: str = "SINT-a.pdf") -> ArchivoSubido:
    return ArchivoSubido(nombre, io.BytesIO(contenido))


def _documento(huella: str = "a" * 64) -> DocumentoEmpresa:
    return DocumentoEmpresa(uuid4(), "SINT-a.pdf", huella, 10, AHORA)


def test_la_clave_del_objeto_cuelga_del_prefijo_de_la_empresa_y_el_original_se_guarda_tal_cual() -> None:
    contenedor = Contenedor.en_memoria()
    contenido = certificado_existencia_sint_a()

    resultado = cargar(contenedor, [_archivo(contenido)], owner_id=EMPRESA_A)

    (guardado,) = resultado.guardados
    clave = f"empresas/{EMPRESA_A}/documentos/{guardado.documento.id}"
    assert clave == clave_objeto_empresa(EMPRESA_A, guardado.documento.id)
    assert b"".join(contenedor.objetos.abrir(clave, owner_id=EMPRESA_A) or []) == contenido
    assert guardado.estado is EstadoDocumento.en_cola


def test_cargar_encola_la_lectura_en_el_ambito_repositorio_de_la_empresa() -> None:
    contenedor = Contenedor.en_memoria()

    (guardado,) = cargar(contenedor, [_archivo(certificado_existencia_sint_a())], owner_id=EMPRESA_A).guardados

    (trabajo,) = contenedor.trabajos.listar_ambito(
        Ambito.repositorio, EMPRESA_A, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA_A
    )
    assert (trabajo.etapa, trabajo.unidad_id, trabajo.estado) == (
        Etapa.lectura,
        guardado.documento.id,
        EstadoTrabajo.pendiente,
    )
    assert contenedor.ejecuciones.ultima(
        Ambito.repositorio, EMPRESA_A, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA_A
    )


def test_los_rechazos_de_adjuntar_pdf_valen_tambien_en_el_repositorio() -> None:
    contenedor = Contenedor.en_memoria()
    contenedor.umbrales = contenedor.umbrales.model_copy(update={"subida_max_archivo_mb": 1})
    grande = pliego_sint() + b"\x00" * (1024 * 1024)

    resultado = cargar(
        contenedor,
        [
            _archivo(b"%PDF-1.7 x", "SINT-a.docx"),
            _archivo(b"no soy un pdf", "SINT-b.pdf"),
            _archivo(grande, "SINT-c.pdf"),
        ],
        owner_id=EMPRESA_A,
    )

    assert resultado.guardados == []
    assert [(r.nombre, r.causa.value) for r in resultado.rechazados] == [
        ("SINT-a.docx", "formato_no_admitido"),
        ("SINT-b.pdf", "firma_no_coincide"),
        ("SINT-c.pdf", "tamano_excedido"),
    ]
    assert listar_documentos(contenedor, owner_id=EMPRESA_A) == []


def test_un_duplicado_en_el_mismo_repositorio_se_rechaza_y_en_otro_no() -> None:
    contenedor = Contenedor.en_memoria()
    contenido = certificado_existencia_sint_a()
    cargar(contenedor, [_archivo(contenido)], owner_id=EMPRESA_A)

    de_a = cargar(contenedor, [_archivo(contenido, "SINT-otro-nombre.pdf")], owner_id=EMPRESA_A)
    de_b = cargar(contenedor, [_archivo(contenido)], owner_id=EMPRESA_B)

    assert de_a.guardados == []
    assert [r.causa.value for r in de_a.rechazados] == ["duplicado"]
    assert len(de_b.guardados) == 1
    assert len(listar_documentos(contenedor, owner_id=EMPRESA_A)) == 1
    assert len(listar_documentos(contenedor, owner_id=EMPRESA_B)) == 1


def test_dos_iguales_en_la_misma_peticion_guardan_uno() -> None:
    contenedor = Contenedor.en_memoria()
    contenido = certificado_existencia_sint_a()

    resultado = cargar(
        contenedor, [_archivo(contenido, "SINT-1.pdf"), _archivo(contenido, "SINT-2.pdf")], owner_id=EMPRESA_A
    )

    assert [g.documento.nombre for g in resultado.guardados] == ["SINT-1.pdf"]
    assert [r.nombre for r in resultado.rechazados] == ["SINT-2.pdf"]


def test_si_otra_peticion_gana_la_huella_el_objeto_no_queda_huerfano(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = Contenedor.en_memoria()

    def perder(*_: object, **__: object) -> None:
        raise DocumentoExistente("a" * 64)

    monkeypatch.setattr(contenedor.documentos_empresa, "crear", perder)

    resultado = cargar(contenedor, [_archivo(certificado_existencia_sint_a())], owner_id=EMPRESA_A)

    assert [r.causa.value for r in resultado.rechazados] == ["duplicado"]
    assert contenedor.objetos.claves() == set()  # type: ignore[attr-defined]


def test_si_falla_la_base_el_objeto_no_queda_huerfano_y_el_error_sale(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = Contenedor.en_memoria()

    def romper(*_: object, **__: object) -> None:
        raise RuntimeError("base caída")

    monkeypatch.setattr(contenedor.documentos_empresa, "crear", romper)

    with pytest.raises(RuntimeError, match="base caída"):
        cargar(contenedor, [_archivo(certificado_existencia_sint_a())], owner_id=EMPRESA_A)
    assert contenedor.objetos.claves() == set()  # type: ignore[attr-defined]


def test_si_falla_el_encolado_se_borran_la_fila_y_el_objeto_y_reintentar_guarda(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contenedor = Contenedor.en_memoria()
    contenido = certificado_existencia_sint_a()
    original = contenedor.trabajos.encolar

    def romper(*_: object, **__: object) -> UUID:
        raise RuntimeError("cola caída")

    monkeypatch.setattr(contenedor.trabajos, "encolar", romper)
    with pytest.raises(RuntimeError, match="cola caída"):
        cargar(contenedor, [_archivo(contenido)], owner_id=EMPRESA_A)
    assert listar_documentos(contenedor, owner_id=EMPRESA_A) == []
    assert contenedor.objetos.claves() == set()  # type: ignore[attr-defined]

    monkeypatch.setattr(contenedor.trabajos, "encolar", original)
    assert len(cargar(contenedor, [_archivo(contenido)], owner_id=EMPRESA_A).guardados) == 1


def test_si_la_compensacion_falla_se_registra_y_sale_el_error_original(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    contenedor = Contenedor.en_memoria()

    def romper(*_: object, **__: object) -> None:
        raise RuntimeError("cola caída")

    def romper_borrado(*_: object, **__: object) -> None:
        raise OSError("s3 caído")

    monkeypatch.setattr(contenedor.trabajos, "encolar", romper)
    monkeypatch.setattr(contenedor.objetos, "eliminar", romper_borrado)
    with caplog.at_level(logging.ERROR), pytest.raises(RuntimeError, match="cola caída"):
        cargar(contenedor, [_archivo(certificado_existencia_sint_a())], owner_id=EMPRESA_A)
    assert "No se pudo" in caplog.text


def test_un_duplicado_sin_trabajo_de_lectura_lo_vuelve_a_encolar(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = Contenedor.en_memoria()
    contenido = certificado_existencia_sint_a()
    documento = DocumentoEmpresa(uuid4(), "SINT-a.pdf", hashlib.sha256(contenido).hexdigest(), len(contenido), AHORA)
    contenedor.documentos_empresa.crear(documento, owner_id=EMPRESA_A)  # un fallo anterior lo dejó sin trabajo

    resultado = cargar(contenedor, [_archivo(contenido)], owner_id=EMPRESA_A)

    assert [r.causa.value for r in resultado.rechazados] == ["duplicado"]
    (trabajo,) = contenedor.trabajos.listar_ambito(
        Ambito.repositorio, EMPRESA_A, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA_A
    )
    assert trabajo.unidad_id == documento.id
    cargar(contenedor, [_archivo(contenido)], owner_id=EMPRESA_A)  # otra vez: no encola un segundo
    assert (
        len(
            contenedor.trabajos.listar_ambito(
                Ambito.repositorio, EMPRESA_A, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA_A
            )
        )
        == 1
    )


def test_la_lectura_deja_el_resumen_en_el_listado_y_solo_para_su_empresa() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    cargar(contenedor, [_archivo(certificado_experiencia_sint_a(), "SINT-exp.pdf")], owner_id=EMPRESA_A)

    assert [d.estado for d in listar_documentos(contenedor, owner_id=EMPRESA_A)] == [EstadoDocumento.en_cola]
    drenar(contenedor)

    (documento,) = listar_documentos(contenedor, owner_id=EMPRESA_A)
    assert documento.estado is EstadoDocumento.procesado
    assert documento.lectura is not None
    assert (documento.lectura.paginas, documento.lectura.paginas_requieren_ocr) == (3, (2,))
    assert listar_documentos(contenedor, owner_id=EMPRESA_B) == []
    propios, total = contenedor.bloques.listar(
        documento.documento.id, ambito_id=EMPRESA_A, owner_id=EMPRESA_A, limite=50
    )
    assert total > 0
    assert propios
    assert contenedor.bloques.listar(documento.documento.id, ambito_id=EMPRESA_B, owner_id=EMPRESA_B, limite=50) == (
        [],
        0,
    )


def test_un_pdf_ilegible_queda_en_error_de_lectura_con_su_causa() -> None:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    cargar(contenedor, [_archivo(pdf_ilegible())], owner_id=EMPRESA_A)

    drenar(contenedor)

    (documento,) = listar_documentos(contenedor, owner_id=EMPRESA_A)
    assert documento.estado is EstadoDocumento.error_lectura
    assert documento.causa_fallo == "lectura:pdf_ilegible"


def test_la_lectura_de_un_documento_retirado_falla_sin_reintento() -> None:
    from secopilot.servicios.lectura import leer_documento

    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    (guardado,) = cargar(contenedor, [_archivo(certificado_existencia_sint_a())], owner_id=EMPRESA_A).guardados
    contenedor.documentos_empresa.eliminar(guardado.documento.id, owner_id=EMPRESA_A)
    trabajo = contenedor.trabajos.reclamar({Etapa.lectura})
    assert trabajo is not None

    with pytest.raises(EtapaFallida, match="lectura:documento_retirado"):
        leer_documento(contenedor, trabajo)


def test_la_lectura_sin_el_original_en_el_almacen_es_un_error_de_infraestructura() -> None:
    from secopilot.servicios.lectura import leer_documento

    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    (guardado,) = cargar(contenedor, [_archivo(certificado_existencia_sint_a())], owner_id=EMPRESA_A).guardados
    contenedor.objetos.eliminar(clave_objeto_empresa(EMPRESA_A, guardado.documento.id), owner_id=EMPRESA_A)
    trabajo = contenedor.trabajos.reclamar({Etapa.lectura})
    assert trabajo is not None

    with pytest.raises(DocumentoSinOriginal):
        leer_documento(contenedor, trabajo)


def test_el_contenido_es_de_la_empresa_y_no_de_otra() -> None:
    contenedor = Contenedor.en_memoria()
    contenido = certificado_existencia_sint_a()
    (guardado,) = cargar(contenedor, [_archivo(contenido)], owner_id=EMPRESA_A).guardados

    propio = abrir_contenido(contenedor, guardado.documento.id, owner_id=EMPRESA_A)

    assert propio is not None
    assert b"".join(propio[1]) == contenido
    assert abrir_contenido(contenedor, guardado.documento.id, owner_id=EMPRESA_B) is None
    assert abrir_contenido(contenedor, uuid4(), owner_id=EMPRESA_A) is None


def test_el_contenido_ausente_en_el_almacen_es_none() -> None:
    contenedor = Contenedor.en_memoria()
    (guardado,) = cargar(contenedor, [_archivo(certificado_existencia_sint_a())], owner_id=EMPRESA_A).guardados
    contenedor.objetos.eliminar(clave_objeto_empresa(EMPRESA_A, guardado.documento.id), owner_id=EMPRESA_A)

    assert abrir_contenido(contenedor, guardado.documento.id, owner_id=EMPRESA_A) is None


def test_el_repositorio_en_memoria_filtra_por_empresa_y_repite_la_unicidad() -> None:
    repositorio = DocumentoEmpresaRepositorioMemoria()
    uno, otro = _documento(), _documento("b" * 64)
    repositorio.crear(uno, owner_id=EMPRESA_A)
    repositorio.crear(_documento(), owner_id=EMPRESA_B)  # misma huella, otra empresa: vale
    repositorio.crear(otro, owner_id=EMPRESA_A)

    with pytest.raises(DocumentoExistente):
        repositorio.crear(_documento(), owner_id=EMPRESA_A)
    assert repositorio.listar(owner_id=EMPRESA_A) == [uno, otro]
    assert repositorio.obtener(uno.id, owner_id=EMPRESA_A) == uno
    assert repositorio.obtener(uno.id, owner_id=EMPRESA_B) is None
    assert repositorio.obtener_por_huella("a" * 64, owner_id=EMPRESA_A) == uno
    assert repositorio.obtener_por_huella("c" * 64, owner_id=EMPRESA_A) is None
    repositorio.eliminar(uno.id, owner_id=EMPRESA_B)  # de otra empresa: no hace nada
    assert repositorio.obtener(uno.id, owner_id=EMPRESA_A) == uno
    repositorio.eliminar(uno.id, owner_id=EMPRESA_A)
    assert repositorio.obtener(uno.id, owner_id=EMPRESA_A) is None


def _ejecuciones(contenedor: Contenedor, owner_id: OwnerId) -> list[int]:
    return sorted({t.version_ambito for t in _trabajos_del_repositorio(contenedor, owner_id)})


def _trabajos_del_repositorio(contenedor: Contenedor, owner_id: OwnerId) -> list[Any]:
    return contenedor.trabajos.listar_ambito(
        Ambito.repositorio, owner_id, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id
    )


def test_cada_carga_abre_su_ejecucion_con_la_version_siguiente_y_la_indexacion_la_hereda() -> None:
    contenedor = Contenedor.en_memoria()
    primero = certificado_existencia_sint_a()
    segundo = certificado_experiencia_sint_a()

    cargar(contenedor, [_archivo(primero)], owner_id=EMPRESA_A)
    cargar(contenedor, [_archivo(segundo)], owner_id=EMPRESA_A)
    cargar(contenedor, [_archivo(certificado_existencia_sint_a(), "SINT-c.pdf")], owner_id=EMPRESA_B)
    drenar(contenedor)

    por_documento = {(t.unidad_id, t.etapa): t.version_ambito for t in _trabajos_del_repositorio(contenedor, EMPRESA_A)}
    assert sorted(set(por_documento.values())) == [1, 2]
    for (unidad, etapa), version in por_documento.items():
        assert por_documento[(unidad, Etapa.lectura)] == version, etapa
    ultima = contenedor.ejecuciones.ultima(
        Ambito.repositorio, EMPRESA_A, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA_A
    )
    assert ultima is not None
    assert ultima.version_ambito == 2
    assert _ejecuciones(contenedor, EMPRESA_B) == [1]  # la versión es por empresa


def test_varios_archivos_de_una_misma_carga_comparten_ejecucion() -> None:
    contenedor = Contenedor.en_memoria()

    cargar(
        contenedor,
        [_archivo(certificado_existencia_sint_a()), _archivo(certificado_experiencia_sint_a(), "SINT-b.pdf")],
        owner_id=EMPRESA_A,
    )

    assert _ejecuciones(contenedor, EMPRESA_A) == [1]


def test_un_duplicado_reparado_usa_la_version_de_la_carga_actual() -> None:
    contenedor = Contenedor.en_memoria()
    cargar(contenedor, [_archivo(certificado_experiencia_sint_a(), "SINT-b.pdf")], owner_id=EMPRESA_A)  # versión 1
    contenido = certificado_existencia_sint_a()
    documento = DocumentoEmpresa(uuid4(), "SINT-a.pdf", hashlib.sha256(contenido).hexdigest(), len(contenido), AHORA)
    contenedor.documentos_empresa.crear(documento, owner_id=EMPRESA_A)  # sin trabajo de lectura

    cargar(contenedor, [_archivo(contenido)], owner_id=EMPRESA_A)

    (reparado,) = [t for t in _trabajos_del_repositorio(contenedor, EMPRESA_A) if t.unidad_id == documento.id]
    assert reparado.version_ambito == 2
