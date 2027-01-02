"""The switches that the page Flags had, on the page Settings: each changes the place its command reads (core-cli TST-BT)."""
from __future__ import annotations

import json
import subprocess

import pytest
import yaml
from click.testing import CliRunner
from fastapi.testclient import TestClient

from ww import backup, config, migrate, places, settings, settings_page
from ww.cli import main
from ww.dashboard.app import app
from ww.models import ProjectCatalog, ProjectEntry

HEADERS = {"X-Coworker-Dashboard": "1"}


@pytest.fixture
def home(tmp_path, monkeypatch):
    from ww.analytics.hooks import pr_mode

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    program = places.make_folder() / "bin" / "ww"
    program.parent.mkdir()
    program.write_text("#!/bin/sh\n")
    program.chmod(0o755)
    for name in ("spec-write", "wayfinder"):
        (home / ".claude" / "skills" / name).mkdir(parents=True)
        (home / ".claude" / "skills" / name / "SKILL.md").write_text("---\nname: x\n---\n")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    for name in places.both_names({key.env: "" for key in settings.KEYS if key.env} | {settings.FILE_ENV: ""}):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("WW_FLAGS_FILE", str(home / ".ww" / "flags.json"))
    monkeypatch.setattr(config, "GLOBAL_CONFIG", home / ".ww" / "coworker.yaml")
    monkeypatch.setattr(pr_mode.feature_gate, "HOME", str(home))
    return home


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def shop(home):
    """A project of the catalog."""
    folder = home / "project" / "shop"
    folder.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="shop", local_path=str(folder))]))
    return folder


def row(name):
    return next(r for r in settings_page.listing(True)["settings"] if r["name"] == name)


def put(name, value):
    return settings_page.change(name, {"was": row(name)["value"], "value": value, "confirmed": True}, in_browser=True)


ON_OFF = {"hooks.feature_gate": True, "memory.feature_notes": True, "memory.capture": True, "hooks.auto_handoff": True,
          "hooks.peers": True, "hooks.notify": True, "statusline.github": True}


def test_with_nothing_set_each_switch_shows_its_default(home):
    found = settings_page.listing(True)
    rows = {r["name"]: r for r in found["settings"]}
    for name, on in {**ON_OFF, "opencode.enabled": False, "statusline": False}.items():
        assert (rows[name]["value"], rows[name]["default"], rows[name]["source"], rows[name]["locked"]) == (on, on, "default", "")
    assert rows["llm.fallback"]["value"] == "off" and rows["llm.fallback"]["choices"] == ["off", "deepseek", "gemini"]
    assert rows["skills.auto_apply"]["value"] == [] and rows["skills.auto_apply"]["offers"] == ["spec-write", "wayfinder"]
    assert found["problems"] == [] and found["pr_mode"] == {"default": "auto", "repos": [], "sessions": []}


@pytest.mark.parametrize("name", ON_OFF)
def test_a_setting_is_written_where_its_command_writes_it(home, name):
    write(settings.user_file(), {"profile": "personal"})
    put(name, False)
    assert CliRunner().invoke(main, ["config", "get", name]).output == "false\n"
    assert not row(name)["value"] and row(name)["source"] == str(settings.user_file())
    CliRunner().invoke(main, ["config", "set", "--yes", name, "true"])
    assert row(name)["value"]
    assert settings.get("profile") == "personal", "the rest of the file stays"


def test_the_older_file_that_switches_off_is_shown_and_can_be_overruled(home):
    (home / ".ww" / "notify-off").touch()
    assert not row("hooks.notify")["value"] and "notify-off" in row("hooks.notify")["source"]
    put("hooks.notify", True)
    assert row("hooks.notify")["value"] and settings.get("hooks.notify") is True


def test_the_cloud_model_is_chosen_and_an_unknown_one_refused(home):
    put("llm.fallback", "gemini")
    assert settings.get("llm.fallback") == row("llm.fallback")["value"] == "gemini"
    with pytest.raises(settings.Refused):
        put("llm.fallback", "other")


def test_a_skill_is_kept_on_and_let_go(home):
    settings.set_user("skills.auto_apply", ["my-plugin:coach"])
    put("skills.auto_apply", ["my-plugin:coach", "wayfinder"])
    assert settings.get("skills.auto_apply") == ["my-plugin:coach", "wayfinder"] and row("skills.auto_apply")["offers"] == ["spec-write"]
    put("skills.auto_apply", ["wayfinder"])
    assert settings.get("skills.auto_apply") == ["wayfinder"]


def test_opencode_changes_its_line_and_keeps_the_rest_of_the_file(home):
    file = write(config.GLOBAL_CONFIG, "# mine\nversion: '1'\n")
    put("opencode.enabled", True)
    assert file.read_text().startswith("# mine\n") and yaml.safe_load(file.read_text())["opencode"] == {"enabled": True}
    assert config.opencode_enabled() and row("opencode.enabled")["value"]
    put("opencode.enabled", False)
    assert not config.opencode_enabled()


def test_a_file_that_cannot_be_read_is_said_and_never_changed(home):
    file = write(config.GLOBAL_CONFIG, "a: [\n")
    claude = write(home / ".claude" / "settings.json", "{not json")
    own = write(settings.user_file(), "{not json")
    assert "cannot be read" in row("opencode.enabled")["locked"] and "cannot be read" in row("statusline")["locked"]
    assert any(str(own) in p for p in settings_page.listing(True)["problems"])
    for name in ("opencode.enabled", "statusline", "hooks.notify"):
        with pytest.raises(settings.Refused):
            put(name, True)
    assert (file.read_text(), claude.read_text(), own.read_text()) == ("a: [\n", "{not json", "{not json")


