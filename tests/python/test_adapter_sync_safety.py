"""P5 tests: adapter sync respects user-owned entries (permissions union,
MCP union, hook dedup, atomic writes). All tests use a temp HOME."""
import json

import pytest

from coworker.models import (
    ClaudeOverrides, CoworkerConfig, GeminiOverrides, McpServer, OpenCodeOverrides, Permissions, Skill,
)
from coworker.adapters import claude, gemini, opencode
from coworker import backup as bu


def _temp_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(claude, "CLAUDE_GLOBAL_DIR", home / ".claude")
    monkeypatch.setattr(claude, "CLAUDE_GLOBAL_SETTINGS", home / ".claude" / "settings.json")
    monkeypatch.setattr(claude, "CLAUDE_GLOBAL_SKILLS", home / ".claude" / "skills")
    monkeypatch.setattr(claude, "CLAUDE_GLOBAL_MCP", home / ".claude.json")
    monkeypatch.setattr(bu, "BACKUP_ROOT", home / ".coworker" / "backups")
    return home


def _fresh_config(**kw):
    defaults = dict(
        permissions=Permissions(), mcp=[], skills=[],
        claude=ClaudeOverrides(), gemini=GeminiOverrides(),
    )
    defaults.update(kw)
    return CoworkerConfig(**defaults)


def test_permissions_user_entries_survive(tmp_path, monkeypatch):
    home = _temp_home(tmp_path, monkeypatch)
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps({
        "permissions": {"allow": ["Bash(kubectl *)"], "deny": ["Bash(rm *)"]}
    }))

    claude.sync(_fresh_config(permissions=Permissions(allow=["Bash(git *)"])))

    out = json.loads(settings.read_text())
    allow = out["permissions"]["allow"]
    assert "Bash(kubectl *)" in allow  # user's entry survived
    assert "Bash(git *)" in allow      # ours added
    assert "Bash(rm *)" in out["permissions"]["deny"]


def test_foreign_hook_survives_sync(tmp_path, monkeypatch):
    home = _temp_home(tmp_path, monkeypatch)
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps({
        "hooks": {
            "Stop": [
                {"matcher": "", "hooks": [{"type": "command", "command": "/user/mine.sh"}]},
            ]
        }
    }))

    claude.sync(_fresh_config())

    out = json.loads(settings.read_text())
    commands = [h["command"] for g in out["hooks"]["Stop"]
                for h in g.get("hooks", [])]
    assert "/user/mine.sh" in commands
    assert "coworker state-update" not in commands


def test_sync_adds_no_state_update_hook(tmp_path, monkeypatch):
    """The state-update Stop hook only ever wrote empty checkpoints, so sync no
    longer installs it. The command itself still works when called by hand."""
    home = _temp_home(tmp_path, monkeypatch)
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text("{}")

    c = _fresh_config()
    claude.sync(c)
    claude.sync(c)

    out = json.loads(settings.read_text())
    assert out == {}


def test_mcp_written_to_claude_json_not_settings(tmp_path, monkeypatch):
    home = _temp_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text("{}")

    claude.sync(_fresh_config(mcp=[
        McpServer(name="mcp1", command="cmd1", args=[], enabled=True),
    ]))

    mcp_file = home / ".claude.json"
    assert mcp_file.exists()
    mcp = json.loads(mcp_file.read_text())
    assert mcp["mcpServers"]["mcp1"]["command"] == "cmd1"

    settings = json.loads((home / ".claude" / "settings.json").read_text())
    assert "mcpServers" not in settings


