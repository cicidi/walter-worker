"""A table that no longer fits the settings, or that somebody else wrote (walter-worker-swarm PRD-BM; TST-JX, TST-JY)."""
from __future__ import annotations

import io
import json
import os

import pytest

from team_world import FABLE, THREE


@pytest.fixture
def three(team):
    team.settings({"ask": {"seats": {"extra": "codex:gpt-6.3-astra@high"}, "teams": {"three": {**THREE, "extra": "extra"}}}})
    team.begin("--team", "three")
    return team


@pytest.mark.parametrize("now", ["opencode:openai/gpt-6.3-astra@high", "codex:gpt-6-luna@high", "codex:gpt-6.3-astra@low", "opencode:other/gpt-6.3-astra@high", None])
def test_a_changed_seat_stops_a_step(three, now):
    three.settings({"ask": {"seats": {"extra": now} if now else {}}})
    said = three.step("extra")
    assert said.code == 2 and "extra" in said.err and "openai/gpt-6.3-astra@high" in said.err and "new run" in said.err, said.err
    assert (now or "no seat").partition(":")[2].partition("/")[2] in said.err and three.record() == [] and three.steps() == []


def test_a_seat_that_changes_while_the_text_is_read(three):
    """The seats that were compared with the table are asked, also when the settings change while `--input -` is read."""
    class Changing(io.BytesIO):
        def read(self, size=-1):
            if size:  # click looks with read(0) whether the stream gives bytes
                three.settings({"ask": {"seats": {"extra": "claude:claude-fable-5-2@high"}, "teams": {"three": {**THREE, "extra": "extra"}}}})
            return super().read(size)

    said = three.step("extra", file="-", input=Changing(b"What is a good name for a boat?"))
    assert said.code == 0, said.err
    assert [start["tool"] for start in three.record()] == ["codex"]


def test_only_the_provider_changed(team):
    team.settings({"ask": {"seats": {"router": "opencode:deepseek/deepseek-v4-pro"}}})
    team.begin("--role", "critic=router")
    team.settings({"ask": {"seats": {"router": "opencode:zai-coding-plan/deepseek-v4-pro"}}})
    said = team.step("critic")
    assert said.code == 2 and "deepseek/deepseek-v4-pro" in said.err and "zai-coding-plan/deepseek-v4-pro" in said.err and team.steps() == []


def test_another_team_does_not_reach_a_run(three):
    seats = {"extra": "codex:gpt-6.3-astra@high"}
    three.settings({"ask": {"seats": seats}})
    assert three.step("extra").code == 0
    three.settings({"ask": {"seats": seats, "team": "big-group"}})
    assert three.step("critic").code == 0
    three.settings({"ask": {"seats": {**seats, "opus": f"claude:{FABLE}"}}})
    assert three.step("test-plan").code == 0


# ── TST-JY ──────────────────────────────────────────────────────────────────


def seat(name, tool="codex", provider="openai", model="gpt-6.3-astra", level="high"):
    return {"seat": name, "tool": tool, "provider": provider, "model": model, "level": level}


def in_roles(**roles):
    return lambda table: table["roles"].update(roles)


FOREIGN = {
    "a model": in_roles(critic=[seat("codex:gpt-6.3-astra@high")]), "a program": in_roles(critic=[seat("astra", tool="/work/codex")]),
    "another model": in_roles(critic=[seat("astra", model="gpt-6-luna")]), "a level that is none": in_roles(critic=[seat("astra", level=7)]),
    "no model": in_roles(critic=[{"seat": "astra"}]), "no seat": in_roles(critic=[]), "a seat twice": in_roles(critic=[seat("astra")] * 2),
    "the critic is the author": in_roles(main=[seat("fable", "claude", "anthropic", FABLE)]), "no main": lambda table: table["roles"].pop("main"),
    "two in main": lambda table: table["roles"]["main"].append(seat("astra")),
    **{f"texts {value!r}": (lambda table, value=value: table.update(texts=value)) for value in (0, 101, 100000, "12", True, None)},
    "no texts": lambda table: table.pop("texts"), **{f"minutes {value}": (lambda table, value=value: table.update(minutes=value)) for value in (0, 99999)},
}


@pytest.mark.parametrize("how", FOREIGN)
def test_a_foreign_table_brings_in_nothing(three, how):
    table = three.table()
    FOREIGN[how](table)
    (three.run / "team.json").write_text(json.dumps(table))
    said = three.step("critic")
    assert said.code == 2 and "No such command" not in said.err and "Traceback" not in said.err and three.record() == [] and three.steps() == [], said.err


def test_the_words_of_the_table_are_not_believed(three):
    three.opus.says(FABLE)
    said = three.step("critic")
    assert said.code == 2 and FABLE in said.err and "new run" in said.err
    three.opus.says("claude-opus-5-6")
    table = three.table()
    table["roles"]["../../out"] = table["roles"]["critic"]
    (three.run / "team.json").write_text(json.dumps(table))
    outside = set(three.world.top.iterdir()) | set(three.work.iterdir())
    assert three.step("../../out").code == 0 and set(three.world.top.iterdir()) | set(three.work.iterdir()) == outside and len(three.steps()) == 1


@pytest.mark.parametrize("text", ["", "{", "[]", "[" * 50_000_000, "null", '{"team": "three"}', '{"team": 3, "roles": {"main": 4}}'], ids=lambda text: text[:20] or "empty")
def test_a_damaged_table_is_refused(three, text):
    (three.run / "team.json").write_text(text)
    said = three.step("critic")
    assert said.code == 2 and "team.json" in said.err and "Traceback" not in said.err and len(said.err) < 1000 and three.steps() == []


def test_a_table_behind_a_link_or_a_pipe_is_refused(three):
    os.rename(three.run / "team.json", three.work / "table.json")
    (three.run / "team.json").symlink_to(three.work / "table.json")
    assert "ordinary file" in three.step("critic").err
    (three.run / "team.json").unlink()
    os.mkfifo(three.run / "team.json")
    assert "ordinary file" in three.step("critic").err and three.steps() == []
