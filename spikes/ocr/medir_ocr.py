"""Spike S0-05: tiempo y fidelidad del OCR, en serie, en paralelo y en segundo plano.

Pregunta: ¿hay una configuración de PaddleOCR-VL 1.6 (ADR-006) con una media de 75 s por página o menos en el Mac,
contando el paralelismo, y qué valor de OCR_CONCURRENCIA_MAX conviene?

Páginas: las 4 de `FIJACION DE INDICADORES.pdf` y 6 de `ESTUDIOS PREVIOS.pdf` de CO1.NTC.10633812 (todas escaneadas),
leídas de $SECOPILOT_GOLD_DIR. Mide:

1. PaddleOCR-VL 1.6 (pesos GGUF oficiales en llama.cpp, detector PP-DocLayoutV3, 300 DPI) con 1 y con 2 OCR a la
   vez: segundos por página, páginas por minuto y memoria máxima (phys_footprint de llama-server y de los procesos
   de OCR).
2. Tesseract `spa` a 450 DPI como referencia (ADR-006): segundos por página.
3. Segundo plano: cuánto se alarga la lectura con pdfplumber del pliego definitivo (PDF con texto) mientras corre el
   OCR de las 10 páginas.
4. Aciertos de cada motor sobre las 15 comprobaciones de `docs/spikes/ocr-comprobaciones.md`, escritas antes de
   ejecutar.

Escribe docs/spikes/ocr.md, solo con medidas y con el texto de las comprobaciones. El texto reconocido completo queda
en spikes/ocr/salidas/, que no se versiona. Lo lanza un ingeniero con `make spike-ocr`.
Este código es de un spike: el producto nunca lo importa (ADR-007 §7.1).
"""

from __future__ import annotations

import argparse
import ctypes
import html
import importlib.metadata
import json
import os
import platform
import re
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
INFORME = RAIZ / "docs" / "spikes" / "ocr.md"
COMPROBACIONES = RAIZ / "docs" / "spikes" / "ocr-comprobaciones.md"
SALIDAS = RAIZ / "spikes" / "ocr" / "salidas"
PROCESO = "CO1.NTC.10633812/1-Pliegos"
PAGINAS = [("FIJACION DE INDICADORES.pdf", n) for n in (1, 2, 3, 4)] + [
    ("ESTUDIOS PREVIOS.pdf", n) for n in (1, 3, 7, 18, 20, 27)
]
PLIEGO_TEXTO = "PLIEGO DE CONDICIONES DEFINITIVO SAMC-014-2026.pdf"
DPI_PADDLE = 300
DPI_TESSERACT = 450
PUERTA_SEGUNDOS = 75
PAGINAS_ESCANEADAS_PROCESO = 98  # CO1.NTC.10633812 (backlog, S0-05)
VENTANA_ASOCIACION = 300  # caracteres entre las dos partes de una comprobación de asociación
GIB = 1024**3

_LIBPROC = ctypes.CDLL("/usr/lib/libproc.dylib") if sys.platform == "darwin" else None


def huella(pid: int) -> int:
    """phys_footprint (incluye Metal) de un proceso, en bytes; 0 si no se puede leer."""
    if _LIBPROC is None:
        return 0
    buf = (ctypes.c_uint64 * 64)()
    if _LIBPROC.proc_pid_rusage(ctypes.c_int(pid), ctypes.c_int(2), ctypes.byref(buf)) != 0:
        return 0
    return int(buf[2 + 7])


@dataclass
class Muestreador:
    """Pico de la suma de huellas de un conjunto de pids, cada 0,5 s."""

    pids: list[int] = field(default_factory=list)
    pico: int = 0
    _parar: threading.Event = field(default_factory=threading.Event)

    def _bucle(self) -> None:
        while not self._parar.is_set():
            self.pico = max(self.pico, sum(huella(p) for p in list(self.pids)))
            self._parar.wait(0.5)

    def __enter__(self) -> Muestreador:
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._parar.set()
        self._hilo.join()


