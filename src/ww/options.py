"""The two plugin options: where data may go besides Anthropic (DSGN-C).

`tracker_repo` names the user's private GitHub tracker; `cloud_llm` names the
one cloud model that may be used when Haiku is not available. Claude Code gives
their values only to the plugin's hooks, as CLAUDE_PLUGIN_OPTION_* variables.
The SessionStart hook copies them into the `options:` section of
~/.ww/coworker.yaml (`ww options sync`), and everything else —
terminal commands, the dashboard, cron jobs, scripts — reads them from there
with `read_options()`.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import yaml

from . import config, places

CLOUD_LLM_VALUES = ("off", "deepseek", "gemini")
DEFAULTS = {"tracker_repo": "", "cloud_llm": "off"}
ENV_NAMES = {
    "tracker_repo": "CLAUDE_PLUGIN_OPTION_TRACKER_REPO",
    "cloud_llm": "CLAUDE_PLUGIN_OPTION_CLOUD_LLM",
}
#: Set by Claude Code for a plugin's hooks. With it, an option variable that is
#: missing means the option is unset, so the stored value goes back to its default.
PLUGIN_ROOT_ENV = "CLAUDE_PLUGIN_ROOT"
#: Set by Codex beside the name above. Codex has no plugin options, so a missing one says nothing there.
CODEX_ROOT_ENV = "PLUGIN_ROOT"
FIRST_SESSION_MARKER = "first-session-message.shown"

#: {folder} is the name of the folder in use.
FIRST_SESSION_MESSAGE = (
    "walter-worker is installed. It has two options; set them with {how}. "
    "tracker_repo: owner/repo of your GitHub tracker. It must be a private repository; "
    "without one the tracker stays in a local folder (~/{folder}/tracker/). "
    "cloud_llm: off (the default), deepseek or gemini. Turning it on sends session "
    "content to DeepSeek or Gemini whenever Haiku is unavailable. "
    "Memory works without a server; to run the Qdrant server instead, see: ww memory qdrant-steps."
)
HOW = "/plugin configure walter-worker@walter-worker"
HOW_IN_CODEX = ("ww config set, in a terminal: tracker.type github and tracker.project <owner/repo> for the first, "
                "llm.fallback <value> for the second")


@dataclass(frozen=True)
class Options:
    tracker_repo: str = DEFAULTS["tracker_repo"]
    cloud_llm: str = DEFAULTS["cloud_llm"]


def _clean(key: str, value: object) -> str:
    text = value.strip() if isinstance(value, str) else ""
    if key == "cloud_llm":
        text = text.lower()
        return text if text in CLOUD_LLM_VALUES else DEFAULTS["cloud_llm"]
    return text


def _load(path: Path) -> dict:
    """The file as a mapping; {} when it is missing. Raises on a file that is not YAML."""
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def read_options(config_path: Path | None = None) -> Options:
    """Both options from ~/.ww/coworker.yaml only.

    A missing file, section or value gives the default (`off`, empty); an
    unknown `cloud_llm` value counts as `off`.
    """
    path = config_path or config.GLOBAL_CONFIG
    try:
        section = _load(path).get("options")
    except (OSError, yaml.YAMLError):
        section = None
    if not isinstance(section, dict):
        section = {}
    return Options(**{key: _clean(key, section.get(key)) for key in DEFAULTS})


def _with_options(text: str, section: dict, key: str = "options") -> str:
    """`text` with its top-level `key:` block replaced by `section`, or appended.

    Works on the text so that the comments and layout of the rest of the file stay.
    """
    block = yaml.safe_dump({key: section}, default_flow_style=False,
                           sort_keys=False, allow_unicode=True)
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines)
                  if re.match(rf"{re.escape(key)}\s*:", line)), None)
    if start is None:
        sep = "" if not text or text.endswith("\n") else "\n"
        return text + sep + block
    end = start + 1
    while end < len(lines) and (not lines[end].strip() or lines[end][0] in " \t"):
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1  # blank lines before the next section stay
    return "".join(lines[:start]) + block + "".join(lines[end:])


def _write_atomic(path: Path, text: str) -> None:
    places.mkdir(path.parent)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if path.exists():
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def mirror_plugin_options(env: Mapping[str, str], config_path: Path | None = None) -> bool:
    """Copy the CLAUDE_PLUGIN_OPTION_* values in `env` into the `options:` section.

    Without those variables (a terminal, cron, opencode, Codex) nothing is written, so
    the stored values stay. Every other key of the file is kept. Returns whether
    the file was written; it is not written when nothing changed or when the
    file is not valid YAML.
    """
    as_plugin = PLUGIN_ROOT_ENV in env and CODEX_ROOT_ENV not in env
    given = {key: _clean(key, env[name]) if name in env else DEFAULTS[key]
             for key, name in ENV_NAMES.items() if name in env or as_plugin}
    if not given:
        return False
    return _update_section(config_path or config.GLOBAL_CONFIG, "options", given)


def set_opencode_enabled(enabled: bool, config_path: Path | None = None) -> bool:
    """Set `opencode.enabled` in ~/.ww/coworker.yaml (DSGN-G).

    The opencode/cursor script turns it on at install when opencode is present and
    off at uninstall: running that script is the user's choice. Returns whether the
    file was written.
    """
    return _update_section(config_path or config.GLOBAL_CONFIG, "opencode", {"enabled": enabled})


def _update_section(path: Path, key: str, given: dict) -> bool:
    """Merge `given` into the top-level `key:` section of `path`, keeping the rest of the file."""
    try:
        data = _load(path)
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
    except (OSError, yaml.YAMLError):
        return False  # never replace a file the user can still repair
    old = data.get(key) if isinstance(data.get(key), dict) else {}
    section = {**old, **given}
    if section == old:
        return False
    want = {**data, key: section}
    new = _with_options(text, section, key)
    try:
        same = yaml.safe_load(new) == want
    except yaml.YAMLError:
        same = False
    if not same:
        new = yaml.safe_dump(want, default_flow_style=False, sort_keys=False, allow_unicode=True)
    _write_atomic(path, new)
    return True


def first_session_message(env: Mapping[str, str], home_dir: Path | None = None) -> str | None:
    """The first-session message, once per machine, and only under the plugin.

    A marker file in our folder keeps it from showing again.
    """
    if PLUGIN_ROOT_ENV not in env and not any(name in env for name in ENV_NAMES.values()):
        return None
    marker = (home_dir or config.GLOBAL_DIR) / FIRST_SESSION_MARKER
    if marker.exists():
        return None
    places.mkdir(marker.parent)
    marker.touch()
    return FIRST_SESSION_MESSAGE.format(folder=places.folder().name, how=HOW_IN_CODEX if CODEX_ROOT_ENV in env else HOW)
