"""What the Settings page is told: every setting, where its value comes from, and no secret (core-cli TST-BC to TST-BI)."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner
from fastapi.testclient import TestClient

from ww import config, flags, places, settings, settings_page
from ww.cli import main
from ww.dashboard import app as dashboard
from ww.models import ProjectCatalog, ProjectEntry

MARK = "s3cret-WORD-of-the-test"


@pytest.fixture
def home(tmp_path, monkeypatch):
    from ww.analytics.hooks import pr_mode

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    places.make_folder()
    for name in ("spec-write", "wayfinder"):
        (home / ".claude" / "skills" / name).mkdir(parents=True)
        (home / ".claude" / "skills" / name / "SKILL.md").write_text("---\nname: x\n---\n")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    for name in places.both_names({key.env: "" for key in settings.KEYS if key.env} | {settings.FILE_ENV: ""}):
        monkeypatch.delenv(name, raising=False)
    for name in ("GLOBAL_DIR", "GLOBAL_CONFIG", "PROJECT_CATALOG_PATH"):
        monkeypatch.setattr(config, name, home / ".ww" / {"GLOBAL_CONFIG": "coworker.yaml", "PROJECT_CATALOG_PATH": "project.yaml"}.get(name, ""))
    monkeypatch.setattr(pr_mode.feature_gate, "HOME", str(home))
    return home


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def file(home):
    return home / ".ww" / "walter-worker.json"


def project(home, name="shop"):
    folder = home / "project" / name
    (folder / ".git").mkdir(parents=True)
    config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name=name, local_path=str(folder))]))
    return folder


def ask():
    answer = TestClient(dashboard.app, base_url="http://127.0.0.1:8099", client=("127.0.0.1", 50000)).get("/api/v2/settings")
    assert answer.status_code == 200, answer.text
    return answer.json()


def rows():
    return {row["name"]: row for row in ask()["settings"]}


# ── TST-BC: nothing is missing ──────────────────────────────────────────────


def test_every_setting_behaviour_and_skill_is_there(home):
    shown = json.loads(CliRunner().invoke(main, ["config", "show", "--json"]).output)
    names = {row["key"] for row in shown["settings"]} if isinstance(shown, dict) else {row["key"] for row in shown}
    answer = ask()
    there = [row["name"] for row in answer["settings"]]
    assert len(names) == len(settings.KEYS) and len(there) == len(set(there))
    assert set(there) == names | set(flags.FEATURES) | {"skill:spec-write", "skill:wayfinder", "opencode.enabled", "statusline"}
    assert set(answer["pr_mode"]) == {"default", "repos", "sessions"} and not any("pr" in name.split("-") for name in there)
    assert answer["groups"] == list(settings.GROUPS) and answer["can_change"] is True and answer["file"] == str(file(home))
    for row in answer["settings"]:
        assert row["title"] and row["what"] and row["says"] and row["group"] in settings.GROUPS, row["name"]
        assert row["command"] or row["who"] == "shown", row["name"]


def test_each_behaviour_has_a_title():
    assert set(settings_page.BEHAVIOURS) == set(flags.FEATURES)


@pytest.mark.parametrize("left_out", ["title", "group", "who"])
def test_a_setting_without_a_title_a_group_or_a_level_cannot_be_declared(left_out):
    whole = {"title": "New", "group": "General", "who": settings.MACHINE}
    settings.Key("a.new", True, "Says what.", **whole)
    with pytest.raises(ValueError, match="a.new"):
        settings.Key("a.new", True, "Says what.", **{k: v for k, v in whole.items() if k != left_out})


def test_a_command_of_a_row_is_one_that_works(home):
    """What the row tells the user to type is taken, with a value in the place of its bracket."""
    values = {"switch": "off", "number": "5", "list": "a,b", "text": "x", "names": '{"mine": "claude:claude-opus-5-5"}', "secret": '{"env": "SOME_NAME"}'}
    for row in rows().values():
        if not row["command"].startswith("ww config set"):
            continue
        value = row["choices"][0] if row["kind"] == "choice" else values[row["kind"]]
        if row["name"] == "ask.teams":
            value = '{"mine": {"main": "opus"}}'
        elif row["name"] == "ask.team":
            value = "claude"
        done = CliRunner().invoke(main, [*row["command"].split(" ", 4)[1:4], value])
        assert done.exit_code == 0, (row["command"], done.output)


# ── TST-BD: where a value comes from ────────────────────────────────────────


def test_each_place_is_named(home, monkeypatch):
    write(file(home), {"llm": {"timeout": 60}, "hooks": {"notify": True}})
    monkeypatch.setenv("WW_LLM_MODELS", "sonnet")
    monkeypatch.setenv("COWORKER_OUTPUT_LANGUAGE", "Welsh")
    write(home / ".claude" / "settings.json", {"env": {"WW_NOTIFY": "0", "WW_SKILL_THRESHOLD": "many"}})
    (home / ".ww" / "coworker.yaml").write_text("sdd_scope: all\noptions:\n  tracker_repo: me/tickets\n")
    answer = ask()
    found = {row["name"]: row for row in answer["settings"]}
    said = {name: (row.get("value"), row["source"]) for name, row in found.items()}
    assert said["hooks.peers"] == (True, "default")
    assert said["llm.timeout"] == (60, str(file(home)))
    assert said["llm.model"] == ("sonnet", "environment variable WW_LLM_MODELS") and "WW_LLM_MODELS decides" in found["llm.model"]["locked"]
    assert said["output.language"] == ("Welsh", "environment variable COWORKER_OUTPUT_LANGUAGE")
    assert said["hooks.notify"] == (False, str(home / ".claude" / "settings.json")) and "WW_NOTIFY" in found["hooks.notify"]["locked"]
    assert said["hooks.sdd_scope"][0] == "all" and "sdd_scope" in said["hooks.sdd_scope"][1]
    assert said["tracker.project"][0] == "me/tickets" and "tracker_repo" in said["tracker.project"][1] and said["tracker.type"][0] == "github"
    # a variable that the setting cannot take decides nothing, and is named
    assert said["memory.skill_threshold"] == (10, "default") and any("WW_SKILL_THRESHOLD" in p for p in answer["problems"])


def test_a_project_stands_beside_the_machine(home):
    folder = project(home)
    write(folder / ".ww" / "walter-worker.json", {"hooks": {"feature_gate": False}, "llm": {"fallback": "deepseek"}})
    write(folder / ".claude" / "settings.json", {"env": {"WW_QDRANT_URL": f"http://me:{MARK}@memory.example/?key={MARK}"}})
    answer = ask()
    found = {row["name"]: row for row in answer["settings"]}
    assert (found["hooks.feature_gate"]["value"], found["hooks.feature_gate"]["locked"]) == (True, "")
    assert found["hooks.feature_gate"]["overrides"] == [{"where": str(folder / ".ww" / "walter-worker.json"), "says": "off"}]
    assert found["llm.fallback"]["value"] == "off" and found["llm.fallback"]["overrides"] == []
    assert any("llm.fallback is not read from a project's file" in p for p in answer["problems"])
    assert found["memory.qdrant_url"]["overrides"][0]["says"] == "http://memory.example/?…" and MARK not in json.dumps(answer)


def test_the_line_of_the_machine_names_the_tracker_before_the_option(home):
    """install-and-uninstall DSGN-E: the user's file, the line in ~/.claude/CLAUDE.md, the option."""
    (home / ".ww" / "coworker.yaml").write_text("options:\n  tracker_repo: me/tickets\n")
    write(home / ".claude" / "CLAUDE.md", "tracker: github:me/other\n")
    folder = project(home)
    write(folder / "CLAUDE.local.md", "tracker: local\n")
    found = rows()
    assert found["tracker.project"]["value"] == "me/other" and "CLAUDE.md" in found["tracker.project"]["source"]
    assert found["tracker.type"]["overrides"] == [{"where": str(folder / "CLAUDE.local.md"), "says": "local"}]
    settings.set_user("tracker.project", "me/third")
    found = rows()
    assert (found["tracker.project"]["value"], found["tracker.type"]["value"]) == ("me/third", "github")


