"""`ww migrate`: the projects and features of an older install in today's form (install-and-uninstall DSGN-W to DSGN-Y).

Every old file here is invented: nothing in the repository's history says which fields the real ones had (QUES-P).
"""
from __future__ import annotations

import fcntl
import multiprocessing
import os
import shutil
import time
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from ww import backup, cli_check, config, old_layout, places
from ww.cli import main

as_a_user = pytest.mark.skipif(os.geteuid() == 0, reason="root may read every file")

REGISTRY = """\
# typed by hand
version: 1
projects:
  - name: shop
    local_path: {here}/shop
    repo: git@example.com:me/shop.git
    team: web
    upstream: [{{name: pay}}]
  - name: pay
    path: /gone/pay
    color: purple-value
"""
FEATURE = """\
name: checkout
description: A new checkout
goal:
created: 2026-06-01
llm_effort: high
projects:
  - {name: shop, role: upstream, branches: [main], colour: purple-value}
  - pay
reference_docs:
  - {path: notes.md, title: Notes}
  - {path: /gone/paper.md, title: Paper}
"""


def _write(path: Path, text: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode() if isinstance(text, str) else text)
    return path


@pytest.fixture
def ours(tmp_path, monkeypatch) -> Path:
    """~/.ww of a home folder of its own."""
    folder = tmp_path / "home" / ".ww"
    _write(folder / ".walter-worker", "")
    monkeypatch.setenv("HOME", str(folder.parent))
    for name, value in {"GLOBAL_DIR": folder, "PROJECT_CATALOG_PATH": folder / "project.yaml",
                        "FEATURES_DIR": folder / "features", "LEGACY_FEATURES_DIR": folder / "initiatives"}.items():
        monkeypatch.setattr(config, name, value)
    monkeypatch.setattr(backup, "BACKUP_ROOT", folder / "backups")
    monkeypatch.setattr(backup, "_made", {})
    config._tell.cache_clear()
    return folder


def _registry(ours: Path, *entries, **more) -> Path:
    return _write(ours / "project-registry.yaml", yaml.safe_dump({**more, "projects": list(entries)}, sort_keys=False))


def _feature(ours: Path, name: str, text: str | bytes = "description: old\n") -> Path:
    _write(ours / "features" / name / "context.md", f"# {name}\n")
    _write(ours / "features" / name / "sources.json", "[]")
    return _write(ours / "features" / name / "feature.yaml", text)


def _old(ours: Path) -> None:
    (ours.parent / "shop").mkdir()
    _write(ours / "project-registry.yaml", REGISTRY.format(here=ours.parent))
    _feature(ours, "checkout", FEATURE)
    _write(ours / "features" / "checkout" / "notes.md", "my notes")


def _ww(*args: str, code: int = 0) -> str:
    result = CliRunner().invoke(main, list(args), env={"COLUMNS": "200"})
    assert result.exit_code == code, (result.output, result.exception)
    return result.output


def _projects(ours: Path) -> dict:
    path = ours / "project.yaml"
    return {p["name"]: p for p in yaml.safe_load(path.read_text())["projects"]} if path.exists() else {}


def _record(ours: Path, name: str) -> dict:
    return yaml.safe_load((ours / "features" / f"{name}.yaml").read_text())


def _files(folder: Path) -> dict:
    """Every file and link below the folder, with what is in it and when it was written."""
    return {str(p.relative_to(folder)): (os.readlink(p) if p.is_symlink() else p.is_file() and p.read_bytes(), p.lstat().st_mtime_ns)
            for p in folder.rglob("*")}


def _backups(ours: Path) -> list[Path]:
    return sorted((ours / "backups").glob("*-old-layout"))


# ── both layouts (TST-FT) ───────────────────────────────────────────────────


def test_every_project_and_feature_is_listed_afterwards(ours):
    _old(ours)
    said = _ww("migrate")
    assert {"shop", "pay"} <= set(_projects(ours)) and "purple-value" not in said
    listed = _ww("project", "list")
    assert "shop" in listed and "pay" in listed and "checkout" in _ww("feature", "list")
    shop = _projects(ours)["shop"]
    assert (shop["team"], shop["repo"], shop["upstream"]) == ("web", "git@example.com:me/shop.git", [{"name": "pay"}])
    assert not (ours / "project-registry.yaml").exists() and not (ours / "features/checkout/feature.yaml").exists()


