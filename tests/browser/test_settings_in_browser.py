"""The Settings page in a browser (core-cli TST-BC to TST-BE, TST-BG, TST-BH, TST-BS to TST-BV, TST-BX, TST-BZ, TST-CA)."""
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
    # A refusal of the server is one of its answers here; the browser writes down each beside what is wrong.
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" and "the server responded with a status of 4" not in message.text else None)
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


def field(page, name):
    return line(page, name).get_by_role("textbox").first


def line(page, name):
    return page.locator(f'li.setting[data-name="{name}"]')


def test_every_setting_stands_there_with_a_control_or_the_reason(page, board, home):
    """TST-BC"""
    go(page, board)
    page.get_by_role("button", name="2 skills, 0 of them off").click()
    shown = json.loads(CliRunner().invoke(main, ["config", "show", "--json"]).output)
    keys = {row["key"] for row in (shown["settings"] if isinstance(shown, dict) else shown)}
    assert names(page) == keys | set(flags.FEATURES) | {"skill:spec-write", "skill:wayfinder", "opencode.enabled", "statusline"}
    expect(page.locator("#sec-pr-mode")).to_contain_text("in every project of the catalog")
    row = line(page, "llm.timeout")
    for text in ("How long a model may take", "Seconds a model may take for one answer", "Default: 120"):
        expect(row).to_contain_text(text)
    expect(field(page, "llm.timeout")).to_have_value("120")
    who = {key.name: key.who for key in settings.KEYS}
    for name in names(page):
        controls = line(page, name).locator("button, select, input").count()
        assert bool(controls) == (who.get(name, "machine") == "machine"), name
    expect(line(page, "dashboard.user")).to_contain_text("Only in the terminal: ww config set dashboard.user")
    expect(page.locator("#sec-pr-mode button, #sec-pr-mode input, #sec-pr-mode select")).to_have_count(0)
    assert not settings.user_file().exists()


def test_each_row_says_where_its_value_comes_from(page, board, home, monkeypatch):
    """TST-BD"""
    settings.set_user("llm.timeout", 60)
    settings.set_user("ask.seats", {"mine": "claude:claude-haiku-5-5"}, confirmed=True)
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
    ({"command": f"sh -c 'echo {MARK} >&2; exit 3'"}, "set, a command prints it"), (MARK, "it stands in the file as text")])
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
    expect(field(page, "llm.timeout")).to_have_value("120")
    assert file.read_text() == text


@pytest.mark.parametrize("width", [1280, 390])
def test_no_text_runs_out_of_the_page(page, board, home, width):
    settings.set_user("llm.base_url", "https://gateway.example/" + "a-long-way/" * 20, confirmed=True)
    page.set_viewport_size({"width": width, "height": 900})
    go(page, board)
    assert page.evaluate("document.documentElement.scrollWidth") <= width


# ── The page changes settings ───────────────────────────────────────────────


def toggle(page, name):
    return line(page, name).get_by_role("switch")


def held() -> dict:
    return json.loads(settings.user_file().read_text()) if settings.user_file().exists() else {}


