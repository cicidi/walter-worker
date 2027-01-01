"""Every function of every dashboard page, used in a real browser against known data (TST-CT to TST-DR).

A test looks at what the page shows and at what a click changes, not at the
page's source. The figures expected here are counted by hand from the data in
conftest.py.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect

from ww import look

from test_look_page import painted

PAGES = {"": "Overview", "live": "Live", "sessions": "Session history", "memory": "Memory", "tools": "Tools and skills",
         "files": "Files", "projects": "Projects", "rules": "Rules", "flags": "Flags", "health": "Data health", "insights": "Insights",
         "evolution": "Evolution"}


def go(page, board, path="", title=None):
    page.goto(f"{board.url}/dashboard/#/{path}")
    expect(page.locator("#main h1")).to_be_visible()
    if title:
        expect(page.locator("#main h1")).to_have_text(title)


def row(scope, text):
    """The table row that holds this text."""
    return scope.locator("tbody tr:not(.detail)").filter(has_text=text).first


def cells(line):
    expect(line).to_be_visible()  # a table can come after its page, and all_inner_texts takes what is there
    return [c.strip().lstrip("▸").strip() for c in line.locator("td").all_inner_texts()]


def section(page, name):
    return page.locator(f"#sec-{name}")


def figure(page, label):
    """The figure under this label in a row of figures."""
    return page.locator(".ledger > div").filter(has=page.locator("dt", has_text=re.compile(f"^{re.escape(label)}$"))).locator("dd")


# ── All pages ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("width", [1600, 1000])
@pytest.mark.parametrize("path", PAGES)
def test_every_page_opens(page, board, path, width):
    """No error in the console, no failed request, no "could not load", and nothing wider than the window."""
    board.live.put("alpha-1", spec=f"{board.repo}/docs/features/search")
    page.set_viewport_size({"width": width, "height": 1000})
    go(page, board, path)
    page.wait_for_load_state("networkidle")
    expect(page.locator("#nav [aria-current=page]")).to_have_text(PAGES[path])
    assert "ould not" not in page.locator("#main").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0


def test_a_page_is_drawn_once(page, board):
    """The main script stood in the page under two addresses, so every page was loaded and drawn twice."""
    asked = []
    page.on("request", lambda r: asked.append(r.url.removeprefix(board.url)))
    go(page, board, "sessions", "Session history")
    expect(page.locator("#main tbody tr").first).to_be_visible()
    page.wait_for_load_state("networkidle")
    assert len([a for a in asked if a.startswith("/app/main.js")]) == 1
    assert sorted(a for a in asked if a.startswith("/api/")) == [
        "/api/v2/filters", "/api/v2/sessions/live", "/api/v2/sessions?limit=10000&sort=recent", "/api/v2/site"]


def test_the_left_column_leads_to_every_page(page, board):
    go(page, board)
    for label in PAGES.values():
        page.locator("#nav").get_by_role("link", name=label, exact=True).click()
        expect(page.locator("#nav [aria-current=page]")).to_have_text(label)
        expect(page).to_have_title(f"{label} · walter-worker")
        expect(page.locator("#main h1")).to_be_visible()


def test_the_left_column_is_drawn_as_a_tree(page, board):
    """A group looks like a folder: larger, with a band; its pages are moved in below it and hang on a line (DSGN-CN)."""
    go(page, board, "files", "Files")
    page.wait_for_load_state("networkidle")  # the column is drawn again when the server has said what it offers
    expect(page.locator("#nav h2")).to_have_text(["Session", "Analysis", "Insight"])
    css = "(e, [part, name]) => getComputedStyle(e, part)[name]"

    def size(at):
        return float(at.evaluate(css, [None, "fontSize"]).removesuffix("px"))

    def start(at):  # where its sign or its words begin
        return at.evaluate("e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().left }")

    folder, pages = page.locator("#nav h2").nth(1), page.locator("#nav .nav-group").nth(2).locator("li")
    overview = page.locator("#nav").get_by_role("link", name="Overview", exact=True)
    assert size(folder) == size(overview) > size(pages.first.locator("a"))
    assert start(folder) == start(overview) < start(pages.first.locator("a")) - 10  # one step to the right
    assert folder.evaluate(css, [None, "backgroundColor"]) != "rgba(0, 0, 0, 0)"
    assert pages.first.evaluate(css, ["::before", "borderLeftStyle"]) == "solid"
    assert pages.first.evaluate(css, ["::after", "borderLeftStyle"]) == "solid"
    assert pages.last.evaluate(css, ["::after", "content"]) == "none"  # the line ends at the last page
    page.set_viewport_size({"width": 700, "height": 800})  # in one row there is no tree
    assert {pages.first.evaluate(css, [part, "content"]) for part in ("::before", "::after")} == {"none"}


def test_the_left_column_is_a_row_of_keys(page, board):
    """ui TST-H: the open page's key alone is pressed in, and the key the keyboard stands on has a ground of its own."""
    go(page, board, "sessions", "Session history")
    page.wait_for_load_state("networkidle")
    keys, ground = page.locator("#nav li a"), "backgroundColor"

    def on(color):
        return [key.inner_text() for key in keys.all() if painted(key, ground) == look.PALETTE[color]]

    up = keys.first.evaluate("e => getComputedStyle(e).boxShadow")
    for label in ("Session history", "Overview", "Evolution"):
        page.locator("#nav").get_by_role("link", name=label, exact=True).click()
        expect(page.locator("#main h1")).to_be_visible()
        page.mouse.move(600, 5)
        assert on("key-down") == [label] and len(on("key")) == keys.count() - 1 and on("key-cursor") == []
        down = page.locator("#nav [aria-current=page]")
        assert painted(down) == look.PALETTE["crayon"]
        assert [key.inner_text() for key in keys.all() if key.evaluate("e => getComputedStyle(e).boxShadow") != up] == [label]
    page.locator("#nav .brand").focus()
    for label in PAGES.values():  # the keyboard reaches each of them in its order
        page.keyboard.press("Tab")
        expect(page.locator("#nav :focus")).to_have_text(label)
        assert on("key-cursor") == [label] and page.locator("#nav :focus").evaluate("e => getComputedStyle(e).outlineStyle") == "solid"
        assert on("key-down") == ([] if label == "Evolution" else ["Evolution"])
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Enter")
    expect(page.locator("#nav [aria-current=page]")).to_have_text("Insights")


@pytest.mark.parametrize("width", [1600, 1280, 900])
def test_the_name_of_a_document_stays_on_its_tile(page, board, width):
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{board.url}/dashboard/look")
    page.get_by_role("button", name="By state").click()
    for card in page.locator(".live-item").all():
        card.evaluate("e => e.querySelectorAll('details').forEach(d => d.open = true)")
    assert page.locator(".tile").count() > 20
    assert page.evaluate("""() => [...document.querySelectorAll(".tile")].filter((tile) => {
        const name = document.createRange();
        name.selectNodeContents(tile.querySelector(".tile-name"));
        return name.getBoundingClientRect().right > tile.getBoundingClientRect().right - 1;
    }).map((tile) => tile.innerText)""") == []


def test_a_page_whose_data_fails_says_so(page, board):
    page.route("**/api/v2/tools*", lambda r: r.fulfill(status=500, json={"detail": "database is locked"}))
    page.goto(f"{board.url}/dashboard/#/tools")
    expect(page.locator("#main")).to_contain_text("This page could not load.")
    expect(page.locator("#main")).to_contain_text("500 database is locked")
    page.errors.clear()
    page.unroute("**/api/v2/tools*")
    page.get_by_role("button", name="Try again").click()
    expect(page.locator("#main h1")).to_have_text("Tools and skills")


def test_the_home_page_leads_to_both_parts(page, board):
    page.goto(board.url + "/")
    expect(page.locator("#specs")).to_have_attribute("href", "/specs/")
    specs = board.web / "specs"
    (specs / "shop").mkdir(parents=True)
    (specs / "shop" / "index.html").write_text("<html><body><h1>Shop specs</h1></body></html>")
    page.goto(board.url + "/specs/shop/")
    page.get_by_role("link", name="Dashboard").click()
    page.locator("#nav").get_by_role("link", name="Spec", exact=True).click()
    expect(page.locator("h1")).to_have_text("Specs")  # the list, made when it is opened
    page.goto(board.url + "/#/tools")  # the address from before the home page
    expect(page).to_have_url(re.compile("/dashboard/#/tools"))


# ── Overview and the filters ─────────────────────────────────────────────────

def test_the_overview_follows_the_work_while_it_is_open(page, board):
    def prompt(n):
        with sqlite3.connect(board.database) as conn:
            conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('alpha-1', ?, 'user', 'more', '2026-12-01T00:00:00.000Z')", (n,))

    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/v2/pulse" in r.url else None)
    page.clock.install()
    go(page, board)
    title = page.locator("#main h1")
    count = int(re.search(r"(\d+) prompts", title.inner_text())[1])
    page.evaluate("document.querySelector('#main h1').kept = true")
    with page.expect_response("**/api/v2/pulse*"):
        page.clock.run_for(61_000)
    page.wait_for_load_state("networkidle")
    assert page.evaluate("document.querySelector('#main h1').kept")  # nothing new: nothing is drawn again

    prompt(900)
    page.clock.run_for(60_000)
    expect(title).to_contain_text(f"{count + 1} prompts")

    latest = section(page, "latest-sessions")  # the table of periods above it has rows too, and they do not open
    latest.locator("tbody tr:not(.detail)").first.click()  # reading a row: the page holds still
    expect(page.locator("#main tr.detail").first).to_be_visible()
    prompt(901)
    page.clock.run_for(60_000)
    expect(page.locator("#main tr.detail").first).to_be_visible()
    expect(title).to_contain_text(f"{count + 1} prompts")
    latest.locator("tbody tr:not(.detail)").first.click()
    page.clock.run_for(60_000)
    expect(title).to_contain_text(f"{count + 2} prompts")

    page.route("**/api/v2/pulse*", lambda r: r.abort())  # the server is away: the last figures stay
    with page.expect_event("requestfailed"):
        page.clock.run_for(60_000)
    expect(title).to_contain_text(f"{count + 2} prompts")

    page.unroute("**/api/v2/pulse*")
    page.locator("#nav").get_by_role("link", name="Files", exact=True).click()
    expect(page.locator("#main h1")).to_have_text("Files")
    before = len(asked)
    page.clock.run_for(180_000)
    assert len(asked) == before  # another page is open: it asks no more
    assert all("ERR_FAILED" in e for e in page.errors), page.errors
    page.errors.clear()


def test_the_overview_shows_the_recorded_figures(page, board):
    go(page, board, title="19 sessions, 6 prompts, 55 tool calls")
    assert figure(page, "Sessions").inner_text().strip() == "19"
    assert figure(page, "Cost").inner_text().strip() == "$1.50"
    assert figure(page, "Tool failures").inner_text().strip() == "12%"  # 6 of the 52 with a known outcome
    expect(section(page, "what-stands-out")).to_contain_text("Edit fails more than any other tool: 5 of 25 calls (20%)")
    latest = section(page, "latest-sessions")
    line = row(latest, "claude-x")
    expect(line.locator(".session-name")).to_have_text("Login <b>repair</b>")  # shown as text
    line.click()
    expect(latest).to_contain_text("3 prompts you wrote")
    expect(latest).to_contain_text("Fix the login bug in the auth module please")
    expect(latest).to_contain_text('<img src=x onerror="window.broken=1">')  # shown as text
    assert page.evaluate("window.broken") is None


def test_the_heat_map_has_every_prompt_at_its_local_hour(page, board):
    go(page, board)
    cells = dict(title.split(":00, ") for title in page.locator(".heat-cell").evaluate_all("(all) => all.map((c) => c.title)"))
    assert len(cells) == 7 * 24
    counts = {at: int(text.split()[0]) for at, text in cells.items()}
    assert sum(counts.values()) == int(figure(page, "Prompts").inner_text().split()[0])
    with sqlite3.connect(board.database) as conn:
        when = conn.execute("SELECT ts FROM messages WHERE session_id = 'beta-1'").fetchone()[0]
    local = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone()
    assert counts[local.strftime("%a %H")] >= 3


def test_client_parity_in_web_history(page, board, client_parity):
    for session in client_parity:
        go(page, board, f"sessions?ide={session['ide']}", "Session history")
        table = page.locator("#main table").first
        headers = table.locator("th").all_inner_texts()
        values = cells(row(table, session["name"]))
        assert values[headers.index("Tool calls")] == str(session["calls"])
        assert values[headers.index("Cost")] == session["display_cost"]
        for other in client_parity:
            if other != session:
                expect(row(table, other["name"])).to_have_count(0)


def test_a_figure_that_was_not_recorded_is_not_shown_as_zero(page, board):
    """TST-E: a dash says that nothing is known, a 0 that it was counted and is none."""
    with sqlite3.connect(board.database) as conn:
        conn.execute("UPDATE session_stats SET tokens_output = 0, duration_min = 0 WHERE session_id = 'alpha-1'")
        conn.execute("UPDATE tool_calls SET is_error = NULL WHERE session_id = 'alpha-2'")
    board.live.put("new")
    (board.live.folder / "new").unlink()  # it runs, and no hook has seen it yet
    board.live.alive["new"]["startedAt"] = time.time() * 1000

    go(page, board, "sessions", "Session history")
    table = page.locator("#main table").first
    heads = table.locator("th").all_inner_texts()
    failures, active, cost = (heads.index(name) for name in ("Failures", "Active", "Cost"))
    two, one = (cells(table.locator("tbody > tr:not(.detail)").filter(has_text="alpha").nth(n)) for n in (0, 1))  # the newest first
    assert (two[failures], two[active], two[cost]) == ("–", "–", "–")
    assert (one[failures], one[active], one[cost]) == ("5", "< 1 min", "–")
    old = cells(table.locator("tbody > tr:not(.detail)").filter(has_text="oldies").first)
    assert old[failures] == "0"

    go(page, board, "projects", "Projects")
    heads = page.locator("#main table").first.locator("th").all_inner_texts()
    line = cells(row(page.locator("#main"), "alpha"))
    assert (line[heads.index("Output tokens")], line[heads.index("Cost")]) == ("–", "–")

    go(page, board, "live", "Live")
    new = page.locator(".live-item").filter(has_text="new")
    expect(new.locator("[data-live=tool_count]")).to_have_text("–")
    expect(new.locator("[data-live=prompts]")).to_have_text("–")


def test_a_total_that_only_some_sessions_have_says_so(page, board):
    go(page, board, "projects", "Projects")
    expect(row(page.locator("#main"), "alpha")).to_contain_text("1 of 2 sessions")  # output tokens
    expect(row(page.locator("#main"), "beta")).not_to_contain_text(" of ")
    go(page, board)
    for figure, says in (("Output tokens", "from 2 of 19 sessions"), ("Cost", "from 1 of 19 sessions")):
        expect(page.locator(".ledger > div").filter(has=page.get_by_text(figure, exact=True))).to_contain_text(says)
    page.locator("#nav").get_by_role("link", name="Insights", exact=True).click()
    cost = section(page, "tokens-cache-and-cost")
    expect(cost.locator(".lead")).to_contain_text("Token counts are from 2 of 19 sessions.")
    assert (cells(row(cost, "claude-x"))[1], cells(row(cost, "deepseek"))[1]) == ("1 of 17", "1")
    with sqlite3.connect(board.database) as conn:
        conn.execute("UPDATE session_stats SET cost = 0.5 WHERE session_id = 'alpha-1'")
    page.reload()
    expect(row(cost, "claude-x")).to_contain_text("1 of 17 sessions")
    page.get_by_label("Project", exact=True).select_option("beta")  # all of them have both
    expect(cost.locator("tbody tr:not(.detail)")).to_have_count(1)
    expect(cost).not_to_contain_text(" of 1")
    expect(cost.locator(".lead")).not_to_contain_text("Token counts")
    page.locator("#nav").get_by_role("link", name="Overview", exact=True).click()
    for figure in ("Output tokens", "Cost"):
        expect(page.locator(".ledger > div").filter(has=page.get_by_text(figure, exact=True))).not_to_contain_text("sessions")


def test_a_filter_narrows_every_page_and_can_be_cleared(page, board):
    go(page, board)
    page.get_by_label("Agent", exact=True).select_option("opencode")
    expect(page.locator("#main h1")).to_have_text("1 sessions, 3 prompts, 2 tool calls")
    page.locator("#nav").get_by_role("link", name="Projects", exact=True).click()
    expect(page.locator("#main tbody tr:not(.detail)")).to_have_count(1)  # the filter came along
    page.get_by_role("button", name="Clear filters").click()
    expect(page.locator("#main tbody tr:not(.detail)")).to_have_count(3)
    page.get_by_role("button", name="7 days", exact=True).click()
    expect(page.locator("#main tbody tr:not(.detail)")).to_have_count(1)
    page.get_by_label("Project", exact=True).select_option("beta")
    page.locator("#nav").get_by_role("link", name="Overview", exact=True).click()
    expect(page.locator("#main h1")).to_have_text("Nothing matches these filters")


# ── Live ─────────────────────────────────────────────────────────────────────

def item(page, name):
    return page.locator(".live-item").filter(has=page.locator("[data-live=name]", has_text=name))


def opened(page, name):
    """The card, opened as a mouse opens it: the pointer rests on it (DSGN-DD)."""
    card = item(page, name)
    card.locator(".live-toggle").hover()
    expect(card.locator(".live-toggle")).to_have_attribute("aria-expanded", "true")
    return card


