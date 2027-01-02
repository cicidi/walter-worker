"""Codex sync must preserve user configuration and require consent for imports."""
import json
import tomllib
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from ww.adapters import claude, codex
from ww.cli import main
from ww.cli_check import check_codex_parity
from ww.models import CoworkerConfig, McpServer


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "profile"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    path = codex.config_path(tmp_path)
    path.parent.mkdir()
    return path


def test_sync_keeps_user_server_when_managed_registry_is_not_an_object(profile):
    original = '[mcp_servers.manual]\ncommand = "mine"\n'
    profile.write_text(original)
    claude._managed_mcp_path().write_text("null")
    codex.sync(CoworkerConfig(mcp=[McpServer(name="manual", command="other")]))
    assert profile.read_text() == original


def test_sync_adds_updates_and_retires_only_unmodified_managed_servers(profile):
    original = '# custom settings\nmodel = "my-model"\n[mcp_servers.manual]\ncommand = "mine"\n'
    profile.write_text(original)
    config = CoworkerConfig(mcp=[
        McpServer(name="manage.me", command="first", env={"NAME": "value"}),
        McpServer(name="manual", command="do not replace"),
    ])
    codex.sync(config)
    assert profile.read_text().startswith(original)
    assert tomllib.loads(profile.read_text())["mcp_servers"] == {
        "manual": {"command": "mine"},
        "manage.me": {"command": "first", "args": [], "env": {"NAME": "value"}},
    }
    config.mcp[0].command = "second"
    codex.sync(config)
    assert tomllib.loads(profile.read_text())["mcp_servers"]["manage.me"]["command"] == "second"
    codex.sync(CoworkerConfig())
    assert tomllib.loads(profile.read_text())["mcp_servers"] == {"manual": {"command": "mine"}}


def test_sync_keeps_an_entry_edited_by_the_user(profile):
    profile.touch()
    config = CoworkerConfig(mcp=[McpServer(name="remember", command="original")])
    codex.sync(config)
    profile.write_text(profile.read_text().replace("original", "user command"))
    codex.sync(CoworkerConfig())
    assert tomllib.loads(profile.read_text())["mcp_servers"]["remember"]["command"] == "user command"


def test_cli_previews_import_before_touching_config(profile, monkeypatch):
    monkeypatch.setattr("ww.cli.merged_config", CoworkerConfig)
    path = Path.home() / ".claude.json"
    path.write_text(json.dumps({"mcpServers": {
        "stdio": {"command": "fixture", "args": ["--test"], "env": {"TOKEN": "fixture-value"}},
        "http": {"type": "http", "url": "https://example.test/mcp", "headers": {"X-Token": "fixture-value"}},
        "sse": {"type": "sse", "url": "https://example.test/sse"},
    }}))
    runner = CliRunner()
    rejected = runner.invoke(main, ["sync", "--tool", "codex", "--from", "claude"], input="n\n")
    assert rejected.exit_code == 0 and not profile.exists()
    assert "MCP add: http, stdio" in rejected.output and "sse" in rejected.output
    assert "fixture-value" not in rejected.output
    accepted = runner.invoke(main, ["sync", "--tool", "codex", "--from", "claude"], input="y\n")
    assert accepted.exit_code == 0 and "fixture-value" not in accepted.output
    servers = tomllib.loads(profile.read_text())["mcp_servers"]
    assert set(servers) == {"stdio", "http"}
    assert servers["http"]["http_headers"] == {"X-Token": "fixture-value"}
    codex.sync(CoworkerConfig())
    assert tomllib.loads(profile.read_text())["mcp_servers"] == servers


def test_long_claude_commands_reach_codex_and_sync_again(profile):
    profile.touch()
    source = Path.home() / ".claude" / "commands" / ("long-command-" * 8 + "end.md")
    source.parent.mkdir(parents=True)
    source.write_text("---\ndescription: |\n  First line.\n  Second line.\ntriggers: test\n---\nFirst body\n")
    codex.sync(CoworkerConfig())
    path, = (Path.home() / ".agents" / "skills").glob("*/SKILL.md")
    front = yaml.safe_load(path.read_text().split("---")[1])
    assert front == {"name": path.parent.name, "description": "First line.\nSecond line.\n"}
    assert len(front["name"]) <= 64
    source.write_text(source.read_text().replace("First body", "Second body"))
    codex.sync(CoworkerConfig())
    assert path.read_text().endswith("Second body\n")
    path.write_text("Local edits\n")
    codex.sync(CoworkerConfig())
    assert path.read_text() == "Local edits\n"


@pytest.mark.parametrize("value", ['"invalid"', '["invalid"]', "false"])
def test_parity_check_reports_a_non_table_mcp_setting_and_skill_gaps(profile, value):
    original = f"mcp_servers = {value}\n"
    profile.write_text(original)
    command = Path.home() / ".claude" / "commands" / "fixture.md"
    command.parent.mkdir(parents=True)
    command.write_text("Fixture command\n")

    assert check_codex_parity(Path.home()) == (
        False,
        f"mcp_servers in {profile} must be a table\n"
        "    Claude skills missing in Codex: source-command-fixture (ww sync --tool codex)",
    )
    assert profile.read_text() == original


def test_parity_check_treats_a_missing_mcp_table_as_empty(profile):
    profile.write_text('model = "fixture"\n')
    (Path.home() / ".claude.json").write_text('{"mcpServers": {"claude-only": {"command": "fixture"}}}')
    assert check_codex_parity(Path.home()) == (
        False, "MCP missing in Codex: claude-only (ww sync --tool codex --from claude)",
    )


