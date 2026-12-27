"""TST-V, hook part (DSGN-L, ARD-V): the hooks leave a Claude Code the user already has as it was.

A temporary home holds the user's own `~/.claude/settings.json` with a hook, a skill in
`~/.claude/skills/`, a `~/.claude/CLAUDE.md`, and a git repo that is not in the coworker
catalog. One session runs every hook script in that repo. Afterwards the files are
byte-identical, no call was refused, and the model was given nothing.

The plugin install itself is not here: it comes with the plugin packaging (IMPL-F), and the
full case runs in the dry run.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOOKS = REPO / "src" / "coworker" / "analytics" / "hooks"


def _snapshot(*roots: Path) -> dict[str, str]:
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for root in roots for p in sorted(root.rglob("*")) if p.is_file()}


def test_tst_v_hooks_change_nothing_of_the_users_claude(tmp_path):
    home = tmp_path / "home"
    claude = home / ".claude"
    write = {
        claude / "settings.json": json.dumps({"hooks": {"Stop": [{"matcher": "", "hooks": [
            {"type": "command", "command": "echo mine"}]}]}, "model": "opus"}, indent=4),
        claude / "skills" / "my-skill" / "SKILL.md": "---\nname: my-skill\n---\nmine\n",
        claude / "CLAUDE.md": "# my rules\n",
    }
    for path, text in write.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    repo = home / "code" / "theirs"
    repo.mkdir(parents=True)
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "init", "-q"], check=True)
    (repo / "a.py").write_text("x = 1\n")
    subprocess.run([*git, "add", "a.py"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
    # coworker, gh and claude must never reach the real machine or the network.
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    for name in ("coworker", "gh", "claude"):
        (fakebin / name).write_text("#!/bin/sh\ncat >/dev/null 2>&1\nexit 0\n")
        (fakebin / name).chmod(0o755)
    (home / ".ww" / "bin").mkdir(parents=True, exist_ok=True)
    (home / ".ww" / ".walter-worker").touch()
    (home / ".ww" / "bin" / "coworker").symlink_to(fakebin / "coworker")  # the one the hooks call
    env = {"HOME": str(home), "PATH": f"{fakebin}:/usr/bin:/bin", "TMPDIR": str(tmp_path),
           "WW_NOTIFY": "0", "LANG": os.environ.get("LANG", "C.UTF-8")}
    before = _snapshot(claude, repo)

    def hook(script: str, **payload) -> dict:
        body = {"session_id": "tstv", "cwd": str(repo), "transcript_path": str(tmp_path / "t.jsonl"), **payload}
        cmd = ["python3", str(HOOKS / script)] if script.endswith(".py") else ["bash", str(HOOKS / script)]
        r = subprocess.run(cmd, input=json.dumps(body), env=env, cwd=repo,
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout) if r.stdout.strip().startswith("{") else {"raw": r.stdout}

    start = hook("on-session-start.sh", source="startup")
    assert "additionalContext" not in start.get("hookSpecificOutput", {})
    for script in ("on-user-prompt.sh", "on-correction.py"):
        assert hook(script, prompt="no, that's wrong, you should have asked") in ({}, {"raw": ""})
    edits = [dict(tool_name="Edit", tool_input={"file_path": str(repo / "a.py")}),
             dict(tool_name="Write", tool_input={"file_path": str(repo / "new.py")}),
             dict(tool_name="Bash", tool_input={"command": "git commit -am x"})]
    for call in edits:
        assert hook("on-pre-tool.sh", **call) in ({}, {"raw": ""}), "nothing refused, no note"
        hook("on-post-tool.sh", **call)
    hook("on-notification.sh", message="waiting")
    hook("on-stop.sh", stop_hook_active=False)
    hook("on-session-end.sh", reason="exit")
    # The session-end work runs detached; it removes its payload copy when done.
    for _ in range(50):
        if not list(tmp_path.glob("coworker-session-end.*")):
            break
        time.sleep(0.1)

    assert _snapshot(claude, repo) == before
    assert not (repo / "CLAUDE.local.md").exists() and not (repo / "docs").exists()
    assert (home / ".ww" / "analytics" / "sessions" / "tstv" / "tools.jsonl").is_file(), "still recorded"
    assert not (home / ".ww" / "analytics" / "sessions" / "tstv" / "edits.jsonl").exists()