def test_a_running_session_shows_its_figures_and_its_feature(page, board):
    board.live.put("alpha-1", name="build search", prompt="add the index", reply="I am adding it.",
                   tool="Edit", detail="index.py", spec=f"{board.repo}/docs/features/search")
    go(page, board, "live", "Live")
    live = item(page, "build search")
    expect(live.locator("[data-live=state]")).to_contain_text("working")
    expect(live.locator(".tmux-tag")).to_have_text("main")
    expect(live).to_contain_text("you: add the index")
    expect(live).to_contain_text("claude: I am adding it.")
    expect(live.locator("[data-live=doing]")).to_contain_text("Edit index.py")
    expect(live.locator("[data-live=prompts]")).to_have_text("4")  # 3 in the database and 1 since
    expect(live.locator("[data-live=tool_count]")).to_have_text("37")  # 35 and 2
    spec = live.locator(".live-spec")
    for text in ("search", "building", "1 decisions", "1 not confirmed", "1 blocking", "tasks 1/3 1 done 1 in progress 1 to do",
                 "tests 1/2 1 passed 1 failed"):
        expect(spec).to_contain_text(text)
    opened(page, "build search").locator(".live-spec").get_by_role("link", name="search", exact=True).click()
    expect(page.locator("h1")).to_have_text(re.compile("^search "))
    page.go_back()
    opened(page, "build search").get_by_role("link", name="tests 8", exact=True).click()
    expect(page.frame_locator(".file-panel iframe").locator("h1")).to_have_text("Tests")


def test_what_has_no_mark_is_not_shown_as_undone(page, board):
    spec = board.repo / "docs/features/search"
    for kind in ("impl-plan", "test-plan"):
        path = spec / kind / f"search-{kind}.md"
        path.write_text(re.sub(r"Status: .*|\| (Result|pass .*|fail .*) \|", "|", path.read_text()))
    (spec / "decision-history" / "search-decision-history.md").unlink()
    board.live.put("alpha-1", name="first", spec=spec)
    go(page, board, "live")
    spec = item(page, "first").locator(".live-spec")
    for text in ("tasks – 3 without a mark", "tests – 2 without a result", "decision log none"):
        expect(spec).to_contain_text(text)
    expect(spec.locator(".chip", has_text="decisions")).to_have_count(0)
    expect(spec.locator(".quest-bar .is-todo, .quest-bar .is-done")).to_have_count(0)


def test_each_file_is_a_tile_of_its_own_look(page, board):
    """The rule file comes first, then the spec's files, then the two bars; no two kinds look alike (DSGN-CQ)."""
    (board.repo / "docs/features/search/test-plan/search-test-plan.md").unlink()
    page_of_plan = board.repo / "docs/book/html/search/impl-plan/search-impl-plan.html"
    os.utime(page_of_plan, (1, page_of_plan.stat().st_mtime - 3600))
    board.live.put("alpha-1", name="first", spec=f"{board.repo}/docs/features/search")
    go(page, board, "live")
    spec = item(page, "first").locator(".live-spec")
    expect(spec.locator(".tile")).to_have_text(
        ["CLAUDE.local.md 2", "PRD 1", "design 7", "plan 13", "tests none", "decision log 5"])
    expect(spec.locator(".tile.is-missing")).to_have_count(1)
    expect(spec.locator(".tile.is-missing").first).to_have_css("border-top-style", "dashed")
    expect(spec.locator(".tile.is-stale")).to_have_text(["plan 13"])
    looks = spec.locator(".tile:not(.is-missing)").evaluate_all(
        "els => els.map(e => getComputedStyle(e.querySelector('.tile-name')).color + e.querySelector('path').getAttribute('d'))")
    colors = spec.locator(".tile:not(.is-missing) .tile-name").evaluate_all("els => els.map(e => getComputedStyle(e).color)")
    assert len(set(looks)) == len(set(colors)) == 5
    tops = [spec.locator(s).first.bounding_box()["y"] for s in (".tiles-rules", ".tiles-five", ".chips", ".quest")]
    assert tops == sorted(tops)


def test_each_tile_opens_the_file_on_the_disk(page, board):
    """The Markdown file itself, also for the rule file and before any page is built (DSGN-CR)."""
    for n in range(12):  # many parts, and a wide table, do not make the page wider than the window
        (board.repo / f"docs/features/search/prd/search-prd-part-{n}.md").write_text("# Part\n")
    prd = board.repo / "docs/features/search/prd/search-prd.md"
    prd.write_text("# PRD\n\n" + "| a-long-column-name " * 40 + "|\n" + "|---" * 40 + "|\n")
    shutil.rmtree(board.repo / "docs/book")
    board.live.put("alpha-1", name="first", spec=f"{board.repo}/docs/features/search")
    go(page, board, "live")
    tiles = opened(page, "first").locator("a.tile")
    expect(tiles).to_have_count(6)
    box, shown = page.locator(".file-panel"), page.frame_locator(".file-panel iframe")
    for tile in tiles.all():
        path = tile.get_attribute("title").split("\n")[0]
        tile.click()
        expect(box).to_have_class(re.compile("is-open"))
        expect(shown.locator("header code")).to_have_text(path)
        first = next(line for line in Path(path).read_text().splitlines() if line.startswith("#"))
        expect(shown.locator("h1")).to_have_text(first.lstrip("# "))
        expect(shown.locator("nav[aria-label=Site]")).to_have_count(0)  # no way home inside the panel
        frame = box.locator("iframe").element_handle().content_frame()
        assert frame.evaluate("document.documentElement.scrollWidth <= innerWidth")
        # The panel's dark glass shows through: a page whose color scheme differs from the frame's gets an
        # opaque light canvas, under which the file's light text could not be read.
        assert frame.evaluate("getComputedStyle(document.documentElement).colorScheme") == "dark"
        assert frame.evaluate("getComputedStyle(document.body).backgroundColor") == "rgba(0, 0, 0, 0)"
        page.keyboard.press("Escape")
        expect(box).to_be_hidden()
        expect(tile).to_be_focused()  # back where the user was

    # TST-EV: it drifts in over the right half, a click beside it or its button closes it, and a key held opens a window.
    tile = tiles.first
    tile.click()
    expect(box).to_have_class(re.compile("is-open"))
    page.wait_for_timeout(600)
    at = box.bounding_box()
    assert at["x"] >= 1600 / 2 - 20 and at["x"] + at["width"] <= 1600 and at["height"] > 900
    page.mouse.click(200, 500)
    expect(box).to_be_hidden()
    tile.click()
    box.get_by_role("button", name="Close").click()
    expect(box).to_be_hidden()
    with page.context.expect_page() as popup:
        tile.click(modifiers=["Control"])
    expect(popup.value.locator("header code")).to_have_text(tile.get_attribute("title").split("\n")[0])
    expect(popup.value.locator("nav[aria-label=Site]")).to_have_count(1)  # a window of its own leads home
    popup.value.close()


def test_the_bar_has_a_stretch_for_each_state(page, board):
    board.live.put("alpha-1", name="first", spec=f"{board.repo}/docs/features/search")
    go(page, board, "live")
    tasks, tests = [item(page, "first").locator(".quest-bar").nth(i).locator("i") for i in (0, 1)]
    expect(tasks).to_have_class(["is-done", "is-doing", "is-todo"])
    expect(tests).to_have_class(["is-done", "is-failed"])
    widths = [tasks.nth(i).bounding_box()["width"] for i in range(3)]
    assert max(widths) - min(widths) < 1  # one task each


def test_the_tmux_place_is_said_in_words(page, board):
    for sid, at in (("a", "lab"), ("b", "lab:0.1"), ("c", "lab:2.0"), ("d", "shop:0.0")):
        board.live.put(sid, name=f"in {sid}", tmux=at)
    go(page, board, "live")
    for sid, text in (("a", "lab"), ("b", "lab · screen 2"), ("c", "lab · window 3 screen 1"), ("d", "shop · screen 1")):
        expect(item(page, f"in {sid}").locator("[data-live=tmux]")).to_have_text(text)
    # TST-EU: the name of the tmux session is a label of its own color, the same on every card of that session.
    color = {sid: item(page, f"in {sid}").locator(".tmux-tag").evaluate("(el) => getComputedStyle(el).backgroundColor")
             for sid in "abcd"}
    assert color["a"] == color["b"] == color["c"] != color["d"]


def test_a_row_says_when_the_context_was_just_compacted(page, board):
    """The share was left empty, as if it were not known at all."""
    folder = board.home / ".claude/projects/shop"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "alpha-1.jsonl").write_text('{"type": "system", "compactMetadata": {"preTokens": 368000}}\n')
    board.live.put("alpha-1", name="first")
    page.goto(f"{board.url}/dashboard/#/live")
    context = page.locator(".live-board [data-live=context]").first
    expect(context).to_have_text("just compacted")
    expect(context).to_have_attribute("title", "It held 368,000 tokens. The next reply gives its new size.")


def test_a_session_that_asks_while_its_program_runs_stands_as_waiting(page, board):
    """Claude Code lists both sessions as busy: a program they started still runs."""
    board.live.put("alpha-1", "busy", name="asks", state="idle", question="Which one?", reply="Which one?")
    board.live.put("alpha-2", "busy", name="copies", state="idle", reply="The copy runs.")
    for sid in ("alpha-1", "alpha-2"):
        board.live.alive[sid]["background"] = True
    go(page, board, "live", "Live")
    # By id: a card also holds the word "tasks", which the name "asks" is part of.
    for sid, state in (("alpha-1", "waiting"), ("alpha-2", "working")):
        item = page.locator(".live-item").filter(has=page.locator(f'[data-live="state"][data-sid="{sid}"]'))
        expect(item.locator('[data-live="state"]')).to_contain_text(state)
        expect(item.locator('[data-live="doing"]')).to_have_text("a program still runs in the background")


def test_a_row_reads_well_and_names_the_work_by_its_last_change(page, board):
    talks = board.repo.parent / "talks"
    (talks / "docs/features/talks/spec").mkdir(parents=True)
    (talks / "docs/features/talks/spec/talks-spec.md").write_text("# Spec\nOne.\n")
    log = board.home / ".ww/analytics/sessions/alpha-1/edits.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps({"feature": "talks", "checkout": str(talks)}) + "\n")
    board.live.put("alpha-1", "idle", name="first", reply="## Left - **Next:** run `make` in [the folder](docs/a.md), C# 2 * 3.")
    page.goto(f"{board.url}/dashboard/#/live")
    row = page.locator(".live-item", has_text="first").first
    expect(row.locator("[data-live=reply]")).to_have_text("claude: Left - Next: run make in the folder, C# 2 * 3.")
    expect(row.locator(".spec-head")).to_contain_text("talks")
    expect(row.locator(".tile", has_text="spec")).to_contain_text("2")


def test_a_spec_page_cannot_reach_the_dashboard(page, board, monkeypatch):
    """A page of a branch keeps its own script and style, and gets no data and no write (DSGN-CK)."""
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "only-for-this-test")
    page.context.close()
    context = page.context.browser.new_context(http_credentials={"username": "coworker", "password": "only-for-this-test"})
    page = context.new_page()
    pages = board.repo / "docs/book/html/search/prd"
    (pages / "page.css").write_text("h1 { color: rgb(1, 2, 3); }")
    (pages / "page.js").write_text("""
      document.title = "script ran";
      fetch("/api/v2/sessions/live").then((r) => r.text()).then((t) => { window.got = t; }, () => { window.got = "refused"; });
      fetch("/api/v2/rules/short-names?enabled=true", { method: "POST", headers: { "X-Coworker-Dashboard": "1" } }).catch(() => {});""")
    (pages / "search-prd.html").write_text('<html><head><link rel="stylesheet" href="page.css"></head><body><h1>search prd</h1>'
                                           '<script src="page.js"></script></body></html>')
    board.live.put("alpha-1", name="first", spec=f"{board.repo}/docs/features/search")
    page.goto(f"{board.url}/checkouts/shop/search/prd/search-prd.html")
    expect(page).to_have_title("script ran")
    expect(page.locator("h1")).to_have_css("color", "rgb(1, 2, 3)")
    page.wait_for_function("window.got")
    assert page.evaluate("window.got") == "refused"
    # A picture opened by itself is a document too, and an SVG can hold a script.
    (pages / "pic.svg").write_text("""<svg xmlns="http://www.w3.org/2000/svg"><script>
      fetch("/api/v2/sessions/live").then(() => { window.got = "read"; }, () => { window.got = "refused"; });</script></svg>""")
    page.goto(f"{board.url}/checkouts/shop/search/prd/pic.svg")
    page.wait_for_function("window.got")
    assert page.evaluate("window.got") == "refused"
    page.goto(f"{board.url}/checkouts/shop/search/prd/search-prd.html")
    assert "enabled: false" in (board.home / ".ww" / "rules.yaml").read_text()
    page.get_by_role("link", name="Dashboard").click()  # the way back works
    expect(page.locator("#main h1")).to_contain_text("sessions")
    context.close()


def test_the_row_of_a_session_can_be_read_on_its_ground(page, board):
    """Every text of the board has a contrast of at least 4.5 to 1 with what is behind it."""
    board.live.put("alpha-1", name="first", prompt="add the index", reply="I am adding it.", spec=f"{board.repo}/docs/features/search")
    board.live.put("b", "idle", name="second", cwd="/nowhere")
    go(page, board, "live")
    expect(page.locator(".live-item")).to_have_count(2)
    weak = page.evaluate("""() => {
      const rgb = (c) => (c.match(/[\\d.]+/g) || []).map(Number);
      const over = (top, under) => { const a = top[3] ?? 1; return [0, 1, 2].map((i) => top[i] * a + under[i] * (1 - a)); };
      const ground = (el) => { const c = rgb(getComputedStyle(el).backgroundColor);
        return (c[3] ?? 1) === 1 || !el.parentElement ? c : over(c, ground(el.parentElement)); };
      const lum = (c) => { const [r, g, b] = c.map((v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
      const out = [];
      for (const el of document.querySelectorAll(".live-item *")) {
        if (![...el.childNodes].some((n) => n.nodeType === 3 && n.data.trim())) continue;
        const under = ground(el), text = over(rgb(getComputedStyle(el).color), under), [a, b] = [lum(text), lum(under)];
        const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
        if (ratio < 4.5) out.push(`${el.className || el.dataset.live || el.tagName} "${el.textContent.slice(0, 30)}" ${ratio.toFixed(2)}`);
      }
      return out;
    }""")
    assert weak == []


def test_the_live_page_follows_the_sessions_without_a_reload(page, board):
    board.live.put("alpha-1", name="first")
    go(page, board, "live")
    expect(item(page, "first").locator("[data-live=state]")).to_contain_text("working")
    board.live.put("alpha-1", "idle", name="first", reply="All tests pass. Shall I merge?", question="Shall I merge?")
    board.live.put("new-1", name="second")
    expect(item(page, "first").locator("[data-live=state]")).to_contain_text("waiting for you")
    expect(item(page, "second").locator("[data-live=state]")).to_contain_text("working")
    board.live.put("alpha-1", "idle", name="first", ready="merge", reply="PR #1 is ready to merge.")
    expect(item(page, "first").locator("[data-live=state]")).to_contain_text("ready to merge")
    board.live.close("new-1")
    expect(item(page, "second").locator("[data-live=state]")).to_contain_text("closed")


def test_the_live_page_follows_the_sessions_when_the_first_answer_is_slow(page, board, monkeypatch):
    """The page is shown only after the first answer. An answer slower than a tick of the clock must not stop the asking."""
    from ww.dashboard import live

    running, slow = live.running, [True]

    def late(now):
        if slow.pop() if slow else False:
            time.sleep(2.5)
        return running(now)

    monkeypatch.setattr(live, "running", late)
    board.live.put("alpha-1", name="first")
    go(page, board, "live")
    expect(item(page, "first").locator("[data-live=state]")).to_contain_text("working")
    board.live.put("new-1", name="second")
    expect(item(page, "second").locator("[data-live=state]")).to_contain_text("working")


def test_live_stops_polling_after_navigation(page, board):
    board.live.put("alpha-1", name="first")
    go(page, board, "live")
    expect(item(page, "first")).to_be_visible()
    poll = "**/api/v2/sessions/live"
    with page.expect_response(poll):
        pass  # Ensure the mounted board has already polled once.
    page.locator("#nav").get_by_role("link", name="Tools and skills", exact=True).click()
    expect(page.locator("#main h1")).to_have_text("Tools and skills")
    with pytest.raises(PlaywrightTimeoutError):
        with page.expect_request(poll, timeout=5000):
            pass


def test_the_spec_counts_follow_the_documents(page, board):
    board.live.put("alpha-1", name="first", spec=f"{board.repo}/docs/features/search")
    go(page, board, "live")
    expect(item(page, "first")).to_contain_text("tasks 1/3 1 done")
    expect(item(page, "first")).not_to_contain_text("pages out of date")
    built = board.repo / "docs/book/html/search/impl-plan/search-impl-plan.html"
    os.utime(built, (built.stat().st_atime, built.stat().st_mtime - 3600))
    plan = board.repo / "docs/features/search/impl-plan/search-impl-plan.md"
    plan.write_text(plan.read_text().replace("Status: todo", "Status: done 2026-12-02 (PR #2)"))
    expect(item(page, "first")).to_contain_text("tasks 2/3 2 done")
    expect(item(page, "first")).to_contain_text("pages out of date")


def test_the_live_page_keeps_the_last_states_when_the_server_fails(page, board):
    board.live.put("alpha-1", name="first")
    go(page, board, "live")
    page.route("**/api/v2/sessions/live", lambda r: r.fulfill(status=500, json={}))
    with page.expect_response("**/api/v2/sessions/live"):
        pass
    expect(item(page, "first").locator("[data-live=state]")).to_contain_text("working")
    page.unroute("**/api/v2/sessions/live")
    board.live.put("alpha-1", "idle", name="first")
    expect(item(page, "first").locator("[data-live=state]")).to_contain_text("idle")
    page.errors.clear()


