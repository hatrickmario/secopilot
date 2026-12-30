"""Aceptación de descomprimir ZIP (EBI-46, change `descomprimir-zip`).

Caja negra sobre la API: se adjunta a un borrador o se carga en el repositorio de una empresa y la expansión se dispara
drenando la cola. El contenedor solo ejecuta `lectura`, salvo en la prueba que comprueba que el ZIP no encadena etapas.

Las fábricas `tests.fabricas.zip` (firmas de `design.md`) las escribe el dev. Se importan dentro de cada prueba. Los ZIP
que necesitan algo que esas firmas no dan (rutas concretas, un enlace o una razón de compresión en una entrada concreta)
se construyen aquí con `zipfile`.
"""

import hashlib
import importlib
import random
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest

from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B
from tests.fabricas.pdf import pliego_sint

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
ORIGENES = ["licitacion", pytest.param("repositorio", marks=pytest.mark.fr("FR-03"))]
MB = 1024 * 1024
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 SINT binario de Office"
RAR = b"Rar!\x1a\x07\x00 SINT"


def _contenedor(etapas: set[str] | None) -> Any:
    modulo = importlib.import_module("secopilot.servicios.contenedor")
    instancia = modulo.Contenedor.en_memoria(etapas=etapas)
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


@pytest.fixture
def contenedor(request: pytest.FixtureRequest) -> Any:
    """Contenedor en memoria que solo ejecuta `lectura`; con `indirect` y `todas`, con todas las etapas."""
    return _contenedor(None if getattr(request, "param", None) == "todas" else {"lectura"})


def _fabrica(nombre: str, *args: Any) -> bytes:
    try:
        modulo = importlib.import_module("tests.fabricas.zip")
    except ImportError as error:
        pytest.fail(f"no se puede importar `tests.fabricas.zip`: {error}")
    if not hasattr(modulo, nombre):
        pytest.fail(f"`tests.fabricas.zip` debe definir `{nombre}` (descomprimir-zip, `## Public interface`)")
    contenido: bytes = getattr(modulo, nombre)(*args)
    return contenido


def _zip_sint(archivos: dict[str, bytes]) -> bytes:
    return _fabrica("zip_sint", archivos)


def _zip_a_mano(*entradas: tuple[str, bytes], enlaces: tuple[str, ...] = ()) -> bytes:
    """Un ZIP comprimido con esas entradas, en ese orden; las de `enlaces` se marcan como enlace simbólico de Unix."""
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w") as archivo:
        for nombre, contenido in entradas:
            info = zipfile.ZipInfo(nombre)
            info.compress_type = zipfile.ZIP_DEFLATED
            if nombre in enlaces:
                info.create_system = 3
                info.external_attr = 0o120777 << 16
            archivo.writestr(info, contenido)
    return salida.getvalue()


def _pdf(marca: str) -> bytes:
    return pliego_sint(1, f"SINT zip {marca}")


def _ruta(origen: str, cliente_admin: Any, cliente_sint_a: Any) -> tuple[Any, str]:
    """El cliente y la ruta de documentos del origen; para una licitación, crea antes el borrador."""
    if origen == "repositorio":
        return cliente_sint_a, RUTA_REPOSITORIO
    consulta = cliente_admin.get("/api/v1/secop/procesos", params={"codigo": CODIGO_DEMO})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    creada = cliente_admin.post(
        RUTA_LICITACIONES, json={"codigo": CODIGO_DEMO, "url_proceso": consulta.json()["fichas"][0]["url"]}
    )
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    return cliente_admin, f"{RUTA_LICITACIONES}/{creada.json()['id']}/documentos"


