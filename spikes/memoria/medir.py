"""Spike S0-04: memoria y arranque del stack completo en el Mac.

Pregunta: ¿cabe el stack (contenedores con MLflow, bge-m3, bge-reranker-v2-m3 y PaddleOCR-VL) en el Mac de 32 GB
dejando al menos 10 GB libres?

Con los servicios levantados (`make up-observabilidad`, que incluye MLflow), el script:
1. carga bge-m3 y el reranker (MPS si hay GPU integrada; si no, CPU);
2. indexa 200 fragmentos del pliego de CO1.NTC.10633812 en Qdrant (colección temporal, se borra al final);
3. hace 20 consultas: vector de la consulta, búsqueda de 20 candidatos y reranking;
4. pasa OCR a 2 páginas con PaddleOCR-VL 1.6 (ver --ocr), en un proceso aparte para atribuirle su memoria.

Mientras tanto muestrea cada 0,5 s la memoria disponible del sistema, la huella física (phys_footprint, que sí
incluye la memoria Metal/MPS que el RSS no ve) de este proceso, del OCR y de la VM de Docker, y la memoria de cada
contenedor según `docker stats`. Escribe docs/spikes/memoria-32gb.md con picos, memoria libre mínima, tiempos e
instalación en arm64. El informe solo lleva medidas: ningún texto del pliego.

Ejecución (la lanza un ingeniero): `make up-observabilidad && make spike-memoria`. Necesita SECOPILOT_GOLD_DIR en .env.
Este código es de un spike: el producto nunca lo importa (ADR-007 §7.1).
"""

from __future__ import annotations

import argparse
import ctypes
import importlib.metadata
import json
import os
import platform
import shlex
import statistics
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

RAIZ = Path(__file__).resolve().parents[2]
INFORME = RAIZ / "docs" / "spikes" / "memoria-32gb.md"
PDF_RELATIVO = "CO1.NTC.10633812/1-Pliegos/PLIEGO DE CONDICIONES DEFINITIVO SAMC-014-2026.pdf"
COLECCION = f"spike_memoria_{uuid.uuid4().hex[:8]}"
N_FRAGMENTOS = 200
N_CANDIDATOS = 20
TAM_FRAGMENTO = 1200  # caracteres, cerca de los fragmentos hijo de ADR-003
GIB = 1024**3
OBJETIVO_GB = 32
LIBRE_MINIMA_GB = 10

# Consultas genéricas de requisitos (no salen del pliego).
CONSULTAS = [
    "experiencia acreditada del proponente en contratos similares",
    "indicador de liquidez mínimo exigido",
    "nivel de endeudamiento máximo",
    "capacidad organizacional rentabilidad del patrimonio",
    "garantía de seriedad de la oferta",
    "plazo de ejecución del contrato",
    "presupuesto oficial y forma de pago",
    "certificaciones de calidad requeridas",
    "perfil del equipo de trabajo y profesionales mínimos",
    "requisitos técnicos mínimos del software",
    "factores de calificación y puntaje",
    "apoyo a la industria nacional",
    "criterios de desempate",
    "causales de rechazo de la oferta",
    "registro único de proponentes clasificación UNSPSC",
    "soporte y mantenimiento posterior a la entrega",
    "capacitación a los usuarios",
    "cronograma del proceso y cierre",
    "documentos habilitantes jurídicos",
    "multas y cláusula penal",
]


# --- Huella física en macOS (proc_pid_rusage, RUSAGE_INFO_V2) ------------------------------------------------------

_LIBPROC = ctypes.CDLL("/usr/lib/libproc.dylib") if sys.platform == "darwin" else None


def huella(pid: int) -> int | None:
    """phys_footprint de un proceso, en bytes; incluye la memoria de Metal/MPS. None si no se puede leer."""
    if _LIBPROC is None:
        try:
            return psutil.Process(pid).memory_info().rss
        except psutil.Error:
            return None
    buf = (ctypes.c_uint64 * 64)()
    # rusage_info_v2: uuid[16] (2 uint64) y luego user, system, idle, interrupt, pageins, wired, resident, footprint
    if _LIBPROC.proc_pid_rusage(ctypes.c_int(pid), ctypes.c_int(2), ctypes.byref(buf)) != 0:
        return None
    return int(buf[2 + 7])


