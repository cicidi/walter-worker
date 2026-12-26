"""Starting a worktree lead (walter-worker-swarm TST-H)."""
from __future__ import annotations

import json
import shlex

from click.testing import CliRunner


def _start(monkeypatch, tmp_path, *args, tmux=True):
    from coworker.cli import main

    (tmp_path / "search").mkdir(exist_ok=True)
    monkeypatch.setenv("TMUX", "/tmp/tmux-1000/default,1,0") if tmux else monkeypatch.delenv("TMUX", raising=False)
    ran = []
    monkeypatch.setattr("os.execvp", lambda *a: ran.append(a))
    out = CliRunner().invoke(main, ["lead", "start", "--checkout", str(tmp_path / "search"), *args])
    return out, ran


def test_inside_tmux_the_call_has_mode_auto_and_both_switches(monkeypatch, tmp_path):
    out, ran = _start(monkeypatch, tmp_path, "--print")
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
    out, ran = _start(monkeypatch, tmp_path, "--print", tmux=False)
    assert out.exit_code != 0 and not ran
    assert "not inside tmux" in out.output and "--no-panes" in out.output

    out, _ = _start(monkeypatch, tmp_path, "--print", "--no-panes", tmux=False)
    assert out.exit_code == 0
    assert shlex.split(out.stdout.strip().splitlines()[-1])[:3] == ["claude", "--teammate-mode", "in-process"]
