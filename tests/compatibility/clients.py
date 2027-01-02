"""Claude Code, Codex and OpenCode at work side by side, without a model and without the clients.

A `World` is a home of its own with a tmux server, a database, a dashboard and stand-ins for the programs that reach
the network. A `Session` says what one client does: each of its methods adds steps for the stand-in in its pane, and
what has to be recorded of them. The payloads, the transcripts and the screens are those of the real clients, from
tests/fixtures/client-events-v1.json. What runs is the plugin: the hooks as it registers them, the importer, the Live
page. test_clients_together.py asks whether all of it is right, measure.py how long it takes.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = json.loads((ROOT / "tests/fixtures/client-events-v1.json").read_text(encoding="utf-8"))
STANDIN = Path(__file__).with_name("standin.py")
DRIVER = ROOT / "tests/hooks/opencode-drive.ts"
CLIENTS = ("claude-code", "codex", "opencode")
LAYOUTS = ("same checkout", "worktrees", "projects")
# What `ww` does over the network or with a model is only written down; every other command of it runs.
OUTSIDE = ("memory capture", "memory close", "memory fetch-model", "analytics summarize-session", "handoff auto",
           "handoff show", "handoff sweep", "llm-queue retry", "tracker resolve")
# All that `ww analytics once` prints when it leaves nothing out. Whatever else it prints is a failure.
WENT_WELL = re.compile(r"\[claude-(?:jsonl|hooks)\] \S+|(?:Imported:)?(?: ?\w+=\d+)+|Imported:")
PROMPT_HOOK = ROOT / "src/ww/analytics/hooks/on-user-prompt.sh"
LIMIT = int(os.environ.get("WW_TEST_CLIENT_LIMIT", "120"))  # seconds the sessions have for a part of the scenario; no test says anything about time
PATIENCE = 8 * LIMIT  # seconds a stand-in waits for the test, which has several such parts; then it ends by itself


def missing() -> list[str]:
    return [name for name in ("tmux", "bun", "git", "jq") if not shutil.which(name)]


def missing_browser() -> list[str]:
    """For what the Live page shows: pip install -e ".[browser-test]" && playwright install chromium"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return ["playwright"]

    def found():
        with sync_playwright() as play:
            return Path(play.chromium.executable_path).exists()

    with ThreadPoolExecutor(1) as thread:
        return [] if thread.submit(found).result() else ["Chromium for playwright"]


def wait_for(condition, what, timeout=LIMIT):
    end = time.monotonic() + timeout
    while not (found := condition()):
        if time.monotonic() > end:
            raise AssertionError(f"waited {timeout} seconds for {what() if callable(what) else what}")
        time.sleep(0.02)
    return found


def only_the_alarm(script: str, said: str) -> bool:
    """Found for #335: the prompt's check leaves its alarm of two seconds on. When the check ends just then, bash tells
    so and prints the two commands of that line; the hook itself goes well. Anything more is an error of its own."""
    told = re.fullmatch(r"\S+/on-user-prompt\.sh: line \d+: *\d+ (?:Done|Broken pipe) +(printf .*)\n *\d+ Alarm clock +\| (.*)\n", said, re.S)
    text = "".join(PROMPT_HOOK.read_text(encoding="utf-8").split())
    return script == PROMPT_HOOK.name and bool(told) and all("".join(part.split()) in text for part in told.groups())


def fill(value, known: dict):
    """A recorded value with the @NAMES@ replaced; one that is nothing but a name can become any kind of value."""
    if isinstance(value, dict):
        return {key: fill(one, known) for key, one in value.items()}
    if isinstance(value, list):
        return [fill(one, known) for one in value]
    if isinstance(value, str):
        if value[1:-1] in known and value == f"@{value[1:-1]}@":
            return known[value[1:-1]]
        return re.sub(r"@([A-Z]+)@", lambda m: uuid.uuid4().hex if m[1] == "UUID" else str(known.get(m[1], m[0])), value)
    return value


