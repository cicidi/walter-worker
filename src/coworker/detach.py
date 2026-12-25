"""Start a command in a session of its own and return at once.

    python -m coworker.detach -- cmd [args...]

The session-end hook uses it so its work outlives the hook and the claude
process. Linux has a `setsid` command for this; macOS does not, and `nohup`
leaves the child in the hook's process group (DSGN-I, QUES-A). os.setsid()
works on both. The parent exits 0 as soon as the child is forked; the child
reads nothing and writes nowhere.
"""
from __future__ import annotations

import os
import sys


def detach(argv: list[str]) -> int:
    """Fork; the child starts a new session and execs argv. Returns the child pid."""
    pid = os.fork()
    if pid:
        return pid
    try:
        os.setsid()
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(null, fd)
        os.execvp(argv[0], argv)
    finally:
        os._exit(127)  # reached only when exec failed


def main(args: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if args is None else args)
    if args[:1] == ["--"]:
        args = args[1:]
    if not args:
        print("usage: python -m coworker.detach -- cmd [args...]", file=sys.stderr)
        return 2
    detach(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