def test_a_feature_keeps_its_fields_and_links_its_documents(ours):
    _old(ours)
    said = _ww("migrate")
    held, folder = _record(ours, "checkout"), ours / "features" / "checkout"
    assert (held["name"], held["description"], held["created"], held["llm_effort"], held["goal"]) == (
        "checkout", "A new checkout", "2026-06-01", "high", "")
    assert [p["name"] for p in held["projects"]] == ["shop", "pay"]
    assert [d["path"] for d in held["reference_docs"]] == [
        str(folder / "notes.md"), "/gone/paper.md", str(folder / "context.md"), str(folder / "sources.json")]
    assert (folder / "context.md").read_text() == "# checkout\n" and (folder / "sources.json").read_text() == "[]"
    assert str(folder / "context.md") in _ww("feature", "show", "checkout")
    assert "/gone/paper.md" in said and "colour" in said


def test_what_is_carried_over_or_not_is_named(ours):
    _old(ours)
    said = _ww("migrate")
    assert _projects(ours)["pay"]["local_path"] == "/gone/pay"
    assert "/gone/pay" in said and "color" in said and "version" in said and "local_path" in said
    assert str(ours.parent / "shop") not in said


def test_each_layout_alone(ours):
    _registry(ours, {"name": "a", "local_path": "/a"})
    _ww("migrate")
    assert set(_projects(ours)) == {"a"} and not (ours / "features").exists()
    (ours / "project.yaml").unlink()
    _feature(ours, "one")
    _ww("migrate")
    assert _record(ours, "one")["description"] == "old" and not (ours / "project.yaml").exists()


def test_without_an_old_layout_nothing_is_written(ours):
    _write(ours / "project.yaml", "projects: []\n")
    _write(ours / "features/new.yaml", "name: new\n")
    before = _files(ours)
    assert "Nothing" in _ww("migrate")
    assert _files(ours) == before


def test_a_home_without_our_folder_stays_without(ours):
    shutil.rmtree(ours)
    _ww("migrate")
    assert not ours.exists() and not (ours.parent / places.OLD_FOLDER).exists()


def test_the_older_folder_is_converted_too(ours, monkeypatch):
    old = ours.parent / places.OLD_FOLDER
    ours.rename(old)
    for name, value in {"GLOBAL_DIR": old, "PROJECT_CATALOG_PATH": old / "project.yaml", "FEATURES_DIR": old / "features"}.items():
        monkeypatch.setattr(config, name, value)
    monkeypatch.setattr(backup, "BACKUP_ROOT", old / "backups")
    _registry(old, {"name": "a", "local_path": "/a"})
    _feature(old, "one")
    _ww("migrate")
    assert set(_projects(old)) == {"a"} and _record(old, "one") and not ours.exists()


def test_a_home_sign_in_a_path_is_written_out(ours):
    _registry(ours, {"name": "a", "local_path": "~/a"})
    _ww("migrate")
    assert _projects(ours)["a"]["local_path"] == str(ours.parent / "a")


def test_a_folder_that_is_empty_afterwards_goes(ours):
    _write(ours / "features/bare/feature.yaml", "description: x\n")
    _ww("migrate")
    assert not (ours / "features/bare").exists() and _record(ours, "bare")["reference_docs"] == []


# ── names and conflicts (TST-FU) ────────────────────────────────────────────


def test_a_project_of_today_is_never_overwritten(ours):
    _write(ours / "project.yaml", "projects:\n- {name: a, local_path: /new, mine: kept}\n- {name: z, local_path: /z}\n")
    _registry(ours, {"name": "a", "local_path": "/old", "team": "secret-value"}, {"name": "b", "local_path": "/b"})
    said = _ww("migrate")
    held = _projects(ours)
    assert held["a"] == {"name": "a", "local_path": "/new", "mine": "kept"} and set(held) == {"a", "b", "z"}
    assert "local_path" in said and "team" in said and "secret-value" not in said
    assert not (ours / "project-registry.yaml").exists()
    assert "secret-value" in next(_backups(ours)[0].rglob("project-registry.yaml")).read_text()


