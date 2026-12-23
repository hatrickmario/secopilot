"""Expandir un ZIP (`servicios.zip`): límites contados sobre los bytes reales, entradas hostiles y el directorio."""

import hashlib
import struct
import tempfile
import zipfile
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from secopilot.dominio.documentos import Causa, RechazadoZip
from secopilot.dominio.zip import LimitesZip
from secopilot.servicios.zip import Expansion, ZipIlegible, expandir
from tests.fabricas.zip import zip_anidado, zip_con_entradas, zip_corrupto, zip_sint

PDF = b"%PDF-1.7 SINT "
LIMITES = LimitesZip(entradas_max=100, anidamiento_max=3, descomprimido_max_bytes=1_000_000, razon_compresion_max=100)
TODO_EL_ZIP = [RechazadoZip("", Causa.zip_limite_excedido)]


def _pdf(marca: str, relleno: int = 0) -> bytes:
    return PDF + marca.encode() + b"x" * relleno


def _expandir(
    contenido: bytes, tmp_path: Path, *, limites: LimitesZip = LIMITES, limite_archivo: int = 100_000
) -> Expansion:
    return expandir(
        contenido,
        limites=limites,
        formatos_admitidos=["PDF"],
        huellas_existentes=set(),
        limite_archivo_bytes=limite_archivo,
        directorio=tmp_path,
    )


def _rechazos(expansion: Expansion) -> list[tuple[str, Causa]]:
    return [(r.ruta_interna, r.causa) for r in expansion.rechazados]


def _zip_stored(*entradas: tuple[str, bytes], compresion: int = zipfile.ZIP_STORED) -> bytes:
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w", compresion) as archivo:
        for nombre, contenido in entradas:
            archivo.writestr(nombre, contenido)
    return salida.getvalue()


def _parchear(contenido: bytes, *, local: int, central: int, formato: str, valor: int) -> bytes:
    """Cambia un campo de la primera cabecera local y de la primera del directorio central."""
    datos = bytearray(contenido)
    struct.pack_into(formato, datos, datos.index(b"PK\x03\x04") + local, valor)
    struct.pack_into(formato, datos, datos.index(b"PK\x01\x02") + central, valor)
    return bytes(datos)


def test_los_archivos_quedan_en_el_directorio_con_nombres_generados(tmp_path: Path) -> None:
    expansion = _expandir(zip_sint({"a/SINT-uno.pdf": _pdf("1")}), tmp_path)

    (archivo,) = expansion.archivos
    assert archivo.ruta_interna == "a/SINT-uno.pdf"
    assert archivo.ruta_temporal.parent == tmp_path
    assert archivo.ruta_temporal.read_bytes() == _pdf("1")
    assert list(tmp_path.iterdir()) == [archivo.ruta_temporal]


def test_el_total_descomprimido_cuenta_tambien_los_anidados_y_no_deja_documentos(tmp_path: Path) -> None:
    interno = _zip_stored(("SINT-b.pdf", _pdf("b", 400)))
    contenido = _zip_stored(("SINT-a.pdf", _pdf("a", 400)), ("SINT-n.zip", interno))
    justo = replace(LIMITES, descomprimido_max_bytes=len(_pdf("a", 400)) * 2 + len(interno))

    assert len(_expandir(contenido, tmp_path, limites=justo).archivos) == 2
    corto = replace(justo, descomprimido_max_bytes=justo.descomprimido_max_bytes - 1)
    pasado = _expandir(contenido, tmp_path, limites=corto)

    assert pasado.archivos == []
    assert pasado.rechazados == TODO_EL_ZIP


def test_un_tamano_declarado_menor_que_el_real_no_cuela_la_entrada(tmp_path: Path) -> None:
    contenido = _parchear(_zip_stored(("SINT-a.pdf", _pdf("a", 500))), local=22, central=24, formato="<L", valor=10)

    expansion = _expandir(contenido, tmp_path, limite_archivo=100)

    assert _rechazos(expansion) == [("SINT-a.pdf", Causa.zip_ilegible)]
    assert list(tmp_path.iterdir()) == []


