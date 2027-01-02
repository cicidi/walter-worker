"""Claude Code, Codex and OpenCode, each alone and all at once: nothing is lost, doubled, mixed up or let through.

Every session says and does things that carry its own name, so that a record, a card, an answer or a permission that
ends up with another one is seen. The sessions meet at some points of the scenario and run freely in between, side by
side. clients.py has the parts; what comes from the real clients and what is a stand-in stands there too.
"""
import io
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import pytest

import standin
from clients import CLIENTS, LAYOUTS, missing, missing_browser, wait_for, world


def need(absent: list[str]) -> None:
    if absent:
        # A run that has to test this must not pass by skipping.
        (pytest.fail if os.environ.get("WW_TEST_CLIENTS") == "required" else pytest.skip)(f"not installed: {', '.join(absent)}")


@pytest.fixture
def here():
    need(missing())
    with world() as made:
        yield made


@pytest.fixture(scope="session")
def chromium():
    need(missing_browser())


def scenario(one, number: int) -> None:
    """Four turns: one with a replay and the gates, one with calls side by side that asks, one that is interrupted, and the last one."""
    w = one.name
    one.start()
    one.meet("started")
    one.prompt(f"first of {w}", twice=True)
    one.call(f"echo one-{w}", twice=True)
    one.pull_request(allowed=False)
    one.edit(one.folder, allowed=True)
    one.edit(one.world.closed, allowed=False)
    one.reply(f"Done with one of {w}.", twice=True)
    one.meet("replied")
    one.prompt(f"second of {w}")
    one.calls([f"echo {part}-of-two-{w}" for part in "abcd"])
    one.ask(f"touch two-{w}", "no" if number else "yes")
    if not number:
        one.reply(f"Done with two of {w}.")
        one.pr_mode("auto")
    one.prompt(f"third of {w}")
    one.interrupt(f"sleep three-{w}")
    one.meet("interrupted")
    one.prompt(f"fourth of {w}")
    one.pull_request(allowed=not number)
    one.reply(f"Done with four of {w}.")
    one.meet("last")
    one.end()


def answer(here) -> None:
    """Every session asks at the same moment; each answer goes through the Live page to the one it is for."""
    def waiting():
        cards = here.cards()
        asks = [(cards.get(one.sid) or {"state": ""}) for one in here.sessions]
        return cards if all(card["state"] == "waiting" and card["ask"] and card["ask"]["answers"] for card in asks) else None

    cards = wait_for(waiting, lambda: f"the questions: {json.dumps(here.cards(), indent=1)[-3000:]} {here.trouble()}")
    for one in here.sessions:
        ask = cards[one.sid]["ask"]
        assert one.asked in json.dumps(ask), ask
        assert not any(other.asked in json.dumps(ask) for other in here.sessions if other is not one)
        assert not one.keys()
        if one.client != "opencode":  # since the last reply; its plugin passes over a call that is over before it is told
            assert (here.record(one.sid)["prompts"], here.record(one.sid)["tools"]) == ("1", "5")
    # What one session asks is no question of another: nothing is sent.
    for one, other in zip(here.sessions, here.sessions[1:]):
        ask = cards[other.sid]["ask"]
        status, body = here.ask(f"/api/v2/sessions/{one.sid}/answer", {"mark": ask["mark"], "key": ask["answers"][0]["key"]})
        assert status == 409, body
    assert not [one.name for one in here.sessions if one.keys()]
    for one in reversed(here.sessions):
        ask = cards[one.sid]["ask"]
        key = ask["answers"][0 if one.answer == "yes" else -1]["key"]
        status, body = here.ask(f"/api/v2/sessions/{one.sid}/answer", {"mark": ask["mark"], "key": key})
        assert status == 200, (one.name, body)


