"""Switching off a model or a provider (walter-worker-swarm PRD-AX; TST-CN)."""
from __future__ import annotations

import pytest

from ask_world import LEVELS, model, real_list

ASTRA, BY_OPENCODE, V9, V4 = "gpt-6.3-astra", "opencode:opencode/gpt-6.3-astra", "opencode:deepseek/deepseek-v9", "deepseek/deepseek-v4-pro"
OPUS = "claude-opus-5-6"
#: The entry, the seats it stops, and the seats it leaves alone.
ENTRIES = {
    "openai/gpt-6.3-astra": (["astra"], ["deepseek", BY_OPENCODE]), "openai": (["astra"], ["deepseek", BY_OPENCODE]),
    ASTRA: (["astra", BY_OPENCODE, f"openrouter/openai/{ASTRA}", f"deepseek/{ASTRA}@us"], ["deepseek", f"{ASTRA}-mini"]),
    "DeepSeek": (["deepseek"], ["astra", BY_OPENCODE]), "both": (["both/some-model", "deepseek/both"], ["astra", "deepseek"]),
    "deepseek/deepseek-v9": ([V9], ["astra", "deepseek"]),
    OPUS: ([OPUS, f"{OPUS}-20261201", f"{OPUS}-2026-12-01", f"{OPUS}-20250101"], ["claude-opus-5"]),
    f"{OPUS}-20261201": ([OPUS, f"{OPUS}-20261201", f"{OPUS}-2026-12-01"], [f"{OPUS}-20250101", "claude-opus-5"]),
    V4: ([V4, f"{V4}-0813"], ["astra"]), "deepseek, OpenAI": (["astra", "deepseek"], [BY_OPENCODE]),
}


def much():
    raw = real_list()
    raw["anthropic"]["models"] |= {name: model() for name in ("claude-opus-5", f"{OPUS}-20261201", f"{OPUS}-20250101")}
    raw["openai"]["models"][f"{ASTRA}-mini"] = model()
    raw["deepseek"]["models"] |= {f"{ASTRA}@us": model(), "both": model()}
    raw |= {"opencode": {"models": {ASTRA: model()}}, "openrouter": {"models": {f"openai/{ASTRA}": model()}}, "both": {"models": {"some-model": model()}}}
    return raw


@pytest.mark.parametrize("entry", ENTRIES)
@pytest.mark.parametrize("list_is", ["one day old", "eight days old", "missing"])
def test_what_an_entry_stops_and_what_it_leaves(world, entry, list_is):
    world.models(None if list_is == "missing" else much(), days=8 if list_is == "eight days old" else 1)
    offered = [f"opencode/{ASTRA}", V4, "deepseek/both", f"deepseek/{ASTRA}@us", f"openrouter/openai/{ASTRA}", "both/some-model"]
    world.plan("opencode", login=["deepseek", "opencode", "openrouter", "both"], models=dict.fromkeys(offered, LEVELS))
    world.plan("codex", models={ASTRA: LEVELS, f"{ASTRA}-mini": LEVELS})
    world.settings({"ask": {"off": entry if "," in entry else [entry]}})
    stopped, left = ENTRIES[entry]
    rows = {row["seat"]: row for row in world.check(*stopped, *left)}
    for name in stopped:
        assert not rows[name]["ok"] and "switched off" in rows[name]["reason"], (name, rows[name])
        assert any(part.strip() in rows[name]["reason"] for part in entry.split(","))
    for name in left:
        assert "switched off" not in rows[name]["reason"], (name, rows[name])
        assert rows[name]["ok"] or list_is == "missing" and name.startswith("claude"), rows[name]


def test_an_entry_that_fits_nothing_is_a_note(world):
    world.settings({"ask": {"off": ["nomodel-9"]}})
    (row,) = world.check("astra")
    assert row["ok"] and any("nomodel-9" in note for note in row["notes"])


def test_a_provider_that_is_switched_off_in_a_call_and_in_the_list(world):
    world.settings({"ask": {"off": ["openai"]}})
    said = world.ask("astra", "glm")
    assert said.code == 1 and "astra: not asked" in said.out and "'openai'" in said.out
    assert (world.work / "out/glm.md").exists() and world.record("codex", asked=None) == []
    rows = [r for r in world.ww("models", "--json").json["models"] if r["tool"] == "codex"]
    assert rows and all(r["ready"] is False and "switched off" in r["why"] and "'openai'" in r["why"] for r in rows)
    assert world.record("codex", asked=None) == []
