# ruff: noqa: S101, S603, S607, D103
"""Pruebas de los scripts de las compuertas (tools/), con repositorios git temporales."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import comun
import data_guard
import pr_metadata
import protected_diff
import trace_check

CONF = comun.perfil()


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "master")
    _git(tmp_path, "config", "user.email", "sint@example.invalid")
    _git(tmp_path, "config", "user.name", "SINT")
    (tmp_path / "README.md").write_text("base\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    return tmp_path


def _commit(repo: Path, archivos: dict[str, str | bytes], mensaje: str) -> str:
    for ruta, contenido in archivos.items():
        destino = repo / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(contenido, bytes):
            destino.write_bytes(contenido)
        else:
            destino.write_text(contenido)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", mensaje)
    return _git(repo, "rev-parse", "HEAD").strip()


@pytest.mark.parametrize(
    ("ruta", "patrones", "esperado"),
    [
        ("backend/tests/fabricas/x/SINT-a.pdf", ["backend/tests/fabricas/**"], True),
        ("backend/tests/fabricas.pdf", ["backend/tests/fabricas/**"], False),
        ("openspec/changes/c1/specs/a/spec.md", ["openspec/changes/*/specs/**"], True),
        ("openspec/changes/c1/tasks.md", ["openspec/changes/*/specs/**"], False),
        ("Makefile", ["Makefile"], True),
        ("gold-01.json", ["gold-*"], True),
    ],
)
def test_coincide(ruta: str, patrones: list[str], esperado: bool) -> None:
    assert comun.coincide(ruta, patrones) is esperado


@pytest.mark.parametrize(
    ("rama", "tipo"),
    [
        ("EBI-42/add-citation-check", "historia"),
        ("planning/S1", "planning"),
        ("close/S0-boot", "cierre"),
        ("factory/s0-03-ci", "factory"),
        ("feature/x", "desconocido"),
    ],
)
def test_tipo_de_pr(rama: str, tipo: str) -> None:
    assert comun.tipo_de_pr(rama) == tipo


def test_data_guard_rechaza_un_pdf_real_y_acepta_un_sintetico(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD").strip()
    cabeza = _commit(
        repo,
        {
            "docs/pliego.pdf": b"%PDF-1.4",
            "backend/tests/fabricas/SINT-pliego.pdf": b"%PDF-1.4",
            "eval/gold-publico/pliego-publico.pdf": b"%PDF-1.4",
            "backend/tests/fabricas/sin-prefijo.docx": b"PK",
        },
        "docs",
    )
    errores = data_guard.revisar(comun.archivos_cambiados(repo, base, cabeza), repo, CONF)

    assert len(errores) == 2
    assert any("docs/pliego.pdf" in e for e in errores)
    assert any("sin-prefijo.docx" in e for e in errores)


def test_data_guard_rechaza_texto_largo_en_un_manifiesto(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD").strip()
    cabeza = _commit(
        repo,
        {
            "eval/corridas/ok.json": json.dumps({"modelo": "claude-haiku-5-5", "f1": 0.9}),
            "eval/corridas/malo.json": json.dumps({"cita": "x" * 500}),
            "gold-anotaciones.csv": "a,b\n",
        },
        "corridas",
    )
    errores = data_guard.revisar(comun.archivos_cambiados(repo, base, cabeza), repo, CONF)

    assert len(errores) == 2
    assert any("malo.json" in e for e in errores)
    assert any("gold-anotaciones.csv" in e for e in errores)


def test_protected_diff_exige_role_tester_en_aceptacion(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD").strip()
    _commit(repo, {"backend/tests/aceptacion/test_a.py": "x = 1\n"}, "rojo\n\nRole: tester\nRed-Evidence: falla")
    _commit(repo, {"backend/tests/aceptacion/test_b.py": "x = 2\n", "backend/src/a.py": "y = 1\n"}, "dev\n\nRole: dev")
    cabeza = _commit(
        repo, {"backend/tests/aceptacion/test_c.py": "z\n", "backend/src/b.py": "w\n"}, "t\n\nRole: tester"
    )
    errores = protected_diff.revisar_roles(comun.commits(repo, base, cabeza))

    assert len(errores) == 2
    assert any("sin `Role: tester`" in e for e in errores)
    assert any("fuera de la aceptación" in e for e in errores)


def test_protected_diff_trata_la_aceptacion_de_la_interfaz_como_la_del_backend(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD").strip()
    _commit(
        repo,
        {"frontend/src/aceptacion/flujo.test.tsx": "x\n", "backend/tests/aceptacion/test_a.py": "x = 1\n"},
        "rojo\n\nRole: tester\nRed-Evidence: falla",
    )
    _commit(repo, {"frontend/src/aceptacion/fixtures/a.json": "{}"}, "dev\n\nRole: dev")
    cabeza = _commit(repo, {"frontend/src/rutas.test.ts": "y\n", "frontend/src/rutas.ts": "z\n"}, "dev\n\nRole: dev")
    errores = protected_diff.revisar_roles(comun.commits(repo, base, cabeza))

    assert len(errores) == 1
    assert "frontend/src/aceptacion/fixtures/a.json sin `Role: tester`" in errores[0]


def test_pr_metadata_de_historia(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD").strip()
    _commit(
        repo,
        {"backend/tests/aceptacion/test_a.py": "x\n"},
        "rojo\n\nLinear: EBI-1\nOpenSpec-Change: salud\nRole: tester\nRed-Evidence: 1 falla",
    )
    cabeza = _commit(
        repo,
        {
            "backend/openapi.json": "{}",
            "openspec/changes/salud/tasks.md": "## Contracts changed\nnone\n",
            "openspec/specs/otra/spec.md": "x",
        },
        "verde\n\nLinear: EBI-1\nOpenSpec-Change: salud",
    )
    errores = pr_metadata.revisar_historia(
        "EBI-1/salud", comun.commits(repo, base, cabeza), comun.archivos_cambiados(repo, base, cabeza), repo
    )

    assert len(errores) == 3
    assert any("Role" in e for e in errores)
    assert any("openspec/specs/otra/spec.md" in e for e in errores)
    assert any("Contracts changed" in e for e in errores)


def test_pr_metadata_detecta_paquetes_cambiados_en_uv_lock(repo: Path) -> None:
    lock = '[[package]]\nname = "anthropic"\nversion = "{v}"\n\n[[package]]\nname = "httpx"\nversion = "0.29.0"\n'
    base = _commit(repo, {"backend/uv.lock": lock.format(v="2.17.0")}, "lock")
    cabeza = _commit(repo, {"backend/uv.lock": lock.format(v="2.20.0")}, "sube anthropic")

    assert pr_metadata.paquetes_cambiados(repo, base, cabeza) == {"anthropic"}


def test_trace_check_exige_una_prueba_que_pase_por_escenario(repo: Path, tmp_path: Path) -> None:
    _commit(
        repo,
        {
            "openspec/changes/salud/specs/api/spec.md": (
                "## ADDED Requirements\n### Requirement: Salud\n#### Scenario: Responde OK\n"
                "#### Scenario: Sin sesión también\n## REMOVED Requirements\n#### Scenario: Viejo\n"
            )
        },
        "spec",
    )
    junit = tmp_path / "junit.xml"
    junit.write_text(
        '<testsuites><testsuite><testcase file="tests/aceptacion/test_salud.py" name="test_ok">'
        '<properties><property name="scenario" value="salud:responde-ok"/></properties></testcase>'
        '<testcase file="tests/aceptacion/test_salud.py" name="test_sin">'
        '<properties><property name="scenario" value="salud:sin-sesion-tambien"/></properties>'
        '<skipped message="x"/></testcase></testsuite></testsuites>'
    )
    esperados = trace_check.escenarios(repo, "salud")
    errores = trace_check.revisar(
        esperados, trace_check.casos([junit]), ["backend/tests/aceptacion/test_salud.py"], aprobado=False
    )

    assert esperados == {"salud:responde-ok", "salud:sin-sesion-tambien"}
    assert len(errores) == 2
    assert any("sin-sesion-tambien" in e for e in errores)
    assert any("skip o xfail" in e for e in errores)


def test_trace_check_lee_el_escenario_del_nombre_en_el_junit_de_vitest(repo: Path, tmp_path: Path) -> None:
    _commit(
        repo,
        {
            "openspec/changes/interfaz/specs/interfaz/spec.md": (
                "## ADDED Requirements\n### Requirement: Acceso\n#### Scenario: Ruta sin sesión\n"
                "#### Scenario: Aviso al adjuntar\n"
            )
        },
        "spec",
    )
    junit = tmp_path / "vitest.xml"
    junit.write_text(
        '<testsuites><testsuite name="src/Acceso.test.tsx">'
        '<testcase classname="src/Acceso.test.tsx" name="[interfaz:ruta-sin-sesion] lleva al inicio"/>'
        '<testcase classname="src/Aviso.test.tsx" name="[interfaz:aviso-al-adjuntar] muestra el aviso">'
        "<skipped/></testcase></testsuite></testsuites>"
    )
    esperados = trace_check.escenarios(repo, "interfaz")
    lista = trace_check.casos([junit])
    errores = trace_check.revisar(esperados, lista, ["frontend/src/Aviso.test.tsx"], aprobado=False)

    assert lista[0].escenarios == ["interfaz:ruta-sin-sesion"]
    assert lista[0].archivo == "src/Acceso.test.tsx"
    assert len(errores) == 2
    assert any("aviso-al-adjuntar" in e and "sin ninguna prueba" in e for e in errores)
    assert any("src/Aviso.test.tsx" in e and "skip o xfail" in e for e in errores)


def test_trailers() -> None:
    c = comun.Commit(sha="a" * 40, mensaje="Título\n\nCuerpo.\n\nLinear: EBI-1\nRole: dev\n")

    assert c.trailers() == {"Linear": "EBI-1", "Role": "dev"}


def _ctx(cuerpo: str = "", autor: str = "autora") -> comun.ContextoPr:
    return comun.ContextoPr(
        numero=1,
        rama="factory/x",
        autor=autor,
        cuerpo=cuerpo,
        etiquetas=["hitl-approved"],
        base_sha="a",
        cabeza_sha="b",
        repositorio="o/r",
    )


SOLO = {"hitl_solo": {"habilitado": True, "ingenieros": ["autora"]}}
MOTIVO = "## Resumen\nx\n\n## Aprobación en solitario\nEl otro ingeniero no está disponible esta semana.\n"


@pytest.mark.parametrize(
    ("actor", "cuerpo", "conf", "valida", "texto"),
    [
        ("otro", "", {}, True, "puesta por otro"),
        ("autora", MOTIVO, {}, False, "debe ponerla el otro ingeniero"),
        ("autora", MOTIVO, {"hitl_solo": {"habilitado": False, "ingenieros": ["autora"]}}, False, "otro ingeniero"),
        ("autora", MOTIVO, {"hitl_solo": {"habilitado": True, "ingenieros": ["otra"]}}, False, "no está en"),
        ("autora", "## Resumen\nx\n", SOLO, False, "Aprobación en solitario"),
        ("autora", "## Aprobación en solitario\n<!-- motivo -->\nok\n", SOLO, False, "20 caracteres"),
        ("autora", MOTIVO, SOLO, True, "aprobación en solitario"),
        (None, MOTIVO, SOLO, False, "falta la etiqueta"),
    ],
)
def test_aprobacion_valida_con_excepcion_en_solitario(
    monkeypatch: pytest.MonkeyPatch, actor: str | None, cuerpo: str, conf: dict[str, Any], valida: bool, texto: str
) -> None:
    monkeypatch.setattr(comun, "quien_puso_etiqueta", lambda _ctx, _e: actor)
    monkeypatch.setattr(comun, "api_github", lambda _ruta: [])

    resultado, motivo = comun.aprobacion_valida(_ctx(cuerpo), conf)

    assert resultado is valida
    assert texto in motivo


@pytest.mark.parametrize(
    ("comentarios", "valida"),
    [
        (
            [
                {
                    "user": {"login": "autora"},
                    "body": "Aprobación en solitario\nTrabajo sola esta semana, se revisa al cierre",
                }
            ],
            True,
        ),
        (
            [
                {
                    "user": {"login": "otra"},
                    "body": "Aprobación en solitario\nTrabajo sola esta semana, se revisa al cierre",
                }
            ],
            False,
        ),
        ([{"user": {"login": "autora"}, "body": "Aprobación en solitario\nok"}], False),
        ([{"user": {"login": "autora"}, "body": "Gracias"}], False),
        (
            [{"user": {"login": "autora"}, "body": "Aprobacio\u0301n en solitario - Se revisa al final del sprint"}],
            True,
        ),
    ],
)
def test_aprobacion_en_solitario_desde_un_comentario_del_autor(
    monkeypatch: pytest.MonkeyPatch, comentarios: list[dict[str, Any]], valida: bool
) -> None:
    monkeypatch.setattr(comun, "quien_puso_etiqueta", lambda _ctx, _e: "autora")
    monkeypatch.setattr(comun, "api_github", lambda _ruta: comentarios)

    assert comun.aprobacion_valida(_ctx("## Resumen\nx\n"), SOLO)[0] is valida


def test_el_perfil_declara_la_excepcion_en_solitario() -> None:
    assert CONF["hitl_solo"]["habilitado"] is True
    assert CONF["hitl_solo"]["ingenieros"]


def test_contexto_pr_relee_descripcion_y_etiquetas_en_la_api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pr: dict[str, Any] = {
        "number": 7,
        "head": {"ref": "factory/x", "sha": "cabeza"},
        "base": {"sha": "base"},
        "user": {"login": "autora"},
        "body": "foto vieja",
        "labels": [],
    }
    evento = {"repository": {"full_name": "o/r"}, "pull_request": pr}
    ruta = tmp_path / "evento.json"
    ruta.write_text(json.dumps(evento))
    actual = {**pr, "body": MOTIVO, "labels": [{"name": "hitl-approved"}]}
    monkeypatch.setattr(comun, "api_github", lambda r: actual if r == "/repos/o/r/pulls/7" else [])

    ctx = comun.contexto_pr(str(ruta), refrescar=True)

    assert ctx.etiquetas == ["hitl-approved"]
    assert ctx.cuerpo == MOTIVO
    assert (ctx.base_sha, ctx.cabeza_sha) == ("base", "cabeza")
    assert comun.contexto_pr(str(ruta), refrescar=False).etiquetas == []


@pytest.mark.parametrize(
    "texto",
    [
        "Aprobación en solitario\nSe revisa por el equipo al cierre del sprint",
        "Aprobación en solitario \n\nSe revisa por el equipo al cierre del sprint",
        "Aprobación en solitario - Configuraciones base se revisan al final del sprint",
        "## Aprobación en solitario\nSe revisa por el equipo al cierre del sprint",
        "aprobacion en solitario: se revisa por el equipo al cierre del sprint",
        "Aprobacio\u0301n en solitario\nSe revisa por el equipo al cierre del sprint",
    ],
)
def test_motivo_en_solitario_acepta_las_formas_habituales(texto: str) -> None:
    assert comun.motivo_en_solitario(texto)


def test_el_flujo_de_reevaluacion_relanza_ci_al_comentar() -> None:
    flujo = yaml.safe_load((comun.RAIZ_BASE / ".github" / "workflows" / "reevaluar-aprobacion.yml").read_text())
    trabajo = flujo["jobs"]["relanzar"]

    assert flujo[True]["issue_comment"]["types"] == ["created", "edited"]
    assert "github.event.issue.user.login" in trabajo["if"]
    assert "rerun-failed-jobs" in trabajo["steps"][0]["run"]
    assert "github.event.comment.body" not in trabajo["steps"][0]["run"]
