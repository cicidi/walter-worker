"""The models a session asked with `ww ask`, on its card of the Live page (walter-worker-swarm PRD-BG; TST-EJ to TST-EL)."""
from __future__ import annotations

import re

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from test_look_page import painted  # noqa: E402
from test_pages import go  # noqa: E402
from ww import look  # noqa: E402

ASTRA, OPUS, GLM = "codex gpt-6.3-astra", "claude claude-opus-5-6", "opencode glm-5.4"
TIME = r"(?:\d+h \d\dm|\d+m \d\ds|\d+s)"


def card(page, sid):
    return page.locator(f'.live-item[data-sid="{sid}"]')


def lines(page, sid) -> list[str]:
    return card(page, sid).locator(".live-asks > div").all_text_contents()


def opened(page, sid):
    card(page, sid).locator(".live-toggle").click()
    expect(card(page, sid)).to_have_class(re.compile("is-open"))


def seconds(line: str) -> int:
    minutes, rest = re.search(r"(\d+)m (\d\d)s$", line).groups()
    return int(minutes) * 60 + int(rest)


def test_a_running_line_counts(page, board):
    board.live.put("one")
    board.asks.put("one", 130, ("codex", "running"))
    go(page, board, "live")
    line = card(page, "one").locator(".live-asked")
    expect(line).to_have_text(re.compile(rf"^{re.escape(ASTRA)} · critic · 2m 1\ds$"))
    before = seconds(line.text_content())
    page.evaluate("""() => { for (const el of document.querySelectorAll('.live-item, .live-asked')) el.kept = true; }""")
    page.wait_for_timeout(3000)
    assert 2 <= seconds(line.text_content()) - before <= 4
    assert page.evaluate("""() => [...document.querySelectorAll('.live-item, .live-asked')].map((el) => el.kept)""") == [True, True]


@pytest.mark.parametrize("seat, says", [(("codex", "done", 185), "done in 3m 05s"), (("codex", "failed", 4, "not logged in"), "failed: not logged in")], ids=["done", "failed"])
def test_a_line_changes_by_itself(page, board, seat, says):
    board.live.put("one")
    call = board.asks.put("one", 186, ("codex", "running"))
    go(page, board, "live")
    opened(page, "one")
    expect(card(page, "one").locator(".live-asked")).to_have_text(re.compile(rf"{TIME}$"))
    board.asks.put("one", 186, seat, call=call)
    expect(card(page, "one").locator(".live-asked")).to_have_text(f"{ASTRA} · critic · {says}", timeout=8000)


def test_four_calls_at_once(page, board):
    board.live.put("one")
    for role in ("critic", None, "judge", "critic"):
        board.asks.put("one", 5, ("opencode", "running"), role=role)
    go(page, board, "live")
    opened(page, "one")
    expect(card(page, "one").locator(".live-asks > div")).to_have_count(4)
    assert [re.sub(TIME + "$", "", line) for line in lines(page, "one")] == [f"{GLM} · critic · ", f"{GLM} · judge · ", f"{GLM} · ", f"{GLM} · critic · "]


def test_a_folded_card_has_at_most_four_lines(page, board):
    board.asks.six(board.live)
    go(page, board, "live")
    expect(card(page, "card-A").locator(".live-asks > div")).to_have_count(4)
    *own, last = lines(page, "card-A")
    assert all(re.fullmatch(rf"{re.escape(ASTRA)} · critic · {TIME}", line) for line in own) and last == "asked models: 1 more running, 10 done"
    running, failed = lines(page, "card-B")
    assert running.startswith(f"{ASTRA} · critic · 50m") and failed == f"{GLM} · critic · failed: not logged in"
    assert lines(page, "card-C") == ["asked models: 1 done"]
    assert lines(page, "card-E") == [f"{ASTRA} · critic · failed: broken off"]
    assert lines(page, "card-F") == [] and card(page, "card-F").locator(".live-asks").bounding_box()["height"] == 0


def test_a_waiting_card_has_one_line(page, board):
    board.asks.six(board.live, "waiting")
    go(page, board, "live")
    expect(card(page, "card-A").locator(".live-asks > div")).to_have_text(["asked models: 4 running, 10 done"])
    assert lines(page, "card-B") == ["asked models: 1 running, 1 failed"] and lines(page, "card-F") == []
    opened(page, "card-A")
    expect(card(page, "card-A").locator(".live-asks > div")).to_have_count(13)
    page.keyboard.press("Escape")
    expect(card(page, "card-A").locator(".live-asks > div")).to_have_count(1)