class World:
    def __init__(self, root: Path):
        self.root, self.home = root, root / "home"
        self.ww, self.meets, self.bin = self.home / ".ww", root / "meet", root / "bin"
        self.database = self.ww / "analytics" / "analytics.db"
        for folder in (self.home / "project", self.meets, self.bin, root / "client", root / "tmp", root / "log"):
            folder.mkdir(parents=True)
        # Made from nothing, so that no setting, key or socket of the person who runs this comes along.
        self.env = {
            "HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin", "TMPDIR": str(root / "tmp"), "TMUX_TMPDIR": str(root),
            "XDG_CONFIG_HOME": str(self.home / ".config"), "XDG_DATA_HOME": str(self.home / ".local/share"),
            "XDG_STATE_HOME": str(self.home / ".local/state"), "XDG_CACHE_HOME": str(self.home / ".cache"),
            "CLAUDE_CONFIG_DIR": str(self.home / ".claude"), "CODEX_HOME": str(self.home / ".codex"),
            "GIT_CONFIG_GLOBAL": str(self.home / ".gitconfig"), "GIT_CONFIG_SYSTEM": "/dev/null",
            "PYTHONPYCACHEPREFIX": str(root / "pycache"), "BUN_JSC_useGC": "false",  # see tests/hooks/opencode-live.bats
            "LANG": "C.UTF-8", "TERM": "xterm-256color", "SHELL": "/bin/sh", "USER": "fixture",
        }
        self.sessions: list[Session] = []
        self.dashboard = None
        # With the link of the older name, which hooks.json still goes through.
        self.run("bash", "-c", f". {shlex.quote(str(ROOT / 'src/ww/analytics/hooks/places.sh'))}; ww_make_folder")
        (self.ww / "bin").mkdir()
        self._programs()
        # It ends everything when this process has closed the pipe or is gone, and is in no group that a signal ends with it.
        self.keeper = subprocess.Popen([sys.executable, str(STANDIN), "watch"], env=self.env, stdin=subprocess.PIPE, text=True, start_new_session=True)
        self.keeper.stdin.write(f"{root}\n" + "keep\n" * bool(os.environ.get("WW_TEST_KEEP_WORLD")))
        self.keeper.stdin.flush()
        (self.home / ".gitconfig").write_text("[user]\n\tname = fixture\n\temail = fixture@example.invalid\n")
        (self.home / ".codex").mkdir()
        (self.home / ".codex/config.toml").write_text('[tui]\nterminal_title = ["thread-id"]\n')
        (self.ww / "coworker.yaml").write_text("opencode:\n  enabled: true\n")

    def _programs(self):
        def script(path, text):
            path.write_text("#!/bin/sh\n" + text)
            path.chmod(0o755)

        for name in ("tmux", "bun", "git", "jq"):
            (self.bin / name).symlink_to(shutil.which(name))
        self.agents, self.calls, self.errors = self.root / "agents.json", self.root / "log/ww", self.root / "log/errors"
        self.imports = self.root / "log/imports"
        self.errors.mkdir()
        self.imports.mkdir()
        self.agents.write_text("[]")
        script(self.bin / "claude", f'[ "$1" = agents ] && exec cat {self.agents}\nexit 1\n')
        script(self.bin / "notify-send", f'printf "%s\\n" "$*" >> {self.root}/log/alerts\n')
        for name in ("codex", "opencode", "gh"):
            script(self.bin / name, f'echo "{name} $*" >> {self.root}/log/outside\nexit 1\n')
        # The installer finds its build in order, so it says nothing (setup/coworker-installer.sh).
        script(self.bin / "uv", "exit 0\n")
        python = shlex.quote(sys.executable)
        script(self.ww / "bin/python", f'exec {python} "$@"\n')
        known = "|".join(f'"{name}"' for name in OUTSIDE)
        script(self.ww / "bin/ww", f'''echo "$1 $2" >> {self.calls}
case "$1 $2" in {known}) exit 0 ;; esac
PYTHONPATH={shlex.quote(str(ROOT / "src"))} {python} -c "from ww.cli import main; main()" "$@" 2> {self.errors}/$$
code=$?
[ $code = 0 ] || echo "ww $1 $2 ended with $code" >> {self.errors}/$$
[ -s {self.errors}/$$ ] || rm {self.errors}/$$
exit $code
''')
        # The names a process is known by: Codex is found by its command line, Claude Code by the process of its list.
        for name in ("codex", "claude-code"):
            (self.root / "client" / name).symlink_to(os.path.realpath(sys.executable))

    def run(self, *command, **more) -> subprocess.CompletedProcess:
        return subprocess.run([str(part) for part in command], env=self.env, capture_output=True, text=True,
                              timeout=LIMIT, **{"cwd": self.home, "check": True, **more})

    def tmux(self, *args) -> str:
        return self.run("tmux", "-u", "-f", "/dev/null", *args).stdout

    def checkouts(self, layout: str, count: int) -> list[Path]:
        """A folder for each session, every one of them with a feature, and one without it that nobody may edit."""
        def repository(name):
            folder = self.home / "project" / name
            self.run("git", "init", "-q", "-b", "master", folder)
            (folder / "README.md").write_text(name + "\n")
            (folder / ".git/info/exclude").write_text("CLAUDE.local.md\n")
            self.run("git", "-C", folder, "add", "README.md")
            self.run("git", "-C", folder, "commit", "-qm", "first")
            return folder

        if layout == "projects":
            folders = [repository(f"app{n}") for n in range(count)]
            originals = list(folders)
        else:
            originals = [repository("app")]
            folders = originals * count
            if layout == "worktrees":
                folders = [self.home / "project/app-worktrees" / f"app-{n}" for n in range(count)]
                for folder in folders:
                    self.run("git", "-C", originals[0], "worktree", "add", "-q", "-b", folder.name, folder)
        for folder in folders:
            (folder / "CLAUDE.local.md").write_text(f"<!-- FEATURE:feature-of-{folder.name} START -->\n## Active Feature: feature-of-{folder.name}\n"
                                                    f"<!-- FEATURE:feature-of-{folder.name} END -->\n")
        self.closed = repository("no-feature")
        (self.ww / "project.yaml").write_text("projects:\n" + "".join(
            f"- name: {folder.name}\n  local_path: {folder}\n" for folder in [*originals, self.closed]))
        for folder in originals:  # each pull request asks here, until a session says otherwise for itself
            said = self.hook("claude-code", "UserPromptSubmit", {"session_id": "owner", "cwd": str(folder), "prompt": "/pr-mode ask --repo"})
            assert "block" in said, said
        return folders

    def hook(self, client: str, event: str, payload: dict) -> str:
        """One hook of the user prompt, outside any session."""
        return self.run("bash", ROOT / "src/ww/analytics/hooks/on-user-prompt.sh", input=json.dumps(payload), cwd=payload["cwd"]).stdout

    def add(self, client: str, folder: Path) -> Session:
        number = sum(one.client == client for one in self.sessions)
        session = (OpenCode if client == "opencode" else Claude if client == "claude-code" else Codex)(self, client, number, folder)
        self.sessions.append(session)
        return session

    def start(self) -> None:
        """Every session in a pane of its own tmux session, all at once."""
        for one in self.sessions:
            self.open(one)

    def open(self, one: Session) -> None:
        width, height = FIXTURE[one.client].get("size", (120, 40))
        self.tmux("new-session", "-d", "-s", one.name, "-x", width, "-y", height, "-c", one.folder, one.command())

    def crash(self, one: Session) -> None:
        """The client is gone from one moment to the next, and nobody is told."""
        os.killpg(int(self.tmux("display-message", "-p", "-t", f"={one.name}:", "#{pane_pid}")), signal.SIGKILL)
        wait_for(lambda: one.name not in self.tmux("list-sessions", "-F", "#{session_name}").split(), f"the end of {one.name}")
        if one.client == "claude-code":  # the client lists no process that is gone
            self.agents.write_text(json.dumps([row for row in json.loads(self.agents.read_text()) if row["sessionId"] != one.sid]))
        one.life += 1

    def meet(self, name: str) -> None:
        """Waits until every session that comes to this point is there. They stand still until `go`."""
        coming = [one for one in self.sessions if name in one.meets]
        wait_for(lambda: self._arrived(name, coming), lambda: f"{name}: {self.trouble()}")

    def _arrived(self, name, coming):
        for one in self.sessions:
            failed = [row["failed"] for row in one.rows() if "failed" in row]
            assert not failed, f"{one.name}: {failed}"
        return all((self.meets / f"{name}.{one.sid}").exists() for one in coming)

    def go(self, name: str) -> None:
        (self.meets / f"{name}.go").touch()

    def trouble(self) -> str:
        here = sorted(path.name for path in self.meets.iterdir())
        return f"{here}; {self.troubles()}; " + "; ".join(
            f"{one.name}: {one.log.read_text()[-600:] if one.log.exists() else 'nothing'}" for one in self.sessions)

    def serve(self) -> None:
        """The dashboard, as a process of its own."""
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        out = (self.root / "log/dashboard").open("w")
        # The cache is where the environment puts it anyway; named here, the folder is in the command line, and the keeper finds it.
        self.dashboard = subprocess.Popen([str(self.ww / "bin/python"), "-X", f"pycache_prefix={self.root}/pycache", "-c",
                                           "from ww.cli import main; main()", "analytics", "dashboard", "--port", str(self.port)], env={**self.env, "PYTHONPATH": str(ROOT / "src")},
                                          cwd=self.home, stdout=out, stderr=out)
        wait_for(self._serves, "the dashboard")

    def _serves(self):
        assert self.dashboard.poll() is None, (self.root / "log/dashboard").read_text()
        with socket.socket() as probe:
            return probe.connect_ex(("127.0.0.1", self.port)) == 0

    def ask(self, path: str, body: dict | None = None) -> tuple[int, dict]:
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers={"X-Coworker-Dashboard": "1", "Content-Type": "application/json"},
                                         data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    def cards(self) -> dict[str, dict]:
        status, body = self.ask("/api/v2/sessions/live")
        assert status == 200, body
        return {card["id"]: card for card in body["sessions"]}

    def import_all(self) -> subprocess.Popen:
        """What the import daemon does every half hour."""
        with (self.imports / f"{len(list(self.imports.iterdir())):04}").open("w") as out:
            return subprocess.Popen([str(self.ww / "bin/ww"), "analytics", "once"], env=self.env, cwd=self.home, stdout=out)

    def failed_imports(self) -> list[str]:
        """What `analytics once` said beside what it says when all goes well. It tells of a failure only here, and ends with 0."""
        said = [line.strip() for file in sorted(self.imports.iterdir()) for line in file.read_text().splitlines()]
        return [line for line in said if line and not WENT_WELL.fullmatch(line)]

    def troubles(self) -> list[str]:
        """What each command of `ww` said on its standard error, how it failed, and what an import could not bring in."""
        return [text for file in sorted(self.errors.iterdir()) if (text := file.read_text())] + self.failed_imports()

    def importing(self) -> bool:
        """Whether an import that a hook or the plugin of OpenCode has started still runs. The plugin waits for none of its own."""
        return self.run("pgrep", "-f", f"{re.escape(str(self.home))}/.*/ww analytics import-session", check=False).returncode == 0

    @contextmanager
    def browser(self):
        """The Live page in a real browser, which asks by itself every three seconds. Gives a function that calls a method of playwright's page."""
        from playwright.sync_api import sync_playwright

        # In a thread of its own: tests/browser can have a playwright in this one.
        with ThreadPoolExecutor(1) as thread:
            play = thread.submit(lambda: sync_playwright().start()).result()
            try:
                browser = thread.submit(play.chromium.launch, env=self.env).result()
                page = thread.submit(browser.new_page).result()
                # Sessions under /tmp, as in CI, stand on the board only after this button (ww.analytics.scripted).
                thread.submit(page.add_init_script, """setInterval(() => {
                    const show = document.querySelector('.live-scripts:not([hidden]) button');
                    if (show?.textContent === 'Show') show.click();
                }, 200)""").result()
                thread.submit(page.goto, f"http://127.0.0.1:{self.port}/dashboard/#/live").result()
                thread.submit(page.wait_for_selector, ".live-board", state="attached").result()
                yield lambda method, *about: thread.submit(getattr(page, method), *about).result()
                thread.submit(browser.close).result()
            finally:
                thread.submit(play.stop).result()

    def query(self, sql: str, *values) -> list[tuple]:
        if not self.database.exists():
            return []
        with closing(sqlite3.connect(f"file:{self.database}?mode=ro", uri=True, timeout=30)) as db:
            return db.execute(sql, values).fetchall()

    def record(self, sid: str) -> dict[str, str]:
        return dict(line.split("=", 1) for line in (self.ww / "analytics/live" / sid).read_text().splitlines())

    def done(self) -> None:
        """Every client has ended, and so have the programs its last hook left behind."""
        wait_for(lambda: self._arrived("", []) and all(one.ended() for one in self.sessions), lambda: f"the end: {self.trouble()}")
        # The last of them: for Claude Code and Codex the handoff, for OpenCode the notes.
        for what, whose in (("memory close", self.sessions), ("handoff auto", [one for one in self.sessions if one.client != "opencode"])):
            count = sum(one.ends for one in whose)
            wait_for(lambda: self.calls.read_text().splitlines().count(what) >= count, lambda: f"{what} after the end: {self.trouble()}")
        wait_for(lambda: not self.importing(), lambda: f"the end of the last import: {self.trouble()}")

    def close(self) -> None:
        if self.dashboard:
            self.dashboard.terminate()
            self.dashboard.wait(timeout=20)
        self.keeper.stdin.close()
        self.keeper.wait(timeout=60)