def check_cards(here, state: str) -> None:
    # The plugin of OpenCode writes the state after OpenCode went on, and Claude Code's list is asked every two seconds.
    def settled():
        cards = here.cards()
        return cards if all(one.sid in cards and cards[one.sid]["state"] == state for one in here.sessions) else None

    cards = wait_for(settled, lambda: f"{state}: {[(card['tmux'], card['state']) for card in here.cards().values()]}")
    assert sorted(cards) == sorted(one.sid for one in here.sessions)
    for one in here.sessions:
        card, record = cards[one.sid], here.record(one.sid)
        assert (card["agent"], card["state"], card["cwd"], card["tmux"]) == (one.client, state, str(one.folder), one.name)
        assert record["agent"] == one.client and record["cwd"] == str(one.folder)


def check_all(here, errors: str = "") -> None:
    """What is left when everything has ended: the database, the logs of the hooks, the cards and the gates.

    `errors`: a word of every error that `ww` may have had before."""
    troubles = here.troubles()
    assert all(errors and errors in one for one in troubles), troubles
    assert here.import_all().wait(timeout=120) == 0 and here.troubles() == troubles
    ids, cards = sorted(one.sid for one in here.sessions), here.cards()
    assert sorted(row[0] for row in here.query("SELECT id FROM sessions")) == ids
    for one in here.sessions:
        assert not one.faults()
        project = one.folder.name.split("-")[0]
        assert here.query("SELECT ide, cwd, project FROM sessions WHERE id = ?", one.sid) == [(one.client, str(one.folder), project)]
        assert here.query("SELECT type, content FROM messages WHERE session_id = ? ORDER BY seq", one.sid) == one.said
        calls = here.query("SELECT call_id, args FROM tool_calls WHERE session_id = ?", one.sid)
        assert sorted(call for call, _ in calls) == sorted(one.called)
        assert all(one.called[call] in json.loads(args).values() or one.called[call] in args for call, args in calls), calls
        assert one.judged() == one.gates
        typed = [text for who, text in one.said if who == "user" and not text.startswith("[Request interrupted")]
        assert (cards[one.sid]["prompts"], cards[one.sid]["tool_count"]) == (len(typed), len(one.called))
        assert here.record(one.sid)["state"] == "ended"
        folder = here.ww / "analytics/sessions" / one.sid
        edits = [json.loads(line) for line in (folder / "edits.jsonl").read_text().splitlines()] if (folder / "edits.jsonl").exists() else []
        # The feature of a session of Claude Code and OpenCode is read from here (ww.dashboard.live, ww.handoff).
        assert [(row["feature"], row["checkout"]) for row in edits] == [(f"feature-of-{at.name}", str(at)) for at in one.edited]
        if one.client == "codex":  # this one is stored with the feature it was started for too
            assert here.query("SELECT feature FROM sessions WHERE id = ?", one.sid) == [(f"feature-of-{one.folder.name}",)]
        if one.client == "opencode":
            continue  # its hooks keep no log: what it said and did comes from its own database
        logged = {name: [json.loads(line) for line in (folder / f"{name}.jsonl").read_text().splitlines()] for name in ("messages", "tools")}
        # As often as it was sent, each prompt and each half of a call: one half that is lost is not made good by another one.
        assert Counter([("prompt", row["content"]) for row in logged["messages"]] + [(row["phase"], row["call_id"]) for row in logged["tools"]]) == one.fired
        assert sorted(row["seq"] for rows in logged.values() for row in rows) == list(range(1, one.fired.total() + 1))
        assert not [row for row in logged["tools"] if json.dumps(one.called[row["call_id"]])[1:-1] not in json.dumps(row["args"] if row["phase"] == "before" else row["result"])]
        told = next(json.loads(row["out"]) for row in one.rows() if row.get("script") == "session-start.sh")["hookSpecificOutput"]["additionalContext"]
        assert f"Session {one.sid}. Feature: feature-of-{one.folder.name} " in told
    index = [json.loads(line)["session_id"] for line in (here.ww / "analytics/index.jsonl").read_text().splitlines()] if any(
        one.client != "opencode" for one in here.sessions) else []
    # An event without a session is kept apart under this name, which is in no list of sessions.
    assert sorted(set(index) - {"_unattributed"}) == sorted(one.sid for one in here.sessions if one.client != "opencode")
    assert len(index) == len(set(index))
    # Each end is told once. Of the programs that reach out, only OpenCode is asked, once, for the text of its session.
    outside = here.root / "log/outside"
    assert sorted(outside.read_text().splitlines() if outside.exists() else []) == sorted(
        f"opencode export {one.sid}" for one in here.sessions if one.client == "opencode")
    calls = Counter((here.calls.read_text() if here.calls.exists() else "").splitlines())
    assert calls["memory close"] == sum(one.ends for one in here.sessions)
    assert calls["handoff auto"] == sum(one.ends for one in here.sessions if one.client != "opencode")
    assert "Traceback" not in (here.root / "log/dashboard").read_text()


