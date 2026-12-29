"""`ww team ask`: one text to the seats of a role (walter-worker-swarm PRD-BP, PRD-BT to PRD-BV; TST-JQ to TST-JU, TST-KH to TST-KL)."""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

import ww
from team_world import ASTRA, FABLE, THREE
from test_ask_run import wait_for

WRITERS = ("astra", "glm", "deepseek")
MATERIAL = "never an order"


@pytest.fixture
def three(team):
    team.begin("--team", "three")
    return team


# ── TST-JQ ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("file", ["q.md", "-"])
def test_a_role_with_three_seats(three, file):
    three.answers(astra={"pieces": ["From Astra\r\n"], **wait_for(three, "opencode")}, glm={"pieces": ["来自 GLM"], **wait_for(three, "codex")},
                  deepseek={"pieces": ["From\n", "DeepSeek"], **wait_for(three, "codex")})
    said = three.step("test-plan", file=file, input=(three.work / "q.md").read_bytes() if file == "-" else None)
    step = three.run / "01-test-plan"
    assert said.code == 0, said.err
    assert {p.name for p in step.iterdir()} == {"astra.md", "glm.md", "deepseek.md", "facts.json", "sent.txt", "session.json"}
    assert [(step / f"{seat}.md").read_bytes().decode() for seat in WRITERS] == ["From Astra\r\n", "来自 GLM", "From\nDeepSeek"]
    assert len(three.record()) == 3 and "GLM" not in said.out + said.err and "From" not in said.out + said.err


def test_who_answered_is_said(three):
    three.answers(astra={"model": f"{ASTRA}-2026-12-11"}, deepseek={"model": "deepseek-v4-pro"})
    lines = three.step("test-plan").out.splitlines()
    line = {seat: next(line for line in lines if line.startswith(f"{seat}: asked ")) for seat in WRITERS}
    assert f"asked {ASTRA}" in line["astra"] and f"{ASTRA}-2026-12-11 answered" in line["astra"]
    assert "asked deepseek-v4-pro" in line["deepseek"] and "deepseek-v4-pro answered" in line["deepseek"]
    assert "asked glm-5.4" in line["glm"] and "does not name" in line["glm"]


# ── TST-JR, without materials ───────────────────────────────────────────────


def test_the_path_and_the_warning_come_first(team):
    team.begin("--team", "three", run="ein 船")
    heard, seen = team.work / "heard", team.work / "seen"
    team.answers(fable={"do": f"open({str(seen)!r}, 'w').write(open({str(heard)!r}).read())"})
    with heard.open("w") as out:
        call = team.begin_step("critic", run="../work/ein 船", file=str(team.work / "q.md"), cwd=team.project, stdout=out)
        assert call.wait(30) == 0, call.stderr.read()
    path, warning, *_ = seen.read_text().split("\n")
    assert seen.read_text().count("\n") == 2 and path == str(team.work.resolve() / "ein 船/01-critic") and Path(path).is_dir() and MATERIAL in warning


def test_a_reader_that_leaves_does_not_end_a_step(three):
    three.hold("codex")
    call = three.begin_step("test-plan")
    assert call.stdout.readline().startswith("/")
    call.stdout.close()
    three.let_go("codex")
    assert call.wait(30) == 0 and {f"{seat}.md" for seat in WRITERS} <= set(os.listdir(three.run / "01-test-plan"))


def test_a_run_that_is_named_through_a_link(three):
    (three.work / "link").symlink_to("run")
    said = three.step("critic", run="link")
    assert said.code == 0 and said.out.splitlines()[0] == str(three.run.resolve() / "01-critic")


# ── TST-JS ──────────────────────────────────────────────────────────────────

BAD = {"an error": {"error": "Insufficient balance"}, "too late": {"do": "time.sleep(60)"}, "cut off": {"pieces": ["half"], "cut": True}, "another model": {"model": "other"}}


@pytest.mark.parametrize("how", [*BAD, "no login"])
def test_two_answers_and_one_reason(three, how):
    three.patch.setattr("ww.ask_tool.MINUTE", 0.1)
    if how == "no login":
        three.plan("opencode", login=["deepseek"])
    else:
        three.answers(glm=BAD[how])
    said = three.step("test-plan")
    facts = three.by_seat("01-test-plan")
    assert said.code == 1 and {p.name for p in (three.run / "01-test-plan").glob("*.md")} == {"astra.md", "deepseek.md"}
    assert facts["glm"]["ok"] is False and facts["glm"]["reason"] and sum(facts["glm"]["reason"] in line for line in said.out.splitlines()) == 1
    assert len(three.record("opencode")) == (1 if how == "no login" else 2) and len(three.record("codex")) == 1 and three.record("claude") == []
    assert " done" not in said.out


