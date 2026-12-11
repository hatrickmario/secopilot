"""Humo de los servicios locales (S0-02, nivel G6 de ADR-008 §5.2).

Comprueba los cuatro servicios de compose.yml con datos fijos y sin contenido real:

1. Versity S3: guarda y recupera un objeto con boto3 y compara el SHA-256; una lectura sin credenciales se rechaza.
2. MariaDB: versión 12.3; inserta y lee una fila.
3. Qdrant: upsert y búsqueda filtrada por owner_id.
4. Phoenix: envía una traza OTLP y la encuentra al consultar su API.

Con --verificar-persistencia, antes de escribir exige que los datos de una corrida anterior sigan ahí
(para `make down && make up`). Se ejecuta desde backend/ con `uv run --locked python ../tools/humo.py`.
Lee la configuración del entorno, que el Makefile carga desde .env o .env.example.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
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
PROYECTO_PHOENIX = "secopilot-humo"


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


def verificar_persistencia() -> None:
    """Exige que los datos de una corrida anterior sigan en los cuatro servicios."""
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
    _exigir(bool(_spans_de_phoenix()), "Phoenix perdió las trazas de humo")
    _ok("Phoenix conserva las trazas de humo")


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


def _spans_de_phoenix() -> list[dict[str, object]]:
    url = f"http://{HOST}:{_env('PHOENIX_PUERTO')}/v1/projects/{PROYECTO_PHOENIX}/spans?limit=100"
    try:
        with urllib.request.urlopen(url, timeout=5) as respuesta:
            datos: list[dict[str, object]] = json.load(respuesta).get("data", [])
            return datos
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return []
        raise


def humo_phoenix() -> None:
    """Envía una traza OTLP/HTTP y la busca en la API de Phoenix."""
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor

    marca = f"humo-{uuid.uuid4()}"
    proveedor = TracerProvider(resource=Resource.create({"openinference.project.name": PROYECTO_PHOENIX}))
    exportador = OTLPSpanExporter(endpoint=f"http://{HOST}:{_env('PHOENIX_PUERTO')}/v1/traces")
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    with proveedor.get_tracer("secopilot.humo").start_as_current_span(marca):
        pass
    proveedor.shutdown()

    for _ in range(30):
        if any(span.get("name") == marca for span in _spans_de_phoenix()):
            _ok(f"Phoenix: traza «{marca}» recibida y encontrada en el proyecto {PROYECTO_PHOENIX}")
            return
        time.sleep(1)
    raise AssertionError(f"Phoenix no devolvió la traza {marca} en 30 s")


def main() -> None:
    """Ejecuta el humo de los cuatro servicios."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verificar-persistencia", action="store_true")
    args = parser.parse_args()
    if args.verificar_persistencia:
        verificar_persistencia()
    print("Humo de los servicios:")  # noqa: T201
    humo_s3()
    humo_mariadb()
    humo_qdrant()
    humo_phoenix()
    print("Humo superado: los cuatro servicios responden.")  # noqa: T201


if __name__ == "__main__":
    main()
