"""TST-AQ, TST-AJ: the name of a skill is small letters, digits and dashes, and stays in its folder (core-cli PRD-AG)."""
import json

import pytest
from click.testing import CliRunner

from coworker.cli import main
from coworker.memory import pending, safety

BAD = ["../x", "../../../escaped", "a/b", "a/../../../escaped", "foo: bar", "..", "-rf", "käse", "name\n"]


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setattr("coworker.cli.GLOBAL_DIR", tmp_path / "home/.coworker")
    monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(tmp_path / "home/pending/skills"))
    monkeypatch.setattr(pending, "DEFAULT_ACTIVE_DIR", str(tmp_path / "home/skills"))
    monkeypatch.setattr(pending, "DEFAULT_IDE_COMMAND_DIRS", (str(tmp_path / "home/commands"),))
    monkeypatch.setattr(safety, "_circuit_state_path", lambda: tmp_path / "state.json")
    (tmp_path / "home/pending/skills").mkdir(parents=True)
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    return tmp_path


def files(box):
    return sorted(str(p.relative_to(box)) for p in box.rglob("*") if p.is_file())


@pytest.mark.parametrize("where", ["--global", "--project"])
@pytest.mark.parametrize("name", [*BAD, "My Skill", "a.b", "a_b"])
def test_a_new_skill(box, name, where):
    result = CliRunner().invoke(main, ["skill", "new", where, "--", name])
    assert result.exit_code != 0 and "small letters, digits and dashes" in result.output
    assert not (box / "home/.coworker").exists() and files(box) == []


@pytest.mark.parametrize("name", BAD)
def test_a_proposed_skill(box, name):
    with pytest.raises(RuntimeError, match="small letters, digits and dashes"):
        pending.stage_skill(name, "d", 10, "s")
    assert files(box) == [], "nothing is written, and it does not count against the limit of a day"


def test_capitals_and_spaces_of_a_proposal_are_turned_into_a_name(box):
    assert pending.stage_skill("Cart Check 2", "d", 10, "s") == "cart-check-2"


@pytest.mark.parametrize("name", BAD)
def test_an_approved_skill(box, name):
    """The record may be older than the rule, or written by something else."""
    record = box / "home/pending/skills/old.json"
    record.write_text(json.dumps({"name": name, "description": "d", "source_session": "s", "status": "pending"}))
    assert pending.approve("old") is False
    assert "small letters, digits and dashes" in " ".join(pending.failures("old"))
    assert files(box) == ["home/pending/skills/old.json"]


def test_an_id_does_not_leave_the_queue(box):
    outside = box / "home/pending/other.json"
    outside.write_text(json.dumps({"name": "good", "description": "d", "source_session": "s", "status": "pending"}))
    before = outside.read_text()
    assert pending.approve("../other") is False and pending.reject("../other") is False
    assert pending.find("../other") is None and pending.failures("../other") == []
    assert outside.read_text() == before


def test_a_record_with_an_older_name_can_be_rejected(box):
    (box / "home/pending/skills/foo:-bar.json").write_text(json.dumps({"name": "foo: bar", "status": "pending"}))
    assert pending.reject("foo:-bar") is True


def test_a_project_skill_does_not_install_outside_the_command_folder(box):
    from coworker.config import install_project_skills

    root = box / "cwd"
    for folder, name in (("one", "../../escaped"), ("two", "fine")):
        (root / "skills" / folder).mkdir(parents=True)
        (root / "skills" / folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: d\n---\n")
    assert install_project_skills(root) == 1
    assert (root / ".claude/commands/fine.md").is_file() and not (root / "escaped.md").exists()


def test_sync_does_not_copy_a_skill_outside_the_skills_folder(box, monkeypatch):
    from coworker.adapters import claude
    from coworker.models import CoworkerConfig, Skill

    root = box / "cwd"
    (root / "src").mkdir()
    (root / "src/SKILL.md").write_text("x")
    actions = claude.sync(CoworkerConfig(skills=[Skill(name="../../escaped", path="src")]), project_dir=root)
    assert not (root / "escaped").exists()
    assert any("escaped" in a and "[warn]" in a for a in actions)
