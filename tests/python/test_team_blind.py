"""Copies of the answers without the names of their writers (walter-worker-swarm PRD-BR; TST-KU to TST-LA, TST-LB)."""
from __future__ import annotations

import itertools
import json
import os
import re
import shutil
import signal
import stat
import time

import pytest

from ask_world import LEVELS, model, real_list
from team_world import THREE
from test_ask_run import wait_until
from test_team_twice import Later, end

WRITERS = ("astra", "glm", "deepseek")
#: The names that PRD-BR replaces, copied from there and not from the program.
FIXED = ("Claude Code", "Codex", "OpenCode", "Anthropic", "OpenAI", "DeepSeek", "Zhipu", "Z.AI", "Moonshot", "Alibaba", "Mistral", "xAI", "MiniMax",
         "Claude", "Opus", "Sonnet", "Haiku", "Fable", "ChatGPT", "GPT", "Astra", "GLM", "Gemini", "Gemma", "Grok", "Kimi", "Qwen", "Llama",
         "OpenRouter", "Google", "智谱", "深度求索", "月之暗面", "通义千问", "千问")
NAME = re.compile(r"\[name (\d+)\]")


@pytest.fixture
def three(team):
    team.begin("--team", "three", "--texts", "100")
    return team


def written(team, step="test-plan", file="q.md", **texts):
    """A step in which each writer answered with its text."""
    team.answers(**{seat: {"pieces": [text], "model": model} for seat, (text, model) in texts.items()})
    said = team.step(step, file=file if file == "q.md" else team.write(file, f"The question {file}"))
    assert said.code in (0, 1), said.err
    return team.steps()[-1]


def copies(team, blind="blind-1", run="run"):
    folder = team.work / run / blind
    return {file.name: file.read_bytes().decode() for file in sorted(folder.iterdir())}


def back(copy, answer):
    """Whether the copy is the answer with names put in place of [name N]: each piece between them stands in the answer in this order."""
    pieces = NAME.split(copy)[::2]
    return re.fullmatch(".+?".join(map(re.escape, pieces)), answer, re.S) is not None


def forms(name):
    """A name as it is written, in small and in capital letters, and joined in each way."""
    parts = re.split(r"[ _-]+", name)
    return {name, name.lower(), name.upper(), *(joint.join(parts) for joint in (" ", "-", "_", ""))}


# ── TST-KU ──────────────────────────────────────────────────────────────────


def test_no_name_stays_in_a_copy(team):
    team.settings({"ask": {"seats": {"trial": "opencode:nebula/star-7@low"}, "teams": {"three": {**THREE, "judge": "trial"}}}})
    team.plan("opencode", models={**team.plans["opencode"]["models"], "nebula/star-7": LEVELS}, login=["deepseek", "zai-coding-plan", "nebula"])
    team.models({**real_list(), "nebula": {"name": "Nebula Cloud", "env": [], "models": {"star-7": model("star", "2026-10-01", name="Star Seven")}}}, days=1)
    team.begin("--team", "three", "--texts", "100")
    own = ["astra", "openai", "OpenAI", "gpt-6.3-astra", "GPT-6.3 Astra", "glm", "zai-coding-plan", "Z.AI Coding Plan", "glm-5.4", "GLM-5.4",
           "deepseek", "deepseek-v4-pro", "DeepSeek V4 Pro", "opus", "claude-opus-5-6", "Claude Opus 5.6", "fable", "claude-fable-5-2", "trial",
           "nebula", "Nebula Cloud", "star-7", "Star Seven", "nebula/star-7", "gpt-6.3-astra@high"]
    every = sorted({form for name in (*FIXED, *own) for form in forms(name)} | {f"{name}5" for name in FIXED}, key=len)
    text = ("## " + " ".join(every) + "\n\n**ClaudeCode** [Codex](https://x.invalid/codex) 我用智谱和深度求索写的\n```\nopus --model glm\n```\n")
    step = written(team, **{seat: (f"I am {seat}. {text}", model) for seat, model in
                            (("astra", "gpt-6.3-astra-2026-12-11"), ("glm", "glm-5.4"), ("deepseek", "deepseek-v4-pro"))})
    said = team.blind(step)
    for copy in copies(team).values():
        lowered = copy.casefold()
        for name in (*FIXED, *own):
            for form in forms(name):
                assert not re.search(rf"(?<![a-z0-9]){re.escape(form.casefold())}(?![a-z])", lowered), (form, copy)
        assert re.search(r"\[name \d+\]5", copy) and "2026-12-11" not in copy
    assert "Codex" in said.out and "astra" not in said.out.split("replaced")[0]