def test_a_setting_of_each_kind_is_changed_and_goes_back(page, board, home):
    """TST-BS, TST-CA"""
    go(page, board)
    toggle(page, "hooks.peers").click()
    expect(toggle(page, "hooks.peers")).to_have_attribute("aria-checked", "false")
    expect(toggle(page, "hooks.peers")).to_be_focused()  # the row was drawn anew, and the keyboard is where it was
    expect(line(page, "hooks.peers")).to_contain_text("Saved.")
    expect(line(page, "hooks.peers")).to_contain_text(f"Set by {settings.user_file()}")
    line(page, "hooks.sdd_scope").get_by_role("combobox").select_option("all")
    expect(line(page, "hooks.sdd_scope")).to_contain_text("It counts from")
    field(page, "llm.timeout").fill("60")
    field(page, "llm.timeout").press("Enter")
    expect(line(page, "llm.timeout")).to_contain_text("Saved.")
    expect(field(page, "llm.timeout")).to_be_focused()
    field(page, "output.language").fill("Welsh")
    line(page, "output.language").get_by_role("button", name="Save").click()
    expect(line(page, "output.language")).to_contain_text("Saved.")
    applied = line(page, "skills.auto_apply")
    assert applied.locator("datalist option").evaluate_all("(all) => all.map((o) => o.value)") == ["spec-write", "wayfinder"]
    for name in ("spec-write", "wayfinder"):
        applied.locator("input").fill(name)
        applied.get_by_role("button", name="Add").click()
        expect(applied.get_by_role("button", name=f"Take out: {name}")).to_be_visible()
    applied.get_by_role("button", name="Take out: spec-write").click()
    expect(applied.get_by_role("button", name="Take out: spec-write")).to_have_count(0)
    assert held() == {"hooks": {"peers": False, "sdd_scope": "all"}, "llm": {"timeout": 60}, "output": {"language": "Welsh"},
                      "skills": {"auto_apply": ["wayfinder"]}}
    page.reload()
    for name in ("hooks.peers", "llm.timeout", "output.language", "skills.auto_apply"):
        line(page, name).get_by_role("button", name="Back to the default").click()
        expect(line(page, name).get_by_role("button", name="Back to the default")).to_have_count(0)
    expect(field(page, "llm.timeout")).to_have_value("120")
    assert {name: rest for name, rest in held().items() if rest} == {"hooks": {"sdd_scope": "all"}}


def test_of_the_seats_and_teams_only_the_own_names_are_written(page, board, home):
    """TST-BS"""
    go(page, board)
    seats = line(page, "ask.seats")
    seats.get_by_label("Name:").fill("mine")
    seats.get_by_label("What it is:").fill("claude:claude-haiku-5-5")
    seats.get_by_role("button", name="Save").click()
    seats.get_by_role("button", name="Let them be asked").click()
    expect(seats).to_contain_text("mine claude:claude-haiku-5-5 (yours)")
    assert held() == {"ask": {"seats": {"mine": "claude:claude-haiku-5-5"}}}
    teams = line(page, "ask.teams")
    teams.get_by_role("button", name="Change: claude", exact=True).click()
    expect(teams.get_by_label("What it is:")).to_have_value("main opus, critic fable, test-plan fable")
    teams.get_by_label("What it is:").fill("main mine")
    teams.get_by_label("What it is:").press("Enter")
    teams.get_by_role("button", name="Let them be asked").click()
    expect(teams).to_contain_text("claude main mine (yours)")
    assert held()["ask"]["teams"] == {"claude": {"main": "mine"}}
    teams.get_by_role("button", name="Take out: claude", exact=True).click()
    teams.get_by_role("button", name="Let them be asked").click()  # the shipped team asks somebody else
    expect(teams).to_contain_text("claude main opus, critic fable, test-plan fable")
    assert not held()["ask"].get("teams")


def test_every_switch_of_the_flags_page_is_here_and_changes_its_own_file(page, board, home):
    """TST-BT: also under the old address."""
    modes = home / ".ww" / "pr-mode.json"
    modes.write_text('{"/p/shop": "auto"}')
    (home / ".claude" / "settings.json").write_text('{"statusLine": {"type": "command", "command": "mine.sh"}}')
    page.goto(f"{board.url}/dashboard/#/flags")
    expect(page.locator("#main h1")).to_have_text("Settings")
    expect(page.locator("#nav [aria-current=page]")).to_have_text("Settings")
    expect(page.locator("#nav").get_by_role("link", name="Flags")).to_have_count(0)
    page.get_by_role("button", name="2 skills, 0 of them off").click()
    toggle(page, "skill:wayfinder").click()
    expect(toggle(page, "skill:wayfinder")).to_have_attribute("aria-checked", "false")  # and the list is still open
    expect(toggle(page, "skill:wayfinder")).to_be_focused()
    expect(page.get_by_role("button", name="2 skills, 1 of them off")).to_have_attribute("aria-expanded", "true")
    toggle(page, "judge-strict").click()
    expect(toggle(page, "judge-strict")).to_have_attribute("aria-checked", "true")
    toggle(page, "opencode.enabled").click()
    expect(toggle(page, "opencode.enabled")).to_have_attribute("aria-checked", "true")
    assert not flags.is_on("skill:wayfinder") and flags.is_on("judge-strict") and config.opencode_enabled()
    expect(toggle(page, "statusline")).to_be_disabled()
    expect(line(page, "statusline")).to_contain_text("ww statusline on --replace")
    expect(page.locator("#sec-pr-mode")).to_contain_text("/p/shop")
    assert modes.read_text() == '{"/p/shop": "auto"}' and not settings.user_file().exists()


