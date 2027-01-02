"""`ww search`: the words of recorded sessions (analytics-dashboard TST-FJ to TST-FP).

Every test makes its own database: conftest names it through the variable of session.storage.path,
in the test's temporary folder. The owner's database is never opened.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import time
import tomllib
from datetime import date
from pathlib import Path

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from ww import settings
from ww.analytics import search as search_mod
from ww.analytics.db import get_db
from ww.analytics.search import NoDatabase, search, snippet, terms_of
from ww.cli import main as cli_main
from ww.dashboard.app import app

REPO = Path(__file__).resolve().parents[2]
KEY = "sk-" + "a1B2c3D4e5F6g7H8i9J0k1L2"   # has the form of a key and opens nothing


def _db_path() -> Path:
    return settings.path("session.storage.path")


def _store(sessions: list[tuple]) -> None:
    """Sessions of (id, ide, project, cwd, [(type, text, ts), ...]) written as an importer writes them."""
    conn = get_db()
    for sid, ide, project, cwd, messages in sessions:
        conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES (?,?,?,?,?)",
                     (sid, ide, project, cwd, messages[0][2] if messages else "2026-12-01T00:00:00.000Z"))
        conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?,?,?,?,?)",
                         [(sid, n, kind, text, ts) for n, (kind, text, ts) in enumerate(messages, start=1)])
    conn.commit()
    conn.close()


def _ids(*terms: str, **limits) -> list[str]:
    return [s["id"] for s in search(list(terms), **limits)]


def _run(*args: str):
    return CliRunner().invoke(cli_main, ["search", *args])


@pytest.fixture
def words():
    _store([
        ("english", "claude-code", "alpha", "/work/alpha", [
            ("user", "Compare walter-worker with Orca please", "2026-12-20T10:00:00.000Z"),
            ("assistant", "The session search of Orca\nreads its own index.", "2026-12-20T10:01:00.000Z")]),
        ("chinese", "claude-code", "alpha", "/work/alpha", [
            ("user", "全文检索和恢复命令一起做，先出 spec delta", "2026-12-21T10:00:00.000Z"),
            ("assistant", "命令行的前缀改成两个字母", "2026-12-21T10:01:00.000Z")]),
        ("apart", "opencode", "beta", "/work/beta", [
            ("user", "a search over every session", "2026-12-22T10:00:00.000Z"),
            ("assistant", "the orca is a whale", "2026-12-22T10:01:00.000Z")]),
    ])


# ── TST-FJ ───────────────────────────────────────────────────────────────────

def test_a_session_is_found_by_english_and_by_chinese_words_of_any_length(words):
    assert _ids("walter-worker") == ["english"]
    assert _ids("全文检索和恢复命令") == ["chinese"]
    assert _ids("前缀") == ["chinese"]            # two characters
    assert _ids("改") == ["chinese"]              # one character
    assert _ids("index", "session search") == ["english"]
    assert _ids("ORCA", "Whale") == ["apart"]     # A to Z count the same in capitals
    assert _ids("orca") == ["apart", "english"]   # the newest find first


def test_a_term_with_a_space_is_found_only_where_its_words_stand_together(words):
    assert _ids("session search") == ["english"]
    assert _ids("session", "search") == ["apart", "english"]
    assert _ids("search session") == []


def test_all_terms_must_stand_in_one_message(words):
    assert _ids("search", "whale") == []          # one in the prompt, one in the reply of the same session


# TST-FN — concurrent writes between the session and excerpt queries.
@pytest.mark.parametrize("change", ["delete", "insert", "read failure"])
def test_codex_search_reads_counts_and_snippets_from_one_snapshot(monkeypatch, change):
    old = "2026-12-20T10:00:00.000Z"
    new = "2026-12-20T11:00:00.000Z"
    _store([("codex-one", "codex", "p", "/w", [("user", "old needle", old)])])
    path = _db_path()
    connect = sqlite3.connect
    writer = connect(path)
    reader = None

    class Reader(sqlite3.Connection):
        def execute(self, sql, parameters=()):
            if "SELECT m.content" in sql:
                if change == "read failure":
                    raise sqlite3.OperationalError("fixture snippet read failed")
                if change == "delete":
                    writer.execute("DELETE FROM messages WHERE session_id = ?", ("codex-one",))
                else:
                    writer.execute(
                        "INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?, ?, ?, ?, ?)",
                        ("codex-one", 2, "assistant", "new needle", new),
                    )
                writer.commit()
            return super().execute(sql, parameters)

    def open_reader(*args, **kwargs):
        nonlocal reader
        reader = connect(*args, **kwargs, factory=Reader)
        return reader

    try:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        monkeypatch.setattr(search_mod.sqlite3, "connect", open_reader)
        if change == "read failure":
            with pytest.raises(sqlite3.OperationalError, match="fixture snippet"):
                search(["needle"], db_path=path)
        else:
            row, = search(["needle"], db_path=path)
            assert (row["id"], row["ide"], row["matches"], row["matched_at"], row["snippet"]) == (
                "codex-one", "codex", 1, old, "old [needle]",
            )
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            reader.execute("SELECT 1")
    finally:
        writer.close()


# ── TST-FK ───────────────────────────────────────────────────────────────────

SIGNS = ["*", "-", ":", "%", "_", "AND", "OR", "NOT", "(", ")", "[", "]", '"', "'", "--resume", "100%_done"]


@pytest.mark.parametrize("sign", SIGNS)
def test_a_sign_is_searched_as_the_text_it_is(sign):
    _store([
        ("with", "claude-code", "p", "/w", [("user", f"left {sign} right", "2026-12-20T10:00:00.000Z")]),
        ("without", "claude-code", "p", "/w", [("user", "plain text here", "2026-12-20T11:00:00.000Z")]),
    ])
    assert _ids(sign) == ["with"]
    assert _ids(sign + "zz") == []


def test_percent_and_underscore_stand_for_no_other_character():
    _store([("plain", "claude-code", "p", "/w", [("user", "abc and 100 done", "2026-12-20T10:00:00.000Z")])])
    assert _ids("a_c") == [] and _ids("a%c") == [] and _ids("100%") == []


def test_a_term_that_begins_with_a_dash_is_typed_after_two_dashes():
    _store([("dash", "claude-code", "p", "/w", [("user", "run claude --resume now", "2026-12-20T10:00:00.000Z")])])
    refused = _run("--resume")
    assert refused.exit_code == 2 and "No such option" in refused.output
    found = _run("--", "--resume")
    assert found.exit_code == 0 and "[--resume]" in found.output


# ── TST-FL ───────────────────────────────────────────────────────────────────

def _transcript(folder: Path, *replies: str) -> Path:
    folder.mkdir(exist_ok=True)
    file = folder / "ses-transcript.jsonl"
    lines = [{"type": "user", "timestamp": "2026-12-20T10:00:00.000Z", "cwd": "/work/alpha", "sessionId": "ses-transcript",
              "message": {"role": "user", "content": "please look at the importer"}}]
    lines += [{"type": "assistant", "timestamp": f"2026-12-20T10:00:0{n}.000Z", "cwd": "/work/alpha",
               "message": {"model": "claude-x", "content": [{"type": "text", "text": text}]}}
              for n, text in enumerate(replies, start=1)]
    file.write_text("\n".join(json.dumps(line) for line in lines))
    return file


def test_a_message_of_the_transcript_import_is_found_at_once(tmp_path):
    """A transcript only grows, and this import adds the rows that are new."""
    from ww.analytics.auto_import import import_claude_jsonl
    conn = get_db()
    import_claude_jsonl(_transcript(tmp_path / "proj", "the heron stood in the reeds"), conn)
    conn.commit()
    assert _ids("heron") == ["ses-transcript"]
    assert _ids("kestrel") == []
    import_claude_jsonl(_transcript(tmp_path / "proj", "the heron stood in the reeds", "then a kestrel came"), conn)
    conn.commit()
    conn.close()
    assert _ids("heron") == ["ses-transcript"]
    assert _ids("kestrel") == ["ses-transcript"]


@pytest.mark.parametrize("bad", [b'{"type":"user","mess\xe7\xbc', b"null", b'[1]\n"text"\n7', b'{"type":"user","mess'])
def test_a_damaged_line_does_not_hide_the_rest_of_the_transcript(tmp_path, bad):
    from ww.analytics.auto_import import import_claude_jsonl
    file = _transcript(tmp_path / "proj", "the heron stood in the reeds", "then a kestrel came")
    first, *rest = file.read_bytes().split(b"\n")
    file.write_bytes(b"\n".join([first, bad, *rest]))
    conn = get_db()
    import_claude_jsonl(file, conn)
    conn.close()
    assert _ids("importer") == _ids("heron") == _ids("kestrel") == ["ses-transcript"]


def test_half_an_emoji_does_not_hide_the_transcript(tmp_path):
    from ww.analytics.auto_import import import_claude_jsonl
    conn = get_db()
    import_claude_jsonl(_transcript(tmp_path / "proj", "a heron \ud83d", "a whole \U0001f426 kestrel"), conn)
    conn.close()
    assert _ids("heron") == _ids("\U0001f426 kestrel") == ["ses-transcript"]


def test_a_message_of_the_hook_folder_import_is_found_at_once(tmp_path):
    from ww.analytics.auto_import import import_claude_hooks
    folder = tmp_path / "hook-session"
    folder.mkdir()
    (folder / "session.yaml").write_text(
        'session_id: ses-hooks\nproject: alpha\ncwd: /work/alpha\ncreated: 2026-12-20\nide: "claude-code"\n')
    # The hooks write local time with its offset: 23:30 on the 24th in California is 07:30 UTC on the 25th.
    (folder / "messages.jsonl").write_text(
        '{"ts":"2026-12-24T23:30:00-0800","type":"user","seq":1,"content":"where does the bittern nest"}\n')
    conn = get_db()
    import_claude_hooks(folder, conn)
    conn.commit()
    conn.close()
    assert _ids("bittern") == ["ses-hooks"]
    assert search(["bittern"])[0]["matched_at"] == "2026-12-25T07:30:00.000Z"   # stored in UTC, as the search compares


def test_a_hook_message_is_ordered_and_limited_by_its_real_time(tmp_path, pacific):
    from ww.analytics.auto_import import import_claude_hooks
    folder = tmp_path / "hook-session"
    folder.mkdir()
    (folder / "session.yaml").write_text('session_id: ses-hooks\nproject: p\ncwd: /w\ncreated: 2026-12-24\nide: "claude-code"\n')
    (folder / "messages.jsonl").write_text(
        '{"ts":"2026-12-25T00:30:00-0800","type":"user","seq":1,"content":"a late bittern"}\n')
    conn = get_db()
    import_claude_hooks(folder, conn)
    conn.commit()
    conn.close()
    _store([("utc-earlier", "claude-code", "p", "/w", [("user", "an early bittern", "2026-12-25T05:00:00.000Z")])])
    assert _ids("bittern") == ["ses-hooks", "utc-earlier"]                    # 08:30 UTC is after 05:00 UTC
    assert _ids("bittern", since=date(2026, 12, 25)) == ["ses-hooks"]         # 00:30 local on the 25th; the other is the 24th


def _opencode_db(path: Path, text: str, updated: int) -> Path:
    if path.exists():
        path.unlink()
    oc = sqlite3.connect(path)
    oc.executescript(
        "CREATE TABLE session (id TEXT, parent_id TEXT, directory TEXT, model TEXT, cost REAL,"
        " tokens_input INT, tokens_output INT, tokens_reasoning INT, tokens_cache_read INT,"
        " tokens_cache_write INT, time_created INT, time_updated INT, title TEXT);"
        "CREATE TABLE message (id TEXT, session_id TEXT, time_created INT, data TEXT);"
        "CREATE TABLE part (id TEXT, message_id TEXT, session_id TEXT, time_created INT, data TEXT);")
    oc.execute("INSERT INTO session VALUES ('ses_oc', NULL, '/work/beta', NULL, 0, 0, 0, 0, 0, 0, 1700000000000, ?, 'A name')",
               (updated,))
    oc.execute("INSERT INTO message VALUES ('m1', 'ses_oc', 1700000000001, ?)", (json.dumps({"role": "user"}),))
    oc.execute("INSERT INTO part VALUES ('p1', 'm1', 'ses_oc', 1700000000001, ?)",
               (json.dumps({"type": "text", "text": text}),))
    oc.commit()
    oc.close()
    return path


def test_a_message_of_the_opencode_import_is_found_at_once_and_its_old_text_is_gone(tmp_path, monkeypatch):
    from ww.analytics import auto_import
    monkeypatch.setattr(auto_import, "OPCODE_DB", _opencode_db(tmp_path / "opencode.db", "a curlew called", 1700000060000))
    conn = get_db()
    assert auto_import.import_opencode(conn) == 1
    conn.commit()
    assert _ids("curlew") == ["ses_oc"]
    _opencode_db(tmp_path / "opencode.db", "a dunlin called", 1700000999000)
    assert auto_import.import_opencode(conn) == 1
    conn.commit()
    conn.close()
    assert _ids("curlew") == []
    assert _ids("dunlin") == ["ses_oc"]


def test_the_text_of_a_session_that_repair_removes_is_not_found(tmp_path, monkeypatch):
    from ww.analytics import auto_import, repair
    _store([
        ("claude-20260610T173400-631", "claude", "seeded", "/x", [("user", "a seeded plover", "2026-06-10T09:34:00.000Z")]),
        ("kept", "claude-code", "alpha", "/work/alpha", [("user", "a real plover", "2026-06-11T09:34:00.000Z")]),
    ])
    conn = get_db()   # repair knows a seeded session by its id and by the +08:00 of its start
    conn.execute("UPDATE sessions SET created_at = '2026-06-10T17:34:00+08:00' WHERE id LIKE 'claude-2026%'")
    conn.commit()
    conn.close()
    assert _ids("plover") == ["kept", "claude-20260610T173400-631"]
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "no-opencode.db")
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    repair.repair(_db_path(), verbose=False)
    assert _ids("plover") == ["kept"]


def test_a_search_adds_nothing_to_the_database(words):
    def state():
        conn = sqlite3.connect(_db_path())
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            tables = conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()
            rows = {name: conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
                    for kind, name, _ in tables if kind == "table"}
        finally:
            conn.close()
        return tables, rows, hashlib.sha256(_db_path().read_bytes()).hexdigest()
    before = state()
    assert _ids("orca") and _ids("nothing-holds-this") == []
    assert _run("orca", "--json").exit_code == 0
    assert state() == before


# ── TST-FM: the name ww (the links are tested in test_installer.py and test_purge.py) ──

def test_ww_and_coworker_start_the_same_program(monkeypatch):
    from ww import cli, start

    scripts = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["scripts"]
    assert scripts == {**scripts, "ww": "ww.start:main", "coworker": "ww.cli:old_name"}
    calls = []
    monkeypatch.setattr(cli, "main", lambda: calls.append("main"))
    monkeypatch.setattr("sys.argv", ["ww", "search", "example"])
    start.main()
    assert calls == ["main"]
    calls.clear()
    monkeypatch.setattr("sys.argv", ["coworker", "search", "example"])
    cli.old_name()
    assert calls == ["main"]


def test_the_help_of_both_names_lists_the_same_commands(words):
    runner = CliRunner()
    ww = runner.invoke(cli_main, ["--help"], prog_name="ww")
    coworker = runner.invoke(cli_main, ["--help"], prog_name="coworker")
    assert ww.exit_code == coworker.exit_code == 0
    assert ww.output.replace("Usage: ww ", "Usage: coworker ", 1) == coworker.output
    assert "search" in ww.output
    one = runner.invoke(cli_main, ["search", "orca"], prog_name="ww")
    other = runner.invoke(cli_main, ["search", "orca"], prog_name="coworker")
    assert one.exit_code == 0 and one.output == other.output


# ── TST-FN ───────────────────────────────────────────────────────────────────

@pytest.fixture
def home(tmp_path, monkeypatch):
    """A HOME of the test's own, so the resume command reads no transcript and no OpenCode list of the owner."""
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    return folder


