"""What the Live data says of a team, a task and a feature's documents (walter-worker-swarm TST-K, TST-L, TST-M, TST-AN)."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pytest

from coworker.analytics import roster
from coworker.analytics.db import SCHEMA
from coworker.dashboard import live, queries_v2

LEAD = "f4016f24-db52-4767-bd06-fd63f6f321cc"
ONE = "30ac9916-feb1-43aa-b1b4-c0f6edd5b32a"
TWO = "9b1d44c2-0a51-4b0e-9a3f-5d2c8e7f6a10"
ALONE = "c0ffee00-1111-4222-8333-444455556666"
TEAM = "session-f4016f24"
NO_TEAM = {"team": None, "agent_name": None, "lead": False, "lead_session": None, "task": None}


class Box:
    """A home folder, a checkout, a database and the records of the sessions that run."""

    def __init__(self, tmp_path: Path):
        self.home, self.repo, self.database = tmp_path / "home", tmp_path / "project" / "app", tmp_path / "analytics.db"
        self.records = self.home / ".coworker" / "analytics" / "live"
        self.records.mkdir(parents=True)
        (self.repo / ".git").mkdir(parents=True)
        (self.repo / ".git" / "HEAD").write_text("ref: refs/heads/feat/swarm\n")
        (self.repo / "src").mkdir()
        conn = self.connect()
        conn.executescript(SCHEMA)
        conn.close()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database)
        conn.row_factory = sqlite3.Row  # as the dashboard's own connection gives its rows
        return conn

    def store(self, sid: str, team: str | None = None, agent_name: str | None = None) -> None:
        """A session's row, joined to its team as the import joins it."""
        conn = self.connect()
        conn.execute(
            "INSERT INTO sessions (id, ide, project, cwd, model, created_at, team, agent_name) VALUES (?,?,?,?,?,?,?,?)",
            (sid, "claude-code", "app", str(self.repo), "claude-x", "2026-12-25T10:00:00.000Z", team, agent_name))
        roster.link(conn, sid, team)
        conn.commit()
        conn.close()

    def run(self, sid: str, cwd: Path | str | None = None, **fields) -> None:
        """A running session's record: in the checkout, unless another folder, or "" for none, is given."""
        now = int(time.time())
        record = {"state": "working", "since": now - 60, "last": now - 10, "cwd": self.repo if cwd is None else cwd, **fields}
        (self.records / sid).write_text("".join(f"{key}={value}\n" for key, value in record.items()), encoding="utf-8")

    def sessions(self) -> dict[str, dict]:
        return {s["id"]: s for s in live.live_sessions()["sessions"]}


@pytest.fixture
def box(tmp_path, monkeypatch):
    made = Box(tmp_path)
    monkeypatch.setenv("HOME", str(made.home))
    monkeypatch.setattr(queries_v2, "get_db", made.connect)
    monkeypatch.setattr(live, "live_dir", lambda: made.records)
    monkeypatch.setattr(live, "running", lambda now: (None, False))  # Claude Code's list cannot be asked
    return made


def test_team_fields_and_grouping(box):
    """TST-K: a lead and two teammates carry one team, each its name, and the lead its mark, in one project and checkout."""
    box.store(ONE, TEAM, "impl-1")  # stored before its lead, as a teammate that ends first is
    box.store(LEAD)
    box.store(TWO, TEAM, "impl-2")
    box.store(ALONE)
    box.run(LEAD)
    box.run(ONE, cwd=box.repo / "src")  # a folder inside the checkout is the same checkout
    box.run(TWO)
    box.run(ALONE)

    by_id = box.sessions()

    assert [by_id[sid]["team"] for sid in (LEAD, ONE, TWO)] == [None, TEAM, TEAM]
    assert [by_id[sid]["agent_name"] for sid in (LEAD, ONE, TWO)] == [None, "impl-1", "impl-2"]
    assert [by_id[sid]["lead"] for sid in (LEAD, ONE, TWO)] == [True, False, False]
    assert [by_id[sid]["lead_session"] for sid in (LEAD, ONE, TWO)] == [None, LEAD, LEAD]
    # What the page groups by: the project, then the checkout, with the branch for the checkout's line.
    assert {(by_id[sid]["project"], by_id[sid]["checkout"], by_id[sid]["branch"]) for sid in (LEAD, ONE, TWO)} == {
        ("app", str(box.repo), "feat/swarm")}
    assert by_id[ONE]["cwd"] == str(box.repo / "src")
    # A session in no team says so in every field, and keeps what it had.
    assert {key: by_id[ALONE][key] for key in NO_TEAM} == NO_TEAM
    assert by_id[ALONE]["state"] == "working" and by_id[ALONE]["checkout"] == str(box.repo)


def test_a_lead_that_is_not_stored_yet_is_found_among_the_running(box):
    """The import has seen the teammate and not its lead: the lead is the running session the team's name starts."""
    box.store(ONE, TEAM, "impl-1")
    box.run(LEAD)
    box.run(ONE)
    box.run(ALONE)

    by_id = box.sessions()

    assert (by_id[ONE]["lead_session"], by_id[LEAD]["lead"], by_id[ALONE]["lead"]) == (LEAD, True, False)


