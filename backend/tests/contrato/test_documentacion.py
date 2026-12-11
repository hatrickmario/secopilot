"""G4: documentación mínima del backend y marcadores de pytest (ADR-008 §5.2 y §5.3)."""

import configparser
import re

from tests.rutas import BACKEND


def test_readme_del_backend_tiene_las_secciones_obligatorias() -> None:
    texto = (BACKEND / "README.md").read_text(encoding="utf-8")
    secciones = set(re.findall(r"^## (.+)$", texto, flags=re.MULTILINE))

    assert {"Instalación", "Órdenes", "Convenciones"} <= secciones


def test_pytest_registra_solo_los_tres_marcadores_del_adr() -> None:
    config = configparser.ConfigParser()
    config.read(BACKEND / "pytest.ini", encoding="utf-8")
    lineas = [linea for linea in config["pytest"]["markers"].splitlines() if linea.strip()]
    nombres = {re.split(r"[(:]", linea, maxsplit=1)[0].strip() for linea in lineas}

    assert nombres == {"fr", "scenario", "usa_modelo"}
