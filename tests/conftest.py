"""Top-level test config: import paths and hermetic fixtures.

No test may read the developer's real ~/.claude, ~/.ww or ~/.coworker.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import pytest
from _pytest.pathlib import rm_rf

_REPO_ROOT = Path(__file__).resolve().parents[1]
# It names the developer's own folder, whatever HOME a test has.
os.environ.pop("CLAUDE_CONFIG_DIR", None)
os.environ.pop("XDG_DATA_HOME", None)
_SRC = _REPO_ROOT / "src"
# Make both `import ww` (src on path) and `from src.ww...` work.
for _p in (str(_SRC), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


_KEYS: dict[str, str] = {}
_OWN_HOME: Path | None = None  # the temporary home folder; None when the run was asked for tests that need the real one


def _use_a_temporary_home() -> None:
    """Every path below the home folder then leads into a temporary one, also those a module fixes at import.

    Two things that are only read stay where they are: the browser of the page tests and the checkout of the-super-lab.
    """
    global _OWN_HOME
    for name, places in (("PLAYWRIGHT_BROWSERS_PATH", (".cache/ms-playwright", "Library/Caches/ms-playwright")),
                         ("THE_SUPER_LAB_DIR", ("project/the-super-lab",))):
        for place in places:
            if name not in os.environ and (Path.home() / place).is_dir():
                os.environ[name] = str(Path.home() / place)
    _OWN_HOME = Path(tempfile.mkdtemp(prefix="coworker-test-home-"))
    os.environ["HOME"] = str(_OWN_HOME)
    # A variable of ours leads out of it, and a WW_<NAME> of the developer counts before the COWORKER_<NAME> of a test.
    # Those that switch tests on (WW_TMUX_TESTS) stay.
    for name in [n for n in os.environ if re.match("(WW|COWORKER)_(?!.*TEST)", n)]:
        del os.environ[name]


def pytest_unconfigure(config):
    if _OWN_HOME:
        shutil.rmtree(_OWN_HOME, ignore_errors=True)


def _empty(folder, keep=""):
    if folder.is_dir():
        folder.chmod(0o700)
        for left in list(folder.iterdir()):
            if left.is_dir() and not left.is_symlink():
                rm_rf(left)  # pytest's own: it also removes a folder that a test made read-only
            elif left.name != keep:
                left.unlink(missing_ok=True)


# A full run makes about 150,000 files and folders, and pytest keeps three runs: that used up the inodes of /tmp.
# To look at the files of a failed test, run it with --basetemp=<folder>: then they stay.
@pytest.fixture
def tmp_path(tmp_path, request):
    yield tmp_path
    if not request.config.option.basetemp:
        _empty(tmp_path)


@pytest.fixture(scope="session", autouse=True)
def _no_temporary_files_stay(request, tmp_path_factory):
    """The folder of the run stays, empty and locked. Without it a run that starts now gets the same number, and
    pytest, which ends this run after us, removes the folder or the lock of that one. The setting
    tmp_path_retention_policy "failed" and a count of 0 do the same harm."""
    yield
    if not request.config.option.basetemp:
        _empty(tmp_path_factory.getbasetemp(), keep=".lock")


@pytest.fixture(autouse=True)
def _a_home_of_its_own():
    """What a test leaves in the home folder is gone before the next one starts."""
    yield
    for left in list(_OWN_HOME.iterdir()) if _OWN_HOME else ():
        if left.is_dir() and not left.is_symlink():
            shutil.rmtree(left, ignore_errors=True)
        else:
            left.unlink(missing_ok=True)


def pytest_configure(config):
    """A plain run asks no model: tests marked `real` run only when -m names the marker, and no other test sees a key.

    It has a temporary home folder too. Only `-m real` and `-m integration` run in the developer's own, for the login of
    `claude` and the real memory store. Both go before a test file is loaded, because a condition of skipif is read then.
    """
    if not {"real", "integration"} & set(re.findall(r"\w+", re.sub(r"\bnot\s+\w+", "", config.option.markexpr))):
        _use_a_temporary_home()
    for name in [n for n in os.environ if re.search(r"API_KEY|_TOKEN$", n)]:
        _KEYS[name] = os.environ.pop(name)
    chosen = config.option.markexpr
    if "real" not in re.findall(r"\w+", chosen):
        config.option.markexpr = f"({chosen}) and not real" if chosen else "not real"


@pytest.fixture(autouse=True)
def _keys_only_for_real_tests(request, monkeypatch):
    if request.node.get_closest_marker("real"):
        for name, value in _KEYS.items():
            monkeypatch.setenv(name, value)


@pytest.fixture(scope="session", autouse=True)
def _test_client_is_local():
    """Starlette's TestClient calls the server "testserver"; without a password only local names are answered."""
    from ww.dashboard import app

    app.LOCAL_HOSTS.add("testserver")


