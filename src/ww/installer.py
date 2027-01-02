"""The one installer of coworker (DSGN-B).

It builds `~/.ww/tools/<build>/` with `uv tool install` and points
`~/.ww/bin/coworker` and `~/.ww/bin/python` at it. ~/.ww stands for our folder
here: on a machine that has not moved it is the older one (places.py). It runs before any
coworker exists, on systems whose own Python may be 3.9 or missing, so it uses the
standard library only and is started by `setup/coworker-installer.sh` as
`uv run --no-project --python ">=3.11" python -I installer.py ...`.
`ww self-install` imports it.

Calls
  installer.py plugin --self-root DIR --session-source S
      Session start of the walter-worker plugin. Runs only when S is `startup`.
      Builds from DIR for an installed Codex plugin. For Claude Code, uses the
      version in installed_plugins.json and falls back to DIR.
  installer.py script --source DIR [--commit SHA]
      The opencode/cursor script, on install and update. SHA defaults to DIR's HEAD.
  installer.py editable --source DIR    (`ww self-install --editable DIR`)
  installer.py install --source DIR     (`ww self-install DIR`)

Rules: build when ~/.ww/bin/coworker is missing or its build lost a part; otherwise rebuild when the
build key (hash of pyproject.toml and src/) differs from build.json's, except over an
editable install. Plugin startup requires proof of a strict upgrade. Script updates
reject known downgrades. `editable` and `install` build unless
the current build is already the one asked for.

Output contract (hooks and the opencode/cursor script read this)
  stdout is empty, or one line holding a JSON object:
      {"status": STATUS, "message": TEXT}      "message" only when there is one
  STATUS is one of
      built     a new build was made and the links switched
      unchanged nothing was built (a message may still be given)
      failed    the build failed; the previous build still works, build.json unchanged
      no-uv     uv was not found (printed by setup/coworker-installer.sh)
  Nothing on stdout means nothing was done and there is nothing to tell.
  TEXT is meant for the user (a hook passes it on as `systemMessage`).
  Exit status: 0 for built and unchanged, 1 for failed and no-uv, 2 for a usage error.
  uv's own output goes to ~/.ww/install.log, never to stdout.
  After `built`, `~/.ww/bin/coworker migrate names` and `service restart` run (best effort, output to
  install.log), so an installed dashboard service runs the new build.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cache
from pathlib import Path

try:
    from . import places
except ImportError:  # run on its own, before the package exists
    from importlib import util as _util

    _spec = _util.spec_from_file_location("places", Path(__file__).with_name("places.py"))
    places = _util.module_from_spec(_spec)
    _spec.loader.exec_module(places)

PACKAGE = "walter-worker"
PLUGIN = "walter-worker"
SHORT_NAME = "ww"                 # a second name of the program (analytics-dashboard ARD-DK)
NAMES = ("coworker", SHORT_NAME)  # the names linked into ~/.local/bin
UV_INSTALL_COMMAND = "curl -LsSf https://astral.sh/uv/install.sh | sh"
_UV_PLACES = ("~/.local/bin/uv", "~/.cargo/bin/uv", "/opt/homebrew/bin/uv")


@dataclass
class Result:
    status: str
    message: str | None = None

    @property
    def code(self) -> int:
        return 1 if self.status in ("failed", "no-uv") else 0

    def line(self) -> str | None:
        """The stdout line of the output contract, or None for nothing."""
        if self.status != "built" and not self.message:
            return None
        out = {"status": self.status}
        if self.message:
            out["message"] = self.message
        return json.dumps(out)


def no_uv_message() -> str:
    return ("walter-worker needs uv to build its program. Install uv with "
            f"`{UV_INSTALL_COMMAND}`, then start a new session.")


def find_uv(home: Path) -> str | None:
    """uv from $WW_UV, the PATH, or the places its installers use."""
    given = places.env("WW_UV")
    if given and os.access(given, os.X_OK):
        return given
    found = shutil.which("uv")
    if found:
        return found
    for place in _UV_PLACES:
        path = Path(place.replace("~", str(home), 1))
        if os.access(path, os.X_OK):
            return str(path)
    return None


def build_key(source: Path) -> str:
    """Hash of pyproject.toml and the src/ tree: path and content of each file."""
    files = [source / "pyproject.toml"]
    for dirpath, dirnames, filenames in os.walk(source / "src"):
        dirnames[:] = [d for d in dirnames
                       if d != "__pycache__" and not d.endswith(".egg-info")]
        files += [Path(dirpath) / f for f in filenames if not f.endswith(".pyc")]
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda p: p.relative_to(source).as_posix()):
        data = path.read_bytes()
        digest.update(f"{path.relative_to(source).as_posix()}\0{len(data)}\0".encode())
        digest.update(data)
    return digest.hexdigest()


def is_source(path: Path | None) -> bool:
    return bool(path) and (path / "pyproject.toml").is_file() and (path / "src").is_dir()


def _claude_plugins_dir(home: Path) -> Path:
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")
    return config / "plugins"


def _plugin_entries(home: Path) -> dict[str, list[dict]]:
    """Every installed plugin of Claude Code by its key (name@marketplace), the user's installs first."""
    try:
        plugins = json.loads((_claude_plugins_dir(home) / "installed_plugins.json").read_text()).get("plugins", {})
        return {name: sorted((value if isinstance(value, list) else [value]), key=lambda e: e.get("scope") != "user")
                for name, value in plugins.items()}
    except (OSError, ValueError, AttributeError):
        return {}


