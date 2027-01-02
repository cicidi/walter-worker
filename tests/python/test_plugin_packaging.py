"""The Claude Code plugin packaging (install-and-uninstall IMPL-F, DSGN-A, DSGN-B, DSGN-C).

The marketplace and plugin manifests, the hooks the plugin registers, the
coworker and Python every hook runs, and the one JSON reply of the SessionStart
hook. `claude plugin validate .` is run by hand (it needs the claude CLI).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
HOOKS_DIR = REPO / "src" / "ww" / "analytics" / "hooks"
HOOKS_JSON = json.loads((REPO / "hooks" / "hooks.json").read_text())["hooks"]
PLUGIN = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text())
MARKETPLACE = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
IMPORTED = ["mattpocock-skills", "blader-humanizer", "op7418-humanizer-zh"]
ROOT_VAR = "${CLAUDE_PLUGIN_ROOT}"


def _commands():
    """(event, matcher, hook) for every command hook in hooks/hooks.json."""
    for event, groups in HOOKS_JSON.items():
        for group in groups:
            for hook in group["hooks"]:
                yield event, group.get("matcher", ""), hook


#: (event, command, matcher, timeout) of every hook the old setup/install.sh registered,
#: frozen when IMPL-K deleted it: the plugin must still do all of their work.
OLD_INSTALL_HOOKS = [
    ("UserPromptSubmit", "$HOME/.coworker/analytics/hooks/on-user-prompt.sh", "", None),
    ("UserPromptSubmit", "python3 $HOME/.coworker/analytics/hooks/on-correction.py", "", None),
    ("PreToolUse", "$HOME/.coworker/analytics/hooks/on-pre-tool.sh", "", None),
    ("PostToolUse", "$HOME/.coworker/analytics/hooks/on-post-tool.sh", "", None),
    ("Stop", "$HOME/.coworker/analytics/hooks/on-stop.sh", "", None),
    ("SessionEnd", "$HOME/.coworker/analytics/hooks/on-session-end.sh", "", None),
    ("SessionStart", "$HOME/.coworker/analytics/hooks/on-session-start.sh", "", None),
    ("Notification", "$HOME/.coworker/analytics/hooks/on-notification.sh",
     "idle_prompt|permission_prompt|elicitation_dialog|elicitation_url_dialog|agent_needs_input", 10),
]


def _plugin_paths(command: str) -> list[Path]:
    return [REPO / p for p in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\"\s]+)", command)]


# ── hooks/hooks.json ──────────────────────────────────────────────────────────


def test_every_hook_install_sh_registered_is_in_the_plugin():
    for event, command, matcher, timeout in OLD_INSTALL_HOOKS:
        script = command.split("/")[-1]
        if script == "on-session-start.sh":
            # Runs inside hooks/session-start.sh, after the installer.
            assert 'hooks/on-session-start.sh"' in (REPO / "hooks" / "session-start.sh").read_text()
            script = "hooks/session-start.sh"
        hits = [(m, h) for e, m, h in _commands() if e == event and h["command"].count(script)]
        assert hits, f"{event} {script} is not in hooks/hooks.json"
        (got_matcher, hook), = hits
        assert got_matcher == matcher
        if event != "SessionStart":  # its timeout is the installer's (next test)
            assert hook.get("timeout") == timeout


def test_session_start_runs_the_installer_hook_with_time_for_a_cold_build():
    # The other entries of SessionStart hand over the private files (walter-worker DSGN-R).
    (event, matcher, hook), = [c for c in _commands() if c[0] == "SessionStart" and "session-start.sh" in c[2]["command"]]
    assert matcher == ""  # every source; the installer itself builds only on startup
    assert _plugin_paths(hook["command"]) == [REPO / "hooks" / "session-start.sh"]
    assert hook["timeout"] >= 120


def test_no_hook_is_async_and_every_script_exists():
    for event, _, hook in _commands():
        assert hook["type"] == "command"
        assert not hook.get("async")
        paths = _plugin_paths(hook["command"])
        assert paths, f"{event}: {hook['command']} names no plugin file"
        for path in paths:
            assert path.is_file(), path
        # The path is quoted, so a plugin root with a space stays one word.
        assert f'"{ROOT_VAR}/' in hook["command"]


def test_hook_commands_run_the_coworker_python_or_a_script():
    for event, _, hook in _commands():
        command = hook["command"]
        if command.startswith("bash "):
            assert re.search(r'\.sh"( [a-z]+)?$', command), command  # a script, with the part it does
            continue
        # An inline Python step: ~/.coworker/bin/python, python3 only as the fallback,
        # and nothing at all while no coworker exists.
        assert 'PY="$HOME/.coworker/bin/python"; [ -x "$PY" ] || PY=python3;' in command
        assert '[ -x "$HOME/.coworker/bin/ww" ] || [ -x "$HOME/.coworker/bin/coworker" ] || exit 0;' in command
        assert not re.search(r"(^|[;&|]\s*)(python3|coworker)\s", command), command


# ── the hook scripts ──────────────────────────────────────────────────────────


def _code_lines(path: Path):
    for n, line in enumerate(path.read_text().splitlines(), 1):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            yield n, line


HOOK_SCRIPTS = sorted(HOOKS_DIR.glob("*.sh")) + [REPO / "hooks" / "session-start.sh"]


@pytest.mark.parametrize("script", HOOK_SCRIPTS, ids=lambda p: p.name)
def test_hook_scripts_call_no_bare_coworker_or_python3(script):
    for n, line in _code_lines(script):
        if line.startswith(("CW=", "PY=")):
            continue  # the fallback lines themselves
        assert not re.search(r"(^|[\s;&|({\[])python3\s", line), f"{script.name}:{n}: {line}"
        # A ww run as a command, not one named in text for the model.
        assert not re.search(r"(^|[;&|(']\s*|nohup\s+|then\s+)coworker\s", line), f"{script.name}:{n}: {line}"
        assert '["coworker", ' not in line, f"{script.name}:{n}: {line}"


def test_the_fallback_is_set_once_in_common_sh():
    """Only the coworker the plugin built is called, never another one on the PATH (IMPL-K)."""
    text = (HOOKS_DIR / "common.sh").read_text()
    assert 'CW=\nfor name in ww coworker; do\n  [[ -x "$OURS/bin/$name" ]] && { CW="$OURS/bin/$name"; break; }\ndone\n' in text
    assert "command -v coworker" not in text
    assert "command -v coworker" not in (REPO / "hooks" / "hooks.json").read_text()
    start = (REPO / "hooks" / "session-start.sh").read_text()
    assert 'CW=\nfor name in ww coworker; do\n  [[ -x "$ww_dir/bin/$name" ]] && { CW="$ww_dir/bin/$name"; break; }\ndone\n' in start
    assert "command -v coworker" not in start
    assert 'PY="$OURS/bin/python"; [[ -x "$PY" ]] || PY=python3' in text


@pytest.mark.parametrize("name", ["on-user-prompt.sh", "on-pre-tool.sh", "on-post-tool.sh",
                                  "on-stop.sh", "on-session-end.sh", "on-notification.sh"])
def test_hooks_other_than_session_start_stop_without_coworker(name):
    lines = [line for _, line in _code_lines(HOOKS_DIR / name)]
    i = lines.index('source "${0%/*}/common.sh"')
    assert lines[i + 1] == '[[ -n "$CW" ]] || exit 0'


def test_python_hooks_call_the_coworker_the_hook_found():
    gate = (HOOKS_DIR / "feature_gate.py").read_text()
    assert 'COWORKER = os.environ.get("CW") or "ww"' in gate
    assert '["coworker"' not in gate


def test_the_opencode_plugin_calls_only_the_built_coworker():
    """As common.sh: ~/.coworker/bin/ww, or coworker of an older build, when it is there, never one on the PATH."""
    plugin = REPO / ".opencode" / "coworker-analytics"
    end = (plugin / "session-end.ts").read_text()
    assert 'for (const name of ["ww", "coworker"])' in end and 'join(homedir(), ".coworker", "bin", name)' in end
    for name in ("index.ts", "session-end.ts"):
        for n, line in enumerate((plugin / name).read_text().splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            # A ww run as a command, in a shell string or a shell template.
            assert not re.search(r"""(^|[;&|'"`]\s*)coworker\s""", line), f"{name}:{n}: {line}"


# ── manifests ─────────────────────────────────────────────────────────────────


def test_plugin_has_no_version_so_each_commit_is_one():
    assert PLUGIN["name"] == "walter-worker"
    assert "version" not in PLUGIN
    assert all("version" not in entry for entry in MARKETPLACE["plugins"])


def test_plugin_options():
    config = PLUGIN["userConfig"]
    assert set(config) == {"tracker_repo", "cloud_llm"}
    tracker = config["tracker_repo"]
    assert tracker["type"] == "string" and tracker["default"] == "" and not tracker.get("required")
    assert "private" in tracker["description"] and "owner/repo" in tracker["description"]
    cloud = config["cloud_llm"]
    assert cloud["type"] == "string" and cloud["default"] == "off"
    assert cloud["options"] == ["off", "deepseek", "gemini"]
    assert "sends session content" in cloud["description"] and "Haiku" in cloud["description"]
    from ww.options import CLOUD_LLM_VALUES, DEFAULTS
    assert tuple(cloud["options"]) == CLOUD_LLM_VALUES
    assert {k: v["default"] for k, v in config.items()} == DEFAULTS


def test_marketplace_lists_the_plugins():
    assert MARKETPLACE["name"] == "walter-worker"
    assert MARKETPLACE["owner"]["name"]
    entries = {p["name"]: p for p in MARKETPLACE["plugins"]}
    assert list(entries) == ["walter-worker", "the-super-lab", "mattpocock-skills",
                             "blader-humanizer", "op7418-humanizer-zh", "the-super-lab-personal"]
    assert entries["walter-worker"]["source"] == "./"
    assert entries["the-super-lab"]["skills"] == ["./skills/"]
    assert entries["the-super-lab-personal"]["source"]["path"] == "personal-skills"


def test_a_package_of_one_folder_is_rooted_at_that_folder():
    """A plugin rooted at the repository root always gets its skills/ folder too
    (the-super-lab skill-factory DSGN-BH), so imported and personal skills are
    each rooted at their own folder. The imported ones share it, one plugin for
    each source repository, so each names its skills and none is in two (ARD-AM)."""
    entries = {p["name"]: p for p in MARKETPLACE["plugins"]}
    for name, folder in ((*((n, "import-skills") for n in IMPORTED),
                          ("the-super-lab-personal", "personal-skills"))):
        assert entries[name]["source"]["source"] == "git-subdir"
        assert entries[name]["source"]["path"] == folder
    assert entries["the-super-lab-personal"]["skills"] == ["./"]
    imported = [skill for name in IMPORTED for skill in entries[name]["skills"]]
    assert "./" not in imported and len(imported) == len(set(imported))


def test_the_super_lab_and_its_imported_skills_are_dependencies():
    # the-super-lab's skills call the imported ones (wayfinder, implement).
    assert PLUGIN["dependencies"] == ["the-super-lab", *IMPORTED]
    assert not any("personal" in str(d) for d in PLUGIN["dependencies"])


def test_plugin_skills_are_the_skills_folder():
    assert "skills" not in PLUGIN  # the default skills/ folder
    assert all((d / "SKILL.md").is_file() for d in (REPO / "skills").iterdir() if d.is_dir())


# ── the SessionStart reply ────────────────────────────────────────────────────


def _plugin_copy(tmp_path: Path, installer_output: str) -> Path:
    """The plugin's session-start files, with an installer that prints `installer_output`."""
    root = tmp_path / "plugin"
    (root / "hooks").mkdir(parents=True)
    shutil.copy(REPO / "hooks" / "session-start.sh", root / "hooks")
    shutil.copytree(HOOKS_DIR, root / "src" / "ww" / "analytics" / "hooks")
    for module in ("places.py", "project_files.py"):  # the hooks load both by their path
        shutil.copy(REPO / "src" / "ww" / module, root / "src" / "ww")
    (root / "setup").mkdir()
    (root / "setup" / "coworker-installer.sh").write_text(
        f'cat > "{tmp_path}/installer-stdin"\n'
        f'printf "%s\\n" "$*" > "{tmp_path}/installer-args"\n'
        f"printf '%s' '{installer_output}'\n"
    )
    return root


def _home(tmp_path: Path, with_coworker: bool) -> Path:
    home = tmp_path / "home"
    (home / "project" / "demo").mkdir(parents=True)
    if with_coworker:
        bin_dir = home / ".ww" / "bin"
        bin_dir.mkdir(parents=True)
        (home / ".ww" / ".walter-worker").touch()
        # The real coworker of this checkout stands in for the built one.
        os.symlink(Path(sys.executable).parent / "coworker", bin_dir / "coworker")
        os.symlink(sys.executable, bin_dir / "python")
    return home


def _session_start(root: Path, home: Path, extra_env=None):
    payload = json.dumps({"session_id": "s1", "cwd": str(home / "project" / "demo"), "source": "startup"})
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "CLAUDE_PLUGIN_ROOT": str(root), **(extra_env or {})}
    return subprocess.run(["bash", str(root / "hooks" / "session-start.sh")], input=payload,
                          capture_output=True, text=True, env=env, timeout=60)


@pytest.mark.skipif(not (Path(sys.executable).parent / "coworker").exists(),
                    reason="needs the coworker of an installed checkout")
def test_session_start_prints_one_json_with_the_installer_and_option_messages(tmp_path):
    """TST-S on the hook output: installer message first, then the first-session message."""
    root = _plugin_copy(tmp_path, '{"status": "built", "message": "coworker was built."}')
    home = _home(tmp_path, with_coworker=True)
    # A catalog project, so the model is told things too (DSGN-L).
    (home / ".ww" / "project.yaml").write_text(f"projects:\n- name: demo\n  local_path: {home / 'project' / 'demo'}\n")
    env = {"CLAUDE_PLUGIN_OPTION_TRACKER_REPO": "me/tracker", "CLAUDE_PLUGIN_OPTION_CLOUD_LLM": "off"}
    r = _session_start(root, home, env)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)  # exactly one JSON object, nothing around it
    lines = out["systemMessage"].split("\n")
    assert lines[0] == "coworker was built."
    assert "/plugin configure walter-worker@walter-worker" in lines[1]
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "Session s1" in out["hookSpecificOutput"]["additionalContext"]
    # The installer got the payload, and the options reached coworker.yaml.
    assert '"source": "startup"' in (tmp_path / "installer-stdin").read_text()
    assert (tmp_path / "installer-args").read_text().strip() == "plugin"
    assert "me/tracker" in (home / ".ww" / "coworker.yaml").read_text()

    # The second session: no installer output and no first-session message.
    (root / "setup" / "coworker-installer.sh").write_text("cat >/dev/null\n")
    again = json.loads(_session_start(root, home, env).stdout)
    assert "systemMessage" not in again
    assert "Session s1" in again["hookSpecificOutput"]["additionalContext"]

    # Outside the catalog the model is told nothing (DSGN-L).
    (home / ".ww" / "project.yaml").unlink()
    assert "additionalContext" not in json.loads(_session_start(root, home, env).stdout)["hookSpecificOutput"]


