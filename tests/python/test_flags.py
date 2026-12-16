"""Feature flags: the file, the CLI, the dashboard API and the hook that refuses an off skill."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from coworker import flags
from coworker.cli import main
from coworker.dashboard.app import app

HEADERS = {"X-Coworker-Dashboard": "1"}
GATE = Path(__file__).resolve().parents[2] / "src/coworker/analytics/hooks/skill_gate.py"


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("COWORKER_FLAGS_FILE", str(tmp_path / "flags.json"))
    monkeypatch.setenv("COWORKER_SKILLS_DIR", str(tmp_path / "skills"))
    for name in ("spec-write", "wayfinder"):
        (tmp_path / "skills" / name).mkdir(parents=True)
        (tmp_path / "skills" / name / "SKILL.md").write_text("---\nname: x\n---\n")
    (tmp_path / "skills" / "not-a-skill").mkdir()
    return tmp_path


def test_a_missing_file_means_every_flag_has_its_default(box):
    assert flags.is_on("handoff-skeleton") and flags.is_on("skill:wayfinder") and not flags.is_on("judge-strict")
    names = [r["name"] for r in flags.listing()]
    assert names[:3] == list(flags.FEATURES) and names[3:] == ["skill:spec-write", "skill:wayfinder"]


def test_a_switch_is_saved_and_read_back(box):
    flags.set_flag("skill:wayfinder", False)
    flags.set_flag("judge-strict", True)
    assert json.loads((box / "flags.json").read_text()) == {"judge-strict": True, "skill:wayfinder": False}
    assert not flags.is_on("skill:wayfinder") and flags.is_on("skill:spec-write")


def test_an_unknown_name_is_refused_and_nothing_is_written(box):
    with pytest.raises(KeyError):
        flags.set_flag("skill:not-a-skill", False)
    assert not (box / "flags.json").exists()


def test_a_broken_file_counts_as_no_file(box):
    (box / "flags.json").write_text("{not json")
    assert flags.is_on("handoff-skeleton")


def test_the_cli_switches_and_answers_with_an_exit_code(box):
    run = CliRunner().invoke
    assert run(main, ["flag", "off", "skill:wayfinder"]).output == "skill:wayfinder: off\n"
    r = run(main, ["flag", "is", "skill:wayfinder"])
    assert (r.output, r.exit_code) == ("off\n", 1)
    assert run(main, ["flag", "is", "handoff-skeleton"]).exit_code == 0
    assert "off  skill:wayfinder" in run(main, ["flag", "list"]).output
    assert run(main, ["flag", "on", "nope"]).exit_code != 0


def test_the_api_lists_and_switches(box):
    client = TestClient(app)
    body = client.get("/api/v2/flags").json()
    assert body["total"] == 5 and body["on"] == 4 and body["path"] == str(box / "flags.json")
    res = client.post("/api/v2/flags/skill:spec-write?on=false", headers=HEADERS)
    assert res.status_code == 200 and res.json() == {"name": "skill:spec-write", "on": False}
    assert client.get("/api/v2/flags").json()["on"] == 3
    assert client.post("/api/v2/flags/skill:spec-write?on=true").status_code in (400, 403)
    assert client.post("/api/v2/flags/nope?on=true", headers=HEADERS).status_code == 404


def gate(box, skill, tool="Skill"):
    payload = {"tool_name": tool, "tool_input": {"skill": skill}}
    env = {"COWORKER_FLAGS_FILE": str(box / "flags.json"), "PATH": "/usr/bin:/bin"}
    return subprocess.run([sys.executable, str(GATE)], input=json.dumps(payload), capture_output=True,
                          text=True, env=env).stdout


def test_the_hook_refuses_only_a_skill_that_is_switched_off(box):
    assert gate(box, "wayfinder") == "", "no file: everything runs"
    flags.set_flag("skill:wayfinder", False)
    out = json.loads(gate(box, "wayfinder"))["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny" and "coworker flag on skill:wayfinder" in out["permissionDecisionReason"]
    assert json.loads(gate(box, "my-plugin:wayfinder"))["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert gate(box, "spec-write") == ""
    assert gate(box, "wayfinder", tool="Read") == ""
