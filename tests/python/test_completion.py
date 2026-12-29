"""The rest of a typed text: one table for the shared module and for the web page's request (web-dashboard DSGN-DG, DSGN-DK)."""
from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from ww.analytics.db import get_db
from ww.dashboard import answers, completion, live, queries_v2
from ww.dashboard import app as dashboard

SUGGESTED = "Run the dependency check"
PROMPTS = [  # project and text, newest first
    ("there", "deployment of the server"), ("there", "看看文档"), ("there", "把文档写完"),
    ("here", "open the dashboard"), ("here", "the dashboard and the dashes"), ("here", "deploy it now"),
    ("here", "然后测试一下"), ("here", "先测试再提交")]
TABLE = [
    ("run", SUGGESTED),  # what Claude Code suggests comes first
    ("OPEN", "open the dashboard"),  # an earlier prompt, whatever its capitals
    ("deploy", "deploy it now"),  # the same project before a newer prompt of another
    ("deploym", "deployment of the server"),
    ("Please look at the Dash", "Please look at the Dashboard"),  # the word being typed
    ("please dep", "please dependency"),
    ("帮我把测", "帮我把测试"),
    ("改一下文", "改一下文档"),
    ("把文", "把文档写完"),
    ("/re", "/research"),
    ("/rea", None),  # no word makes a command that does not exist
    ("/research the das", "/research the dashboard"),
    ("see the zzz", None),
    ("我看龘", None),
    ("open the dashboard", None),  # it is whole
    ("  ", None),
    ("", None),
]
HEADER = {"X-Coworker-Dashboard": "1"}
AT = "/api/v2/sessions/s1/completion"


def wrote(project: str, text: str, ts: str) -> None:
    conn = get_db()
    conn.execute("INSERT OR IGNORE INTO sessions (id, ide, project, created_at) VALUES (?, 'claude-code', ?, ?)", ("of-" + project, project, ts))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?, (SELECT COUNT(*) + 5 FROM messages), 'user', ?, ?)",
                 ("of-" + project, text, ts))
    conn.commit()
    conn.close()