def test_the_live_page_says_why_and_since_when_it_is_old_and_loads_again(page, board):
    """TST-HJ: the server is gone; the last states stay, the page says since when and why, and one press loads it."""
    board.live.put("alpha-1", name="first")
    go(page, board, "live")
    expect(item(page, "first")).to_be_visible()
    old = page.locator(".live-old")
    expect(old).to_be_hidden()
    page.route("**/api/v2/sessions/live", lambda r: r.abort())
    expect(old).to_contain_text(re.compile(r"Not updated since \d\d:\d\d:\d\d\."))
    expect(old).to_contain_text("The dashboard's server does not answer.")
    expect(item(page, "first").locator("[data-live=state]")).to_contain_text("working")
    since = old.inner_text()
    board.live.close("alpha-1")
    page.wait_for_timeout(3500)  # one more try fails; the time is that of the last answer
    assert old.inner_text() == since
    page.unroute("**/api/v2/sessions/live")
    page.get_by_role("button", name="Try again").click()
    expect(old).to_be_hidden()
    expect(item(page, "first").locator("[data-live=state]")).to_contain_text("closed")
    page.errors.clear()


def test_the_live_page_never_takes_a_failure_for_no_session(page, board):
    """TST-HJ: without any answer yet it says so; with an old answer that had none, it says when that was."""
    page.route("**/api/v2/sessions/live", lambda r: r.fulfill(status=500, json={"detail": "database is locked"}))
    go(page, board, "live")
    old = page.locator(".live-old")
    expect(old).to_contain_text("The running sessions could not be loaded.")
    expect(old).to_contain_text("500 database is locked")
    expect(page.get_by_text("No session is running.")).to_be_hidden()
    page.unroute("**/api/v2/sessions/live")
    page.get_by_role("button", name="Try again").click()
    expect(page.get_by_text("No session is running.")).to_be_visible()
    expect(old).to_be_hidden()
    page.route("**/api/v2/sessions/live", lambda r: r.abort())
    expect(old).to_contain_text("No session was running then.")
    expect(page.get_by_text("No session is running.")).to_be_hidden()
    page.errors.clear()


def test_the_view_by_state_holds_the_same_sessions_and_is_kept(page, board):
    board.live.put("a", name="works")
    board.live.put("b", "idle", name="rests")
    board.live.put("c", "waiting", name="waits")
    board.live.put("d", "idle", name="done", ready="pr")
    go(page, board, "live")
    expect(page.locator(".live-item")).to_have_count(4)
    page.get_by_role("button", name="By state").click()
    for _ in range(2):
        for column, name in (("idle", "rests"), ("working", "works"), ("waiting", "waits"), ("ready", "done")):
            expect(page.locator(f"[data-column={column}] .live-item")).to_contain_text(name)
        expect(page.locator(".live-item")).to_have_count(4)
        page.reload()
    expect(page.locator(".live-item")).to_have_count(4)
    board.live.close("b")  # a closed session has no column, and stays ten minutes in the view by project
    expect(page.locator(".live-item")).to_have_count(3)
    page.get_by_role("button", name="By project").click()
    expect(page.locator(".live-project")).to_have_count(1)
    expect(item(page, "rests").locator("[data-live=state]")).to_contain_text("closed")


def test_a_closed_session_leaves_the_live_page_after_ten_minutes(page, board):
    now = int(time.time())
    for name, gone in (("just-gone", 60), ("long-gone", 700)):
        board.live.put(name, "ended", since=now - gone, last=now - gone)
        board.live.close(name)
    go(page, board, "live")
    expect(page.locator(".live-item")).to_have_count(1)
    expect(page.locator(".live-item [data-live=state]")).to_contain_text("closed")


def test_no_running_session_is_said(page, board):
    go(page, board, "live")
    expect(page.get_by_text("No session is running.")).to_be_visible()


# ── Session history ──────────────────────────────────────────────────────────

def test_the_history_lists_sorts_and_opens_sessions(page, board):
    board.live.put("alpha-1", "idle", name="first")
    go(page, board, "sessions", "Session history")
    expect(page.locator(".lead")).to_contain_text("19 sessions match.")
    table = page.locator("#main table").first
    expect(table.locator("tbody > tr:not(.detail)")).to_have_count(19)
    expect(row(table, "Fix the login bug").locator("[data-live=state]")).to_contain_text("idle")
    expect(row(table, "Fix the login bug").locator(".session-name")).to_have_text("Login <b>repair</b>")
    expect(table.locator(".session-name")).to_have_count(1)  # nobody named the others
    page.get_by_role("button", name="Highest cost").click()
    expect(page.locator("#main tbody tr").first).to_contain_text("$1.50")
    page.get_by_role("button", name="Longest").click()
    expect(page.locator("#main tbody tr").first).to_contain_text("1 h 30 m")
    page.get_by_role("button", name="Most tool calls").click()
    expect(page.locator("#main tbody tr").first).to_contain_text("Fix the login bug")
    page.get_by_role("button", name="Most failures").click()
    first = page.locator("#main tbody tr").first
    expect(first).to_contain_text("Fix the login bug")
    first.click()
    page.get_by_role("button", name=re.compile("Full timeline")).click()
    expect(page.locator(".detail").first).to_contain_text("Edit")
    expect(page.locator(".detail tr").filter(has_text="mcp__pages__open").first).to_contain_text("in a subagent")


def test_the_history_reaches_the_oldest_of_many_sessions(page, board, tmp_path):
    """Only the 200 newest came to the page, and a click on a column's head sorted those alone."""
    with sqlite3.connect(tmp_path / "analytics.db") as conn:
        conn.executemany("INSERT INTO sessions (id, ide, project, created_at) VALUES (?, 'claude-code', ?, ?)",
                         [(f"many-{n}", "the-first" if n == 0 else "many", f"2025-01-01T00:{n // 60:02}:{n % 60:02}.000Z")
                          for n in range(229)] + [("many-x", "no-start", "")])
    go(page, board, "sessions", "Session history")
    expect(page.locator(".lead")).to_have_text("249 sessions match.")
    table = page.locator("#main table").first
    line = row(table, "Fix the login bug")
    line.click()
    expect(page.locator(".detail .prompt-list")).to_be_visible()
    page.get_by_role("button", name="Show 50 more of 199").click()
    expect(table.locator("tbody > tr:not(.detail)")).to_have_count(100)
    expect(page.locator(".detail .prompt-list")).to_be_visible()  # the opened session stays open
    table.get_by_role("button", name="Started").click()
    expect(table.locator("tbody > tr").first).to_contain_text("the-first")


def test_a_session_gives_the_command_that_resumes_it(page, board):
    """alpha-1 has a transcript, alpha-2 has none, and OpenCode still holds beta-1, whose folder is gone."""
    opencode = board.home / ".local" / "share" / "opencode" / "opencode.db"
    opencode.parent.mkdir(parents=True)
    with sqlite3.connect(opencode) as conn:
        conn.execute("CREATE TABLE session (id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO session VALUES ('beta-1')")
    place = board.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(board.repo))
    place.mkdir(parents=True)
    (place / "alpha-1.jsonl").write_text("{}\n")
    (place / "old-1.jsonl").write_text("{}\n")
    command = f"cd {board.repo} && claude --resume alpha-1"
    board.live.put("old-1", "idle")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    go(page, board, "sessions", "Session history")
    table = page.locator("#main table").first
    line = row(table, "Fix the login bug")
    line.get_by_role("button", name="Copy resume").click()
    expect(line.get_by_role("button", name="Copied")).to_be_visible()
    assert page.evaluate("navigator.clipboard.readText()") == command
    expect(table.get_by_role("button", name=re.compile("Copy resume|Copied"))).to_have_count(2)  # beta-1 too; old-1 still runs
    line.click()
    expect(page.locator(".detail .resume code")).to_have_text(command)
    line.click()
    page.locator("#main tbody tr:not(.detail)").first.click()  # alpha-2, the newest
    expect(page.locator(".detail .resume").first).to_contain_text("cannot be resumed")
    beta = table.locator("tbody > tr:not(.detail)").filter(has_text="opencode")
    beta.click()
    expect(page.get_by_text("3 prompts you wrote")).to_have_count(2)
    expect(page.locator(".detail .resume")).to_have_count(3)
    expect(page.locator(".detail .resume").last).to_contain_text("opencode -s beta-1 The folder it ran in no longer exists")


def test_the_search_bar_lists_the_sessions_that_hold_the_words(page, board, tmp_path):
    """TST-FY: the columns in the owner's order, the newest find first, and the command to copy."""
    place = board.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(board.repo))
    place.mkdir(parents=True)
    (place / "alpha-1.jsonl").write_text("{}\n")
    with sqlite3.connect(tmp_path / "analytics.db") as conn:
        conn.execute("UPDATE session_summaries SET outcome = 'The login works again.', outcome_at = generated_at WHERE session_id = 'alpha-1'")
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('beta-1', 90, 'assistant', 'login of beta', ?)",
                     ("2026-01-02T03:04:05.000Z",))
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    go(page, board, "sessions", "Session history")
    box = page.get_by_role("searchbox", name="Search the sessions")
    box.fill("LOGIN")
    box.press("Enter")
    expect(page.locator(".lead")).to_have_text("2 sessions hold “LOGIN” in one message, the newest first.")
    table = page.locator("#main table").first
    assert table.locator("th").all_inner_texts() == ["Time", "Name", "Description", "First prompt", "Directory", "Copy"]
    first, second = table.locator("tbody > tr:not(.detail)").all()
    expect(first.locator("td").nth(0)).to_have_text(re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$"))
    expect(first.locator("td").nth(1)).to_have_text("Login <b>repair</b>")
    expect(first.locator("td").nth(2)).to_contain_text("The login works again.")
    expect(first.locator("td").nth(2)).to_contain_text("Fix the [login] bug")
    expect(first.locator("td").nth(3)).to_contain_text("Fix the login bug")
    expect(first.locator("td").nth(4)).to_have_text("/p/alpha")
    expect(second.locator("td").nth(0)).to_contain_text("2026-01-02 03:04:05")
    expect(second.locator("td").nth(2)).to_have_text("[login] of beta")  # no summary: the words found describe it
    expect(second.locator("td").nth(5)).to_contain_text("cannot be resumed")
    first.get_by_role("button", name="Copy resume").click()
    expect(first.get_by_role("button", name="Copied")).to_be_visible()
    assert page.evaluate("navigator.clipboard.readText()") == f"cd {board.repo} && claude --resume alpha-1"
    first.click()
    expect(page.locator(".detail .prompt-list")).to_be_visible()


def test_the_search_keeps_its_words_and_follows_the_filters(page, board):
    """TST-FZ: words on a reload, the filters, a phrase, no find, a sign of a search language, and the way back."""
    go(page, board, "sessions?q=ok", "Session history")
    box = page.get_by_role("searchbox", name="Search the sessions")
    expect(box).to_have_value("ok")
    found = page.locator("#main table tbody > tr:not(.detail)")
    expect(found).to_have_count(2)  # "ok" of beta-1, and "broken" of alpha-1
    page.get_by_label("Project").select_option("oldies")
    expect(page.locator(".lead")).to_have_text("No recorded message holds “ok”.")
    expect(box).to_have_value("ok")
    page.get_by_role("button", name="Clear filters").click()
    expect(found).to_have_count(2)
    for words, said, count in [('"login bug"', "“login bug”", 1), ('"bug login"', "“bug login”", 0), ("bug login", "“bug” and “login”", 1),
                               ("还是失败", "“还是失败”", 1), ("%", "“%”", 0), ("<img", "“<img”", 1)]:
        box.fill(words)
        page.get_by_role("button", name="Search", exact=True).click()
        expect(page.locator(".lead")).to_contain_text(f"1 session holds {said}" if count else f"No recorded message holds {said}")
        expect(found).to_have_count(count)
    assert page.evaluate("window.broken") is None
    page.get_by_role("button", name="Clear search").click()
    expect(page.locator(".lead")).to_have_text("19 sessions match.")


def test_a_search_that_fails_says_why_and_is_tried_again(page, board):
    """TST-HJ"""
    page.route("**/api/v2/sessions/search*", lambda r: r.abort())
    go(page, board, "sessions?q=ok", "Session history")
    expect(page.locator("#main")).to_contain_text("The search did not work.")
    expect(page.locator("#main")).to_contain_text("The dashboard's server does not answer.")
    page.get_by_role("button", name="Try again").click()
    expect(page.get_by_role("button", name="Try again")).to_be_enabled()  # it failed once more, and can be pressed again
    page.unroute("**/api/v2/sessions/search*")
    page.get_by_role("button", name="Try again").click()
    expect(page.locator("#main table tbody > tr:not(.detail)")).to_have_count(2)
    expect(page.get_by_role("searchbox", name="Search the sessions")).to_have_value("ok")
    page.errors.clear()


def test_a_search_finds_what_a_script_ran_and_hides_the_command_of_a_running_session(page, board, tmp_path):
    """TST-GA"""
    place = board.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(board.repo))
    place.mkdir(parents=True)
    (place / "alpha-1.jsonl").write_text("{}\n")
    with sqlite3.connect(tmp_path / "analytics.db") as conn:
        conn.execute("UPDATE sessions SET cwd = '/trials/x' WHERE id = 'beta-1'")
    board.live.put("alpha-1", "idle")
    go(page, board, "sessions?q=ok")
    expect(page.locator("#main table tbody > tr:not(.detail)")).to_have_count(2)
    page.get_by_role("button", name="Only mine").click()
    expect(page.locator("#main table tbody > tr:not(.detail)")).to_have_count(1)
    expect(page.get_by_role("searchbox", name="Search the sessions")).to_have_value("ok")
    go(page, board, "sessions?q=login")
    line = row(page.locator("#main"), "Fix the login bug")
    expect(line.locator("[data-live=state]")).to_contain_text("idle")
    expect(line.get_by_role("button", name="Copy resume")).to_be_hidden()


