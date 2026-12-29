"""The labels of a call (walter-worker-swarm PRD-BD; TST-DH, TST-DI)."""
from __future__ import annotations

import os

import pytest

KEY = "sk-abcdefghijklmnopqrstuvwx"


def labels(record):
    return record["role"], record["team"], record["about"]


def result(world, said):
    """What a call gave, without what changes from call to call."""
    files = {p.name: p.read_bytes() for p in (world.work / "out").iterdir() if p.name != "facts.json"}
    return said.code, files, said.out.replace(" after 1 s", " after 0 s"), [start["text"] for start in world.record()]


def test_the_labels_are_in_the_record(world):
    assert world.ww("ask", "astra", "glm", "--input", "q.md", "--out", "one", "--role", "critic", "--team", "big-group", "--about", "docs/plan.md").code == 0
    assert [(*labels(r), len(r["seats"])) for r in world.kept()] == [("critic", "big-group", "docs/plan.md", 2)]
    for file in world.asks.iterdir():
        file.unlink()
    assert world.ask("astra", "glm").code == 0
    assert [labels(r) for r in world.kept()] == [(None, None, None)]


def test_a_check_ignores_the_labels(world):
    plain, labelled = world.ww("ask", "--check", "astra"), world.ww("ask", "--check", "astra", "--role", "critic", "--about", "x" * 300)
    assert plain == labelled and not world.asks.exists()


@pytest.mark.parametrize("option, given, kept, cut", [
    ("--about", "", None, False),
    ("--about", " \n", None, False),
    ("--about", "x" * 201, "x" * 200, True),
    ("--role", "r" * 41, "r" * 40, True),
    ("--team", "one\ntwo\tthree", "one two three", False),
    ("--about", os.fsdecode(b"a \xff b"), "a   b", False),
    ("--about", KEY + " " + "y" * 190, "[已删除] " + "y" * 190, False),
    ("--about", KEY + " " + "y" * 220, "[已删除] " + "y" * 194, True),
], ids=["empty", "spaces", "201", "41", "line end", "bytes", "key", "key and long"])
def test_a_label_never_stops_a_call(world, option, given, kept, cut):
    reference = result(world, world.ask("astra"))
    world.forget()
    for file in world.asks.iterdir():
        file.unlink()
    said = world.ww("ask", "astra", "--input", "q.md", "--out", "out", option, given)
    assert result(world, said) == reference
    assert world.kept()[0][option[2:]] == kept
    assert said.err.count("\n") == cut and (option in said.err) == cut


def test_a_long_label_is_cut_and_said(world):
    said = world.ww("ask", "astra", "--input", "q.md", "--out", "out", "--role", "r" * 50, "--team", "short", "--about", "a" * 300)
    assert said.code == 0 and [line for line in said.err.splitlines()] == ["--role was cut to 40 characters", "--about was cut to 200 characters"]