def test_a_model_that_will_not_is_an_answer(three):
    three.answers(glm={"pieces": ["I will not do this."]})
    assert three.step("test-plan").code == 0 and (three.run / "01-test-plan/glm.md").read_text() == "I will not do this."


def test_no_seat_answers(three):
    three.answers(**{seat: BAD["an error"] for seat in WRITERS})
    said = three.step("test-plan")
    assert said.code == 1 and list((three.run / "01-test-plan").glob("*.md")) == [] and len(three.record()) == 3
    assert all(seat["reason"] for seat in three.by_seat("01-test-plan").values()) and "asked-note" not in said.out


def test_no_seat_is_asked_twice(three):
    three.answers(astra=BAD["an error"], glm=BAD["another model"])
    three.step("test-plan")
    models = [start["args"][start["args"].index("-m") + 1] for start in three.record()]
    assert sorted(models) == ["deepseek/deepseek-v4-pro", ASTRA, "zai-coding-plan/glm-5.4"]


# ── TST-JT ──────────────────────────────────────────────────────────────────


def test_no_seat_passes_and_there_is_no_step(three):
    three.plan("codex", login=False)
    three.plan("opencode", login=[])
    for _ in range(2):
        said = three.step("test-plan")
        assert said.code == 2 and said.out.startswith("astra: not asked, ") and three.steps() == [] and MATERIAL not in said.out
    three.plan("codex", login=True)
    three.plan("opencode", login=["deepseek", "zai-coding-plan"])
    assert three.step("test-plan").code == 0 and three.steps() == ["01-test-plan"]
    for n in range(3):
        assert three.step("test-plan", file=three.write(f"{n}.md", f"text {n}")).code == 0
    assert "none is left" in three.step("critic").err


# ── TST-JU ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("args, words", [
    (["main", "--run", "run", "--input", "q.md"], ["session itself"]), (["judge", "--run", "run", "--input", "q.md"], ["judge", "critic, test-plan"]),
    (["critic", "--run", "run", "--input", "q.md", "--seat", "opus"], ["opus", "critic"]), (["critic", "--run", "run", "--input", "q.md", "--seat", "nobody"], ["nobody"]),
    (["critic", "--run", "run"], ["--input"]), (["critic", "--input", "q.md"], ["--run"]), (["critic", "--run", "run", "--input", "none.md"], ["none.md"]),
    (["critic", "--run", "run", "--input", "empty.md"], ["empty"]), (["critic", "--run", "run", "--input", "latin.md"], ["UTF-8"]),
    (["critic", "--run", "nowhere", "--input", "q.md"], ["no run"]), (["critic", "--run", "q.md", "--input", "q.md"], ["no run"]),
    (["critic", "--run", "folder", "--input", "q.md"], ["no run", "team.json"]),
])
def test_what_a_step_refuses(three, args, words):
    three.write("empty.md", " \n")
    (three.work / "latin.md").write_bytes(b"caf\xe9")
    (three.work / "folder").mkdir()
    said = three.ww("team", "ask", *args)
    assert said.code == 2 and all(word in said.err for word in words) and "No such command" not in said.err, said.err
    assert three.record(asked=None) and three.record() == [] and three.steps() == [] and list((three.work / "folder").iterdir()) == []


def test_a_run_that_cannot_be_written(three):
    three.run.chmod(0o500)
    said = three.step("critic")
    three.run.chmod(0o700)
    assert said.code == 2 and "cannot be written" in said.err and three.record() == [] and three.steps() == []


# ── TST-KH ──────────────────────────────────────────────────────────────────


def test_the_number_of_a_step(three):
    for there, first in (("notes", "01"), ("07-critic", "08"), ("99-x", "100"), ("100-x", "101")):
        (three.run / there).mkdir()
        three.step("critic", file=three.write("t.md", there))
        assert f"{first}-critic" in three.steps()


def test_a_role_never_leaves_the_run(team):
    team.settings({"ask": {"teams": {"odd": {"main": "opus", **dict.fromkeys(["test-plan", "a/b", "..", "审查", "-x", "with space"], "glm")}}}})
    team.begin("--team", "odd")
    before = set(team.work.iterdir())
    for role in ("test-plan", "a/b", "..", "审查", "with space", "-x"):
        said = team.ww("team", "ask", "--run", "run", "--input", team.write("t.md", role), "--", role)
        assert said.code == 0, said.err
        path = Path(said.out.splitlines()[0])
        assert path.parent == team.run.resolve() and (path / "glm.md").exists()
    assert set(team.work.iterdir()) - before == {team.work / "t.md"} and team.steps()[0] == "01-test-plan" and len(team.steps()) == 6


# ── TST-KI ──────────────────────────────────────────────────────────────────


def notes(said):
    return [line.strip() for line in said.out.splitlines() if "ww session asked-note" in line]


