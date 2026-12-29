"""Per-turn and session-end capture — the bridge between IDE hooks and mem0.

process_turn:   Extracts lessons from a single tool event (called every PostToolUse).
process_session_end: Full-transcript reconciliation pass (called on Stop).
"""

from __future__ import annotations

import json
import logging
import re
import signal
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .. import language, places, settings
from ..redact import redact
from .llm import ModelUnavailable

logger = logging.getLogger(__name__)


#: How much of a session's text the model reads: the end of it.
TRANSCRIPT_LIMIT = 50000


def end_of(transcript: str) -> str:
    """The last TRANSCRIPT_LIMIT characters, with keys and passwords taken out before the cut.

    A private key is known by its first line. Cut first, a key without that line
    was sent; and the mere mention of the line took out all that came after it. A
    transcript of JSON never breaks a text over lines, so there each line stands alone.
    """
    if not re.match(r"\s*(\{|\[\s*\{)", transcript):  # "[user] ..." is no JSON
        return redact(transcript)[-TRANSCRIPT_LIMIT:]
    kept, room = [], TRANSCRIPT_LIMIT
    for line in reversed(transcript.splitlines()):
        if room <= 0:
            break
        kept.append(redact(line)[-room:])
        room -= len(kept[-1]) + 1
    return "\n".join(reversed(kept))


def _read_transcript(path: Path) -> str:
    """The text of a transcript. The file of a Codex session is mostly instructions and data for its model: its talk is taken out."""
    from ..analytics import codex

    if codex.is_rollout(path):
        return "\n".join(json.dumps({who: text}, ensure_ascii=False) for who, text in codex.talk(path))
    return path.read_text(encoding="utf-8", errors="replace")


def as_text(messages: list[dict]) -> str:
    """The stored messages of a session as the model reads them, each without its keys and passwords."""
    return "\n".join(f"[{m.get('role', '?')}] {redact(m.get('content') or '')}" for m in messages)


def _stored_text(session_id: str) -> str:
    """The text of a session from the database: a past session's transcript can be gone, and OpenCode keeps none."""
    from ..analytics.db import get_db, get_transcript

    conn = get_db()
    try:
        messages = get_transcript(conn, session_id)
    finally:
        conn.close()
    if not messages:
        raise LookupError(f"no messages of {session_id} are stored")
    return as_text(messages)


def project_cwd(transcript_text: str) -> str:
    """The cwd a session transcript records, or empty when it names none."""
    for line in (transcript_text or "").splitlines():
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("cwd"):
            return obj["cwd"]
    return ""


def resolve_project(cwd: str = "") -> str:
    """Project name for a session, from its cwd. Every worktree of a repo has the name of the original.

    The fallback keeps the snapshot filter working when nothing names a
    project, rather than silently matching nothing.
    """
    from ..facts import memory_project

    return memory_project(cwd) if cwd else "walter-worker"


RUN_LIMIT_SECONDS = 600


def run_limit() -> int:
    """RUN_LIMIT_SECONDS, and more when llm.timeout is raised: each of the model's three tries may take that long."""
    return RUN_LIMIT_SECONDS + 3 * max(0, settings.get("llm.timeout") - settings.BY_NAME["llm.timeout"].default)


class _TimeUp(BaseException):
    """The run hit its limit. No Exception, because the retries of the model client catch every one of those."""


@contextmanager
def _time_limit():
    def stop(*_):
        raise _TimeUp

    before = signal.signal(signal.SIGALRM, stop)
    signal.alarm(run_limit())
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)


def failure_kind(exc: BaseException) -> str:
    """What went wrong, for the audit log. Never the message: it can quote the session."""
    if isinstance(exc, _TimeUp):
        return "the run took longer than its limit"
    if isinstance(exc, ModelUnavailable):
        return f"no model answered ({type(exc.__cause__).__name__})" if exc.__cause__ else "no model answered"
    if isinstance(exc, json.JSONDecodeError):
        return "the answer is no JSON"
    return type(exc).__name__


def _get_skill_threshold() -> int:
    """Minimum tool calls before a session can produce a skill candidate.

    Lives here rather than in engine.py because engine imports this module for
    SESSION_END_PROMPT, so the reverse would be a cycle. Keeping the rule in one
    place is what stops the prompt's stated threshold and the check that
    enforces it from drifting apart.
    """
    return settings.get("memory.skill_threshold")

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

