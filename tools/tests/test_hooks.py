# ruff: noqa: S101, S603, S607, D103
"""Pruebas de los hooks de .claude/hooks (ADR-007 §10.2): cada hook se ejecuta como lo hace Claude Code."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[2]
HOOKS = RAIZ / ".claude" / "hooks"
sys.path.insert(0, str(HOOKS))

import _comun  # noqa: E402


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


@pytest.fixture
def proyecto(tmp_path: Path) -> Path:
    """Repositorio con el perfil real, un change aprobado en master y un worktree de lote en su rama."""
    (tmp_path / ".factory").mkdir()
    (tmp_path / ".factory" / "profile.yaml").write_text((RAIZ / ".factory" / "profile.yaml").read_text())
    tasks = tmp_path / "openspec" / "changes" / "salud" / "tasks.md"
    tasks.parent.mkdir(parents=True)
    tasks.write_text(
        "## 1. Tareas\n- [ ] 1.1 Endpoint\n\n## Contact set\n- `backend/src/secopilot/api/**`\n\n"
        "## Contracts changed\n- GET /api/v1/salud\n"
    )
    _git(tmp_path, "init", "-q", "-b", "master")
    _git(tmp_path, "config", "user.email", "sint@example.invalid")
    _git(tmp_path, "config", "user.name", "SINT")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "worktree", "add", "-q", "-b", "EBI-1/salud", str(tmp_path / ".worktrees" / "lote-1"))
    _git(tmp_path, "worktree", "add", "-q", "-b", "EBI-2/sin-aprobar", str(tmp_path / ".worktrees" / "lote-2"))
    return tmp_path


def hook(nombre: str, datos: dict[str, Any], raiz: Path, **env: str) -> subprocess.CompletedProcess[str]:
    entorno = {**os.environ, "CLAUDE_PROJECT_DIR": str(raiz), **env}
    entorno.pop("SECOPILOT_GOLD_DIR", None) if "SECOPILOT_GOLD_DIR" not in env else None
    comando = ["python3", str(HOOKS / nombre)] if nombre.endswith(".py") else ["bash", str(HOOKS / nombre)]
    return subprocess.run(comando, input=json.dumps(datos), capture_output=True, text=True, env=entorno, check=False)


def editar(ruta: Path | str, agente: str | None = None) -> dict[str, Any]:
    datos: dict[str, Any] = {"tool_name": "Edit", "tool_input": {"file_path": str(ruta)}}
    if agente:
        datos["agent_type"] = agente
    return datos


def bash(comando: str, cwd: Path | None = None) -> dict[str, Any]:
    return {"tool_name": "Bash", "tool_input": {"command": comando}, "cwd": str(cwd or RAIZ)}


def test_el_lector_del_perfil_coincide_con_yaml() -> None:
    assert _comun.perfil() == yaml.safe_load((RAIZ / ".factory" / "profile.yaml").read_text())


def test_protect_paths_bloquea_en_worktree_y_deja_el_checkout_principal(proyecto: Path) -> None:
    wt = proyecto / ".worktrees" / "lote-1"

    assert hook("protect-paths.py", editar(wt / "Makefile"), proyecto).returncode == 2
    assert hook("protect-paths.py", editar(wt / ".claude/agents/dev.md"), proyecto).returncode == 2
    assert hook("protect-paths.py", editar(wt / "backend/src/secopilot/api/salud.py"), proyecto).returncode == 0
    assert hook("protect-paths.py", editar(proyecto / "Makefile"), proyecto).returncode == 0


@pytest.mark.parametrize(
    ("ruta", "agente", "codigo"),
    [
        ("backend/src/secopilot/api/salud.py", None, 0),
        ("backend/openapi.json", None, 0),
        ("backend/tests/unitarias/test_salud.py", None, 0),
        ("backend/src/secopilot/dominio/x.py", None, 2),
        ("backend/tests/aceptacion/test_salud.py", "tester", 0),
        ("backend/src/secopilot/api/salud.py", "tester", 2),
        ("backend/tests/aceptacion/test_salud.py", "dev", 2),
        ("backend/tests/aceptacion/requisitos.yaml", "tester", 2),
        ("frontend/src/aceptacion/salud.test.tsx", "tester", 0),
        ("frontend/src/aceptacion/salud.test.tsx", "dev", 2),
        ("frontend/src/App.tsx", "tester", 2),
        ("openspec/changes/salud/tasks.md", "dev", 0),
        ("openspec/changes/salud/tasks.md", "tester", 2),
        ("openspec/changes/otro/tasks.md", "dev", 2),
        ("openspec/changes/salud/design.md", "dev", 2),
    ],
)
def test_enforce_contact_set(proyecto: Path, ruta: str, agente: str | None, codigo: int) -> None:
    r = hook("enforce-contact-set.py", editar(proyecto / ".worktrees/lote-1" / ruta, agente), proyecto)

    assert r.returncode == codigo, r.stderr


def test_las_reglas_de_worktree_casan_con_cualquier_lote() -> None:
    """`Bash(x/:*)` exige un espacio tras la barra y no casa con `.worktrees/lote-1` (S0-boot); `Bash(x/*)` sí."""
    reglas = json.loads((RAIZ / ".claude" / "settings.json").read_text())["permissions"]["allow"]
    agentes = "".join(p.read_text() for p in (RAIZ / ".claude" / "agents").glob("*.md"))

    assert "Bash(git -C .worktrees/*)" in reglas
    assert "Bash(uv run --directory .worktrees/*)" in reglas
    assert ".worktrees/:*" not in json.dumps(reglas) + agentes


def test_enforce_contact_set_exige_un_change_aprobado(proyecto: Path) -> None:
    r = hook("enforce-contact-set.py", editar(proyecto / ".worktrees/lote-2/backend/x.py"), proyecto)

    assert r.returncode == 2
    assert "no está en master" in r.stderr


@pytest.mark.parametrize(
    "comando",
    [
        "git push --force origin EBI-1/salud",
        "git push -f",
        "git push --force-with-lease origin x",
        "git push origin +EBI-1/salud",
        "git push origin master",
        "git push origin HEAD:master",
        "git commit --no-verify -m x",
        "gh pr edit 12 --add-label hitl-approved",
        "gh api repos/o/r/issues/12/labels -f 'labels[]=hitl-approved'",
        "gh pr edit 12 --body '## Aprobación en solitario\\nsolo yo esta semana'",
        "gh api -X PATCH repos/o/r/pulls/12 -f body='## Aprobacion en solitario x'",
        "echo x > .worktrees/lote-1/Makefile",
        "sed -i 's/a/b/' .worktrees/lote-1/backend/ruff.toml",
        "cat x | tee .worktrees/lote-1/.factory/profile.yaml",
    ],
)
def test_safe_bash_bloquea(comando: str) -> None:
    assert hook("safe-bash.py", bash(comando), RAIZ).returncode == 2


@pytest.mark.parametrize(
    "comando",
    [
        "git push -u origin EBI-1/salud",
        "git -C .worktrees/lote-1 commit -m 'x'",
        "gh pr view 12 --json labels -q '.labels[].name' | grep hitl-approved",
        "echo x > .worktrees/lote-1/backend/src/secopilot/api/salud.py",
        "echo x > Makefile.tmp",
        "make test",
        "grep -n 'Aprobación en solitario' docs/adr/ADR-007-agentic-software-factory.md",
    ],
)
def test_safe_bash_deja_pasar(comando: str) -> None:
    r = hook("safe-bash.py", bash(comando), RAIZ)

    assert r.returncode == 0, r.stderr


def de_agente(agente: str, comando: str) -> dict[str, Any]:
    return {**bash(comando), "agent_type": agente}


@pytest.mark.parametrize(
    ("agente", "comando"),
    [
        ("tester", "git log --oneline -1"),  # el caso de V5 en el Mac: estaba en la allowlist del proyecto
        ("tester", "curl https://example.com"),
        ("tester", "uv run pytest tests/aceptacion -q 2>&1 | tail -5"),
        ("tester", "uv run pytest tests/aceptacionX"),
        ("tester", "uv run --directory backend pytest tests/unitarias"),
        ("tester", "uv run pytest tests/aceptacion/../../.."),
        ("tester", "uv run --directory .worktrees/lote-1/backend pytest tests/unitarias"),
        ("tester", "npx vitest run src/api"),
        ("tester", "npm --prefix frontend install"),
        ("dev", "make test && curl https://example.com"),
        ("dev", "make test & curl https://example.com"),
        ("dev", "make test\ncurl https://example.com"),
        ("dev", "make testx"),
        ("dev", "uv run pytest $(cat lista)"),
        ("dev", 'git commit -m "`id`"'),
        ("dev", "(curl https://example.com)"),
        ("dev", "FOO=1 make test"),
        ("dev", "git -C .worktrees/../.. status"),
        ("dev", "git -C .worktrees/lote-1 push origin EBI-1/salud"),
        ("dev", "uv run --directory .worktrees/lote-1 bash -c ls"),
        ("dev", "git commit -m 'sin cerrar"),
        ("test-reviewer", "git commit -m x"),
        ("design-principles-reviewer", "make unitarias"),
    ],
)
def test_safe_bash_restringe_por_agente(agente: str, comando: str) -> None:
    r = hook("safe-bash.py", de_agente(agente, comando), RAIZ)

    assert r.returncode == 2, comando
    assert agente in r.stderr


@pytest.mark.parametrize(
    ("agente", "comando"),
    [
        ("tester", "uv run pytest tests/aceptacion/test_salud.py -q 2>&1"),
        ("tester", "uv run --directory backend pytest tests/aceptacion -q"),
        ("tester", "uv run --directory .worktrees/lote-1/backend pytest tests/aceptacion -q"),
        ("tester", "git -C .worktrees/lote-1 add -A && git -C .worktrees/lote-1 commit -m 'test: rojo; EBI-1'"),
        ("tester", "npx vitest run src/aceptacion"),
        ("tester", "npm --prefix frontend exec -- vitest run src/aceptacion/sesion.test.tsx"),
        ("dev", "make test"),
        ("dev", "git commit -m 'feat: salud | `ok` $(no se ejecuta)'"),
        ("dev", 'git commit -m "linea 1\n\nlinea 2"'),
        ("dev", "uv run --directory .worktrees/lote-1 python -m secopilot.api.exportar_openapi > /tmp/o.json"),
        ("dev", "git diff HEAD~1..HEAD --stat"),
        ("sprint-orchestrator", "git -C .worktrees/lote-1 fetch origin master"),
        ("sprint-orchestrator", "git -C .worktrees/lote-1 switch -c EBI-1/salud origin/master"),
        ("sprint-orchestrator", "git -C .worktrees/lote-1 push -u origin EBI-1/salud"),
        ("traceability-auditor", "gh api repos/o/r/pulls?state=closed"),
        ("Explore", "git log --oneline"),  # no es un agente de la factory: sin cambios
        ("general-purpose", "curl https://example.com"),
    ],
)
def test_safe_bash_deja_los_comandos_del_agente(agente: str, comando: str) -> None:
    r = hook("safe-bash.py", de_agente(agente, comando), RAIZ)

    assert r.returncode == 0, r.stderr


def test_cada_agente_de_la_factory_tiene_su_lista() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("safe_bash", HOOKS / "safe-bash.py")
    assert spec
    assert spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    for definicion in (RAIZ / ".claude" / "agents").glob("*.md"):
        nombre = yaml.safe_load(definicion.read_text().split("---")[1])["name"]
        prefijos = modulo.prefijos_del_agente(nombre)
        assert prefijos, nombre
        assert all(p and "*" not in p for p in prefijos), nombre


def test_protect_gold(tmp_path: Path) -> None:
    gold = tmp_path / "gold-local"
    gold.mkdir()
    env = {"SECOPILOT_GOLD_DIR": str(gold)}

    def codigo(datos: dict[str, Any]) -> int:
        return hook("protect-gold.py", datos, RAIZ, **env).returncode

    assert codigo({"tool_name": "Read", "tool_input": {"file_path": str(gold / "dev" / "a.pdf")}}) == 2
    assert codigo({"tool_name": "Grep", "tool_input": {"pattern": "x", "path": str(gold)}}) == 2
    assert codigo({"tool_name": "Glob", "tool_input": {"pattern": "eval/gold-publico/**"}}) == 2
    assert codigo(bash("ls $SECOPILOT_GOLD_DIR")) == 2
    assert codigo(bash("cat datos/x.anotaciones.json")) == 2
    assert codigo(bash(f"cd {tmp_path} && cat gold-local/x.txt")) == 2
    assert codigo(bash(f"cat {tmp_path}/gold-*/x.txt")) == 2
    assert codigo({"tool_name": "Read", "tool_input": {"file_path": str(RAIZ / "Makefile")}}) == 0
    assert (
        codigo({"tool_name": "Write", "tool_input": {"file_path": "/x/.env.example", "content": "SECOPILOT_GOLD_DIR="}})
        == 0
    )
    assert codigo(bash("make test")) == 0
    # Límite conocido (V8): una ruta construida en tiempo de ejecución no se ve en el texto del comando.
    assert codigo(bash(f"cat $(ls -d {tmp_path}/g*l)/x.txt")) == 0


@pytest.mark.parametrize(
    ("herramienta", "entrada", "codigo"),
    [
        ("mcp__Linear__save_issue", {"id": "EBI-1", "state": "In Progress"}, 0),
        ("mcp__Linear__save_issue", {"id": "EBI-1", "state": "Done"}, 0),
        ("mcp__Linear__save_issue", {"id": "EBI-1", "state": "Backlog"}, 2),
        ("mcp__Linear__save_issue", {"id": "EBI-1", "state": "Todo"}, 2),
        ("mcp__Linear__save_issue", {"id": "EBI-1", "description": "otros criterios"}, 2),
        ("mcp__Linear__save_issue", {"team": "Ebis", "title": "Hallazgo", "state": "Triage"}, 0),
        ("mcp__Linear__save_issue", {"team": "Ebis", "title": "Hallazgo", "state": "Todo"}, 2),
        ("mcp__Linear__delete_comment", {"id": "c"}, 2),
        ("mcp__Linear__save_comment", {"issueId": "EBI-1", "body": "x"}, 0),
    ],
)
def test_protect_linear(herramienta: str, entrada: dict[str, Any], codigo: int) -> None:
    r = hook("protect-linear.py", {"tool_name": herramienta, "tool_input": entrada}, RAIZ)

    assert r.returncode == codigo, r.stderr


def test_wait_for_ci() -> None:
    con_push = hook("wait-for-ci.sh", bash("git push -u origin EBI-1/salud"), RAIZ)
    sin_push = hook("wait-for-ci.sh", bash("make test"), RAIZ)

    assert "gh pr checks" in json.loads(con_push.stdout)["hookSpecificOutput"]["additionalContext"]
    assert sin_push.stdout == ""


def test_inject_sprint_state(tmp_path: Path) -> None:
    sprints = tmp_path / "backlog" / "sprints"
    sprints.mkdir(parents=True)

    assert hook("inject-sprint-state.sh", {}, tmp_path).stdout == ""

    (sprints / "current").write_text("3\n")
    (sprints / "S3-status.md").write_text(
        "# S3 — status\n| 1 | worker1-dev | 1 | EBI-41 | a | merged | 1 | sonnet | #52 | — |\n"
        "| 2 | worker2-dev | 1 | EBI-47 | b | blocked | 3 | opus | — | falta X |\n"
    )
    salida = hook("inject-sprint-state.sh", {}, tmp_path).stdout

    assert "Sprint en curso: S3" in salida
    assert "Bloqueos abiertos:\n| 2 | worker2-dev" in salida
