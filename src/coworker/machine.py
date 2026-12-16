"""This machine's name and id, kept in ~/.coworker/machine.yaml (DSGN-E).

The name marks the tracker items this machine creates (the `host:<name>`
label), so several machines can share one tracker. It is written once, on first
use: `scutil --get LocalHostName` on macOS, the hostname elsewhere. A stored name
never changes by itself, so a Mac whose hostname moves with the network keeps
its label; the user may edit the file.
"""

from __future__ import annotations

import platform
import socket
import subprocess
import uuid
from pathlib import Path

import yaml

LABEL_MAX = 50  # GitHub's longest label name


def _path() -> Path:
    return Path.home() / ".coworker" / "machine.yaml"


def _default_name() -> str:
    if platform.system() == "Darwin":
        try:
            r = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    return socket.gethostname() or "unknown"


def machine() -> dict:
    """{"name": ..., "id": ...}; the file is created, or a missing field filled in, on first use.

    A file that is not valid YAML is left for the user to repair; the default name is used meanwhile.
    """
    path = _path()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, yaml.YAMLError):
        return {"name": _default_name(), "id": ""}
    data = data if isinstance(data, dict) else {}
    name, mid = str(data.get("name") or "").strip(), str(data.get("id") or "").strip()
    if name and mid:
        return {"name": name, "id": mid}
    data = {**data, "name": name or _default_name(), "id": mid or uuid.uuid4().hex}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(data, default_flow_style=False, sort_keys=False), encoding="utf-8")
    except OSError:
        pass
    return {"name": data["name"], "id": data["id"]}


def host_label(name: str | None = None) -> str:
    """`host:` + the machine name, lowercased, spaces as dashes, at most 50 characters in all."""
    name = machine()["name"] if name is None else name
    return ("host:" + "-".join(name.lower().split()))[:LABEL_MAX]