def test_the_status_line_is_switched_after_a_backup(home):
    file = write(home / ".claude" / "settings.json", {"model": "opus"})
    said = put("statusline", True)
    assert migrate.draws_status_line(json.loads(file.read_text())) and row("statusline")["value"]
    saved = backup.find("statusline-on")
    assert str(saved) in said and json.loads((saved / str(file.resolve()).lstrip("/")).read_text()) == {"model": "opus"}
    put("statusline", False)
    assert json.loads(file.read_text()) == {"model": "opus"}


def test_a_status_line_of_the_users_own_is_kept(home):
    mine = {"statusLine": {"type": "command", "command": "mine.sh"}}
    file = write(home / ".claude" / "settings.json", mine)
    assert not row("statusline")["value"] and "--replace" in row("statusline")["locked"]
    with pytest.raises(settings.Refused, match="--replace"):
        put("statusline", True)
    assert json.loads(file.read_text()) == mine


def test_what_a_project_changes_is_named(home):
    folder = shop(home)
    own = write(folder / ".ww" / "walter-worker.json", {
        "hooks": {"feature_gate": False, "peers": False}, "skills": {"auto_apply": ["wayfinder"]}})
    local = write(folder / ".claude" / "settings.local.json", {
        "env": {"WW_NOTIFY": "0"}, "statusLine": {"type": "command", "command": "theirs.sh"}})
    assert row("hooks.feature_gate")["value"] and row("hooks.feature_gate")["overrides"] == [{"where": str(own), "says": "off"}]
    assert row("hooks.peers")["overrides"] == [], "a setting of the user's file alone is not read from a project's"
    assert row("hooks.notify")["overrides"] == [{"where": str(local), "says": "off"}]
    assert row("statusline")["overrides"] == [{"where": str(local), "says": "a status line of its own"}]
    assert row("skills.auto_apply")["overrides"] == [{"where": str(own), "says": "wayfinder"}]


def test_a_variable_that_decides_is_named_and_the_switch_refused(home, monkeypatch):
    folder = shop(home)
    write(folder / ".ww" / "walter-worker.json", {"hooks": {"feature_gate": True}})
    file = write(home / ".claude" / "settings.json", {"env": {"WW_FEATURE_GATE": "off"}})
    gate = row("hooks.feature_gate")
    assert not gate["value"] and gate["source"] == str(file) and str(file) in gate["locked"]
    assert gate["overrides"] == [], "the variable wins over the project's file too"
    monkeypatch.setenv("WW_NOTIFY", "0")
    assert not row("hooks.notify")["value"] and "WW_NOTIFY" in row("hooks.notify")["locked"]
    for name in ("hooks.feature_gate", "hooks.notify"):
        with pytest.raises(settings.Refused, match="decides this"):
            put(name, True)
    assert not settings.user_file().exists()


@pytest.mark.parametrize("old_first", [True, False])
def test_a_variable_with_its_old_name_is_found_and_named(home, old_first):
    """The hooks take the new name first, whichever file holds it (DSGN-L)."""
    folder = shop(home)
    new, old = places.both_names({"WW_NOTIFY": ""})
    files = [folder / ".claude" / name for name in ("settings.local.json", "settings.json")]
    write(files[old_first], {"env": {old: "0"}})
    assert row("hooks.notify")["overrides"] == [{"where": str(files[old_first]), "says": "off"}]
    write(files[not old_first], {"env": {new: "1"}})
    assert row("hooks.notify")["overrides"] == [{"where": str(files[not old_first]), "says": "on"}]
    write(home / ".claude" / "settings.json", {"env": {old: "0"}})
    assert old in row("hooks.notify")["locked"] and new not in row("hooks.notify")["locked"]
    files[not old_first].unlink()
    write(home / ".claude" / "settings.json", {"env": {new: "1"}})
    assert row("hooks.notify")["value"] and row("hooks.notify")["overrides"] == []


def test_the_pr_mode_is_shown_and_has_no_switch(home):
    import time

    file = write(home / ".ww" / "pr-mode.json", {"/p/shop": "auto", "/p/odd": "maybe"})
    for sid, state in (("s1", "idle"), ("s2", "ended")):
        write(home / ".ww" / "analytics" / "sessions" / sid / "pr-mode", "auto\n")
        write(home / ".ww" / "analytics" / "live" / sid, f"state={state}\nlast={int(time.time())}\ncwd=/p/{sid}\n")
    assert settings_page.listing(True)["pr_mode"] == {
        "default": "auto", "repos": [{"repo": "/p/shop", "mode": "auto"}], "sessions": [{"id": "s1", "cwd": "/p/s1", "mode": "auto"}]}
    before = file.read_text()
    client = TestClient(app, base_url="http://127.0.0.1:8099", client=("127.0.0.1", 50000))
    for name in ("pr_mode", "pr-mode", "hooks.pr_mode"):
        assert client.post(f"/api/v2/settings/{name}", headers=HEADERS, json={"was": "auto", "value": "ask"}).status_code == 404
    assert file.read_text() == before
