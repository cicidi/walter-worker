"""The dashboard and the scheduled `coworker check` as user services (DSGN-G, ARD-S).

Linux: systemd user units in ~/.config/systemd/user/
    walter-worker-dashboard.service   the dashboard, Restart=on-failure
    walter-worker-check.service       one `coworker check`
    walter-worker-check.timer         starts it every 30 minutes
macOS: LaunchAgents in ~/Library/LaunchAgents/
    com.walter-worker.dashboard.plist the dashboard, kept alive
    com.walter-worker.check.plist     `coworker check` every 30 minutes

Both run ~/.coworker/bin/coworker and log to ~/.coworker/logs/. The names differ
from the hand-made `coworker-dashboard.service` of the old install, so the two
never overwrite each other.

Python API (used by `coworker purge`): installed_units(home), remove(home),
restart(home), install(home), status(home). Each takes `platform` (default
sys.platform) so tests can pick the system.
"""
from __future__ import annotations

import os
import plistlib
import pwd
import subprocess
import sys
from pathlib import Path

DASHBOARD_PORT = 8099
CHECK_EVERY_MINUTES = 30
#: Variables of the installing shell the services get; secrets are never written into these files.
PASSED_ENV = ("PATH", "COWORKER_QDRANT_URL")

SD_DASHBOARD = "walter-worker-dashboard.service"
SD_CHECK = "walter-worker-check.service"
SD_TIMER = "walter-worker-check.timer"
LD_DASHBOARD = "com.walter-worker.dashboard"
LD_CHECK = "com.walter-worker.check"
HANDMADE_UNIT = "coworker-dashboard.service"


class ServiceError(Exception):
    pass


def _system(platform: str | None) -> str:
    platform = platform or sys.platform
    if platform.startswith("linux"):
        return "systemd"
    if platform == "darwin":
        return "launchd"
    raise ServiceError(f"coworker service supports Linux and macOS, not {platform}.")


def coworker_path(home: Path) -> Path:
    return home / ".coworker" / "bin" / "coworker"


def logs_dir(home: Path) -> Path:
    return home / ".coworker" / "logs"


def systemd_dir(home: Path) -> Path:
    return home / ".config" / "systemd" / "user"


def launchd_dir(home: Path) -> Path:
    return home / "Library" / "LaunchAgents"


def _env(environ) -> dict[str, str]:
    return {k: environ[k] for k in PASSED_ENV if environ.get(k)}


# ── unit and plist text ─────────────────────────────────────────────────────

def _sd(value: str) -> str:
    """One word for a systemd unit line: % escaped, quoted when it holds a space or quote."""
    value = value.replace("%", "%%")
    if any(c in value for c in ' "\\\t'):
        value = '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return value


def systemd_units(home: Path, environ=os.environ) -> dict[str, str]:
    """File name -> text of the three systemd units."""
    exe = _sd(str(coworker_path(home)))
    env = "".join(f"Environment={_sd(f'{k}={v}')}\n" for k, v in _env(environ).items())
    dash_log = logs_dir(home) / "dashboard.log"
    check_log = logs_dir(home) / "harness-check.log"
    return {
        SD_DASHBOARD: (
            "# Written by `coworker service install`; removed by `coworker service remove`.\n"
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
            "# Written by `coworker service install`; started by walter-worker-check.timer.\n"
            "[Unit]\n"
            "Description=walter-worker harness check (coworker check)\n\n"
            "[Service]\n"
            "Type=oneshot\n"
            f"{env}"
            f"ExecStart={exe} check\n"
            f"StandardOutput=append:{check_log}\n"
            f"StandardError=append:{check_log}\n"),
        SD_TIMER: (
            "# Written by `coworker service install`; removed by `coworker service remove`.\n"
            "[Unit]\n"
            f"Description=Run coworker check every {CHECK_EVERY_MINUTES} minutes\n\n"
            "[Timer]\n"
            f"OnCalendar=*:0/{CHECK_EVERY_MINUTES}\n"
            "Persistent=true\n\n"
            "[Install]\n"
            "WantedBy=timers.target\n"),
    }


def launchd_plists(home: Path, environ=os.environ) -> dict[str, bytes]:
    """File name -> bytes of the two LaunchAgent plists."""
    exe = str(coworker_path(home))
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
    if env:
        dashboard["EnvironmentVariables"] = env
        check["EnvironmentVariables"] = dict(env)
    return {f"{LD_DASHBOARD}.plist": plistlib.dumps(dashboard),
            f"{LD_CHECK}.plist": plistlib.dumps(check)}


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
        files = [systemd_dir(home) / n for n in (SD_DASHBOARD, SD_CHECK, SD_TIMER)]
    else:
        files = [launchd_dir(home) / f"{n}.plist" for n in (LD_DASHBOARD, LD_CHECK)]
    return [f for f in files if f.is_file()]