LESSON_RULES = """Rules for every lesson:
- A lesson must still be useful in a different session. Leave out one-off facts:
  counts, dates, branch names, test totals, what this session happened to do.
- Write the lesson as a plain statement of the rule or the fact.
- Say the user requires, prefers or decided something only when the user said so
  in their own words in the transcript. What the assistant chose to do is not the
  user's rule: describe it as an approach that worked, without naming the user.
- A session with no real task (only startup messages, a greeting, a model check)
  has no lessons: return an empty list."""

EXTRACTION_PROMPT = """You are extracting reusable knowledge from an AI coding session.

Given the current tool event and recent conversation context, extract:
1. Lessons learned (patterns, pitfalls, conventions, workarounds)
2. An optional one-line progress note if meaningful work was done

Rules:
- Most tool calls produce ZERO lessons. Only extract if there's a real pattern.
- "git status", simple reads, echoing values → never extract.
- MCP errors with workarounds, project-specific conventions, repeated patterns → extract.
- If existing lessons on the same topic already cover this, skip it.

""" + LESSON_RULES + """

Existing lessons on related topics:
{existing_lessons}

Current tool event:
Tool: {tool}
Input: {tool_input}
Result: {tool_result}

Recent context:
{recent_context}

Respond with JSON:
{{"lessons": [{{"memory": "...", "type": "lesson|convention|preference", "topic": "...", "problem": "..."}}], "state_delta": "one-line progress or null"}}
"""

SESSION_END_PROMPT = """You are summarizing an AI coding session to extract reusable knowledge.

Read the full session transcript and produce:

1. Lessons learned — patterns, pitfalls, conventions, workarounds discovered in this session.
   - Do NOT repeat lessons that were already captured during individual turns.
   - Focus on cross-turn patterns that only emerge from the full session view.

""" + LESSON_RULES + """

2. Skill candidates — if any task pattern in this session is reusable, describe it as a skill.
   - A skill-worthy task must involve >= 10 tool calls.
   - Include: skill name, one-line description, tool call count.
   - Write the description in {language}: the user reads it to approve the skill. Leave commands, file names and code as they are.
   - Keep the name a short English name in lowercase with hyphens: it becomes a folder.

3. Graph nodes — key entities this session touched (files, concepts, decisions).
   - id: a short name of your own, unique in this answer
   - type: session | decision_point | concept
   - Use past lessons (mem0) and wrong-history as reference for what to recognize.

4. Graph edges — relationships discovered in this session.
   - relation: tried | pivoted_to | modifies | implements | verifies | contradicts | discusses
   - confidence: EXTRACTED (certain from transcript) | INFERRED (likely) | AMBIGUOUS (guess)
   - source and target: ids from session_nodes. Name the file a node is about in its related_file.

Respond with JSON:
{{
  "lessons": [{{"memory": "...", "type": "lesson|convention|preference", "topic": "...", "problem": "..."}}],
  "skill_candidates": [{{"name": "...", "description": "...", "tool_call_count": N}}],
  "session_nodes": [{{"id": "tried_bearer_auth", "type": "decision_point", "label": "Tried bearer token auth on auth.py", "related_file": "src/auth.py"}}, {{"id": "token_refresh", "type": "concept", "label": "Token refresh", "related_file": "src/auth.py"}}],
  "session_edges": [{{"source": "tried_bearer_auth", "target": "token_refresh", "relation": "discusses", "confidence": "EXTRACTED"}}]
}}
"""


def session_end_prompt() -> str:
    return SESSION_END_PROMPT.replace("{language}", language.for_prompt())


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class TurnResult:
    """Result of processing a single tool event."""

    lessons_extracted: int = 0
    lessons: list[dict] = field(default_factory=list)
    state_delta: str | None = None
    error: str | None = None


@dataclass
class SessionEndResult:
    """Result of session-end reconciliation pass."""

    reconciled: int = 0
    lessons: list[dict] = field(default_factory=list)
    skills_staged: list[str] = field(default_factory=list)
    graph_nodes: int = 0
    graph_edges: int = 0
    error: str | None = None
    # Set when no allowed model answered (DSGN-D): not a capture failure. The
    # caller queues the job when unavailable.retry_later, and leaves it otherwise.
    unavailable: ModelUnavailable | None = None


# ---------------------------------------------------------------------------
# Per-turn capture
# ---------------------------------------------------------------------------


