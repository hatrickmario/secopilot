"""Humo de los servicios locales (S0-02, nivel G6 de ADR-008 §5.2).

Comprueba los servicios de compose.yml con datos fijos y sin contenido real:

1. Versity S3: guarda y recupera un objeto con boto3 y compara el SHA-256; una lectura sin credenciales se rechaza.
2. MariaDB: versión 12.3; inserta y lee una fila.
3. Qdrant: upsert y búsqueda filtrada por owner_id.
4. MLflow (solo con --observabilidad, perfil `observabilidad` de ADR-009 §4.1): envía una traza OTLP/HTTP con la
   cabecera `x-mlflow-experiment-id: 0` y la recupera por su id con la API REST.
5. API y worker, cuando existe `secopilot.trabajos.worker` (S1-12a): aplica las migraciones, arranca los dos con
   `SECOPILOT_CLIENTE_MODELO=reproducir`, exige `GET /api/v1/salud` y que el worker siga vivo, y los para.
6. Harness, cuando existe `secopilot.harness.eval` (S1-14): `--humo` sobre `SINT-HUMO-001` y el PDF de la fábrica
   `pliego_sint_s1()` contra esa API, con la ficha y las respuestas del modelo grabadas.

Las partes 5 y 6 las preparó el PR de planning del Sprint 1 (S1-01, P2): se saltan con un aviso hasta que se
fusiona la historia que trae su módulo.

Con --verificar-persistencia, antes de escribir exige que los datos de una corrida anterior sigan ahí
(para `make down && make up`). Se ejecuta desde backend/ con `uv run --locked python ../tools/humo.py`.
Lee la configuración del entorno, que el Makefile carga desde .env o .env.example.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import boto3
import pymysql  # type: ignore[import-untyped]
from botocore.config import Config
from qdrant_client import QdrantClient, models

HOST = "127.0.0.1"
CLAVE_OBJETO = "humo/SINT-humo.txt"
CONTENIDO = b"SINT- objeto de humo de SECOPilot\n"
TABLA = "humo"
FILA_ID = 1
COLECCION = "humo"
OWNER_A = "00000000-0000-4000-8000-00000000000a"
OWNER_B = "00000000-0000-4000-8000-00000000000b"
EXPERIMENTO_TRAZAS = "0"  # ADR-009 §4.1: las trazas van al experimento Default


def _env(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        sys.exit(f"Falta la variable {nombre}: ejecuta `make humo` desde la raíz.")
    return valor


def _exigir(condicion: bool, mensaje: str) -> None:
    if not condicion:
        sys.exit(f"  FALLO  {mensaje}")


def _ok(mensaje: str) -> None:
    print(f"  OK  {mensaje}")  # noqa: T201


def _s3() -> Any:
    return boto3.client(
        "s3",
        endpoint_url=f"http://{HOST}:{_env('S3_PUERTO')}",
        aws_access_key_id=_env("S3_ACCESS_KEY"),
        aws_secret_access_key=_env("S3_SECRET_KEY"),
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )


def _mariadb() -> Any:
    return pymysql.connect(
        host=HOST,
        port=int(_env("MARIADB_PUERTO")),
        user=_env("MARIADB_USER"),
        password=_env("MARIADB_PASSWORD"),
        database=_env("MARIADB_DATABASE"),
        autocommit=True,
    )


def _qdrant() -> QdrantClient:
    return QdrantClient(host=HOST, port=int(_env("QDRANT_PUERTO")), https=False, check_compatibility=False)


def verificar_persistencia(*, observabilidad: bool) -> None:
    """Exige que los datos de una corrida anterior sigan en los servicios."""
    print("Persistencia tras reiniciar:")  # noqa: T201
    s3 = _s3()
    datos = s3.get_object(Bucket=_env("S3_BUCKET"), Key=CLAVE_OBJETO)["Body"].read()
    _exigir(
        hashlib.sha256(datos).hexdigest() == hashlib.sha256(CONTENIDO).hexdigest(), "Versity perdió el objeto de humo"
    )
    _ok("Versity conserva el objeto de humo")
    with _mariadb() as conexion, conexion.cursor() as cursor:
        cursor.execute(f"SELECT texto FROM {TABLA} WHERE id = %s", (FILA_ID,))  # noqa: S608
        _exigir(cursor.fetchone() is not None, "MariaDB perdió la fila de humo")
    _ok("MariaDB conserva la fila de humo")
    _exigir(bool(_qdrant().retrieve(COLECCION, ids=[1])), "Qdrant perdió el punto de humo")
    _ok("Qdrant conserva el punto de humo")
    if observabilidad:
        _exigir(_hay_trazas_en_mlflow(), "MLflow perdió las trazas de humo")
        _ok("MLflow conserva las trazas de humo")


def humo_s3() -> None:
    """Guarda y recupera un objeto con el mismo SHA-256; una lectura anónima se rechaza."""
    s3 = _s3()
    bucket = _env("S3_BUCKET")
    if bucket not in {b["Name"] for b in s3.list_buckets().get("Buckets", [])}:
        s3.create_bucket(Bucket=bucket)
    s3.put_object(Bucket=bucket, Key=CLAVE_OBJETO, Body=CONTENIDO)
    recuperado = s3.get_object(Bucket=bucket, Key=CLAVE_OBJETO)["Body"].read()
    esperado = hashlib.sha256(CONTENIDO).hexdigest()
    obtenido = hashlib.sha256(recuperado).hexdigest()
    _exigir(obtenido == esperado, f"SHA-256 distinto: {obtenido} != {esperado}")
    _ok(f"Versity: objeto guardado y recuperado con el mismo SHA-256 ({esperado[:12]}…)")

    url = f"http://{HOST}:{_env('S3_PUERTO')}/{bucket}/{CLAVE_OBJETO}"
    try:
        urllib.request.urlopen(url, timeout=5)
    except urllib.error.HTTPError as error:
        _exigir(error.code in (401, 403), f"respuesta inesperada sin credenciales: {error.code}")
        _ok(f"Versity: la lectura sin credenciales se rechaza ({error.code})")
    else:
        raise AssertionError("Versity sirvió el objeto sin credenciales")


def humo_mariadb() -> None:
    """Comprueba la versión 12.3 e inserta y lee una fila."""
    with _mariadb() as conexion, conexion.cursor() as cursor:
        cursor.execute("SELECT VERSION()")
        (version,) = cursor.fetchone()
        _exigir(str(version).startswith("12.3."), f"MariaDB {version}, se esperaba 12.3")
        _ok(f"MariaDB: versión {version}")
        cursor.execute(
            f"CREATE TABLE IF NOT EXISTS {TABLA} (id INT PRIMARY KEY, texto VARCHAR(64), creado_en DATETIME)"
        )
        cursor.execute(
            f"REPLACE INTO {TABLA} (id, texto, creado_en) VALUES (%s, %s, UTC_TIMESTAMP())",  # noqa: S608
            (FILA_ID, "SINT-humo"),
        )
        cursor.execute(f"SELECT texto FROM {TABLA} WHERE id = %s", (FILA_ID,))  # noqa: S608
        _exigir(cursor.fetchone() == ("SINT-humo",), "MariaDB no devolvió la fila insertada")
    _ok("MariaDB: fila insertada y leída")


def humo_qdrant() -> None:
    """Upsert de dos puntos de empresas distintas y búsqueda filtrada por owner_id."""
    cliente = _qdrant()
    if not cliente.collection_exists(COLECCION):
        cliente.create_collection(
            COLECCION, vectors_config=models.VectorParams(size=4, distance=models.Distance.COSINE)
        )
        cliente.create_payload_index(COLECCION, "owner_id", field_schema=models.PayloadSchemaType.KEYWORD)
    cliente.upsert(
        COLECCION,
        points=[
            models.PointStruct(id=1, vector=[1.0, 0.0, 0.0, 0.0], payload={"owner_id": OWNER_A, "texto": "SINT-a"}),
            models.PointStruct(id=2, vector=[1.0, 0.0, 0.0, 0.0], payload={"owner_id": OWNER_B, "texto": "SINT-b"}),
        ],
        wait=True,
    )
    filtro = models.Filter(must=[models.FieldCondition(key="owner_id", match=models.MatchValue(value=OWNER_A))])
    puntos = cliente.query_points(COLECCION, query=[1.0, 0.0, 0.0, 0.0], query_filter=filtro, limit=10).points
    _exigir([p.id for p in puntos] == [1], f"el filtro por owner_id devolvió {[p.id for p in puntos]}")
    _ok("Qdrant: upsert y búsqueda filtrada por owner_id (solo vuelve el punto de esa empresa)")


def _url_mlflow() -> str:
    return f"http://{HOST}:{_env('MLFLOW_PUERTO')}"


def _hay_trazas_en_mlflow() -> bool:
    cuerpo = json.dumps(
        {
            "locations": [{"type": "MLFLOW_EXPERIMENT", "mlflow_experiment": {"experiment_id": EXPERIMENTO_TRAZAS}}],
            "max_results": 1,
        }
    ).encode()
    peticion = urllib.request.Request(  # noqa: S310
        f"{_url_mlflow()}/api/3.0/mlflow/traces/search",
        data=cuerpo,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(peticion, timeout=5) as respuesta:  # noqa: S310
        return bool(json.load(respuesta).get("traces"))


def humo_mlflow() -> None:
    """Envía una traza OTLP/HTTP a MLflow y la recupera por su id."""
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor

    proveedor = TracerProvider(resource=Resource.create({"service.name": "secopilot-humo"}))
    exportador = OTLPSpanExporter(
        endpoint=f"{_url_mlflow()}/v1/traces", headers={"x-mlflow-experiment-id": EXPERIMENTO_TRAZAS}
    )
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    with proveedor.get_tracer("secopilot.humo").start_as_current_span("humo") as span:
        traza = f"tr-{span.get_span_context().trace_id:032x}"
    proveedor.shutdown()

    for _ in range(30):
        try:
            with urllib.request.urlopen(f"{_url_mlflow()}/api/3.0/mlflow/traces/{traza}", timeout=5) as r:  # noqa: S310
                if r.status == 200:
                    _ok(f"MLflow: traza {traza} recibida por OTLP y encontrada en el experimento {EXPERIMENTO_TRAZAS}")
                    return
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
        time.sleep(1)
    raise AssertionError(f"MLflow no devolvió la traza {traza} en 30 s")


def _existe(modulo: str) -> bool:
    try:
        return importlib.util.find_spec(modulo) is not None
    except ModuleNotFoundError:
        return False


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        return int(s.getsockname()[1])


def _esperar_salud(url: str, proceso: subprocess.Popen[bytes]) -> None:
    for _ in range(30):
        _exigir(proceso.poll() is None, f"la API terminó al arrancar (código {proceso.returncode})")
        try:
            with urllib.request.urlopen(f"{url}/api/v1/salud", timeout=2) as r:  # noqa: S310
                if r.status == 200:
                    return
        except (urllib.error.URLError, ConnectionError):
            pass
        time.sleep(1)
    raise AssertionError(f"{url}/api/v1/salud no respondió en 30 s")


def _pliego_sint() -> bytes:
    """PDF SINT- de la fábrica de pruebas (S1-06); humo.py se ejecuta desde backend/."""
    sys.path.insert(0, str(Path.cwd()))
    # Import dinámico: mypy no resuelve el módulo, así que no hace falta `type: ignore` ni antes de que
    # exista la fábrica (S1-04) ni antes ni después de que tenga `pliego_sint_s1` (S1-06). Si falta,
    # falla al ejecutarse; humo_aplicacion solo llega aquí cuando existe el harness (S1-14).
    fabrica = importlib.import_module("tests.fabricas.pdf")
    return bytes(fabrica.pliego_sint_s1())


def humo_aplicacion() -> None:
    """API y worker (S1-12a) y, si existe, una corrida del harness (S1-14)."""
    if not _existe("secopilot.trabajos.worker"):
        print("  AVISO  API y worker: secopilot.trabajos.worker aún no existe (llega con S1-12a)")  # noqa: T201
        return
    if Path("alembic.ini").exists():
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
        _ok("Migraciones aplicadas (alembic upgrade head)")
    entorno = {**os.environ, "SECOPILOT_CLIENTE_MODELO": "reproducir", "SECOPILOT_CLIENTE_SECOP": "reproducir"}
    if _existe("secopilot.api.crear_cuenta"):
        subprocess.run([sys.executable, "-m", "secopilot.api.crear_cuenta", "--desarrollo"], env=entorno, check=True)
        _ok("Cuentas de desarrollo creadas (crear_cuenta --desarrollo)")
    url = f"http://{HOST}:{_puerto_libre()}"
    api = subprocess.Popen(  # noqa: S603
        [
            sys.executable,
            "-m",
            "uvicorn",
            "--factory",
            "secopilot.api.app:crear_app",
            "--host",
            HOST,
            "--port",
            url.rsplit(":", 1)[1],
        ],
        env=entorno,
    )
    worker = subprocess.Popen([sys.executable, "-m", "secopilot.trabajos.worker"], env=entorno)
    try:
        _esperar_salud(url, api)
        _ok(f"API: {url}/api/v1/salud responde 200")
        time.sleep(3)
        _exigir(worker.poll() is None, f"el worker terminó al arrancar (código {worker.returncode})")
        _ok("Worker: sigue en marcha tras arrancar")
        if not _existe("secopilot.harness.eval"):
            print("  AVISO  Harness: secopilot.harness.eval aún no existe (llega con S1-14)")  # noqa: T201
            return
        with tempfile.TemporaryDirectory() as salida:
            pliego = Path(salida) / "SINT-pliego.pdf"
            pliego.write_bytes(_pliego_sint())
            orden = ["--humo", "--api", url, "--pliego", str(pliego), "--salida", salida]
            subprocess.run(  # noqa: S603
                [sys.executable, "-m", "secopilot.harness.eval", *orden],
                env=entorno,
                check=True,
            )
        _ok("Harness: corrida de humo sobre un proceso SINT- con ClienteReproductor")
    finally:
        for proceso in (worker, api):
            proceso.terminate()
            proceso.wait(timeout=10)


def main() -> None:
    """Ejecuta el humo de los servicios; MLflow solo con --observabilidad."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verificar-persistencia", action="store_true")
    parser.add_argument("--observabilidad", action="store_true", help="comprueba también MLflow (ADR-009)")
    args = parser.parse_args()
    if args.verificar_persistencia:
        verificar_persistencia(observabilidad=args.observabilidad)
    print("Humo de los servicios:")  # noqa: T201
    humo_s3()
    humo_mariadb()
    humo_qdrant()
    if args.observabilidad:
        humo_mlflow()
    humo_aplicacion()
    print("Humo superado: los servicios responden.")  # noqa: T201


if __name__ == "__main__":
    main()