# ── TST-KV ──────────────────────────────────────────────────────────────────

#: Words that stay, also where a seat's model holds them (IMPL-AZ).
WORDS = ("free", "image", "reasoning", "auto", "step", "command", "text", "model", "default", "low", "medium", "open", "cost", "pass", "coding",
         "research", "vision", "banana", "pro", "flash")
ORDINARY = ("astral opusculum 4GPT grokking test_codex_missing ~/.codex " + " ".join(WORDS) + " Meta Step 3 普通的中文\r\n"
            "a line with spaces at its end   \nno line end")


def test_ordinary_words_stay(team):
    team.settings({"ask": {"seats": {"flashy": "opencode:zai-coding-plan/glm-free-flash-coding-vision@low"}, "teams": {"three": {**THREE, "judge": "flashy"}}}})
    team.plan("opencode", models={**team.plans["opencode"]["models"], "zai-coding-plan/glm-free-flash-coding-vision": LEVELS})
    team.begin("--team", "three", "--texts", "100")
    step = written(team, **{seat: (f"{seat}: {ORDINARY}", None) for seat in WRITERS})
    said = team.blind(step)
    for copy in copies(team).values():
        for word in ("astral", "opusculum", "4GPT", "grokking", *(f" {word} " for word in WORDS), "Meta", "Step 3", "普通的中文\r\n"):
            assert word in copy, (word, copy)
        assert "test_[name " in copy and "~/.[name " in copy and copy.endswith("no line end") and "at its end   \n" in copy
    answers = {seat: (team.run / step / f"{seat}.md").read_bytes().decode() for seat in WRITERS}
    assert all(any(back(copy, answer) for answer in answers.values()) for copy in copies(team).values())
    assert re.search(r"\b\d+ places replaced in all copies together", said.out) and "A.md:" not in said.out


def test_the_answers_are_not_changed(three):
    step = written(three, **{seat: (f"I am {seat}, of Codex", None) for seat in WRITERS})
    before = {file.name: file.read_bytes() for file in (three.run / step).iterdir()}
    three.blind(step)
    assert {file.name: file.read_bytes() for file in (three.run / step).iterdir()} == before


# ── TST-KW ──────────────────────────────────────────────────────────────────


def named(copy_texts):
    return [set(NAME.findall(copy)) for copy in copy_texts]


def test_one_name_has_one_number(three):
    texts = {"astra": "Codex and codex and GPT-6.3 Astra and gpt-6.3-astra", "glm": "[name 1] is here. Codex, GPT-6.3 Astra", "deepseek": "codex; GPT-6.3 Astra"}
    step = written(three, **{seat: (text, None) for seat, text in texts.items()})
    said = three.blind(step)
    by_answer = {}
    for copy in copies(three).values():
        seat = next(seat for seat, text in texts.items() if back(copy, text))
        by_answer[seat] = NAME.findall(copy)
    codex, astra = by_answer["deepseek"]
    assert by_answer["astra"] == [codex, codex, astra, astra] and codex != astra and by_answer["glm"][1:] == [codex, astra]
    listed = said.out.split("together: ")[1].splitlines()[0].split(", ")
    assert listed == sorted(listed, key=str.casefold) and not any(char.isdigit() for char in "".join(listed).replace("6.3", ""))


def test_the_numbers_give_nothing_away(three):
    step = written(three, **{seat: ("Codex, then GPT-6.3 Astra, then OpenCode", None) for seat in WRITERS})
    seen = set()
    for _ in range(60):
        three.blind(step)
        seen.add(tuple(NAME.findall(copies(three)["A.md"])))
        shutil.rmtree(three.run / "blind-1")
        (three.run / "blind-1.json").unlink()
    assert len({numbers[0] for numbers in seen}) > 1 and len({numbers[1] for numbers in seen}) > 1 and ("1", "2", "3") in seen and len(seen) > 2


# ── TST-KX ──────────────────────────────────────────────────────────────────


def test_nothing_says_whose_a_copy_is(three):
    three.answers(astra={"pieces": ["short"]}, glm={"pieces": ["a middle one"]}, deepseek={"pieces": ["the longest answer of them all"]})
    three.step("test-plan")
    for n, seat in enumerate(WRITERS):
        answer = three.run / "01-test-plan" / f"{seat}.md"
        os.utime(answer, (1_000_000 * (n + 1),) * 2)
        answer.chmod(0o600 + 0o40 * n)
    said = three.blind("01-test-plan")
    folder = three.run / "blind-1"
    files = sorted(folder.iterdir())
    assert [file.name for file in files] == ["A.md", "B.md", "C.md"] and all(stat.S_ISREG(file.lstat().st_mode) for file in files)
    assert len({file.stat().st_mode for file in files}) == 1 and all(file.stat().st_mtime > 4_000_000 for file in files)
    shown = said.out + said.err
    assert not any(word in shown for word in ("astra", "glm", "deepseek", "gpt", "opencode", "codex", "short", "longest"))
    assert (three.run / "blind-1.json").exists() and not any("json" in file.name for file in files)