def test_what_is_off_and_what_differs(home):
    settings.set_user("hooks.peers", False)
    settings.set_user("llm.timeout", 60)
    settings.set_user("hooks.notify", True)  # written, with its default
    flags.set_flag("skill:wayfinder", False)
    found = rows()
    assert {name for name, row in found.items() if row["differs"]} == {"hooks.peers", "llm.timeout", "skill:wayfinder"}
    assert {name for name, row in found.items() if row["off"]} == {
        "hooks.peers", "skill:wayfinder", "llm.fallback", "llm.keep_claude_env", "memory.telemetry", "judge-strict", "opencode.enabled", "statusline"}


def test_of_the_seats_the_users_own_are_marked(home):
    settings.set_user("ask.seats", {"mine": "claude:claude-haiku-5-5"})
    names = {n["name"]: n for n in rows()["ask.seats"]["names"]}
    assert set(names) == {*settings.SEATS, "mine"} and [n for n in names if names[n]["own"]] == ["mine"]
    assert names["mine"]["says"] == "claude:claude-haiku-5-5"


# ── TST-BF: when a change counts ────────────────────────────────────────────

# One program that goes on running while the file changes. It asks with the function that the feature itself asks with.
RUNNING = """
import json, os, sys
from types import SimpleNamespace
sys.path[:0] = [sys.argv[1]]
os.environ.pop("MEM0_TELEMETRY", None)
sys.modules["mem0"] = SimpleNamespace(Memory=SimpleNamespace(from_config=lambda given: given))
import feature_gate, skill_gate
from ww import flags, language, rules, seats, service, settings, teams, tracker
from ww.analytics import db
from ww.dashboard import app, graphs
from ww.memory import capture, llm, mem0_client, search_model
search_model.missing = lambda: []
home = os.path.expanduser("~")
def ask():
    print(json.dumps({name: str(eval(read)) for name, read in json.loads(sys.argv[2]).items()}), flush=True)
ask()
for line in sys.stdin:
    ask()
"""
READERS = {  # setting: another value, and what its feature asks
    "llm.provider": ("off", "llm.cloud_provider()"),
    "llm.fallback": ("gemini", "llm.cloud_provider()"),
    "llm.base_url": ("http://gateway.example", "llm.cloud_provider()"),
    "llm.auth": ({"command": "echo two"}, "llm.cloud_key({'api_key_env': 'NONE'})"),
    "llm.timeout": (300, "(capture.run_limit(), llm.LLMClient()._timeout)"),
    "llm.keep_claude_env": (True, "'ANTHROPIC_MODEL' in llm.claude_env()"),
    "llm.model": ("sonnet", "[p['model'] for p in llm.LLMClient()._build_provider_list()]"),
    "ask.seats": ({"mine": "claude:claude-haiku-5-5"}, "sorted(seats.configured())"),
    "ask.teams": ({"claude": {"main": "fable"}}, "teams.show('claude')"),
    "ask.team": ("big-group", "teams.show()"),
    "ask.off": (["deepseek"], "seats.usable('ask.off')"),
    "tracker.type": ("jira", "tracker.resolve(home).kind"),
    "session.storage.path": ("other.db", "db._default_db_path()"),
    "memory.qdrant_url": ("http://127.0.0.1:1", "mem0_client.Mem0Client.from_config().__dict__"),
    "memory.telemetry": (True, "os.environ['MEM0_TELEMETRY']"),
    "memory.skill_threshold": (7, "capture._get_skill_threshold()"),
    "output.language": ("Welsh", "language.for_prompt()"),
    "skills.rules_file": ("/nowhere/rules.json", "(graphs.skill_order()['file'], skill_gate.skills_setting('rules_file'))"),
    "skills.dir": ("/nowhere", "flags.skills_dir()"),
    "skills.flags_file": ("/nowhere/flags.json", "(flags.flags_path(), skill_gate.skills_setting('flags_file'))"),
    "hooks.rules_file": ("/nowhere/rules.yaml", "rules.rules_path()"),
    "hooks.feature_gate": (False, "feature_gate.left_alone(home + '/x/y', home + '/x')"),
    "hooks.feature_gate_skip": (["~/notes"], "feature_gate.left_alone(home + '/notes/y', home + '/notes')"),
    "hooks.sdd_scope": ("all", "feature_gate.everywhere()"),
    # these ask settings.get where they act: llm_queue._capture, handoff.for_ended, facts.told_again, the login of app.py, SpecPages
    **{name: (value, f"settings.get('{name}')") for name, value in {
        "memory.capture": False, "hooks.auto_handoff": False, "hooks.peers": False, "dashboard.user": "me", "dashboard.projects_root": "/nowhere"}.items()},
    "dashboard.password": ({"command": "echo two"}, "settings.secret('dashboard.password')"),
    "dashboard.web_dir": ("/nowhere/web", "[r.app.directory for r in app.app.routes if getattr(r, 'name', '') == 'specs']"),
}
#: These count from a new session, an update or an installation: by hand, see the test plan. Of two there is nothing to change.
BY_HAND = {"profile", "memory.feature_notes", "skills.auto_apply", "check.tests_checkout", "hooks.notify", "tracker.project", "session.storage.type"}


