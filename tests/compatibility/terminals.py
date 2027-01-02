"""TST-O. Run with an editable install, tmux and both CLIs. No prompts or model requests.

Only fixture data flows through the status commands. Keep raw captures in a private
directory for checking the field-level differences that the smoke assertions allow.
"""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

TITLE = "跨客户端验证 Long multilingual session with spaces and wide characters"
WIDTHS = (80, 120, 153, 200)
CODEX_ROWS = ("project path:", "model:", "branch:", "session ID:")


def adapter(client):
    from ww.analytics import codex_footer, draw_status
    if client == "claude":
        data = json.load(sys.stdin)
        data.update(session_name=TITLE, model={"display_name": "Sol"}, effort={"level": "high"},
                    context_window={"total_input_tokens": 83})
        print(draw_status.draw(data, Path.home(), 4, 100))
    else:
        actual = codex_footer.render

        def fixture(state):
            state["thread"].update(name=TITLE, model={"display_name": "Sol", "reasoning_level": "high"},
                                   usage={"context": {"used_tokens": 83, "context_window_size": 100},
                                          "cost": {"total_cost_usd": 4}})
            sid = state["thread"].get("id")
            if sid:
                draft = Path.home() / f"expanded.{os.getpid()}"
                draft.write_text(codex_footer.full_view(sid))
                draft.replace(Path.home() / "expanded")
            return actual(state)
        codex_footer.render = fixture
        codex_footer.main()


def client_command(client, env):
    executable = shutil.which(client)
    if client == "codex":
        # A shared app-server can fail to create its socket under a temporary CODEX_HOME.
        help_text = subprocess.check_output([executable, "--help"], env=env, text=True, timeout=8)
        if "--no-daemon" in help_text.split():
            return [executable, "--no-daemon"]
    return [executable]


