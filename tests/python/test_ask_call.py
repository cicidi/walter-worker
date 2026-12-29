"""`ww ask`: the call, its files and what it prints (walter-worker-swarm PRD-AL; TST-BA to TST-BE)."""
from __future__ import annotations

import json
import os

import pytest

from ww import ask as ask_module

TOOLS = {"claude": "opus", "codex": "astra", "opencode": "deepseek"}


# ── TST-BA ──────────────────────────────────────────────────────────────────

BAD_CALLS = {
    "unknown option": (["astra", "--input", "q.md", "--out", "out", "--wrong"], "--wrong"),
    **{f"minutes {n}": (["astra", "--input", "q.md", "--out", "out", "--minutes", n], "--minutes") for n in ("0", "-3", "1.5", "abc")},
    "json alone": (["astra", "--input", "q.md", "--out", "out", "--json"], "--json"),
    "no out": (["astra", "--input", "q.md"], "--out"),
    "no input": (["astra", "--out", "out"], "--input"),
    "no seat": (["--input", "q.md", "--out", "out"], "SEAT"),
    "missing input": (["astra", "--input", "nothing.md", "--out", "out"], "nothing.md"),
    "folder as input": (["astra", "--input", ".", "--out", "out"], "."),
    "twice": (["astra", "astra", "--input", "q.md", "--out", "out"], "astra"),
    "capital letters": (["astra", "Astra", "--input", "q.md", "--out", "out"], "Astra"),
    "one file for two": (["deepseek/deepseek-v4-pro", "deepseek-deepseek-v4-pro", "--input", "q.md", "--out", "out"], "deepseek-deepseek-v4-pro"),
    "no seat of this name": (["mistral", "--input", "q.md", "--out", "out"], "opus, fable, astra, deepseek, glm"),
    "a seat with a level": (["astra@low", "--input", "q.md", "--out", "out"], "opus, fable, astra, deepseek, glm"),
}


@pytest.mark.parametrize("what", BAD_CALLS)
def test_a_wrong_call_is_refused_before_anything_happens(world, what):
    args, words = BAD_CALLS[what]
    world.settings({"ask": {"seats": {"Astra": "codex:gpt-6.3-astra", "deepseek-deepseek-v4-pro": "codex:gpt-6.3-astra"}}})
    said = world.ww("ask", *args)
    assert (said.code, said.out) == (2, "") and words in said.err, said.err
    assert world.record() == [] and not (world.work / "out").exists()


@pytest.mark.parametrize("text", [b"", b" \n\t \n", b"good \xff bad", "What?".encode("utf-16"), "一个问题".encode()[:-1]])
@pytest.mark.parametrize("way", ["file", "standard input"])
def test_a_text_that_is_none_is_refused(world, text, way):
    (world.work / "bad.md").write_bytes(text)
    said = world.ww("ask", "astra", "--input", "bad.md" if way == "file" else "-", "--out", "out", input=text)
    assert (said.code, said.out) == (2, "") and ("UTF-8" in said.err or "empty" in said.err)
    assert world.record() == [] and not (world.work / "out").exists()


@pytest.mark.skipif(os.getuid() == 0, reason="root may write everywhere")
def test_an_output_folder_that_cannot_be_written_is_refused(world):
    (world.work / "file").write_text("x")
    (world.work / "locked").mkdir(mode=0o500)
    for out in ("file", "file/below", "locked", "locked/new/deeper"):
        said = world.ask("astra", out=out)
        assert (said.code, said.out) == (2, "") and out in said.err, out
    assert world.record() == [] and list((world.work / "locked").iterdir()) == []


@pytest.mark.parametrize("there", ["facts.json", "astra.md", "link"])
def test_a_folder_that_holds_a_file_of_the_call_is_refused(world, there):
    out = world.work / "out"
    out.mkdir()
    if there == "link":
        (out / "astra.md").symlink_to(world.top / "nowhere")
    else:
        (out / there).write_text("earlier")
    before = sorted(p.name for p in out.iterdir())
    said = world.ask("astra")
    assert (said.code, said.out) == (2, "") and before[0] in said.err
    assert sorted(p.name for p in out.iterdir()) == before and world.record() == []
    assert there == "link" or (out / there).read_text() == "earlier"


# ── TST-BB ──────────────────────────────────────────────────────────────────


def test_the_answer_files_their_names_and_what_is_printed(world):
    odd = "答案 with spaces   \r\nsecond line\r\nsk-abcdefghijklmnopqrst\n\nZIRBEL no end"
    world.plan("codex", reply={"pieces": [odd]})
    world.plan("opencode", reply={"pieces": ["ZIRBEL" + "long " * 400_000]})
    said = world.ask("astra", "codex:gpt-6.3-astra@high", "deepseek/deepseek-v4-pro")
    out = world.work / "out"
    assert said.code == 0, said.err
    assert sorted(p.name for p in out.iterdir()) == ["astra.md", "codex-gpt-6.3-astra-high.md", "deepseek-deepseek-v4-pro.md", "facts.json"]
    assert (out / "astra.md").read_bytes() == (out / "codex-gpt-6.3-astra-high.md").read_bytes() == odd.encode()
    assert (out / "deepseek-deepseek-v4-pro.md").read_bytes() == ("ZIRBEL" + "long " * 400_000).encode()
    lines = said.out.splitlines()
    assert len(lines) == 3 and "ZIRBEL" not in said.out + said.err
    for name, file in (("astra", "astra.md"), ("codex:gpt-6.3-astra@high", "codex-gpt-6.3-astra-high.md"),
                       ("deepseek/deepseek-v4-pro", "deepseek-deepseek-v4-pro.md")):
        line = next(line for line in lines if line.startswith(f"{name}: "))
        assert "answered" in line and " s" in line and file in line


