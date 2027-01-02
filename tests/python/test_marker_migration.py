"""One-time migration of pre-rename INITIATIVE markers (issue #60).

Deprecated with the INITIATIVE read shims: remove after 0.2.0.
"""
from __future__ import annotations

import os
import subprocess
import sys
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from ww import backup
from ww.cli import main
from ww.config import save_project_catalog
from ww.marker_migration import known_files, migrate_files, migrate_text
from ww.models import ProjectCatalog, ProjectEntry
from ww.templates.local_claude_md import inject_feature_into_local_md

OLD = """# Personal Working Context

<!-- INITIATIVE:demo START -->
## Active Initiative: demo

> the demo
<!-- INITIATIVE:demo END -->

<!-- INITIATIVE_PLACEHOLDER -->

## Notes
An initiative I wrote about myself.
"""

NEW = """# Personal Working Context

<!-- FEATURE:demo START -->
## Active Feature: demo

> the demo
<!-- FEATURE:demo END -->

<!-- FEATURE_PLACEHOLDER -->

## Notes
An initiative I wrote about myself.
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    from ww import cli, config
    ours = h / ".ww"
    for module in (config, cli):  # the paths that config took from the real home at its import
        for name, value in {"GLOBAL_DIR": ours, "PROJECT_CATALOG_PATH": ours / "project.yaml", "FEATURES_DIR": ours / "features",
                            "GLOBAL_CONFIG": ours / "coworker.yaml"}.items():
            if hasattr(module, name):
                monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(backup, "BACKUP_ROOT", tmp_path / "backups")
    return h


def test_rewrites_markers_heading_and_placeholder():
    assert migrate_text(OLD) == NEW


def test_matches_the_form_the_code_writes():
    # What activation writes next must replace the migrated block cleanly.
    block = "<!-- FEATURE:demo START -->\n## Active Feature: demo\n<!-- FEATURE:demo END -->"
    out = inject_feature_into_local_md(migrate_text(OLD), block)
    assert out.count("<!-- FEATURE:demo START -->") == 1
    assert out.count("<!-- FEATURE_PLACEHOLDER -->") == 1


def test_loose_spacing_and_duplicate_placeholder():
    text = "<!--INITIATIVE:x  START-->\n<!-- FEATURE_PLACEHOLDER -->\n<!-- INITIATIVE_PLACEHOLDER -->\n"
    out = migrate_text(text)
    assert out.startswith("<!-- FEATURE:x START -->\n")
    assert out.count("<!-- FEATURE_PLACEHOLDER -->") == 1
    assert "INITIATIVE" not in out


def test_backup_then_rewrite_idempotent_and_leaves_clean_files(home, tmp_path):
    old = home / "CLAUDE.local.md"
    old.write_text(OLD, encoding="utf-8")
    clean = home / "CLAUDE.md"
    clean.write_text(NEW, encoding="utf-8")
    before = clean.stat().st_mtime_ns

    assert migrate_files([old, clean]) == [old]
    assert old.read_text(encoding="utf-8") == NEW
    backups = list((tmp_path / "backups").rglob("CLAUDE.local.md"))
    assert len(backups) == 1 and backups[0].read_text(encoding="utf-8") == OLD
    assert clean.stat().st_mtime_ns == before

    # Second run: nothing to do, no new backup.
    assert migrate_files([old, clean]) == []
    assert len(list((tmp_path / "backups").iterdir())) == 1


def test_dry_run_writes_nothing(home, tmp_path):
    old = home / "CLAUDE.local.md"
    old.write_text(OLD, encoding="utf-8")
    assert migrate_files([old], dry_run=True) == [old]
    assert old.read_text(encoding="utf-8") == OLD
    assert not (tmp_path / "backups").exists()


def test_known_files_are_the_local_md_of_home_and_every_catalog_checkout(home, tmp_path):
    """CLAUDE.md is never among them: walter-worker writes no CLAUDE.md (DSGN-F)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git = ["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run(git + ["init", "-q"], check=True)
    subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "x"], check=True)
    tree = tmp_path / "repo-worktrees" / "demo"
    subprocess.run(git + ["worktree", "add", "-q", "-b", "demo", str(tree)], check=True)
    save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="repo", local_path=str(repo))]))
    for f in (home / "CLAUDE.md", home / "CLAUDE.local.md", repo / "CLAUDE.local.md",
              tree / "CLAUDE.local.md", tree / "CLAUDE.md"):
        f.write_text("x", encoding="utf-8")

    found = {p.resolve() for p in known_files()}
    assert found == {
        (home / "CLAUDE.local.md").resolve(),
        (repo / "CLAUDE.local.md").resolve(),
        (tree / "CLAUDE.local.md").resolve(),
    }


