"""The tech lead's brief (walter-worker-swarm TST-A, TST-B, TST-C, TST-W)."""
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


@pytest.fixture(autouse=True)
def tracker(tmp_path, monkeypatch):
    """The tracker's handoffs by feature, instead of GitHub: no test asks the real one."""
    from coworker import handoff

    kept: dict[str, list] = {}
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    def gh(*args, **_):
        if args[:2] == ("issue", "list"):
            return json.dumps([{"number": 7, "title": "[map]", "labels": [{"name": "wayfinder:map"}]}])
        assert args[:2] == ("issue", "view"), f"the brief only reads: {args}"
        return json.dumps({"comments": kept.get("search", [])})

    monkeypatch.setattr(handoff, "_gh", gh)
    monkeypatch.setattr("coworker.tracker._gh", gh)
    monkeypatch.setattr(handoff, "load_feature", lambda name: None)
    return kept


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
    """TST-A: the project's two checkouts with their branches, the feature and its unfinished lines."""
    from coworker import lead

    data = lead.brief(db, machine["catalog"], [], "app", now=NOW)

    assert (data["project"]["name"], data["project"]["remark"]) == ("app", "")
    found = {Path(c["path"]).name: c for c in data["project"]["checkouts"]}
    assert {name: c["branch"] for name, c in found.items()} == {"app": "master", "search": "feat/search"}
    assert (found["search"]["feature"], found["search"]["tracker_issue"]) == ("search", "o/tracker#7")
    assert found["search"]["todos"] == ["ranking", "paging"]
    assert found["app"]["feature"] == ""
    text = lead.render(data)
    assert "feature search (o/tracker#7)" in text and "open: ranking" in text and "index built" not in text


def test_missing_project_does_not_stop_brief(machine, db, tmp_path):
    """TST-B: a project whose folder is gone is named with that remark, and its sessions are printed."""
    from coworker import lead

    plain = tmp_path / "notes"
    plain.mkdir()
    catalog = [{"name": "gone", "local_path": str(tmp_path / "gone-worktrees" / "gone")},
               {"name": "notes", "local_path": str(plain)}] + machine["catalog"]
    _session(db, "s-gone", tmp_path / "gone-worktrees" / "fix", "2026-12-24T09:00:00.000Z", "in a removed checkout")
    text = lead.render(lead.brief(db, catalog, [], "gone", now=NOW))

    assert "gone-worktrees/gone (folder is missing)" in text and "in a removed checkout" in text
    assert lead.brief(db, catalog, [], "notes", now=NOW)["project"]["remark"] == "not a git repository"


def test_sessions_recent_first_and_window(machine, db):
    """TST-C: newest first across the project's checkouts, none of another project; older than 10 days left out,
    back with 30 days and with all."""
    from coworker import lead

    _session(db, "s-lib", machine["lib"], "2026-12-24T09:00:00.000Z", "in lib")
    _session(db, "s-main", machine["app"], "2026-12-24T08:00:00.000Z", "in the main checkout")
    _session(db, "s-app", machine["second"], "2026-12-25T11:00:00.000Z", "in app")
    _session(db, "s-old", machine["app"], "2026-12-05T09:00:00.000Z", "old one")
    _session(db, "s-box", machine["root"] / "app-worktrees", "2026-12-23T09:00:00.000Z", "started above the checkouts")
    _session(db, "s-else", machine["root"] / "nowhere", "2026-12-25T11:30:00.000Z", "in no project")
    live = [{"id": "s-app", "state": "waiting", "tmux": "app:0.1", "cwd": str(machine["second"]), "question": "Merge it?"},
            {"id": "s-lib-now", "state": "working", "cwd": str(machine["lib"])}]

    def ids(days, project="app"):
        return [s["id"] for s in lead.brief(db, machine["catalog"], live, project, days, NOW)["sessions"]]

    assert ids(10) == ["s-app", "s-main", "s-box"]
    assert ids(30) == ids(None) == ["s-app", "s-main", "s-box", "s-old"]
    assert ids(10, "lib") == ["s-lib-now", "s-lib"]
    data = lead.brief(db, machine["catalog"], live, "app", 10, NOW)
    first, main, box = data["sessions"]
    assert main["checkout"] == str(machine["app"])
    assert (first["state"], first["project"], Path(first["checkout"]).name, first["asked"]) == ("waiting", "app", "search", "Merge it?")
    assert (box["state"], box["project"], box["checkout"]) == ("ended", "app", "")
    search = next(c for c in data["project"]["checkouts"] if c["path"] == str(machine["second"]))
    assert (search["sessions"], search["running"]) == (1, 1)
    assert "Merge it?" in lead.render(data)