@contextmanager
def world():
    # The usual TMPDIR of macOS, /var/folders/…, is longer than what is possible there.
    root = Path(tempfile.mkdtemp(prefix="ww-c-", dir="/tmp" if sys.platform == "darwin" else None)).resolve()
    # The longest of its sockets is the door of OpenCode (.opencode/coworker-analytics/door.ts): <process>-<12 signs>.sock.
    most = (103 if sys.platform == "darwin" else 107) - len("/home/.ww/opencode/1234567-123456789012.sock")
    if len(os.fsencode(root)) > most:
        root.rmdir()
        raise RuntimeError(f"The folder for temporary files is too long for the path of a socket: {root} has {len(os.fsencode(root))} bytes, "
                           f"and {most} are possible. Set TMPDIR to a folder of at most {most - len('/ww-c-12345678')} bytes.")
    here = World(root)
    try:
        yield here
    finally:
        here.close()
        if os.environ.get("WW_TEST_KEEP_WORLD"):
            print("kept:", root)


class Session:
    """What one client does, and what has to be known of it afterwards."""

    def __init__(self, world: World, client: str, number: int, folder: Path):
        self.world, self.client, self.folder = world, client, folder
        self.name = f"{client.split('-')[0]}{number}"  # of its tmux session, and the word its texts carry
        self.sid = self.new_id()
        self.log = world.root / "log" / self.name
        self.steps, self.meets = [], set()
        self.said: list[tuple[str, str]] = []  # the messages, in order
        self.called: dict[str, str] = {}  # the id of each call, and a word of what it did
        self.fired = Counter()  # how often each prompt and each part of a call goes to the log of the hooks, replays included
        self.gates: list[str] = []  # what the gates have to say: "", ask or deny
        self.edited: list[Path] = []  # the checkouts in which it was let change a file
        self.ends = False
        self.turn = self.request = ""
        self.asked = ""  # the command it waits with
        self.lives, self.life = [0], 0  # where in the steps the client is started, and how often it was

    def new_id(self) -> str:
        return str(uuid.uuid4())

    def known(self, **more) -> dict:
        return {"SID": self.sid, "CWD": str(self.folder), "TURN": self.turn, "BRANCH": "master", "MESSAGE": "msg_" + uuid.uuid4().hex[:12],
                "TRANSCRIPT": str(getattr(self, "transcript", "")), **more}

    def meet(self, name: str) -> None:
        self.meets.add(name)
        self.add_meet(name)

    def resume(self) -> None:
        """What follows is done by a new process, which World.open starts after a crash."""
        self.lives.append(len(self.steps))

    def life_steps(self) -> list:
        return self.steps[self.lives[self.life]:(self.lives + [None])[self.life + 1]]

    def rows(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines(keepends=True) if line.endswith("\n")]

    def edit(self, folder: Path, allowed: bool) -> None:
        """A change to a file of this session in a checkout."""
        self.edited += [folder] * allowed
        self.gate(self.edit_call(folder / f"{self.name}.txt"), "" if allowed else "deny")

    def pull_request(self, allowed: bool) -> None:
        refused = "ask" if self.client == "claude-code" else "deny"  # only Claude Code can ask the user
        self.gate((self.shell, self.input(f"gh pr create --title {self.name} --body x", "Open a pull request")), "" if allowed else refused)


