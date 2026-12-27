"""The switches outside flags.json: each changes the place its command reads (web-dashboard TST-HK)."""
from __future__ import annotations

import json
import subprocess

import pytest
import yaml
from click.testing import CliRunner
from fastapi.testclient import TestClient

from coworker import backup, config, migrate, places, settings, switches
from coworker.cli import main
from coworker.dashboard.app import app
from coworker.models import ProjectCatalog, ProjectEntry

HEADERS = {"X-Coworker-Dashboard": "1"}


@pytest.fixture
def home(tmp_path, monkeypatch):
    from coworker.analytics.hooks import pr_mode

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
    return next(r for r in switches.listing()["switches"] if r["name"] == name)


def test_with_nothing_set_each_switch_shows_its_default(home):
    found = switches.listing()
    assert {r["name"]: r["on"] for r in found["switches"]} == {
        "hooks.feature_gate": True, "memory.feature_notes": True, "memory.capture": True, "hooks.auto_handoff": True,
        "hooks.peers": True, "hooks.notify": True, "opencode": False, "statusline": False}
    assert all(r["on"] == r["default"] and r["source"] == "default" and r["what"] and not r["locked"] for r in found["switches"])
    assert found["cloud"]["on"] == "off" and found["cloud"]["choices"] == ["off", "deepseek", "gemini"]
    assert found["kept"]["on"] == [] and found["kept"]["installed"] == ["spec-write", "wayfinder"]
    assert found["problems"] == [] and found["pr_mode"] == {"default": "auto", "repos": [], "sessions": []}


@pytest.mark.parametrize("name", switches.ON_OFF)
def test_a_setting_is_written_where_its_command_writes_it(home, name):
    write(settings.user_file(), {"profile": "personal"})
    switches.put(name, "false")
    assert CliRunner().invoke(main, ["config", "get", name]).output == "false\n"
    assert not row(name)["on"] and row(name)["source"] == str(settings.user_file())
    CliRunner().invoke(main, ["config", "set", name, "true"])
    assert row(name)["on"]
    assert settings.get("profile") == "personal", "the rest of the file stays"


def test_the_older_file_that_switches_off_is_shown_and_can_be_overruled(home):
    (home / ".ww" / "notify-off").touch()
    assert not row("hooks.notify")["on"] and "notify-off" in row("hooks.notify")["source"]
    switches.put("hooks.notify", "true")
    assert row("hooks.notify")["on"] and settings.get("hooks.notify") is True


def test_the_cloud_model_is_chosen_and_an_unknown_one_refused(home):
    switches.put("llm.fallback", "gemini")
    assert settings.get("llm.fallback") == "gemini" and switches.listing()["cloud"]["on"] == "gemini"
    with pytest.raises(settings.Refused):
        switches.put("llm.fallback", "other")
    settings.set_user("llm.provider", "off")
    assert "no cloud model is asked" in switches.listing()["cloud"]["note"]


def test_a_skill_is_kept_on_and_let_go(home):
    settings.set_user("skills.auto_apply", ["my-plugin:coach"])
    switches.put("keep:wayfinder", "true")
    assert settings.get("skills.auto_apply") == ["my-plugin:coach", "wayfinder"]
    assert switches.listing()["kept"]["installed"] == ["spec-write"]
    switches.put("keep:my-plugin:coach", "false")
    assert settings.get("skills.auto_apply") == ["wayfinder"]
    with pytest.raises(KeyError):
        switches.put("keep:not-there", "true")


def test_opencode_changes_its_line_and_keeps_the_rest_of_the_file(home):
    file = write(config.GLOBAL_CONFIG, "# mine\nversion: '1'\n")
    switches.put("opencode", "true")
    assert file.read_text().startswith("# mine\n") and yaml.safe_load(file.read_text())["opencode"] == {"enabled": True}
    assert config.opencode_enabled() and row("opencode")["on"]
    switches.put("opencode", "false")
    assert not config.opencode_enabled()


def test_a_file_that_cannot_be_read_is_said_and_never_changed(home):
    file = write(config.GLOBAL_CONFIG, "a: [\n")
    claude = write(home / ".claude" / "settings.json", "{not json")
    own = write(settings.user_file(), "{not json")
    assert "cannot be read" in row("opencode")["locked"] and "cannot be read" in row("statusline")["locked"]
    assert any(str(own) in p for p in switches.listing()["problems"])
    for name in ("opencode", "statusline", "hooks.notify"):
        with pytest.raises(settings.Refused):
            switches.put(name, "true")
    assert (file.read_text(), claude.read_text(), own.read_text()) == ("a: [\n", "{not json", "{not json")


