from __future__ import annotations
import json
from pathlib import Path

import pytest

from coworker.adapters import opencode
from coworker.models import (
    CoworkerConfig,
    FeatureConfig,
    McpServer,
    OpenCodeOverrides,
    ProjectCatalog,
    ProjectEntry,
)


# ── Helper to build a minimal CoworkerConfig ──────────────────────────────────

def _make_config(**kwargs) -> CoworkerConfig:
    defaults = dict(version="1", scope="global", opencode=OpenCodeOverrides())
    defaults.update(kwargs)
    return CoworkerConfig(**defaults)


# ── sync() tests ──────────────────────────────────────────────────────────────


class TestSync:
    """Tests for opencode.sync()."""

    def test_no_existing_config_creates_new(self, tmp_path, monkeypatch):
        """When no config.json exists, sync creates one with MCP servers and permissions."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        config = _make_config(
            mcp=[
                McpServer(name="filesystem", command="npx", args=["-y", "@modelcontextprotocol/server-filesystem"]),
            ]
        )
        actions = opencode.sync(config)

        assert (tmp_path / "config.json").exists()
        written = json.loads((tmp_path / "config.json").read_text())
        assert "mcp" in written
        assert "filesystem" in written["mcp"]
        assert written["mcp"]["filesystem"]["type"] == "local"
        assert written["mcp"]["filesystem"]["enabled"] is True
        assert written["mcp"]["filesystem"]["command"] == ["npx", "-y", "@modelcontextprotocol/server-filesystem"]
        assert written["permission"]["bash"]["coworker *"] == "allow"
        assert any("config.json" in a for a in actions)

    def test_existing_config_mcp_is_merged_not_replaced(self, tmp_path, monkeypatch):
        """A server the user added to OpenCode survives `coworker sync`.

        This asserted the opposite — full replace, not merge — and that made
        OpenCode the outlier: the Claude adapter refuses to remove entries it
        did not write, gemini merges, and the same silent deletion of the
        user's own config was fixed in the Claude settings path earlier. A sync
        that discards configuration its owner added is not a sync.
        """
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        # Pre-existing config with a user-defined MCP server
        existing = {
            "mcp": {
                "user-server": {
                    "type": "local",
                    "enabled": True,
                    "command": ["node", "user-server.js"],
                }
            }
        }
        (tmp_path / "config.json").write_text(json.dumps(existing))

        config = _make_config(
            mcp=[McpServer(name="coworker-server", command="coworker", args=["mcp"])],
        )
        opencode.sync(config)

        written = json.loads((tmp_path / "config.json").read_text())
        # Our server is written
        assert "coworker-server" in written["mcp"]
        assert written["mcp"]["coworker-server"]["command"] == ["coworker", "mcp"]
        # The user's server is theirs; we have no business deleting it.
        assert "user-server" in written["mcp"]
        assert written["mcp"]["user-server"]["command"] == ["node", "user-server.js"]

    def test_disabled_mcp_server_skipped(self, tmp_path, monkeypatch):
        """Disabled MCP servers are not written to config."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        config = _make_config(
            mcp=[
                McpServer(name="enabled-one", command="cmd1", enabled=True),
                McpServer(name="disabled-one", command="cmd2", enabled=False),
            ],
        )
        opencode.sync(config)

        written = json.loads((tmp_path / "config.json").read_text())
        assert "enabled-one" in written["mcp"]
        assert "disabled-one" not in written["mcp"]

    def test_empty_mcp_list_does_not_write_mcp_key(self, tmp_path, monkeypatch):
        """When config.mcp is empty, the 'mcp' key is not written."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        config = _make_config(mcp=[])
        opencode.sync(config)

        written = json.loads((tmp_path / "config.json").read_text())
        assert "mcp" not in written
        # Permissions are still injected
        assert written["permission"]["bash"]["coworker *"] == "allow"

    def test_all_servers_disabled_writes_empty_mcp(self, tmp_path, monkeypatch):
        """When all servers are disabled, mcp_servers dict is empty but mcp key is written."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        config = _make_config(
            mcp=[McpServer(name="off", command="cmd", enabled=False)],
        )
        opencode.sync(config)

        written = json.loads((tmp_path / "config.json").read_text())
        # mcp key is written but contains no servers (empty dict)
        assert "mcp" in written
        assert written["mcp"] == {}

    def test_project_dir_writes_to_project_opencode(self, tmp_path):
        """When project_dir is provided, config is written to <project_dir>/.opencode/config.json."""
        project_dir = tmp_path / "my-project"
        config = _make_config(
            mcp=[McpServer(name="local", command="ls")],
        )

        opencode.sync(config, project_dir=project_dir)

        expected_path = project_dir / ".opencode" / "config.json"
        assert expected_path.exists()
        written = json.loads(expected_path.read_text())
        assert "local" in written["mcp"]

    def test_permission_injection(self, tmp_path, monkeypatch):
        """The bash permission 'coworker *' is set to 'allow'."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        config = _make_config()
        opencode.sync(config)

        written = json.loads((tmp_path / "config.json").read_text())
        assert written["permission"]["bash"]["coworker *"] == "allow"

    def test_permission_injection_preserves_existing_perms(self, tmp_path, monkeypatch):
        """Existing permissions are preserved when injecting coworker bash permission."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        existing = {
            "permission": {
                "bash": {"git *": "allow", "npm *": "allow"}
            }
        }
        (tmp_path / "config.json").write_text(json.dumps(existing))

        config = _make_config()
        opencode.sync(config)

        written = json.loads((tmp_path / "config.json").read_text())
        assert written["permission"]["bash"]["git *"] == "allow"
        assert written["permission"]["bash"]["npm *"] == "allow"
        assert written["permission"]["bash"]["coworker *"] == "allow"

    def test_opencode_extra_applied(self, tmp_path, monkeypatch):
        """config.opencode.extra entries are merged into the config."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        config = _make_config(
            opencode=OpenCodeOverrides(extra={"theme": "dark", "editor": "vim"}),
        )
        opencode.sync(config)

        written = json.loads((tmp_path / "config.json").read_text())
        assert written["theme"] == "dark"
        assert written["editor"] == "vim"

    def test_opencode_extra_overwrites_existing_keys(self, tmp_path, monkeypatch):
        """config.opencode.extra values overwrite existing keys in the config."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        existing = {"theme": "light", "unchanged": "keep"}
        (tmp_path / "config.json").write_text(json.dumps(existing))

        config = _make_config(
            opencode=OpenCodeOverrides(extra={"theme": "dark"}),
        )
        opencode.sync(config)

        written = json.loads((tmp_path / "config.json").read_text())
        assert written["theme"] == "dark"
        assert written["unchanged"] == "keep"

    def test_mcp_server_with_env(self, tmp_path, monkeypatch):
        """MCP server entry includes 'env' when environment vars are configured."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        config = _make_config(
            mcp=[
                McpServer(
                    name="with-env",
                    command="python",
                    args=["server.py"],
                    env={"API_KEY": "secret", "DEBUG": "1"},
                ),
            ],
        )
        opencode.sync(config)

        written = json.loads((tmp_path / "config.json").read_text())
        server = written["mcp"]["with-env"]
        assert server["env"] == {"API_KEY": "secret", "DEBUG": "1"}

    def test_mcp_server_without_args(self, tmp_path, monkeypatch):
        """MCP server without args still works (uses empty args list)."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        config = _make_config(
            mcp=[McpServer(name="simple", command="myserver")],
        )
        opencode.sync(config)

        written = json.loads((tmp_path / "config.json").read_text())
        assert written["mcp"]["simple"]["command"] == ["myserver"]

    def test_sync_returns_actions_with_updated_message(self, tmp_path, monkeypatch):
        """sync() returns a list of actions including the 'updated' message."""
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")

        config = _make_config()
        actions = opencode.sync(config)

        assert len(actions) >= 1
        assert any("updated" in a.lower() for a in actions)


