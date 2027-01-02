"""One executable selection per section of the install/uninstall compatibility plan.

Run from the repository root, for example python tests/compatibility/test_plan.py footer.
This file also guards the mapping. In .github/workflows/ci.yml these suites run in several jobs: tests/compatibility in
`compatibility`, the other Python tests in `test`, tests/browser in `browser`, and the .bats files in `bats`. Only
`compatibility` has tmux, bun and Chromium, so test_clients_together.py runs there and skips in `test`. Here, as in those
jobs, the browser tests and the clients together fail without what they need; other tests can skip, and -ra says why.
"""
from pathlib import Path
import argparse
import os
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "docs/features/install-and-uninstall/test-plan/install-and-uninstall-test-plan-compatibility.md"


def python_tests(names):
    return [f"tests/python/test_{name}.py" for name in names.split()]


CASES = {
    "install": python_tests("installer setup cli_check migrate purge opencode_cursor_script plugin_packaging") + ["tests/setup"],
    "context": python_tests("claude_adapter codex_sync adapter_sync_safety feature_gate feature_worktree features_manager rules handoff"),
    "hooks": ["tests/hooks", "tests/analytics/test_hooks.py"] + python_tests("ask_check ask_tool_call") + ["tests/analytics/test_notification_hook.py"],
    "footer": ["tests/compatibility/test_footer.py"] + python_tests("draw_status status_line branch_state"),
    "analytics": python_tests("analytics_normalize codex_sessions auto_import import_data cli_import_health"),
    "web": ["tests/browser"] + python_tests("dashboard_v2 live_answers live_answers_codex live_opencode live_tabs"),
    "terminal": ["tests/tui"],
    "history": ["tests/memory"] + python_tests("session_search handoff lead_watch team_show live_teams memory_answers"),
    "skills": python_tests("skill_factory_integration skill_import skill_flow skill_versions opencode_adapter codex_sync"),
    "concurrency": ["tests/compatibility/test_concurrency.py", "tests/compatibility/test_clients_together.py"],
}


def test_all_sections_have_runnable_tests():
    spec = PLAN.read_text(encoding="utf-8")
    rows = spec.split("## 功能清单\n")[1].split("\n#")[0].strip().splitlines()[2:]
    assert [row.split("|")[1].strip(" `") for row in rows] == list(CASES)
    for files in CASES.values():
        assert files
        for name in files:
            path = ROOT / name
            if path.is_dir():
                assert list(path.glob("test_*.py")) or list(path.glob("*.bats"))
            else:
                assert re.search(r"def test_", path.read_text(encoding="utf-8")), name
    for key in ("TST-N", "TST-O", "TST-P"):
        assert f"**{key}**" in spec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("section", choices=["all", *CASES], default="all", nargs="?")
    args = parser.parse_args()
    test_all_sections_have_runnable_tests()
    paths = sorted({p for k, files in CASES.items() if args.section in (k, "all") for p in files})
    commands = []
    for directory in ("tests/setup", "tests/hooks"):
        if directory in paths:
            paths.remove(directory)
            commands.append(["bats", directory])
    commands.append([sys.executable, "-m", "pytest", "-ra", *paths])
    env = dict(os.environ, WW_BROWSER_TESTS="required", WW_TEST_CLIENTS="required", TERM="xterm-256color", COLORTERM="truecolor")
    env.pop("NO_COLOR", None)
    failed = False
    for command in commands:
        print("+", *command, flush=True)
        try:
            result = subprocess.run(command, cwd=ROOT, env=env)
            failed |= result.returncode != 0
        except FileNotFoundError as error:
            print("Blocked:", error, file=sys.stderr)
            failed = True
    return int(failed)


def test_native_gate_rejects_missing_or_mismatched_evidence():
    from native import REQUIRED, HOSTS, check
    assert set(REQUIRED) == set(CASES)
    expected = {f"{group}.{key}": [key] for group, names in REQUIRED.items() for key in names.split()}
    hosts = {h: dict(version="fixture", revision="test", **{k: {"value": v, "source": "fixture"} for k, v in expected.items()}) for h in HOSTS}
    example = dict(revision="test", expected=expected, observations=hosts)
    assert not check(example)
    del hosts["cursor-agent"]["skills.execute"]
    hosts["codex"]["hooks.duplicate"]["value"] = ["duplicate", "duplicate"]
    hosts["opencode"]["terminal.answer"]["source"] = ""
    hosts["claude-code"]["analytics.cost"]["value"] = 0
    expected["analytics.cost"] = None
    problems = check(example)
    assert "BLOCKED cursor-agent skills.execute" in problems
    assert "BLOCKED opencode terminal.answer" in problems
    assert "FAIL codex hooks.duplicate" in problems
    assert "FAIL claude-code analytics.cost" in problems


def test_terminal_capture_uses_an_isolated_codex_when_supported(monkeypatch):
    import terminals

    env = {"HOME": "/fixture"}
    monkeypatch.setattr(terminals.shutil, "which", lambda client: f"/bin/{client}")

    def help_text(command, **kwargs):
        assert command == ["/bin/codex", "--help"]
        assert kwargs["env"] == env
        return "  --no-daemon  Run without the shared background server"

    monkeypatch.setattr(terminals.subprocess, "check_output", help_text)
    assert terminals.client_command("codex", env) == ["/bin/codex", "--no-daemon"]
    assert terminals.client_command("claude", env) == ["/bin/claude"]
    monkeypatch.setattr(terminals.subprocess, "check_output", lambda *a, **kw: "Usage: codex")
    assert terminals.client_command("codex", env) == ["/bin/codex"]


if __name__ == "__main__":
    sys.exit(main())
