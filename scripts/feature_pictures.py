#!/usr/bin/env python3
"""Draw the pictures of the feature list (README.md, pic/features/) again.

Each picture shows the real program with made-up data. The home folder, the database
and the project are temporary, so nothing of the machine's user is on a picture: this
repository is public. Look at every changed picture before you commit it.

    pip install -e ".[test,browser-test]" && playwright install chromium
    python3 -m scripts.feature_pictures [name ...]     # without a name: all of them

A new feature gets a function here, named after its picture, and a row in the feature list.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import random
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PICTURES = ROOT / "pic" / "features"
WIDTH = 110  # columns of a terminal picture

SHOWN = "/home/you"  # stands on the pictures in place of the temporary home folder; as long as it, so that tables stay straight
HOME = Path(f"/tmp/{secrets.token_hex(2)}")
SHOP = HOME / "code" / "shop"
WORK = HOME / "code" / "shop-worktrees" / "search"  # the worktree of the feature `search`
DATABASE = HOME / "made-up.db"  # seed_dashboard refuses the one in daily use


def prepare() -> None:
    """An empty home folder with one project in it. It has to be there before anything of `ww` is imported."""
    HOME.mkdir(mode=0o700)  # stops when somebody has a folder of this name
    tools = HOME / "bin"
    tools.mkdir(parents=True)
    (tools / "crontab").write_text("#!/bin/sh\nexit 1\n")  # `ww check` reads the crontab, which is not in the home folder
    (tools / "crontab").chmod(0o755)
    for name in set(os.environ) - {"LANG", "PLAYWRIGHT_BROWSERS_PATH"}:  # nothing of the user's settings reaches a picture
        del os.environ[name]
    os.environ.update(HOME=str(HOME), USER="you", TERM="xterm-256color", COLUMNS=str(WIDTH),
                      PATH=f"{tools}:{Path(sys.executable).parent}:/usr/bin:/bin",
                      GIT_AUTHOR_NAME="you", GIT_COMMITTER_NAME="you", GIT_AUTHOR_EMAIL="you@example.com", GIT_COMMITTER_EMAIL="you@example.com")
    socket.gethostname = lambda: "laptop"  # the status line shows it
    SHOP.mkdir(parents=True)
    (SHOP / "README.md").write_text("# shop\n")
    for step in (["init", "-qb", "main"], ["add", "README.md"], ["commit", "-qm", "feat: the first page of the shop"]):
        subprocess.run(["git", *step], cwd=SHOP, check=True)
    from ww import places

    ww("config", "set", "memory.feature_notes", "false")  # no search in the background, which would outlive this script
    ww("project", "add", ".")
    (places.folder() / "rules.yaml").write_text(json.dumps({"rules": [
        {"id": "stage-by-path", "category": "safety", "enabled": True, "text": "Stage files by explicit path, never with git add -A."},
        {"id": "sources", "category": "requirement", "enabled": True, "text": "Give a source for every number in a document."},
        {"id": "open-ends", "category": "habit", "enabled": True, "text": "End a task by listing what is left."},
        {"id": "short-names", "category": "habit", "enabled": False, "text": "Keep the names of branches short."}]}))
    ww("feature", "start", "search")
    ww("feature", "edit", "search", "--description", "Find a product by its name")
    for kind, text in {"prd": "# Search\n\n- R1 A product is found by a part of its name.\n- R2 The answer comes within a second.\n",
                       "design": "# Search\n\n## §1 The index\n\n## §2 The page\n"}.items():
        file = WORK / "docs" / "features" / "search" / kind / f"search-{kind}.md"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)


def ww(*args: str, folder: Path = SHOP) -> str:
    """What `ww` prints in the project, with its colors."""
    done = subprocess.run([sys.executable, "-c", "from ww.cli import main; main()", *args], cwd=folder, stdin=subprocess.DEVNULL, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={**os.environ, "FORCE_COLOR": "1", "PYTHONPATH": str(ROOT / "src")})
    if done.returncode:
        sys.exit(f"ww {' '.join(args)} failed:\n{done.stdout}")
    return done.stdout


# ── From a program's output to a picture ─────────────────────────────────────


def photograph(svg: str, name: str, browser) -> None:
    page = browser.new_page(device_scale_factor=1.5, viewport={"width": 1100, "height": 1000})
    page.set_content(f"<style>body {{ margin: 0 }} svg {{ display: block; width: 1100px }}</style>{svg}")
    page.locator("svg").first.screenshot(path=PICTURES / f"{name}.png", omit_background=True)
    page.close()


def terminal(name: str, browser, *parts: tuple[str, str], width: int = WIDTH) -> None:
    """A picture of a terminal: each part is the line that was typed and what came back."""
    from rich.console import Console
    from rich.terminal_theme import TerminalTheme
    from rich.text import Text

    from ww import look

    def rgb(color: str) -> tuple[int, int, int]:
        color = look.PALETTE[color].lstrip("#")
        return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))

    eight = [rgb(c) for c in ("ocean-900", "brick", "forest", "crayon", "sky", "lilac", "mint", "ink")]
    theme = TerminalTheme(rgb("ocean-900"), rgb("ink"), eight, eight)
    console = Console(record=True, width=width, file=io.StringIO(), force_terminal=True, color_system="truecolor")
    for typed, came in parts:
        if typed:
            console.print(Text("$ ", style="bold") + Text(typed, style="bold"))
        console.print(Text.from_ansi(came.replace(str(HOME), SHOWN).rstrip("\n")))
        console.print()
    photograph(console.export_svg(title="shop", theme=theme), name, browser)


# ── The data ─────────────────────────────────────────────────────────────────


class Lessons:
    """The lesson store with made-up lessons, each from one of the sessions `of`."""

    of: list[str] = []
    SAID = [("lesson", "payments", "Retry a payment only with the same idempotency key, or the customer pays twice."),
            ("convention", "git", "A branch is named after its ticket."),
            ("lesson", "tests", "The search tests need the index to be built first: make index.")]

    def list_entries(self, filters=None, top_k=1000, user_id="default", strict=False):
        now = datetime.now().strftime("%Y-%m-%dT00:00:00Z")
        return [{"id": f"m{n}", "memory": text, "created_at": now, "metadata": {
                    "type": kind, "project": "shop" if n % 3 else "notes", "topic": topic, "state": "active", "use_count": n % 4,
                    "provenance": "agent", "source_session": sid}}
                for n, sid in enumerate(self.of) for kind, topic, text in [self.SAID[n % 3]]][:top_k]


class Site:
    """The dashboard with made-up sessions, on a free port of this machine."""

    def __enter__(self) -> str:
        import uvicorn

        from scripts.seed_dashboard import seed_dashboard
        from ww.dashboard import app, live, look_sample
        from ww.memory.mem0_client import Mem0Client

        random.seed(253)
        os.environ["WW_ANALYTICS_DB"] = str(DATABASE)
        seed_dashboard(60, datetime.now().replace(minute=0, second=0, microsecond=0) - timedelta(days=15))
        with sqlite3.connect(DATABASE) as conn:  # what the seed leaves out
            conn.execute("UPDATE session_stats SET tokens_input = 4000 + rowid * 90, tokens_output = 9000 + rowid * 700, "
                         "tokens_cache_read = 60000 + rowid * 3000, cost = 0.4 + rowid % 7 * 0.35")
            conn.execute("UPDATE tool_calls SET is_error = (rowid % 29 = 0)")
            conn.execute("UPDATE tool_calls SET tool = 'Bash', args = ?, result = '1. retry a payment' WHERE rowid % 60 = 7",
                         (json.dumps({"command": "ww memory search retry --project shop"}),))
            Lessons.of = [sid for sid, in conn.execute("SELECT id FROM sessions ORDER BY id LIMIT 24")]
        conn.close()
        live.live_sessions = look_sample.sessions
        Mem0Client.from_config = classmethod(lambda cls, **_: Lessons())
        self.server = uvicorn.Server(uvicorn.Config(app.app, log_level="error", lifespan="off"))
        place = socket.socket()
        place.bind(("127.0.0.1", 0))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [place]}, daemon=True)
        self.thread.start()
        while not self.server.started:
            time.sleep(0.05)
        return f"http://127.0.0.1:{place.getsockname()[1]}/dashboard/"

    def __exit__(self, *_exc) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=10)


def clean(route) -> None:
    answer = route.fetch()
    route.fulfill(response=answer, body=answer.text().replace(str(HOME), SHOWN))


def web(name: str, browser, path: str, height: int = 900) -> None:
    failed = []
    with Site() as address:
        page = browser.new_page(viewport={"width": 1500, "height": height}, locale="en-US", reduced_motion="reduce")
        page.route("**/api/**", clean)
        page.on("response", lambda answer: failed.append(answer.url) if answer.status >= 400 else None)
        page.goto(f"{address}#/{path}")
        page.locator("#main h1").wait_for()
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(700)
        page.screenshot(path=PICTURES / f"{name}.png")
        page.close()
    if failed:
        sys.exit(f"{name}: these addresses failed: {failed}")


# ── The pictures ─────────────────────────────────────────────────────────────


def live_page(browser):
    web("live-page", browser, "live")


def overview(browser):
    web("overview", browser, "")


def session_history(browser):
    web("session-history", browser, "sessions?q=error")


def terminal_dashboard(browser):
    from ww.dashboard import live, look_sample
    from ww.tui.app import Dashboard

    live.live_sessions = look_sample.sessions

    async def draw() -> str:
        app = Dashboard(start="live")
        async with app.run_test(size=(150, 44)) as pilot:
            await pilot.pause(2)
            return app.export_screenshot(title="ww dashboard")

    made = []  # Playwright's loop runs in this thread already
    thread = threading.Thread(target=lambda: made.append(asyncio.run(draw())))
    thread.start()
    thread.join()
    photograph(made[0], "terminal-dashboard", browser)


def memory(browser):
    web("memory", browser, "memory")


def standing_rules(browser):
    web("standing-rules", browser, "rules", height=620)


def setup(browser):
    terminal("setup", browser, ("ww setup --dry-run", ww("setup", "--dry-run")))


def settings(browser):
    terminal("settings", browser, ("ww project list", ww("project", "list")), ("ww config show | head -9", "\n".join(ww("config", "show").splitlines()[:9])))


def feature(browser):
    terminal("feature", browser, ("ww feature list", ww("feature", "list")), ("ww feature facts search", ww("feature", "facts", "search", folder=WORK)))


def edit_gate(browser):
    call = {"session_id": "s1", "cwd": str(SHOP), "hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": {"file_path": str(SHOP / "cart.py")}}
    said = subprocess.run([sys.executable, ROOT / "src/ww/analytics/hooks/feature_gate.py"], input=json.dumps(call), cwd=SHOP, text=True, capture_output=True).stdout
    terminal("edit-gate", browser, ("", f"Edit {SHOP / 'cart.py'}\n\nrefused: " + json.loads(said)["hookSpecificOutput"]["permissionDecisionReason"]))


def status_bar(browser):
    from ww import places
    from ww.analytics import branch_state, draw_status

    os.environ["COLUMNS"] = "150"
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=WORK, check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "remote", "add", "origin", "git@github.com:you/shop.git"], cwd=WORK, check=True)
    subprocess.run(["git", "update-ref", f"refs/remotes/origin/{branch}", "HEAD"], cwd=WORK, check=True)
    subprocess.run(["git", "commit", "-qm", "feat: the search finds parts of a name", "--allow-empty"], cwd=WORK, check=True)
    branch_state.start = lambda asked: None  # nothing is asked; the answer is made up
    branch_state._gh = lambda asked: json.dumps([{"number": 12, "state": "OPEN", "isDraft": False, "isCrossRepository": False, "headRefOid": "0" * 40,
                                                  "statusCheckRollup": [{"name": "test", "conclusion": "SUCCESS"}]}])
    places.mkdir(places.folder() / "analytics" / "github")
    branch_state.ask(("you/shop", "", branch))
    kept = places.folder() / "analytics" / "status" / "5f1c22ab-0000.turns"
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text(json.dumps({"count": 12, "start": "09:12", "prompt": "p12"}))
    data = {"session_id": "5f1c22ab-0000", "prompt_id": "p12", "session_name": "search index", "cwd": str(WORK), "workspace": {"current_dir": str(WORK)},
            "model": {"display_name": "Opus"}, "effort": {"level": "high"}, "context_window": {"total_input_tokens": 84_000},
            "cost": {"total_duration_ms": 1_500_000, "total_api_duration_ms": 420_000, "total_lines_added": 212, "total_lines_removed": 38}}
    terminal("status-bar", browser, ("", draw_status.draw(data, HOME, 1.84, 200_000)), width=150)


def tmux(browser):
    """A tmux inside a tmux: the outer one is the screen on which the inner one draws its bar."""
    os.environ["TMUX_TMPDIR"] = str(HOME)  # servers of their own, away from those of the user
    inner, outer = ["tmux", "-u", "-L", "inner", "-f", str(ROOT / "src/ww/tmux/tmux.conf")], ["tmux", "-u", "-L", "outer", "-f", "/dev/null"]
    shell = "env PS1='$ ' sh"
    try:
        for step in ([*inner, "new-session", "-d", "-s", "search", "-n", "lead", "-c", str(WORK), "-x", str(WIDTH), "-y", "7", shell],
                     [*inner, "new-window", "-d", "-n", "tests", "-c", str(WORK), shell],
                     [*inner, "send-keys", "-t", "search:lead", "git --no-pager log --oneline", "Enter"],
                     [*outer, "new-session", "-d", "-x", str(WIDTH), "-y", "7", " ".join(["TMUX=", *inner, "attach", "-t", "search"])],
                     [*outer, "set", "-g", "status", "off"]):
            subprocess.run(step, check=True)
        time.sleep(2)
        seen = subprocess.run([*outer, "capture-pane", "-e", "-p"], check=True, text=True, capture_output=True).stdout
    finally:
        for server in (outer, inner):
            subprocess.run([*server, "kill-server"], check=False, capture_output=True)
    terminal("tmux", browser, ("", seen))


def lead(browser):
    from ww.analytics.db import init_db

    os.environ["WW_ANALYTICS_DB"] = str(DATABASE)
    conn = init_db(DATABASE)
    now = datetime.now(timezone.utc)
    conn.executemany("INSERT INTO sessions (id, ide, project, cwd, name, team, agent_name, created_at, closed_at) VALUES (?, 'claude-code', 'shop', ?, ?, ?, ?, ?, ?)", [
        (sid, str(WORK), name, team, mate, *[(now - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%S") for h in (hours + 1, hours)])
        for sid, name, team, mate, hours in [("5f1c22ab-1", "search lead", None, None, 2), ("81d0e3c7-1", "index", "session-5f1c22ab", "index", 3),
                                             ("c02b97fe-1", "page", "session-5f1c22ab", "page", 26)]])
    conn.commit()
    conn.close()
    (WORK / "docs" / "state").mkdir(parents=True, exist_ok=True)
    (WORK / "docs" / "state" / "todo.md").write_text("- [ ] The page shows no message when nothing is found\n")
    terminal("lead", browser, ("ww lead brief", ww("lead", "brief", folder=WORK)))


def tasks(browser):
    def issue(number: int, title: str, claim: str = "", waits_for: int = 0) -> dict:
        at = (datetime.now(timezone.utc) - timedelta(hours=number - 10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        said = [{"id": "c", "body": f"claimed-by: {claim}", "createdAt": at, "viewerDidAuthor": True}] if claim else []
        return {"number": number, "title": title, "url": "", "viewerDidAuthor": True, "labels": {"nodes": [{"name": "claimed"}] if claim else []},
                "blockedBy": {"nodes": [{"number": waits_for, "state": "OPEN"}] if waits_for else []}, "comments": {"totalCount": len(said), "nodes": said}}

    found = [issue(12, "[search] IMPL-A — Build the index", "feat/search @ search - (claude 5f1c22ab)"),
             issue(13, "[search] IMPL-B — Words with an accent", "feat/search @ search - (codex 22cd7e58)"),
             issue(14, "[search] IMPL-C — The page", waits_for=12), issue(15, "[search] IMPL-D — Say when nothing was found")]
    github = HOME / "bin" / "gh"
    github.write_text("#!/bin/sh\ncat <<'END'\n"
                      + json.dumps([{"data": {"repository": {"issues": {"nodes": found}}}}]) + "\nEND\n")
    github.chmod(0o755)
    terminal("tasks", browser, ("ww task list --repo you/shop", ww("task", "list", "--repo", "you/shop", folder=WORK)))


def ask(browser):
    """`ww ask` with programs that stand in for Codex and OpenCode, so no model is asked."""
    from ww import model_list

    says = {"codex": "1. The plan builds the index before it says what a product is.\n2. No step tests a name with an accent.\n",
            "opencode": "The order is good. Step 3 can be left out: the page does it already.\n"}
    knows = {"codex": {"gpt-6.3-astra": ["low", "high"]}, "opencode": {"zai-coding-plan/glm-5.4": ["low", "high"]}}
    for tool, text in says.items():
        program = HOME / "bin" / tool
        program.write_text(f"#!{sys.executable} -S\n" + (ROOT / "tests/python/fixtures/ask_tool.py").read_text())
        program.chmod(0o755)
        program.with_suffix(".json").write_text(json.dumps({"version": "1.0", "login": True if tool == "codex" else ["zai-coding-plan"], "models": knows[tool],
                                                             "reply": {"pieces": [text], "tokens": [900, 0, 60, 400]}}))
    row = {"reasoning_options": [{"type": "effort", "values": ["low", "high"]}]}
    listed = {"anthropic": {"models": {"claude-opus-5-6": row}}, "openai": {"models": {"gpt-6.3-astra": row}}, "zai-coding-plan": {"models": {"glm-5.4": row}}}
    model_list.keep(model_list.read_raw(json.dumps(listed).encode()), time.time())
    (WORK / "plan.md").write_text("1. Build the index\n2. Search in it\n3. Show the answer\n")
    line = ["ask", "astra", "glm", "--input", "plan.md", "--out", "reviews"]
    # This home folder is in /tmp, and `ww ask` starts no program from there.
    os.environ["WW_ASK_TEST"] = json.dumps({"ww.ask_places.SYSTEM_TMP": "/nowhere"})
    done = subprocess.run([sys.executable, str(ROOT / "tests/python/fixtures/ask_main.py"), *line], cwd=WORK, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    if done.returncode:
        sys.exit(done.stdout)
    terminal("ask", browser, (f"ww {' '.join(line)}", done.stdout), ("cat reviews/astra.md", (WORK / "reviews/astra.md").read_text()),
             ("cat reviews/glm.md", (WORK / "reviews/glm.md").read_text()))


def review_loop(browser):
    said = ww("find-issues", "run", "--project", "search", "--phases", "prd,spec", "--output", "found.md", folder=WORK)
    terminal("review-loop", browser, ("ww find-issues run --project search --phases prd,spec --output found.md", said),
             ("cat found.md", (WORK / "found.md").read_text()))


ALL = {f.__name__.replace("_", "-"): f for f in (
    setup, tmux, settings, feature, edit_gate, standing_rules, status_bar, live_page, overview, session_history,
    terminal_dashboard, memory, lead, tasks, ask, review_loop)}


def main(names: list[str]) -> None:
    unknown = set(names) - set(ALL)
    if unknown:
        sys.exit(f"No picture is called {', '.join(sorted(unknown))}. There are: {', '.join(ALL)}.")
    from playwright.sync_api import sync_playwright

    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache" / "ms-playwright"))
    PICTURES.mkdir(parents=True, exist_ok=True)
    prepare()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for name in names or ALL:
                ALL[name](browser)
                print(f"pic/features/{name}.png")
            browser.close()
    finally:
        shutil.rmtree(HOME, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1:])