def test_parity_check_reports_both_directions_and_missing_skills(profile):
    profile.write_text('[mcp_servers.codex-only]\ncommand = "fixture"\n'
                       '[mcp_servers.disabled]\ncommand = "fixture"\nenabled = false\n')
    (Path.home() / ".claude.json").write_text('{"mcpServers": {"claude-only": {"command": "fixture"}}}')
    command = Path.home() / ".claude" / "commands" / "fixture.md"
    command.parent.mkdir(parents=True)
    command.write_text("Fixture command\n")
    native_skill = Path.home() / ".agents/skills/codex-fixture/SKILL.md"
    native_skill.parent.mkdir(parents=True)
    native_skill.write_text("---\nname: codex-fixture\ndescription: Test skill\n---\n")
    gaps = codex.parity_gaps(Path.home())
    assert gaps is not None
    assert "MCP missing in Codex: claude-only" in gaps[0]
    assert gaps[1] == "MCP missing in Claude Code: codex-only (configure with claude mcp add)"
    assert "Claude skills missing in Codex: source-command-fixture" in gaps[2]
    assert "Codex skills missing in Claude Code: codex-fixture" in gaps[3]


def test_sync_installs_marketplace_dependencies_without_overriding_disabled_plugins(profile, monkeypatch):
    profile.write_text('''
[plugins."walter-worker@walter-worker"]
enabled = true
[plugins."the-super-lab@walter-worker"]
enabled = false
''')
    called = []
    monkeypatch.setattr(codex.shutil, "which", lambda _: "/fixture/codex")

    def run(args, **kwargs):
        assert kwargs["env"]["CODEX_HOME"] == str(profile.parent)
        called.append(args[3])
        return codex.subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(codex.subprocess, "run", run)
    actions = codex.sync_dependencies(Path.home())
    assert "Codex plugin kept disabled: the-super-lab@walter-worker" in actions
    assert called == ["mattpocock-skills@walter-worker", "blader-humanizer@walter-worker", "op7418-humanizer-zh@walter-worker"]


def test_codex_bootstrap_runs_once_per_recent_startup(profile, tmp_path, monkeypatch):
    profile.write_text('[plugins."walter-worker@walter-worker"]\nenabled = true\n')
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    subdirectory = tmp_path / "src"
    subdirectory.mkdir()
    offline = tmp_path / "CLAUDE.local.md"
    attempts = []
    monkeypatch.setattr(codex, "sync_dependencies", lambda home: attempts.append(home) or ["installed fixture"])
    offline.write_text("offline: true\n")
    assert codex.bootstrap_dependencies(Path.home(), subdirectory) == []
    assert attempts == []
    offline.write_text("offline: false\n")
    assert codex.bootstrap_dependencies(Path.home(), subdirectory) == ["installed fixture"]
    assert codex.bootstrap_dependencies(Path.home(), subdirectory) == []
    assert attempts == [Path.home()]


def test_codex_bootstrap_reads_offline_from_the_new_private_file(profile, tmp_path, monkeypatch):
    """walter-worker IMPL-W: each reader reads both names."""
    profile.write_text('[plugins."walter-worker@walter-worker"]\nenabled = true\n')
    (tmp_path / ".git").mkdir()
    (tmp_path / "AGENTS.local.md").write_text("offline: true\n")
    monkeypatch.setattr(codex, "sync_dependencies", lambda home: pytest.fail("offline"))
    assert codex.bootstrap_dependencies(Path.home(), tmp_path) == []


def test_codex_bootstrap_keeps_disabled_companions(profile, tmp_path, monkeypatch):
    entries = {"walter-worker": True, **dict.fromkeys(codex._dependencies(), False)}
    profile.write_text("".join(
        f'[plugins."{name}@walter-worker"]\nenabled = {str(enabled).lower()}\n' for name, enabled in entries.items()
    ))
    monkeypatch.setattr(codex, "sync_dependencies", lambda _home: pytest.fail("Companions were already configured"))
    assert codex.bootstrap_dependencies(Path.home(), tmp_path) == []


@pytest.mark.parametrize("config", [
    'plugins = "invalid"', 'plugins = []', '[plugins]\n"walter-worker@walter-worker" = true',
    '[plugins]\n"walter-worker@walter-worker" = {enabled=true}\n"blader-humanizer@walter-worker" = "bad"',
])
@pytest.mark.parametrize("bootstrap", [True, False])
def test_invalid_plugin_tables_fail_before_install(profile, monkeypatch, config, bootstrap):
    profile.write_text(config)
    monkeypatch.setattr(codex.subprocess, "run", lambda *a, **kw: pytest.fail("unexpected install"))
    with pytest.raises(ValueError, match="Codex.*plugins.*table"):
        if bootstrap:
            codex.bootstrap_dependencies(Path.home(), profile.parent)
        else:
            codex.sync_dependencies(Path.home())
    assert profile.read_text() == config


@pytest.mark.parametrize("port", ["abc", "65536", "-1", ""])
def test_claude_http_import_rejects_invalid_explicit_ports(port):
    server = {"type": "http", "url": f"https://example.invalid:{port}/mcp"}
    assert codex._from_claude(server) is None


@pytest.mark.parametrize("host", ["example.invalid", "example.invalid:65535", "[::1]", "[::1]:8080"])
def test_claude_http_import_preserves_valid_authorities(host):
    url = f"https://{host}/mcp"
    assert codex._from_claude({"type": "http", "url": url}) == {"url": url}
