"""Which sessions a script ran, as opposed to a person (analytics-dashboard DSGN-CS).

Claude Code writes on every line of a transcript how it was started: "sdk-cli"
for `claude -p` and the like, "cli" for a session someone types in. A session
that began in a script and was taken over by a person is the person's, so the
first and the last such line must both name a script; when either is not found,
the session is taken for a person's, so that none is hidden by mistake. Another
program can also pass on what a person says: a session with more than one prompt
is a conversation, and taken for a person's as well. A session in a temporary
folder is a trial, however it was started.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

from ..migrate import claude_dir

TEMPORARY = {"/tmp", tempfile.gettempdir().rstrip("/")}
ENDS_BYTES = 64 * 1024  # read from the start and from the end of a transcript
_ENTRY = re.compile(rb'"entrypoint":"([^"]*)"')
_seen: dict[Path, tuple[int, bool]] = {}  # transcript → (its size when read, whether a script ran it)


def _temporary(cwd: str) -> bool:
    return any(cwd == root or cwd.startswith(root + "/") for root in TEMPORARY)


def _by_script(path: Path) -> bool:
    try:
        size = path.stat().st_size
        if _seen.get(path, (None,))[0] == size:
            return _seen[path][1]
        with path.open("rb") as file:
            first = _ENTRY.search(file.read(ENDS_BYTES))
            file.seek(max(0, size - ENDS_BYTES))
            last = _ENTRY.findall(file.read())
    except OSError:  # removed since it was listed
        return False
    answer = bool(first and last) and first[1].startswith(b"sdk") and last[-1].startswith(b"sdk")
    _seen[path] = (size, answer)
    return answer


def by_script(sessions: list[dict]) -> set[str]:
    """The ids of those a script ran. `sessions` hold id, cwd and prompts, the number of prompts."""
    trials = {s["id"] for s in sessions if _temporary(s["cwd"] or "")}
    asked = {s["id"] for s in sessions if (s["prompts"] or 0) <= 1}  # None: not recorded yet - trials
    return trials | {path.stem for path in (claude_dir(Path.home()) / "projects").glob("*/*.jsonl")
                     if path.stem in asked and _by_script(path)}
