"""Tests for coworker.memory.pending — staged skill review queue."""

from __future__ import annotations

import json
import pathlib
from datetime import datetime, timedelta, timezone

import pytest

from coworker.memory import pending
from coworker.memory import safety


@pytest.fixture(autouse=True)
def _isolate_circuit_breaker(tmp_path, monkeypatch):
    """Keep stage_skill's circuit-breaker state out of the real HOME.

    stage_skill consults memory.safety, whose state file lives under
    ~/.coworker/safety/. Without this, staged test skills are recorded there -
    and after three of them the breaker trips and every later test fails.
    """
    monkeypatch.setattr(
        safety, "_circuit_state_path", lambda: tmp_path / "circuit_state.json"
    )
    # approve() promotes into the active skills dir; without this the tests
    # write real skills into ~/.coworker/skills/.
    monkeypatch.setattr(pending, "DEFAULT_ACTIVE_DIR", str(tmp_path / "skills"))
    # approve() also writes the skill into the two IDE command dirs.
    monkeypatch.setattr(
        pending,
        "DEFAULT_IDE_COMMAND_DIRS",
        (str(tmp_path / "commands"), str(tmp_path / "instructions")),
    )


class TestStageListApproveReject:
    def test_stage_and_list(self, tmp_path, monkeypatch):
        pending_dir = tmp_path / "pending_skills"
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(pending_dir))

        sid = pending.stage_skill("Test Skill", "A test skill", 15, "sess_001")
        assert len(sid) > 0

        items = pending.list_pending()
        assert len(items) == 1
        assert items[0]["name"] == "Test Skill"
        assert items[0]["status"] == "pending"

    def test_approve(self, tmp_path, monkeypatch):
        pending_dir = tmp_path / "pending_skills"
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(pending_dir))

        sid = pending.stage_skill("Approve Me", "desc", 10, "sess_x")
        assert pending.approve(sid) is True
        items = pending.list_pending()
        assert items[0]["status"] == "approved"

    def test_reject(self, tmp_path, monkeypatch):
        pending_dir = tmp_path / "pending_skills"
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(pending_dir))

        sid = pending.stage_skill("Reject Me", "desc", 10, "sess_x")
        assert pending.reject(sid) is True
        items = pending.list_pending()
        assert items[0]["status"] == "rejected"

    def test_approve_nonexistent(self, tmp_path, monkeypatch):
        pending_dir = tmp_path / "pending_skills"
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(pending_dir))
        assert pending.approve("nonexistent") is False

    def test_reject_nonexistent(self, tmp_path, monkeypatch):
        pending_dir = tmp_path / "pending_skills"
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(pending_dir))
        assert pending.reject("nonexistent") is False

    def test_list_empty_dir(self, tmp_path, monkeypatch):
        pending_dir = tmp_path / "nonexistent"
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(pending_dir))
        assert pending.list_pending() == []

    def test_batch_approve(self, tmp_path, monkeypatch):
        pending_dir = tmp_path / "pending_skills"
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(pending_dir))

        pending.stage_skill("Skill A", "", 10, "s1")
        pending.stage_skill("Skill B", "", 12, "s1")
        pending.stage_skill("Skill C", "sudo reboot", 12, "s1")
        count, refused = pending.batch_approve()
        assert count == 2
        assert list(refused) == ["skill-c"] and "sudo" in refused["skill-c"]


class TestExpire:
    def test_expire_old_items(self, tmp_path, monkeypatch):
        pending_dir = tmp_path / "pending_skills"
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(pending_dir))

        sid = pending.stage_skill("Old Skill", "", 10, "s1")

        # Manually backdate the file
        item_path = pending_dir / f"{sid}.json"
        data = json.loads(item_path.read_text())
        old_date = (datetime.now(timezone.utc) - timedelta(days=31)).strftime("%Y-%m-%dT%H:%M:%SZ")
        data["staged_at"] = old_date
        item_path.write_text(json.dumps(data))

        count = pending.expire_old_items(days=30)
        assert count == 1

    def test_recent_items_not_expired(self, tmp_path, monkeypatch):
        pending_dir = tmp_path / "pending_skills"
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(pending_dir))

        pending.stage_skill("Recent Skill", "", 10, "s1")
        count = pending.expire_old_items(days=30)
        assert count == 0

    def test_already_approved_not_expired(self, tmp_path, monkeypatch):
        pending_dir = tmp_path / "pending_skills"
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(pending_dir))

        sid = pending.stage_skill("Approved Old", "", 10, "s1")
        pending.approve(sid)

        # Backdate
        item_path = pending_dir / f"{sid}.json"
        data = json.loads(item_path.read_text())
        old_date = (datetime.now(timezone.utc) - timedelta(days=31)).strftime("%Y-%m-%dT%H:%M:%SZ")
        data["staged_at"] = old_date
        data["status"] = "approved"
        item_path.write_text(json.dumps(data))

        count = pending.expire_old_items(days=30)
        assert count == 0  # Already approved, skip


