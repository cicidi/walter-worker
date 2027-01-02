"""Wrong-history injection — injects past-mistake prevention rules into Claude context.

Reads all wrong-history entries, extracts prevention rules from critical/high
severity entries, and injects them into CLAUDE.local.md alongside the memory
snapshot.  Runs at session start so the agent always sees what NOT to do.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

from .. import places
from ..config import write_whole
from ..constants import SELF_EVOLVING_DOCS

logger = logging.getLogger(__name__)

#: A field label at the start of a line, e.g. `**Anti-pattern:**`. Marks where
#: a wrapped multi-line value ends.
_FIELD_LABEL_RE = re.compile(r"^\*\*[^*]+:\*\*")

#: Where entries were written until 2026-12-27, relative to the current folder.
#: A project may have committed such entries: they are still read, never written.
PROJECT_DIR = f"{SELF_EVOLVING_DOCS}/wrong-history"
MARKER_START = "<!-- WRONG-HISTORY START -->"
MARKER_END = "<!-- WRONG-HISTORY END -->"


def folder() -> Path:
    """The one place entries are written to, whatever folder the command runs in (DSGN-I)."""
    return places.folder() / "memory" / "wrong-history"


def _extract_rule(text: str) -> str:
    """The prevention rule from an entry, whole.

    A rule routinely wraps across several lines. Both callers used to read only
    the text after the marker on one line, which cut the shipped
    adversarial-review rule off at "In any adversarial review (devil-advocate,
    con/pro/judge)," — 61 of its 433 characters, ending on a comma. The index
    rebuild had its own copy of the same mistake, so fixing one would have left
    the other severing rules.

    Runs until a blank line or the next **Field:** label.
    """
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if "**Prevention rule:**" not in line:
            continue
        parts = [line.split("**Prevention rule:**")[-1].strip()]
        for cont in lines[i + 1:]:
            stripped = cont.strip()
            if not stripped or _FIELD_LABEL_RE.match(stripped):
                break
            parts.append(stripped)
        return " ".join(p for p in parts if p)
    return ""


def extract_rules(entries_dir: str | None = None) -> list[dict]:
    """Extract prevention rules from all wrong-history entries.

    Without `entries_dir` it reads our own folder and the entries that the
    current project has committed.
    Returns list of {date, severity, category, rule, summary, session_id}.
    """
    bases = [Path(entries_dir)] if entries_dir else [folder(), Path(PROJECT_DIR)]
    paths = {p.name: p for base in reversed(bases) for p in (base / "entries").glob("*.md")}

    rules: list[dict] = []
    for _, entry_path in sorted(paths.items(), reverse=True):
        try:
            text = entry_path.read_text()
        except Exception:
            continue

        # Parse frontmatter
        severity = _extract_field(text, "severity", "low")
        if severity not in ("critical", "high"):
            continue

        category = _extract_field(text, "category", "unknown")
        summary = _extract_field(text, "# ", "")
        rule = _extract_rule(text)

        if rule:
            rules.append({
                "date": _extract_field(text, "date", ""),
                "severity": severity,
                "category": category,
                "rule": rule,
                "summary": summary.strip() if summary else entry_path.stem,
                "session_id": _extract_field(text, "session_id", ""),
            })

    return rules


def build_snapshot(entries_dir: str | None = None) -> str:
    """Build a wrong-history snapshot block with bullet-point rules.

    Returns a markdown string with MARKER_START/END wrappers.
    """
    rules = extract_rules(entries_dir)
    if not rules:
        return f"{MARKER_START}\n<!-- No wrong-history entries yet -->\n{MARKER_END}"

    lines = [
        MARKER_START,
        "## 🚫 Wrong-History Prevention Rules (from past mistakes)",
        "",
        "> These rules come from real mistakes. Break them at your own risk.",
        "",
    ]

    for r in rules:
        sev_icon = "🔴" if r["severity"] == "critical" else "🟡"
        lines.append(f"- {sev_icon} **[{r['category']}]** {r['rule']} _(from {r['date']}: {r['summary']})_")

    lines.append("")
    lines.append(MARKER_END)
    return "\n".join(lines)


def inject_into_local_md(local_md_path: str, snapshot: str | None = None) -> bool:
    """Inject wrong-history rules into CLAUDE.local.md.

    Replaces existing block if present, appends if not.
    Returns True if the file was modified.
    """
    path = Path(local_md_path)
    if snapshot is None:
        snapshot = build_snapshot()

    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        write_whole(path, snapshot + "\n")
        return True

    content = path.read_text(encoding="utf-8")

    if MARKER_START in content and MARKER_END in content:
        start_idx = content.index(MARKER_START)
        end_idx = content.index(MARKER_END) + len(MARKER_END)
        new_content = content[:start_idx] + snapshot + content[end_idx:]
        if new_content != content:
            write_whole(path, new_content)
            logger.info("Updated wrong-history snapshot in %s", local_md_path)
            return True
        return False

    write_whole(path, content.rstrip() + "\n\n" + snapshot + "\n")
    logger.info("Appended wrong-history snapshot to %s", local_md_path)
    return True


def record_entry(
    summary: str,
    prevention_rule: str,
    *,
    severity: str = "high",
    category: str = "code-quality",
    what_happened: str = "",
    root_cause: str = "",
    fix: str = "",
    impact: str = "",
    tags: list[str] | None = None,
    session_id: str = "",
) -> tuple[Path | None, bool]:
    """Create a new wrong-history entry programmatically.

    Called by the auto-worker after fixing a bug to document the lesson.
    Returns the entry's path (None on failure) and whether this call created it.
    """
    # Both are read back as one line: a heading, and a rule that ends at a blank line.
    summary, prevention_rule = " ".join(summary.split()), " ".join(prevention_rule.split())
    d = folder() / "entries"
    places.mkdir(d)

    today = datetime.now().strftime("%Y-%m-%d")
    slug = re.sub(r"[^\w.]+", "-", summary.lower()).strip("-")[:60]
    path = d / f"{today}-{slug}.md"

    # The name holds only the start of the summary, so a taken name can be another lesson.
    number = 1
    while path.exists():
        text = path.read_text()
        if _extract_field(text, "# ", "") == summary and _extract_rule(text) == prevention_rule:
            logger.info("Wrong-history entry already exists: %s", path.name)
            return path, False
        number += 1
        path = d / f"{today}-{slug}-{number}.md"

    tag_list = ", ".join(tags) if tags else ""
    content = f"""---
