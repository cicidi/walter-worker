"""`ww tracker` — where tracker items go (DSGN-E). The skills call `resolve`."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import click


def register_tracker(main_group: click.Group) -> None:
    @main_group.group("tracker")
    def tracker():
        """Where tracker items go: a tracker line, the tracker_repo option, or ~/.ww/tracker/."""

    @tracker.command("resolve")
    @click.option("--project", "proj_dir", default=".", help="The checkout, or a folder in it (default: current)")
    def resolve_cmd(proj_dir):
        """Print the tracker of the checkout as one JSON object:
        kind, repo, path, host_label, source, message."""
        from .dashboard.spec_progress import checkout_of
        from .tracker import resolve

        folder = Path(proj_dir).resolve()
        if not folder.is_dir():
            raise click.ClickException(f"There is no folder {folder}.")
        click.echo(json.dumps(asdict(resolve(str(checkout_of(folder)))), ensure_ascii=False))

    @tracker.command("label")
    def label_cmd():
        """Print this machine's label, host:<name>."""
        from .machine import host_label
        click.echo(host_label())
