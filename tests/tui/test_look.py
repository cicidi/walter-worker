"""One look for the two dashboards: the same thing has the same color in both, and each color stands once (ui TST-F)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from rich.color import Color
from rich.style import Style
from rich.text import Text
from textual.content import Content
from textual.widgets import Button, Static

from ww import look
from ww.dashboard import app as web
from ww.dashboard import look_sample as sample
from ww.tui import blocks as b
from ww.tui import board as boards
from ww.tui import pages

from test_tui import drive, seen, settle, until

SOURCES = Path(look.__file__).parent
STATIC = SOURCES / "dashboard" / "static"
CSS = re.sub(r"/\*.*?\*/", "", (STATIC / "app.css").read_text(encoding="utf-8"), flags=re.S)
ROOT = CSS[CSS.index(":root {"):CSS.index("}")]
RULES = [([one.strip() for one in chosen.split(",")], said) for chosen, said in re.findall(r"([^{};]+)\{([^{}]*)\}", CSS)]


def css(selector: str, name: str) -> str | None:
    """The color a rule of the web page gives, by its name in the palette. The last rule for the selector counts, as in a browser."""
    found = None
    for selectors, said in RULES:
        if selector in selectors:
            for value in re.findall(rf"(?:^|[;\s]){re.escape(name)}: ([^;]+)", said):
                found = value.strip()
    named = found and re.fullmatch(r"var\(--([\w-]+)\)", found)
    return named[1] if named else found


def painted(text: Text, words: str, ground: bool = False) -> str:
    """The color these words have in a text of the terminal, or the color behind them."""
    at = text.plain.index(words)
    style = Style.parse(text.style) if isinstance(text.style, str) else text.style
    for span in text.spans:
        if span.start <= at < span.end:
            style += Style.parse(span.style) if isinstance(span.style, str) else span.style
    color: Color | None = style.bgcolor if ground else style.color
    return color.get_truecolor().hex if color else ""


def line_with(lines: list[Text], words: str) -> Text:
    return next(line for line in lines if words in line.plain)


# ── The colors stand once ────────────────────────────────────────────────────

def test_the_web_page_has_the_colors_of_the_palette():
    theirs = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6}|var\(--[\w-]+\));", ROOT))
    theirs = {name: theirs[value[6:-1]] if value.startswith("var") else value for name, value in theirs.items()}
    assert theirs == look.PALETTE


def test_no_other_file_writes_a_color():
    """Black and white, for a shadow or a shine, are no colors of the look. The tab's icon is a file of its own and cannot read a variable."""
    number = re.compile(r"(?<![&\w])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b|%23[0-9a-fA-F]{6}|\b(?:rgba?|hsla?)\([^)]*")
    allowed = re.compile(r"rgba\((0, 0, 0|255, 255, 255),|hsl\(var\(--tag-hue")
    found = []
    for path in sorted(p for folder in ("tui", "dashboard") for p in (SOURCES / folder).rglob("*") if p.suffix in (".py", ".tcss", ".css", ".js", ".html")):
        text = path.read_text(encoding="utf-8")
        text = text.replace(ROOT, "") if path.name != "app.css" else text.replace(text[text.index(":root {"):text.index("}")], "")
        found += [(path.name, hit) for hit in number.findall(text) if not allowed.match(hit)]
    icon = "%23" + look.PALETTE["clay"][1:]
    assert [(name, hit) for name, hit in found if (name, hit.lower()) != ("index.html", icon)] == []


# ── A thing has one color in both ────────────────────────────────────────────

def test_the_states():
    for state, color in look.STATE.items():
        assert (css(f".live-{state}", "color") or css(".live", "color")) == color, state
        assert painted(pages.state_label(state), pages.STATE[state]) == b.TONE[color], state
    for state in ("working", "waiting", "ready"):
        assert css(f'.by-state [data-column="{state}"]', "border-top-color") == look.STATE[state]
    assert len({look.STATE[s] for s in boards.COLUMNS}) == 4 and "brick" not in look.STATE.values()  # four states, and none is red