date: {today}
session_id: {session_id}
severity: {severity}
category: {category}
tags: [{tag_list}]
---

# {summary}

**What happened:** {what_happened or summary}

**Root cause:** {root_cause or "Discovered during auto-worker inspection"}

**How it was discovered:** auto-worker health check

**Impact:** {impact or "Unknown — auto-detected"}

**Fix:** {fix or "Auto-fixed by auto-worker"}

**Prevention rule:** {prevention_rule}

**Anti-pattern:** Not following the prevention rule above

**Related entries:**
"""
    try:
        path.write_text(content)
        logger.info("Created wrong-history entry: %s", path.name)
        _rebuild_index()
        return path, True
    except Exception as e:
        logger.error("Failed to create wrong-history entry: %s", e)
        return None, False


def _rebuild_index() -> tuple[int, Path]:
    """Rebuild the wrong-history INDEX.md from all entries.

    Returns (entry count, path written) so the caller can say what it did. It
    reported neither before, so "INDEX rebuilt" was the same message whether
    the file had six entries or none.
    """
    d = folder() / "entries"
    entries = sorted(d.glob("*.md"), reverse=True) if d.exists() else []

    by_severity: dict[str, list[dict]] = {"critical": [], "high": [], "medium": [], "low": []}
    for ep in entries:
        try:
            text = ep.read_text()
            sev = _extract_field(text, "severity", "low")
            cat = _extract_field(text, "category", "unknown")
            summary = _extract_field(text, "# ", ep.stem)
            # Shared with extract_rules, so the two cannot disagree about where
            # a rule ends. This had its own copy of the single-line read.
            rule = _extract_rule(text)
            by_severity.setdefault(sev, []).append({
                "date": _extract_field(text, "date", ep.stem[:10]),
                "slug": ep.stem,
                "category": cat,
                "summary": summary.strip() if summary else ep.stem,
                "rule": rule,
            })
        except Exception:
            continue

    total = sum(len(v) for v in by_severity.values())
    lines = [
        "# Wrong History — Index",
        "",
        "> **Purpose:** Prevent repeating past mistakes.",
        f"> **Check before coding:** `grep -rl \"<keyword>\" {d}/`",
        "",
    ]

    for sev in ["critical", "high", "medium", "low"]:
        items = by_severity.get(sev, [])
        if not items:
            continue
        icon = {"critical": "🔴", "high": "🟡", "medium": "🟠", "low": "⚪"}.get(sev, "")
        lines.append(f"## {icon} {sev.capitalize()}")
        lines.append("| Date | Entry | Category | Prevention Rule |")
        lines.append("|------|-------|----------|-----------------|")
        for item in items:
            rule_short = (item["rule"][:80] + "...") if len(item["rule"]) > 80 else item["rule"]
            title, rule_short = (cell.replace("|", "\\|") for cell in (item["summary"], rule_short))
            lines.append(
                f"| {item['date']} | [{title}](entries/{item['slug']}.md) "
                f"| {item['category']} | {rule_short} |"
            )
        lines.append("")

    lines.append("## Stats")
    lines.append(f"- **Total entries:** {total}")
    for sev in ["critical", "high", "medium", "low"]:
        count = len(by_severity.get(sev, []))
        if count:
            icon = {"critical": "🔴", "high": "🟡", "medium": "🟠", "low": "⚪"}.get(sev, "")
            lines.append(f"- **{icon} {sev.capitalize()}:** {count}")

    idx_path = folder() / "INDEX.md"
    places.mkdir(idx_path.parent)
    idx_path.write_text("\n".join(lines) + "\n")
    logger.info("Rebuilt wrong-history INDEX with %d entries", total)
    return total, idx_path


def _extract_field(text: str, field: str, default: str) -> str:
    """Extract a frontmatter or markdown heading field."""
    # Frontmatter: field: value
    for line in text.split("\n"):
        if line.strip().startswith(f"{field}:"):
            return line.split(":", 1)[-1].strip()
    # Heading: # value
    if field == "# ":
        for line in text.split("\n"):
            if line.startswith("# ") and not line.startswith("# Index"):
                return line[2:].strip()
    return default
