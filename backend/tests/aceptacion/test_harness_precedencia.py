"""Aceptación de la partición `dev`, la precedencia y el OCR en el harness (EBI-102, `harness-precedencia`, FR-26).

Caja negra sobre `## Public interface` de `design.md`. El gold set es una carpeta sintética en `tmp_path` (procesos
`SINT-`), pasada en `variables`; nunca se lee la carpeta real. La API es un doble HTTP en memoria
(`httpx.MockTransport`) que responde con los modelos de `secopilot.contrato`, así que sus campos son los reales:
`Documento.rol|version|vigencia.efectivo`, `paginas_requieren_ocr`, `Requisito.documento_nombre|documento_vigente`,
`Bloque.texto_extraccion` y `Ejecucion.ocr_segundos_por_pagina|ocr_paginas_en_paralelo`. Como la API real, el doble
guarda el nombre base del archivo subido (`sub/a.pdf` queda como `a.pdf`) y nombra los hijos de un ZIP
`<zip>/<ruta interna>`.

Supuestos que el design no fija:
- El `agregado` de `<fecha>-dev.json` usa las mismas claves que `gold` (`anotados`, `propuestas`, `emparejados`,
  `precision`, `recall`).
- Todos los documentos anotados llevan un `tramo` explícito (no se prueba la forma de «documento entero»).
- `"documentos"` del informe cuenta los archivos subidos, no los hijos que salen de un ZIP.
"""

import email
import hashlib
import importlib
import json
import mimetypes
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import date
from email.policy import HTTP
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

import httpx
import pytest

from secopilot.contrato.documentos import Documento, ListaBloques, ListaDocumentos, ResultadoSubida
from secopilot.contrato.ejecuciones import Ejecucion
from secopilot.contrato.licitaciones import FichasProceso, Licitacion
from secopilot.contrato.requisitos import ListaRequisitos, Requisito
from tests.aceptacion.conftest import CABECERA_CSRF, CLAVE_ADMIN
from tests.fabricas.pdf import pliego_sint
from tests.fabricas.zip import zip_sint

CHANGE = "harness-precedencia"
HOY = date(2026, 12, 30)
FECHA = HOY.isoformat()
VARIABLE_GOLD = "SECOPILOT_GOLD_DIR"
INSTANTE = "2026-12-30T10:00:00-05:00"


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _texto(palabra: str) -> str:
    """Un requisito sintético que no comparte con los demás más que el prefijo: solape muy por debajo de 0,5."""
    return "SINT " + " ".join([palabra] * 6)


def _id(*partes: str) -> str:
    return str(uuid5(NAMESPACE_URL, "/".join(partes)))


# --- Doble de la API -------------------------------------------------------------------------------------------


@dataclass
class Doc:
    """Lo que la API acaba dando de un documento, por el nombre con el que queda guardado."""

    paginas: int = 1
    ocr: tuple[int, ...] = ()
    rol: str = "pliego"
    version: str = "unica"
    vigente: bool = True
    formato: str = "pdf"
    # (texto_literal, pagina, tipo, categoria)
    requisitos: list[tuple[str, int, str, str]] = field(default_factory=list)
    # (pagina, texto, texto_extraccion) de filas de tabla
    filas: list[tuple[int, str, str | None]] = field(default_factory=list)
    hijos: tuple[str, ...] = ()


def _prop(
    palabra: str, pagina: int, tipo: str = "habilitante", categoria: str = "tecnica"
) -> tuple[str, int, str, str]:
    return (_texto(palabra), pagina, tipo, categoria)


@dataclass
class Simulacion:
    """`abrir_api` de prueba: una API nueva y vacía por repetición, con lo que cada una recibió."""

    procesos: dict[str, dict[str, Doc]]
    # Por proceso, (segundos por página, páginas en paralelo) de cada repetición.
    ocr: dict[str, list[tuple[float | None, int | None]]] = field(default_factory=dict)
    aperturas: list["ApiSimulada"] = field(default_factory=list)

    def __call__(self) -> AbstractContextManager[Any]:
        return self._abrir()

    @contextmanager
    def _abrir(self) -> Iterator[Any]:
        api = ApiSimulada(self)
        self.aperturas.append(api)
        with httpx.Client(
            base_url="http://sint", headers=CABECERA_CSRF, transport=httpx.MockTransport(api.responder)
        ) as http:
            yield _importar("secopilot.harness.entorno").Api(http=http, esperar=api.avanzar)