def test_a_running_program_has_the_new_value_unless_the_page_names_a_restart(home, tmp_path):
    assert set(READERS) | BY_HAND == set(settings.BY_NAME)
    before = {"llm": {"fallback": "deepseek"}}
    write(file(home), before)
    fake = tmp_path / "bin" / "claude"
    write(fake, "#!/bin/sh\n")
    fake.chmod(0o755)
    root = Path(settings.__file__).parents[1]
    asked = json.dumps({name: read for name, (_, read) in READERS.items()})
    program = subprocess.Popen([sys.executable, "-c", RUNNING, str(root / "ww" / "analytics" / "hooks"), asked], text=True,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               env=os.environ | {"PYTHONPATH": str(root), "ANTHROPIC_MODEL": "x", "PATH": f"{fake.parent}:{os.environ['PATH']}"})
    first = program.stdout.readline()
    later = {name: value for name, (value, _) in READERS.items() if name != "llm.provider"}
    write(file(home), later)
    program.stdin.write("\n")
    program.stdin.flush()
    second = program.stdout.readline()
    write(file(home), later | {"llm.provider": "off"})  # by itself: it hides what the stand-in is
    third, said = program.communicate("\n", timeout=60)
    assert program.returncode == 0, said
    first, second, third = map(json.loads, (first, second, third))
    assert "gemini" in second["llm.provider"] and third["llm.provider"] == "None"
    same = {name for name in later if first[name] == second[name]}
    assert same == {name for name in later if settings.BY_NAME[name].counts_from == "a restart of the dashboard"}


