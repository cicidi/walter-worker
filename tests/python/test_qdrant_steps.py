"""The manual Qdrant steps (DSGN-I, PRD-O): bound to 127.0.0.1, data in our folder."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from click.testing import CliRunner

from coworker.cli import main
from coworker.qdrant_steps import steps

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("folder", [".ww", ".coworker"])
@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_steps_bind_loopback_and_keep_data_in_the_folder_in_use(platform, folder, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    if folder == ".coworker":
        (tmp_path / folder).mkdir()
    text = steps(platform)
    assert not {".ww", ".coworker"} - {folder} & set(re.findall(r"\.ww\b|\.coworker\b", text))
    assert "QDRANT__SERVICE__HOST=127.0.0.1" in text
    assert "-p 127.0.0.1:6333:6333" in text
    assert "0.0.0.0:" not in text
    assert 'QDRANT__STORAGE__STORAGE_PATH="$HOME/' + folder + "/" in text
    assert f"~/{folder}/memory/qdrant-server" in text
    assert "WW_QDRANT_URL=http://127.0.0.1:6333" in text


def test_macos_gets_the_macos_binary_and_no_service():
    text = steps("darwin")
    assert "apple-darwin.tar.gz" in text
    assert "linux" not in text and "systemd" not in text


def test_linux_gets_the_linux_binary_and_the_unit():
    text = steps("linux")
    assert "unknown-linux-gnu.tar.gz" in text
    assert "setup/qdrant/walter-worker-qdrant.service" in text
    assert (ROOT / "setup/qdrant/walter-worker-qdrant.service").is_file()
    old = text.index("disable --now coworker-qdrant"), text.index("rm ~/.config/systemd/user/coworker-qdrant.service")
    assert old == tuple(sorted(old))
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
