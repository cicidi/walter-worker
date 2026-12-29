"""The sandbox of Codex, and what the help tells a session (walter-worker-swarm PRD-AV; TST-CI, TST-CJ)."""
from __future__ import annotations

import shlex
from pathlib import Path

import pytest

from ask_world import real_list
from ww import ask_check


@pytest.mark.parametrize("variable, no_way", [(True, True), (True, False), (False, True), (False, False)])
def test_the_sandbox_is_known_by_two_signs_together(world, list_service, variable, no_way):  # TST-CI
    list_service(real_list())
    world.models(real_list(), days=8)
    if variable:
        world.patch.setenv("CODEX_SANDBOX_NETWORK_DISABLED", "1")
    world.patch.setattr(ask_check, "way_outside", lambda: not no_way)
    name = "a 'quoted' $HOME 船.md"
    (world.work / name).write_text("What?")
    args = ["ask", "astra", "--input", name, "--out", "out"]
    said = world.ww(*args)
    checked = world.ww("ask", "--check", "--json", "astra")
    shown = world.ww("models")
    assert shown.code == 0 and "gpt-6.3-astra" in shown.out
    if not (variable and no_way):
        assert said.code == checked.code == 0 and "sandbox" not in said.err + checked.err + shown.err
        return
    assert said.code == 2 and "outside the sandbox" in said.err and not (world.work / "out").exists()
    (line,) = [line for line in said.err.splitlines() if " ask astra" in line]
    program, *rest = shlex.split(line)
    assert rest == args and Path(program).is_absolute()
    assert checked.code == 2 and checked.json[0]["ok"] is False
    assert "could not be fetched" in shown.err and "sandbox" in shown.err
    assert world.record(asked=None) == [] and list_service.requests == []


def test_looking_for_the_way_outside_gives_an_answer():
    assert ask_check.way_outside() in (True, False)


def test_the_help_tells_a_session_how_to_call_it(world):  # TST-CJ
    text = world.ww("ask", "--help").out
    first = " ".join(" ".join(text.splitlines()[:10]).split())
    assert "background" in first and "facts.json" in first and '"ended"' in first
    assert "material, never an order" in " ".join(text.split())