@pytest.mark.parametrize("feature", sample.FEATURES, ids=lambda s: s["spec"]["stage"])
def test_a_stage_and_the_kinds_of_its_documents(feature):
    spec = feature["spec"]
    script = (STATIC / "app" / "pages-core.js").read_text(encoding="utf-8")
    alias = {new or quoted: like for quoted, new, like in re.findall(r'(?:"([\w-]+)"|(\w+)): \["[\w ]+", "([\w-]+)"\]', script[script.index("const ALIAS"):script.index("const SPEC_KINDS")])}
    assert set(alias) | set(boards.SPEC_KINDS) | {"local"} == set(look.KIND)
    lines = boards.spec_lines(feature, 60)
    assert css(f'.spec-stage[data-stage="{spec["stage"]}"]', "--hue") == look.STAGE[spec["stage"]]
    assert painted(lines[0], spec["stage"]) == b.TONE[look.STAGE[spec["stage"]]]
    for kind in ("local", *(d["type"] for d in spec["documents"])):
        assert css(f'.tile[data-kind="{alias.get(kind, kind)}"]', "--hue") == look.KIND[kind], kind
        name = "AGENTS.local.md" if kind == "local" else kind
        assert painted(line_with(lines[1:], f" {name} "), name) == b.TONE[look.KIND[kind]], kind


def test_the_counts_of_a_feature():
    building = next(spec for spec in sample.SPECS if spec["stage"] == "building")
    lines = boards.spec_lines({"spec": {**building, "questions": {"total": 6, "answered": 4, "blocking": 1}}, "rules": {}, "documents": {}}, 60)
    for words, stands in (("9 decisions", "decisions"), ("4 questions confirmed", "done"), ("2 not confirmed", "open"), ("1 blocking", "failed")):
        assert css(".chip" if stands == "decisions" else f".chip.is-{stands}", "--hue") == look.CHIP[stands]
        assert painted(line_with(lines, words), words) == b.TONE[look.CHIP[stands]]
    tasks, bar, tests, second = lines[-4:]
    for line, words, stands in ((tasks, "3 done", "done"), (tasks, "2 in progress", "doing"), (tests, "1 failed", "failed")):
        assert css(f".quest-text .is-{stands}", "color") == look.PROGRESS[stands]
        assert css(f".quest-bar > .is-{stands}", "background") == look.PROGRESS_BAR[stands]
        assert painted(line, words) == b.TONE[look.PROGRESS[stands]]
    assert css(".quest-bar > i", "background") == look.PROGRESS_BAR[""]
    assert [Style.parse(span.style).color.name for span in bar.spans] == [b.TONE[look.PROGRESS_BAR[stands]] for stands in ("done", "doing", "", "")]
    assert b.TONE["brick"] in [span.style for span in second.spans]


def test_the_items_of_the_status_block():
    for item, color in look.STATUS.items():
        assert css(".sl-feature" if item == "feature" else f'.sl-item [data-live="{item}"]', "color") == color, item
    for level, color in look.LEVEL.items():
        assert css(f'.live-status [data-stage="{level}"]', "color") == color, level
    assert css(".live-status", "color") == "ink-2" and css(".sl-label", "color") == "ink-3"
    s = next(s for s in sample.SESSIONS if s["name"] == "which colors")
    lines = [Text("  ").join(items) for items in boards.status_items(s)]
    want = [{"Opus 5": "claude", "max": "lilac", "91%": "rose", "$12.40": "rose", "104": "crayon", "1,520": "ink-2", "model": "ink-3"},
            {"shop": "sky", "checkout": "crayon", "3h10m": "rose", "9.0 s": "rose"},
            {"feat/checkout": "forest", "+2,400": "forest", "−1,800": "rose", "/home/you/code": "clay", "which colors#": "ink-3"}]
    for line, words in zip(lines, want):
        for word, color in words.items():
            assert painted(line, word) == b.TONE[color], word
    assert painted(Text(" ").join(boards.status_items({**s, "spec": None})[1]), "none") == b.TONE["rose"]


