"""Building a Claude Code hook's JSON output.

Plain hook output and `additionalContext` go to the model; only
`systemMessage` is shown to the user (DSGN-C). Every message meant for the
user goes through `add_user_message`, so several of them in one hook run are
all shown, one per line.
"""

from __future__ import annotations


def add_user_message(out: dict, text: str | None) -> dict:
    """Add `text` as a line of `out["systemMessage"]`; an empty text adds nothing."""
    if text:
        out["systemMessage"] = f"{out['systemMessage']}\n{text}" if out.get("systemMessage") else text
    return out
