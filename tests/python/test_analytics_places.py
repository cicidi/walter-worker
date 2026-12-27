"""Analytics and both dashboards with either folder (walter-worker TST-AB, DSGN-L).

One program uses the real functions on a home folder with known data and prints what it was told. That has to be
the same with only ~/.coworker, only ~/.ww, and ~/.ww with its link; also when the folder is moved while it runs.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coworker import places
from coworker.analytics import repair
from coworker.analytics.db import get_db
from coworker.dashboard import app as dashboard
from coworker.dashboard import link_specs

PROGRAM = r"""
import json, os, sys, tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from coworker import places
from coworker.analytics import auto_import, draw_status, import_data, outcome, relations, scripted, status_line
from coworker.analytics.db import get_db
from coworker.dashboard import app as dashboard, live
from coworker.memory.mem0_client import Mem0Client
from coworker.tui import source


class NoLessons:
    def list_entries(self, **_kw):
        return []


Mem0Client.from_config = classmethod(lambda cls, **_kw: NoLessons())
live.running = lambda now: (None, False)  # not the sessions of this machine
scripted.TEMPORARY.clear()  # the test itself runs in a temporary folder
client = TestClient(dashboard.app, base_url="http://localhost")
home, turn = Path.home(), {"n": 0}


def ask():
    turn["n"] += 1
    get = lambda path: client.get(path).json()
    conn = get_db()
    said = {
        "imported": auto_import.run_once()["claude_hooks"],
        "sessions": sorted(row["id"] for row in get("/api/v2/sessions?days=0")["rows"]),
        "messages": [m["content"] for m in conn.execute("SELECT content FROM messages WHERE session_id = 's1' ORDER BY seq")],
        "live": [(s["id"], s["state"], (s["status"] or {}).get("cost")) for s in get("/api/v2/sessions/live")["sessions"]],
        "worked": live._worked("s1"),
        "features": sorted(relations._features(conn, "s1")),
        "cost": status_line.own_cost("s1"),
        "version": draw_status.version(),
        "turns": draw_status.turns({"session_id": "s1", "prompt_id": f"p{turn['n']}"})[0],
        "memory": {k: v for k, v in get("/api/v2/memory-roi").items() if k in ("capture", "inject")},
        "terminal": source.Source().ask("v2_memory_roi")["inject"]["notes"]["with_notes"],
        "skill": {k: get("/api/evolution/skills/made")[k] for k in ("state", "description")},
        "no skill": client.post("/api/evolution/skills/none/status", headers={dashboard.CSRF_HEADER: "1"}).json()["detail"],
        "switched": client.post("/api/evolution/skills/made/status", params={"status": "pending" if turn["n"] == 1 else "active"},
                                headers={dashboard.CSRF_HEADER: "1"}).status_code,
        "killed": outcome.killed(),
        "after end": outcome.after_end("nobody", home / "none.jsonl"),
    }
    conn.close()
    return json.loads(json.dumps(said).replace("~/.ww/", "~/.coworker/").replace(f"{home}/.ww/", f"{home}/.coworker/"))


held = get_db()  # a page that is answered while the folder moves
answers = [ask()]
if sys.argv[1:] == ["move"]:
    (home / ".coworker/.walter-worker").touch()
    os.rename(home / ".coworker", home / ".ww")
    (home / ".coworker").symlink_to(".ww")