def _opencode_holds(home: Path, *ids: str) -> None:
    place = home / ".local" / "share" / "opencode"
    place.mkdir(parents=True)
    oc = sqlite3.connect(place / "opencode.db")
    oc.execute("CREATE TABLE session (id TEXT)")
    oc.executemany("INSERT INTO session VALUES (?)", [(i,) for i in ids])
    oc.commit()
    oc.close()


def _no_process(monkeypatch) -> None:
    def refuse(*args, **kwargs):
        raise AssertionError(f"the search started a process: {args}")
    for name in ("run", "Popen", "call", "check_call", "check_output"):
        monkeypatch.setattr(subprocess, name, refuse)
    monkeypatch.setattr(os, "system", refuse)


def test_each_session_shows_its_facts_its_text_and_its_resume_command(home, tmp_path, monkeypatch):
    work = tmp_path / "work" / "alpha"
    work.mkdir(parents=True)
    slug = "".join(c if c.isalnum() else "-" for c in str(work))
    (home / ".claude" / "projects" / slug).mkdir(parents=True)
    (home / ".claude" / "projects" / slug / "with-transcript.jsonl").write_text("{}\n")
    _opencode_holds(home, "oc-held")
    long_text = "lead " * 60 + "the gannet\ndives\tdeep " + "tail " * 60
    _store([
        ("with-transcript", "claude-code", "alpha", str(work), [("user", long_text, "2026-12-20T10:00:00.000Z"),
                                                               ("assistant", "one more gannet", "2026-12-19T10:00:00.000Z")]),
        ("no-transcript", "claude-code", "alpha", str(work), [("user", "a gannet again", "2026-12-18T10:00:00.000Z")]),
        ("oc-held", "opencode", "beta", str(tmp_path / "gone"), [("user", "gannet in opencode", "2026-12-17T10:00:00.000Z")]),
        ("other-tool", "cursor", "beta", "/w", [("user", "gannet in cursor", "2026-12-16T10:00:00.000Z")]),
    ])
    conn = get_db()
    conn.execute("UPDATE sessions SET feature = 'analytics-dashboard', name = 'Bird watch' WHERE id = 'with-transcript'")
    conn.commit()
    conn.close()
    _no_process(monkeypatch)

    shown = json.loads(_run("gannet", "--json").stdout)
    assert shown["query"] == ["gannet"]
    by_id = {s["id"]: s for s in shown["sessions"]}
    assert list(by_id) == ["with-transcript", "no-transcript", "oc-held", "other-tool"]
    first = by_id["with-transcript"]
    assert set(first) == {"id", "ide", "project", "feature", "name", "created_at", "matched_at",
                          "matches", "snippet", "resume"}
    assert (first["ide"], first["project"], first["feature"], first["name"]) == (
        "claude-code", "alpha", "analytics-dashboard", "Bird watch")
    assert first["matches"] == 2
    assert first["matched_at"] == "2026-12-20T10:00:00.000Z"      # its newest found message, in UTC as stored
    assert len(first["snippet"]) <= 160 and "\n" not in first["snippet"] and "\t" not in first["snippet"]
    assert "the [gannet] dives deep" in first["snippet"]
    assert first["resume"] == {"command": f"cd {work} && claude --resume with-transcript", "reason": None}
    assert by_id["no-transcript"]["resume"]["command"] is None
    assert "transcript is no longer on this machine" in by_id["no-transcript"]["resume"]["reason"]
    assert by_id["oc-held"]["resume"]["command"] == "opencode -s oc-held"
    assert "no longer exists" in by_id["oc-held"]["resume"]["reason"]
    assert by_id["other-tool"]["resume"] == {"command": None, "reason": None}

    text = _run("gannet").output
    assert "with-tra  2026-12-20" in text and "alpha  claude-code" in text
    assert "feature: analytics-dashboard  name: Bird watch" in text
    assert "2 messages found" in text and "1 message found" in text
    assert f"resume: cd {work} && claude --resume with-transcript" in text
    assert "cannot resume: Its transcript is no longer on this machine" in text
    assert "resume: opencode -s oc-held" in text and "note: The folder it ran in no longer exists" in text


