#!/usr/bin/env python3
"""G12: Correction detector hook script (runs on UserPromptSubmit).

Reads a Claude Code hook JSON payload from stdin, inspects the top-level
`prompt` field, and decides whether the user's message indicates a
correction. (Hook payloads are flat — there is no `data` wrapper.) Writes a
trace file with status:draft if it does, and says so to the model, which can
fill in the detail or delete the file as a false positive. Nothing else reads
the traces.

Precision guards:
- Confidence-weighted patterns (high-weight phrases contribute more).
- Skips slash-commands, one-word prompts, and very long prompts
  unless a high-confidence pattern matches.
- Minimum confidence threshold before writing a trace.

What a UserPromptSubmit hook prints goes to the model with the prompt. The line
that names the trace is printed only in a catalog project or a worktree of one
(feature_gate.catalogued, install-and-uninstall DSGN-L); elsewhere the trace is
written and the model is told nothing.
"""
# The hook runs under the system python3, which is 3.9 on macOS: annotations
# like `dict | None` must not be evaluated there.
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

# (pattern, weight). Higher weight = more likely a real correction.
_PATTERNS: list[tuple[str, float]] = [
    (r"\byou should have\b", 1.0),
    (r"\bwhy didn'?t you\b", 1.0),
    (r"\bi told you\b", 1.0),
    (r"\bnot like that\b", 0.9),
    (r"\bthat'?s wrong\b", 0.9),
    (r"\bdon'?t do that\b", 0.9),
    (r"\bno\W.*that'?s\b", 0.7),
    (r"\bwrong\b", 0.5),
    (r"\bstop\b", 0.3),
    (r"\bno\b", 0.2),
]

_SLASH_CMD_RE = re.compile(r"\A\s*/")
_ONE_WORD_RE = re.compile(r"\A\S+\Z")


def _parse_hook() -> dict | None:
    raw = sys.stdin.read()
    if not raw.strip():
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _score(prompt: str) -> float:
    prompt_lower = prompt.lower()
    score = 0.0
    for pat, weight in _PATTERNS:
        if re.search(pat, prompt_lower):
            score += weight
    return score


def main() -> None:
    payload = _parse_hook()
    if payload is None:
        sys.exit(0)

    # Top-level: Claude Code nests nothing under `data`. Reading data.prompt
    # here meant this detector returned "" and exited on every prompt, so it
    # never fired even once it was registered on install.
    prompt = payload.get("prompt", "")
    if not prompt.strip():
        sys.exit(0)

    # Skip slash commands and one-word prompts
    if _SLASH_CMD_RE.search(prompt) or _ONE_WORD_RE.match(prompt.strip()):
        sys.exit(0)

    # Long prompts (>300 chars) need high confidence
    score = _score(prompt)
    threshold = 0.9 if len(prompt) > 300 else 0.8
    if score < threshold:
        sys.exit(0)

    # Write trace
    from feature_gate import our_path, places  # beside this script

    traces = Path(our_path("analytics", "traces"))
    places.mkdir(traces)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    draft = (
        f"---\n"
        f"status: draft\n"
        f"score: {score:.2f}\n"
        f"date: {datetime.now().isoformat()}\n"
        f"---\n\n"
        f"## Detected Correction\n\n"
        f"**User prompt:** {prompt[:200]}\n\n"
        f"_(This file is a draft. If this is a real correction, fill in the"
        f" details below. If it was a false positive, delete this file.)_\n\n"
        f"## What was wrong\n\n\n"
        f"## Expected behavior\n\n\n"
        f"## Fix applied\n"
    )
    try:
        trace = (traces / f"correction-{ts}.md").open("x", encoding="utf-8")
    except FileExistsError:
        trace = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=traces,
                                            prefix=f"correction-{ts}-", suffix=".md", delete=False)
    with trace:
        trace.write(draft)
    if _catalogued(payload.get("cwd") or os.getcwd()):
        print(f"correction trace written: {trace.name}")


def _catalogued(path: str) -> bool:
    try:
        from feature_gate import catalogued

        return catalogued(path)
    except Exception:  # noqa: BLE001 - an error tells the model nothing
        return False


if __name__ == "__main__":
    main()
