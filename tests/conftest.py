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

    # The OpenCode tests below need it on; it is off by default.
    (home / ".coworker").mkdir()
    (home / ".coworker" / "coworker.yaml").write_text("opencode:\n  enabled: true\n", encoding="utf-8")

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
def _isolate_backup_root(tmp_path, monkeypatch):
    """Keep snapshots out of the real ~/.coworker/backups.

    snapshot() mirrors files into the user's own backup directory, and several
    commands take one as ordinary operation — `init`, `upgrade`, `sync`, and
    `memory init --force`. So any test that runs one deposits a real,
    timestamped directory in the user's home: a memory-init test left one
    behind before this existed.

    Tests that assert on backups patch coworker.backup.BACKUP_ROOT or
    coworker.backup.snapshot themselves; their patch runs after this one and
    wins, so they are unaffected.
    """
    monkeypatch.setattr("coworker.backup.BACKUP_ROOT", tmp_path / "backups")


@pytest.fixture(autouse=True)
def _no_real_circuit_breaker(monkeypatch, tmp_path):
    """The breaker allows three automatic skills in 24 hours. A test of the dashboard's reset button set the
    developer's own count back to zero, twice a day through the scheduled harness check."""
    from coworker.memory import safety

    monkeypatch.setattr(safety, "_circuit_state_path", lambda: tmp_path / "breaker" / "circuit_state.json")


@pytest.fixture(autouse=True)
def _no_real_live_records(monkeypatch, tmp_path):
    """The board marks a session as ended when Claude Code no longer lists it, and keeps that list for two seconds.

    Under a test's own HOME the list is empty. The next test, with the real HOME, met that empty list and
    marked every session the developer had open as ended, which lost the choice a session was waiting on.
    """
    from coworker.dashboard import live

    home = Path.home()
    monkeypatch.setattr(live, "live_dir", lambda: (tmp_path if Path.home() == home else Path.home()) / ".coworker" / "analytics" / "live")
    monkeypatch.setattr(live, "_list", {"at": 0.0, "before": 0.0, "sessions": None})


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


@pytest.fixture(autouse=True)
def _isolate_options(tmp_path, monkeypatch):
    """Read the plugin options (cloud_llm, tracker_repo) from a temp coworker.yaml.

    Which models may be asked depends on cloud_llm (DSGN-D); left alone, a test
    would follow whatever the developer chose in ~/.coworker/coworker.yaml.
    Tests that point GLOBAL_CONFIG elsewhere still win: they patch it later.
    """
    monkeypatch.setattr("coworker.config.GLOBAL_CONFIG", tmp_path / "options" / "coworker.yaml")


@pytest.fixture
def set_cloud_llm():
    """Write the cloud_llm option into the coworker.yaml the test reads."""
    from coworker import config

    def set_(value: str) -> None:
        config.GLOBAL_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        config.GLOBAL_CONFIG.write_text(f"options:\n  cloud_llm: {value}\n", encoding="utf-8")

    return set_
