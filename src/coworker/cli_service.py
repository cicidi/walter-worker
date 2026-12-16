"""`coworker service`: the dashboard and the scheduled `coworker check` as user services (DSGN-G)."""
from __future__ import annotations

import sys
from pathlib import Path

import click

from . import service


def register_service(main_group: click.Group) -> None:
    @main_group.group("service")
    def service_group():
        """The dashboard and the scheduled `coworker check` (systemd on Linux, LaunchAgents on macOS)."""

    def _do(action):
        try:
            return action()
        except service.ServiceError as exc:
            click.echo(str(exc), err=True)
            sys.exit(1)

    @service_group.command("install")
    def install():
        """Install and start the dashboard and the check every 30 minutes; run again to update them."""
        for line in _do(lambda: service.install(Path.home())):
            click.echo(line)

    @service_group.command("restart")
    def restart():
        """Restart the dashboard if its service is installed; silent when it is not."""
        _do(lambda: service.restart(Path.home()))

    @service_group.command("remove")
    def remove():
        """Stop the services and delete their files."""
        removed = _do(lambda: service.remove(Path.home()))
        if not removed:
            click.echo("No walter-worker service is installed.")
        for f in removed:
            click.echo(f"Removed {f}")

    @service_group.command("status")
    def status():
        """One line per service: name, installed or not, state, file."""
        for s in _do(lambda: service.status(Path.home())):
            installed = "installed" if s["installed"] else "not-installed"
            click.echo(f"{s['name']:<10} {installed:<14} {s['state']:<11} {s['file']}")