def test_a_session_gets_a_summary_of_what_it_did(page, board, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr("ww.memory.llm.claude_cli", lambda: None)  # a machine without Claude
    go(page, board, "sessions", "Session history")
    line = page.locator("#main tbody > tr").filter(has_text="alpha").last
    line.click()
    box = page.locator(".outcome")
    expect(box).to_contain_text("No summary yet.")
    box.get_by_role("button", name="Write a summary").click()
    expect(box).to_contain_text("model is not available")  # the reason, and the button works again
    expect(box.get_by_role("button", name="Write a summary")).to_be_enabled()
    page.errors.clear()  # the 503 was asked for

    answer = {"outcome": "Fixed the retry.", "offers": [{"name": "Retry", "question": "Keep it?"}]}
    monkeypatch.setattr("ww.memory.llm.claude_cli", lambda: "/bin/claude")
    monkeypatch.setattr("ww.memory.llm.LLMClient", lambda **_: SimpleNamespace(
        chat=lambda *_a, **_k: SimpleNamespace(content=json.dumps(answer), model="deepseek-test")))
    box.get_by_role("button", name="Write a summary").click()
    expect(box).to_contain_text("Fixed the retry.")
    expect(box.locator(".offer")).to_contain_text("Retry Keep it?")
    expect(box).to_contain_text("deepseek-test")
    expect(box.get_by_role("button", name="Regenerate")).to_be_enabled()
    page.reload()
    expect(page.locator(".outcome-row")).to_have_text("Fixed the retry.")

    page.locator("#main tbody > tr").filter(has_text="Fixed the retry.").click()
    page.get_by_role("button", name="Keep as a skill").click()
    expect(page.locator(".offer")).to_contain_text("Waits for your approval")
    assert not (board.home / ".ww/skills/retry").exists()  # nothing is active yet
    page.locator(".offer").get_by_role("link", name="Evolution page").click()
    expect(page.locator("#main")).to_contain_text("Retry")


def test_a_row_shows_what_the_status_line_shows(page, board):
    folder = board.home / ".ww/analytics/status"
    folder.mkdir(parents=True)

    def status(cost):
        (folder / "alpha-1.json").write_text(json.dumps({"at": int(time.time()), "model": "Opus 5.5", "effort": "high", "cost": cost,
                                                         "tokens": 50_000, "window": 200_000, "added": 12, "removed": 3,
                                                         "elapsed": 2_700_000, "api": 20_000}))

    status(2.5)
    (board.repo / ".git/HEAD").write_text("ref: refs/heads/main\n")
    board.live.put("alpha-1", name="first", tool="Edit", detail="index.py")
    board.live.put("alpha-2", name="second")  # its status line hands nothing over
    go(page, board, "live")
    shown = item(page, "first").locator(".live-status")
    # The status line's items with its signs; the user, the uncommitted change and the last commit are left out.
    expect(item(page, "first").locator(".live-head [data-live=tmux]")).to_have_text("main")  # beside the name
    for text in ("🎯 feature: none", "🔧 tool calls: 37", "🤖 model: Opus 5.5", "🧠 effort: high", "💭 ctx: 25%", "💰 cost: $2.50",
                 "🔄 turns: 4", "⏱️ elapsed: 45m", "⚡ avg_api: 5.0s", "🌿 branch: main", "✏️ claude_change: +12/−3",
                 f"📂 {board.repo}", "🪪 session: first#alpha-1"):
        expect(shown).to_contain_text(text)
    for at, stage in (("effort", "full"), ("elapsed", "mid"), ("avg_api", "mid"), ("cost", "mid"), ("feature", "full")):
        expect(shown.locator(f"[data-live={at}] [data-stage]")).to_have_attribute("data-stage", stage)
    expect(item(page, "second").locator(".live-status [data-live=model]")).to_be_hidden()  # nothing handed over: not shown
    status(2.75)  # it moves with the status line, without a reload
    expect(shown).to_contain_text("$2.75", timeout=10_000)
    for view in ("By project", "By state"):
        page.get_by_role("button", name=view).click()
        nums, doing, group = (item(page, "first").locator(at).bounding_box() for at in (".live-status", "[data-live=doing]", ":scope"))
        assert nums["x"] + nums["width"] < group["x"] + group["width"]
        assert doing["width"] > 50  # the figures do not push out what the session is on
    go(page, board, "sessions", "Session history")
    expect(row(page.locator("#main"), "Fix the login bug").locator("[data-live=cost]")).to_have_text("$2.75")


def test_cards_go_by_name_and_glide_to_a_new_place(page, board):
    """A to Z in every group; a card whose place changes flies there with a trail; context and cost take the status line's colors."""
    folder = board.home / ".ww/analytics/status"
    folder.mkdir(parents=True)
    (folder / "alpha-1.json").write_text(json.dumps({"at": int(time.time()), "cost": 4.2, "tokens": 180_000, "window": 200_000}))
    board.live.put("alpha-1", name="zeta")
    board.live.put("alpha-2", name="Beta")
    go(page, board, "live", "Live")
    names = page.locator(".live-item [data-live=name]")
    expect(names).to_have_text(["Beta", "zeta"])
    expect(item(page, "zeta").locator("[data-live=context] [data-stage]")).to_have_attribute("data-stage", "full")  # 90%: red
    expect(item(page, "zeta").locator(".ctx-rest")).to_have_attribute("style", "width: 10%")
    expect(item(page, "zeta").locator("[data-live=cost] [data-stage]")).to_have_attribute("data-stage", "full")  # above $3
    board.live.put("alpha-1", name="alpha")  # renamed: it now goes first
    expect(names).to_have_text(["alpha", "Beta"], timeout=10_000)
    expect(page.locator(".live-item.is-moving")).not_to_have_count(0)
    expect(page.locator(".live-ghost")).not_to_have_count(0)
    expect(page.locator(".live-ghost")).to_have_count(0, timeout=5_000)  # the trail fades and is taken away


def test_long_values_stay_inside_the_card(page, board):
    """TST-EK: a long folder path, branch and name wrap in a narrow window instead of running past the card."""
    deep = board.repo / ("a-rather-long-folder-name/" * 6).strip("/")
    deep.mkdir(parents=True)
    (board.repo / ".git/HEAD").write_text("ref: refs/heads/feat/74-a-branch-name-that-goes-on-and-on-without-end\n")
    board.live.put("alpha-1", name="a-session-name-that-is-much-too-long-for-one-line-of-a-card", cwd=str(deep))
    page.set_viewport_size({"width": 420, "height": 900})
    go(page, board, "live")
    card = opened(page, "a-session-name")
    expect(card.locator("[data-live=folder]")).to_contain_text("a-rather-long-folder-name")
    page.wait_for_timeout(600)  # the opening has finished
    out = card.evaluate("""(li) => { const edge = li.getBoundingClientRect().right + 0.5;
      return [...li.querySelectorAll('*')].filter((el) => el.getClientRects().length && el.getBoundingClientRect().right > edge)
        .map((el) => el.dataset.live || el.className || el.tagName); }""")
    assert out == []


def test_each_side_of_the_talk_is_a_sunken_box(page, board):
    """TST-EL: a ground of its own and a shadow inside the edge; a side with nothing said has no box."""
    board.live.put("alpha-1", name="first", prompt="add the index", reply="I am adding it.")
    board.live.put("alpha-2", name="second", prompt="only asked")
    go(page, board, "live")
    looks = item(page, "first").evaluate("""(li) => [li, ...li.querySelectorAll('.live-talk > div')].map((el) => {
      const s = getComputedStyle(el);
      return { ground: s.backgroundColor, shadow: s.boxShadow }; })""")
    card, *boxes = looks
    assert len(boxes) == 2
    assert len({part["ground"] for part in looks}) == 3
    for box in boxes:
        assert "inset" in box["shadow"]
    expect(item(page, "second").locator(".live-claude")).to_be_hidden()
    expect(item(page, "second").locator(".live-you")).to_be_visible()


@pytest.mark.parametrize("width", [1600, 420], ids=["wide", "narrow"])
def test_the_two_sides_of_the_talk_are_told_apart(page, board, width):
    """ui TST-N: Claude at the left and the user at the right, each with a bar at that edge, and a line between, whoever spoke last."""
    long = "Add an index to the table of the orders, and say how long the search takes before and after it. " * 4
    board.live.put("alpha-1", name="works", prompt=long, reply=long)
    board.live.put("alpha-2", "idle", name="rests", prompt="add the index", reply="我加好了 index。")
    board.live.put("alpha-3", name="asked", prompt="only asked")
    board.live.put("alpha-4", "idle", name="told", reply="only told")
    page.set_viewport_size({"width": width, "height": 900})
    go(page, board, "live")
    expect(page.locator(".live-item")).to_have_count(4)

    def talk(name):
        return item(page, name).locator(".live-talk").evaluate("""(talk) => {
          const all = talk.getBoundingClientRect(), of = (at) => { const el = talk.querySelector(at), s = getComputedStyle(el), r = el.getBoundingClientRect();
            return { top: r.top, bottom: r.bottom, left: r.left - all.left, right: all.right - r.right, height: r.height, wide: r.width / all.width, type: s.fontStyle,
                     bars: [s.borderLeftWidth, s.borderRightWidth] }; };
          return { you: of('.live-you'), claude: of('.live-claude'), line: of('hr') }; }""")
    for name, order in (("works", ["claude", "line", "you"]), ("rests", ["you", "line", "claude"])):
        parts = talk(name)
        you, claude, line = parts["you"], parts["claude"], parts["line"]
        assert sorted(parts, key=lambda part: parts[part]["top"]) == order
        assert all(parts[above]["bottom"] <= parts[below]["top"] for above, below in zip(order, order[1:])) and line["wide"] == 1 and 0 < line["height"] <= 1
        assert abs(claude["left"]) < 1 and abs(you["right"]) < 1 and claude["wide"] < 0.91 and you["wide"] < 0.91
        assert (you["type"], claude["type"]) == ("italic", "normal")
        assert you["bars"] == ["0px", "3px"] and claude["bars"] == ["3px", "0px"]
    for name, silent in (("asked", ".live-claude"), ("told", ".live-you")):
        expect(item(page, name).locator(silent)).to_be_hidden()
        expect(item(page, name).locator(".live-talk hr")).to_be_hidden()


def test_a_folded_card_shows_where_to_go_next(page, board):
    """TST-EM: folded, the card keeps the state, the name, the tmux place, the talk, what it does and status line 1."""
    board.live.put("alpha-1", name="build search", prompt="add the index", reply="I am adding it.",
                   tool="Edit", detail="index.py", spec=f"{board.repo}/docs/features/search")
    go(page, board, "live")
    card = item(page, "build search")
    for at in ("[data-live=state]", "[data-live=name]", ".live-head [data-live=tmux]", ".live-you", ".live-claude",
               "[data-live=doing]", "[data-live=prompts]", "[data-live=tool_count]"):
        expect(card.locator(at).first).to_be_in_viewport()
    first = card.locator(".live-status > .sl-line")  # model, effort, context, cost, turns, tool calls: never folded
    expect(first.locator("[data-live]")).to_have_count(6)
    assert [x.get_attribute("data-live") for x in first.locator("[data-live]").all()] == [
        "model", "effort", "context", "cost", "prompts", "tool_count"]
    expect(card.locator("[data-live=state]")).to_contain_text(re.compile(r"\d+[smh]"))  # how long in the state
    for at in (".live-spec", "[data-live=folder]", "[data-live=branch]", "[data-live=start]"):
        assert card.locator(at).evaluate("(el) => el.closest('.live-more').getBoundingClientRect().height") == 0


def test_a_card_says_things_in_one_order(page, board):
    """ui TST-K: the terminal's tab, the project, the session, what was said last, and then the status items."""
    board.live.put("alpha-1", name="build search", prompt="add the index", reply="I am adding it.", tab="my tab", tool="Edit", detail="index.py")
    go(page, board, "live")
    for view in ("By project", "By state"):
        page.get_by_role("button", name=view).click()
        card = item(page, "build search")
        expect(card.locator("[data-live=tab]")).to_have_text("my tab")
        tops = [card.locator(at).first.bounding_box()["y"] for at in ("[data-live=tab]", "[data-live=place]", "[data-live=name]", ".live-talk", "[data-live=doing]", "[data-live=prompts]")]
        assert tops == sorted(tops) and len(set(tops)) == len(tops), view
        assert card.locator("[data-live=state]").bounding_box()["y"] < tops[1]  # beside the tab


def test_a_card_opens_by_pointer_keyboard_and_touch(page, board, chromium):
    """TST-EN: rest and leave, a pointer that passes, the disclosure button with Enter, Space and Escape, and taps."""
    board.live.put("alpha-1", name="first", spec=f"{board.repo}/docs/features/search")
    board.live.put("alpha-2", name="second")
    go(page, board, "live")
    card, toggle = item(page, "first"), item(page, "first").locator(".live-toggle")
    box = toggle.bounding_box()
    page.mouse.move(box["x"] + 5, box["y"] + 5)
    page.mouse.move(1590, 990)  # passes within the rest
    page.wait_for_timeout(500)
    expect(toggle).to_have_attribute("aria-expanded", "false")
    toggle.hover()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(card.locator("a.tile").first).to_be_visible()
    page.mouse.move(1590, 990)
    expect(toggle).to_have_attribute("aria-expanded", "false")

    toggle.focus()
    page.keyboard.press("Tab")  # the files of a folded card are not reached
    assert not page.evaluate("document.activeElement.closest('.live-more')")
    toggle.focus()
    page.keyboard.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Tab")
    assert page.evaluate("!!document.activeElement.closest('.live-more')")
    page.keyboard.press("Escape")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()
    page.keyboard.press("Space")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Space")
    expect(toggle).to_have_attribute("aria-expanded", "false")

    context = chromium.new_context(viewport={"width": 800, "height": 1000}, has_touch=True, is_mobile=True)
    phone = context.new_page()
    try:
        go(phone, board, "live")
        card = item(phone, "first")
        card.locator("[data-live=doing]").tap()
        expect(card.locator(".live-toggle")).to_have_attribute("aria-expanded", "true")
        card.locator("[data-live=doing]").tap()  # a second tap folds it
        expect(card.locator(".live-toggle")).to_have_attribute("aria-expanded", "false")
        card.locator("[data-live=doing]").tap()
        phone.locator("#main h1").tap()  # a tap elsewhere folds it
        expect(card.locator(".live-toggle")).to_have_attribute("aria-expanded", "false")
        card.locator("[data-live=doing]").tap()
        card.locator("a.tile").first.tap()  # a link of an open card is followed, into the side panel
        expect(phone.locator(".file-panel")).to_have_class(re.compile("is-open"))
        expect(card.locator(".live-toggle")).to_have_attribute("aria-expanded", "true")
    finally:
        context.close()


def test_with_reduced_motion_a_card_opens_at_once(page, board):
    """TST-EO: no growing and no glide when the system asks for fewer movements."""
    page.emulate_media(reduced_motion="reduce")
    board.live.put("alpha-1", name="zeta")
    board.live.put("alpha-2", name="Beta")
    go(page, board, "live")
    card = opened(page, "zeta")
    assert card.locator(".live-more").first.evaluate("(el) => getComputedStyle(el).transitionDuration") == "0s"
    page.mouse.move(1590, 990)
    board.live.put("alpha-1", name="alpha")
    expect(page.locator(".live-item [data-live=name]")).to_have_text(["alpha", "Beta"], timeout=10_000)
    expect(page.locator(".live-item.is-moving, .live-ghost")).to_have_count(0)


def test_an_open_card_holds_its_place(page, board):
    """TST-ER: renamed while open, the card stays where it is; once left, it glides to its new place."""
    board.live.put("alpha-1", name="zeta")
    board.live.put("alpha-2", name="Beta")
    go(page, board, "live")
    opened(page, "zeta")
    board.live.put("alpha-1", name="alpha")
    names = page.locator(".live-item [data-live=name]")
    expect(names).to_have_text(["Beta", "alpha"], timeout=10_000)  # the new name, in the old place
    page.wait_for_timeout(4_000)  # a whole round of the page: still held
    expect(names).to_have_text(["Beta", "alpha"])
    page.mouse.move(1590, 990)
    expect(names).to_have_text(["alpha", "Beta"], timeout=5_000)
    expect(page.locator(".live-item.is-moving")).not_to_have_count(0)


def test_a_project_holds_a_group_for_each_checkout(page, board):
    """walter-worker-swarm DSGN-L: by project, the cards stand under their checkout: its folder, its branch, a count."""
    root = board.home / "project"
    for folder, branch in (("shop", "master"), ("shop-worktrees/shop-fix", "fix/9-cart")):
        (root / folder / ".git").mkdir(parents=True)
        (root / folder / ".git/HEAD").write_text(f"ref: refs/heads/{branch}\n")
    (root / "shop/src").mkdir()
    board.live.put("new-1", name="main one", cwd=str(root / "shop"))
    board.live.put("new-2", "idle", name="main two", cwd=str(root / "shop/src"))  # a folder inside it: the same checkout
    board.live.put("new-3", name="fixer", cwd=str(root / "shop-worktrees/shop-fix"))
    go(page, board, "live", "Live")
    expect(page.locator(".live-project")).to_have_count(1)
    expect(page.locator(".live-project > h3")).to_have_text("shop 2 working · 1 idle")
    checkouts = page.locator(".live-project .live-checkout")
    expect(checkouts.locator("h4")).to_have_text(["shop master 2", "shop-fix fix/9-cart 1"])
    expect(checkouts.nth(0).locator("[data-live=name]")).to_have_text(["main one", "main two"])
    expect(checkouts.nth(1).locator("[data-live=name]")).to_have_text(["fixer"])
    expect(checkouts.nth(1).locator(".live-folder")).to_have_attribute("title", str(root / "shop-worktrees/shop-fix"))
    expect(page).to_have_title("Live · walter-worker")  # nobody waits
    page.get_by_role("button", name="By state").click()  # a column has no checkouts
    expect(page.locator(".live-item")).to_have_count(3)
    expect(page.locator(".live-checkout")).to_have_count(0)


def test_a_team_stands_together_and_the_tab_counts_who_waits(page, board):
    """DSGN-L: the lead first and its teammates under it, each with its mark and its task; the tab counts who waits."""
    lead, one, two = "aaaa1111-lead", "bbbb2222-one", "cccc3333-two"
    team = "session-aaaa1111"
    conn = sqlite3.connect(board.database)
    conn.executemany(
        "INSERT INTO sessions (id, ide, project, cwd, model, created_at, team, agent_name, lead_session) "
        "VALUES (?, 'claude-code', 'shop', '/p/shop', 'claude-x', '2026-12-25T10:00:00.000Z', ?, ?, ?)",
        [(lead, None, None, None), (one, team, "impl-1", lead), (two, team, "impl-2", lead)])
    conn.commit()
    conn.close()
    tasks = board.home / ".claude" / "tasks" / team
    tasks.mkdir(parents=True)
    (tasks / "1.json").write_text(json.dumps({"id": "1", "subject": "impl-1: write <b>the</b> roster", "status": "in_progress",
                                              "blocks": [], "blockedBy": [], "metadata": {"owner": "impl-1"}}))
    board.live.put(lead, name="zulu")
    board.live.put(one, name="mate b")
    board.live.put(two, name="mate a")
    board.live.put("solo-1", name="aardvark")
    go(page, board, "live", "Live")
    names = page.locator(".live-checkout [data-live=name]")
    expect(names).to_have_text(["aardvark", "zulu", "mate a", "mate b"])  # A to Z, the team where its first card goes
    expect(item(page, "zulu").locator("[data-live=team]")).to_have_text("lead · 2 teammates")
    expect(item(page, "mate b").locator("[data-live=team]")).to_have_text("teammate impl-1 of zulu")
    expect(item(page, "mate b").locator(".live-task")).to_have_text("task: impl-1: write <b>the</b> roster")
    expect(item(page, "mate a").locator(".live-task")).to_be_hidden()  # it has taken no task
    expect(item(page, "aardvark").locator("[data-live=team]")).to_be_hidden()  # in no team: no mark
    expect(page.locator(".live-item.is-teammate")).to_have_count(2)
    expect(page).to_have_title("Live · walter-worker")
    now = int(time.time())
    board.live.put(one, "waiting", name="mate b", since=now - 120)
    expect(page).to_have_title("(1) Live · walter-worker", timeout=10_000)
    board.live.put("solo-1", "waiting", name="aardvark", since=now - 900)
    expect(page).to_have_title("(2) Live · walter-worker", timeout=10_000)
    expect(names).to_have_text(["aardvark", "zulu", "mate a", "mate b"])  # a card that waits stays where it was (ARD-CT)
    board.live.close(two)
    expect(item(page, "zulu").locator("[data-live=team]")).to_have_text("lead · 1 teammate")
    page.locator("#nav").get_by_role("link", name="Overview", exact=True).click()
    expect(page).to_have_title("Overview · walter-worker")  # the count stays on the Live page
    page.wait_for_timeout(1_500)
    expect(page).to_have_title("Overview · walter-worker")


def test_a_session_above_the_checkouts_stands_under_its_project_before_them(page, board, monkeypatch):
    """DSGN-L: a session in a project's folder of checkouts leads nothing and has no mark; its folder comes first, whatever its name."""
    box = board.home / "project" / "shop-worktrees"
    for folder in ("shop", "a-fix"):  # by name, both would stand before shop-worktrees
        (box / folder / ".git").mkdir(parents=True)
    catalog = board.home / ".ww" / "project.yaml"
    monkeypatch.setattr("ww.config.PROJECT_CATALOG_PATH", catalog)  # fixed at import
    catalog.write_text(f"projects:\n- name: shop\n  local_path: {box}/shop\n")
    board.live.put("new-1", name="main one", cwd=str(box / "shop"))
    board.live.put("new-2", name="fixer", cwd=str(box / "a-fix"))
    board.live.put("new-3", name="zulu", cwd=str(box))
    go(page, board, "live", "Live")
    expect(page.locator(".live-project")).to_have_count(1)
    expect(page.locator(".live-checkout .live-folder")).to_have_text(["shop-worktrees", "a-fix", "shop"])
    expect(page.locator(".live-checkout [data-live=name]")).to_have_text(["zulu", "fixer", "main one"])
    expect(item(page, "zulu").locator("[data-live=team]")).to_be_hidden()
    expect(item(page, "main one").locator("[data-live=team]")).to_be_hidden()


def test_a_tile_says_the_state_of_its_document(page, board):
    """DSGN-L: the state a document gives itself at its top stands on its tile; one that says nothing has none."""
    spec = board.repo / "docs/features/search"
    for kind, state in (("prd", "final"), ("design", "draft")):
        path = spec / kind / f"search-{kind}.md"
        path.write_text(f"---\nfeature: search\nstate: {state}\n---\n\n" + path.read_text())
    board.live.put("alpha-1", name="first", spec=str(spec))
    go(page, board, "live")
    tiles = opened(page, "first").locator(".live-spec .tiles-five .tile")
    expect(tiles.locator(".tile-state")).to_have_text(["final", "draft"])
    expect(tiles.nth(0)).to_have_text("PRD 6 final")
    expect(tiles.nth(0).locator(".tile-state")).to_have_css("color", tiles.nth(3).locator(".tile-name").evaluate(
        "(el) => getComputedStyle(el).color"))  # final: the green of the tests
    expect(tiles.nth(2).locator(".tile-state")).to_have_count(0)


def test_the_board_sets_what_a_script_ran_apart(page, board):
    """Scripts start many short sessions; among them the user's own are hard to find."""
    place = board.home / ".claude" / "projects" / "-p-alpha"
    place.mkdir(parents=True)
    for sid, entry in (("alpha-1", "cli"), ("alpha-2", "sdk-cli")):
        (place / f"{sid}.jsonl").write_text(json.dumps({"entrypoint": entry}, separators=(",", ":")) + "\n")
        board.live.put(sid, prompts=0)
    go(page, board, "live", "Live")
    expect(page.locator(".live-item")).to_have_count(1)
    expect(page.locator(".live-item")).to_contain_text("alpha-1")
    aside = page.locator(".live-scripts")
    expect(aside).to_contain_text("1 run by a script")
    aside.get_by_role("button", name="Show").click()
    expect(page.locator(".live-item")).to_have_count(2)
    page.get_by_role("button", name="By state").click()
    expect(page.locator(".live-item")).to_have_count(2)
    aside.get_by_role("button", name="Hide").click()
    expect(page.locator(".live-item")).to_have_count(1)
    expect(page.get_by_role("button", name="Only mine")).to_have_count(0)  # the board is no figure


#: Each page with figures: what it says with the trial beta-1, and with "Only mine".
WITH_AND_WITHOUT = [("Overview", "19 sessions, 6 prompts, 55 tool calls", "18 sessions, 3 prompts, 53 tool calls"),
                    ("Session history", "19 sessions match.", "18 sessions match."),
                    ("Memory", "1 lookups in 1 of 19 sessions.", "0 lookups in 0 of 18 sessions."),
                    ("Tools and skills", "6 built-in tools, 49 calls", "4 built-in tools, 47 calls"),
                    ("Files", "3 files touched", "2 files touched"),
                    ("Projects", "3 projects have recorded sessions.", "2 projects have recorded sessions."),
                    ("Data health", "52 of 55", "50 of 53"),
                    ("Insights", "6 prompts", "3 prompts"),
                    ("Evolution", "5.3%", "0%")]


def test_every_page_counts_what_a_script_ran_and_only_mine_leaves_it_out(page, board):
    """TST-HH: one switch for all pages, off at first, kept in the address and on the way to another page."""
    with sqlite3.connect(board.database) as conn:
        conn.execute("UPDATE sessions SET cwd = '/trials/x' WHERE id = 'beta-1'")
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('beta-1', 90, 'user', "
                     "'<command-message>tidy-imports</command-message>\n<command-name>/tidy-imports</command-name>', '2026-01-01T00:00:00.000Z')")
    main, only, left = page.locator("#main"), page.get_by_role("button", name="Only mine"), page.locator("#filters")

    def every_page(at, pressed):
        for label, *says in WITH_AND_WITHOUT:
            page.locator("#nav").get_by_role("link", name=label, exact=True).click()
            expect(page.locator("#nav [aria-current=page]")).to_have_text(label)
            expect(main).to_contain_text(says[at])
            expect(only).to_have_attribute("aria-pressed", pressed)
            expect(left.get_by_text("Leaves out 1 session run by a script or in a temporary folder.")).to_have_count(at)

    go(page, board)
    every_page(0, "false")
    only.click()
    every_page(1, "true")
    assert "mine=true" in page.url
    page.reload()
    expect(main).to_contain_text("0%")
    expect(only).to_have_attribute("aria-pressed", "true")

    go(page, board, "?project=alpha&mine=true", re.compile("^2 sessions"))
    expect(left).to_contain_text("Leaves out 0 sessions")  # none of them is of this project
    page.get_by_label("Project", exact=True).select_option("")
    expect(left).to_contain_text("Leaves out 1 session ")
    page.get_by_role("button", name="Clear filters").click()
    expect(page.locator("#main h1")).to_have_text(re.compile("^19 sessions"))
    assert "mine" not in page.url


def test_the_command_is_copied_without_a_clipboard_object(page, board):
    """Over plain HTTP from another machine the browser gives the page no clipboard."""
    place = board.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(board.repo))
    place.mkdir(parents=True)
    (place / "alpha-1.jsonl").write_text("{}\n")
    page.add_init_script("Object.defineProperty(navigator, 'clipboard', { value: undefined });"
                         "document.addEventListener('copy', () => { window.copied = String(document.activeElement.value); });")
    go(page, board, "sessions", "Session history")
    page.get_by_role("button", name="Copy resume").click()
    expect(page.get_by_role("button", name="Copied")).to_be_visible()
    assert page.evaluate("window.copied") == f"cd {board.repo} && claude --resume alpha-1"