def test_a_project_that_says_more_today_counts_as_done(ours):
    _write(ours / "project.yaml", "projects:\n- {name: a, local_path: /a, team: web}\n")
    _registry(ours, {"name": "a", "local_path": "/a"})
    before = (ours / "project.yaml").read_bytes()
    said = _ww("migrate")
    assert "Already there: project a" in said and (ours / "project.yaml").read_bytes() == before


def test_what_the_old_file_does_not_say_is_no_difference(ours):
    _write(ours / "features/one.yaml", yaml.safe_dump({
        "name": "one", "status": "archived", "projects": [{"name": "a", "role": "peer", "branches": []}, {"name": "b"}],
        "reference_docs": [{"title": t, "path": str(ours / "features/one" / f)}
                           for f, t in (("context.md", "Context"), ("sources.json", "Sources"), ("mine.md", "Mine"))]}))
    _feature(ours, "one", "projects: [a]\n")
    assert "Already there: feature one" in _ww("migrate")
    assert _record(ours, "one")["status"] == "archived"


def test_a_no_a_zero_and_an_empty_text_differ_too(ours):
    _write(ours / "features/one.yaml", "{name: one, review: true, retries: 5, goal: new}\n")
    old = _feature(ours, "one", "{review: false, retries: 0, goal: '', approach:}\n").read_text()
    said = _ww("migrate")
    assert "Stays as it is today: feature one" in said and "for: goal, reference_docs, review, retries" in said
    assert next(_backups(ours)[0].rglob("feature.yaml")).read_text() == old


def test_a_feature_of_today_is_never_overwritten(ours):
    today = _write(ours / "features/one.yaml", "name: one\ndescription: new\n")
    _feature(ours, "one", "description: old\ngoal: g\n")
    said = _ww("migrate")
    assert today.read_text() == "name: one\ndescription: new\n"
    assert "description" in said and "goal" in said and "--add-doc" in said
    assert not (ours / "features/one/feature.yaml").exists() and (ours / "features/one/context.md").exists()


def test_the_same_name_twice_in_the_registry(ours):
    twice, other = {"name": "a", "local_path": "/a"}, {"name": "b", "local_path": "/b1"}
    _registry(ours, twice, twice, other, {**other, "local_path": "/b2"}, {"name": "c", "local_path": "/c"})
    said = _ww("migrate", code=1)
    assert [p["name"] for p in yaml.safe_load((ours / "project.yaml").read_text())["projects"]] == ["a", "c"]
    left = yaml.safe_load((ours / "project-registry.yaml").read_text())["projects"]
    assert [e["local_path"] for e in left] == ["/b1", "/b2"] and "twice" in said


@pytest.mark.parametrize("name", ["../x", "a/b", "..", ".", "~", "", "-x", "a\nb", " a", 7, None])
def test_a_project_name_that_is_none_stays(ours, name):
    path = _registry(ours, {"name": name, "local_path": "/x"})
    before = path.read_bytes()
    said = _ww("migrate", code=1)
    assert path.read_bytes() == before and not (ours / "project.yaml").exists() and not _backups(ours)
    assert "Not converted" in said and "a\nb" not in said


@pytest.mark.parametrize("name", [".hidden", "Shop", "a_b", "a b", "-x", "a--b", "x.yaml", "a\nb", "a\n"])
def test_a_folder_name_that_is_no_feature_name_stays(ours, name):
    _feature(ours, name)
    before = _files(ours)
    said = _ww("migrate", code=1)
    assert _files(ours) == before and "ename the folder" in said


def test_a_name_in_the_file_never_becomes_a_path(ours):
    _feature(ours, "one", "name: ../../x\n")
    said = _ww("migrate")
    assert _record(ours, "one")["name"] == "one" and "../../x" in said
    assert not (ours / "x.yaml").exists() and not (ours.parent / "x.yaml").exists()


