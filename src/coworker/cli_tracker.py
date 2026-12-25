"""`coworker tracker` — where tracker items go (DSGN-E). The skills call `resolve`."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import click


def register_tracker(main_group: click.Group) -> None:
    @main_group.group("tracker")
    def tracker():
        """Where tracker items go: a tracker line, the tracker_repo option, or ~/.coworker/tracker/."""

    @tracker.command("resolve")
    @click.option("--project", "proj_dir", default=".", help="The checkout (default: current)")
    def resolve_cmd(proj_dir):
        """Print the tracker of the checkout as one JSON object:
        kind, repo, path, host_label, source, message."""
        from .tracker import resolve
        click.echo(json.dumps(asdict(resolve(str(Path(proj_dir).resolve()))), ensure_ascii=False))

    @tracker.command("label")
    def label_cmd():
        """Print this machine's label, host:<name>."""
        from .machine import host_label
        click.echo(host_label())
