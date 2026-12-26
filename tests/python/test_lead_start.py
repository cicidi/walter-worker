"""Starting a worktree lead (walter-worker-swarm TST-H, TST-V, TST-Z)."""
from __future__ import annotations

import json
import os
import shlex
import subprocess

from click.testing import CliRunner

DOCS = ("prd", "design", "impl-plan", "test-plan")


def _checkout(monkeypatch, tmp_path, name="search", folder=None):
    """A checkout a lead may work in: git, a feature in CLAUDE.local.md, its record and its four documents."""
    from coworker import config

    monkeypatch.setattr(config, "FEATURES_DIR", tmp_path / "features")
    at = folder or tmp_path / name
    at.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(at), "init", "-q", "-b", "master"], check=True)
    (at / "CLAUDE.local.md").write_text(f"<!-- FEATURE:{name} START -->\n<!-- FEATURE:{name} END -->\n")
    config.save_feature(config.FeatureConfig(name=name, description=""))
    for kind in DOCS:
        (at / "docs" / "features" / name / kind).mkdir(parents=True, exist_ok=True)
        (at / "docs" / "features" / name / kind / f"{name}-{kind}.md").write_text("# a document\n")
    return at


def _run(monkeypatch, folder, *args, tmux=True, typed=None):
    from coworker.cli import main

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
    (at / "docs" / "features" / "search" / "test-plan" / "search-test-plan.md").unlink()
    (at / "docs" / "features" / "search" / "prd" / "search-prd.md").unlink()
    out, ran = _run(monkeypatch, at, "--print")
    assert out.exit_code != 0 and not ran
    assert "no feature: search has no record" in out.output
    assert "no spec:" in out.output and "prd, test-plan" in out.output
    assert "design" not in out.output.split("no spec:")[1]

    (at / "CLAUDE.local.md").unlink()
    out, ran = _run(monkeypatch, at, "--print")
    assert out.exit_code != 0 and not ran
    assert "no feature context" in out.output and "CLAUDE.local.md" in out.output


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