def installed_plugins(home: Path) -> dict[str, dict]:
    """The installed plugins that come from the marketplace walter-worker, by name."""
    return {name.split("@")[0]: entries[0] for name, entries in _plugin_entries(home).items()
            if name.endswith(f"@{PLUGIN}") and entries}


def installed_plugin(home: Path) -> tuple[Path | None, str | None]:
    """installPath and commit of the walter-worker plugin Claude Code has installed."""
    for entry in [e for name, entries in _plugin_entries(home).items() if name.split("@")[0] == PLUGIN for e in entries]:
        path = entry.get("installPath")
        if path and is_source(Path(path)):  # an empty path would be the folder the session is in
            return Path(path), entry.get("gitCommitSha")
    return None, None


def git_head(source: Path) -> str | None:
    if not (source / ".git").exists():
        return None
    try:
        r = subprocess.run(["git", "-c", "safe.bareRepository=explicit", "-C", str(source), "rev-parse", "HEAD"],
                           capture_output=True, text=True)
    except OSError:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _commit_id(value: str | None) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value))


def is_older(new: str | None, old: str | None, repos: list[Path | None]) -> bool:
    """True when commit `new` is a strict ancestor of `old` in one of the repos."""
    if not _commit_id(new) or not _commit_id(old) or new == old:
        return False
    for repo in repos:
        if not repo or not (repo / ".git").exists():
            continue
        try:
            r = subprocess.run(["git", "-c", "safe.bareRepository=explicit", "-C", str(repo), "merge-base", "--is-ancestor", new, old],
                               capture_output=True)
        except OSError:
            return False
        if r.returncode == 0:
            return True
    return False


def _fetch_ancestry(marketplace: Path, previous: str, candidate: str) -> bool:
    """Check a shallow marketplace update in a disposable Git repository."""
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        origin = subprocess.run(
            ["git", "-C", str(marketplace), "remote", "get-url", "origin"],
            check=True, capture_output=True, text=True, timeout=3, env=env,
        ).stdout.strip()
        with tempfile.TemporaryDirectory(prefix="ww-upgrade-") as directory:
            git = ["git", "-C", directory]
            object_format = "sha256" if len(candidate) == 64 else "sha1"
            subprocess.run([*git, "init", "-q", "--template=", f"--object-format={object_format}"],
                           check=True, capture_output=True, timeout=3, env=env)
            subprocess.run(
                [*git, "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
                 "-c", "protocol.ssh.allow=always", "-c", "protocol.file.allow=always",
                 "fetch", "--no-tags", "--no-recurse-submodules", "--", origin, candidate],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, timeout=15, env=env,
            )
            return subprocess.run([*git, "merge-base", "--is-ancestor", previous, candidate],
                                  capture_output=True, timeout=3, env=env).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# Legacy startup hooks only honor a truthy "editable" as a veto on replacement.