def test_gemini_mcp_union(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    gem_dir = home / ".gemini"
    gem_dir.mkdir()
    settings = gem_dir / "settings.json"
    monkeypatch.setattr(gemini, "GEMINI_SETTINGS", settings)
    settings.write_text(json.dumps({
        "mcpServers": {"foreign": {"command": "f", "args": []}}
    }))

    gemini.sync(_fresh_config(mcp=[
        McpServer(name="coworker-srv", command="c", args=[], enabled=True),
    ]))

    out = json.loads(settings.read_text())
    assert "foreign" in out["mcpServers"]
    assert "coworker-srv" in out["mcpServers"]


# ── No-op writes must not churn or back up ───────────────────────────────────
# Sync runs on every install. It used to rewrite and re-back up settings.json
# unconditionally, which is why 1813 json-sync backups on this machine held
# only 44 distinct contents - one of them 645 times over.


def _backup_count(home):
    d = home / ".coworker" / "backups"
    return len(list(d.glob("*"))) if d.exists() else 0


def test_identical_write_is_a_noop(tmp_path, monkeypatch):
    home = _temp_home(tmp_path, monkeypatch)
    path = home / ".claude" / "settings.json"
    data = {"model": "opus", "permissions": {"allow": ["Bash(*)"]}}

    assert claude._write_json_atomic(path, data) is True, "first write must land"

    assert claude._write_json_atomic(path, data) is False, "identical rewrite is a no-op"
    assert claude._write_json_atomic(path, data) is False
    assert _backup_count(home) == 0, "a no-op must not create a backup"
    assert json.loads(path.read_text()) == data


def test_real_change_still_backs_up_the_previous_content(tmp_path, monkeypatch):
    home = _temp_home(tmp_path, monkeypatch)
    path = home / ".claude" / "settings.json"

    claude._write_json_atomic(path, {"v": 1})
    assert claude._write_json_atomic(path, {"v": 2}) is True

    assert _backup_count(home) == 1, "a real change must be backed up"
    snap = next((home / ".coworker" / "backups").glob("*"))
    saved = next(snap.rglob("settings.json"))
    assert json.loads(saved.read_text()) == {"v": 1}, "backup holds the pre-change content"
    assert json.loads(path.read_text()) == {"v": 2}


def test_repeated_sync_does_not_accumulate_backups(tmp_path, monkeypatch):
    """Three syncs over unchanged config produce one write, not three."""
    home = _temp_home(tmp_path, monkeypatch)
    cfg = _fresh_config(mcp=[McpServer(name="s", command="echo", args=[], enabled=True)])

    for _ in range(3):
        claude.sync(cfg)
    after_first = _backup_count(home)
    for _ in range(3):
        claude.sync(cfg)
    assert _backup_count(home) == after_first, (
        "re-syncing unchanged config must not create more backups"
    )


def _skill(folder, name):
    source = folder / name
    source.mkdir(parents=True)
    (source / "SKILL.md").write_text(name)
    return Skill(name=name, path=str(source))


def test_a_skill_with_a_subfolder_is_installed_whole_and_so_is_the_next(tmp_path, monkeypatch):
    home = _temp_home(tmp_path, monkeypatch)
    one, two = _skill(tmp_path / "src", "one"), _skill(tmp_path / "src", "two")
    for name in ("scripts", "__pycache__", ".git"):
        (tmp_path / "src" / "one" / name).mkdir()
        (tmp_path / "src" / "one" / name / "f").write_text("x")
    (tmp_path / "src" / "one" / "gone").symlink_to(tmp_path / "nowhere")

    for _ in range(2):
        actions = claude.sync(_fresh_config(skills=[one, two]))

    installed = home / ".claude" / "skills"
    assert sorted(str(f.relative_to(installed)) for f in installed.rglob("*") if f.is_file()) == [
        "one/SKILL.md", "one/scripts/f", "two/SKILL.md"]
    assert not [a for a in actions if "[warn]" in a]


@pytest.mark.parametrize("path", [".claude/skills/deploy", ".claude/skills/deploy/SKILL.md"])
def test_a_project_skill_that_is_in_place_does_not_stop_the_sync(tmp_path, monkeypatch, path):
    _temp_home(tmp_path, monkeypatch)
    project = tmp_path / "p"
    _skill(project / ".claude" / "skills", "deploy")
    other = _skill(tmp_path / "src", "other")

    actions = claude.sync(_fresh_config(skills=[Skill(name="deploy", path=path), other]), project_dir=project)

    assert (project / ".claude" / "skills" / "deploy" / "SKILL.md").read_text() == "deploy"
    assert (project / ".claude" / "skills" / "other" / "SKILL.md").is_file()
    assert [a for a in actions if "'deploy' is already in" in a]


def test_a_skill_folder_that_holds_the_target_is_not_copied_into_itself(tmp_path, monkeypatch):
    _temp_home(tmp_path, monkeypatch)
    project = tmp_path / "p"
    project.mkdir()
    (project / "SKILL.md").write_text("x")

    actions = claude.sync(_fresh_config(skills=[Skill(name="all", path=".")]), project_dir=project)

    assert not (project / ".claude" / "skills" / "all").exists()
    assert [a for a in actions if "[warn]" in a]


def test_a_skill_that_cannot_be_copied_does_not_stop_the_next(tmp_path, monkeypatch):
    home = _temp_home(tmp_path, monkeypatch)
    one, two = _skill(tmp_path / "src", "one"), _skill(tmp_path / "src", "two")
    (home / ".claude" / "skills").mkdir(parents=True)
    (home / ".claude" / "skills" / "one").write_text("a file where the folder goes")

    actions = claude.sync(_fresh_config(skills=[one, two]))

    assert [a for a in actions if "[warn] skill 'one'" in a]
    assert (home / ".claude" / "skills" / "two" / "SKILL.md").is_file()


def test_extra_keeps_the_users_other_keys_and_rules(tmp_path):
    (tmp_path / ".gemini").mkdir()
    (tmp_path / ".gemini" / "settings.json").write_text('{"ui": {"hideTips": true}, "model": "x"}')
    (tmp_path / ".opencode").mkdir()
    (tmp_path / ".opencode" / "opencode.json").write_text(
        '{"permission": {"edit": "ask", "bash": {"*": "ask", "ww *": "deny"}}}')
    config = _fresh_config(
        gemini=GeminiOverrides(extra={"ui": {"theme": "Dark"}, "model": "y"}),
        opencode=OpenCodeOverrides(extra={"permission": {"webfetch": "deny"}}))

    gemini.sync(config, project_dir=tmp_path)
    opencode.sync(config, project_dir=tmp_path)

    assert json.loads((tmp_path / ".gemini" / "settings.json").read_text()) == {
        "ui": {"hideTips": True, "theme": "Dark"}, "model": "y"}
    assert json.loads((tmp_path / ".opencode" / "opencode.json").read_text())["permission"] == {
        "edit": "ask", "webfetch": "deny", "bash": {"*": "ask", "ww *": "deny", "coworker *": "allow"}}
    assert config.opencode.extra == {"permission": {"webfetch": "deny"}}


@pytest.mark.parametrize("adapter, name", [
    (claude, ".claude/settings.json"), (gemini, ".gemini/settings.json"), (opencode, ".opencode/opencode.json")])
@pytest.mark.parametrize("text", ["null", "[]", "{\n// a note\n}"])
def test_a_settings_file_that_cannot_be_read_is_named_and_kept(tmp_path, monkeypatch, adapter, name, text):
    _temp_home(tmp_path, monkeypatch)
    path = tmp_path / name
    path.parent.mkdir()
    path.write_text(text)

    with pytest.raises(claude.UnreadableSettings, match=path.name):
        adapter.sync(_fresh_config(), project_dir=tmp_path)

    assert path.read_text() == text


@pytest.mark.parametrize("text", ["", "\ufeff{}", '{"hooks": null}', '{"hooks": {"Stop": null}}',
                                  '{"permissions": null}', '{"permissions": {"allow": null, "deny": null}}'])
def test_empty_values_in_the_settings_do_not_stop_the_sync(tmp_path, monkeypatch, text):
    home = _temp_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".claude" / "settings.json").write_text(text, encoding="utf-8")

    claude.sync(_fresh_config(permissions=Permissions(allow=["a"], deny=["b"])))

    assert json.loads((home / ".claude" / "settings.json").read_text())["permissions"] == {"allow": ["a"], "deny": ["b"]}


