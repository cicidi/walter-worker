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
        assert row["command"] or row["name"] in ("session.storage.type", "opencode.enabled"), row["name"]
    assert "| sh -s -- install`" in next(r["what"] for r in answer["settings"] if r["name"] == "opencode.enabled")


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
        done = CliRunner().invoke(main, ["config", "set", "--yes", row["command"].split(" ")[3], value])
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
    assert found["memory.qdrant_url"]["overrides"][0]["says"] == "set, not shown" and MARK not in json.dumps(answer)


def test_the_tracker_line_of_a_project_is_read_under_either_name(home):
    """walter-worker IMPL-W: the new name counts, the old one for what the new one does not say."""
    folder = project(home)
    write(folder / "AGENTS.local.md", "tracker: local\n")
    write(folder / "CLAUDE.local.md", "tracker: github:me/old\n")
    assert rows()["tracker.type"]["overrides"] == [{"where": str(folder / "AGENTS.local.md"), "says": "local"}]


def test_the_line_of_the_machine_names_the_tracker_before_the_option(home):
    """install-and-uninstall DSGN-E: the user's file, the line in ~/.claude/CLAUDE.md, the option."""
    (home / ".ww" / "coworker.yaml").write_text("options:\n  tracker_repo: me/tickets\n")
    write(home / ".claude" / "CLAUDE.md", "tracker: github:me/other\n")
    folder = project(home)
    write(folder / "CLAUDE.local.md", "tracker: local\n")
    found = rows()
    assert found["tracker.project"]["value"] == "me/other" and "CLAUDE.md" in found["tracker.project"]["source"]
    assert found["tracker.type"]["overrides"] == [{"where": str(folder / "CLAUDE.local.md"), "says": "local"}]
    settings.set_user("tracker.project", "me/third", confirmed=True)
    found = rows()
    assert (found["tracker.project"]["value"], found["tracker.type"]["value"]) == ("me/third", "github")


def test_another_setting_in_the_file_leaves_the_line_of_the_machine_in_force(home):
    """Only a setting of the tracker in the user's file counts before the line, as tracker.resolve reads it."""
    write(home / ".claude" / "CLAUDE.md", "tracker: github:me/line\n")
    write(file(home), {"hooks": {"peers": False}})
    found = rows()
    assert (found["tracker.type"]["value"], found["tracker.project"]["value"]) == ("github", "me/line")
    assert "CLAUDE.md" in found["tracker.type"]["source"]


@pytest.mark.parametrize("held, line, name, value", [
    ({}, "tracker: github:me/line\n", "tracker.type", "jira"),
    ({}, "tracker: github:me/line\n", "tracker.project", "me/other"),
    ({}, "tracker: github:me/line\n", "hooks.peers", False),
    ({"tracker": {"project": "me/repo"}}, "", "tracker.type", "jira"),
])
def test_a_tracker_shown_from_the_line_or_a_repository_can_be_changed(home, held, line, name, value):
    """The page sends the value it shows; the check of a change meanwhile compares with that same value."""
    if line:
        write(home / ".claude" / "CLAUDE.md", line)
    write(file(home), held)
    answer = change(name, value, confirmed=True)
    assert answer.status_code == 200, answer.text
    assert settings.get(name) == value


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
    settings.set_user("ask.seats", {"mine": "claude:claude-haiku-5-5"}, confirmed=True)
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
    "statusline.github": (False, "__import__('ww.analytics.draw_status', fromlist=['x']).asks_github()"),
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