def test_names_that_differ_only_in_case(ours):
    _registry(ours, {"name": "Api", "local_path": "/1"}, {"name": "api", "local_path": "/2"})
    _feature(ours, "shop", "description: small\n")
    if not (ours / "features/SHOP").exists():  # not where the disk takes both for one
        _feature(ours, "Shop", "description: large\n")
        _ww("migrate", code=1)
        assert (ours / "features/Shop/feature.yaml").read_text() == "description: large\n"
    else:
        _ww("migrate")
    assert {n: p["local_path"] for n, p in _projects(ours).items()} == {"Api": "/1", "api": "/2"}
    assert _record(ours, "shop")["description"] == "small"


def test_an_entry_of_today_that_cannot_be_read_keeps_the_old_one(ours):
    _write(ours / "project.yaml", "projects:\n- {name: a}\n")
    _write(ours / "features/one.yaml", "name: [\n")
    _registry(ours, {"name": "a", "local_path": "/a"})
    _feature(ours, "one")
    before = _files(ours)
    said = _ww("migrate", code=1)
    assert _files(ours) == before and said.count("Not converted") == 2


def test_a_damaged_catalog_of_today_stops_the_projects_only(ours):
    _write(ours / "project.yaml", "projects: [\n")
    _registry(ours, {"name": "a", "local_path": "/a"})
    _feature(ours, "one")
    _ww("migrate", code=1)
    assert (ours / "project.yaml").read_text() == "projects: [\n" and (ours / "project-registry.yaml").exists()
    assert _record(ours, "one")


# ── damaged (TST-FV) ────────────────────────────────────────────────────────


@pytest.mark.parametrize("text", [b"projects: [\nhidden-value", b"hidden-value", b"projects: hidden-value\n", b"\xff\xfe\xfa",
                                  b"projects:\n- {name: a, local_path: /a, name: hidden-value}\n", b"projects: []\nx: 2026-99-99\n",
                                  b"- {name: a}\n", b"projects:\n  a: {local_path: /hidden-value}\n"])
def test_a_registry_that_cannot_be_read_stays_and_the_features_go_on(ours, text):
    path = _write(ours / "project-registry.yaml", text)
    _feature(ours, "one")
    said = _ww("migrate", code=1)
    assert path.read_bytes() == text and _record(ours, "one") and "hidden-value" not in said


@pytest.mark.parametrize("text", [b"", b"# nothing\n", b"description: [\nhidden-value", b"hidden-value", b"\xff\xfe\xfa",
                                  b"description: a\ndescription: hidden-value\n", b"links: hidden-value\n", b"- a\n",
                                  b"projects: [{role: hidden-value}]\n"])
def test_a_feature_that_cannot_be_read_stays_and_the_others_go_on(ours, text):
    path = _feature(ours, "bad", text)
    _feature(ours, "good")
    said = _ww("migrate", code=1)
    assert path.read_bytes() == text and not (ours / "features/bad.yaml").exists()
    assert _record(ours, "good") and "hidden-value" not in said


@pytest.mark.parametrize("text", ["", "projects: []\n", "projects:\n", "# nothing\n"])
def test_an_empty_registry_goes_to_the_backup(ours, text):
    _write(ours / "project-registry.yaml", text)
    _ww("migrate")
    assert not (ours / "project-registry.yaml").exists() and not (ours / "project.yaml").exists()
    assert next(_backups(ours)[0].rglob("project-registry.yaml")).read_text() == text


def test_a_damaged_project_among_good_ones(ours):
    bad = [{"name": "nopath", "team": "x"}, "just a text", {"local_path": "/n"}, {"name": "odd", "local_path": "/o", "refs": "hidden-value"}]
    _registry(ours, {"name": "a", "local_path": "/a"}, *bad, {"name": "b", "local_path": "/b"}, version=1)
    said = _ww("migrate", code=1)
    assert set(_projects(ours)) == {"a", "b"}
    assert yaml.safe_load((ours / "project-registry.yaml").read_text()) == {"version": 1, "projects": bad}
    assert said.count("Not converted") == 4 and "nopath" in said and "refs" in said and "hidden-value" not in said


