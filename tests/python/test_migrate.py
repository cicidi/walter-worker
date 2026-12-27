"""Moving a machine off the old install (install-and-uninstall DSGN-H, TST-O).

Every test runs in a temp HOME. `crontab` is a fake on PATH, so the real crontab
is never read, and no test touches ~/.claude or ~/.coworker of the machine.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from coworker import cli_check, migrate, service
from coworker.cli import main

REPO = Path(__file__).resolve().parents[2]
HOOKS_DIR = REPO / "src" / "coworker" / "analytics" / "hooks"
OLD_EVENTS = {
    "UserPromptSubmit": ["on-user-prompt.sh"], "PreToolUse": ["on-pre-tool.sh"],
    "PostToolUse": ["on-post-tool.sh"], "Stop": ["on-stop.sh"], "SessionEnd": ["on-session-end.sh"],
    "SessionStart": ["on-session-start.sh"], "Notification": ["on-notification.sh"],
}


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _settings(home: Path, cfg: dict) -> Path:
    return _write(home / ".claude" / "settings.json", json.dumps(cfg, indent=2))


def _group(*commands):
    return {"matcher": "", "hooks": [{"type": "command", "command": c} for c in commands]}


@pytest.fixture(autouse=True)
def _no_handmade(tmp_path, monkeypatch):
    """No test reads the machine's crontab, units or Claude Code folder unless it asks for them."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(service, "handmade", lambda home, platform=None: [])
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)


# ── detection ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("command, old", [
    ("/home/u/.coworker/analytics/hooks/on-stop.sh", True),
    ("python3 /home/u/.coworker/analytics/hooks/on-correction.py", True),
    ("coworker state-update", True),
    ("coworker memory capture", True),
    ("echo coworker x", False),
    ("bash ${CLAUDE_PLUGIN_ROOT}/src/coworker/analytics/hooks/on-stop.sh", False),
    ("coworkers", False),
    (None, False),
])
def test_old_hook_rule(command, old):
    assert migrate.is_old_hook(command) is old


def test_a_clean_machine_has_no_old_install(tmp_path):
    assert not migrate.old_install(tmp_path, {}).old
    _settings(tmp_path, {"hooks": {"Stop": [_group("echo mine")]}})
    assert not migrate.old_install(tmp_path, {}).old


def test_the_manifest_alone_is_the_old_install(tmp_path):
    _write(tmp_path / ".coworker" / "install-manifest.json", "{}")
    found = migrate.old_install(tmp_path, {})
    assert found.old and found.manifest and found.manifest_files == []


def test_an_old_hook_alone_is_the_old_install(tmp_path):
    _settings(tmp_path, {"hooks": {"Stop": [_group("echo mine", "coworker state-update")]}})
    found = migrate.old_install(tmp_path, {})
    assert found.old and found.hooks == ["coworker state-update"] and found.manifest is None


def test_claude_config_dir_is_where_settings_are_read(tmp_path):
    other = tmp_path / "cfg"
    _write(other / "settings.json", json.dumps({"hooks": {"Stop": [_group("coworker memory close")]}}))
    assert migrate.old_install(tmp_path, {"CLAUDE_CONFIG_DIR": str(other)}).old
    assert not migrate.old_install(tmp_path, {}).old


def test_a_broken_settings_file_is_no_old_install(tmp_path):
    _write(tmp_path / ".claude" / "settings.json", "{not json")
    assert not migrate.old_install(tmp_path, {}).old


# ── removing the old hooks ────────────────────────────────────────────────────


def test_strip_removes_only_old_hooks_and_empty_wrappers():
    cfg = {"model": "x", "hooks": {
        "Stop": [_group("coworker state-update", "echo mine"), _group("/h/.coworker/analytics/hooks/on-stop.sh")],
        "SessionEnd": [_group("/h/.coworker/analytics/hooks/on-session-end.sh")],
        "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "my-guard"}]}],
    }}
    removed = migrate.strip_old_hooks(cfg)
    assert removed == ["coworker state-update", "/h/.coworker/analytics/hooks/on-stop.sh",
                       "/h/.coworker/analytics/hooks/on-session-end.sh"]
    assert cfg == {"model": "x", "hooks": {
        "Stop": [_group("echo mine")],
        "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "my-guard"}]}],
    }}


