"""`ww dashboard`: the dashboard in the terminal (analytics-dashboard DSGN-EA)."""
from __future__ import annotations

import sys

import click


def register_tui(main_group: click.Group) -> None:
    @main_group.command("dashboard")
    @click.argument("page", default="overview", metavar="[PAGE]")
    @click.option("--search", "q", metavar="WORDS", default="", help="Open the Session history with this search.")
    @click.option("--project", metavar="NAME", default="", help="Start with every page filtered to this project.")
    def dashboard_cmd(page: str, q: str, project: str):
        """Open the dashboard in the terminal: the pages, the figures and the actions of the web dashboard.

        It reads the same data itself, so no server has to run. PAGE is the page
        to start on: overview, live, sessions, memory, tools, files, projects,
        rules, settings, health, insights, evolution or spec; look
        shows every part of the pages with made-up data. The keys stand at the bottom; ? lists
        them all. The web dashboard is `ww analytics dashboard`.
        """
        from .tui.app import MOVED, NAMES, Dashboard  # Textual takes a moment to load, and no other command needs it

        page = MOVED.get(page, page)
        if page not in NAMES:
            raise click.BadParameter(f"{page!r} is not a page. Choose one of {', '.join(NAMES)}.", param_hint="PAGE")
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise click.ClickException("The dashboard needs a terminal. For a list a program can read, use `ww search --json`.")
        Dashboard("sessions" if q else "" if page == "overview" else page, q=q, project=project).run()
