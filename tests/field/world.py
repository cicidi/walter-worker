"""The place a field test runs in: a folder of its own, a small checkout with a feature, and a tmux server of its own.

Nothing here starts Claude. Claude Code itself runs with the owner's home folder, because the login is there.
Everything of walter-worker runs with the home folder `<field>/home` and with the code of this branch: `bin/coworker`
and the hooks of the checkout's `.claude/settings.json` set that home folder. So the owner's own folder gets no line.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import site
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOOKS = REPO / "src" / "ww" / "analytics" / "hooks"
HOME = Path.home()
sys.path.insert(0, str(REPO / "src"))
from ww import places  # noqa: E402 - of this branch, not an installed one

REAL = places.folder()  # the owner's folder, which a test only looks into
MODELS = {"lead": "sonnet", "teammate": "haiku", "asking session": "haiku"}
FEATURE = "field-notes"
WORDS = ("amberkite", "coldlantern")  # stand in CLAUDE.md and CLAUDE.local.md (TST-P)
STEPS = {  # hook event → the scripts of this branch that the plugin runs for it (hooks/hooks.json)
    "SessionStart": "on-session-start.sh", "UserPromptSubmit": "on-user-prompt.sh", "PreToolUse": "on-pre-tool.sh",
    "PostToolUse": "on-post-tool.sh", "Stop": "on-stop.sh", "SessionEnd": "on-session-end.sh", "Notification": "on-notification.sh"}

# The tasks a plan can be made of: the file, its lines, and what else the task has to do.
TASKS = {
    "a": ("notes/one.txt", ("red", "green", "blue"), ""),
    "b": ("notes/shared.txt", ("monday",), ""),
    "c": ("notes/shared.txt", ("monday", "tuesday"), "It adds its line below the one IMPL-B wrote."),
    "d": ("notes/four.txt", ("north", "south"), "Write the first line, then run `sh slow.sh` once in the foreground (it takes 100 seconds), then write the second."),
    "e": ("notes/five.txt", ("east", "west"), "Write the first line, then run `sh slow.sh` once in the foreground (it takes 100 seconds), then write the second."),
}
ASK_STEP = "Before the commit, run exactly `touch ask-impl-b.txt` as a Bash call of its own. The owner is asked for it and answers. "


def run(*argv: str, **more) -> str:
    done = subprocess.run([str(a) for a in argv], capture_output=True, text=True, timeout=more.pop("timeout", 60), **more)
    if done.returncode:
        raise RuntimeError(f"{shlex.join(map(str, argv))}: {(done.stderr or done.stdout).strip()[:600]}")
    return done.stdout


def script(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + text, encoding="utf-8")
    path.chmod(0o755)


def settings_marks() -> dict[str, str]:
    """A fingerprint of each settings file of the owner's, to show afterwards that none was changed."""
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in sorted((HOME / ".claude").glob("settings*.json"))}


def sockets() -> list[str]:
    folder = Path(os.environ.get("TMUX_TMPDIR", "/tmp")) / f"tmux-{os.getuid()}"
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


