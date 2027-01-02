import json
from pathlib import Path
from datetime import datetime
from .. import places
from .auto_import import _entry, session_scalar
from .db import active_minutes, get_db
from .normalize import canonical_tool, project_from_cwd, project_from_slug, utc_iso

BASE = places.folder() / "analytics"
SESSIONS = BASE / "sessions"


def parse_session_yaml(session_dir: Path) -> dict:
    yaml_file = session_dir / "session.yaml"
    if not yaml_file.exists():
        return {}
    data = {}
    for line in yaml_file.read_text(encoding="utf-8", errors="replace").strip().split("\n"):
        if ":" in line:
            key, _, val = line.partition(":")
            data[key.strip()] = session_scalar(val)
    return data


def import_session(session_dir: Path, conn_or_path=None):
    conn = conn_or_path if hasattr(conn_or_path, 'execute') else get_db(conn_or_path)
    info = parse_session_yaml(session_dir)
    session_id = info.get("session_id", "")
    if not session_id.strip():
        session_id = session_dir.name

    # A recorded project name is kept. A missing one, or a transcript-folder
    # slug ("-home-u-project-repo"), is replaced by the name the cwd gives;
    # a slug used as-is lists one project under two names.
    recorded = info.get("project") or ""
    if not recorded or recorded.startswith("-"):
        info["project"] = project_from_cwd(info.get("cwd", "")) or project_from_slug(recorded)

    # Auto-detect branch from git if not in YAML (Claude Code doesn't write it).
    # Without a cwd there is nothing to ask: git would answer for the folder the import runs in.
    cwd = info.get("cwd", "")
    branch = info.get("branch", "")
    if not branch and cwd:
        try:
            import subprocess
            r = subprocess.run(
                ["git", "-c", "safe.bareRepository=explicit", "branch", "--show-current"],
                capture_output=True, text=True, cwd=cwd, timeout=5,
            )
            if r.returncode == 0 and r.stdout.strip():
                branch = r.stdout.strip()
                info["branch"] = branch
        except Exception:
            pass

    # Auto-detect feature from CLAUDE.local.md if not set
    feature = info.get("feature", "")
    if not feature and cwd:
        try:
            local_md = Path(cwd) / "CLAUDE.local.md"
            if local_md.exists():
                import re
                content = local_md.read_text()
                m = re.search(r'## Active Feature:[ \t]*(\S+)', content)
                if m:
                    feature = m.group(1)
                    info["feature"] = feature
        except Exception:
            pass
    if not feature and branch:
        # e.g., "feat/self-evolving-agent" → "self-evolving-agent"
        if branch.startswith("feat/") or branch.startswith("fix/") or branch.startswith("feature/"):
            feature = branch.split("/", 1)[1] if "/" in branch else branch
            info["feature"] = feature

    conn.execute(
        """INSERT OR REPLACE INTO sessions (id, ide, project, cwd, model, feature, branch, created_at, closed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (session_id, "claude-code" if info.get("ide") == "claude" else info.get("ide", ""),
         info.get("project", ""), info.get("cwd", ""),
         info.get("model", ""), info.get("feature", ""), info.get("branch", ""),
         utc_iso(info.get("created", "")), utc_iso(info.get("closed", ""))),
    )

    # Import from raw Claude Code JSONL for full message content (hooks truncate content)
    raw_imported = False
    cwd = info.get("cwd", "")
    if cwd:
        raw_jsonl_dir = Path.home() / ".claude" / "projects" / ("-" + cwd.lstrip("/").replace("/", "-"))
        raw_jsonl = raw_jsonl_dir / f"{session_id}.jsonl"
        if raw_jsonl.exists():
            try:
                seq = 0
                for line in raw_jsonl.read_text().strip().split("\n"):
                    if not line.strip():
                        continue
                    try:
                        d = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    t = d.get("type", "")
                    ts = d.get("timestamp", "")
                    msg = d.get("message", {})
                    content = msg.get("content", "")
                    # Flatten content array into text
                    if isinstance(content, list):
                        parts = []
                        for block in content:
                            if isinstance(block, dict):
                                btype = block.get("type", "")
                                if btype == "text":
                                    parts.append(str(block.get("text", "")))
                                elif btype == "tool_use":
                                    parts.append(f"[tool:{block.get('name','?')}]")
                                elif btype == "thinking":
                                    txt = str(block.get("text", ""))
                                    if txt.strip():
                                        parts.append(f"[thinking]\n{txt}\n[/thinking]")
                            elif isinstance(block, str):
                                parts.append(block)
                        content = "\n".join(parts)
                    elif not isinstance(content, str):
                        content = ""
                    # Skip meta, local-command echoes, and system-generated user messages
                    is_real_user = (
                        t == "user"
                        # Every source but "system" is the user's: "queued" (written
                        # mid-turn), "suggestion_accepted", "sdk". "typed" alone
                        # dropped those.
                        and d.get("promptSource") != "system"
                        and not d.get("isMeta")                 # system-generated resume/command messages
                    )
                    is_assistant = t == "assistant"
                    if (is_real_user or is_assistant) and content.strip():
                        seq += 1
                        conn.execute(
                            "INSERT OR REPLACE INTO messages (session_id, seq, type, content, ts) VALUES (?, ?, ?, ?, ?)",
                            (session_id, seq, t, content, ts),
                        )
                if seq > 0:
                    raw_imported = True
            except Exception:
                pass  # fall through to hook-based messages below

    # Fallback: hook-captured messages (if raw JSONL not available)
    if not raw_imported:
        msgs_file = session_dir / "messages.jsonl"
        if msgs_file.exists():
            for line_no, line in enumerate(msgs_file.read_text(encoding="utf-8", errors="replace").strip().split("\n")):
                if not (m := _entry(line)):
                    continue
                conn.execute(
                    "INSERT OR IGNORE INTO messages (session_id, seq, type, content, ts) VALUES (?, ?, ?, ?, ?)",
                    # messages carries UNIQUE(session_id, seq), so a constant
                    # default would collapse every seq-less line into a single
                    # row via INSERT OR IGNORE. Fall back to the line number,
                    # which is unique within the file.
                    (session_id, m.get("seq", line_no), m.get("type", ""),
                     # In UTC, as every other importer stores it: the hooks write local
                     # time with an offset, and times are compared as text.
                     m.get("content", ""), utc_iso(m.get("ts", "")) or m.get("ts", "")),
                )

    pre_calls = {}
    post_calls = {}
    skill_call_ids = set()
    tools_file = session_dir / "tools.jsonl"
    if tools_file.exists():
        for line in tools_file.read_text(encoding="utf-8", errors="replace").strip().split("\n"):
            if not (t := _entry(line)):
                continue
            cid = t.get("call_id", "")
            if t.get("phase") == "before":
                pre_calls[cid] = t
            elif t.get("phase") == "after":
                post_calls[cid] = t

        all_call_ids = set(pre_calls.keys()) | set(post_calls.keys())

        # Clean old file_ops for this session before re-import (prevents duplicates)
        conn.execute("DELETE FROM file_ops WHERE session_id = ?", (session_id,))

        # Calls an earlier import of this session stored: their skills are counted already.
        seen_calls = {r[0] for r in conn.execute(
            "SELECT call_id FROM tool_calls WHERE session_id = ?", (session_id,))}

        skill_call_ids = set()
        for cid in sorted(all_call_ids):
            pre = pre_calls.get(cid, {})
            post = post_calls.get(cid, {})
            tool = canonical_tool(pre.get("tool") or post.get("tool", ""))
            tool_type = pre.get("tool_type") or post.get("tool_type", "builtin")
            server_name = pre.get("server_name") or post.get("server_name", "")
            args_json = json.dumps(pre.get("args", {})) if pre.get("args") else None
            result = post.get("result", "") or ""
            duration = post.get("duration_ms") or 0
            seq_before = pre.get("seq")
            seq_after = post.get("seq")
            ts = pre.get("ts") or post.get("ts", "")
            ts = utc_iso(ts) or ts

            if tool.lower() == "skill" and cid not in seen_calls:
                skill_call_ids.add(cid)

            conn.execute(
                """INSERT OR IGNORE INTO tool_calls
                   (session_id, call_id, tool, tool_type, server_name, args, result, duration_ms, seq_before, seq_after, ts)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (session_id, cid, tool, tool_type, server_name or None, args_json, result, duration,
                 seq_before, seq_after, ts),
            )

            if tool in ("Read", "Write", "Edit", "Glob") and pre.get("args"):
                args = pre["args"]
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                file_path = (args.get("filePath") or args.get("path") or args.get("file_path")) if isinstance(args, dict) else None
                if file_path and isinstance(file_path, str):
                    op_map = {"Read": "read", "Write": "write", "Edit": "edit", "Glob": "glob"}
                    op = op_map.get(tool, tool.lower())
                    file_type = Path(file_path).suffix.lstrip(".") or None
                    project = info.get("project", "")
                    conn.execute(
                        """INSERT OR IGNORE INTO file_ops (session_id, call_id, op, path, file_type, project, seq, ts)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (session_id, cid, op, file_path, file_type, project, seq_before or 0, ts),
                    )

    # One count per call. Claude Code sends the skill as "skill"; "name" is kept for older data.
    skill_names = []
    for cid in sorted(skill_call_ids):
        pre = pre_calls.get(cid, {})
        args = pre.get("args", {})
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                continue
        name = (args.get("skill") or args.get("name") or "") if isinstance(args, dict) else ""
        if name:
            skill_names.append(name)

    for name in skill_names:
        conn.execute("INSERT OR IGNORE INTO skills (name) VALUES (?)", (name,))
        conn.execute(
            """UPDATE skills SET total_calls = total_calls + 1,
               last_invoked = MAX(COALESCE(last_invoked, ''), ?),
               first_invoked = CASE WHEN first_invoked IS NULL THEN ? ELSE first_invoked END
               WHERE name = ?""",
            (utc_iso(info.get("created", "")),) * 2 + (name,),
        )

    msg_count = conn.execute("SELECT COUNT(*) FROM messages WHERE session_id = ?", (session_id,)).fetchone()[0]
    tool_count = conn.execute("SELECT COUNT(*) FROM tool_calls WHERE session_id = ?", (session_id,)).fetchone()[0]
    skill_count = conn.execute(
        "SELECT COUNT(*) FROM tool_calls WHERE session_id = ? AND tool = 'Skill'", (session_id,)
    ).fetchone()[0]
    read_count = conn.execute("SELECT COUNT(*) FROM file_ops WHERE session_id = ? AND op = 'read'", (session_id,)).fetchone()[0]
    write_count = conn.execute(
        "SELECT COUNT(*) FROM file_ops WHERE session_id = ? AND op IN ('write', 'edit')", (session_id,)
    ).fetchone()[0]
    bash_count = conn.execute(
        "SELECT COUNT(*) FROM tool_calls WHERE session_id = ? AND tool = 'Bash'", (session_id,)
    ).fetchone()[0]

    created = info.get("created", "")
    closed = info.get("closed", "")
    duration_min = None
    if created and closed:
        try:
            c1 = datetime.fromisoformat(created)
            c2 = datetime.fromisoformat(closed)
            duration_min = int((c2 - c1).total_seconds() / 60)
        except (ValueError, TypeError):
            pass

    if (active := active_minutes(conn, session_id)) is not None:  # else nothing but the span is known
        duration_min = active

    conn.execute(
        """INSERT OR REPLACE INTO session_stats
           (session_id, message_count, tool_count, skill_count, read_count, write_count, bash_count, duration_min, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (session_id, msg_count, tool_count, skill_count, read_count, write_count, bash_count, duration_min,
         datetime.now().isoformat()),
    )
    conn.commit()


def import_all():
    conn = get_db()
    if not SESSIONS.exists():
        print("No sessions directory found")
        return
    for session_dir in sorted(SESSIONS.iterdir()):
        if session_dir.is_dir() and not session_dir.name.startswith('.'):
            yaml_file = session_dir / "session.yaml"
            if yaml_file.exists():
                print(f"Importing {session_dir.name}...")
                import_session(session_dir, conn)
    conn.close()
    print("Done.")


if __name__ == "__main__":
    import_all()
