"""One file for every setting, and where each value came from (PRD 2026-12-23 P0-3)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from ww import config, places, settings
from ww.cli import main
from ww.memory import llm
from ww.models import ProjectCatalog, ProjectEntry

HOOKS = Path(settings.__file__).parent / "analytics" / "hooks"
REAL_CLAUDE_CLI = llm.claude_cli  # taken before conftest replaces it


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name in places.both_names({key.env: "" for key in settings.KEYS if key.env} | {settings.FILE_ENV: ""}):
        monkeypatch.delenv(name, raising=False)
    places.make_folder()
    return home


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def project(home, name="shop", listed=True):
    """A project folder with its own file; in the catalog unless told otherwise."""
    folder = home / "project" / name
    folder.mkdir(parents=True)
    if listed:
        config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name=name, local_path=str(folder))]))
    return folder


def test_with_no_file_every_setting_has_its_default(home):
    values, problems = settings.explain()
    assert problems == []
    assert {v.key for v in values} == {k.name for k in settings.KEYS}
    assert all(v.source == "default" for v in values)
    assert settings.get("profile") == "work" and settings.get("llm.fallback") == "off"


def test_the_users_file_sets_a_value_and_is_named_as_its_source(home):
    file = write(home / ".ww/walter-worker.json", {"profile": "personal", "memory": {"skill_threshold": 4}})
    assert settings.find("profile") == settings.Value("profile", "personal", str(file), "user")
    assert settings.get("memory.skill_threshold") == 4


def test_the_environment_wins_over_the_file(home, monkeypatch):
    write(home / ".ww/walter-worker.json", {"memory": {"skill_threshold": 4}, "hooks": {"notify": True}})
    monkeypatch.setenv("WW_SKILL_THRESHOLD", "7")
    monkeypatch.setenv("WW_NOTIFY", "0")
    assert settings.find("memory.skill_threshold") == settings.Value(
        "memory.skill_threshold", 7, "environment variable WW_SKILL_THRESHOLD", "environment")
    assert settings.get("hooks.notify") is False


def test_a_variable_with_its_old_name_counts_and_is_the_one_that_is_named(home, monkeypatch):
    """What a person reads names the variable that holds the value (DSGN-L)."""
    old = {new: name for new in ("WW_NOTIFY", "WW_DASHBOARD_PASSWORD", "WW_CONFIG")
           for name in places.both_names({new: ""}) if name != new}
    monkeypatch.setenv(old["WW_NOTIFY"], "0")
    monkeypatch.setenv(old["WW_DASHBOARD_PASSWORD"], "pw")
    assert settings.find("hooks.notify") == settings.Value(
        "hooks.notify", False, f"environment variable {old['WW_NOTIFY']}", "environment")
    assert settings.shown(settings.find("dashboard.password")) == f"env {old['WW_DASHBOARD_PASSWORD']} (set)"
    assert settings.secret("dashboard.password") == "pw"
    monkeypatch.setenv("WW_NOTIFY", "1")
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "new")
    assert settings.find("hooks.notify") == settings.Value(
        "hooks.notify", True, "environment variable WW_NOTIFY", "environment")
    assert settings.secret("dashboard.password") == "new"
    monkeypatch.setenv(old["WW_CONFIG"], str(home / "old.json"))
    assert settings.user_file() == home / "old.json"
    monkeypatch.setenv("WW_CONFIG", str(home / "new.json"))
    assert settings.user_file() == home / "new.json"


def test_a_default_in_our_folder_names_the_folder_in_use(home):
    paths = {"session.storage.path": "analytics/analytics.db", "skills.flags_file": "flags.json",
             "hooks.rules_file": "rules.yaml"}
    for folder in (places.FOLDER, places.OLD_FOLDER):
        assert {key: settings.get(key) for key in paths} == {key: f"~/{folder}/{path}" for key, path in paths.items()}
        assert settings.path("session.storage.path") == home / folder / paths["session.storage.path"]
        (home / ".ww" / places.MARKER).unlink(missing_ok=True)  # and ~/.ww is not ours any more


def test_a_projects_new_folder_is_read_before_its_old_one(home):
    folder = project(home)
    for name, repo in ((places.OLD_FOLDER, "me/old"), (places.FOLDER, "me/new")):
        file = write(folder / name / "walter-worker.json", {"tracker": {"project": repo}})
        assert settings.find("tracker.project", folder) == settings.Value("tracker.project", repo, str(file), "project")


def test_the_old_places_still_count_until_the_file_says_otherwise(home, set_cloud_llm):
    set_cloud_llm("deepseek")
    (home / ".ww/notify-off").touch()
    assert settings.find("llm.fallback").source == "coworker.yaml options.cloud_llm (plugin option)"
    assert settings.get("llm.fallback") == "deepseek"
    assert settings.find("hooks.notify") == settings.Value(
        "hooks.notify", False, f"marker file {home / '.ww/notify-off'}", "old")
    write(home / ".ww/walter-worker.json", {"llm": {"fallback": "off"}, "hooks": {"notify": True}})
    assert settings.get("llm.fallback") == "off" and settings.get("hooks.notify") is True


def test_a_catalog_projects_file_overrides_the_users(home, monkeypatch):
    write(home / ".ww/walter-worker.json", {"tracker": {"type": "local"}, "memory": {"skill_threshold": 4}})
    folder = project(home)
    file = write(folder / ".ww/walter-worker.json", {"tracker": {"type": "github", "project": "me/shop"}})
    (folder / "src").mkdir()
    assert settings.find("tracker.project", folder / "src") == settings.Value("tracker.project", "me/shop", str(file), "project")
    assert settings.get("tracker.type", folder) == "github"
    assert settings.get("memory.skill_threshold", folder) == 4  # the project's file does not name it
    assert settings.get("tracker.type", home) == "local"  # outside the project


def test_a_worktree_of_a_catalog_project_counts(home):
    repo = project(home)
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "first"], check=True)
    tree = home / "project" / "shop-worktrees" / "fix"
    subprocess.run([*git, "worktree", "add", "-q", str(tree)], check=True)
    write(tree / ".ww/walter-worker.json", {"tracker": {"type": "github"}})
    assert settings.get("tracker.type", tree) == "github"


@pytest.mark.parametrize("claim", ["the repository", "the entry of another worktree", "a folder with commondir", "an entry of its own"])
def test_a_folder_that_only_says_it_is_a_worktree_does_not_count(home, claim):
    """A worktree counts when the repository knows it too: anybody can write a file `.git` into a folder."""
    repo = project(home)
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "first"], check=True)
    subprocess.run([*git, "worktree", "add", "-q", str(home / "fix")], check=True)
    folder = home / "cloned"
    write(folder / ".ww/walter-worker.json", {"tracker": {"type": "github"}})
    if claim == "a folder with commondir":
        subprocess.run(["git", "init", "-q", str(folder)], check=True)
        (folder / ".git/commondir").write_text(str(repo / ".git"))
    elif claim == "an entry of its own":
        entry = folder / "x/worktrees/fix"
        entry.mkdir(parents=True)
        (entry / "gitdir").write_text(f"{folder}/.git\n")
        (entry / "commondir").write_text(str(repo / ".git"))
        (entry / "HEAD").write_text("ref: refs/heads/x\n")
        (folder / ".git").write_text(f"gitdir: {entry}\n")
    else:
        (folder / ".git").write_text(f"gitdir: {repo}/.git{'/worktrees/fix' * (claim != 'the repository')}\n")
    assert settings.get("tracker.type", folder) == "local"
    assert any("not a project of the catalog" in problem for problem in settings.explain(folder)[1])


def test_a_project_outside_the_catalog_is_not_read(home):
    folder = project(home, "cloned", listed=False)
    file = write(folder / ".ww/walter-worker.json", {"tracker": {"type": "github"}})
    values, problems = settings.explain(folder)
    assert settings.get("tracker.type", folder) == "local"
    assert problems == [f"{file} is not read: its folder is not a project of the catalog"]


def test_a_projects_file_cannot_decide_where_data_goes(home):
    """A repository someone else wrote must not switch a cloud model on, or name a command to run."""
    folder = project(home)
    file = write(folder / ".ww/walter-worker.json", {
        "llm": {"fallback": "deepseek", "base_url": "https://example.test", "auth": {"command": "cat /etc/passwd"}},
        "profile": "personal"})
    values, problems = settings.explain(folder)
    got = {v.key: v for v in values}
    assert got["llm.fallback"].value == "off" and got["llm.base_url"].value == "" and got["llm.auth"].value is None
    assert got["profile"].value == "work"
    assert f"{file}: llm.fallback is not read from a project's file; set it in {settings.user_file()}" in problems
    assert len(problems) == 4


def test_a_secret_is_a_reference_never_text(home, monkeypatch):
    file = write(home / ".ww/walter-worker.json", {"dashboard": {"password": "hunter2"},
                                                         "llm": {"auth": {"env": "MY_LLM_KEY"}}})
    values, problems = settings.explain()
    assert settings.get("dashboard.password") is None and settings.secret("dashboard.password") == ""
    assert problems == [f'{file}: dashboard.password: a secret is written as a reference, '
                        '{"env": "NAME"} or {"command": "..."}, never as text']
    assert settings.secret("llm.auth") == ""
    monkeypatch.setenv("MY_LLM_KEY", "k-123")
    assert settings.secret("llm.auth") == "k-123"
    write(file, {"llm": {"auth": {"command": "printf from-a-command"}}})
    assert settings.secret("llm.auth") == "from-a-command"
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")
    assert settings.secret("dashboard.password") == "pw"


@pytest.mark.parametrize("model", ["--dangerously-skip-permissions", "sonnet,-p", " -x"])
def test_a_model_that_begins_with_a_dash_is_refused_as_a_seat_is(home, monkeypatch, model):
    """It goes to `claude --model` and would be read as an option there."""
    with pytest.raises(settings.Refused) as refused:
        settings.set_user("llm.model", model)
    assert model.strip() not in str(refused.value) and not (home / ".ww/walter-worker.json").exists()
    write(home / ".ww/walter-worker.json", {"llm": {"model": model}})
    assert settings.get("llm.model") == ""
    monkeypatch.setenv("WW_LLM_MODELS", model)
    assert settings.get("llm.model") == ""
    settings.set_user("llm.model", "sonnet,opus")  # the variable that cannot be taken leaves the file in force
    assert settings.get("llm.model") == "sonnet,opus"


def test_a_value_the_key_cannot_take_is_said_and_skipped(home):
    file = write(home / ".ww/walter-worker.json", {
        "session": {"storage": {"type": "postgres"}}, "llm": {"fallback": "openai"},
        "memory": {"skill_threshold": "many"}, "colour": "blue"})
    values, problems = settings.explain()
    assert settings.get("session.storage.type") == "sqlite" and settings.get("llm.fallback") == "off"
    assert settings.get("memory.skill_threshold") == 10
    assert sorted(problems) == sorted([
        f"{file}: colour is not a setting",
        f"{file}: session.storage.type: the value is not one of sqlite",
        f"{file}: llm.fallback: the value is not one of off, deepseek, gemini",
        f"{file}: memory.skill_threshold: the value is not a whole number from 1 to 1000",
    ])


def test_a_file_that_is_not_json_changes_nothing(home):
    file = home / ".ww/walter-worker.json"
    file.write_text("{ not json", encoding="utf-8")
    values, problems = settings.explain()
    assert all(v.source == "default" for v in values)
    assert len(problems) == 1 and problems[0].startswith(f"{file} is not read: ")


# ── ww config ─────────────────────────────────────────────────────────


def test_config_show_lists_every_value_and_its_source(home, monkeypatch):
    file = write(home / ".ww/walter-worker.json", {"profile": "personal", "llm": {"auth": {"env": "MY_KEY"}}})
    monkeypatch.setenv("WW_DASHBOARD_USER", "walter")
    monkeypatch.setenv("MY_KEY", "k-secret-123")
    out = CliRunner().invoke(main, ["config", "show", "--json"])
    assert out.exit_code == 0, out.output
    shown = json.loads(out.output)
    rows = {row["key"]: row for row in shown["settings"]}
    assert set(rows) == {k.name for k in settings.KEYS}
    assert rows["profile"] == {"key": "profile", "value": "personal", "source": str(file)}
    assert rows["dashboard.user"]["source"] == "environment variable WW_DASHBOARD_USER"
    assert rows["llm.fallback"] == {"key": "llm.fallback", "value": "off", "source": "default"}
    assert rows["llm.auth"]["value"] == "env MY_KEY (set)" and "k-secret-123" not in out.output
    assert shown["files"] == {"user": str(file), "project": None} and shown["problems"] == []

    table = CliRunner().invoke(main, ["config", "show"])
    assert table.exit_code == 0 and "k-secret-123" not in table.output
    for word in ("profile", "personal", "llm.fallback", "default", "WW_DASHBOARD_USER"):
        assert word in table.output


def test_config_show_says_what_is_wrong_in_the_file(home):
    write(home / ".ww/walter-worker.json", {"colour": "blue"})
    out = CliRunner().invoke(main, ["config", "show"])
    assert "Not used: ~/.ww/walter-worker.json: colour is not a setting" in out.output


def test_config_get_prints_one_value_and_refuses_an_unknown_key(home):
    write(home / ".ww/walter-worker.json", {"skills": {"auto_apply": ["guardrail", "english-coach"]}})
    assert CliRunner().invoke(main, ["config", "get", "skills.auto_apply"]).output == '["guardrail", "english-coach"]\n'
    assert CliRunner().invoke(main, ["config", "get", "profile"]).output == "work\n"
    assert CliRunner().invoke(main, ["config", "get", "nothing.here"]).exit_code != 0


def test_config_set_writes_one_value_and_keeps_the_rest(home):
    file = write(home / ".ww" / "walter-worker.json", {"hooks": {"notify": False}, "mine": 1})
    out = CliRunner().invoke(main, ["config", "set", "profile", "personal"])
    assert out.exit_code == 0, out.output
    assert "profile" in out.output and "walter-worker.json" in out.output
    CliRunner().invoke(main, ["config", "set", "skills.auto_apply", '["guardrail"]'])
    CliRunner().invoke(main, ["config", "set", "--yes", "hooks.feature_gate", "false"])
    assert json.loads(file.read_text()) == {
        "hooks": {"notify": False, "feature_gate": False}, "mine": 1,
        "profile": "personal", "skills": {"auto_apply": ["guardrail"]}}
    assert settings.get("profile") == "personal"


def test_config_set_refuses_what_the_key_cannot_take(home):
    file = home / ".ww" / "walter-worker.json"
    for args in (["nothing.here", "1"], ["profile", "holiday"], ["llm.auth", "sk-plain-text-key"]):
        out = CliRunner().invoke(main, ["config", "set", *args])
        assert out.exit_code != 0, args
    assert "sk-plain-text-key" not in out.output  # a refused secret is not printed back
    assert not file.exists()


def test_config_set_leaves_a_file_it_cannot_read_alone(home):
    file = home / ".ww" / "walter-worker.json"
    file.write_text('{"profile": "personal",', encoding="utf-8")
    out = CliRunner().invoke(main, ["config", "set", "profile", "work"])
    assert out.exit_code != 0 and "is not changed" in out.output
    assert file.read_text(encoding="utf-8") == '{"profile": "personal",'
    assert sorted(p.name for p in file.parent.iterdir()) == [places.MARKER, ".walter-worker.json.lock", "walter-worker.json"]  # no half-written file


def test_a_hook_can_ask_without_the_command_line(home):
    write(home / ".ww/walter-worker.json", {"hooks": {"notify": False}})
    asked = subprocess.run([sys.executable, "-m", "ww.settings", "hooks.notify"], capture_output=True, text=True)
    assert asked.stdout == "false\n"


# ── what reads the settings ─────────────────────────────────────────────────


def test_llm_provider_off_still_asks_claude(home, monkeypatch):
    """Off is for models asked through an API and a key; `claude -p` runs on the user's own login (owner, 2026-12-25)."""
    monkeypatch.setattr(llm, "claude_cli", REAL_CLAUDE_CLI)  # conftest hides it
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/claude")
    assert llm.model_available() is True
    write(home / ".ww/walter-worker.json", {"llm": {"provider": "off"}})
    assert llm.claude_cli() == "/usr/bin/claude" and llm.model_available() is True
    monkeypatch.setenv("DEEPSEEK_API_KEY", "a-key-that-is-set")
    write(home / ".ww/walter-worker.json", {"llm": {"provider": "off", "fallback": "deepseek"}})
    assert [p["provider"] for p in llm.LLMClient()._build_provider_list()] == ["claude"], "and nothing stands in for it"