def process_turn(
    mem0_client,
    llm_client,
    tool_event: dict,
    recent_window: list[dict],
    session_id: str,
    state_dir: str | None = None,
    audit_dir: str | None = None,
) -> TurnResult:
    """Extract lessons from a single tool event and persist to mem0 + state file.

    This is called by PostToolUse and SubagentStop hooks (async).
    """
    from ww.memory.audit import write_audit_record

    tool_name = tool_event.get("tool", "unknown")
    audit_path = str(Path(audit_dir) / "audit.log") if audit_dir else None

    # Cap recent window at 5 turns
    window = recent_window[-5:] if len(recent_window) > 5 else recent_window
    recent_text = "\n".join(
        f"[{m.get('role', 'tool')}] {str(m.get('content', ''))[:200]}"
        for m in window
    )

    # Fetch existing lessons on related topics
    try:
        existing = mem0_client.search(query=str(tool_event.get("input", ""))[:200], top_k=3)
        existing_text = "\n".join(f"- {e.get('memory', '')}" for e in existing) if existing else "(none)"
    except Exception:
        existing_text = "(search unavailable)"

    # Build prompt
    prompt = EXTRACTION_PROMPT.format(
        existing_lessons=existing_text,
        tool=tool_name,
        tool_input=str(tool_event.get("input", {}))[:500],
        tool_result=str(tool_event.get("result", ""))[:500],
        recent_context=recent_text,
    )

    start = time.time()

    try:
        response = llm_client.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=500,
            response_format={"type": "json_object"},
        )
        data = json.loads(response.content)
        lessons = data.get("lessons", [])
        state_delta = data.get("state_delta")
        ms = int((time.time() - start) * 1000)

        # Store lessons in mem0
        for lesson in lessons:
            try:
                if _seen_before(mem0_client, lesson["memory"], session_id):
                    continue
                mem0_client.add(
                    memory=lesson["memory"],
                    user_id="default",
                    agent_id="walter-worker",
                    run_id=session_id,
                    metadata={
                        "type": lesson.get("type", "lesson"),
                        "project": resolve_project(tool_event.get("cwd", "")),
                        "topic": lesson.get("topic", ""),
                        "problem": lesson.get("problem", ""),
                        "provenance": "agent",
                        "state": "active",
                        "source_session": session_id,
                        "use_count": 0,
                        "last_used": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    },
                    # The extraction model already wrote the lesson; mem0's own
                    # rewrite turned every one into "User prefers ...".
                    infer=False,
                )
            except Exception as exc:
                logger.error("Failed to store lesson in mem0: %s", exc)

        # Write state delta to Tier 2 state file
        if state_delta and state_dir:
            _append_state_delta(state_dir, state_delta)

        # Write audit record
        if audit_path:
            write_audit_record(audit_path, "posttooluse", session_id, tool_name, len(lessons), ms, "ok")

        return TurnResult(lessons_extracted=len(lessons), lessons=lessons, state_delta=state_delta)

    except Exception as exc:
        ms = int((time.time() - start) * 1000)
        logger.error("process_turn failed: %s", exc)
        if audit_path:
            write_audit_record(audit_path, "posttooluse", session_id, tool_name, 0, ms, "error",
                               reason=failure_kind(exc))
        return TurnResult(lessons_extracted=0, error=str(exc))


# ---------------------------------------------------------------------------
# Session-end capture
# ---------------------------------------------------------------------------


def capture_session(session_id: str, transcript_path: str, cwd: str = "",
                    audit_dir: str | None = None, project: str = "") -> SessionEndResult:
    """One run of session-end capture, at most run_limit() seconds long. A run that fails leaves one audit line.

    Without a transcript_path the text comes from the database. `project` is the name to store the lessons
    under, when the caller knows it.

    Raises SearchModelMissing when the search model is still to be fetched, and StoreBusy when another process has
    the store: nothing was tried then.
    """
    from .audit import write_audit_record
    from .llm import LLMClient
    from .mem0_client import BriefClient, Mem0Client, SearchModelMissing, StoreBusy

    start = time.time()
    audit_dir = audit_dir or str(places.folder() / "memory")

    def failed(reason: str, message: str) -> SessionEndResult:
        write_audit_record(str(Path(audit_dir) / "audit.log"), "stop", session_id, "session-end", 0,
                           int((time.time() - start) * 1000), "error", reason=reason)
        return SessionEndResult(error=message)

    try:
        with _time_limit():
            try:
                Mem0Client.from_config().close()  # before the model is asked: whether the lessons could be stored
            except (SearchModelMissing, StoreBusy):
                raise
            except Exception as exc:
                message = f"mem0 unavailable: {exc}"
                if isinstance(exc, ModuleNotFoundError) and exc.name == "mem0":
                    return SessionEndResult(error=message)  # the memory extra is not installed: a choice, no failure
                return failed(f"the store does not open ({failure_kind(exc.__cause__ or exc)})", message)
            return process_session_end(mem0_client=BriefClient(), llm_client=LLMClient(), session_id=session_id,
                                       transcript_path=transcript_path, audit_dir=audit_dir, cwd=cwd, project=project)
    except _TimeUp as exc:
        return failed(failure_kind(exc), f"stopped after {run_limit()} seconds")