# ── TST-BC ──────────────────────────────────────────────────────────────────


def test_an_answer_never_goes_over_a_file_and_is_never_seen_half(world):
    out, outside = world.work / "out", world.top / "outside.md"
    world.plan("claude", reply={"do": f"import os; os.symlink({str(outside)!r}, {str(out / 'opus.md')!r})"})
    world.plan("codex", reply={"pieces": ["one ", "two"], "between": f"note(b'', there=os.path.exists({str(out / 'astra.md')!r})); time.sleep(0.2)"})
    said = world.ask("opus", "astra", "deepseek")
    facts = {seat["seat"]: seat for seat in world.facts()["seats"]}
    assert said.code == 1 and "exists" in facts["opus"]["reason"] and facts["opus"]["file"] is None
    assert not outside.exists() and (out / "astra.md").read_text() == "one two" and (out / "deepseek.md").read_text() == "OK"
    assert [r["there"] for r in world.record("codex", asked=None) if "there" in r] == [False, False]
    assert sorted(p.name for p in out.iterdir()) == ["astra.md", "deepseek.md", "facts.json", "opus.md"]


def test_an_answer_that_cannot_be_saved_fails_its_seat_only(world, monkeypatch):
    real = ask_module.save_answer

    def full(folder, name, text):
        if name == "astra.md":
            raise OSError(28, "No space left on device")
        real(folder, name, text)

    monkeypatch.setattr(ask_module, "save_answer", full)
    said = world.ask("opus", "astra")
    facts = {seat["seat"]: seat for seat in world.facts()["seats"]}
    assert said.code == 1 and "No space left on device" in facts["astra"]["reason"]
    assert facts["opus"]["ok"] and (world.work / "out/opus.md").read_text() == "OK" and not (world.work / "out/astra.md").exists()


def test_facts_that_cannot_be_saved_at_the_end(world, monkeypatch):
    def full(folder, facts):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(ask_module, "replace_facts", full)
    said = world.ask("opus", "astra")
    assert said.code == 1 and "facts.json" in said.err and "No space left on device" in said.err
    facts = world.facts()
    assert facts["ended"] is None and [s["ok"] for s in facts["seats"]] == [None, None]
    assert (world.work / "out/opus.md").exists() and (world.work / "out/astra.md").exists()


# ── TST-BD ──────────────────────────────────────────────────────────────────


#: The question for the login is answered when both calls have asked it: neither has the folder then, and both have looked at it.
BOTH_ARE_HERE = """
if args[-1:] == ["status"]:
    logs = [me.with_name("claude.log"), me.with_name("codex.log")]
    until = time.time() + 20
    while sum(log.read_text().count('status"]') for log in logs if log.exists()) < 2 and time.time() < until:
        time.sleep(0.02)
"""


@pytest.mark.parametrize("first, second, rounds", [(["astra"], ["astra"], 20), (["astra"], ["opus"], 3), (["astra", "glm"], ["astra", "glm"], 3)])
def test_of_two_calls_with_one_folder_at_once_one_is_carried_out(world, first, second, rounds):
    world.plan("opencode", login=["deepseek"])  # glm fails the check
    for n in range(rounds):
        go, out = world.top / f"go{n}", world.work / f"out{n}"
        for tool in ("claude", "codex"):
            world.plan(tool, reply={"do": f"while not os.path.exists({str(go)!r}): time.sleep(0.02)"}, check_do=BOTH_ARE_HERE)
        world.forget()
        calls = [world.start("ask", *seats, "--input", "q.md", "--out", str(out)) for seats in (first, second)]
        while all(call.poll() is None for call in calls):
            pass
        go.touch()
        said = [(call, *call.communicate(timeout=30)) for call in calls]
        won = next(s for s in said if s[0].pid == json.loads((out / "facts.json").read_text())["pid"])
        lost = next(s for s in said if s is not won)
        assert lost[0].returncode == 2 and lost[1] == "" and "another call" in lost[2], lost
        assert won[0].returncode == (1 if "glm" in first else 0), won
        assert len(world.record()) == 1
        mine = first if won is said[0] else second
        assert sorted(p.name for p in out.iterdir()) == sorted([f"{s}.md" for s in mine if s != "glm"] + ["facts.json"])


# ── TST-BE ──────────────────────────────────────────────────────────────────

TEXTS = {"long": "船" * 166_666 + "ab", "command": "/usage\nand now?", "options": "--help\n-x is an option\n",
         "names": "Look at /etc/hostname, @/etc/hostname, @../q.md, file:///etc/hostname, [it](/etc/hostname), !`cat /etc/hostname`, $skill"}


@pytest.mark.parametrize("which", TEXTS)
@pytest.mark.parametrize("way", ["file", "standard input"])
def test_a_text_arrives_as_written(world, which, way):
    text = TEXTS[which].encode()
    (world.work / "t.md").write_bytes(text)
    said = world.ww("ask", *TOOLS.values(), "--input", "t.md" if way == "file" else "-", "--out", "out", input=text)
    assert said.code == 0, said.err
    for tool in TOOLS:
        (start,) = world.record(tool)
        assert start["text"] == (b"\n" + text if which == "command" else text), tool
        everything = json.dumps([start["args"], start["env"], start["files"]])
        assert "Answer the text you are given. You have no tools and see no files." in everything
        assert text.decode()[:40] not in everything
