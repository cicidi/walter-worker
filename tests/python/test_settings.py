"""One file for every setting, and where each value came from (PRD 2026-12-23 P0-3)."""
from __future__ import annotations

import json
import subprocess

import pytest
from click.testing import CliRunner
from coworker import config, places, settings
from coworker.cli import main
from coworker.memory import llm
from coworker.models import ProjectCatalog, ProjectEntry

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


def test_a_value_the_key_cannot_take_is_said_and_skipped(home):
    file = write(home / ".ww/walter-worker.json", {
        "session": {"storage": {"type": "postgres"}}, "llm": {"fallback": "openai"},
        "memory": {"skill_threshold": "many"}, "colour": "blue"})
    values, problems = settings.explain()
    assert settings.get("session.storage.type") == "sqlite" and settings.get("llm.fallback") == "off"
    assert settings.get("memory.skill_threshold") == 10
    assert sorted(problems) == sorted([
        f"{file}: colour is not a setting",
        f"{file}: session.storage.type: 'postgres' is not one of sqlite",
        f"{file}: llm.fallback: 'openai' is not one of off, deepseek, gemini",
        f"{file}: memory.skill_threshold: 'many' is not a int",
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
    CliRunner().invoke(main, ["config", "set", "hooks.feature_gate", "false"])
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
    assert sorted(p.name for p in file.parent.iterdir()) == [places.MARKER, "walter-worker.json"]  # no half-written file


def test_a_hook_can_ask_without_the_command_line(home):
    import sys

    write(home / ".ww/walter-worker.json", {"hooks": {"notify": False}})
    asked = subprocess.run([sys.executable, "-m", "coworker.settings", "hooks.notify"], capture_output=True, text=True)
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
    from coworker.dashboard import app as dashboard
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