@as_a_user
def test_files_that_may_not_be_read(ours):
    registry = _registry(ours, {"name": "a", "local_path": "/a"})
    record = _feature(ours, "one")
    closed = _feature(ours, "closed").parent
    _feature(ours, "good")
    registry.chmod(0)
    record.chmod(0)
    closed.chmod(0)
    try:
        said = _ww("migrate", code=1)
        assert cli_check.check_old_data(ours.parent)[0] is False
    finally:
        closed.chmod(0o755)
    assert said.count("Not converted") == 3 and "Permission denied" in said and _record(ours, "good")
    assert registry.exists() and record.exists()


def test_a_link_in_place_of_a_file_or_a_folder_stays(ours, tmp_path):
    away = tmp_path / "dotfiles"
    _write(away / "reg.yaml", "projects:\n- {name: a, local_path: /a}\n")
    _write(away / "one/feature.yaml", "description: x\n")
    _write(away / "two.yaml", "description: x\n")
    (ours / "features/two").mkdir(parents=True)
    (ours / "project-registry.yaml").symlink_to(away / "reg.yaml")
    (ours / "features/one").symlink_to(away / "one")
    (ours / "features/two/feature.yaml").symlink_to(away / "two.yaml")
    (ours / "features/gone").symlink_to(away / "nowhere")
    before = _files(ours), _files(away)
    said = _ww("migrate", code=1)
    assert (_files(ours), _files(away)) == before
    assert said.count("is a link") == 4 and not _backups(ours)


def test_a_features_folder_or_a_catalog_that_is_a_link_is_used(ours, tmp_path):
    away = tmp_path / "dotfiles"
    (away / "features").mkdir(parents=True)
    _write(away / "project.yaml", "projects:\n- {name: z, local_path: /z}\n")
    (ours / "features").symlink_to(away / "features")
    (ours / "project.yaml").symlink_to(away / "project.yaml")
    _feature(ours, "one")
    _registry(ours, {"name": "a", "local_path": "/a"})
    _ww("migrate")
    assert (ours / "project.yaml").is_symlink() and set(_projects(ours)) == {"z", "a"} and (away / "features/one.yaml").is_file()


# ── interrupted and at the same time (TST-FW) ───────────────────────────────


def test_a_second_run_changes_nothing(ours):
    _old(ours)
    _registry(ours, {"name": "a", "local_path": "/a"}, {"name": "bad"})
    _feature(ours, "Bad")
    _ww("migrate", code=1)
    before = _files(ours)
    said = _ww("migrate", code=1)
    assert _files(ours) == before and said.count("Not converted") == 2


def _killed_after(stop: int) -> None:
    """`ww migrate` in a program that is gone after the n-th change to a file: nothing of it cleans up."""
    calls = iter(range(1, 1000))
    for module, name in ((os, "chmod"), (os, "replace"), (os, "link"), (os, "unlink"), (Path, "unlink")):
        def after(*args, real=getattr(module, name), **kwargs):
            result = real(*args, **kwargs)
            if next(calls) == stop:
                os._exit(9)
            return result
        setattr(module, name, after)
    CliRunner().invoke(main, ["migrate"])
    os._exit(0)


@pytest.mark.parametrize("stop", range(1, 11))
def test_a_run_that_was_killed_is_finished_by_the_next(ours, stop):
    _old(ours)
    _write(ours / "project.yaml", "projects:\n- {name: z, local_path: /z}\n")
    _feature(ours, "two")
    run = multiprocessing.get_context("fork").Process(target=_killed_after, args=(stop,))
    run.start()
    run.join(20)
    assert run.exitcode == 9
    for old, new in ((ours / "project-registry.yaml", ours / "project.yaml"),
                     (ours / "features/two/feature.yaml", ours / "features/two.yaml")):
        assert old.exists() or "shop" in new.read_text() or "old" in new.read_text()
    _ww("migrate")
    assert [p["name"] for p in yaml.safe_load((ours / "project.yaml").read_text())["projects"]] == ["z", "shop", "pay"]
    assert _record(ours, "checkout")["llm_effort"] == "high" and _record(ours, "two")
    assert old_layout.found() == [] and not list(ours.rglob("*.tmp"))


