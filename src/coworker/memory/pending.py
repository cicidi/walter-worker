"""Pending queue — staged skill review before promotion.

Auto-created skills land in ~/.coworker/pending/skills/ as JSON files. The user
reviews and approves/rejects them. Unreviewed items expire after 30 days.

Nothing stages a *patch* to an existing skill: record_patch below is named for
PRD §5.3 but no code path calls it, and there is no patch flow for it to
record. Only creation is implemented.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path

from ..config import SKILL_NAME_RULE, leaves_folder, valid_skill_name

logger = logging.getLogger(__name__)

DEFAULT_PENDING_DIR = "~/.coworker/pending/skills"
# Where approve() promotes a skill to. A module constant like the one above so
# tests can redirect it; it was hardcoded to Path.home(), so exercising approve
# wrote real skills into the user's ~/.coworker/skills/.
DEFAULT_ACTIVE_DIR = "~/.coworker/skills"
# The IDE command directories install.sh keeps identical; a promoted skill has
# to be written to both or the two drift apart.
DEFAULT_IDE_COMMAND_DIRS = ("~/.claude/commands", "~/.opencode/instructions")
AUTO_EXPIRE_DAYS = 30


def _pending_dir() -> Path:
    return Path(DEFAULT_PENDING_DIR).expanduser()


def _skill_id(name: str) -> str:
    return name.replace(" ", "-").lower()


def _record(skill_id: str) -> Path | None:
    """The file of a proposal; None when there is none, or when the id would lead out of the queue."""
    path = _pending_dir() / f"{skill_id}.json"
    return path if not leaves_folder(skill_id) and path.exists() else None


def _read(path: Path) -> dict | None:
    """A proposal as it is stored; None when the file cannot be read or is no proposal."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("name"), str) else None


def _sandbox_check(data: dict) -> list[str]:
    """Basic sandbox validation before skill promotion (PRD §5.6).

    Checks:
    1. Skill name is non-empty and valid
    2. No dangerous shell patterns in description
    3. Source session is valid
    Returns list of issue strings (empty = safe to promote).
    """
    issues = []
    name = data.get("name", "")
    desc = data.get("description", "")

    # Check 1: Valid name
    if not name or len(name) < 3:
        issues.append("Skill name too short (<3 chars)")
    if not valid_skill_name(_skill_id(name)):
        issues.append(f"Skill name refused: {SKILL_NAME_RULE}")

    # Check 2: No dangerous shell patterns
    dangerous_patterns = [
        "rm -rf", "sudo ", "chmod 777", "curl", "wget",
        "eval ", "exec(", "__import__", "subprocess",
        "/etc/passwd", "/etc/shadow", "~/.ssh",
    ]
    for pattern in dangerous_patterns:
        if pattern in desc.lower():
            issues.append(f"Description contains dangerous pattern: '{pattern}'")

    # Check 3: Source session present
    if not data.get("source_session"):
        issues.append("Missing source_session in skill metadata")

    return issues


def _skill_text(data: dict) -> str:
    # A session that uses the skill is given the text under the header only, so the
    # description stands there too. In the header it is quoted: a colon in it would
    # make the header unreadable.
    description = data.get("description") or "Auto-generated skill"
    return (f"---\n"
            f"name: {json.dumps(_skill_id(data['name']), ensure_ascii=False)}\n"
            f"description: {json.dumps(description, ensure_ascii=False)}\n"
            f"---\n\n"
            f"# {data['name']}\n\n"
            f"{description}\n\n"
            f"Auto-promoted from pending review. Source session: {data.get('source_session', 'unknown')}\n")


def _command_dirs() -> list[Path]:
    from coworker.config import opencode_enabled

    dirs = DEFAULT_IDE_COMMAND_DIRS if opencode_enabled() else DEFAULT_IDE_COMMAND_DIRS[:1]
    return [Path(p).expanduser() for p in dirs]


def _in_the_way(data: dict) -> Path | None:
    """Another skill or command of this name: approving would keep that file and drop the proposal's text."""
    skill_id = _skill_id(data["name"])
    places = [Path(DEFAULT_ACTIVE_DIR).expanduser() / skill_id / "SKILL.md"]
    places += [folder / f"{skill_id}.md" for folder in _command_dirs()]
    text = _skill_text(data).encode()
    return next((p for p in places if p.exists() and p.read_bytes() != text), None)


