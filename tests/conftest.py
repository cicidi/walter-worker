"""Top-level test config: import paths and hermetic fixtures.

No test may read the developer's real ~/.claude or ~/.coworker.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
#: The developer's own settings file, noted before any test moves HOME.
_REAL_SETTINGS_FILE = (Path.home() / ".coworker" / "walter-worker.json").resolve()
# Make both `import coworker` (src on path) and `from src.coworker...` work.
for _p in (str(_SRC), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


@pytest.fixture(scope="session", autouse=True)
def _test_client_is_local():
    """Starlette's TestClient calls the server "testserver"; without a password only local names are answered."""
    from coworker.dashboard import app

    app.LOCAL_HOSTS.add("testserver")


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


@pytest.fixture(autouse=True)
def _no_real_settings_file(tmp_path, monkeypatch):
    """No test reads the developer's own ~/.coworker/walter-worker.json (coworker/settings.py).

    Not as the user's file: COWORKER_CONFIG names another. And not as a project's
    file: that one is looked for from the working folder upwards, the checkout is
    below the developer's home, and with the user's file named elsewhere, or HOME
    moved, the developer's own file was met on the way up. Seven tests failed on a
    machine that has the file.
    """
    from coworker import settings

    monkeypatch.setenv("COWORKER_CONFIG", str(tmp_path / "options" / "walter-worker.json"))
    looked_up = settings.project_file

    def project_file(cwd=None):
        found = looked_up(cwd)
        return None if found is not None and found.resolve() == _REAL_SETTINGS_FILE else found

    monkeypatch.setattr(settings, "project_file", project_file)


@pytest.fixture
def set_cloud_llm():
    """Write the cloud_llm option into the coworker.yaml the test reads."""
    from coworker import config

    def set_(value: str) -> None:
        config.GLOBAL_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        config.GLOBAL_CONFIG.write_text(f"options:\n  cloud_llm: {value}\n", encoding="utf-8")

    return set_