def huella_arbol(pid: int) -> int:
    """Huella del proceso y sus hijos."""
    total = 0
    try:
        procesos = [psutil.Process(pid), *psutil.Process(pid).children(recursive=True)]
    except psutil.Error:
        return 0
    for p in procesos:
        total += huella(p.pid) or 0
    return total


def pids_vm_docker() -> list[int]:
    """Procesos que sostienen la VM de Docker Desktop (Virtualization.framework o qemu)."""
    pids = []
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            texto = (p.info["name"] or "") + " " + " ".join(p.info["cmdline"] or [])
        except psutil.Error:
            continue
        if "com.apple.Virtualization.VirtualMachine" in texto or "qemu-system" in texto:
            pids.append(p.pid)
    return pids


def _mps() -> int:
    """Memoria Metal que PyTorch tiene reservada (0 si torch no está cargado o no hay MPS)."""
    torch = sys.modules.get("torch")
    try:
        return int(torch.mps.driver_allocated_memory()) if torch and torch.backends.mps.is_available() else 0
    except Exception:  # noqa: BLE001
        return 0


# --- Muestreo ------------------------------------------------------------------------------------------------------


@dataclass
class Muestreador:
    """Muestrea memoria cada `intervalo` s en un hilo; las fases marcan qué se estaba haciendo."""

    intervalo: float = 0.5
    fase: str = "inicio"
    pids_extra: dict[str, int] = field(default_factory=dict)
    muestras: list[dict[str, Any]] = field(default_factory=list)
    _parar: threading.Event = field(default_factory=threading.Event)
    _hilo: threading.Thread | None = None

    def __post_init__(self) -> None:
        self.vm_pids = pids_vm_docker()

    def _muestra(self) -> dict[str, Any]:
        vm = psutil.virtual_memory()
        fila: dict[str, Any] = {
            "t": time.monotonic(),
            "fase": self.fase,
            "disponible": vm.available,
            "usada": vm.total - vm.available,
            "python": huella(os.getpid()) or 0,
            "vm_docker": sum(huella(p) or 0 for p in self.vm_pids),
            "swap": psutil.swap_memory().used,
            "mps": _mps(),
        }
        for nombre, pid in list(self.pids_extra.items()):
            fila[nombre] = huella_arbol(pid)
        return fila

    def _bucle(self) -> None:
        while not self._parar.is_set():
            self.muestras.append(self._muestra())
            self._parar.wait(self.intervalo)

    def iniciar(self) -> None:
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()

    def parar(self) -> None:
        self._parar.set()
        if self._hilo:
            self._hilo.join()
        self.muestras.append(self._muestra())


def docker_stats() -> dict[str, int]:
    """Memoria por contenedor del proyecto, en bytes."""
    salida = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{json .}}"], capture_output=True, text=True, check=True
    ).stdout
    unidades = {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3, "kB": 1000, "MB": 1000**2, "GB": 1000**3}
    res = {}
    for linea in salida.splitlines():
        d = json.loads(linea)
        if not d["Name"].startswith("secopilot-"):
            continue
        usado = d["MemUsage"].split("/")[0].strip()
        for u in sorted(unidades, key=len, reverse=True):
            if usado.endswith(u):
                res[d["Name"]] = int(float(usado[: -len(u)]) * unidades[u])
                break
    return res


@dataclass
class StatsDocker:
    """`docker stats` tarda ~2 s: va en su propio hilo y guarda el máximo por contenedor."""

    picos: dict[str, int] = field(default_factory=dict)
    _parar: threading.Event = field(default_factory=threading.Event)

    def _bucle(self) -> None:
        while not self._parar.is_set():
            try:
                for k, v in docker_stats().items():
                    self.picos[k] = max(self.picos.get(k, 0), v)
            except (subprocess.CalledProcessError, json.JSONDecodeError):
                pass
            self._parar.wait(1)

    def iniciar(self) -> None:
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()

    def parar(self) -> None:
        self._parar.set()
        self._hilo.join()


# --- Trabajo -------------------------------------------------------------------------------------------------------