def _promote_to_active(data: dict) -> None:
    """Copy an approved pending skill to the active skills directory."""
    skill_name = data["name"]
    skill_id = _skill_id(skill_name)
    active_dir = Path(DEFAULT_ACTIVE_DIR).expanduser() / skill_id
    active_dir.mkdir(parents=True, exist_ok=True)

    skill_md = active_dir / "SKILL.md"
    skill_md.write_text(_skill_text(data), encoding="utf-8")

    # Write usage.json
    usage = {
        "provenance": "agent",
        "total_calls": data.get("tool_call_count", 0),
        "state": "active",
        "created_at": data.get("staged_at", ""),
        "promoted_at": data.get("approved_at", ""),
        "source_session": data.get("source_session", ""),
    }
    (active_dir / "usage.json").write_text(json.dumps(usage, indent=2))

    # Install to ~/.claude/commands/ so Claude Code can load it as a slash command
    _install_to_ide_dirs(skill_id, skill_md)

    logger.info("Promoted skill %s to active skills directory", skill_id)


def _install_to_ide_dirs(skill_id: str, skill_md_path: Path) -> None:
    """Copy a promoted skill into both IDE command directories.

    install.sh keeps ~/.claude/commands/ and ~/.opencode/instructions/ identical
    - its step 11 mirrors the first into the second, and the 30-minute health
    check reports any difference as COMMANDS_DIFF. This copied to the Claude dir
    only, so promoting a skill (the dashboard's approve button, `memory train`)
    left the two out of step until the next `ww sync`.
    """
    content = skill_md_path.read_text(encoding="utf-8")
    for target in _command_dirs():
        try:
            target.mkdir(parents=True, exist_ok=True)
            dst = target / f"{skill_id}.md"
            if not dst.exists():
                dst.write_text(content, encoding="utf-8")
                logger.info("Installed skill %s to %s", skill_id, target)
        except Exception as e:
            logger.warning("Failed to install skill %s to %s: %s", skill_id, target, e)


def find(name: str) -> dict | None:
    """The draft of that name, whatever was decided on it."""
    path = _record(_skill_id(name))
    return _read(path) if path else None


def stage_skill(name: str, description: str, tool_call_count: int, session_id: str, by_user: bool = False) -> str:
    """Stage a new skill candidate to the pending queue.

    Returns the skill ID (filename without .json). Raises RuntimeError when the
    name is refused or the circuit breaker has tripped.

    The breaker caps auto-evolution at 3 skills per 24h (spec §6/§9). It was
    implemented and tested in memory/safety.py but nothing consulted it: this
    function staged unconditionally, and capture.py wrote the pending file
    itself without even calling here. It does not apply to what the user asks
    for (`by_user`).
    """
    from coworker.memory.safety import (
        CIRCUIT_BREAKER_LIMIT,
        CIRCUIT_BREAKER_WINDOW_HOURS,
        record_auto_evolution,
    )

    skill_id = _skill_id(name)
    if not valid_skill_name(skill_id):
        raise RuntimeError(f"Skill {name!r} is not proposed: {SKILL_NAME_RULE}")
    if not by_user and not record_auto_evolution("create", name, description):
        raise RuntimeError(
            f"Circuit breaker tripped - refusing to stage skill {name!r} "
            f"(limit {CIRCUIT_BREAKER_LIMIT} per {CIRCUIT_BREAKER_WINDOW_HOURS}h)"
        )

    payload = {
        "name": name,
        "description": description,
        "tool_call_count": tool_call_count,
        "source_session": session_id,
        "staged_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "pending",
    }
    path = _pending_dir() / f"{skill_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2))
    logger.info("Staged skill: %s", name)
    return skill_id


