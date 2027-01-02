"""There is no tech-lead folder any more (walter-worker-swarm TST-Y)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from ww.cli import main


@pytest.fixture
def machine(monkeypatch, temp_coworker_dir, tmp_path):
    """A catalog of one project, and the key `projects_root` that used to say where the folder goes."""
    root = tmp_path / "work"
    (root / "app-worktrees" / "app").mkdir(parents=True)
    (temp_coworker_dir / "project.yaml").write_text(f"projects:\n- name: app\n  local_path: {root}/app-worktrees/app\n")
    (temp_coworker_dir / "coworker.yaml").write_text(f"projects_root: {root}\n")
    monkeypatch.setattr("ww.config.GLOBAL_CONFIG", temp_coworker_dir / "coworker.yaml")
    monkeypatch.setenv("HOME", str(temp_coworker_dir.parent))  # the home whose folder is the one config reads: ww upgrade checks it
    from ww import places
    (temp_coworker_dir / places.MARKER).touch()
    monkeypatch.setattr("ww.backup.BACKUP_ROOT", temp_coworker_dir / "backups")
    monkeypatch.setattr("ww.cli._migrate_legacy_markers", lambda dry_run, auto_confirm: None)
    return root


def test_upgrade_makes_no_folder(machine):
    out = CliRunner().invoke(main, ["upgrade", "--yes"])
    assert out.exit_code == 0, out.output
    assert [p.name for p in machine.iterdir()] == ["app-worktrees"] and "tech-lead" not in out.output


def test_install_makes_no_folder(machine, monkeypatch, tmp_path):
    monkeypatch.setattr("ww.installer.run", lambda *a, **k: SimpleNamespace(status="built", message="", code=0))
    out = CliRunner().invoke(main, ["self-install", str(tmp_path)])
    assert out.exit_code == 0, out.output
    assert [p.name for p in machine.iterdir()] == ["app-worktrees"] and "tech-lead" not in out.output


def test_lead_folder_is_no_command():
    out = CliRunner().invoke(main, ["lead", "folder"])
    assert out.exit_code == 2 and "No such command" in out.output


def test_only_the_setting_of_the_dashboard_is_read():
    """`projects_root` of coworker.yaml is read nowhere; `dashboard.projects_root` still is."""
    source = Path(__file__).resolve().parents[2] / "src" / "ww"
    lines = [line for path in source.rglob("*.py") for line in path.read_text(encoding="utf-8").splitlines() if "projects_root" in line]
    assert lines and all("dashboard.projects_root" in line for line in lines), lines
