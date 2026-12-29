"""autoworker/engine.py — the agent spawn, which had no test at all.

The auto-worker's whole value is taking real action, so a spawn that quietly
does not spawn is the worst failure this module can have. Both of the ones
below were found by checking the argv against the installed `claude` CLI
rather than reading the code.
"""
from __future__ import annotations

import pytest
from click.testing import CliRunner

from ww.autoworker import engine
from ww.cli import main


class TestSpawnAgentInvocation:
    def test_uses_the_headless_print_invocation(self, monkeypatch):
        seen = {}

        class _R:
            returncode = 0
            stdout = '{"result": "ok", "tool_calls": 3}'
            stderr = ""

        def fake_run(argv, **kw):
            seen["argv"] = argv
            seen["kw"] = kw
            return _R()

        monkeypatch.setattr("ww.autoworker.engine.subprocess.run", fake_run)
        engine._spawn_agent("do the thing", work_dir="/tmp/x", timeout_sec=42, add_dir="/tmp/state")

        argv = seen["argv"]
        assert argv[argv.index("--add-dir") + 1] == "/tmp/state"
        assert argv[0] == "claude"
        assert "-p" in argv or "--print" in argv
        # `agent` is not a subcommand and neither of these is a flag: the old
        # argv could never have run.
        assert "agent" not in argv
        assert "--work-dir" not in argv
        assert "--timeout" not in argv
        # Both belong to subprocess, not to claude's argv.
        assert seen["kw"].get("cwd") == "/tmp/x"
        assert seen["kw"].get("timeout") == 42 + 30


class TestToolessFallbackIsNotSuccess:
    """The fallback answered a plain LLM chat and reported success.

    No agent runs, no tool is called, nothing is investigated or fixed — but
    the loop would read `success: True` and count the round as progress. A
    degraded auto-worker is not an auto-worker, and the caller has to be able
    to tell the difference.
    """

    @pytest.fixture
    def no_cli(self, monkeypatch):
        """A machine with no `claude` on PATH.

        LLMClient is stubbed too: the fallback under test calls it, and an
        unstubbed run reaches the real provider — the first version of this
        test did exactly that and got "Hi! Did you mean to type something
        else?" back from a paid API as the agent's output.
        """
        def _raise(argv, **kw):
            raise FileNotFoundError("claude")

        class _LLM:
            def chat(self, *a, **k):
                raise AssertionError("the fallback must not call the LLM at all")

        monkeypatch.setattr("ww.autoworker.engine.subprocess.run", _raise)
        monkeypatch.setattr("ww.memory.llm.LLMClient", _LLM)

    def test_missing_cli_does_not_report_success(self, no_cli):
        result = engine._spawn_agent("do the thing")

        assert result["success"] is False
        assert result["tool_calls"] == 0
        assert result["output"], "a failed spawn must say why"

    def test_the_reason_names_the_missing_cli(self, no_cli):
        assert "claude" in engine._spawn_agent("t")["output"].lower()


class TestFailureReason:
    """`claude --output-format json` writes why it failed to stdout and leaves stderr empty."""

    @pytest.mark.parametrize("code", [1, 0])
    def test_an_error_result_is_a_failure_with_its_reason(self, monkeypatch, code):
        class _R:
            returncode = code
            stdout = '{"type": "result", "is_error": true, "result": "Not logged in"}'
            stderr = ""

        monkeypatch.setattr(engine.subprocess, "run", lambda argv, **kw: _R())
        result = engine._spawn_agent("t")
        assert result["success"] is False
        assert result["output"] == "Not logged in"