class Claude(Session):
    """Claude Code, and what Codex has in common with it: hooks, a transcript, a screen."""

    shell, answers = "Bash", {"yes": "1", "no": "4"}

    def __init__(self, *about):
        super().__init__(*about)
        self.fixture = FIXTURE[self.client]
        self.parent, self.last = None, []
        self.transcript = self.transcript_path()

    def transcript_path(self) -> Path:
        return self.world.home / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.folder)) / f"{self.sid}.jsonl"

    def command(self) -> str:
        plan = self.world.root / f"{self.name}.json"
        plan.write_text(json.dumps({"client": self.client, "sid": self.sid, "cwd": str(self.folder), "name": self.name, "log": str(self.log),
                                    "meet": str(self.world.meets), "agents": str(self.world.agents), "patience": PATIENCE, "steps": self.life_steps()}))
        return f"exec {self.world.root}/client/{self.client} {STANDIN} play {plan}"

    def add_meet(self, name):
        self.steps.append(["meet", name])

    def hook(self, event: str, held: str | None = None, **more) -> None:
        self.last = ["hook", event, json.dumps(fill(self.fixture["hooks"][event], self.known(**more))), held]
        if held:
            self.meets.add(held)
        self._fire()

    def _fire(self) -> None:
        self.steps.append(self.last)
        event, sent = self.last[1], json.loads(self.last[2])
        if event == "UserPromptSubmit":
            self.fired["prompt", sent["prompt"]] += 1
        elif event in ("PreToolUse", "PostToolUse"):
            self.fired["before" if event == "PreToolUse" else "after", sent["tool_use_id"]] += 1

    def again(self) -> None:
        """The client sends its last event a second time."""
        self._fire()

    def raw(self, event: str, text: str) -> None:
        """An event that says nothing of a session."""
        self.steps.append(["hook", event, text, None])

    def write(self, kind: str, **more) -> None:
        lines = []
        for line in self.fixture["transcript"].get(kind, []):
            own = uuid.uuid4().hex
            line = fill({key: ("@OWN@" if value == "@UUID@" and key == "uuid" else value) for key, value in line.items()},
                        self.known(OWN=own, PARENT=self.parent, **more))
            self.parent = own
            lines.append(json.dumps(line, ensure_ascii=False) + "\n")
        self.torn("".join(lines))

    def torn(self, text: str) -> None:
        """Text for the transcript as it stands, half a line too."""
        self.steps.append(["write", str(self.transcript), text])

    def status(self, value: str) -> None:
        if self.client == "claude-code":
            self.steps.append(["status", value])

    def start(self) -> None:
        self.write("start")
        self.status("idle")
        self.hook("SessionStart")

    def resume(self) -> None:
        super().resume()
        self.status("idle")
        self.hook("SessionStart")
        self.last[2] = json.dumps({**json.loads(self.last[2]), "source": "resume"})

    def prompt(self, text: str, twice: bool = False) -> None:
        self.turn = str(uuid.uuid4())
        self.write("prompt", PROMPT=text)
        self.status("busy")
        self.hook("UserPromptSubmit", PROMPT=text)
        if twice:
            self.again()
        self.said.append(("user", text))
        self.text = text

    def pr_mode(self, words: str) -> None:
        """The user's own word; no turn begins and nothing is recorded."""
        # Codex keeps a line that starts with / for itself, so there the word comes without it.
        text = f"{'' if self.client == 'codex' else '/'}pr-mode {words}"
        self.hook("UserPromptSubmit", PROMPT=text)
        del self.fired["prompt", text]

    def input(self, command: str, purpose: str) -> dict:
        return {"command": command, "description": purpose}

    def edit_call(self, path: Path) -> tuple[str, dict]:
        return "Edit", {"file_path": str(path), "old_string": "a", "new_string": "b"}

    def _begin(self, tool: str, about: dict, command: str) -> dict:
        call = {"CALL": "toolu_" + uuid.uuid4().hex[:12], "TOOL": tool, "INPUT": about, "COMMAND": command, "OUTPUT": f"output of {command}",
                "PURPOSE": about.get("description") or f"Ask for {self.name}"}
        self.write("call", **self._stored(call))
        self.hook("PreToolUse", **call)
        self.called[call["CALL"]] = command
        return call

    def _stored(self, call: dict) -> dict:
        return call

    def call(self, command: str, twice: bool = False, held: str | None = None) -> None:
        call = self._begin(self.shell, self.input(command, f"Run a part of {self.name}"), command)
        if twice:
            self.again()
        self.write("result", **self._stored(call))
        self.hook("PostToolUse", held, **call)
        if twice:
            self.again()

    def calls(self, commands: list[str]) -> None:
        """Calls of one reply: all of them begin before the first has ended, and their hooks run side by side."""
        before = len(self.steps)
        begun = [self._begin(self.shell, self.input(command, f"Run a part of {self.name}"), command) for command in commands]
        for call in begun:
            self.write("result", **self._stored(call))
            self.hook("PostToolUse", **call)
        added, self.steps[before:] = self.steps[before:], []
        for event in ("PreToolUse", "PostToolUse"):
            self.steps.append(["hooks", *[step[1:] for step in added if step[:2] == ["hook", event]]])
        self.steps[before:before] = [step for step in added if step[0] == "write"]

    def gate(self, call, said: str) -> None:
        """A call that one of our gates judges; one that it stops has no result."""
        tool, about = call
        begun = self._begin(tool, about, about.get("command") or about["file_path"])
        self.gates.append(said)
        if not said:
            self.write("result", **self._stored(begun))
            self.hook("PostToolUse", **begun)

    def ask(self, command: str, answer: str) -> None:
        """A call the client itself asks the user about. `answer` is what the test gives on the Live page."""
        self.asked, self.answer = command, answer
        call = self._begin(self.shell, self.input(command, f"Ask for {self.name}"), command)
        self.steps.append(["screen", fill(self.fixture["screens"]["ask"], self.known(PROMPT=self.text, **call))])
        self.status("waiting")
        self.hook("PermissionRequest", **call)
        if self.client == "claude-code":
            self.hook("Notification", **call)
        self.steps.append(["key", self.answers[answer]])
        if answer == "yes":
            self.steps.append(["screen", ""])
            self.status("busy")
            self.write("result", **self._stored(call))
            self.hook("PostToolUse", **call)
        else:
            self._stop(call, "rest", "refused" if "refused" in self.fixture["transcript"] else "stopped")

    def _stop(self, call: dict, screen: str, lines: str) -> None:
        """Claude Code sends no event for it; its list of sessions says that the turn is over."""
        self.steps.append(["screen", fill(self.fixture["screens"][screen], self.known(PROMPT=self.text, **call))])
        self.write(lines, **self._stored(call))
        self.status("idle")
        if "Interrupt" in self.fixture["hooks"]:
            self.hook("Interrupt")
        else:  # Claude Code writes a note among what the user said; analytics/prompts.py knows that it is none
            self.said.append(("user", self.fixture["transcript"]["stopped"][-1]["message"]["content"][0]["text"]))

    def interrupt(self, command: str) -> None:
        """The user stops a command that runs."""
        self._stop(self._begin(self.shell, self.input(command, f"Long work of {self.name}"), command), "stopped", "stopped")

    def begin(self, command: str) -> dict:
        """A call that runs. Without `finish` nothing more is heard of it."""
        return self._begin(self.shell, self.input(command, f"Run a part of {self.name}"), command)

    def finish(self, call: dict) -> None:
        self.write("result", **self._stored(call))
        self.hook("PostToolUse", **call)

    def reply(self, text: str, twice: bool = False) -> None:
        self.write("reply", REPLY=text)
        self.steps.append(["screen", fill(self.fixture["screens"]["rest"], self.known(PROMPT=self.text, COMMAND="", REPLY=text))])
        self.hook("Stop", REPLY=text)
        if twice:
            self.again()
        self.status("idle")
        self.said.append(("assistant", text))

    def end(self) -> None:
        self.hook("SessionEnd")
        self.status("gone")
        self.ends = True

    def ended(self) -> bool:
        return any("done" in row for row in self.rows())

    def keys(self) -> list[str]:
        """Every key that reached it."""
        return [row["key"] for row in self.rows() if "key" in row] + [row["late"] for row in self.rows() if row.get("late")]

    def faults(self) -> list:
        """The hooks that failed or said something on their standard error."""
        return [(row["script"], row["ms"], row["code"], row["err"]) for row in self.rows()
                if "hook" in row and (row["code"] or row["err"] and not only_the_alarm(row["script"], row["err"]))]

    def judged(self) -> list[str]:
        """What the gates said to each call that they judge, in order."""
        said = []
        for row in self.rows():
            if row.get("script") == "on-pre-tool.sh" and any(word in row["sent"] for word in ("gh pr", '"file_path"', "*** ")):
                out = json.loads(row["out"])["hookSpecificOutput"] if row["out"].strip() else {}
                said.append(out.get("permissionDecision", ""))
        return said


