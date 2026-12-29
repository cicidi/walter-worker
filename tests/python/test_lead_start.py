"""Starting a worktree lead (walter-worker-swarm TST-H, TST-V, TST-Z, TST-AA)."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys

import pytest
from click.testing import CliRunner

DOCS = ("prd", "design", "impl-plan", "test-plan")
HEAD = "| ID | Question | Answer so far | Owner | Blocking |\n|---|---|---|---|---|\n"
OPEN = "# Design\n\n## Open Questions\n\n" + HEAD + "| QUES-A | Which name? | None yet | Owner | no |\n"


def _checkout(monkeypatch, tmp_path, name="search", folder=None):
    """A checkout a lead may work in: git, a feature in CLAUDE.local.md, its record and its four documents."""
    from ww import config

    monkeypatch.setattr(config, "FEATURES_DIR", tmp_path / "features")
    at = folder or tmp_path / name
    at.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(at), "init", "-q", "-b", "master"], check=True)
    (at / "CLAUDE.local.md").write_text(f"<!-- FEATURE:{name} START -->\n<!-- FEATURE:{name} END -->\n")
    config.save_feature(config.FeatureConfig(name=name, description=""))
    for kind in DOCS:
        (at / "docs" / "features" / name / kind).mkdir(parents=True, exist_ok=True)
        (at / "docs" / "features" / name / kind / f"{name}-{kind}.md").write_text(OPEN if kind == "design" else "# a document\n")
    return at


@pytest.fixture(autouse=True)
def live(monkeypatch):
    """The Live records the command sees: none, unless a test adds one."""
    from ww import cli_lead

    records = []
    monkeypatch.setattr(cli_lead, "_live", lambda: records)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    return records


def _run(monkeypatch, folder, *args, tmux=True, typed=None):
    from ww.cli import main

    monkeypatch.setenv("TMUX", "/tmp/tmux-1000/default,1,0") if tmux else monkeypatch.delenv("TMUX", raising=False)
    ran = []
    monkeypatch.setattr("os.execvp", lambda *a: ran.append(a))
    out = CliRunner().invoke(main, ["lead", "start", "--checkout", str(folder), *args], input=typed)
    return out, ran


def _start(monkeypatch, tmp_path, *args, tmux=True):
    return _run(monkeypatch, _checkout(monkeypatch, tmp_path), *args, tmux=tmux)


def _start_inside(monkeypatch, tmp_path, *args, tmux=True):
    """The start command run in the checkout itself."""
    at = _checkout(monkeypatch, tmp_path)
    monkeypatch.chdir(at)
    return _run(monkeypatch, at, *args, tmux=tmux)


def test_inside_tmux_the_call_has_mode_auto_and_both_switches(monkeypatch, tmp_path):
    out, ran = _start_inside(monkeypatch, tmp_path, "--print")
    assert out.exit_code == 0 and not ran, out.output
    argv = shlex.split(out.stdout.strip().splitlines()[-1])
    assert argv[:3] == ["claude", "--teammate-mode", "auto"]
    switches = json.loads(argv[argv.index("--settings") + 1])["env"]
    assert switches == {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1", "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"}
    assert argv[argv.index("-n") + 1] == "search-lead"
    assert "worktree-lead" in argv[-1]


def _settings(argv):
    return json.loads(argv[argv.index("--settings") + 1])


def test_the_settings_name_the_hook_that_checks_a_task_unless_it_is_left_out(monkeypatch, tmp_path):
    printed, _ = _start_inside(monkeypatch, tmp_path, "--print")
    monkeypatch.setattr("os.chdir", lambda at: None)
    _, ran = _start_inside(monkeypatch, tmp_path)
    for argv in (shlex.split(printed.stdout), ran[0][1]):
        (hook,), = (entry["hooks"] for entry in _settings(argv)["hooks"]["TaskCreated"])
        assert hook["type"] == "command" and hook["onFailure"] == "block" and hook["timeout"]
        python, *_, script = shlex.split(hook["command"])
        assert python == sys.executable and os.path.isabs(script) and os.path.isfile(script)

    printed, _ = _start_inside(monkeypatch, tmp_path, "--print", "--no-task-hook")
    _, ran = _start_inside(monkeypatch, tmp_path, "--no-task-hook")
    for argv in (shlex.split(printed.stdout), ran[0][1]):
        assert "TaskCreated" not in _settings(argv)["hooks"]


def test_the_settings_name_the_hook_that_moves_the_teammates_panes_only_when_there_are_panes(monkeypatch, tmp_path):
    printed, _ = _start_inside(monkeypatch, tmp_path, "--print")
    entry, = _settings(shlex.split(printed.stdout))["hooks"]["PostToolUse"]
    python, *_, script, session = shlex.split(entry["hooks"][0]["command"])
    assert entry["matcher"] == "Agent" and python == sys.executable and os.path.isfile(script) and script.endswith("team_panes.py")
    assert session.endswith("search-swarm") and f"tmux switch-client -t {session}\n" in printed.stderr
    printed, _ = _start_inside(monkeypatch, tmp_path, "--print", "--no-panes")
    assert "PostToolUse" not in _settings(shlex.split(printed.stdout))["hooks"] and "switch-client" not in printed.stderr


def test_without_print_it_runs_claude_in_the_checkout(monkeypatch, tmp_path):
    moved = []
    monkeypatch.setattr("os.chdir", moved.append)
    out, ran = _start(monkeypatch, tmp_path)
    assert out.exit_code == 0, out.output
    assert moved == [tmp_path / "search"] and ran[0][0] == "claude" and ran[0][1][0] == "claude"


def test_outside_tmux_it_stops_unless_no_panes(monkeypatch, tmp_path):
    out, ran = _start_inside(monkeypatch, tmp_path, "--print", tmux=False)
    assert out.exit_code != 0 and not ran
    assert "not inside tmux" in out.output and "--no-panes" in out.output

    out, _ = _start_inside(monkeypatch, tmp_path, "--print", "--no-panes", tmux=False)
    assert out.exit_code == 0
    assert shlex.split(out.stdout.strip().splitlines()[-1])[:3] == ["claude", "--teammate-mode", "in-process"]


def test_a_folder_that_is_no_checkout_is_refused(monkeypatch, tmp_path):
    (tmp_path / "plain").mkdir()
    out, ran = _run(monkeypatch, tmp_path / "plain", "--print")
    assert out.exit_code != 0 and not ran
    assert "not the top folder of a git checkout" in out.output


def test_a_checkout_is_refused_with_each_thing_it_lacks(monkeypatch, tmp_path):
    at = _checkout(monkeypatch, tmp_path)
    (tmp_path / "features" / "search.yaml").unlink()
    out, ran = _run(monkeypatch, at, "--print")
    assert out.exit_code != 0 and not ran
    assert "no feature: search has no record" in out.output

    (at / "CLAUDE.local.md").unlink()
    out, ran = _run(monkeypatch, at, "--print")
    assert out.exit_code != 0 and not ran
    assert "no feature context" in out.output and "AGENTS.local.md" in out.output


def test_a_spec_that_is_not_complete_is_a_hint_and_the_lead_starts(monkeypatch, tmp_path):
    at = _checkout(monkeypatch, tmp_path)
    monkeypatch.setattr("os.chdir", lambda to: None)
    docs = at / "docs" / "features" / "search"
    assert "not complete" not in _run(monkeypatch, at, "--print")[0].output

    (docs / "test-plan" / "search-test-plan.md").unlink()
    (docs / "prd" / "search-prd.md").unlink()
    out, _ = _run(monkeypatch, at, "--print")
    assert out.exit_code == 0 and "lacks prd, test-plan." in out.stderr and "talk the spec through" in out.stderr
    assert "not complete" not in out.stdout

    shutil.rmtree(at / "docs")  # no spec at all
    out, ran = _run(monkeypatch, at)
    assert out.exit_code == 0 and ran, out.output
    assert "lacks prd, design, impl-plan, test-plan." in out.stderr


def test_in_a_terminal_it_asks_before_it_starts_without_a_full_spec(monkeypatch, tmp_path):
    from ww import cli_lead

    at = _checkout(monkeypatch, tmp_path)
    monkeypatch.setattr("os.chdir", lambda to: None)
    monkeypatch.setattr(cli_lead, "_in_terminal", lambda: True)
    assert "Start the lead now" not in _run(monkeypatch, at)[0].output  # the spec is complete

    shutil.rmtree(at / "docs")
    for typed, starts in (("\n", True), ("y\n", True), ("n\n", False)):
        out, ran = _run(monkeypatch, at, typed=typed)
        assert "Start the lead now" in out.output and bool(ran) == starts == (out.exit_code == 0)
    out, _ = _run(monkeypatch, at, "--print")
    assert out.exit_code == 0 and "Start the lead now" not in out.output


def test_in_a_folder_of_checkouts_it_asks_which_one_and_starts_there(monkeypatch, tmp_path):
    box = tmp_path / "app-worktrees"
    ready = _checkout(monkeypatch, tmp_path, folder=box / "search")
    bare = box / "other"
    bare.mkdir()
    subprocess.run(["git", "-C", str(bare), "init", "-q", "-b", "master"], check=True)
    (box / "notes").mkdir()
    moved = []
    monkeypatch.setattr("os.chdir", moved.append)

    out, ran = _run(monkeypatch, box, typed="2\n")
    assert out.exit_code == 0, out.output
    assert "1. other" in out.output and "2. search" in out.output and "notes" not in out.output
    assert "not ready" in out.output.split("1. other")[1].splitlines()[0]
    assert moved == [ready] and ran[0][1][ran[0][1].index("-n") + 1] == "search-lead"
    assert out.output.split("2. search")[1].splitlines()[0].endswith("]  ready")

    (ready / "docs" / "features" / "search" / "prd" / "search-prd.md").unlink()
    out, ran = _run(monkeypatch, box, typed="2\n")
    assert out.exit_code == 0 and ran and "ready, spec not complete" in out.output

    out, ran = _run(monkeypatch, box, typed="1\n")
    assert out.exit_code != 0 and not ran
    assert "no feature context" in out.output

    out, ran = _run(monkeypatch, box)
    assert out.exit_code != 0 and not ran
    assert "2. search" in out.output


def _tmux_calls(step, tmp_path, inside, exists):
    """What the printed tmux step calls, run by sh with a stand-in for tmux that only writes its arguments down."""
    log, stub = tmp_path / "calls", tmp_path / "bin" / "tmux"
    stub.parent.mkdir(exist_ok=True)
    stub.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" -- >> '{log}'\n[ \"$1\" != has-session ] || exit {0 if exists else 1}\n")
    stub.chmod(0o755)
    log.write_text("")
    env = {"PATH": f"{stub.parent}:{os.environ['PATH']}", **({"TMUX": "/tmp/x,1,0"} if inside else {})}
    subprocess.run(["sh", "-c", step], env=env, check=True)
    return [call.split("\n") for call in log.read_text().removesuffix("\n--\n").split("\n--\n")]


def test_printed_for_another_folder_a_tmux_step_comes_first_and_nothing_starts(monkeypatch, tmp_path):
    for tmux in (False, True):
        out, ran = _start(monkeypatch, tmp_path, "--print", tmux=tmux)
        assert out.exit_code == 0 and not ran, out.output
        step, start = out.stdout.splitlines()
        at = str(tmp_path / "search")
        assert shlex.split(start)[:6] == ["cd", at, "&&", "claude", "--teammate-mode", "auto"]
        make, see = ["new-session", "-d", "-s", "search", "-c", at], ["has-session", "-t", "=search:"]
        assert _tmux_calls(step, tmp_path, False, False) == [see, make, ["attach-session", "-t", "=search:"]]
        assert _tmux_calls(step, tmp_path, True, True) == [see, ["switch-client", "-t", "=search:"]]
        assert " =search" not in step  # zsh reads an unquoted =word as the path of a program


def test_a_folder_name_with_shell_characters_stays_one_argument(monkeypatch, tmp_path):
    at = _checkout(monkeypatch, tmp_path, folder=tmp_path / "it's v1.2; $(touch x) & co")
    out, ran = _run(monkeypatch, at, "--print", tmux=False)
    assert out.exit_code == 0 and not ran, out.output
    step, start = out.stdout.splitlines()
    name = "it's v1_2; $(touch x) & co"  # tmux itself writes _ for a dot
    assert _tmux_calls(step, tmp_path, False, False)[1:] == [
        ["new-session", "-d", "-s", name, "-c", str(at)], ["attach-session", "-t", f"={name}:"]]
    argv = shlex.split(start)
    assert argv[:4] == ["cd", str(at), "&&", "claude"] and argv[argv.index("-n") + 1] == at.name + "-lead"


def test_printed_for_another_folder_without_panes_needs_no_tmux(monkeypatch, tmp_path):
    out, _ = _start(monkeypatch, tmp_path, "--print", "--no-panes", tmux=False)
    assert out.exit_code == 0, out.output
    assert shlex.split(out.stdout)[:6] == ["cd", str(tmp_path / "search"), "&&", "claude", "--teammate-mode", "in-process"]


def test_starting_in_another_folder_still_asks_for_tmux(monkeypatch, tmp_path):
    out, ran = _start(monkeypatch, tmp_path, tmux=False)
    assert out.exit_code != 0 and not ran and "not inside tmux" in out.output


def _design(at, text):
    (at / "docs" / "features" / "search" / "design" / "search-design.md").write_text(text)


def test_a_blocking_question_stops_the_start_and_is_named(monkeypatch, tmp_path):
    at = _checkout(monkeypatch, tmp_path)
    _design(at, OPEN + "| **QUES-B** | Who \\| what pays? | None | Owner | **Yes** |\n"
                       "| QUES-C | Which port? | None | Owner | yes, for IMPL-I only |\n"
                       "QUES-D | `ww` or not? | None | Owner | yes\n\n## Reversibility\n")
    for args in ((), ("--print",)):
        out, ran = _run(monkeypatch, at, *args)
        assert out.exit_code != 0 and not ran and not out.stdout
        assert "no task may be handed out" in out.output.lower()
        assert "QUES-B: Who | what pays?" in out.output and "QUES-C: Which port?" in out.output
        assert "QUES-D: `ww` or not?" in out.output  # a row needs no bar at its ends
        assert "QUES-A" not in out.output


@pytest.mark.parametrize("text", [
    OPEN,
    OPEN.replace("## Open", "## 12. Open").replace("Question |", "问题 |").replace("| no |", "| 否 |"),
    "```\n" + OPEN.replace("| no |", "| yes |") + "```\n\n" + OPEN,  # an example is no table
    OPEN + "\nQUES-A was talked through.\n\n## Terms\n\n| Term | Meaning |\n|---|---|\n| Gate | A check |\n",
])
def test_with_no_blocking_question_it_goes_on(monkeypatch, tmp_path, text):
    at = _checkout(monkeypatch, tmp_path)
    _design(at, text)
    out, _ = _run(monkeypatch, at, "--print")
    assert out.exit_code == 0, out.output


@pytest.mark.parametrize("text, says", [
    ("# Design\n", "no section"),
    (OPEN + "\n" + OPEN, "2 sections"),
    ("## Open Questions\n\n- QUES-A: which name? Blocking: yes\n", "no table"),
    ("## Open Questions\n\n" + HEAD.replace("Blocking", "State") + "| QUES-A | q | a | o | yes |\n", "Blocking"),
    (OPEN + "\n| QUES-B | q | a | o | yes |\n", "Blocking"),  # after a blank line the row is in no table
    (OPEN + "| QUES-B | a | b | c | o | yes |\n", "QUES-B"),
    (OPEN + "| QUES-B | q | a | o | |\n", "QUES-B"),
    (OPEN + "| QUES-B | q | a | o | not decided |\n", "not decided"),
])
def test_a_table_that_cannot_be_read_stops_the_start(monkeypatch, tmp_path, text, says):
    at = _checkout(monkeypatch, tmp_path)
    _design(at, text)
    out, ran = _run(monkeypatch, at, "--print")
    assert out.exit_code != 0 and not ran
    assert "cannot be read" in out.output and says in out.output and "search-design.md" in out.output


def test_the_table_is_read_in_the_main_design_file_only(monkeypatch, tmp_path):
    at = _checkout(monkeypatch, tmp_path)
    main = at / "docs" / "features" / "search" / "design" / "search-design.md"
    main.with_name("search-design-pages.md").write_text("# a part\n")
    out, _ = _run(monkeypatch, at, "--print")
    assert out.exit_code == 0, out.output

    main.write_bytes(b"\xff\xfe")
    assert "cannot be read" in _run(monkeypatch, at, "--print")[0].output

    main.rename(main.with_name("old.md"))  # a design is there, and its table is not
    out, ran = _run(monkeypatch, at, "--print")
    assert out.exit_code != 0 and not ran
    assert "cannot be read" in out.output and "search-design.md" in out.output


def test_one_lead_per_checkout_unless_replaced(monkeypatch, tmp_path, live):
    at = _checkout(monkeypatch, tmp_path)
    one = {"id": "9c63d18b-24a7", "name": "search-lead", "state": "idle", "checkout": str(at), "tmux": "search:0.1"}
    live.append(one)
    for args in ((), ("--print",)):
        out, ran = _run(monkeypatch, at, *args)
        assert out.exit_code != 0 and not ran and not out.stdout
        assert "search-lead" in out.output and "9c63d18b" in out.output and "--replace" in out.output
    assert _run(monkeypatch, at, "--print", "--replace")[0].exit_code == 0

    live[:] = [{**one, "name": "renamed", "lead": True}]  # it has teammates, whatever it is called
    assert "renamed" in _run(monkeypatch, at, "--print")[0].output

    live[:] = [{**one, "state": "ended"}, {**one, "checkout": str(tmp_path / "other")},
               {**one, "name": "a session"}, {**one, "name": None, "team": "session-1", "agent_name": "impl-a"}]
    out, _ = _run(monkeypatch, at, "--print")
    assert out.exit_code == 0, out.output


def test_replace_does_not_open_the_gate(monkeypatch, tmp_path):
    at = _checkout(monkeypatch, tmp_path)
    _design(at, OPEN.replace("| no |", "| yes |"))
    out, ran = _run(monkeypatch, at, "--print", "--replace")
    assert out.exit_code != 0 and not ran and "QUES-A" in out.output


def test_a_lead_that_checks_its_own_checkout_does_not_stop_itself(monkeypatch, tmp_path, live):
    at = _checkout(monkeypatch, tmp_path)
    own = {"id": "9c63d18b-24a7", "name": "search-lead", "state": "working", "checkout": str(at), "lead": True}
    live.append(own)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", own["id"])
    out, _ = _run(monkeypatch, at, "--print", "--no-panes")
    assert out.exit_code == 0, out.output

    live.append({**own, "id": "f6a4fba2-e643"})
    out, ran = _run(monkeypatch, at, "--print", "--no-panes")
    assert out.exit_code != 0 and not ran
    assert "f6a4fba2" in out.output and "9c63d18b" not in out.output

    live[:] = [own]
    for unset in (lambda: monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", ""),
                  lambda: monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")):
        unset()
        out, ran = _run(monkeypatch, at, "--print", "--no-panes")
        assert out.exit_code != 0 and not ran and "9c63d18b" in out.output


@pytest.mark.parametrize("project, folder, name", [
    ("walter-worker", "walter-worker-ui", "walter-worker-ui-swarm"), ("walter-worker", "walter-worker", "walter-worker-swarm"),
    ("walter-worker", "prd-backfill", "walter-worker-prd-backfill-swarm"), ("app", "apples", "app-apples-swarm"),
    ("my.shop", "pay:1", "my_shop-pay_1-swarm"), ("", "search", "search-swarm")])
def test_the_teammates_session_names_the_project_once(project, folder, name):
    from ww import lead
    assert lead.team_session(f"/any/{folder}", project) == name