@pytest.fixture(autouse=True)
def _no_real_graph(request, monkeypatch, tmp_path):
    """The path is fixed at import, so a test with its own HOME still met the developer's graph.

    The tests marked integration read it on purpose, and change nothing.
    """
    if request.node.get_closest_marker("integration"):
        return
    from ww.memory import storage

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

    Tests that assert on backups patch ww.backup.BACKUP_ROOT or
    ww.backup.snapshot themselves; their patch runs after this one and
    wins, so they are unaffected.
    """
    monkeypatch.setattr("ww.backup.BACKUP_ROOT", tmp_path / "backups")


@pytest.fixture(autouse=True)
def _no_real_circuit_breaker(monkeypatch, tmp_path):
    """The breaker allows three automatic skills in 24 hours. A test of the dashboard's reset button set the
    developer's own count back to zero, twice a day through the scheduled harness check."""
    from ww.memory import safety

    monkeypatch.setattr(safety, "_circuit_state_path", lambda: tmp_path / "breaker" / "circuit_state.json")


@pytest.fixture(autouse=True)
def _no_real_live_records(monkeypatch, tmp_path):
    """The board marks a session as ended when Claude Code no longer lists it, and keeps that list for two seconds.

    Under a test's own HOME the list is empty. The next test, with the real HOME, met that empty list and
    marked every session the developer had open as ended, which lost the choice a session was waiting on.
    """
    from ww import places
    from ww.dashboard import live

    home = Path.home()

    def live_dir():
        at = places.folder()  # a hook the test ran may have made it, under either name
        if Path.home() == home or not at.is_dir():
            at = (tmp_path if Path.home() == home else Path.home()) / ".coworker"
        return at / "analytics" / "live"

    monkeypatch.setattr(live, "live_dir", live_dir)
    monkeypatch.setattr(live, "_list", {"at": 0.0, "before": 0.0, "sessions": None})


@pytest.fixture(autouse=True)
def _no_dashboard_password_from_the_shell(monkeypatch):
    """No test sees the developer's own dashboard password.

    The dashboard reads COWORKER_DASHBOARD_PASSWORD on every request. With it
    set in the developer's shell, 49 dashboard tests got HTTP 401 while CI,
    where it is unset, stayed green. A test that needs it sets it itself.
    """
    for name in ("WW_DASHBOARD_PASSWORD", "WW_DASHBOARD_USER", "COWORKER_DASHBOARD_PASSWORD", "COWORKER_DASHBOARD_USER"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _no_real_project_catalog(tmp_path, monkeypatch):
    """No test writes the developer's real ~/.coworker/project.yaml.

    PROJECT_CATALOG_PATH is computed from the real home at import time, and a
    test that called save_project_catalog without temp_coworker_dir replaced
    the owner's whole catalog with one pytest entry. Every test now starts with
    the path pointed into its own tmp_path; a fixture that patches it again
    still wins.
    """
    import ww.config as config

    (tmp_path / "_catalog").mkdir(exist_ok=True)
    monkeypatch.setattr(config, "PROJECT_CATALOG_PATH", tmp_path / "_catalog" / "project.yaml")


@pytest.fixture(autouse=True)
def _isolate_options(tmp_path, monkeypatch):
    """Read the plugin options (cloud_llm, tracker_repo) from a temp coworker.yaml.

    Which models may be asked depends on cloud_llm (DSGN-D); left alone, a test
    would follow whatever the developer chose in ~/.coworker/coworker.yaml.
    Tests that point GLOBAL_CONFIG elsewhere still win: they patch it later.
    """
    monkeypatch.setattr("ww.config.GLOBAL_CONFIG", tmp_path / "options" / "coworker.yaml")


@pytest.fixture(autouse=True)
def _no_real_settings_file(tmp_path, monkeypatch):
    """No test reads the developer's own ~/.coworker/walter-worker.json (ww/settings.py).

    The tests have another home folder, but they run in this checkout, which is
    below the real one. The search for a project's file goes up from there, and
    it would take the developer's own file for a project's.
    """
    from ww import settings

    monkeypatch.delenv("WW_CONFIG", raising=False)
    monkeypatch.setenv("COWORKER_CONFIG", str(tmp_path / "options" / "walter-worker.json"))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)    # `ww setup` would find the real tmux.conf there
    search = settings.project_file

    def not_the_developers_own(cwd=None):
        found = search(cwd)
        return None if found and found.resolve().parents[1] in _REPO_ROOT.parents else found

    monkeypatch.setattr(settings, "project_file", not_the_developers_own)


@pytest.fixture
def set_cloud_llm():
    """Write the cloud_llm option into the coworker.yaml the test reads."""
    from ww import config

    def set_(value: str) -> None:
        config.GLOBAL_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        config.GLOBAL_CONFIG.write_text(f"options:\n  cloud_llm: {value}\n", encoding="utf-8")

    return set_