def test_strip_drops_hooks_when_nothing_is_left():
    cfg = {"hooks": {"Stop": [_group("coworker memory capture")]}, "theme": "dark"}
    migrate.strip_old_hooks(cfg)
    assert cfg == {"theme": "dark"}


def test_strip_file_leaves_a_file_without_old_hooks_byte_for_byte(tmp_path):
    path = _write(tmp_path / "settings.json", '{"hooks":{"Stop":[{"hooks":[{"command":"echo mine"}]}]},  "x":1}')
    before = path.read_bytes()
    assert migrate.strip_file(path) == []
    assert path.read_bytes() == before


def test_strip_file_refuses_a_file_it_cannot_read(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{ broken")
    with pytest.raises(ValueError):
        migrate.strip_file(path)
    assert migrate.main(["strip-hooks", str(path)]) == 1
    assert path.read_text() == "{ broken"


def test_strip_file_keeps_the_mode(tmp_path):
    path = _write(tmp_path / "settings.json", json.dumps({"hooks": {"Stop": [_group("coworker state-update")]}}))
    path.chmod(0o600)
    assert migrate.strip_file(path) == ["coworker state-update"]
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert json.loads(path.read_text()) == {}


# ── the message ─────────────────────────────────────────────────────────────


def _plugin(tmp_path: Path, skills=("dashboard", "memory")) -> Path:
    root = tmp_path / "plugin"
    for name in skills:
        _write(root / "skills" / name / "SKILL.md", f"---\nname: {name}\n---\n")
    return root


def _installed(home: Path, **paths: Path):
    _write(home / ".claude" / "plugins" / "installed_plugins.json", json.dumps({"version": 2, "plugins": {
        f"{name}@walter-worker": [{"scope": "user", "installPath": str(p)}] for name, p in paths.items()}}))


def test_message_names_the_uninstall_script(tmp_path, monkeypatch):
    home, root = tmp_path / "home", _plugin(tmp_path)
    monkeypatch.setenv("HOME", str(home))
    _write(home / ".coworker" / "install-manifest.json", "{}")
    text = migrate.check(home, root, {})["message"]
    assert f"bash {root}/setup/uninstall.sh" in text
    # The option restores nothing any more (setup/uninstall.sh), so it is not named.
    assert "--restore-pristine" not in text
    assert "`sdd_scope: all`" in text and "ww project add" in text
    # Nothing else is on this machine, so nothing else is asked for.
    assert ".local/bin" not in text and "service install" not in text and "statusline" not in text
    assert "skill" not in text.lower().replace("sdd steering", "")


def test_message_without_a_known_plugin_root_names_the_variable(tmp_path):
    _write(tmp_path / ".coworker" / "install-manifest.json", "{}")
    assert "bash ${CLAUDE_PLUGIN_ROOT}/setup/uninstall.sh" in migrate.check(tmp_path, None, {})["message"]


def test_plugin_root_comes_from_installed_plugins(tmp_path):
    root = _plugin(tmp_path)
    _installed(tmp_path, **{"walter-worker": root})
    assert migrate.plugin_root(tmp_path, {}) == root
    assert migrate.plugin_root(tmp_path, {"CLAUDE_PLUGIN_ROOT": "/x"}) == Path("/x")


def test_local_bin_only_when_it_is_a_real_file(tmp_path):
    local = tmp_path / ".local" / "bin" / "coworker"
    _write(tmp_path / "target", "x")
    local.parent.mkdir(parents=True)
    local.symlink_to(tmp_path / "target")
    assert migrate.local_bin_file(tmp_path) is None
    local.unlink()
    _write(local, "#!/bin/sh\n")
    assert migrate.local_bin_file(tmp_path) == local
    _write(tmp_path / ".coworker" / "install-manifest.json", "{}")
    assert f"rm {local}" in migrate.check(tmp_path, None, {})["message"]


def test_handmade_services_are_named(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "handmade", lambda home, platform=None: [
        "/h/.config/systemd/user/coworker-dashboard.service", "crontab: */30 * * * * coworker check"])
    _write(tmp_path / ".coworker" / "install-manifest.json", "{}")
    text = migrate.check(tmp_path, None, {})["message"]
    assert "`ww service install`" in text
    assert "coworker-dashboard.service" in text and "crontab: */30 * * * * coworker check" in text


def test_status_line_set_directly(tmp_path):
    _settings(tmp_path, {"statusLine": {"type": "command",
                                        "command": "python3 ~/.coworker/analytics/hooks/status_line.py"}})
    assert "statusLine setting" in migrate.status_line_file(tmp_path, {})


def test_status_line_through_the_users_script(tmp_path):
    script = _write(tmp_path / ".claude" / "statusline-command.sh",
                    "keep=~/.coworker/analytics/hooks/status_line.py\n")
    _settings(tmp_path, {"statusLine": {"type": "command", "command": f"bash {script}"}})
    _write(tmp_path / ".coworker" / "install-manifest.json", "{}")
    text = migrate.check(tmp_path, None, {})["message"]
    assert str(script) in text and "`ww statusline`" in text


def test_status_line_of_its_own_is_not_named(tmp_path):
    script = _write(tmp_path / "mine.sh", "echo hi\n")
    _settings(tmp_path, {"statusLine": {"type": "command", "command": f"bash {script}"}})
    assert migrate.status_line_file(tmp_path, {}) is None


def test_skill_copies_claimed_by_the_manifest_are_left_to_uninstall(tmp_path, monkeypatch):
    home, root = tmp_path / "home", _plugin(tmp_path)
    monkeypatch.setenv("HOME", str(home))
    lab = tmp_path / "lab"
    _write(lab / "import-skills" / "research" / "SKILL.md", "x")
    _installed(home, **{"the-super-lab": lab, "mattpocock-skills": lab / "import-skills"})
    claimed = _write(home / ".claude" / "skills" / "dashboard" / "SKILL.md", "old copy")
    _write(home / ".cursor" / "skills" / "research" / "SKILL.md", "old copy")
    _write(home / ".claude" / "skills" / "mine" / "SKILL.md", "mine")
    _write(home / ".coworker" / "install-manifest.json",
           json.dumps({"schema_version": 2, "files": [str(claimed)]}))
    text = migrate.check(home, root, {})["message"]
    assert "uninstall.sh removes 1 skill copies" in text
    assert "~/.cursor/skills/research" in text
    assert "~/.claude/skills/dashboard" not in text and "mine" not in text


def test_without_a_manifest_every_same_named_folder_is_left_to_the_user(tmp_path):
    home, root = tmp_path / "home", _plugin(tmp_path)
    _settings(home, {"hooks": {"Stop": [_group("coworker state-update")]}})
    _write(home / ".claude" / "skills" / "dashboard" / "SKILL.md", "x")
    _write(home / ".config" / "opencode" / "skills" / "walter-worker" / "memory" / "SKILL.md", "x")
    text = migrate.check(home, root, {})["message"]
    assert "~/.claude/skills/dashboard" in text
    assert "~/.config/opencode/skills/walter-worker/memory" in text
    assert "uninstall.sh removes" not in text


def test_command_files_of_the_old_install_are_left_to_the_user(tmp_path):
    """~/.claude/commands/init.md, a copy of the init skill, hides the built-in /init."""
    home, root = tmp_path / "home", _plugin(tmp_path, skills=("init", "dashboard"))
    _settings(home, {"hooks": {"Stop": [_group("coworker state-update")]}})
    old = _write(home / ".claude" / "commands" / "init.md", "---\nname: init\n---\n")
    mine = _write(home / ".claude" / "commands" / "mine.md", "my own command")
    assert migrate.old_command_files(home, {"init", "dashboard"}, {}) == [old]
    text = migrate.check(home, root, {})["message"]
    assert "~/.claude/commands/init.md" in text and "delete them by hand" in text
    assert "mine.md" not in text and "dashboard.md" not in text
    assert "uninstall.sh removes" not in text
    assert old.is_file() and mine.is_file()  # named only; nothing is deleted


def test_command_files_claimed_by_the_manifest_are_left_to_uninstall(tmp_path, monkeypatch):
    home, root = tmp_path / "home", _plugin(tmp_path, skills=("init", "dashboard"))
    monkeypatch.setenv("HOME", str(home))
    claimed = _write(home / ".claude" / "commands" / "init.md", "old copy")
    _write(home / ".claude" / "commands" / "dashboard.md", "old copy")
    _write(home / ".coworker" / "install-manifest.json",
           json.dumps({"schema_version": 2, "files": [str(claimed)]}))
    text = migrate.check(home, root, {})["message"]
    assert "uninstall.sh removes 1 skill copies" in text
    assert "~/.claude/commands/dashboard.md" in text
    assert "~/.claude/commands/init.md" not in text


def test_command_files_are_looked_for_under_claude_config_dir(tmp_path, monkeypatch):
    home, root, elsewhere = tmp_path / "home", _plugin(tmp_path, skills=("init",)), tmp_path / "cfg"
    monkeypatch.setenv("HOME", str(home))
    _write(home / ".coworker" / "install-manifest.json", "{}")
    _write(home / ".claude" / "commands" / "init.md", "not the folder Claude Code reads")
    assert "commands" not in migrate.check(home, root, {"CLAUDE_CONFIG_DIR": str(elsewhere)})["message"]
    old = _write(elsewhere / "commands" / "init.md", "old copy")
    assert str(old) in migrate.check(home, root, {"CLAUDE_CONFIG_DIR": str(elsewhere)})["message"]


# ── the CLI ─────────────────────────────────────────────────────────────────


def test_cli_migrate_check(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    r = CliRunner().invoke(main, ["migrate", "check", "--plugin-root", "/p"])
    assert r.exit_code == 0 and json.loads(r.output) == {"old": False, "message": ""}
    _write(tmp_path / ".coworker" / "install-manifest.json", "{}")
    out = json.loads(CliRunner().invoke(main, ["migrate", "check", "--plugin-root", "/p"]).output)
    assert out["old"] and "bash /p/setup/uninstall.sh" in out["message"]


def test_cli_statusline_keeps_the_figures(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    data = json.dumps({"session_id": "s1", "model": {"display_name": "M"}, "cost": {"total_cost_usd": 1}})
    r = CliRunner().invoke(main, ["statusline", "cost=2.5", "window=1000"], input=data)
    assert r.exit_code == 0 and r.output == ""
    kept = json.loads((tmp_path / ".coworker" / "analytics" / "status" / "s1.json").read_text())
    assert kept["model"] == "M" and kept["cost"] == 2.5 and kept["window"] == 1000


def test_check_finds_the_plugin_hooks(tmp_path):
    root = tmp_path / "plugin"
    shutil.copytree(REPO / "hooks", root / "hooks")
    shutil.copytree(HOOKS_DIR, root / "src" / "coworker" / "analytics" / "hooks")
    _installed(tmp_path, **{"walter-worker": root})
    ok, detail = cli_check.check_hooks(tmp_path)
    assert ok and "plugin hooks" in detail
    (root / "src" / "coworker" / "analytics" / "hooks" / "on-stop.sh").unlink()
    ok, detail = cli_check.check_hooks(tmp_path)
    assert not ok and "on-stop.sh" in detail


# ── TST-O: from the old install to the plugin, in a temp HOME ─────────────────

COWORKER = Path(sys.executable).parent / "coworker"
needs_coworker = pytest.mark.skipif(not COWORKER.exists(), reason="needs the coworker of an installed checkout")


def _tree_digest(folder: Path) -> dict:
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


class Machine:
    """A temp HOME with the plugin installed, and, as the old install.sh left it, its hooks."""

    def __init__(self, tmp_path: Path, manifest: bool):
        self.tmp = tmp_path
        self.home = tmp_path / "home"
        self.root = tmp_path / "plugin"
        (self.home / "project" / "demo").mkdir(parents=True)
        for part in ("hooks", "setup", "skills"):
            shutil.copytree(REPO / part, self.root / part)
        shutil.copytree(REPO / "src", self.root / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
        _write(self.root / "setup" / "coworker-installer.sh", "cat >/dev/null\n")
        lab = tmp_path / "the-super-lab"
        _write(lab / "skills" / "research" / "SKILL.md", "---\nname: research\n---\n")
        _installed(self.home, **{"walter-worker": self.root, "the-super-lab": lab})
        bin_dir = self.home / ".coworker" / "bin"
        bin_dir.mkdir(parents=True)
        os.symlink(COWORKER, bin_dir / "coworker")
        os.symlink(sys.executable, bin_dir / "python")
        fake = tmp_path / "fakebin"
        _write(fake / "crontab", "#!/bin/sh\nexit 1\n").chmod(0o755)
        self.path = f"{fake}:/usr/bin:/bin"

        # What install.sh did: hook copies, settings.json entries, skill copies.
        old_hooks = self.home / ".coworker" / "analytics" / "hooks"
        shutil.copytree(HOOKS_DIR, old_hooks)
        hooks = {event: [_group(*(str(old_hooks / n) for n in names))] for event, names in OLD_EVENTS.items()}
        hooks["UserPromptSubmit"].append(_group(f"python3 {old_hooks / 'on-correction.py'}"))
        self.own_hook = _group("echo MY-OWN-HOOK")
        hooks["Stop"].append(self.own_hook)
        self.settings = _settings(self.home, {"model": "opus", "hooks": hooks})
        self.copies = [_write(self.home / ".claude" / "skills" / "dashboard" / "SKILL.md", "old copy"),
                       _write(self.home / ".cursor" / "skills" / "research" / "SKILL.md", "old copy")]
        self.own_skill = _write(self.home / ".claude" / "skills" / "my-own" / "SKILL.md", "mine")
        if manifest:
            files = [str(p) for p in old_hooks.iterdir()] + [str(p) for p in self.copies]
            _write(self.home / ".coworker" / "install-manifest.json", json.dumps({
                "schema_version": 2, "files": files, "owned_dirs": [],
                "hook_commands": [h["command"] for gs in hooks.values() for g in gs for h in g["hooks"]
                                  if "MY-OWN" not in h["command"]]}))

    def env(self):
        return {"HOME": str(self.home), "PATH": self.path, "CLAUDE_PLUGIN_ROOT": str(self.root)}

    def session_start(self, source="startup"):
        payload = json.dumps({"session_id": "s1", "cwd": str(self.home / "project" / "demo"), "source": source})
        r = subprocess.run(["bash", str(self.root / "hooks" / "session-start.sh")], input=payload,
                           capture_output=True, text=True, env=self.env(), timeout=120)
        assert r.returncode == 0, r.stderr
        return r.stdout

    def prompt(self, hooks_dir: Path, sid: str):
        payload = json.dumps({"session_id": sid, "prompt": "hello", "cwd": str(self.home)})
        subprocess.run(["bash", str(hooks_dir / "on-user-prompt.sh")], input=payload, capture_output=True,
                       text=True, env=self.env(), timeout=60)
        return (self.home / ".coworker" / "analytics" / "sessions" / sid).exists()

    def uninstall(self):
        r = subprocess.run(["bash", str(self.root / "setup" / "uninstall.sh")], input="y\n",
                           capture_output=True, text=True, env=self.env(), timeout=120)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout

    def commands(self):
        cfg = json.loads(self.settings.read_text())
        return [h["command"] for gs in cfg.get("hooks", {}).values() for g in gs for h in g["hooks"]]


def _plugin_works_after(m: Machine):
    """After uninstall: no old hook, the check finds nothing, the plugin's hooks work, no skill twice."""
    assert not [c for c in m.commands() if migrate.is_old_hook(c)]
    assert "echo MY-OWN-HOOK" in m.commands()
    assert not migrate.old_install(m.home, {}).old
    out = json.loads(m.session_start())
    assert "old install" not in out.get("systemMessage", "")
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert not (m.home / ".coworker" / "old-install-present").exists()
    assert m.prompt(m.root / "src" / "coworker" / "analytics" / "hooks", "plugin-after")


@needs_coworker
def test_tst_o_a_machine_of_the_old_install_sh(tmp_path):
    m = Machine(tmp_path, manifest=True)
    out = json.loads(m.session_start())
    assert list(out) == ["systemMessage"]  # only the message: no context, no other work
    text = out["systemMessage"]
    assert f"bash {m.root}/setup/uninstall.sh" in text and "--restore-pristine" not in text
    assert "uninstall.sh removes 2 skill copies" in text
    assert (m.home / ".coworker" / "old-install-present").is_file()
    # A resumed session shows nothing and stays off.
    assert m.session_start("resume") == ""
    # The plugin's hooks do nothing; the old ones keep working, so nothing runs twice.
    assert not m.prompt(m.root / "src" / "coworker" / "analytics" / "hooks", "plugin-before")
    assert m.prompt(m.home / ".coworker" / "analytics" / "hooks", "old-before")

    said = m.uninstall()
    assert "Uninstall complete" in said
    assert not any(p.exists() for p in m.copies)
    assert m.own_skill.read_text() == "mine"
    _plugin_works_after(m)
    assert migrate.old_skill_copies(m.home, migrate.plugin_skill_names(m.home, m.root, {})) == []


@needs_coworker
def test_tst_o_b_a_machine_whose_manifest_was_deleted(tmp_path):
    m = Machine(tmp_path, manifest=False)
    skills_before = _tree_digest(m.home / ".claude" / "skills")
    cursor_before = _tree_digest(m.home / ".cursor" / "skills")
    old_hooks_before = _tree_digest(m.home / ".coworker" / "analytics" / "hooks")
    cfg_before = json.loads(m.settings.read_text())

    text = json.loads(m.session_start())["systemMessage"]
    assert "~/.claude/skills/dashboard" in text and "~/.cursor/skills/research" in text
    assert "my-own" not in text
    assert not m.prompt(m.root / "src" / "coworker" / "analytics" / "hooks", "plugin-before")

    said = m.uninstall()
    assert said.count("removed hook:") == 8
    assert "~/.claude/skills/dashboard" in said  # left to the user, named
    # Only the hooks matched by the rule went; everything else is as it was.
    expected = json.loads(json.dumps(cfg_before))
    migrate.strip_old_hooks(expected)
    assert json.loads(m.settings.read_text()) == expected
    assert _tree_digest(m.home / ".claude" / "skills") == skills_before
    assert _tree_digest(m.home / ".cursor" / "skills") == cursor_before
    # Copies the user may delete by hand stay, unclaimed.
    assert _tree_digest(m.home / ".coworker" / "analytics" / "hooks") == old_hooks_before
    _plugin_works_after(m)


@needs_coworker
def test_a_coworker_without_migrate_still_keeps_the_plugin_off(tmp_path):
    """A coworker too old to know `migrate check`: the manifest alone keeps the plugin off."""
    m = Machine(tmp_path, manifest=True)
    fake = _write(tmp_path / "old-coworker", "#!/bin/sh\nexit 2\n")
    fake.chmod(0o755)
    (m.home / ".coworker" / "bin" / "coworker").unlink()
    os.symlink(fake, m.home / ".coworker" / "bin" / "coworker")
    text = json.loads(m.session_start())["systemMessage"]
    assert f"bash {m.root}/setup/uninstall.sh" in text
    assert (m.home / ".coworker" / "old-install-present").is_file()


def test_links_of_the_opencode_cursor_script_are_not_old_copies(tmp_path, monkeypatch):
    """The script links skills from ~/.coworker/src/; the by-hand list must not ask to delete them."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    src = home / ".coworker" / "src" / "the-super-lab" / "skills" / "research"
    src.mkdir(parents=True)
    cursor = home / ".cursor" / "skills"
    cursor.mkdir(parents=True)
    (cursor / "research").symlink_to(src)
    (cursor / "bug").mkdir()  # a copy the old install left
    assert migrate.old_skill_copies(home, {"research", "bug"}) == [cursor / "bug"]