class TestStageSkillIsGated:
    """The circuit breaker must actually gate staging.

    memory/safety.py implements a limit of 3 auto-evolutions per 24h and says it
    "prevents runaway autonomous behavior", and the spec repeats the cap - but
    nothing consulted it. This function staged unconditionally, and
    capture._stage_skill wrote the pending file itself without calling here.
    """

    def test_staging_stops_after_the_limit(self, tmp_path, monkeypatch):
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(tmp_path / "p"))
        from coworker.memory import safety

        for i in range(safety.CIRCUIT_BREAKER_LIMIT):
            pending.stage_skill(f"skill-{i}", "d", 10, "s")

        with pytest.raises(RuntimeError, match="Circuit breaker"):
            pending.stage_skill("one-too-many", "d", 10, "s")

    def test_a_staged_skill_is_recorded(self, tmp_path, monkeypatch):
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(tmp_path / "p"))
        from coworker.memory import safety

        pending.stage_skill("recorded", "d", 10, "s")

        state = json.loads(safety._circuit_state_path().read_text())
        assert state["count"] == 1
        assert state["history"][0]["skill"] == "recorded"

    def test_capture_no_longer_writes_around_the_gate(self):
        """capture._stage_skill must delegate, not write the JSON itself."""
        import inspect

        from coworker.memory import capture

        src = inspect.getsource(capture._stage_skill)
        assert "from coworker.memory.pending import stage_skill" in src
        assert "write_text" not in src, (
            "capture._stage_skill is writing the pending file itself again, "
            "which skips the circuit breaker"
        )


class TestPromoteKeepsIdeDirsInStep:
    """A promoted skill must land in both IDE command directories.

    install.sh keeps ~/.claude/commands/ and ~/.opencode/instructions/ identical
    (step 11 mirrors one into the other, and the health check reports any
    difference as COMMANDS_DIFF). Promoting a skill wrote to the Claude dir
    only, so every promotion turned the health check red until the next sync.
    """

    @pytest.fixture(autouse=True)
    def _ide_dirs(self, tmp_path, monkeypatch):
        dirs = (str(tmp_path / "commands"), str(tmp_path / "instructions"))
        monkeypatch.setattr(pending, "DEFAULT_IDE_COMMAND_DIRS", dirs)
        monkeypatch.setattr("coworker.config.opencode_enabled", lambda: True)
        return dirs

    def test_with_opencode_off_only_the_claude_dir_gets_it(self, tmp_path, monkeypatch, _ide_dirs):
        import pathlib

        monkeypatch.setattr("coworker.config.opencode_enabled", lambda: False)
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(tmp_path / "p"))
        monkeypatch.setattr(pending, "DEFAULT_ACTIVE_DIR", str(tmp_path / "a"))
        pending.stage_skill("Claude Only", "d", 10, "s")
        assert pending.approve("claude-only") is True
        assert (pathlib.Path(_ide_dirs[0]) / "claude-only.md").exists()
        assert not pathlib.Path(_ide_dirs[1]).exists()

    def test_promote_writes_to_both(self, tmp_path, monkeypatch, _ide_dirs):
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(tmp_path / "p"))
        monkeypatch.setattr(pending, "DEFAULT_ACTIVE_DIR", str(tmp_path / "a"))

        pending.stage_skill("Both Dirs", "d", 10, "s")
        assert pending.approve("both-dirs") is True

        for d in _ide_dirs:
            assert (pathlib.Path(d) / "both-dirs.md").is_file(), f"missing in {d}"

    def test_the_file_can_be_read_and_says_the_method(self, tmp_path, monkeypatch, _ide_dirs):
        """52 of the 135 drafts that waited on 2026-12-14 had a colon or the like that broke the header."""
        from coworker.config import _parse_skill_frontmatter

        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(tmp_path / "p"))
        monkeypatch.setattr(pending, "DEFAULT_ACTIVE_DIR", str(tmp_path / "a"))
        method = 'Use it when: a "fix" touches stored figures.\n# 先复制数据库'

        pending.stage_skill("Check Data", method, 10, "s")
        assert pending.approve("check-data") is True

        for d in _ide_dirs:
            file = pathlib.Path(d) / "check-data.md"
            assert _parse_skill_frontmatter(file) == ("check-data", method)
            assert method in file.read_text().split("---\n")[2]

    def test_the_two_dirs_stay_equal(self, tmp_path, monkeypatch, _ide_dirs):
        monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(tmp_path / "p"))
        monkeypatch.setattr(pending, "DEFAULT_ACTIVE_DIR", str(tmp_path / "a"))

        pending.stage_skill("Only One", "d", 10, "s")
        pending.approve("only-one")

        sets = [{f.name for f in pathlib.Path(d).glob("*.md")} for d in _ide_dirs]
        assert sets[0] == sets[1], "promoting left the IDE dirs out of step"


