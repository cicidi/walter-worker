"""TST-HF: a session that goes on from another under a new id holds the other's old lines; they count once (PRD-FG)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from coworker.analytics import auto_import
from coworker.analytics.db import get_db

FIRST = "aaaaaaaa-0000-4000-8000-000000000001"
FORK = "bbbbbbbb-0000-4000-8000-000000000002"


def _turn(n: int, at: str, skill: str | None = None) -> list[dict]:
    """A prompt, a reply with one call, and the call's result; `at` is the minute, such as 10:05."""
    call = {"type": "tool_use", "id": f"toolu_{n}", "name": "Skill" if skill else "Read",
            "input": {"skill": skill} if skill else {"file_path": f"/home/u/project/app/f{n}.py"}}
    return [
        {"type": "user", "timestamp": f"2026-12-01T{at}:00.000Z", "cwd": "/home/u/project/app",
         "message": {"role": "user", "content": f"Prompt {n}"}},
        {"type": "assistant", "timestamp": f"2026-12-01T{at}:05.000Z", "cwd": "/home/u/project/app",
         "message": {"role": "assistant", "id": f"msg_{n}", "model": "claude-opus-5-5",
                     "usage": {"input_tokens": 10, "output_tokens": 100}, "content": [{"type": "text", "text": f"Answer {n}"}, call]}},
        {"type": "user", "timestamp": f"2026-12-01T{at}:07.000Z", "cwd": "/home/u/project/app",
         "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"toolu_{n}", "content": "ok"}]}},
    ]


def _forked_from(sid: str) -> dict:
    return {"type": "derived-from", "v": 1, "sessions": [{"type": "claude_code_session", "id": sid, "via": "fork"},
                                                         {"type": "claude_code_session", "id": None, "via": "subprocess"}]}


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A home with a folder for transcripts, and functions that write, import and read."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("COWORKER_ANALYTICS_DB", str(tmp_path / "a.db"))
    projects = tmp_path / ".claude" / "projects"
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", projects)
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "none.db")
    folder = projects / "-home-u-project-app"
    folder.mkdir(parents=True)

    class Box:
        home, conn = tmp_path, get_db()

        def write(self, sid: str, *lines) -> Path:
            path = folder / f"{sid}.jsonl"
            path.write_text("\n".join(json.dumps(x) for x in lines))
            return path

        def load(self, *paths):
            for path in paths:
                auto_import.import_claude_jsonl(path, self.conn)

        def cost(self, sid: str, cost: float, **more):
            path = tmp_path / ".coworker/analytics/status" / f"{sid}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"cost": cost, **more}))

        def stats(self, sid: str) -> dict:
            row = self.conn.execute(
                "SELECT s.created_at AS start, t.message_count AS messages, t.turn_count AS prompts, t.tool_count AS calls, "
                "t.skill_count AS skills, t.read_count AS reads, t.tokens_output AS tokens, t.cost, t.duration_min AS minutes "
                "FROM sessions s JOIN session_stats t ON t.session_id = s.id WHERE s.id = ?", (sid,)).fetchone()
            return row and dict(row)

        def held(self, sid: str) -> dict:
            return {t: self.conn.execute(f"SELECT COUNT(*) FROM {t} WHERE session_id = ?", (sid,)).fetchone()[0]
                    for t in ("messages", "tool_calls", "replies", "file_ops")}

        def uses(self) -> int:
            return self.conn.execute("SELECT total_calls FROM skills WHERE name = 'deploy'").fetchone()[0]

    made = Box()
    yield made
    made.conn.close()


OLD = [*_turn(1, "10:00", skill="deploy"), *_turn(2, "10:10")]


@pytest.mark.parametrize("order", [(FIRST, FORK), (FORK, FIRST), (FORK, FIRST, FORK, FIRST), (FIRST, FORK, FORK, FIRST)])
def test_what_a_fork_holds_of_the_first_session_counts_once(box, order):
    files = {FIRST: box.write(FIRST, *OLD), FORK: box.write(FORK, _forked_from(FIRST), *OLD, *_turn(3, "15:00"))}
    box.cost(FIRST, 3.0)
    box.cost(FORK, 3.5, first=3.0)

    box.load(*(files[sid] for sid in order))

    assert box.stats(FIRST) == {"start": "2026-12-01T10:00:00.000Z", "messages": 4, "prompts": 2, "calls": 2, "skills": 1,
                                "reads": 1, "tokens": 200, "cost": 3.0, "minutes": 10}
    # The fork begins with its own first line: the time it copied is that of the first session.
    assert box.stats(FORK) == {"start": "2026-12-01T15:00:00.000Z", "messages": 2, "prompts": 1, "calls": 1, "skills": 0,
                               "reads": 1, "tokens": 100, "cost": 0.5, "minutes": 0}
    assert box.held(FIRST) == {"messages": 4, "tool_calls": 2, "replies": 2, "file_ops": 1}
    assert box.held(FORK) == {"messages": 2, "tool_calls": 1, "replies": 1, "file_ops": 1}
    assert box.uses() == 1


def test_both_go_on_and_each_keeps_its_own(box):
    first, fork = box.write(FIRST, *OLD), box.write(FORK, _forked_from(FIRST), *OLD, *_turn(3, "15:00"))
    box.load(first, fork)
    box.write(FIRST, *OLD, *_turn(4, "16:00", skill="deploy"))
    box.write(FORK, _forked_from(FIRST), *OLD, *_turn(3, "15:00"), *_turn(5, "16:10"))
    box.load(fork, first, fork)

    assert (box.stats(FIRST)["prompts"], box.stats(FORK)["prompts"]) == (3, 2)
    assert (box.stats(FIRST)["tokens"], box.stats(FORK)["tokens"]) == (300, 200)
    assert box.uses() == 2