# Distinguish managed builds from true editable installs when reading either format.
_MANAGED = "managed"


def _raw_build() -> dict:
    try:
        data = json.loads((places.folder() / "build.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def read_build(home: Path) -> dict:
    data = _raw_build()
    if data.get("editable") == _MANAGED:
        data["editable"] = False
    return data


def works(home: Path) -> bool:
    """Whether bin/coworker in our folder leads to a program whose Python is there too."""
    program = Path(os.path.realpath(places.folder() / "bin" / "coworker"))
    return program.exists() and (program.parent / "python").exists()


def needs_build(mode: str, home: Path, build: dict, key: str,
                commit: str | None, source: Path,
                verify_export: Callable[[str | None], bool] | None = None) -> bool:
    if mode in ("editable", "install"):
        return True
    if not works(home):
        return True
    if build.get("editable") or build.get("build_key") == key:
        return False
    old_source = Path(build["source"]) if build.get("source") else None
    if mode == "plugin":
        if _current_build(home) == key[:16]:
            return True  # Finish recording an interrupted switch to this exact build.
        # Claude's installed copy can lack .git while its marketplace still has the update's history.
        marketplace = _claude_plugins_dir(home) / "marketplaces" / PLUGIN
        previous = build.get("commit")
        repos = [source, old_source, marketplace]
        return is_older(previous, commit, repos) or (
            verify_export is not None
            and not is_older(commit, previous, repos)
            and verify_export(previous)
        )
    return not is_older(commit, build.get("commit"), [source, old_source])


@contextmanager
def install_lock(home: Path):
    with open(places.make_folder() / "install.lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _replace_link(link: Path, target: Path) -> None:
    """Point `link` at `target` with one rename, so no reader sees it missing."""
    link.parent.mkdir(parents=True, exist_ok=True)
    tmp = link.with_name(f".{link.name}.{os.getpid()}.tmp")
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    tmp.symlink_to(target)
    os.replace(tmp, link)


def _current_build(home: Path) -> str | None:
    """Folder name under tools/ that bin/coworker in our folder points at."""
    link = places.folder() / "bin" / "coworker"
    if not link.is_symlink():
        return None
    parts = Path(os.readlink(link)).parts
    return parts[-3] if len(parts) >= 3 and parts[-2] == "bin" else None


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(tmp, path)


def build(home: Path, uv: str, source: Path, key: str,
          commit: str | None, editable: bool) -> Result:
    root = places.make_folder()
    tools = root / "tools"
    # An editable build runs the files of its checkout, so two checkouts with the same content are two builds.
    name = hashlib.sha256(f"{key}\0{source}".encode()).hexdigest()[:16] + "-e" if editable else key[:16]
    current = _current_build(home)
    record = {"build_key": key, "build": name, "source": str(source), "commit": commit, "editable": editable or _MANAGED,
              "built_at": datetime.now(timezone.utc).isoformat()}
    if name == current and works(home):
        previous = _raw_build()
        if previous.get("build") == name:
            if not editable and previous.get("editable") != _MANAGED:
                _write_json(root / "build.json", {**previous, "editable": _MANAGED})
            return Result("unchanged")
        _write_json(root / "build.json", record)  # an earlier run was stopped before this line
        return Result("built")
    target = tools / name
    if target.exists():
        shutil.rmtree(target)
    tools.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ,
               UV_TOOL_DIR=str(target), UV_TOOL_BIN_DIR=str(target / "bin"),
               UV_PYTHON_INSTALL_DIR=str(root / "python"),
               UV_PYTHON_BIN_DIR=str(root / "python" / "bin"),
               UV_CACHE_DIR=str(root / "cache" / "uv"))
    cmd = [uv, "tool", "install", "--python", ">=3.11", "--reinstall-package", PACKAGE]
    if editable:
        cmd.append("--editable")
    cmd.append(f"{PACKAGE}[memory] @ {source}")
    log = root / "install.log"
    with open(log, "w") as out:
        out.write(f"{datetime.now(timezone.utc).isoformat()} {shlex.join(cmd)}\n")
        out.flush()
        try:
            rc = subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, env=env).returncode
        except OSError as exc:
            out.write(f"{exc}\n")
            rc = -1
    program = target / "bin" / "coworker"
    venv_python = Path(os.path.realpath(program)).parent / "python"
    if rc != 0 or not program.exists() or not venv_python.exists():
        shutil.rmtree(target, ignore_errors=True)
        before = ("the previous build still works" if current
                  else "it is not installed yet")
        return Result("failed", f"Building walter-worker failed; {before}. Log: {log}")
    # A link to a venv's python does not run in the venv, so the build gets a
    # small wrapper that bin/python in our folder links to.
    wrapper = target / "bin" / "python"
    wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(str(venv_python))} "$@"\n')
    wrapper.chmod(0o755)
    _replace_link(root / "bin" / "python", wrapper)
    _replace_link(root / "bin" / "coworker", program)
    _write_json(root / "build.json", record)
    for old in tools.iterdir():
        if old.name not in (name, current):
            shutil.rmtree(old, ignore_errors=True)
    return Result("built")


