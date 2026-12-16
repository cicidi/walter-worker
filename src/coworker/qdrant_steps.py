"""The manual steps for an optional Qdrant server (DSGN-I, PRD-O).

Memory works without it: mem0 then keeps its vectors in ~/.coworker/memory/vector,
which one process at a time can open. Nothing here installs anything; the steps
are text for the user. Qdrant listens on 0.0.0.0 by default, so every way of
running it binds 127.0.0.1, and its data stays under ~/.coworker/.
"""
from __future__ import annotations

import os
import sys

VERSION = "v1.18.3"  # the release setup/qdrant/README.md was written for
DATA = "~/.coworker/memory/qdrant-server"

_ENV = """QDRANT__SERVICE__HOST=127.0.0.1 \\
     QDRANT__SERVICE__HTTP_PORT=6333 QDRANT__SERVICE__GRPC_PORT=6334 \\
     QDRANT__STORAGE__STORAGE_PATH="$HOME/.coworker/memory/qdrant-server/storage" \\
     QDRANT__STORAGE__SNAPSHOTS_PATH="$HOME/.coworker/memory/qdrant-server/snapshots" \\
     QDRANT__TELEMETRY_DISABLED=true"""


def steps(platform: str | None = None) -> str:
    """The steps for `platform` (a sys.platform value; this machine's by default)."""
    mac = (platform or sys.platform) == "darwin"
    root = os.environ.get("CLAUDE_PLUGIN_ROOT") or "<walter-worker folder>"
    if mac:
        asset = "qdrant-$ARCH-apple-darwin.tar.gz"
        arch = "ARCH=$(uname -m | sed 's/arm64/aarch64/')   # Apple Silicon: aarch64, Intel: x86_64"
        keep = ("To keep it running, put the same command in a LaunchAgent; walter-worker\n"
                "   does not install one for Qdrant.")
    else:
        asset = "qdrant-$ARCH-unknown-linux-gnu.tar.gz"
        arch = "ARCH=x86_64   # other machines: pick the file on the release page, or use Docker"
        keep = (f"To keep it running, use the systemd user unit\n"
                f"   {root}/setup/qdrant/coworker-qdrant.service (same settings).")
    return f"""Qdrant server (optional). walter-worker does not install it.
Memory works without it; a server lets several processes use memory at once.

1. Pick the version. Your client version is:
     ~/.coworker/bin/python -c "from importlib.metadata import version; print(version('qdrant-client'))"
   Use the Qdrant release with the same minor version (client 1.18.x -> {VERSION}).

2. Get the binary:
     VER={VERSION}
     {arch}
     TMP=$(mktemp -d)
     curl -fL -o "$TMP/qdrant.tar.gz" \\
       "https://github.com/qdrant/qdrant/releases/download/$VER/{asset}"
     tar -xzf "$TMP/qdrant.tar.gz" -C "$TMP"
     mkdir -p ~/.local/bin && install -m 755 "$TMP/qdrant" ~/.local/bin/qdrant
   Or Docker, published on this machine only:
     docker run -d --name coworker-qdrant -p 127.0.0.1:6333:6333 -p 127.0.0.1:6334:6334 \\
       -v "$HOME/.coworker/memory/qdrant-server/storage:/qdrant/storage" qdrant/qdrant:$VER

3. Run it on 127.0.0.1 only (Qdrant listens on 0.0.0.0 by default), data in {DATA}:
     mkdir -p {DATA} && cd {DATA} && \\
     {_ENV} \\
     ~/.local/bin/qdrant
   Check: curl -s http://127.0.0.1:6333/
   {keep}

4. Copy the memories you have. Close Claude Code, OpenCode and the dashboard first:
     mkdir -p ~/.coworker/backups && cp -a ~/.coworker/memory/vector ~/.coworker/backups/memory-vector-$(date -u +%Y%m%dT%H%M%SZ)
     ~/.coworker/bin/python {root}/scripts/migrate_mem0_to_qdrant_server.py

5. Point every process at it: add to your shell profile, then restart sessions:
     export COWORKER_QDRANT_URL=http://127.0.0.1:6333

Undo: remove that line and restart; memory goes back to ~/.coworker/memory/vector.
"""