@pytest.fixture
def sync_home(tmp_path, monkeypatch):
    home = _temp_home(tmp_path, monkeypatch)
    monkeypatch.setenv("HOME", str(home))
    return home


def test_a_skill_dropped_from_the_configuration_is_removed_with_a_backup(tmp_path, sync_home):
    installed = sync_home / ".claude" / "skills"
    one, two = _skill(tmp_path / "src", "one"), _skill(tmp_path / "src", "two")
    (tmp_path / "src/one/scripts").mkdir()
    (tmp_path / "src/one/scripts/a.py").write_text("a")
    _skill(installed, "mine")
    claude.sync(_fresh_config(skills=[one, two]))
    (installed / "one/SKILL.md").write_text("edited")

    actions = claude.sync(_fresh_config(skills=[two]))

    assert sorted(p.name for p in installed.iterdir()) == ["mine", "two"], "a skill sync did not install stays"
    assert [a for a in actions if "removed skill 'one'" in a]
    assert [f.read_text() for f in (sync_home / ".coworker/backups").rglob("one/SKILL.md")] == ["edited"]
    assert not [a for a in claude.sync(_fresh_config(skills=[two])) if "removed" in a]


def test_a_skill_switched_off_or_deleted_at_its_source_is_removed(tmp_path, sync_home):
    installed = sync_home / ".claude" / "skills"
    one, two, personal = (_skill(tmp_path / d, n) for d, n in (("src", "one"), ("src", "two"), ("personal-skills", "own")))
    claude.sync(_fresh_config(skills=[one, two, personal]))
    (tmp_path / "src/one/SKILL.md").unlink()
    (tmp_path / "src/one").rmdir()
    claude.sync(_fresh_config(skills=[one, two.model_copy(update={"enabled": False})]))
    assert [p.name for p in installed.iterdir()] == ["own"], "a personal skill is never removed"


