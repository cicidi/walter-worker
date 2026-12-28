"""What the Live data says of a team, a task and a feature's documents (walter-worker-swarm TST-K, TST-L, TST-M, TST-AN)."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from ww import places
from ww.analytics import roster
from ww.analytics.db import SCHEMA
from ww.dashboard import live, queries_v2

RUNNING = live.running  # the fixture `box` puts another in its place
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
        self.records = self.home / ".ww" / "analytics" / "live"
        self.records.mkdir(parents=True)
        (self.home / ".ww" / places.MARKER).touch()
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


def test_a_session_that_used_a_skill_of_a_lead_is_one_before_it_has_a_teammate(box):
    box.store(ONE, TEAM, "impl-1")
    for sid in (ALONE, ONE, TWO):
        box.run(sid)
    for sid in (ALONE, ONE):
        mark = box.home / ".ww/analytics/sessions" / sid / "lead"
        mark.parent.mkdir(parents=True)
        mark.touch()
    by_id = box.sessions()
    assert [by_id[sid]["lead"] for sid in (ALONE, ONE, TWO)] == [True, False, False], "a teammate never is"


def test_a_lead_that_is_not_stored_yet_is_found_among_the_running(box):
    """The import has seen the teammate and not its lead: the lead is the running session the team's name starts."""
    box.store(ONE, TEAM, "impl-1")
    box.run(LEAD)
    box.run(ONE)
    box.run(ALONE)

    by_id = box.sessions()

    assert (by_id[ONE]["lead_session"], by_id[LEAD]["lead"], by_id[ALONE]["lead"]) == (LEAD, True, False)


def test_after_clear_the_new_session_leads_and_the_old_one_does_not(box):
    """A lead that used /clear keeps its team; the member it started then names the new session (#170)."""
    box.store(LEAD)
    box.store(ALONE)
    box.store(ONE, TEAM, "impl-1")
    conn = box.connect()
    roster.started(conn, ALONE, TEAM, "impl-1", "2026-12-25T09:59:59.800Z")
    conn.commit()
    conn.close()
    for sid in (LEAD, ONE, ALONE):
        box.run(sid)

    by_id = box.sessions()

    assert by_id[ONE]["lead_session"] == ALONE
    assert [by_id[sid]["lead"] for sid in (LEAD, ONE, ALONE)] == [False, False, True]


def test_a_session_outside_a_repository_is_its_own_checkout(box, tmp_path):
    (tmp_path / "loose").mkdir()
    box.run(ALONE, cwd=tmp_path / "loose")
    box.run(ONE, cwd="")

    by_id = box.sessions()

    assert (by_id[ALONE]["checkout"], by_id[ALONE]["branch"]) == (str(tmp_path / "loose"), None)
    assert by_id[ONE]["checkout"] is None


def test_a_session_above_the_checkouts_is_shown_under_its_project(box, tmp_path, monkeypatch):
    """TST-AN: a session in a catalog project's folder of checkouts names that project and is told apart from those in a checkout."""
    from ww import config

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

    assert {sid: s["above_checkouts"] for sid, s in by_id.items()} == {LEAD: True, ONE: False, TWO: False, ALONE: False}
    assert (by_id[LEAD]["project"], by_id[LEAD]["checkout"], by_id[LEAD]["lead"]) == ("the-shop", str(shop), False)

    catalog.write_text("projects: [")  # a catalog that cannot be read costs the place, not the page
    assert box.sessions()[LEAD]["above_checkouts"] is False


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


# ---- teammates in panes, which Claude Code's list leaves out (IMPL-R) --------------------------------

CLAUDE = "/home/u/.local/share/claude/versions/2.1.349"  # as ps showed it on 2026-12-26