class ApiSimulada:
    def __init__(self, simulacion: Simulacion) -> None:
        self.simulacion = simulacion
        self.codigos: list[str] = []
        self.subidas: list[tuple[str, str]] = []  # (nombre en el multipart, tipo MIME)
        self.guardados: list[tuple[str, str, int, bool]] = []  # (nombre guardado, huella, tamaño, es hijo de ZIP)
        self.paso = 0

    def avanzar(self) -> None:
        """Paso 1: se expanden los ZIP (hijos en cola). Paso 2: todo procesado y la ejecución terminada."""
        self.paso += 1

    @property
    def codigo(self) -> str:
        return self.codigos[-1]

    def _docs(self) -> dict[str, Doc]:
        return self.simulacion.procesos[self.codigo]

    def _terminada(self) -> bool:
        hay_zip = any(self._docs()[n].hijos for n, *_ in self.guardados)
        return bool(self.guardados) and self.paso >= (2 if hay_zip else 1)

    def _listado(self) -> list[tuple[str, str, int, str | None]]:
        """(nombre, huella, tamaño, zip de origen) de los documentos visibles ahora."""
        visibles: list[tuple[str, str, int, str | None]] = []
        for nombre, huella, tamano, _ in self.guardados:
            visibles.append((nombre, huella, tamano, None))
            if self.paso >= 1:
                for hijo in self._docs()[nombre].hijos:
                    visibles.append((hijo, hashlib.sha256(hijo.encode()).hexdigest(), 100, nombre))
        return visibles

    def _estado(self, origen: str | None) -> str:
        if self.paso == 0 or (origen is not None and self.paso < 2):
            return "en_cola"
        return "procesado"

    def _documento(self, nombre: str, huella: str, tamano: int, origen: str | None) -> Documento:
        doc = self._docs()[nombre]
        estado = self._estado(origen)
        leido = estado == "procesado" and not doc.hijos

        def corregible(valor: str, sistema: str) -> dict[str, Any]:
            return {"sistema": sistema, "usuario": valor if valor != sistema else None, "efectivo": valor}

        return Documento.model_validate(
            {
                "id": _id(self.codigo, nombre),
                "nombre": nombre,
                "huella_sha256": huella,
                "tamano_bytes": tamano,
                "estado": estado,
                "formato": "zip" if doc.hijos else doc.formato,
                "tipo_contenido": "zip" if doc.hijos else "archivo",
                "origen_zip_id": None if origen is None else _id(self.codigo, origen),
                "ruta_interna": None if origen is None else nombre.removeprefix(f"{origen}/"),
                "paginas": doc.paginas if leido else None,
                "paginas_requieren_ocr": list(doc.ocr) if leido else None,
                "paginas_sin_extraer": [] if leido else None,
                "requisitos_descartados": 0 if leido else None,
                # La versión efectiva es la que vale: la del sistema dice «unica» aunque el usuario la corrigiera.
                "rol": None if doc.hijos else corregible(doc.rol, doc.rol),
                "version": None if doc.hijos else corregible(doc.version, "unica"),
                "vigencia": None
                if doc.hijos
                else corregible("vigente" if doc.vigente else "sustituido", "vigente" if doc.vigente else "sustituido"),
            }
        )

    def _requisitos(self) -> list[Requisito]:
        salida = []
        for nombre, _, _, origen in self._listado():
            if self._estado(origen) != "procesado":
                continue
            doc = self._docs()[nombre]
            for i, (texto, pagina, tipo, categoria) in enumerate(doc.requisitos):
                salida.append(
                    Requisito.model_validate(
                        {
                            "id": _id(self.codigo, nombre, str(i)),
                            "documento_id": _id(self.codigo, nombre),
                            "documento_nombre": nombre,
                            "texto_literal": texto,
                            "pagina": pagina,
                            "localizador": f"p. {pagina}",
                            "bloque_id": _id(self.codigo, nombre, "bloque", str(pagina), "0"),
                            "tipo": tipo,
                            "categoria": categoria,
                            "fragmento_citado": texto,
                            "estado_revision": "validado_automaticamente",
                            "documento_vigente": doc.vigente,
                            "huella": hashlib.sha256(f"{nombre}{i}".encode()).hexdigest(),
                        }
                    )
                )
        return salida

    def _bloques(self, documento_id: str) -> list[dict[str, Any]]:
        for nombre, *_ in self._listado():
            if _id(self.codigo, nombre) != documento_id:
                continue
            doc = self._docs()[nombre]
            por_pagina: dict[int, list[tuple[str, str, str | None]]] = {}
            for texto, pagina, _, _ in doc.requisitos:
                por_pagina.setdefault(pagina, []).append(("texto", texto, None))
            for pagina, texto, extraccion in doc.filas:
                por_pagina.setdefault(pagina, []).append(("fila_tabla", texto, extraccion))
            return [
                {
                    "id": _id(self.codigo, nombre, "bloque", str(pagina), str(orden)),
                    "documento_id": documento_id,
                    "pagina": pagina,
                    "orden": orden,
                    "tipo": tipo,
                    "texto": texto,
                    "caja": None,
                    "localizador": f"p. {pagina}",
                    "seccion": None,
                    "texto_extraccion": extraccion,
                }
                for pagina, bloques in sorted(por_pagina.items())
                for orden, (tipo, texto, extraccion) in enumerate(bloques)
            ]
        return []

    def _ficha(self, codigo: str) -> dict[str, Any]:
        return {
            "codigo": codigo,
            "nombre": "SINT proceso",
            "descripcion": None,
            "referencia": None,
            "entidad": "SINT entidad",
            "fase": None,
            "fecha_cierre": None,
            "presupuesto_oficial": None,
            "url": f"https://sint.invalid/{codigo}",
        }

    def _licitacion(self) -> Licitacion:
        vacio = {"sistema": None, "usuario": None, "efectivo": None}
        return Licitacion.model_validate(
            {
                "id": _id(self.codigo),
                "codigo": self.codigo,
                "estado": "borrador",
                "ficha": self._ficha(self.codigo),
                "fecha_cierre": vacio,
                "presupuesto_oficial": vacio,
                "creada_en": INSTANTE,
                "publicada_en": None,
                "ultima_ejecucion_id": _id(self.codigo, "ejecucion") if self.guardados else None,
            }
        )

    def _ejecucion(self) -> Ejecucion:
        rep = sum(a.codigos[-1:] == [self.codigo] for a in self.simulacion.aperturas[: self._indice()])
        tiempos = self.simulacion.ocr.get(self.codigo)
        segundos, paralelo = tiempos[rep] if tiempos else (None, None)
        fin = INSTANTE if self._terminada() else None
        return Ejecucion.model_validate(
            {
                "id": _id(self.codigo, "ejecucion"),
                "commit": "SINT-commit",
                "modelos": ["SINT-modelo"],
                "prompts": {"extraccion": "SINT-v1"},
                "hash_prompts": "SINT-hash",
                "parametros": {"hash_umbrales": "SINT-umbrales"},
                "inicio": INSTANTE,
                "fin": fin,
                "duracion_s": 1.0 if fin else None,
                "etapas": [
                    {"etapa": e, "elementos": 1, "duracion_s": 1.0, "reintentos": 0, "fallidos": 0}
                    for e in ("lectura", "extraccion", "validacion")
                ],
                "tokens_entrada": 10,
                "tokens_salida": 5,
                "coste_usd": None,
                "precios_fecha": None,
                "ocr_segundos_por_pagina": segundos,
                "ocr_paginas_en_paralelo": paralelo,
            }
        )

    def _indice(self) -> int:
        return self.simulacion.aperturas.index(self)

    def _subir(self, peticion: httpx.Request) -> httpx.Response:
        cabecera = f"Content-Type: {peticion.headers['content-type']}\r\n\r\n".encode()
        mensaje: Any = email.message_from_bytes(cabecera + peticion.read(), policy=HTTP)
        nuevos, rechazados = [], []
        for parte in mensaje.iter_parts():
            nombre = str(parte.get_filename())
            contenido = parte.get_payload(decode=True)
            self.subidas.append((nombre, parte.get_content_type()))
            base = nombre.replace("\\", "/").rsplit("/", 1)[-1]
            huella = hashlib.sha256(contenido).hexdigest()
            if any(h == huella for _, h, _, _ in self.guardados):
                rechazados.append({"nombre": base, "causa": "duplicado"})
                continue
            if base not in self._docs():
                rechazados.append({"nombre": base, "causa": "formato_no_admitido"})
                continue
            self.guardados.append((base, huella, len(contenido), False))
            nuevos.append(self._documento(base, huella, len(contenido), None))
        cuerpo = ResultadoSubida.model_validate(
            {"guardados": [d.model_dump(mode="json") for d in nuevos], "rechazados": rechazados}
        )
        return httpx.Response(201, json=cuerpo.model_dump(mode="json"))

    def responder(self, peticion: httpx.Request) -> httpx.Response:
        ruta = peticion.url.path.removeprefix("/api/v1/").split("/")
        consulta = peticion.url.params
        desde = int(consulta.get("desplazamiento", "0"))
        hasta = desde + int(consulta.get("limite", "50"))

        def ok(modelo: Any, estado: int = 200) -> httpx.Response:
            return httpx.Response(estado, json=modelo.model_dump(mode="json"))

        match peticion.method, ruta:
            case "POST", ["sesion"]:
                return httpx.Response(200, json={})
            case "GET", ["secop", "procesos"]:
                return ok(FichasProceso.model_validate({"fichas": [self._ficha(consulta["codigo"])]}))
            case "POST", ["licitaciones"]:
                self.codigos.append(json.loads(peticion.read())["codigo"])
                return ok(self._licitacion(), 201)
            case "GET", ["licitaciones", _]:
                return ok(self._licitacion())
            case "POST", ["licitaciones", _, "documentos"]:
                return self._subir(peticion)
            case "GET", ["licitaciones", _, "documentos"]:
                documentos = [self._documento(*d) for d in self._listado()]
                return ok(ListaDocumentos(elementos=documentos, total=len(documentos)))
            case "GET", ["licitaciones", _, "documentos", documento_id, "bloques"]:
                bloques = self._bloques(str(UUID(documento_id)))
                if "pagina" in consulta:
                    bloques = [b for b in bloques if b["pagina"] == int(consulta["pagina"])]
                return ok(ListaBloques.model_validate({"elementos": bloques[desde:hasta], "total": len(bloques)}))
            case "GET", ["licitaciones", _, "requisitos"]:
                requisitos = self._requisitos()
                if "documento_id" in consulta:
                    requisitos = [r for r in requisitos if str(r.documento_id) == consulta["documento_id"]]
                if consulta.get("solo_vigentes", "").lower() in ("true", "1"):
                    requisitos = [r for r in requisitos if r.documento_vigente]
                return ok(ListaRequisitos(elementos=requisitos[desde:hasta], total=len(requisitos)))
            case "GET", ["licitaciones", _, "ejecuciones", _]:
                return ok(self._ejecucion())
        return httpx.Response(404, json={})