def process_session_end(
    mem0_client,
    llm_client,
    session_id: str,
    transcript_path: str,
    db=None,
    audit_dir: str | None = None,
    cwd: str = "",
    project: str = "",
) -> SessionEndResult:
    """Full-transcript reconciliation pass called on session Stop.

    Back-fills missed captures, deduplicates, and assesses
    whether any task pattern is skill-worthy.

    cwd names the project when the transcript does not: an OpenCode export is
    one JSON document, not lines carrying a cwd the way Claude Code's are.
    """
    from ww.memory.audit import write_audit_record
    from ww.memory.mem0_client import StoreBusy

    start = time.time()
    audit_path = str(Path(audit_dir) / "audit.log") if audit_dir else None

    # Read transcript
    try:
        transcript_text = _read_transcript(Path(transcript_path)) if transcript_path else _stored_text(session_id)
    except Exception as exc:
        logger.error("Failed to read transcript: %s", exc)
        if audit_path:
            write_audit_record(audit_path, "stop", session_id, "session-end", 0, 0, "error",
                               reason=f"the transcript cannot be read ({failure_kind(exc)})")
        return SessionEndResult(error=str(exc))

    transcript_text = end_of(transcript_text)

    prompt = session_end_prompt()

    try:
        response = llm_client.chat(
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"Session transcript:\n{transcript_text}"},
            ],
            temperature=0.2,
            # One object holds lessons, skill candidates, graph nodes and
            # graph edges, so 1000 was not enough: the model ran to the cap
            # mid-string and json.loads raised "Unterminated string", failing
            # the whole Stop hook. engine.py asks for 4000 for this prompt.
            max_tokens=4000,
            response_format={"type": "json_object"},
        )
        data = _load_reply(response.content)
        lessons = data.get("lessons", [])
        skill_candidates = data.get("skill_candidates", [])
        ms = int((time.time() - start) * 1000)

        # Store lessons
        stored = 0
        for lesson in lessons:
            try:
                if _seen_before(mem0_client, lesson["memory"], session_id):
                    continue
                mem0_client.add(
                    memory=lesson["memory"],
                    user_id="default",
                    agent_id="walter-worker",
                    run_id=session_id,
                    metadata={
                        "type": lesson.get("type", "lesson"),
                        "project": project or resolve_project(project_cwd(transcript_text) or cwd),
                        "topic": lesson.get("topic", ""),
                        "problem": lesson.get("problem", ""),
                        "provenance": "agent",
                        "state": "active",
                        "source_session": session_id,
                        "use_count": 0,
                        "last_used": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    },
                    # The extraction model already wrote the lesson; mem0's own
                    # rewrite turned every one into "User prefers ...".
                    infer=False,
                )
                stored += 1
            except StoreBusy:
                raise  # the whole capture is done later; what is stored already is found again then
            except Exception as exc:
                logger.error("Failed to store session-end lesson: %s", exc)

        # Stage skill candidates to pending
        threshold = _get_skill_threshold()
        skills_staged: list[str] = []
        for candidate in skill_candidates:
            # The 10 here was a literal, so WW_SKILL_THRESHOLD was
            # documented and inert: setting it changed nothing. The prompt
            # states the same rule to the model, which is why it went unnoticed
            # — the two agreed until you tried to configure either.
            if candidate.get("tool_call_count", 0) < threshold:
                continue
            try:
                _stage_skill(candidate, session_id)
                skills_staged.append(candidate["name"])
            except Exception as exc:
                logger.error("Failed to stage skill %s: %s", candidate.get("name"), exc)

        # Write graph nodes + edges to pending queue (spec §4.2)
        session_nodes = data.get("session_nodes", [])
        session_edges = data.get("session_edges", [])
        graph_nodes_count = 0
        graph_edges_count = 0
        if session_nodes or session_edges:
            try:
                from ww.memory.merge_worker import write_session_pending
                write_session_pending(session_id, session_nodes, session_edges)
                graph_nodes_count = len(session_nodes)
                graph_edges_count = len(session_edges)
            except Exception as exc:
                logger.error("Failed to write session graph data: %s", exc)

        if audit_path:
            write_audit_record(audit_path, "stop", session_id, "session-end", stored, ms, "ok")

        return SessionEndResult(
            reconciled=stored,
            lessons=lessons,
            skills_staged=skills_staged,
            graph_nodes=graph_nodes_count,
            graph_edges=graph_edges_count,
        )

    except StoreBusy:
        raise
    except Exception as exc:
        ms = int((time.time() - start) * 1000)
        unavailable = exc if isinstance(exc, ModelUnavailable) else None
        if audit_path and not (unavailable and unavailable.__cause__ is None):  # else no model could be asked
            write_audit_record(audit_path, "stop", session_id, "session-end", 0, ms, "error",
                               reason=failure_kind(exc))
        if unavailable is None:
            logger.error("process_session_end failed: %s", exc)
        return SessionEndResult(error=str(exc), unavailable=unavailable)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