@pytest.fixture
def machine(box, monkeypatch):
    """What `claude agents`, tmux and ps say; `begin` writes the start of a teammate's transcript."""
    now = time.time()
    said = {"claude": json.dumps([{"sessionId": LEAD, "pid": 300, "status": "busy", "name": "app-lead"}]),
            "tmux": "".join(f"{pid}\tapp\t0.{n}\t%{n + 1}\t/dev/pts/{pid}\n" for n, pid in enumerate((300, 410, 420))), "ps": ""}

    def begin(sid: str, name: str, ago: float, team: str = TEAM) -> None:
        folder = box.home / ".claude" / "projects" / "p"
        folder.mkdir(parents=True, exist_ok=True)
        at = datetime.fromtimestamp(now - ago, timezone.utc).isoformat().replace("+00:00", "Z")
        lines = [{"type": "mode"}, {"type": "user", "teamName": team, "agentName": name, "timestamp": at}]
        (folder / f"{sid}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))

    def processes(*rows: tuple[int, str, str]) -> None:
        said["ps"] = "".join(f"  {pid}     1 pts/{pid}    {since} {args}\n" for pid, since, args in ((300, "2-01:00:00", "claude"), *rows))
    monkeypatch.setattr(live, "running", RUNNING)
    monkeypatch.setattr(live, "_begun", {})
    monkeypatch.setattr(live, "_claude", lambda: "claude")
    monkeypatch.setattr(live, "_run", lambda *command: said[command[0]] if "list-clients" not in command else "")
    monkeypatch.setattr(live.tabs, "names", lambda run: {})
    monkeypatch.setattr(live.answers, "read", lambda pane, question: None)
    processes()
    return begin, processes, said


def mate(name: str, team: str = TEAM) -> str:
    return f"{CLAUDE} --agent-id {name}@{team} --agent-name {name} --team-name {team}"


def test_a_teammate_in_a_pane_is_running_though_the_list_leaves_it_out(box, machine):
    begin, processes, _ = machine
    begin(ONE, "impl-1", 598)  # not imported yet: the database has no row of it
    begin(TWO, "impl-2", 300)
    box.run(LEAD)
    box.run(ONE, state="idle")
    box.run(TWO, state="ended")  # its record was closed while it was taken for gone
    processes((410, "10:00", mate("impl-1")), (420, "05:01", mate("impl-2")))

    alive = live._ask_claude()
    assert {sid: (e["pane"], e["tmux"]) for sid, e in alive.items()} == {
        LEAD: ("%1", "app:0.0"), ONE: ("%2", "app:0.1"), TWO: ("%3", "app:0.2")}
    by_id = box.sessions()
    assert (by_id[ONE]["state"], by_id[ONE]["name"], by_id[ONE]["tmux"]) == ("idle", "impl-1", "app:0.1")
    # Its team is known before the import has it, so it is never taken for a second lead.
    assert (by_id[ONE]["team"], by_id[ONE]["agent_name"], by_id[ONE]["lead_session"], by_id[LEAD]["lead"]) == (TEAM, "impl-1", LEAD, True)
    assert by_id[TWO]["state"] == "unknown"
    assert "state=idle" in (box.records / ONE).read_text()


def test_a_teammate_whose_process_is_gone_has_ended(box, machine):
    begin, _, _ = machine
    begin(ONE, "impl-1", 598)
    box.run(ONE, state="idle")
    assert ONE not in live._ask_claude() and box.sessions()[ONE]["state"] == "ended"


def no_pane(alive: dict) -> set:
    return {sid for sid, entry in alive.items() if entry.get("unsure") and not entry.get("pane") and not entry.get("tmux")}


def test_a_process_is_not_given_the_session_of_an_earlier_teammate_of_that_name(box, machine):
    begin, processes, _ = machine
    for sid in (ONE, TWO):
        box.run(sid)
    begin(ONE, "impl-1", 5000)
    processes((410, "10:00", mate("impl-1")))  # it has no transcript yet
    assert set(live._ask_claude()) == {LEAD}
    begin(TWO, "impl-1", 590)
    alive = live._ask_claude()
    assert set(alive) == {LEAD, TWO} and alive[TWO]["pane"] == "%2"


def test_two_that_fit_get_no_pane_and_are_not_ended(box, machine):
    begin, processes, _ = machine
    for sid in (ONE, TWO):
        begin(sid, "impl-1", 500)
        box.run(sid, state="idle", last=int(time.time()) - 60)
    processes((410, "10:00", mate("impl-1")))  # two sessions, one process
    assert no_pane(live._ask_claude()) == {ONE, TWO}
    assert {box.sessions()[sid]["state"] for sid in (ONE, TWO)} == {"idle"}
    (box.records / TWO).unlink()
    processes((410, "10:00", mate("impl-1")), (420, "10:00", mate("impl-1")))  # one session, two processes
    assert no_pane(live._ask_claude()) == {ONE}
    assert "state=idle" in (box.records / ONE).read_text()


@pytest.mark.parametrize("args", [
    mate("impl-1", "session-00000000"), mate("impl-1", TEAM[:-2]).split(" --agent-name")[0],  # another team; cut off by ps
    f"grep -- {mate('impl-1')}", f"zsh -c {mate('impl-1')}", f"claude -p what is {mate('impl-1')}", f"claude -p {mate('impl-1')[len(CLAUDE) + 1:]}",
    mate("impl-1").replace("/claude/versions/2.1.349", "/claude-notes/run"), mate("impl-10"),
])
def test_only_claude_code_itself_started_as_that_teammate_counts(box, machine, args):
    begin, processes, _ = machine
    begin(ONE, "impl-1", 598)
    box.run(ONE)
    processes((410, "10:00", args))
    assert set(live._ask_claude()) == {LEAD}


def test_a_teammate_does_not_end_because_ps_says_nothing(box, machine):
    begin, _, said = machine
    begin(ONE, "impl-1", 598)
    begin(TWO, "impl-2", 598)
    box.run(ONE, state="idle")
    box.run(TWO, state="ended")
    said["ps"] = ""
    by_id = box.sessions()
    assert (by_id[ONE]["state"], by_id[TWO]["state"]) == ("idle", "ended")
    assert "state=idle" in (box.records / ONE).read_text()


def test_a_session_started_below_anothers_pane_has_no_pane_for_keys(box, machine):
    """`claude -p`, started by the session in pane %1, is in Claude Code's list too."""
    _, _, said = machine
    said["claude"] = json.dumps([{"sessionId": LEAD, "pid": 300}, {"sessionId": ALONE, "pid": 305}])
    said["ps"] += "  305   300 ?    00:10 claude -p audit\n"
    alive = live._ask_claude()
    assert (alive[LEAD]["pane"], alive[ALONE]["pane"], alive[ALONE]["tmux"]) == ("%1", None, "app:0.0")


@pytest.mark.parametrize(("text", "seconds"), [("00:07", 7), ("05:01", 301), ("01:00:02", 3602), ("2-01:00:00", 176400), ("?", None)])
def test_the_age_of_a_process(text, seconds):
    assert live._elapsed(text) == seconds


# ── Codex (analytics-listener TST-AA) ─────────────────────────────────────────


def _process(box, sid: str, text: str) -> None:
    folder = box.home / ".ww" / "analytics" / "sessions" / sid
    folder.mkdir(parents=True)
    (folder / "process").write_text(text)


def test_a_session_of_codex_is_open_while_its_process_runs(box, monkeypatch):
    monkeypatch.setattr(live, "running", lambda now: ({}, True))  # Claude Code runs nothing
    long_ago = int(time.time()) - 3600
    for sid in ("runs", "gone", "unknown", "of-claude"):
        box.run(sid, agent="claude-code" if sid == "of-claude" else "codex", last=long_ago)
    mine = subprocess.run(["ps", "-o", "lstart=", "-p", str(os.getpid())], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"}).stdout.strip()
    _process(box, "runs", f"{os.getpid()} {mine}")
    _process(box, "gone", f"999999999 {mine}")
    found = box.sessions()
    assert {sid: (s["agent"], s["state"]) for sid, s in found.items()} == {
        "runs": ("codex", "working"), "gone": ("codex", "ended"), "unknown": ("codex", "unknown"), "of-claude": ("claude-code", "ended")}
    assert found["runs"]["ask"] is None  # its screen is not read, and no key is sent to it


def test_the_context_of_a_codex_session_comes_from_its_file(box, tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    day = tmp_path / "codex/sessions/2026/12/28"
    day.mkdir(parents=True)

    def count(window, **used):
        return json.dumps({"type": "event_msg", "payload": {"type": "token_count", "info": {"last_token_usage": used, "model_context_window": window}}})

    def size(sid, *lines):
        (day / f"rollout-2026-12-28T00-00-00-{sid}.jsonl").write_text("\n".join(lines) + "\n")
        box.run(sid, agent="codex")
        return box.sessions()[sid]["context"]

    none = json.dumps({"type": "event_msg", "payload": {"type": "token_count", "info": None}})
    assert size("one", count(200_000, input_tokens=9), count(200_000, input_tokens=50_000, cached_input_tokens=40_000), none, '{"cut": "token_count') \
        == {"tokens": 50_000, "percent": 25}
    assert size("proxy", count(None, input_tokens=10, cached_input_tokens=990)) == {"tokens": 1000, "percent": None}
    assert size("new", none) is None