def test_a_column_keeps_the_width_it_is_dragged_to(page, board):
    go(page, board, "sessions")
    head = page.locator("#main th").filter(has_text="Project")
    expect(page.get_by_label("Project")).to_be_visible()  # the filters come last and move the table down
    before, grip = head.bounding_box()["width"], head.locator(".col-grip")
    box = grip.bounding_box()
    page.mouse.move(box["x"] + 2, box["y"] + 5)
    page.mouse.down()
    page.mouse.move(box["x"] + 82, box["y"] + 5, steps=4)
    page.mouse.up()
    assert head.bounding_box()["width"] == pytest.approx(before + 80, abs=4)
    page.reload()
    expect(head).to_be_visible()
    assert head.bounding_box()["width"] == pytest.approx(before + 80, abs=4)
    grip.dblclick()
    assert head.bounding_box()["width"] == pytest.approx(before, abs=4)


# ── Tools and skills ─────────────────────────────────────────────────────────

def test_skills_come_first_then_mcp_then_tools(page, board):
    go(page, board, "tools", "Tools and skills")
    assert page.locator("#main h2").all_inner_texts() == ["Skills", "Which skill comes first", "MCP", "Tools"]
    skills = section(page, "skills")
    assert cells(row(skills, "brainstorming"))[1:5] == ["16", "0", "16", "16"]
    assert cells(row(skills, "feature"))[1:5] == ["3", "1", "2", "1"]  # typed once and loaded twice, in one session
    servers = section(page, "mcp").locator(".disc-btn")
    assert "github" in servers.nth(0).inner_text() and "4 calls" in servers.nth(0).inner_text()
    servers.nth(0).click()
    expect(section(page, "mcp").locator("tbody")).to_contain_text("get_issue")
    edit = row(section(page, "tools"), "Edit")
    assert cells(edit)[1:4] == ["25", "1", "20%"]
    edit.click()
    expect(section(page, "tools")).to_contain_text("Why it fails")
    expect(section(page, "tools")).to_contain_text("Could not find oldString")


def boxes(scope):
    """The boxes of a drawn graph: name, how far right each stands, and the small line under the name."""
    return {box.get_attribute("data-name"): (float(box.locator("rect").get_attribute("x")), box.locator("text").all_text_contents())
            for box in scope.locator("g.flow-node").all()}


def test_the_skill_order_file_is_drawn_first_skill_on_the_left(page, board):
    """PRD 2026-12-23 P2-4: the skill dependency graph, read from skills.rules_file."""
    go(page, board, "tools", "Tools and skills")
    order = section(page, "which-skill-comes-first")
    expect(order).to_contain_text("No skill-order file is set")
    assert order.locator("svg").count() == 0

    rules = board.home / "skill-order.yaml"
    rules.write_text("rules:\n  feature: [brainstorming]\n  team:ship:\n    requires: [feature, review]\n")
    from ww.settings import user_file

    settings = user_file()
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"skills": {"rules_file": str(rules)}}))
    page.reload()
    expect(order.locator("svg.flow")).to_be_visible()
    expect(order).to_contain_text(str(rules))
    drawn = boxes(order)
    assert set(drawn) == {"brainstorming", "feature", "ship", "review"}
    assert drawn["brainstorming"][0] < drawn["feature"][0] < drawn["ship"][0], "what runs first stands to the left"
    assert drawn["review"][0] == drawn["brainstorming"][0], "it needs nothing, so it starts a row of its own"
    assert drawn["brainstorming"][1] == ["brainstorming", "16 uses"] and drawn["feature"][1] == ["feature", "3 uses"]
    assert drawn["review"][1] == ["review"], "never used: no figure, not a zero"
    assert order.locator("path.flow-edge").count() == 3
    assert "brainstorming comes before feature" in order.locator("svg.flow").get_attribute("aria-label")

    rules.write_text("rules:\n  a: [b]\n  b: [a]\n  c: [b]\n")  # two skills that need each other: drawn, and the page does not hang
    page.reload()
    expect(order.locator("g.flow-node")).to_have_count(3)
    assert order.locator("path.flow-edge").count() == 3
    assert order.locator("path.flow-edge.is-back").count() == 1
    assert order.locator("path.flow-edge.is-back").evaluate("(e) => getComputedStyle(e).stroke") != "none"
    expect(order).to_contain_text("These wait for each other")

    # A circle with more behind it: it starts at the left edge, and what needs it still stands to its right.
    rules.write_text("a: [b]\nb: [a]\nc: [b]\nd: [c]\nn0: [m0]\nn1: [m1]\nn2: [m2]\nself: [self]\nword: a\n")
    page.reload()
    expect(order.locator("g.flow-node")).to_have_count(10)
    x = {name: left for name, (left, _) in boxes(order).items()}
    assert x["b"] == x["m0"] and x["b"] < x["c"] < x["d"] and x["b"] < x["a"]
    expect(order).to_contain_text("These wait for themselves, so they run only when you type them: self.")
    expect(order).to_contain_text("The rule of these is not a list of skills, so it is not used: word.")

    rules.write_text("rules: [broken\n")
    page.reload()
    expect(order).to_contain_text("The skill-order file is not used: the file cannot be parsed")
    assert order.locator("svg").count() == 0


def test_an_arrow_to_the_next_column_does_not_cross_a_wider_box(page, board):
    """The boxes of a column are equally wide; an arrow from a short one ran over the text of a long one."""
    rules = board.home / "skill-order.yaml"
    rules.write_text("zeta: [ab, a-rather-long-skill-name, cd]\nyy: [ab]\nxx: [cd]\nww: [ab]\n")
    from ww.settings import user_file

    settings = user_file()
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"skills": {"rules_file": str(rules)}}))
    go(page, board, "tools", "Tools and skills")
    expect(section(page, "which-skill-comes-first").locator("path.flow-edge")).to_have_count(6)
    crossed = page.evaluate("""() => {
      const svg = document.querySelector("#sec-which-skill-comes-first svg.flow");
      const box = svg.querySelector('g.flow-node[data-name="a-rather-long-skill-name"] rect').getBBox();
      const inside = (p) => p.x > box.x + 1 && p.x < box.x + box.width - 1 && p.y > box.y + 1 && p.y < box.y + box.height - 1;
      return [...svg.querySelectorAll("path.flow-edge")].filter((path) => {
        const length = path.getTotalLength();
        return Array.from({ length: 60 }, (_, i) => path.getPointAtLength((length * i) / 59)).some(inside);
      }).length;
    }""")
    assert crossed == 0


@pytest.mark.parametrize("route, page_name, title, part, rest", [
    ("usage", "", "19 sessions, 6 prompts, 55 tool calls", "use-by-period", "latest-sessions"),
    ("projects/graph", "projects", "Projects", "how-the-projects-depend-on-each-other", None),
    ("skills/order", "tools", "Tools and skills", "which-skill-comes-first", "skills"),
])
def test_a_part_that_fails_does_not_take_its_page_down(page, board, route, page_name, title, part, rest):
    page.route(f"**/api/v2/{route}*", lambda r: r.fulfill(status=500, body="broken"))
    go(page, board, page_name, title)
    expect(section(page, part)).to_contain_text("This part could not load")
    assert page.locator("#main tbody tr").count() > 0
    if rest:
        expect(section(page, rest).locator("tbody tr").first).to_be_visible()
    assert page.errors and all("500" in e for e in page.errors)
    page.errors.clear()


def test_a_catalog_that_cannot_be_read_is_not_called_empty(page, board, tmp_path):
    from ww import config

    path = config.PROJECT_CATALOG_PATH
    assert path.is_relative_to(tmp_path), "never the user's own catalog"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("projects: [\n")
    go(page, board, "projects", "Projects")
    graph = section(page, "how-the-projects-depend-on-each-other")
    expect(graph).to_contain_text("the project catalog cannot be read")
    expect(graph).not_to_contain_text("No project in the catalog")

    path.write_text("projects:\n- name: alpha\n  local_path: /p/alpha\n  upstream: [beta]\n")
    page.reload()
    expect(graph).to_contain_text("left out: alpha")
    expect(graph).not_to_contain_text("No project in the catalog")


def test_the_projects_are_drawn_upstream_on_the_left(page, board):
    """PRD 2026-12-23 P2-4: the project constellation, read from the project catalog."""
    from ww import config
    from ww.models import ProjectCatalog, ProjectEntry

    go(page, board, "projects", "Projects")
    graph = section(page, "how-the-projects-depend-on-each-other")
    expect(graph).to_contain_text("No project in the catalog names an upstream or a downstream project")

    config.save_project_catalog(ProjectCatalog(projects=[
        ProjectEntry(name="alpha", local_path="/p/alpha", upstream=[{"name": "beta"}]),
        ProjectEntry(name="beta", local_path="/p/beta", team="payments", upstream=[{"name": "ledger"}]),
        ProjectEntry(name="gamma", local_path="/p/gamma", team="growth", upstream=[{"name": "alpha"}]),
        ProjectEntry(name="solo", local_path="/p/solo")]))
    page.reload()
    expect(graph.locator("svg.flow")).to_be_visible()
    drawn = boxes(graph)
    assert set(drawn) == {"alpha", "beta", "gamma", "ledger"}
    assert drawn["ledger"][0] < drawn["beta"][0] < drawn["alpha"][0] < drawn["gamma"][0]
    assert drawn["alpha"][1] == ["alpha", "2 sessions"] and drawn["beta"][1] == ["beta", "1 session"]
    assert drawn["gamma"][1] == ["gamma", "growth"], "no session on record: its team stands there"
    assert drawn["ledger"][1] == ["ledger", "not in the catalog"]
    assert "is-dim" in graph.locator('g.flow-node[data-name="ledger"]').get_attribute("class")
    assert graph.locator("path.flow-edge").count() == 3
    expect(graph).to_contain_text("With no upstream or downstream recorded: solo.")


def test_an_arrow_that_passes_a_column_runs_between_the_rows(page, board):
    """ledger is upstream of both beta and alpha: the arrow to alpha went behind the box of beta and could not be seen."""
    from ww import config
    from ww.models import ProjectCatalog, ProjectEntry

    config.save_project_catalog(ProjectCatalog(projects=[
        ProjectEntry(name="alpha", local_path="/p/alpha", upstream=[{"name": "beta"}, {"name": "ledger"}]),
        ProjectEntry(name="beta", local_path="/p/beta", upstream=[{"name": "ledger"}])]))
    go(page, board, "projects", "Projects")
    graph = section(page, "how-the-projects-depend-on-each-other")
    expect(graph.locator("path.flow-edge")).to_have_count(3)
    hidden = page.evaluate("""() => {
      const svg = document.querySelector("#sec-how-the-projects-depend-on-each-other svg.flow");
      const box = svg.querySelector('g.flow-node[data-name="beta"] rect').getBBox();
      const inside = (p) => p.x > box.x + 1 && p.x < box.x + box.width - 1 && p.y > box.y + 1 && p.y < box.y + box.height - 1;
      return [...svg.querySelectorAll("path.flow-edge")].map((path) => {
        const length = path.getTotalLength();
        return Array.from({ length: 60 }, (_, i) => path.getPointAtLength((length * i) / 59)).some(inside);
      });
    }""")
    assert hidden == [False, False, False], "no arrow runs through the box of a project it does not belong to"


