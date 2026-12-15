"""Regla de composición del gold set (S0-11, PRD 1.6 §7.1 reglas 5, 6 y 8).

Comprueba la lista elegida en ``eval/gold/plan.md`` con la regla escrita en el plan:

1. Todos los procesos son de licitación o selección abreviada.
2. Al menos 1 es mayoritariamente escaneado (decisión del autor del 11-dic).
3. Al menos 2 traen proyecto y definitivo.
4. Ninguno es de telecomunicaciones (regla 8). Si no está comprobado, es un aviso, no un fallo.
5. Las particiones `dev` y `test` no comparten procesos ni perfiles base (regla 5).
6. Los procesos con adendas se declaran (desde el PRD 1.6 no se excluyen).

Solo usa metadatos públicos (identificador de SECOP II y propiedades del proceso), sin documentos.
Uso: ``python eval/gold/composicion.py``. Sale con 1 si alguna regla falla.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

# "licitacion_o_seleccion_abreviada": el PRD 1.6 §7.1 lo afirma sin decir cuál de las dos.
MODALIDADES_VALIDAS = frozenset({"licitacion", "seleccion_abreviada", "licitacion_o_seleccion_abreviada"})


@dataclass(frozen=True)
class Proceso:
    """Metadatos públicos de un proceso del gold set."""

    codigo: str
    particion: str  # "dev" o "test"
    modalidad: str
    escaneado: bool  # mayoritariamente escaneado
    proyecto_y_definitivo: bool
    adendas: bool
    telecomunicaciones: bool | None  # None: sin comprobar


@dataclass(frozen=True)
class Perfil:
    """Perfil base y su partición."""

    nombre: str
    particion: str
    real: bool
    rup_pdf: bool


# Lista elegida en eval/gold/plan.md §4 (PRD 1.6 §7.1, «Composición inicial»).
# Telecomunicaciones: MJ revisó el objeto de los seis en SECOP II el 15-dic; ninguno lo es.
PROCESOS: tuple[Proceso, ...] = (
    # SAMC-014-2026, objeto: adquisición de un software (docs/spikes/secop-ficha.md).
    Proceso("CO1.NTC.10633812", "dev", "seleccion_abreviada", False, True, False, False),
    Proceso("CO1.NTC.10203660", "dev", "licitacion_o_seleccion_abreviada", False, True, False, False),
    Proceso("CO1.NTC.7850126", "test", "licitacion_o_seleccion_abreviada", False, True, False, False),
    Proceso("CO1.NTC.8064830", "test", "licitacion_o_seleccion_abreviada", False, False, False, False),
    Proceso("CO1.NTC.9085292", "test", "licitacion_o_seleccion_abreviada", False, True, False, False),
    # Escaneado al 98 %.
    Proceso("CO1.NTC.8647934", "test", "licitacion_o_seleccion_abreviada", True, True, False, False),
)

PERFILES: tuple[Perfil, ...] = (
    Perfil("SINT-B", "dev", real=False, rup_pdf=True),
    Perfil("real", "test", real=True, rup_pdf=True),
    Perfil("SINT-A", "test", real=False, rup_pdf=False),
)


def comprobar(procesos: tuple[Proceso, ...], perfiles: tuple[Perfil, ...]) -> tuple[list[str], list[str]]:
    """Devuelve (fallos, avisos)."""
    fallos: list[str] = []
    avisos: list[str] = []
    for p in procesos:
        if p.modalidad not in MODALIDADES_VALIDAS:
            fallos.append(f"{p.codigo}: modalidad {p.modalidad} (solo licitación o selección abreviada)")
        if p.telecomunicaciones:
            fallos.append(f"{p.codigo}: es de telecomunicaciones (regla 8)")
        elif p.telecomunicaciones is None:
            avisos.append(f"{p.codigo}: falta comprobar que no es de telecomunicaciones (regla 8)")
        if p.adendas:
            avisos.append(f"{p.codigo}: trae adendas; el plan lo declara")
        if p.particion not in {"dev", "test"}:
            fallos.append(f"{p.codigo}: partición {p.particion} desconocida")
    if sum(p.escaneado for p in procesos) < 1:
        fallos.append("ningún proceso mayoritariamente escaneado (mínimo 1)")
    if sum(p.proyecto_y_definitivo for p in procesos) < 2:
        fallos.append("menos de 2 procesos con proyecto y definitivo")
    codigos = [p.codigo for p in procesos]
    if len(codigos) != len(set(codigos)):
        fallos.append("hay procesos repetidos")
    for particion in ("dev", "test"):
        if not any(p.particion == particion for p in procesos):
            fallos.append(f"la partición {particion} no tiene procesos")
        if not any(f.particion == particion for f in perfiles):
            fallos.append(f"la partición {particion} no tiene perfil base")
    nombres = [f.nombre for f in perfiles]
    if len(nombres) != len(set(nombres)):
        fallos.append("un perfil base está en las dos particiones (regla 5)")
    if sum(f.real for f in perfiles) != 1:
        fallos.append("debe haber exactamente un perfil base real")
    if not any(f.rup_pdf for f in perfiles) or all(f.rup_pdf for f in perfiles):
        fallos.append("hace falta al menos un perfil base con RUP en PDF y otro sin él (regla 2)")
    return fallos, avisos


def main() -> int:
    """Punto de entrada."""
    fallos, avisos = comprobar(PROCESOS, PERFILES)
    dev = sum(p.particion == "dev" for p in PROCESOS)
    print(f"Procesos: {len(PROCESOS)} ({dev} de desarrollo, {len(PROCESOS) - dev} de prueba)")  # noqa: T201
    for a in avisos:
        print(f"AVISO  {a}")  # noqa: T201
    for f in fallos:
        print(f"FALLA  {f}")  # noqa: T201
    print("Composición: " + ("no cumple" if fallos else "cumple"))  # noqa: T201
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