# ── inject_static_context() tests ─────────────────────────────────────────────


class TestInjectStaticContext:
    """Tests for opencode.inject_static_context()."""

    def _mock_claude_helpers(self, monkeypatch, static_block="<!-- COWORKER:STATIC START -->\nblock\n<!-- COWORKER:STATIC END -->\n"):
        """Mock the claude helper functions used by inject_static_context."""
        monkeypatch.setattr(
            "coworker.adapters.claude._build_static_block",
            lambda catalog: static_block,
        )
        # Pass-through: return the content with block appended
        monkeypatch.setattr(
            "coworker.adapters.claude._replace_or_append_block",
            lambda content, start, end, block: content.rstrip() + "\n\n" + block + "\n",
        )
        monkeypatch.setattr(
            "coworker.adapters.claude.STATIC_START",
            "<!-- COWORKER:STATIC START -->",
        )
        monkeypatch.setattr(
            "coworker.adapters.claude.STATIC_END",
            "<!-- COWORKER:STATIC END -->",
        )

    def test_injects_into_empty_file(self, tmp_path, monkeypatch):
        """Static context is injected into a non-existent instructions.md."""
        self._mock_claude_helpers(monkeypatch)

        # Use a project_dir so instructions.md lands inside it
        instructions_dir = tmp_path / ".opencode"
        catalog = ProjectCatalog(projects=[ProjectEntry(name="test", local_path="/tmp/test")])

        actions = opencode.inject_static_context(catalog, project_dir=tmp_path)

        target = instructions_dir / "instructions.md"
        assert target.exists()
        content = target.read_text()
        assert "block" in content
        # Verb depends on whether the mock block contains STATIC_START marker
        assert any("injected" in a or "updated" in a for a in actions)

    def test_updates_existing_file(self, tmp_path, monkeypatch):
        """Static context replaces existing block in instructions.md."""
        self._mock_claude_helpers(monkeypatch)

        instructions_dir = tmp_path / ".opencode"
        instructions_dir.mkdir(parents=True)
        existing_content = "# Existing instructions\n"
        (instructions_dir / "instructions.md").write_text(existing_content)

        catalog = ProjectCatalog()

        actions = opencode.inject_static_context(catalog, project_dir=tmp_path)

        target = instructions_dir / "instructions.md"
        content = target.read_text()
        assert "# Existing instructions" in content
        assert "block" in content
        assert any("injected" in a or "updated" in a for a in actions)

    def test_empty_catalog_shows_no_projects(self, tmp_path, monkeypatch):
        """When catalog has no projects, the generated block contains a placeholder."""
        self._mock_claude_helpers(
            monkeypatch,
            static_block="<!-- COWORKER:STATIC START -->\n_(no projects configured)_\n<!-- COWORKER:STATIC END -->\n",
        )

        catalog = ProjectCatalog()

        actions = opencode.inject_static_context(catalog, project_dir=tmp_path)

        target = tmp_path / ".opencode" / "instructions.md"
        content = target.read_text()
        assert "no projects configured" in content
        assert len(actions) >= 1

    def test_without_project_dir_uses_cwd(self, tmp_path, monkeypatch):
        """When project_dir is None, instructions.md is written relative to cwd."""
        self._mock_claude_helpers(monkeypatch)

        # Redirect cwd to temp dir
        monkeypatch.setattr("pathlib.Path.cwd", lambda: tmp_path)

        catalog = ProjectCatalog()

        actions = opencode.inject_static_context(catalog)

        target = tmp_path / ".opencode" / "instructions.md"
        assert target.exists()
        assert any("injected" in a or "updated" in a for a in actions)


