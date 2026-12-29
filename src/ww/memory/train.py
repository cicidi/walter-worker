"""Batch training pipeline — spec §12.4.

Reads all past sessions from analytics.db, extracts lessons via the
LLM client (Claude Haiku; a cloud model only when cloud_llm names one,
memory-platform ARD-J), aggregates across sessions, deduplicates, and
identifies the top 10 skills and experiences.
"""

from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime, timezone

from .. import language, llm_queue, places, settings

logger = logging.getLogger(__name__)

# Batch training has no live session, but staged skills must carry a
# source_session or _sandbox_check rejects them at approval.
TRAINING_SESSION = "training-pipeline"

#: So many sessions in a row without an answer: the model is away, and each further one would take minutes to say so.
AWAY_AFTER = 3


def run_training_pipeline(
    mem0_client,
    llm_client,
    db,
    limit: int | None = None,
    skip_existing: bool = True,
    target_skills: int = 10,
    target_experiences: int = 10,
) -> dict:
    """Run the complete training pipeline per spec §12.4.

    1. Read ALL past sessions from analytics.db
    2. Extract lessons + skill_candidates per session
    3. Aggregate: merge similar lessons, deduplicate, find recurring patterns
    4. Write top N skills to ~/.ww/pending/skills/
    5. Write top N experiences to mem0
    6. Generate training report

    Args:
        mem0_client: Mem0Client instance.
        llm_client: LLMClient instance.
        db: AnalyticsDB connection.
        limit: Max sessions (None = all).
        skip_existing: Skip sessions already in mem0.
        target_skills: Number of top skills to stage.
        target_experiences: Number of top experiences to store.

    Returns:
        Stats dict with sessions_processed, lessons_extracted, skills_staged, etc.
    """
    from ww.memory.pending import stage_skill
    from ww.memory.capture import as_text
    from ww.memory.engine import extract_and_store
    from ww.memory.llm import ModelUnavailable
    from ww.analytics.db import list_all_sessions as db_list_sessions
    from ww.analytics.db import get_transcript as db_get_transcript

    stats = {
        "sessions_processed": 0,
        "lessons_extracted": 0,
        "skills_identified": 0,
        "skills_staged": 0,
        "experiences_stored": 0,
        "queued": 0,
        "waiting": 0,
        "stopped": False,
        "errors": [],
    }

    all_lessons: list[dict] = []
    all_skill_candidates: list[dict] = []

    # 1. Read sessions
    try:
        sessions = db_list_sessions(db)
    except Exception as exc:
        logger.error("Failed to list sessions: %s", exc)
        stats["errors"].append(str(exc))
        return stats

    # 2. Process each session
    keeps, silent = settings.get("memory.capture"), 0  # with memory.capture off the queue drops a session unread
    for session in sessions:
        if limit and stats["sessions_processed"] >= limit:
            break

        session_id = session.get("id", "")
        if not session_id:
            continue

        if keeps and llm_queue.waits("capture", session_id):
            stats["waiting"] += 1
            continue  # it is done from there; done here too, its lessons would be stored twice

        if skip_existing:
            try:
                existing = mem0_client.search(query=".", filters={"source_session": session_id}, top_k=1)
                if existing:
                    continue
            except Exception:
                pass

        try:
            transcript = db_get_transcript(db, session_id)
        except AttributeError:
            transcript = None

        if not transcript:
            continue

        transcript_text = as_text(transcript)

        # Skip sessions with too little content to extract meaningful lessons
        content_chars = sum(len(m.get("content", "") or "") for m in transcript)
        if content_chars < 500:
            continue

        project = session.get("project") or "walter-worker"
        try:
            result = extract_and_store(mem0_client, llm_client, session_id, transcript_text, project=project)
            silent = 0
            all_lessons.extend(result.lessons)
            all_skill_candidates.extend(result.skill_candidates)
            stats["lessons_extracted"] += result.stats.get("stored", 0)
            stats["skills_identified"] += len(result.skill_candidates)
        except ModelUnavailable as exc:
            silent += 1
            if exc.retry_later and keeps:  # as at the end of a session
                llm_queue.put("capture", session_id, {"session_id": session_id, "transcript_path": "", "project": project})
                stats["queued"] += 1
            else:
                off = "memory.capture off" if exc.retry_later else "a cloud model allowed"
                why = f"the model gave no answer, and with {off} no session waits in the queue" if exc.__cause__ else exc
                stats["errors"].append(f"{session_id} was not trained: {why}")
        except Exception as exc:
            silent = 0
            logger.error("Session %s failed: %s", session_id, exc)
            stats["errors"].append(f"{session_id}: {exc}")

        stats["sessions_processed"] += 1
        if stats["sessions_processed"] % 10 == 0:
            logger.info("Training: %d sessions, %d lessons, %d skills",
                        stats["sessions_processed"], stats["lessons_extracted"], stats["skills_identified"])
        if silent == AWAY_AFTER:
            stats["stopped"] = True
            break

    # 3. Aggregate: deduplicate and rank
    skill_freq = Counter()
    for sc in all_skill_candidates:
        name = sc.get("name", "")
        if name:
            skill_freq[name] += 1

    # Top skills by frequency (≥3 occurrences)
    top_skills = [(name, count) for name, count in skill_freq.most_common(target_skills) if count >= 3]

    # 4. Stage top skills
    #
    # Through pending.stage_skill, not a hand-written payload: that applies the
    # circuit breaker, and it records source_session, which _sandbox_check
    # requires. This wrote the file itself with "source" instead, so every skill
    # the training pipeline staged was rejected at approval as
    # "Missing source_session in skill metadata".
    for name, count in top_skills:
        try:
            stage_skill(
                name=name,
                description=f"在 {count} 个 session 里重复出现的做法（训练流程自动发现）" if language.chinese()
                else f"Seen in {count} sessions (found by the training run)",
                tool_call_count=count,
                session_id=TRAINING_SESSION,
            )
        except RuntimeError as exc:
            logger.warning("Skill not staged: %s", exc)
            continue
        stats["skills_staged"] += 1
        logger.info("Staged skill: %s (frequency: %d)", name, count)

    # 5. Generate training report
    report_path = places.folder() / "memory" / f"training-report-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.md"
    places.mkdir(report_path.parent)
    report_lines = [
        "# Training Report",
        f"> Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC",
        "",
        f"- **Sessions processed:** {stats['sessions_processed']}",
        f"- **Lessons extracted:** {stats['lessons_extracted']}",
        f"- **Skills identified:** {stats['skills_identified']}",
        f"- **Skills staged:** {stats['skills_staged']}",
        f"- **Experiences stored:** {stats['experiences_stored']}",
        f"- **Sessions that wait in the queue:** {stats['queued'] + stats['waiting']}",
        "",
        "## Top Skills",
        "",
    ]
    for name, count in top_skills:
        report_lines.append(f"- **{name}** — appeared in {count} sessions")
    report_lines.append("")
    if stats["errors"]:
        report_lines.append(f"## Errors ({len(stats['errors'])})")
        for e in stats["errors"][:20]:
            report_lines.append(f"- {e}")
    report_path.write_text("\n".join(report_lines))
    logger.info("Training report: %s", report_path)

    return stats