def test_a_dry_run_says_the_same_and_writes_nothing(ours):
    _old(ours)
    _registry(ours, {"name": "a", "local_path": "/a", "color": "x"}, {"name": "bad"})
    before = _files(ours.parent)
    said = _ww("migrate", "--dry-run", code=1)
    assert _files(ours.parent) == before
    assert "Would add: project a" in said and "Would add: feature checkout" in said and "Nothing was changed." in said
    named = [line for line in said.splitlines() if line.startswith((" ", "Not converted"))]
    real = _ww("migrate", code=1).splitlines()
    assert named and set(named) <= set(real)


def test_the_dry_run_of_a_subcommand_is_not_swallowed(ours):
    assert "ww migrate names --dry-run" in _ww("migrate", "--dry-run", "names", code=2)


def test_a_record_that_appears_meanwhile_is_kept(ours, monkeypatch):
    old = _feature(ours, "one")
    real = backup.snapshot

    def slow(*args, **kwargs):
        _write(ours / "features/one.yaml", "name: one\ndescription: someone else\n")
        return real(*args, **kwargs)

    monkeypatch.setattr(backup, "snapshot", slow)
    _ww("migrate", code=1)
    assert _record(ours, "one")["description"] == "someone else" and old.exists()


def test_an_old_file_that_changes_meanwhile_stays(ours, monkeypatch):
    record, registry = _feature(ours, "one"), _registry(ours, {"name": "a", "local_path": "/a"})
    real = backup.snapshot

    def slow(*args, **kwargs):
        made = real(*args, **kwargs)
        for path in (record, registry):
            path.write_text(path.read_text() + "# typed just now\n")
        return made

    monkeypatch.setattr(backup, "snapshot", slow)
    said = _ww("migrate", code=1)
    assert "typed just now" in record.read_text() and "typed just now" in registry.read_text() and "changed" in said


def _add_slowly(folder: Path, started, name: str) -> None:
    """`ww project add` in a program of its own, that takes a while between reading and writing."""
    from ww import cli
    config.GLOBAL_DIR, config.PROJECT_CATALOG_PATH = folder, folder / "project.yaml"
    real = cli.load_project_catalog

    def slow():
        held = real()
        started.set()
        time.sleep(1)
        return held

    cli.load_project_catalog = slow
    CliRunner().invoke(main, ["project", "add", name, "--path", "/added"])


def test_a_project_added_at_the_same_time_survives(ours):
    _registry(ours, {"name": "a", "local_path": "/a"})
    context = multiprocessing.get_context("fork")
    started = context.Event()
    other = context.Process(target=_add_slowly, args=(ours, started, "b"))
    other.start()
    assert started.wait(20)
    _ww("migrate")
    other.join(20)
    assert set(_projects(ours)) == {"a", "b"} and not (ours / "project-registry.yaml").exists()


def test_without_a_backup_nothing_is_changed(ours, monkeypatch):
    _old(ours)
    before = {k: v[0] for k, v in _files(ours).items()}

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(backup, "snapshot", full)
    said = _ww("migrate", code=1)
    after = {k: v[0] for k, v in _files(ours).items() if not k.endswith(".lock")}
    assert after == before and "No space left" in said and "Nothing was changed" in said


def test_a_file_that_cannot_be_written_is_not_called_added(ours, monkeypatch):
    registry, record = _registry(ours, {"name": "a", "local_path": "/a"}), _feature(ours, "one")

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(old_layout, "_put", full)
    said = _ww("migrate", code=1)
    assert "Added" not in said and said.count("could not be written: No space left on device") == 2
    assert registry.exists() and record.exists()


@as_a_user
@pytest.mark.parametrize("command", [["migrate"], ["project", "add", "b", "--path", "/b"]])
def test_a_lock_that_cannot_be_opened_is_one_sentence(ours, command):
    registry = _registry(ours, {"name": "a", "local_path": "/a"})
    ours.chmod(0o555)
    try:
        said = _ww(*command, code=1)
    finally:
        ours.chmod(0o755)
    assert said.startswith("Error: ") and "Permission denied" in said and "Nothing was changed" in said
    assert registry.exists() and not (ours / "project.yaml").exists()


