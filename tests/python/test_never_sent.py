"""The standard input as a file that is never sent, also where its place cannot be read (walter-worker-swarm PRD-BQ; TST-LQ)."""
from __future__ import annotations

import sys

import pytest

from ww import never_sent


def _no_place(fd):
    raise OSError("no place")


@pytest.mark.parametrize("name, place", [(".env.local", True), (".env.local", False), ("notes.md", False)])
def test_a_file_as_the_standard_input(world, monkeypatch, name, place):
    """By its place it is judged like a named file; without one, as on a system that cannot say it, it is never sent."""
    file = world.work / name
    file.write_text("TOKEN=1\n")
    if not place:
        monkeypatch.setattr(never_sent, "place_of", _no_place)
    with open(file) as given:
        monkeypatch.setattr(sys, "stdin", given)
        assert never_sent.holds_input()


def test_an_ordinary_file_as_the_standard_input_goes_on(world, monkeypatch):
    file = world.work / "notes.md"
    file.write_text("A plan\n")
    with open(file) as given:
        monkeypatch.setattr(sys, "stdin", given)
        assert not never_sent.holds_input()
