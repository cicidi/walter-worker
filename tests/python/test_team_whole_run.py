"""A whole run of each team, with names of roles only (walter-worker-swarm PRD-BM, PRD-BP, PRD-BR, PRD-BS, PRD-BU; TST-LG)."""
from __future__ import annotations

import subprocess
from collections import Counter
from pathlib import Path

import pytest


def files(*tops: Path, leave: tuple[Path, ...] = ()) -> dict[str, bytes]:
    return {str(file): file.read_bytes() for top in tops for file in top.rglob("*")
            if file.is_file() and not file.is_symlink() and not any(file.is_relative_to(out) for out in leave)}


@pytest.mark.parametrize("name", ["claude", "claude-codex", "big-group"])
def test_each_team_from_the_start_to_the_end(team, name):
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(team.work)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "q.md"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
    team.write("spec.md", "# A spec\n\nIt says what is built.\n")
    subprocess.run([*git, "add", "spec.md"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "spec"], check=True)
    head = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout
    leave = (team.run, team.home / ".ww", team.work / ".git")
    before, settings = files(team.work, team.home, team.tmp, leave=leave), team.settings_file.read_bytes()

    def ok(*args: str) -> str:
        said = team.world.ww(*args)
        assert said.code == 0, (args, said.err)
        return said.out

    ok("team", "start", "run", "--team", name)
    first = ok("team", "ask", "critic", "--run", "run", "--input", team.write("review.md", "Criticize the spec."), "--with", "spec.md")
    answers = sorted((Path(first.splitlines()[0])).glob("*.md"))
    team.write("points.md", "Point 1 is taken, point 2 is not.")
    ok("team", "ask", "critic", "--run", "run", "--input", team.write("again.md", "Here are my answers."), "--with", "spec.md",
       *(part for answer in answers for part in ("--with", str(answer))), "--with", "points.md")
    plans = ok("team", "ask", "test-plan", "--run", "run", "--input", team.write("plan.md", "Write a test plan."), "--with", "spec.md")
    if name == "big-group":
        blind = ok("team", "blind", f"run/{Path(plans.splitlines()[0]).name}").splitlines()[0]
        ok("team", "reveal", blind, "--chosen", "A")
    after = files(team.work, team.home, team.tmp, leave=leave)
    written = {str(team.work / name) for name in ("review.md", "points.md", "again.md", "plan.md")}
    assert {file: after.get(file) for file in before} == before and set(after) - set(before) == written
    assert team.settings_file.read_bytes() == settings
    assert subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout == head
    assert subprocess.run([*git, "status", "--porcelain"], check=True, capture_output=True, text=True).stdout.split() == [
        part for file in ("again.md", "plan.md", "points.md", "review.md") for part in ("??", file)]
    starts = Counter((start["tool"], tuple(start["args"]), start["text"]) for start in team.record())
    assert starts and max(starts.values()) == 1
    steps = sorted(p.name for p in team.run.iterdir() if p.is_dir())
    assert steps == ["01-critic", "02-critic", "03-test-plan", *(["blind-1"] if name == "big-group" else [])]
