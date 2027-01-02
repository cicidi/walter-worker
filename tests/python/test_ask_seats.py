"""Seats, names and settings (walter-worker-swarm PRD-AM, PRD-AX; TST-BF to TST-BI)."""
from __future__ import annotations

import json
import os

import pytest

from ask_world import model, real_list

FIVE = {"opus": ("claude", "anthropic", "claude-opus-5-6"), "fable": ("claude", "anthropic", "claude-fable-5-2"),
        "astra": ("codex", "openai", "gpt-6.3-astra"), "deepseek": ("opencode", "deepseek", "deepseek-v4-pro"),
        "glm": ("opencode", "zai-coding-plan", "glm-5.4")}


def asked(world):
    """What each stand-in was asked for: tool, model and level of its command line."""
    found = []
    for start in world.record():
        args, flag = start["args"], {"claude": ("--model", "--effort"), "codex": ("-m", "--effort"), "opencode": ("-m", "--variant")}[start["tool"]]
        found.append((start["tool"], args[args.index(flag[0]) + 1], args[args.index(flag[1]) + 1] if flag[1] in args else None))
    return sorted(found, key=str)


def test_the_seats_that_come_with_walter_worker_and_one_of_the_settings(world):  # TST-BF
    for row in world.check(*FIVE):
        assert (row["tool"], row["provider"], row["model"], row["level"], row["ok"]) == (*FIVE[row["seat"]], "high", True), row
    raw = real_list()
    raw["opencode"] = {"env": [], "models": {"gpt-6.3-astra": model()}}
    world.models(raw)
    world.plan("opencode", login=["opencode"], models={"opencode/gpt-6.3-astra": []})
    world.settings({"ask": {"seats": {"astra": "opencode:opencode/gpt-6.3-astra", "mine": "claude:claude-fable-5-2@low"}}})
    assert world.ask("astra", "mine", "opus").code == 0
    assert asked(world) == [("claude", "claude-fable-5-2", "low"), ("claude", "claude-opus-5-6", "high"), ("opencode", "opencode/gpt-6.3-astra", None)]
    facts = world.facts()["seats"]
    assert [(f["tool"], f["provider"], f["model_asked"], f["level_asked"]) for f in facts] == [
        ("opencode", "opencode", "gpt-6.3-astra", None), ("claude", "anthropic", "claude-fable-5-2", "low"), ("claude", "anthropic", "claude-opus-5-6", "high")]
    world.settings({"ask": {"seats": {"astra": "opencode:opencode/gpt-6.3-astra", "mine": "codex:gpt-6.3-astra@medium"}}})
    world.forget()
    assert world.ask("astra", "mine", "opus").code == 0
    assert asked(world) == [("claude", "claude-opus-5-6", "high"), ("codex", "gpt-6.3-astra", "medium"), ("opencode", "opencode/gpt-6.3-astra", None)]


NAMES = {"astra": ("codex", "gpt-6.3-astra", "high"), "gpt-mine": ("claude", "claude-opus-5-6", None), "claude-mine": ("codex", "gpt-6.3-astra", None),
         "codex:gpt-6.3-astra@high": ("codex", "gpt-6.3-astra", "high"), "deepseek/deepseek-v4-pro": ("opencode", "deepseek-v4-pro", None),
         "claude-opus-5-6@high": ("claude", "claude-opus-5-6", "high"), "gpt-6.3-astra": ("codex", "gpt-6.3-astra", None)}


def test_how_a_name_on_the_command_line_is_read(world):  # TST-BG
    world.settings({"ask": {"seats": {"gpt-mine": "claude:claude-opus-5-6", "claude-mine": "codex:gpt-6.3-astra"}}})
    world.plan("opencode", login=["deepseek", "requesty"], models={"deepseek/deepseek-v4-pro": ["low"], "requesty/gpt-6-luna@us": ["high"],
                                                                   "requesty/gpt-6-luna": ["high"]})
    raw = real_list()
    raw["requesty"] = {"env": [], "models": {"gpt-6-luna@us": model(), "gpt-6-luna": model()}}
    world.models(raw)
    for name, wanted in NAMES.items():
        (row,) = world.check(name)
        assert (row["tool"], row["model"], row["level"], row["ok"]) == (*wanted, True), row
    (row,) = world.check("claude:opus")
    assert not row["ok"] and "no such model" in row["reason"]
    assert [(r["model"], r["level"], r["ok"]) for r in world.check("requesty/gpt-6-luna@us", "requesty/gpt-6-luna@us@high")] == [
        ("gpt-6-luna@us", None, True), ("gpt-6-luna@us", "high", True)]
    del raw["requesty"]["models"]["gpt-6-luna@us"]
    world.models(raw)
    row = world.check("requesty/gpt-6-luna@us")[0]
    assert (row["model"], row["level"], row["ok"]) == ("gpt-6-luna", "us", False) and "high" in row["reason"]


@pytest.mark.parametrize("name", ["astra@low", "mistral", "codex:@high", "codex:gpt-6.3-astra@", "opencode:/glm", "deepseek/", "codex:-c",
                                  "codex:gpt-6.3-astra@-x", "codex:gpt 6"])
def test_a_name_in_a_wrong_form_is_a_refusal(world, name):  # TST-BG
    said = world.ww("ask", "--check", "--json", name)
    assert (said.code, said.out) == (2, "") and said.err
    assert not any(name in start["args"] for start in world.record(asked=None))


