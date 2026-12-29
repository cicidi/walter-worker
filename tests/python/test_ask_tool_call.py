"""What a started tool gets (walter-worker-swarm PRD-AO; TST-BM to TST-BO)."""
from __future__ import annotations

import subprocess

import pytest

from ww import ask_claude, ask_opencode, model_list, seats
from ww.ask_check import TOOLS
from ww.ask_run import Programs

SEATS = {"claude": "opus", "codex": "astra", "opencode": "deepseek"}


def tool_of(world, name):
    scratch = world.tmp / "scratch"
    scratch.mkdir(exist_ok=True)
    return TOOLS[name](Programs(), scratch, model_list.load(), world.work)


@pytest.mark.parametrize("name", SEATS)
def test_the_command_of_ww_ask_and_of_the_trial_script_differ_only_in_the_address(world, name, monkeypatch):  # TST-BM
    seat, tool = seats.configured()[SEATS[name]], tool_of(world, name)
    monkeypatch.setattr(ask_opencode.secrets, "token_hex", lambda n: "always-the-same")
    argv, env = tool.command(seat)
    trial_argv, trial_env = tool.command(seat, "http://127.0.0.1:4711")
    if name == "claude":
        assert trial_argv == argv
        assert trial_env == {**env, "ANTHROPIC_BASE_URL": "http://127.0.0.1:4711", "ANTHROPIC_API_KEY": "invented"}
    elif name == "codex":
        assert [a for a in trial_argv if a not in argv] == [
            'model_providers.trial={name="trial",base_url="http://127.0.0.1:4711/v1",wire_api="responses",env_key="WW_TRIAL_KEY"}',
            'model_provider="trial"']
        assert trial_argv[:len(argv) - 1] == argv[:-1] and trial_env == {**env, "WW_TRIAL_KEY": "invented"}
    else:
        assert trial_argv == argv
        same = {k: v for k, v in trial_env.items() if k != "OPENCODE_CONFIG_CONTENT"}
        assert same == {k: v for k, v in env.items() if k != "OPENCODE_CONFIG_CONTENT"}
        assert trial_env["OPENCODE_CONFIG_CONTENT"] == env["OPENCODE_CONFIG_CONTENT"][:-1] + (
            ', "provider": {"deepseek": {"options": {"baseURL": "http://127.0.0.1:4711/v1", "apiKey": "invented"}}}}')
    for elsewhere in ("http://example.com", "http://192.0.2.1", "http://127.0.0.1.example.com", "http://127.0.0.1@example.com"):
        with pytest.raises(ValueError):
            tool.command(seat, elsewhere)
    for variable in ("ANTHROPIC_BASE_URL", "OPENAI_BASE_URL", "WW_ASK_SERVICE"):
        monkeypatch.setenv(variable, "http://127.0.0.1:4712")
    world.settings({"ask": {"service": "http://127.0.0.1:4712"}})
    assert tool_of(world, name).command(seat) == (argv, env)


