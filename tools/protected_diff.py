"""Check protected-diff (ADR-007 §9.1 y §5.3).

- Un PR que toca `protected_paths` necesita la etiqueta `hitl-approved` puesta por alguien distinto del autor.
- En un PR de historia, los cambios en las carpetas de aceptación (`backend/tests/aceptacion/**` y, en la interfaz,
  `frontend/src/aceptacion/**`) solo vienen de commits `Role: tester`, y esos commits solo tocan esas carpetas.

Uso (en GitHub Actions): python tools/protected_diff.py --repo <checkout del PR>
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import (
    Commit,
    aprobacion_valida,
    archivos_cambiados,
    coincide,
    commits,
    contexto_pr,
    fallar,
    perfil,
    tipo_de_pr,
)

# Las pruebas de aceptación de la interfaz son de Vitest y viven junto al código que prueban (S1-13a): su carpeta es la
# del tester, igual que la del backend.
ACEPTACION = ["backend/tests/aceptacion/**", "frontend/src/aceptacion/**"]


def revisar_roles(lista: list[Commit]) -> list[str]:
    """Regla del tester para los PR de historia."""
    errores = []
    for c in lista:
        rol = c.trailers().get("Role")
        toca_aceptacion = [a for a in c.archivos if coincide(a, ACEPTACION)]
        if toca_aceptacion and rol != "tester":
            errores.append(f"{c.sha[:8]}: toca {toca_aceptacion[0]} sin `Role: tester`")
        if rol == "tester":
            fuera = [a for a in c.archivos if not coincide(a, ACEPTACION)]
            if fuera:
                errores.append(f"{c.sha[:8]}: commit `Role: tester` que toca {fuera[0]}, fuera de la aceptación")
    return errores


def main() -> int:
    """Punto de entrada."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    args = parser.parse_args()
    ctx = contexto_pr()
    conf = perfil()
    errores: list[str] = []
    protegidos = [
        a for a in archivos_cambiados(args.repo, ctx.base_sha, ctx.cabeza_sha) if coincide(a, conf["protected_paths"])
    ]
    if protegidos:
        valida, motivo = aprobacion_valida(ctx)
        print(f"Rutas protegidas tocadas: {', '.join(protegidos)}")  # noqa: T201
        if not valida:
            errores.append(f"toca rutas protegidas y {motivo}")
    if tipo_de_pr(ctx.rama) == "historia":
        errores += revisar_roles(commits(args.repo, ctx.base_sha, ctx.cabeza_sha))
    return fallar(errores, "protected-diff")


if __name__ == "__main__":
    sys.exit(main())