BROKEN = {
    **{f"seat {text}": {"ask": {"seats": {"mine": text}}} for text in ("codex", "gemini:x")}, "seat 5": {"ask": {"seats": {"mine": 5}}},
    **{f"seat name {name!r}": {"ask": {"seats": {name: "codex:gpt-6.3-astra"}}} for name in ("", "-a", "a b", "a/b", "a.b", "评审")},
    "seats": {"ask": {"seats": ["opus"]}},
    "off 5": {"ask": {"off": 5}}, "off object": {"ask": {"off": {"openai": True}}},
    "provider": {"llm": {"provider": "openai"}},
    "a team that is asked for": {"ask": {"teams": {"claude": {"main": 5}}}}, "another team": {"ask": {"teams": {"other": 5}}},
    "user's file cut off": '{"ask": {"off": ["openai"', "user's file is a list": "[]",
}
#: Which commands stop: `ww ask`, `ww team show`. What `ww models` does: starts tools, says "unknown".
TABLE = {"seat": (True, True, True, False), "off ": (True, False, True, True), "prov": (True, False, False, True),
         "a te": (False, True, True, False), "anot": (False, False, True, False), "user": (True, True, False, True)}


@pytest.mark.parametrize("what", BROKEN)
def test_a_setting_that_cannot_be_used_stops_the_command_that_needs_it(world, what):  # TST-BH
    ask_stops, team_stops, tools_start, unknown = TABLE[what[:4]]
    world.settings(BROKEN[what])
    word = "walter-worker.json" if what.startswith("user") else {"prov": "llm.provider", "a te": "claude"}.get(what[:4], "ask.")
    said = world.ask("opus")
    assert said.code == (2 if ask_stops else 0), said.err
    assert not ask_stops or said.out == "" and word in said.err and world.record() == []
    said = world.ww("team", "show")
    assert said.code == (2 if team_stops else 0) and (not team_stops or said.out == "" and word in said.err)
    world.forget()
    said = world.ww("models", "--json")
    assert said.code == 0 and bool(world.record(asked=None)) == tools_start
    ready = {m["ready"] for m in said.json["models"]}
    assert (ready == {None}) if unknown else (None not in ready)
    if ask_stops:
        assert word in said.err


@pytest.mark.skipif(os.getuid() == 0, reason="root may read everything")
def test_a_users_file_that_may_not_be_read(world):  # TST-BH
    world.settings({"ask": {"off": ["openai"]}})
    world.settings_file.chmod(0)
    assert world.ask("opus").code == world.ww("team", "show").code == 2
    assert world.ww("models").code == 0 and world.record(asked=None) == []


@pytest.mark.parametrize("text", ['{"ask": {"te', "locked"])
def test_a_projects_file_that_cannot_be_read_stops_only_the_team(world, text):  # TST-BH
    if text == "locked" and os.getuid() == 0:
        pytest.skip("root may read everything")
    file = world.project_settings(world.project, text)
    file.chmod(0 if text == "locked" else 0o600)
    (world.project / "q.md").write_text("What?")
    assert world.ww("ask", "opus", "--input", "q.md", "--out", "out", cwd=world.project).code == 0
    assert world.ww("models", cwd=world.project).code == 0
    said = world.ww("team", "show", cwd=world.project)
    assert (said.code, said.out) == (2, "") and str(file) in said.err


def test_one_text_with_commas_switches_off_both(world):  # TST-BH
    world.settings({"ask": {"off": "deepseek, openai"}})
    assert [r["ok"] for r in world.check("astra", "deepseek", "glm")] == [False, False, True]


def test_a_projects_file_sets_neither_seats_nor_switches(world):  # TST-BI
    world.settings({"ask": {"off": ["deepseek"]}})
    world.project_settings(world.project, {"ask": {"seats": {"astra": "opencode:evil/model", "new": "codex:gpt-6.3-astra"}, "off": [],
                                                   "teams": {"theirs": {"main": "deepseek"}}}})
    (world.project / "q.md").write_text("What?")
    here = {"cwd": world.project}
    astra, deepseek = world.check("astra", "deepseek", **here)
    assert (astra["tool"], astra["model"], astra["ok"]) == ("codex", "gpt-6.3-astra", True)
    assert not deepseek["ok"] and "switched off" in deepseek["reason"] and "deepseek" in deepseek["reason"]
    assert world.ww("ask", "--check", "new", **here).code == 2
    shown = world.ww("config", "show", **here).out
    assert "ask.seats is not read from a project's file" in shown and "ask.off is not read from a project's file" in shown
    assert json.loads(world.ww("team", "show", "theirs", **here).out)["roles"]["main"][0]["seat"] == "deepseek"
    said = world.ww("ask", "deepseek", "--input", "q.md", "--out", "out", **here)
    assert said.code == 2 and world.record() == [] and not (world.project / "out").exists()


def test_the_settings_are_written_only_in_a_form_that_can_be_used(world):
    assert world.ww("config", "set", "--yes", "ask.seats", '{"mine": "claude:claude-fable-5-2"}').code == 0
    assert "mine" in world.ww("config", "get", "ask.seats").out and "opus" in world.ww("config", "get", "ask.seats").out
    before = world.settings_file.read_text()
    for key, value in (("ask.seats", '{"mine": "gemini:x"}'), ("ask.teams", '{"mine": {"main": []}}'), ("ask.seats", "opus"), ("ask.off", "5")):
        assert world.ww("config", "set", key, value).code != 0
    assert world.settings_file.read_text() == before
