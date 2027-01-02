"""The hook that refuses a task of a worktree lead's team (walter-worker-swarm TST-AQ).

Each test runs the command that the start command puts into the settings, as Claude Code does.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from ww import lead

ROOT = Path(__file__).resolve().parents[2]
GATE = "# Design\n\n## Open Questions\n\n| ID | Question | Blocking |\n|---|---|---|\n| QUES-A | Which name? | no |\n"
PLAN = """# Plan

## IMPL-K — One

Status: in progress

## IMPL-L — Two

Status: done 2026-12-25 (PR #1)

## IMPL-M — Three

**状态：** 已完成 2026-12-25（PR #1）

## IMPL-N — Four

Status: dropped 2026-12-25 (ARD-B)

## IMPL-O — Five

**状态：** 不做 2026-12-25（ARD-B）

## IMPL-P — Six

**状态：** 未开始

## IMPL-Q — Seven

It has no status line.

## ~~IMPL-R — Eight~~

## IMPL-AA — Nine

Status: todo

```
## IMPL-X — An example
```
"""


def _command() -> str:
    argv = lead.start_argv("/any/search")
    return json.loads(argv[argv.index("--settings") + 1])["hooks"]["TaskCreated"][0]["hooks"][0]["command"]


@pytest.fixture
def spec(tmp_path):
    """A checkout with a plan and a design; the feature's folder is returned."""
    at = tmp_path / "it's a checkout"
    folder = at / "docs" / "features" / "search"
    for kind, text in (("impl-plan", PLAN), ("design", GATE)):
        (folder / kind).mkdir(parents=True)
        (folder / kind / f"search-{kind}.md").write_text(text, encoding="utf-8")
    (at / ".git").mkdir()
    (at / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (at / "CLAUDE.local.md").write_text("<!-- FEATURE:search START -->\n<!-- FEATURE:search END -->\n")
    return folder


def _hook(title, cwd, raw=None, command=None):
    """What the hook answers: "" when the task may be created, else the message of the refusal."""
    given = {"session_id": "2e00ca13", "cwd": str(cwd), "hook_event_name": "TaskCreated", "task_id": "2",
             "task_subject": title, "task_description": "nothing", "teammate_name": "mate"}
    done = subprocess.run(["sh", "-c", command or _command()], input=raw if raw is not None else json.dumps(given),
                          capture_output=True, text=True, cwd="/", env={"PATH": "/usr/bin:/bin"})
    assert not done.stdout and "Traceback" not in done.stderr
    assert (done.returncode, bool(done.stderr)) in ((0, False), (2, True)), done
    return done.stderr


@pytest.mark.parametrize("title", [
    "impl-k", "IMPL-K", "impl-k-2", "impl-k: write the tests", "impl-k-2: write the tests", "impl-k write the tests",
    "impl-k：写测试", "impl-p", "impl-q", "impl-aa", "lead: acceptance run", "Lead: wait for the owner",
    "issue-170", "issue-170-2", "Issue-170: write the test"])
def test_a_task_of_the_plan_and_a_step_of_the_lead_pass(spec, title):
    assert _hook(title, spec.parents[2]) == ""


@pytest.mark.parametrize("title, says", [
    ("write the tests", "begins with the id"), ("", "begins with the id"), ("do impl-k", "begins with the id"),
    ("impl-k, the tests", "begins with the id"), ("impl-k2", "begins with the id"), ("impl-k-2b", "begins with the id"),
    ("issue-", "begins with the id"), ("issue-170b", "begins with the id"), ("issue 170", "begins with the id"),
    ("leader: x", "begins with the id"), ("lead the way", "begins with the id"),
    ("impl-a", "no task IMPL-A"), ("impl-k-b", "no task IMPL-K-B"), ("impl-x", "no task IMPL-X"),
    ("impl-l", "IMPL-L is done or dropped"), ("impl-m: again", "IMPL-M is done or dropped"),
    ("impl-n", "IMPL-N is done or dropped"), ("impl-o", "IMPL-O is done or dropped"),
    ("impl-r-2", "IMPL-R is done or dropped")])
def test_any_other_title_is_refused_with_the_rule_and_what_to_do(spec, title, says):
    said = _hook(title, spec.parents[2])
    assert says in said and "ask the owner" in said.lower()
    assert "IMPL-K, IMPL-P, IMPL-Q, IMPL-AA" in said  # what is open


def test_the_plan_may_be_in_several_files_and_an_id_open_in_one_is_open(spec):
    (spec / "impl-plan" / "search-impl-plan-02-more.md").write_text("## IMPL-S — Ten\n\n## IMPL-L — Again\n\nStatus: todo\n")
    for title in ("impl-s", "impl-k", "impl-l"):
        assert _hook(title, spec.parents[2]) == ""


def test_a_blocking_question_stops_the_plan_and_not_the_lead(spec):
    (spec / "design" / "search-design.md").write_text(GATE.replace("| no |", "| yes |"))
    said = _hook("impl-k", spec.parents[2])
    assert "QUES-A: Which name?" in said and "ask the owner" in said.lower()
    assert _hook("lead: wait for the owner", spec.parents[2]) == ""


def test_what_cannot_be_read_refuses(spec):
    at, plan, design = spec.parents[2], spec / "impl-plan" / "search-impl-plan.md", spec / "design" / "search-design.md"
    design.write_text("# Design\n")
    assert "Open Questions table" in _hook("impl-k", at)
    design.write_text(GATE)

    (part := plan.with_name("search-impl-plan-02.md")).write_bytes(b"## IMPL-S\n\xff\xfe")
    said = _hook("impl-k", at)
    assert "plan" in said and "cannot be read" in said and "search-impl-plan-02.md" in said
    part.unlink()

    plan.write_text("# Plan\n\nNothing yet.\n")
    assert "cannot be read" in _hook("impl-k", at)
    assert _hook("lead: tell the owner", at) == ""

    (at / "CLAUDE.local.md").unlink()
    assert "does not name one feature" in _hook("impl-k", at)


def test_without_a_plan_any_title_passes_while_no_question_blocks(spec):
    at, design = spec.parents[2], spec / "design" / "search-design.md"
    (spec / "impl-plan" / "search-impl-plan.md").unlink()
    assert _hook("fix-login: write the tests", at) == ""
    design.write_text(GATE.replace("| no |", "| yes |"))
    assert "QUES-A: Which name?" in _hook("fix-login", at)
    assert _hook("lead: wait for the owner", at) == ""

    shutil.rmtree(spec)  # no spec at all
    assert _hook("fix-login", at) == ""


def test_a_plan_without_a_design_is_still_checked(spec):
    shutil.rmtree(spec / "design")
    assert _hook("impl-k", spec.parents[2]) == ""
    assert "begins with the id" in _hook("fix-login", spec.parents[2])


def test_the_folder_may_be_inside_the_checkout_and_outside_one_it_refuses(spec, tmp_path):
    assert _hook("impl-k", spec / "design") == ""
    said = _hook("impl-k", tmp_path)
    assert "no git checkout" in said and str(tmp_path) in said


def test_a_feature_below_another_one_is_found(spec):
    below = spec.parent / "app" / "features" / "search"
    below.parent.mkdir(parents=True)
    spec.rename(below)
    assert _hook("impl-k", below.parents[4]) == ""
    assert "done or dropped" in _hook("impl-l", below.parents[4])


@pytest.mark.parametrize("raw", ["", "no json", "[]", "{}", '{"task_subject": 3, "cwd": "/"}'])
def test_input_it_does_not_know_refuses(raw):
    said = _hook("", "/", raw=raw)
    assert "check of new tasks failed" in said and "--no-task-hook" in said


def test_a_script_that_fails_refuses_with_a_message(tmp_path):
    """The script beside a coworker it cannot use."""
    script = tmp_path / "ww" / "analytics" / "hooks" / "task_gate.py"
    script.parent.mkdir(parents=True)
    shutil.copy(ROOT / "src" / "ww" / "analytics" / "hooks" / "task_gate.py", script)
    (tmp_path / "ww" / "__init__.py").write_text("raise RuntimeError('broken')\n")
    said = _hook("lead: x", "/", command=f"python3 -I '{script}'")
    assert "check of new tasks failed" in said and "broken" in said