# Search score at or above which a new lesson counts as one already stored.
# Measured on the live store: copies and near-copies of a lesson score 0.97 or
# more, two different lessons on one topic score about 0.90.
DUPLICATE_SCORE = 0.97


def _seen_before(mem0_client, text: str, session_id: str) -> bool:
    """Say whether a lesson with this wording is already stored.

    When it is, the stored lesson records this session in `seen_sessions`, so
    how often a lesson comes back stays visible. Any failure counts as "not
    seen": storing a duplicate costs less than losing a lesson.
    """
    try:
        found = mem0_client.search(query=text, top_k=1, track_use=False)
        if not isinstance(found, list) or not found:
            return False
        match = found[0]
        if float(match.get("score", 0)) < DUPLICATE_SCORE:
            return False
        meta = match.get("metadata") or {}
        sessions = list(meta.get("seen_sessions") or [])
        if session_id not in sessions and session_id != meta.get("source_session"):
            mem0_client.update(match["id"], metadata={"seen_sessions": sessions + [session_id]})
        return True
    except Exception as exc:
        logger.debug("duplicate check failed, storing the lesson: %s", exc)
        return False


def _load_reply(content: str) -> dict:
    """Parse the session-end reply, keeping what arrived when it was cut off.

    The reply is one JSON object with the lessons first. When the model stops
    mid-string the whole object fails to parse, and about a third of all
    captures were lost that way. The lessons that did arrive complete are still
    good, so read them one by one up to the break. A reply with no complete
    lesson raises the original error.
    """
    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        start = content.find("[", content.find('"lessons"'))
        if '"lessons"' not in content or start < 0:
            raise
        decoder = json.JSONDecoder()
        lessons: list = []
        pos = start + 1
        while True:
            while pos < len(content) and content[pos] in " \t\r\n,":
                pos += 1
            if pos >= len(content) or content[pos] != "{":
                break
            try:
                item, pos = decoder.raw_decode(content, pos)
            except json.JSONDecodeError:
                break
            lessons.append(item)
        if not lessons:
            raise
        logger.warning("session-end reply was cut off (%s); kept %d complete lesson(s)", exc, len(lessons))
        return {"lessons": lessons}


def _append_state_delta(state_dir: str, delta: str) -> None:
    """Append a timestamped line to the daily state file."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    state_path = Path(state_dir) / f"{today}-state.md"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%H:%M")
    with open(state_path, "a") as f:
        f.write(f"- {timestamp} | {delta}\n")


def _stage_skill(candidate: dict, session_id: str) -> None:
    """Write a skill candidate to the pending queue.

    Delegates to memory.pending rather than writing the JSON itself. The
    duplicate wrote directly and so skipped the circuit breaker that caps
    auto-evolution at 3 skills per 24h - the gate was implemented and tested but
    this path never consulted it.
    """
    from ww.memory.pending import stage_skill

    stage_skill(
        name=candidate["name"],
        description=candidate.get("description", ""),
        tool_call_count=candidate.get("tool_call_count", 0),
        session_id=session_id,
    )
