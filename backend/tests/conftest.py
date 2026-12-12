"""Configuración común de las pruebas (ADR-008 §5.3).

Registra dos perfiles de hypothesis y carga el que indique HYPOTHESIS_PROFILE:
`dev` (100 ejemplos, por defecto) y `ci` (500 ejemplos, derandomize; la CI exporta HYPOTHESIS_PROFILE=ci).
"""

import os

import pytest
from hypothesis import settings

settings.register_profile("dev", max_examples=100)
settings.register_profile("ci", max_examples=500, derandomize=True)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Copia cada `@pytest.mark.scenario` a una propiedad del JUnit, que lee el check `trace` (ADR-007 §9.1)."""
    for item in items:
        for marca in item.iter_markers(name="scenario"):
            if marca.args:
                item.user_properties.append(("scenario", str(marca.args[0])))