def test_the_markers_are_rewritten_under_both_names(home):
    """TST-BY: before anything is moved."""
    for name in ("CLAUDE.local.md", "AGENTS.local.md"):
        (home / name).write_text(OLD, encoding="utf-8")
    result = CliRunner().invoke(main, ["upgrade", "--yes"])
    assert result.exit_code == 0 and "Rewrote 2 file(s)" in result.output
    assert {(home / name).read_text(encoding="utf-8") for name in ("CLAUDE.local.md", "AGENTS.local.md")} == {NEW}


def test_upgrade_runs_the_migration(home):
    old = home / "CLAUDE.local.md"
    old.write_text(OLD, encoding="utf-8")

    dry = CliRunner().invoke(main, ["upgrade", "--dry-run"])
    assert dry.exit_code == 0, dry.output
    assert str(old) in dry.output and old.read_text(encoding="utf-8") == OLD

    # No terminal and no --yes: listed, not written.
    plain = CliRunner().invoke(main, ["upgrade"])
    assert str(old) in plain.output and old.read_text(encoding="utf-8") == OLD

    result = CliRunner().invoke(main, ["upgrade", "--yes"])
    assert result.exit_code == 0, result.output
    assert "Rewrote 1 file(s)" in result.output
    assert old.read_text(encoding="utf-8") == NEW

    again = CliRunner().invoke(main, ["upgrade", "--yes"])
    assert "INITIATIVE" not in again.output


def test_interactive_upgrade_asks_before_rewriting(home, monkeypatch):
    old = home / "CLAUDE.local.md"
    old.write_text(OLD, encoding="utf-8")
    # CliRunner swaps sys.stdout during invoke, so patching sys.stdout.isatty
    # here would not reach the command. Give the cli module a sys whose
    # stdout says it is a terminal.
    monkeypatch.setattr(
        "ww.cli.sys",
        SimpleNamespace(stdout=SimpleNamespace(isatty=lambda: True), exit=sys.exit),
    )

    declined = CliRunner().invoke(main, ["upgrade"], input="n\n")
    assert declined.exit_code == 0, declined.output
    assert "Rewrite these 1 file(s)?" in declined.output
    assert old.read_text(encoding="utf-8") == OLD

    accepted = CliRunner().invoke(main, ["upgrade"], input="y\n")
    assert accepted.exit_code == 0, accepted.output
    assert old.read_text(encoding="utf-8") == NEW


def test_the_line_ends_of_a_windows_file_stay(tmp_path):
    path = tmp_path / "CLAUDE.local.md"
    path.write_bytes(OLD.replace("\n", "\r\n").encode())
    migrate_files([path])
    assert path.read_bytes() == NEW.replace("\n", "\r\n").encode()


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write every file")
def test_a_file_that_cannot_be_written_is_named_and_the_others_are_done(tmp_path):
    """It ended in a Python error, and the files after it stayed as they were."""
    locked, free = tmp_path / "a.md", tmp_path / "b.md"
    for path in (locked, free):
        path.write_text(OLD)
    locked.chmod(0o444)
    failed: list[str] = []
    assert migrate_files([locked, free], failed=failed) == [free]
    assert free.read_text() == NEW and locked.read_text() == OLD
    assert failed == [f"{locked}: Permission denied"]