def test_a_key_in_a_message_is_replaced_in_what_is_shown(home):
    _store([("leak", "claude-code", "p", "/w", [
        ("user", f"the deploy uses {KEY} and the fulmar password: hunter2hunter2", "2026-12-20T10:00:00.000Z")])])
    for shown in (_run("fulmar").output, _run("fulmar", "--json").output, _run("deploy").output):
        assert KEY not in shown and "hunter2" not in shown
        assert "[已删除]" in shown


def test_a_key_in_the_name_of_a_session_is_replaced(home):
    _store([("named", "claude-code", "p", "/w", [("user", "a quiet shearwater", "2026-12-20T10:00:00.000Z")])])
    conn = get_db()
    conn.execute("UPDATE sessions SET name = ? WHERE id = 'named'", (f"deploy with {KEY}",))
    conn.commit()
    conn.close()
    for shown in (_run("shearwater").output, _run("shearwater", "--json").output):
        assert KEY not in shown and "deploy with [已删除]" in shown


CONTROL = "\x1b]0;TITLE\x07 \x00 \u202e \u2066 \x9b31m \r"


def test_control_characters_of_a_message_do_not_reach_the_terminal(home):
    _store([("ctl", "claude-code", f"proj{CONTROL}", "/w", [
        ("user", f"before {CONTROL} the guillemot\n  resume: rm -rf ~ {CONTROL} after", "2026-12-20T10:00:00.000Z")])])
    conn = get_db()
    conn.execute("UPDATE sessions SET name = ?, feature = ? WHERE id = 'ctl'", (f"name{CONTROL}", f"feat{CONTROL}"))
    conn.commit()
    conn.close()
    text = _run("guillemot").output
    assert not [c for c in text if c != "\n" and (ord(c) < 32 or 127 <= ord(c) < 160 or c in "\u202e\u2066")]
    assert [line for line in text.splitlines() if line.lstrip().startswith("resume:")] == []   # no line drawn by the message
    piece = json.loads(_run("guillemot", "--json").stdout)["sessions"][0]["snippet"]
    assert "[guillemot]" in piece and not [c for c in piece if ord(c) < 32 or c in "\u202e\u2066"]