def test_today_the_week_and_the_month_stand_side_by_side(page, board):
    """PRD 2026-12-23 P2-4: usage counts for today, 7 days, 30 days and all time."""
    go(page, board, title="19 sessions, 6 prompts, 55 tool calls")
    usage = section(page, "use-by-period")
    assert [cells(line) for line in usage.locator("tbody tr").all()] == [
        ["Today", "0", "0", "0", "0", "0"],
        ["7 days", "2", "3", "37", "3", "6"],   # alpha-1 and alpha-2
        ["30 days", "2", "3", "37", "3", "6"],  # beta-1 is 40 days old
        ["All time", "19", "6", "55", "19", "6"]]
    conn = sqlite3.connect(board.database)
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('beta-1', 99, 'user', 'back again', ?)",
                 (time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),))
    conn.commit()
    conn.close()
    page.reload()
    expect(row(usage, "Today")).to_contain_text("1")
    assert cells(row(usage, "Today")) == ["Today", "1", "1", "0", "0", "0"], "a session begun 40 days ago counts today"
    page.goto(f"{board.url}/dashboard/#/?days=7")
    expect(page.locator("#main h1")).to_contain_text("2 sessions")
    assert cells(row(usage, "All time")) == ["All time", "19", "7", "55", "19", "6"], "the time range does not change the table"


def test_a_figure_and_the_next_column_never_read_as_one(page, board):
    """16 sessions, last used 5 months ago, was read as "165 mo ago": nothing stood between the two."""
    go(page, board, "tools")
    gap = row(section(page, "skills"), "brainstorming").evaluate("""(tr) => {
      const box = (td) => { const r = document.createRange(); r.selectNodeContents(td); return r.getBoundingClientRect(); };
      return box(tr.cells[5]).left - box(tr.cells[4]).right;
    }""")
    expect(row(section(page, "skills"), "brainstorming").locator("td").nth(5)).to_have_text("5 mo ago")  # the wave follows it
    assert gap >= 12


@pytest.mark.parametrize("path", ["", "sessions", "sessions?q=o", "memory", "tools", "projects", "health", "insights", "evolution"])
def test_no_two_columns_touch(page, board, path):
    go(page, board, path)
    page.wait_for_load_state("networkidle")
    touching = page.evaluate("""() => [...document.querySelectorAll("#main tbody tr:not(.detail)")].flatMap((tr) => {
      const box = (td) => { const r = document.createRange(); r.selectNodeContents(td); return r.getBoundingClientRect(); };
      return [...tr.cells].slice(1).filter((td, i) => td.innerText.trim() && tr.cells[i].innerText.trim()
        && box(td).left - box(tr.cells[i]).right < 6).map((td) => tr.innerText.replace(/\\s+/g, " "));
    })""")
    assert touching == []


# ── Files, projects, data health ─────────────────────────────────────────────

def test_the_file_tree_opens_down_to_a_file(page, board):
    go(page, board, "files", "Files")
    expect(page.locator(".lead")).to_have_text("3 files touched: 2 reads and 2 edits.")
    page.locator(".tree .disc-btn").filter(has_text="alpha").click()
    page.locator(".tree .disc-btn").filter(has_text="src/").click()
    expect(page.locator(".tree .leaf").filter(has_text="x.py")).to_contain_text("2 edits")


def test_the_checkouts_of_a_project_stand_in_one_group(page, board):
    """A session no import has seen yet is named by its folder; the folder of checkouts is not a project."""
    root = board.home / "project"
    for sid, folder in (("new-1", "shop"), ("new-2", "shop-worktrees/shop-fix"), ("new-3", "shop-worktrees")):
        (root / folder).mkdir(parents=True, exist_ok=True)
        board.live.put(sid, cwd=str(root / folder))
    go(page, board, "live", "Live")
    expect(page.locator(".live-project h3")).to_have_count(1)
    expect(page.locator(".live-project h3")).to_contain_text("shop")
    expect(page.locator(".live-item")).to_have_count(3)


def test_each_checkout_of_a_project_keeps_its_folder_in_the_file_tree(page, board):
    """Two checkouts hold the same file; neither may take the place of the other."""
    rows = [{"path": f"/h/project/shop-worktrees/{checkout}/src/x.py", "project": "shop", "reads": n, "writes": 0, "sessions": 1,
             "last_touched": "2026-12-01T00:00:00.000Z"} for n, checkout in ((1, "shop"), (2, "fix-cart"))]
    page.route("**/api/v2/files*", lambda r: r.fulfill(json={"totals": {"files": 2, "reads": 3, "writes": 0}, "rows": rows}))
    go(page, board, "files", "Files")
    expect(page.locator(".tree .disc-btn")).to_have_count(1)
    page.locator(".tree .disc-btn").filter(has_text="shop").click()
    for checkout, reads in (("shop/src", 1), ("fix-cart/src", 2)):
        page.locator(".tree .disc-btn").filter(has_text=checkout).click()
        expect(page.locator(".tree .leaf").filter(has_text=f"{reads} read")).to_have_count(1)


def test_a_folder_an_agent_listed_still_opens(page, board):
    """Reading the project's own folder made the whole project one closed line."""
    from ww.dashboard import queries_v2
    conn = queries_v2.get_db()
    conn.executemany("INSERT INTO file_ops (session_id, call_id, op, path, project, seq, ts) VALUES ('alpha-1', ?, 'read', ?, 'alpha', 9, '')",
                     [("dir-1", "/p/alpha"), ("dir-2", "/p/alpha/src")])
    conn.commit()
    conn.close()
    go(page, board, "files", "Files")
    page.locator(".tree .disc-btn").filter(has_text="alpha").click()
    page.locator(".tree .disc-btn").filter(has_text="src/").click()
    expect(page.locator(".tree .leaf").filter(has_text="x.py")).to_contain_text("2 edits")


def test_installed_skills_nobody_used_are_named(page, board):
    for name, file in (("spare", "SKILL.md"), ("feature", "SKILL.md"), ("not-a-skill", "notes.md")):
        folder = board.home / ".claude" / "skills" / name
        folder.mkdir(parents=True)
        (folder / file).write_text("x")
    go(page, board, "tools")
    expect(section(page, "skills")).to_contain_text("1 installed skills were never used, in any session on record: spare.")


def test_a_project_opens_its_sessions_and_filters_every_page(page, board):
    go(page, board, "projects", "Projects")
    line = row(page.locator("#main"), "oldies")
    assert cells(line)[1] == "16"
    row(page.locator("#main"), "alpha").click()
    page.get_by_role("link", name="Filter every page to alpha").click()
    expect(page.locator("#main h1")).to_have_text("2 sessions, 3 prompts, 37 tool calls")


def test_data_health_gives_the_share_of_each_field(page, board):
    go(page, board, "health", "Data health")
    expect(page.locator("#main tbody")).to_contain_text("52 of 55")  # calls with a known outcome
    assert page.locator("#main thead th").all_inner_texts()[1:3] == ["Last 30 days", "All time"]
    expect(page.locator(".finding")).to_contain_text("In the last 30 days")
    assert row(page.locator("#main"), "Start time recorded").locator("td").nth(1).inner_text() == "–"


# ── Rules ────────────────────────────────────────────────────────────────────

def test_a_rule_is_switched_and_the_file_follows(page, board):
    go(page, board, "rules", "Rules")
    expect(figure(page, "Rules switched on")).to_have_text("1 of 2")
    page.get_by_role("switch", name="Enable: Keep names short").click()
    expect(page.get_by_role("switch", name="Disable: Keep names short")).to_have_attribute("aria-checked", "true")
    expect(figure(page, "Rules switched on")).to_have_text("2 of 2")
    assert "enabled: false" not in (board.home / ".ww" / "rules.yaml").read_text()
    page.reload()
    expect(figure(page, "Rules switched on")).to_have_text("2 of 2")


# ── Flags ────────────────────────────────────────────────────────────────────

def test_every_switch_stands_on_the_flags_page_and_changes_its_own_file(page, board):
    """TST-HK"""
    from ww import config, flags, settings, switches

    skill = board.home / ".claude" / "skills" / "wayfinder"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: x\n---\n")
    (board.home / ".claude" / "settings.json").write_text('{"statusLine": {"type": "command", "command": "mine.sh"}}')
    modes = board.home / ".ww" / "pr-mode.json"
    modes.write_text('{"/p/shop": "auto"}')
    every = [*flags.listing(), *switches.listing()["switches"]]
    on, total = sum(switch["on"] for switch in every), len(every)
    go(page, board, "flags", "Flags")
    for switch in every:
        expect(page.get_by_role("switch", name=f"Switch {'off' if switch['on'] else 'on'}: {switch['name']}", exact=True)).to_be_visible()
    expect(figure(page, "Switched on")).to_have_text(f"{on} of {total}")
    page.get_by_role("switch", name="Switch off: hooks.peers").click()
    back = page.get_by_role("switch", name="Switch on: hooks.peers")
    expect(back).to_have_attribute("aria-checked", "false")
    expect(back).to_be_focused()  # the row was drawn anew, and the keyboard is where it was
    expect(figure(page, "Switched on")).to_have_text(f"{on - 1} of {total}")
    assert settings.get("hooks.peers") is False
    page.get_by_role("switch", name="Switch on: opencode").click()
    expect(page.get_by_role("switch", name="Switch off: opencode")).to_be_visible()
    assert config.opencode_enabled()
    page.get_by_label("Cloud model").select_option("deepseek")
    expect(section(page, "cloud-model")).to_contain_text("Default is off")
    assert settings.get("llm.fallback") == "deepseek"
    page.get_by_role("button", name="Keep another skill on").click()
    page.get_by_role("switch", name="Keep on: wayfinder").click()
    expect(page.get_by_role("switch", name="Do not keep on: wayfinder")).to_have_attribute("aria-checked", "true")
    assert settings.get("skills.auto_apply") == ["wayfinder"]
    page.get_by_role("switch", name="Switch off: skill:wayfinder").click()
    expect(figure(page, "Switched on")).to_have_text(f"{on - 1} of {total}")
    mine = page.locator(".rule").filter(has=page.get_by_role("switch", name="Switch on: statusline", exact=True))
    expect(mine.get_by_role("switch")).to_be_disabled()
    expect(mine).to_contain_text("To replace it: ww statusline on --replace")
    mode = section(page, "pr-mode")
    expect(mode).to_contain_text("/p/shop")
    expect(mode.get_by_role("switch")).to_have_count(0)
    assert modes.read_text() == '{"/p/shop": "auto"}'
    page.reload()
    expect(page.get_by_role("switch", name="Switch on: hooks.peers")).to_be_visible()


def test_a_switch_that_is_not_saved_says_why_and_stays(page, board, monkeypatch):
    """TST-HK: the file cannot be read, so it is not replaced, and the page says so."""
    from ww import settings

    settings.user_file().parent.mkdir(parents=True, exist_ok=True)
    settings.user_file().write_text("{not json")
    go(page, board, "flags", "Flags")
    expect(page.locator("#main")).to_contain_text("is not read")
    page.get_by_role("switch", name="Switch off: hooks.notify").click()
    line = page.locator(".rule").filter(has_text="hooks.notify")
    expect(line).to_contain_text("Not saved: 409")
    expect(line.get_by_role("switch")).to_have_attribute("aria-checked", "true")
    assert settings.user_file().read_text() == "{not json"
    page.errors.clear()


def test_a_switch_names_the_folder_it_left_alone(page, board, tmp_path, monkeypatch):
    """A rules block without its end marker: nobody can say where the user's own text begins (PRD-AX)."""
    catalog = tmp_path / "catalog.yaml"
    monkeypatch.setattr("ww.config.PROJECT_CATALOG_PATH", catalog)  # fixed at import
    catalog.write_text(f"projects:\n- {{name: app, local_path: {tmp_path}}}\n")
    notes = tmp_path / "CLAUDE.local.md"
    notes.write_text(before := "<!-- COWORKER:RULES START -->\nold\n\nMy own note.\n")
    go(page, board, "rules", "Rules")
    page.get_by_role("switch", name="Enable: Keep names short").click()
    expect(page.locator(".switch-msg").filter(has_text="Left as it is")).to_contain_text(str(notes))
    assert notes.read_text() == before


def test_the_rules_page_says_what_is_wrong_in_the_file_and_when_an_edit_counts(page, board):
    go(page, board, "rules", "Rules")
    expect(page.locator(".findings")).to_contain_text("or already holds the rules")
    expect(page.locator(".findings")).to_contain_text("edit made in the file by hand")
    file = board.home / ".ww" / "rules.yaml"
    before = file.read_text()
    file.write_text("rules:\n- {id: short, text: Keep it short, added: 2026-12-05}\n")
    try:
        page.reload()
        expect(page.locator("#main")).to_contain_text("rule 'short'")
        expect(page.locator("#main")).to_contain_text("`added`")
        assert [e for e in page.errors if e.startswith("409")]
        page.errors.clear()  # the refusal was the point
    finally:
        file.write_text(before)


# ── Insights ─────────────────────────────────────────────────────────────────

def test_the_insights_show_the_recorded_figures(page, board):
    go(page, board, "insights", "Insights")
    fails = section(page, "where-tools-fail")
    expect(fails).to_contain_text("Edit fails most: 5 of 25 calls (20%)")
    row(fails, "Edit").click()
    expect(fails).to_contain_text("Reasons, grouped")
    uses = section(page, "features-you-use")
    plan = row(uses, "Plan mode")
    assert cells(plan)[2:4] == ["1", "1"]
    assert cells(row(uses, "Skills"))[2:4] == ["17", "18"]
    plan.click()
    expect(uses.locator(".detail:not([hidden])")).to_contain_text("alpha")
    prompts = section(page, "how-you-prompt")
    expect(prompts).to_contain_text("6 prompts")
    assert cells(row(prompts, "ok"))[1] == "3"
    expect(prompts).to_contain_text("不对，还是失败")
    expect(section(page, "shape-of-a-session")).to_contain_text("1 h 30 m")
    cost = cells(row(section(page, "tokens-cache-and-cost"), "claude-x"))
    assert (cost[2], cost[5]) == ("50k", "90%")  # 900 of 1,000 input tokens came from the cache
    page.locator(".toc").get_by_role("link", name="Shape of a session").click()
    expect(section(page, "shape-of-a-session").locator("h2")).to_be_in_viewport()


# ── Memory ───────────────────────────────────────────────────────────────────

def test_memory_shows_its_stages_and_finds_a_lesson(page, board):
    go(page, board, "memory", "Is the memory work paying off?")
    assert figure(page, "Attempts").inner_text() == "2" and figure(page, "Lessons written").inner_text() == "4"
    expect(section(page, "what-is-stored")).to_contain_text("3 lessons.")
    expect(page.locator(".funnel-label")).to_have_text(["Sessions recorded", "Sessions that produced lessons", "Sessions that looked memory up"])
    expect(section(page, "recall")).to_contain_text("1 lookups in 1 of 19 sessions.")
    assert figure(page, "Found nothing").inner_text() == "1" and figure(page, "Found something").inner_text() == "0"
    expect(section(page, "session-summaries")).to_contain_text("No session has a summary yet.")
    expect(section(page, "session-summaries")).to_contain_text("1 session holds notes for later sessions")
    recall = section(page, "recall")
    expect(recall).to_contain_text("1 of these 1 searched under a project name that has no notes")
    expect(row(recall, "retries")).to_contain_text("gamma: no notes")
    row(recall, "retries").click()
    expect(recall).to_contain_text("Claude Code's own memory holds nothing on it.")
    expect(recall).to_contain_text("The knowledge graph holds nothing on it either.")
    expect(recall.locator(".prompt-list")).to_be_visible()
    browse = section(page, "browse-the-lessons")
    expect(browse).to_contain_text("3 lessons match")
    browse.get_by_role("searchbox").fill("branch")
    expect(browse).to_contain_text("1 lessons match")
    row(browse, "name a branch").click()
    expect(browse.locator(".lesson")).to_have_text("name a branch after its ticket")
    browse.get_by_role("searchbox").fill("")
    browse.get_by_label("Project").select_option("beta")
    expect(browse.locator("tbody tr:not(.detail)")).to_have_count(1)
    expect(browse).to_contain_text("close the file after a read")


def test_lessons_are_narrowed_by_their_state(page, board):
    first, *rest = board.lessons.rows
    board.lessons.rows = [{**first, "metadata": {**first["metadata"], "state": "stale"}}, *rest]
    go(page, board, "memory")
    browse = section(page, "browse-the-lessons")
    expect(browse).to_contain_text("3 lessons match")
    browse.get_by_label("State").select_option("stale")
    expect(browse.locator("tbody tr:not(.detail)")).to_have_count(1)
    expect(browse).to_contain_text("retry a request three times")


def test_memory_says_what_a_new_session_is_handed(page, board):
    features = board.home / ".ww" / "features"
    features.mkdir(exist_ok=True)
    (features / "bare.yaml").write_text("name: bare\nprojects: []\n")
    go(page, board, "memory")
    expect(row(section(page, "handed-to-new-sessions"), "bare")).to_contain_text("names no project to search")
    assert figure(page, "Never captured").inner_text() == "1"


def test_a_lesson_store_that_fails_is_said_and_not_shown_as_zero(page, board):
    board.lessons.broken = True
    go(page, board, "memory")
    expect(section(page, "what-is-stored")).to_contain_text("The lesson store could not be read.")
    expect(section(page, "what-is-stored")).to_contain_text("the store is locked")


RUNS = "<img src=x onerror='window.broken=1'>"


def put_notes(board):
    """Notes of Claude Code's own memory, one of them with HTML in all its parts."""
    folder = board.home / ".claude" / "projects" / "-home-u-project-ledger" / "memory"
    folder.mkdir(parents=True)
    for file, name, kind, says in (("retries.md", "retries-stop", "feedback", "Retries stop after three"),
                                   ("<b>x<b>.md", RUNS, "project", f"Invoices {RUNS} count from 1")):
        (folder / file).write_text(f"---\nname: {json.dumps(name)}\ndescription: {json.dumps(says)}\nmetadata:\n  type: {kind}\n---\n"
                                   f"Written down {RUNS} in full\n", encoding="utf-8")
        at = datetime(2026, 3, 10, 20).timestamp()
        os.utime(folder / file, (at, at))
    return folder