#: How uv lets a program begin; the second form is for a path with a space and for a long one.
_BEGINS = re.compile(rb"""\A(#![^\n]*/python[\d.]*|#!/bin/sh\n'''exec' [^\n]+?)(?=\n| "\$0" "\$@"\n)""")


def _isolate(program: Path) -> None:
    """Let Python start the program with -I: without PYTHONPATH and its like, and without the current folder.

    The rule for Codex demands it (walter-worker-swarm DSGN-AB): whoever calls `ww` sets these variables.
    """
    before = program.read_bytes()
    found = _BEGINS.match(before)
    if found and not found[1].endswith(b" -I"):
        tmp = program.with_name(f".{program.name}.{os.getpid()}.tmp")
        tmp.write_bytes(found[1] + b" -I" + before[found.end():])
        tmp.chmod(0o755)
        os.replace(tmp, program)


#: The program that the rule for Codex names (walter-worker-swarm DSGN-AB), beside bin/ww in our folder.
LAUNCHER = "ww-codex"
#: The folders of programs on every system, which the allowed form runs with.
SYSTEM_PATH = "/usr/local/bin:/usr/bin:/bin"


def launcher_text(program: Path) -> str:
    """A launcher for the one form, for this built `ww`: what Python follows also with -I is gone before it begins.

    PYTHONEXECUTABLE and __PYVENV_LAUNCHER__ make Python take another venv, whose .pth files run; a program that Python
    or a hook of the system starts by name, such as apport's `grep`, is found on the PATH. The shell needs no PATH for this.
    With -p, a /bin/sh that is bash reads neither SHELLOPTS, BASH_ENV nor exported functions, which would run code before Python.
    """
    python = program.with_name("python")
    return ("#!/bin/sh -p\n# Written by walter-worker's installer for the rule for Codex. It runs nothing but `ask --from-codex`.\n"
            '[ "$1" = ask ] && [ "$2" = --from-codex ] || { echo "ww-codex: only ask --from-codex" >&2; exit 2; }\n'
            f"unset PYTHONEXECUTABLE __PYVENV_LAUNCHER__\nPATH={SYSTEM_PATH}\nexport PATH\n"
            f'exec {shlex.quote(str(python))} -I {shlex.quote(str(program))} "$@"\n')