class Codex(Claude):
    shell, answers = "Bash", {"yes": "1", "no": "3"}

    def transcript_path(self) -> Path:
        now = datetime.now()
        return self.world.home / ".codex/sessions" / f"{now:%Y/%m/%d}" / f"rollout-{now:%Y-%m-%dT%H-%M-%S}-{self.sid}.jsonl"

    def input(self, command, purpose):
        return {"command": command}

    def edit_call(self, path):
        return "apply_patch", {"command": f"*** Begin Patch\n*** Update File: {path}\n@@\n-a\n+b\n*** End Patch"}

    def _stored(self, call):
        """In its own file a call of the shell has another name and its arguments as text."""
        command = call["INPUT"]["command"]
        about = {"cmd": command} if call["TOOL"] == "Bash" else {"input": command}
        if command == self.asked:
            about.update(sandbox_permissions="require_escalated", justification=f"Ask for {self.name}")
        return {**call, "TOOL": "exec_command" if call["TOOL"] == "Bash" else call["TOOL"], "ARGUMENTS": json.dumps(about)}


class OpenCode(Session):
    """OpenCode: the plugin itself, driven by tests/hooks/opencode-drive.ts, and OpenCode's own database."""

    shell, answers = "bash", {"yes": "once", "no": "reject"}

    def __init__(self, *about):
        super().__init__(*about)
        self.fixture, self.files = FIXTURE["opencode"]["hooks"], 0
        self.text = ""
        self.database = self.world.home / ".local/share/opencode/opencode.db"
        if not self.database.exists():  # before the sessions run: two that make it at once shut each other out
            self.database.parent.mkdir(parents=True)
            with closing(sqlite3.connect(self.database)) as db, db:
                db.execute("PRAGMA journal_mode=WAL")
                for table in FIXTURE["opencode"]["schema"]:
                    db.execute(table)

    def new_id(self):
        return "ses_" + uuid.uuid4().hex[:26]

    def command(self) -> str:
        steps = self.world.root / f"{self.name}-steps.json"  # Linux takes no argument of more than 128 KB
        steps.write_text(json.dumps(self.life_steps()))
        plan = self.world.root / f"{self.name}.sh"
        plan.write_text(f"START=window TIMES=1 bun {DRIVER} {ROOT}/.opencode/coworker-analytics {self.folder} @{steps} >>{self.log} 2>&1\n"
                        f"echo \"ended: $?\" >> {self.log}\n")
        return f"exec sh {plan}"

    def rows(self):
        return []

    def lines(self, start: str) -> list[str]:
        text = self.log.read_text() if self.log.exists() else ""
        return [line.removeprefix(start) for line in text.splitlines() if line.startswith(start)]

    def _do(self, command: str) -> None:
        self.steps.append(["do", command])

    def add_meet(self, name):
        at = self.world.meets / name
        self._wait(f"[ -e {at}.go ]", f"touch {at}.{self.sid}; ")

    def _wait(self, condition: str, first: str = "") -> None:
        """In bash, as a child of the driver, which ends with it when nobody comes."""
        self._do(f"{first}until {condition}; do [ $SECONDS -lt {PATIENCE} ] || kill $PPID; sleep 0.01; done")

    def send(self, name: str, **more) -> None:
        self.last = fill(self.fixture[name], self.known(REQUEST=self.request, **more))
        self.steps.append(self.last)

    def again(self) -> None:
        """A replay comes when the first one is written down. Until then the plugin puts it in the place of the first."""
        last = self.last
        self._do(f"n=0; until [ $n = 3 ]; do [ $SECONDS -lt {PATIENCE} ] || kill $PPID; "
                 "if pgrep -P $PPID -f '[o]n-opencode.sh' > /dev/null; then n=0; else n=$((n + 1)); fi; sleep 0.02; done")
        self.steps += last if isinstance(last[0], list) else [last]

    def raw(self, event: str, text: str) -> None:
        self.steps.append(["event", {"event": {"type": event, "properties": {"nothing": text}}}, {}])

    def write(self, kind: str, **more) -> None:
        self.files += 1
        mid = f"msg_{self.files:04}{uuid.uuid4().hex[:12]}"
        message, part = fill(FIXTURE["opencode"]["rows"][kind], self.known(PARENT=self.parent if kind != "prompt" else None, **more))
        if kind == "prompt":
            self.parent = mid
        file = self.world.root / f"{self.name}-{self.files}.json"
        file.write_text(json.dumps({
            "db": str(self.database), "id": mid,
            "session": {"id": self.sid, "project_id": "global", "slug": self.name, "directory": str(self.folder), "title": self.name,
                        "version": FIXTURE["recorded"]["opencode"], "model": '{"id":"fixture-model","providerID":"fixture"}'},
            "message": message, "part": part}))
        self._do(f"{self.world.root}/client/codex {STANDIN} row {file} || echo 'not stored: {file.name}'")

    def start(self) -> None:
        self.send("created")

    def prompt(self, text: str, twice: bool = False) -> None:
        self.write("prompt", PROMPT=text)
        self.send("prompt", PROMPT=text)
        said = self.last
        self.send("busy")
        self.last = [said, self.last]  # the second of them makes the plugin write
        if twice:
            self.again()
        self.said.append(("user", text))

    def pr_mode(self, words: str) -> None:
        self.steps.append(["command.execute.before", {"command": "pr-mode", "sessionID": self.sid, "arguments": words}, {"parts": []}])

    def input(self, command, purpose):
        return {"command": command, "description": purpose}

    def edit_call(self, path):
        return "edit", {"filePath": str(path), "oldString": "a", "newString": "b"}

    def _begin(self, tool, about, command) -> dict:
        call = {"CALL": "call_" + uuid.uuid4().hex[:12], "TOOL": tool, "INPUT": about, "COMMAND": command, "OUTPUT": f"output of {command}"}
        self.send("before", **call)
        self.called[call["CALL"]] = command
        return call

    def call(self, command, twice=False, held=None) -> None:
        call = self._begin(self.shell, self.input(command, f"Run a part of {self.name}"), command)
        if twice:
            self.again()
        if held:
            self.meet(held)
        self.send("after", **call)
        if twice:
            self.again()
        self.write("result", **call)

    def calls(self, commands) -> None:
        begun = []
        for command in commands:
            begun.append(self._begin(self.shell, self.input(command, f"Run a part of {self.name}"), command))
            self.steps[-1] = ["&" + self.steps[-1][0], *self.steps[-1][1:]]  # OpenCode does not wait for the one before
        self.steps.append(["wait", 500])
        for call in begun:
            self.send("after", **call)
            self.write("result", **call)

    def gate(self, call, said) -> None:
        tool, about = call
        begun = self._begin(tool, about, about.get("command") or about["filePath"])
        self.gates.append(said)
        if said:
            self.write("rejected", **begun)
        else:
            self.send("after", **begun)
            self.write("result", **begun)

    def ask(self, command, answer) -> None:
        self.asked, self.answer, self.request = command, answer, "per_" + uuid.uuid4().hex[:24]
        call = self._begin(self.shell, self.input(command, f"Ask for {self.name}"), command)
        self.send("asked", **call)
        self._wait(f"grep -q '^reply: .* {self.request} ' {self.log}")
        self.send("replied", ANSWER=self.answers[answer])
        if answer == "yes":
            self.send("after", **call)
            self.write("result", **call)
        else:
            self.write("rejected", **call)
            self._rest()

    def _rest(self) -> None:
        self.send("idle")
        self.send("rest")

    def interrupt(self, command) -> None:
        call = self._begin(self.shell, self.input(command, f"Long work of {self.name}"), command)
        self.send("stopped")
        self._rest()
        self.send("after", **call)
        self._rest()
        self.write("stopped", **call)

    def begin(self, command) -> dict:
        """What OpenCode stores of a call that runs was not recorded, so nothing is, and nothing is expected before `finish`."""
        call = self._begin(self.shell, self.input(command, f"Run a part of {self.name}"), command)
        del self.called[call["CALL"]]
        return call

    def finish(self, call) -> None:
        self.called[call["CALL"]] = call["COMMAND"]
        self.send("after", **call)
        self.write("result", **call)

    def reply(self, text, twice=False) -> None:
        self.write("reply", REPLY=text)
        self.steps.append(["say", text])
        self._rest()
        if twice:
            self.again()
        self.said.append(("assistant", text))

    def end(self) -> None:
        self.send("dispose")
        self.ends = True

    def ended(self) -> bool:
        said = self.lines("ended: ")  # a crash takes the shell that writes this along
        assert said in ([], ["0"]), self.log.read_text()
        return bool(said)

    def keys(self) -> list[str]:
        return [line for line in self.lines("reply: ")]

    def faults(self) -> list:
        """What the plugin did not catch, each hook that stopped without a gate or a word of the user, and a message that the stand-in lost."""
        stopped = self.lines("stopped: ") + self.lines("stopped late: ")
        meant = self.gates.count("deny") + sum(step[0] == "command.execute.before" for step in self.steps)
        return self.lines("not caught: ") + self.lines("not stored: ") + (stopped if len(stopped) != meant else [])

    def turns_ended(self) -> list[float]:
        """When OpenCode told the plugin that a turn is over, which starts its import."""
        events = [step[1]["event"]["type"] for step in self.steps if step[0] == "event"]
        return [(float(end) - float(ms)) / 1000 for kind, (ms, end) in zip(events, map(str.split, self.lines("took: event "))) if kind == "session.idle"]

    def judged(self) -> list[str]:
        """The driver prints for every hook whether it went on; those of the calls stand in the order of the steps."""
        log = [line for line in self.log.read_text().splitlines() if line.startswith(("went on: ", "stopped: "))]
        hooks = [step for step in self.steps if step[0] in FIXTURE_HOOKS]
        return ["deny" if line.startswith("stopped: ") else "" for step, line in zip(hooks, log)
                if step[0] == "tool.execute.before" and ("filePath" in step[2]["args"] or "gh pr" in step[2]["args"]["command"])]


FIXTURE_HOOKS = {step[0] for step in FIXTURE["opencode"]["hooks"].values()} | {"command.execute.before"}