def test_session_start_without_coworker_shows_only_the_installer_message(tmp_path):
    message = "walter-worker needs uv to build coworker. Install it with: curl -LsSf https://astral.sh/uv/install.sh | sh - then \\\"start\\\" again."
    root = _plugin_copy(tmp_path, '{"status": "no-uv", "message": "' + message + '"}')
    home = _home(tmp_path, with_coworker=False)
    r = _session_start(root, home)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"systemMessage": json.loads('"' + message + '"')}
    assert not (home / ".ww" / "analytics").exists()  # nothing else ran


def test_session_start_without_coworker_or_message_prints_nothing(tmp_path):
    root = _plugin_copy(tmp_path, "")
    r = _session_start(root, _home(tmp_path, with_coworker=False))
    assert r.returncode == 0 and r.stdout == ""


@pytest.fixture(params=["old", "new", "link"])
def machine(request, tmp_path):
    """A home folder with a build in the old folder only, in the new one only, or in the new one with its link."""
    home = tmp_path / "home"
    own = home / (".coworker" if request.param == "old" else ".ww")
    (own / "bin").mkdir(parents=True)
    if request.param != "old":
        (own / ".walter-worker").touch()
    if request.param == "link":
        (home / ".coworker").symlink_to(".ww")
    (own / "bin" / "ww").write_text("#!/bin/sh\n")  # a build too old to know `migrate check`
    (own / "bin" / "ww").chmod(0o755)
    return home, own