# ── inject_feature() tests ─────────────────────────────────────────────────


class TestInjectFeature:
    """Tests for opencode.inject_feature() — delegation to claude adapter."""

    def test_delegates_to_claude_inject_feature(self, monkeypatch):
        """inject_feature delegates to claude.inject_feature with the same args."""
        called_with = {}

        def fake_claude_inject(config, project_dir=None):
            called_with["config"] = config
            called_with["project_dir"] = project_dir
            return ["injected feature test-feature"]

        monkeypatch.setattr(
            "coworker.adapters.claude.inject_feature",
            fake_claude_inject,
        )

        config = FeatureConfig(name="test-feature", description="A test")
        result = opencode.inject_feature(config, project_dir=None)

        assert called_with["config"] is config
        assert called_with["project_dir"] is None
        assert result == ["injected feature test-feature"]

    def test_delegates_with_project_dir(self, monkeypatch, tmp_path):
        """inject_feature passes project_dir through to claude.inject_feature."""
        called_with = {}

        def fake_claude_inject(config, project_dir=None):
            called_with["config"] = config
            called_with["project_dir"] = project_dir
            return ["done"]

        monkeypatch.setattr(
            "coworker.adapters.claude.inject_feature",
            fake_claude_inject,
        )

        config = FeatureConfig(name="proj-init")
        result = opencode.inject_feature(config, project_dir=tmp_path)

        assert called_with["project_dir"] == tmp_path
        assert result == ["done"]

    def test_returns_claude_inject_return_value(self, monkeypatch):
        """The return value from claude.inject_feature is propagated directly."""
        expected = ["action-1", "action-2"]
        monkeypatch.setattr(
            "coworker.adapters.claude.inject_feature",
            lambda config, project_dir=None: expected,
        )

        config = FeatureConfig(name="test")
        result = opencode.inject_feature(config)

        assert result == expected


# ── remove_feature() tests ─────────────────────────────────────────────────


