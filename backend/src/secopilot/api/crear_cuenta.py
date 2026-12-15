"""Crea cuentas por consola: `python -m secopilot.api.crear_cuenta` (ADR-008 §3.8). No hay registro desde la interfaz."""

import argparse
import getpass
import os
import sys
from collections.abc import Sequence
from uuid import UUID

from secopilot.dominio.cuentas import Perfil
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.sesiones import CuentaExistente

# (usuario, variable con la clave, perfil, empresa_id fijo)
CUENTAS_DESARROLLO: tuple[tuple[str, str, Perfil, UUID | None], ...] = (
    ("admin", "SECOPILOT_CLAVE_ADMIN", Perfil.ADMINISTRACION, None),
    ("SINT-A", "SECOPILOT_CLAVE_SINT_A", Perfil.EMPRESA, UUID("00000000-0000-4000-8000-00000000000a")),
    ("SINT-B", "SECOPILOT_CLAVE_SINT_B", Perfil.EMPRESA, UUID("00000000-0000-4000-8000-00000000000b")),
)


def crear_cuentas_desarrollo(contenedor: Contenedor, entorno: dict[str, str] | os._Environ[str]) -> list[str]:
    """Crea o actualiza `admin`, `SINT-A` y `SINT-B`. Si falta una clave, no crea nada y lanza `ValueError`."""
    faltan = [variable for _, variable, _, _ in CUENTAS_DESARROLLO if not entorno.get(variable)]
    if faltan:
        raise ValueError(f"faltan variables de entorno: {', '.join(faltan)}")
    for usuario, variable, perfil, empresa_id in CUENTAS_DESARROLLO:
        contenedor.sesiones.crear_cuenta(usuario, entorno[variable], perfil, empresa_id, actualizar=True)
    return [usuario for usuario, *_ in CUENTAS_DESARROLLO]


def main(argv: Sequence[str] | None = None, contenedor: Contenedor | None = None) -> int:
    """Punto de entrada. Devuelve el código de salida."""
    parser = argparse.ArgumentParser(prog="secopilot.api.crear_cuenta")
    parser.add_argument("--usuario")
    parser.add_argument("--perfil", choices=[p.value for p in Perfil])
    parser.add_argument("--empresa-id", type=UUID)
    parser.add_argument("--desarrollo", action="store_true", help="crea admin, SINT-A y SINT-B con SECOPILOT_CLAVE_*")
    args = parser.parse_args(argv)
    contenedor = contenedor or Contenedor.desde_config()
    try:
        if args.desarrollo:
            usuarios = crear_cuentas_desarrollo(contenedor, os.environ)
            sys.stdout.write(f"Cuentas de desarrollo listas: {', '.join(usuarios)}\n")
            return 0
        if not args.usuario or not args.perfil:
            parser.error("hace falta --usuario y --perfil, o --desarrollo")
        clave = getpass.getpass("Clave: ")
        contenedor.sesiones.crear_cuenta(args.usuario, clave, Perfil(args.perfil), args.empresa_id)
    except (ValueError, CuentaExistente) as error:
        sys.stderr.write(f"ERROR: {error}\n")
        return 1
    sys.stdout.write(f"Cuenta {args.usuario} creada\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
