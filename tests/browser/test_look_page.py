"""The sample page of the web dashboard in a real browser: what is painted is what look.py says (ui TST-F)."""
from __future__ import annotations

import re

from playwright.sync_api import expect

from ww import look


def painted(element, name: str = "color") -> str:
    """A color of an element as the browser paints it."""
    parts = re.findall(r"[\d.]+", element.evaluate(f"(el) => getComputedStyle(el).{name}"))
    return "#" + "".join(f"{round(float(p)):02x}" for p in parts[:3])


def test_the_sample_page_is_painted_in_the_colors_of_the_look(page, board):
    page.goto(f"{board.url}/dashboard/look")
    expect(page.locator("#main h1")).to_have_text("Look")
    assert page.url == f"{board.url}/dashboard/#/look"
    expect(page.locator("#nav [aria-current=page]")).to_have_count(0)  # it is not in the left column
    rest, held = page.locator(".nav-sample").all()  # the left column at rest, and with the keyboard on Memory
    for column, cursor in ((rest, []), (held, ["Memory"])):
        keys = column.locator("li a").all()
        assert [key.inner_text() for key in keys if painted(key, "backgroundColor") == look.PALETTE["key-down"]] == ["Live"]
        assert [key.inner_text() for key in keys if painted(key, "backgroundColor") == look.PALETTE["key-cursor"]] == cursor
        expect(column.locator("[aria-current=page]")).to_have_text("Live")
    cards = page.locator(".live-item")
    expect(cards).to_have_count(9)
    for state, color in look.STATE.items():
        assert painted(page.locator(f"td .live-{state}").first) == look.PALETTE[color], state
    for stage, color in look.STAGE.items():
        assert painted(page.locator(f'.spec-stage[data-stage="{stage}"]').first) == look.PALETTE[color], stage
    project = page.locator(".live-name", has_text="shop").first
    assert (painted(project), painted(project, "backgroundColor")) == (look.PALETTE["project-ink"], look.PALETTE["project"])
    for name in ("shop", "desk", "notes"):
        assert painted(page.locator(".tmux-tag", has_text=name).first, "backgroundColor") == look.tag(name), name
    page.get_by_role("button", name="By state").click()
    expect(cards).to_have_count(8)  # a closed session has no column
    project = cards.first.locator('.live-head [data-live="place"]')
    assert (painted(project), painted(project, "backgroundColor")) == (look.PALETTE["project-ink"], look.PALETTE["project"])


def test_an_answer_on_the_sample_page_reaches_nobody(page, board):
    page.goto(f"{board.url}/dashboard/look")
    card = page.locator(".live-item", has_text="which colors")
    card.get_by_role("button", name="2. Blue").click()
    expect(card.locator(".live-ask-note")).to_have_text("The session is no longer in its tmux pane.")
    page.errors = [e for e in page.errors if "409" not in e]


def test_the_samples_with_asked_models(page, board):
    page.goto(f"{board.url}/dashboard/look")
    lines = page.locator(".live-asks > div")
    expect(lines).to_have_count(2)  # no other sample asked a model
    expect(page.locator(".live-item", has_text="invoices lead").locator(".live-asks > div").first).to_have_text(re.compile(r"^codex gpt-6\.3-astra · critic · \d+m \d\ds$"))
    expect(page.locator(".live-item", has_text="which colors").locator(".live-asks > div")).to_have_text(["asked models: 2 running, 1 failed, 1 done"])
