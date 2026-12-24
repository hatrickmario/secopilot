"""Configuración del proceso (ADR-008 §3.12). Las demás historias añaden aquí sus campos."""

from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Variables `SECOPILOT_*` del entorno o de `.env`."""

    model_config = SettingsConfigDict(env_prefix="SECOPILOT_", env_file=".env", extra="ignore")

    cliente_modelo: Literal["anthropic", "grabar", "reproducir", "simulado"] = "anthropic"
    modelo: str = "claude-haiku-5-5"
    grabaciones_dir: Path = Path("tests/grabaciones")
    prompts_dir: Path = Path("../prompts")
    commit: str = "desconocido"
    base_datos_url: str = "mariadb+pymysql://secopilot:secopilot_dev@127.0.0.1:3306/secopilot"
    # SECOP II (S1-03). Con `real`, las dos claves son opcionales: si faltan, se consulta sin autenticar.
    cliente_secop: Literal["real", "reproducir"] = "real"
    grabaciones_secop_dir: Path = Path("tests/grabaciones/secop")
    secop_api_key_id: str | None = None
    secop_api_key_secret: SecretStr | None = None
    # OCR de las páginas sin texto (S2-04). `http` es el servidor local de `ocr/` (`make ocr`).
    motor_ocr: Literal["ninguno", "determinista", "http"] = "ninguno"
    ocr_url: str = "http://127.0.0.1:8765"
    # Índice de fragmentos (S1-09b): Qdrant (ADR-003) y su colección.
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_coleccion: str = "fragmentos"
    # Almacén de objetos (S1-04, ADR-001): Versity S3 Gateway. Los valores por defecto son los de `.env.example`.
    s3_endpoint: str = "http://127.0.0.1:7070"
    s3_clave_acceso: str = "secopilot_dev"
    s3_clave_secreta: SecretStr = SecretStr("secopilot_dev_secreto")
    s3_bucket: str = "secopilot"
