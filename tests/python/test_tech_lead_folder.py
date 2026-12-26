"""The tech-lead folder (walter-worker-swarm TST-G)."""
from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

pytestmark = pytest.mark.real_tech_lead_folder


def _catalog(temp_coworker_dir, root: Path, extra: str = "") -> None:
    for name in ("app-worktrees/app", "lib"):
        (root / name).mkdir(parents=True, exist_ok=True)
    (temp_coworker_dir / "project.yaml").write_text(
        f"projects:\n- name: app\n  local_path: {root}/app-worktrees/app\n- name: lib\n  local_path: {root}/lib\n")
    (temp_coworker_dir / "coworker.yaml").write_text(extra)


def _folder(monkeypatch, temp_coworker_dir):
    from coworker.cli import main

    monkeypatch.setattr("coworker.config.GLOBAL_CONFIG", temp_coworker_dir / "coworker.yaml")
    return CliRunner().invoke(main, ["lead", "folder"])


def test_made_under_the_folder_the_projects_share_and_kept_out_of_the_catalog(monkeypatch, temp_coworker_dir, tmp_path):
    from coworker.config import load_project_catalog

    _catalog(temp_coworker_dir, tmp_path)
    before = (temp_coworker_dir / "project.yaml").read_text()
    out = _folder(monkeypatch, temp_coworker_dir)

    assert out.exit_code == 0, out.output
    assert out.stdout.strip().splitlines()[-1] == str(tmp_path / "tech-lead")
    assert "use the `tech-lead` skill" in (tmp_path / "tech-lead" / "CLAUDE.local.md").read_text()
    assert "projects_root is not set" in out.output and str(tmp_path) in out.output
    # A catalog project without a feature is asked to create one at every session start: the folder stays out.
    assert [p.name for p in load_project_catalog().projects] == ["app", "lib"]
    assert (temp_coworker_dir / "project.yaml").read_text() == before


def test_run_again_it_changes_nothing(monkeypatch, temp_coworker_dir, tmp_path):
    _catalog(temp_coworker_dir, tmp_path)
    _folder(monkeypatch, temp_coworker_dir)
    note = tmp_path / "tech-lead" / "mine.md"
    note.write_text("my own note")
    (tmp_path / "tech-lead" / "CLAUDE.local.md").write_text("edited by the owner")
    before = (temp_coworker_dir / "project.yaml").read_text()

    out = _folder(monkeypatch, temp_coworker_dir)

    assert out.exit_code == 0 and "made" not in out.output
    assert note.read_text() == "my own note"
    assert (tmp_path / "tech-lead" / "CLAUDE.local.md").read_text() == "edited by the owner"
    assert (temp_coworker_dir / "project.yaml").read_text() == before


def test_the_setting_names_the_folder(monkeypatch, temp_coworker_dir, tmp_path):
    elsewhere = tmp_path / "work"
    _catalog(temp_coworker_dir, tmp_path, f"projects_root: {elsewhere}\n")
    out = _folder(monkeypatch, temp_coworker_dir)

    assert out.stdout.strip().splitlines()[-1] == str(elsewhere / "tech-lead")
    assert (elsewhere / "tech-lead").is_dir() and "projects_root is not set" not in out.output


def test_an_empty_catalog_makes_no_folder(monkeypatch, temp_coworker_dir, tmp_path):
    (temp_coworker_dir / "project.yaml").write_text("projects: []\n")
    (temp_coworker_dir / "coworker.yaml").write_text("")
    out = _folder(monkeypatch, temp_coworker_dir)
    assert out.exit_code == 0 and "no project is in the catalog yet" in out.output
    assert (temp_coworker_dir / "project.yaml").read_text() == "projects: []\n"


def test_upgrade_makes_the_folder_and_a_dry_run_does_not(monkeypatch, temp_coworker_dir, tmp_path):
    from coworker.cli import main

    _catalog(temp_coworker_dir, tmp_path)
    monkeypatch.setattr("coworker.config.GLOBAL_CONFIG", temp_coworker_dir / "coworker.yaml")
    monkeypatch.setattr("coworker.cli._migrate_legacy_markers", lambda dry_run, auto_confirm: None)

    assert CliRunner().invoke(main, ["upgrade", "--dry-run"]).exit_code == 0
    assert not (tmp_path / "tech-lead").exists()
    out = CliRunner().invoke(main, ["upgrade", "--yes"])
    assert out.exit_code == 0, out.output
    assert (tmp_path / "tech-lead" / "CLAUDE.local.md").is_file() and "with its CLAUDE.local.md" in " ".join(out.output.split())