def test_a_skill_whose_whole_source_is_away_stays(tmp_path, sync_home):
    one = _skill(tmp_path / "src", "one")
    claude.sync(_fresh_config(skills=[one]))
    for _ in range(2):
        (tmp_path / "src").rename(tmp_path / "away") if (tmp_path / "src").exists() else None
        claude.sync(_fresh_config(skills=[one]))
        assert (sync_home / ".claude/skills/one/SKILL.md").is_file()
    claude.sync(_fresh_config())
    assert not (sync_home / ".claude/skills/one").exists(), "it was still known as sync's own"


def test_files_and_links_of_the_user_in_a_dropped_skill_stay(tmp_path, sync_home):
    installed = sync_home / ".claude" / "skills"
    one, two = _skill(tmp_path / "src", "one"), _skill(tmp_path / "src", "two")
    claude.sync(_fresh_config(skills=[one, two]))
    (installed / "one/notes.md").write_text("mine")
    (installed / "two/SKILL.md").unlink()
    (installed / "two").rmdir()
    (installed / "two").symlink_to(tmp_path / "src/two")

    actions = claude.sync(_fresh_config())

    assert [p.name for p in (installed / "one").iterdir()] == ["notes.md"]
    assert [a for a in actions if "others are left" in a]
    assert (installed / "two").is_symlink() and (tmp_path / "src/two/SKILL.md").is_file()


def test_a_skill_of_another_project_is_not_removed_by_a_global_sync(tmp_path, sync_home):
    one = _skill(tmp_path / "p", "one").model_copy(update={"base": tmp_path / "p"})
    claude.sync(_fresh_config(skills=[one]))
    claude.sync(_fresh_config())
    assert (sync_home / ".claude/skills/one/SKILL.md").is_file()


def test_servers_in_settings_move_to_the_file_claude_code_reads(tmp_path, sync_home):
    settings, state = sync_home / ".claude/settings.json", sync_home / ".claude.json"
    settings.parent.mkdir()
    settings.write_text(json.dumps({"model": "x", "mcpServers": {"a": {"command": "a"}, "b": {"command": "old"}}}))
    state.write_text("{ broken")

    claude.sync(_fresh_config())
    assert set(json.loads(settings.read_text())["mcpServers"]) == {"a", "b"}, "they stay while they cannot move"

    state.write_text(json.dumps({"projects": {}, "mcpServers": {"b": {"command": "new"}}}))
    actions = claude.sync(_fresh_config())
    assert json.loads(settings.read_text()) == {"model": "x"}
    assert json.loads(state.read_text()) == {"projects": {}, "mcpServers": {"b": {"command": "new"}, "a": {"command": "a"}}}
    assert [a for a in actions if "moved from settings.json" in a and a.endswith(": a")]
    assert [a for a in actions if "others of the same name: b" in a]


def test_writing_settings_keeps_the_users_characters_readable(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"note": "你好"}', encoding="utf-8")
    assert claude._write_json_atomic(path, {"note": "你好", "more": 1})
    assert "你好" in path.read_text(encoding="utf-8")