@pytest.mark.parametrize("command", [["migrate"], ["project", "add", "b", "--path", "/b"]])
def test_a_lock_that_stays_held_ends_the_wait(ours, monkeypatch, command):
    _registry(ours, {"name": "a", "local_path": "/a"})
    monkeypatch.setattr(config, "LOCK_PATIENCE", 0.3)
    with open(ours / ".project.yaml.lock", "a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        said = _ww(*command, code=1)
    assert "Waiting for another ww" in said and "Nothing was changed" in said and not (ours / "project.yaml").exists()


def test_a_link_in_place_of_the_lock_loses_nothing(ours, tmp_path):
    mine = _write(tmp_path / "mine.txt", "my text")
    (ours / ".project.yaml.lock").symlink_to(mine)
    _ww("project", "add", "b", "--path", "/b")
    assert mine.read_text() == "my text"


def test_the_new_files_have_the_mode_that_other_commands_give_them(ours):
    """But one that only its owner may read stays so."""
    for path in (_registry(ours, {"name": "a", "local_path": "/a"}), _feature(ours, "open")):
        path.chmod(0o664)
    _feature(ours, "closed").chmod(0o400)
    before = os.umask(0o002)
    try:
        _ww("migrate")
    finally:
        os.umask(before)
    modes = [(ours / name).stat().st_mode & 0o777 for name in ("project.yaml", "features/open.yaml", "features/closed.yaml")]
    assert modes == [0o664, 0o664, 0o600]


# ── the way back (TST-FX) ───────────────────────────────────────────────────


def test_restore_brings_the_old_files_back(ours):
    _old(ours)
    _write(ours / "project.yaml", "# mine\nprojects:\n- {name: z, local_path: /z}\n")
    paths = [ours / "project-registry.yaml", ours / "features/checkout/feature.yaml", ours / "project.yaml"]
    before = [p.read_bytes() for p in paths]
    said = _ww("migrate")
    saved = _backups(ours)[0]
    assert f"ww restore {saved.name}" in said and str(ours / "features/checkout.yaml") in said
    _ww("restore", "--yes", saved.name)
    assert [p.read_bytes() for p in paths] == before
    assert "Already there: feature checkout" in _ww("migrate")


def test_each_run_has_a_backup_of_its_own(ours):
    _registry(ours, {"name": "a", "local_path": "/a"})
    _ww("migrate")
    first = {p: p.read_bytes() for p in _backups(ours)[0].rglob("*") if p.is_file()}
    _registry(ours, {"name": "b", "local_path": "/b"})
    _ww("migrate")
    assert len(_backups(ours)) == 2 and {p: p.read_bytes() for p in first} == first


def test_the_backups_of_the_old_files_are_never_cleared_away(ours):
    for number in range(25):
        _write(ours / f"backups/20260101-0000{number:02}-old-layout/x", str(number))
    _registry(ours, {"name": "a", "local_path": "/a"})
    _ww("migrate")
    assert len(_backups(ours)) == 26


# ── ww check (TST-FY) ───────────────────────────────────────────────────────


def test_check_names_what_it_finds_and_what_to_run(ours):
    assert cli_check.check_old_data(ours.parent) is None
    _registry(ours, {"name": "a", "local_path": "/a"})
    ok, said = cli_check.check_old_data(ours.parent)
    assert not ok and "project-registry.yaml" in said and "feature.yaml" not in said and "ww migrate" in said
    _feature(ours, "one")
    ok, said = cli_check.check_old_data(ours.parent)
    assert not ok and "project-registry.yaml" in said and "features/<name>/feature.yaml" in said
    (ours / "project-registry.yaml").unlink()
    ok, said = cli_check.check_old_data(ours.parent)
    assert not ok and "project-registry.yaml" not in said and "features/<name>/feature.yaml" in said
    assert "FAILED old data" in CliRunner().invoke(main, ["check"]).output


def test_check_is_quiet_after_the_conversion_and_for_everybody_else(ours):
    _old(ours)
    _ww("migrate")
    assert cli_check.check_old_data(ours.parent) is None
    (ours / "features/handmade").mkdir()
    _write(ours / "features/new.yaml", "name: new\n")
    assert cli_check.check_old_data(ours.parent) is None
    shutil.rmtree(ours)
    assert cli_check.check_old_data(ours.parent) is None and not ours.exists()
