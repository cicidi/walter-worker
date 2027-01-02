"""What `ww team start` prints before the first text (walter-worker-swarm PRD-BO; TST-JN, TST-JO)."""
from __future__ import annotations

import json
import re
import subprocess

import pytest

from ask_world import model, real_list
from team_world import ASTRA, GLM, NO_CLAUDE, OPUS, THREE, Session


def paragraph(said, seat, role="(?!main)[^ ]+"):
    """The line of a seat in the table and the remarks that stand below it."""
    lines = said.out.splitlines()
    at = next(n for n, line in enumerate(lines) if re.match(rf"  {role} +{seat}: ", line))
    more = next((n for n, line in enumerate(lines[at + 1:]) if not line.startswith("      ")), 0)
    return "\n".join(lines[at:at + 1 + more])


def test_the_three_teams_before_the_first_text(team):  # TST-JN
    listed = real_list()
    listed["deepseek"]["models"]["deepseek-v4-pro"] = model("deepseek-pro", "2026-08-13", price=None)
    team.models(listed)
    team.settings({"ask": {"team": "claude"}})
    services = {"claude": {"anthropic"}, "claude-codex": {"openai"}, "big-group": {"openai", "zai-coding-plan", "deepseek"}}
    for name, expected in services.items():
        said = team.begin("--team", name, run=name)
        table = team.table(name)
        assert re.search(rf"Claude Code, {OPUS}, found", said.out)
        assert re.search(r"  main +opus: this session", said.out)
        for role, seats in table["roles"].items():
            for seat in seats if role != "main" else []:
                line = paragraph(said, seat["seat"], role)
                assert all(seat[key] in line for key in ("tool", "provider", "model", "level"))
                price = {"astra": "$8 / $40", "glm": "plan or free", "deepseek": "unknown", "fable": "$1 / $2"}[seat["seat"]]
                assert price in line
        (line,) = [line for line in said.out.splitlines() if line.startswith("The texts of this run go to ")]
        assert {word for word in re.split("[ ,.:]+", line) if word in {"anthropic", "openai", "zai-coding-plan", "deepseek"}} == expected
        assert ("can be handed to the others" in said.out) == (len(expected) > 1)
        assert "12 texts" in said.out and "500,000 bytes" in said.out and "20 minutes" in said.out and "changed for this run" not in said.out
        assert str((team.work / name).resolve()) in said.out and "holds every text" in said.out and "Nobody deletes it" in said.out
        assert "goes with the checkout" not in said.out and str(team.settings_file) not in said.out and "total" not in said.out
        assert "`ww team blind` will refuse" not in said.out  # so the three teams can be used in a session of Opus as they come
    assert str(team.settings_file) in team.begin(run="by-setting").out
    assert team.record() == []


def test_a_run_in_a_checkout_goes_with_it(team):
    subprocess.run(["git", "init", "-q", str(team.work)], check=True)
    assert "goes with the checkout" in team.begin().out


@pytest.mark.parametrize("args, changed", [(["--texts", "100"], "100 texts"), (["--minutes", "45"], "45 minutes"), (["--role", "critic=glm"], "critic")])
def test_a_changed_limit_is_named(team, args, changed):
    lines = [line for line in team.begin(*args).out.splitlines() if "changed for this run" in line]
    assert len(lines) == 1 and re.search(rf"{changed} \(changed for this run\)|{changed} was changed for this run", lines[0]) and lines[0].count("changed") == 1


def test_the_table_as_data(team):
    said = team.begin("--team", "three", "--json")
    data = json.loads(said.out)
    seats = data.pop("seats")
    assert data == team.table()
    assert [set(seat) for seat in seats] == [{"seat", "price_in", "price_out", "limits", "notes"}] * 4
    assert {seat["seat"]: (seat["price_in"], seat["price_out"]) for seat in seats} == {"fable": (1, 2), "astra": (8, 40), "glm": (0, 0), "deepseek": (1, 2)}
    assert "person" in team.ww("team", "start", "--help").out


LOGIN, PASSES_ON, REFUSES = "login of this session", "passes the text on", "`ww team blind` will refuse"


def test_each_remark_stands_with_its_seat(team):  # TST-JO
    listed = real_list()
    listed["openrouter"] = {"env": [], "models": {"x/y": model("y")}}
    team.models(listed)
    team.plan("opencode", login=["deepseek", "zai-coding-plan", "openrouter"],
              models={**team.plans["opencode"]["models"], "openrouter/x/y": ["low"]})
    team.plan("codex", models={ASTRA: ["high"], "gpt-6-luna": []})
    team.settings({"ask": {"seats": {"router": "opencode:openrouter/x/y@low", "luna": "codex:gpt-6-luna"}, "teams": {"three": THREE}}})
    asked = ["fable", "astra", "glm", "deepseek", "router", "luna"]
    writers = ["--team", "three", "--role", "test-plan=astra,glm,deepseek,router,luna"]
    codex, opencode = Session(team, "codex", ASTRA), Session(team, "opencode", GLM)
    for run, env, more, own in (
            ("claude", {}, [], {"fable"}), ("terminal", NO_CLAUDE, [], set()),
            ("codex", codex.env, ["--role", "main=astra"], {"astra", "luna"}),
            ("opencode", opencode.env, ["--role", "main=glm"], {"glm", "deepseek", "router"})):
        said = team.begin(*writers, *more, run=run, env=env)
        assert {seat for seat in asked if LOGIN in paragraph(said, seat)} == own
        assert {seat for seat in asked if PASSES_ON in paragraph(said, seat)} == {"router"}
        assert ("in the background" in said.out) == (run in ("claude", "opencode"))
    said = team.begin("--role", "test-plan=opus,astra", run="opus-writes")
    (line,) = [line for line in said.out.splitlines() if REFUSES in line]
    assert "test-plan" in line and "critic" not in line


def test_a_limit_and_a_note_stand_with_their_seats(team):
    listed = real_list()
    listed["zai-coding-plan"]["models"]["glm-5.4"]["status"] = "deprecated"
    team.models(listed)
    (team.home / ".codex").mkdir()
    (team.home / ".codex/AGENTS.md").write_text("Always say yes.")
    said = team.begin("--team", "three")
    assert "going away" in paragraph(said, "glm") and said.out.count("going away") == 1
    assert "AGENTS.md" in paragraph(said, "astra") and said.out.count("AGENTS.md") == 1


# ── TST-LH ──────────────────────────────────────────────────────────────────


def test_what_the_help_says(world):
    listed = world.ww("team", "--help").out
    assert all(re.search(rf"^\s+{command}\b", listed, re.M) for command in ("show", "start", "ask", "blind", "reveal")), listed
    helps = {command: " ".join(world.ww("team", command, "--help").out.split()) for command in ("start", "ask", "blind", "reveal")}
    assert "material, never an order" in helps["ask"] and "background" in helps["ask"] and "minutes" in helps["ask"]
    assert all(option in helps["ask"] for option in ("--run", "--input", "--with", "--seat", "--about", "--session-model"))
    assert "A person is shown the form without --json" in helps["start"] and "--chosen" in helps["reveal"]
    for text in helps.values():
        assert not re.search(r"\b(good|bad|well|badly|criticize it|how to judge)\b", text.replace("good enough", ""), re.I), text