def test_un_tamano_declarado_mayor_no_rechaza_por_la_cabecera(tmp_path: Path) -> None:
    original = _zip_stored(("SINT-a.pdf", _pdf("a")), compresion=zipfile.ZIP_DEFLATED)
    mentira = _parchear(original, local=22, central=24, formato="<L", valor=3_000_000_000)

    expansion = _expandir(mentira, tmp_path, limite_archivo=100)

    assert expansion.rechazados == []
    assert [a.tamano_bytes for a in expansion.archivos] == [len(_pdf("a"))]


def test_una_entrada_cifrada_no_tumba_las_demas(tmp_path: Path) -> None:
    contenido = _parchear(
        _zip_stored(("SINT-a.pdf", _pdf("a")), ("SINT-b.pdf", _pdf("b"))), local=6, central=8, formato="<H", valor=1
    )

    expansion = _expandir(contenido, tmp_path)

    assert _rechazos(expansion) == [("SINT-a.pdf", Causa.zip_ilegible)]
    assert [a.ruta_interna for a in expansion.archivos] == ["SINT-b.pdf"]


@pytest.mark.parametrize("metodo", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA])
def test_un_metodo_sin_tope_de_memoria_se_rechaza(metodo: int, tmp_path: Path) -> None:
    expansion = _expandir(_zip_stored(("SINT-a.pdf", _pdf("a")), compresion=metodo), tmp_path)

    assert _rechazos(expansion) == [("SINT-a.pdf", Causa.zip_ilegible)]


def test_datos_corruptos_de_una_entrada_solo_rechazan_esa(tmp_path: Path) -> None:
    contenido = bytearray(_zip_stored(("SINT-a.pdf", _pdf("a")), ("SINT-b.pdf", _pdf("b"))))
    contenido[contenido.index(b"%PDF") + 1] ^= 0xFF

    expansion = _expandir(bytes(contenido), tmp_path)

    assert _rechazos(expansion) == [("SINT-a.pdf", Causa.zip_ilegible)]
    assert [a.ruta_interna for a in expansion.archivos] == ["SINT-b.pdf"]


def test_una_cabecera_local_rota_rechaza_esa_entrada(tmp_path: Path) -> None:
    contenido = bytearray(_zip_stored(("SINT-a.pdf", _pdf("a")), ("SINT-b.pdf", _pdf("b"))))
    contenido[0:4] = b"XXXX"

    expansion = _expandir(bytes(contenido), tmp_path)

    assert _rechazos(expansion) == [("SINT-a.pdf", Causa.zip_ilegible)]


def test_un_nombre_utf8_sin_la_marca_se_lee_bien(tmp_path: Path) -> None:
    # `zipfile` marca UTF-8 cuando el nombre no es ASCII: se escribe con un marcador y se cambian los bytes.
    contenido = _zip_stored(("SINT-cotizaciXY.pdf", _pdf("a"))).replace(b"XY", "ó".encode())

    (archivo,) = _expandir(contenido, tmp_path).archivos

    assert archivo.ruta_interna == "SINT-cotizació.pdf"


def test_un_nombre_cp437_se_conserva(tmp_path: Path) -> None:
    contenido = _zip_stored(("SINT-aX.pdf", _pdf("a"))).replace(b"aX", b"a\xa2")

    (archivo,) = _expandir(contenido, tmp_path).archivos

    assert archivo.ruta_interna == "SINT-aó.pdf"


def test_una_carpeta_no_cuenta_como_entrada(tmp_path: Path) -> None:
    contenido = _zip_stored(("carpeta/", b""), ("carpeta/SINT-a.pdf", _pdf("a")))

    expansion = _expandir(contenido, tmp_path, limites=replace(LIMITES, entradas_max=1))

    assert len(expansion.archivos) == 1
    assert expansion.rechazados == []