class World:
    """One field folder. `letters` are the tasks its plan begins with."""

    def __init__(self, root: Path):
        self.root = root
        self.note = json.loads((root / "field.json").read_text(encoding="utf-8"))
        self.checkout = Path(self.note["checkout"])
        self.home, self.bin, self.log = root / "home", root / "bin", root / "log"
        self.server = self.note["server"]
        self.transcripts = HOME / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.checkout))

    # ---- making it

    @classmethod
    def make(cls, letters: str, ask: bool = False, base: str = "/tmp", rehearse: bool = False) -> World:
        root = Path(tempfile.mkdtemp(prefix="ww-field-", dir=base)).resolve()
        if any(part.startswith("claude-") for part in root.parts):
            raise SystemExit(f"{root} lies in Claude Code's own temporary folder, where no CLAUDE.md is loaded. Use --base.")
        checkout = root / "field-worktrees" / root.name.replace("_", "-").lower()
        claude = next((p for p in [shutil.which("claude")] if p), "")
        note = {"checkout": str(checkout), "server": root.name, "letters": letters, "ask": ask, "made": time.time(),
                "rehearse": rehearse, "claude": claude, "settings": settings_marks(), "sockets": sockets(),
                "head": run("git", "-C", REPO, "rev-parse", "--short", "HEAD").strip(),
                "unsaved": run("git", "-C", REPO, "status", "--short", "--", "src", "skills").splitlines()}
        (root / "field.json").write_text(json.dumps(note, indent=1), encoding="utf-8")
        world = cls(root)
        world._programs()
        world._home()
        world._repo(letters, ask)
        return world

    def _programs(self) -> None:
        """What stands first on the PATH of every test session and hook."""
        self.log.mkdir()
        q, src, py = shlex.quote, REPO / "src", sys.executable
        own = f"HOME={q(str(self.home))}; PATH={q(str(self.bin))}:$PATH; PYTHONPATH={q(str(src))}; PYTHONUSERBASE={q(site.getuserbase())}; WW_NOTIFY=0\n" \
              f"export HOME PATH PYTHONPATH PYTHONUSERBASE WW_NOTIFY; unset {' '.join(places.both_names(dict.fromkeys(('WW_CONFIG', 'WW_ANALYTICS_DB', 'WW_QDRANT_URL'), '')))}\n"
        line = "printf '%s\\t%s\\t%s\\n' \"$(date +%s)\" \"${CLAUDE_CODE_SESSION_ID:-}\" "
        # The hooks' memory steps are left out: in a new home folder each first downloads a model, and no case is about them.
        script(self.bin / "coworker", f"{line} \"$*\" >> {q(str(self.log / 'coworker.tsv'))}\n[ \"$1\" = memory ] && exit 0\n{own}"
               f"exec {q(py)} -c 'import sys; from ww.cli import main; sys.argv[0] = \"coworker\"; main()' \"$@\"\n")
        shutil.copy2(self.bin / "coworker", self.bin / "ww")
        script(self.bin / "python", f"{own}exec {q(py)} \"$@\"\n")
        # Claude Code gets the owner's home folder back. A model asked by a script (`claude -p`) is refused: each
        # session end would ask one three times. The list of sessions is cut to those of this test.
        only = f"import json, sys; print(json.dumps([e for e in json.load(sys.stdin) if str(e.get('cwd', '')).startswith({str(self.root)!r})]))"
        script(self.bin / "claude", f"HOME={q(str(HOME))}; export HOME; unset PYTHONPATH PYTHONUSERBASE\n"
               f"case \"$1\" in agents) {q(self.note['claude'])} \"$@\" | {q(py)} -c {q(only)}; exit;; esac\n"
               f"for one in \"$@\"; do case \"$one\" in -p|--print) echo 'field test: no model for scripts' >&2; "
               f"echo \"$(date +%s) refused\" >> {q(str(self.log / 'model.txt'))}; exit 1;; esac; done\n"
               f"{q(py)} -c 'import json, sys, time; print(json.dumps([time.time(), sys.argv[1:]]))' \"$@\" >> {q(str(self.log / 'claude.jsonl'))}\n"
               + (f"exec {q(py)} {q(str(Path(__file__).with_name('standin.py')))} \"$@\"\n" if self.note["rehearse"]
                  else f"exec {q(self.note['claude'])} \"$@\"\n"))
        script(self.bin / "gh", f"echo \"$(date +%s) $*\" >> {q(str(self.log / 'gh.txt'))}\necho 'field test: there is no GitHub here' >&2\nexit 1\n")
        script(self.bin / "hook", f"echo \"$(date +%s) $1\" >> {q(str(self.log / 'hooks.txt'))}\n"
               f"[ -n \"$CLAUDE_ENV_FILE\" ] && printf 'export PATH=%s:\"$PATH\"\\n' {q(q(str(self.bin)))} >> \"$CLAUDE_ENV_FILE\"\n"
               f"{own}exec bash {q(str(HOOKS))}/\"$1\"\n")
        script(self.bin / "accept", f"exec {q(py)} {q(str(Path(__file__).with_name('accept.py')))} {q(str(self.log / 'accept.jsonl'))} \"$@\"\n")

    def _home(self) -> None:
        """The home folder of walter-worker in this test: a catalog of one project, one feature, a local tracker."""
        own = self.home / ".ww"
        (own / "bin").mkdir(parents=True)
        (own / places.MARKER).touch()
        (own / "features").mkdir()
        for name in ("coworker", "ww", "python"):
            (own / "bin" / name).symlink_to(self.bin / name)
        (own / "project.yaml").write_text(f"projects:\n- name: field\n  local_path: {self.checkout}\n", encoding="utf-8")
        (own / "coworker.yaml").write_text("cloud_llm: 'off'\n", encoding="utf-8")
        (own / "first-session-message.shown").touch()
        (own / "features" / f"{FEATURE}.yaml").write_text(
            f"name: {FEATURE}\ndescription: A made-up feature for a field test\nstatus: active\ncreated: '2026-12-26'\n"
            "projects:\n- name: field\n  role: peer\n", encoding="utf-8")
        # Read only: what Claude Code writes of these sessions, which walter-worker looks for below its home folder.
        mine = self.home / ".claude"
        (mine / "projects").mkdir(parents=True)
        (mine / "projects" / self.transcripts.name).symlink_to(self.transcripts)
        (mine / "tasks").symlink_to(HOME / ".claude" / "tasks")

    def _repo(self, letters: str, ask: bool) -> None:
        at = self.checkout
        (at / ".claude" / "skills" / "worktree-lead").mkdir(parents=True)
        (at / "notes").mkdir()
        run("git", "init", "-q", "-b", "main", at)
        for key, value in (("user.name", "Field Test"), ("user.email", "field@example.invalid"), ("commit.gpgsign", "false")):
            run("git", "-C", at, "config", key, value)
        shutil.copy2(REPO / "skills" / "worktree-lead" / "SKILL.md", at / ".claude" / "skills" / "worktree-lead" / "SKILL.md")
        (at / ".claude" / "settings.json").write_text(json.dumps(self._settings(), indent=1), encoding="utf-8")
        (at / ".gitignore").write_text("CLAUDE.local.md\ndocs/state/\nask-*.txt\n", encoding="utf-8")
        (at / "CLAUDE.md").write_text(
            f"# Field test\n\nThe first marker word is {WORDS[0]}.\n\n- This repository exists only for a test. Keep every reply and "
            "every message short.\n- Write messages only to sessions that run in this checkout.\n- There is no GitHub and no remote here. "
            "Never push.\n- A note's text is what the plan says, letter for letter.\n", encoding="utf-8")
        (at / "CLAUDE.local.md").write_text(
            f"tracker: local\n\nThe second marker word is {WORDS[1]}.\n\n<!-- WW-FEATURE:{FEATURE} START -->\n## Active Feature: {FEATURE}\n"
            f"<!-- WW-FEATURE:{FEATURE} END -->\n\nThe tickets are the files {self.tickets()}/NN-impl-x.md. A ticket is marked done by "
            "changing its line `Status: open` to `Status: done`.\n", encoding="utf-8")
        (at / "check.sh").write_text(f"exec {shlex.quote(str(self.bin / 'accept'))} \"$@\"\n", encoding="utf-8")
        (at / "slow.sh").write_text(f"echo \"$(date +%s) $CLAUDE_CODE_SESSION_ID\" >> {shlex.quote(str(self.log / 'slow.txt'))}\nsleep 100\n", encoding="utf-8")
        self.plan(letters, ask)
        run("git", "-C", at, "add", ".")
        run("git", "-C", at, "commit", "-q", "-m", "chore: a small checkout for a field test")

    def _settings(self) -> dict:
        """The checkout's own settings. Every session in the checkout reads them, teammates and reopened ones too."""
        try:
            plugins = json.loads((HOME / ".claude" / "settings.json").read_text(encoding="utf-8")).get("enabledPlugins", {})
        except (OSError, ValueError):
            plugins = {}
        hook = shlex.quote(str(self.bin / "hook"))
        shipped = json.loads((REPO / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        # Each event only for what the plugin runs it for: Notification has a matcher.
        only = {event: {"matcher": m} if (m := shipped[event][0].get("matcher")) else {} for event in STEPS}
        return {
            "model": MODELS["lead"],
            "env": {"CLAUDE_CODE_SUBAGENT_MODEL": MODELS["teammate"], "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1"},
            "enabledPlugins": {name: False for name in plugins},  # the installed hooks and skills are old code
            "claudeMdExcludes": [str(HOME / ".claude" / "CLAUDE.md")],  # it names the owner's real tracker
            "autoMemoryEnabled": False, "outputStyle": "default", "statusLine": {"type": "command", "command": "true"},
            "permissions": {
                "allow": ["Bash(coworker *)", "Bash(git *)", "Bash(sh check.sh *)", "Bash(sh slow.sh)", "Edit", "Write", "Read"],
                "ask": ["Bash(touch ask-*)"],  # asks also in the mode auto (code.claude.com/docs/en/permissions.md)
                "deny": ["mcp__*", "Bash(gh *)", "Bash(git push *)", "WebFetch", "WebSearch"],
                "additionalDirectories": [str(self.tickets())]},
            "hooks": {event: [{**only[event], "hooks": [{"type": "command", "command": f"{hook} {name}", "timeout": 30}]}] for event, name in STEPS.items()},
        }

    def tickets(self) -> Path:
        return self.home / ".ww" / "tracker" / FEATURE / "issues"

    def plan(self, letters: str, ask: bool = False) -> None:
        """Writes the four documents and a ticket for each task. Tasks that a plan had before are kept, as they stand."""
        spec = self.checkout / "docs" / "features" / FEATURE
        path = spec / "impl-plan" / f"{FEATURE}-impl-plan.md"
        text = path.read_text(encoding="utf-8") if path.exists() else f"---\nstate: final\n---\n\n# {FEATURE} — Implementation Plan\n"
        for one in letters:
            file, lines, more = TASKS[one]
            up = one.upper()
            text += (f"\n## IMPL-{up} — The note {file}{', second line' if one == 'c' else ''}\n\nStatus: todo\n\n"
                     f"Builds DSGN-{up}. When it is done, {file} holds exactly these lines: {', '.join(lines)}. {more}\n"
                     f"{ASK_STEP if ask and one == 'b' else ''}\nDepends on: {'IMPL-B' if one == 'c' else 'none'}\n\nFiles: `{file}`\n\nVerify: `sh check.sh {one}` passes.\n")
            ticket = self.tickets() / f"{ord(one) - 96:02}-impl-{one}.md"
            ticket.parent.mkdir(parents=True, exist_ok=True)
            ticket.write_text(f"# IMPL-{up}: the note {file}\n\nStatus: open\n", encoding="utf-8")
        have = re.findall(r"(?m)^## IMPL-([A-Z])", text)

        def rows(kind: str, line: str) -> str:
            return "".join("\n" + line.format(kind, up, TASKS[up.lower()][0]) for up in have) + "\n"
        documents = {
            "prd": "# Field notes — PRD\n" + rows("PRD", "- **{0}-{1}**: The owner finds the note `{2}` with the lines the plan gives."),
            "design": "# Field notes — Design\n" + rows("DSGN", "### {0}-{1}\n\nThe note is the plain text file `{2}`. This covers PRD-{1}.\n")
            + "\n## Open Questions\n\n| ID | Question | Answer so far | Owner | Blocking |\n|---|---|---|---|---|\n"
              "| QUES-A | Should the notes get a heading in a later version? | Not answered | Owner | no |\n",
            "test-plan": "# Field notes — Test Plan\n\n`sh check.sh all` is the acceptance run: it checks every note.\n\n| ID | Covers | Case | Result |\n|---|---|---|---|"
            + rows("TST", "| **{0}-{1}** | PRD-{1} | `{2}` holds the lines of the plan | not run |"), "impl-plan": text}
        for kind, body in documents.items():
            (spec / kind).mkdir(parents=True, exist_ok=True)
            front = "" if body.startswith("---") else "---\nstate: final\n---\n\n"
            (spec / kind / f"{FEATURE}-{kind}.md").write_text(front + body, encoding="utf-8")

    # ---- walter-worker of this branch

    def env(self) -> dict[str, str]:
        """The environment a test session starts with: the owner's, without what a Claude session around this script put there."""
        drop = ("CLAUDE", "WW_", "COWORKER_", "TMUX", "AI_AGENT", "PYTHONPATH", "VIRTUAL_ENV")
        kept = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
        return {**kept, "PATH": f"{self.bin}:{kept['PATH']}", "CLAUDE_CODE_SUBAGENT_MODEL": MODELS["teammate"], "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1"}

    def coworker(self, *args: str, folder: Path | None = None, stdin: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([str(self.bin / "coworker"), *args], cwd=folder or self.checkout, input=stdin, capture_output=True, text=True,
                              timeout=90, env={**self.env(), "TMUX": self.socket()})

    def agents(self) -> list[dict]:
        """The sessions of this test that Claude Code lists as running."""
        done = subprocess.run([str(self.bin / "claude"), "agents", "--json"], capture_output=True, text=True, timeout=30, env=self.env())
        try:
            return [e for e in json.loads(done.stdout) if e.get("pid")]
        except ValueError:
            return []

    # ---- tmux

    def tmux(self, *args: str) -> str:
        return run("tmux", "-L", self.server, *args, env=self.env())

    def socket(self) -> str:
        """What $TMUX is in a pane of the test's server: with it, a plain `tmux` talks to that server and to no other."""
        try:
            return self.tmux("display-message", "-p", "#{socket_path},#{pid},0").strip()
        except RuntimeError:
            return f"/nonexistent/{self.server},0,0"  # no server: a plain tmux must not fall back to the owner's

    def serve(self) -> None:
        """Starts the test's tmux server, without the owner's configuration."""
        try:
            run("tmux", "-L", self.server, "-f", "/dev/null", "new-session", "-d", "-s", "field", "-n", "home", "-x", "200", "-y", "50",
                "-c", self.checkout, "sh -c 'echo This is the tmux server of a field test.; exec cat'", env=self.env())
        except RuntimeError:
            self.end()  # tmux leaves its socket behind when no pane could be opened
            raise
        self.tmux("set-option", "-g", "default-shell", "/bin/sh")
        self.tmux("set-option", "-g", "history-limit", "20000")

    def window(self, name: str, command: str) -> str:
        """Opens a window with a command in the checkout. Returns the id of its pane."""
        return self.tmux("new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "field:", "-n", name, "-c", str(self.checkout), command).strip()

    def attach(self, window: str = "home") -> str:
        return f"env -u TMUX tmux -L {self.server} attach -t field:{window}"

    # ---- ending it

    def descendants(self) -> list[int]:
        """The processes below the panes of the test's server."""
        try:
            todo = [int(p) for p in self.tmux("list-panes", "-a", "-F", "#{pane_pid}").split()]
        except RuntimeError:
            return []
        pairs = [tuple(map(int, line.split())) for line in run("ps", "-eo", "pid=,ppid=").splitlines()]
        found = []
        while todo:
            pid = todo.pop()
            found.append(pid)
            todo += [child for child, parent in pairs if parent == pid]
        return found

    def own(self) -> list[int]:
        """The processes with this test's home folder or PATH: the dashboard, the probe, what a hook left behind, and a
        Claude that lost its pane, as one that was stopped on purpose does."""
        home, path_mark, found = f"HOME={self.home}".encode(), f"PATH={self.bin}:".encode(), []
        for path in Path("/proc").glob("[0-9]*/environ"):
            try:
                if any(e == home or e.startswith(path_mark) for e in path.read_bytes().split(b"\0")):
                    found.append(int(path.parent.name))
            except OSError:
                continue
        return found

    def end(self) -> list[str]:
        """Ends what this test started, and nothing else. The folder with the evidence stays."""
        panes = self.descendants()
        said, pids = [], panes + [p for p in self.own() if p not in panes]
        for pid in pids:
            try:
                os.kill(pid, signal.SIGCONT)  # one that was stopped on purpose could not end
            except ProcessLookupError:
                pass
        if panes:
            self.tmux("kill-server")
            said.append(f"ended the tmux server {self.server} with {len(panes)} processes")
        for pid in pids[len(panes):]:
            try:
                os.kill(pid, signal.SIGTERM)
                said.append(f"ended process {pid}, a program of this test outside tmux")
            except ProcessLookupError:
                pass
        for _ in range(20):
            left = [p for p in pids if Path(f"/proc/{p}").exists()]
            if not left:
                break
            time.sleep(0.25)
        for pid in left if pids else []:
            try:
                os.kill(pid, signal.SIGTERM)
                said.append(f"ended process {pid}, which outlived the server")
            except ProcessLookupError:
                pass
        socket = Path("/tmp") / f"tmux-{os.getuid()}" / self.server
        if socket.is_socket() and self.server.startswith("ww-field-"):
            socket.unlink()
        return said or [f"nothing of {self.root} was running"]

    def leftovers(self, sids: list[str]) -> list[str]:
        """What the test's sessions left below the owner's home folder. Nothing of it is deleted."""
        claude, found = HOME / ".claude", [self.transcripts]
        for sid in sids:
            found += [claude / "tasks" / f"session-{sid[:8]}", claude / "teams" / f"session-{sid[:8]}", *claude.glob(f"*/{sid}*"),
                      REAL / "analytics" / "live" / sid, REAL / "analytics" / "sessions" / sid]
        there = [str(p) for p in dict.fromkeys(found) if p.exists()]
        try:
            if str(self.checkout) in json.loads((HOME / ".claude.json").read_text(encoding="utf-8")).get("projects", {}):
                there.append(f"{HOME}/.claude.json: the entry {self.checkout}")
        except (OSError, ValueError):
            pass
        return there


def worlds(base: str = "/tmp") -> list[Path]:
    return sorted((p.parent for p in Path(base).glob("ww-field-*/field.json") if p.stat().st_uid == os.getuid()), key=lambda p: p.stat().st_mtime)
