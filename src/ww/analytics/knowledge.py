"""Knowledge extraction and storage with LLM-powered semantic deduplication."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta

from .. import language
from ..redact import redact
from .db import get_db
from .normalize import utc_iso


_NUMBER_PART = r"[+−-]?(?:\d+(?:[.,]\d+)*|[.,]\d+)(?:[eE][+-]?\d+)?"
_NUMBER = re.compile(rf"[~≈]?{_NUMBER_PART}(?:[-–—]{_NUMBER_PART})?")
_UNIT_SYMBOLS = {"°", "%", "‰", "‱"}
# Match complete symbols so that ordinary count words still fold to lowercase.
_UNIT_COMPONENT = r"(?:da|[qryzafpnµμumcdhkMGTPEZYRQ])?(?:mol|kat|Hz|Pa|Wb|Bq|Gy|Sv|eV|[msgAKNMJWCVFTSHLlBb])"
_MEASUREMENT_UNIT = re.compile(
    rf"(?:{_UNIT_COMPONENT}|[KMGTPEZY]i[Bb]|[kKMGTPEZY]?bps|°[CFK]|[°%‰‱]|min|h|dB)"
)


def _key_words(text: str) -> list[str]:
    return [
        word.lstrip("'`\"([{").rstrip("'`\")]}.,:;!?") if any(char.isdecimal() for char in word) else word
        for word in text.split()
    ]


def _measurement_case(unit: str) -> str:
    return unit if all(_MEASUREMENT_UNIT.fullmatch(part) for part in unit.split("/")) else unit.lower()


def _numeric_words(words: list[str]) -> list[tuple[str, str]]:
    facts = []
    for i, word in enumerate(words):
        if not any(char.isdecimal() for char in word):
            continue
        number = _NUMBER.search(word)
        if not number:
            facts.append((word.lower(), ""))
            continue
        value = word[:number.end()].lower() + _measurement_case(word[number.end():])
        following = words[i + 1].strip("'\"()[]{}.,:;!?") if i + 1 < len(words) else ""
        is_separate = number.span() == (0, len(word)) and all(
            part in _UNIT_SYMBOLS or part.removeprefix("°").isalpha() for part in following.split("/")
        )
        facts.append((value, _measurement_case(following) if is_separate else ""))
    return facts


def _semantic_key(card: dict) -> str:
    title = card.get("title") or ""
    summary = card.get("summary") or ""
    kind = card.get("type") or ""
    title_words = _key_words(title)
    summary_words = _key_words(summary)
    words = {word for word in map(str.lower, title_words + summary_words) if len(word) > 3}
    if not words:
        # A shared card type gives no evidence that two short insights match.
        key = json.dumps([title, summary, kind])
    else:
        words.update(word for word in kind.lower().split() if len(word) > 3)
        # Counts and measurements must survive the length filter and word limit.
        numeric_words = [_numeric_words(field) for field in (title_words, summary_words)]
        key = json.dumps([sorted(words)[:20], numeric_words])
    return hashlib.md5(key.encode()).hexdigest()[:12]


def _levenshtein(a: str, b: str) -> int:
    n, m = len(a), len(b)
    if n > m:
        a, b = b, a
        n, m = m, n
    prev = list(range(m + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (0 if ca == cb else 1)))
        prev = curr
    return prev[-1]


def _ask_llm_is_duplicate(new_card: dict, candidates: list[dict]) -> bool:
    try:
        from ..memory.llm import LLMClient

        old_text = "\n---\n".join(
            f"Title: {e.get('title', '')}\nType: {e.get('type', '')}\nSummary: {e.get('summary', '')}"
            for e in candidates[:5]
        )
        new_text = (
            f"Title: {new_card.get('title', '')}\n"
            f"Type: {new_card.get('type', '')}\n"
            f"Summary: {new_card.get('summary', '')}"
        )

        resp = LLMClient(max_retries=1).chat(
            max_tokens=10,
            messages=[{
                "role": "user",
                "content": (
                    f"Are these two knowledge entries about the SAME insight or concept? "
                    f"Answer YES or NO only.\n\n"
                    f"Existing:\n{old_text}\n\n"
                    f"New:\n{new_text}"
                ),
            }],
        )
        answer = (resp.content or "").strip().upper()
        return answer.startswith("YES")
    except Exception:
        return False


def _is_duplicate(new_card: dict, existing_for_session: list[dict]) -> bool:
    if not existing_for_session:
        return False

    new_key = _semantic_key(new_card)
    candidates = [e for e in existing_for_session if _semantic_key(e) == new_key]
    if not candidates:
        return False

    # Exact title match
    for e in candidates:
        if e.get("title") == new_card.get("title"):
            return True

    title = str(new_card.get("title") or "")
    for e in candidates:
        if e.get("type") != new_card.get("type"):
            continue
        other_title = str(e.get("title") or "")
        # Three edits can replace a short title in full.
        limit = min(3, min(len(title), len(other_title)) // 4)
        if limit and _levenshtein(title, other_title) <= limit:
            return True

    # LLM semantic check
    return _ask_llm_is_duplicate(new_card, candidates)


# ── existing functions ────────────────────────────────────────────────────────


def get_session_data(session_id: str):
    conn = get_db()
    session = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if not session:
        conn.close()
        return None
    data = {key: session[key] for key in session.keys()}
    data["messages"] = [
        dict(m) for m in conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY seq", (session_id,)
        ).fetchall()
    ]
    data["tool_calls"] = [
        dict(t) for t in conn.execute(
            "SELECT * FROM tool_calls WHERE session_id = ? ORDER BY COALESCE(seq_before, seq_after)",
            (session_id,),
        ).fetchall()
    ]
    conn.close()
    return data


#: Ceiling on the rendered prompt. A long session can hold thousands of
#: messages; without a bound the request is rejected by the provider and the
#: session can never be summarised at all.
MAX_PROMPT_CHARS = 12000

#: Per-message share of the transcript budget, so one enormous paste cannot
#: crowd out the rest of the session.
_MAX_MESSAGE_CHARS = 1500

#: What the summariser must return. write_summary reads these keys by name.
_SUMMARY_FIELDS = (
    '{"context_to_remember": "", "efficiency_tip": "", '
    '"memory_keywords": "", "efficiency_score": 0.0, '
    '"cards": [{"type": "", "title": "", "summary": ""}]}\n'
    "cards: at most 3 insights that help in later sessions too; type is one of "
    "pattern, pitfall, decision, how-to. An empty list when there is none."
)
_NOTES = ("context_to_remember", "efficiency_tip", "memory_keywords")


def _clip(text: str, limit: int) -> str:
    """Shorten text to at most `limit` characters, marker included.

    The marker has to come out of the budget rather than be appended past it,
    or a "bounded" prompt overshoots by its own marker.
    """
    if len(text) <= limit:
        return text
    marker = "…[truncated]"
    if limit <= len(marker):
        return text[:limit]
    return text[: limit - len(marker)] + marker


def build_summary_prompt(data: dict) -> str:
    """Render one session as a prompt the summariser can actually work from.

    This returned the counts line and nothing else, so the model was asked to
    summarise a session it had not been shown. The header it produced is kept
    as-is; the transcript below it is what made the call meaningful.

    What is over MAX_PROMPT_CHARS comes off the transcript, never off the task below
    it. Tool calls take at most half of the room, unless the conversation leaves more.
    Keys and passwords are taken out of each part before it is cut: the model client
    does not know a private key whose last line is gone from the task that follows it.
    """
    project = data.get("project") or data.get("cwd", "")
    feature = data.get("feature", "")
    messages = data.get("messages", [])
    tools = data.get("tool_calls", [])

    header = (
        f"Project: {project}\n"
        f"Feature: {feature}\n"
        f"Messages: {len(messages)}\n"
        f"Tool calls: {len(tools)}\n"
    )

    said: list[str] = []
    for m in messages:
        content = redact((m.get("content") or "").strip())
        if not content:
            continue
        kind = m.get("type") or m.get("role") or "?"
        said.append(f"[{kind}] {_clip(content, _MAX_MESSAGE_CHARS)}")

    called: list[str] = []
    for t in tools:
        name = t.get("tool") or "?"
        args = redact((t.get("args") or "").strip())
        ms = t.get("duration_ms")
        suffix = f" ({ms}ms)" if ms else ""
        called.append(f"[tool] {name}{suffix} {_clip(args, 400)}".rstrip())

    title = "\n## Transcript\n" if said or called else ""
    task = f"\n\n## Task\nSummarise the session above. Write every text in {language.for_prompt()}. Reply with JSON only:\n{_SUMMARY_FIELDS}\n"
    room = MAX_PROMPT_CHARS - len(header) - len(title) - len(task) - 1
    conversation, calls = "\n".join(said), "\n".join(called)
    calls = _clip(calls, max(room // 2, room - len(conversation)))
    conversation = _clip(conversation, room - len(calls))
    return header + title + "\n".join(part for part in (conversation, calls) if part) + task


def _text(value) -> str:
    """A value of the model's answer as text: a list, which it gives now and then, joined by commas."""
    if isinstance(value, (list, tuple)):
        return ", ".join(_text(v) for v in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return "" if value is None else str(value)


def _number(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def read_notes(session_id: str) -> dict | None:
    """The notes `ww knowledge summarize` stored of a session, for later ones; None when there are none."""
    conn = get_db()
    try:
        row = conn.execute(f"SELECT {', '.join(_NOTES)}, generated_at FROM session_summaries WHERE session_id = ?",
                           (session_id,)).fetchone()
    finally:
        conn.close()
    return dict(row) if row and any(row[key] for key in _NOTES) else None


def write_summary(session_id: str, result: dict):
    conn = get_db()
    conn.execute(
        # Not REPLACE: the row also holds the outcome (outcome.py), which this does not write.
        """INSERT INTO session_summaries
           (session_id, context_to_remember, efficiency_tip, memory_keywords,
            efficiency_score, last_guide_attempt, generated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(session_id) DO UPDATE SET
               context_to_remember = excluded.context_to_remember, efficiency_tip = excluded.efficiency_tip,
               memory_keywords = excluded.memory_keywords, efficiency_score = excluded.efficiency_score,
               last_guide_attempt = excluded.last_guide_attempt, generated_at = excluded.generated_at""",
        (
            session_id,
            _text(result.get("context_to_remember")),
            _text(result.get("efficiency_tip")),
            _text(result.get("memory_keywords")),
            _number(result.get("efficiency_score")),
            _text(result.get("last_guide_attempt")),
            datetime.now().isoformat(),
        ),
    )
    conn.commit()
    conn.close()


def write_knowledge(cards: list[dict]) -> int:
    """Store the cards that are not there yet, each with the link to its session. Returns how many it stored."""
    conn = get_db()
    stored = 0
    for card in cards:
        sid = card.get("session_id", "")
        title = card.get("title", "")

        # Fetch existing knowledge for this session for semantic dedup
        existing = conn.execute(
            "SELECT title, type, summary FROM knowledge WHERE session_id = ?",
            (sid,),
        ).fetchall()
        existing_dicts = [dict(r) for r in existing]

        if _is_duplicate(card, existing_dicts):
            continue

        now = datetime.now().isoformat()
        card_id = conn.execute(
            """INSERT INTO knowledge (title, type, session_id, project, skills, summary, evidence, generated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                title,
                card["type"],
                sid,
                card.get("project", ""),
                json.dumps(card.get("skills", [])),
                card.get("summary", ""),
                json.dumps(card.get("evidence", [])),
                now,
            ),
        ).lastrowid
        conn.execute("INSERT INTO knowledge_sessions (knowledge_id, session_id, generated_at) VALUES (?, ?, ?)",
                     (card_id, sid, now))
        stored += 1
    conn.commit()
    conn.close()
    return stored


def _window(since: str) -> tuple[str, str]:
    """The first moment of the window and the one it ends before, as stored times. "" is no bound.

    A day is a day of this machine's clock. Raises ValueError rather than
    guessing: this used to accept any string and answer with yesterday's date
    for all of them, so `--since 2026-07-01` quietly returned one day's sessions
    and looked like it had worked.
    """
    text = (since or "").strip()
    lowered = text.lower()
    if lowered == "all":
        return "", ""

    def days_back(days: int) -> str:
        return utc_iso((date.today() - timedelta(days=days)).isoformat())

    if lowered in ("", "today"):
        return days_back(0), ""
    if lowered == "yesterday":
        return days_back(1), days_back(0)
    if lowered.endswith((" days ago", " day ago")):
        try:
            return days_back(int(lowered.rsplit(" ", 2)[0])), ""
        except (ValueError, OverflowError):
            raise ValueError(f"Unrecognised --since value: {since!r}") from None

    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return utc_iso(datetime.strptime(text, fmt).isoformat()), ""
        except ValueError:
            continue

    raise ValueError(
        f"Unrecognised --since value: {since!r}. Use 'all', 'today', "
        f"'yesterday', 'N days ago', or an ISO date such as 2026-07-01."
    )


def get_all_sessions_since(since: str = "yesterday"):
    lower, upper = _window(since)
    conn = get_db()
    rows = conn.execute(
        "SELECT id FROM sessions WHERE (? = '' OR created_at >= ?) AND (? = '' OR created_at < ?) ORDER BY created_at",
        (lower, lower, upper, upper),
    ).fetchall()
    conn.close()
    return [r["id"] for r in rows]


def sessions_with_notes() -> set[str]:
    """The sessions that have notes. A row can also hold nothing but the outcome (outcome.py)."""
    conn = get_db()
    rows = conn.execute("SELECT session_id FROM session_summaries WHERE "
                        + " OR ".join(f"COALESCE({name}, '') != ''" for name in _NOTES)).fetchall()
    conn.close()
    return {r["session_id"] for r in rows}


def sessions_with_content() -> set[str]:
    """The sessions a summary can be made of: with a text or a tool call."""
    conn = get_db()
    rows = conn.execute("SELECT session_id FROM messages WHERE TRIM(COALESCE(content, '')) != '' "
                        "UNION SELECT session_id FROM tool_calls").fetchall()
    conn.close()
    return {r["session_id"] for r in rows}


def _parse_summary(content: str) -> dict:
    """Read the model's JSON reply, tolerating prose wrapped around it. Empty when it cannot be read."""
    text = (content or "").strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return {}
        try:
            parsed = json.loads(text[start : end + 1])
        except ValueError:
            return {}
    except ValueError:
        # The JSON decoder also raises ValueError for an oversized integer.
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _valid_cards(cards, session_id: str, project: str) -> list[dict]:
    """Keep the cards write_knowledge can actually store.

    It indexes card["type"] and card["title"] directly, so a model that omits
    either would raise KeyError mid-run and abandon the remaining sessions.
    """
    kept = []
    for card in cards or []:
        if not isinstance(card, dict):
            continue
        if not card.get("title") or not card.get("type"):
            continue
        kept.append({**card, **{k: _text(card.get(k)) for k in ("title", "type", "summary")},
                     "session_id": session_id, "project": project})
    return kept


def summarize_session(session_id: str, llm=None) -> dict | None:
    """Summarise one session, plus any knowledge cards it produced.

    Returns None for an unknown session, so a caller can tell "no such
    session" apart from a failure. An answer with no notes in it is a failure:
    nothing is written, so it never replaces good notes with empty ones.
    """
    data = get_session_data(session_id)
    if data is None:
        return None

    if not data["tool_calls"] and not any((m["content"] or "").strip() for m in data["messages"]):
        raise RuntimeError("the session holds nothing to summarize; no model was asked")

    if llm is None:
        from ..memory.llm import LLMClient

        llm = LLMClient()

    response = llm.chat(
        [{"role": "user", "content": build_summary_prompt(data)}],
        response_format={"type": "json_object"},
    )
    result = _parse_summary(getattr(response, "content", ""))

    cards = _valid_cards(result.get("cards"), session_id, data.get("project", ""))
    if not cards and not any(str(result.get(k) or "").strip() for k in _NOTES):
        raise RuntimeError("the model's answer holds no notes; the stored notes stay as they were")

    write_summary(session_id, result)
    return {"session_id": session_id, "cards": write_knowledge(cards) if cards else 0}
