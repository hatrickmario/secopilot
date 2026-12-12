"""Escribe el OpenAPI de la aplicación en `backend/openapi.json`: `python -m secopilot.api.exportar_openapi`."""

import json
from pathlib import Path

from secopilot.api.app import crear_app

# Calculada desde el paquete, no desde el directorio actual.
DESTINO = Path(__file__).resolve().parents[3] / "openapi.json"


def main() -> None:
    """Exporta con formato estable para que G4 compare bytes."""
    texto = json.dumps(crear_app().openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    DESTINO.write_bytes(texto.encode())


if __name__ == "__main__":
    main()