def test_llm_provider_off_stops_the_fallback_model_too(home, monkeypatch):
    """A cloud model named as the fallback, with its key set, is not asked, also where there is no `claude`."""
    monkeypatch.setenv("DEEPSEEK_API_KEY", "a-key-that-is-set")
    write(home / ".ww/walter-worker.json", {"llm": {"provider": "off", "fallback": "deepseek"}})
    assert llm.cloud_provider() is None and llm.model_available() is False
    with pytest.raises(llm.ModelUnavailable) as refused:
        llm.LLMClient().chat(messages=[{"role": "user", "content": "hello"}])
    assert "llm.provider is off" in str(refused.value) and refused.value.retry_later is False


def test_the_fallback_model_its_address_and_its_key_come_from_the_file(home, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "the-usual-variable")
    assert llm.cloud_provider() is None  # a key alone turns nothing on
    write(home / ".ww/walter-worker.json", {"llm": {"fallback": "deepseek"}})
    assert llm.cloud_provider()["base_url"] == "https://api.deepseek.com"
    assert llm.cloud_key(llm.cloud_provider()) == "the-usual-variable"
    write(home / ".ww/walter-worker.json", {"llm": {
        "fallback": "deepseek", "base_url": "https://llm.example.test/v1", "auth": {"env": "COMPANY_LLM_KEY"}}})
    monkeypatch.setenv("COMPANY_LLM_KEY", "from-the-reference")
    (asked,) = llm.LLMClient()._build_provider_list()
    assert (asked["provider"], asked["base_url"], asked["api_key"]) == (
        "deepseek", "https://llm.example.test/v1", "from-the-reference")


