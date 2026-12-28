"""The plugin options tracker_repo and cloud_llm (DSGN-C, IMPL-B, TST-S).

Claude Code gives the option values only to the plugin's hooks. The
SessionStart hook copies them into ~/.ww/coworker.yaml, which is the one
place everything else reads them from.
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import yaml

from ww import places
from ww.hook_output import add_user_message
from ww.options import (
    FIRST_SESSION_MARKER,
    Options,
    first_session_message,
    mirror_plugin_options,
    read_options,
    set_opencode_enabled,
)
from ww.settings import KEYS

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "src" / "ww" / "analytics" / "hooks" / "on-session-start.sh"
TRACKER = "CLAUDE_PLUGIN_OPTION_TRACKER_REPO"
CLOUD = "CLAUDE_PLUGIN_OPTION_CLOUD_LLM"
TEMPLATE = """\
version: "1"
scope: global

# MCP Servers — shared across Claude Code, Gemini, OpenCode
mcp: []
  # - name: filesystem

# Permissions (Claude Code)
permissions:
  allow:
    - Bash(git *)
  deny: []

# OpenCode specific settings
opencode:
  enabled: true
"""


# ── the reader ────────────────────────────────────────────────────────────────

def test_reader_gives_the_defaults_without_a_file(tmp_path):
    assert read_options(tmp_path / "coworker.yaml") == Options(tracker_repo="", cloud_llm="off")


def test_reader_gives_the_defaults_without_an_options_section(tmp_path):
    path = tmp_path / "coworker.yaml"
    path.write_text(TEMPLATE)
    assert read_options(path) == Options("", "off")


def test_reader_gives_the_defaults_for_an_empty_or_broken_file(tmp_path):
    path = tmp_path / "coworker.yaml"
    path.write_text("")
    assert read_options(path) == Options("", "off")
    path.write_text("options: [unclosed\n")
    assert read_options(path) == Options("", "off")
    path.write_text("options: just text\n")
    assert read_options(path) == Options("", "off")


def test_reader_returns_the_stored_values(tmp_path):
    path = tmp_path / "coworker.yaml"
    path.write_text("options:\n  tracker_repo: me/tracker\n  cloud_llm: gemini\n")
    assert read_options(path) == Options("me/tracker", "gemini")


def test_reader_takes_each_allowed_cloud_llm_value(tmp_path):
    path = tmp_path / "coworker.yaml"
    for value in ("off", "deepseek", "gemini"):
        path.write_text(f"options:\n  cloud_llm: {value}\n")
        assert read_options(path).cloud_llm == value


def test_reader_counts_an_unknown_cloud_llm_as_off(tmp_path):
    path = tmp_path / "coworker.yaml"
    for value in ("openai", "zai", "true", "1", "", "null"):
        path.write_text(f"options:\n  cloud_llm: {value}\n")
        assert read_options(path).cloud_llm == "off", value


def test_reader_reads_the_global_file_by_default(tmp_path, monkeypatch):
    from ww import config
    path = tmp_path / "coworker.yaml"
    path.write_text("options:\n  tracker_repo: me/t\n  cloud_llm: deepseek\n")
    monkeypatch.setattr(config, "GLOBAL_CONFIG", path)
    assert read_options() == Options("me/t", "deepseek")


# ── the mirror ────────────────────────────────────────────────────────────────

def test_mirror_writes_both_values_and_creates_the_file(tmp_path):
    path = tmp_path / ".ww" / "coworker.yaml"
    assert mirror_plugin_options({TRACKER: "me/tracker", CLOUD: "deepseek"}, path)
    assert yaml.safe_load(path.read_text()) == {
        "options": {"tracker_repo": "me/tracker", "cloud_llm": "deepseek"}}
    assert read_options(path) == Options("me/tracker", "deepseek")


def test_mirror_writes_nothing_without_the_variables(tmp_path):
    """A terminal, cron or opencode has no such variables and must not wipe the stored values."""
    path = tmp_path / "coworker.yaml"
    stored = "options:\n  tracker_repo: me/tracker\n  cloud_llm: gemini\n"
    path.write_text(stored)
    assert not mirror_plugin_options({"PATH": "/usr/bin"}, path)
    assert path.read_text() == stored
    missing = tmp_path / "none.yaml"
    assert not mirror_plugin_options({}, missing)
    assert not missing.exists()


def test_mirror_keeps_every_other_key_and_the_comments(tmp_path):
    path = tmp_path / "coworker.yaml"
    path.write_text(TEMPLATE)
    before = yaml.safe_load(TEMPLATE)
    assert mirror_plugin_options({TRACKER: "me/tracker", CLOUD: "off"}, path)
    after = yaml.safe_load(path.read_text())
    assert after == {**before, "options": {"tracker_repo": "me/tracker", "cloud_llm": "off"}}
    assert path.read_text().startswith(TEMPLATE)


def test_mirror_replaces_an_existing_section_in_place(tmp_path):
    path = tmp_path / "coworker.yaml"
    path.write_text(
        "version: '1'\n"
        "options:\n"
        "  tracker_repo: old/repo\n"
        "  cloud_llm: gemini\n"
        "  later_key: kept\n"
        "\n"
        "# OpenCode specific settings\n"
        "opencode:\n"
        "  enabled: true\n")
    assert mirror_plugin_options({TRACKER: "new/repo", CLOUD: "off"}, path)
    text = path.read_text()
    assert yaml.safe_load(text) == {
        "version": "1",
        "options": {"tracker_repo": "new/repo", "cloud_llm": "off", "later_key": "kept"},
        "opencode": {"enabled": True}}
    assert "\n\n# OpenCode specific settings\nopencode:" in text
    assert text.count("options:") == 1



def test_set_opencode_enabled_keeps_the_rest_of_the_file(tmp_path):
    """The opencode/cursor script turns opencode on at install and off at uninstall (DSGN-G)."""
    path = tmp_path / "coworker.yaml"
    path.write_text("# mine\nversion: '1'\nopencode:\n  enabled: false\n  extra: 1\n"
                    "options:\n  cloud_llm: deepseek\n")
    assert set_opencode_enabled(True, path)
    text = path.read_text()
    assert text.startswith("# mine\n")
    assert yaml.safe_load(text) == {"version": "1", "opencode": {"enabled": True, "extra": 1},
                                    "options": {"cloud_llm": "deepseek"}}
    assert not set_opencode_enabled(True, path)
    assert set_opencode_enabled(False, path)
    assert yaml.safe_load(path.read_text())["opencode"]["enabled"] is False


def test_set_opencode_enabled_creates_the_file(tmp_path):
    path = tmp_path / "sub" / "coworker.yaml"
    assert set_opencode_enabled(True, path)
    assert yaml.safe_load(path.read_text()) == {"opencode": {"enabled": True}}


def test_mirror_writes_only_the_variables_that_are_set(tmp_path):
    path = tmp_path / "coworker.yaml"
    path.write_text("options:\n  tracker_repo: me/tracker\n  cloud_llm: gemini\n")
    assert mirror_plugin_options({CLOUD: "deepseek"}, path)
    assert read_options(path) == Options("me/tracker", "deepseek")


def test_mirror_under_the_plugin_resets_an_option_that_is_no_longer_set(tmp_path):
    """Claude Code sets CLAUDE_PLUGIN_ROOT for the plugin's hooks; there a missing option is unset."""
    path = tmp_path / "coworker.yaml"
    path.write_text("options:\n  tracker_repo: me/tracker\n  cloud_llm: gemini\n")
    assert mirror_plugin_options({"CLAUDE_PLUGIN_ROOT": "/plugin", CLOUD: "gemini"}, path)
    assert read_options(path) == Options("", "gemini")


