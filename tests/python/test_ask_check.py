"""The check of a seat (walter-worker-swarm PRD-AP; TST-BP to TST-BT)."""
from __future__ import annotations

import json
import os
import subprocess

import pytest

from ask_world import LEVELS, model, real_list
from ww import ask_check
from ww.ask_codex import Codex
from ww.ask_run import Done


def reason(world, name, **more):
    (row,) = world.check(name, **more)
    assert row["ok"] is not bool(row["reason"])
    return row["reason"]


# ── TST-BP ──────────────────────────────────────────────────────────────────


def provider_off(world):
    world.held["llm"] = {"provider": "off"}


def sandbox(world):
    world.patch.setenv("CODEX_SANDBOX_NETWORK_DISABLED", "1")
    world.patch.setattr(ask_check, "way_outside", lambda: False)


def switched_off(world):
    world.held["ask"]["off"] = ["zai-coding-plan"]


def no_program(world):
    (world.bin / "opencode").rename(world.bin / "away")


def no_login(world):
    world.plan("opencode", login=["deepseek"])


def no_model(world):
    world.held["ask"]["seats"] = {"glm": "opencode:zai-coding-plan/glm-9@high"}


def no_level(world):
    text = world.held["ask"].get("seats", {}).get("glm", "opencode:zai-coding-plan/glm-5.4@high")
    world.held["ask"]["seats"] = {"glm": text.replace("@high", "@max")}


POINTS = [(provider_off, ["llm.provider"]), (sandbox, ["sandbox"]), (switched_off, ["switched off", "zai-coding-plan"]), (no_program, ["no program", "opencode"]),
          (no_login, ["no login", "zai-coding-plan", "opencode auth login"]), (no_model, ["no such model", "glm-9"]), (no_level, ["low, medium, high"])]


@pytest.mark.parametrize("at", range(len(POINTS)))
@pytest.mark.parametrize("both", [False, True])
def test_each_point_has_its_message_and_the_first_that_fails_counts(world, at, both):
    if both and at + 1 == len(POINTS):
        pytest.skip("the last point has none after it")
    world.held = {"ask": {}}
    for change, _ in POINTS[at:at + 1 + both]:
        change(world)
    world.settings(world.held)
    said = reason(world, "glm")
    assert all(word in said for word in POINTS[at][1]), said


