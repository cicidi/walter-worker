"""`ww config` — every setting and where its value came from (ww/settings.py)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from . import settings


def _at_a_terminal() -> bool:
    return sys.stdin.isatty()


def register_config(main_group: click.Group) -> None:
    @main_group.group("config")
    def config():
        """The settings in ~/.ww/walter-worker.json and a project's own file."""

    @config.command("show")
    @click.option("--json", "as_json", is_flag=True, help="Print JSON for a program to read.")
    @click.option("--explain", is_flag=True, help="Say under each setting what it is.")
    def show(as_json: bool, explain: bool):
        """Every setting with its value and the place the value came from. A secret is named, never printed."""
        values, problems = settings.explain()
        found = settings.project_file()
        files = {"user": str(settings.user_file()), "project": str(found) if found else None}
        if as_json:
            rows = [{"key": v.key, "value": settings.shown(v), "source": v.source} for v in values]
            click.echo(json.dumps({"files": files, "settings": rows, "problems": problems}, indent=2))
            return
        home = str(Path.home())

        def short(text: str) -> str:
            return text.replace(home, "~")

        for v in values:
            value = settings.shown(v)
            click.echo(f"{v.key:<25} {value if isinstance(value, str) else json.dumps(value):<22} {short(v.source)}")
            if explain:
                click.echo(f"{'':<25} {settings.BY_NAME[v.key].help}")
        click.echo(f"\nYour file: {short(files['user'])}{'' if settings.user_file().is_file() else ' (not made yet)'}")
        if found:
            click.echo(f"This project's file: {short(str(found))}")
        for problem in problems:
            click.echo(f"Not used: {short(problem)}")

    @config.command("set")
    @click.argument("key")
    @click.argument("value")
    @click.option("--yes", is_flag=True, help="Do not ask before a change that opens or sends something.")
    def set_(key: str, value: str, yes: bool):
        """Write one setting into ~/.ww/walter-worker.json. VALUE is JSON, or plain text.

        \b
        ww config set profile personal
        ww config set skills.auto_apply '["guardrail", "english-coach"]'
        ww config set llm.auth '{"env": "COMPANY_LLM_KEY"}'
        """
        if key not in settings.BY_NAME:
            raise click.ClickException(f"{key} is not a setting; ww config show lists them")
        try:
            given = json.loads(value)
        except ValueError:
            given = value
        if isinstance(settings.BY_NAME[key].default, str) and isinstance(given, (bool, int, float)):
            given = value  # a name such as 123 or true is text here
        try:
            try:
                kept = settings.set_user(key, given, confirmed=yes)
            except settings.Unconfirmed as asked:
                if not _at_a_terminal():
                    raise click.ClickException(f"{asked} Nothing was changed. To change it all the same: ww config set --yes {key} ...") from None
                click.confirm(f"{asked} {asked.yes}?", abort=True)
                kept = settings.set_user(key, given, confirmed=True)
        except settings.Refused as exc:
            raise click.ClickException(f"{key}: {exc}") from exc
        click.echo(f"{key} = {json.dumps(kept)} in {settings.user_file()}")

    @config.command("get")
    @click.argument("key")
    def get(key: str):
        """Print one setting's value, for a script. A secret is not printed."""
        if key not in settings.BY_NAME:
            raise click.ClickException(f"{key} is not a setting; ww config show lists them")
        value = settings.shown(settings.find(key))
        click.echo(value if isinstance(value, str) else json.dumps(value))
