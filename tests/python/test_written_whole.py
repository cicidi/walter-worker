"""The catalog, a feature's record and coworker.yaml are written whole or not at all (core-cli DSGN-E)."""
from __future__ import annotations

import os
import resource
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from ww import config, old_layout
from ww.cli import main
from ww.models import CoworkerConfig, FeatureConfig, ProjectCatalog, ProjectEntry


@pytest.fixture
def ours(tmp_path, monkeypatch) -> Path:
    folder = tmp_path / ".ww"
    (folder / "features").mkdir(parents=True)
    (folder / ".walter-worker").touch()
    monkeypatch.setenv("HOME", str(tmp_path))
    for name, value in {"GLOBAL_DIR": folder, "PROJECT_CATALOG_PATH": folder / "project.yaml",
                        "FEATURES_DIR": folder / "features"}.items():
        monkeypatch.setattr(config, name, value)
    return folder


@contextmanager
def full_disk(size: int = 40):
    """Every write stops after so many bytes of a file, as on a disk that fills up half way."""
    before = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, before[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, before)


def _catalog(ours):
    config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="new", local_path="/new")]))


def _feature(ours):
    config.save_feature(FeatureConfig(name="one", description="new"))


def _coworker(ours):
    config.save_config(CoworkerConfig(scope="new"), ours / "coworker.yaml")


every = pytest.mark.parametrize("name, save", [("project.yaml", _catalog), ("features/one.yaml", _feature), ("coworker.yaml", _coworker)])


@every
def test_a_write_that_fails_half_way_leaves_the_file_as_it_was(ours, name, save):
    path = ours / name
    path.write_text("# mine\n" * 100)
    before = sorted(ours.rglob("*"))
    with full_disk(), pytest.raises(Exception, match="File too large"):
        save(ours)
    assert path.read_text() == "# mine\n" * 100 and sorted(ours.rglob("*")) == before


def test_project_add_on_a_full_disk_is_one_sentence(ours):
    text = yaml.safe_dump({"projects": [{"name": "a", "local_path": "/a"}]})
    (ours / "project.yaml").write_text(text)
    with full_disk():
        result = CliRunner().invoke(main, ["project", "add", "b", "--path", "/b"])
    assert result.exit_code == 1 and result.output.startswith("Error: ") and "stays as it was" in result.output
    assert (ours / "project.yaml").read_text() == text


@every
def test_a_link_stays_a_link_and_the_mode_stays(ours, tmp_path, name, save):
    real = tmp_path / "dotfiles" / "mine.yaml"
    real.parent.mkdir()
    real.write_text("{}\n")
    real.chmod(0o640)
    (ours / name).symlink_to(real)
    save(ours)
    assert (ours / name).is_symlink() and "new" in real.read_text() and real.stat().st_mode & 0o777 == 0o640
    assert list(real.parent.iterdir()) == [real]


def test_what_migrate_leaves_in_an_old_file_goes_through_a_link_too(ours, tmp_path):
    real = tmp_path / "dotfiles" / "mine.yaml"
    real.parent.mkdir()
    real.write_text("old\n")
    (ours / "project.yaml").symlink_to(real)
    old_layout._put(ours / "project.yaml", "rest\n")
    assert (ours / "project.yaml").is_symlink() and real.read_text() == "rest\n"


@every
def test_a_new_file_gets_the_usual_mode(ours, name, save):
    before = os.umask(0o027)
    try:
        save(ours)
    finally:
        os.umask(before)
    assert (ours / name).stat().st_mode & 0o777 == 0o640


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write every file")
@every
def test_a_file_that_may_not_be_written_is_not_replaced(ours, name, save):
    (ours / name).write_text("{}\n")
    (ours / name).chmod(0o444)
    with pytest.raises(Exception, match="Permission denied"):
        save(ours)
    assert (ours / name).read_text() == "{}\n"