def handmade(home: Path, platform: str | None = None) -> list[str]:
    """Hand-made services of the old install that do the same work: a unit file and crontab lines."""
    found = []
    if _system(platform) == "systemd" and (systemd_dir(home) / HANDMADE_UNIT).is_file():
        found.append(str(systemd_dir(home) / HANDMADE_UNIT))
    try:
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=10,
                           stdin=subprocess.DEVNULL)
        lines = r.stdout.splitlines() if r.returncode == 0 else []
    except (OSError, subprocess.TimeoutExpired):
        lines = []
    found += [f"crontab: {ln}" for ln in lines
              if "coworker check" in ln and not ln.lstrip().startswith("#")]
    return found


def install(home: Path, platform: str | None = None, environ=os.environ) -> list[str]:
    """Write the service files and start them. Returns lines to show the user."""
    system = _system(platform)
    if not coworker_path(home).exists():
        raise ServiceError(f"{coworker_path(home)} does not exist; start a Claude Code "
                           "session with the walter-worker plugin first, or run the installer.")
    logs_dir(home).mkdir(parents=True, exist_ok=True)
    if system == "systemd":
        folder = systemd_dir(home)
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in systemd_units(home, environ).items():
            (folder / name).write_text(text)
        _systemctl("daemon-reload")
        _systemctl("enable", SD_DASHBOARD, SD_TIMER)
        # restart, not start: a second install applies changed files to a running service
        _systemctl("restart", SD_DASHBOARD, SD_TIMER)
    else:
        folder = launchd_dir(home)
        folder.mkdir(parents=True, exist_ok=True)
        for name, data in launchd_plists(home, environ).items():
            (folder / name).write_bytes(data)
            label = name.removesuffix(".plist")
            _run(["launchctl", "bootout", f"{_domain()}/{label}"], check=False)
            _run(["launchctl", "bootstrap", _domain(), str(folder / name)])
    out = [f"Dashboard: http://127.0.0.1:{DASHBOARD_PORT} (log {logs_dir(home) / 'dashboard.log'})",
           f"coworker check: every {CHECK_EVERY_MINUTES} minutes "
           f"(log {logs_dir(home) / 'harness-check.log'})"]
    if system == "systemd" and not (Path("/var/lib/systemd/linger") / pwd.getpwuid(os.getuid()).pw_name).exists():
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


def remove(home: Path, platform: str | None = None) -> list[Path]:
    """Stop and delete every service `install` wrote. Returns the deleted files."""
    files = installed_units(home, platform)
    if not files:
        return []
    if _system(platform) == "systemd":
        names = [f.name for f in files if f.name != SD_CHECK]
        if names:
            _systemctl("disable", "--now", *names, check=False)
        _systemctl("stop", SD_CHECK, check=False)
        for f in files:
            f.unlink()
        _systemctl("daemon-reload", check=False)
    else:
        for f in files:
            _run(["launchctl", "bootout", f"{_domain()}/{f.stem}"], check=False)
            f.unlink()
    return files


def status(home: Path, platform: str | None = None) -> list[dict]:
    """One entry per service: name, installed, state, file.

    state is systemctl's `is-active` word on Linux (active, inactive, failed, ...)
    and on macOS `running`, `loaded` or `not loaded`; "-" when not installed.
    """
    system = _system(platform)
    out = []
    if system == "systemd":
        for name, unit in (("dashboard", SD_DASHBOARD), ("check", SD_TIMER)):
            f = systemd_dir(home) / unit
            state = "-"
            if f.is_file():
                state = _systemctl("is-active", unit, check=False).stdout.strip() or "unknown"
            out.append({"name": name, "installed": f.is_file(), "state": state, "file": str(f)})
    else:
        for name, label in (("dashboard", LD_DASHBOARD), ("check", LD_CHECK)):
            f = launchd_dir(home) / f"{label}.plist"
            state = "-"
            if f.is_file():
                r = _run(["launchctl", "print", f"{_domain()}/{label}"], check=False)
                state = ("not loaded" if r.returncode != 0
                         else "running" if "state = running" in r.stdout else "loaded")
            out.append({"name": name, "installed": f.is_file(), "state": state, "file": str(f)})
    return out
