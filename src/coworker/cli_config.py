"""`ww config` — every setting and where its value came from (coworker/settings.py)."""

from __future__ import annotations

import json
from pathlib import Path

import click

from . import settings


def register_config(main_group: click.Group) -> None:
    @main_group.group("config")
    def config():
        """The settings in ~/.coworker/walter-worker.json and a project's own file."""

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
    def set_(key: str, value: str):
        """Write one setting into ~/.coworker/walter-worker.json. VALUE is JSON, or plain text.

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
            kept = settings.set_user(key, given)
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
