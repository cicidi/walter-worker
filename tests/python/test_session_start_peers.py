"""A session is told which sessions run in its checkout: at its start (walter-worker-swarm TST-I),
and again at the owner's next message when they changed (TST-AG)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from coworker import places

HERE, THERE = "/home/u/project/app-worktrees/search", "/home/u/project/app-worktrees/app"
LIVE = [
    {"id": "aaaaaaaa-1", "state": "working", "cwd": HERE, "name": "search-lead", "prompt": "Split the plan into tasks"},
    {"id": "bbbbbbbb-2", "state": "idle", "cwd": HERE, "name": "Ranking", "team": "session-aaaaaaaa", "agent_name": "impl-1", "prompt": ""},
    {"id": "cccccccc-3", "state": "working", "cwd": THERE, "name": "elsewhere", "prompt": "Fix the build"},
    {"id": "dddddddd-4", "state": "ended", "cwd": HERE, "name": "finished", "prompt": "Old work"},
    {"id": "eeeeeeee-5", "state": "working", "cwd": HERE, "name": "me", "prompt": "Hello"},
]


def _facts(monkeypatch, tmp_path, live, root=HERE):
    from coworker import facts
    from coworker.dashboard import live as live_module

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(live_module, "live_sessions", lambda: {"now": 0, "sessions": live})
    monkeypatch.setattr(facts, "load_feature", lambda name: None)
    monkeypatch.setattr(facts, "checkout", lambda root: [f"- This checkout: {root}"])
    monkeypatch.setattr(facts, "other_checkouts", lambda feature, root: [])
    monkeypatch.setattr(facts, "docs_folder", lambda feature, root: None)
    monkeypatch.setattr(facts, "state_notes", lambda root: [])
    return facts.facts("search", root, "eeeeeeee-5")


def test_names_the_two_in_its_checkout_and_not_the_third(monkeypatch, tmp_path):
    text = _facts(monkeypatch, tmp_path, LIVE)
    assert "Other sessions running now in this checkout" in text
    assert "search-lead (working, id aaaaaaaa), last asked: Split the plan into tasks" in text
    assert "Ranking (idle, impl-1 in team session-aaaaaaaa, id bbbbbbbb)" in text
    for absent in ("elsewhere", "finished", "me (working"):
        assert absent not in text


def test_with_none_it_adds_nothing(monkeypatch, tmp_path):
    text = _facts(monkeypatch, tmp_path, [LIVE[2], LIVE[4]])
    assert "Other sessions" not in text and text.splitlines()[1] == f"- This checkout: {HERE}"


def test_switched_off_it_says_nothing_at_the_start_and_nothing_at_a_message(monkeypatch, tmp_path):
    """TST-HK: without the second half the list would only come one message later."""
    from coworker import facts, settings

    settings.set_user("hooks.peers", False)
    text = _facts(monkeypatch, tmp_path, LIVE)
    assert "Other sessions" not in text and text.splitlines()[1] == f"- This checkout: {HERE}"
    assert facts.told_again(HERE, ME) == ""


ME = "eeeeeeee-5"


@pytest.fixture
def told(monkeypatch, tmp_path):
    """What the session ME is told at a message, given the sessions that run then."""
    from coworker import facts
    from coworker.dashboard import live as live_module

    monkeypatch.setenv("HOME", str(tmp_path))
    places.mkdir(places.folder() / "analytics" / "sessions" / ME)

    def at_message(live, root=HERE):
        monkeypatch.setattr(live_module, "live_sessions", lambda: {"now": 0, "sessions": live})
        return facts.told_again(root, ME)

    return at_message


def test_told_again_when_a_peer_comes_and_when_one_leaves(monkeypatch, tmp_path, told):
    first, second, me = LIVE[0], LIVE[1], LIVE[4]
    assert "search-lead" in _facts(monkeypatch, tmp_path, [first, me])
    assert told([first, me]) == "", "the start said it already"

    text = told([first, second, me])
    assert "Came: Ranking (id bbbbbbbb)." in text and "Left:" not in text
    assert "search-lead (working, id aaaaaaaa)" in text and "Ranking (idle, impl-1 in team" in text
    assert told([first, second, me]) == ""

    text = told([{**first, "state": "ended"}, second, me])
    assert "Left: search-lead (id aaaaaaaa)." in text and "Came:" not in text
    assert "  - search-lead" not in text and "  - Ranking" in text
    assert told([second, me]) == ""

    text = told([me])
    assert "Left: Ranking (id bbbbbbbb)." in text and "No other session" in text
    assert told([me]) == ""


MATES = [{"id": f"{n}{n}{n}{n}{n}{n}{n}{n}-9", "state": "idle", "cwd": HERE, "name": f"impl-{n}", "agent_name": f"impl-{n}",
          "team": "session-eeeeeeee", "lead_session": ME} for n in (1, 2)]


def test_a_lead_is_not_told_that_its_own_team_came_or_left(monkeypatch, tmp_path, told):
    me, other = LIVE[4], LIVE[0]
    _facts(monkeypatch, tmp_path, [me])
    assert told([me, *MATES]) == "" and told([me, {**MATES[0], "lead_session": None}]) == "" and told([me]) == ""
    cleared = {**MATES[0], "team": "session-0ld0ld00"}  # after /clear the team keeps the name of the lead's first session
    assert told([me, cleared]) == "" and told([me]) == ""
    text = told([me, *MATES, other])
    assert "Came: search-lead (id aaaaaaaa)." in text and "  - impl-1 (idle" in text  # all that run are listed then
    text = told([me, MATES[1]])
    assert "Left: search-lead (id aaaaaaaa)." in text
    # What was kept before this rule names teammates: one that ended since is no news either.
    kept = tmp_path / ".ww" / "analytics" / "sessions" / ME / "peers.json"
    kept.write_text(json.dumps({"checkout": HERE, "peers": {MATES[0]["id"]: "impl-1"}}))
    assert told([me, {**MATES[0], "state": "ended"}]) == ""


def test_a_teammate_is_told_its_team_at_the_start_and_then_only_of_others(monkeypatch, tmp_path, told):
    lead, other = {**LIVE[1], "team": None, "id": "99999999-9", "name": "the-lead"}, LIVE[0]
    me = {**LIVE[4], "team": "session-99999999", "agent_name": "impl-3", "lead_session": lead["id"]}
    mate = {**MATES[0], "team": me["team"], "lead_session": lead["id"]}
    text = _facts(monkeypatch, tmp_path, [me, lead, mate])
    assert "  - the-lead" in text and "  - impl-1" in text  # they share its files
    assert told([me, lead]) == "" and told([me, mate, lead]) == "" and told([me]) == ""
    assert "Came: search-lead (id aaaaaaaa)." in told([me, lead, other])


def test_a_session_outside_the_team_is_told_of_its_members(monkeypatch, tmp_path, told):
    mate = {**MATES[0], "team": "session-aaaaaaaa", "lead_session": LIVE[0]["id"]}
    _facts(monkeypatch, tmp_path, [LIVE[4], LIVE[0]])
    assert "Came: impl-1 (id 11111111)." in told([LIVE[4], LIVE[0], mate])


def test_a_peer_that_only_changed_what_it_does_is_not_told_again(monkeypatch, tmp_path, told):
    _facts(monkeypatch, tmp_path, [LIVE[0], LIVE[4]])
    assert told([{**LIVE[0], "state": "waiting", "name": "renamed", "prompt": "Something else"}, LIVE[4]]) == ""


def test_told_none_at_the_start_and_then_one_comes(monkeypatch, tmp_path, told):
    _facts(monkeypatch, tmp_path, [LIVE[4]])
    assert "Came: search-lead (id aaaaaaaa)." in told([LIVE[0], LIVE[4]])


def test_with_no_record_of_what_it_was_told_it_is_told_once_and_not_who_came(told):
    """A session started before the record was kept, and one that moved to another checkout."""
    text = told([LIVE[0], LIVE[4]])
    assert "  - search-lead" in text and "Came:" not in text
    assert told([LIVE[0], LIVE[4]]) == ""

    text = told(LIVE, root=THERE)
    assert "  - elsewhere" in text and "Came:" not in text and "Left:" not in text


def test_with_no_record_and_no_peer_it_adds_nothing(told):
    assert told([LIVE[4]]) == ""


@pytest.fixture
def machine(tmp_path):
    """A home with the hooks' Python, a catalogued checkout with a feature, and a `claude` that lists `running`."""
    import coworker

    source = Path(coworker.__file__).parent
    home, repo, path = tmp_path / "home", tmp_path / "app", tmp_path / "path"
    for folder in (home / ".ww" / "bin", repo, path):
        folder.mkdir(parents=True)
    (home / ".ww" / ".walter-worker").touch()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "CLAUDE.local.md").write_text("<!-- WW-FEATURE:search START -->\n<!-- WW-FEATURE:search END -->\n")
    (home / ".ww" / "project.yaml").write_text(f"projects:\n- name: app\n  local_path: {repo}\n")

    def program(file, text):
        file.write_text(f"#!/bin/sh\n{text}\n")
        file.chmod(0o755)

    program(home / ".ww" / "bin" / "coworker", "exit 0")
    program(home / ".ww" / "bin" / "python", f'exec "{sys.executable}" "$@"')
    program(path / "claude", f'cat "{tmp_path}/running.json"')
    env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")} | places.both_names({"WW_CONFIG": ""})
    env.update(HOME=str(home), PATH=f"{path}:{env['PATH']}", PYTHONPATH=str(source.parent))

    class Machine:
        sessions = home / ".ww" / "analytics" / "sessions"
        catalog = home / ".ww" / "project.yaml"
        python = home / ".ww" / "bin" / "python"

        def running(self, *names):
            (tmp_path / "running.json").write_text(json.dumps([
                {"sessionId": f"{name}-0000-1", "name": name, "pid": 99999990 + n, "status": "idle",
                 "cwd": str(repo), "startedAt": int(time.time() * 1000)} for n, name in enumerate(names)]))

        def start(self):
            code = f"from coworker.facts import facts; print(facts('search', {str(repo)!r}, 'me-0000-1'))"
            return subprocess.run([str(self.python), "-c", code], env=env, cwd=repo, capture_output=True,
                                  text=True, check=True).stdout

        def message(self, prompt="go on"):
            done = subprocess.run(
                ["bash", str(source / "analytics" / "hooks" / "on-user-prompt.sh")], env=env, cwd=repo, text=True,
                input=json.dumps({"session_id": "me-0000-1", "cwd": str(repo), "prompt": prompt}),
                capture_output=True, timeout=30)
            assert (done.returncode, done.stderr) == (0, "")
            return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout else ""

        def said(self):
            """The messages the hook recorded."""
            lines = (self.sessions / "me-0000-1" / "messages.jsonl").read_text().splitlines()
            return [json.loads(line)["content"] for line in lines]

    (Machine.sessions / "me-0000-1").mkdir(parents=True)
    return Machine()