def test_a_session_of_codex_leaves_the_options_as_they_are(tmp_path):
    """Codex sets CLAUDE_PLUGIN_ROOT too, but has no plugin options that could be missing."""
    path = tmp_path / "coworker.yaml"
    path.write_text("options:\n  tracker_repo: me/tracker\n  cloud_llm: gemini\n")
    assert not mirror_plugin_options({"CLAUDE_PLUGIN_ROOT": "/plugin", "PLUGIN_ROOT": "/plugin"}, path)
    assert read_options(path) == Options("me/tracker", "gemini")


def test_mirror_stores_an_unknown_cloud_llm_as_off(tmp_path):
    path = tmp_path / "coworker.yaml"
    assert mirror_plugin_options({CLOUD: " Gemini ", TRACKER: " me/t "}, path)
    assert read_options(path) == Options("me/t", "gemini")
    assert mirror_plugin_options({CLOUD: "openai"}, path)
    assert yaml.safe_load(path.read_text())["options"]["cloud_llm"] == "off"


def test_mirror_does_not_rewrite_an_unchanged_file(tmp_path):
    path = tmp_path / "coworker.yaml"
    assert mirror_plugin_options({TRACKER: "me/t", CLOUD: "off"}, path)
    os.utime(path, (1, 1))
    assert not mirror_plugin_options({TRACKER: "me/t", CLOUD: "off"}, path)
    assert path.stat().st_mtime == 1


def test_mirror_leaves_a_broken_file_alone(tmp_path):
    path = tmp_path / "coworker.yaml"
    path.write_text("mcp: [unclosed\n")
    assert not mirror_plugin_options({TRACKER: "me/t"}, path)
    assert path.read_text() == "mcp: [unclosed\n"


