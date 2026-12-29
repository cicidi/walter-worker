"""The Settings page in the terminal (core-cli TST-BC, TST-BD, TST-BE, TST-BG, TST-BH)."""
from __future__ import annotations

import asyncio
import json
import time

import pytest
from click.testing import CliRunner
from textual.widgets import Input, Select, Static, Switch

from ww import config, flags, places, settings
from ww.cli import main
from ww.models import ProjectCatalog, ProjectEntry
from ww.tui import app as shell
from ww.tui.app import Dashboard
from ww.tui.view import Fold

MARK = "s3cret-WORD-of-the-test"


@pytest.fixture
def home(board, monkeypatch):
    monkeypatch.setattr(shell, "to_clipboard", lambda text: True)
    for name in places.both_names({key.env: "" for key in settings.KEYS if key.env and key.env not in (
            "WW_ANALYTICS_DB", "WW_FLAGS_FILE", "WW_RULES_FILE", "WW_WEB_DIR")} | {settings.FILE_ENV: ""}):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "GLOBAL_CONFIG", board.home / ".ww" / "coworker.yaml")
    monkeypatch.setattr(config, "PROJECT_CATALOG_PATH", board.home / ".ww" / "project.yaml")
    for name in ("spec-write", "wayfinder"):
        (board.home / ".claude" / "skills" / name).mkdir(parents=True)
        (board.home / ".claude" / "skills" / name / "SKILL.md").write_text("---\nname: x\n---\n")
    return board.home


def drive(steps, size=(160, 50)):
    async def run():
        app = Dashboard(start="settings")
        async with app.run_test(size=size) as pilot:
            await until(app, pilot, "Kind of storage")
            await steps(app, pilot)
    asyncio.run(run())


def flat(app) -> str:
    lines = ["".join(s.text for s in w.render_line(y)) for w in app.screen.query(Static) if w.is_attached and w.size.width for y in range(w.size.height)]
    return " ".join(" ".join(lines).split())


async def until(app, pilot, text, there=True):
    end = time.monotonic() + 8
    while (text in flat(app)) != there:
        assert time.monotonic() < end, (text, flat(app)[:3000])
        await pilot.pause(0.05)


def test_every_setting_stands_there_and_nothing_can_be_changed(home):
    """TST-BC"""
    async def steps(app, pilot):
        next(f for f in app.screen.query(Fold) if "2 skills, 0 of them off" in str(f.title)).collapsed = False
        await until(app, pilot, "skill:wayfinder")
        shown = json.loads(CliRunner().invoke(main, ["config", "show", "--json"]).output)
        keys = {row["key"] for row in (shown["settings"] if isinstance(shown, dict) else shown)}
        said = flat(app)
        for name in keys | set(flags.FEATURES) | {"skill:spec-write", "opencode.enabled", "statusline"}:
            assert name in said, name
        assert "in every project of the catalog" in said and "default: 120" in said and "change it: ww config set llm.timeout" in said
        assert not app.screen.query(Switch)
    drive(steps)


def test_each_row_says_where_its_value_comes_from(home, board, monkeypatch):
    """TST-BD"""
    settings.set_user("llm.timeout", 60)
    monkeypatch.setenv("COWORKER_LLM_MODELS", "sonnet")
    (home / ".claude" / "settings.json").write_text('{"env": {"WW_NOTIFY": "off"}}')
    (home / ".ww" / "coworker.yaml").write_text("sdd_scope: all\n")
    (board.repo / ".ww").mkdir()
    (board.repo / ".ww" / "walter-worker.json").write_text('{"hooks": {"feature_gate": false, "peers": false}}')
    config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="shop", local_path=str(board.repo))]))

    async def steps(app, pilot):
        said = "".join(flat(app).split())  # a long path is broken over lines
        for text in (f"llm.timeout · set by {settings.user_file()}", "The environment variable COWORKER_LLM_MODELS decides this.",
                     f"WW_NOTIFY in {home / '.claude' / 'settings.json'} decides this.", "hooks.sdd_scope · set by",
                     f"off in {board.repo / '.ww' / 'walter-worker.json'}", "hooks.peers is not read from a project's file"):
            assert "".join(text.split()) in said, text
        assert "hooks.peers·setby" not in said
    drive(steps)


def test_a_word_and_a_choice_find_the_rows(home):
    """TST-BE"""
    settings.set_user("hooks.peers", False)
    settings.set_user("hooks.notify", True)  # written, with its default

    async def steps(app, pilot):
        words = app.screen.query_one("#setting-words", Input)
        for word in ("desktop notice", "HOOKS.NOTIFY", "waits for the user"):
            words.value = word
            await until(app, pilot, " 1 of ")
            await until(app, pilot, "hooks.notify")
            words.value = "no such words"
            await until(app, pilot, "No setting fits.")
        words.value = ""
        await until(app, pilot, "Kind of storage")
        choice = next(s for s in app.screen.query(Select) if "What is off" in str(s._options))
        choice.value = "differs"
        await until(app, pilot, "Kind of storage", there=False)
        await until(app, pilot, "hooks.peers")
        assert "hooks.notify" not in flat(app)
        choice.value = "off"
        await until(app, pilot, "judge-strict")
        assert "hooks.peers" in flat(app) and "llm.fallback" in flat(app) and "hooks.notify" not in flat(app)
    drive(steps)


@pytest.mark.parametrize("held, says", [
    ({"env": "A_NAME_OF_THE_TEST"}, "set, in a variable"), ({"command": f"echo {MARK}"}, "set, a command prints it"),
    ({"command": f"sh -c 'echo {MARK} >&2; exit 3'"}, "it leads to no value"), (MARK, "it stands in the file as text")])
def test_a_secret_is_never_on_the_screen(home, monkeypatch, held, says):
    """TST-BG"""
    monkeypatch.setenv("A_NAME_OF_THE_TEST", MARK)
    settings.user_file().write_text(json.dumps({"dashboard": {"password": held}}))

    async def steps(app, pilot):
        assert says in flat(app) and MARK not in "".join(flat(app).split())
    drive(steps)


@pytest.mark.parametrize("text, named", [('{"hooks": {"notfy": true}}', "hooks.notfy"), ('{\n"llm": {"timeout": 60},\n}', "is not read")])
def test_what_is_wrong_in_the_file_stands_above_the_groups(home, text, named):
    """TST-BH"""
    file = settings.user_file()
    file.write_text(text)

    async def steps(app, pilot):
        assert named in flat(app) and flat(app).index(named) < flat(app).index("How long a model may take")
        assert file.read_text() == text
    drive(steps, size=(80, 24))
