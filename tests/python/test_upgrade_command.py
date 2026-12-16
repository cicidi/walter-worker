"""Tests for the upgrade command: it no longer touches ~/.claude/CLAUDE.md (DSGN-F)."""
from pathlib import Path

from click.testing import CliRunner

from coworker.cli import main
from coworker.templates.global_claude_md import generate_global_claude_md


def _setup_home(tmp_path, monkeypatch, content=None):
    home = tmp_path / "home"
    home.mkdir()
    claude = home / ".claude"
    claude.mkdir(parents=True)
    md = claude / "CLAUDE.md"
    if content is not None:
        md.write_text(content, encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    return md


def test_upgrade_leaves_the_global_claude_md_alone(tmp_path, monkeypatch):
    """upgrade no longer merges the template: ~/.claude/CLAUDE.md is byte-identical (DSGN-F)."""
    edited = generate_global_claude_md().replace(
        "Behavioral guidelines to reduce common LLM coding mistakes.", "MY CUSTOM BODY TEXT"
    ) + "\n## My Custom Rules\nmy content\n"
    md = _setup_home(tmp_path, monkeypatch, content=edited)
    before = md.read_bytes()

    for args in (["upgrade", "--yes"], ["upgrade", "--dry-run"], ["upgrade"]):
        result = CliRunner().invoke(main, args)
        assert result.exit_code == 0, f"failed: {result.output}"
        assert md.read_bytes() == before
    assert not (tmp_path / "home" / ".coworker" / "claude-md-base.md").exists()


def test_upgrade_creates_no_global_claude_md(tmp_path, monkeypatch):
    md = _setup_home(tmp_path, monkeypatch, content=None)
    result = CliRunner().invoke(main, ["upgrade", "--yes"])
    assert result.exit_code == 0, result.output
    assert not md.exists()


def test_upgrade_names_the_template_to_copy_by_hand(tmp_path, monkeypatch):
    from coworker.templates import global_claude_md

    _setup_home(tmp_path, monkeypatch, content="# mine\n")
    result = CliRunner().invoke(main, ["upgrade", "--yes"])
    assert str(Path(global_claude_md.__file__)) in result.output
    assert "not changed" in result.output


def test_upgrade_has_no_force_option():
    """--force only chose the template's side of a merge that no longer exists."""
    result = CliRunner().invoke(main, ["upgrade", "--force"])
    assert result.exit_code != 0


class TestShippedGlobalTemplate:
    """The global template is a reference file a user may copy into ~/.claude/CLAUDE.md.

    It carried the author's own projects and paths as illustrative examples.
    A stranger installing walter-worker has never heard of any of them, so the
    guidance reads as broken rather than as an example.
    """

    def test_names_no_project_of_the_authors(self):
        tpl = generate_global_claude_md()
        leaked = [n for n in ("deterministic-workflow", "skill-factory", "cicidi")
                  if n in tpl]
        assert leaked == [], f"author-specific names in the shipped template: {leaked}"

    def test_names_no_absolute_home_path(self):
        import re

        tpl = generate_global_claude_md()
        found = re.findall(r"/home/[a-z0-9_-]+/", tpl)
        assert found == [], f"absolute home paths in the shipped template: {found}"


class TestTemplateSkillReferences:
    """Section 9 of the template sends the agent to skills by name.

    walter-worker-fix and walter-worker-upgrade were dropped from skills/ in a
    consolidation pass, and the template went on promising them — so on every
    install the instruction pointed at a skill nobody had. Reinstating the
    skills is only half the fix; this is the half that notices next time.
    """

    def test_every_walter_worker_skill_the_template_names_is_shipped(self):
        import re

        skills_dir = Path(__file__).resolve().parents[2] / "skills"
        shipped = {p.parent.name for p in skills_dir.glob("*/SKILL.md")}

        named = set(re.findall(r"`(walter-worker-[a-z-]+)`", generate_global_claude_md()))
        assert named, "expected the template to name at least one skill"

        missing = sorted(named - shipped)
        assert missing == [], (
            f"the global template invokes skills that are not shipped: {missing}"
        )