def test_the_hook_tells_it_at_the_owners_next_message(machine):
    machine.running("me", "lead")
    assert "lead (idle, id lead-000)" in machine.start()
    assert machine.message() == ""

    machine.running("me", "lead", "late")
    assert machine.message("<task-notification>done</task-notification>") == "", "not typed by the owner"
    text = machine.message("and now")
    assert "Came: late (id late-000)." in text and "  - lead (idle" in text and "  - late (idle" in text
    assert machine.message() == ""

    machine.running("me", "late")
    assert "Left: lead (id lead-000)." in machine.message()
    assert machine.message() == ""
    assert len(machine.said()) == 6, "every message is recorded, as before"


@pytest.mark.parametrize("missing", ["catalog", "python", "record"])
def test_the_hook_adds_nothing_outside_the_catalog_or_on_an_error(machine, missing):
    machine.running("me", "lead")
    if missing == "catalog":
        machine.catalog.unlink()
    elif missing == "python":  # one that has no coworker
        machine.python.write_text('#!/bin/sh\nunset PYTHONPATH\nexec /usr/bin/python3 "$@"\n')
    else:
        (machine.sessions / "me-0000-1" / "peers.json").mkdir()
    assert machine.message("hello") == ""
    assert machine.said() == ["hello"]


def test_a_check_that_is_stopped_is_made_again_at_the_next_message(machine, tmp_path):
    """The list of sessions hangs: the message goes on, and the change is told once the list answers."""
    machine.running("me")
    machine.start()
    machine.running("me", "late")
    claude = tmp_path / "path" / "claude"
    answers = claude.read_text()
    claude.write_text("#!/bin/sh\nexec sleep 20\n")
    began = time.monotonic()
    assert machine.message("hello") == ""
    assert time.monotonic() - began < 5 and machine.said() == ["hello"]

    claude.write_text(answers)
    assert "Came: late (id late-000)." in machine.message()


def test_a_set_that_cannot_be_written_whole_leaves_the_old_one(monkeypatch, tmp_path, told):
    _facts(monkeypatch, tmp_path, [LIVE[4]])
    kept = tmp_path / ".ww" / "analytics" / "sessions" / ME / "peers.json"
    before = kept.read_text()

    def stopped(self, target):
        raise SystemExit(1)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", stopped)
        with pytest.raises(SystemExit):
            told([LIVE[0], LIVE[4]])
    assert kept.read_text() == before
    assert "Came: search-lead (id aaaaaaaa)." in told([LIVE[0], LIVE[4]])
