"""The catalog, a feature's record and coworker.yaml are written whole or not at all (core-cli DSGN-E)."""
from __future__ import annotations

import os
import resource
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from ww import config, flags, old_layout, options, settings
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
    monkeypatch.setattr(config, "GLOBAL_CONFIG", folder / "coworker.yaml")
    monkeypatch.setenv("COWORKER_CONFIG", str(folder / "walter-worker.json"))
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


def _option(ours):
    options.mirror_plugin_options({"CLAUDE_PLUGIN_OPTION_CLOUD_LLM": "gemini"})


def _setting(ours):
    settings.set_user("profile", "personal")


def _flag(ours):
    flags.set_flag("skill:commit", False)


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


# ── the files that `ww` changes in place: options, settings, flags ───────────

in_place = pytest.mark.parametrize("name, save, old", [
    ("coworker.yaml", _option, "# mine\nmine: 1\n"), ("walter-worker.json", _setting, '{"mine": 1}\n'),
    ("flags.json", _flag, '{"skill:commit": true}\n')])


@in_place
def test_a_file_changed_in_place_goes_through_a_link(ours, tmp_path, name, save, old):
    real = tmp_path / "dotfiles" / "mine"
    real.parent.mkdir()
    real.write_text(old)
    real.chmod(0o640)
    (ours / name).symlink_to(real)
    save(ours)
    assert (ours / name).is_symlink() and real.read_text() != old and real.stat().st_mode & 0o777 == 0o640


@pytest.mark.parametrize("name, save", [("coworker.yaml", _option), ("walter-worker.json", _setting)])
def test_a_new_one_is_for_its_owner_only(ours, name, save):
    """The settings can hold a key."""
    save(ours)
    assert (ours / name).stat().st_mode & 0o777 == 0o600


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write every file")
@pytest.mark.parametrize("name, args", [("walter-worker.json", ["config", "set", "profile", "personal"]), ("coworker.yaml", ["options", "sync"])])
def test_a_file_changed_in_place_that_may_not_be_written_is_named(ours, monkeypatch, name, args):
    monkeypatch.setenv("CLAUDE_PLUGIN_OPTION_CLOUD_LLM", "gemini")
    (ours / name).write_text("{}\n")
    (ours / name).chmod(0o444)
    result = CliRunner().invoke(main, args)
    assert not result.exception or isinstance(result.exception, SystemExit)
    assert f"{name} is not changed" in result.output and (ours / name).read_text() == "{}\n"


# ── the temporary file ───────────────────────────────────────────────────────


def _killed(path: Path) -> list[Path]:
    """Write to `path` in a process that is killed when the text is in the temporary file. Returns what it left."""
    code = f"""if 1:
        import os
        from pathlib import Path
        from ww import config
        real = open
        def spy(*a, **k):
            out = real(*a, **k)
            write = out.write
            class Out:
                def __enter__(self): return self
                def __exit__(self, *_): pass
                def write(self, text):
                    write(text); out.flush(); os._exit(9)
                def __getattr__(self, name): return getattr(out, name)
            return Out()
        config.open = spy
        config.write_whole(Path({str(path)!r}), "secret")
    """
    assert subprocess.run([sys.executable, "-c", code], cwd=path.parent).returncode == 9
    return [p for p in path.parent.iterdir() if p.name.endswith(".tmp")]


def test_a_killed_write_leaves_nothing_that_others_may_read(tmp_path):
    path = tmp_path / "project.yaml"
    path.write_text("old\n")
    path.chmod(0o600)
    left, = _killed(path)
    assert left.read_text() == "secret" and left.stat().st_mode & 0o777 == 0o600


def test_the_next_write_clears_what_a_killed_one_left(tmp_path):
    path, mine = tmp_path / "project.yaml", tmp_path / ".project.yaml.mine.tmp"
    path.write_text("old\n")
    mine.write_text("mine")
    left, = (p for p in _killed(path) if p != mine)
    config.write_whole(path, "new")
    assert left.exists()  # another ww may be writing it at this moment
    for file in (left, mine):
        os.utime(file, (time.time() - 120,) * 2)
    config.write_whole(path, "new")
    assert not left.exists() and mine.exists() and path.read_text() == "new"


def _other_group() -> int | None:
    return next((g for g in os.getgroups() if g != os.getegid()), None)


@pytest.mark.skipif(_other_group() is None, reason="needs a user in two groups")
def test_the_group_stays(tmp_path):
    path = tmp_path / "project.yaml"
    path.write_text("old\n")
    os.chown(path, -1, _other_group())
    path.chmod(0o660)
    config.write_whole(path, "new")
    assert path.stat().st_gid == _other_group() and path.stat().st_mode & 0o777 == 0o660


def test_a_group_that_cannot_be_kept_gives_its_rights_to_no_other(tmp_path, monkeypatch):
    path = tmp_path / "project.yaml"
    path.write_text("old\n")
    path.chmod(0o640)
    real = os.stat(path)
    monkeypatch.setattr(Path, "stat", lambda self, **_: os.stat_result([*real[:5], 0, *real[6:]]) if self == path else os.stat(self))
    monkeypatch.setattr(os, "fchown", lambda *_: (_ for _ in ()).throw(PermissionError(1, "no")))
    config.write_whole(path, "new")
    assert os.stat(path).st_mode & 0o777 == 0o600


def test_two_writers_of_one_record_do_not_meet(ours, monkeypatch):
    """Both have written their text before either puts it in place: a temporary file of one fixed name would be shared."""
    both, real, failed = threading.Barrier(2, timeout=10), os.replace, []

    def together(*names):
        both.wait()
        real(*names)

    def write(text):
        try:
            config.save_feature(FeatureConfig(name="one", description=text))
        except BaseException as error:
            failed.append(error)
            both.abort()

    monkeypatch.setattr(os, "replace", together)
    texts = ["a" * 5000, "b" * 5000]
    threads = [threading.Thread(target=write, args=(text,)) for text in texts]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not failed and config.load_feature("one").description in texts
    assert [p.name for p in (ours / "features").iterdir()] == ["one.yaml"]


@pytest.mark.parametrize("args", [["feature", "edit", "one", "--description", "new"], ["feature", "create", "two"]])
def test_a_feature_command_on_a_full_disk_is_one_sentence(ours, tmp_path, monkeypatch, args):
    monkeypatch.chdir(tmp_path)
    config.save_feature(FeatureConfig(name="one", description="old"))
    with full_disk():
        result = CliRunner().invoke(main, args)
    assert result.exit_code == 1 and isinstance(result.exception, SystemExit)
    assert result.output.startswith("Error: ") and "cannot be written" in result.output
    assert config.load_feature("one").description == "old" and not (ours / "features/two.yaml").exists()