def test_without_the_line_that_names_it_the_earlier_start_is_the_original(box):
    """Older versions of Claude Code wrote no such line. The copy can lack the first lines of the session it goes on from."""
    first, fork = box.write(FIRST, *OLD), box.write(FORK, *OLD[3:], *_turn(3, "15:00"))
    box.load(fork, first)
    assert (box.stats(FIRST)["prompts"], box.stats(FORK)["prompts"]) == (2, 1)


def test_with_the_same_start_the_one_stored_first_keeps_the_lines(box):
    first, fork = box.write(FIRST, *OLD), box.write(FORK, *OLD, *_turn(3, "15:00"))
    box.load(first, fork, first, fork)
    assert (box.stats(FIRST)["prompts"], box.stats(FORK)["prompts"]) == (2, 1)


def test_a_fork_in_which_nothing_happened_is_not_stored(box):
    box.load(box.write(FIRST, *OLD), box.write(FORK, _forked_from(FIRST), *OLD))
    assert box.stats(FORK) is None


def test_the_same_number_in_two_sessions_is_no_copy(box):
    """Some models number their calls anew in each session: "Bash_1" is another call there."""
    other = json.loads(json.dumps(OLD).replace("2026-12-01T", "2026-12-02T"))
    box.load(box.write(FIRST, *OLD), box.write(FORK, *other))
    assert (box.stats(FIRST)["calls"], box.stats(FORK)["calls"]) == (2, 2)


@pytest.mark.parametrize("fork, own", [
    ({"cost": 3.5}, 0.5),  # drawn before `first` was kept: the last figure of the first session
    ({"cost": 3.5, "first": 2.75}, 0.75),  # the first session went on after the fork
    ({"cost": 0.5, "first": 0.0}, 0.5),  # the counter started again from zero
    ({"cost": 0.5}, 0.5),
])
def test_the_cost_a_fork_starts_with_is_not_its_own(box, fork, own):
    box.cost(FIRST, 3.0)
    box.cost(FORK, **fork)
    box.load(box.write(FIRST, *OLD), box.write(FORK, _forked_from(FIRST), *OLD, *_turn(3, "15:00")))
    assert box.stats(FORK)["cost"] == own


def test_the_import_mark_of_the_fork_stays(box):
    """Its lines written after its last import must still be found by the catch-up."""
    fork = box.write(FORK, _forked_from(FIRST), *OLD, *_turn(3, "15:00"))
    box.load(fork)
    box.conn.execute("UPDATE session_stats SET updated_at = '2026-12-01T15:00:30'")
    box.load(box.write(FIRST, *OLD))
    assert box.conn.execute("SELECT updated_at FROM session_stats WHERE session_id = ?", (FORK,)).fetchone()[0] == "2026-12-01T15:00:30"


def test_the_agents_of_the_first_session_are_not_read_again_for_the_fork(box, monkeypatch):
    """The fork's folder of sub-agents is that of the first session, and one session had 900 MB of them."""
    agent = [{**line, "timestamp": line["timestamp"].replace("T10:0", "T10:1")} for line in _turn(9, "10:01")]
    first, fork = box.write(FIRST, *OLD), box.write(FORK, _forked_from(FIRST), *OLD, *_turn(3, "15:00"))
    for path in (first, fork):
        (path.with_suffix("") / "subagents").mkdir(parents=True)
        (path.with_suffix("") / "subagents" / "agent-1.jsonl").write_text("\n".join(json.dumps(x) for x in agent))
    box.load(first, fork)
    assert (box.stats(FIRST)["calls"], box.stats(FORK)["calls"]) == (3, 1)

    read = []
    monkeypatch.setattr(auto_import, "_conversation", lambda file: read.append(file) or [])
    box.load(fork)
    assert read == []


def _store_twice(box, order):
    """Both sessions with all their lines, as the importer stored them before 2026-12-26."""
    from coworker.analytics import copies

    settle, copies.settle = copies.settle, lambda *a: ({t: set() for t in copies.SAME}, set(), set())
    try:
        box.load(*order)
    finally:
        copies.settle = settle


@pytest.mark.parametrize("named", [True, False])
@pytest.mark.parametrize("on_disk", [True, False])
def test_repair_corrects_a_database_with_copies(box, named, on_disk):
    from coworker.analytics.repair import repair

    first = box.write(FIRST, *OLD)
    fork = box.write(FORK, *([_forked_from(FIRST)] if named else []), *OLD, *_turn(3, "15:00"))
    box.cost(FIRST, 3.0)
    box.cost(FORK, 3.5)
    _store_twice(box, (fork, first))
    assert (box.stats(FORK)["calls"], box.stats(FORK)["tokens"], box.stats(FORK)["cost"]) == (3, 300, 3.5)
    if not on_disk:
        first.unlink(), fork.unlink()

    for _ in range(2):  # a second run finds nothing more to do
        repair(box.home / "a.db", verbose=False)
        assert box.held(FIRST) == {"messages": 4, "tool_calls": 2, "replies": 2, "file_ops": 1}
        assert box.held(FORK) == {"messages": 2, "tool_calls": 1, "replies": 1, "file_ops": 1}
        assert (box.stats(FIRST)["cost"], box.stats(FIRST)["tokens"]) == (3.0, 200)
        assert box.stats(FORK) == {"start": "2026-12-01T15:00:00.000Z", "messages": 2, "prompts": 1, "calls": 1, "skills": 0,
                                   "reads": 1, "tokens": 100, "cost": 0.5, "minutes": 0}
        assert box.uses() == 1
