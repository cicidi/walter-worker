"""`coworker check`: each check tells the truth about the folder it is given."""
import http.server
import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone

import pytest
from click.testing import CliRunner

from coworker import cli_check as cc
from coworker.cli import main


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ── dashboard ────────────────────────────────────────────────────────────────


@pytest.fixture
def server_401():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(401)
            self.end_headers()

        def log_message(self, *args):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()


def _unit(home, port, dropin_port=None):
    unit = home / ".config" / "systemd" / "user" / "coworker-dashboard.service"
    _write(unit, f"[Service]\nExecStart=%h/.local/bin/coworker analytics dashboard --port {port}\n")
    if dropin_port:
        _write(unit.parent / (unit.name + ".d") / "public.conf",
               f"[Service]\nExecStart=\nExecStart=coworker analytics dashboard --host 0.0.0.0 --port {dropin_port}\n")


def test_dashboard_is_skipped_without_a_unit(tmp_path):
    assert cc.check_dashboard(tmp_path) is None


def test_dashboard_that_asks_for_a_password_is_up(tmp_path, server_401):
    _unit(tmp_path, server_401)
    ok, detail = cc.check_dashboard(tmp_path)
    assert ok and str(server_401) in detail


def test_dashboard_port_comes_from_the_drop_in(tmp_path, server_401):
    """The old scripts asked a fixed port the dashboard had left."""
    _unit(tmp_path, 1, dropin_port=server_401)
    assert cc.dashboard_port(tmp_path) == server_401
    assert cc.check_dashboard(tmp_path)[0]


def test_dashboard_that_does_not_answer_is_down(tmp_path):
    _unit(tmp_path, 1)
    ok, detail = cc.check_dashboard(tmp_path)
    assert not ok and "port 1" in detail


# ── hooks ────────────────────────────────────────────────────────────────────


def _settings(home, commands):
    _write(home / ".claude" / "settings.json", json.dumps(
        {"hooks": {"Stop": [{"matcher": "", "hooks": [{"type": "command", "command": c} for c in commands]}]}}))


def test_hooks_pass_when_every_listed_file_exists(tmp_path):
    hook = _write(tmp_path / ".coworker" / "analytics" / "hooks" / "on-stop.sh", "#!/bin/sh\n")
    _settings(tmp_path, [str(hook), f"python3 {hook}", "echo not-ours"])
    assert cc.check_hooks(tmp_path)[0]


def test_hooks_fail_when_a_listed_file_is_gone(tmp_path):
    _settings(tmp_path, [str(tmp_path / ".coworker" / "analytics" / "hooks" / "on-stop.sh")])
    ok, detail = cc.check_hooks(tmp_path)
    assert not ok and "on-stop.sh" in detail


def test_hooks_fail_when_an_installed_machine_lists_none(tmp_path):
    """An empty list is what a wiped settings.json looks like."""
    _write(tmp_path / ".coworker" / "install-manifest.json", "{}")
    _settings(tmp_path, ["echo not-ours"])
    assert cc.check_hooks(tmp_path)[0] is False


def test_hooks_are_skipped_on_a_machine_that_never_installed(tmp_path):
    _settings(tmp_path, ["echo not-ours"])
    assert cc.check_hooks(tmp_path) is None


# ── session data ─────────────────────────────────────────────────────────────