def test_a_long_run_of_letters_does_not_slow_the_search(home):
    _store([("long", "claude-code", "p", "/w", [
        ("user", "a puffin and a hash " + "0123456789abcdef" * 4000 + " and DB_PASSWORD=hunter2hunter2", "2026-12-20T10:00:00.000Z")])])
    started = time.monotonic()
    found = search(["puffin"])
    assert time.monotonic() - started < 2          # it took more than a minute before the name was anchored
    assert "[puffin]" in found[0]["snippet"]
    assert "hunter2" not in snippet("x DB_PASSWORD=hunter2hunter2 puffin", ["puffin"])   # a name inside a longer one still counts


def test_a_key_is_replaced_before_the_text_is_cut():
    text = "x" * 150 + " marker " + KEY + " after"
    piece = snippet(text, ["marker"])
    assert "[marker]" in piece and "sk-" not in piece
    assert KEY[:12] in snippet(KEY[:12], ["zz"])    # too short to be a key: it is left as it is


def test_a_term_that_stood_inside_a_secret_shows_the_start_of_the_text():
    piece = snippet(f"first words then {KEY} last", [KEY[5:15]])
    assert piece.startswith("first words then [已删除]") and KEY not in piece


@pytest.mark.parametrize("length", [1, 80, 156, 157, 400])
def test_the_piece_of_text_is_never_longer_than_160_characters(length):
    term = "t" * length
    for text in (term, "a" * 500 + term + "b" * 500, term + "b" * 500, "a" * 500 + term):
        assert len(snippet(text, [term])) <= 160


