"""`ww skill import` (PRD 2026-12-23 P2-8, P2-6): the skills of a folder become /coworker:<skill>."""
import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from ww import skill_import
from ww.cli import main


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setattr(skill_import.backup, "BACKUP_ROOT", tmp_path / "backups")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    return folder


def skill(folder: Path, name: str, text="Do it.\n") -> Path:
    (folder / name).mkdir(parents=True, exist_ok=True)
    (folder / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: d\n---\n{text}")
    return folder / name


def run(*args, **kw):
    return CliRunner().invoke(main, ["skill", "import", *map(str, args)], **kw)


def test_the_skills_of_a_folder_become_the_plugin_coworker(home, tmp_path):
    source = tmp_path / "company"
    (skill(source / "skills", "deploy") / "scripts").mkdir()
    (source / "skills/deploy/scripts/go.sh").write_text("echo go\n")
    skill(source / "skills/testing", "fix-pr-loop")
    skill(source / ".claude/skills", "hidden")
    said = run(source)
    assert said.exit_code == 0, said.output
    plugin = home / ".claude/skills/coworker"
    assert json.loads((plugin / ".claude-plugin/plugin.json").read_text())["name"] == "coworker"
    assert sorted(p.name for p in (plugin / "skills").iterdir()) == ["deploy", "fix-pr-loop"]
    assert (plugin / "skills/deploy/scripts/go.sh").read_text() == "echo go\n"
    assert "/coworker:<skill>" in said.output


def test_a_second_import_updates_what_changed_there_and_keeps_what_was_edited_here(home, tmp_path):
    source = tmp_path / "s"
    for name in ("same", "newer", "edited"):
        skill(source, name)
    run(source)
    copies = home / ".claude/skills/coworker/skills"
    skill(source, "newer", "Do it better.\n")
    skill(source, "edited", "Their change.\n")
    skill(copies, "edited", "My change.\n")
    said = run(source).output
    assert "same: already here" in said and "newer: updated" in said and "edited: kept" in said
    assert "better" in (copies / "newer/SKILL.md").read_text() and "My change" in (copies / "edited/SKILL.md").read_text()
    assert "edited: updated" in run(source, "--force").output
    assert "Their change" in (copies / "edited/SKILL.md").read_text()
    assert any("My change" in f.read_text() for f in (tmp_path / "backups").rglob("SKILL.md")), "and it is backed up"


def test_a_dry_run_writes_nothing(home, tmp_path):
    skill(tmp_path / "s", "deploy")
    assert "deploy: would be imported" in run(tmp_path / "s", "--dry-run").output
    assert not (home / ".claude").exists()


def test_a_skill_that_a_plugin_has_is_left_out_unless_it_is_named(home, tmp_path, monkeypatch):
    monkeypatch.setattr(skill_import.migrate, "plugin_skill_names", lambda *a: {"research"})
    skill(tmp_path / "s", "research")
    skill(tmp_path / "s", "deploy")
    assert "research: left out" in run(tmp_path / "s").output
    copies = home / ".claude/skills/coworker/skills"
    assert [p.name for p in copies.iterdir()] == ["deploy"]
    assert "research: imported" in run(tmp_path / "s", "--only", "research").output
    assert run(tmp_path / "s", "--only", "nope").exit_code == 1


def test_secrets_and_links_out_of_the_skill_are_not_copied(home, tmp_path):
    made = skill(tmp_path / "s", "deploy")
    (made / ".env").write_text("KEY=1\n")
    (tmp_path / "private.txt").write_text("private\n")
    (made / "leak.txt").symlink_to(tmp_path / "private.txt")
    (made / "conf.txt").symlink_to(made / ".env")
    run(tmp_path / "s")
    copy = home / ".claude/skills/coworker/skills/deploy"
    assert [p.name for p in copy.iterdir()] == ["SKILL.md"]


def test_a_skill_factory_on_this_machine_is_found(home):
    skill(home / "project/skill-factory/skills", "deploy")
    said = run()
    assert said.exit_code == 0 and "Found" in said.output and "deploy: imported" in said.output


def test_the_project_catalog_says_where_skill_factory_is(home, tmp_path, monkeypatch):
    from ww.models import ProjectCatalog, ProjectEntry

    (tmp_path / "elsewhere").mkdir()
    held = ProjectCatalog(projects=[ProjectEntry(name="skill-factory", local_path=str(tmp_path / "elsewhere"))])
    monkeypatch.setattr(skill_import, "load_project_catalog", lambda: held)
    assert skill_import.find_source(home) == tmp_path / "elsewhere"


def test_with_no_folder_found_or_given_it_says_what_to_do(home):
    said = run()
    assert said.exit_code == 1 and "ww skill import <folder>" in said.output


def test_a_folder_that_someone_else_made_is_not_touched(home, tmp_path):
    mine = home / ".claude/skills/coworker"
    mine.mkdir(parents=True)
    (mine / "SKILL.md").write_text("mine\n")
    skill(tmp_path / "s", "deploy")
    said = run(tmp_path / "s")
    assert said.exit_code == 1 and "was not made by this command" in said.output
    assert [p.name for p in mine.iterdir()] == ["SKILL.md"]


def test_the_imported_skills_are_not_their_own_source(home, tmp_path):
    skill(tmp_path / "s", "deploy")
    run(tmp_path / "s")
    assert run(home / ".claude/skills").exit_code == 1


def test_a_folder_without_skills_says_so(home, tmp_path):
    (tmp_path / "empty").mkdir()
    said = run(tmp_path / "empty")
    assert said.exit_code == 1 and "No skill in" in said.output


def test_a_file_the_user_added_to_a_copy_keeps_it(home, tmp_path):
    skill(tmp_path / "s", "deploy")
    run(tmp_path / "s")
    copy = home / ".claude/skills/coworker/skills/deploy"
    (copy / ".env").write_text("KEY=mine\n")
    skill(tmp_path / "s", "deploy", "Newer.\n")
    assert "deploy: kept" in run(tmp_path / "s").output
    assert (copy / ".env").read_text() == "KEY=mine\n"


@pytest.mark.parametrize("first", [True, False])
def test_an_import_that_was_cut_short_can_be_run_again(home, tmp_path, monkeypatch, first):
    made = skill(tmp_path / "s", "deploy")
    (made / "z.txt").write_text("1\n")
    copy = home / ".claude/skills/coworker/skills/deploy"
    if not first:
        run(tmp_path / "s")
        skill(tmp_path / "s", "deploy", "Newer.\n")
    real = skill_import.shutil.copy2

    def cut(source, target):
        if str(source).endswith("z.txt"):
            raise KeyboardInterrupt
        return real(source, target)

    with monkeypatch.context() as during:
        during.setattr(skill_import.shutil, "copy2", cut)
        run(tmp_path / "s")
    assert copy.exists() is not first, "what was there stays whole until the new copy is"
    assert ("imported" if first else "updated") in run(tmp_path / "s").output
    assert (copy / "z.txt").exists() and (copy / "SKILL.md").read_text() == (made / "SKILL.md").read_text()


def test_what_cannot_be_imported_is_said(home, tmp_path):
    source = tmp_path / "s"
    skill(source / "archive", "deploy")
    skill(source / "skills", "deploy")
    skill(source, "two words")
    (source / "linked").mkdir()
    (tmp_path / "elsewhere.md").write_text("x\n")
    (source / "linked/SKILL.md").symlink_to(tmp_path / "elsewhere.md")
    said = run(source).output
    assert "deploy: left out: more than one folder" in said
    assert "two words: left out" in said and "linked: left out" in said
    assert not (home / ".claude/skills/coworker").exists()


def test_a_repository_with_a_skill_file_at_its_top_gives_the_skills_below(home, tmp_path):
    skill(tmp_path, "repo")
    skill(tmp_path / "repo/skills", "deploy")
    assert "deploy: imported" in run(tmp_path / "repo").output


def test_a_skill_file_in_small_letters_is_the_skill_file(tmp_path):
    """A Mac finds skill.md when asked for SKILL.md, so the folder counts as a skill there; it was then left out as a link."""
    (tmp_path / "skill.md").write_text("text")
    assert skill_import._files(tmp_path) == {"SKILL.md": tmp_path / "skill.md"}
