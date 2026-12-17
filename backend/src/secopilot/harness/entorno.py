"""Entornos del harness: una API ya levantada (`--api`) o uno propio por repetición (`make eval`).

El entorno propio (design.md de `harness-v0`) crea una base, una colección y un bucket con sufijo aleatorio, aplica las
migraciones, crea las cuentas y levanta la API y el worker por subprocesos. Al salir lo para todo y lo borra, aunque
falle. Cada pieza con efectos (subprocesos, MariaDB, Qdrant, S3, puertos, sueño) llega por `Operaciones`, para probar
las órdenes y la limpieza con dobles. El harness no importa ningún módulo de `secopilot` salvo `contrato`.
"""

import importlib
import re
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
from sqlalchemy.engine import URL, make_url

from secopilot.harness.cliente import RUTA, ErrorHarness

CABECERA_CSRF = {"X-Requested-With": "secopilot-web"}
HOST = "127.0.0.1"
INTERVALO_CONSULTA_S = 5.0
TIEMPO_MAXIMO_S = 300.0
ESPERA_ARRANQUE_S = 60.0
ESPERA_PARADA_S = 10.0
NOMBRE_SEGURO = re.compile(r"^[A-Za-z0-9_.-]+$")
QDRANT_POR_DEFECTO = "http://127.0.0.1:6333"
S3_POR_DEFECTO = ("http://127.0.0.1:7070", "secopilot_dev", "secopilot_dev_secreto")
# El mismo valor por defecto que `Config.base_datos_url`: el `.env` puede no traer la variable.
BASE_DATOS_POR_DEFECTO = "mariadb+pymysql://secopilot:secopilot_dev@127.0.0.1:3306/secopilot"


@dataclass(frozen=True)
class Api:
    """Un cliente HTTP con la cabecera CSRF y lo que el harness hace entre dos consultas de estado."""

    http: httpx.Client
    esperar: Callable[[], None]


@contextmanager
def api_existente(url: str, intervalo_s: float = INTERVALO_CONSULTA_S) -> Iterator[Api]:
    """La API ya levantada en `url`; no crea ni borra nada."""
    with httpx.Client(base_url=url, headers=CABECERA_CSRF, timeout=TIEMPO_MAXIMO_S) as http:
        yield Api(http=http, esperar=lambda: time.sleep(intervalo_s))


class Proceso(Protocol):
    """Lo que el entorno usa de un `subprocess.Popen`."""

    def poll(self) -> int | None: ...
    def terminate(self) -> None: ...
    def kill(self) -> None: ...
    def wait(self, timeout: float | None = None) -> int: ...


def _nombre_seguro(nombre: str) -> str:
    if not NOMBRE_SEGURO.fullmatch(nombre):
        raise ErrorHarness("un nombre del entorno propio tiene caracteres no permitidos")
    return nombre


def _ejecutar(orden: Sequence[str], entorno: Mapping[str, str]) -> None:
    try:
        subprocess.run(list(orden), env=dict(entorno), check=True)  # noqa: S603
    except subprocess.CalledProcessError as error:
        raise ErrorHarness(f"falló `{' '.join(orden[:3])}` (código {error.returncode})") from None


def _lanzar(orden: Sequence[str], entorno: Mapping[str, str]) -> Proceso:
    return subprocess.Popen(list(orden), env=dict(entorno))  # noqa: S603


def _url_base(variables: Mapping[str, str]) -> URL:
    return make_url(variables.get("SECOPILOT_BASE_DATOS_URL") or BASE_DATOS_POR_DEFECTO)


def _conexion_root(variables: Mapping[str, str]) -> Any:
    clave = variables.get("MARIADB_ROOT_PASSWORD")
    if not clave:
        raise ErrorHarness("falta MARIADB_ROOT_PASSWORD: el entorno propio crea la base como root")
    pymysql = importlib.import_module("pymysql")  # sin stubs; solo el entorno propio lo usa

    url = _url_base(variables)
    return pymysql.connect(host=url.host or HOST, port=url.port or 3306, user="root", password=clave, autocommit=True)


def _crear_base(variables: Mapping[str, str], base: str) -> None:
    """Crea la base y da permisos al usuario de `SECOPILOT_BASE_DATOS_URL`."""
    usuario = _url_base(variables).username or ""
    with _conexion_root(variables) as conexion, conexion.cursor() as cursor:
        cursor.execute(f"CREATE DATABASE `{_nombre_seguro(base)}`")
        cursor.execute(f"GRANT ALL ON `{base}`.* TO %s@'%%'", (usuario,))