held.execute("UPDATE sessions SET name = 'written over the open connection' WHERE id = 's1'")
held.commit()
answers.append(ask())
answers.append([r[0] for r in get_db().execute("SELECT name FROM sessions")])
print(json.dumps(answers))
"""


def fill(folder: Path) -> None:
    now = int(time.time())
    files = {
        "analytics/sessions/s1/session.yaml": 'session_id: "s1"\nide: "claude"\nproject: "shop"\ncreated: "2026-12-01T10:00:00Z"\n',
        "analytics/sessions/s1/messages.jsonl": '{"seq": 1, "type": "user", "content": "hello there", "ts": "2026-12-01T10:00:00Z"}\n',
        "analytics/sessions/s1/tools.jsonl": "",
        "analytics/sessions/s1/edits.jsonl": '{"feature": "search", "checkout": "/p/shop"}\n',
        "analytics/live/s1": f"state=waiting\nsince={now - 60}\nlast={now - 10}\nturn={now - 60}\nprompts=1\ntools=2\ncwd=/p/shop\n",
        "analytics/status/s1.json": '{"cost": 2.5, "tokens": 10, "window": 100}',
        "memory/audit.log": "2026-11-24T01:00:00Z sync stop s1 tool=session-end lessons=4 ms=2000 ok\n",
        "memory/feature-notes/search.md": "- [lesson] one\n",
        "memory/feature-notes/off": "",
        "features/search.yaml": "name: search\nprojects: [{name: shop}]\n",
        "skills/made/usage.json": '{"provenance": "agent", "state": "active"}',
        "skills/made/SKILL.md": "---\nname: made\ndescription: Sorts imports.\n---\n",
        "build.json": '{"commit": "352aff046e23", "built_at": "2026-12-26T12:00:00+00:00"}',
    }
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
        os.utime(folder / name, (now, 1_764_000_000) if name.startswith("memory/") else None)  # a page shows when a note was saved


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    for name in [n for n in os.environ if n.startswith(("WW_", "COWORKER_"))]:
        monkeypatch.delenv(name)
    return path


def lay_out(home: Path, layout: str) -> Path:
    folder = home / (".coworker" if layout == "old" else ".ww")
    folder.mkdir()
    if layout != "old":
        (folder / places.MARKER).touch()
    if layout == "new and link":
        (home / ".coworker").symlink_to(".ww")
    return folder


def told(home: Path, *how: str) -> list:
    done = subprocess.run([sys.executable, "-c", PROGRAM, *how], capture_output=True, text=True, timeout=120, cwd=home,
                          env={**os.environ, "PYTHONPATH": str(Path(places.__file__).parents[1])})
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.replace(str(home), "HOME").splitlines()[-1])


def below(folder: Path) -> set[str]:
    return {str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()} - {places.MARKER}


def test_the_data_is_the_same_with_either_folder(home, tmp_path, monkeypatch):
    seen = {}
    for layout in ("old", "new", "new and link", "moved while it runs"):
        own = tmp_path / layout
        own.mkdir()
        monkeypatch.setenv("HOME", str(own))
        moves = layout.startswith("moved")
        fill(lay_out(own, "old" if moves else layout))
        answers = told(own, *(["move"] if moves else []))
        folder = places.folder()
        seen[layout] = answers, below(folder), json.loads((folder / "skills/made/usage.json").read_text())["state"]
        assert sorted(p.name for p in own.iterdir() if p.name in places.FOLDERS and not p.is_symlink()) == [folder.name]
    (first, second, names), files, state = seen["old"]
    assert first["imported"] == 1 and first["sessions"] == ["s1"] and first["messages"] == ["hello there"]
    assert first["live"] == [["s1", "waiting", 2.5]] and first["worked"] == ["search", "/p/shop"]
    assert first["features"] == ["search"] and first["cost"] == 2.5 and "352aff0" in first["version"]
    assert first["memory"]["capture"]["lessons"] == 4 and first["terminal"] == 1
    assert first["memory"]["inject"]["notes"]["switch"] == "~/.coworker/memory/feature-notes/off"
    assert first["skill"] == {"state": "active", "description": "Sorts imports."} and first["switched"] == 200
    assert first["no skill"] == "Skill 'none' not found in HOME/.coworker/skills"
    assert (first["turns"], second["turns"]) == (1, 2) and second["skill"]["state"] == "pending" and state == "active"
    assert names == ["written over the open connection"]
    assert {"analytics/analytics.db", "analytics/status/s1.turns", "analytics/.summaries.lock"} <= files
    for layout, found in seen.items():
        assert found == seen["old"], layout


def test_a_new_machine_gets_one_folder_from_the_first_thing_that_writes(home, tmp_path, monkeypatch):
    """A plain mkdir would make a ~/.ww without its marker, and then ~/.coworker counts."""
    from coworker.analytics import draw_status, outcome

    def database():
        get_db().close()

    for n, write in enumerate((database, lambda: draw_status.turns({"session_id": "s1", "prompt_id": "p1"}),
                               lambda: outcome.after_end("nobody", tmp_path / "none.jsonl"),
                               lambda: link_specs.link(places.folder() / "web/specs", []))):
        own = tmp_path / str(n)
        own.mkdir()
        monkeypatch.setenv("HOME", str(own))
        write()
        assert (own / ".ww" / places.MARKER).is_file() and os.readlink(own / ".coworker") == ".ww", n


@pytest.mark.parametrize("layout", ["old", "new", "new and link"])
def test_the_website_folder_of_an_installed_package_is_in_the_folder_in_use(home, tmp_path, monkeypatch, layout):
    folder = lay_out(home, layout)
    monkeypatch.setattr(link_specs, "__file__", str(tmp_path / "site-packages/coworker/dashboard/link_specs.py"))
    assert link_specs.web_dir() == folder / "web"


@pytest.mark.parametrize("name", ["WW_ANALYTICS_DB", "COWORKER_ANALYTICS_DB"])
def test_a_repair_fills_the_database_it_was_given_and_leaves_the_variables_as_they_were(home, tmp_path, monkeypatch, name):
    """run_once opens the database a variable names; the one from the shell must not win over the one being repaired."""
    monkeypatch.setenv(name, str(tmp_path / "other.db"))
    before, opened = dict(os.environ), []
    monkeypatch.setattr(repair.auto_import, "run_once", lambda force: opened.append(
        Path(get_db().execute("PRAGMA database_list").fetchone()["file"])))
    repair.repair(tmp_path / "broken.db", verbose=False)
    assert opened == [tmp_path / "broken.db"] and dict(os.environ) == before


@pytest.mark.parametrize("name", ["WW_DASHBOARD_PASSWORD", "COWORKER_DASHBOARD_PASSWORD"])
def test_a_password_under_either_name_locks_the_dashboard(home, monkeypatch, name):
    """The service file of the user can still set the old one; not seeing it would open the dashboard."""
    client = TestClient(dashboard.app, base_url="http://localhost")
    assert client.get("/api/v2/site").status_code == 200
    monkeypatch.setenv(name, "s3cret")
    assert client.get("/api/v2/site").status_code == 401
    assert client.get("/api/v2/site", auth=("coworker", "s3cret")).status_code == 200
