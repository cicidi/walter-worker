"""The Settings page in the terminal (core-cli TST-BC to TST-BE, TST-BG, TST-BH, TST-BS to TST-BU, TST-BW, TST-BX, TST-BZ, TST-CA)."""
from __future__ import annotations

import asyncio
import json
import time

import pytest
from click.testing import CliRunner
from textual.widgets import Button, Input, Select, Static, Switch

from ww import config, flags, places, settings
from ww.cli import main
from ww.models import ProjectCatalog, ProjectEntry
from ww.tui import app as shell
from ww.tui.app import Dashboard
from ww.tui.view import Fold, Setting

MARK = "s3cret-WORD-of-the-test"
FROM_THE_TEST = ("session.storage.path", "skills.flags_file", "hooks.rules_file", "dashboard.web_dir")  # variables point at its folders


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


def test_every_setting_stands_there_with_a_control_or_the_reason(home):
    """TST-BC"""
    async def steps(app, pilot):
        await open_fold(app, pilot, "2 skills, 0 of them off")
        await until(app, pilot, "skill:wayfinder")
        shown = json.loads(CliRunner().invoke(main, ["config", "show", "--json"]).output)
        keys = {row["key"] for row in (shown["settings"] if isinstance(shown, dict) else shown)}
        said = flat(app)
        for name in keys | set(flags.FEATURES) | {"skill:spec-write", "opencode.enabled", "statusline"}:
            assert name in said, name
        assert "in every project of the catalog" in said and "default: 120" in said and "change it with ww config set dashboard.password" in said
        for name in keys:
            assert bool(controls(app, name)) == (name not in ("session.storage.type", "llm.auth", "dashboard.password", *FROM_THE_TEST)), name
        assert not settings.user_file().exists()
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
    ({"command": f"sh -c 'echo {MARK} >&2; exit 3'"}, "set, a command prints it"), (MARK, "it stands in the file as text")])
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


# ── The page changes settings ───────────────────────────────────────────────


def line(app, name) -> Setting:
    return next(row for row in app.screen.query(Setting) if row.key == name)


def controls(app, name) -> list:
    return [w for w in line(app, name).query("Switch, Select, Input, Button") if not w.disabled]


def part(app, name, kind, called="value"):
    return next(w for w in line(app, name).query(kind) if w.name == called)


def there(app, name, kind, called="value") -> bool:
    """Whether the row and its control are mounted: a row that was just shown may get its control a moment later."""
    return any(row.key == name and any(w.name == called for w in row.query(kind)) for row in app.screen.query(Setting))


async def open_fold(app, pilot, title):
    await wait(pilot, lambda: any(title in str(f.title) for f in app.screen.query(Fold)))
    next(f for f in app.screen.query(Fold) if title in str(f.title)).collapsed = False


async def press(app, pilot, name, label):
    row = line(app, name)
    await wait(pilot, lambda: any(label in str(b.label) for b in row.query(Button)))
    next(b for b in row.query(Button) if label in str(b.label)).press()
    await pilot.pause()


async def wait(pilot, ready):
    end = time.monotonic() + 8
    while not ready():
        assert time.monotonic() < end
        await pilot.pause(0.05)


def words(app, name) -> str:
    return " ".join(" ".join(str(s.render()) for s in line(app, name).query(Static) if not isinstance(s, Button)).split())


def held() -> dict:
    return json.loads(settings.user_file().read_text()) if settings.user_file().exists() else {}


def test_a_setting_of_each_kind_is_changed_and_goes_back(home):
    """TST-BS, TST-CA: also those that a browser may not change (TST-BW)."""
    async def steps(app, pilot):
        app.screen.set_focus(part(app, "hooks.peers", Switch))
        await pilot.press("space")
        await wait(pilot, lambda: "Saved." in words(app, "hooks.peers"))
        assert app.focused is part(app, "hooks.peers", Switch) and part(app, "hooks.peers", Switch).value is False
        part(app, "hooks.sdd_scope", Select).value = "all"
        await wait(pilot, lambda: "It counts from" in words(app, "hooks.sdd_scope"))
        for name, value in (("llm.timeout", "60"), ("dashboard.user", "me")):
            field = part(app, name, Input)
            field.value = value
            app.screen.set_focus(field)
            await pilot.press("enter")
            await wait(pilot, lambda name=name: "Saved." in words(app, name))
            assert app.focused is part(app, name, Input)
        part(app, "skills.auto_apply", Input, "new").value = "wayfinder"
        await press(app, pilot, "skills.auto_apply", "Add")
        await wait(pilot, lambda: any("Take out: wayfinder" in str(b.label) for b in line(app, "skills.auto_apply").query(Button)))
        assert held() == {"hooks": {"peers": False, "sdd_scope": "all"}, "llm": {"timeout": 60}, "dashboard": {"user": "me"},
                          "skills": {"auto_apply": ["wayfinder"]}}
        for name in ("hooks.peers", "llm.timeout", "dashboard.user", "skills.auto_apply"):
            await press(app, pilot, name, "Back to the default")
            await wait(pilot, lambda name=name: not app.source.ask("v2_settings") or name.split(".")[1] not in held().get(name.split(".")[0], {}))
        await wait(pilot, lambda: part(app, "llm.timeout", Input).value == "120")
    drive(steps)


