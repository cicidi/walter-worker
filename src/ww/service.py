"""The dashboard and the scheduled `ww check` as user services (DSGN-G, ARD-S).

Linux: systemd user units in ~/.config/systemd/user/
    walter-worker-dashboard.service   the dashboard, Restart=on-failure
    walter-worker-check.service       one `ww check`
    walter-worker-check.timer         starts it every 30 minutes
    walter-worker-tests.service       one `ww check --tests`
    walter-worker-tests.timer         starts it at 06:15 and 18:15
macOS: LaunchAgents in ~/Library/LaunchAgents/
    com.walter-worker.dashboard.plist the dashboard, kept alive
    com.walter-worker.check.plist     `ww check` every 30 minutes
    com.walter-worker.tests.plist     `ww check --tests` at 06:15 and 18:15

The test run exists only on a machine whose setting check.tests_checkout names
a source checkout (ARD-Y): an installed package has no test suite of its own.

Both run bin/ww in our folder, ~/.ww, and log to its logs/. The names differ
from the hand-made `coworker-dashboard.service` of the old install, so the two
never overwrite each other.

Python API (used by `ww purge`): installed_units(home), remove(home),
restart(home), install(home), status(home). Each takes `platform` (default
sys.platform) so tests can pick the system.
"""
from __future__ import annotations

import os
import plistlib
import pwd
import re
import subprocess
import sys
from pathlib import Path

from . import places, settings

DASHBOARD_PORT = 8099
CHECK_EVERY_MINUTES = 30
#: When the test run starts each day, as (hour, minute): the times of the cron line it replaces.
TESTS_AT = ((6, 15), (18, 15))
#: Variables of the installing shell the services get; secrets are never written into these files.
PASSED_ENV = ("PATH", "WW_QDRANT_URL", "CLAUDE_CONFIG_DIR", "XDG_DATA_HOME")

SD_DASHBOARD = "walter-worker-dashboard.service"
SD_CHECK = "walter-worker-check.service"
SD_TIMER = "walter-worker-check.timer"
SD_TESTS = "walter-worker-tests.service"
SD_TESTS_TIMER = "walter-worker-tests.timer"
LD_DASHBOARD = "com.walter-worker.dashboard"
LD_CHECK = "com.walter-worker.check"
LD_TESTS = "com.walter-worker.tests"
HANDMADE_UNIT = "coworker-dashboard.service"
#: The unit the user makes from setup/qdrant/, and its older name.
QDRANT_NAMES = ("walter-worker-qdrant", "coworker-qdrant")


class ServiceError(Exception):
    pass


def _system(platform: str | None) -> str:
    platform = platform or sys.platform
    if platform.startswith("linux"):
        return "systemd"
    if platform == "darwin":
        return "launchd"
    raise ServiceError(f"ww service supports Linux and macOS, not {platform}.")


def program_path(home: Path) -> Path:
    return places.folder() / "bin" / "ww"


def logs_dir(home: Path) -> Path:
    return places.folder() / "logs"


def systemd_dir(home: Path) -> Path:
    return home / ".config" / "systemd" / "user"


def launchd_dir(home: Path) -> Path:
    return home / "Library" / "LaunchAgents"


def _path_for_services(path: str) -> str:
    """`path` without Claude Code's stand-in for rm.

    A shell of a Claude Code session has <its config folder>/rm-guard/<hash>
    first on PATH: one program, rm, that guards an agent's shell commands. An
    install run from such a session would put it before the real rm of the
    dashboard, the checks and the test run; and the folder is the session's.
    """
    return os.pathsep.join(p for p in path.split(os.pathsep) if Path(p).parent.name != "rm-guard")


def _env(environ) -> dict[str, str]:
    given = places.both_names(environ)
    env = {k: given[k] for k in PASSED_ENV if given.get(k)}
    if "PATH" in env:
        env["PATH"] = _path_for_services(env["PATH"])
        if not env["PATH"]:
            del env["PATH"]
    return env