# --- Carpeta sintética del gold set ------------------------------------------------------------------------------


def _anotado(id: str, documento: str, pagina: int, palabra: str) -> dict[str, Any]:
    return {
        "id": id,
        "documento": documento,
        "pagina": pagina,
        "texto": _texto(palabra),
        "tipo": "habilitante",
        "categoria": "tecnica",
    }


def _gold(
    codigo: str,
    documentos: dict[str, tuple[int, int]],
    requisitos: list[dict[str, Any]],
    celdas: list[dict[str, Any]] | None = None,
    muestreo: bool = False,
) -> dict[str, Any]:
    return {
        "proceso": codigo,
        "muestreo_especificaciones": muestreo,
        "documentos": {nombre: {"tramo": list(tramo)} for nombre, tramo in documentos.items()},
        "requisitos": requisitos,
        "celdas": celdas or [],
    }


def _escribir(raiz: Path, gold: dict[str, Any], archivos: list[str], particion: str = "dev") -> None:
    """La anotación `<particion>/anotaciones/<código>.json` y los archivos de `<código>/1-Pliegos/`."""
    codigo = gold["proceso"]
    anotaciones = raiz / particion / "anotaciones"
    anotaciones.mkdir(parents=True, exist_ok=True)
    (anotaciones / f"{codigo}.json").write_text(json.dumps(gold), encoding="utf-8")
    for relativo in archivos:
        ruta = raiz / codigo / "1-Pliegos" / relativo
        ruta.parent.mkdir(parents=True, exist_ok=True)
        marca = f"SINT {codigo} {relativo}"
        if relativo.endswith(".pdf"):
            ruta.write_bytes(pliego_sint(texto=marca))
        elif relativo.endswith(".zip"):
            ruta.write_bytes(zip_sint({"SINT-formato.pdf": pliego_sint(texto=marca)}))
        else:
            ruta.write_bytes(marca.encode())