def list_pending() -> list[dict]:
    """List all pending skill items, sorted by staged_at descending."""
    d = _pending_dir()
    if not d.exists():
        return []
    items = []
    for f in sorted(d.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        if data := _read(f):
            items.append({**data, "id": f.stem})
    return items


def approve(skill_id: str) -> bool:
    """Approve a pending skill — promote to active skills directory. One that was rejected stays so.

    A proposal whose name another skill has stays as it is: refusal() names the file.
    """
    path = _record(skill_id)
    data = _read(path) if path else None
    if not data or data.get("status") == "rejected":
        return False

    # Sandbox basic check (S-7, PRD §5.6)
    issues = _sandbox_check(data)
    if issues:
        logger.warning("Sandbox check failed for %s: %s", skill_id, issues)
        data["sandbox_failures"] = issues
        data["status"] = "rejected"
        data["rejected_reason"] = "; ".join(issues)
        path.write_text(json.dumps(data, indent=2))
        return False

    there = Path(DEFAULT_ACTIVE_DIR).expanduser() / _skill_id(data["name"]) / "SKILL.md"
    if data.get("status") != "approved" or not there.exists():
        if _in_the_way(data):
            return False
        # Recorded as approved only once it is in its place.
        data["approved_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        _promote_to_active(data)
        data["status"] = "approved"
        path.write_text(json.dumps(data, indent=2))
        logger.info("Approved skill: %s", skill_id)
    return True


def failures(skill_id: str) -> list[str]:
    """Why the safety check refused a skill; empty when it did not."""
    path = _record(skill_id)
    return ((_read(path) if path else None) or {}).get("sandbox_failures", [])


def refusal(skill_id: str) -> str:
    """Why approve() refused a skill, in a sentence; empty when no proposal has this id."""
    path = _record(skill_id)
    if not path:
        return ""
    data = _read(path)
    if not data:
        return f"Its record cannot be read: {path}"
    if why := failures(skill_id):
        return f"It failed the safety check and is rejected: {'; '.join(why)}"
    if data.get("status") != "rejected" and (other := _in_the_way(data)):
        return f"Something else has this name already: {other}. Add the text to it by hand, or reject the proposal"
    return f"It was rejected before. To make it by hand: ww skill new {skill_id}"


def reject(skill_id: str) -> bool:
    """Reject a pending skill."""
    path = _record(skill_id)
    data = _read(path) if path else None
    if not data:
        return False
    data["status"] = "rejected"
    data["rejected_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.write_text(json.dumps(data, indent=2))
    logger.info("Rejected skill: %s", skill_id)
    return True


def batch_approve(item_type: str | None = None) -> tuple[int, dict[str, str]]:
    """Approve all pending items, optionally filtered by type.

    Returns how many were approved, and why each of the others was not.
    """
    count, refused = 0, {}
    for item in list_pending():
        if item_type and item.get("type") != item_type:
            continue
        if item.get("status") == "pending":
            if approve(item["id"]):
                count += 1
            else:
                refused[item["id"]] = refusal(item["id"])
    return count, refused


def expire_old_items(days: int = AUTO_EXPIRE_DAYS) -> int:
    """Auto-reject items that have been pending for more than `days`.

    Returns count of expired items.
    """
    d = _pending_dir()
    if not d.exists():
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    count = 0
    for f in d.glob("*.json"):
        try:
            data = json.loads(f.read_text())
            if data.get("status") != "pending":
                continue
            staged = datetime.strptime(data["staged_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if staged < cutoff:
                data["status"] = "expired"
                data["expired_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                f.write_text(json.dumps(data, indent=2))
                count += 1
        except Exception:
            continue
    if count:
        logger.info("Expired %d pending items", count)
    return count

def record_patch(skill_name: str) -> None:
    """Record a skill patch for tracking (PRD §5.3).

    Nothing calls this, because nothing patches a skill — skills are only ever
    created and staged, never modified in place. The function works, but it
    records a history of an operation the project does not perform. Wiring it
    means building the patch flow first; until then it is a placeholder, in the
    same position as record_version below.
    """
    import json
    from datetime import datetime, timezone
    path = _pending_dir() / f"{skill_name}-patches.json"
    patches = []
    if path.exists():
        try:
            patches = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            pass  # unreadable or corrupt — start a fresh list
    patches.append({"timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "skill": skill_name})
    path.write_text(json.dumps(patches, indent=2))

def record_version(skill_name: str, version: int = 1) -> None:
    """Record a skill's version number and timestamp.

    Named for PRD §5.6 / S-8 rollback, but no rollback exists and this is not
    called from anywhere. It also records only a number - not the promoted
    SKILL.md - so a rollback could not restore anything from it as it stands.
    Storing content here is the prerequisite for implementing one.
    """
    import json
    from datetime import datetime, timezone
    path = _pending_dir() / f"{skill_name}-versions.json"
    versions = []
    if path.exists():
        try:
            versions = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            pass  # unreadable or corrupt — start a fresh list
    versions.append({"version": version, "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    if len(versions) > 5:
        versions = versions[-5:]  # keep last 5
    path.write_text(json.dumps(versions, indent=2))