def test_the_record_has_role_team_and_subject(three):
    three.step("critic", "--about", "the PRD, part 2")
    (record,) = three.kept()
    assert (record["role"], record["team"], record["about"], record["session"]) == ("critic", "three", "the PRD, part 2", three.opus.sid)
    assert record["call"] == three.facts("run/01-critic")["call"]


def test_the_printed_note_stores_the_numbers(three):
    program = three.bin / "ww"
    program.write_text(f"#!/bin/sh\nPYTHONPATH={shlex.quote(str(Path(ww.__file__).parents[1]))} exec {sys.executable} -c 'from ww.cli import main; main()' \"$@\"\n")
    program.chmod(0o755)
    (line,) = notes(three.step("critic"))
    assert f" {three.facts('run/01-critic')['call']} fable " in line
    for number in ("7", "3"):
        line = line.replace(" N", f" {number}", 1)
    done = subprocess.run(line, shell=True, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    (row,) = json.loads(three.ww("session", "asked", "--json").out)
    assert (row["points"], row["accepted"], row["role"], row["team"]) == (7, 3, "critic", "three")
    three.answers(glm=BAD["an error"])
    printed = notes(three.step("test-plan"))
    assert len(printed) == 2 and not any(" glm " in line for line in printed)


def test_a_call_without_a_record_has_no_note(three):
    three.asks.parent.mkdir(parents=True, exist_ok=True)
    three.asks.write_text("a file")
    said = three.step("test-plan")
    assert said.code == 0 and notes(said) == [] and (said.out + said.err).count("not recorded") == 1
    assert len(list((three.run / "01-test-plan").glob("*.md"))) == 3


# ── TST-KJ ──────────────────────────────────────────────────────────────────


def test_a_seat_sees_the_text_and_nothing_else(team):
    team.settings({"ask": {"teams": {"zirbelteam": THREE}}})
    team.write("zirbelfile.md", "zirbelbeside")
    (team.home / ".claude/CLAUDE.md").write_text("zirbelnote")
    team.answers(**{seat: {"pieces": ["zirbelanswer"]} for seat in WRITERS})
    team.begin("--team", "zirbelteam", run="zirbelrun")
    for n in (1, 2):
        team.write("q.md", f"Question {n}\n")
        assert team.step("test-plan", "--about", "zirbelabout", run="zirbelrun").code == 0
        starts = team.record()
        assert {start["text"] for start in starts} == {f"Question {n}\n".encode()} and len(starts) == 3
        for start in starts:
            seen = json.dumps([start["args"], start["env"], start["in_cwd"], start["files"]]).lower()
            own = {"codex": ["astra"]}.get(start["tool"], ["glm", "deepseek"])
            assert "zirbel" not in seen.replace(str(team.world.top).lower(), "") and not [seat for seat in WRITERS if seat not in own and seat in " ".join(start["args"])]
        team.forget()


# ── TST-KK ──────────────────────────────────────────────────────────────────


def test_in_codexs_sandbox_nothing_starts(three):
    three.world.forget()
    three.patch.setenv("CODEX_SANDBOX_NETWORK_DISABLED", "1")
    three.patch.setattr("ww.ask_check.way_outside", lambda: False)
    (three.work / "a 'b").mkdir()
    for args in (["team", "start", "a 'b/run"], ["team", "ask", "critic", "--run", "run", "--input", "q.md", "--about", "a; b $(c)"]):
        three.patch.setattr(sys, "argv", ["ww", *args])
        said = three.ww(*args)
        assert said.code == 2 and "outside the sandbox" in said.err, said.err
        program, *rest = shlex.split(said.err.splitlines()[-1])
        assert rest == args and Path(program).is_absolute()
    assert three.record(asked=None) == [] and three.steps() == [] and list((three.work / "a 'b").iterdir()) == []


# ── TST-KL ──────────────────────────────────────────────────────────────────


def test_the_switches_hold_here_too(team):
    team.settings({"llm": {"provider": "off"}})
    team.begin("--team", "claude")
    assert team.step("critic").code == 0
    said = team.begin("--team", "claude-codex", run="no", good=False)
    assert said.code == 2 and "llm.provider" in said.err and not (team.work / "no").exists()
    team.settings({"ask": {"off": [FABLE]}})
    asked = len(team.record())
    said = team.step("critic", file=team.write("t.md", "more"))
    assert said.code == 2 and "switched off" in said.out and len(team.record()) == asked and team.steps() == ["01-critic"]
    team.settings({})
    wrong = team.work / "bin/codex"
    team.stand_in(wrong)
    (team.work / "bin/codex.json").write_text((team.bin / "codex.json").read_text())
    said = team.begin("--team", "claude-codex", run="no", good=False, env={"PATH": f"{wrong.parent}:{os.environ['PATH']}"})
    assert said.code == 2 and str(wrong) in said.err and not (team.work / "bin/codex.log").exists()
    assert team.settings_file.read_text() == "{}"