def _argv(salida: Path, *extra: str) -> list[str]:
    return ["--conjunto", "dev", "--salida", str(salida), *extra]


def _variables(raiz: Path | None) -> dict[str, str]:
    variables = {"SECOPILOT_CLAVE_ADMIN": CLAVE_ADMIN}
    if raiz is not None:
        variables[VARIABLE_GOLD] = str(raiz)
    return variables


def _ejecutar(argv: list[str], simulacion: Simulacion, variables: dict[str, str]) -> Any:
    ejecutar = _importar("secopilot.harness.eval").ejecutar
    try:
        return ejecutar(argv, abrir_api=simulacion, variables=variables, hoy=HOY)
    except SystemExit as error:
        pytest.fail(f"el harness rechazó los argumentos {argv} con código {error.code}")


def _json(salida: Path, nombre: str) -> dict[str, Any]:
    ruta = salida / f"{FECHA}-{nombre}.json"
    assert ruta.is_file(), f"falta {ruta.name}; hay {sorted(p.name for p in salida.glob('*'))}"
    datos: dict[str, Any] = json.loads(ruta.read_text(encoding="utf-8"))
    return datos


def _markdown(salida: Path, nombre: str) -> str:
    ruta = salida / f"{FECHA}-{nombre}.md"
    assert ruta.is_file(), f"falta {ruta.name}"
    return ruta.read_text(encoding="utf-8")


def _sin_textos(salida: Path, capsys: pytest.CaptureFixture[str], prohibidos: list[str]) -> None:
    """Ni los informes ni la consola llevan texto del gold o de los documentos."""
    consola = capsys.readouterr()
    contenidos = [consola.out, consola.err, *(p.read_text(encoding="utf-8") for p in salida.glob("*"))]
    for prohibido in prohibidos:
        assert not any(prohibido.lower() in c.lower() for c in contenidos), f"se filtra texto: {prohibido!r}"


def _correr_uno(
    tmp_path: Path,
    codigo: str,
    gold: dict[str, Any],
    docs: dict[str, Doc],
    repeticiones: int = 1,
    ocr: list[tuple[float | None, int | None]] | None = None,
) -> tuple[dict[str, Any], str, Path]:
    raiz, salida = tmp_path / "oro-sint", tmp_path / "salida"
    _escribir(raiz, gold, list(docs))
    simulacion = Simulacion({codigo: docs}, ocr={codigo: ocr} if ocr else {})
    _ejecutar(_argv(salida, "--repeticiones", str(repeticiones)), simulacion, _variables(raiz))
    return _json(salida, codigo), _markdown(salida, codigo), salida