def capture(client, color, root, target):
    import shlex

    work = root / "sample"
    work.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "check", str(work)], check=True)
    (work / "CLAUDE.local.md").write_text("<!-- FEATURE:parity START -->\n<!-- FEATURE:parity END -->\n")
    config = root / ("." + client)
    config.mkdir()
    command = [sys.executable, str(Path(__file__).resolve()), client]
    if client == "claude":
        (config / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": shlex.join(command)}}))
        (config / ".claude.json").write_text(json.dumps({
            "hasCompletedOnboarding": True, "customApiKeyResponses": {"approved": ["fixture"]},
            "projects": {str(work): {"hasTrustDialogAccepted": True}}}))
    else:
        (config / "config.toml").write_text(f"""
model_provider = "fixture"
[model_providers.fixture]
name = "Fixture"
base_url = "http://127.0.0.1:1/v1"
wire_api = "responses"
[projects.{json.dumps(str(work))}]
trust_level = "trusted"
[mcp_servers.ww]
command = {json.dumps(command[0])}
args = {json.dumps(command[1:])}
env_vars = ["TMUX", "TMUX_PANE", "CODEX_HOME"]
[tui]
screen_reader_detection_done = true
status_line_provider = {{server = "ww", tool = "statusline"}}
""")
    env = dict(PATH=os.environ["PATH"], HOME=str(root), USER="fixture", TERM="xterm-256color",
               COLORTERM="truecolor", CODEX_HOME=str(root / ".codex"), CLAUDE_CONFIG_DIR=str(root / ".claude"),
               CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", ANTHROPIC_BASE_URL="http://127.0.0.1:1",
               ANTHROPIC_API_KEY="fixture", OPENAI_API_KEY="fixture")
    if not color:
        env["NO_COLOR"] = "1"
    socket = "ww-test-" + uuid.uuid4().hex

    def tmux(*args):
        return subprocess.check_output(["tmux", "-L", socket, *args], text=True, env=env, timeout=8)

    tmux("-f", "/dev/null", "new-session", "-d", "-x", "80", "-y", "45", "-s", "sample", "-c", str(work), *client_command(client, env))
    try:
        if client == "codex":
            # An idle, empty composer can reserve a line for navigation hints.
            for _ in range(30):
                if "📁 project path:" in tmux("capture-pane", "-p"):
                    break
                time.sleep(0.4)
            tmux("send-keys", "-l", "fixture draft")
        for width in WIDTHS:
            tmux("resize-window", "-x", str(width), "-y", "45")
            time.sleep(1.6)
            for _ in range(20):
                screen = tmux("capture-pane", "-p")
                if "💰 cost:" in screen and "🪪 session name:" in screen:
                    break
                time.sleep(0.4)
            raw = tmux("capture-pane", "-pe")
            name = f"{client}-{width}-{'color' if color else 'plain'}"
            (target / name).write_text(raw)
            fields = [s for s in ("🎯 feature:", "🤖 model:", "💭 ctx:", "83%", "💰 cost:", "$4.00", "🪪 session name:", "session ID:") if s not in screen]
            print(name, "missing", fields, flush=True)
            # Claude Code 2.1.349 clips these at 80 columns with this long title.
            allowed = {"$4.00", "session ID:"} if client == "claude" and width == 80 else set()
            if set(fields) - allowed:
                raise RuntimeError(f"{name}: missing {fields}")
            if client == "codex":
                labels = ("project path:", "feature:", "Agent Lead:", "tmux:", "user:", "start:",
                          "model:", "effort:", "ctx:", "cost:", "turns:", "elapsed:", "avg_api:",
                          "branch:", "session change:", "local_change:", "worktree:", "last_commit:",
                          "session name:", "session ID:")
                visible = [label for label in labels if label in screen]
                missing = [label for label in labels if label not in screen]
                print(name, "overflow", missing, flush=True)
                if visible != sorted(visible, key=screen.index) or {"branch:", "local_change:"}.intersection(missing):
                    raise RuntimeError(f"{name}: unexpected default fields {visible}")
                expanded = (root / "expanded").read_text()
                (target / (name + "-expanded")).write_text(expanded)
                sid = screen.split("session ID:", 1)[1].split()[0]
                if sid not in expanded or any(label not in expanded for label in missing):
                    raise RuntimeError(f"{name}: missing same-thread overflow")
                high = [" ".join(line.split()) for line in screen.splitlines() if any(label in line for label in CODEX_ROWS)]
                if len(high) != 4 or any(label not in line for label, line in zip(CODEX_ROWS, high, strict=True)):
                    raise RuntimeError(f"{name}: expected four fixed footer lines")
                tmux("resize-window", "-y", "10")
                time.sleep(1.6)
                low_screen = tmux("capture-pane", "-p")
                low = [" ".join(line.split()) for line in low_screen.splitlines() if any(label in line for label in CODEX_ROWS)]
                (target / (name + "-low")).write_text(tmux("capture-pane", "-pe"))
                print(name, "low window footer lines", len(low), flush=True)
                prefix = high[:len(low)]
                # Codex can append a vertical overflow marker to the last visible line.
                if low and low[-1] == prefix[-1] + "…":
                    low[-1] = prefix[-1]
                if not 0 < len(low) < 4 or low != prefix:
                    raise RuntimeError(f"{name}: expected the same leading lines in a low window")
            usage = next(line for line in raw.splitlines() if "💭" in line)
            red = "38;5;131m" if client == "claude" else "38;2;175;95;95m"
            if color and (red + "█" not in usage or (width >= 120 and red + "$4.00" not in usage)):
                raise RuntimeError(f"{name}: wrong high-usage colors")
            if not color and re.search(r"\x1b\[[0-9;]*38;[25];", usage):
                raise RuntimeError(f"{name}: color despite NO_COLOR")
    finally:
        subprocess.run(["tmux", "-L", socket, "kill-server"], env=env, timeout=5)


def run():
    target = Path(tempfile.mkdtemp(prefix="ww-terminal-evidence-"))
    print(target, flush=True)
    for client in ("claude", "codex"):
        if not shutil.which(client):
            sys.exit(f"Blocked: {client} unavailable")
        subprocess.run([client, "--version"], check=True)
        for color in (True, False):
            with tempfile.TemporaryDirectory() as temp:
                capture(client, color, Path(temp), target)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        adapter(sys.argv[1])
    else:
        run()
