"""A skill is refused until the skills it needs have run in the session (PRD 2026-12-23 P2-2).

The order is in the rules file that skills.rules_file names in walter-worker.json.
The gate is run as the hook runs it.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

GATE = Path(__file__).resolve().parents[2] / "src/coworker/analytics/hooks/skill_gate.py"
RULES = "implement:\n  requires: [spec-write, spec-review]\ncommit: [code-review]\n"


@pytest.fixture
def box(tmp_path):
    home = tmp_path / "home"
    (home / ".coworker/analytics/sessions/s1").mkdir(parents=True)
    rules = home / "skill-rules.yaml"
    rules.write_text(RULES)
    (home / ".coworker/walter-worker.json").write_text(json.dumps({"skills": {"rules_file": "~/skill-rules.yaml"}}))

    class Box:
        pass

    b = Box()
    b.home, b.rules, b.session = home, rules, home / ".coworker/analytics/sessions/s1"

    def call(skill, session="s1"):
        payload = {"tool_name": "Skill", "tool_input": {"skill": skill}, "session_id": session}
        r = subprocess.run([sys.executable, str(GATE)], input=json.dumps(payload), capture_output=True, text=True,
                           env={"HOME": str(home), "PATH": "/usr/bin:/bin"})
        assert r.returncode == 0 and not r.stderr
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if r.stdout else ""

    def record(file, *rows):
        with open(b.session / file, "a") as f:
            f.writelines(json.dumps(row) + "\n" for row in rows)

    def ran(skill, call_id, refused=False):
        record("tools.jsonl", {"phase": "before", "tool": "Skill", "call_id": call_id, "args": {"skill": skill}})
        if not refused:
            record("tools.jsonl", {"phase": "after", "tool": "Skill", "call_id": call_id})

    b.call, b.record, b.ran = call, record, ran
    return b


def test_a_skill_is_refused_until_what_it_needs_has_run(box):
    reason = box.call("implement")
    assert "needs spec-write, spec-review to have run first in this session" in reason
    assert str(box.rules) in reason
    box.ran("the-super-lab:spec-write", "c1")
    assert "needs spec-review to have run first" in box.call("mattpocock-skills:implement")
    box.ran("spec-review", "c2")
    assert box.call("implement") == ""


def test_a_refused_call_does_not_count_as_a_run(box):
    box.ran("code-review", "c1", refused=True)
    assert "needs code-review" in box.call("commit")
    box.ran("code-review", "c2")
    assert box.call("commit") == ""


def test_a_skill_the_user_typed_counts(box):
    box.record("messages.jsonl", {"type": "user", "content": "/code-review high"},
               {"type": "user", "content": "please commit / push"})
    assert box.call("commit") == ""


def test_another_session_starts_with_nothing(box):
    box.ran("code-review", "c1")
    assert "needs code-review" in box.call("commit", session="s2")


def test_a_needed_skill_that_is_switched_off_goes_to_the_user(box):
    (box.home / ".coworker/flags.json").write_text(json.dumps({"skill:spec-review": False}))
    reason = box.call("implement")
    assert "needs spec-write, spec-review" in reason and "Run them" not in reason
    assert "switched off spec-review" in reason and "type /spec-review" in reason
    box.record("messages.jsonl", {"type": "user", "content": "/spec-review"})
    assert "Run it, then call implement again" in box.call("implement")


def test_the_refusal_names_the_flag_that_is_off(box):
    (box.home / ".coworker/flags.json").write_text(json.dumps({"skill:lab:bug": False, "skill:commit": False}))
    assert "`ww flag on skill:lab:bug`" in box.call("lab:bug")
    assert "`ww flag on skill:commit`" in box.call("lab:commit")


def test_spaces_around_the_file_name_do_not_switch_the_order_off(box):
    (box.home / ".coworker/walter-worker.json").write_text(json.dumps({"skills": {"rules_file": " ~/skill-rules.yaml "}}))
    assert "needs code-review" in box.call("commit")


def test_a_skill_with_no_rule_runs(box):
    assert box.call("research") == ""


@pytest.mark.parametrize("text, name", [
    (json.dumps({"rules": {"commit": {"requires": ["code-review"]}}}), "rules.json"),
    ("rules:\n  commit:\n    requires:\n      - code-review\n", "rules.yml"),
])
def test_the_rules_may_be_json_or_sit_under_rules(box, text, name):
    (box.home / name).write_text(text)
    (box.home / ".coworker/walter-worker.json").write_text(json.dumps({"skills": {"rules_file": f"~/{name}"}}))
    assert "needs code-review" in box.call("commit")


@pytest.mark.parametrize("break_it", ["no setting", "no file", "not yaml"])
def test_without_usable_rules_nothing_is_refused(box, break_it):
    if break_it == "no setting":
        (box.home / ".coworker/walter-worker.json").unlink()
    elif break_it == "no file":
        box.rules.unlink()
    else:
        box.rules.write_text("implement: [unclosed\n")
    assert box.call("implement") == ""
