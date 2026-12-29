"""The Settings page in a browser (core-cli TST-BC, TST-BD, TST-BE, TST-BG, TST-BH)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from playwright.sync_api import expect, sync_playwright

from ww import config, flags, places, settings
from ww.cli import main
from ww.models import ProjectCatalog, ProjectEntry

MARK = "s3cret-WORD-of-the-test"


@pytest.fixture(scope="module")
def chromium():
    with sync_playwright() as play:
        browser = play.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(chromium):
    """A page that remembers what the browser complained about, and fails for it."""
    page = chromium.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page
    page.close()
    assert errors == []


@pytest.fixture
def home(board, monkeypatch):
    for name in places.both_names({key.env: "" for key in settings.KEYS if key.env and key.env not in (
            "WW_ANALYTICS_DB", "WW_FLAGS_FILE", "WW_RULES_FILE", "WW_WEB_DIR")} | {settings.FILE_ENV: ""}):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "GLOBAL_CONFIG", board.home / ".ww" / "coworker.yaml")
    monkeypatch.setattr(config, "PROJECT_CATALOG_PATH", board.home / ".ww" / "project.yaml")
    for name in ("spec-write", "wayfinder"):
        (board.home / ".claude" / "skills" / name).mkdir(parents=True)
        (board.home / ".claude" / "skills" / name / "SKILL.md").write_text("---\nname: x\n---\n")
    return board.home


def go(page, board):
    page.goto(f"{board.url}/dashboard/#/settings")
    expect(page.locator("#main h1")).to_have_text("Settings")


def names(page) -> set[str]:
    return set(page.locator("li.setting").evaluate_all("(rows) => rows.map((r) => r.dataset.name)"))


def line(page, name):
    return page.locator(f'li.setting[data-name="{name}"]')


def test_every_setting_stands_there_and_nothing_can_be_changed(page, board, home):
    """TST-BC"""
    go(page, board)
    page.get_by_role("button", name="2 skills, 0 of them off").click()
    shown = json.loads(CliRunner().invoke(main, ["config", "show", "--json"]).output)
    keys = {row["key"] for row in (shown["settings"] if isinstance(shown, dict) else shown)}
    assert names(page) == keys | set(flags.FEATURES) | {"skill:spec-write", "skill:wayfinder", "opencode.enabled", "statusline"}
    expect(page.locator("#sec-pr-mode")).to_contain_text("in every project of the catalog")
    assert page.locator("#main").get_by_role("switch").count() == 0 and page.locator("#main select").count() == 0
    row = line(page, "llm.timeout")
    for text in ("How long a model may take", "Seconds a model may take for one answer", "120", "Default: 120", "ww config set llm.timeout"):
        expect(row).to_contain_text(text)
    expect(line(page, "dashboard.user")).to_contain_text("Only in the terminal")
    page.locator("#main").get_by_role("link", name="Flags").click()
    expect(page.locator("#main h1")).to_have_text("Flags")
    page.locator("#main").get_by_role("link", name="Settings").click()
    expect(page.locator("#main h1")).to_have_text("Settings")


def test_each_row_says_where_its_value_comes_from(page, board, home, monkeypatch):
    """TST-BD"""
    settings.set_user("llm.timeout", 60)
    settings.set_user("ask.seats", {"mine": "claude:claude-haiku-5-5"})
    monkeypatch.setenv("COWORKER_LLM_MODELS", "sonnet")
    (home / ".claude" / "settings.json").write_text('{"env": {"WW_NOTIFY": "off"}}')
    (home / ".ww" / "coworker.yaml").write_text("sdd_scope: all\n")
    (board.repo / ".ww").mkdir()
    (board.repo / ".ww" / "walter-worker.json").write_text('{"hooks": {"feature_gate": false, "peers": false}}')
    config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="shop", local_path=str(board.repo))]))
    go(page, board)
    expect(line(page, "hooks.peers")).not_to_contain_text("Set by")
    expect(line(page, "llm.timeout")).to_contain_text(f"Set by {settings.user_file()}")
    expect(line(page, "llm.model")).to_contain_text("The environment variable COWORKER_LLM_MODELS decides this. Take it out there to change it here.")
    expect(line(page, "hooks.notify")).to_contain_text(f"WW_NOTIFY in {home / '.claude' / 'settings.json'} decides this.")
    expect(line(page, "hooks.sdd_scope")).to_contain_text("sdd_scope")
    expect(line(page, "hooks.feature_gate").locator(".setting-now")).to_have_text("on")
    expect(line(page, "hooks.feature_gate").locator(".override")).to_have_text(f"off in {board.repo / '.ww' / 'walter-worker.json'}")
    expect(page.locator("#main")).to_contain_text("hooks.peers is not read from a project's file")
    expect(line(page, "ask.seats")).to_contain_text("mine claude:claude-haiku-5-5 (yours)")


def test_a_word_and_a_filter_find_the_rows(page, board, home):
    """TST-BE"""
    settings.set_user("hooks.peers", False)
    settings.set_user("llm.timeout", 60)
    settings.set_user("hooks.notify", True)  # written, with its default
    flags.set_flag("skill:wayfinder", False)
    go(page, board)
    search = page.get_by_role("searchbox", name="Search the settings")
    for word in ("desktop notice", "HOOKS.NOTIFY", "waits for the user"):  # of the title, the name, the sentence
        search.fill(word)
        assert names(page) == {"hooks.notify"}, word
    search.fill("wayfinder")
    assert names(page) == {"skill:wayfinder"}
    search.fill("no such words")
    expect(page.locator("#main")).to_contain_text("No setting fits.")
    search.fill("")
    page.get_by_role("button", name="What differs from the default").click()
    from_env = {"session.storage.path", "skills.flags_file", "hooks.rules_file", "dashboard.web_dir"}  # the test's own folders
    assert names(page) - from_env == {"hooks.peers", "llm.timeout", "skill:wayfinder"}
    page.get_by_role("button", name="What is off").click()
    assert names(page) == {"hooks.peers", "skill:wayfinder", "llm.fallback", "llm.keep_claude_env", "memory.telemetry", "judge-strict",
                           "opencode.enabled", "statusline"}
    search.fill("folder")
    assert names(page) == {"hooks.peers"}  # both together


@pytest.mark.parametrize("held, says", [
    ({"env": "A_NAME_OF_THE_TEST"}, "set, in a variable"), ({"command": f"echo {MARK}"}, "set, a command prints it"),
    ({"command": f"sh -c 'echo {MARK} >&2; exit 3'"}, "it leads to no value"), (MARK, "it stands in the file as text")])
def test_a_secret_is_never_on_the_page(page, board, home, monkeypatch, held, says):
    """TST-BG"""
    monkeypatch.setenv("A_NAME_OF_THE_TEST", MARK)
    settings.user_file().write_text(json.dumps({"llm": {"auth": held}}))
    answers = []
    page.on("response", lambda response: answers.append(response) if "/api/" in response.url else None)
    go(page, board)
    expect(line(page, "llm.auth")).to_contain_text(says)
    assert MARK not in page.content() and answers and not any(MARK in answer.text() for answer in answers)


@pytest.mark.parametrize("text, named", [('{"hooks": {"notfy": true}}', "hooks.notfy"), ('{"llm": {"timeout": "soon"}}', "llm.timeout"),
                                         ('{\n"llm": {"timeout": 60},\n}', "line ")])
def test_what_is_wrong_in_the_file_stands_above_the_groups(page, board, home, text, named):
    """TST-BH"""
    file: Path = settings.user_file()
    file.write_text(text)
    go(page, board)
    problem = page.locator(".finding.tone-warn", has_text=str(file))
    expect(problem).to_contain_text(named)
    assert problem.bounding_box()["y"] < page.locator("#main .sec").first.bounding_box()["y"]
    expect(line(page, "llm.timeout").locator(".setting-now")).to_have_text("120")
    assert file.read_text() == text


@pytest.mark.parametrize("width", [1280, 390])
def test_no_text_runs_out_of_the_page(page, board, home, width):
    settings.set_user("llm.base_url", "https://gateway.example/" + "a-long-way/" * 20)
    page.set_viewport_size({"width": width, "height": 900})
    go(page, board)
    assert page.evaluate("document.documentElement.scrollWidth") <= width