def test_session_start_finds_the_old_install_in_each_layout(tmp_path, machine):
    home, own = machine
    root, flag = _plugin_copy(tmp_path, ""), own / "old-install-present"
    (own / "install-manifest.json").write_text("{}")
    assert "the old install" in json.loads(_session_start(root, home).stdout)["systemMessage"] and flag.is_file()
    (own / "install-manifest.json").unlink()
    r = _session_start(root, home)
    assert (r.stderr, flag.exists()) == ("", False) and (own / "analytics/sessions/s1").is_dir()
    # The old install wrote its hooks into settings.json under the old name, and they keep it after a move.
    (home / ".claude").mkdir()
    (home / ".claude/settings.json").write_text(json.dumps({"hooks": OLD_INSTALL_HOOKS[0][1]}))
    assert "the old install" in json.loads(_session_start(root, home).stdout)["systemMessage"] and flag.is_file()


@pytest.mark.parametrize("machine", ["old", "link"], indirect=True)
def test_the_inline_step_of_hooks_json_works_by_the_link(machine):
    home, own = machine
    [command] = [hook["command"] for _, _, hook in _commands() if "on-correction.py" in hook["command"]]

    def run():
        return subprocess.run(["sh", "-c", command], input='{"prompt": "you should have asked"}', capture_output=True, text=True,
                              env={"HOME": str(home), "PATH": "/usr/bin:/bin", "CLAUDE_PLUGIN_ROOT": str(REPO)})

    (own / "old-install-present").touch()
    assert run().returncode == 0 and not (own / "analytics").exists()
    (own / "old-install-present").unlink()
    r = run()
    assert (r.returncode, r.stderr) == (0, "") and list((own / "analytics/traces").iterdir())