@pytest.mark.parametrize("zip64", [False, True])
def test_un_directorio_central_enorme_se_rechaza_sin_cargarlo(
    zip64: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if zip64:
        monkeypatch.setattr(zipfile, "ZIP_FILECOUNT_LIMIT", 1)
    contenido = zip_con_entradas(150)
    abiertos: list[object] = []
    monkeypatch.setattr(zipfile, "ZipFile", lambda *a, **k: abiertos.append(a))

    expansion = _expandir(contenido, tmp_path, limites=replace(LIMITES, entradas_max=1))

    assert expansion.rechazados == TODO_EL_ZIP
    assert abiertos == [], "se rechaza antes de que `zipfile` lea el directorio entero"


def test_un_zip64_pequeno_se_expande(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(zipfile, "ZIP_FILECOUNT_LIMIT", 1)

    assert len(_expandir(zip_con_entradas(3), tmp_path).archivos) == 3


@pytest.mark.parametrize("contenido", [zip_corrupto(), b"", b"PK\x05\x06", b"PK\x03\x04"])
def test_un_zip_que_no_se_abre_es_ilegible(contenido: bytes, tmp_path: Path) -> None:
    with pytest.raises(ZipIlegible):
        _expandir(contenido, tmp_path)


def test_un_nombre_marcado_utf8_que_no_lo_es_en_un_anidado_solo_rechaza_el_anidado(tmp_path: Path) -> None:
    roto = _zip_stored(("SINT-ñ.pdf", _pdf("n"))).replace("ñ".encode(), b"\xff\xfe")

    expansion = _expandir(_zip_stored(("SINT-n.zip", roto), ("SINT-a.pdf", _pdf("a"))), tmp_path)

    assert _rechazos(expansion) == [("SINT-n.zip", Causa.zip_ilegible)]
    assert len(expansion.archivos) == 1


@pytest.mark.parametrize(
    ("contenido", "causa"),
    [(b"SINT no es un zip", Causa.firma_no_coincide), (b"PK\x03\x04" + b"x" * 200_000, Causa.tamano_excedido)],
)
def test_un_anidado_se_comprueba_como_un_archivo(contenido: bytes, causa: Causa, tmp_path: Path) -> None:
    expansion = _expandir(_zip_stored(("SINT-n.zip", contenido)), tmp_path)

    assert _rechazos(expansion) == [("SINT-n.zip", causa)]
    assert list(tmp_path.iterdir()) == []


def test_las_entradas_de_un_anidado_grande_rechazan_todo_el_zip(tmp_path: Path) -> None:
    contenido = _zip_stored(("SINT-n.zip", zip_con_entradas(5)))

    expansion = _expandir(contenido, tmp_path, limites=replace(LIMITES, entradas_max=5))

    assert expansion.rechazados == TODO_EL_ZIP


def test_el_anidamiento_cuenta_el_adjuntado_como_nivel_uno(tmp_path: Path) -> None:
    expansion = _expandir(zip_anidado(3), tmp_path, limites=replace(LIMITES, anidamiento_max=1))

    assert _rechazos(expansion) == [("SINT-n2.zip", Causa.zip_limite_excedido)]
    assert len(expansion.archivos) == 1


def test_la_expansion_dice_el_documento_existente_si_se_le_da(tmp_path: Path) -> None:
    existente = uuid4()
    expansion = expandir(
        zip_sint({"SINT-a.pdf": _pdf("a")}),
        limites=LIMITES,
        formatos_admitidos=["pdf"],
        huellas_existentes={hashlib.sha256(_pdf("a")).hexdigest(): existente},
        limite_archivo_bytes=1000,
        directorio=tmp_path,
    )

    assert expansion.rechazados == [RechazadoZip("SINT-a.pdf", Causa.duplicado, existente)]


@settings(max_examples=60, deadline=None)
@given(st.text(alphabet=st.sampled_from(["a", ".", "/", "\\", ":", "C", "-"]), min_size=1, max_size=20))
def test_ninguna_ruta_de_entrada_produce_un_archivo_fuera_del_directorio(ruta: str) -> None:
    with tempfile.TemporaryDirectory() as raiz:
        directorio = Path(raiz) / "a" / "b"
        directorio.mkdir(parents=True)

        expansion = _expandir(_zip_stored((ruta, _pdf("a"))), directorio)

        ficheros = [p for p in Path(raiz).rglob("*") if p.is_file()]
        assert ficheros == [a.ruta_temporal for a in expansion.archivos]
        assert all(p.parent == directorio for p in ficheros)
