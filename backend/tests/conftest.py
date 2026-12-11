"""Configuración común de las pruebas (ADR-008 §5.3).

Registra dos perfiles de hypothesis y carga el que indique HYPOTHESIS_PROFILE:
`dev` (100 ejemplos, por defecto) y `ci` (500 ejemplos, derandomize; la CI exporta HYPOTHESIS_PROFILE=ci).
"""

import os

from hypothesis import settings

settings.register_profile("dev", max_examples=100)
settings.register_profile("ci", max_examples=500, derandomize=True)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))