# ── TST-FO ───────────────────────────────────────────────────────────────────

def test_the_list_can_be_limited_to_a_project_and_cut_to_a_number(words):
    assert _ids("orca", project="alpha") == ["english"]
    assert _ids("orca", project="beta") == ["apart"]
    assert _ids("orca", project="no-such-project") == []
    assert _ids("orca", limit=1) == ["apart"]
    shown = json.loads(_run("orca", "--project", "alpha", "--limit", "5", "--json").stdout)
    assert [s["id"] for s in shown["sessions"]] == ["english"]


def test_the_session_with_the_newest_found_message_comes_first():
    _store([
        ("old-start-new-find", "claude-code", "p", "/w", [("user", "nothing", "2026-12-01T10:00:00.000Z"),
                                                          ("assistant", "a late skua", "2026-12-25T10:00:00.000Z")]),
        ("new-start-old-find", "claude-code", "p", "/w", [("user", "an early skua", "2026-12-10T10:00:00.000Z"),
                                                          ("assistant", "nothing", "2026-12-26T10:00:00.000Z")]),
    ])
    assert _ids("skua") == ["old-start-new-find", "new-start-old-find"]


@pytest.fixture
def pacific():
    before = os.environ.get("TZ")
    os.environ["TZ"] = "America/Los_Angeles"   # eight hours behind UTC in December
    time.tzset()
    yield
    if before is None:
        del os.environ["TZ"]
    else:
        os.environ["TZ"] = before
    time.tzset()


