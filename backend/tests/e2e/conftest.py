"""Servicios de G3: la API y el worker como subprocesos sobre `compose.test.yml` (ADR-008 §5.2; interfaz-administracion,
respuesta 1 del design).

- Base propia, `secopilot_test_e2e`, creada vacía y migrada una vez por sesión; las de G2 no se tocan.
- Bucket propio en Versity (`secopilot-e2e`) y Qdrant de pruebas. Credenciales fijas de `compose.test.yml`: no leen
  `.env`.
- `SECOPILOT_CLIENTE_MODELO=reproducir` y `SECOPILOT_CLIENTE_SECOP=reproducir`: el modelo y SECOP II salen de
  `tests/grabaciones`, sin red. Las cuentas son las de `crear_cuenta --desarrollo` con claves fijas de prueba.
- El worker es `tests.e2e.worker_determinista`: el real con el embebedor y el reordenador deterministas (S1-13b).

Lo lanza un ingeniero o la CI con `make e2e` (que levanta los servicios); nunca corre en G1.
"""

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass

import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from secopilot.config import Config
from tests.rutas import BACKEND

HOST = "127.0.0.1"
BASE = "secopilot_test_e2e"
URL_ROOT = URL.create("mariadb+pymysql", "root", "secopilot_root_test", HOST, 13306)
CLAVES = {
    "SECOPILOT_CLAVE_ADMIN": "SINT-clave-admin-e2e",
    "SECOPILOT_CLAVE_SINT_A": "SINT-clave-a-e2e",
    "SECOPILOT_CLAVE_SINT_B": "SINT-clave-b-e2e",
}
ESPERA_ARRANQUE_S = 60


@dataclass(frozen=True)
class Aplicacion:
    """La API en marcha, las claves de las cuentas de desarrollo y su configuración (para sembrar en su misma base)."""

    url: str
    claves: dict[str, str]
    config: Config


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        return int(s.getsockname()[1])


def _base_vacia() -> URL:
    """Deja `secopilot_test_e2e` vacía y devuelve su URL (root: la base es solo de G3)."""
    motor = create_engine(URL_ROOT)
    with motor.connect() as conexion:
        existe = conexion.execute(
            text("SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = :base"), {"base": BASE}
        ).scalar_one()
        if existe:  # `DROP DATABASE IF EXISTS` sobre una base ausente da un aviso, y pytest lo convierte en error
            conexion.execute(text(f"DROP DATABASE {BASE}"))
        conexion.execute(text(f"CREATE DATABASE {BASE} CHARACTER SET utf8mb4"))
    motor.dispose()
    return URL_ROOT.set(database=BASE)


def _entorno(base: URL) -> dict[str, str]:
    entorno = {k: v for k, v in os.environ.items() if not k.startswith(("SECOPILOT_", "OTEL_", "MLFLOW_"))}
    return {
        **entorno,
        **CLAVES,
        "SECOPILOT_ENTORNO": "desarrollo",
        "SECOPILOT_BASE_DATOS_URL": base.render_as_string(hide_password=False),
        "SECOPILOT_S3_ENDPOINT": f"http://{HOST}:17070",
        "SECOPILOT_S3_CLAVE_ACCESO": "secopilot_test",
        "SECOPILOT_S3_CLAVE_SECRETA": "secopilot_test_secreto",
        "SECOPILOT_S3_BUCKET": "secopilot-e2e",
        "SECOPILOT_QDRANT_URL": f"http://{HOST}:16333",
        "SECOPILOT_QDRANT_COLECCION": "fragmentos_e2e",
        "SECOPILOT_CLIENTE_MODELO": "reproducir",
        "SECOPILOT_CLIENTE_SECOP": "reproducir",
        "OTEL_TRACES_EXPORTER": "none",
    }


def _config(entorno: dict[str, str]) -> Config:
    """La `Config` de la API y del worker de la prueba, sin `.env`: las `SECOPILOT_*` de `entorno`, sin el prefijo."""
    campos = {k.removeprefix("SECOPILOT_").lower(): v for k, v in entorno.items() if k.startswith("SECOPILOT_")}
    return Config(_env_file=None, **campos)  # type: ignore[arg-type]


def _esperar_salud(url: str, api: subprocess.Popen[bytes]) -> None:
    limite = time.monotonic() + ESPERA_ARRANQUE_S
    while time.monotonic() < limite:
        if api.poll() is not None:
            pytest.fail(f"la API terminó al arrancar (código {api.returncode})")
        try:
            if httpx.get(f"{url}/api/v1/salud", timeout=2).status_code == 200:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.5)
    pytest.fail(f"{url}/api/v1/salud no respondió en {ESPERA_ARRANQUE_S} s")


@pytest.fixture(scope="session")
def aplicacion() -> Iterator[Aplicacion]:
    """Base migrada, cuentas de desarrollo, API (uvicorn) y worker en marcha; se paran al terminar la sesión."""
    entorno = _entorno(_base_vacia())
    for orden in (["alembic", "upgrade", "head"], ["secopilot.api.crear_cuenta", "--desarrollo"]):
        subprocess.run([sys.executable, "-m", *orden], cwd=BACKEND, env=entorno, check=True)  # noqa: S603
    puerto = _puerto_libre()
    url = f"http://{HOST}:{puerto}"
    orden_api = ["-m", "uvicorn", "--factory", "secopilot.api.app:crear_app", "--host", HOST, "--port", str(puerto)]
    api = subprocess.Popen([sys.executable, *orden_api], cwd=BACKEND, env=entorno)  # noqa: S603
    orden_worker = ["-m", "tests.e2e.worker_determinista"]  # bge-m3 y el reranker no están en G3
    worker = subprocess.Popen([sys.executable, *orden_worker], cwd=BACKEND, env=entorno)  # noqa: S603
    try:
        _esperar_salud(url, api)
        if worker.poll() is not None:
            pytest.fail(f"el worker terminó al arrancar (código {worker.returncode})")
        claves = {"admin": CLAVES["SECOPILOT_CLAVE_ADMIN"], "SINT-A": CLAVES["SECOPILOT_CLAVE_SINT_A"]}
        yield Aplicacion(url=url, claves=claves, config=_config(entorno))
    finally:
        for proceso in (worker, api):
            proceso.terminate()
            try:
                proceso.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proceso.kill()
