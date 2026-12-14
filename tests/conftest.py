"""Top-level test config: import paths + the hermetic install fixture.

Every test that needs an "installed" coworker uses `installed_home`, which runs
setup/install.sh against a throwaway HOME (never touches the network). No test
may read the developer's real ~/.claude or ~/.coworker.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
# Make both `import coworker` (src on path) and `from src.coworker...` work.
for _p in (str(_SRC), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


@pytest.fixture(scope="session", autouse=True)
def _test_client_is_local():
    """Starlette's TestClient calls the server "testserver"; without a password only local names are answered."""
    from coworker.dashboard import app

    app.LOCAL_HOSTS.add("testserver")


@pytest.fixture(scope="session")
def installed_home(tmp_path_factory) -> Path:
    """Run setup/install.sh --global into a throwaway HOME.

    Seeds a minimal the-super-lab source under the temp HOME so the skill
    deployment path runs offline: the directory is deliberately not a git
    repo, so install.sh skips its pull. Yields the temp HOME.
    """
    home = tmp_path_factory.mktemp("home")

    # One skill carries a sibling file, to prove sibling files travel.
    source = home / "project" / "the-super-lab" / "skills"
    for skill, sibling in (("alpha-skill", "REFERENCE.md"), ("beta-skill", None)):
        d = source / skill
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(
            f"---\nname: {skill}\ndescription: |\n  Use when testing.\n---\n"
            f"\n# {skill}\n",
            encoding="utf-8",
        )
        if sibling:
            (d / sibling).write_text("sibling content\n", encoding="utf-8")

    env = {**os.environ, "HOME": str(home)}
    # install.sh reads mode/skill-selection interactively; pipe '1' on stdin.
    proc = subprocess.run(
        ["bash", str(_REPO_ROOT / "setup" / "install.sh"), "--global"],
        input="1\n", text=True, env=env, cwd=str(_REPO_ROOT),
        capture_output=True, timeout=90,
    )
    # install.sh should succeed; surface stderr if it didn't.
    assert proc.returncode == 0, f"install.sh failed:\n{proc.stderr}"
    yield home


@pytest.fixture(autouse=True)
def _no_real_graph(request, monkeypatch, tmp_path):
    """The path is fixed at import, so a test with its own HOME still met the developer's graph.

    The tests marked integration read it on purpose, and change nothing.
    """
    if request.node.get_closest_marker("integration"):
        return
    from coworker.memory import storage

    (tmp_path / "memory-graph").mkdir(exist_ok=True)
    monkeypatch.setattr(storage, "GRAPH_PATH", tmp_path / "memory-graph" / "graph.json")


@pytest.fixture(autouse=True)
def _no_dashboard_password_from_the_shell(monkeypatch):
    """No test sees the developer's own dashboard password.

    The dashboard reads COWORKER_DASHBOARD_PASSWORD on every request. With it
    set in the developer's shell, 49 dashboard tests got HTTP 401 while CI,
    where it is unset, stayed green. A test that needs it sets it itself.
    """
    monkeypatch.delenv("COWORKER_DASHBOARD_PASSWORD", raising=False)
    monkeypatch.delenv("COWORKER_DASHBOARD_USER", raising=False)


@pytest.fixture(autouse=True)
def _no_real_project_catalog(tmp_path, monkeypatch):
    """No test writes the developer's real ~/.coworker/project.yaml.

    PROJECT_CATALOG_PATH is computed from the real home at import time, and a
    test that called save_project_catalog without temp_coworker_dir replaced
    the owner's whole catalog with one pytest entry. Every test now starts with
    the path pointed into its own tmp_path; a fixture that patches it again
    still wins.
    """
    import coworker.config as config

    (tmp_path / "_catalog").mkdir(exist_ok=True)
    monkeypatch.setattr(config, "PROJECT_CATALOG_PATH", tmp_path / "_catalog" / "project.yaml")