def tests_checkout() -> Path | None:
    """The source checkout the setting check.tests_checkout names, or None: then no test run is scheduled."""
    return settings.chosen_path("check.tests_checkout")


def _tests_times() -> str:
    return " and ".join(f"{h:02d}:{m:02d}" for h, m in TESTS_AT)


# ── unit and plist text ─────────────────────────────────────────────────────

def _sd(value: str) -> str:
    """One word for a systemd unit line: % escaped, quoted when it holds a space or quote."""
    value = value.replace("%", "%%")
    if any(c in value for c in ' "\\\t'):
        value = '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return value


def systemd_units(home: Path, environ=os.environ, tests: bool = False) -> dict[str, str]:
    """File name -> text of the three systemd units; with `tests`, of the test run's two as well."""
    exe = _sd(str(program_path(home)))
    env = "".join(f"Environment={_sd(f'{k}={v}')}\n" for k, v in _env(environ).items())
    dash_log = logs_dir(home) / "dashboard.log"
    check_log = logs_dir(home) / "harness-check.log"
    test_units = {} if not tests else {
        SD_TESTS: (
            "# Written by `ww service install`; started by walter-worker-tests.timer.\n"
            "[Unit]\n"
            "Description=walter-worker lint and tests (ww check --tests)\n\n"
            "[Service]\n"
            "Type=oneshot\n"
            f"{env}"
            f"ExecStart={exe} check --tests\n"
            f"StandardOutput=append:{check_log}\n"
            f"StandardError=append:{check_log}\n"),
        SD_TESTS_TIMER: (
            "# Written by `ww service install`; removed by `ww service remove`.\n"
            "[Unit]\n"
            f"Description=Run ww check --tests at {_tests_times()}\n\n"
            "[Timer]\n"
            + "".join(f"OnCalendar=*-*-* {h:02d}:{m:02d}:00\n" for h, m in TESTS_AT)
            + "Persistent=true\n\n"
            "[Install]\n"
            "WantedBy=timers.target\n"),
    }
    return {
        SD_DASHBOARD: (
            "# Written by `ww service install`; removed by `ww service remove`.\n"
            "[Unit]\n"
            f"Description=walter-worker dashboard on http://127.0.0.1:{DASHBOARD_PORT}\n"
            "After=network.target\n\n"
            "[Service]\n"
            f"{env}"
            f"ExecStart={exe} analytics dashboard --host 127.0.0.1 --port {DASHBOARD_PORT}\n"
            "Restart=on-failure\n"
            "RestartSec=5\n"
            f"StandardOutput=append:{dash_log}\n"
            f"StandardError=append:{dash_log}\n\n"
            "[Install]\n"
            "WantedBy=default.target\n"),
        SD_CHECK: (
            "# Written by `ww service install`; started by walter-worker-check.timer.\n"
            "[Unit]\n"
            "Description=walter-worker harness check (ww check)\n\n"
            "[Service]\n"
            "Type=oneshot\n"
            f"{env}"
            f"ExecStart={exe} check\n"
            f"StandardOutput=append:{check_log}\n"
            f"StandardError=append:{check_log}\n"),
        SD_TIMER: (
            "# Written by `ww service install`; removed by `ww service remove`.\n"
            "[Unit]\n"
            f"Description=Run ww check every {CHECK_EVERY_MINUTES} minutes\n\n"
            "[Timer]\n"
            f"OnCalendar=*:0/{CHECK_EVERY_MINUTES}\n"
            "Persistent=true\n\n"
            "[Install]\n"
            "WantedBy=timers.target\n"),
        **test_units,
    }