# --- Recorrer la partición ---------------------------------------------------------------------------------------


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:dos-procesos-en-dev")
def test_dos_procesos_en_dev(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    raiz, salida = tmp_path / "oro-sint", tmp_path / "salida"
    uno, dos = "SINT-PROC-001", "SINT-PROC-002"
    zip_hijo = "SINT-anexos.zip/SINT-formato.pdf"
    gold_uno = _gold(
        uno,
        {"SINT-pliego.pdf": (1, 1), "SINT-anexo.pdf": (1, 1), zip_hijo: (1, 1)},
        [
            _anotado("A1", "SINT-pliego.pdf", 1, "garantia"),
            _anotado("A2", "SINT-anexo.pdf", 1, "balance"),
            _anotado("A3", zip_hijo, 1, "cronograma"),
        ],
    )
    gold_dos = _gold(
        dos,
        {"SINT-pliego.pdf": (1, 1)},
        [
            _anotado(f"B{i}", "SINT-pliego.pdf", 1, p)
            for i, p in enumerate(["poliza", "vehiculo", "laboratorio", "herramienta", "dotacion"])
        ],
    )
    # El segundo código se escribe primero: el recorrido es por orden de código, no de creación.
    _escribir(raiz, gold_dos, ["SINT-pliego.pdf"])
    _escribir(
        raiz,
        gold_uno,
        [
            "SINT-pliego.pdf",
            "sub/SINT-anexo.pdf",
            "SINT-anexos.zip",
            ".SINT-oculto.pdf",
            "desktop.ini",
            "sub/.DS_Store",
        ],
    )
    anotaciones = raiz / "dev" / "anotaciones"
    (anotaciones / f"{uno}__SINT-perfil.json").write_text('{"pares": []}', encoding="utf-8")
    # Un proceso anotado en otra partición no se recorre.
    _escribir(raiz, _gold("SINT-PROC-099", {}, []), ["SINT-pliego.pdf"], particion="test")

    simulacion = Simulacion(
        {
            uno: {
                "SINT-pliego.pdf": Doc(requisitos=[_prop("garantia", 1)]),
                "SINT-anexo.pdf": Doc(rol="anexo_tecnico", requisitos=[_prop("balance", 1)]),
                "SINT-anexos.zip": Doc(hijos=(zip_hijo,)),
                zip_hijo: Doc(rol="formato", requisitos=[_prop("cronograma", 1)]),
            },
            dos: {"SINT-pliego.pdf": Doc(requisitos=[_prop("poliza", 1), _prop("uniforme", 1)])},
        }
    )
    _ejecutar(_argv(salida), simulacion, _variables(raiz))

    assert [a.codigos for a in simulacion.aperturas] == [[uno], [uno], [dos], [dos]], (
        "un borrador por proceso y repetición (dos por defecto), por orden de código, sin pares ni la partición test"
    )
    for api in simulacion.aperturas[:2]:
        assert sorted(nombre for nombre, _ in api.subidas) == [
            "SINT-anexos.zip",
            "SINT-pliego.pdf",
            "sub/SINT-anexo.pdf",
        ], "todos los archivos de 1-Pliegos/, con su ruta relativa, sin ocultos ni desktop.ini"
        for nombre, tipo in api.subidas:
            assert tipo == (mimetypes.guess_type(nombre)[0] or "application/octet-stream"), nombre
    assert [n for n, _ in simulacion.aperturas[2].subidas] == ["SINT-pliego.pdf"]

    informe_uno, informe_dos = _json(salida, uno), _json(salida, dos)
    _markdown(salida, uno)
    _markdown(salida, dos)
    _markdown(salida, "dev")
    for informe, codigo, subidos in ((informe_uno, uno, 3), (informe_dos, dos, 1)):
        assert informe["proceso"] == codigo
        assert informe["conjunto"] == "dev"
        assert informe["documentos"] == subidos
        assert len(informe["repeticiones"]) == 2
    # El proceso 1 espera al hijo del ZIP: sin él serían 2 propuestas.
    assert (informe_uno["gold"]["anotados"], informe_uno["gold"]["propuestas"]) == (3, 3)
    assert informe_uno["gold"]["emparejados"] == 3
    assert (informe_dos["gold"]["anotados"], informe_dos["gold"]["propuestas"]) == (5, 2)
    assert informe_dos["gold"]["emparejados"] == 1

    conjunto = _json(salida, "dev")
    assert conjunto["conjunto"] == "dev"
    assert conjunto["fecha"] == FECHA
    assert [p["proceso"] for p in conjunto["procesos"]] == [uno, dos]
    for fila in conjunto["procesos"]:
        assert fila["informe"].startswith(f"{FECHA}-{fila['proceso']}.")
        assert (salida / fila["informe"]).is_file()
    agregado = conjunto["agregado"]
    assert (agregado["anotados"], agregado["propuestas"], agregado["emparejados"]) == (8, 5, 4)
    assert agregado["precision"] == pytest.approx(4 / 5), "micropromedio; el promedio por proceso daría 0,75"
    assert agregado["recall"] == pytest.approx(4 / 8), "micropromedio; el promedio por proceso daría 0,60"

    _sin_textos(
        salida,
        capsys,
        [_texto(p) for p in ("garantia", "balance", "cronograma", "poliza", "vehiculo", "uniforme")],
    )


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:dos-procesos-en-dev")
def test_un_gold_v0_en_dev_se_rechaza_sin_copiar_su_texto(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    raiz, salida = tmp_path / "oro-sint", tmp_path / "salida"
    sin_documento = _anotado("A1", "SINT-pliego.pdf", 1, "garantia")
    del sin_documento["documento"]
    _escribir(raiz, _gold("SINT-PROC-001", {"SINT-pliego.pdf": (1, 1)}, [sin_documento]), ["SINT-pliego.pdf"])
    invalido = _importar("secopilot.harness.gold").GoldInvalido
    simulacion = Simulacion({"SINT-PROC-001": {"SINT-pliego.pdf": Doc()}})

    with pytest.raises(invalido) as error:
        _ejecutar(_argv(salida), simulacion, _variables(raiz))
    assert "garantia" not in str(error.value).lower()
    consola = capsys.readouterr()
    assert "garantia" not in (consola.out + consola.err).lower()


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:sin-carpeta-del-gold-set")
@pytest.mark.parametrize("carpeta", [None, "no-existe"], ids=["sin-variable", "carpeta-inexistente"])
def test_sin_carpeta_del_gold_set(tmp_path: Path, carpeta: str | None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VARIABLE_GOLD, raising=False)
    salida = tmp_path / "salida"
    simulacion = Simulacion({})
    error_harness = _importar("secopilot.harness.cliente").ErrorHarness

    with pytest.raises(error_harness) as error:
        _ejecutar(_argv(salida), simulacion, _variables(None if carpeta is None else tmp_path / carpeta))
    assert VARIABLE_GOLD in str(error.value)
    assert simulacion.aperturas == [], "no se crea ningún borrador"


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:sin-carpeta-del-gold-set")
def test_sin_carpeta_del_gold_set_la_cli_sale_con_codigo_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(VARIABLE_GOLD, str(tmp_path / "no-existe"))
    monkeypatch.setenv("SECOPILOT_CLAVE_ADMIN", CLAVE_ADMIN)
    main = _importar("secopilot.harness.eval").main
    try:
        codigo = main(_argv(tmp_path / "salida", "--api", "http://127.0.0.1:9"))
    except SystemExit as error:
        codigo = error.code
    assert codigo == 1
    assert VARIABLE_GOLD in capsys.readouterr().err


def _error_de_uso(tmp_path: Path, argv: list[str], capsys: pytest.CaptureFixture[str]) -> str:
    """Ejecuta y exige un error de uso de argparse que entienda `--conjunto`; devuelve su línea de error."""
    raiz = tmp_path / "oro-sint"
    raiz.mkdir(exist_ok=True)
    simulacion = Simulacion({})
    ejecutar = _importar("secopilot.harness.eval").ejecutar
    with pytest.raises(SystemExit) as salida:
        ejecutar(argv, abrir_api=simulacion, variables=_variables(raiz), hoy=HOY)
    assert salida.value.code == 2
    assert simulacion.aperturas == []
    mensaje = capsys.readouterr().err.split("error:", 1)[-1]
    assert "unrecognized arguments" not in mensaje, "`--conjunto` todavía no existe"
    return mensaje


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:particion-test")
def test_particion_test(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mensaje = _error_de_uso(tmp_path, ["--conjunto", "test", "--salida", str(tmp_path / "salida")], capsys)
    assert "test" in mensaje
    assert "S8-02" in mensaje


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:conjunto-y-proceso-a-la-vez")
@pytest.mark.parametrize(
    "extra",
    [
        ["--proceso", "SINT-PROC-001"],
        ["--pliego", "SINT-pliego.pdf"],
        ["--gold", "SINT-gold.json"],
        ["--tramo", "1-2"],
        ["--humo", "--api", "http://127.0.0.1:9", "--pliego", "SINT-pliego.pdf"],
    ],
    ids=["proceso", "pliego", "gold", "tramo", "humo"],
)
def test_conjunto_y_proceso_a_la_vez(tmp_path: Path, extra: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    mensaje = _error_de_uso(tmp_path, _argv(tmp_path / "salida", *extra), capsys)
    assert "--conjunto" in mensaje


# --- Precedencia -------------------------------------------------------------------------------------------------

PROCESO = "SINT-PROC-001"
PROYECTO, DEFINITIVO, ANEXO = "SINT-proyecto.pdf", "SINT-definitivo.pdf", "SINT-anexo.pdf"
PALABRAS_PRECEDENCIA = ("garantia", "balance", "cronograma", "poliza")


def _correr_precedencia(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], del_proyecto: Doc
) -> tuple[dict[str, Any], str]:
    """Tres anotados en el definitivo y uno en un anexo definitivo sin proyecto de su rol (fuera del denominador).

    La tercera propuesta del definitivo cae en otra página que su anotado: la precedencia empareja por texto, así que
    cuenta, aunque para el recall no empareje.
    """
    gold = _gold(
        PROCESO,
        {DEFINITIVO: (1, 2), ANEXO: (1, 1)},
        [
            _anotado("A1", DEFINITIVO, 1, "garantia"),
            _anotado("A2", DEFINITIVO, 1, "balance"),
            _anotado("A3", DEFINITIVO, 1, "cronograma"),
            _anotado("A4", ANEXO, 1, "poliza"),
        ],
    )
    docs = {
        PROYECTO: del_proyecto,
        DEFINITIVO: Doc(
            paginas=2,
            version="definitivo",
            requisitos=[_prop("garantia", 1), _prop("balance", 1), _prop("cronograma", 2)],
        ),
        ANEXO: Doc(rol="anexo_tecnico", version="definitivo", requisitos=[_prop("poliza", 1)]),
    }
    informe, markdown, salida = _correr_uno(tmp_path, PROCESO, gold, docs)
    _sin_textos(salida, capsys, [_texto(p) for p in PALABRAS_PRECEDENCIA])
    return informe["gold"], markdown


def _precedencia(numerador: int, denominador: int, con: int, sin_contar: int) -> dict[str, Any]:
    return {
        "aplica": True,
        "numerador": numerador,
        "denominador": denominador,
        "proporcion": pytest.approx(numerador / denominador),
        "con_propuesta_de_sustituido": con,
        "propuestas_de_sustituido_sin_contar": sin_contar,
    }


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:precedencia-aplicada")
def test_precedencia_aplicada(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    gold, _ = _correr_precedencia(tmp_path, capsys, Doc(version="proyecto", vigente=False))
    assert gold["precedencia"] == _precedencia(3, 3, con=0, sin_contar=0)
    assert gold["emparejados"] == 3, "garantia, balance y poliza; cronograma está en otra página"


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:requisito-duplicado-desde-el-sustituido")
def test_requisito_duplicado_desde_el_sustituido(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    fuga = Doc(paginas=2, version="proyecto", vigente=True, requisitos=[_prop("balance", 2)])
    gold, _ = _correr_precedencia(tmp_path, capsys, fuga)
    assert gold["precedencia"] == _precedencia(2, 3, con=1, sin_contar=0)


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:propuesta-del-sustituido-que-no-cuenta")
def test_propuesta_del_sustituido_que_no_cuenta(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sustituido = Doc(version="proyecto", vigente=False, requisitos=[_prop("balance", 1)])
    gold, _ = _correr_precedencia(tmp_path, capsys, sustituido)
    assert gold["precedencia"] == _precedencia(3, 3, con=0, sin_contar=1)
    assert gold["propuestas"] == 4, "tres del definitivo y una del anexo; la del proyecto no entra en la precisión"


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:sin-proyecto-y-definitivo")
def test_sin_proyecto_y_definitivo(tmp_path: Path) -> None:
    # Hay un definitivo y un proyecto, pero de roles distintos.
    gold = _gold(PROCESO, {DEFINITIVO: (1, 1)}, [_anotado("A1", DEFINITIVO, 1, "garantia")])
    docs = {
        DEFINITIVO: Doc(version="definitivo", requisitos=[_prop("garantia", 1)]),
        ANEXO: Doc(rol="anexo_tecnico", version="proyecto"),
    }
    informe, markdown, _ = _correr_uno(tmp_path, PROCESO, gold, docs)
    precedencia = informe["gold"]["precedencia"]
    assert precedencia["aplica"] is False
    assert (precedencia["numerador"], precedencia["denominador"]) == (0, 0)
    assert precedencia["proporcion"] is None
    assert "no aplica" in markdown.lower()


# --- Texto nativo y OCR ------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:paginas-nativas-y-de-ocr")
def test_paginas_nativas_y_de_ocr(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf, docx, previo = "SINT-pliego.pdf", "SINT-anexo.docx", "SINT-previo.pdf"
    gold = _gold(
        PROCESO,
        {pdf: (1, 2), docx: (1, 2)},
        [
            _anotado("N1", pdf, 1, "garantia"),
            _anotado("N2", pdf, 1, "balance"),
            _anotado("N3", docx, 2, "cronograma"),
            _anotado("O1", pdf, 2, "poliza"),
            _anotado("O2", pdf, 2, "vehiculo"),
            _anotado("O3", pdf, 2, "laboratorio"),
        ],
        muestreo=True,
    )
    docs = {
        pdf: Doc(
            paginas=3,
            ocr=(2,),
            requisitos=[
                _prop("garantia", 1),  # nativo, acierto
                _prop("uniforme", 1),  # nativo, falso positivo
                _prop("andamio", 1, "especificacion_tecnica"),  # especificación muestreada sin pareja: no cuenta
                _prop("poliza", 2),  # OCR, acierto
                _prop("vehiculo", 2),  # OCR, acierto
                _prop("campamento", 3),  # fuera del tramo
            ],
        ),
        # La unidad 2 de un DOCX es nativa aunque la página 2 del PDF sea de OCR.
        docx: Doc(
            paginas=2,
            formato="docx",
            rol="anexo_tecnico",
            requisitos=[
                _prop("cronograma", 2),  # nativo, acierto
                _prop("balance", 1),  # el anotado N2 es del PDF: aquí es un falso positivo
            ],
        ),
        previo: Doc(rol="estudio_previo", requisitos=[_prop("escalera", 1)]),  # documento sin anotar
    }
    informe, _, salida = _correr_uno(tmp_path, PROCESO, gold, docs)
    metricas = informe["gold"]
    nativo, ocr = metricas["por_origen"]["nativo"], metricas["por_origen"]["ocr"]
    assert (nativo["anotados"], nativo["propuestas"], nativo["emparejados"]) == (3, 4, 2)
    assert nativo["precision"] == pytest.approx(2 / 4)
    assert nativo["recall"] == pytest.approx(2 / 3)
    assert (ocr["anotados"], ocr["propuestas"], ocr["emparejados"]) == (3, 2, 2)
    assert ocr["precision"] == pytest.approx(2 / 2)
    assert ocr["recall"] == pytest.approx(2 / 3)
    assert (metricas["anotados"], metricas["propuestas"], metricas["emparejados"]) == (6, 6, 4)
    assert metricas["precision"] == pytest.approx(4 / 6)
    assert metricas["recall"] == pytest.approx(4 / 6)
    for clave in ("anotados", "propuestas", "emparejados"):
        assert nativo[clave] + ocr[clave] == metricas[clave], clave
    palabras = ("garantia", "balance", "cronograma", "poliza", "vehiculo", "laboratorio", "uniforme", "escalera")
    _sin_textos(salida, capsys, [_texto(p) for p in palabras])


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:tiempos-de-ocr")
def test_tiempos_de_ocr(tmp_path: Path) -> None:
    gold = _gold(PROCESO, {"SINT-pliego.pdf": (1, 3)}, [_anotado("A1", "SINT-pliego.pdf", 1, "garantia")])
    docs = {
        "SINT-pliego.pdf": Doc(paginas=3, ocr=(2, 3), requisitos=[_prop("garantia", 1)]),
        "SINT-anexo.pdf": Doc(rol="anexo_tecnico", ocr=(1,)),
    }
    informe, _, _ = _correr_uno(tmp_path, PROCESO, gold, docs, repeticiones=2, ocr=[(9.5, 2), (8.0, 4)])
    assert [r["ocr"] for r in informe["repeticiones"]] == [
        {"paginas": 3, "segundos_por_pagina": pytest.approx(9.5), "paginas_en_paralelo": 2},
        {"paginas": 3, "segundos_por_pagina": pytest.approx(8.0), "paginas_en_paralelo": 4},
    ]


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:tiempos-de-ocr")
def test_sin_paginas_de_ocr_los_tiempos_son_null(tmp_path: Path) -> None:
    gold = _gold(PROCESO, {"SINT-pliego.pdf": (1, 1)}, [_anotado("A1", "SINT-pliego.pdf", 1, "garantia")])
    docs = {"SINT-pliego.pdf": Doc(requisitos=[_prop("garantia", 1)])}
    informe, _, _ = _correr_uno(tmp_path, PROCESO, gold, docs)
    assert [r["ocr"] for r in informe["repeticiones"]] == [
        {"paginas": 0, "segundos_por_pagina": None, "paginas_en_paralelo": None}
    ]


# --- Celdas de tabla ---------------------------------------------------------------------------------------------


def _celda(fila: str, encabezado: str, valor: str, pagina: int = 2) -> dict[str, Any]:
    return {"documento": "SINT-pliego.pdf", "pagina": pagina, "fila": fila, "encabezado": encabezado, "valor": valor}


def _fila(fila: str, pagina: int = 2, **pares: str) -> tuple[int, str, str | None]:
    """Una fila de tabla como la deja `normalizar-tablas`: `encabezado: valor` unidos por ` | `."""
    celdas = [f"SINT concepto: {fila}", *(f"SINT {e}: {v}" for e, v in pares.items())]
    return (pagina, " ".join([fila, *pares.values()]), " | ".join(celdas))


def _correr_celdas(
    tmp_path: Path, celdas: list[dict[str, Any]], filas: list[tuple[int, str, str | None]]
) -> tuple[dict[str, Any], str, Path]:
    gold = _gold(PROCESO, {"SINT-pliego.pdf": (1, 2)}, [_anotado("A1", "SINT-pliego.pdf", 1, "garantia")], celdas)
    docs = {"SINT-pliego.pdf": Doc(paginas=2, ocr=(2,), requisitos=[_prop("garantia", 1)], filas=filas)}
    informe, markdown, salida = _correr_uno(tmp_path, PROCESO, gold, docs)
    return informe["gold"]["celdas"], markdown, salida


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:celdas-anotadas")
def test_celdas_anotadas(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    celdas = [
        _celda("SINT liquidez", "SINT minimo", "uno coma cinco"),
        _celda("SINT liquidez", "SINT maximo", "tres veces"),
        _celda("SINT endeudamiento", "SINT minimo", "setenta porciento"),
        _celda("SINT endeudamiento", "SINT maximo", "periodo anual"),
    ]
    filas = [
        # Mayúsculas y espacios distintos siguen siendo el mismo valor.
        _fila("SINT liquidez", minimo="UNO   COMA CINCO", maximo="tres veces"),
        _fila("SINT endeudamiento", minimo="setenta porciento", maximo="período anual"),  # una tilde de más
    ]
    metrica, _, salida = _correr_celdas(tmp_path, celdas, filas)
    assert metrica == {
        "medido": True,
        "correctas": 3,
        "total": 4,
        "proporcion": pytest.approx(3 / 4),
        "tildes_distintas": 1,
    }
    _sin_textos(salida, capsys, ["liquidez", "endeudamiento", "uno coma cinco", "periodo anual", "período anual"])


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:celdas-anotadas")
def test_celdas_en_otra_fila_o_columna_no_cuentan_y_las_nativas_no_se_miden(tmp_path: Path) -> None:
    celdas = [
        _celda("SINT liquidez", "SINT minimo", "uno coma cinco"),  # correcta
        _celda("SINT liquidez", "SINT maximo", "cuatro veces"),  # el valor está bajo otro encabezado
        _celda("SINT liquidez", "SINT unidad", "setenta porciento"),  # el valor está en otra fila
        _celda("SINT endeudamiento", "SINT minimo", "10"),  # se leyó 100
        _celda("SINT rentabilidad", "SINT minimo", "cinco porciento", pagina=1),  # página nativa: no se mide
    ]
    filas = [
        _fila("SINT liquidez", minimo="uno coma cinco", unidad="cuatro veces"),
        _fila("SINT endeudamiento", minimo="100", unidad="setenta porciento"),
        _fila("SINT rentabilidad", pagina=1, minimo="cinco porciento"),
    ]
    metrica, _, _ = _correr_celdas(tmp_path, celdas, filas)
    assert metrica == {
        "medido": True,
        "correctas": 1,
        "total": 4,
        "proporcion": pytest.approx(1 / 4),
        "tildes_distintas": 0,
    }


@pytest.mark.fr("FR-26")
@pytest.mark.scenario(f"{CHANGE}:gold-sin-celdas")
def test_gold_sin_celdas(tmp_path: Path) -> None:
    metrica, markdown, _ = _correr_celdas(tmp_path, [], [_fila("SINT liquidez", minimo="uno coma cinco")])
    assert metrica["medido"] is False
    assert metrica["proporcion"] is None
    assert "no medido" in markdown.lower()