WAYS = {  # how it is kept: (what stands in the file, kept, whether it leads to a value; of a command nobody asks)
    "variable": ({"env": "A_NAME_OF_THE_TEST"}, "variable", True),
    "a variable that is not set": ({"env": "NOT_SET_IN_THE_TEST"}, "variable", False),
    "command": ({"command": f"echo {MARK}"}, "command", None),
    "a command that fails": ({"command": f"sh -c 'echo {MARK} >&2; echo {MARK}; exit 3'"}, "command", None),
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
    assert ("no value" in row["says"]) == (kept == "variable" and not there)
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
    ('{"hooks": {"notfy": true}}', ["hooks.notfy"]), ('{"llm": {"timeout": "soon"}}', ["llm.timeout", "1 to 3600"]),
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


# ── the review of the page that shows ───────────────────────────────────────

KEYS_IN_ADDRESSES = ["me:{}@gw.example/v1", "https:/me:{}@gw.example", "https://me:ab/{}@gw.example", "https://me:{}#x@gw.example", "https://gw.example/{}/v1",
                     "https://gw.example/v1;key={}", "https://me:{}@gw.example", "https://gw.example/v1?key={}#{}", "https://[{}", "{}", "https://me:80/{}@gw.example"]


@pytest.mark.parametrize("url", KEYS_IN_ADDRESSES)
def test_of_an_address_only_what_is_known_to_be_one_is_shown(home, url):
    """TST-BG"""
    folder = project(home)
    write(folder / ".claude" / "settings.json", {"env": {"WW_QDRANT_URL": url.replace("{}", MARK)}})
    for name in ("llm.base_url", "memory.qdrant_url"):
        settings.set_user(name, url.replace("{}", MARK), confirmed=True)
        says = rows()[name]["says"]
        assert says in ("set, not shown", "https://gw.example/…"), says
    assert MARK not in json.dumps(dashboard.api_v2_settings())


def test_an_address_without_anything_else_is_shown(home):
    for url in ("http://127.0.0.1:6333", "https://gw.example", "https://gw.example/", "http://[::1]:6333"):
        settings.set_user("memory.qdrant_url", url, confirmed=True)
        assert rows()["memory.qdrant_url"]["value"] == url
    settings.set_user("memory.qdrant_url", "https://gw.example/v1", confirmed=True)
    assert rows()["memory.qdrant_url"]["value"] == "https://gw.example/…"


@pytest.mark.parametrize("where", ["settings", "option", "line", "line of a project"])
def test_a_repository_with_a_key_in_it_is_not_shown(home, where):
    held = f"https://x:{MARK}@github.com/me/t"
    if where == "settings":
        write(file(home), {"tracker": {"type": "github", "project": held}})
    elif where == "option":
        write(home / ".ww" / "coworker.yaml", f"options:\n  tracker_repo: {held}\n")
    else:
        write((home / ".claude" / "CLAUDE.md") if where == "line" else project(home) / "CLAUDE.local.md", f"tracker: github:{held}\n")
    answer = dashboard.api_v2_settings()
    assert MARK not in json.dumps(answer)
    if where in ("settings", "option"):
        assert rows()["tracker.project"]["says"] == "set, not shown"


@pytest.mark.parametrize("held", [
    {"llm": {"model": "{}"}}, {"ask": {"team": "{}"}}, {"dashboard": {"user": "{}"}}, {"skills": {"auto_apply": ["{}"]}}, {"ask": {"off": ["glm", "{}"]}},
    {"ask": {"seats": {"mine": "opencode:zai/{}"}}}, {"ask": {"teams": {"mine": {"{}": "opus"}}}}, {"output": {"language": "{}"}}, {"hooks": {"feature_gate_skip": ["~/{}"]}}])
@pytest.mark.parametrize("key", ["sk-ant-api03-abcdefghijklmnop0123", "0123456789abcdef0123456789abcdef"])
def test_a_value_that_looks_like_a_key_is_not_shown(home, held, key):
    write(file(home), json.dumps(held).replace("{}", key))
    assert key not in json.dumps(dashboard.api_v2_settings())


@pytest.mark.parametrize("text", [
    '{"llm": {"timeout": "{}"}}', '{"llm": {"fallback": "{}"}}', '{"hooks": {"peers": "{}"}}', '{"skills": {"auto_apply": {"{}": 1}}}', '{"ask": {"seats": "{}"}}',
    '{"ask": {"seats": {"mine": "{}"}}}', '{"ask": {"seats": {"mine": "claude:{} x"}}}', '{"ask": {"seats": {"mine": "opencode:{}"}}}', '{"ask": {"seats": {"{} x": "opus"}}}',
    '{"ask": {"teams": {"mine": {"main": ["{}", 5]}}}}', '{"ask": {"teams": {"mine": "{}"}}}', '{"{}": 1}', '{"llm": {"{}": "x"}}', '{"llm": {"auth": "{}"}}'])
def test_a_key_in_the_wrong_field_is_not_repeated(home, text):
    """TST-BH, TST-BG: what is wrong names the setting and what it takes."""
    write(file(home), text.replace("{}", MARK))
    folder = project(home)
    write(folder / ".ww" / "walter-worker.json", {"llm": {"timeout": MARK}})
    write(folder / ".claude" / "settings.json", {"env": {"WW_SKILL_THRESHOLD": MARK, "WW_CLOUD_LLM": MARK}})
    answer = dashboard.api_v2_settings()
    assert MARK not in json.dumps(answer) and any(str(file(home)) in p for p in answer["problems"]), answer["problems"]
    assert any("WW_SKILL_THRESHOLD" in p and "1 to 1000" in p for p in answer["problems"])


def test_to_show_the_page_runs_no_command(home, tmp_path):
    ran = tmp_path / "ran"
    write(file(home), {"llm": {"auth": {"command": f"touch {ran}"}}, "dashboard": {"password": {"command": f"touch {ran}"}}})
    for name in ("llm.auth", "dashboard.password"):
        row = rows_of_the_terminal()[name]
        assert row["says"] == "set, a command prints it" and row["there"] is None
    assert not ran.exists()


def test_the_command_of_a_secret_gets_no_input(home, tmp_path):
    """It could wait for a terminal that belongs to somebody else."""
    write(file(home), {"llm": {"auth": {"command": "cat"}}})
    program = "from ww import settings; print(settings.secret_or_why('llm.auth'))"
    done = subprocess.run([sys.executable, "-c", program], input="typed", capture_output=True, text=True,
                          env=os.environ | {"PYTHONPATH": str(Path(settings.__file__).parents[1])})
    assert "printed nothing" in done.stdout, done


ODD = {
    "a number among the seats": '{"ask": {"teams": {"mine": {"main": ["glm", 5]}}}}', "half a character": '{"llm": {"model": "\\ud83d"}}',
    "half a character in a name": '{"\\ud83d": 1}', "very deep": '{"ask": {"teams": ' + '{"a": ' * 3000 + "1" + "}" * 3000 + "}}",
    "deep": '{"ask": {"teams": ' + '{"a": ' * 300 + "1" + "}" * 300 + "}}", "no object of teams": '{"ask": {"teams": ["a"], "seats": 5}}',
    "a list in a list": '{"ask": {"off": [["glm"]]}, "skills": {"auto_apply": [{"a": 1}]}}', "infinite": '{"llm": {"timeout": Infinity}}'}


@pytest.mark.parametrize("odd", ODD)
@pytest.mark.parametrize("whose", ["the user's", "a project's", "the flags", "Claude's"])
def test_one_odd_value_does_not_take_the_page_away(home, odd, whose):
    folder = project(home)
    at = {"the user's": file(home), "a project's": folder / ".ww" / "walter-worker.json", "the flags": home / ".ww" / "flags.json",
          "Claude's": home / ".claude" / "settings.json"}[whose]
    write(at, ODD[odd])
    answer = TestClient(dashboard.app, **HERE).get("/api/v2/settings")
    assert answer.status_code == 200 and len(answer.json()["settings"]) >= len(settings.KEYS)
    if whose == "the user's":
        assert odd == "half a character" or any(str(at) in p for p in answer.json()["problems"])


def test_a_folder_and_a_link_that_cannot_be_read_do_not_take_the_page_away(home):
    folder = home / ".claude" / "skills"
    folder.chmod(0)
    try:
        answer = dashboard.api_v2_settings()
        assert any(str(folder) in p for p in answer["problems"])
    finally:
        folder.chmod(0o755)
    file(home).symlink_to(file(home))
    answer = dashboard.api_v2_settings()
    assert any(str(file(home)) in p for p in answer["problems"])
    with pytest.raises(settings.Damaged):
        settings.set_user("hooks.peers", False)


def test_half_a_character_is_refused(home):
    for name, value in (("llm.model", "\ud83d"), ("ask.off", ["\ud83d"])):
        with pytest.raises(settings.Refused):
            settings.set_user(name, value)
    write(file(home), '{"llm": {"model": "\\ud83d"}}')
    with pytest.raises(settings.Refused):
        settings.set_user("hooks.peers", False)
    assert file(home).read_text() == '{"llm": {"model": "\\ud83d"}}'


def test_the_tracker_line_means_on_the_page_what_it_means_to_the_program(home):
    from ww import tracker

    for line in ("jira:X", "local:X", "jira", "local", "gitlab:me/x", "github:me/x", "github:not-a-repo"):
        write(home / ".claude" / "CLAUDE.md", f"tracker: {line}\n")
        assert rows()["tracker.type"]["value"] == tracker.resolve(str(home)).kind, line


# ── IMPL-X: the page changes settings (TST-BS to TST-CC) ────────────────────

HERE = {"base_url": "http://127.0.0.1:8099", "client": ("127.0.0.1", 50000)}
SENT = {"X-Coworker-Dashboard": "1"}
NOTHING = object()


def change(name, value=NOTHING, was=NOTHING, confirmed=False, headers=SENT, auth=None, **where):
    """What the page sends. Without `was` it is the value that the page shows; without `value` it asks for the default."""
    if was is NOTHING:
        shown = {r["name"]: r for r in dashboard.api_v2_settings()["settings"]}.get(name, {})
        was = shown.get("own", shown.get("value"))
    body = {"was": was, "confirmed": confirmed} | ({} if value is NOTHING else {"value": value})
    return TestClient(dashboard.app, **HERE | where).post(f"/api/v2/settings/{name}", headers=headers, json=body, auth=auth)


def code(answer):
    return answer.status_code, answer.json()["detail"]["error"]


def written(home):
    return json.loads(file(home).read_text()) if file(home).exists() else {}


@pytest.mark.parametrize("name, value, there", [
    ("hooks.peers", False, {"hooks": {"peers": False}}), ("ask.team", "claude-codex", {"ask": {"team": "claude-codex"}}),
    ("llm.timeout", 60, {"llm": {"timeout": 60}}), ("output.language", "Welsh", {"output": {"language": "Welsh"}}),
    ("skills.auto_apply", ["wayfinder"], {"skills": {"auto_apply": ["wayfinder"]}}),
    ("ask.seats", {"mine": "claude:claude-haiku-5-5"}, {"ask": {"seats": {"mine": "claude:claude-haiku-5-5"}}}),
    ("ask.teams", {"two": "main opus, critic fable and astra"}, {"ask": {"teams": {"two": {"main": "opus", "critic": ["fable", "astra"]}}}})])
def test_a_change_of_each_kind_stands_in_the_file_and_everywhere(home, name, value, there):
    """TST-BS: of the seats and teams only the user's own names are written."""
    answer = change(name, value, confirmed=True)
    assert answer.status_code == 200, answer.text
    assert written(home) == there
    row = {r["name"]: r for r in answer.json()["settings"]}[name]
    assert row == rows()[name] and row["differs"] and row["source"] == str(file(home)) and answer.json()["said"].startswith("Saved.")
    kept = next(r["value"] for r in json.loads(CliRunner().invoke(main, ["config", "show", "--json"]).output)["settings"] if r["key"] == name)
    assert kept == row["value"]
    # and back: out of the file, so that an update can still change the default
    assert change(name, confirmed=True).status_code == 200
    assert not rows()[name]["differs"] and rows()[name]["source"] == "default" and name.split(".")[1] not in written(home).get(name.split(".")[0], {})


def test_a_team_is_read_as_it_is_shown(home):
    for team in rows()["ask.teams"]["names"]:
        assert settings_page.team(team["says"]) == settings.TEAMS[team["name"]]


SWITCHES = ["statusline.github", "hooks.feature_gate", "memory.feature_notes", "memory.capture", "hooks.auto_handoff", "hooks.peers", "hooks.notify",
            "opencode.enabled", "statusline", *flags.FEATURES, "skill:wayfinder"]


@pytest.mark.parametrize("name", SWITCHES)
def test_every_switch_of_the_flags_page_is_changed_where_its_command_changes_it(home, name):
    """TST-BT"""
    from ww import backup, migrate

    program = home / ".ww" / "bin" / "ww"  # the status line runs it
    write(program, "#!/bin/sh\n")
    program.chmod(0o755)
    write(home / ".claude" / "settings.json", {"model": "opus"})
    before = rows()[name]["value"]
    for value in (not before, before):
        answer = change(name, value, confirmed=True)
        assert answer.status_code == 200 and rows()[name]["value"] is value, answer.text
        kept = {"opencode.enabled": config.opencode_enabled, "statusline": lambda: migrate.draws_status_line(json.loads((home / ".claude" / "settings.json").read_text()))}
        holds = kept.get(name) or ((lambda: settings.get(name)) if name in settings.BY_NAME else (lambda: flags.is_on(name)))
        assert holds() is value
    if name == "statusline":
        assert backup.find("statusline-on") and backup.find("statusline-off")


def test_the_routes_of_the_flags_page_are_gone(home):
    """TST-BT: 405 is what the static files say to a POST at an address that nobody has."""
    client = TestClient(dashboard.app, **HERE)
    assert client.get("/api/v2/flags").status_code == 404
    assert {client.post(f"/api/v2/{gone}", headers=SENT).status_code for gone in ("flags/judge-strict?on=true", "switches/hooks.peers?value=false")} <= {404, 405}
    assert not file(home).exists()


# ── TST-BU: what is refused ─────────────────────────────────────────────────


def test_each_refusal_has_its_name_and_changes_nothing(home, monkeypatch):
    import fcntl

    write(file(home), {"llm": {"timeout": 60}})
    before = file(home).read_bytes()
    assert code(change("hooks.nothing", True)) == (404, "unknown")
    assert code(change("dashboard.user", "me")) == (403, "level")
    assert code(change("llm.timeout", 90, was=120)) == (409, "changed")
    assert code(change("llm.fallback", "deepseek")) == (409, "confirm")
    for value in ("soon", 0, 3601, "", None, [], {}, True):
        assert code(change("llm.timeout", value)) == (422, "refused"), value
    assert code(change("ask.seats", {"mine": "gemini"})) == code(change("ask.teams", {"mine": "alone"})) == (422, "refused")
    assert code(change("profile", "mine")) == code(change("hooks.peers", "maybe")) == (422, "refused")
    monkeypatch.setenv("WW_NOTIFY", "1")
    assert code(change("hooks.notify", False)) == (409, "locked")
    monkeypatch.setattr(settings, "PAGE_PATIENCE", 0.2)
    with open(file(home).with_name(".walter-worker.json.lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert code(change("llm.timeout", 90)) == (409, "busy")
    assert file(home).read_bytes() == before and rows()["llm.timeout"]["value"] == 60
    file(home).write_text('{"llm": {"timeout": 60},}')
    assert code(change("hooks.peers", False)) == (409, "damaged")
    assert file(home).read_text() == '{"llm": {"timeout": 60},}'


@pytest.mark.parametrize("body", ['"x"', "[]", '{"value": false}', '{"was": true, "value": false, "confirmed": "yes"}', '{"was": true, "valve": false}'])
def test_a_request_that_does_not_say_what_it_saw_is_refused(home, body):
    answer = TestClient(dashboard.app, **HERE).post("/api/v2/settings/hooks.peers", headers=SENT | {"Content-Type": "application/json"}, content=body)
    assert code(answer) == (422, "refused") and not file(home).exists()


def test_two_pages_and_a_command_at_the_same_time(home):
    """Each says what it saw. Of two changes of one setting the later is refused; changes of different settings are all kept."""
    from concurrent.futures import ThreadPoolExecutor

    page = {"was": 120, "headers": SENT}
    with ThreadPoolExecutor(8) as pool:
        same = [f.result().status_code for f in [pool.submit(change, "llm.timeout", 60 + n, **page) for n in range(8)]]
        assert sorted(same) == [200] + [409] * 7
        others = [pool.submit(change, name, value, was) for name, value, was in (
            ("hooks.peers", False, True), ("output.language", "Welsh", ""), ("memory.skill_threshold", 7, 10), ("skills.auto_apply", ["wayfinder"], []))]
        command = subprocess.run([sys.executable, "-c", "from ww.cli import main; main()", "config", "set", "profile", "personal"], capture_output=True,
                                 env=os.environ | {"PYTHONPATH": str(Path(settings.__file__).parents[1])})
        assert [f.result().status_code for f in others] == [200] * 4 and command.returncode == 0
    held = written(home)
    assert (held["hooks"], held["output"], held["memory"], held["skills"], held["profile"]) == (
        {"peers": False}, {"language": "Welsh"}, {"skill_threshold": 7}, {"auto_apply": ["wayfinder"]}, "personal")
    assert CliRunner().invoke(main, ["config", "set", "hooks.peers", "true"]).exit_code == 0  # a command goes between
    assert code(change("hooks.peers", True, was=False)) == (409, "changed")


def test_two_pages_change_the_same_skill(home):
    assert change("skill:wayfinder", False, was=True).status_code == 200
    assert code(change("skill:wayfinder", False, was=True)) == (409, "changed")
    assert code(change("opencode.enabled", False, was=True)) == code(change("statusline", False, was=True)) == (409, "changed")


@pytest.mark.parametrize("name, value, words", [("memory.telemetry", True, "restart of the dashboard"), ("skills.auto_apply", ["wayfinder"], "a new session"),
                                                ("profile", "personal", "next update"), ("hooks.sdd_scope", "all", "about edits, at once")])
def test_what_counts_later_is_said_with_the_change_and_after_it(home, name, value, words):
    said = change(name, value, confirmed=True).json()["said"]
    assert words in said and words in rows()[name]["counts_from"] + " "
    assert ("keeps the value from before" in said) == (name == "memory.telemetry")
    assert change("hooks.peers", False).json()["said"] == "Saved."


# ── TST-BV: who may change ──────────────────────────────────────────────────

OUTSIDE = {
    "another machine": {"client": ("192.0.2.7", 50000), "base_url": "http://192.0.2.1:8099"},
    "another machine that names this one": {"client": ("192.0.2.7", 50000)},
    "through a proxy": {"headers": SENT | {"X-Forwarded-For": "192.0.2.7"}},
    "a foreign name that leads here": {"base_url": "http://evil.example:8099"},
    "a foreign name with the Origin to it": {"base_url": "http://evil.example:8099", "headers": SENT | {"Origin": "http://evil.example:8099"}},
    "a foreign page": {"headers": SENT | {"Origin": "https://evil.example"}},
    "a page of another server here": {"headers": SENT | {"Origin": "http://127.0.0.1:3000"}},
    "a page in a sandbox": {"headers": SENT | {"Origin": "null"}},
    "a form without the header": {"headers": {}},
    "a form without the header, from the own page": {"headers": {"Origin": "http://127.0.0.1:8099"}},
}


@pytest.mark.parametrize("where", OUTSIDE)
@pytest.mark.parametrize("password", [False, True], ids=["no password", "with the login"])
def test_nobody_else_changes_a_setting(home, monkeypatch, where, password):
    if password:  # a browser that holds the login sends it with a request of any page
        monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")
    for name, value in (("hooks.peers", False), ("dashboard.user", "me"), ("skill:wayfinder", False), ("statusline", True)):
        answer = change(name, value, confirmed=True, auth=("coworker", "pw") if password else None, **OUTSIDE[where])
        assert answer.status_code == 403, (where, name, answer.text)
    assert not file(home).exists() and not (home / ".ww" / "flags.json").exists() and not (home / ".claude" / "settings.json").exists()


def test_no_setting_is_changed_from_another_machine(home, monkeypatch):
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")
    for name, row in rows_of_the_terminal().items():
        answer = change(name, row.get("value"), was=row.get("value"), confirmed=True, auth=("coworker", "pw"), client=("192.0.2.7", 50000))
        assert code(answer) == (403, "level") and "on the machine itself" in answer.json()["detail"]["message"], name


def rows_of_the_terminal():
    return {row["name"]: row for row in dashboard.api_v2_settings()["settings"]}


@pytest.mark.parametrize("host, origin", [("127.0.0.1:8099", None), ("127.0.0.1:8099", "http://127.0.0.1:8099"),
                                          ("localhost:8099", "http://localhost:8099"), ("[::1]:8099", "http://[::1]:8099")])
def test_the_own_page_changes_it(home, host, origin):
    answer = change("hooks.peers", False, base_url=f"http://{host}", headers=SENT | ({"Origin": origin} if origin else {}))
    assert answer.status_code == 200 and settings.get("hooks.peers") is False


def test_no_foreign_page_can_show_the_dashboard_in_a_frame(home):
    """A page around it could lead the user's click to a switch, and that request would come from the own page."""
    client = TestClient(dashboard.app, **HERE)
    for path in ("/dashboard/", "/"):
        assert "frame-ancestors 'self'" in client.get(path).headers["content-security-policy"]


# ── TST-BW: what only the terminal changes ──────────────────────────────────

ONLY_TERMINAL = {  # written out, so that a changed level is noticed
    "llm.keep_claude_env": True, "llm.base_url": "https://gate.example", "llm.auth": None, "session.storage.path": "/a/b.db",
    "memory.qdrant_url": "http://127.0.0.1:1", "skills.rules_file": "/a/rules.json", "skills.dir": "/a/skills", "skills.flags_file": "/a/flags.json",
    "hooks.rules_file": "/a/rules.yaml", "dashboard.user": "me", "dashboard.password": None, "dashboard.web_dir": "/a/web",
    "dashboard.projects_root": "/a", "check.tests_checkout": "/a"}


def test_the_browser_is_refused_a_setting_of_the_terminal_and_the_terminal_is_not(home):
    assert {key.name for key in settings.KEYS if key.who == settings.TERMINAL} == set(ONLY_TERMINAL)
    for name, value in ONLY_TERMINAL.items():
        for how in ({"value": value}, {}):  # also back to the default
            answer = change(name, confirmed=True, **how)
            assert code(answer) == (403, "level") and f"ww config set {name}" in answer.json()["detail"]["message"]
    assert code(change("session.storage.type", "sqlite")) == (403, "level") and not file(home).exists()
    for name, value in ONLY_TERMINAL.items():
        if value is None:
            continue
        row = rows_of_the_terminal()[name]
        dashboard.api_v2_setting_set(name, {"value": value, "was": row["value"], "confirmed": True})
        assert settings.find(name).layer == "user" and settings.get(name) == value
        settings.to_default(name, confirmed=True)
        done = CliRunner().invoke(main, ["config", "set", "--yes", name, str(value).lower() if value is True else value])
        assert done.exit_code == 0 and settings.get(name) == value, done.output


@pytest.mark.parametrize("name", ["llm.auth", "dashboard.password"])
def test_a_secret_of_a_request_is_not_run_kept_or_told(home, tmp_path, caplog, capfd, name):
    """TST-BW, TST-CC"""
    from ww import backup

    proof = tmp_path / "ran"
    with caplog.at_level(logging.DEBUG):
        for value in ({"command": f"touch {proof}"}, {"env": "SOME_NAME"}, {"path": str(tmp_path / "key")}, MARK, {"env": MARK}):
            answer = change(name, value, was=None, confirmed=True)
            assert code(answer) == (403, "level") and MARK not in answer.text
            with pytest.raises(dashboard.HTTPException) as refused:
                dashboard.api_v2_setting_set(name, {"value": value, "was": None, "confirmed": True})
            assert MARK not in str(refused.value.detail)
        said = CliRunner().invoke(main, ["config", "set", name, MARK])
        assert said.exit_code == 1 and MARK not in said.output
        assert not proof.exists() and not file(home).exists()
        section, last = name.split(".")
        write(file(home), {section: {last: {"command": f"echo {MARK}2"}}})
        assert change("hooks.peers", False, auth=("coworker", MARK + "2")).status_code == 200
    kept = json.loads((backup.find("config") / str(file(home).resolve()).lstrip("/")).read_text())
    assert kept == {section: {last: {"command": f"echo {MARK}2"}}}, "the copy holds the way to it, as the file does"
    assert MARK not in caplog.text + "".join(capfd.readouterr())


def test_an_address_with_a_key_is_not_written_back_without_it(home):
    """The page shows it without the key; what is shown must not get into the file."""
    whole = f"https://me:{MARK}@gate.example/v1?key={MARK}"
    settings.set_user("llm.base_url", whole, confirmed=True)
    shown = rows_of_the_terminal()["llm.base_url"]["value"]
    assert shown == "set, not shown"
    with pytest.raises(dashboard.HTTPException) as refused:
        dashboard.api_v2_setting_set("llm.base_url", {"value": shown, "was": shown, "confirmed": True})
    assert refused.value.detail["error"] == "refused" and settings.get("llm.base_url") == whole
    dashboard.api_v2_setting_set("llm.base_url", {"value": "https://gate.example/v2", "was": shown, "confirmed": True})
    assert settings.get("llm.base_url") == "https://gate.example/v2"


# ── TST-BX, TST-BY: the question before a change ────────────────────────────

ASKS = [  # what the file holds, the setting, the new value (NOTHING: back to the default), what the question names
    ({}, "hooks.feature_gate", False, "without an active feature"),
    ({}, "hooks.feature_gate_skip", ["~/notes"], "without an active feature"),
    ({}, "llm.fallback", "deepseek", "DeepSeek"), ({"llm": {"fallback": "deepseek"}}, "llm.fallback", "gemini", "Google"),
    ({"llm": {"timeout": 10}}, "llm.fallback", "deepseek", "after 10 seconds"),
    ({"llm": {"provider": "off"}}, "llm.provider", "claude", "stand-in"), ({"llm": {"provider": "off"}}, "llm.provider", NOTHING, "stand-in"),
    ({"llm": {"fallback": "deepseek"}}, "llm.timeout", 10, "early"),
    ({"memory": {"capture": False}}, "memory.capture", True, "sent to the model"), ({"memory": {"capture": False}}, "memory.capture", NOTHING, "sent to the model"),
    ({"hooks": {"auto_handoff": False}}, "hooks.auto_handoff", True, "tracker"),
    ({}, "tracker.type", "jira", "Handoffs and tickets"), ({}, "tracker.project", "me/tickets", "me/tickets"),
    ({}, "ask.team", "big-group", "Anthropic, OpenAI, Z.ai, DeepSeek"), ({"ask": {"team": "big-group"}}, "ask.team", NOTHING, "Anthropic"),
    ({}, "ask.teams", {"mine": "main glm"}, "Z.ai"), ({}, "ask.seats", {"mine": "opencode:mistral/large"}, "mistral"),
    ({"ask": {"off": ["deepseek", "glm"]}}, "ask.off", ["glm"], "deepseek"), ({"ask": {"off": ["deepseek"]}}, "ask.off", NOTHING, "deepseek"),
    ({}, "memory.telemetry", True, "its maker"),
    ({}, "llm.base_url", "https://gate.example", "key"), ({}, "memory.qdrant_url", "http://x.example", "sent to this address"),
    ({}, "llm.keep_claude_env", True, "your shell"), ({"llm": {"keep_claude_env": True}}, "llm.keep_claude_env", False, "your shell"),
]
ASKS_NOTHING = [
    ({"hooks": {"feature_gate": False}}, "hooks.feature_gate", True), ({"hooks": {"feature_gate_skip": ["~/a", "~/b"]}}, "hooks.feature_gate_skip", ["~/a"]),
    ({"llm": {"fallback": "deepseek"}}, "llm.fallback", "off"), ({}, "llm.provider", "off"), ({}, "llm.timeout", 10),
    ({"llm": {"fallback": "deepseek", "timeout": 10}}, "llm.timeout", 20), ({"llm": {"fallback": "deepseek"}}, "llm.timeout", 30),
    ({}, "memory.capture", False), ({}, "hooks.auto_handoff", False), ({"tracker": {"type": "jira"}}, "tracker.type", "local"),
    ({"tracker": {"type": "local"}}, "tracker.project", "me/tickets"), ({}, "ask.off", ["deepseek"]),
    ({"ask": {"seats": {"mine": "claude:claude-opus-5-5"}}}, "ask.seats", {}), ({"memory": {"telemetry": True}}, "memory.telemetry", NOTHING),
    ({"llm": {"base_url": "https://gate.example"}}, "llm.base_url", ""), ({}, "hooks.peers", False),
]


def test_every_setting_with_a_question_has_a_case():
    assert {key.name for key in settings.KEYS if key.asks} == {name for _, name, *_ in ASKS}


def put(name, value, confirmed=False):
    """As the terminal page: it may change all of them."""
    row = rows_of_the_terminal()[name]
    return dashboard.api_v2_setting_set(name, {"was": row.get("own", row.get("value")), "confirmed": confirmed} | ({} if value is NOTHING else {"value": value}))


@pytest.mark.parametrize("held, name, value, words", ASKS)
def test_a_change_that_opens_or_sends_something_asks_first(home, held, name, value, words):
    write(file(home), held)
    before = file(home).read_text()
    with pytest.raises(dashboard.HTTPException) as asked:
        put(name, value)
    detail = asked.value.detail
    assert (asked.value.status_code, detail["error"]) == (409, "confirm") and words in detail["message"] and detail["yes"]
    assert file(home).read_text() == before
    put(name, value, confirmed=True)
    assert file(home).read_text() != before


@pytest.mark.parametrize("held, name, value", ASKS_NOTHING)
def test_a_change_the_other_way_asks_nothing(home, held, name, value):
    write(file(home), held)
    assert put(name, value)["said"].startswith("Saved.")


@pytest.mark.parametrize("seat, team", [(f"nope-{MARK}", "bad"), (5, "bad"), ("codex:gpt-6.3-astra@high", 5),
                                        ("codex:gpt-6.3-astra@high", [5, {"x": MARK}])])
def test_a_wrong_seat_or_team_in_the_file_is_not_repeated_by_the_question(home, seat, team):
    """A seat written by hand may be a key. The question leaves out what cannot be read, and the answer never holds it."""
    write(file(home), {"ask": {"seats": {"bad": seat}, "teams": {"mine": {"main": team}}}})
    answer = change("ask.team", "mine")
    assert answer.status_code == 200, answer.text
    assert MARK not in answer.text and "nope" not in answer.text


def test_the_default_asks_when_an_older_place_would_send_again(home):
    (home / ".ww" / "coworker.yaml").write_text("options:\n  tracker_repo: me/older\n")
    write(file(home), {"tracker": {"type": "local"}})
    with pytest.raises(dashboard.HTTPException) as asked:
        put("tracker.type", NOTHING)
    assert "me/older" in asked.value.detail["message"]
    (home / ".ww" / "coworker.yaml").unlink()
    write(home / ".claude" / "CLAUDE.md", "tracker: github:me/line\n")
    with pytest.raises(dashboard.HTTPException) as asked:
        put("tracker.type", NOTHING)
    assert "me/line" in asked.value.detail["message"]


def test_the_command_asks_at_a_terminal_and_needs_a_yes_without_one(home, monkeypatch):
    """TST-BY"""
    def run(*args, **how):
        return CliRunner().invoke(main, ["config", "set", "llm.fallback", "deepseek", *args], **how)

    done = run(input="y\n")
    assert done.exit_code == 1 and "--yes" in done.output and "DeepSeek" in done.output and not file(home).exists()
    monkeypatch.setattr("ww.cli_config._at_a_terminal", lambda: True)
    done = run(input="n\n")
    assert done.exit_code == 1 and not file(home).exists()
    assert run(input="y\n").exit_code == 0 and written(home) == {"llm": {"fallback": "deepseek"}}
    file(home).unlink()
    monkeypatch.setattr("ww.cli_config._at_a_terminal", lambda: False)
    assert run("--yes").exit_code == 0 and written(home) == {"llm": {"fallback": "deepseek"}}


# ── TST-BZ: somebody else decides ───────────────────────────────────────────


def test_what_somebody_else_decides_is_refused(home, monkeypatch):
    folder = project(home)
    write(folder / ".ww" / "walter-worker.json", {"memory": {"skill_threshold": 5}})
    monkeypatch.setenv("WW_FEATURE_GATE", "on")
    monkeypatch.setenv("COWORKER_OUTPUT_LANGUAGE", "Welsh")
    write(home / ".claude" / "settings.json", {"env": {"WW_NOTIFY": "off"}, "statusLine": {"type": "command", "command": "mine.sh"}})
    before = (home / ".claude" / "settings.json").read_text()
    for name, value, who in (("hooks.feature_gate", False, "WW_FEATURE_GATE"), ("output.language", "English", "COWORKER_OUTPUT_LANGUAGE"),
                             ("hooks.notify", True, "settings.json"), ("statusline", True, "--replace")):
        answer = change(name, value, confirmed=True)
        assert code(answer) == (409, "locked") and who in answer.json()["detail"]["message"] and who in rows()[name]["locked"]
    assert not file(home).exists() and (home / ".claude" / "settings.json").read_text() == before
    assert change("memory.skill_threshold", 7).status_code == 200
    assert rows()["memory.skill_threshold"]["overrides"] == [{"where": str(folder / ".ww" / "walter-worker.json"), "says": "5"}]


def test_a_stand_in_that_is_never_asked_says_so(home):
    write(file(home), {"llm": {"provider": "off", "fallback": "deepseek"}})
    assert "no cloud model is asked" in rows()["llm.fallback"]["note"] and rows()["llm.timeout"]["note"] == ""