def test_an_open_card_has_at_most_twelve(page, board):
    board.asks.six(board.live)
    go(page, board, "live")
    opened(page, "card-D")
    expect(card(page, "card-D").locator(".live-asks > div")).to_have_count(13)
    found = lines(page, "card-D")
    assert found[-1] == "asked models: 3 more done" and found[3] == f"{OPUS} · critic · done in 1m 00s"


def test_the_order_of_the_lines(page, board):
    board.asks.six(board.live)
    go(page, board, "live")
    expect(card(page, "card-A").locator(".live-asks > div")).to_have_count(4)
    times = [seconds(line) for line in lines(page, "card-A")[:3]]
    assert times == sorted(times) and times[0] < 200  # the newest call first
    opened(page, "card-D")
    expect(card(page, "card-D").locator(".live-asks > div")).to_have_count(13)
    states = [line.split(" · ")[-1].split()[0].rstrip(":") for line in lines(page, "card-D")[1:12]]
    assert states == ["failed"] * 2 + ["done"] * 9
    opened(page, "card-B")
    expect(card(page, "card-B").locator(".live-asks > div")).to_have_count(4)
    assert [line.split(" · ")[-1] for line in lines(page, "card-B")[1:]] == ["failed: not logged in", "failed: not ready", "done in 1s"]


ROLE = "<b>loud</b>\x1b[31m reader of the whole text"


@pytest.fixture
def narrow(page, board):
    """A narrow window, and a session with two equal seats, a role that would steer a page or a terminal, and a long name of a model."""
    board.live.put("one", tool="Bash", detail="pytest", reply="ok")
    board.asks.put("one", 130, ("codex", "running"), ("codex", "running"), role=ROLE)
    board.asks.put("one", 200, ("opencode", "failed", 4, "another model answered"), role=ROLE, model_asked="m" * 60)
    board.asks.put("one", 300, ("claude", "done", 185), role=ROLE)
    page.set_viewport_size({"width": 320, "height": 900})
    go(page, board, "live")
    opened(page, "one")
    expect(card(page, "one").locator(".live-asked")).to_have_count(4)
    return card(page, "one")


def test_the_lines_stand_before_the_status_block(narrow):
    top = {name: narrow.locator(at).bounding_box()["y"] for name, at in (("doing", '[data-live="doing"]'), ("asks", ".live-asks"), ("status", ".live-status"))}
    assert top["doing"] < top["asks"] < top["status"]


def test_a_role_is_shown_as_text(narrow):
    first, second, *_ = narrow.locator(".live-asked").all_text_contents()
    assert re.sub(TIME + "$", "", first) == re.sub(TIME + "$", "", second) and "<b>loud</b> [31m reader" in first
    assert narrow.locator(".live-asks b").count() == 0
    text = narrow.locator(".live-asks").text_content()
    assert not re.search("\x1b|xhigh|471[12]|seat-", text)


def test_the_state_is_never_cut_on_the_page(page, narrow):
    right = narrow.bounding_box()["x"] + narrow.bounding_box()["width"]
    for state, color in {"running": look.STATE["working"], "done": look.STATE["ready"], "failed": look.CHIP["failed"]}.items():
        for el in narrow.locator(f'.asked-state[data-state="{state}"]').all():
            assert el.evaluate("(el) => el.scrollWidth <= el.clientWidth") and el.bounding_box()["x"] + el.bounding_box()["width"] <= right
            assert painted(el) == look.PALETTE[color]
    failed = narrow.locator(".live-asked", has_text="mmm")
    for spacing in ("0", "0.5px"):  # each machine has its own font; in a wide one even the tool gives way in this window
        page.add_style_tag(content=f".live-asked {{ letter-spacing: {spacing} }}")
        (tool, whole), (model, _), (role, all_of_it), (state, needed) = failed.evaluate("(el) => [...el.children].map((part) => [part.clientWidth, part.scrollWidth])")
        assert state == needed and model == 0 and role < all_of_it  # the model is cut first, then the role
        assert tool == whole or role == 0  # and the tool only when nothing is left of the role