def _db(home, stored_epoch, monkeypatch):
    db = home / ".coworker" / "analytics" / "analytics.db"
    db.parent.mkdir(parents=True)
    con = sqlite3.connect(db)
    con.execute("create table messages (ts text)")
    ts = datetime.fromtimestamp(stored_epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    con.execute("insert into messages values (?)", (ts,))
    con.commit()
    con.close()
    monkeypatch.delenv("COWORKER_ANALYTICS_DB", raising=False)


def _transcript(home, replied, finished=True, entrypoint="cli", touched=None):
    at = datetime.fromtimestamp(replied, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    lines = [{"type": "assistant", "timestamp": at, "entrypoint": entrypoint, "message": {"content": [{"type": "text", "text": "Done."}]}}]
    if finished:
        lines.append({"type": "system", "subtype": "turn_duration", "timestamp": at, "entrypoint": entrypoint})
    t = _write(home / ".claude" / "projects" / "p" / "s.jsonl", "".join(json.dumps(line, separators=(",", ":")) + "\n" for line in lines))
    os.utime(t, (touched or time.time(),) * 2)


def test_session_data_is_skipped_without_transcripts(tmp_path):
    assert cc.check_session_data(tmp_path) is None


def test_session_data_passes_after_days_without_a_session(tmp_path, monkeypatch):
    """A day off is not a failure: both sides are equally old."""
    week_ago = time.time() - 7 * 86400
    _transcript(tmp_path, week_ago)
    _db(tmp_path, week_ago, monkeypatch)
    assert cc.check_session_data(tmp_path)[0]


def test_session_data_passes_when_nothing_was_finished_since(tmp_path, monkeypatch):
    """Every failure of December was false: a session opened after a break, a reply still running, a script without hooks."""
    now = time.time()
    _db(tmp_path, now - 9 * 3600, monkeypatch)
    for case in ({"replied": now - 9 * 3600 - 1}, {"replied": now - 5 * 3600, "finished": False},
                 {"replied": now - 5 * 3600, "entrypoint": "sdk-cli"}, {"replied": now - 60}):
        _transcript(tmp_path, **case)
        assert cc.check_session_data(tmp_path)[0], case


def test_session_data_fails_when_a_finished_reply_is_not_stored(tmp_path, monkeypatch):
    now = time.time()
    _transcript(tmp_path, now - 5 * 3600)
    _db(tmp_path, now - 9 * 3600, monkeypatch)
    ok, detail = cc.check_session_data(tmp_path)
    assert not ok and "5 hours" in detail


def test_session_data_fails_without_a_database(tmp_path, monkeypatch):
    monkeypatch.delenv("COWORKER_ANALYTICS_DB", raising=False)
    _transcript(tmp_path, time.time())
    assert cc.check_session_data(tmp_path)[0] is False


# ── ~/.claude.json ───────────────────────────────────────────────────────────


def test_claude_state_fails_when_only_mcp_servers_are_left(tmp_path):
    """What `coworker sync` left behind from July to December 2026."""
    _write(tmp_path / ".claude.json", json.dumps({"mcpServers": {"a": {}}}))
    assert cc.check_claude_state(tmp_path)[0] is False


def test_claude_state_passes_with_claude_codes_own_keys(tmp_path):
    _write(tmp_path / ".claude.json", json.dumps({"mcpServers": {}, "projects": {}, "numStartups": 3}))
    assert cc.check_claude_state(tmp_path)[0]


def test_claude_state_fails_on_a_file_that_does_not_parse(tmp_path, monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    _write(tmp_path / ".claude.json", "{ half")
    assert cc.check_claude_state(tmp_path)[0] is False


def test_claude_state_is_skipped_without_the_file(tmp_path):
    assert cc.check_claude_state(tmp_path) is None


# ── the command ──────────────────────────────────────────────────────────────


def test_check_writes_the_result_and_exits_1_on_a_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(cc.Path, "home", lambda: tmp_path)
    _write(tmp_path / ".claude.json", json.dumps({"mcpServers": {}}))

    result = CliRunner().invoke(main, ["check"])

    assert result.exit_code == 1
    assert "FAILED claude state" in result.output
    saved = json.loads((tmp_path / ".coworker" / "status" / "harness-check.json").read_text())
    assert saved["ok"] is False
    assert [c["name"] for c in saved["checks"]] == ["claude state"]
    assert abs(saved["ts"] - time.time()) < 60
    assert abs(saved["awake"] - time.monotonic()) < 60  # the hook's clock for a machine that slept


def test_check_exits_0_when_nothing_applies_or_all_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(cc.Path, "home", lambda: tmp_path)
    result = CliRunner().invoke(main, ["check"])
    assert result.exit_code == 0


def test_test_run_records_counts_and_never_the_output(tmp_path, monkeypatch):
    outputs = iter([(0, "abc1234\n"), (0, "All checks passed!\n"),
                    (1, "FAILED tests/x.py::t - secret=hunter2\n1 failed, 9 passed, 2 skipped in 3.2s\n")])
    monkeypatch.setattr(cc, "_run", lambda cmd, repo, timeout: next(outputs))
    monkeypatch.setattr(cc, "_python_for", lambda repo: (["py"], ["py"]))

    result = cc.run_tests(tmp_path)

    assert (result["ok"], result["commit"], result["ruff_ok"]) == (False, "abc1234", True)
    assert (result["failed"], result["passed"], result["skipped"]) == (1, 9, 2)
    assert "hunter2" not in json.dumps(result)


def test_test_run_finds_the_summary_before_what_uv_prints_after_it(tmp_path, monkeypatch):
    outputs = iter([(0, "abc1234\n"), (0, ""),
                    (0, "....\n1959 passed, 90 skipped, 1 xfailed in 31.96s\nInstalled 34 packages in 36ms\n")])
    monkeypatch.setattr(cc, "_run", lambda cmd, repo, timeout: next(outputs))
    monkeypatch.setattr(cc, "_python_for", lambda repo: (["uv"], ["uv"]))

    result = cc.run_tests(tmp_path)

    assert result["ok"] is True and (result["passed"], result["skipped"]) == (1959, 90)
    assert result["detail"] == "1959 passed, 90 skipped"


def test_test_run_that_times_out_is_a_failure(tmp_path, monkeypatch):
    outputs = iter([(0, "abc1234\n"), (0, ""), (-1, "")])
    monkeypatch.setattr(cc, "_run", lambda cmd, repo, timeout: next(outputs))
    monkeypatch.setattr(cc, "_python_for", lambda repo: (["py"], ["py"]))
    result = cc.run_tests(tmp_path)
    assert result["ok"] is False and "timed out" in result["detail"]


# An installed package has no test suite and no pytest: the checkout is named by a
# setting, and uv starts its tools (install-and-uninstall ARD-Y).

def _installed_package(tmp_path, monkeypatch):
    """coworker as an installed package: its folder has no tests beside it."""
    site = tmp_path / "lib" / "site-packages" / "coworker"
    site.mkdir(parents=True)
    monkeypatch.setattr(cc, "__file__", str(site / "cli_check.py"))
    monkeypatch.setattr(cc.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("COWORKER_CONFIG", str(tmp_path / "walter-worker.json"))


def test_an_installed_package_tests_the_checkout_the_setting_names(tmp_path, monkeypatch):
    _installed_package(tmp_path, monkeypatch)
    checkout = tmp_path / "src-checkout"
    (checkout / "tests").mkdir(parents=True)
    _write(tmp_path / "walter-worker.json", json.dumps({"check": {"tests_checkout": str(checkout)}}))
    seen = []
    monkeypatch.setattr(cc, "run_tests", lambda repo: seen.append(repo) or {
        **cc._stamp(), "ok": True, "commit": "abc1234", "detail": "9 passed"})

    result = CliRunner().invoke(main, ["check", "--tests"])

    assert result.exit_code == 0, result.output
    assert seen == [checkout]
    assert json.loads((tmp_path / ".coworker" / "status" / "harness-tests.json").read_text())["ok"] is True


def test_an_installed_package_without_the_setting_says_how_to_name_a_checkout(tmp_path, monkeypatch):
    _installed_package(tmp_path, monkeypatch)

    result = CliRunner().invoke(main, ["check", "--tests"])

    assert result.exit_code == 1
    assert "coworker config set check.tests_checkout" in result.output
    assert not (tmp_path / ".coworker" / "status" / "harness-tests.json").exists()


def test_a_named_folder_without_tests_is_no_checkout(tmp_path, monkeypatch):
    _installed_package(tmp_path, monkeypatch)
    (tmp_path / "empty").mkdir()
    _write(tmp_path / "walter-worker.json", json.dumps({"check": {"tests_checkout": str(tmp_path / "empty")}}))
    assert cc.tests_checkout() is None


def test_without_pytest_uv_starts_the_tools_with_ruff_as_ci_pins_it(tmp_path, monkeypatch):
    monkeypatch.setattr(cc.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(cc.shutil, "which", lambda name: "/opt/uv" if name == "uv" else None)
    _write(tmp_path / ".github" / "workflows" / "ci.yml", "      - run: pip install ruff==0.15.21\n")

    ruff, pytest_ = cc._python_for(tmp_path)

    assert ruff == ["/opt/uv", "run", "--no-project", "--with", "ruff==0.15.21", "python"]
    assert pytest_ == ["/opt/uv", "run", "--no-project", "--with-editable", ".[test]", "python"]


def test_without_pytest_and_without_uv_the_test_run_is_a_failure_that_says_why(tmp_path, monkeypatch):
    monkeypatch.setattr(cc.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(cc.shutil, "which", lambda name: None)
    monkeypatch.setattr(cc, "_run", lambda cmd, repo, timeout: (0, "abc1234\n"))

    result = cc.run_tests(tmp_path)

    assert result["ok"] is False and "uv is not on PATH" in result["detail"]
