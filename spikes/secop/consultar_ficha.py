"""Spike S0-07: localizar procesos en SECOP II (datos abiertos, conjunto p6dx-8zbt) y ver qué datos de FR-28 trae.

Pregunta: ¿con qué identificador se encuentra un proceso y qué campos de FR-28 vienen informados?

Para cada código (por defecto, cinco procesos del dataset) prueba varias consultas a la API SODA de datos.gov.co,
mide el tiempo, guarda la respuesta real en spikes/secop/respuestas/ y escribe docs/spikes/secop-ficha.md.
Con --desde-respuestas regenera el informe sin red, a partir de lo guardado.

Ejecución (la lanza un ingeniero con red): `make spike-secop`. Opcional: SOCRATA_APP_TOKEN en .env.
Este código es de un spike: el producto nunca lo importa (ADR-007 §7.1).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DOMINIO = "https://www.datos.gov.co"
CONJUNTO = "p6dx-8zbt"
RAIZ = Path(__file__).resolve().parents[2]
RESPUESTAS = RAIZ / "spikes" / "secop" / "respuestas"
INFORME = RAIZ / "docs" / "spikes" / "secop-ficha.md"

# Cinco procesos del dataset citados en el PRD (§12) o en el backlog.
CODIGOS = ["CO1.NTC.10633812", "CO1.NTC.8183227", "CO1.NTC.8843479", "CO1.NTC.8863458", "CO1.NTC.10367218"]

# Campos de FR-28 y columnas candidatas de p6dx-8zbt, en orden de preferencia. Si ninguna existe en los metadatos
# del conjunto, el informe lo dice.
CAMPOS_FR28: dict[str, list[str]] = {
    "nombre": ["nombre_del_procedimiento"],
    "descripcion": ["descripci_n_del_procedimiento", "descripcion_del_procedimiento"],
    "referencia": ["referencia_del_proceso"],
    "entidad": ["entidad", "nombre_entidad"],
    "fase": ["fase"],
    "fecha_cierre": ["fecha_de_recepcion_de", "fecha_de_recepcion_de_respuestas"],
    "presupuesto_oficial": ["precio_base", "valor_total_adjudicacion"],
}

# Columnas donde se busca el código con igualdad exacta.
CAMPOS_IGUALDAD = ["id_del_proceso", "referencia_del_proceso", "id_del_portafolio"]
# Columnas URL donde el código aparece como parámetro (noticeUID=CO1.NTC.…).
CAMPOS_URL = ["urlproceso"]


@dataclass
class Consulta:
    """Una consulta SODA y su resultado."""

    estrategia: str
    parametros: dict[str, str]
    estado: int | None = None
    filas: list[dict[str, Any]] = field(default_factory=list)
    segundos: float = 0.0
    error: str | None = None
    cabeceras: dict[str, str] = field(default_factory=dict)


def _token() -> str | None:
    return os.environ.get("SOCRATA_APP_TOKEN") or None


def _get(url: str) -> tuple[int, Any, dict[str, str], float]:
    peticion = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "secopilot-spike"})  # noqa: S310
    if token := _token():
        peticion.add_header("X-App-Token", token)
    inicio = time.perf_counter()
    try:
        with urllib.request.urlopen(peticion, timeout=60) as respuesta:  # noqa: S310
            cuerpo = json.load(respuesta)
            estado = respuesta.status
            cabeceras = dict(respuesta.headers.items())
    except urllib.error.HTTPError as error:
        texto = error.read().decode("utf-8", errors="replace")[:500]
        return error.code, {"error": texto}, dict(error.headers.items()), time.perf_counter() - inicio
    return estado, cuerpo, cabeceras, time.perf_counter() - inicio


def consultar(estrategia: str, parametros: dict[str, str]) -> Consulta:
    """Ejecuta una consulta SODA sobre el conjunto y mide el tiempo."""
    url = f"{DOMINIO}/resource/{CONJUNTO}.json?{urllib.parse.urlencode(parametros)}"
    consulta = Consulta(estrategia=estrategia, parametros=parametros)
    try:
        estado, cuerpo, cabeceras, segundos = _get(url)
    except (urllib.error.URLError, TimeoutError) as error:
        consulta.error = repr(error)
        return consulta
    consulta.estado, consulta.segundos = estado, segundos
    consulta.cabeceras = {k: v for k, v in cabeceras.items() if k.lower().startswith(("x-", "retry", "age"))}
    if isinstance(cuerpo, list):
        consulta.filas = cuerpo
    else:
        consulta.error = json.dumps(cuerpo, ensure_ascii=False)[:500]
    return consulta


def columnas_del_conjunto() -> dict[str, str]:
    """Devuelve {fieldName: dataTypeName} de los metadatos del conjunto."""
    estado, cuerpo, _, _ = _get(f"{DOMINIO}/api/views/{CONJUNTO}.json")
    if estado != 200:
        return {}
    return {c["fieldName"]: c.get("dataTypeName", "") for c in cuerpo.get("columns", [])}


def estrategias(codigo: str, columnas: dict[str, str]) -> list[tuple[str, dict[str, str]]]:
    """Consultas a probar para un código, de la más estricta a la más amplia."""
    lista: list[tuple[str, dict[str, str]]] = []
    for campo in CAMPOS_IGUALDAD:
        if not columnas or campo in columnas:
            lista.append((f"{campo} = código", {"$where": f"{campo} = '{codigo}'", "$limit": "50"}))
    for campo in CAMPOS_URL:
        if not columnas or campo in columnas:
            sub = f"{campo}.url" if columnas.get(campo) == "url" else campo
            lista.append((f"{sub} contiene el código", {"$where": f"{sub} like '%{codigo}%'", "$limit": "50"}))
    lista.append(("búsqueda de texto $q", {"$q": codigo, "$limit": "50"}))
    return lista


def contiene_codigo(valor: Any, codigo: str) -> bool:
    """True si el valor contiene el código completo (sin que siga otro dígito: 1063381 ≠ 10633812)."""
    texto = json.dumps(valor, ensure_ascii=False) if not isinstance(valor, str) else valor
    return re.search(re.escape(codigo) + r"(?!\d)", texto) is not None


def campos_con_codigo(fila: dict[str, Any], codigo: str) -> list[str]:
    """Columnas de la fila que contienen el código."""
    return sorted(k for k, v in fila.items() if contiene_codigo(v, codigo))


def valor_fr28(fila: dict[str, Any], columnas: dict[str, str]) -> dict[str, tuple[str | None, Any]]:
    """Para cada dato de FR-28: (columna usada, valor) o (None, None) si no existe la columna."""
    resultado: dict[str, tuple[str | None, Any]] = {}
    for dato, candidatas in CAMPOS_FR28.items():
        usada = next((c for c in candidatas if c in fila or c in columnas), None)
        resultado[dato] = (usada, fila.get(usada) if usada else None)
    return resultado


def _texto(valor: Any, maximo: int = 80) -> str:
    if valor is None:
        return "*(sin dato)*"
    texto = valor.get("url", json.dumps(valor)) if isinstance(valor, dict) else str(valor)
    texto = " ".join(texto.split()).replace("|", "\\|")
    return texto if len(texto) <= maximo else texto[: maximo - 1] + "…"


def ejecutar(codigos: list[str]) -> None:
    """Consulta la fuente y guarda una respuesta por código."""
    RESPUESTAS.mkdir(parents=True, exist_ok=True)
    columnas = columnas_del_conjunto()
    (RESPUESTAS / "_columnas.json").write_text(json.dumps(columnas, ensure_ascii=False, indent=2), encoding="utf-8")
    for codigo in codigos:
        consultas = [consultar(nombre, parametros) for nombre, parametros in estrategias(codigo, columnas)]
        registro = {
            "codigo": codigo,
            "consultado_en": datetime.now(UTC).isoformat(timespec="seconds"),
            "con_app_token": _token() is not None,
            "consultas": [c.__dict__ for c in consultas],
        }
        destino = RESPUESTAS / f"{codigo}.json"
        destino.write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{codigo}: " + ", ".join(f"{c.estrategia} → {c.estado} ({len(c.filas)} filas)" for c in consultas))  # noqa: T201


def informe() -> str:
    """Construye el informe a partir de las respuestas guardadas."""
    columnas: dict[str, str] = json.loads((RESPUESTAS / "_columnas.json").read_text(encoding="utf-8"))
    registros = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RESPUESTAS.glob("CO1.*.json"))]
    lineas = [
        "# Spike S0-07 · Ficha del proceso desde SECOP II",
        "",
        f"Fuente: API SODA de datos.gov.co, conjunto `{CONJUNTO}`. Generado por `make spike-secop` "
        f"({datetime.now(UTC).date().isoformat()}). Respuestas reales en `spikes/secop/respuestas/`.",
        "",
        f"Columnas del conjunto según sus metadatos: {len(columnas) or 'no disponibles'}.",
        "",
        "## Cómo se localizó cada proceso",
        "",
        "| Código | Consulta | HTTP | Filas | Filas con el código exacto | Columnas que contienen el código | Segundos |",
        "|---|---|---|---|---|---|---|",
    ]
    tiempos: list[float] = []
    resumen_regla: dict[str, set[str]] = {}
    fichas: dict[str, dict[str, Any] | None] = {}
    for registro in registros:
        codigo = registro["codigo"]
        fichas[codigo] = None
        for c in registro["consultas"]:
            exactas = [f for f in c["filas"] if campos_con_codigo(f, codigo)]
            cols = sorted({col for f in exactas for col in campos_con_codigo(f, codigo)})
            if c["estado"] == 200:
                tiempos.append(c["segundos"])
            if exactas:
                resumen_regla.setdefault(c["estrategia"], set()).add(codigo)
                fichas[codigo] = fichas[codigo] or exactas[0]
            estado = c["estado"] if c["error"] is None else f"{c['estado']}: {_texto(c['error'], 60)}"
            lineas.append(
                f"| {codigo} | {c['estrategia']} | {estado} | {len(c['filas'])} | {len(exactas)} | "
                f"{', '.join(cols) or '—'} | {c['segundos']:.2f} |"
            )
    lineas += ["", "## Regla única", ""]
    todos = {r["codigo"] for r in registros}
    unicas = [e for e, cods in resumen_regla.items() if cods == todos]
    if unicas:
        lineas.append(f"Localizan los {len(todos)} procesos: " + "; ".join(f"`{e}`" for e in unicas) + ".")
    else:
        lineas.append(
            "**Ninguna consulta localiza los cinco procesos.** Ver la propuesta y abrir el issue de decisión antes de S1-03."
        )
    for e, cods in resumen_regla.items():
        lineas.append(f"- `{e}`: {len(cods)} de {len(todos)} ({', '.join(sorted(cods))})")

    lineas += ["", "## Datos de FR-28 por proceso", ""]
    cabecera = list(CAMPOS_FR28)
    lineas.append("| Código | " + " | ".join(cabecera) + " |")
    lineas.append("|---|" + "---|" * len(cabecera))
    for codigo, fila in fichas.items():
        if fila is None:
            lineas.append(f"| {codigo} | " + " | ".join(["*(no localizado)*"] * len(cabecera)) + " |")
            continue
        valores = valor_fr28(fila, columnas)
        lineas.append(f"| {codigo} | " + " | ".join(_texto(valores[d][1], 50) for d in cabecera) + " |")
    lineas += ["", "Columna usada para cada dato de FR-28:", ""]
    for dato, candidatas in CAMPOS_FR28.items():
        usada = next((c for c in candidatas if c in columnas), None)
        lineas.append(f"- **{dato}**: `{usada}`" if usada else f"- **{dato}**: ninguna de {candidatas} existe")

    con_token = any(r["con_app_token"] for r in registros)
    cabeceras = {k: v for r in registros for c in r["consultas"] for k, v in c["cabeceras"].items()}
    lineas += [
        "",
        "## Tiempos, credenciales y límites",
        "",
        f"- Respuestas 200: {len(tiempos)}; mediana {sorted(tiempos)[len(tiempos) // 2]:.2f} s, máximo {max(tiempos):.2f} s."
        if tiempos
        else "- Ninguna respuesta 200.",
        f"- Consultas {'con' if con_token else 'sin'} `X-App-Token`.",
        "- Cabeceras de la respuesta relevantes para límites: "
        + (", ".join(f"`{k}: {_texto(v, 40)}`" for k, v in sorted(cabeceras.items())) or "ninguna"),
        "",
        "## Varias filas o ninguna",
        "",
        "*(Completar al revisar el informe: qué hacer si la consulta devuelve varias filas del mismo proceso o ninguna.)*",
        "",
    ]
    return "\n".join(lineas)


def main() -> None:
    """Punto de entrada."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desde-respuestas", action="store_true", help="regenera el informe sin red")
    parser.add_argument("codigos", nargs="*", default=CODIGOS)
    args = parser.parse_args()
    if not args.desde_respuestas:
        ejecutar(args.codigos)
    INFORME.parent.mkdir(parents=True, exist_ok=True)
    INFORME.write_text(informe(), encoding="utf-8")
    print(f"Informe: {INFORME.relative_to(RAIZ)}")  # noqa: T201


if __name__ == "__main__":
    main()