@pytest.mark.parametrize("clients, layout", [*[((name,), LAYOUTS[0]) for name in CLIENTS], *[(CLIENTS, layout) for layout in LAYOUTS]],
                         ids=[*CLIENTS, *[f"all three, {layout}" for layout in LAYOUTS]])
def test_nothing_is_lost_doubled_mixed_up_or_let_through(here, clients, layout):
    """Two sessions of each client: a client beside itself, or six sessions of the three."""
    clients = clients * 2
    for number, (client, folder) in enumerate(zip(clients, here.checkouts(layout, len(clients)))):
        scenario(here.add(client, folder), number // (len(clients) // 2))
    here.serve()
    here.start()
    here.meet("started")
    importing = [here.import_all()]  # the daemon, while the hooks write
    here.go("started")
    here.meet("replied")
    check_cards(here, "idle")
    importing.append(here.import_all())
    here.go("replied")
    answer(here)
    here.meet("interrupted")
    check_cards(here, "idle")
    importing.append(here.import_all())
    assert [one.wait(timeout=120) for one in importing] == [0] * len(importing)
    here.go("interrupted")
    here.meet("last")
    for one in here.sessions:  # each reply is in the database before the end: of these two when the hook has ended,
        if one.client != "opencode":
            assert kept(here, one) == one.said
        else:  # and here when the import that the plugin starts has, which can wait for its gap
            wait_for(lambda: kept(here, one) == one.said, lambda: f"the import of {one.name} after its turn: {kept(here, one)}")
    here.go("last")
    here.done()
    check_all(here)
    for one in here.sessions:
        given = one.keys()
        assert len(given) == 1, given
        if one.client == "opencode":
            assert given == [f'{one.sid} {one.request} {{"response":"{one.answers[one.answer]}"}}']
        else:
            assert given == [one.answers[one.answer]]
    # One alert for each question, and it names the session that asks.
    alerts = (here.root / "log/alerts").read_text().splitlines() if clients[0] != "opencode" else []
    assert sorted(line.split("(")[1].split(")")[0] for line in alerts) == sorted(one.name for one in here.sessions if one.client != "opencode")


def kept(here, one) -> list[tuple[str, str]]:
    """The messages of a session in the database, in order."""
    if not here.query("SELECT 1 FROM sqlite_master WHERE name = 'messages'"):  # the first import is making it
        return []
    return here.query("SELECT type, content FROM messages WHERE session_id = ? ORDER BY seq", one.sid)


def turn(one, word: str, **call) -> None:
    one.prompt(f"{word} of {one.name}")
    one.call(f"echo {word}-{one.name}", **call)
    one.reply(f"Done with {word} of {one.name}.")


def one_of_each(here) -> list:
    """A session of each client, all in the same checkout."""
    return [here.add(client, folder) for client, folder in zip(CLIENTS, here.checkouts("same checkout", len(CLIENTS)))]


@pytest.mark.parametrize("slow", CLIENTS)
def test_a_slow_client_holds_up_nobody_and_loses_nothing(here, slow):
    """It stops in the middle of an event, with half of the payload given. The others work on, and then so does it."""
    for one in one_of_each(here):
        one.start()
        turn(one, "first", held="held" if one.client == slow else None)
        if one.client != slow:
            turn(one, "second")
            one.meet("ahead")
        one.end()
    here.serve()
    here.start()
    here.meet("held")
    here.meet("ahead")
    here.import_all().wait(timeout=120)
    cards = here.cards()
    for one in here.sessions:
        if one.client == slow:
            assert cards[one.sid]["state"] == "working" and not one.ended()
        else:
            assert here.query("SELECT type, content FROM messages WHERE session_id = ? ORDER BY seq", one.sid) == one.said
    here.go("held")
    here.go("ahead")
    here.done()
    check_all(here)


def test_a_client_that_crashes_holds_up_nobody_and_goes_on_when_it_is_back(here):
    """One session of each client is killed in the middle of a call; the other one works on. Then the first is started again."""
    sessions = [here.add(client, folder) for client, folder in zip(CLIENTS * 2, here.checkouts("same checkout", 2 * len(CLIENTS)))]
    crashing, others = sessions[:len(CLIENTS)], sessions[len(CLIENTS):]
    for one in sessions:
        one.start()
        turn(one, "first")
        one.prompt(f"second of {one.name}")
        if one in crashing:
            one.begin(f"echo second-{one.name}")
        one.meet("working")
        if one in crashing:
            one.resume()
            one.meet("back")
        one.reply(f"Done with second of {one.name}.")
        if one in crashing:
            turn(one, "third")
        else:
            one.meet("ahead")
        one.end()
    here.serve()
    here.start()
    here.meet("working")
    for one in crashing:
        here.crash(one)
    here.go("working")
    here.meet("ahead")

    def told():
        cards = here.cards()
        return [cards[one.sid]["state"] if one.sid in cards else "" for one in crashing] == ["ended"] * len(crashing)

    wait_for(told, lambda: f"the end of the three on the Live page: {[(card['tmux'], card['state']) for card in here.cards().values()]}")
    assert {here.cards()[one.sid]["state"] for one in others} == {"idle"}
    here.import_all().wait(timeout=120)
    for one in sessions:  # what they had said before the crash is there
        said = one.said[:3 if one in crashing else 4]
        assert here.query("SELECT type, content FROM messages WHERE session_id = ? ORDER BY seq", one.sid) == said
    for one in crashing:
        here.open(one)
    here.meet("back")
    here.go("back")
    here.go("ahead")
    here.done()
    check_all(here)


class CountedTwice(AssertionError):
    """The defect that is known, so that no other failure hides behind it."""


def counted(here, one) -> tuple[int, int]:
    card = here.cards()[one.sid]
    return card["prompts"], card["tool_count"]


def drawn(browser, one) -> tuple[int, int]:
    """The prompts and the calls that stand on the card, when the page has asked again and drawn it."""
    asked = "performance.getEntriesByType('resource').filter((one) => one.name.endsWith('/sessions/live')).length"
    before = browser("evaluate", asked)
    wait_for(lambda: browser("evaluate", asked) >= before + 2, "the next two times that the page asks")  # the first can be under way
    time.sleep(0.5)
    counts = browser("evaluate", f"""['prompts', 'tool_count'].map((name) => {{
        const at = document.querySelector('.live-item[data-sid="{one.sid}"] [data-live=' + name + ']');
        return at?.checkVisibility() ? at.innerText : ''; }})""")
    # No CountedTwice: a page that shows nothing is no defect that is known.
    assert all(text.isdigit() for text in counts), f"the card of {one.name} shows no count: {counts}; the page: {browser('inner_text', 'body')}"
    return tuple(map(int, counts))


@pytest.mark.xfail(strict=True, raises=CountedTwice, reason="record_state of hooks/common.sh adds one for each event, and the page never goes back (found for #335)")
@pytest.mark.parametrize("client", CLIENTS)
def test_an_event_that_comes_twice_counts_once_on_the_live_page(here, chromium, client):
    """The second one comes when the first has been counted. Seen in the answer of the server and on the page in a browser."""
    one = here.add(client, here.checkouts("same checkout", 1)[0])
    one.start()
    one.prompt(f"first of {one.name}")
    one.meet("asked")
    one.again()
    call = one.begin(f"echo first-{one.name}")
    one.meet("called")
    one.again()
    one.meet("working")
    one.finish(call)
    one.reply(f"Done with first of {one.name}.")
    one.meet("replied")
    one.end()
    here.serve()
    here.start()
    here.meet("asked")
    wait_for(lambda: one.sid in here.cards() and counted(here, one) == (1, 0), "the prompt")
    here.go("asked")
    here.meet("called")
    wait_for(lambda: counted(here, one)[1] == 1, "the call")
    here.go("called")
    here.meet("working")
    with here.browser() as browser:
        time.sleep(1)  # the plugin of OpenCode does not wait for what it writes
        working = [counted(here, one), drawn(browser, one)]
        here.go("working")
        here.meet("replied")  # the client's own import, and no other, brings the answer of the server back
        wait_for(lambda: counted(here, one) == (1, 1), lambda: f"one of each after the reply: {counted(here, one)}")
        left = drawn(browser, one)
        browser("reload")
        assert drawn(browser, one) == (1, 1)
    here.go("replied")
    here.done()
    check_all(here)  # in the database each of them is there once
    if working == [(2, 2), (2, 2)] and left == (2, 2):
        raise CountedTwice(working, left)
    assert (working, left) == ([(1, 1), (1, 1)], (1, 1))


@pytest.mark.xfail(strict=True, raises=CountedTwice, reason="live.py adds what the database has of a turn to what the record has of it (found for #335)")
@pytest.mark.parametrize("client, by", [*[(name, "once") for name in CLIENTS], ("opencode", "another session")])
def test_an_import_in_the_middle_of_a_turn_counts_nothing_twice(here, chromium, client, by):
    """`ww analytics once`, which the daemon does every half hour, or OpenCode's plugin, which imports every session when one has ended a turn."""
    one, other = [here.add(client, folder) for folder in here.checkouts("same checkout", 2)]
    one.start()
    one.prompt(f"first of {one.name}")
    one.call(f"echo first-{one.name}")
    one.meet("working")
    one.reply(f"Done with first of {one.name}.")
    one.meet("replied")
    one.end()
    other.start()
    other.meet("other")
    turn(other, "first")
    other.meet("replied")
    other.end()
    here.serve()
    here.start()
    here.meet("working")
    wait_for(lambda: one.sid in here.cards() and counted(here, one) == (1, 1), "the prompt and the call")
    with here.browser() as browser:
        assert drawn(browser, one) == (1, 1)
        if by == "once":
            assert here.import_all().wait(timeout=120) == 0
        else:
            here.go("other")
        wait_for(lambda: kept(here, one) == one.said[:1], lambda: f"the import in the middle of the turn: {kept(here, one)}")
        working = [counted(here, one), drawn(browser, one)]
        here.go("working")
        here.go("other")
        here.meet("replied")
        wait_for(lambda: counted(here, one) == (1, 1), lambda: f"one of each after the reply: {counted(here, one)}")
        left = drawn(browser, one)
        browser("reload")
        assert drawn(browser, one) == (1, 1)
    here.go("replied")
    here.done()
    check_all(here)
    if working == [(2, 2), (2, 2)] and left == (2, 2):
        raise CountedTwice(working, left)
    assert (working, left) == ([(1, 1), (1, 1)], (1, 1))


@pytest.mark.parametrize("how", [signal.SIGTERM, signal.SIGKILL])
def test_a_run_that_is_killed_leaves_nothing_behind(here, how):
    """`here` only asks for the programs. The run is a process of its own, with its sessions at work."""
    run = subprocess.Popen([sys.executable, "-c", """
import time
from clients import CLIENTS, world
with world() as here:
    for client, folder in zip(CLIENTS, here.checkouts("same checkout", 3)):
        one = here.add(client, folder)
        one.start()
        one.meet("started")
    here.serve()
    here.start()
    here.meet("started")
    print(here.root, flush=True)
    time.sleep(600)
"""], env={**os.environ, "PYTHONPATH": str(Path(__file__).parent)}, stdout=subprocess.PIPE, text=True)

    def left():
        return subprocess.run(["pgrep", "-af", root], capture_output=True, text=True).stdout

    root = run.stdout.readline().strip()
    assert root and Path(root).is_dir() and all(name in left() for name in ("standin.py play", "opencode-drive.ts", "analytics dashboard", "tmux"))
    run.send_signal(how)
    run.wait(timeout=60)
    run.stdout.close()
    wait_for(lambda: not left() and not Path(root).exists(), lambda: f"the end of {left()}")


@pytest.mark.parametrize("line", ["", "/", "ww-c-12345678", "{tmp}/other", "{tmp}/ww-c-", "{tmp}/ww-c-12345678/..", "{tmp}/ww-c-notthere", "{tmp}/a+b/ww-c-12345678"])
def test_the_keeper_stops_and_deletes_only_what_a_run_has_made(tmp_path, monkeypatch, line):
    """Only the last of these is the folder of a run. Here nothing can be stopped or deleted, also when the check is broken."""
    for folder in ("other", "ww-c-", "ww-c-12345678", "a+b/ww-c-12345678", "bin"):
        (tmp_path / folder).mkdir(parents=True)
    called = tmp_path / "called"
    for name in ("pkill", "tmux"):
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\nprintf '%s\\n' \"{name} $*\" >> '{called}'\nexit 1\n")
        (tmp_path / "bin" / name).chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))  # these two and no other program
    deleted = []
    monkeypatch.setattr(standin.shutil, "rmtree", lambda path, **_: deleted.append(path))
    monkeypatch.chdir(tmp_path)
    root = line.format(tmp=tmp_path)
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"{root}\n"))
    if "a+b" in line:
        standin.watch()
        stopped = called.read_text().splitlines()
        assert stopped[0].startswith(f"tmux -S {root}/tmux-") and len(stopped) == 2 and deleted == [root]
        assert re.fullmatch(stopped[1].removeprefix("pkill -KILL -f "), root)  # pkill reads a pattern, in which + is no plus
    else:
        with pytest.raises(SystemExit, match="not the folder of a run"):
            standin.watch()
        assert not called.exists() and not deleted