def test_the_status_line_is_switched_after_a_backup(home):
    file = write(home / ".claude" / "settings.json", {"model": "opus"})
    said = switches.put("statusline", "true")
    assert migrate.draws_status_line(json.loads(file.read_text())) and row("statusline")["on"]
    saved = backup.find("statusline-on")
    assert str(saved) in said and json.loads((saved / str(file.resolve()).lstrip("/")).read_text()) == {"model": "opus"}
    switches.put("statusline", "false")
    assert json.loads(file.read_text()) == {"model": "opus"}


def test_a_status_line_of_the_users_own_is_kept(home):
    mine = {"statusLine": {"type": "command", "command": "mine.sh"}}
    file = write(home / ".claude" / "settings.json", mine)
    assert not row("statusline")["on"] and "--replace" in row("statusline")["locked"]
    with pytest.raises(settings.Refused, match="--replace"):
        switches.put("statusline", "true")
    assert json.loads(file.read_text()) == mine


def test_what_a_project_changes_is_named(home):
    folder = shop(home)
    own = write(folder / ".ww" / "walter-worker.json", {
        "hooks": {"feature_gate": False, "peers": False}, "skills": {"auto_apply": ["wayfinder"]}})
    local = write(folder / ".claude" / "settings.local.json", {
        "env": {"WW_NOTIFY": "0"}, "statusLine": {"type": "command", "command": "theirs.sh"}})
    assert row("hooks.feature_gate")["on"] and row("hooks.feature_gate")["overrides"] == [{"where": str(own), "says": "off"}]
    assert row("hooks.peers")["overrides"] == [], "a setting of the user's file alone is not read from a project's"
    assert row("hooks.notify")["overrides"] == [{"where": str(local), "says": "off"}]
    assert row("statusline")["overrides"] == [{"where": str(local), "says": "a status line of its own"}]
    assert switches.listing()["kept"]["overrides"] == [{"where": str(own), "says": "wayfinder"}]


def test_a_variable_that_decides_is_named_and_the_switch_refused(home, monkeypatch):
    folder = shop(home)
    write(folder / ".ww" / "walter-worker.json", {"hooks": {"feature_gate": True}})
    file = write(home / ".claude" / "settings.json", {"env": {"WW_FEATURE_GATE": "off"}})
    gate = row("hooks.feature_gate")
    assert not gate["on"] and gate["source"] == str(file) and str(file) in gate["locked"]
    assert gate["overrides"] == [], "the variable wins over the project's file too"
    monkeypatch.setenv("WW_NOTIFY", "0")
    assert not row("hooks.notify")["on"] and "WW_NOTIFY" in row("hooks.notify")["locked"]
    for name in ("hooks.feature_gate", "hooks.notify"):
        with pytest.raises(settings.Refused, match="change nothing"):
            switches.put(name, "true")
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
    assert row("hooks.notify")["on"] and row("hooks.notify")["overrides"] == []


def test_the_pr_mode_is_shown_and_has_no_switch(home):
    import time

    file = write(home / ".ww" / "pr-mode.json", {"/p/shop": "auto", "/p/odd": "maybe"})
    for sid, state in (("s1", "idle"), ("s2", "ended")):
        write(home / ".ww" / "analytics" / "sessions" / sid / "pr-mode", "auto\n")
        write(home / ".ww" / "analytics" / "live" / sid, f"state={state}\nlast={int(time.time())}\ncwd=/p/{sid}\n")
    assert switches.listing()["pr_mode"] == {
        "default": "auto", "repos": [{"repo": "/p/shop", "mode": "auto"}], "sessions": [{"id": "s1", "cwd": "/p/s1", "mode": "auto"}]}
    before = file.read_text()
    client = TestClient(app)
    for name in ("pr_mode", "pr-mode", "hooks.pr_mode"):
        with pytest.raises(KeyError):
            switches.put(name, "true")
        assert client.post(f"/api/v2/switches/{name}?value=true", headers=HEADERS).status_code == 404
    assert file.read_text() == before


def test_the_api_lists_switches_and_refuses(home):
    client = TestClient(app)
    body = client.get("/api/v2/flags").json()
    assert [r["name"] for r in body["switches"]][:2] == ["hooks.feature_gate", "memory.feature_notes"]
    assert body["pr_mode"]["default"] == "auto" and body["cloud"]["on"] == "off"
    assert client.post("/api/v2/switches/hooks.peers?value=false").status_code == 403, "a foreign page cannot send the header"
    assert settings.get("hooks.peers") is True
    answer = client.post("/api/v2/switches/hooks.peers?value=false", headers=HEADERS)
    assert answer.status_code == 200 and answer.json()["said"] == ""
    assert next(r for r in answer.json()["switches"] if r["name"] == "hooks.peers")["on"] is False
    assert client.post("/api/v2/switches/dashboard.user?value=true", headers=HEADERS).status_code == 404
    assert client.post("/api/v2/switches/hooks.peers?value=maybe", headers=HEADERS).status_code == 409