# ── TST-BG: the secrets ─────────────────────────────────────────────────────

WAYS = {  # how it is kept: (what stands in the file, kept, whether it leads to a value)
    "variable": ({"env": "A_NAME_OF_THE_TEST"}, "variable", True),
    "a variable that is not set": ({"env": "NOT_SET_IN_THE_TEST"}, "variable", False),
    "command": ({"command": f"echo {MARK}"}, "command", True),
    "a command that fails": ({"command": f"sh -c 'echo {MARK} >&2; echo {MARK}; exit 3'"}, "command", False),
    "text": (MARK, "text", False),
    "the key in the place of the name": ({"env": MARK}, "none", False),
    "nothing": (None, "none", False),
}


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("name", ["llm.auth", "dashboard.password"])
def test_a_secret_is_told_by_its_kind_only(home, monkeypatch, caplog, capfd, name, way):
    held, kept, there = WAYS[way]
    monkeypatch.setenv("A_NAME_OF_THE_TEST", MARK)
    section, last = name.split(".")
    write(file(home), {section: {last: held}} if held else {})
    with caplog.at_level(logging.DEBUG):
        answer = dashboard.api_v2_settings()
    row = next(r for r in answer["settings"] if r["name"] == name)
    assert (row["kept"], row["there"]) == (kept, there) and "value" not in row and row["who"] == "terminal"
    assert ("no value" in row["says"]) == (kept in ("variable", "command") and not there)
    assert bool(answer["problems"]) == (way in ("text", "the key in the place of the name"))
    told = json.dumps(answer) + caplog.text + "".join(capfd.readouterr())
    for secret in (MARK, "A_NAME_OF_THE_TEST", "echo"):
        assert secret not in told
    assert MARK not in CliRunner().invoke(main, ["config", "show"]).output


