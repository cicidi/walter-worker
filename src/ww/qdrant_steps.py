"""The manual steps for an optional Qdrant server (DSGN-I, PRD-O).

Memory works without it: mem0 then keeps its vectors in memory/vector of our folder,
which one process at a time can open. Nothing here installs anything; the steps
are text for the user. Qdrant listens on 0.0.0.0 by default, so every way of
running it binds 127.0.0.1, and its data stays in our folder. The
steps name the folder in use: a `mkdir -p` below another one would make a folder
that is not walter-worker's.
"""
from __future__ import annotations

import os
import sys

from . import places

VERSION = "v1.18.3"  # the release setup/qdrant/README.md was written for

_ENV = """QDRANT__SERVICE__HOST=127.0.0.1 \\
     QDRANT__SERVICE__HTTP_PORT=6333 QDRANT__SERVICE__GRPC_PORT=6334 \\
     QDRANT__STORAGE__STORAGE_PATH="$HOME/{folder}/memory/qdrant-server/storage" \\
     QDRANT__STORAGE__SNAPSHOTS_PATH="$HOME/{folder}/memory/qdrant-server/snapshots" \\
     QDRANT__TELEMETRY_DISABLED=true"""


def steps(platform: str | None = None) -> str:
    """The steps for `platform` (a sys.platform value; this machine's by default)."""
    mac = (platform or sys.platform) == "darwin"
    ours = f"~/{places.folder().name}"
    data = f"{ours}/memory/qdrant-server"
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
                f"   {root}/setup/qdrant/walter-worker-qdrant.service (same settings).\n"
                "   If you have the unit coworker-qdrant from before, disable and delete it first,\n"
                "   because both would use one port and one store:\n"
                "     systemctl --user disable --now coworker-qdrant\n"
                "     rm ~/.config/systemd/user/coworker-qdrant.service\n"
                "   Then change each drop-in that names it, such as a Wants= of the dashboard.")
    return f"""Qdrant server (optional). walter-worker does not install it.
Memory works without it; a server lets several processes use memory at once.

1. Pick the version. Your client version is:
     {ours}/bin/python -c "from importlib.metadata import version; print(version('qdrant-client'))"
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
     docker run -d --name walter-worker-qdrant -p 127.0.0.1:6333:6333 -p 127.0.0.1:6334:6334 \\
       -v "$HOME/{places.folder().name}/memory/qdrant-server/storage:/qdrant/storage" qdrant/qdrant:$VER
   A container coworker-qdrant from before: docker rm -f coworker-qdrant first. The data stays.

3. Run it on 127.0.0.1 only (Qdrant listens on 0.0.0.0 by default), data in {data}:
     mkdir -p {data} && cd {data} && \\
     {_ENV.format(folder=places.folder().name)} \\
     ~/.local/bin/qdrant
   Check: curl -s http://127.0.0.1:6333/
   {keep}

4. Copy the memories you have. Close Claude Code, OpenCode and the dashboard first:
     mkdir -p {ours}/backups && cp -a {ours}/memory/vector {ours}/backups/memory-vector-$(date -u +%Y%m%dT%H%M%SZ)
     {ours}/bin/python {root}/scripts/migrate_mem0_to_qdrant_server.py

5. Point every process at it: add to your shell profile, then restart sessions:
     export WW_QDRANT_URL=http://127.0.0.1:6333

Undo: remove that line and restart; memory goes back to {ours}/memory/vector.
"""
