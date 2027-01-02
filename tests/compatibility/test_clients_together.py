"""Claude Code, Codex and OpenCode, each alone and all at once: nothing is lost, doubled, mixed up or let through.

Every session says and does things that carry its own name, so that a record, a card, an answer or a permission that
ends up with another one is seen. The sessions meet at some points of the scenario and run freely in between, side by
side. clients.py has the parts; what comes from the real clients and what is a stand-in stands there too.
"""
import json
import os
import sqlite3

import pytest

from clients import CLIENTS, LAYOUTS, missing, wait_for, world


@pytest.fixture
def here():
    absent = missing()
    if absent:
        # A run that has to test this must not pass by skipping.
        (pytest.fail if os.environ.get("WW_TEST_CLIENTS") == "required" else pytest.skip)(f"not installed: {', '.join(absent)}")
    with world() as made:
        yield made


def scenario(one, number: int) -> None:
    """Four turns: one with a replay and the gates, one with calls side by side that asks, one that is interrupted, and the last one."""
    w = one.name
    one.start()
    one.meet("started")
    one.prompt(f"first of {w}")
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

    `errors`: a word of every error that `ww` may have had meanwhile."""
    here.import_all().wait(timeout=120)
    ids, cards = sorted(one.sid for one in here.sessions), here.cards()
    assert sorted(row[0] for row in here.query("SELECT id FROM sessions")) == ids
    for one in here.sessions:
        if one.client == "opencode":
            assert not one.lines("not stored: "), "the stand-in, and not walter-worker, lost a message"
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
        assert {(row["feature"], row["checkout"]) for row in edits} <= {(f"feature-of-{one.folder.name}", str(one.folder))}
        if one.client == "codex":  # the feature it was started for; those of the others follow from their edits
            assert here.query("SELECT feature FROM sessions WHERE id = ?", one.sid) == [(f"feature-of-{one.folder.name}",)]
        if one.client == "opencode":
            continue  # its hooks keep no log: what it said and did comes from its own database
        logged = {name: [json.loads(line) for line in (folder / f"{name}.jsonl").read_text().splitlines()] for name in ("messages", "tools")}
        assert {name: len(rows) for name, rows in logged.items()} == dict(one.fired)
        assert sorted(row["seq"] for rows in logged.values() for row in rows) == list(range(1, one.fired.total() + 1))
        assert {row["call_id"] for row in logged["tools"]} == set(one.called)
        hooks = [row for row in one.rows() if "hook" in row]
        # Found for #335: the prompt's check leaves its alarm of two seconds on. When it ends just then, bash tells so,
        # with the text of the script; the hook itself goes well. Nothing else may be said there.
        assert not [(row["script"], row["ms"], row["code"], row["err"]) for row in hooks if row["code"] or row["err"]
                    and not (row["script"] == "on-user-prompt.sh" and "Alarm clock" in row["err"])]
        told = next(json.loads(row["out"]) for row in hooks if row["script"] == "session-start.sh")["hookSpecificOutput"]["additionalContext"]
        assert f"Session {one.sid}. Feature: feature-of-{one.folder.name} " in told
    index = [json.loads(line)["session_id"] for line in (here.ww / "analytics/index.jsonl").read_text().splitlines()] if any(
        one.client != "opencode" for one in here.sessions) else []
    # An event without a session is kept apart under this name, which is in no list of sessions.
    assert sorted(set(index) - {"_unattributed"}) == sorted(one.sid for one in here.sessions if one.client != "opencode")
    assert len(index) == len(set(index))
    said = here.errors.read_text() if here.errors.exists() else ""
    assert not said or errors and errors in said, said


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
    for one in here.sessions:
        if one.client != "opencode":  # each reply is in the database when its hook has ended, and not only at the end
            assert here.query("SELECT type, content FROM messages WHERE session_id = ? ORDER BY seq", one.sid) == one.said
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
    here.import_all().wait(timeout=120)
    assert here.query("SELECT count(*) FROM messages") == [(0,)]
    check_cards(here, "idle")
    lock.execute("ROLLBACK")
    lock.close()
    here.go("replied")
    here.done()
    check_all(here, errors="locked")