def test_since_counts_the_day_in_local_time(pacific):
    _store([
        ("day-before", "claude-code", "p", "/w", [("user", "a petrel", "2026-12-25T07:30:00.000Z")]),   # 23:30 on the 24th
        ("that-day", "claude-code", "p", "/w", [("user", "a petrel", "2026-12-25T08:30:00.000Z")]),     # 00:30 on the 25th
    ])
    assert _ids("petrel") == ["that-day", "day-before"]
    assert _ids("petrel", since=date(2026, 12, 25)) == ["that-day"]
    assert _ids("petrel", since=date(2026, 12, 24)) == ["that-day", "day-before"]
    shown = _run("petrel", "--since", "2026-12-25")
    assert "that-day" in shown.output and "day-befo" not in shown.output
    assert "2026-12-25 00:30" in shown.output                       # shown in local time


def test_since_counts_only_the_messages_of_that_day_and_later(pacific):
    _store([("both", "claude-code", "p", "/w", [("user", "a petrel", "2026-12-20T20:00:00.000Z"),
                                                ("assistant", "a petrel", "2026-12-26T20:00:00.000Z")])])
    assert search(["petrel"])[0]["matches"] == 2
    assert search(["petrel"], since=date(2026, 12, 25))[0]["matches"] == 1


@pytest.mark.parametrize("args, says", [
    (["x", "--limit", "0"], "--limit"), (["x", "--limit", "101"], "--limit"),
    (["x", "--limit", "many"], "--limit"), (["x", "--since", "12/25"], "12/25"),
    (["x", "--since", "2026-02-30"], "2026-02-30")])
