"""Which tool calls ask the memory a question, and whether an answer came back.

An agent asks through the memory tools, or on the command line. A command that
only mentions `ww memory search`, in a script it writes or in a help
text, is not a lookup: 27 of 177 were none on 2026-12-14. Stored calls have the
program's older name too, `coworker`.
"""

from __future__ import annotations

import json
import re
import sqlite3

_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1.*?^\s*\2\s*$", re.S | re.M)
_START = r"(?:^|[;&|({\n]|\b(?:then|do)\s)\s*(?:time\s+)?(?:timeout\s+\S+\s+)?(?:\w+=\S+\s+)*"  # where a command begins
_ASKED = re.compile(_START + r"(?:ww|coworker) memory (?:search|query)\s+(?!-h\b|--help)(?:-\S+\s+\S+\s+)*"
                             r"(\"[^\"]+\"|'[^']+'|[^\s;|&-]\S*)")
_PROJECT = re.compile(r"\b(?:ww|coworker) memory search\b[^;|&\n]*?\s--project[ =]+(\"[^\"]+\"|'[^']+'|[^\s;|&)]+)")
_OPENED = re.compile(r"(?:^|[;&({\n])\s*(?:grep|rg|find|cat|sed -n|head|tail|git (?:grep|show))\s")  # not after a pipe
_FOUND = re.compile(r"Shown: (?:[1-9]\d* \+|\d+ \+ [1-9])|\(\w+, (?:active|stale)\)"
                    r"|Knowledge Graph \(|Session Memory \(|Claude's own memory \(|\"(?:node_id|memory)\":")
_NOTHING = re.compile(r"No matching memories|No notes are kept under|Shown: 0 \+ 0|\A\s*\[\]\s*\Z")

#: A quick test first: the second one runs Python on every row that passes it. Needs `register(conn)`.
LOOKUP_SQL = """(tc.tool GLOB 'mcp__memory*' OR tc.tool GLOB 'memory-graph_*' OR
    (tc.tool = 'Bash' AND (tc.args LIKE '%ww memory %' OR tc.args LIKE '%coworker memory %') AND is_lookup(tc.tool, tc.args)))"""


def _command(args: str | dict | None) -> dict:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return {}
    return args if isinstance(args, dict) else {}


def questions(tool: str, args: str | dict | None) -> list[str]:
    """What the call asked the memory; empty when it is no lookup."""
    a = _command(args)
    if tool.startswith(("mcp__memory", "memory-graph_")):
        return [str(a.get("query") or "")]
    if tool != "Bash":
        return []
    return [q.strip("\"'") for q in _ASKED.findall(_HEREDOC.sub("", str(a.get("command") or "")))]


def searched_in(tool: str, args: str | dict | None) -> list[str]:
    """The projects the lookup was limited to; empty when it went through all of them."""
    if tool != "Bash":
        return []
    command = _HEREDOC.sub("", str(_command(args).get("command") or ""))
    return list(dict.fromkeys(p.strip("\"'") for p in _PROJECT.findall(command)))


def answer(result: str | None) -> str:
    """found, nothing, or unknown: the text was never stored, or the command was refused or cut."""
    result = result or ""
    return "found" if _FOUND.search(result) else "nothing" if _NOTHING.search(result) else "unknown"


def opens_file(tool: str, args: str | dict | None) -> bool:
    """The agent reads or searches files itself."""
    if tool in ("Read", "Grep", "Glob"):
        return True
    return tool == "Bash" and bool(_OPENED.search(_HEREDOC.sub("", str(_command(args).get("command") or ""))))


def register(conn: sqlite3.Connection) -> sqlite3.Connection:
    conn.create_function("is_lookup", 2, lambda tool, args: bool(questions(tool or "", args)), deterministic=True)
    return conn