def launchd_plists(home: Path, environ=os.environ, tests: bool = False) -> dict[str, bytes]:
    """File name -> bytes of the two LaunchAgent plists; with `tests`, of the test run's as well."""
    exe = str(program_path(home))
    env = _env(environ)
    dash_log = str(logs_dir(home) / "dashboard.log")
    check_log = str(logs_dir(home) / "harness-check.log")
    dashboard = {
        "Label": LD_DASHBOARD,
        "ProgramArguments": [exe, "analytics", "dashboard", "--host", "127.0.0.1",
                             "--port", str(DASHBOARD_PORT)],
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "StandardOutPath": dash_log,
        "StandardErrorPath": dash_log,
    }
    check = {
        "Label": LD_CHECK,
        "ProgramArguments": [exe, "check"],
        "StartInterval": CHECK_EVERY_MINUTES * 60,
        "StandardOutPath": check_log,
        "StandardErrorPath": check_log,
    }
    test_run = {
        "Label": LD_TESTS,
        "ProgramArguments": [exe, "check", "--tests"],
        "StartCalendarInterval": [{"Hour": h, "Minute": m} for h, m in TESTS_AT],
        "StandardOutPath": check_log,
        "StandardErrorPath": check_log,
    }
    if env:
        dashboard["EnvironmentVariables"] = env
        check["EnvironmentVariables"] = dict(env)
        test_run["EnvironmentVariables"] = dict(env)
    out = {f"{LD_DASHBOARD}.plist": plistlib.dumps(dashboard),
           f"{LD_CHECK}.plist": plistlib.dumps(check)}
    if tests:
        out[f"{LD_TESTS}.plist"] = plistlib.dumps(test_run)
    return out


# ── running systemctl and launchctl ─────────────────────────────────────────

def _run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ServiceError(f"{' '.join(cmd)}: {exc}") from exc
    if check and r.returncode != 0:
        raise ServiceError(f"{' '.join(cmd)} failed: {(r.stderr or r.stdout).strip()}")
    return r