def test_a_running_session_is_listed_before_the_importer_has_stored_it(machine, db):
    """TST-C: the Live records name a session the database does not hold yet, or holds outside the window."""
    from coworker import lead

    _session(db, "s-long", machine["app"], "2026-12-01T09:00:00.000Z", "idle for weeks, still open")
    live = [{"id": "s-new", "state": "working", "cwd": str(machine["second"]), "name": "just started", "last": NOW.timestamp() - 60},
            {"id": "s-long", "state": "idle", "cwd": str(machine["app"]), "name": "idle for weeks, still open"}]
    data = lead.brief(db, machine["catalog"], live, "app", 10, NOW)

    assert [(s["id"], s["state"], s["project"]) for s in data["sessions"]] == [
        ("s-long", "idle", "app"), ("s-new", "working", "app")]
    assert "of which 2 run now" in lead.render(data) and "just started" in lead.render(data)


@pytest.fixture
def run(machine, db, monkeypatch):
    """`coworker lead brief` in a folder, with the test's catalog, database and no running session."""
    from coworker import cli_lead
    from coworker.cli import main

    class Kept:
        """The test's database, which the command must not close for the other tests."""

        def __getattr__(self, name):
            return (lambda: None) if name == "close" else getattr(db, name)

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    _session(db, "s-lib", machine["lib"], now, "in lib")
    _session(db, "s-app", machine["second"], now, "in app")
    monkeypatch.setattr(cli_lead, "_catalog", lambda: machine["catalog"])
    monkeypatch.setattr(cli_lead, "_live", lambda: [])
    monkeypatch.setattr("coworker.analytics.db.get_db", lambda *a, **k: Kept())

    def brief(folder, *options):
        monkeypatch.chdir(folder)
        return CliRunner().invoke(main, ["lead", "brief", *options])

    return brief


def test_brief_command_prints_json(machine, run):
    """The command reads the catalog, the database and the live records, and --json gives the same data."""
    out = run(machine["lib"], "--json")
    assert out.exit_code == 0, out.output
    data = json.loads(out.output)
    assert [s["id"] for s in data["sessions"]] == ["s-lib"] and data["days"] == 10
    text = run(machine["lib"], "--all").output
    assert text.startswith("# Brief of lib at ") and "all time" in text and "in lib" in text


def test_the_folder_says_which_project(machine, run, tmp_path):
    """TST-W: in the folder of checkouts, in a checkout, or in a folder of one, that project only."""
    (machine["second"] / "src").mkdir()
    beside = tmp_path / "far" / "lib-fix"  # a checkout that stands in no folder the catalog names
    _git(machine["lib"], "worktree", "add", "-q", "-b", "fix/1", str(beside))
    for folder, name, ids in ((machine["app"].parent, "app", ["s-app"]), (machine["app"], "app", ["s-app"]),
                              (machine["second"] / "src", "app", ["s-app"]), (machine["lib"], "lib", ["s-lib"]),
                              (beside, "lib", ["s-lib"])):
        data = json.loads(run(folder, "--json").output)
        assert (data["project"]["name"], [s["id"] for s in data["sessions"]]) == (name, ids), folder
    text = run(machine["app"].parent).output
    assert "in app" in text and "in lib" not in text and str(machine["lib"]) not in text


def test_the_option_names_another_project(machine, run):
    """TST-W: --project wins over the folder; a name the catalog does not have is refused with those it has."""
    data = json.loads(run(machine["app"], "--project", "lib", "--json").output)
    assert (data["project"]["name"], [s["id"] for s in data["sessions"]]) == ("lib", ["s-lib"])
    out = run(machine["app"], "--project", "nope")
    assert out.exit_code != 0 and "nope" in out.output and "app, lib" in out.output


