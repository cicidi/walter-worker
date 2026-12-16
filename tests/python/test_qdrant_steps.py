"""The manual Qdrant steps (DSGN-I, PRD-O): bound to 127.0.0.1, data under ~/.coworker/."""
from __future__ import annotations

import pytest
from click.testing import CliRunner

from coworker.cli import main
from coworker.qdrant_steps import steps


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_steps_bind_loopback_and_keep_data_under_coworker(platform):
    text = steps(platform)
    assert "QDRANT__SERVICE__HOST=127.0.0.1" in text
    assert "-p 127.0.0.1:6333:6333" in text
    assert "0.0.0.0:" not in text
    assert 'QDRANT__STORAGE__STORAGE_PATH="$HOME/.coworker/' in text
    assert "~/.coworker/memory/qdrant-server" in text
    assert "COWORKER_QDRANT_URL=http://127.0.0.1:6333" in text


def test_macos_gets_the_macos_binary_and_no_service():
    text = steps("darwin")
    assert "apple-darwin.tar.gz" in text
    assert "linux" not in text and "systemd" not in text


def test_linux_gets_the_linux_binary_and_the_unit():
    text = steps("linux")
    assert "unknown-linux-gnu.tar.gz" in text
    assert "coworker-qdrant.service" in text
    assert "darwin" not in text


def test_paths_name_the_plugin_folder_when_known(monkeypatch):
    monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", "/plugins/walter-worker")
    assert "/plugins/walter-worker/scripts/migrate_mem0_to_qdrant_server.py" in steps("linux")


def test_command_prints_the_steps_for_this_system(monkeypatch):
    monkeypatch.setattr("sys.platform", "darwin")
    result = CliRunner().invoke(main, ["memory", "qdrant-steps"])
    assert result.exit_code == 0
    assert "apple-darwin" in result.output
    assert "QDRANT__SERVICE__HOST=127.0.0.1" in result.output