def _systemctl(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return _run(["systemctl", "--user", *args], check=check)


def _domain() -> str:
    return f"gui/{os.getuid()}"


# ── the API ─────────────────────────────────────────────────────────────────

def installed_units(home: Path, platform: str | None = None) -> list[Path]:
    """The service files `install` wrote that are on disk now."""
    if _system(platform) == "systemd":
        files = [systemd_dir(home) / n for n in (SD_DASHBOARD, SD_CHECK, SD_TIMER, SD_TESTS, SD_TESTS_TIMER)]
    else:
        files = [launchd_dir(home) / f"{n}.plist" for n in (LD_DASHBOARD, LD_CHECK, LD_TESTS)]
    return [f for f in files if f.is_file()]


def _test_run_files(home: Path, system: str) -> list[Path]:
    files = ((systemd_dir(home) / SD_TESTS_TIMER, systemd_dir(home) / SD_TESTS) if system == "systemd"
             else (launchd_dir(home) / f"{LD_TESTS}.plist",))
    return [f for f in files if f.is_file()]


def _drop_test_run(home: Path, system: str) -> None:
    """Stop and delete the test run's services and its last result.

    The result goes too: the session-start hook takes an old result for a test
    run that stopped, and this one was switched off.
    """
    files = _test_run_files(home, system)
    if files and system == "systemd":
        _systemctl("disable", "--now", SD_TESTS_TIMER, check=False)
    elif files:
        _run(["launchctl", "bootout", f"{_domain()}/{LD_TESTS}"], check=False)
    for f in files:
        f.unlink()
    (places.folder() / "status" / "harness-tests.json").unlink(missing_ok=True)


def qdrant_units(home: Path) -> list[Path]:
    """The Qdrant units that are there, by either name. Both are the user's."""
    return [at for name in QDRANT_NAMES if (at := systemd_dir(home) / f"{name}.service").is_file()]


def crontab() -> list[str]:
    """The lines of the user's crontab; none when there is no cron."""
    try:
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True, errors="replace", timeout=10,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return r.stdout.splitlines() if r.returncode == 0 else []


def handmade(home: Path, platform: str | None = None) -> list[str]:
    """Hand-made services of the old install that do the same work: a unit file and crontab lines."""
    found = []
    if _system(platform) == "systemd" and (systemd_dir(home) / HANDMADE_UNIT).is_file():
        found.append(str(systemd_dir(home) / HANDMADE_UNIT))
    found += [f"crontab: {ln}" for ln in crontab()
              if re.search(r"\b(?:ww|coworker) check\b", ln) and not ln.lstrip().startswith("#")]
    return found


def _planned(home: Path, system: str, environ, tests: bool) -> list[str]:
    """What `install` would do with each file, a line for each."""
    folder, files = ((systemd_dir(home), systemd_units(home, environ, tests)) if system == "systemd"
                     else (launchd_dir(home), launchd_plists(home, environ, tests)))
    out = []
    for name, text in files.items():
        at, new = folder / name, text.encode() if isinstance(text, str) else text
        state = "stays as it is" if at.is_file() and at.read_bytes() == new else "changed" if at.exists() else "new"
        out.append(f"Would write {at} ({state})" if state != "stays as it is" else f"{at} {state}")
    if not tests:
        out += [f"Would stop and remove {f}" for f in _test_run_files(home, system)]
    return [*out, "Would start these, or restart those that run:"]


def install(home: Path, platform: str | None = None, environ=os.environ, dry_run: bool = False) -> list[str]:
    """Write the service files and start them. Returns lines to show the user; a dry run does nothing else.

    The test run is installed when check.tests_checkout names a checkout, and
    removed when it names none.
    """
    system = _system(platform)
    checkout = tests_checkout()
    if checkout is not None and not (checkout / "tests").is_dir():
        raise ServiceError(f"check.tests_checkout is {checkout}, which has no tests folder. "
                           "Name a walter-worker source checkout, or clear the setting: "
                           "ww config set check.tests_checkout \"\"")
    if not program_path(home).exists():
        raise ServiceError(f"{program_path(home)} does not exist; start a Claude Code "
                           "session with the walter-worker plugin first, or run the installer.")
    if dry_run:
        return _planned(home, system, environ, checkout is not None) + _installed(home, platform, checkout)
    places.mkdir(logs_dir(home))
    if checkout is None:
        _drop_test_run(home, system)
    if system == "systemd":
        folder = systemd_dir(home)
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in systemd_units(home, environ, tests=checkout is not None).items():
            (folder / name).write_text(text)
        started = [SD_DASHBOARD, SD_TIMER] + ([SD_TESTS_TIMER] if checkout is not None else [])
        _systemctl("daemon-reload")
        _systemctl("enable", *started)
        # restart, not start: a second install applies changed files to a running service
        _systemctl("restart", *started)
    else:
        folder = launchd_dir(home)
        folder.mkdir(parents=True, exist_ok=True)
        for name, data in launchd_plists(home, environ, tests=checkout is not None).items():
            (folder / name).write_bytes(data)
            label = name.removesuffix(".plist")
            _run(["launchctl", "bootout", f"{_domain()}/{label}"], check=False)
            _run(["launchctl", "bootstrap", _domain(), str(folder / name)])
    return _installed(home, platform, checkout)


def _installed(home: Path, platform: str | None, checkout: Path | None) -> list[str]:
    """What `install` tells the user of the services."""
    out = [f"Dashboard: http://127.0.0.1:{DASHBOARD_PORT} (log {logs_dir(home) / 'dashboard.log'})",
           f"ww check: every {CHECK_EVERY_MINUTES} minutes "
           f"(log {logs_dir(home) / 'harness-check.log'})"]
    if checkout is not None:
        out.append(f"ww check --tests: at {_tests_times()}, the lint and tests of {checkout} (same log)")
    if _system(platform) == "systemd" and not (Path("/var/lib/systemd/linger") / pwd.getpwuid(os.getuid()).pw_name).exists():
        out.append("The services stop when you log out. To keep them running: loginctl enable-linger")
    old = handmade(home, platform)
    if old:
        out.append("Hand-made services from the old install do the same work; remove them:")
        out += [f"  {o}" for o in old]
    return out


def restart(home: Path, platform: str | None = None) -> bool:
    """Restart the dashboard when its service is installed. False when it is not."""
    if _system(platform) == "systemd":
        if not (systemd_dir(home) / SD_DASHBOARD).is_file():
            return False
        _systemctl("restart", SD_DASHBOARD)
    else:
        if not (launchd_dir(home) / f"{LD_DASHBOARD}.plist").is_file():
            return False
        _run(["launchctl", "kickstart", "-k", f"{_domain()}/{LD_DASHBOARD}"])
    return True


def reload(home: Path, platform: str | None = None) -> None:
    """Let systemd read changed files. launchd reads a changed file at the next login; until then the old one runs."""
    if _system(platform) == "systemd" and installed_units(home, platform):
        _systemctl("daemon-reload", check=False)


def remove(home: Path, platform: str | None = None) -> list[Path]:
    """Stop and delete every service `install` wrote. Returns the deleted files.

    Raises ServiceError, after the files are deleted, when systemd could not be asked to stop them.
    """
    files = installed_units(home, platform)
    if not files:
        return []
    if _system(platform) == "systemd":
        names = [f.name for f in files if f.name not in (SD_CHECK, SD_TESTS)]
        failed = None
        try:
            if names:
                _systemctl("disable", "--now", *names)
            _systemctl("stop", SD_CHECK, *[n for n in (SD_TESTS,) if (systemd_dir(home) / n).is_file()], check=False)
        except ServiceError as exc:
            failed = exc
        for f in files:
            f.unlink()
            for wants in systemd_dir(home).glob("*.wants"):  # `disable` deletes these links, when it works
                (wants / f.name).unlink(missing_ok=True)
        if failed:
            raise ServiceError(f"The files of the services are deleted, but the services could not be stopped ({failed}). "
                               "What runs now goes on until you log out or restart.")
        _systemctl("daemon-reload", check=False)
    else:
        for f in files:
            _run(["launchctl", "bootout", f"{_domain()}/{f.stem}"], check=False)
            f.unlink()
    return files


def status(home: Path, platform: str | None = None) -> list[dict]:
    """One entry per service: name, installed, state, file. The test run has an entry only when it is installed.

    state is systemctl's `is-active` word on Linux (active, inactive, failed, ...)
    and on macOS `running`, `loaded` or `not loaded`; "-" when not installed.
    """
    system = _system(platform)
    out = []
    if system == "systemd":
        rows = [("dashboard", SD_DASHBOARD), ("check", SD_TIMER)]
        if (systemd_dir(home) / SD_TESTS_TIMER).is_file():
            rows.append(("tests", SD_TESTS_TIMER))
        for name, unit in rows:
            f = systemd_dir(home) / unit
            state = "-"
            if f.is_file():
                state = _systemctl("is-active", unit, check=False).stdout.strip() or "unknown"
            out.append({"name": name, "installed": f.is_file(), "state": state, "file": str(f)})
    else:
        rows = [("dashboard", LD_DASHBOARD), ("check", LD_CHECK)]
        if (launchd_dir(home) / f"{LD_TESTS}.plist").is_file():
            rows.append(("tests", LD_TESTS))
        for name, label in rows:
            f = launchd_dir(home) / f"{label}.plist"
            state = "-"
            if f.is_file():
                r = _run(["launchctl", "print", f"{_domain()}/{label}"], check=False)
                state = ("not loaded" if r.returncode != 0
                         else "running" if "state = running" in r.stdout else "loaded")
            out.append({"name": name, "installed": f.is_file(), "state": state, "file": str(f)})
    return out
