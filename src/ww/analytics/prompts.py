"""Which stored user messages are the user's own words, and what those words are.

A transcript files much more under "user" than a person typed: notices of
finished tasks, output of local commands, the summary after a compaction. The
user's words can in turn stand inside tags: a skill started with a request
("/loop 15 min check ...") and text the user pasted. Every page that shows or
counts prompts uses these two expressions, so their figures agree.

Both expect the table `messages` under the name `m`.
"""

from __future__ import annotations

import re

_TEXT = "LTRIM(m.content, ' \n\t\r')"

#: A launcher that picks the model by name ("claude-proxy deepseek") and hands all its arguments on to
#: claude sends that name as the first prompt of the session. Nobody typed it there.
_MODEL_NAMES = ("anthropic", "deepseek", "deepseek-flash", "deepseek-v4-flash", "deepseek-v4-pro", "gemini",
                "gemini-2.5-pro", "glm", "glm-5.2", "kimi", "kimi-k3", "opus", "sonnet")

#: True for a message the user wrote.
PROMPT_SQL = f"""(m.type = 'user' AND {_TEXT} != ''
    AND NOT (m.seq <= 1 AND LOWER(TRIM(m.content, ' \n\t\r')) IN {_MODEL_NAMES})
    AND {_TEXT} NOT LIKE 'This session is being continued from a previous conversation%'
    AND ({_TEXT} NOT LIKE '<%' OR {_TEXT} LIKE '<pasted_content%'
         OR ({_TEXT} LIKE '<command-message>%' AND m.content LIKE '%<command-args>_%'
             AND m.content NOT LIKE '%<command-args></command-args>%')))"""


def _between(tag: str) -> str:
    start = f"INSTR(m.content, '<{tag}>') + {len(tag) + 2}"
    return f"SUBSTR(m.content, {start}, INSTR(m.content, '</{tag}>') - ({start}))"


#: The words of such a message. A skill with its request reads as it was typed: "/loop 15 min check ...".
PROMPT_TEXT = (f"CASE WHEN {_TEXT} LIKE '<command-message>%' "
               f"THEN {_between('command-name')} || ' ' || {_between('command-args')} ELSE m.content END")


def without_paste_marks(text: str | None) -> str | None:
    """The text without the tags Claude Code puts around what was pasted; the last one may be cut off."""
    return re.sub(r"</?pasted_content[^>]*(>|$)", "", text).strip() if text else text
