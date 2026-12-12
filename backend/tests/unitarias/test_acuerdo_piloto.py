"""Pruebas de eval/piloto/acuerdo.py (S0-08) con anotaciones inventadas."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

RUTA = Path(__file__).resolve().parents[3] / "eval" / "piloto" / "acuerdo.py"


def _cargar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("acuerdo_piloto", RUTA)
    assert spec is not None
    assert spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


acuerdo = _cargar()


def _req(id_: str, pagina: int, texto: str, estado: str = "Cumple", tipo: str = "habilitante") -> object:
    return acuerdo.Requisito(
        id=id_, pagina=pagina, texto=texto, tipo=tipo, categoria="juridica", subsanable="si", estado=estado
    )


def test_el_solapamiento_ignora_tildes_y_mayusculas() -> None:
    assert acuerdo.solapamiento("Certificado de Existencia", "certificado de existéncia") == 1.0
    assert acuerdo.solapamiento("uno dos tres cuatro", "uno dos") == 0.5
    assert acuerdo.solapamiento("", "") == 0.0


def test_empareja_uno_a_uno_en_la_misma_pagina() -> None:
    a = (_req("A1", 12, "aportar certificado de existencia"), _req("A2", 13, "indice de liquidez mayor a uno"))
    b = (
        _req("B1", 12, "aportar certificado de existencia y representacion"),
        _req("B2", 12, "aportar certificado de existencia"),
        _req("B3", 14, "indice de liquidez mayor a uno"),
    )
    pares = acuerdo.emparejar(a, b)
    assert [(x.id, y.id) for x, y in pares] == [("A1", "B2")]


def test_no_empareja_por_debajo_de_la_mitad() -> None:
    a = (_req("A1", 12, "uno dos tres cuatro cinco"),)
    b = (_req("B1", 12, "uno dos seis siete ocho"),)
    assert acuerdo.emparejar(a, b) == []


def test_kappa_de_cohen_conocida() -> None:
    a = ["Cumple"] * 20 + ["No cumple"] * 5 + ["Cumple"] * 10 + ["No cumple"] * 15
    b = ["Cumple"] * 20 + ["Cumple"] * 5 + ["No cumple"] * 10 + ["No cumple"] * 15
    assert acuerdo.kappa(a, b) == pytest.approx(0.4)
    assert acuerdo.kappa(["Cumple", "Cumple"], ["Cumple", "Cumple"]) is None
    assert acuerdo.kappa([], []) is None


def _escribir(ruta: Path, anotador: str, requisitos: list[dict[str, object]]) -> Path:
    datos = {"anotador": anotador, "minutos_extraccion": 60, "minutos_estado": 30, "requisitos": requisitos}
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


def _fila(id_: str, pagina: int, texto: str, estado: str) -> dict[str, object]:
    return {
        "id": id_,
        "pagina": pagina,
        "texto": texto,
        "tipo": "habilitante",
        "categoria": "juridica",
        "subsanable": "si",
        "estado": estado,
    }


def test_el_informe_da_cifras_sin_texto_de_documentos(tmp_path: Path) -> None:
    secreto = "texto literal que no debe salir"
    a = _escribir(
        tmp_path / "a.json",
        "A",
        [_fila("A1", 12, secreto, "Cumple"), _fila("A2", 12, "otro requisito distinto", "Sin evidencia")],
    )
    b = _escribir(
        tmp_path / "b.json",
        "B",
        [_fila("B1", 12, secreto, "Cumple"), _fila("B2", 12, "otro requisito distinto", "Cumple")],
    )
    salida = tmp_path / "resultado.md"
    assert acuerdo.main(["--a", str(a), "--b", str(b), "--salida", str(salida)]) == 0
    texto = salida.read_text(encoding="utf-8")
    assert secreto not in texto
    assert "| F1 entre anotadores sobre la extracción | 1,00 |" in texto
    assert "Estado distinto: A2/B2" in texto
    assert "| A | 30,00 | 15,00 | 90 |" in texto
    # Mínimo del PRD: (300 * 30 + 500 * 15) / 60 = 275 h.
    assert "| Mínimo del PRD | 300 | 500 | 275,0 |" in texto
    assert "se revisa la guía" in texto.lower()


def test_rechaza_ids_repetidos(tmp_path: Path) -> None:
    ruta = _escribir(tmp_path / "a.json", "A", [_fila("A1", 1, "x", "Cumple"), _fila("A1", 2, "y", "Cumple")])
    with pytest.raises(ValueError, match="repetidos"):
        acuerdo.leer(ruta)


def test_sin_rutas_ni_carpeta_local_falla(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECOPILOT_GOLD_DIR", raising=False)
    with pytest.raises(SystemExit):
        acuerdo.main([])