def _borrar_base(variables: Mapping[str, str], base: str) -> None:
    """Retira el permiso que dio `_crear_base` (`DROP DATABASE` no lo borra) y borra la base."""
    usuario = _url_base(variables).username or ""
    with _conexion_root(variables) as conexion, conexion.cursor() as cursor:
        try:
            cursor.execute(f"REVOKE ALL ON `{_nombre_seguro(base)}`.* FROM %s@'%%'", (usuario,))
        except Exception as error:  # el permiso puede no existir si falló al crear; la base se borra igual
            sys.stderr.write(f"No se pudo retirar el permiso sobre {base}: {type(error).__name__}\n")
        cursor.execute(f"DROP DATABASE IF EXISTS `{_nombre_seguro(base)}`")


def _borrar_coleccion(variables: Mapping[str, str], coleccion: str) -> None:
    url = variables.get("SECOPILOT_QDRANT_URL", QDRANT_POR_DEFECTO)
    respuesta = httpx.delete(f"{url}/collections/{_nombre_seguro(coleccion)}", timeout=TIEMPO_MAXIMO_S)
    if respuesta.status_code not in (200, 404):
        raise ErrorHarness(f"borrar la colección: Qdrant respondió {respuesta.status_code}")


def _borrar_bucket(variables: Mapping[str, str], bucket: str) -> None:
    import boto3
    from botocore.config import Config

    endpoint, acceso, secreta = S3_POR_DEFECTO
    cliente = boto3.client(
        "s3",
        endpoint_url=variables.get("SECOPILOT_S3_ENDPOINT", endpoint),
        aws_access_key_id=variables.get("SECOPILOT_S3_CLAVE_ACCESO", acceso),
        aws_secret_access_key=variables.get("SECOPILOT_S3_CLAVE_SECRETA", secreta),
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )
    if _nombre_seguro(bucket) not in {b["Name"] for b in cliente.list_buckets().get("Buckets", [])}:
        return
    for pagina in cliente.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for objeto in pagina.get("Contents", []):
            cliente.delete_object(Bucket=bucket, Key=objeto["Key"])
    cliente.delete_bucket(Bucket=bucket)


def _puerto_libre() -> int:
    with socket.socket() as zocalo:
        zocalo.bind((HOST, 0))
        return int(zocalo.getsockname()[1])


def _abrir_http(url: str) -> httpx.Client:
    return httpx.Client(base_url=url, headers=CABECERA_CSRF, timeout=TIEMPO_MAXIMO_S)


def _esperar_salud(http: httpx.Client, api: Proceso, dormir: Callable[[float], None], limite_s: float) -> None:
    """Espera a `GET /api/v1/salud`; falla si la API termina antes o se agota la espera."""
    limite = time.monotonic() + limite_s
    while True:
        if api.poll() is not None:
            raise ErrorHarness(f"la API terminó al arrancar (código {api.poll()})")
        try:
            if http.get(f"{RUTA}/salud").status_code == 200:
                return
        except httpx.TransportError:
            pass
        if time.monotonic() >= limite:
            raise ErrorHarness("la API no respondió a /salud al agotarse la espera")
        dormir(1.0)