def write_launcher(program: Path) -> None:
    """Write the launcher for this built `ww` in one step, when it says something else."""
    launcher = places.folder() / "bin" / LAUNCHER
    text = os.fsencode(launcher_text(program))  # a path need not be UTF-8
    try:
        if launcher.read_bytes() == text and not launcher.is_symlink():
            return
    except OSError:
        pass
    tmp = launcher.with_name(f".{LAUNCHER}.{os.getpid()}.tmp")
    tmp.write_bytes(text)
    tmp.chmod(0o755)
    os.replace(tmp, launcher)


def ensure_short_name(home: Path) -> None:
    """Point bin/ww in our folder at the `ww` of the build that bin/coworker points at, and write the launcher for the rule for Codex.

    It runs at every session start and not only after a build, so a build made
    by an installer from before the name gets its link too. A build without a
    `ww`, from a source before the name, gets none, and an earlier link is removed.
    """
    main = places.folder() / "bin" / "coworker"
    short = places.folder() / "bin" / SHORT_NAME
    if not main.is_symlink():
        return
    built = Path(os.readlink(main)).with_name(SHORT_NAME)
    if built.exists():
        # First -I and the launcher, then the link: no moment in which bin/ww leads to a program without them.
        _isolate(Path(os.path.realpath(built)))
        write_launcher(Path(os.path.realpath(built)))
        if not short.is_symlink() or os.readlink(short) != str(built):
            _replace_link(short, built)
    elif short.is_symlink():
        short.unlink()


def ensure_local_link(home: Path) -> str | None:
    """Link ~/.local/bin/coworker to bin/coworker in our folder when nothing is there (DSGN-B, DSGN-L).

    Anything else already there, a real file or a link to another place, is the
    user's: it is left alone and the message says how to make room. A link of
    ours that says the older name of the folder is made anew. The short
    name `ww` is linked under the same rule (analytics-dashboard ARD-DK).
    """
    ensure_short_name(home)
    notes = [note for name in NAMES if (note := _ensure_local_link(home, name))]
    return " ".join(notes) or None


def local_link(home: Path, name: str = "coworker") -> Path | None:
    """~/.local/bin/<name> when it is our link, by either name of the folder; a real file or another link is not ours."""
    link = home / ".local" / "bin" / name
    return link if places.leads_into(link, "bin") and Path(os.readlink(link)).name == name else None


def renew_local_link(home: Path, name: str, after: Path | None = None, dry_run: bool = False) -> Path | None:
    """Let our link in ~/.local/bin name the folder in use. Returns it when it said another one.

    `after`: the folder a dry run says will be in use.
    """
    link, target = local_link(home, name), (after or places.folder()) / "bin" / name
    if not link or not (places.folder() / "bin" / name).exists() or os.readlink(link) == str(target):
        return None
    if not dry_run:
        _replace_link(link, target)
    return link


def _ensure_local_link(home: Path, name: str) -> str | None:
    target = places.folder() / "bin" / name
    link = home / ".local" / "bin" / name
    if not target.exists():
        # A build from a source without the short name: our own link to it would point at nothing.
        if name == SHORT_NAME and local_link(home, name):
            link.unlink()
        return None
    # First whether something is there, then whether it is a link: another session may make the link in between.
    is_file = link.exists() and not link.is_symlink()
    if link.is_symlink():
        if local_link(home, name):
            try:
                renew_local_link(home, name)
            except OSError:  # it still leads to the program, through the link at the older name
                pass
            return None
        return (f"{link} is a link to {os.readlink(link)}, so terminals, cron and opencode "
                f"run that instead of {target}. Delete it (rm {link}) if it is not yours to "
                "keep; the next fresh session links it.")
    if is_file:
        if name == SHORT_NAME:
            return (f"{link} is a real file of another program, so the short name {name} is "
                    f"not linked; {target} works all the same. Delete it (rm {link}) if it is "
                    "not yours to keep; the next fresh session links it.")
        return (f"{link} is a real file, probably an old pip install, so terminals, cron "
                f"and opencode run it instead of {target}. Delete it (rm {link}); the next "
                "fresh session links it.")
    try:
        _replace_link(link, target)
    except OSError as exc:
        return f"{link} could not be made ({exc.strerror}), so terminals do not find {name}; {target} works all the same."
    return None