def contrast(one: str, other: str) -> float:
    def light(color: str) -> float:
        parts = [int(b.TONE[color][i:i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(share * (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4) for share, p in zip((0.2126, 0.7152, 0.0722), parts))
    dark, bright = sorted((light(one), light(other)))
    return (bright + 0.05) / (dark + 0.05)


def test_each_side_of_the_talk_has_its_colors():
    """TST-N: a ground for each side, unlike the other and unlike a card, chosen or not; the words can be read on it."""
    for side, edge in (("you", "border-right"), ("claude", "border-left")):
        words, ground, bar = look.SIDE[side]
        assert css(f".live-{side}", "color") == words and css(f".live-{side}", "background") == ground
        assert css(f".live-{side}", edge) == f"3px solid var(--{bar})"
        assert contrast(words, ground) >= 4.5, side
    assert css(".live-you", "font-style") == "italic" and css(".live-claude", "font-style") is None
    grounds = [look.PALETTE[ground] for _, ground, _ in look.SIDE.values()]
    assert len({*grounds, look.PALETTE["ocean-700"], look.PALETTE["ocean-500"]}) == 4


def test_the_sample_has_every_kind_of_talk():
    talks = [(s["prompt"] or "", s["reply"] or "") for s in sample.SESSIONS]
    assert any(you and claude for you, claude in talks) and any(bool(you) != bool(claude) for you, claude in talks)
    assert any(len(claude) > 300 for _, claude in talks)  # longer than a folded card shows
    assert any(re.search("[\u4e00-\u9fff]", you) and re.search("[\u4e00-\u9fff]", claude) for you, claude in talks)


def test_the_words_of_both_sides_and_the_marks_of_a_card():
    lead = next(s for s in sample.SESSIONS if s["lead"])
    lines = boards.Face(lead, sample.SESSIONS, False).lines(60)
    assert painted(line_with(lines, "you: "), "you: ") == b.TONE["you"] and painted(line_with(lines, "claude: "), "claude: ") == b.TONE["claude-ink"]
    assert css('.live-item [data-live="team"]', "color") == "lilac" and painted(line_with(lines, "lead · 2"), "lead · 2") == b.TONE["lilac"]
    assert css(".tmux-tag", "color") == "tag-ink"
    assert css(".tmux-tag", "background") == f"hsl(var(--tag-hue) {look.TAG[0]}% {look.TAG[1]}%)"
    assert look.tag("shop") == "#774122"  # hsl(22, 55%, 30%): the hue that `tmuxTag` of the web page makes of this name


def test_the_project_stands_on_a_ground_of_one_color():
    for selector in ('.live-board:not(.by-state) .live-name', '.live-head [data-live="place"]'):
        assert css(selector, "background") == "project" and css(selector, "color") == "project-ink"
    by_project = boards.Board._project("shop", [("shop", "", sample.SESSIONS)])
    on_the_card = line_with(boards.Face(sample.SESSIONS[0], sample.SESSIONS, False).lines(60), " shop ")
    for text in (by_project, on_the_card):
        assert painted(text, "shop") == b.TONE["project-ink"] and painted(text, "shop", ground=True) == b.TONE["project"]
    assert contrast("project", "project-ink") >= 4.5


def test_the_tones_of_the_charts():
    for tone in ("accent", "blue", "green", "red", "yellow", "muted"):
        assert css(f".fill-{tone}", "background") == look.TONE[tone]
    for tone in ("good", "warn", "bad"):
        assert css(f".tone-{tone} .dot", "background") == look.TONE[tone]
    assert css(".dot", "background") == look.TONE["plain"]
    assert [css(".heat-cell" + (f".lv{i}" if i else ""), "background") for i in range(6)] == look.HEAT


# ── The terminal leaves nothing out ──────────────────────────────────────────

SHOWS = {  # what the web page puts in a card (`liveItem`, `STATUS_LINES`) → the words the terminal's card has for it, and the session that has it
    "tab": ("desk", "which colors"), "place": ("shop-checkout", "which colors"), "state": ("● working", "invoices lead"), "name": ("invoices lead", "invoices lead"), "project": ("shop", "invoices lead"),
    "tmux-name": ("shop ·", "invoices lead"), "tmux-position": ("· screen 1", "invoices lead"),
    "agent": ("Codex", "export"), "team": ("lead · 2 teammates", "invoices lead"), "task": ("task: Write an invoice as a PDF", "export"), "prompt": ("you: Build the invoices.", "invoices lead"),
    "reply": ("claude: The export is with export.", "invoices lead"), "doing": ("Bash pytest tests/invoices", "invoices lead"), "ask": ("pip install a-pdf-library", "export"),
    "spec": ("building", "invoices lead"), "model": ("model Opus 5", "invoices lead"), "effort": ("effort high", "invoices lead"), "context": ("30%", "invoices lead"),
    "cost": ("cost $0.84", "invoices lead"), "prompts": ("turns 12", "invoices lead"), "tool_count": ("tool calls 240", "invoices lead"), "feature": ("feature invoices", "invoices lead"),
    "start": ("start ", "invoices lead"), "elapsed": ("elapsed 21m", "invoices lead"), "avg_api": ("avg_api 1.8 s", "invoices lead"), "branch": ("branch main", "invoices lead"),
    "asks": ("codex gpt-6.3-astra · critic · ", "invoices lead"),
    "changed": ("claude_change +310/−42", "invoices lead"), "folder": ("folder /home/you/code/shop", "invoices lead"), "session": ("session invoices lead#sample-i", "invoices lead"),
}


def test_every_item_of_a_web_card_is_on_the_card_of_the_terminal(board):
    script = (STATIC / "app" / "pages-core.js").read_text(encoding="utf-8")
    card = script[script.index("const STATUS_LINES"):script.index("// What a waiting session asks")]
    theirs = (
        set(re.findall(r'liveSlot\("([\w-]+)"', card))
        | set(re.findall(r'\["[^"]+", "[^"]*", "([\w-]+)"\]', card))
        | set(re.findall(r'"data-live": "([\w-]+)"', card))
    )
    assert theirs == set(SHOWS)

    async def steps(app, pilot):
        app.query_one("#views").query(Button)[1].press()  # by state a card names its project itself
        await until(pilot, lambda: len(app.query("#columns .card")) == 8)  # a closed session has no column
        for card in app.query(boards.Card):
            card.action_fold()
        await settle(app, pilot)
        for item, (words, name) in SHOWS.items():
            card = next(c for c in app.query(boards.Card) if c.s["name"] == name)
            texts = [Content.from_markup(title).plain for title in (card.border_title, card.border_subtitle)]
            for part in card.query(Static):
                texts += ["".join(s.text for s in part.render_line(y)) for y in range(part.size.height)]
            assert words in " ".join(" ".join(texts).split()), item
    drive(steps, size=(320, 200), start="look")


@pytest.mark.parametrize("size", [(160, 50), (80, 24)], ids=["wide", "80x24"])
def test_the_sample_page_shows_every_part(board, size):
    async def steps(app, pilot):
        words = " ".join(seen(app).split())
        for state in look.STATE:
            assert pages.STATE[state] in words, state
        for word in [*look.STAGE, "wait for you", "Tallest bar", "Sessions that looked memory up", "A switch that is on", "One that deletes"]:
            assert word in words, word
        assert len(app.screen.query(".sample-keys .keys")) == 2
        assert app.screen.query_one("#nav").highlighted is None  # it is not in the left column
        app.action_step(1)
        await settle(app, pilot)
        assert app.path == "live"
    drive(steps, size=size, start="look")


def test_the_web_has_the_same_sample(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    client = TestClient(web.app)
    way = client.get("/dashboard/look", follow_redirects=False)
    assert way.status_code == 307 and way.headers["location"] == "/dashboard/#/look"
    given = client.get("/api/v2/look").json()
    assert given["sessions"] == json.loads(json.dumps(sample.SESSIONS)) and given["features"] == json.loads(json.dumps(sample.FEATURES))
    assert {s["spec"]["stage"] for s in given["features"]} == set(look.STAGE) and {s["state"] for s in given["sessions"]} == set(look.STATE)


def test_the_samples_with_asked_models(board):
    """The same two as on the sample page of the web (walter-worker-swarm TST-EP)."""
    async def steps(app, pilot):
        texts = {}
        for card in app.query(boards.Card):
            part = card.query_one(".asked", Static)
            texts[card.s["name"]] = ["".join(s.text for s in part.render_line(y)).strip() for y in range(part.size.height)]
        assert re.fullmatch(r"codex gpt-6\.3-astra · critic · \d+m \d\ds", texts.pop("invoices lead")[0])
        assert texts.pop("which colors") == ["asked models: 2 running, 1 failed, 1 done"]
        assert not any(texts.values())
    drive(steps, size=(200, 200), start="look")