def _commit_git() -> str:
    """El commit actual (`git rev-parse HEAD`); `ErrorHarness` si git no responde."""
    try:
        resultado = subprocess.run(
            ["git", "rev-parse", "HEAD"],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        raise ErrorHarness("no se pudo leer el commit con git") from None
    return resultado.stdout.strip()


@dataclass(frozen=True)
class Operaciones:
    """Las piezas con efectos del entorno propio. Los valores por defecto son los de producción."""

    ejecutar: Callable[[Sequence[str], Mapping[str, str]], None] = _ejecutar
    lanzar: Callable[[Sequence[str], Mapping[str, str]], Proceso] = _lanzar
    crear_base: Callable[[Mapping[str, str], str], None] = _crear_base
    borrar_base: Callable[[Mapping[str, str], str], None] = _borrar_base
    borrar_coleccion: Callable[[Mapping[str, str], str], None] = _borrar_coleccion
    borrar_bucket: Callable[[Mapping[str, str], str], None] = _borrar_bucket
    puerto_libre: Callable[[], int] = _puerto_libre
    abrir_http: Callable[[str], httpx.Client] = _abrir_http
    esperar_salud: Callable[[httpx.Client, Proceso, Callable[[float], None], float], None] = _esperar_salud
    sufijo: Callable[[], str] = field(default=lambda: secrets.token_hex(4))
    dormir: Callable[[float], None] = time.sleep
    commit: Callable[[], str] = _commit_git


def variables_del_entorno(variables: Mapping[str, str], sufijo: str, commit: str | None = None) -> dict[str, str]:
    """Las variables de los subprocesos: la base, la colección y el bucket propios, el modelo real y SECOP grabado."""
    url = _url_base(variables).set(database=f"secopilot_eval_{sufijo}")
    fijado = {} if commit is None or "SECOPILOT_COMMIT" in variables else {"SECOPILOT_COMMIT": commit}
    return {
        **variables,
        **fijado,
        "SECOPILOT_BASE_DATOS_URL": url.render_as_string(hide_password=False),
        "SECOPILOT_QDRANT_COLECCION": f"fragmentos_eval_{sufijo}",
        # No hay variable de prefijo de S3 (ADR-008): el entorno propio usa un bucket por repetición.
        "SECOPILOT_S3_BUCKET": f"secopilot-eval-{sufijo}",
        "SECOPILOT_CLIENTE_MODELO": "anthropic",
        "SECOPILOT_CLIENTE_SECOP": "reproducir",
    }


def _parar(proceso: Proceso) -> None:
    if proceso.poll() is not None:
        return
    proceso.terminate()
    try:
        proceso.wait(timeout=ESPERA_PARADA_S)
    except subprocess.TimeoutExpired:
        proceso.kill()
        proceso.wait()


@contextmanager
def entorno_propio(
    variables: Mapping[str, str],
    operaciones: Operaciones | None = None,
    intervalo_s: float = INTERVALO_CONSULTA_S,
    espera_arranque_s: float = ESPERA_ARRANQUE_S,
) -> Iterator[Api]:
    """Base, colección y bucket propios, migraciones, cuentas, API y worker. Al salir lo para y lo borra, aunque falle."""
    ops = operaciones or Operaciones()
    sufijo = ops.sufijo()
    commit = None
    if "SECOPILOT_COMMIT" not in variables:
        try:
            commit = ops.commit()
        except ErrorHarness as error:
            commit = "desconocido"
            sys.stderr.write(f"Aviso: {error}; el commit queda «desconocido»\n")
    entorno = variables_del_entorno(variables, sufijo, commit)
    base, coleccion, bucket = (
        f"secopilot_eval_{sufijo}",
        entorno["SECOPILOT_QDRANT_COLECCION"],
        entorno["SECOPILOT_S3_BUCKET"],
    )
    procesos: list[Proceso] = []
    http: httpx.Client | None = None
    try:
        ops.crear_base(variables, base)
        ops.ejecutar([sys.executable, "-m", "alembic", "upgrade", "head"], entorno)
        ops.ejecutar([sys.executable, "-m", "secopilot.api.crear_cuenta", "--desarrollo"], entorno)
        puerto = ops.puerto_libre()
        api = ops.lanzar(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "--factory",
                "secopilot.api.app:crear_app",
                "--host",
                HOST,
                "--port",
                str(puerto),
            ],
            entorno,
        )
        procesos.append(api)
        worker = ops.lanzar([sys.executable, "-m", "secopilot.trabajos.worker"], entorno)
        procesos.append(worker)
        http = ops.abrir_http(f"http://{HOST}:{puerto}")
        ops.esperar_salud(http, api, ops.dormir, espera_arranque_s)

        def esperar() -> None:
            if worker.poll() is not None:
                raise ErrorHarness(f"el worker terminó (código {worker.poll()})")
            ops.dormir(intervalo_s)

        yield Api(http=http, esperar=esperar)
    finally:
        if http is not None:
            http.close()
        for proceso in reversed(procesos):
            _parar(proceso)
        for borrar, nombre in (
            (ops.borrar_base, base),
            (ops.borrar_coleccion, coleccion),
            (ops.borrar_bucket, bucket),
        ):
            try:
                borrar(variables, nombre)
            except Exception as error:
                sys.stderr.write(f"No se pudo borrar {nombre}: {type(error).__name__}\n")