def test_the_dashboard_password_can_be_a_reference_in_the_file(home, monkeypatch):
    from ww.dashboard import app as dashboard
    from fastapi.testclient import TestClient

    write(home / ".ww/walter-worker.json", {"dashboard": {"user": "walter", "password": {"env": "BOARD_PW"}}})
    monkeypatch.setenv("BOARD_PW", "open-sesame")
    client = TestClient(dashboard.app)
    assert client.get("/api/v2/site").status_code == 401
    assert client.get("/api/v2/site", auth=("walter", "open-sesame")).status_code == 200


def test_a_tracker_setting_that_nothing_read_is_gone(home):
    write(home / ".ww/walter-worker.json", {"tracker": {"type": "jira", "url": "https://x.invalid"}})
    assert settings.get("tracker.type", home) == "jira"
    assert [name for name in settings.BY_NAME if name.startswith("tracker.")] == ["tracker.type", "tracker.project"]


# ── the hooks read the file without the package, and must say the same ───────


def hook(home, script, payload, **env):
    """Run one hook with the interpreter and the program it finds in the home folder."""
    built = home / ".ww" / "bin"
    built.mkdir(exist_ok=True)
    for name, target in (("ww", shutil.which("true")), ("python", sys.executable)):
        if not (built / name).exists():
            (built / name).symlink_to(target)
    tools = home / "tools"
    tools.mkdir(exist_ok=True)
    for name in ("notify-send", "osascript"):  # Linux, macOS
        (tools / name).write_text(f"#!/bin/sh\necho sent >> '{home}/sent'\n")
        (tools / name).chmod(0o755)
    run = ["bash", str(HOOKS / script)] if script.endswith(".sh") else [sys.executable, str(HOOKS / script)]
    return subprocess.run(run, input=json.dumps(payload), capture_output=True, text=True,
                          env={"HOME": str(home), "PATH": f"{tools}:/usr/bin:/bin", **env}).stdout