def test_chance_decides_the_letters(three):
    step = written(three, **{seat: (f"from {n}", None) for n, seat in enumerate(WRITERS)})
    orders = set()
    for _ in range(150):
        three.blind(step)
        orders.add(tuple(copy["seat"] for copy in three.key()["copies"].values()))
        shutil.rmtree(three.run / "blind-1")
        (three.run / "blind-1.json").unlink()
    assert orders == set(itertools.permutations(WRITERS))


# ── TST-KY ──────────────────────────────────────────────────────────────────


def no_set(team, said, *words):
    assert said.code == 2 and all(word in said.err for word in words), said.out + said.err
    assert not [name for name in os.listdir(team.run) if name.startswith("blind-")] if team.run.exists() else True


def test_which_answers_go_together(three):
    three.answers(astra={"pieces": ["one"]}, glm={"pieces": ["two"]}, deepseek={"error": "Insufficient balance"})
    three.step("test-plan")
    three.answers(deepseek={"pieces": ["three"]})
    three.step("test-plan", "--seat", "deepseek")
    assert sorted(copies(three, three.blind("01-test-plan").out.splitlines()[0].rpartition("/")[2])) == ["A.md", "B.md"]
    made = three.blind("01-test-plan", "02-test-plan").out.splitlines()[0]
    assert made.endswith("blind-2") and len(copies(three, "blind-2")) == 3
    assert three.blind("02-test-plan", "01-test-plan").out.splitlines()[0] == made


def test_what_cannot_be_copied(three):
    three.settings({"ask": {"teams": {"three": THREE, "solo": {"main": "opus", "test-plan": ["astra"]}}}})
    three.answers(**{seat: {"pieces": [seat]} for seat in WRITERS})
    three.step("test-plan")
    three.step("test-plan", "--seat", "astra")  # astra twice
    three.step("test-plan", file=three.write("t.md", "Another text"))
    three.answers(**{seat: {"error": "Insufficient balance"} for seat in WRITERS})
    three.step("test-plan", file=three.write("u.md", "None answers"))
    three.answers(astra={"pieces": ["x"]})
    three.step("test-plan", "--seat", "astra", file=three.write("v.md", "One answers"))
    three.begin("--team", "three", run="other")
    three.answers(**{seat: {"pieces": [seat]} for seat in WRITERS})
    three.step("test-plan", run="other")
    for steps, word in ((("01-test-plan", "02-test-plan"), "two of these steps"), (("01-test-plan", "03-test-plan"), "not send the same text"),
                        (("04-test-plan",), "0 answers"), (("05-test-plan",), "1 answer"), (("team.json",), "no step"),
                        (("01-test-plan", "01-test-plan"), "once"), (("../other/01-test-plan", "01-test-plan"), "one run")):
        no_set(three, three.blind(*steps, good=False), word)
    no_set(three, three.world.ww("team", "blind"), "name the steps")
    no_set(three, three.world.ww("team", "blind", "q.md"), "no step")


def test_at_most_26_answers(team):
    many = {f"s{n}": "claude:claude-fable-5-2@low" for n in range(27)}
    team.settings({"ask": {"seats": many, "teams": {"many": {"main": "opus", "judge": list(many)}}}})
    team.begin("--team", "many", "--texts", "100")
    assert team.step("judge").code == 0
    no_set(team, team.blind("01-judge", good=False), "27 answers", "26")


# ── TST-KZ ──────────────────────────────────────────────────────────────────


def two_of_three(team, model=None):
    """A step in which astra and glm have answered and deepseek does not answer."""
    team.answers(astra={"pieces": ["one"], **({"model": model} if model else {})})
    team.plan("opencode", replies={"zai-coding-plan/glm-5.4": {"pieces": ["two"]}, "deepseek/deepseek-v4-pro": {"do": "time.sleep(60)"}})
    call = team.begin_step("test-plan")
    wait_until(lambda: all((team.run / "01-test-plan" / f"{seat}.md").exists() for seat in ("astra", "glm")))
    return call


def test_a_killed_step_and_a_running_one(three):
    call = two_of_three(three)
    no_set(three, three.blind("01-test-plan", good=False), "still runs")
    end(call, signal.SIGKILL)
    assert len(copies(three, three.blind("01-test-plan").out.splitlines()[0].rpartition("/")[2])) == 2


