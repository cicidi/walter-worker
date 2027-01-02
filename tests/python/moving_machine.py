"""An invented machine for the tests of `ww upgrade`: a home folder with a catalog, and nothing of the real one."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from ww import backup, cli_check, config, move_files, places
from ww.cli import main
from ww.dashboard import live

ROOT = Path(__file__).resolve().parents[2]
NEW, OLD, SHARED, CLAUDE = "AGENTS.local.md", "CLAUDE.local.md", "AGENTS.md", "CLAUDE.md"


def git(folder, *args, check=True, **more):
    return subprocess.run(["git", "-C", str(folder), *args], check=check, capture_output=True, text=True, **more).stdout


def status(folder):
    return git(folder, "status", "--porcelain")


def write(path, text=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def tree_of(*folders):
    """Every file, link and folder below, with what is in it."""
    return {str(p): os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None
            for folder in folders for p in sorted(Path(folder).rglob("*"))}


class Machine:
    def __init__(self, home):
        self.home, self.projects = home, []
        self.plugin = home / ".claude/plugins/cache/walter-worker/walter-worker/new"
        write(self.plugin / "hooks/hooks.json", (ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))
        self.installed(self.plugin)
        write(home / ".claude/settings.json", "{}")
        (home / ".claude/sessions").mkdir()

    def installed(self, *roots):
        write(self.home / ".claude/plugins/installed_plugins.json",
              json.dumps({"plugins": {"walter-worker@walter-worker": [{"installPath": str(root)} for root in roots]}}))

    def project(self, name="app", kind="", files=(), at=None, catalog=True):
        """A repository with these files in its first commit, in the catalog."""
        folder = self.home / (at or f"project/{name}")
        folder.mkdir(parents=True)
        git(folder, "init", "-q", "-b", "main")
        for path, text in dict(files).items():
            write(folder / path, text)
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "--allow-empty", "-m", "first")
        if catalog:
            self.listed(name, folder, kind)
        return folder

    def listed(self, name, folder, kind="", **more):
        self.projects.append({"name": name, "local_path": str(folder), **({"kind": kind} if kind else {}), **more})
        places.mkdir(places.folder())
        config.PROJECT_CATALOG_PATH.write_text(config._yaml({"projects": self.projects}), encoding="utf-8")

    def worktree(self, folder, name):
        target = folder.parent / f"{folder.name}-worktrees" / name
        git(folder, "worktree", "add", "-q", "-b", name, str(target))
        return target

    def session(self, sid, *marks, agent=""):
        """A session that runs, and the marks its start left."""
        folder = places.folder() / "analytics/sessions" / sid
        if agent:
            write(places.folder() / "analytics/live" / sid, f"state=idle\nagent={agent}\nlast=9999999999\ncwd=/x\n")
        else:
            write(self.home / ".claude/sessions" / f"{sid}.json", json.dumps({"pid": os.getpid(), "sessionId": sid, "cwd": "/x"}))
        for mark in marks:
            write(folder / f"private-{mark}")

    def upgrade(self, *args, code=0, input=None):
        # never the catalog, the backups or the git settings of who runs the tests, also after a monkeypatch.undo()
        assert config.PROJECT_CATALOG_PATH.is_relative_to(self.home) and backup.BACKUP_ROOT.is_relative_to(self.home) \
            and Path.home() == self.home and os.environ.get("GIT_CONFIG_GLOBAL") == os.devnull, "the upgrade would run on this machine"
        done = CliRunner().invoke(main, ["upgrade", *args], input=input)
        assert done.exit_code == code, (done.output, done.exception)
        return done.output

    def backups(self, label="project-files"):
        return sorted((places.folder() / "backups").glob(f"*-{label}"))


@pytest.fixture
def machine(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME", *places.old_variables()):
        monkeypatch.delenv(name, raising=False)
    for name, value in (("GIT_CONFIG_GLOBAL", os.devnull), ("GIT_CONFIG_SYSTEM", os.devnull), ("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@t"),
                        ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "t@t")):
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(config, "GLOBAL_DIR", home / ".ww")
    monkeypatch.setattr(config, "PROJECT_CATALOG_PATH", home / ".ww/project.yaml")
    monkeypatch.setattr(config, "GLOBAL_CONFIG", home / ".ww/coworker.yaml")
    monkeypatch.setattr(backup, "BACKUP_ROOT", home / ".ww/backups")
    monkeypatch.setattr(backup, "_made", {})
    monkeypatch.setattr(live, "_processes", lambda: [["1", "0", "?", "1", "init"]])  # not the sessions of who runs this
    monkeypatch.setattr(cli_check, "_old_claude", lambda home: "")
    monkeypatch.setattr(move_files, "_is_terminal", lambda: False)
    places.make_folder()
    return Machine(home)