def auto_generate_skills(mem0_client, llm_client, db, min_occurrences: int = 3) -> list[str]:
    """Auto-generate skills from repeated task patterns (TR-1)."""
    from ww.memory.pending import stage_skill

    lessons = []
    try:
        results = mem0_client.search(query=".", filters={"type": "lesson"}, top_k=200)
        for r in results:
            topic = r.get("metadata", {}).get("topic", "")
            if topic:
                lessons.append(topic)
    except Exception:
        # Search is best-effort: finishing with no lessons beats failing the run.
        # Narrowed from a bare `except:` so Ctrl-C and SystemExit still propagate.
        pass

    from collections import Counter
    freq = Counter(lessons)
    generated = []
    for topic, count in freq.most_common(10):
        if count >= min_occurrences:
            skill_id = topic.replace(" ", "-").lower()[:40]
            # Same reason as step 4 above: the gate lives in stage_skill, and so
            # does the source_session the sandbox check requires.
            try:
                stage_skill(
                    name=skill_id,
                    description=f"由 {count} 条重复的经验自动生成" if language.chinese()
                    else f"Made from {count} lessons on the same topic",
                    tool_call_count=count,
                    session_id=TRAINING_SESSION,
                )
            except RuntimeError as exc:
                logger.warning("Skill not generated: %s", exc)
                continue
            generated.append(skill_id)
    return generated
