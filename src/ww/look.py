"""The look of the two dashboards: each color once, and what it stands for (ui DSGN-D).

The terminal takes its colors from here. The web page keeps the same ones as
variables in dashboard/static/app.css, because that is a plain file;
tests/tui/test_look.py compares the two and fails when one differs.

PALETTE names the colors. Every other table says which of them a thing has.
"""
from __future__ import annotations

import colorsys

PALETTE = {
    # grounds, from the darkest to the lightest, and lines
    "ocean-900": "#081a2b", "ocean-800": "#0b2034", "ocean-700": "#102d46", "ocean-600": "#163a5a", "ocean-500": "#1f4567",
    "line": "#1c3f5f", "line-strong": "#2d5b86",
    # text, from the strongest to the weakest
    "ink": "#eef3f8", "ink-2": "#a9bdd0", "ink-3": "#7c97b1",
    # hues
    "clay": "#d98a3a", "clay-dim": "#9a6128", "crayon": "#f2c94c", "forest": "#86b573", "forest-dim": "#4f7a45", "brick": "#d9725f",
    "sky": "#8cc0ee", "sky-dim": "#3b6f9c", "rose": "#ee8f7d", "mint": "#6fc7b8", "lilac": "#b9a8ea", "apricot": "#eba75f",
    "bark": "#b98d63", "claude": "#d97757", "you": "#ffffff", "tag-ink": "#f4f7fa",
    "you-ground": "#254059", "claude-ground": "#38333c", "claude-ink": "#eea183",
    "key-down": "#050f1a", "key-dark": "#01050a",
    "heat-1": "#4a3a2c", "heat-2": "#7d5229", "heat-3": "#b06e2a",
}
PALETTE["project"], PALETTE["project-ink"] = PALETTE["clay"], PALETTE["ocean-900"]  # the ground of a project's name, and the name on it
# The keys of the left column: a key, its lit edges ("key-dark" are the others), and the ground of the one pressed in ("key-down");
# then the key the cursor of the keyboard stands on, and its name.
PALETTE["key"], PALETTE["key-light"] = PALETTE["ocean-600"], PALETTE["sky-dim"]
PALETTE["key-cursor"], PALETTE["key-cursor-ink"] = PALETTE["clay"], PALETTE["ocean-900"]

STATE = {"working": "sky", "waiting": "crayon", "ready": "forest", "idle": "ink-3", "unknown": "ink-3", "ended": "ink-3"}
STAGE = {"requirements": "lilac", "design": "lilac", "research": "lilac", "planned": "mint", "building": "sky", "testing": "crayon", "done": "forest"}
KIND = {"local": "crayon", "prd": "sky", "design": "lilac", "impl-plan": "mint", "test-plan": "forest", "decision-history": "apricot",
        # the kinds of a research feature look like the kind that does the same work for software
        "proposal": "sky", "synthesis": "lilac", "monitoring-plan": "mint", "verification": "forest", "judgment-log": "apricot", "spec": "lilac"}
# The counts beside the documents: the decisions, and the questions by how they stand.
CHIP = {"decisions": "apricot", "done": "forest", "open": "crayon", "failed": "rose"}
# Tasks and tests: the words, and the stretch of the bar. One not named here has the first color.
PROGRESS = {"": "ink-2", "done": "forest", "doing": "sky", "failed": "rose"}
PROGRESS_BAR = {"": "ocean-500", "done": "forest", "doing": "sky", "failed": "brick"}
# What was said last on a card: the words of each side, the ground they stand on, and the bar at its edge.
SIDE = {"you": ("you", "you-ground", "sky"), "claude": ("claude-ink", "claude-ground", "claude")}
# The status block: an item not named here is ink-2, or has the color of its level.
STATUS = {"project": "sky", "feature": "crayon", "model": "claude", "start": "ink-3", "session": "ink-3", "branch": "forest", "folder": "clay"}
LEVEL = {"low": "forest", "mid": "crayon", "high": "clay", "full": "rose", "max": "lilac"}
# The tones a page gives to a bar, a finding or a label.
TONE = {"accent": "clay", "blue": "sky", "green": "forest", "red": "brick", "yellow": "crayon", "muted": "ink-3",
        "good": "forest", "warn": "crayon", "bad": "brick", "plain": "ink-3"}
HEAT = ["ocean-700", "heat-1", "heat-2", "heat-3", "clay", "crayon"]  # from no prompt to the most

TAG = (55, 30)  # saturation and lightness of the ground of a tmux session's name, in percent


def tint(color: str, share: float, ground: str = "ocean-700") -> str:
    """`share` percent of a color over a ground, for a label on a ground of its own color (the web's color-mix)."""
    def parts(name: str) -> list[int]:
        return [int(PALETTE[name][i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(c * share / 100 + g * (1 - share / 100)):02x}" for c, g in zip(parts(color), parts(ground)))


def tag(name: str) -> str:
    """The ground of a tmux session's name. It comes from the name, as in `tmuxTag` of the web page."""
    hue = 0
    for c in name:
        hue = (hue * 31 + ord(c)) % 360
    return "#" + "".join(f"{round(part * 255):02x}" for part in colorsys.hls_to_rgb(hue / 360, TAG[1] / 100, TAG[0] / 100))
