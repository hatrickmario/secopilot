"""Reglas de los documentos adjuntos: nombre, extensión, firma, límites y clave del objeto (FR-02)."""

from uuid import UUID

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import (
    VENTANA_FIRMA,
    Causa,
    ClaveAjena,
    causa_de_rechazo,
    clave_objeto,
    exigir_clave_propia,
    extension,
    firma_coincide,
    nombre_base,
    prefijo_objetos,
)

LICITACION = UUID("11111111-1111-4111-8111-111111111111")
DOCUMENTO = UUID("22222222-2222-4222-8222-222222222222")
PDF = b"%PDF-1.4\n"


@pytest.mark.parametrize(
    ("nombre", "esperado"),
    [
        ("SINT-pliego.pdf", "SINT-pliego.pdf"),
        ("carpeta/SINT-MAYUS.PDF", "SINT-MAYUS.PDF"),
        ("C:\\carpeta\\SINT-w.pdf", "SINT-w.pdf"),
        ("a/b/", ""),
        ("x" * 300 + ".pdf", "x" * 251 + ".pdf"),
        ("carpeta/" + "y" * 300 + ".PDF", "y" * 251 + ".PDF"),
        ("z" * 300, "z" * 255),
        ("." + "w" * 300, "." + "w" * 254),
        ("a." + "p" * 300, ("a." + "p" * 300)[:255]),
    ],
)
def test_nombre_base(nombre: str, esperado: str) -> None:
    assert nombre_base(nombre) == esperado


@pytest.mark.parametrize(
    ("nombre", "esperada"),
    [("a.PDF", "pdf"), ("a.tar.gz", "gz"), ("sin-extension", ""), (".oculto", ""), ("", "")],
)
def test_extension_sin_distinguir_mayusculas(nombre: str, esperada: str) -> None:
    assert extension(nombre) == esperada


def test_un_pdf_con_nombre_de_300_caracteres_conserva_la_extension_y_se_admite() -> None:
    nombre = "x" * 300 + ".pdf"

    assert len(nombre_base(nombre)) == 255
    assert extension(nombre) == "pdf"
    assert causa_de_rechazo(nombre_base(nombre), ["pdf"], PDF, 10, 100) is None


def test_la_firma_pdf_vale_en_los_primeros_1024_bytes() -> None:
    assert firma_coincide("pdf", PDF)
    assert firma_coincide("pdf", b"\x00" * (VENTANA_FIRMA - len(b"%PDF-")) + b"%PDF-")
    assert not firma_coincide("pdf", b"\x00" * VENTANA_FIRMA + PDF)
    assert not firma_coincide("pdf", b"PK\x03\x04")
    assert not firma_coincide("rar", PDF)


def test_causas_por_orden_formato_tamano_firma() -> None:
    def causa(nombre: str, inicio: bytes, tamano: int) -> Causa | None:
        return causa_de_rechazo(nombre, ["pdf"], inicio, tamano, 100)

    assert causa("a.pdf", PDF, 100) is None
    assert causa("a.rar", PDF, 1000) is Causa.formato_no_admitido
    assert causa("a.pdf", PDF, 101) is Causa.tamano_excedido
    assert causa("a.pdf", b"PK", 10) is Causa.firma_no_coincide
    assert causa("a.PDF", PDF, 10) is None


def test_los_formatos_admitidos_son_un_parametro() -> None:
    assert causa_de_rechazo("a.pdf", [], PDF, 1, 100) is Causa.formato_no_admitido
    assert causa_de_rechazo("a.PDF", ["PDF"], PDF, 1, 100) is None


def test_clave_del_objeto_de_administracion() -> None:
    assert clave_objeto(LICITACION, DOCUMENTO) == f"administracion/licitaciones/{LICITACION}/documentos/{DOCUMENTO}"


def test_prefijo_por_propietario() -> None:
    empresa = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))

    assert prefijo_objetos(OWNER_ADMINISTRACION) == "administracion/"
    assert prefijo_objetos(empresa) == f"empresas/{empresa}/"


def test_exigir_clave_propia_deja_pasar_la_del_propietario_y_rechaza_la_ajena() -> None:
    empresa = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))
    otra = OwnerId(UUID("00000000-0000-4000-8000-00000000000b"))
    propia = f"empresas/{empresa}/x"

    exigir_clave_propia(clave_objeto(LICITACION, DOCUMENTO), OWNER_ADMINISTRACION)
    exigir_clave_propia(propia, empresa)
    for clave, dueno in [
        (propia, otra),
        (propia, OWNER_ADMINISTRACION),
        (clave_objeto(LICITACION, DOCUMENTO), empresa),
    ]:
        with pytest.raises(ClaveAjena):
            exigir_clave_propia(clave, dueno)