# --- llama-server y trabajadores -----------------------------------------------------------------------------------


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def arrancar_llama(puerto: int, paralelo: int) -> subprocess.Popen[bytes]:
    carpeta = Path(os.environ.get("SPIKE_PADDLE_GGUF_DIR", "~/.cache/secopilot/modelos/paddleocr-vl-1.6")).expanduser()
    modelo, proyector = carpeta / "PaddleOCR-VL-1.6-GGUF.gguf", carpeta / "PaddleOCR-VL-1.6-GGUF-mmproj.gguf"
    if not modelo.exists() or not proyector.exists():
        sys.exit(f"Faltan los pesos GGUF en {carpeta} (ver spikes/ocr/README.md).")
    proc = subprocess.Popen(
        ["llama-server", "-m", str(modelo), "--mmproj", str(proyector), "--host", "127.0.0.1",
         "--port", str(puerto), "--temp", "0", "-np", str(paralelo)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    for _ in range(240):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/health", timeout=2) as r:
                if r.status == 200:
                    return proc
        except OSError:
            pass
        time.sleep(0.5)
    proc.kill()
    sys.exit("llama-server no respondió en 2 minutos.")


def trabajador(puerto: int, imagenes: list[str], salida: str) -> None:
    """Proceso de OCR: carga la pipeline, la calienta con la primera página y mide cada página."""
    from paddleocr import PaddleOCRVL

    t0 = time.perf_counter()
    pipeline = PaddleOCRVL(
        pipeline_version="v1.6",
        vl_rec_backend="llama-cpp-server",
        vl_rec_server_url=f"http://127.0.0.1:{puerto}/v1",
        use_ocr_for_image_block=os.environ.get("SPIKE_OCR_BLOQUES_IMAGEN") == "1",
    )
    resultado: dict[str, object] = {"carga": time.perf_counter() - t0, "paginas": {}}
    for imagen in imagenes:
        t = time.perf_counter()
        textos = []
        for r in pipeline.predict(imagen):
            textos.append(r.markdown.get("markdown_texts", ""))
        resultado["paginas"][imagen] = {"segundos": time.perf_counter() - t, "texto": "\n".join(textos)}  # type: ignore[index]
    Path(salida).write_text(json.dumps(resultado, ensure_ascii=False), encoding="utf-8")


def correr_paddle(imagenes: list[Path], concurrencia: int, bloques_imagen: bool = False) -> dict[str, object]:
    """OCR de todas las imágenes con `concurrencia` procesos sobre un llama-server con otros tantos huecos.

    Con `bloques_imagen`, la pipeline también reconoce el texto de las regiones que el detector clasifica como imagen
    (`use_ocr_for_image_block`): PP-DocLayoutV3 clasifica como imagen algunas tablas sombreadas.
    """
    entorno = {**os.environ, "SPIKE_OCR_BLOQUES_IMAGEN": "1" if bloques_imagen else "0"}
    puerto = puerto_libre()
    llama = arrancar_llama(puerto, concurrencia)
    partes = [imagenes[i::concurrencia] for i in range(concurrencia)]
    with tempfile.TemporaryDirectory() as tmp, Muestreador([llama.pid]) as m:
        t0 = time.perf_counter()
        procs = []
        for i, parte in enumerate(partes):
            salida = f"{tmp}/t{i}.json"
            orden = [sys.executable, __file__, "--trabajador", str(puerto), salida, *map(str, parte)]
            p = subprocess.Popen(orden, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=entorno)
            m.pids.append(p.pid)
            procs.append((p, salida))
        errores = [p.communicate()[1].decode()[-400:] for p, _ in procs if p.wait() != 0]
        total = time.perf_counter() - t0
        pico = m.pico
        resultados = [json.loads(Path(s).read_text()) for p, s in procs if p.returncode == 0]
    llama.terminate()
    llama.wait(timeout=30)
    if errores:
        sys.exit("Falló un proceso de OCR:\n" + "\n".join(errores))
    paginas: dict[str, dict[str, object]] = {}
    for r in resultados:
        paginas.update(r["paginas"])
    carga = max(r["carga"] for r in resultados)
    return {"total": total, "carga": carga, "pico": pico, "paginas": paginas}


# --- Tesseract y segundo plano -------------------------------------------------------------------------------------


def correr_tesseract(imagenes: list[Path]) -> dict[str, object]:
    paginas = {}
    for imagen in imagenes:
        t = time.perf_counter()
        orden = ["tesseract", str(imagen), "stdout", "-l", "spa", "--dpi", str(DPI_TESSERACT)]
        if os.environ.get("SPIKE_TESSDATA"):
            orden += ["--tessdata-dir", os.environ["SPIKE_TESSDATA"]]
        texto = subprocess.run(orden, capture_output=True, text=True, check=True).stdout
        paginas[str(imagen)] = {"segundos": time.perf_counter() - t, "texto": texto}
    return {"paginas": paginas}


def leer_pdf_texto(pdf: Path) -> float:
    import pdfplumber

    t = time.perf_counter()
    with pdfplumber.open(pdf) as doc:
        for pagina in doc.pages:
            pagina.extract_text()
    return time.perf_counter() - t


# --- Comprobaciones ------------------------------------------------------------------------------------------------


@dataclass
class Comprobacion:
    numero: str
    archivo: str
    pagina: int
    texto: str
    junto_a: str
    tipo: str


def leer_comprobaciones() -> list[Comprobacion]:
    if not COMPROBACIONES.exists():
        sys.exit("Falta docs/spikes/ocr-comprobaciones.md: se escribe antes de ejecutar.")
    filas = []
    for linea in COMPROBACIONES.read_text(encoding="utf-8").splitlines():
        celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
        if len(celdas) == 6 and celdas[0].isdigit():
            num, archivo, pagina, tipo, texto, junto = celdas
            filas.append(Comprobacion(num, archivo, int(pagina), texto.strip("`"), junto.strip("`").strip("—"), tipo))
    if len(filas) != 15:
        sys.exit(f"ocr-comprobaciones.md debe tener 15 comprobaciones; tiene {len(filas)}.")
    return filas


def normalizar(texto: str, sin_espacios: bool = False) -> str:
    # Solo etiquetas HTML reales: un «<» de umbral seguido más adelante de un «>» no es una etiqueta.
    texto = html.unescape(re.sub(r"</?[a-zA-Z][^<>]*>", " ", texto))
    texto = texto.replace("*", " ").replace("|", " ")
    separador = "" if sin_espacios else " "
    return separador.join(unicodedata.normalize("NFC", texto).split()).casefold()


def acierta(c: Comprobacion, texto_pagina: str, sin_espacios: bool = False) -> bool:
    t = normalizar(texto_pagina, sin_espacios)
    objetivo = normalizar(c.texto, sin_espacios)
    if not c.junto_a:
        return objetivo in t
    ancla = normalizar(c.junto_a, sin_espacios)
    posiciones_a = [m.start() for m in re.finditer(re.escape(ancla), t)]
    posiciones_b = [m.start() for m in re.finditer(re.escape(objetivo), t)]
    return any(abs(a - b) <= VENTANA_ASOCIACION for a in posiciones_a for b in posiciones_b)


# --- Principal -----------------------------------------------------------------------------------------------------


def renderizar(carpeta: Path, tmp: Path, dpi: int) -> dict[tuple[str, int], Path]:
    import pypdfium2

    imagenes = {}
    for archivo, n in PAGINAS:
        doc = pypdfium2.PdfDocument(carpeta / PROCESO / archivo)
        destino = tmp / f"{dpi}-{Path(archivo).stem.replace(' ', '_')}-p{n:02d}.png"
        doc[n - 1].render(scale=dpi / 72).to_pil().save(destino)
        imagenes[(archivo, n)] = destino
    return imagenes


def version(paquete: str) -> str:
    try:
        return importlib.metadata.version(paquete)
    except importlib.metadata.PackageNotFoundError:
        return "no instalado"


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--trabajador":
        trabajador(int(sys.argv[2]), sys.argv[4:], sys.argv[3])
        return
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args()
    carpeta = os.environ.get("SECOPILOT_GOLD_DIR")
    if not carpeta:
        sys.exit("Falta SECOPILOT_GOLD_DIR en .env.")
    comprobaciones = leer_comprobaciones()
    SALIDAS.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_:
        tmp = Path(tmp_)
        img_p = renderizar(Path(carpeta), tmp, DPI_PADDLE)
        img_t = renderizar(Path(carpeta), tmp, DPI_TESSERACT)
        orden = list(img_p.values())

        print("Tesseract…")  # noqa: T201
        tess = correr_tesseract(list(img_t.values()))
        print("PaddleOCR-VL, 1 a la vez…")  # noqa: T201
        serie = correr_paddle(orden, 1)
        print("PaddleOCR-VL, 1 a la vez, con OCR de los bloques de imagen…")  # noqa: T201
        serie_img = correr_paddle(orden, 1, bloques_imagen=True)
        print("PaddleOCR-VL, 2 a la vez…")  # noqa: T201
        paralelo = correr_paddle(orden, 2)

        print("Segundo plano…")  # noqa: T201
        pliego = Path(carpeta) / PROCESO / PLIEGO_TEXTO
        solo = statistics.median(leer_pdf_texto(pliego) for _ in range(3))
        resultado_fondo: dict[str, object] = {}
        hilo = threading.Thread(target=lambda: resultado_fondo.update(correr_paddle(orden, 1)))
        hilo.start()
        time.sleep(20)  # que el OCR ya esté reconociendo páginas
        lecturas = []
        while hilo.is_alive() and len(lecturas) < 3:
            lecturas.append(leer_pdf_texto(pliego))
        hilo.join()
        con_ocr = statistics.median(lecturas) if lecturas else float("nan")

    def texto_de(res: dict[str, object], imagenes: dict[tuple[str, int], Path], clave: tuple[str, int]) -> str:
        return str(res["paginas"][str(imagenes[clave])]["texto"])  # type: ignore[index]

    motores = [
        ("PaddleOCR-VL 1.6", serie, img_p),
        ("PaddleOCR-VL 1.6 + OCR de bloques de imagen", serie_img, img_p),
        ("Tesseract spa 450 DPI", tess, img_t),
    ]
    aciertos: dict[str, list[bool]] = {m: [] for m, _, _ in motores}
    aciertos_sin_espacios: dict[str, list[bool]] = {m: [] for m, _, _ in motores}
    for c in comprobaciones:
        clave = (c.archivo, c.pagina)
        for m, res, imgs in motores:
            aciertos[m].append(acierta(c, texto_de(res, imgs, clave)))
            aciertos_sin_espacios[m].append(acierta(c, texto_de(res, imgs, clave), sin_espacios=True))

    # Salidas completas, fuera del repositorio versionado.
    guardar = [("paddle", serie, img_p), ("paddle-bloques-imagen", serie_img, img_p), ("tesseract", tess, img_t)]
    for nombre, res, imgs in guardar:
        for (archivo, n), img in imgs.items():
            destino = SALIDAS / f"{nombre}-{Path(archivo).stem.replace(' ', '_')}-p{n:02d}.md"
            destino.write_text(str(res["paginas"][str(img)]["texto"]), encoding="utf-8")  # type: ignore[index]

    escribir_informe(
        comprobaciones, aciertos, aciertos_sin_espacios, tess, serie, serie_img, paralelo, solo, con_ocr, len(lecturas)
    )


def escribir_informe(
    comprobaciones: list[Comprobacion],
    aciertos: dict[str, list[bool]],
    aciertos_sin_espacios: dict[str, list[bool]],
    tess: dict[str, object],
    serie: dict[str, object],
    serie_img: dict[str, object],
    paralelo: dict[str, object],
    solo: float,
    con_ocr: float,
    n_lecturas: int,
) -> None:
    import psutil

    n = len(PAGINAS)
    seg = lambda r: [float(p["segundos"]) for p in r["paginas"].values()]  # type: ignore[union-attr]  # noqa: E731
    s_tess = seg(tess)
    s_serie = seg(serie)
    media_serie = float(serie["total"]) / n  # incluye la carga de la pipeline
    media_serie_sin_carga = statistics.mean(s_serie)
    media_par = float(paralelo["total"]) / n
    ppm_1, ppm_2 = 60 / media_serie, 60 / media_par
    mejor = min(media_serie, media_par)
    ganancia = ppm_2 / ppm_1 - 1
    pico_1, pico_2 = float(serie["pico"]), float(paralelo["pico"])
    concurrencia = 2 if ganancia >= 0.3 and pico_2 - pico_1 <= 4 * GIB else 1
    total = psutil.virtual_memory().total
    mac = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
    tess_ver = subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    llama_ver = subprocess.run(["llama-server", "--version"], capture_output=True, text=True)
    llama_ver_txt = (llama_ver.stdout + llama_ver.stderr).strip().splitlines()[0]

    lineas = [
        "# Spike S0-05 · Tiempo y fidelidad del OCR",
        "",
        f"Generado por `make spike-ocr` ({datetime.now():%Y-%m-%d %H:%M}). Equipo: {mac}, **{total / GIB:.0f} GB**, "
        f"macOS {platform.mac_ver()[0]}"
        + (". **No es el Mac de 32 GB del encargo**: los tiempos deberían ser parecidos (mismo chip), la memoria no."
           if round(total / GIB) != 32 else ".")
        + f" {n} páginas escaneadas de CO1.NTC.10633812: las 4 de `FIJACION DE INDICADORES.pdf` y las páginas "
        "1, 3, 7, 18, 20 y 27 de `ESTUDIOS PREVIOS.pdf`.",
        "",
        f"PaddleOCR-VL 1.6 corre como en ADR-006 (pesos GGUF oficiales, detector PP-DocLayoutV3, {DPI_PADDLE} DPI), "
        "pero sobre llama.cpp con Metal (GPU integrada), no en CPU: por eso los tiempos no se parecen a los ~4 "
        "minutos por página del ADR-006.",
        "",
        "## Puerta",
        "",
        f"- Mejor media por página: **{mejor:.1f} s** ({'2' if media_par < media_serie else '1'} OCR a la vez, "
        f"contando la carga de la pipeline). Umbral ≤ {PUERTA_SEGUNDOS} s: "
        + ("**se cumple**." if mejor <= PUERTA_SEGUNDOS else "**no se cumple**."),
        f"- Las {PAGINAS_ESCANEADAS_PROCESO} páginas escaneadas de CO1.NTC.10633812 tardarían unos "
        f"{PAGINAS_ESCANEADAS_PROCESO * mejor / 60:.0f} minutos con esa configuración (extrapolación).",
        f"- `OCR_CONCURRENCIA_MAX` propuesto: **{concurrencia}**. Regla: 2 si con 2 a la vez las páginas por minuto "
        "suben al menos un 30 % y la memoria máxima no crece más de 4 GB; si no, 1. Ganancia medida "
        f"{ganancia * 100:+.0f} %, memoria {pico_1 / GIB:.2f} → {pico_2 / GIB:.2f} GB.",
        "",
        "## Tiempos y memoria",
        "",
        "| Configuración | Media s/página (con carga) | s/página sin carga: mediana / máx. | Páginas/min | "
        "Memoria máxima (GB) |",
        "|---|---|---|---|---|",
        f"| PaddleOCR-VL, 1 a la vez | {media_serie:.1f} | {statistics.median(s_serie):.1f} / {max(s_serie):.1f} | "
        f"{ppm_1:.1f} | {pico_1 / GIB:.2f} |",
        f"| PaddleOCR-VL + OCR de bloques de imagen, 1 a la vez | {float(serie_img['total']) / n:.1f} | "
        f"{statistics.median(seg(serie_img)):.1f} / {max(seg(serie_img)):.1f} | "
        f"{60 * n / float(serie_img['total']):.1f} | {float(serie_img['pico']) / GIB:.2f} |",
        f"| PaddleOCR-VL, 2 a la vez | {media_par:.1f} | — | {ppm_2:.1f} | {pico_2 / GIB:.2f} |",
        f"| Tesseract `spa`, {DPI_TESSERACT} DPI (referencia) | {statistics.mean(s_tess):.1f} | "
        f"{statistics.median(s_tess):.1f} / {max(s_tess):.1f} | {60 / statistics.mean(s_tess):.1f} | — |",
        "",
        f"Carga de la pipeline de PaddleOCR (detector y cliente): {float(serie['carga']):.1f} s, una vez por proceso. "
        f"Media por página sin contarla: {media_serie_sin_carga:.1f} s. Memoria = huella física de llama-server más "
        "los procesos de OCR.",
        "",
        "## Segundo plano",
        "",
        f"Lectura con pdfplumber del pliego definitivo (PDF con texto): {solo:.1f} s sola (mediana de 3) y "
        f"{con_ocr:.1f} s con el OCR de las 10 páginas en marcha (mediana de {n_lecturas}): "
        f"{(con_ocr / solo - 1) * 100:+.0f} %. "
        + ("El OCR puede correr en segundo plano mientras el resto del flujo sigue."
           if con_ocr / solo < 1.5 else "El OCR frena de forma apreciable el resto del flujo."),
        "",
        "## Aciertos sobre las 15 comprobaciones",
        "",
        "Comprobaciones de `docs/spikes/ocr-comprobaciones.md`, escritas antes de ejecutar. Acierto: el texto aparece "
        "tras normalizar espacios, mayúsculas y etiquetas HTML; en las de asociación, además, a menos de "
        f"{VENTANA_ASOCIACION} caracteres de su ancla.",
        "",
        "| Motor | Aciertos | Aciertos sin contar espacios |",
        "|---|---|---|",
        *[f"| {m} | {sum(a)}/{len(a)} | {sum(aciertos_sin_espacios[m])}/{len(a)} |" for m, a in aciertos.items()],
        "",
        "«Sin contar espacios» compara quitando todos los espacios (por ejemplo `15,3%` frente a `15,3 %`); los "
        "signos siguen contando. Es una lectura secundaria: la puntuación oficial es la primera columna.",
        "",
        "| # | Archivo | Página | Tipo | PaddleOCR-VL | PaddleOCR-VL + bloques de imagen | Tesseract |",
        "|---|---|---|---|---|---|---|",
        *[
            f"| {c.numero} | {c.archivo} | {c.pagina} | {c.tipo} | "
            + " | ".join("sí" if aciertos[m][i] else "no" for m in aciertos)
            + " |"
            for i, c in enumerate(comprobaciones)
        ],
        "",
        "## Instalación en arm64",
        "",
        f"Python {platform.python_version()} ({platform.machine()}): paddlepaddle {version('paddlepaddle')}, "
        f"paddleocr {version('paddleocr')}, paddlex {version('paddlex')}, pypdfium2 {version('pypdfium2')}. "
        f"llama.cpp: {llama_ver_txt}. {tess_ver}. PaddlePaddle instala desde PyPI en Python 3.12 sobre arm64 "
        "(la ficha del modelo recomienda Docker en macOS; no hizo falta).",
        "",
    ]
    INFORME.parent.mkdir(parents=True, exist_ok=True)
    INFORME.write_text("\n".join(lineas), encoding="utf-8")
    print(f"Mejor media: {mejor:.1f} s/página · OCR_CONCURRENCIA_MAX propuesto: {concurrencia}")  # noqa: T201
    print(f"Informe: {INFORME.relative_to(RAIZ)}")  # noqa: T201


if __name__ == "__main__":
    main()