def test_claudes_own_notes_are_listed_narrowed_and_opened(page, board):
    folder = put_notes(board)
    go(page, board, "memory")
    browse = section(page, "browse-the-lessons")
    expect(browse).to_contain_text("3 lessons match")
    expect(browse).to_contain_text("2 notes match")
    assert cells(row(browse, "retries-stop")) == ["2026-03-10", "feedback", "ledger", "retries-stop", "Retries stop after three"]
    row(browse, "Invoices").click()
    opened = browse.locator(".detail:not([hidden])")
    expect(opened).to_contain_text(f"{folder}/<b>x<b>.md")
    expect(opened.locator("pre")).to_have_text(f"Written down {RUNS} in full")
    assert page.evaluate("window.broken") is None and browse.locator("img, b").count() == 0, "a note is text"
    browse.get_by_role("searchbox").fill("retry")
    expect(browse).to_contain_text("1 notes match")
    expect(row(browse, "retries-stop")).to_be_visible()
    browse.get_by_role("searchbox").fill("")
    expect(browse).to_contain_text("2 notes match")
    browse.get_by_label("Kind").select_option("feedback")
    expect(browse).to_contain_text("1 notes match")
    browse.get_by_label("Kind").select_option("")
    browse.get_by_label(re.compile("^Project")).select_option("ledger")  # "project" is also a kind
    expect(browse).to_contain_text("0 lessons match")
    expect(browse).to_contain_text("2 notes match")


def test_claudes_own_notes_are_shown_without_the_lesson_store(page, board):
    put_notes(board)
    board.lessons.broken = True
    go(page, board, "memory")
    browse = section(page, "browse-the-lessons")
    expect(browse).to_contain_text("the store is locked")
    expect(row(browse, "retries-stop")).to_be_visible()
    browse.get_by_label("Kind").select_option("feedback")
    expect(browse).to_contain_text("1 notes match")


def test_the_lessons_are_listed_when_claudes_own_notes_fail(page, board):
    page.route("**/api/v2/memory/own*", lambda route: route.fulfill(status=500, body="broken"))
    go(page, board, "memory")
    browse = section(page, "browse-the-lessons")
    expect(browse).to_contain_text("3 lessons match")
    expect(browse).to_contain_text("Could not load the notes.")
    page.errors.clear()


def test_claudes_own_long_note_says_that_it_is_cut(page, board):
    (put_notes(board) / "long.md").write_text("banana " * 10_000, encoding="utf-8")
    go(page, board, "memory")
    browse = section(page, "browse-the-lessons")
    row(browse, "long").click()
    expect(browse.locator(".detail:not([hidden])")).to_contain_text("Only the first 50,000 characters are shown; the file holds the rest.")


def test_the_date_of_claudes_own_notes_does_not_move_with_the_browser(chromium, board):
    put_notes(board)
    context = chromium.new_context(timezone_id="Pacific/Honolulu")
    page = context.new_page()
    go(page, board, "memory")
    assert cells(row(section(page, "browse-the-lessons"), "retries-stop"))[0] == "2026-03-10"
    context.close()


def test_a_question_without_an_answer_names_claudes_own_notes_that_fit(page, board):
    folder = put_notes(board)
    go(page, board, "memory")
    recall = section(page, "recall")
    row(recall, "retries").click()
    expect(recall).to_contain_text("Claude Code's own memory holds on it today:")
    expect(recall).to_contain_text("retries-stop (ledger, feedback, 2026-03-10)")
    expect(recall).to_contain_text(f"{folder}/retries.md")
    expect(recall).to_contain_text("The knowledge graph holds nothing on it.")


# ── Evolution ────────────────────────────────────────────────────────────────

def test_a_skill_changes_state_and_a_draft_is_decided(page, board):
    own = board.home / ".ww"
    go(page, board, "evolution", "Evolution")
    assert figure(page, "Drafts awaiting review").inner_text() == "2"
    row(section(page, "skills"), "tidy-imports").click()
    page.get_by_role("button", name="Set inactive").click()
    expect(section(page, "skills")).to_contain_text("Set to inactive.")
    assert json.loads((own / "skills/tidy-imports/usage.json").read_text())["state"] == "inactive"
    drafts = section(page, "drafts-awaiting-review")
    row(drafts, "draft-keep").click()
    drafts.locator(".detail:not([hidden])").get_by_role("button", name="Approve").click()
    expect(drafts).to_contain_text("Approved: approved.")
    assert (own / "skills/draft-keep/SKILL.md").is_file()
    row(drafts, "draft-keep").click()
    row(drafts, "draft-drop").click()
    drafts.locator(".detail:not([hidden])").get_by_role("button", name="Reject").click()
    expect(drafts).to_contain_text("Rejected: rejected.")
    assert not (own / "skills/draft-drop").exists()


def test_evolution_tells_waiting_drafts_and_missing_skills(page, board):
    drop = board.home / ".ww/pending/skills/draft-drop.json"
    drop.write_text(json.dumps({**json.loads(drop.read_text()), "status": "expired"}))
    go(page, board, "evolution")
    assert figure(page, "Drafts awaiting review").inner_text() == "1"
    drafts = section(page, "drafts-awaiting-review")
    expect(drafts).to_contain_text("1 drafts.")
    drafts.get_by_role("button", name="1 more expired after 30 days without a decision").click()
    expect(drafts).to_contain_text("What draft-drop does")
    expect(section(page, "skills")).to_contain_text("1 active skills are not installed in Claude Code")


def put_graph(board):
    def link(source, target, relation, weight):
        return {"source": source, "target": target, "relation": relation, "base_weight": weight,
                "confidence": "INFERRED", "confidence_score": weight, "provenance": "capture", "source_file": "s"}

    (board.home / ".ww/memory/graph.json").write_text(json.dumps({"schema_version": "1.0",
        "scan": {"path": "/home/u/shop", "commit": "abc1234def", "at": "2026-12-01T12:00:00+00:00"}, "nodes": [
        {"id": "a", "type": "code", "provenance": "graphify", "label": "<img src=x onerror='window.broken=1'> pay.py", "source_file": "src/pay.py"},
        {"id": "b", "type": "session", "provenance": "capture", "label": "The refund session",
         "metadata": {"sessions": ["alpha-1"]}},
        {"id": "c", "type": "decision_point", "provenance": "capture", "label": "Refund twice"}],
        "links": [link("b", "a", "modifies", 0.9), link("b", "c", "discusses", 0.1)]}))


def test_the_knowledge_graph_turns_and_names_what_a_point_is_linked_to(page, board):
    """It was flat, numbered its groups, and wrote labels into the page as HTML."""
    put_graph(board)
    go(page, board, "evolution", "Evolution")
    page.get_by_role("button", name="Open the graph").click()
    graph = page.locator("iframe.graph").content_frame
    expect(graph.locator("#legend")).to_contain_text("3 points, 1 links")
    expect(graph.locator("#legend")).to_contain_text("Decisions 1")
    expect(graph.locator("#legend")).to_contain_text("Code as of 12/1/2026, shop at abc1234")
    frame = next(f for f in page.frames if f.url.endswith("/graph.html"))
    frame.wait_for_function("steps >= STEPS")
    canvas = graph.locator("canvas")
    canvas.scroll_into_view_if_needed()
    page.wait_for_timeout(200)
    flat = "nodes.map((n) => Math.hypot(n.x - W / 2, n.y - H / 2))"  # a turn in the plane would keep these
    before, box = frame.evaluate(flat), canvas.bounding_box()
    x, y = box["x"] + 60, box["y"] + 260
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 220, y + 30, steps=4)
    page.mouse.up()
    page.wait_for_timeout(200)
    assert max(abs(a - b) for a, b in zip(before, frame.evaluate(flat))) > 5
    expect(graph.locator("#panel h2")).to_have_count(0)  # to turn is not to click

    at = frame.evaluate("(() => { const n = nodes.find((n) => n.type === 'session'); return [n.x, n.y]; })()")
    canvas.click(position={"x": at[0], "y": at[1]})
    expect(graph.locator("#panel h2")).to_have_text("The refund session")
    expect(graph.locator("#panel button")).to_have_count(1)
    page.get_by_role("button", name="From the session alpha-1").click()
    expect(page.locator("#main .prompt-list").first).to_contain_text("Fix the login bug")
    graph.get_by_label("Show 1 links that faded with time").check()
    expect(graph.locator("#panel button")).to_have_count(2)
    graph.get_by_role("button", name="pay.py").click()
    expect(graph.locator("#panel h2")).to_have_text("<img src=x onerror='window.broken=1'> pay.py")
    assert frame.evaluate("window.broken") is None


def test_an_empty_graph_says_so(page, board):
    page.goto(f"{board.url}/graph.html")
    expect(page.locator("#panel")).to_contain_text("The graph is empty.")


def test_a_bar_has_the_color_of_its_tone(page, board):
    """A later rule of the style sheet drew every bar orange."""
    go(page, board, "health")
    colors = page.locator(".meter-fill").evaluate_all("(bars) => bars.map((b) => [b.className.split('fill-')[1], getComputedStyle(b).backgroundColor])")
    assert {tone for tone, _ in colors} == {"red", "green"} and len({tuple(c) for c in colors}) == 2
    assert len({color for _, color in colors}) == 2


# ── The real data of this machine ────────────────────────────────────────────

@pytest.mark.skipif(not os.environ.get("WW_CHECK_DB"), reason="set WW_CHECK_DB to a copy of analytics.db")
def test_the_pages_hold_on_a_copy_of_the_real_data(page, server, monkeypatch):
    """Before a release: every page opens on the real data, and the head figures equal a plain count."""
    from ww.analytics import db as analytics
    from ww.dashboard import app as dashboard
    from ww.dashboard import queries, queries_evolution, queries_memory_roi, queries_v2

    def connect(*_args, **_kw):
        conn = sqlite3.connect(f"file:{os.environ['WW_CHECK_DB']}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    for module in (analytics, queries, queries_evolution, queries_memory_roi, queries_v2):
        if hasattr(module, "get_db"):
            monkeypatch.setattr(module, "get_db", connect)
    count = lambda sql: f"{connect().execute(sql).fetchone()[0]:,}"  # noqa: E731
    page.context.set_default_timeout(60_000)
    with server(dashboard.app) as url:
        for path in PAGES:
            page.goto(f"{url}/dashboard/#/{path}")
            expect(page.locator("#main h1")).to_be_visible(timeout=60_000)
            page.wait_for_load_state("networkidle")
            assert "This page could not load" not in page.locator("#main").inner_text(), path
            if path == "":
                head = page.locator("#main h1").inner_text()
                assert head.startswith(count("SELECT COUNT(*) FROM sessions") + " sessions,"), head
                assert head.endswith(f", {count('SELECT COUNT(*) FROM tool_calls')} tool calls"), head
            if path == "sessions":
                expect(page.locator(".lead")).to_contain_text(count("SELECT COUNT(*) FROM sessions") + " sessions match")


ANSWER_SCREENS = Path(__file__).parent.parent / "python" / "fixtures" / "live_answers"


class StandInTmux:
    """Shows a screen captured from Claude Code, then its pane's size, and keeps the keys the page sends."""

    #: Columns and rows of the pane a screen was captured in; the perm_* ones of 2026-12-25 have 120 and 40.
    WIDE = ("choice1", "choice2", "choice2b", "choice2c", "perm", "textq", "typing")

    def __init__(self, name):
        self.name, self.sent, self.text = name, [], None  # text: a screen of the test's own
        self.after = {}  # key -> the screen it leads to

    def __call__(self, *args, data=None):
        import subprocess
        if args[0] == "capture-pane":
            shown = self.text or (ANSWER_SCREENS / f"{self.name}.txt").read_text(encoding="utf-8")
            size = "310 50 0" if self.name in self.WIDE else "120 40 0"
            return subprocess.CompletedProcess(args, 0, f"{shown.rstrip(chr(10))}\n{size}\n".encode(), b"")
        self.sent.append(args)
        self.name = self.after.get(args[-1], self.name)
        return subprocess.CompletedProcess(args, 0, b"", b"")


@pytest.fixture
def asking(board, monkeypatch):
    """A session that waits on the choice dialog, in pane %9."""
    from ww.dashboard import answers
    tmux = StandInTmux("choice1")
    monkeypatch.setattr(answers, "_tmux", tmux)
    board.live.put("ask-1", "waiting", name="asks")
    board.live.alive["ask-1"]["pane"] = "%9"
    return tmux


def test_a_waiting_card_offers_its_answers_and_sends_one(page, board, asking):
    """TST-FC: the recommended answer is marked; a click sends its key and says so; a refusal says why."""
    go(page, board, "live")
    card = page.locator(".live-item", has_text="asks")
    box = card.locator(".live-ask")
    expect(box).to_contain_text("Which database should the demo use?")
    expect(box.locator(".live-answer.is-recommended")).to_have_text("★ 1. SQLite (Recommended)")
    expect(box.locator("button.live-answer")).to_have_count(3)
    box.get_by_role("button", name="2. PostgreSQL").click()
    expect(box.locator(".live-ask-note")).to_have_text("sent")
    assert asking.sent == [("send-keys", "-t", "%9", "-l", "2")]
    expect(box.locator("button.live-answer").first).to_be_disabled()
    # Typed text goes through "Type something else"; a question that moved on is refused, and the box says why.
    asking.name = "choice2"
    page.evaluate("document.querySelector('.live-ask').dataset.sign = 'stale'")
    expect(box).to_contain_text("Which language?", timeout=10_000)
    page.route("**/answer", lambda r: r.fulfill(status=409, json={"detail": "The session has moved on to another question."}))
    box.get_by_role("button", name="★ 1. Python (Recommended)").click()
    expect(box.locator(".live-ask-note")).to_have_text("The session has moved on to another question.")
    expect(box.locator("button.live-answer").first).to_be_enabled()
    page.errors.clear()  # the refusal was the point


def test_another_machine_sees_the_question_without_buttons(page, board, asking):
    """TST-FC: where an answer would be refused, the answers are text and the box says where to answer."""
    def far(route):
        body = route.fetch().json()
        route.fulfill(json={**body, "can_send": False})
    page.route("**/api/v2/sessions/live", far)
    go(page, board, "live")
    box = page.locator(".live-item", has_text="asks").locator(".live-ask")
    expect(box).to_contain_text("answer on this machine")
    expect(box.locator("span.live-answer")).to_have_count(3)
    expect(box.locator("button, input")).to_have_count(0)


def test_the_answers_stay_on_a_folded_card_and_go_when_it_moves_on(page, board, asking):
    """TST-FD: the box is no part of what a folded card hides; it goes once the session no longer waits."""
    asking.name = "perm"
    go(page, board, "live")
    card = page.locator(".live-item", has_text="asks")
    expect(card).not_to_have_class(re.compile("is-open"))
    box = card.locator(".live-ask")
    expect(box).to_be_visible()
    expect(box).to_contain_text("permission")
    expect(box.locator("pre")).to_have_text("touch probe-two.txt && echo SECRET_TOKEN=abc123")  # this machine sees the command
    expect(box.locator(".live-free")).to_have_attribute("placeholder", "No, and tell Claude what to do instead")
    asking.name = "textq"  # a reply that asks, at an empty prompt: no header of its own, and no stray words
    page.evaluate("document.querySelector('.live-ask').dataset.sign = 'stale'")
    expect(box.locator(".live-ask-q")).to_have_count(0, timeout=10_000)
    expect(box).not_to_contain_text("null")
    asking.name = "perm"
    page.evaluate("document.querySelector('.live-ask').dataset.sign = 'stale'")
    expect(box).to_contain_text("permission", timeout=10_000)
    asking.after = {"4": "textq"}  # "No" leaves the session at its empty prompt line
    box.locator(".live-free").fill("Use a temp folder instead")
    box.get_by_role("button", name="Send").click()
    expect(box.locator(".live-ask-note")).to_have_text("sent")
    assert [a[0] for a in asking.sent] == ["send-keys", "load-buffer", "paste-buffer", "send-keys"]
    board.live.put("ask-1", "busy", name="asks")
    expect(box).to_be_hidden(timeout=10_000)


def test_a_permission_prompt_shows_its_command_and_a_new_one_takes_no_click_at_once(page, board, asking):
    """TST-AP: every line of the command stands above the answers; the next prompt says that it is new and waits."""
    asking.name = "perm_lines"
    go(page, board, "live")
    box = page.locator(".live-item", has_text="asks").locator(".live-ask")
    command = box.locator("pre")
    expect(command).to_have_text("│ echo one > a.txt\n│ echo two > b.txt\n│ echo three > c.txt")
    assert command.evaluate("e => e.scrollHeight <= e.clientHeight + 1")  # nothing of it is hidden below an edge
    yes = box.locator("button.live-answer").first
    expect(yes).to_be_enabled()  # the first prompt of an opened page: no click can be meant for another
    expect(box.locator(".live-ask-note")).to_have_text("")
    # Made up from the captured screen: the same prompt with another command.
    asking.text = (ANSWER_SCREENS / "perm_lines.txt").read_text(encoding="utf-8").replace(" │ echo two > b.txt", " │ rm -rf b.txt")
    expect(command).to_contain_text("rm -rf b.txt", timeout=10_000)
    expect(box.locator(".live-ask-note")).to_have_text("This is a new prompt.")
    expect(yes).to_be_disabled()
    expect(box.locator(".live-free")).to_be_disabled()
    yes.dispatch_event("click")
    assert asking.sent == []
    expect(yes).to_be_enabled(timeout=5_000)
    expect(box.locator(".live-ask-note")).to_have_text("")
    yes.click()
    expect(box.locator(".live-ask-note")).to_have_text("sent")
    assert asking.sent == [("send-keys", "-t", "%9", "-l", "1")]


def test_a_flagged_permission_prompt_is_answered_in_the_terminal(page, board, asking):
    """TST-AP: a prompt that may hide something, or shows no command, has no buttons and no line here."""
    asking.name = "perm_edit_forged"
    go(page, board, "live")
    box = page.locator(".live-item", has_text="asks").locator(".live-ask")
    expect(box).to_contain_text("Do you want to make this edit to forge.txt?")
    expect(box).to_contain_text("answer in the terminal: it holds a line that looks like a border")
    expect(box).not_to_contain_text("Bash command")
    expect(box.locator("button, input, pre, .live-answer")).to_have_count(0)


def test_another_machine_sees_a_permission_prompt_without_its_command(page, board, asking):
    """TST-AP: the server itself leaves the command out, here for a request a proxy passed on; a new prompt still shows."""
    asking.name = "perm_lines"
    page.route("**/api/v2/sessions/live", lambda route: route.continue_(
        headers={**route.request.headers, "x-forwarded-for": "10.0.0.5"}))
    go(page, board, "live")
    box = page.locator(".live-item", has_text="asks").locator(".live-ask")
    expect(box).to_contain_text("Create three text files")
    expect(box).to_contain_text("answer on this machine")
    expect(box.locator("button, input, pre")).to_have_count(0)
    assert "echo" not in box.inner_text()
    asking.name = "perm_edit"  # neither has a mark; the box follows all the same
    expect(box).to_contain_text("Do you want to make this edit to notes.txt?", timeout=10_000)


def test_an_idle_card_offers_the_suggested_prompt(page, board, monkeypatch):
    """TST-FG: a session at its empty prompt shows the prompt Claude Code suggests; a click puts it in the box to send."""
    from ww.dashboard import answers
    lines = (ANSWER_SCREENS / "textq.txt").read_text().splitlines()
    at = max(i for i, line in enumerate(lines) if line.strip() == "❯")
    tmux = StandInTmux("textq")
    tmux.text = "\n".join(lines[:at] + ["\x1b[39m❯\xa0\x1b[2mrun the tests\x1b[0m"] + lines[at + 1:])
    monkeypatch.setattr(answers, "_tmux", tmux)
    board.live.put("idle-1", "idle", name="rests")
    board.live.alive["idle-1"]["pane"] = "%9"
    go(page, board, "live")
    box = page.locator(".live-item", has_text="rests").locator(".live-ask")
    expect(box.locator(".live-suggestion")).to_have_text("💡 run the tests")
    # The state's little figure: a farmer at work for idle, and it moves (TST-FH).
    figure = page.locator(".live-item", has_text="rests").locator(".live-figure")
    expect(figure).to_have_text("🧑‍🌾")
    assert figure.evaluate("e => getComputedStyle(e).animationName") == "live-hoe"
    board.live.put("ask-2", "waiting", name="asks too")
    expect(page.locator(".live-item", has_text="asks too").locator(".live-figure")).to_have_text("🙋")
    board.live.put("work-3", "working", name="types")  # working has its figure too, typing (ARD-DH)
    typing = page.locator(".live-item", has_text="types").locator(".live-figure")
    expect(typing).to_have_text("🧑‍💻")
    assert typing.evaluate("e => getComputedStyle(e).animationName") == "live-type"
    expect(box.locator(".live-ask-q")).to_have_count(0)
    free = box.locator(".live-free")
    expect(free).to_have_attribute("placeholder", "Send a prompt")
    free.click()
    free.press("ArrowRight")  # as → takes it in the terminal
    expect(free).to_have_value("run the tests")
    free.fill("")
    box.locator(".live-suggestion").click()
    expect(free).to_have_value("run the tests")
    assert tmux.sent == []  # nothing goes until Send
    free.fill("run the tests, then stop")
    box.get_by_role("button", name="Send").click()
    expect(box.locator(".live-ask-note")).to_have_text("sent")
    assert [a[0] for a in tmux.sent] == ["load-buffer", "paste-buffer", "send-keys"]


# ── The rest of a typed text (#271, DSGN-DG and DSGN-DK) ─────────────────────

def wrote(board, *prompts):
    """Prompts the user wrote before, in a session of another project."""
    conn = sqlite3.connect(board.database)
    at = conn.execute("SELECT MAX(seq) FROM messages").fetchone()[0] + 1
    conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('beta-1', ?, 'user', ?, '2026-12-01T00:00:00.000Z')",
                     [(at + n, text) for n, text in enumerate(prompts)])
    conn.commit()
    conn.close()


