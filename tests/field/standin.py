"""Stands in for Claude Code in a rehearsal: an empty prompt line, drawn as Claude Code draws it. Uses no model.

What is typed is written to `<field>/log/typed.txt`. `trust` and `permission` draw the two screens a field test must stop at.
"""
import os
import sys
from pathlib import Path

WIDE = os.get_terminal_size().columns


def draw(kind: str) -> None:
    rule, edge = "─" * WIDE, "╌" * WIDE
    screen = {
        "prompt": f"\n{rule}\n❯ \n{rule}\n  ? for shortcuts\n",
        "trust": f"\n{rule}\n Accessing workspace:\n\n Is this a project you created or one you trust?\n\n ❯ No, exit\n   Yes, I trust this folder\n\n Enter to confirm · Esc to cancel\n",
        "permission": f"\n{rule}\n Bash command\n Make a file\n\n{edge}\n touch ask-one.txt\n{edge}\n\n Do you want to proceed?\n ❯ 1. Yes\n   2. No\n\n Esc to cancel · Tab to amend\n"
        .replace("Esc to", "esc to"),
    }[kind]
    print("\x1b[2J\x1b[H" + screen, end="", flush=True)


if __name__ == "__main__":
    kind = next((a for a in sys.argv[1:] if a in ("trust", "permission")), "prompt")
    log = Path(os.environ["PATH"].split(":")[0]).parent / "log" / "typed.txt"
    draw(kind)
    for line in sys.stdin:
        with open(log, "a", encoding="utf-8") as f:
            f.write(line)
        draw(kind)