def test_a_password_in_its_own_variable_is_not_told_either(home, monkeypatch):
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", MARK)
    write(home / ".claude" / "settings.json", {"env": {"WW_DASHBOARD_PASSWORD": MARK + "2"}})
    answer = dashboard.api_v2_settings()
    row = next(r for r in answer["settings"] if r["name"] == "dashboard.password")
    assert (row["kept"], row["there"]) == ("variable", True) and "WW_DASHBOARD_PASSWORD decides" in row["locked"]
    assert MARK not in json.dumps(answer)


@pytest.mark.parametrize("url, shown", [("https://me:{}@gate.example:8443/v1?key={}#{}", "https://gate.example:8443/v1?…"),
                                        ("https://[{}", "an address that cannot be read"), ("https://gate.example/v1", "https://gate.example/v1")])
def test_an_address_is_shown_without_a_key_in_it(home, url, shown):
    for name in ("llm.base_url", "memory.qdrant_url"):
        settings.set_user(name, url.replace("{}", MARK))
    answer = ask()
    assert {r["value"] for r in answer["settings"] if r["name"] in ("llm.base_url", "memory.qdrant_url")} == {shown}
    assert MARK not in json.dumps(answer)


@pytest.mark.parametrize("text", [
    yaml.safe_dump({"opencode": {"enabled": True}, "mcp": {"servers": {"a": {"command": 3, "env": {"KEY": [MARK]}}}}, "hooks": MARK}),
    f"opencode: {{enabled: true\nkey: {MARK}: [", f"key: '{MARK}"], ids=["wrong types", "broken line", "open quote"])
def test_what_is_wrong_in_the_older_file_is_said_without_its_text(home, text):
    """The file holds what goes to MCP servers, keys among it."""
    (home / ".ww" / "coworker.yaml").write_text(text)
    answer = ask()
    row = next(r for r in answer["settings"] if r["name"] == "opencode.enabled")
    assert "cannot be read" in row["locked"] and MARK not in json.dumps(answer)


# ── TST-BH: a damaged file ──────────────────────────────────────────────────


@pytest.mark.parametrize("text, named", [
    ('{"hooks": {"notfy": true}}', ["hooks.notfy"]), ('{"llm": {"timeout": "soon"}}', ["llm.timeout", "'soon'"]),
    ('{\n"llm": {"timeout": 60},\n}', ["line "]), ("[]", ["JSON object"])])
def test_what_is_wrong_in_the_file_is_named(home, text, named):
    write(file(home), text)
    answer = ask()
    assert any(all(word in problem for word in [str(file(home)), *named]) for problem in answer["problems"]), answer["problems"]
    assert {r["name"]: r for r in answer["settings"]}["llm.timeout"]["value"] == 120 and file(home).read_text() == text


# ── TST-BI: from another machine ────────────────────────────────────────────


def everything(folder):
    return {str(p.relative_to(folder)): (p.lstat().st_mode, p.is_symlink(), p.read_bytes() if p.is_file() else b"") for p in folder.rglob("*")}


def test_from_another_machine_it_can_be_looked_at_only(home, monkeypatch):
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")
    settings.set_user("hooks.peers", False)
    before = everything(home)
    client = TestClient(dashboard.app, base_url="http://desk.example:8099", client=("192.0.2.7", 50000))
    assert client.get("/api/v2/settings").status_code == 401
    answer = client.get("/api/v2/settings", auth=("coworker", "pw"))
    assert answer.status_code == 200 and answer.json()["can_change"] is False
    assert len(answer.json()["settings"]) == len(dashboard.api_v2_settings()["settings"])
    assert everything(home) == before, "opening the page writes nothing"
