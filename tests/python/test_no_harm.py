"""TST-X and TST-Y: a plain test run holds no key, asks no model and has its own home folder, and the seed script leaves
the database in use alone."""
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from coworker import places

REPO = Path(__file__).resolve().parents[2]
PROBE = '''
import os
import pytest

AT_LOAD = os.environ.get("DEEPSEEK_API_KEY")

def test_plain():
    assert AT_LOAD is None
    assert not [name for name in os.environ if name.endswith(("API_KEY", "_TOKEN"))]

@pytest.mark.real
def test_real():
    assert os.environ["DEEPSEEK_API_KEY"] == "a-key"
'''


@pytest.mark.parametrize("args, ran", [
    ([], "test_plain"),
    (["-m", "not integration"], "test_plain"),
    (["-m", "not real"], "test_plain"),
    (["-m", "real"], "test_real"),
])
def test_only_a_test_marked_real_sees_a_key_and_only_when_asked_for(tmp_path, args, ran):
    (tmp_path / "test_probe.py").write_text(PROBE)
    env = {**os.environ, "PYTHONPATH": str(REPO / "tests"), "DEEPSEEK_API_KEY": "a-key",
           "ANTHROPIC_API_KEY": "a-key", "CLAUDE_CODE_OAUTH_TOKEN": "a-token"}
    done = subprocess.run([sys.executable, "-m", "pytest", "-v", "-p", "conftest", "-p", "no:cacheprovider", *args, "test_probe.py"],
                          cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    assert re.findall(r"::(\w+) PASSED", done.stdout) == [ran]
    assert "1 deselected" in done.stdout


HOME_PROBE = """
import os
from pathlib import Path
import pytest

AT_LOAD = Path.home()

@pytest.mark.parametrize("n", [1, 2])
def test_plain(n):
    from coworker import config
    assert AT_LOAD == Path.home() == config.GLOBAL_DIR.parent != Path(os.environ["STARTED_WITH"])
    assert list(Path.home().iterdir()) == []
    (Path.home() / "folder").mkdir()
    (Path.home() / "folder" / "file").touch()
    (Path.home() / "link").symlink_to(os.environ["STARTED_WITH"])

@pytest.mark.integration
def test_the_real_store():
    if os.environ["ASKED"]:
        assert AT_LOAD == Path.home() == Path(os.environ["STARTED_WITH"])
"""


@pytest.mark.parametrize("args, asked", [([], ""), (["-m", "not integration"], ""), (["-m", "integration"], "yes")])
def test_each_test_has_an_empty_home_folder_of_its_own(tmp_path, args, asked):
    """TST-Y. What the developer has there is neither read nor changed, unless the run asks for the real store."""
    (tmp_path / "test_probe.py").write_text(HOME_PROBE)
    home = tmp_path / "home"
    home.mkdir()
    (home / "mine").write_text("keep")
    env = {**os.environ, "PYTHONPATH": str(REPO / "tests"), "HOME": str(home), "STARTED_WITH": str(home), "ASKED": asked}
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "conftest", "-p", "no:cacheprovider", *args, "test_probe.py"],
                          cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    assert [p.name for p in home.iterdir()] == ["mine"] and (home / "mine").read_text() == "keep"


def _database(path: Path) -> Path:
    """A database with one session, and none of the rows that make the deletion fail by accident."""
    from coworker.analytics.db import init_db

    path.parent.mkdir(parents=True, exist_ok=True)
    conn = init_db(path)
    conn.execute("INSERT INTO sessions (id, ide, created_at) VALUES ('mine', 'claude', '2026-12-01')")
    conn.commit()
    conn.close()
    return path


def _sessions(path: Path) -> list[str]:
    conn = sqlite3.connect(path)
    try:
        return [row[0] for row in conn.execute("SELECT id FROM sessions")]
    finally:
        conn.close()


def _seed(home: Path, **env: str) -> subprocess.CompletedProcess:
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("WW_", "COWORKER_"))}
    return subprocess.run([sys.executable, "-m", "scripts.seed_dashboard", "2"], cwd=REPO, capture_output=True, text=True,
                          env={**clean, "HOME": str(home), **env}, timeout=120)


@pytest.mark.parametrize("folder", places.FOLDERS)
def test_the_seed_script_refuses_the_database_in_use(tmp_path, folder):
    usual = _database(tmp_path / folder / "analytics" / "analytics.db")
    (tmp_path / folder / places.MARKER).touch()
    link = tmp_path / "link.db"
    link.symlink_to(usual)
    for env in ({}, {"WW_ANALYTICS_DB": str(usual)}, {"WW_ANALYTICS_DB": f"~/{folder}/analytics/analytics.db"},
                {"WW_ANALYTICS_DB": str(link)}):
        done = _seed(tmp_path, **env)
        assert done.returncode != 0 and "WW_ANALYTICS_DB" in done.stderr, env
        assert _sessions(usual) == ["mine"], env


def test_the_seed_script_refuses_the_database_the_settings_file_names(tmp_path):
    moved = _database(tmp_path / "data" / "mine.db")
    (tmp_path / ".ww").mkdir()
    (tmp_path / ".ww" / places.MARKER).touch()
    (tmp_path / ".ww" / "walter-worker.json").write_text(f'{{"session": {{"storage": {{"path": "{moved}"}}}}}}')
    for env in ({}, {"WW_ANALYTICS_DB": str(moved)}):
        assert _seed(tmp_path, **env).returncode != 0
        assert _sessions(moved) == ["mine"], env


def test_the_seed_script_stops_when_the_two_names_of_the_variable_differ(tmp_path):
    """The shell can name the database in use under one of them, and only the owner knows under which."""
    mine = _database(tmp_path / "mine.db")
    new, old = places.both_names({"WW_ANALYTICS_DB": ""})
    for one, other in ((new, old), (old, new)):
        done = _seed(tmp_path, **{one: str(mine), other: str(tmp_path / "try.db")})
        assert done.returncode != 0 and new in done.stderr and old in done.stderr
        assert _sessions(mine) == ["mine"]


def test_the_seed_script_fills_a_database_named_for_it(tmp_path):
    done = _seed(tmp_path, WW_ANALYTICS_DB=str(tmp_path / "try.db"))
    assert done.returncode == 0, done.stderr
    assert len(_sessions(tmp_path / "try.db")) == 2
    assert not any((tmp_path / name).exists() for name in places.FOLDERS)