def test_a_bad_event_is_nobodys_and_the_next_one_counts(here):
    """Events that are cut off, empty, of another shape or without a session, and half a line in a transcript."""
    for one in one_of_each(here):
        one.start()
        one.prompt(f"first of {one.name}")
        for event, text in (("PreToolUse", '{"session_id": "' + one.sid), ("PostToolUse", ""), ("UserPromptSubmit", '{"prompt": "x'),
                            ("PermissionRequest", "null"), ("Interrupt", "[]"), ("PostToolUse", "[1, 2]"), ("Stop", '{"hook_event_name": "Stop"}'), ("PreToolUse", "\udcff\udcfe{}")):
            one.raw(event, text)
        if one.client != "opencode":  # its plugin gets no text, and it has a database and no transcript
            one.raw("PreToolUse", '{"turn_id": "1", ' * (one.client == "codex") + '"tool_name": "Bash", "tool_input": {"command": "gh pr create"')
            one.gates.append("ask" if one.client == "claude-code" else "deny")  # what cannot be read is not let through
            one.torn('{"type": "assistant", "message": {"content": [{"type": "te\n')
        one.call(f"echo first-{one.name}")
        one.reply(f"Done with first of {one.name}.")
        one.meet("replied")
        turn(one, "second")
        one.end()
    here.serve()
    here.start()
    here.meet("replied")
    check_cards(here, "idle")
    here.go("replied")
    here.done()
    check_all(here, errors="import-session")


