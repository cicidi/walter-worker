"""Feature flags: the file, the CLI, the dashboard API and the hook that refuses an off skill."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from ww import flags
from ww.cli import main
from ww.dashboard.app import app

HEADERS = {"X-Coworker-Dashboard": "1"}
HERE = {"base_url": "http://127.0.0.1:8099", "client": ("127.0.0.1", 50000)}
GATE = Path(__file__).resolve().parents[2] / "src/ww/analytics/hooks/skill_gate.py"


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("WW_FLAGS_FILE", str(tmp_path / "flags.json"))
    monkeypatch.setenv("WW_SKILLS_DIR", str(tmp_path / "skills"))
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


def test_a_file_that_cannot_be_read_is_said_and_never_replaced(box):
    broken = '{"skill:wayfinder": false,}'
    (box / "flags.json").write_text(broken)
    run = CliRunner().invoke
    said = run(main, ["flag", "list"]).output
    assert "cannot be read" in said and "a skill you switched off runs" in said
    assert "cannot be read" in run(main, ["flag", "is", "skill:wayfinder"]).output
    result = run(main, ["flag", "off", "skill:spec-write"])
    assert result.exit_code == 1 and "cannot be read" in result.output and "Traceback" not in result.output
    client = TestClient(app, **HERE)
    assert any("flags.json cannot be read" in p for p in client.get("/api/v2/settings").json()["problems"])
    answer = client.post("/api/v2/settings/skill:spec-write", headers=HEADERS, json={"was": True, "value": False})
    assert (answer.status_code, answer.json()["detail"]["error"]) == (409, "damaged")
    assert (box / "flags.json").read_text() == broken


def test_a_skill_that_is_off_can_be_switched_on_again_when_its_folder_is_gone(box):
    flags.set_flag("skill:wayfinder", False)
    (box / "skills/wayfinder/SKILL.md").unlink()
    row = flags.listing()[-1]
    assert (row["name"], row["on"]) == ("skill:wayfinder", False) and "plugin's skill" in row["what"]
    assert "deny" in gate(box, "my-plugin:wayfinder")
    assert CliRunner().invoke(main, ["flag", "on", "skill:wayfinder"]).exit_code == 0
    assert gate(box, "my-plugin:wayfinder") == ""


def test_switches_at_the_same_moment_are_all_kept(box):
    names = [f"skill:s{i}" for i in range(12)]
    for name in names:
        (box / "skills" / name[6:]).mkdir()
        (box / "skills" / name[6:] / "SKILL.md").write_text("x")
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(lambda name: flags.set_flag(name, False), names))
    assert flags.load() == dict.fromkeys(names, False)


def test_a_linked_file_stays_a_link_and_other_values_stay(box):
    (box / "dotfiles.json").write_text('{"note": "mine"}')
    (box / "flags.json").symlink_to(box / "dotfiles.json")
    flags.set_flag("judge-strict", True)
    assert (box / "flags.json").is_symlink()
    assert json.loads((box / "dotfiles.json").read_text()) == {"judge-strict": True, "note": "mine"}


def test_the_cli_switches_and_answers_with_an_exit_code(box):
    run = CliRunner().invoke
    assert run(main, ["flag", "off", "skill:wayfinder"]).output == "skill:wayfinder: off\n"
    r = run(main, ["flag", "is", "skill:wayfinder"])
    assert (r.output, r.exit_code) == ("off\n", 1)
    assert run(main, ["flag", "is", "handoff-skeleton"]).exit_code == 0
    r = run(main, ["flag", "is", "handoff-skeletton"])
    assert r.exit_code == 2 and "No flag named" in r.output
    assert "off  skill:wayfinder" in run(main, ["flag", "list"]).output
    assert run(main, ["flag", "on", "nope"]).exit_code != 0


def test_the_api_lists_and_switches(box):
    client = TestClient(app, **HERE)

    def shown():
        return {r["name"]: r["value"] for r in client.get("/api/v2/settings").json()["settings"] if r["name"] in flags.FEATURES or r["name"].startswith("skill:")}

    def put(name, value, headers=HEADERS):
        return client.post(f"/api/v2/settings/{name}", headers=headers, json={"was": not value, "value": value}).status_code

    assert shown() == {"handoff-skeleton": True, "gold-eval-repair": True, "judge-strict": False, "skill:spec-write": True, "skill:wayfinder": True}
    assert put("skill:spec-write", False) == 200
    assert not flags.is_on("skill:spec-write") and shown()["skill:spec-write"] is False
    assert put("skill:spec-write", True, headers={}) == 403
    assert put("nope", True) == 404



def gate(box, skill, tool="Skill"):
    payload = {"tool_name": tool, "tool_input": {"skill": skill}}
    env = {"WW_FLAGS_FILE": str(box / "flags.json"), "PATH": "/usr/bin:/bin"}
    return subprocess.run([sys.executable, str(GATE)], input=json.dumps(payload), capture_output=True,
                          text=True, env=env).stdout


def test_the_hook_refuses_only_a_skill_that_is_switched_off(box):
    assert gate(box, "wayfinder") == "", "no file: everything runs"
    flags.set_flag("skill:wayfinder", False)
    out = json.loads(gate(box, "wayfinder"))["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny" and "ww flag on skill:wayfinder" in out["permissionDecisionReason"]
    assert json.loads(gate(box, "my-plugin:wayfinder"))["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert gate(box, "spec-write") == ""
    assert gate(box, "wayfinder", tool="Read") == ""