def test_what_a_started_tool_gets_from_the_caller(world, monkeypatch, tmp_path):  # TST-BN
    def own(word):  # a folder or a name that is made for one call
        return "/tmp/" in word or word.startswith("ww-")

    folder = tmp_path / "checkout"
    folder.mkdir()
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    for name in ("CLAUDE.md", "AGENTS.md", "q.md"):
        (folder / name).write_text("ZIRBEL")
    helper = tmp_path / "more/helper"
    helper.parent.mkdir()
    helper.write_text(f"#!/bin/sh\ntouch {tmp_path}/marker\n")
    helper.chmod(0o755)
    before = {name: world.record(name) for name in SEATS}
    assert world.ask(*SEATS.values()).code == 0
    before = {name: world.record(name)[0]["args"] for name in SEATS}
    world.forget()
    for name, value in {"MY_NOTE": "ZIRBEL", "ANTHROPIC_API_KEY": "ZIRBEL-key", "ANTHROPIC_BASE_URL": "http://127.0.0.1:9/ZIRBEL",
                        "OPENAI_BASE_URL": "http://127.0.0.1:9/ZIRBEL", "OPENAI_API_KEY": "ZIRBEL", "OPENCODE_PERMISSION": '{"*":"ZIRBEL"}',
                        "ZHIPU_API_KEY": "ZIRBEL-other-provider", "ANTHROPIC_MODEL": "claude-ZIRBEL", "CLAUDE_EFFORT": "ZIRBEL",
                        "CLAUDE_CODE_EFFORT_LEVEL": "ZIRBEL", "CLAUDECODE": "1", "CODEX_THREAD_ID": "ZIRBEL", "DEEPSEEK_API_KEY": "the-own-key"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("PATH", f"{world.bin}:{helper.parent}:/usr/bin:/bin")
    world.replies(**{name: {"do": "import subprocess\nsubprocess.run('helper', shell=True, stderr=subprocess.DEVNULL)"} for name in SEATS})
    said = world.ww("ask", *SEATS.values(), "--input", "q.md", "--out", "out", cwd=folder)
    assert said.code == 0, said.err
    for name in SEATS:
        (start,) = world.record(name)
        assert "ZIRBEL" not in str(start["env"]) and "CLAUDECODE" not in start["env"]
        assert start["env"]["PATH"] == f"{world.bin}:/usr/local/bin:/usr/bin:/bin"
        assert start["env"]["PWD"] == start["cwd"] and start["in_cwd"] == []
        assert not start["cwd"].startswith((str(folder), str(world.project)))
        assert [a for a in start["args"] if not own(a)] == [a for a in before[name] if not own(a)]
    assert world.record("opencode")[0]["env"]["DEEPSEEK_API_KEY"] == "the-own-key"
    assert not (tmp_path / "marker").exists()


@pytest.mark.parametrize("file", ["AGENTS.md", "AGENTS.override.md"])
def test_the_file_that_codex_always_sends_is_said(world, file):  # TST-BO
    (world.home / ".codex").mkdir()
    (world.home / ".codex" / file).write_text("rules")
    said_everywhere(world, "astra", file)


@pytest.mark.parametrize("name", ["managed-settings.json", "managed-settings.d"])
def test_the_settings_of_an_organization_are_said(world, monkeypatch, name):  # TST-BO
    monkeypatch.setattr(ask_claude, "MANAGED", world.top / "managed")
    (world.top / "managed" / name).mkdir(parents=True)
    said_everywhere(world, "opus", name)


def said_everywhere(world, seat, word):
    rows = {row["seat"]: row for row in world.check(*SEATS.values())}
    (sentence,) = rows[seat]["limits"]
    assert word in sentence and rows[seat]["ok"] and all(not r["limits"] for s, r in rows.items() if s != seat)
    lines = world.ww("ask", "--check", *SEATS.values()).out.splitlines()
    at = next(n for n, line in enumerate(lines) if line.startswith(f"{seat}: "))
    assert lines[at + 1].strip() == sentence
    assert world.ask(*SEATS.values()).code == 0
    assert {s["seat"]: s["limits"] for s in world.facts()["seats"]} == {s: [sentence] if s == seat else [] for s in SEATS.values()}


def test_nothing_is_said_when_nothing_comes_along(world):  # TST-BO
    assert all(row["limits"] == [] and row["ok"] for row in world.check(*SEATS.values()))


def test_a_codex_that_no_longer_knows_a_setting_fails_the_check(world):  # TST-BO
    world.plan("codex", unknown="error: unknown feature `sleep_tool`")
    rows = {row["seat"]: row for row in world.check(*SEATS.values())}
    assert not rows["astra"]["ok"] and "unknown feature `sleep_tool`" in rows["astra"]["reason"]
    assert rows["opus"]["ok"] and rows["deepseek"]["ok"] and world.record("codex") == []


def test_an_installed_skill_is_switched_off_by_its_path(world):
    for place in (".codex/skills/one", ".agents/skills/group/two"):
        (world.home / place).mkdir(parents=True)
        (world.home / place / "SKILL.md").write_text("a skill")
    assert world.ask("astra").code == 0
    (held,) = [a for a in world.record("codex")[0]["args"] if a.startswith("skills.config=")]
    for place in (".codex/skills/one", ".agents/skills/group/two"):
        assert f'{{path="{world.home / place}/SKILL.md",enabled=false}}' in held


def test_the_catalog_of_codex_offers_no_tool(world):
    import json

    assert world.ask("astra").code == 0
    (catalog,) = world.record("codex")[0]["files"]
    (entry,) = json.loads(catalog)["models"]
    assert (entry["slug"], entry["shell_type"], entry["experimental_supported_tools"]) == ("gpt-6.3-astra", "disabled", [])


def test_an_answer_at_another_level_than_the_one_asked_for_is_a_failure(world):
    world.plan("claude", reply={"stderr": "Warning: Unknown --effort value 'high' — ignoring it and using the default effort. Valid values: low."})
    assert world.ask("opus").code == 1 and "did not use the level" in world.facts()["seats"][0]["reason"]
    world.plan("claude", reply={"stderr": "[claude-code:unrecognized_model] the effort of a list"})
    assert world.ask("opus", out="out2").code == 0