def test_mirror_keeps_the_file_mode_and_leaves_no_temp_file(tmp_path):
    path = tmp_path / "cfg" / "coworker.yaml"
    path.parent.mkdir()
    path.write_text(TEMPLATE)
    path.chmod(0o640)
    assert mirror_plugin_options({TRACKER: "me/t"}, path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
    assert [p.name for p in path.parent.iterdir()] == ["coworker.yaml"]


def test_mirror_appends_to_a_file_without_a_final_newline(tmp_path):
    path = tmp_path / "coworker.yaml"
    path.write_text("version: '1'")
    assert mirror_plugin_options({CLOUD: "deepseek"}, path)
    assert yaml.safe_load(path.read_text()) == {"version": "1", "options": {"cloud_llm": "deepseek"}}


# ── the first-session message ────────────────────────────────────────────────

def test_first_session_message_shows_once(tmp_path):
    env = {"CLAUDE_PLUGIN_ROOT": "/plugin"}
    text = first_session_message(env, tmp_path)
    assert text
    assert (tmp_path / FIRST_SESSION_MARKER).is_file()
    assert first_session_message(env, tmp_path) is None


def test_first_session_message_says_what_the_options_do(tmp_path):
    text = first_session_message({"CLAUDE_PLUGIN_ROOT": "/plugin"}, tmp_path)
    for words in ("tracker_repo", "cloud_llm", "/plugin configure walter-worker@walter-worker",
                  "private", "local folder", "DeepSeek", "Gemini", "Haiku is unavailable"):
        assert words in text, words


def test_first_session_message_in_codex_names_settings_that_exist(tmp_path):
    text = first_session_message({"CLAUDE_PLUGIN_ROOT": "/plugin", "PLUGIN_ROOT": "/plugin"}, tmp_path)
    assert "/plugin configure" not in text and "ww config set" in text
    for name in ("tracker.type", "tracker.project", "llm.fallback"):
        assert name in text and name in {key.name for key in KEYS}


def test_first_session_message_needs_the_plugin(tmp_path):
    """Outside the plugin (a terminal, an install.sh hook) /plugin configure means nothing."""
    assert first_session_message({"PATH": "/usr/bin"}, tmp_path) is None
    assert not (tmp_path / FIRST_SESSION_MARKER).exists()
    assert first_session_message({CLOUD: "off"}, tmp_path)


def test_add_user_message_puts_each_message_on_its_own_line():
    out = {"hookSpecificOutput": {"hookEventName": "SessionStart"}}
    assert add_user_message(out, None) == {"hookSpecificOutput": {"hookEventName": "SessionStart"}}
    add_user_message(out, "first")
    add_user_message(out, "")
    add_user_message(out, "second")
    assert out["systemMessage"] == "first\nsecond"


# ── TST-S: the SessionStart hook ─────────────────────────────────────────────

def _coworker_on_path(tmp_path: Path) -> str:
    """A `ww` that runs this checkout, ahead of any installed one."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    shim = bindir / "ww"
    shim.write_text(
        f"#!/bin/sh\nPYTHONPATH={REPO / 'src'} exec {sys.executable} "
        "-c 'import sys; from ww.cli import main; sys.exit(main())' \"$@\"\n")
    shim.chmod(0o755)
    return f"{bindir}:{os.environ['PATH']}"


def _session_start(home: Path, project: Path, path: str, options: dict) -> dict:
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("CLAUDE_PLUGIN_")}
    env.update(HOME=str(home), PATH=path, CLAUDE_PLUGIN_ROOT=str(REPO), **options)
    proc = subprocess.run(
        ["bash", str(HOOK)], input=json.dumps(
            {"session_id": "tst-s", "cwd": str(project), "source": "startup"}),
        text=True, env=env, cwd=str(project), capture_output=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_tst_s_first_session_message_once_and_options_mirrored(tmp_path, monkeypatch):
    home = tmp_path / "home"
    project = home / "project" / "demo"
    project.mkdir(parents=True)
    # A catalog project, so the model is told things too (DSGN-L).
    monkeypatch.setenv("HOME", str(home))
    (places.make_folder() / "project.yaml").write_text(f"projects:\n- name: demo\n  local_path: {project}\n")
    path = _coworker_on_path(tmp_path)

    first = _session_start(home, project, path, {TRACKER: "", CLOUD: "off"})
    message = first.get("systemMessage", "")
    assert "tracker_repo" in message and "cloud_llm" in message
    assert "/plugin configure walter-worker@walter-worker" in message
    assert "private" in message and "local folder" in message
    assert "DeepSeek" in message and "Gemini" in message
    assert "/plugin configure" not in first["hookSpecificOutput"]["additionalContext"]

    second = _session_start(home, project, path, {TRACKER: "", CLOUD: "off"})
    assert "systemMessage" not in second
    assert second["hookSpecificOutput"]["additionalContext"]

    # Values set through /plugin configure reach coworker.yaml at the next session start.
    _session_start(home, project, path, {TRACKER: "me/tracker", CLOUD: "gemini"})
    stored = yaml.safe_load((home / ".ww" / "coworker.yaml").read_text())
    assert stored["options"] == {"tracker_repo": "me/tracker", "cloud_llm": "gemini"}
    assert read_options(home / ".ww" / "coworker.yaml") == Options("me/tracker", "gemini")