@pytest.mark.xfail(strict=True, reason="on-correction.py takes every JSON for an object: it ends with 1 and a traceback (found for #335)")
def test_a_prompt_that_is_no_object_fails_no_hook(here):
    one = one_of_each(here)[0]
    one.start()
    one.raw("UserPromptSubmit", "[1, 2]")
    one.end()
    here.start()
    here.done()
    assert not [row for row in one.rows() if row.get("code") or row.get("err")]


def test_an_opencode_database_that_cannot_be_read_is_told_and_read_later(here):
    """OpenCode's own database is locked. The import tells so on its standard output alone, and ends with 0."""
    one = here.add("opencode", here.checkouts("same checkout", 1)[0])
    one.start()
    turn(one, "first")
    one.meet("replied")
    one.prompt(f"second of {one.name}")  # no turn has ended since, so only `ww analytics once` can bring it in
    one.meet("asked")
    one.reply(f"Done with second of {one.name}.")
    one.end()
    here.start()
    here.meet("replied")
    wait_for(lambda: kept(here, one) == one.said[:2] and not here.importing(), here.trouble)
    here.go("replied")
    here.meet("asked")
    lock = sqlite3.connect(one.database, isolation_level=None)
    lock.execute("PRAGMA locking_mode = EXCLUSIVE")  # in WAL mode a reader is held up by nothing less
    lock.execute("BEGIN EXCLUSIVE")
    assert here.import_all().wait(timeout=120) == 0
    during = here.troubles()
    assert during == [f"[opencode] cannot read {one.database}: database is locked"] and kept(here, one) == one.said[:2]
    lock.execute("ROLLBACK")
    lock.close()
    assert here.import_all().wait(timeout=120) == 0 and here.troubles() == during and kept(here, one) == one.said[:3]
    here.go("asked")
    here.serve()
    here.done()
    check_all(here, errors="cannot read")