@pytest.fixture
def typing(page, board, asking):
    """The line of a session at its empty prompt, with prompts to complete a text from."""
    wrote(board, "open the dashboard", "把文档写完", "看看文档")
    asking.name = "textq"
    board.live.put("ask-1", "idle", name="asks")
    board.live.alive["ask-1"]["pane"] = "%9"
    go(page, board, "live")
    box = page.locator(".live-item", has_text="asks").locator(".live-ask")
    return SimpleNamespace(tmux=asking, box=box, line=box.locator(".live-free"), rest=box.locator(".live-rest"))


def sends(page, how) -> str:
    """The text the page sends when `how` is done."""
    with page.expect_request("**/answer") as sent:
        how()
    return sent.value.post_data_json["text"]


def test_the_dim_rest_is_taken_with_right_or_tab_and_never_sent_untaken(page, board, typing):
    line, rest, send = typing.line, typing.rest, typing.box.get_by_role("button", name="Send")
    line.press_sequentially("now the dash")
    expect(rest).to_have_text("board")
    expect(line).to_have_value("now the dash")
    line.press("ArrowRight")
    expect(line).to_have_value("now the dashboard")
    expect(rest).to_be_hidden()
    line.press_sequentially(" 改一下文")
    expect(rest).to_have_text("档")
    line.press("ArrowLeft")
    line.press("ArrowRight")  # the cursor was not at the end, so it only moved
    expect(line).to_have_value("now the dashboard 改一下文")
    line.press("Tab")
    expect(line).to_have_value("now the dashboard 改一下文档")
    expect(line).to_be_focused()
    page.wait_for_timeout(500)
    expect(rest).to_be_hidden()  # the word is whole
    line.press("Tab")
    expect(send).to_be_focused()
    line.fill("OPEN the")
    expect(rest).to_have_text(" dashboard")
    line.press("Shift+Tab")  # back to the control before it, as ever
    expect(line).not_to_be_focused()
    expect(line).to_have_value("OPEN the")
    expect(rest).to_be_hidden()  # no key takes it now
    line.focus()
    expect(rest).to_have_text(" dashboard")
    assert sends(page, lambda: line.press("Enter")) == "OPEN the"
    expect(rest).to_be_hidden()


def test_send_leaves_the_dim_rest_out(page, board, typing):
    typing.line.press_sequentially("the dash")
    expect(typing.rest).to_have_text("board")
    assert sends(page, lambda: typing.box.get_by_role("button", name="Send").click()) == "the dash"


def test_escape_hides_the_rest_and_then_folds_the_card(page, board, typing):
    card = page.locator(".live-item", has_text="asks")
    card.locator(".live-toggle").press("Enter")
    expect(card).to_have_class(re.compile("is-open"))
    typing.line.press_sequentially("the dash")
    expect(typing.rest).to_have_text("board")
    typing.line.press("Escape")
    expect(typing.rest).to_be_hidden()
    expect(card).to_have_class(re.compile("is-open"))
    expect(typing.line).to_be_focused()
    page.wait_for_timeout(500)
    expect(typing.rest).to_be_hidden()  # until something is typed again
    typing.line.press("Tab")
    expect(typing.line).to_have_value("the dash")
    typing.line.press("Escape")
    expect(card).not_to_have_class(re.compile("is-open"))


@pytest.mark.parametrize("screen, state", [("textq", "idle"), ("textq", "waiting"), ("choice1", "waiting"), ("perm", "waiting")],
                         ids=["a prompt", "a question", "a choice", "a permission prompt"])
def test_every_line_of_a_card_is_completed(page, board, asking, screen, state):
    wrote(board, "open the dashboard")
    asking.name = screen
    asked = {"state": "idle", "question": "Which one?", "reply": "Which one?"} if (screen, state) == ("textq", "waiting") else {}
    board.live.put("ask-1", "idle" if asked else state, name="asks", **asked)
    board.live.alive["ask-1"]["pane"] = "%9"
    go(page, board, "live")
    box = page.locator(".live-item", has_text="asks").locator(".live-ask")
    line, rest = box.locator(".live-free"), box.locator(".live-rest")
    expect(line).to_have_attribute("placeholder", {"textq": "Type an answer" if asked else "Send a prompt", "choice1": "Type an answer",
                                                   "perm": "No, and tell Claude what to do instead"}[screen])
    line.press_sequentially("the dash")
    expect(rest).to_have_text("board")
    line.press("Tab")
    expect(line).to_have_value("the dashboard")
    page.route("**/answer", lambda route: route.fulfill(json={"sent": True}))  # the screen that stands still would open no line
    assert sends(page, lambda: line.press("Enter")) == "the dashboard"


def test_while_a_sign_is_composed_no_rest_is_shown_and_no_key_is_taken(page, board, typing):
    line, rest = typing.line, typing.rest
    asked = []
    page.on("request", lambda r: asked.append(r) if r.url.endswith("/completion") else None)
    line.press_sequentially("the dash")
    expect(rest).to_have_text("board")
    keyboard = page.context.new_cdp_session(page)
    line.press_sequentially(" ")
    page.wait_for_timeout(400)
    before = len(asked)
    keyboard.send("Input.imeSetComposition", {"text": "wen", "selectionStart": 3, "selectionEnd": 3})
    expect(line).to_have_value("the dash wen")
    page.wait_for_timeout(400)
    expect(rest).to_be_hidden()
    assert len(asked) == before
    keyboard.send("Input.insertText", {"text": "看看文"})  # the input method gives its signs
    expect(rest).to_have_text("档")
    # A rest that is shown goes when a sign is begun, and the keys are the input method's until it is done.
    left_alone = """(e, on) => { e.dispatchEvent(new CompositionEvent(on, { bubbles: true }));
        return ["Tab", "ArrowRight", "Escape"].map((key) => e.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }))); }"""
    assert line.evaluate(left_alone, "compositionstart") == [True, True, True]
    expect(rest).to_be_hidden()
    expect(line).to_have_value("the dash 看看文")
    line.evaluate("e => e.dispatchEvent(new CompositionEvent('compositionend', { bubbles: true }))")
    expect(rest).to_have_text("档")


def test_an_answer_to_an_older_text_is_dropped(page, board, typing):
    held = []
    page.route("**/completion", lambda route: held.append(route))

    def wait_for(count):
        for _ in range(50):
            if len(held) == count:
                return
            page.wait_for_timeout(50)
        raise AssertionError(f"{len(held)} requests, not {count}")
    typing.line.press_sequentially("the")
    wait_for(1)
    typing.line.press_sequentially(" dash")
    wait_for(2)
    held[1].fulfill(json={"text": "the dashboard"})
    expect(typing.rest).to_have_text("board")
    held[0].fulfill(json={"text": "then something else"})
    page.wait_for_timeout(300)
    expect(typing.rest).to_have_text("board")
    assert held[0].request.post_data_json == {"text": "the"} and "the" not in held[0].request.url.split("/api/")[1]


# Where the rest and the line stand, and where the typed text ends, measured apart from the element that shows the rest.
REST_AT = """line => {
    const over = line.nextElementSibling, box = line.getBoundingClientRect(), rest = over.lastChild.getBoundingClientRect();
    const { borderLeftWidth, paddingLeft } = getComputedStyle(line);
    const bare = line.cloneNode(); // another line with the same text and no width: all of it is out of sight, and it says how wide that is
    bare.value = line.value;
    bare.style.cssText = "position: absolute; width: 0; padding: 0; border: 0";
    line.after(bare);
    const wide = bare.scrollWidth;
    bare.remove();
    return { line: [box.left, box.right], rest: [rest.left, rest.right], middle: (rest.top + rest.bottom - box.top - box.bottom) / 2,
             end: box.left + parseFloat(borderLeftWidth) + parseFloat(paddingLeft) + wide - line.scrollLeft };
}"""


@pytest.mark.parametrize("width", [1600, 360])
@pytest.mark.parametrize("typed, whole_rest", [
    ("the dash", True), ("改一下文", True), ("open the", False),
    ("a text that is longer than the line on the card of a session, whatever the width of its window is, so look at the dash", True)],
    ids=["short", "chinese", "a long rest", "a long text"])
def test_the_rest_stands_right_behind_the_typed_text(page, board, typing, width, typed, whole_rest):
    wrote(board, "open the dashboard and look whether every figure on it is the one that the database holds for this week and the last")
    page.set_viewport_size({"width": width, "height": 900})
    typing.line.press_sequentially(typed)
    expect(typing.rest).to_be_visible()
    at = typing.line.evaluate(REST_AT)
    assert abs(at["rest"][0] - at["end"]) < 1.5 and abs(at["middle"]) < 1, at
    seen = min(at["rest"][1], at["line"][1]) - at["rest"][0]
    assert seen > 10 and (not whole_rest or at["rest"][1] <= at["line"][1]), at
    if len(typed) > 60:
        typing.line.press("Home")  # the line shows its beginning now, and the rest has gone out of it with the end
        page.wait_for_timeout(100)
        at = typing.line.evaluate(REST_AT)
        assert abs(at["rest"][0] - at["end"]) < 1.5 and at["rest"][0] > at["line"][1], at
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_the_rest_can_be_read_and_is_not_taken_for_typed_text(page, board, typing):
    typing.line.press_sequentially("the dash")
    expect(typing.rest).to_be_visible()

    def light(locator, what):
        of = [int(n) / 255 for n in re.findall(r"\d+", locator.evaluate(f"e => getComputedStyle(e).{what}"))[:3]]
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in of)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05
    ground, typed, rest = light(typing.line, "backgroundColor"), light(typing.line, "color"), light(typing.rest, "color")
    assert rest / ground >= 4.5 and typed / rest >= 2.5, (typed / ground, rest / ground, typed / rest)
    assert typing.box.locator(".live-rest-typed").evaluate("e => getComputedStyle(e).visibility") == "hidden"  # drawn once, by the line


def suggesting(text) -> str:
    """The screen of an empty prompt line in which Claude Code suggests a prompt."""
    lines = (ANSWER_SCREENS / "textq.txt").read_text().splitlines()
    at = max(i for i, line in enumerate(lines) if line.strip() == "❯")
    return "\n".join(lines[:at] + [f"\x1b[39m❯\xa0\x1b[2m{text}\x1b[0m"] + lines[at + 1:])


def test_a_new_suggestion_moves_neither_the_cursor_nor_the_rest(page, board, typing):
    typing.line.press_sequentially("the dash")
    expect(typing.rest).to_have_text("board")
    typing.line.press("ArrowLeft")
    for text in ("run the tests", "then merge"):
        typing.tmux.text = suggesting(text)
        expect(typing.box.locator(".live-suggestion")).to_have_text("💡 " + text, timeout=10_000)
        expect(typing.line).to_be_focused()
        expect(typing.line).to_have_value("the dash")
        assert typing.line.evaluate("e => [e.selectionStart, e.selectionEnd]") == [7, 7]
        expect(typing.rest).to_have_text("board")
    typing.tmux.text = None
    expect(typing.box.locator(".live-suggestion")).to_be_hidden(timeout=10_000)
    expect(typing.rest).to_have_text("board")


def test_a_new_suggestion_after_a_sent_prompt_frees_the_line(page, board, typing):
    """A turn can end between two looks at the session, and then only its suggestion is another."""
    typing.line.fill("run it")
    typing.line.press("Enter")
    expect(typing.box.locator(".live-ask-note")).to_have_text("sent")
    expect(typing.line).to_be_disabled()
    typing.tmux.text = suggesting("then merge")
    expect(typing.box.locator(".live-suggestion")).to_have_text("💡 then merge", timeout=10_000)
    expect(typing.line).to_be_enabled()


def test_the_rest_is_text_and_never_part_of_the_page(page, board, typing):
    wrote(board, "show <img src=x onerror=\"window.broken=1\"> here")
    typing.line.press_sequentially("show")
    expect(typing.rest).to_have_text(" <img src=x onerror=\"window.broken=1\"> here")
    assert typing.box.locator("img").count() == 0 and page.evaluate("window.broken") is None


def test_each_skill_has_its_wave_of_the_last_three_months(page, board):
    """The trend after "Last used": a line of the uses in each week of the last 13 weeks."""
    go(page, board, "tools", "Tools and skills")
    skills = page.locator("section", has_text="Loaded by the agent through the Skill tool").first
    expect(skills.locator("th", has_text="Last 3 months")).to_be_visible()
    rows = skills.locator("tbody tr")
    expect(rows.first.locator(".skill-trend svg.spark polyline")).to_have_count(1)
    assert rows.first.locator(".skill-trend").get_attribute("title").endswith("uses a week")
    assert len(rows.first.locator(".skill-trend").get_attribute("title").split(" · ")) == 13


def test_a_session_of_opencode_has_its_card(page, board, monkeypatch):
    from ww.dashboard import live

    monkeypatch.setattr(live, "process_runs", lambda folder: True)
    said = {"agent": "opencode", "prompt": "Build it", "reply": "I look at it", "tmux": "oc-pane"}
    board.live.put("oc-1", "working", **said, tool="read", detail="/a.py")
    del board.live.alive["oc-1"]  # Claude Code's list does not have it
    go(page, board, "live")
    card = page.locator('.live-item[data-sid="oc-1"]')
    for text in ("OpenCode", "working", "you: Build it", "opencode: I look at it", "read", "/a.py", "shop", "oc-pane"):
        expect(card).to_contain_text(text)
    board.live.put("oc-1", "waiting", **said, tool="bash", detail="list")
    del board.live.alive["oc-1"]
    expect(card).to_contain_text("answer in the terminal")
    expect(card.locator(".live-ask").locator("button, input")).to_have_count(0)
