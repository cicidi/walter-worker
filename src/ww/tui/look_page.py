"""The sample page, `ww dashboard look`: every part of the pages in every state, drawn by the code that draws
the pages, with made-up data (ui DSGN-D). The web's is static/app/pages-look.js; a change there belongs here too.
"""
from __future__ import annotations

from textual.containers import Horizontal

from ..dashboard import look_sample as sample
from . import blocks as b
from . import board, fmt, pages


def _keys() -> Horizontal:
    from .app import Keys  # app.py has this page in its list

    made = [Keys(classes="keys"), Keys(classes="keys -focus")]
    for column in made:
        column.can_focus = False
        column.press("live")
    made[1].highlighted = made[1].get_option_index("page-memory")
    return Horizontal(*made, classes="sample-keys")


class Feature(b.Drawn):
    """What an open card says of its feature."""

    def __init__(self, s: dict):
        self.s = s

    def lines(self, width):
        return board.spec_lines(self.s, width)


def look(src, extra: dict) -> list:
    sessions = sample.SESSIONS
    most = max(s["tool_count"] for s in sessions)
    return [
        b.Head("Look", "Every part of the pages in every state. The data is made up: nothing here is one of your sessions."),
        b.Section("The left column", "The key of the open page, here Live, is pressed in: at rest, and when the column has the keyboard, with the cursor on Memory.", [b.Own(_keys)]),
        b.Sub("Sessions: the board of the Live page, by project and by state. Enter opens a card."), b.Live(sample.sessions),
        b.Section("Features", "How far a feature is, in each stage.", [b.Chart(Feature(s)) for s in sample.FEATURES]),
        b.Section("Findings and figures", None, [
            *[b.Say(text, tone) for tone, text in sample.FINDINGS],
            b.Chart(b.Ledger([(label, value, sub, b.spark([day[1 + i] for day in sample.DAYS]) if i < 2 else None) for i, (label, value, sub) in enumerate(sample.FIGURES)])),
            b.Chart(b.rich(b.pill("claude-code  ", "accent"), b.pill("opencode  ", "blue"), b.pill("active  ", "green"), b.pill("unknown")))]),
        b.Section("Charts", None, [
            b.Chart(b.Bars(sample.REASONS)),
            b.Chart(b.Columns([(day, [(one, "accent", "claude-code"), (two, "blue", "opencode")]) for day, one, two in sample.DAYS])),
            b.Chart(b.Heat(sample.HEAT)), b.Chart(b.Funnel([{"stage": stage, "value": value} for stage, value in sample.FUNNEL]))]),
        b.Section("Table", None, [b.Table(
            [b.Col("state", "State", lambda s: pages.state_label(s["state"])), b.Col("name", "Name", lambda s: b.rich(b.strong(s["name"])), grow=1), b.Col("project", "Project"),
             b.Col("tool_count", "Tool calls", lambda s: b.meter(s["tool_count"], most, fmt.n(s["tool_count"])), num=True)],
            sessions, expand=lambda s: [b.Note(s["prompt"])], title=lambda s: s["name"])]),
        b.Section("Lines and buttons", None, [
            b.SearchBar(), b.Acts([b.Act("A button", lambda: "It worked."), b.Act("One that deletes", lambda: "Nothing was deleted.", danger=True)]),
            b.Switches([(True, "A switch that is on", ["A note below it."], lambda on: "Saved."), (False, "A switch that is off", [], lambda on: "Saved.")]),
            b.Fold("A part to open", lambda: [b.Note("What was inside.")])]),
    ]