def test_a_rejected_skill_is_not_approved_later(tmp_path, monkeypatch):
    from click.testing import CliRunner

    from coworker.cli import main
    from coworker.memory.pending import approve, list_pending, reject, stage_skill

    monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(tmp_path / "queue"))
    monkeypatch.setattr(pending, "DEFAULT_ACTIVE_DIR", str(tmp_path / "skills"))
    monkeypatch.setattr(pending, "DEFAULT_IDE_COMMAND_DIRS", (str(tmp_path / "commands"),))
    stage_skill("one skill", "does a thing", 12, "s1")
    assert reject("one-skill") and not approve("one-skill")
    assert not (tmp_path / "skills").exists() and list_pending()[0]["status"] == "rejected"
    said = CliRunner().invoke(main, ["skill", "approve", "one-skill"]).output
    assert "Not found" not in said and "rejected" in said and "skill new" in said

    stage_skill("one skill", "does a thing", 12, "s2")  # proposed again: the user decides again
    assert approve("one-skill")
    assert json.loads((tmp_path / "skills/one-skill/usage.json").read_text())["state"] == "active"

    stage_skill("other", "sudo reboot", 12, "s3")
    assert not approve("other")
    assert "sudo" in CliRunner().invoke(main, ["skill", "approve", "other"]).output


@pytest.fixture
def ww(tmp_path, monkeypatch):
    from click.testing import CliRunner

    from coworker.cli import main

    monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(tmp_path / "queue"))
    monkeypatch.setattr("coworker.config.opencode_enabled", lambda: False)
    return lambda *args: CliRunner().invoke(main, ["skill", *args])


def test_the_list_says_what_a_skill_does_and_the_id_to_approve_it_by(ww):
    pending.stage_skill("Run Tests", "Run the tests [fast] before a commit", 12, "s1")

    said = ww("pending").output

    assert "run-tests" in said and "Run the tests [fast] before a commit" in said and "s1" in said


@pytest.mark.parametrize("text", ["{broken", "[]", '{"status": "pending"}', '{"name": 5}'])
def test_a_record_that_cannot_be_read_stops_nothing(ww, tmp_path, text):
    pending.stage_skill("good one", "d", 12, "s1")
    (tmp_path / "queue" / "odd.json").write_text(text)

    assert [item["id"] for item in pending.list_pending()] == ["good-one"]
    assert ww("pending").exit_code == 0
    said = ww("approve", "odd")
    assert said.exit_code == 0 and "cannot be read" in said.output
    assert not pending.reject("odd") and (tmp_path / "queue" / "odd.json").read_text() == text


@pytest.mark.parametrize("place", ["skills/mine/SKILL.md", "commands/mine.md"])
def test_a_proposal_does_not_take_over_the_users_skill_of_that_name(ww, tmp_path, place):
    pending.stage_skill("mine", "from the agent", 12, "s1")
    file = tmp_path / place
    file.parent.mkdir(parents=True)
    file.write_text("the user's own")

    said = ww("approve", "mine").output

    assert "Not approved" in said and "mine" in said and "already" in said
    assert file.read_text() == "the user's own"
    assert not (tmp_path / "skills" / "mine" / "usage.json").exists()
    assert pending.list_pending()[0]["status"] == "pending"
    assert "Not approved: mine" in ww("pending", "--approve-all").output


def test_a_skill_is_approved_only_once_it_is_in_its_place(ww, tmp_path):
    pending.stage_skill("one skill", "d", 12, "s1")
    (tmp_path / "skills").write_text("a file where the folder goes")
    with pytest.raises(OSError):
        pending.approve("one-skill")
    assert pending.list_pending()[0]["status"] == "pending"

    (tmp_path / "skills").unlink()
    assert pending.approve("one-skill")
    skill = tmp_path / "skills" / "one-skill" / "SKILL.md"
    skill.write_text("edited by the user")
    assert pending.approve("one-skill") and skill.read_text() == "edited by the user"


def test_rejecting_an_approved_skill_says_that_it_stays_installed(ww, tmp_path):
    pending.stage_skill("one skill", "d", 12, "s1")
    assert "stays installed" not in ww("reject", "one-skill").output
    pending.stage_skill("one skill", "d", 12, "s1")
    ww("approve", "one-skill")
    assert "stays installed" in ww("reject", "one-skill").output
    assert (tmp_path / "commands" / "one-skill.md").exists()