@pytest.mark.parametrize("data, env, marker, on", [
    ({"hooks": {"notify": "off"}}, "", False, False),
    ({"hooks.notify": False}, "", False, False),
    ({"hooks": {"notify": True}}, "", True, True),
    ({}, "", True, False),
    ({}, "off", False, False),
    ({}, "False", False, False),
    ({}, "1", True, True),
])
def test_the_notification_hook_agrees_with_config_show(home, monkeypatch, data, env, marker, on):
    write(home / ".ww/walter-worker.json", data)
    if marker:
        (home / ".ww/notify-off").touch()
    if env:
        monkeypatch.setenv("WW_NOTIFY", env)
    hook(home, "on-notification.sh", {"session_id": "s", "cwd": "/x", "message": "m"}, WW_NOTIFY=env)
    assert (settings.get("hooks.notify"), (home / "sent").exists()) == (on, on)


@pytest.mark.parametrize("data, refused", [
    ({}, True),
    ({"hooks.feature_gate": False}, False),
    ({"hooks": {"feature_gate_skip": "~/notes, ~/project/shop"}}, False),
    ({"hooks.feature_gate_skip": ["~/project/shop"]}, False),
])
def test_the_edit_gate_takes_every_form_config_show_takes(home, data, refused):
    folder = project(home)
    (home / ".ww/project.yaml").write_text(f"projects:\n- name: shop\n  local_path: {folder}\n")  # where the hook looks
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    file = write(home / ".ww/walter-worker.json", data)
    assert not any(str(file) in p for p in settings.explain(home)[1])
    said = hook(home, "feature_gate.py", {"tool_name": "Write", "cwd": str(folder), "session_id": "s",
                                          "tool_input": {"file_path": str(folder / "a")}})
    assert ('"deny"' in said) == refused


