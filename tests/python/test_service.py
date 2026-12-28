"""`ww service` (DSGN-G, ARD-S): TST-U with fake systemctl, launchctl and crontab.

Every test runs in a temporary HOME. The fakes on PATH record their arguments; the real
systemctl and launchctl are never run, so a real systemd or launchd is NOT tested here.
"""
import configparser
import os
import plistlib
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from ww import cli_check, service
from ww.cli import main as cli_main

FAKE = r"""#!/bin/sh
echo "$(basename "$0") $*" >> "$FAKE_CALLS"
case "$(basename "$0") $1" in
  "systemctl --user") [ "$2" = is-active ] && echo active ;;
  "launchctl print") echo "	state = running" ;;
  "crontab -l") [ -f "$FAKE_CRONTAB" ] && cat "$FAKE_CRONTAB" || exit 1 ;;
esac
exit 0
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    exe = home / ".coworker" / "bin" / "ww"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    fakebin = tmp_path / "fakebin"
    fakebin.mkdir()
    for name in ("systemctl", "launchctl", "crontab"):
        (fakebin / name).write_text(FAKE)
        (fakebin / name).chmod(0o755)
    calls = tmp_path / "calls.log"
    calls.touch()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{fakebin}{os.pathsep}/usr/bin:/bin")
    monkeypatch.setenv("FAKE_CALLS", str(calls))
    monkeypatch.setenv("FAKE_CRONTAB", str(tmp_path / "crontab"))
    monkeypatch.setenv("COWORKER_QDRANT_URL",  # the older name is taken, and written as the new one
                       "http://localhost:6333")

    class Env:
        pass
    e = Env()
    e.home, e.exe, e.tmp = home, exe, tmp_path
    e.calls = lambda: calls.read_text().splitlines()
    return e


def cli(monkeypatch, platform, *args):
    monkeypatch.setattr(sys, "platform", platform)
    return CliRunner().invoke(cli_main, ["service", *args])


def unit(text: str) -> configparser.ConfigParser:
    p = configparser.ConfigParser(interpolation=None, strict=False)
    p.read_string(text)
    return p


# ── the files ───────────────────────────────────────────────────────────────

def test_systemd_units_run_the_absolute_coworker(env):
    units = service.systemd_units(env.home)
    assert set(units) == {"walter-worker-dashboard.service", "walter-worker-check.service",
                          "walter-worker-check.timer"}
    dash = unit(units["walter-worker-dashboard.service"])
    assert dash["Service"]["ExecStart"] == (
        f"{env.exe} analytics dashboard --host 127.0.0.1 --port 8099")
    assert dash["Service"]["Restart"] == "on-failure"
    assert dash["Install"]["WantedBy"] == "default.target"
    assert str(env.home / ".coworker" / "logs" / "dashboard.log") in dash["Service"]["StandardOutput"]
    check = unit(units["walter-worker-check.service"])
    assert check["Service"]["ExecStart"] == f"{env.exe} check"
    assert check["Service"]["Type"] == "oneshot"
    assert "harness-check.log" in check["Service"]["StandardOutput"]
    timer = unit(units["walter-worker-check.timer"])
    assert timer["Timer"]["OnCalendar"] == "*:0/30"
    assert timer["Install"]["WantedBy"] == "timers.target"


def test_systemd_unit_quotes_and_escapes(tmp_path, monkeypatch):
    home = tmp_path / "a b%c"
    monkeypatch.setenv("HOME", str(home))
    text = service.systemd_units(home, environ={"PATH": "/x y:/z"})["walter-worker-dashboard.service"]
    assert f'ExecStart="{tmp_path}/a b%%c/.ww/bin/ww" analytics' in text
    assert 'Environment="PATH=/x y:/z"' in text


def test_only_listed_variables_reach_the_files(env):
    environ = {"PATH": "/p", "DEEPSEEK_API_KEY": "secret", "COWORKER_DASHBOARD_PASSWORD": "pw"}
    text = "".join(service.systemd_units(env.home, environ).values())
    blobs = b"".join(service.launchd_plists(env.home, environ).values())
    for secret in ("secret", "pw"):
        assert secret not in text and secret.encode() not in blobs
    assert "Environment=PATH=/p" in text


def test_the_services_look_in_the_claude_folder_of_the_shell_that_installed_them(env):
    environ = {"PATH": "/p", "CLAUDE_CONFIG_DIR": "/home/u/cfg"}
    assert "Environment=CLAUDE_CONFIG_DIR=/home/u/cfg\n" in service.systemd_units(env.home, environ)["walter-worker-check.service"]
    plist = plistlib.loads(service.launchd_plists(env.home, environ)["com.walter-worker.check.plist"])
    assert plist["EnvironmentVariables"]["CLAUDE_CONFIG_DIR"] == "/home/u/cfg"


def test_the_rm_stand_in_of_a_claude_session_stays_out_of_the_services_path(env):
    # A Claude Code session puts <its config folder>/rm-guard/<hash> first on PATH.
    environ = {"PATH": "/home/u/.claude/rm-guard/3b60f0:/usr/local/bin:/cfg/rm-guard/8f1d:/opt/rm-guard-tools/bin:/bin"}
    kept = "/usr/local/bin:/opt/rm-guard-tools/bin:/bin"
    units = service.systemd_units(env.home, environ, tests=True)
    assert "rm-guard/" not in "".join(units.values())
    for name in ("walter-worker-dashboard.service", "walter-worker-check.service", "walter-worker-tests.service"):
        assert f"Environment=PATH={kept}\n" in units[name]
    for blob in service.launchd_plists(env.home, environ, tests=True).values():
        assert plistlib.loads(blob)["EnvironmentVariables"] == {"PATH": kept}


def test_a_path_of_the_stand_in_alone_writes_no_path(env):
    environ = {"PATH": "/home/u/.claude/rm-guard/3b60f0"}
    assert "Environment=" not in "".join(service.systemd_units(env.home, environ).values())
    assert all("EnvironmentVariables" not in plistlib.loads(b) for b in service.launchd_plists(env.home, environ).values())


def test_launchd_plists_parse_and_run_the_absolute_coworker(env):
    plists = {k: plistlib.loads(v) for k, v in service.launchd_plists(env.home).items()}
    dash = plists["com.walter-worker.dashboard.plist"]
    assert dash["Label"] == "com.walter-worker.dashboard"
    assert dash["ProgramArguments"][0] == str(env.exe)
    assert dash["ProgramArguments"][1:] == ["analytics", "dashboard", "--host", "127.0.0.1",
                                            "--port", "8099"]
    assert dash["KeepAlive"] == {"SuccessfulExit": False} and dash["RunAtLoad"] is True
    assert dash["StandardOutPath"] == str(env.home / ".coworker" / "logs" / "dashboard.log")
    assert dash["EnvironmentVariables"]["WW_QDRANT_URL"] == "http://localhost:6333"
    check = plists["com.walter-worker.check.plist"]
    assert check["ProgramArguments"] == [str(env.exe), "check"]
    assert check["StartInterval"] == 1800
    assert check["StandardErrorPath"].endswith("/.coworker/logs/harness-check.log")


# ── TST-U on Linux (fake systemctl) ─────────────────────────────────────────

def test_tst_u_linux_install_starts_and_remove_removes(env, monkeypatch):
    r = cli(monkeypatch, "linux", "install")
    assert r.exit_code == 0, r.output
    assert "http://127.0.0.1:8099" in r.output
    folder = env.home / ".config" / "systemd" / "user"
    assert sorted(p.name for p in folder.iterdir()) == [
        "walter-worker-check.service", "walter-worker-check.timer", "walter-worker-dashboard.service"]
    assert (env.home / ".coworker" / "logs").is_dir()
    assert env.calls() == [
        "systemctl --user daemon-reload",
        "systemctl --user enable walter-worker-dashboard.service walter-worker-check.timer",
        "systemctl --user restart walter-worker-dashboard.service walter-worker-check.timer",
        "crontab -l",
    ]
    assert service.installed_units(env.home, "linux") == [
        folder / "walter-worker-dashboard.service", folder / "walter-worker-check.service",
        folder / "walter-worker-check.timer"]

    r = cli(monkeypatch, "linux", "status")
    assert r.exit_code == 0
    lines = r.output.splitlines()
    assert lines[0].split()[:3] == ["dashboard", "installed", "active"]
    assert lines[1].split()[:3] == ["check", "installed", "active"]

    before = len(env.calls())
    r = cli(monkeypatch, "linux", "remove")
    assert r.exit_code == 0, r.output
    assert env.calls()[before:] == [
        "systemctl --user disable --now walter-worker-dashboard.service walter-worker-check.timer",
        "systemctl --user stop walter-worker-check.service",
        "systemctl --user daemon-reload",
    ]
    assert list(folder.iterdir()) == []
    assert service.installed_units(env.home, "linux") == []


def test_linux_restart_only_when_installed(env, monkeypatch):
    r = cli(monkeypatch, "linux", "restart")
    assert r.exit_code == 0 and r.output == "" and env.calls() == []
    service.install(env.home, "linux")
    before = len(env.calls())
    r = cli(monkeypatch, "linux", "restart")
    assert r.exit_code == 0 and r.output == ""
    assert env.calls()[before:] == ["systemctl --user restart walter-worker-dashboard.service"]


def test_remove_and_status_with_nothing_installed(env, monkeypatch):
    r = cli(monkeypatch, "linux", "remove")
    assert r.exit_code == 0 and "No walter-worker service is installed." in r.output
    r = cli(monkeypatch, "linux", "status")
    assert [ln.split()[:3] for ln in r.output.splitlines()] == [
        ["dashboard", "not-installed", "-"], ["check", "not-installed", "-"]]
    assert env.calls() == []


@pytest.mark.parametrize("answers", [True, False])
def test_remove_says_when_the_services_could_not_be_stopped(env, monkeypatch, answers):
    """Over ssh there is often no way to reach systemd, and the dashboard goes on running."""
    assert cli(monkeypatch, "linux", "install").exit_code == 0
    folder = env.home / ".config" / "systemd" / "user"
    wants = folder / "default.target.wants"
    wants.mkdir()
    (wants / "walter-worker-dashboard.service").symlink_to(folder / "walter-worker-dashboard.service")
    systemctl = env.tmp / "fakebin" / "systemctl"
    if answers:
        systemctl.write_text("#!/bin/sh\necho 'Failed to connect to bus' >&2\nexit 1\n")
    else:
        systemctl.unlink()
        monkeypatch.setenv("PATH", str(env.tmp / "fakebin"))
    r = cli(monkeypatch, "linux", "remove")
    assert r.exit_code == 1
    assert "could not be stopped" in r.output and "until you log out" in r.output
    assert [p for p in folder.rglob("*") if not p.is_dir()] == []


def test_install_without_coworker_fails(env, monkeypatch):
    env.exe.unlink()
    r = cli(monkeypatch, "linux", "install")
    assert r.exit_code == 1 and "does not exist" in r.output
    assert env.calls() == []


@pytest.mark.parametrize("platform, files", [("linux", 5), ("darwin", 3)])
def test_a_dry_run_names_every_file_and_changes_nothing(env, monkeypatch, platform, files):
    def run(*args):
        said = cli(monkeypatch, platform, *args)
        assert said.exit_code == 0, said.output
        return said.output

    def everything():
        return {p: p.read_bytes() for p in env.home.rglob("*") if p.is_file()}, [c for c in env.calls() if c != "crontab -l"]

    _, config = _name_checkout(env, monkeypatch)
    before = everything()
    said = run("install", "--dry-run")
    assert everything() == before and not service.logs_dir(env.home).exists()
    assert said.endswith("Nothing was changed.\n") and "Dashboard: http://127.0.0.1:8099" in said
    planned = [line.split()[2] for line in said.splitlines() if line.endswith("(new)")]
    run("install")
    assert sorted(planned) == sorted(map(str, service.installed_units(env.home, platform))) and len(planned) == files
    assert run("install", "--dry-run").count("stays as it is") == files
    Path(planned[0]).write_text("mine")
    config.write_text("{}")
    before = everything()
    said = run("install", "--dry-run")
    assert f"Would write {planned[0]} (changed)" in said and said.count("Would stop and remove") == files - len(
        [f for f in planned if "tests" not in Path(f).name])
    said = run("remove", "--dry-run")
    assert everything() == before
    assert [line.split()[-1] for line in said.splitlines()[:-1]] == list(map(str, service.installed_units(env.home, platform)))


def test_failing_systemctl_fails_install(env, monkeypatch):
    (env.tmp / "fakebin" / "systemctl").write_text("#!/bin/sh\necho 'Failed to connect to bus' >&2\nexit 1\n")
    r = cli(monkeypatch, "linux", "install")
    assert r.exit_code == 1 and "Failed to connect to bus" in r.output


def test_install_names_handmade_services(env, monkeypatch):
    old = env.home / ".config" / "systemd" / "user" / "coworker-dashboard.service"
    old.parent.mkdir(parents=True)
    old.write_text("[Service]\n")
    (env.tmp / "crontab").write_text(
        "# */30 * * * * ww check\n*/30 * * * * /x/coworker check >> log 2>&1\n5 * * * * ww check\n0 1 * * * other\n")
    r = cli(monkeypatch, "linux", "install")
    assert r.exit_code == 0
    assert str(old) in r.output
    assert "crontab: */30 * * * * /x/coworker check >> log 2>&1" in r.output
    assert "crontab: 5 * * * * ww check" in r.output
    assert "other" not in r.output and "# */30" not in r.output


def test_unsupported_platform(env, monkeypatch):
    r = cli(monkeypatch, "win32", "install")
    assert r.exit_code == 1 and "Linux and macOS" in r.output


# ── TST-U on macOS (fake launchctl) ─────────────────────────────────────────

def test_tst_u_macos_install_starts_and_remove_removes(env, monkeypatch):
    uid = os.getuid()
    r = cli(monkeypatch, "darwin", "install")
    assert r.exit_code == 0, r.output
    folder = env.home / "Library" / "LaunchAgents"
    dash, check = folder / "com.walter-worker.dashboard.plist", folder / "com.walter-worker.check.plist"
    assert dash.is_file() and check.is_file()
    assert plistlib.loads(dash.read_bytes())["ProgramArguments"][0] == str(env.exe)
    assert env.calls() == [
        f"launchctl bootout gui/{uid}/com.walter-worker.dashboard",
        f"launchctl bootstrap gui/{uid} {dash}",
        f"launchctl bootout gui/{uid}/com.walter-worker.check",
        f"launchctl bootstrap gui/{uid} {check}",
        "crontab -l",
    ]
    assert "loginctl" not in r.output

    r = cli(monkeypatch, "darwin", "status")
    assert [ln.split()[:3] for ln in r.output.splitlines()] == [
        ["dashboard", "installed", "running"], ["check", "installed", "running"]]

    before = len(env.calls())
    assert cli(monkeypatch, "darwin", "restart").exit_code == 0
    assert env.calls()[before:] == [f"launchctl kickstart -k gui/{uid}/com.walter-worker.dashboard"]

    before = len(env.calls())
    r = cli(monkeypatch, "darwin", "remove")
    assert r.exit_code == 0
    assert env.calls()[before:] == [
        f"launchctl bootout gui/{uid}/com.walter-worker.dashboard",
        f"launchctl bootout gui/{uid}/com.walter-worker.check",
    ]
    assert list(folder.iterdir()) == []


def test_macos_restart_silent_when_not_installed(env, monkeypatch):
    r = cli(monkeypatch, "darwin", "restart")
    assert r.exit_code == 0 and r.output == "" and env.calls() == []


# ── ww check finds the new dashboard ──────────────────────────────────

def test_check_reads_the_port_of_the_new_services(env):
    assert cli_check.dashboard_port(env.home) is None
    service.install(env.home, "linux")
    assert cli_check.dashboard_port(env.home) == 8099
    service.remove(env.home, "linux")
    service.install(env.home, "darwin")
    assert cli_check.dashboard_port(env.home) == 8099


# ── the test run, only where a source checkout is named (ARD-Y) ─────────────

def _name_checkout(env, monkeypatch, with_tests=True):
    checkout = env.tmp / "checkout"
    (checkout / "tests" if with_tests else checkout).mkdir(parents=True)
    config = env.tmp / "walter-worker.json"
    config.write_text('{"check": {"tests_checkout": "%s"}}' % checkout)
    monkeypatch.setenv("WW_CONFIG", str(config))
    return checkout, config


def test_the_test_run_units_start_check_tests_twice_a_day(env):
    units = service.systemd_units(env.home, tests=True)
    assert set(units) == {"walter-worker-dashboard.service", "walter-worker-check.service",
                          "walter-worker-check.timer", "walter-worker-tests.service",
                          "walter-worker-tests.timer"}
    run = unit(units["walter-worker-tests.service"])
    assert run["Service"]["ExecStart"] == f"{env.exe} check --tests"
    assert run["Service"]["Type"] == "oneshot"
    timer = units["walter-worker-tests.timer"]
    assert "OnCalendar=*-*-* 06:15:00\nOnCalendar=*-*-* 18:15:00\nPersistent=true\n" in timer
    plist = plistlib.loads(service.launchd_plists(env.home, tests=True)["com.walter-worker.tests.plist"])
    assert plist["ProgramArguments"] == [str(env.exe), "check", "--tests"]
    assert plist["StartCalendarInterval"] == [{"Hour": 6, "Minute": 15}, {"Hour": 18, "Minute": 15}]
    assert "com.walter-worker.tests.plist" not in service.launchd_plists(env.home)


def test_linux_install_schedules_the_test_run_when_a_checkout_is_named(env, monkeypatch):
    checkout, config = _name_checkout(env, monkeypatch)
    r = cli(monkeypatch, "linux", "install")
    assert r.exit_code == 0, r.output
    assert f"ww check --tests: at 06:15 and 18:15, the lint and tests of {checkout}" in r.output
    folder = env.home / ".config" / "systemd" / "user"
    assert (folder / "walter-worker-tests.service").is_file() and (folder / "walter-worker-tests.timer").is_file()
    assert env.calls()[:3] == [
        "systemctl --user daemon-reload",
        "systemctl --user enable walter-worker-dashboard.service walter-worker-check.timer walter-worker-tests.timer",
        "systemctl --user restart walter-worker-dashboard.service walter-worker-check.timer walter-worker-tests.timer",
    ]
    r = cli(monkeypatch, "linux", "status")
    assert [ln.split()[:3] for ln in r.output.splitlines()] == [
        ["dashboard", "installed", "active"], ["check", "installed", "active"], ["tests", "installed", "active"]]

    # The setting cleared: the next install takes the test run and its last result away.
    result = env.home / ".coworker" / "status" / "harness-tests.json"
    result.parent.mkdir(parents=True)
    result.write_text("{}")
    config.write_text("{}")
    before = len(env.calls())
    r = cli(monkeypatch, "linux", "install")
    assert r.exit_code == 0, r.output
    assert "check --tests" not in r.output
    assert env.calls()[before] == "systemctl --user disable --now walter-worker-tests.timer"
    assert sorted(p.name for p in folder.iterdir()) == [
        "walter-worker-check.service", "walter-worker-check.timer", "walter-worker-dashboard.service"]
    assert not result.exists()


def test_linux_remove_takes_the_test_run_too(env, monkeypatch):
    _name_checkout(env, monkeypatch)
    assert cli(monkeypatch, "linux", "install").exit_code == 0
    before = len(env.calls())
    assert cli(monkeypatch, "linux", "remove").exit_code == 0
    assert env.calls()[before:] == [
        "systemctl --user disable --now walter-worker-dashboard.service walter-worker-check.timer "
        "walter-worker-tests.timer",
        "systemctl --user stop walter-worker-check.service walter-worker-tests.service",
        "systemctl --user daemon-reload",
    ]
    assert list((env.home / ".config" / "systemd" / "user").iterdir()) == []


def test_macos_install_schedules_and_removes_the_test_run(env, monkeypatch):
    uid = os.getuid()
    _, config = _name_checkout(env, monkeypatch)
    assert cli(monkeypatch, "darwin", "install").exit_code == 0
    tests = env.home / "Library" / "LaunchAgents" / "com.walter-worker.tests.plist"
    assert tests.is_file()
    assert f"launchctl bootstrap gui/{uid} {tests}" in env.calls()
    r = cli(monkeypatch, "darwin", "status")
    assert [ln.split()[0] for ln in r.output.splitlines()] == ["dashboard", "check", "tests"]

    config.write_text("{}")
    before = len(env.calls())
    assert cli(monkeypatch, "darwin", "install").exit_code == 0
    assert env.calls()[before] == f"launchctl bootout gui/{uid}/com.walter-worker.tests"
    assert not tests.exists()


def test_a_named_checkout_without_tests_fails_install_and_writes_nothing(env, monkeypatch):
    _name_checkout(env, monkeypatch, with_tests=False)
    r = cli(monkeypatch, "linux", "install")
    assert r.exit_code == 1 and "has no tests folder" in r.output
    assert env.calls() == [] and not (env.home / ".config").exists()