def test_a_session_outside_a_repository_is_its_own_checkout(box, tmp_path):
    (tmp_path / "loose").mkdir()
    box.run(ALONE, cwd=tmp_path / "loose")
    box.run(ONE, cwd="")

    by_id = box.sessions()

    assert (by_id[ALONE]["checkout"], by_id[ALONE]["branch"]) == (str(tmp_path / "loose"), None)
    assert by_id[ONE]["checkout"] is None


def test_a_tech_lead_is_shown_under_its_project(box, tmp_path, monkeypatch):
    """TST-AN: a session in a catalog project's folder of checkouts names that project and is marked; others are not."""
    from coworker import config

    shop = tmp_path / "project" / "shop-worktrees"
    other = tmp_path / "project" / "other-worktrees"  # of no catalog project
    for folder in (shop / "shop" / ".git", shop / "notes", other / "other" / ".git"):
        folder.mkdir(parents=True)
    catalog = tmp_path / "project.yaml"
    catalog.write_text(f"projects:\n- name: the-shop\n  local_path: {shop}/shop\n- name: app\n  local_path: {box.repo}\n")
    monkeypatch.setattr(config, "PROJECT_CATALOG_PATH", catalog)
    box.run(LEAD, cwd=shop)
    box.run(ONE, cwd=shop / "shop")
    box.run(TWO, cwd=other)
    box.run(ALONE, cwd=box.repo.parent)  # holds the project app, and its name does not end in -worktrees

    by_id = box.sessions()

    assert {sid: s["tech_lead"] for sid, s in by_id.items()} == {LEAD: True, ONE: False, TWO: False, ALONE: False}
    assert (by_id[LEAD]["project"], by_id[LEAD]["checkout"], by_id[LEAD]["lead"]) == ("the-shop", str(shop), False)

    catalog.write_text("projects: [")  # a catalog that cannot be read costs the mark, not the page
    assert box.sessions()[LEAD]["tech_lead"] is False


def _task(folder: Path, number: int, owner: str, status: str, subject: str) -> None:
    """A task as Claude Code 2.1 wrote it on 2026-12-25 (~/.claude/tasks/session-300e7817/1.json)."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{number}.json").write_text(json.dumps({
        "id": str(number), "subject": subject, "description": "…", "status": status,
        "blocks": [], "blockedBy": [], "metadata": {"owner": owner}}, indent=2))


def test_task_on_card(box, monkeypatch):
    """TST-L: a teammate shows the task it owns that is in progress; one without such a task, and a session in no team, none."""
    tasks = box.home / ".claude" / "tasks" / TEAM
    _task(tasks, 1, "impl-1", "completed", "impl-1: read the design")
    _task(tasks, 2, "impl-1", "in_progress", "impl-1: write the roster")
    _task(tasks, 10, "impl-1", "in_progress", "impl-1: a later one")
    _task(tasks, 3, "impl-2", "pending", "impl-2: write the tests")
    (tasks / "4.json").write_text("{ not json")
    (tasks / "5.json").write_text('["a list"]')
    (tasks / "6.json").write_text('{"status": "in_progress", "subject": "no owner"}')
    _task(box.home / ".claude" / "tasks" / "session-c0ffee00", 1, "impl-1", "in_progress", "another team's")
    box.store(LEAD)
    box.store(ONE, TEAM, "impl-1")
    box.store(TWO, TEAM, "impl-2")
    box.store(ALONE)
    for sid in (LEAD, ONE, TWO, ALONE):
        box.run(sid)
    read = []
    monkeypatch.setattr(live, "_tasks", lambda team, real=live._tasks: read.append(team) or real(team))

    by_id = box.sessions()

    assert by_id[ONE]["task"] == "impl-1: write the roster"
    assert [by_id[sid]["task"] for sid in (TWO, LEAD, ALONE)] == [None, None, None]
    assert read == [TEAM]  # one team's folder, once; a session in no team reads no file


def test_a_team_without_a_folder_of_tasks_has_none(box):
    box.store(ONE, "../../elsewhere", "impl-1")
    box.store(TWO, TEAM, "impl-2")
    box.run(ONE)
    box.run(TWO)

    by_id = box.sessions()

    assert (by_id[ONE]["task"], by_id[TWO]["task"]) == (None, None)


def _document(spec: Path, kind: str, top: str) -> None:
    path = spec / kind / f"{spec.name}-{kind}.md"
    path.parent.mkdir(parents=True)
    path.write_text(f"{top}# {kind}\n\nstate: not this line\n")


def test_document_stage(box):
    """TST-M: a feature with a final PRD, a draft design and no test plan is reported as exactly that."""
    spec = box.repo / "docs" / "features" / "search"
    _document(spec, "prd", "---\nfeature: search\ntype: prd\nstate: final\nhealth: active\n---\n\n")
    _document(spec, "design", "---\nfeature: search\nstate: draft\n---\n\n")

    assert live.document_states(spec) == {"prd": "final", "design": "draft"}

    box.run(ONE, spec=spec)
    box.run(ALONE, cwd=box.home)
    by_id = box.sessions()
    assert by_id[ONE]["documents"] == {"prd": "final", "design": "draft"}
    assert by_id[ONE]["spec"]["feature"] == "search"  # what was told of the feature before is still told
    assert by_id[ALONE]["documents"] is None  # it works on no feature

    # A document that says nothing of its state is there, with no state.
    _document(spec, "decision-history", "")
    _document(spec, "impl-plan", "---\nfeature: search\n---\n\n")
    assert live.document_states(spec) == {"prd": "final", "design": "draft", "impl-plan": None, "decision-history": None}