def test_in_a_folder_of_no_project_only_the_names_are_printed(machine, run, tmp_path):
    """TST-W: the two names, and no session."""
    out = run(tmp_path)
    assert out.exit_code == 0 and "- app\n- lib\n" in out.output
    assert "in app" not in out.output and "in lib" not in out.output and str(machine["lib"]) not in out.output
    assert json.loads(run(tmp_path, "--json").output) == {"projects": ["app", "lib"]}


def _handoff(at, text, task=""):
    return {"body": f"## Handoff — 2026-12-25 — feat/search @ search{task}\n- 本次做了: {text}\n- 下一步: next after {text}",
            "createdAt": at, "url": f"https://x/{at}"}


def test_the_brief_shows_the_handoff_that_show_gives(machine, db, tracker):
    """TST-AC: the newer of the two places with the other's date, a task's handoff beside it, and nothing changed."""
    from coworker import handoff, lead

    second = machine["second"]
    with open(second / "CLAUDE.local.md", "a") as f:
        f.write("\ntracker: github:me/tracker\n")
    tracker["search"] = [_handoff("2026-12-24T09:00:00Z", "ranking"), _handoff("2026-12-24T10:00:00Z", "paging", " — IMPL-K")]
    data = lead.brief(db, machine["catalog"], [], "app", now=NOW)
    assert not (second / "docs/state/handoff.md").exists(), "the brief changes nothing"
    found = {Path(c["path"]).name: c for c in data["project"]["checkouts"]}
    assert found["app"]["handoff"] is None
    kept = found["search"]["handoff"]
    assert kept["at"] == "2026-12-24T09:00:00Z" and "ranking" in kept["body"] and kept["tasks"][0]["task"] == "IMPL-K"
    text = lead.render(data)
    assert "  - handoff of 2026-12-24T09:00:00Z, next: next after ranking" in text
    assert "The diary has no handoff" in text and "IMPL-K" in text and "after paging" not in text
    shown = handoff.show("search", str(second))
    assert kept["body"] in shown and kept["remark"] in shown

    tracker["search"].append(_handoff("2026-12-24T12:00:00Z", "a newer one"))
    text = lead.render(lead.brief(db, machine["catalog"], [], "app", now=NOW))
    assert "next after a newer one" in text and "the diary's newest is of 2026-12-24T09:00:00Z" in text


def test_a_brief_whose_tracker_is_silent_says_so(machine, db, monkeypatch):
    from coworker import handoff, lead

    def silent(*_, **__):
        raise RuntimeError("no network")

    monkeypatch.setattr(handoff, "_gh", silent)
    with open(machine["second"] / "CLAUDE.local.md", "a") as f:
        f.write("\ntracker: github:me/tracker\n")
    text = lead.render(lead.brief(db, machine["catalog"], [], "app", now=NOW))
    assert "  - handoff: No handoff was read. The tracker could not be reached." in text


def test_a_session_that_runs_in_tmux_has_the_id_of_its_pane(machine, db, monkeypatch):
    """TST-AO: the id, which stays when another pane closes, beside the place; none for a session that ended or runs outside tmux."""
    from coworker import lead
    from coworker.dashboard import live

    for sid in ("s-pane", "s-plain", "s-ended"):
        _session(db, sid, machine["second"], "2026-12-24T09:00:00.000Z")
    shown = [{"id": sid, "state": state, "cwd": str(machine["second"]), "tmux": place}
             for sid, state, place in (("s-pane", "idle", "app:1.2"), ("s-plain", "idle", None), ("s-ended", "ended", "app"))]
    monkeypatch.setattr(live, "live_sessions", lambda: {"sessions": shown})
    monkeypatch.setattr(live, "running", lambda now: ({"s-pane": {"pid": 7, "pane": "%12"}, "s-plain": {"pid": 8}}, True))
    data = lead.brief(db, machine["catalog"], lead.live_now(), "app", now=NOW)

    assert {s["id"]: s["pane"] for s in json.loads(json.dumps(data))["sessions"]} == {"s-pane": "%12", "s-plain": "", "s-ended": ""}