def test_a_seat_of_ones_own_is_added(home):
    """TST-BS, TST-BX"""
    async def steps(app, pilot):
        part(app, "ask.seats", Input, "name").value = "mine"
        part(app, "ask.seats", Input, "says").value = "claude:claude-haiku-5-5"
        await press(app, pilot, "ask.seats", "Save")
        await press(app, pilot, "ask.seats", "Let them be asked")
        await wait(pilot, lambda: "(yours)" in words(app, "ask.seats"))
        assert held() == {"ask": {"seats": {"mine": "claude:claude-haiku-5-5"}}}
        await press(app, pilot, "ask.seats", "Take out")
        await wait(pilot, lambda: "(yours)" not in words(app, "ask.seats"))
        assert not held()["ask"].get("seats")
    drive(steps)


def test_a_change_that_sends_something_asks_first(home):
    """TST-BX"""
    async def steps(app, pilot):
        app.screen.set_focus(part(app, "llm.fallback", Select))
        part(app, "llm.fallback", Select).value = "deepseek"
        await wait(pilot, lambda: "is sent to DeepSeek" in words(app, "llm.fallback"))
        await wait(pilot, lambda: getattr(app.focused, "name", "") == "leave")
        await pilot.press("enter")
        await wait(pilot, lambda: "is sent to DeepSeek" not in words(app, "llm.fallback"))
        assert part(app, "llm.fallback", Select).value == "off" and not settings.user_file().exists()
        part(app, "llm.fallback", Select).value = "deepseek"
        await press(app, pilot, "llm.fallback", "Send content to DeepSeek")
        await wait(pilot, lambda: "Saved." in words(app, "llm.fallback"))
        assert held() == {"llm": {"fallback": "deepseek"}} and part(app, "llm.fallback", Select).value == "deepseek"
    drive(steps)


def test_what_is_refused_is_said_and_changes_nothing(home, monkeypatch):
    """TST-BU, TST-BZ"""
    monkeypatch.setenv("WW_NOTIFY", "on")

    async def steps(app, pilot):
        assert part(app, "hooks.notify", Switch).disabled and "WW_NOTIFY decides this" in words(app, "hooks.notify")
        field = part(app, "llm.timeout", Input)
        field.value = "soon"
        app.screen.set_focus(field)
        await pilot.press("enter")
        await wait(pilot, lambda: "a whole number from 1 to 3600" in words(app, "llm.timeout"))
        assert part(app, "llm.timeout", Input).value == "soon" and held() == {}
        settings.set_user("llm.timeout", 90)  # a command, while 120 stood on the page
        part(app, "llm.timeout", Input).value = "45"
        await press(app, pilot, "llm.timeout", "Save")
        await wait(pilot, lambda: "changed meanwhile" in words(app, "llm.timeout"))
        assert part(app, "llm.timeout", Input).value == "90" and held() == {"llm": {"timeout": 90}}
        settings.user_file().write_text("{not json")
        part(app, "hooks.peers", Switch).toggle()
        await wait(pilot, lambda: "line 1" in words(app, "hooks.peers"))
        assert part(app, "hooks.peers", Switch).value is True and settings.user_file().read_text() == "{not json"
    drive(steps)


def test_the_switches_of_the_flags_page_are_here(home):
    """TST-BT: also under its old name."""
    async def steps(app, pilot):
        await open_fold(app, pilot, "2 skills, 0 of them off")
        names = ("skill:wayfinder", "judge-strict", "opencode.enabled", "statusline")
        await wait(pilot, lambda: all(there(app, name, Switch) for name in names))
        for name in names:
            assert not part(app, name, Switch).disabled
        for name in ("skill:wayfinder", "judge-strict", "opencode.enabled"):
            part(app, name, Switch).toggle()
            await wait(pilot, lambda name=name: "Saved." in words(app, name))
        assert not flags.is_on("skill:wayfinder") and flags.is_on("judge-strict") and config.opencode_enabled()
        assert any("2 skills, 1 of them off" in str(f.title) for f in app.screen.query(Fold))
    drive(steps)
    started = []
    monkey = pytest.MonkeyPatch()
    with monkey.context() as patch:
        patch.setattr("ww.tui.app.Dashboard.run", lambda self: started.append(self.path))
        patch.setattr("ww.cli_tui.sys.stdin", type("Tty", (), {"isatty": lambda self: True})())
        patch.setattr("ww.cli_tui.sys.stdout", type("Tty", (), {"isatty": lambda self: True, "write": lambda self, text: 0, "flush": lambda self: None})())
        main.main(["dashboard", "flags"], standalone_mode=False)
    assert started == ["settings"]


def test_a_changed_row_stays_in_sight_under_a_filter(home):
    """TST-CA, in a small window"""
    settings.set_user("hooks.peers", False)

    async def steps(app, pilot):
        app.screen.query_one("#setting-show", Select).value = "off"
        await until(app, pilot, "Kind of storage", there=False)
        part(app, "hooks.peers", Switch).toggle()
        await wait(pilot, lambda: "Saved." in words(app, "hooks.peers"))
        assert settings.get("hooks.peers") is True
    drive(steps, size=(80, 24))
