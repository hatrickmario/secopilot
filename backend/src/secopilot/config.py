"""Configuración del proceso (ADR-008 §3.12). Las demás historias añaden aquí sus campos."""

from pathlib import Path
from typing import Literal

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