def test_a_database_that_is_locked_gets_everything_later(here):
    """Another program writes for longer than anyone waits. No hook fails, and the next one brings in what was missed."""
    for one in one_of_each(here):
        one.start()
        one.meet("started")
        turn(one, "first")
        one.meet("replied")
        turn(one, "second")
        one.end()
    here.serve()
    here.start()
    here.meet("started")
    lock = sqlite3.connect(here.database, isolation_level=None)
    lock.execute("BEGIN IMMEDIATE")
    here.go("started")
    here.meet("replied")
    # The hook's import of Claude Code and Codex ends with an error, that of OpenCode's plugin says nothing (found for #335).
    # The daemon's ends with 0 and names each session it left out.
    wait_for(lambda: here.calls.read_text().count("analytics import-session") == 3 and not here.importing(), here.trouble)
    assert len(here.troubles()) == 2 and all("database is locked" in one and "ww analytics import-session ended with 1" in one for one in here.troubles())
    assert here.import_all().wait(timeout=120) == 0
    during = here.troubles()
    assert sorted(line.split(" fail ")[1] for line in during[2:]) == sorted(f"{one.sid}: database is locked" for one in here.sessions)
    assert here.query("SELECT count(*) FROM messages") == [(0,)]
    check_cards(here, "idle")
    lock.execute("ROLLBACK")
    lock.close()
    assert here.import_all().wait(timeout=120) == 0 and here.troubles() == during
    for one in here.sessions:
        assert here.query("SELECT type, content FROM messages WHERE session_id = ? ORDER BY seq", one.sid) == one.said[:2]
    here.go("replied")
    here.done()
    check_all(here, errors="locked")
