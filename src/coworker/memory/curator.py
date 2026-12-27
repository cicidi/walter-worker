"""Periodic maintenance — archive stale entries, merge duplicates, export MEMORY.md.

Manages the lifecycle: active -> stale (30d) -> archived (90d), and regenerates
MEMORY.md from mem0.

Spec §4.3 schedules this "every 7 days, after 2h+ idle". The interval half is
implemented as a lazy check at session end — `ww memory curate --if-due`,
wired into the Stop hook — rather than a daemon. The 2h-idle half is not
implemented.

One constraint shapes how this module reads mem0: it must not use search().
search() bumps use_count and last_used on every entry it returns, so a sweep
built on it resets the last_used of exactly the entries it is about to expire,
and _archive_old's 90-day test can then never be satisfied. Every read here
goes through Mem0Client.list_entries(), which does not record a retrieval.

Known gap: ARCHIVE_DAYS is in the spec, but the recovery command the spec
names (§4.3, `ww memory unarchive`) does not exist anywhere in the
codebase. An archived entry comes back only by being used: a search still finds
it, and the next run makes it active again (_revive).
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

STALE_DAYS = 30
ARCHIVE_DAYS = 90
CURATOR_INTERVAL_DAYS = 7

_DEFAULT_STATE_PATH = "~/.coworker/memory/.curator_last_run"
DEFAULT_EXPORT_PATH = "~/.coworker/memory/MEMORY.md"


def _resolve_state_path(state_path: str | Path | None = None) -> Path:
    return Path(state_path).expanduser() if state_path else Path(_DEFAULT_STATE_PATH).expanduser()


def is_due(
    state_path: str | Path | None = None,
    interval_days: int = CURATOR_INTERVAL_DAYS,
    now: float | None = None,
) -> bool:
    """True when the curator has not run within interval_days.

    Cheap on purpose: this runs at the end of every session, so it must
    answer before anything imports mem0.
    """
    try:
        last = float(_resolve_state_path(state_path).read_text().strip())
    except (OSError, ValueError):
        return True  # never run, or the stamp is unreadable
    return (now if now is not None else time.time()) - last >= interval_days * 86400


def mark_ran(state_path: str | Path | None = None, now: float | None = None) -> None:
    """Record that the curator ran, so the next check can tell."""
    path = _resolve_state_path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(now if now is not None else time.time()))


#: Days a raw session directory is kept after it has been imported. The hooks
#: stage each session under ~/.coworker/analytics/sessions/, import_data folds
#: it into analytics.db, and nothing removed the staging copy — 133MB across
#: 253 directories on the development machine, still growing. Only directories
#: whose session is already in the database, and untouched for this long, are
#: pruned, so nothing goes that has not been imported.
SESSION_KEEP_DAYS = 30


def _prune_imported_sessions(keep_days: int = SESSION_KEEP_DAYS) -> int:
    """Delete raw session directories already imported into analytics.db.

    Returns the number removed. With no database, nothing is provably
    imported, so nothing is deleted. The newest file counts, not the folder:
    writing on in a file of a resumed session does not change the folder's date.
    """
    import shutil
    import time
    from pathlib import Path

    from ..analytics.auto_import import _parse_session_id
    from ..analytics.db import get_db

    sessions = Path.home() / ".coworker" / "analytics" / "sessions"
    if not sessions.is_dir():
        return 0

    try:
        conn = get_db()
        known = {row[0] for row in conn.execute("SELECT id FROM sessions")}
        conn.close()
    except Exception as exc:
        logger.warning("session prune skipped, no database to check against: %s", exc)
        return 0

    cutoff = time.time() - keep_days * 86400
    removed = 0
    for d in sessions.iterdir():
        if not d.is_dir() or _parse_session_id(d) not in known:
            continue
        try:
            if max(p.stat().st_mtime for p in (d, *d.rglob("*"))) > cutoff:
                continue
            shutil.rmtree(d)
            removed += 1
        except OSError:
            pass  # in use or permission issue — leave it
    return removed


def run_curator(mem0_client, skills_dir: str | None = None, export_path: str | None = None) -> dict:
    """Run all curator maintenance tasks.

    Returns a stats dict summarizing changes.
    """
    stats: dict = {
        "revived": 0,
        "stale_marked": 0,
        "archived": 0,
        "merged": 0,
        "exported_entries": 0,
        "sessions_pruned": 0,
        "errors": [],
    }

    # 1. Take back the entries used since, and mark stale ones
    try:
        stats["revived"] = _revive(mem0_client)
        stats["stale_marked"] = _mark_stale(mem0_client)
    except Exception as exc:
        stats["errors"].append(f"stale: {exc}")

    # 2. Archive very old entries
    try:
        stats["archived"] = _archive_old(mem0_client)
    except Exception as exc:
        stats["errors"].append(f"archive: {exc}")

    # 3. Prune raw session directories the database already holds. The design
    #    puts periodic cleanup here; this is the only accumulating thing the
    #    curator can bound without judgement, since "already imported and a
    #    month old" is a fact rather than a policy.
    try:
        stats["sessions_pruned"] = _prune_imported_sessions()
    except Exception as exc:
        stats["errors"].append(f"prune: {exc}")

    # 4. Export MEMORY.md
    if export_path:
        try:
            stats["exported_entries"] = export_memory_md(mem0_client, export_path)
        except Exception as exc:
            stats["errors"].append(f"export: {exc}")

    # 4. Expire pending queue
    try:
        from coworker.memory.pending import expire_old_items
        expired = expire_old_items()
        stats["pending_expired"] = expired
    except Exception as exc:
        stats["errors"].append(f"pending_expire: {exc}")

    # 5. Score memories by recency + frequency (W-8)
    try:
        stats["scored"] = _score_memories(mem0_client)
    except Exception as exc:
        stats["errors"].append(f"score: {exc}")

    # 6. Read the code part of the graph again, from the repository that
    #    `memory sync --scan` named. A failure is only logged: as an error it
    #    would block the stamp, and every reply would then scan again.
    try:
        from coworker.memory.graphify_sync import rescan
        stats["code_scanned"] = bool(rescan())
    except Exception as exc:
        logger.warning("code scan failed, the graph is unchanged: %s", exc)

    logger.info("Curator run complete: %s", stats)
    return stats


def _entries(mem0_client, state: str) -> list[dict]:
    """Every entry in this state. A store that does not answer raises: an empty list would read as "no memories"."""
    return mem0_client.list_entries(filters={"state": state}, strict=True)


def _move(mem0_client, entries: list[dict], state: str, wanted) -> int:
    """Give the entries whose `last_used` is wanted another state. One that cannot be written waits for the next run."""
    count = 0
    for entry in entries:
        last_used = entry.get("metadata", {}).get("last_used", "")
        if last_used and wanted(last_used):
            try:
                mem0_client.update(entry["id"], metadata={"state": state})
                count += 1
            except Exception as exc:
                logger.warning("entry %s stays as it is, not %s: %s", entry["id"], state, exc)
    if count:
        logger.info("%d entries are now %s", count, state)
    return count


def _cutoff(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _revive(mem0_client) -> int:
    """Entries used within STALE_DAYS are active again, whatever they were."""
    old = _entries(mem0_client, "stale") + _entries(mem0_client, "archived")
    return _move(mem0_client, old, "active", lambda used: used >= _cutoff(STALE_DAYS))


def _mark_stale(mem0_client) -> int:
    """Mark active entries as stale if unused for STALE_DAYS."""
    return _move(mem0_client, _entries(mem0_client, "active"), "stale", lambda used: used < _cutoff(STALE_DAYS))


def _archive_old(mem0_client) -> int:
    """Archive entries that have been stale beyond ARCHIVE_DAYS."""
    return _move(mem0_client, _entries(mem0_client, "stale"), "archived", lambda used: used < _cutoff(ARCHIVE_DAYS))


def export_memory_md(mem0_client, export_path: str) -> int:
    """Generate a human-readable MEMORY.md from mem0 entries.

    Groups entries by project, then by type.
    Returns count of exported entries.
    """
    path = Path(export_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)

    projects: dict[str, list[dict]] = {}
    results = _entries(mem0_client, "active")  # of all projects

    for entry in results:
        proj = entry.get("metadata", {}).get("project", "unknown")
        projects.setdefault(proj, []).append(entry)

    lines = [
        "# MEMORY.md — Auto-generated by curator",
        f"> Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC",
        f"> Total entries: {len(results)}",
        "",
        "> ⚠️ This file is a **read-only export** from mem0. Do not edit directly.",
        "",
    ]

    for proj_name in sorted(projects):
        lines.append(f"## Project: {proj_name}")
        lines.append("")
        entries = projects[proj_name]
        # Sort by type then by memory
        entries.sort(key=lambda e: (e.get("metadata", {}).get("type", ""), e.get("memory", "")))

        current_type = None
        for entry in entries:
            etype = entry.get("metadata", {}).get("type", "lesson")
            if etype != current_type:
                current_type = etype
                lines.append(f"### {etype.title()}s")
                lines.append("")
            topic = entry.get("metadata", {}).get("topic", "")
            prefix = f"`{topic}` " if topic else ""
            lines.append(f"- {prefix}{entry.get('memory', '')}")
        lines.append("")

    path.write_text("\n".join(lines))
    logger.info("Exported %d entries to %s", len(results), export_path)
    return len(results)


def _score_memories(mem0_client) -> int:
    """Score active memories by recency + frequency. Higher score = more useful.

    Uses a simple decay model: score = use_count * recency_weight.
    Recent (used <7d ago): weight 1.0, Medium (7-30d): 0.5, Old (>30d): 0.1.
    A score that did not change is not written again: a write takes about 16 ms,
    and the curator runs in the Stop hook.
    """
    results = _entries(mem0_client, "active")

    now = datetime.now(timezone.utc)
    scored = 0
    for entry in results:
        meta = entry.get("metadata", {})
        use_count = int(meta.get("use_count", 0))
        last_used_str = meta.get("last_used", "")
        score = 0

        if last_used_str:
            try:
                last_used = datetime.strptime(last_used_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                days_since = (now - last_used).days
                if days_since < 7:
                    score = use_count * 1.0
                elif days_since < 30:
                    score = use_count * 0.5
                elif days_since < 60:
                    score = use_count * 0.1
            except ValueError:
                pass

        if meta.get("scored_at") and meta.get("score") == score:
            scored += 1
            continue
        try:
            mem0_client.update(entry["id"], metadata={
                "score": score,
                "scored_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
            scored += 1
        except Exception:
            pass

    logger.info("Scored %d active memories by recency+frequency", scored)
    return scored


def generate_report(mem0_client, export_dir: str) -> Path:
    """Generate a curator REPORT.md with metrics summary."""
    report_path = Path(export_dir).expanduser() / "REPORT.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        active = len(mem0_client.list_entries(filters={"state": "active"}))
        stale = len(mem0_client.list_entries(filters={"state": "stale"}))
        archived = len(mem0_client.list_entries(filters={"state": "archived"}))
    except Exception:
        active = stale = archived = 0

    lines = [
        "# Curator Report",
        f"> Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC",
        "",
        "## Memory Store",
        f"- Active: {active}",
        f"- Stale: {stale}",
        f"- Archived: {archived}",
        "",
    ]

    report_path.write_text("\n".join(lines))
    return report_path