def restart_services(home: Path) -> None:
    """Best effort: `migrate names`, then `service restart`, so the dashboard runs the new build (DSGN-G).

    Their output is appended to install.log; a failure never fails the build.
    """
    try:
        with open(places.folder() / "install.log", "a") as out:
            for command in (["migrate", "names"], ["service", "restart"]):
                subprocess.run([str(places.folder() / "bin" / "coworker"), *command],
                               stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                               timeout=60)
    except (OSError, subprocess.SubprocessError):
        pass


def run(mode: str, home: Path, source: Path | None = None, commit: str | None = None,
        session_source: str | None = None, self_root: Path | None = None) -> Result:
    try:
        return _run(mode, home, source, commit, session_source, self_root)
    except OSError as exc:  # a full disk, a folder that cannot be written
        return Result("failed", f"Building walter-worker failed: {exc}.")


def _run(mode: str, home: Path, source: Path | None, commit: str | None,
         session_source: str | None, self_root: Path | None) -> Result:
    installed_source = None
    if mode == "plugin":
        if session_source != "startup":
            return Result("unchanged")
        codex_home = Path(os.environ.get("CODEX_HOME") or home / ".codex")
        codex_cache = codex_home / "plugins" / "cache" / PLUGIN / PLUGIN
        source, commit = self_root, None
        if self_root is None or self_root.resolve().parent != codex_cache.resolve():
            installed_source, commit = installed_plugin(home)
            source = installed_source or self_root
    if not is_source(source):
        return Result("failed", f"{source} is not a walter-worker source folder.")
    source = source.resolve()
    if commit is None:
        commit = git_head(source)
    key = build_key(source)
    editable = mode == "editable"
    marketplace = _claude_plugins_dir(home) / "marketplaces" / PLUGIN
    ancestry_unverified = False

    @cache
    def verify_export(previous: str | None) -> bool:
        nonlocal ancestry_unverified
        if (installed_source is None or (source / ".git").exists()
                or not _commit_id(previous) or not _commit_id(commit) or previous == commit
                or not (marketplace / ".git" / "shallow").is_file()):
            return False
        ancestry_unverified = not _fetch_ancestry(marketplace, previous, commit)
        return not ancestry_unverified

    result = Result("unchanged")
    if needs_build(mode, home, read_build(home), key, commit, source, verify_export):
        uv = find_uv(home)
        if uv is None:
            return Result("no-uv", no_uv_message())
        with install_lock(home):
            if needs_build(mode, home, read_build(home), key, commit, source, verify_export):
                result = build(home, uv, source, key, commit, editable)
    elif mode == "script" and read_build(home).get("editable"):
        result = Result("unchanged", "walter-worker is an editable install; it was not rebuilt.")
    elif ancestry_unverified:
        result = Result("unchanged", "Could not verify the walter-worker plugin upgrade. "
                        "Run `ww self-install /path/to/current/walter-worker` from a trusted checkout.")
    note = ensure_local_link(home)
    if result.status == "built":
        restart_services(home)
    if note:
        result.message = f"{result.message} {note}" if result.message else note
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="installer.py", description=__doc__.split("\n")[0])
    parser.add_argument("mode", choices=["plugin", "script", "editable", "install"])
    parser.add_argument("--source", type=Path)
    parser.add_argument("--commit")
    parser.add_argument("--session-source")
    parser.add_argument("--self-root", type=Path)
    args = parser.parse_args(argv)
    if args.mode != "plugin" and args.source is None:
        args.source = args.self_root
    if args.mode == "plugin" and args.self_root is None:
        parser.error("plugin mode needs --self-root")
    if args.source is None and args.mode != "plugin":
        parser.error(f"{args.mode} mode needs --source")
    result = run(args.mode, Path.home(), source=args.source, commit=args.commit,
                 session_source=args.session_source, self_root=args.self_root)
    line = result.line()
    if line:
        print(line)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