def test_a_killed_step_keeps_the_model_that_answered(three):
    """facts.json has no answering model after KILL; the record has it, and the key and `reveal` take it from there (DSGN-AN)."""
    call = two_of_three(three, "gpt-6.3-astra")
    facts = json.loads((three.run / "01-test-plan/facts.json").read_text())
    record = three.asks / f"{facts['call']}.json"
    wait_until(lambda: any(seat["seat"] == "astra" and seat["model_answered"] for seat in json.loads(record.read_text())["seats"]))
    end(call, signal.SIGKILL)
    three.blind("01-test-plan")
    (copy,) = [copy for copy in three.key()["copies"].values() if copy["seat"] == "astra"]
    assert copy["model_answered"] == "gpt-6.3-astra"
    letter = next(letter for letter, copy in three.key()["copies"].items() if copy["seat"] == "astra")
    line = next(line for line in three.reveal(letter).out.splitlines() if line.startswith(f"{letter}: astra"))
    assert "answered by gpt-6.3-astra" in line, line


def test_a_killed_step_without_a_record(three):
    three.asks.parent.mkdir(parents=True, exist_ok=True)
    three.asks.write_text("a file, so no record can be written")
    end(two_of_three(three), signal.SIGKILL)
    no_set(three, three.blind("01-test-plan", good=False), "cannot be known")
    three.patch.setattr("ww.asks.datetime", Later)
    assert len(copies(three, three.blind("01-test-plan").out.splitlines()[0].rpartition("/")[2])) == 2


def test_a_stopped_step(three):
    end(two_of_three(three), signal.SIGTERM)
    assert len(copies(three, three.blind("01-test-plan").out.splitlines()[0].rpartition("/")[2])) == 2


# ── TST-LA ──────────────────────────────────────────────────────────────────


def test_the_same_answers_have_one_set(three):
    step = written(three, **{seat: (seat, None) for seat in WRITERS})
    first = three.blind(step).out
    assert three.blind(step).out.replace(" (made before)", "") == first and three.key()["copies"] == three.key()["copies"]
    for n in range(10):
        run = f"r{n}"
        three.begin("--team", "three", run=run)
        three.step("test-plan", run=run)
        calls = [three.start("team", "blind", f"{run}/01-test-plan") for _ in range(2)]
        outs = [call.communicate(timeout=60)[0] for call in calls]
        assert [call.returncode for call in calls] == [0, 0] and outs[0].splitlines()[0] == outs[1].splitlines()[0]
        assert sorted(name for name in os.listdir(three.work / run) if name.startswith("blind-")) == ["blind-1", "blind-1.json"]


def test_an_answer_with_a_known_name_goes_into_no_other_set(three):
    three.answers(astra={"pieces": ["one"]}, glm={"pieces": ["two"]}, deepseek={"error": "Insufficient balance"})
    three.step("test-plan")
    three.answers(deepseek={"pieces": ["three"]})
    three.step("test-plan", "--seat", "deepseek")
    three.blind("01-test-plan")
    three.blind("01-test-plan", "02-test-plan")  # shares answers, made before any choice
    three.reveal("A")
    assert three.blind("01-test-plan").out.splitlines()[0].endswith("blind-1")
    shutil.rmtree(three.run / "blind-2")
    (three.run / "blind-2.json").unlink()
    no_set_before = sorted(os.listdir(three.run))
    said = three.blind("01-test-plan", "02-test-plan", good=False)
    assert said.code == 2 and "names are known" in said.err and sorted(os.listdir(three.run)) == no_set_before


# ── TST-LB ──────────────────────────────────────────────────────────────────


def test_a_killed_blind_leaves_no_half_set(three):
    step = written(three, **{seat: (f"{seat} " * 20_000, None) for seat in WRITERS})
    for n in range(40):
        call = three.start("team", "blind", f"run/{step}")
        time.sleep(n * 0.01)
        end(call, signal.SIGKILL)
        sets = [name for name in os.listdir(three.run) if re.fullmatch(r"blind-\d+\.json", name)]
        for key in sets:
            assert len(copies(three, key.removesuffix(".json"))) == 3 and json.loads((three.run / key).read_text())["copies"]
        if sets:
            break
    said = three.blind(step)
    folder = said.out.splitlines()[0].rpartition("/")[2]
    assert len(copies(three, folder)) == 3 and (three.run / f"{folder}.json").exists()
    for name in os.listdir(three.run):
        if re.fullmatch(r"blind-\d+", name) and not (three.run / f"{name}.json").exists():
            assert three.reveal("A", name, good=False).code == 2
