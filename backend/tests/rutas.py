"""Rutas del repositorio que usan las pruebas de estructura y de contrato."""

from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
RAIZ = BACKEND.parent
PRD = RAIZ / "docs" / "PRD_SECOPilot.md"
ACEPTACION = BACKEND / "tests" / "aceptacion"
REQUISITOS = ACEPTACION / "requisitos.yaml"