class TestRemoveFeature:
    """Tests for opencode.remove_feature() — delegation to claude adapter."""

    def test_delegates_to_claude_remove_feature(self, monkeypatch):
        """remove_feature delegates to claude.remove_feature."""
        called_with = {}

        def fake_claude_remove(project_dir=None):
            called_with["project_dir"] = project_dir
            return ["removed feature"]

        monkeypatch.setattr(
            "coworker.adapters.claude.remove_feature",
            fake_claude_remove,
        )

        result = opencode.remove_feature(project_dir=None)

        assert called_with["project_dir"] is None
        assert result == ["removed feature"]

    def test_delegates_with_project_dir(self, monkeypatch, tmp_path):
        """remove_feature passes project_dir through to claude.remove_feature."""
        called_with = {}

        def fake_claude_remove(project_dir=None):
            called_with["project_dir"] = project_dir
            return ["cleared"]

        monkeypatch.setattr(
            "coworker.adapters.claude.remove_feature",
            fake_claude_remove,
        )

        result = opencode.remove_feature(project_dir=tmp_path)

        assert called_with["project_dir"] == tmp_path
        assert result == ["cleared"]

    def test_returns_claude_remove_return_value(self, monkeypatch):
        """The return value from claude.remove_feature is propagated directly."""
        expected = ["removed feature my-feature"]
        monkeypatch.setattr(
            "coworker.adapters.claude.remove_feature",
            lambda project_dir=None: expected,
        )

        result = opencode.remove_feature()

        assert result == expected


# ── _resolve_instructions_md tests ────────────────────────────────────────────


class TestResolveInstructionsMd:
    """Tests for opencode._resolve_instructions_md()."""

    def test_with_project_dir(self, tmp_path):
        """Returns project_dir/.opencode/instructions.md when project_dir is given."""
        result = opencode._resolve_instructions_md(tmp_path)
        assert result == tmp_path / ".opencode" / "instructions.md"

    def test_without_project_dir(self, monkeypatch, tmp_path):
        """Returns cwd/.opencode/instructions.md when project_dir is None."""
        monkeypatch.setattr("pathlib.Path.cwd", lambda: tmp_path)
        result = opencode._resolve_instructions_md(None)
        assert result == tmp_path / ".opencode" / "instructions.md"


class TestSyncWritesSafely:
    """sync wrote the config twice with open(path, "w"): no copy, no temp file."""

    def _home(self, tmp_path, monkeypatch):
        from coworker import backup

        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(backup, "BACKUP_ROOT", tmp_path / "backups")
        monkeypatch.setattr(opencode, "OPENCODE_CONFIG", tmp_path / "config.json")
        return tmp_path / "config.json"

    def test_the_old_file_is_copied_before_it_changes(self, tmp_path, monkeypatch):
        path = self._home(tmp_path, monkeypatch)
        path.write_text(json.dumps({"model": "theirs"}))

        opencode.sync(_make_config(mcp=[McpServer(name="one", command="cmd")]))

        copies = list((tmp_path / "backups").glob("*-json-sync"))
        assert len(copies) == 1
        assert json.loads((copies[0] / str(path.resolve()).lstrip("/")).read_text()) == {"model": "theirs"}
        assert not list(tmp_path.glob("config.json.*.tmp"))

    def test_a_second_sync_with_nothing_new_does_not_write(self, tmp_path, monkeypatch):
        path = self._home(tmp_path, monkeypatch)
        config = _make_config(mcp=[McpServer(name="one", command="cmd")])
        opencode.sync(config)
        before = path.stat().st_mtime_ns

        actions = opencode.sync(config)

        assert path.stat().st_mtime_ns == before
        assert len(list((tmp_path / "backups").glob("*-json-sync"))) == 0
        assert any("updated" in a for a in actions)

    def test_the_file_mode_and_a_symlink_are_kept(self, tmp_path, monkeypatch):
        path = self._home(tmp_path, monkeypatch)
        real = tmp_path / "dotfiles" / "opencode.json"
        real.parent.mkdir()
        real.write_text("{}")
        real.chmod(0o664)
        path.symlink_to(real)

        opencode.sync(_make_config(mcp=[McpServer(name="one", command="cmd")]))

        assert path.is_symlink()
        assert "one" in json.loads(real.read_text())["mcp"]
        assert real.stat().st_mode & 0o777 == 0o664

    def test_a_one_word_permission_is_left_alone(self, tmp_path, monkeypatch):
        """`"permission": "allow"` crashed sync after the server record was already saved."""
        path = self._home(tmp_path, monkeypatch)
        path.write_text(json.dumps({"permission": "allow"}))

        opencode.sync(_make_config(mcp=[McpServer(name="one", command="cmd")]))

        written = json.loads(path.read_text())
        assert written["permission"] == "allow"
        assert "one" in written["mcp"]

    def test_the_last_server_we_shipped_is_retired_when_the_list_is_emptied(self, tmp_path, monkeypatch):
        path = self._home(tmp_path, monkeypatch)
        path.write_text(json.dumps({"mcp": {"theirs": {"type": "local", "command": ["x"]}}}))
        opencode.sync(_make_config(mcp=[McpServer(name="ours", command="cmd")]))
        assert "ours" in json.loads(path.read_text())["mcp"]

        opencode.sync(_make_config(mcp=[]))

        assert list(json.loads(path.read_text())["mcp"]) == ["theirs"]