def fragmentos(pdf: Path) -> list[str]:
    import pdfplumber

    texto = []
    with pdfplumber.open(pdf) as doc:
        for pagina in doc.pages:
            texto.append(pagina.extract_text() or "")
            if sum(map(len, texto)) > N_FRAGMENTOS * TAM_FRAGMENTO * 1.2:
                break
    todo = " ".join(" ".join(texto).split())
    trozos = [todo[i : i + TAM_FRAGMENTO] for i in range(0, len(todo), TAM_FRAGMENTO)]
    if len(trozos) < N_FRAGMENTOS:
        sys.exit(f"El pliego solo da {len(trozos)} fragmentos de {TAM_FRAGMENTO} caracteres.")
    return trozos[:N_FRAGMENTOS]


def version(paquete: str) -> str:
    try:
        return importlib.metadata.version(paquete)
    except importlib.metadata.PackageNotFoundError:
        return "no instalado"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--ocr",
        default=os.environ.get("SPIKE_OCR_CMD", ""),
        help="Orden que pasa OCR a 2 páginas en un proceso aparte (p. ej. el script de S0-05). Vacío: se omite.",
    )
    args = parser.parse_args()

    carpeta = os.environ.get("SECOPILOT_GOLD_DIR")
    if not carpeta:
        sys.exit("Falta SECOPILOT_GOLD_DIR en .env.")
    pdf = Path(carpeta) / PDF_RELATIVO
    if not pdf.exists():
        sys.exit(f"No encuentro el pliego en SECOPILOT_GOLD_DIR: {PDF_RELATIVO}")

    import torch
    from qdrant_client import QdrantClient, models

    qdrant = QdrantClient(host="127.0.0.1", port=int(os.environ.get("QDRANT_PUERTO", "6333")), timeout=30)
    try:
        qdrant.get_collections()
    except Exception:  # noqa: BLE001
        sys.exit("Qdrant no responde: ejecuta `make up` antes.")

    dispositivo = "mps" if torch.backends.mps.is_available() else "cpu"
    tiempos: dict[str, float] = {}
    m = Muestreador()
    sd = StatsDocker()
    contenedores_reposo = docker_stats()
    m.iniciar()
    sd.iniciar()
    time.sleep(2)

    def fase(nombre: str) -> float:
        m.fase = nombre
        return time.perf_counter()

    try:
        t = fase("carga bge-m3")
        from sentence_transformers import CrossEncoder, SentenceTransformer

        emb = SentenceTransformer("BAAI/bge-m3", device=dispositivo)
        emb.max_seq_length = 1024
        emb.encode(["calentamiento"], normalize_embeddings=True)
        tiempos["Carga de bge-m3"] = time.perf_counter() - t

        t = fase("carga reranker")
        rr = CrossEncoder("BAAI/bge-reranker-v2-m3", device=dispositivo, max_length=1024)
        rr.predict([("a", "b")])
        tiempos["Carga del reranker"] = time.perf_counter() - t

        t = fase("lectura del pliego")
        trozos = fragmentos(pdf)
        tiempos["Lectura y fragmentación del pliego (pdfplumber)"] = time.perf_counter() - t

        t = fase("indexado")
        vectores = emb.encode(trozos, batch_size=16, normalize_embeddings=True, show_progress_bar=False)
        qdrant.create_collection(
            COLECCION, vectors_config=models.VectorParams(size=len(vectores[0]), distance=models.Distance.COSINE)
        )
        qdrant.upsert(
            COLECCION,
            points=[models.PointStruct(id=i, vector=v.tolist(), payload={"i": i}) for i, v in enumerate(vectores)],
            wait=True,
        )
        tiempos[f"Indexado de {N_FRAGMENTOS} fragmentos (vectores + upsert)"] = time.perf_counter() - t

        t = fase("consultas")
        por_consulta = []
        for c in CONSULTAS:
            t0 = time.perf_counter()
            q = emb.encode([c], normalize_embeddings=True)[0]
            hits = qdrant.query_points(COLECCION, query=q.tolist(), limit=N_CANDIDATOS).points
            rr.predict([(c, trozos[h.id]) for h in hits])
            por_consulta.append(time.perf_counter() - t0)
        tiempos[f"{len(CONSULTAS)} consultas con reranker (total)"] = time.perf_counter() - t

        ocr_estado = "omitido: sin --ocr"
        if args.ocr:
            t = fase("ocr")
            proc = subprocess.Popen(shlex.split(args.ocr), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            m.pids_extra["ocr"] = proc.pid
            _, err = proc.communicate()
            tiempos["OCR de 2 páginas (proceso aparte)"] = time.perf_counter() - t
            ocr_estado = "correcto" if proc.returncode == 0 else f"falló ({proc.returncode}): {err.decode()[-300:]}"
        fase("fin")
        time.sleep(2)
    finally:
        m.parar()
        sd.parar()
        try:
            qdrant.delete_collection(COLECCION)
        except Exception:  # noqa: BLE001
            pass

    escribir_informe(m, sd, contenedores_reposo, tiempos, por_consulta, dispositivo, ocr_estado, args.ocr)


def gb(x: float) -> str:
    return f"{x / GIB:.2f}"


def escribir_informe(
    m: Muestreador,
    sd: StatsDocker,
    reposo: dict[str, int],
    tiempos: dict[str, float],
    por_consulta: list[float],
    dispositivo: str,
    ocr_estado: str,
    ocr_cmd: str,
) -> None:
    total = psutil.virtual_memory().total
    base = m.muestras[0]
    peor = min(m.muestras, key=lambda s: s["disponible"])
    pico = lambda clave: max(s.get(clave, 0) for s in m.muestras)  # noqa: E731
    pico_fase = {}
    for s in m.muestras:
        pico_fase[s["fase"]] = min(pico_fase.get(s["fase"], s["disponible"]), s["disponible"])

    pico_python = pico("python")
    pico_ocr = pico("ocr")
    pico_vm = pico("vm_docker")
    contenedores = sum(sd.picos.values())
    componentes = pico_python + pico_ocr + (pico_vm or contenedores)
    anadido = base["disponible"] - peor["disponible"]
    # En 32 GB queda libre: 32 - (macOS y apps) - stack. Lo que ocupen macOS y las apps en esa máquina no se puede
    # medir aquí, así que la puerta se expresa como el máximo que pueden ocupar para dejar 10 GB libres.
    resto_max = OBJETIVO_GB * GIB - LIBRE_MINIMA_GB * GIB - componentes
    resto_max_caida = OBJETIVO_GB * GIB - LIBRE_MINIMA_GB * GIB - anadido
    mac = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()

    lineas = [
        "# Spike S0-04 · Memoria y arranque del stack completo",
        "",
        f"Generado por `make spike-memoria` ({datetime.now():%Y-%m-%d %H:%M}). "
        f"Equipo: {mac or platform.machine()}, **{total / GIB:.0f} GB** de memoria unificada, macOS "
        f"{platform.mac_ver()[0]}. "
        + (
            f"**No es la máquina objetivo de {OBJETIVO_GB} GB**: la memoria libre en {OBJETIVO_GB} GB se estima abajo."
            if round(total / GIB) != OBJETIVO_GB
            else ""
        ),
        "",
        "Huella física = `phys_footprint` de macOS, que incluye la memoria Metal/MPS (el RSS no la ve, ver "
        "`results/memory_probe.txt` del PoC de ADR-003). Muestreo cada 0,5 s.",
        "",
        "## Puerta",
        "",
        "- Stack completo (suma de picos de huella física: proceso Python, OCR y VM de Docker): "
        f"**{gb(componentes)} GB**.",
        f"- Caída de la memoria disponible del sistema durante la corrida: {gb(anadido)} GB "
        f"(de {gb(base['disponible'])} GB en reposo con los contenedores arriba a {gb(peor['disponible'])} GB, "
        f"fase «{peor['fase']}»).",
        f"- Para dejar ≥ {LIBRE_MINIMA_GB} GB libres en el Mac de {OBJETIVO_GB} GB, macOS y el resto de apps abiertas "
        f"pueden ocupar como máximo **{gb(resto_max)} GB** (contando la suma de picos) o {gb(resto_max_caida)} GB "
        "(contando la caída de memoria disponible). Aquí, en reposo, el sistema con las apps del ingeniero ocupaba "
        f"{gb(base['usada'])} GB de {total / GIB:.0f} GB: con ese mismo uso la puerta "
        + ("se cumpliría" if base["usada"] <= resto_max else "**no** se cumpliría")
        + f". Confirmarlo con el mismo comando en el Mac de {OBJETIVO_GB} GB, con solo lo necesario abierto.",
        f"- OCR: {ocr_estado}.",
        f"- Swap usado: {gb(base['swap'])} GB al inicio, {gb(pico('swap'))} GB de máximo.",
        f"- Memoria Metal reservada por PyTorch (MPS) en el pico: {gb(pico('mps'))} GB, incluida en el proceso Python.",
        "",
        "Si la puerta no se cumple en el Mac de 32 GB, opciones para el issue de decisión (no medidas aquí): "
        "cargar bge-m3 y el reranker en float16 (cada modelo ocupa ~2,2 GB en float32); liberar la caché de MPS "
        "(`torch.mps.empty_cache()`) tras indexar; no correr el OCR a la vez que las consultas con reranker (por "
        "turnos, con `OCR_CONCURRENCIA_MAX` = 1); y limitar la memoria de la VM de Docker en Docker Desktop.",
        "",
        "## Pico de memoria por componente",
        "",
        "| Componente | Pico (GB) | Nota |",
        "|---|---|---|",
        f"| Proceso Python: bge-m3 + bge-reranker-v2-m3 ({dispositivo}) | {gb(pico_python)} | huella física |",
        f"| OCR (PaddleOCR-VL 1.6, proceso aparte) | {gb(pico_ocr) if ocr_cmd else '—'} | "
        f"{'huella del proceso y sus hijos' if ocr_cmd else 'no medido en esta corrida'} |",
        f"| VM de Docker (lo que la VM ocupa en el Mac) | {gb(pico_vm) if pico_vm else '—'} | "
        f"{'huella de la VM' if pico_vm else 'no se encontró el proceso de la VM'} |",
    ]
    for nombre in sorted(sd.picos):
        lineas.append(
            f"| Contenedor {nombre.removeprefix('secopilot-').removesuffix('-1')} | {gb(sd.picos[nombre])} | "
            f"`docker stats`; en reposo {gb(reposo.get(nombre, 0))} |"
        )
    lineas += [
        "",
        "Memoria disponible mínima por fase (GB):",
        "",
        "| Fase | Disponible mínima |",
        "|---|---|",
        *[f"| {f} | {gb(v)} |" for f, v in pico_fase.items()],
        "",
        "## Tiempos",
        "",
        "| Paso | Segundos |",
        "|---|---|",
        *[f"| {k} | {v:.1f} |" for k, v in tiempos.items()],
    ]
    if por_consulta:
        lineas.append(
            f"| Consulta con reranker de {N_CANDIDATOS} candidatos: mediana / máximo | "
            f"{statistics.median(por_consulta):.2f} / {max(por_consulta):.2f} |"
        )
    lineas += [
        "",
        "## Instalación en arm64",
        "",
        f"Python {platform.python_version()} ({platform.machine()}). Versiones usadas:",
        "",
        *[
            f"- {p}: {version(p)}"
            for p in ["torch", "sentence-transformers", "transformers", "qdrant-client", "pdfplumber", "psutil"]
        ],
        "",
        "bge-m3 y bge-reranker-v2-m3 instalan y corren en Python 3.12 sobre arm64 con "
        f"{'aceleración MPS' if dispositivo == 'mps' else 'CPU'}. La instalación de PaddleOCR-VL la documenta S0-05.",
        "",
    ]
    INFORME.parent.mkdir(parents=True, exist_ok=True)
    INFORME.write_text("\n".join(lineas), encoding="utf-8")
    print(f"Stack: {gb(componentes)} GB; macOS y apps pueden ocupar como máximo {gb(resto_max)} GB en {OBJETIVO_GB} GB")  # noqa: T201
    print(f"Informe: {INFORME.relative_to(RAIZ)}")  # noqa: T201


if __name__ == "__main__":
    main()
