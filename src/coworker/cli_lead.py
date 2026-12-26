"""`coworker lead` — the tech lead's brief and the commands that open sessions (walter-worker-swarm design)."""

from __future__ import annotations

import json
import os
import shlex
from pathlib import Path

import click
import yaml

FOLDER = "tech-lead"
INSTRUCTIONS = """# tech-lead

A session started in this folder is a tech lead. Before you answer the first
message, use the `tech-lead` skill: it runs `coworker lead brief` and gives the
rules for instructing other sessions. A tech lead keeps nothing that the next
one needs, so a new one can be started at any time:

    cd {folder} && claude -n tech-lead

walter-worker made this file once, with the folder, and never changes it: it is yours to edit.
"""


def _catalog() -> list[dict]:
    from .config import load_project_catalog
    return [{"name": p.name, "local_path": p.local_path} for p in load_project_catalog().projects]


def _live() -> list[dict]:
    from .dashboard import live
    return live.live_sessions()["sessions"]


def configured_root() -> str:
    """The setting projects_root of ~/.coworker/coworker.yaml, or "" when it is not set."""
    from . import config
    try:
        data = yaml.safe_load(config.GLOBAL_CONFIG.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return ""
    return str(data.get("projects_root") or "") if isinstance(data, dict) else ""


def ensure_folder() -> tuple[Path, list[str]]:
    """Make <projects_root>/tech-lead with its instruction file when the folder is missing (DSGN-D).

    The file is a CLAUDE.local.md, because walter-worker writes no CLAUDE.md
    (walter-worker design DSGN-F). Returns the folder and what was done. The folder is not put in the project
    catalog: the session-start hook asks a catalog project without a feature
    to create one, and refuses edits there until it has.
    """
    from . import lead

    done = []
    setting = configured_root()
    projects = _catalog()
    folder = lead.projects_root(projects, setting) / FOLDER
    if not setting and not projects:
        return folder, ["no project is in the catalog yet; the tech-lead folder is made once there is one"]
    if not setting:
        done.append(f"projects_root is not set; used {folder.parent}, the folder most catalog projects share")
    if not folder.exists():
        folder.mkdir(parents=True)
        (folder / "CLAUDE.local.md").write_text(INSTRUCTIONS.format(folder=folder), encoding="utf-8")
        done.append(f"made {folder} with its CLAUDE.local.md")
    return folder, done


def _choose(inside: list[Path]) -> Path:
    """Ask which checkout of a folder that only holds checkouts the lead works in: a lead has one (PRD-H)."""
    from . import lead

    click.echo("This folder holds checkouts and is none itself. A lead works in one checkout: "
               "type its number, or pass --checkout <folder>.", err=True)
    for number, at in enumerate(inside, 1):
        state = "ready" if not lead.missing(at) else "not ready"
        click.echo(f"  {number}. {at.name}  [{lead.feature_of(at)['feature'] or 'no feature'}]  {state}", err=True)
    return inside[click.prompt("Which one", type=click.IntRange(1, len(inside)), err=True) - 1]


def register_lead(main_group: click.Group) -> None:
    @main_group.group("lead")
    def lead_group():
        """The tech lead's brief, and the commands that start a worktree lead or reopen a session."""

    @lead_group.command("brief")
    @click.option("--json", "as_json", is_flag=True, help="The same data as JSON")
    @click.option("--days", type=click.IntRange(min=1), default=None, help="Sessions of the last N days (default 10)")
    @click.option("--all", "everything", is_flag=True, help="Sessions of all time")
    def brief_cmd(as_json, days, everything):
        """Every project, its checkouts and features, and the recent sessions, the newest first. Reads only."""
        from . import lead
        from .analytics.db import get_db

        conn = get_db()
        data = lead.brief(conn, _catalog(), _live(), None if everything else (days or lead.DAYS))
        conn.close()
        click.echo(json.dumps(data, ensure_ascii=False, indent=1) if as_json else lead.render(data), nl=as_json)

    @lead_group.command("reopen")
    @click.argument("session")
    def reopen_cmd(session):
        """Print the command that resumes SESSION (an id, its start, or a name) in a tmux pane of its checkout. Runs nothing."""
        from . import lead
        from .analytics.db import get_db

        conn = get_db()
        found = lead.find_session(conn, session)
        conn.close()
        if not found:
            raise click.ClickException(f"No session has the id or the name {session!r}.")
        live = _live()
        now = next((s for s in live if s["id"] == found[0]["id"] and s.get("state") != "ended"), None)
        if now:
            raise click.ClickException(
                f"{found[0]['name'] or found[0]['id']} runs now ({now.get('state')}, tmux {now.get('tmux') or 'unknown'}). "
                "Send it a message instead of opening it a second time.")
        if found[0]["ide"] != "claude-code":
            raise click.ClickException(f"{found[0]['id']} is a session of {found[0]['ide']}, which this command cannot reopen.")
        if len({s["id"] for s in found}) > 1 and found[0]["id"] != session:
            click.echo(f"{len(found)} sessions match; this is the newest. The others:", err=True)
            for other in found[1:6]:
                click.echo(f"  {other['id']}  {other['name'] or ''}  {other['cwd'] or ''}", err=True)
        click.echo(lead.reopen_command(found[0], live))

    @lead_group.command("start")
    @click.option("--no-panes", is_flag=True, help="Start outside tmux: teammates then run inside the lead, without panes")
    @click.option("--print", "only_print", is_flag=True, help="Print the command and do not run it")
    @click.option("--checkout", default=".", type=click.Path(exists=True, file_okay=False), help="The checkout (default: current)")
    def start_cmd(no_panes, only_print, checkout):
        """Start a worktree lead in a checkout: agent teams on, the task tools on, named <folder>-lead."""
        from . import lead

        root = Path(checkout).resolve()
        inside = lead.held(root)
        if inside:
            root = _choose(inside)
        lacks = lead.missing(root)
        if lacks:
            raise click.ClickException(f"A lead cannot hand out work in {root}:\n  - " + "\n  - ".join(lacks))
        if not lead.in_tmux() and not no_panes:
            raise click.ClickException(
                "This shell is not inside tmux, so the teammates would get no panes of their own. "
                "Run it in a tmux window, or pass --no-panes to keep the teammates inside the lead.")
        argv = lead.start_argv(root, panes=not no_panes)
        click.echo("A wider pane for the lead (optional, not installed; it changes every split of every "
                   "tmux session of this server): " + lead.LAYOUT_HOOK, err=True)
        if only_print:
            click.echo(shlex.join(argv))
            return
        os.chdir(root)
        os.execvp(argv[0], argv)

    @lead_group.command("folder")
    def folder_cmd():
        """Make the tech-lead folder with its CLAUDE.local.md when the folder is missing; print where it is."""
        folder, done = ensure_folder()
        for line in done:
            click.echo(line, err=True)
        click.echo(str(folder))