class TestLoop:
    """The whole command, with the agent replaced (TST-A, TST-B, TST-D, TST-G)."""

    @pytest.fixture
    def loop(self, monkeypatch, tmp_path):
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        monkeypatch.chdir(tmp_path)
        clock = [1_000_000.0]
        monkeypatch.setattr(engine.time, "time", lambda: clock[0])
        monkeypatch.setattr(engine.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))

        def go(*answers, args=("--loop",)):
            """Runs the command; each answer is one round, and the last one takes the rest of the time."""
            left = list(answers)

            def spawn(prompt, **kw):
                go.calls.append((prompt, kw))
                ok, output = left.pop(0)
                if not left:
                    clock[0] += 13 * 3600
                return {"success": ok, "output": output, "tool_calls": 0}

            monkeypatch.setattr(engine, "_spawn_agent", spawn)
            result = CliRunner().invoke(main, ["run", *args])
            files = sorted((tmp_path / "home/.ww/autoworker").glob("*/auto-worker-*-state.md"))
            return result, [f.read_text() for f in files]

        go.calls = []
        return go

    def test_nothing_is_written_into_the_project(self, loop, monkeypatch, tmp_path):
        project = tmp_path / "work" / "api"
        project.mkdir(parents=True)
        monkeypatch.chdir(project)
        _, [state] = loop((True, "all fine"))
        assert "all fine" in state
        assert list(project.iterdir()) == []

    def test_two_projects_with_one_folder_name_have_a_file_each(self, loop, monkeypatch, tmp_path):
        for owner in ("a", "b"):
            (tmp_path / owner / "api").mkdir(parents=True)
            monkeypatch.chdir(tmp_path / owner / "api")
            _, files = loop((True, f"report of {owner}"))
        assert len(files) == 2
        assert "report of b" not in files[0] and "report of a" not in files[1]

    def test_the_agent_is_told_where_the_file_is_and_may_read_it(self, loop, tmp_path):
        loop((True, "one"), (True, "two"))
        [path] = (tmp_path / "home/.ww/autoworker").glob("*/*.md")
        assert str(path.parent) in loop.calls[0][0] and str(path) in loop.calls[1][0]
        assert [kw["add_dir"] for _, kw in loop.calls] == [path.parent] * 2

    def test_the_file_has_the_date_of_this_machine(self, loop, monkeypatch, tmp_path):
        from datetime import datetime

        class Evening(datetime):
            """Still the 1st here, the 2nd in UTC."""

            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 1, 2 if tz else 1, 3 if tz else 19, tzinfo=tz)

        monkeypatch.setattr(engine, "datetime", Evening)
        loop((True, "ok"))
        [path] = (tmp_path / "home/.ww/autoworker").glob("*/*.md")
        assert path.name == "auto-worker-2026-01-01-state.md"
        assert "Date: 2026-01-01" in loop.calls[0][0]

    def test_without_loop_nothing_happens(self, loop):
        result, files = loop(args=())
        assert result.exit_code == 0 and not files

    def test_a_failed_round_is_recorded_and_all_failed_exits_non_zero(self, loop):
        result, [state] = loop((False, "Not logged in"), (False, "Not logged in"))
        assert result.exit_code == 1
        assert "Not logged in" in result.output
        assert "## Round 1 failed" in state and "## Round 2 failed" in state and "Not logged in" in state
        assert "**Failed:** 2" in state

    def test_one_good_round_is_enough_to_exit_zero(self, loop):
        result, [state] = loop((False, "timed out"), (True, "all fine"))
        assert result.exit_code == 0, result.output
        assert "1 failed" in result.output
        assert "timed out" in state and "all fine" in state

    def test_no_time_at_all_is_no_failure(self, loop):
        result, _ = loop(args=("--loop", "--max-hours", "0"))
        assert result.exit_code == 0

    def test_a_second_run_on_the_same_day_keeps_its_reports(self, loop):
        loop((True, "first report"))
        _, [state] = loop((True, "second report"))
        assert "first report" in state and "second report" in state
        assert state.count("**Status:** completed") == 2

    def test_what_the_agent_wrote_is_not_changed(self, loop):
        _, [state] = loop((True, "item 3 is **Status:** in_progress"))
        assert "item 3 is **Status:** in_progress" in state
        assert state.count("in_progress") == 1

    def test_a_run_over_midnight_stays_in_one_file(self, loop, monkeypatch):
        from datetime import datetime, timedelta, timezone

        class Later(datetime):
            day = 0

            @classmethod
            def now(cls, tz=None):
                cls.day += 1
                return datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=cls.day)

        monkeypatch.setattr(engine, "datetime", Later)
        _, files = loop((True, "before"), (True, "after"))
        assert len(files) == 1 and "before" in files[0] and "after" in files[0]

    def test_the_loop_stops_at_its_round_cap(self, loop):
        result, [state] = loop(*[(True, "ok")] * 60)
        assert result.exit_code == 0 and "**Rounds:** 50" in state
