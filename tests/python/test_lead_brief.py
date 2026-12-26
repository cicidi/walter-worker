"""The tech lead's brief (walter-worker-swarm TST-A, TST-B, TST-C)."""
from __future__ import annotations

import json
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest
from click.testing import CliRunner

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)


def _git(folder: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                   check=True, capture_output=True)


@pytest.fixture
def machine(tmp_path):
    """Two projects: `app` with a second checkout that works on a feature, and `lib` with one checkout."""
    app, lib, second = tmp_path / "app-worktrees" / "app", tmp_path / "lib", tmp_path / "app-worktrees" / "search"
    for repo in (app, lib):
        repo.mkdir(parents=True)
        _git(repo, "init", "-q", "-b", "master")
        _git(repo, "commit", "-q", "--allow-empty", "-m", "first")
    _git(app, "worktree", "add", "-q", "-b", "feat/search", str(second))
    (second / "CLAUDE.local.md").write_text(
        "<!-- FEATURE:search START -->\n## Active Feature: search\n\nTracker issue: o/tracker#7\n<!-- FEATURE:search END -->\n")
    (second / "docs" / "state").mkdir(parents=True)
    (second / "docs" / "state" / "todo.md").write_text("- [x] index built\n- [ ] ranking\n- [ ] paging\n")
    catalog = [{"name": "app", "local_path": str(app)}, {"name": "lib", "local_path": str(lib)}]
    return {"catalog": catalog, "app": app, "lib": lib, "second": second, "root": tmp_path}


@pytest.fixture
def db():
    from coworker.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    yield conn
    conn.close()


def _session(conn, sid, cwd, last, name=""):
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at, closed_at, name) VALUES (?, 'claude-code', '', ?, ?, ?, ?)",
                 (sid, str(cwd), last, last, name))


def test_brief_lists_projects_checkouts_features(machine, db):
    """TST-A: both projects, the three checkouts with their branches, the feature and its unfinished lines."""
    from coworker import lead

    data = lead.brief(db, machine["catalog"], [], now=NOW)

    assert [p["name"] for p in data["projects"]] == ["app", "lib"]
    found = {Path(c["path"]).name: c for p in data["projects"] for c in p["checkouts"]}
    assert {name: c["branch"] for name, c in found.items()} == {"app": "master", "search": "feat/search", "lib": "master"}
    assert (found["search"]["feature"], found["search"]["tracker_issue"]) == ("search", "o/tracker#7")
    assert found["search"]["todos"] == ["ranking", "paging"]
    assert found["app"]["feature"] == ""
    text = lead.render(data)
    assert "feature search (o/tracker#7)" in text and "open: ranking" in text and "index built" not in text


def test_missing_project_does_not_stop_brief(machine, db, tmp_path):
    """TST-B: a catalog entry whose folder is gone is listed with a remark, and the rest is printed."""
    from coworker import lead

    plain = tmp_path / "notes"
    plain.mkdir()
    catalog = [{"name": "gone", "local_path": str(tmp_path / "nowhere")}, {"name": "notes", "local_path": str(plain)}] + machine["catalog"]
    data = lead.brief(db, catalog, [], now=NOW)

    assert {p["name"]: p["remark"] for p in data["projects"]} == {
        "gone": "folder is missing", "notes": "not a git repository", "app": "", "lib": ""}
    assert "### gone" in lead.render(data) and "(folder is missing)" in lead.render(data)


def test_sessions_recent_first_and_window(machine, db):
    """TST-C: newest first across projects; older than 10 days left out, back with 30 days and with all."""
    from coworker import lead

    _session(db, "s-lib", machine["lib"], "2026-12-24T09:00:00.000Z", "in lib")
    _session(db, "s-app", machine["second"], "2026-12-25T11:00:00.000Z", "in app")
    _session(db, "s-old", machine["app"], "2026-12-05T09:00:00.000Z", "old one")
    _session(db, "s-box", machine["root"] / "app-worktrees", "2026-12-23T09:00:00.000Z", "started above the checkouts")
    live = [{"id": "s-app", "state": "waiting", "tmux": "app:0.1", "cwd": str(machine["second"]), "question": "Merge it?"}]

    def ids(days):
        return [s["id"] for s in lead.brief(db, machine["catalog"], live, days, NOW)["sessions"]]

    assert ids(10) == ["s-app", "s-lib", "s-box"]
    assert ids(30) == ids(None) == ["s-app", "s-lib", "s-box", "s-old"]
    data = lead.brief(db, machine["catalog"], live, 10, NOW)
    first, _, box = data["sessions"]
    assert (first["state"], first["project"], Path(first["checkout"]).name, first["asked"]) == ("waiting", "app", "search", "Merge it?")
    assert (box["state"], box["project"], box["checkout"]) == ("ended", "app", "")
    search = next(c for p in data["projects"] for c in p["checkouts"] if c["path"] == str(machine["second"]))
    assert (search["sessions"], search["running"]) == (1, 1)
    assert "Merge it?" in lead.render(data)


def test_a_running_session_is_listed_before_the_importer_has_stored_it(machine, db):
    """TST-C: the Live records name a session the database does not hold yet, or holds outside the window."""
    from coworker import lead

    _session(db, "s-long", machine["lib"], "2026-12-01T09:00:00.000Z", "idle for weeks, still open")
    live = [{"id": "s-new", "state": "working", "cwd": str(machine["second"]), "name": "just started", "last": NOW.timestamp() - 60},
            {"id": "s-long", "state": "idle", "cwd": str(machine["lib"]), "name": "idle for weeks, still open"}]
    data = lead.brief(db, machine["catalog"], live, 10, NOW)

    assert [(s["id"], s["state"], s["project"]) for s in data["sessions"]] == [
        ("s-long", "idle", "lib"), ("s-new", "working", "app")]
    assert "of which 2 run now" in lead.render(data) and "just started" in lead.render(data)


def test_brief_command_prints_json(machine, db, monkeypatch):
    """The command reads the catalog, the database and the live records, and --json gives the same data."""
    from coworker import cli_lead
    from coworker.cli import main

    class Kept:
        """The test's database, which the command must not close for the other tests."""

        def __getattr__(self, name):
            return (lambda: None) if name == "close" else getattr(db, name)

    _session(db, "s-lib", machine["lib"], datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "in lib")
    monkeypatch.setattr(cli_lead, "_catalog", lambda: machine["catalog"])
    monkeypatch.setattr(cli_lead, "_live", lambda: [])
    monkeypatch.setattr("coworker.analytics.db.get_db", lambda *a, **k: Kept())

    out = CliRunner().invoke(main, ["lead", "brief", "--json"])
    assert out.exit_code == 0, out.output
    data = json.loads(out.output)
    assert [s["id"] for s in data["sessions"]] == ["s-lib"] and data["days"] == 10
    text = CliRunner().invoke(main, ["lead", "brief", "--all"]).output
    assert text.startswith("# Brief at ") and "all time" in text and "in lib" in text