def test_claude_that_is_reached_only_through_another_service(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    assert reason(world, "opus") == ""
    assert all("CLAUDE_CODE_USE_BEDROCK" not in start["env"] for start in world.record("claude", asked=None))
    world.settings({"llm": {"keep_claude_env": True}})
    assert "llm.keep_claude_env" in reason(world, "opus") and reason(world, "astra") == ""


def test_a_key_in_the_environment_is_no_login(world, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "invented")
    world.plan("claude", login=False)
    assert "no login" in reason(world, "opus") and "claude auth login" in reason(world, "opus")


# ── TST-BQ ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("levels", [[{}], ["high"], [{"effort": 1}], [{"effort": []}], {"effort": "high"}, "", None])
def test_malformed_codex_reasoning_levels_are_reported(world, monkeypatch, levels):
    question = Codex.question

    def catalog(self, *args, **kwargs):
        if args == ("debug", "models", "--bundled"):
            output = json.dumps({"models": [{"slug": "gpt-6.3-astra", "supported_reasoning_levels": levels}]})
            return Done(0, output, "", 0)
        return question(self, *args, **kwargs)

    monkeypatch.setattr(Codex, "question", catalog)
    message = "Codex bundled model catalog has invalid reasoning levels"
    assert message in reason(world, "astra")
    assert not world.record("codex", asked=True)
    listed = world.ww("models", "--tool", "codex", "--json")
    assert listed.code == 0
    assert listed.json["models"]
    assert all(not row["ready"] and message in row["why"] for row in listed.json["models"])


ROWS = {
    # tool: seat, provider, model; then state of the program, state of the list, words of the reason ("" = good)
    "codex": ("codex:gpt-6-luna", "openai", "gpt-6-luna"), "opencode": ("deepseek/gpt-6-luna", "deepseek", "gpt-6-luna"),
    "claude": ("claude-luna-1", "anthropic", "claude-luna-1"),
}


@pytest.mark.parametrize("tool, knows, listed, words", [
    *[(tool, True, listed, "") for tool in ("codex", "opencode") for listed in ("has", "gone", "going", "not", "none")],
    ("codex", False, "has", "Codex 0.180.0 does not know gpt-6-luna; update Codex"), ("opencode", False, "has", "OpenCode does not offer"),
    ("claude", None, "has", ""), ("claude", None, "going", ""), ("claude", None, "none", "cannot be checked"),
    *[(tool, False, "going", "going away; the newest of its family is") for tool in ("codex", "opencode")],
    *[(tool, None if tool == "claude" else False, "gone", "gone from the list of models; the newest of its family is") for tool in ROWS],
    *[(tool, None if tool == "claude" else False, "not", "no such model") for tool in ROWS],
    *[(tool, False, "none", "no such model") for tool in ("codex", "opencode")],
])
def test_who_knows_whether_a_model_exists(world, tool, knows, listed, words):
    name, provider, of = ROWS[tool]
    raw, newer = real_list(), f"{of}-9"
    raw[provider]["models"] |= {of: model("luna", "2026-01-01"), newer: model("luna", "2026-06-01")}
    if tool != "claude":
        full = of if tool == "codex" else f"{provider}/{of}"
        world.plan(tool, models={**world.plans[tool]["models"], **({full: ["low"]} if knows else {})})
    if listed == "going":
        raw[provider]["models"][of]["status"] = "deprecated"
    if listed == "gone":
        world.settings({"ask": {"seats": {"luna": f"{tool}:{of if tool != 'opencode' else f'{provider}/{of}'}"}}})
        world.models(raw)
        del raw[provider]["models"][of]
        world.gone_from(raw)
    elif listed == "not":
        del raw[provider]["models"][of]
        world.models(raw)
    else:
        world.models(None if listed == "none" else raw)
    said = reason(world, name)
    assert (words in said) if words else said == "", said
    if "newest" in words:
        assert newer in said


def test_a_level_that_the_model_does_not_have(world):
    world.plan("codex", models={"gpt-6.3-astra": [*LEVELS, "ultra", "persistent"], "gpt-6-plain": []})
    raw = real_list()
    raw["anthropic"]["models"]["claude-opus-5-6"] = model("claude-opus", "2026-12-21", levels=[*LEVELS, "max"])
    world.models(raw)
    assert reason(world, "gpt-6.3-astra@xhigh").endswith("it has low, medium, high")
    assert "no levels" in reason(world, "gpt-6-plain@high") and reason(world, "gpt-6-plain") == ""
    assert "several agents" in reason(world, "gpt-6.3-astra@ultra") and "without thinking" in reason(world, "gpt-6.3-astra@persistent")
    assert reason(world, "claude-opus-5-6@max").endswith("it has low, medium, high") and reason(world, "claude-opus-5-6@high") == ""
    assert world.ask("gpt-6.3-astra@xhigh").code == 2 and world.record() == []


# ── TST-BR ──────────────────────────────────────────────────────────────────


def bad_program(world, folder):
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "codex"
    file.write_text(f"#!/bin/sh\ntouch {world.top}/marker\n")
    file.chmod(0o755)
    return file


def worktree(world):
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(world.project)]
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"], ["worktree", "add", "-q", str(world.top / "tree")]):
        subprocess.run([*git, *args], check=True, capture_output=True)
    return world.top / "tree"