def _subir(cliente: Any, ruta: str, *archivos: tuple[str, bytes]) -> dict[str, Any]:
    partes = [("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos]
    respuesta = cliente.post(ruta, files=partes)
    assert respuesta.status_code == 201, f"la subida a {ruta} devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _listado(cliente: Any, ruta: str) -> list[dict[str, Any]]:
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 200, f"el listado de {ruta} devolvió {respuesta.status_code}"
    elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
    return elementos


def _drenar(contenedor: Any) -> None:
    importlib.import_module("secopilot.trabajos.worker").drenar(contenedor, etapas={"lectura"})


def _adjuntar_zip(cliente: Any, ruta: str, nombre: str, contenido: bytes) -> dict[str, Any]:
    """Adjunta un ZIP y exige que se guarde como un documento más, en cola y todavía sin expandir."""
    cuerpo = _subir(cliente, ruta, (nombre, contenido))
    assert cuerpo["rechazados"] == [], f"el ZIP debe admitirse; rechazados: {cuerpo['rechazados']}"
    assert [(g["nombre"], g["estado"]) for g in cuerpo["guardados"]] == [(nombre, "en_cola")]
    guardado: dict[str, Any] = cuerpo["guardados"][0]
    assert guardado.get("tipo_contenido") == "zip"
    assert guardado.get("origen_zip_id") is None
    assert guardado.get("ruta_interna") is None
    assert guardado.get("rechazados") is None, "`rechazados` es `null` mientras el ZIP no se ha expandido"
    return guardado


def _expandir(
    contenedor: Any, cliente: Any, ruta: str, nombre: str, contenido: bytes
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Adjunta el ZIP, drena la cola y devuelve el documento ZIP y sus hijos (por `origen_zip_id`)."""
    zip_id = _adjuntar_zip(cliente, ruta, nombre, contenido)["id"]
    _drenar(contenedor)
    elementos = _listado(cliente, ruta)
    (documento,) = [e for e in elementos if e["id"] == zip_id]
    hijos = [e for e in elementos if e.get("origen_zip_id") == zip_id]
    return documento, hijos


def _rechazos(documento: dict[str, Any]) -> list[tuple[str, str]]:
    """`(ruta_interna, causa)` de un documento ZIP, ordenados; `existente_id` solo puede venir en un `duplicado`."""
    rechazados = documento.get("rechazados")
    assert rechazados is not None, "un ZIP expandido lleva la lista `rechazados` (vacía si no rechazó nada)"
    for rechazo in rechazados:
        assert set(rechazo) == {"ruta_interna", "causa", "existente_id"}
        if rechazo["causa"] != "duplicado":
            assert rechazo["existente_id"] is None, f"`existente_id` solo en `duplicado`: {rechazo}"
    return sorted((r["ruta_interna"], r["causa"]) for r in rechazados)


def _exigir_zip_procesado(documento: dict[str, Any]) -> None:
    assert documento["estado"] == "procesado", f"el ZIP quedó {documento['estado']} ({documento['causa_fallo']})"
    assert documento.get("tipo_contenido") == "zip"


def _exigir_hijos(nombre_zip: str, hijos: list[dict[str, Any]], esperados: dict[str, bytes]) -> None:
    """Un documento por cada `ruta_interna` esperada, con su nombre, su huella y su contenido ya leído."""
    assert sorted(h["ruta_interna"] for h in hijos) == sorted(esperados)
    for hijo in hijos:
        contenido = esperados[hijo["ruta_interna"]]
        assert hijo["nombre"] == f"{nombre_zip}/{hijo['ruta_interna']}"
        assert hijo["tipo_contenido"] == "archivo"
        assert hijo["rechazados"] is None
        assert hijo["huella_sha256"] == hashlib.sha256(contenido).hexdigest()
        assert hijo["tamano_bytes"] == len(contenido)
        assert hijo["estado"] == "procesado", f"{hijo['nombre']} quedó {hijo['estado']}"
        assert hijo["paginas"] == 1, "el hijo debe pasar por `lectura`"


def _lote_con_un_invalido() -> tuple[dict[str, bytes], bytes]:
    validos = {f"SINT-{n}.pdf": _pdf(n) for n in ("uno", "dos", "tres")}
    return validos, _zip_sint({**validos, "SINT-anexos.rar": RAR})


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:zip-con-un-archivo-invalido")
def test_zip_con_un_archivo_invalido(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    validos, contenido = _lote_con_un_invalido()
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-lote.zip", contenido)

    _exigir_zip_procesado(documento)
    assert _rechazos(documento) == [("SINT-anexos.rar", "formato_no_admitido")]
    assert documento["origen_zip_id"] is None
    assert documento["ruta_interna"] is None
    _exigir_hijos("SINT-lote.zip", hijos, validos)
    assert len(_listado(cliente, ruta)) == 4, "el listado trae el ZIP y sus tres hijos"

    for elemento in [documento, *hijos]:
        original = cliente.get(f"{ruta}/{elemento['id']}/contenido")
        assert original.status_code == 200
        assert hashlib.sha256(original.content).hexdigest() == elemento["huella_sha256"]
    assert cliente.get(f"{ruta}/{documento['id']}/contenido").content == contenido, "el ZIP se guarda tal cual"
    for hijo in hijos:
        assert cliente.get(f"{ruta}/{hijo['id']}/bloques").json()["total"] > 0, "el hijo tiene bloques"


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:zip-con-un-archivo-invalido")
@pytest.mark.parametrize("contenedor", ["todas"], indirect=True)
@pytest.mark.parametrize("origen", ORIGENES)
def test_el_zip_no_encadena_etapas(origen: str, cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    """Con todas las etapas activas se drena solo `lectura`: se ve qué encoló su cierre para cada documento."""
    cuentas = importlib.import_module("secopilot.dominio.cuentas")
    trabajos_dominio = importlib.import_module("secopilot.dominio.trabajos")
    _, contenido = _lote_con_un_invalido()
    cliente, ruta = _ruta(origen, cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-lote.zip", contenido)
    _exigir_zip_procesado(documento)
    assert len(hijos) == 3

    if origen == "licitacion":
        licitacion_id = ruta.split("/")[-2]
        trabajos = contenedor.trabajos.listar_ambito(
            trabajos_dominio.Ambito.licitacion,
            importlib.import_module("uuid").UUID(licitacion_id),
            tipo_propietario=trabajos_dominio.TipoPropietario.administracion,
            owner_id=cuentas.OWNER_ADMINISTRACION,
        )
        siguiente = "clasificacion"
        requisitos = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos")
        assert requisitos.status_code == 200
        assert requisitos.json()["total"] == 0
        assert cliente.get(f"{ruta}/{documento['id']}/bloques").json()["total"] == 0
    else:
        empresa = importlib.import_module("uuid").UUID(EMPRESA_SINT_A)
        trabajos = contenedor.trabajos.listar_ambito(
            trabajos_dominio.Ambito.repositorio,
            empresa,
            tipo_propietario=trabajos_dominio.TipoPropietario.empresa,
            owner_id=empresa,
        )
        siguiente = "indexacion"

    etapas = {d["id"]: sorted(t.etapa.value for t in trabajos if str(t.unidad_id) == d["id"]) for d in hijos}
    assert etapas == {h["id"]: sorted(["lectura", siguiente]) for h in hijos}
    assert [t.etapa.value for t in trabajos if str(t.unidad_id) == documento["id"]] == ["lectura"]


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:zip-anidado")
def test_zip_anidado(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    cotizacion, directo = _pdf("cotizacion"), _pdf("directo")
    contenido = _zip_sint(
        {
            "Proveedor 1.zip": _zip_sint({"SINT-cotizacion.pdf": cotizacion}),
            "carpeta/SINT-directo.pdf": directo,
            "desktop.ini": b"SINT ini",
            "carpeta/Thumbs.db": b"SINT thumbs",
            ".DS_Store": b"SINT ds",
            "__MACOSX/carpeta/._SINT-directo.pdf": b"SINT mac",
        }
    )
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "07. Cotizaciones.zip", contenido)

    _exigir_zip_procesado(documento)
    assert _rechazos(documento) == [], "los archivos del sistema se ignoran sin contarlos como rechazados"
    _exigir_hijos(
        "07. Cotizaciones.zip",
        hijos,
        {"Proveedor 1.zip/SINT-cotizacion.pdf": cotizacion, "carpeta/SINT-directo.pdf": directo},
    )
    assert len(_listado(cliente, ruta)) == 3, "el ZIP interno no es un documento"


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:zip-anidado")
def test_ruta_larga_recortada_por_la_izquierda(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    larga = "/".join(f"{letra * 200}" for letra in "abcdef") + "/SINT-largo.pdf"
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    _, hijos = _expandir(contenedor, cliente, ruta, "SINT-largo.zip", _zip_sint({larga: _pdf("largo")}))

    assert len(hijos) == 1
    nombre, ruta_interna = hijos[0]["nombre"], hijos[0]["ruta_interna"]
    assert len(nombre) == 1000
    assert f"SINT-largo.zip/{larga}".endswith(nombre)
    assert len(ruta_interna) == 1000
    assert larga.endswith(ruta_interna)


@pytest.mark.fr("FR-02")
@pytest.mark.fr("FR-03")
@pytest.mark.scenario("descomprimir-zip:mismo-resultado-en-el-repositorio-de-la-empresa")
def test_mismo_resultado_en_el_repositorio(
    cliente_admin: Any, cliente_sint_a: Any, cliente_sint_b: Any, contenedor: Any
) -> None:
    validos, contenido = _lote_con_un_invalido()
    documento, hijos = _expandir(contenedor, cliente_sint_a, RUTA_REPOSITORIO, "SINT-lote.zip", contenido)

    _exigir_zip_procesado(documento)
    assert _rechazos(documento) == [("SINT-anexos.rar", "formato_no_admitido")]
    _exigir_hijos("SINT-lote.zip", hijos, validos)

    prefijo = f"empresas/{EMPRESA_SINT_A}/"
    claves = contenedor.objetos.claves()
    assert len(claves) == 4
    assert all(clave.startswith(prefijo) for clave in claves), "todo lo guardado es de `SINT-A`"
    assert _listado(cliente_sint_b, RUTA_REPOSITORIO) == []
    assert cliente_admin.get(RUTA_REPOSITORIO).status_code == 403
    _, ruta_borrador = _ruta("licitacion", cliente_admin, cliente_sint_a)
    assert _listado(cliente_admin, ruta_borrador) == []
    ajeno = cliente_sint_b.get(f"{RUTA_REPOSITORIO}/{hijos[0]['id']}/contenido")
    assert ajeno.status_code == 404


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:formatos-no-admitidos-dentro-del-zip")
def test_formatos_no_admitidos_dentro_del_zip(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    valido = _pdf("formatos")
    contenido = _zip_sint(
        {"SINT-pliego.pdf": valido, "SINT-carta.doc": OLE + b"1", "SINT-a.xls": OLE + b"2", "SINT-b.XLSB": OLE + b"3"}
    )
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-formatos.zip", contenido)

    _exigir_zip_procesado(documento)
    assert _rechazos(documento) == [
        ("SINT-a.xls", "formato_no_admitido"),
        ("SINT-b.XLSB", "formato_no_admitido"),
        ("SINT-carta.doc", "formato_no_admitido"),
    ]
    _exigir_hijos("SINT-formatos.zip", hijos, {"SINT-pliego.pdf": valido})


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:formatos-no-admitidos-dentro-del-zip")
def test_orden_de_las_causas_por_entrada(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    """Ruta, límites del ZIP, formato, tamaño, firma y duplicado: cada entrada falla dos cosas y manda la primera."""
    # Se comprime a la mitad: pasa de 1 MB descomprimido sin que el ZIP pase de 1 MB ni la razón de 100:1.
    relleno = random.Random(46).randbytes(600_000).hex().encode()  # noqa: S311 - relleno reproducible
    grande_adjuntado = _pdf("grande") + b"\n" + relleno
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    assert _subir(cliente, ruta, ("SINT-grande.pdf", grande_adjuntado))["rechazados"] == []
    contenedor.umbrales = contenedor.umbrales.model_copy(update={"subida_max_archivo_mb": 1})
    ceros = bytes(MB // 2)

    casos = {
        "ruta-antes-que-formato": _zip_a_mano(("../SINT-fuera.rar", RAR)),
        "limite-antes-que-formato": _zip_a_mano(("SINT-bomba.rar", ceros)),
        "formato-antes-que-tamano": _zip_a_mano(("SINT-enorme.rar", relleno)),
        "tamano-antes-que-firma": _zip_a_mano(("SINT-no-es-pdf.pdf", relleno)),
        "tamano-antes-que-duplicado": _zip_a_mano(("SINT-repetido.pdf", grande_adjuntado)),
        "firma": _zip_a_mano(("SINT-falso.pdf", b"SINT no es un PDF")),
    }
    obtenido = {}
    for nombre, contenido in casos.items():
        documento, hijos = _expandir(contenedor, cliente, ruta, f"SINT-{nombre}.zip", contenido)
        _exigir_zip_procesado(documento)
        assert hijos == []
        obtenido[nombre] = _rechazos(documento)

    assert obtenido == {
        "ruta-antes-que-formato": [("../SINT-fuera.rar", "zip_ruta_insegura")],
        "limite-antes-que-formato": [("SINT-bomba.rar", "zip_limite_excedido")],
        "formato-antes-que-tamano": [("SINT-enorme.rar", "formato_no_admitido")],
        "tamano-antes-que-firma": [("SINT-no-es-pdf.pdf", "tamano_excedido")],
        "tamano-antes-que-duplicado": [("SINT-repetido.pdf", "tamano_excedido")],
        "firma": [("SINT-falso.pdf", "firma_no_coincide")],
    }


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:formatos-no-admitidos-sueltos")
@pytest.mark.parametrize("origen", ORIGENES)
def test_formatos_no_admitidos_sueltos(origen: str, cliente_admin: Any, cliente_sint_a: Any) -> None:
    cliente, ruta = _ruta(origen, cliente_admin, cliente_sint_a)
    cuerpo = _subir(
        cliente,
        ruta,
        ("SINT-carta.doc", OLE + b"1"),
        ("SINT-a.xls", OLE + b"2"),
        ("SINT-b.xlsb", OLE + b"3"),
        ("SINT-pliego.pdf", _pdf("sueltos")),
    )
    assert [g["nombre"] for g in cuerpo["guardados"]] == ["SINT-pliego.pdf"]
    assert [(r["nombre"], r["causa"]) for r in cuerpo["rechazados"]] == [
        ("SINT-carta.doc", "formato_no_admitido"),
        ("SINT-a.xls", "formato_no_admitido"),
        ("SINT-b.xlsb", "formato_no_admitido"),
    ]


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:formatos-no-admitidos-sueltos")
@pytest.mark.parametrize("origen", ORIGENES)
def test_solo_un_zip_de_verdad_se_admite_como_zip(
    origen: str, cliente_admin: Any, cliente_sint_a: Any, contenedor: Any
) -> None:
    """Un `.zip` sin la firma en el byte 0 se rechaza; un `.docx`, que es un ZIP por dentro, nunca se expande."""
    cliente, ruta = _ruta(origen, cliente_admin, cliente_sint_a)
    por_dentro = _zip_a_mano(("SINT-dentro.pdf", _pdf("docx")))
    cuerpo = _subir(
        cliente,
        ruta,
        ("SINT-falso.zip", _pdf("falso")),
        ("SINT-desplazado.zip", b"SINT" + por_dentro),
        ("SINT-oferta.docx", por_dentro),
    )
    assert [(r["nombre"], r["causa"]) for r in cuerpo["rechazados"] if r["nombre"].endswith(".zip")] == [
        ("SINT-falso.zip", "firma_no_coincide"),
        ("SINT-desplazado.zip", "firma_no_coincide"),
    ]
    _drenar(contenedor)
    # Desde S2-03 el `.docx` se admite: se lee como DOCX (y este no lo es por dentro), no se expande.
    assert [r["nombre"] for r in cuerpo["rechazados"] if r["nombre"].endswith(".docx")] == []
    (documento,) = _listado(cliente, ruta)
    assert documento["nombre"] == "SINT-oferta.docx"
    assert documento.get("tipo_contenido") == "archivo"
    assert documento["estado"] == "error_lectura"
    assert documento["causa_fallo"] == "lectura:docx_ilegible"


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:archivo-del-zip-ya-adjuntado")
@pytest.mark.parametrize("origen", ORIGENES)
def test_archivo_del_zip_ya_adjuntado(origen: str, cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    repetido, distinto = _pdf("repetido"), _pdf("distinto")
    cliente, ruta = _ruta(origen, cliente_admin, cliente_sint_a)
    (previo,) = _subir(cliente, ruta, ("SINT-previo.pdf", repetido))["guardados"]
    contenido = _zip_sint(
        {"SINT-repetido.pdf": repetido, "SINT-distinto.pdf": distinto, "carpeta/SINT-copia.pdf": distinto}
    )
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-lote.zip", contenido)

    _exigir_zip_procesado(documento)
    assert _rechazos(documento) == [("SINT-repetido.pdf", "duplicado"), ("carpeta/SINT-copia.pdf", "duplicado")]
    _exigir_hijos("SINT-lote.zip", hijos, {"SINT-distinto.pdf": distinto})
    ids = {r["ruta_interna"]: r["existente_id"] for r in documento["rechazados"]}
    assert ids["SINT-repetido.pdf"] in (None, previo["id"])
    assert ids["carpeta/SINT-copia.pdf"] in (None, hijos[0]["id"])
    assert len(_listado(cliente, ruta)) == 3


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:ruta-que-sale-del-directorio")
def test_ruta_que_sale_del_directorio(
    cliente_admin: Any,
    cliente_sint_a: Any,
    contenedor: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contenido = _fabrica("zip_con_ruta_insegura")
    temporales = tmp_path / "a" / "b"
    temporales.mkdir(parents=True)
    monkeypatch.setattr(tempfile, "tempdir", str(temporales))
    absoluto = Path("/tmp/SINT-absoluto.pdf")  # noqa: S108 - es la ruta que trae la fábrica
    assert not absoluto.exists()
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-rutas.zip", contenido)

    _exigir_zip_procesado(documento)
    assert _rechazos(documento) == [
        ("../SINT-fuera.pdf", "zip_ruta_insegura"),
        ("/tmp/SINT-absoluto.pdf", "zip_ruta_insegura"),  # noqa: S108
    ]
    assert len(hijos) == 1
    assert hijos[0]["estado"] == "procesado"
    assert not absoluto.exists()
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == [], "no queda nada fuera ni dentro del temporal"


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:ruta-que-sale-del-directorio")
def test_otras_rutas_inseguras(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    contenido = _zip_a_mano(
        ("carpeta/../../SINT-sube.pdf", _pdf("sube")),
        ("C:/SINT-unidad.pdf", _pdf("unidad")),
        ("SINT-bien.pdf", _pdf("bien")),
    )
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-rutas.zip", contenido)

    assert _rechazos(documento) == [
        ("C:/SINT-unidad.pdf", "zip_ruta_insegura"),
        ("carpeta/../../SINT-sube.pdf", "zip_ruta_insegura"),
    ]
    assert [h["ruta_interna"] for h in hijos] == ["SINT-bien.pdf"]


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:enlace-simbolico")
def test_enlace_simbolico(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    contenido = _fabrica("zip_con_enlace")
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-enlace.zip", contenido)

    _exigir_zip_procesado(documento)
    rechazos = _rechazos(documento)
    assert [causa for _, causa in rechazos] == ["zip_ruta_insegura"]
    assert rechazos[0][0], "el rechazo dice qué entrada es"
    assert rechazos[0][0] not in [h["ruta_interna"] for h in hijos]


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:enlace-simbolico")
def test_enlace_con_nombre_de_pdf(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    valido = _pdf("junto-al-enlace")
    contenido = _zip_a_mano(
        ("SINT-enlace.pdf", _pdf("destino")), ("SINT-bien.pdf", valido), enlaces=("SINT-enlace.pdf",)
    )
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-enlace.zip", contenido)

    assert _rechazos(documento) == [("SINT-enlace.pdf", "zip_ruta_insegura")]
    _exigir_hijos("SINT-enlace.zip", hijos, {"SINT-bien.pdf": valido})


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:bomba-de-descompresion")
def test_bomba_de_descompresion(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    contenido = _fabrica("zip_bomba", contenedor.umbrales.zip_razon_compresion_max * 10)
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-bomba.zip", contenido)

    _exigir_zip_procesado(documento)
    assert _rechazos(documento) == [("SINT-bomba.pdf", "zip_limite_excedido")]
    assert len(hijos) == 1, "la otra entrada sigue"
    assert hijos[0]["ruta_interna"] != "SINT-bomba.pdf"
    assert hijos[0]["estado"] == "procesado"


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:demasiadas-entradas")
def test_demasiadas_entradas(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    contenido = _fabrica("zip_con_entradas", contenedor.umbrales.zip_entradas_max + 1)
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-muchas.zip", contenido)

    _exigir_zip_procesado(documento)
    assert _rechazos(documento) == [("", "zip_limite_excedido")]
    assert hijos == []
    assert [e["id"] for e in _listado(cliente, ruta)] == [documento["id"]]
    assert len(contenedor.objetos.claves()) == 1, "solo queda el objeto del ZIP"


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:demasiadas-entradas")
def test_las_entradas_se_cuentan_en_todo_el_arbol(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    contenedor.umbrales = contenedor.umbrales.model_copy(update={"zip_entradas_max": 3})
    anidado = _zip_sint({"SINT-c.pdf": _pdf("c"), "SINT-d.pdf": _pdf("d")})
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    justo, hijos_justo = _expandir(
        contenedor, cliente, ruta, "SINT-justo.zip", _zip_sint({f"SINT-{n}.pdf": _pdf(n) for n in "xyz"})
    )
    assert _rechazos(justo) == []
    assert len(hijos_justo) == 3, "el límite se admite"

    pasado, hijos_pasado = _expandir(
        contenedor,
        cliente,
        ruta,
        "SINT-pasado.zip",
        _zip_sint({"SINT-a.pdf": _pdf("a"), "SINT-b.pdf": _pdf("b"), "SINT-n.zip": anidado}),
    )
    assert _rechazos(pasado) == [("", "zip_limite_excedido")]
    assert hijos_pasado == []


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:anidamiento-excesivo")
def test_anidamiento_excesivo(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    assert contenedor.umbrales.zip_anidamiento_max == 3
    contenido = _fabrica("zip_anidado", 4)
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-niveles.zip", contenido)

    _exigir_zip_procesado(documento)
    rechazos = _rechazos(documento)
    assert [causa for _, causa in rechazos] == ["zip_limite_excedido"]
    cuarto = rechazos[0][0]
    assert cuarto.lower().endswith(".zip")
    assert cuarto.count("/") == 2, f"el rechazado es el ZIP del cuarto nivel: {cuarto}"
    assert sorted(h["ruta_interna"].count("/") for h in hijos) == [0, 1, 2], "un PDF por cada uno de tres niveles"
    for hijo in hijos:
        assert hijo["nombre"] == f"SINT-niveles.zip/{hijo['ruta_interna']}"
        assert hijo["estado"] == "procesado"


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:zip-corrupto")
def test_zip_corrupto(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    corrupto = _fabrica("zip_corrupto")
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    (otro,) = _subir(cliente, ruta, ("SINT-pliego.pdf", _pdf("otro")))["guardados"]
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-roto.zip", corrupto)

    assert documento["estado"] == "error_lectura"
    assert documento["causa_fallo"] == "lectura:zip_ilegible"
    assert hijos == []
    estados = {e["id"]: e["estado"] for e in _listado(cliente, ruta)}
    assert estados == {documento["id"]: "error_lectura", otro["id"]: "procesado"}


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("descomprimir-zip:zip-corrupto")
def test_zip_corrupto_anidado_y_zip_vacio(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    """Corrupto por dentro solo rechaza esa entrada; un ZIP vacío (`PK\\x05\\x06`) es válido."""
    valido = _pdf("junto-al-roto")
    contenido = _zip_sint({"SINT-roto.zip": _fabrica("zip_corrupto"), "SINT-bien.pdf": valido})
    cliente, ruta = _ruta("licitacion", cliente_admin, cliente_sint_a)
    documento, hijos = _expandir(contenedor, cliente, ruta, "SINT-lote.zip", contenido)

    _exigir_zip_procesado(documento)
    assert _rechazos(documento) == [("SINT-roto.zip", "zip_ilegible")]
    _exigir_hijos("SINT-lote.zip", hijos, {"SINT-bien.pdf": valido})

    vacio, sin_hijos = _expandir(contenedor, cliente, ruta, "SINT-vacio.zip", _zip_sint({}))
    _exigir_zip_procesado(vacio)
    assert _rechazos(vacio) == []
    assert sin_hijos == []