def test_a_change_that_sends_something_asks_first(page, board, home):
    """TST-BX"""
    go(page, board)
    row = line(page, "llm.fallback")
    row.get_by_role("combobox").focus()
    row.get_by_role("combobox").select_option("deepseek")
    expect(row).to_contain_text("What your sessions say is sent to DeepSeek when Claude does not answer.")
    expect(row.get_by_role("button", name="Leave it")).to_be_focused()
    expect(row.get_by_role("combobox")).to_have_value("off")
    page.keyboard.press("Enter")
    expect(row.get_by_role("button", name="Leave it")).to_have_count(0)
    expect(row.get_by_role("combobox")).to_be_focused()
    assert not settings.user_file().exists()
    row.get_by_role("combobox").select_option("deepseek")
    row.get_by_role("button", name="Send content to DeepSeek").click()
    expect(row.get_by_role("combobox")).to_have_value("deepseek")
    assert held() == {"llm": {"fallback": "deepseek"}}
    row.get_by_role("button", name="Back to the default").click()  # the other way asks nothing
    expect(row.get_by_role("combobox")).to_have_value("off")


def test_a_refused_value_stays_in_the_field_and_not_in_the_file(page, board, home):
    """TST-BU"""
    settings.set_user("llm.timeout", 60)
    go(page, board)
    row = line(page, "llm.timeout")
    field(page, "llm.timeout").fill("soon")
    field(page, "llm.timeout").press("Enter")
    expect(row.get_by_role("alert")).to_contain_text("a whole number from 1 to 3600")
    expect(field(page, "llm.timeout")).to_have_value("soon")
    toggle(page, "hooks.peers").click()  # another row is changed meanwhile
    expect(line(page, "hooks.peers")).to_contain_text("Saved.")
    expect(field(page, "llm.timeout")).to_have_value("soon")
    assert held() == {"llm": {"timeout": 60}, "hooks": {"peers": False}}


def test_two_pages_and_the_command_do_not_lose_each_others_change(page, board, home, chromium):
    """TST-BU, TST-CA: the second page shows the new value and has changed nothing."""
    second = chromium.new_page()
    for each in (page, second):
        go(each, board)
    toggle(page, "hooks.peers").click()
    expect(line(page, "hooks.peers")).to_contain_text("Saved.")
    toggle(second, "hooks.peers").click()
    expect(line(second, "hooks.peers").get_by_role("alert")).to_contain_text("changed meanwhile")
    expect(toggle(second, "hooks.peers")).to_have_attribute("aria-checked", "false")
    assert CliRunner().invoke(main, ["config", "set", "llm.timeout", "90"]).exit_code == 0
    field(second, "llm.timeout").fill("45")
    toggle(second, "hooks.notify").click()  # it brings the new 90, and the 45 stays typed
    expect(line(second, "hooks.notify")).to_contain_text("Saved.")
    expect(field(second, "llm.timeout")).to_have_value("45")
    field(second, "llm.timeout").press("Enter")
    expect(line(second, "llm.timeout").get_by_role("alert")).to_contain_text("changed meanwhile")
    expect(field(second, "llm.timeout")).to_have_value("90")
    second.close()
    assert held() == {"hooks": {"peers": False, "notify": False}, "llm": {"timeout": 90}}