def test_a_scope_in_capitals_counts_for_the_edit_gate_too(home):
    folder = project(home, listed=False)
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    write(home / ".ww/walter-worker.json", {"hooks": {"sdd_scope": "All"}})
    assert settings.get("hooks.sdd_scope") == "all"
    assert '"deny"' in hook(home, "feature_gate.py", {"tool_name": "Write", "cwd": str(folder), "session_id": "s",
                                                      "tool_input": {"file_path": str(folder / "a")}})


def test_the_skill_gate_finds_its_file_under_the_dotted_name(home):
    flags = write(home / "flags.json", {"skill:commit": False})
    write(home / ".ww/walter-worker.json", {"skills.flags_file": str(flags)})
    assert '"deny"' in hook(home, "skill_gate.py", {"tool_name": "Skill", "session_id": "s", "tool_input": {"skill": "commit"}})


# ── ww config set ───────────────────────────────────────────────────────────


def test_config_set_refuses_a_word_that_is_neither_true_nor_false(home):
    """`nope` used to switch the sending of usage figures on."""
    for key, word in (("memory.telemetry", "nope"), ("memory.capture", "flase"), ("hooks.notify", "disabled")):
        out = CliRunner().invoke(main, ["config", "set", key, word])
        assert out.exit_code != 0 and "neither true nor false" in out.output
    assert not (home / ".ww/walter-worker.json").exists()
    write(home / ".ww/walter-worker.json", {"memory": {"telemetry": "nope"}})
    assert settings.get("memory.telemetry") is False


