"""Starts `ww`, and first takes the caller's variables away from the one form that a rule lets out of Codex's sandbox.

Codex passes on the variables of the shell it was started in, and libraries and programs follow many of them: PATH,
HTTPS_PROXY, OPENSSL_CONF, or _WW_COMPLETE of our own command line. So `ww ask --from-codex` works with those that were
there when the user agreed to the rule (walter-worker-swarm DSGN-AB). It happens here, before anything else is loaded.
"""
from __future__ import annotations

import json
import os
import sys

from . import ask_places, places

#: What stays as the caller has it: the first four are compared with what the user agreed to, the others say who calls.
KEPT = ("TMPDIR", "CODEX_HOME", *places.names("WW_CONFIG"),
        "CODEX_SANDBOX_NETWORK_DISABLED", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "CODEX_TOOL_CALL_ID")


def agreed_environment() -> dict[str, str]:
    """The variables of the allowed form. Without a record the call is refused later, and needs only a home folder until then."""
    kept = {name: os.environ[name] for name in ("HOME", *KEPT) if name in os.environ}
    try:
        kept |= json.loads((ask_places.own_folder() / ask_places.RECORD).read_text(encoding="utf-8"))["variables"]
    except (OSError, ValueError, LookupError, TypeError):
        pass
    return {**kept, "PATH": os.pathsep.join(ask_places.SYSTEM_PATH)}


def main() -> None:
    if sys.argv[1:2] == ["ask"] and "--from-codex" in sys.argv:
        agreed = agreed_environment()
        os.environ.clear()
        os.environ.update(agreed)
        os.umask(0o077)
    from .cli import main as run

    run()