@pytest.fixture
def typing(tmp_path, monkeypatch):
    """The session s1 of the project `here`, at its empty prompt with a suggestion, and what the user wrote before."""
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    monkeypatch.setenv("WW_ANALYTICS_DB", str(tmp_path / "a.db"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    for name in ("research", "ship"):
        (tmp_path / "claude/skills" / name).mkdir(parents=True)
        (tmp_path / "claude/skills" / name / "SKILL.md").write_text("x")
    for n, (project, text) in enumerate(PROMPTS):
        wrote(project, text, f"2026-12-01T00:00:{59 - n:02}.000Z")
    conn = get_db()
    conn.execute("INSERT INTO sessions (id, ide, project, created_at) VALUES ('s1', 'claude-code', 'here', '2026-12-01T00:00:00.000Z')")
    conn.commit()
    conn.close()
    ask = {"kind": "prompt", "question": "", "answers": [], "free": "", "mark": "m", "suggestion": SUGGESTED}
    monkeypatch.setattr(answers, "read", lambda pane, question: dict(ask))
    monkeypatch.setattr(live, "running", lambda now: ({"s1": {"status": "idle", "pid": 1, "tmux": "main", "pane": "%9"}}, True))
    monkeypatch.setattr(live, "live_dir", lambda: tmp_path / "none")
    monkeypatch.setattr(live, "_lines", {})
    return ask


def client(host="127.0.0.1", peer="127.0.0.1") -> TestClient:
    return TestClient(dashboard.app, base_url=f"http://{host}:8099", client=(peer, 50000))


def offered(text: str, at: str = AT):
    answer = client().post(at, json={"text": text}, headers=HEADER)
    assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store"
    return answer.json()["text"]


@pytest.mark.parametrize("typed, whole", TABLE)
def test_both_dashboards_complete_a_text_alike(typing, typed, whole):
    from ww.tui.hints import PromptHints

    known = completion.Known()
    known.load()
    assert completion.complete(known, "here", SUGGESTED, typed) == whole
    assert asyncio.run(PromptHints(known, "here", lambda: SUGGESTED).get_suggestion(typed)) == whole
    assert offered(typed) == whole


def test_a_prompt_and_a_command_that_are_new_are_offered_without_a_restart(typing, tmp_path):
    assert offered("migrate") is None and offered("/new") is None
    wrote("here", "migrate the old table", "2026-12-02T00:00:00.000Z")
    (tmp_path / "claude/skills/newest").mkdir()
    (tmp_path / "claude/skills/newest/SKILL.md").write_text("x")
    assert offered("migrate") == "migrate the old table" and offered("/new") == "/newest"


def test_what_claude_code_wrote_itself_is_never_offered(typing):
    wrote("here", "[Request interrupted by user]", "2026-12-03T00:00:00.000Z")
    wrote("here", "[Request interrupted by user for tool use]", "2026-12-03T00:00:01.000Z")
    assert offered("[R") is None and offered("[Request interrupted by user f") is None
    wrote("here", "[Release] tag it", "2026-12-01T00:00:00.000Z")
    assert offered("[R") == "[Release] tag it"


def test_the_suggestion_is_the_one_the_card_shows(typing):
    assert offered("run") == SUGGESTED
    typing["suggestion"] = "Run it again"
    client().get("/api/v2/sessions/live")
    assert offered("run") == "Run it again"


@pytest.mark.parametrize("typed, whole", [("/re", None), ("/compact n", None), ("  /re", None), ("!git", None), ("deploy", "deploy it now"), ("the dash", "the dashboard and the dashes")])
def test_codex_gets_no_command_of_claude_code(typing, monkeypatch, typed, whole):
    """Codex runs what begins with / as a command of its own and what begins with ! as a shell command. An earlier prompt
    that begins so was written to Claude Code, so it is not offered either."""
    from ww.tui.hints import PromptHints

    wrote("here", "/compact now", "2026-12-02T00:00:00.000Z")
    wrote("here", "!git status", "2026-12-02T00:00:01.000Z")
    known = completion.Known()
    known.load()
    assert completion.complete(known, "here", None, typed, "codex") == whole
    assert asyncio.run(PromptHints(known, "here", lambda: None, "codex").get_suggestion(typed)) == whole
    monkeypatch.setattr(live, "_lines", {"s1": ("here", None, "codex")})
    assert offered(typed) == whole


def test_the_list_of_sessions_says_whose_line_it_is(typing, monkeypatch):
    client().get("/api/v2/sessions/live")
    assert live.line("s1") == ("here", SUGGESTED, "claude-code")


def test_a_session_nobody_runs_gets_nothing(typing):
    assert offered("deploy", "/api/v2/sessions/nope/completion") is None


def test_only_this_machine_gets_earlier_prompts(typing, monkeypatch):
    """The checks of an answer (DSGN-DI). A refusal says nothing of what was written before."""
    typed = {"text": "deploy"}
    refused = [client().post(AT, json=typed),  # another site's page cannot set the header
               client().post(AT, json=typed, headers={**HEADER, "X-Forwarded-For": "10.0.0.5"}),
               client().post(AT, json=typed, headers={**HEADER, "Forwarded": "for=10.0.0.5"}),
               client(host="evil.example").post(AT, json=typed, headers=HEADER)]
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")
    refused += [client(host="192.168.1.20", peer="192.168.1.30").post(AT, json=typed, headers=HEADER, auth=("coworker", "pw")),
                client(host="evil.example").post(AT, json=typed, headers=HEADER, auth=("coworker", "pw"))]
    for answer in refused:
        assert answer.status_code == 403
        assert "deploy" not in answer.text and "server" not in answer.text


@pytest.mark.parametrize("body", [b"{broken", b"[]", b'{"text": 5}', b"{}", b'{"text": "' + b"x" * 2001 + b'"}'])
def test_what_is_no_typed_text_is_refused_and_not_repeated(typing, body):
    answer = client().post(AT, content=body, headers=HEADER)
    assert answer.status_code == 422 and "xxx" not in answer.text


def test_neither_the_text_nor_a_prompt_is_logged(typing, caplog):
    caplog.set_level("DEBUG")
    assert offered("deploy") == "deploy it now"
    assert "deploy" not in caplog.text


def test_the_search_leaves_the_event_loop_alone(typing, monkeypatch):
    read = queries_v2.earlier_prompts

    def off_the_loop(*args):
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()
        return read(*args)
    monkeypatch.setattr(queries_v2, "earlier_prompts", off_the_loop)
    assert offered("deploy") == "deploy it now"


def test_the_request_reaches_no_session(typing, monkeypatch):
    """Only an answer presses keys in a pane (PRD-CH)."""
    called = []
    monkeypatch.setattr(answers, "_tmux", lambda *args, **kw: called.append(args))
    monkeypatch.setattr(answers, "send", lambda *args: called.append(args))
    assert offered("deploy") == "deploy it now" and called == []