def test_the_dashboard_starts_in_an_install_without_the_memory_extra():
    """The base install has no openai (it comes with the [memory] extra); only the cloud model needs it."""
    asked = subprocess.run(
        [sys.executable, "-c", "import sys; sys.modules['openai'] = None; import ww.dashboard.app"],
        capture_output=True, text=True)
    assert asked.returncode == 0, asked.stderr[-400:]


def test_the_other_repository_is_fetched_over_https():
    """`owner/repo` is cloned over SSH, which a machine without a key for GitHub cannot."""
    for plugin in MARKETPLACE["plugins"]:
        if isinstance(plugin["source"], dict):
            assert plugin["source"]["url"].startswith("https://github.com/"), plugin["name"]


# ── Codex ─────────────────────────────────────────────────────────────────────


def test_codex_gets_the_hooks_of_claude_code_and_the_two_only_it_has():
    ours = json.loads((REPO / ".codex-plugin" / "plugin.json").read_text())
    assert ours["name"] == PLUGIN["name"]
    assert ours["hooks"] == ["./hooks/hooks.json", "./hooks/codex.json"]
    more = json.loads((REPO / "hooks" / "codex.json").read_text())["hooks"]
    assert set(more) == {"PermissionRequest", "Interrupt"} and not set(more) & set(HOOKS_JSON)
    interrupt = more["Interrupt"][0]["hooks"][0]
    assert 0 < interrupt["timeout"] <= 3
    assert "on-interrupt.sh" in interrupt["command"]
    for (group,) in more.values():
        (hook,) = group["hooks"]
        (script,) = _plugin_paths(hook["command"])
        assert script.is_file()