def test_config_set_replaces_the_value_however_its_name_was_written(home):
    file = write(home / ".ww/walter-worker.json",
                 {"memory": {"capture": True, "telemetry": False}, "memory.capture": True, "session": {"storage.path": "/a"}})
    CliRunner().invoke(main, ["config", "set", "memory.capture", "false"])
    CliRunner().invoke(main, ["config", "set", "session.storage.path", "/b"])
    assert settings.get("memory.capture") is False and settings.get("session.storage.path") == "/b"
    assert json.loads(file.read_text()) == {"memory": {"telemetry": False, "capture": False}, "session": {"storage": {"path": "/b"}}}


def test_config_set_writes_through_a_link_and_keeps_the_mode(home):
    real = write(home / "dotfiles/ww.json", {"mine": 1})
    real.chmod(0o644)
    file = home / ".ww/walter-worker.json"
    file.symlink_to(real)
    CliRunner().invoke(main, ["config", "set", "profile", "personal"])
    assert file.is_symlink() and json.loads(real.read_text()) == {"mine": 1, "profile": "personal"}
    assert real.stat().st_mode & 0o777 == 0o644


def test_a_name_that_looks_like_a_number_is_text(home):
    assert CliRunner().invoke(main, ["config", "set", "dashboard.user", "123"]).exit_code == 0
    assert settings.get("dashboard.user") == "123"