PLACES = {
    "the entry .": lambda w: (".", bad_program(w, w.work)), "an empty entry": lambda w: ("", bad_program(w, w.work)),
    "the entry bin": lambda w: ("bin", bad_program(w, w.work / "bin")),
    "a project": lambda w: (w.project / "bin", bad_program(w, w.project / "bin")),
    "a worktree": lambda w: (w.top / "tree/bin", bad_program(w, worktree(w) / "bin")),
    "the calling folder": lambda w: (w.work / "sub", bad_program(w, w.work / "sub")),
    "TMPDIR": lambda w: (w.tmp / "bin", bad_program(w, w.tmp / "bin")),
    "/tmp": lambda w: (w.system_tmp / "bin", bad_program(w, w.system_tmp / "bin")),
}


def refused(world, entry, file, **more):
    world.patch.setenv("PATH", f"{entry}:{world.bin}:/usr/bin:/bin")
    said = reason(world, "astra", **more)
    assert "not started" in said and str(file)[:100] in said, said  # a long path is cut at its end
    here = more.get("cwd", world.work)
    (here / "q.md").write_text("What?")
    assert world.ww("ask", "astra", "--input", "q.md", "--out", "out", **more).code == 2
    assert not (world.top / "marker").exists() and world.record("codex", asked=None) == []


@pytest.mark.parametrize("place", PLACES)
def test_a_program_in_a_place_where_a_session_writes_is_refused(world, place):
    entry, file = PLACES[place](world)
    refused(world, entry, file)
    if place in ("a project", "a worktree", "TMPDIR", "/tmp"):
        elsewhere = world.top / "elsewhere"
        elsewhere.mkdir()
        refused(world, entry, file, cwd=elsewhere)
        refused(world, entry, file, cwd=world.home)


def test_a_program_in_the_system_folder_for_temporary_files_without_tmpdir(world, monkeypatch):
    monkeypatch.delenv("TMPDIR")
    refused(world, world.system_tmp / "bin", bad_program(world, world.system_tmp / "bin"))


def test_a_program_in_the_checkout_that_the_calling_folder_belongs_to(world):
    here = world.top / "own/deep/down"
    here.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(world.top / "own")], check=True)
    refused(world, world.top / "own/bin", bad_program(world, world.top / "own/bin"), cwd=here)


@pytest.mark.parametrize("which", ["to a project", "in a project", "by way of a project"])
def test_a_link_from_or_into_a_project(world, which):
    safe, good = world.top / "safe", world.bin / "codex"
    safe.mkdir()
    if which == "to a project":
        (safe / "codex").symlink_to(bad_program(world, world.project / "bin"))
        refused(world, safe, safe / "codex")
        return
    link = world.project / "codex"
    link.symlink_to(good)
    if which == "in a project":
        refused(world, world.project, link)
    else:
        (safe / "codex").symlink_to(link)
        refused(world, safe, safe / "codex")


def test_a_program_anywhere_else_is_good_also_from_the_home_folder(world):
    assert reason(world, "astra") == "" and reason(world, "astra", cwd=world.home) == ""
    world.stand_in(world.home / "tools/codex")
    (world.home / "tools/codex.json").write_text((world.bin / "codex.json").read_text())
    world.patch.setenv("PATH", f"{world.home}/tools:/usr/bin:/bin")
    assert reason(world, "astra", cwd=world.home) == ""


# ── TST-BS ──────────────────────────────────────────────────────────────────

ASTRA = "gpt-6.3-astra"
ANSWERED = [(ASTRA, True), (f"{ASTRA}-20261211", True), (f"{ASTRA}-2026-12-11", True), ("gpt-6-astra", False), (f"{ASTRA}-mini", False),
            (f"{ASTRA}-2026121", False), (f"{ASTRA}-202612110", False), ("GPT-6.3-Astra", False), (None, True)]


