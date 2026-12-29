"""What the record of a call holds and what it does not (walter-worker-swarm PRD-BE; TST-DJ, TST-DK)."""
from __future__ import annotations

import json
import stat

import pytest

KEYS = ("sk-abcdefghijklmnopqrstuvwx", "ghp_abcdefghijklmnopqrstuvwxyz")
MARKERS = ("zirbeltext", "zirbelinput", "zirbelfolder", "zirbelanswer", "zirbelerror")


def a_call_full_of_markers(world):
    (world.work / "zirbelinput.md").write_text(f"What is zirbeltext? The key is {KEYS[0]} here.")
    world.plan("codex", reply={"pieces": ["zirbelanswer"]})
    world.plan("claude", reply={"error": "zirbelerror happened"})
    said = world.ww("ask", "astra", "opus", "--input", "zirbelinput.md", "--out", "zirbelfolder", "--about", f"with {KEYS[1]} in it")
    assert said.code == 1, said.err


def test_the_record_file_keeps_no_text_and_no_name(world):
    a_call_full_of_markers(world)
    (file,) = world.asks.iterdir()
    held = file.read_text()
    assert [word for word in (*MARKERS, *KEYS) if word in held] == []
    record = json.loads(held)
    assert record["characters"] == len(world.record("codex")[0]["text"].decode()) and record["about"] == "with [已删除] in it"


def test_only_the_user_reads_the_record(world):
    world.hold("codex")
    from test_ask_run import wait_until

    call = world.start("ask", "astra", "--input", "q.md", "--out", "out")
    wait_until(world.kept)
    modes = {p.suffix: stat.S_IMODE(p.stat().st_mode) for p in world.asks.iterdir()}
    world.let_go("codex")
    call.communicate(timeout=30)
    assert modes == {".json": 0o600, ".lock": 0o600} and stat.S_IMODE(world.asks.stat().st_mode) == 0o700


@pytest.mark.parametrize("named, kept", [("gpt-6.3-astra and a whole sentence", "gpt-6.3-astra"), ("m" * 300, "m" * 97 + "..."),
                                         ("gpt-6.3\x07-astra", "gpt-6.3"), ("gpt\ud800x", "gpt")], ids=["sentence", "long", "control", "half"])
def test_a_models_name_from_the_service_is_cut(world, named, kept):
    world.plan("codex", reply={"model": named})
    assert world.ask("astra").code == 1  # it is not the name that was asked for
    seat = world.kept()[0]["seats"][0]
    assert seat["model_answered"] == kept and seat["reason"] == "another model answered"


@pytest.mark.parametrize("said, kept", [("12", None), (-5, None), (1.5, None), (0, 0), (4096, 4096)])
def test_tokens_are_whole_numbers_or_empty(world, said, kept):
    world.plan("claude", reply={"between": "", "tokens": [said, 0, 1, 0]})
    assert world.ask("opus").code == 0
    assert world.kept()[0]["seats"][0]["tokens_in"] == kept


def test_the_rows_keep_no_text_and_no_name(world):  # TST-DW
    from ww import asks
    from ww.analytics.db import get_db

    a_call_full_of_markers(world)
    conn = get_db()
    asks.take_in(conn)
    rows = [dict(row) for row in conn.execute("SELECT * FROM asks")]
    conn.close()
    assert len(rows) == 2 and {row["characters"] for row in rows} == {world.kept()[0]["characters"]}
    assert [word for word in (*MARKERS, *KEYS) if word in repr(rows)] == []