def test_a_held_file_offers_to_try_again_and_a_broken_one_names_itself(page, board, home, monkeypatch):
    """TST-BU"""
    import fcntl

    monkeypatch.setattr(settings, "PAGE_PATIENCE", 0.2)
    go(page, board)
    row = line(page, "hooks.peers")
    with open(settings.user_file().with_name(".walter-worker.json.lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        toggle(page, "hooks.peers").click()
        expect(row.get_by_role("button", name="Try again")).to_be_visible()
        expect(toggle(page, "hooks.peers")).to_have_attribute("aria-checked", "true")
    row.get_by_role("button", name="Try again").click()
    expect(toggle(page, "hooks.peers")).to_have_attribute("aria-checked", "false")
    settings.user_file().write_text("{not json")
    toggle(page, "hooks.notify").click()
    expect(line(page, "hooks.notify").get_by_role("alert")).to_contain_text(str(settings.user_file()))
    expect(page.locator(".finding.tone-warn")).to_contain_text("line 1")
    assert settings.user_file().read_text() == "{not json"


def test_a_changed_row_stays_in_sight_under_a_filter(page, board, home):
    """TST-CA"""
    flags.set_flag("skill:wayfinder", False)
    go(page, board)
    page.get_by_role("button", name="What is off").click()
    toggle(page, "skill:wayfinder").click()
    expect(toggle(page, "skill:wayfinder")).to_have_attribute("aria-checked", "true")
    page.get_by_role("button", name="What differs from the default").click()
    expect(line(page, "skill:wayfinder")).to_have_count(0)


def test_what_somebody_else_decides_cannot_be_changed(page, board, home, monkeypatch):
    """TST-BZ"""
    monkeypatch.setenv("WW_FEATURE_GATE", "on")
    go(page, board)
    expect(toggle(page, "hooks.feature_gate")).to_be_disabled()
    expect(line(page, "hooks.feature_gate")).to_contain_text("WW_FEATURE_GATE decides this")
    expect(toggle(page, "hooks.peers")).to_be_enabled()


def test_a_value_that_is_not_shown_is_not_in_the_field(page, board, home):
    """TST-BG: and another one can be written in its place."""
    settings.set_user("llm.model", "sk-ant-api03-abcdefghijklmnop0123")
    go(page, board)
    expect(field(page, "llm.model")).to_have_value("")
    expect(field(page, "llm.model")).to_have_attribute("placeholder", "set, not shown")
    field(page, "llm.model").fill("sonnet")
    field(page, "llm.model").press("Enter")
    expect(line(page, "llm.model")).to_contain_text("Saved.")
    assert held() == {"llm": {"model": "sonnet"}}


def test_on_another_machine_every_control_is_off(page, board, home):
    """TST-BV"""
    settings.set_user("llm.timeout", 60)
    page.set_extra_http_headers({"X-Forwarded-For": "192.0.2.7"})
    go(page, board)
    expect(page.locator(".findings").first).to_contain_text("Settings are changed on the machine itself.")
    controls = page.locator("li.setting").locator("button, input, select")
    assert controls.count() > 30 and all(controls.nth(n).is_disabled() for n in range(controls.count()))
    status = page.evaluate("""() => fetch("/api/v2/settings/hooks.peers", {method: "POST", headers: {"X-Coworker-Dashboard": "1", "Content-Type": "application/json"},
        body: JSON.stringify({was: true, value: false})}).then((r) => r.status)""")
    assert status == 403 and held() == {"llm": {"timeout": 60}}


def test_the_keyboard_alone_changes_a_setting_in_a_narrow_window(page, board, home):
    """TST-CA"""
    page.set_viewport_size({"width": 390, "height": 844})
    go(page, board)
    toggle(page, "hooks.notify").focus()
    page.keyboard.press("Space")
    expect(toggle(page, "hooks.notify")).to_have_attribute("aria-checked", "false")
    page.keyboard.press("Space")
    expect(toggle(page, "hooks.notify")).to_have_attribute("aria-checked", "true")
    expect(toggle(page, "hooks.notify")).to_be_focused()
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
