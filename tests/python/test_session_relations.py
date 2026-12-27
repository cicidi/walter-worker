"""TST-HG: how sessions relate: parent, sibling, adversarial (PRD-GC, DSGN-EF)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from coworker.analytics import auto_import
from coworker.analytics.db import get_db
from coworker.cli import main

LEAD = "11111111-0000-4000-8000-000000000001"
MATE = "22222222-0000-4000-8000-000000000002"
OTHER = "33333333-0000-4000-8000-000000000003"
TEAM = "session-11111111"


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("COWORKER_ANALYTICS_DB", str(tmp_path / "a.db"))

    class Box:
        conn = get_db()

        def load(self, sid: str, *times: str, feature: str | None = None, **marks) -> Path:
            """A session with one line at each time, such as 10:05, that changed a file for `feature`."""
            path = tmp_path / f"{sid}.jsonl"
            path.write_text("\n".join(json.dumps(
                {"type": "assistant", "timestamp": f"2026-12-01T{at}:00.000Z", "cwd": "/home/u/project/app",
                 "message": {"role": "assistant", "id": f"msg_{sid[:4]}_{at}", "content": [{"type": "text", "text": at}]}, **marks})
                for at in times))
            if feature:
                log = tmp_path / ".coworker/analytics/sessions" / sid / "edits.jsonl"
                log.parent.mkdir(parents=True, exist_ok=True)
                log.write_text(json.dumps({"ts": 1, "feature": feature, "checkout": "/c"}) + "\n")
            auto_import.import_claude_jsonl(path, self.conn)
            return path

        def pairs(self, kind: str | None = None) -> list[tuple]:
            return [tuple(r) for r in self.conn.execute(
                "SELECT session_id, other_id, kind, known_by FROM session_relations "
                "WHERE ? IS NULL OR kind = ? ORDER BY kind, session_id, other_id", (kind, kind))]

    made = Box()
    yield made
    made.conn.close()


@pytest.mark.parametrize("lead_first", [True, False])
def test_a_lead_is_the_parent_of_its_teammate(box, lead_first):
    load = [lambda: box.load(LEAD, "10:00", "11:00", feature="ui"),
            lambda: box.load(MATE, "10:10", "10:20", feature="ui", teamName=TEAM, agentName="impl-1")]
    for one in (load if lead_first else load[::-1]) * 2:
        one()
    assert box.pairs() == [(LEAD, MATE, "parent", "roster")]  # and no siblings, though they work on one feature


def test_the_teammates_of_one_lead_are_siblings(box):
    box.load(MATE, "10:00", teamName=TEAM, agentName="impl-1")
    box.load(OTHER, "15:00", teamName=TEAM, agentName="impl-2")
    assert box.pairs() == [(MATE, OTHER, "sibling", "roster")]


@pytest.mark.parametrize("times, feature, related", [
    (("10:10", "10:30"), "ui", True),
    (("10:10", "10:30"), "memory", False),
    (("10:10", "10:30"), None, False),  # changed no file, so no feature is known
    (("12:00", "12:20"), "ui", False),  # the first session was open and idle
    (("10:21", "10:40"), "ui", False),  # started when the first one paused
])
def test_two_sessions_of_one_feature_at_work_at_one_time_are_siblings(box, times, feature, related):
    box.load(MATE, "10:00", "10:20", "15:00", "15:10", feature="ui")
    for _ in range(2):
        box.load(OTHER, *times, feature=feature)
    box.load(MATE, "10:00", "10:20", "15:00", "15:10", feature="ui")
    assert box.pairs() == ([(MATE, OTHER, "sibling", "feature")] if related else [])


def _relate(*args):
    return CliRunner().invoke(main, ["session", "relate", *args])


def test_who_starts_a_review_writes_that_it_argues_against(box):
    box.load(OTHER, "10:00")
    done = _relate(MATE, "--against", OTHER[:8])  # the reviewer has not answered yet, so it is not in the database
    assert done.exit_code == 0, done.output
    assert _relate(MATE, "--against", OTHER).exit_code == 0
    assert _relate(OTHER, "--against", MATE).exit_code == 0  # the same pair
    box.load(MATE, "10:10")
    assert box.pairs() == [(MATE, OTHER, "adversarial", "command")]


def test_a_review_of_a_file_argues_against_the_session_that_wrote_it_last(box, tmp_path, monkeypatch):
    box.load(OTHER, "10:00")
    box.load(MATE, "10:10")
    box.load(LEAD, "10:20")
    plan = tmp_path / "plan.md"
    plan.write_text("a plan")
    for n, (sid, op) in enumerate([(LEAD, "write"), (OTHER, "edit"), (LEAD, "read")]):
        box.conn.execute("INSERT INTO file_ops (session_id, call_id, op, path, seq, ts) VALUES (?, ?, ?, ?, ?, ?)",
                         (sid, f"c{n}", op, str(plan), n, f"2026-12-01T10:3{n}:00.000Z"))
    box.conn.commit()
    monkeypatch.chdir(tmp_path)
    before = box.pairs("adversarial")
    for sid, file in ((OTHER, "plan.md"), (MATE, "unknown.md")):  # its own work, and nobody's
        done = _relate(sid, "--against-writer", file)
        assert done.exit_code == 0 and "Nothing is stored" in done.output
    assert before == box.pairs("adversarial") == []
    assert _relate(MATE, "--against-writer", "plan.md").exit_code == 0
    assert box.pairs("adversarial") == [(MATE, OTHER, "adversarial", "command")]
    assert _relate(MATE).exit_code == 2 and _relate(MATE, "--against", OTHER, "--against-writer", "plan.md").exit_code == 2


@pytest.mark.parametrize("args, says", [
    ((MATE, "--against", MATE), "itself"),
    (("agent-1234567890", "--against", MATE), "agent-1234567890"),  # a subagent is no session
    (("22222222", "--against", OTHER), "2 sessions"),
    ((OTHER[:4], "--against", MATE), OTHER[:4]),
])
def test_what_is_no_pair_of_sessions_is_refused(box, args, says):
    box.load(MATE, "10:00")
    box.load("22222222-0000-4000-8000-00000000000f", "10:00")
    done = _relate(*args)
    assert done.exit_code == 1 and says in done.output
    assert box.pairs() == []


def test_a_subagent_is_no_session(box, tmp_path):
    folder = tmp_path / MATE / "subagents"
    folder.mkdir(parents=True)
    (folder / "agent-1.jsonl").write_text(json.dumps(
        {"type": "assistant", "timestamp": "2026-12-01T10:05:00.000Z",
         "message": {"role": "assistant", "id": "msg_sub", "usage": {"output_tokens": 5}, "content": []}}))
    box.load(MATE, "10:00", "10:10", feature="ui")
    assert box.pairs() == []
    assert [r[0] for r in box.conn.execute("SELECT id FROM sessions")] == [MATE]


def test_repair_fills_the_relations_of_old_sessions_and_drops_those_of_removed_ones(box, tmp_path, monkeypatch):
    from coworker.analytics.repair import repair

    for name in ("CLAUDE_PROJECTS", "SESSIONS", "OPCODE_DB"):
        monkeypatch.setattr(auto_import, name, tmp_path / "none")
    box.load(LEAD, "10:00", feature="ui")
    box.load(MATE, "10:10", feature="ui", teamName=TEAM, agentName="impl-1")
    box.conn.execute("DELETE FROM session_relations")
    box.conn.execute("INSERT INTO sessions (id, ide, created_at) VALUES ('claude-2026-1', 'claude-code', '2026-12-01T10:00:00+08:00')")
    box.conn.execute("INSERT INTO session_relations VALUES (?, 'claude-2026-1', 'sibling', '', 'feature')", (LEAD,))
    box.conn.commit()
    repair(tmp_path / "a.db", verbose=False)
    assert box.pairs() == [(LEAD, MATE, "parent", "roster")]