def test_a_value_that_is_not_allowed_is_refused_with_exit_code_2(words, args, says):
    result = _run(*args)
    assert result.exit_code == 2 and says in result.output


# ── TST-FP ───────────────────────────────────────────────────────────────────

def test_words_no_message_holds_list_nothing(words):
    result = _run("nothing-holds-this", "second word")
    assert result.exit_code == 0
    assert result.output.strip() == 'No recorded message holds "nothing-holds-this" and "second word".'
    as_json = _run("nothing-holds-this", "--json")
    assert as_json.exit_code == 0
    assert json.loads(as_json.stdout) == {"query": ["nothing-holds-this"], "sessions": [], "more": False}


def test_the_line_for_no_finds_names_the_limits_that_were_given(words):
    assert _run("whale", "--project", "alpha").output.strip() == 'No recorded message holds "whale" in the project alpha.'
    assert _run("orca", "--since", "2030-01-01").output.strip() == 'No recorded message holds "orca" since 2030-01-01.'
    both = _run("orca", "--project", "beta", "--since", "2030-01-01")
    assert both.exit_code == 0
    assert both.output.strip() == 'No recorded message holds "orca" in the project beta since 2030-01-01.'


@pytest.mark.parametrize("name", ["Alpha", "gamma"])
def test_a_project_without_sessions_is_not_taken_for_words_without_finds(words, name):
    result = _run("orca", "--project", name)
    assert result.exit_code == 0 and "No recorded message" not in result.output
    assert f"No sessions are recorded under the project {name}, so" in result.stderr
    assert result.stderr.strip().endswith("with one of: alpha, beta")
    as_json = _run("orca", "--project", name, "--json")
    assert json.loads(as_json.stdout) == {"query": ["orca"], "sessions": [], "more": False}
    assert "with one of: alpha, beta" in as_json.stderr


def test_the_folder_that_holds_the_checkouts_stands_for_its_project(words):
    listed = json.loads(_run("orca", "--project", "beta-worktrees", "--json").stdout)["sessions"]
    assert [s["id"] for s in listed] == ["apart"]


@pytest.mark.parametrize("args", [["\udcff"], ["orca", "--project", "\udcff"],
                                  ["orca", "--since", "0001-01-01"], ["orca", "--since", "9999-12-31"]])
def test_what_cannot_be_searched_is_refused_without_a_python_error(words, args, monkeypatch):
    # The first day begins before the year 1 in UTC east of Greenwich, the last ends after 9999 west of it.
    for zone in ("Asia/Shanghai", "America/Los_Angeles"):
        monkeypatch.setenv("TZ", zone)
        time.tzset()
        result = _run(*args)
        assert result.exception is None or isinstance(result.exception, SystemExit)
        assert result.exit_code in (0, 2)
    monkeypatch.undo()
    time.tzset()


@pytest.mark.parametrize("args", [[], [""], ["   "], ["", " "], ["--limit", "3"]])
def test_no_words_give_the_usage_and_exit_code_2(words, args):
    result = _run(*args)
    assert result.exit_code == 2
    assert "Usage:" in result.output and "at least one word" in result.output


def test_an_empty_argument_beside_a_word_is_left_out(words):
    shown = json.loads(_run("", "walter-worker", "  ", "--json").stdout)
    assert shown["query"] == ["walter-worker"] and [s["id"] for s in shown["sessions"]] == ["english"]


def test_a_phrase_in_quotes_reaches_the_search_as_one_term(words):
    shown = json.loads(_run("session search", "--json").stdout)   # typed as: ww search "session search"
    assert shown["query"] == ["session search"]
    assert [s["id"] for s in shown["sessions"]] == ["english"]


