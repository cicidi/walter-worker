"""`coworker options` — the plugin options kept in ~/.coworker/coworker.yaml (DSGN-C)."""

from __future__ import annotations

import json
import os

import click

from .hook_output import add_user_message
from .options import first_session_message, mirror_plugin_options


def register_options(main_group: click.Group) -> None:
    @main_group.group("options")
    def options():
        """The plugin options tracker_repo and cloud_llm."""

    @options.command("sync")
    def sync():
        """Copy the plugin's option values into coworker.yaml (run by the SessionStart hook).

        Prints the hook output to merge: a systemMessage the first time the plugin runs on this machine.
        """
        mirror_plugin_options(os.environ)
        click.echo(json.dumps(add_user_message({}, first_session_message(os.environ))))