def test_config_show_works_in_a_folder_that_was_deleted(home, monkeypatch):
    gone = home / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    assert settings.explain()[1] == []


@pytest.mark.parametrize("value", ["0", "-5", "3601", "2.5", "true", "soon"])
def test_a_time_for_the_model_that_cannot_be_is_refused(home, value):
    """A wait of no time fails every call, and one of weeks ends capture with an error of the timer."""
    done = CliRunner().invoke(main, ["config", "set", "llm.timeout", "--", value])
    assert done.exit_code == 1 and "is not a whole number from 1 to 3600" in done.output, done.output
    assert not settings.user_file().exists()
    file = write(home / ".ww/walter-worker.json", {"llm": {"timeout": json.loads(value) if value != "soon" else value}})
    values, problems = settings.explain(only="llm.timeout")
    assert values[0].value == 120 and problems[0].startswith(f"{file}: llm.timeout: ")


@pytest.mark.parametrize("value", [1, 300, 3600])
def test_the_time_for_the_model_is_kept(home, value):
    assert CliRunner().invoke(main, ["config", "set", "llm.timeout", str(value)]).exit_code == 0
    assert settings.get("llm.timeout") == value


@pytest.mark.parametrize("value, taken", [("1", True), ("1000", True), ("0", False), ("-5", False), ("1001", False), ("many", False)])
def test_the_steps_before_a_skill_have_limits(home, monkeypatch, value, taken):
    """core-cli TST-BR: by command, in the file and in the variable."""
    said = CliRunner().invoke(main, ["config", "set", "memory.skill_threshold", "--", value])
    assert said.exit_code == (0 if taken else 1)
    file = home / ".ww/walter-worker.json"
    if taken:
        assert settings.get("memory.skill_threshold") == int(value)
    else:
        assert "from 1 to 1000" in said.output and not file.exists()
    write(file, {"memory": {"skill_threshold": int(value) if value != "many" else value}})
    values, problems = settings.explain(only="memory.skill_threshold")
    assert (values[0].layer, bool(problems)) == (("user", False) if taken else ("default", True))
    write(file, {"memory": {"skill_threshold": 7}})
    monkeypatch.setenv("WW_SKILL_THRESHOLD", value)
    values, problems = settings.explain(only="memory.skill_threshold")
    assert (values[0].value, bool(problems)) == ((int(value), False) if taken else (7, True))