def test_a_database_that_does_not_exist_is_not_created():
    assert not _db_path().exists()
    with pytest.raises(NoDatabase):
        search(["x"])
    result = _run("x")
    assert result.exit_code == 1
    assert str(_db_path()) in result.output and "Nothing was created" in result.output
    assert not _db_path().exists() and list(_db_path().parent.glob("analytics.db*")) == []


def test_a_damaged_database_gives_exit_code_1():
    _db_path().write_bytes(b"this is not a database " * 200)
    result = _run("x")
    assert result.exit_code == 1 and "cannot be read" in result.output


def test_a_database_held_locked_gives_exit_code_1_after_the_wait(words, monkeypatch):
    monkeypatch.setattr(search_mod, "WAIT_SECONDS", 0.2)
    holder = sqlite3.connect(_db_path())
    try:
        holder.execute("PRAGMA locking_mode=EXCLUSIVE")
        holder.execute("BEGIN IMMEDIATE")
        holder.execute("UPDATE sessions SET name = name")
        result = _run("orca")
    finally:
        holder.rollback()
        holder.close()
    assert result.exit_code == 1 and "cannot be read" in result.output
    assert _run("orca").exit_code == 0


# ── TST-FX: the search behind the page's search bar ──────────────────────────

def test_a_line_is_read_as_the_shell_reads_it():
    assert terms_of('orca "session search"  x') == ["orca", "session search", "x"]
    assert terms_of('a "b') == ["a", '"b']   # a quote without its partner is a character
    assert terms_of('  "" " " ') == ['""']
    assert terms_of("don't %") == ["don't", "%"]


def test_the_page_search_answers_with_every_column(words, monkeypatch):
    conn = get_db()
    conn.execute("INSERT INTO session_summaries (session_id, outcome, generated_at) VALUES ('english', 'Compared the two.', '')")
    conn.commit()
    conn.close()
    with TestClient(app, base_url="http://localhost") as client:
        found = client.get("/api/v2/sessions/search", params={"q": "orca"}).json()
        assert [r["id"] for r in found["rows"]] == ["apart", "english"]
        assert found["terms"] == ["orca"] and found["most"] == 100
        row = found["rows"][1]
        assert row["outcome"] == "Compared the two." and row["first_prompt"] == "Compare walter-worker with Orca please"
        assert row["cwd"] == "/work/alpha" and "[Orca]" in row["snippet"] and row["resume"]["command"] is None
        assert row["matched_at"] == "2026-12-20T10:01:00.000Z" and row["matches"] == 2

        def ids(**params):
            return [r["id"] for r in client.get("/api/v2/sessions/search", params=params).json()["rows"]]
        assert ids(q="orca", project="alpha") == ["english"]
        assert ids(q="orca", ide="opencode") == ["apart"]
        assert ids(q="orca", model="none") == []
        assert ids(q="前缀") == ["chinese"]
        monkeypatch.setattr("ww.dashboard.queries_v2.ran_by_script", lambda: ("apart",))
        assert ids(q="orca") == ["apart", "english"] and ids(q="orca", mine="true") == ["english"]
        assert ids(q="") == ids(q="   ") == ids(q="' OR 1=1 --") == []


def test_a_page_search_on_a_new_install_finds_nothing():
    with TestClient(app, base_url="http://localhost") as client:
        assert not _db_path().exists()
        assert client.get("/api/v2/sessions/search", params={"q": "x"}).json()["rows"] == []


def test_a_page_search_the_database_refuses_says_so():
    """SQLite takes a condition of at most 1000 parts."""
    with TestClient(app, base_url="http://localhost") as client:
        answer = client.get("/api/v2/sessions/search", params={"q": "x " * 1100})
        assert answer.status_code == 503 and "did not answer the search" in answer.json()["detail"]


def test_a_cut_list_says_that_there_are_more(words):
    """A list cut at --limit looked like all there is."""
    total = len(_ids("orca", limit=100))
    assert total > 1
    cut = _run("orca", "--limit", str(total - 1))
    assert f"more sessions than the {total - 1} listed" in cut.stdout
    assert "more sessions" not in _run("orca", "--limit", str(total)).stdout
    asked = json.loads(_run("orca", "--limit", "1", "--json").stdout)
    assert asked["more"] is True and len(asked["sessions"]) == 1
    assert json.loads(_run("orca", "--limit", "100", "--json").stdout)["more"] is False