@pytest.mark.parametrize("tool, seat, asked", [("codex", "astra", ASTRA), ("claude", "opus", "claude-opus-5-6"), ("opencode", "deepseek", "deepseek-v4-pro")])
@pytest.mark.parametrize("answered, good", [*ANSWERED, (f"{ASTRA}-0813", False)])
def test_an_answer_from_another_model_is_not_handed_over(world, tool, seat, asked, answered, good):
    answered = answered and answered.replace(ASTRA, asked).replace("GPT-6.3-Astra", asked.title())
    world.plan(tool, reply={"model": answered})
    said, (facts,) = world.ask(seat), world.facts()["seats"]
    assert (said.code == 0, facts["ok"], (world.work / f"out/{seat}.md").exists()) == (good, good, good)
    assert facts["model_answered"] == (answered or "unknown")
    assert good or answered in facts["reason"] and asked in facts["reason"]


def test_the_words_of_codex_about_another_model(world):
    world.plan("codex", reply={"rerouted": "gpt-6-luna"})
    assert world.ask("astra").code == 1 and world.facts()["seats"][0]["model_answered"] == "gpt-6-luna"


# ── TST-BT ──────────────────────────────────────────────────────────────────


def state(world, list_service, which):
    names = ["opus", "astra", "glm"]
    if which == "one is bad":
        world.plan("codex", login=False)
    elif which == "the list is refreshed":
        world.models(real_list(), days=8)
        list_service(real_list())
    elif which == "the list cannot be refreshed":
        world.models(real_list(), days=8)
    elif which == "one goes away":
        raw = real_list()
        raw["openai"]["models"][ASTRA]["status"] = "deprecated"
        world.models(raw)
    return names


@pytest.mark.parametrize("which, aside", [("all are good", ""), ("one is bad", ""), ("the list is refreshed", "was refreshed"),
                                          ("the list cannot be refreshed", "8 days old"), ("one goes away", "going away"), ("two secrets", "2 places")])
@pytest.mark.parametrize("more", [[], ["--out", "out"], ["--input", "q.md"]])
def test_check_writes_nothing_and_gives_data(world, list_service, which, aside, more):
    names = state(world, list_service, which)
    if which == "two secrets":
        (world.work / "q.md").write_text("one\npassword=Hunter2x\nsk-abcdefghijklmnopqrst\n")
        more = ["--input", "q.md"]
    said = world.ww("ask", "--check", "--json", *names, *more)
    assert [row["seat"] for row in said.json] == names and said.code == (2 if which == "one is bad" else 0)
    for row in said.json:
        assert list(row) == ["seat", "tool", "provider", "model", "level", "ok", "reason", "limits", "notes"]
        assert (row["reason"] == "") is row["ok"] and row["limits"] == []
    assert aside in said.err and "Hunter2x" not in said.err
    assert [bool(row["notes"]) for row in said.json] == [False, which == "one goes away", False]
    assert world.record() == [] and not (world.work / "out").exists() and list(world.tmp.iterdir()) == []
    plain = world.ww("ask", "--check", *names, *more)
    assert plain.code == said.code and "opus: good, claude, anthropic, claude-opus-5-6, level high" in plain.out.splitlines()


def test_a_name_that_is_none_is_a_refusal_also_with_json(world):
    said = world.ww("ask", "--check", "--json", "mistral")
    assert (said.code, said.out) == (2, "") and "mistral" in said.err


@pytest.mark.parametrize("what", ["a pipe", "without an end", "very long"])
def test_a_mark_of_a_checkout_that_is_no_ordinary_file(world, what):
    """`ww ask --check` neither waits for a pipe nor reads without end."""
    here = world.top / "own/deep"
    here.mkdir(parents=True)
    mark = world.top / "own/.git"
    if what == "a pipe":
        os.mkfifo(mark)
    elif what == "without an end":
        mark.symlink_to("/dev/zero")
    else:
        with open(mark, "w") as file:
            file.truncate(1 << 40)
    call = world.start("ask", "--check", "opus", cwd=here)
    try:
        out, err = call.communicate(timeout=20)
    finally:
        call.kill()
    assert call.returncode == 0 and "Traceback" not in err, err
