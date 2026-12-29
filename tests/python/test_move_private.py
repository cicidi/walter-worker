"""`ww upgrade` moves the private files (walter-worker DSGN-T, DSGN-V). TST-BN to TST-BU and TST-BW."""
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from moving_machine import NEW, OLD, ROOT, git, status, tree_of, write

from ww import backup, config, places, project_files, purge
from ww.analytics.hooks import private_context
from ww.dashboard import live


@pytest.fixture
def busy(machine):
    """TST-BN: one project with two worktrees, and an old private file in every place where one can be."""
    app = machine.project()
    trees = [machine.worktree(app, name) for name in ("one", "two")]
    texts = {app / OLD: "# app\r\nnotes\n", trees[0] / OLD: "", trees[1] / OLD: "# two", trees[0].parent / OLD: "above the trees\n",
             app / "docs" / OLD: "sub\n", machine.home / OLD: "home \xe4\n", machine.home / "project" / OLD: "above\n"}
    for path, text in texts.items():
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(text.encode())
        os.chmod(path, 0o600)
    machine.texts = {path: text.encode() for path, text in texts.items()}
    machine.app, machine.trees = app, trees
    return machine


def moved(path):
    return path.with_name(NEW)


def test_every_private_file_gets_its_new_name(busy):
    write(busy.app / "unfinished.txt", "work")
    said = busy.upgrade()
    for path, text in busy.texts.items():
        assert not os.path.lexists(path) and moved(path).read_bytes() == text, path
        assert stat.S_IMODE(moved(path).stat().st_mode) == 0o600
        assert f"{path} -> {moved(path)}" in said
    assert status(busy.app) == "?? unfinished.txt\n" and status(busy.trees[0]) == status(busy.trees[1]) == ""


def test_the_copies_are_the_users_alone(busy):
    old = os.umask(0o022)
    try:
        busy.upgrade()
    finally:
        os.umask(old)
    folder, = busy.backups()
    assert {Path("/") / f.relative_to(folder): f.read_bytes() for f in folder.rglob("*") if f.is_file()} == busy.texts
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700


# ── one folder for each row of the table ────────────────────────────────────


def both(folder, new, old):
    write(folder / NEW, new)
    write(folder / OLD, old)


def linked(folder, name):
    (folder / name).symlink_to(write(folder.parent / "notes.md", "elsewhere"))
    if name == NEW:
        write(folder / OLD, "mine")


def tracked(folder, name):
    write(folder / name, "ours")
    git(folder, "add", "-f", name)
    if name == NEW:
        write(folder / OLD, "mine")


def shut(folder):
    write(folder / OLD, "mine")
    folder.chmod(0o500)


ROWS = {
    "the same text": (lambda f: both(f, "a", "a"), "moved", "had the same text"),
    "different texts": (lambda f: both(f, "a", "b"), "left", "diff "),
    "a link under the old name": (lambda f: linked(f, OLD), "left", "notes.md"),
    "a link under the new name": (lambda f: linked(f, NEW), "left", "notes.md"),
    "git tracks the old one": (lambda f: tracked(f, OLD), "left", "git tracks it"),
    "git tracks the new name": (lambda f: tracked(f, NEW), "error", "git tracks"),
    "a folder that cannot be written": (shut, "left", "cannot be written"),
    "a folder of the new name": (lambda f: (write(f / OLD, "mine"), (f / NEW).mkdir()), "left", "is there and is no file"),
}


@pytest.mark.parametrize("row", ROWS)
@pytest.mark.parametrize("args", [(), ("--dry-run",)])
def test_each_row_of_the_table(machine, row, args):
    app = machine.project()
    make, what, says = ROWS[row]
    make(app)
    before = tree_of(app)
    try:
        said = machine.upgrade(*args, code=what == "error")
    finally:
        app.chmod(0o700)
    assert says in said and str(app / OLD) in said
    if what == "moved" and not args:
        assert not (app / OLD).exists() and (app / NEW).read_text() == "a"
        assert [f.read_text() for f in machine.backups()[0].rglob(OLD)] == ["a"]
    else:
        assert tree_of(app) == before and not machine.backups()


def test_a_file_of_another_user_is_left(machine, monkeypatch):
    app = machine.project()
    write(app / OLD, "theirs")
    monkeypatch.setattr(os, "getuid", lambda: os.geteuid() + 1)
    assert "belongs to another user" in machine.upgrade()
    assert (app / OLD).read_text() == "theirs"


# ── git ignores the new name first ──────────────────────────────────────────


def test_the_new_name_is_ignored_in_every_worktree(machine):
    app = machine.project(files={".gitignore": f"{OLD}\n"})
    tree = machine.worktree(app, "one")
    write(app / OLD, "a"), write(tree / OLD, "b")
    machine.upgrade()
    assert status(app) == status(tree) == "" and (app / ".gitignore").read_text() == f"{OLD}\n"
    assert NEW in (app / ".git/info/exclude").read_text() and (tree / NEW).read_text() == "b"


@pytest.mark.parametrize("args", [(), ("--dry-run",)])
def test_a_rule_that_takes_the_name_out_stops_the_move(machine, args):
    app = machine.project(files={".gitignore": "*.local.md\n!AGENTS*\n"})
    write(app / OLD, "a")
    assert "takes it out again" in machine.upgrade(*args)
    assert (app / OLD).read_text() == "a" and not (app / NEW).exists() and not machine.backups()


def test_a_file_above_is_ignored_by_the_repository_around_it(machine):
    around = machine.project("dotfiles", at="project", catalog=False)
    app = machine.project(at="project/deep/app")
    write(around / ".git/info/exclude", f"{OLD}\ndeep/app/\n")
    write(around / "deep" / OLD, "above")
    machine.upgrade()
    assert (around / "deep" / NEW).read_text() == "above" and status(around) == "" == status(app)


def test_a_submodule_has_its_own_list(machine):
    part = machine.project("part", catalog=False)
    app = machine.project()
    git(app, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(part), "lib")
    git(app, "commit", "-qm", "lib")
    machine.listed("lib", app / "lib")
    write(app / "lib" / OLD, "notes")
    machine.upgrade()
    assert (app / "lib" / NEW).read_text() == "notes" and status(app / "lib") == "" == status(app)
    assert NEW in (app / ".git/modules/lib/info/exclude").read_text()


def test_a_folder_outside_git_is_moved(machine):
    folder = machine.home / "notes"
    write(folder / "sub" / OLD, "a")
    machine.listed("notes", folder)
    machine.upgrade()
    assert (folder / "sub" / NEW).read_text() == "a"


def test_another_repository_inside_a_project_is_not_touched(machine):
    machine.project()
    other = machine.project("other", at="project/app/vendor/other", catalog=False)
    write(other / OLD, "a")
    machine.upgrade()
    assert (other / OLD).read_text() == "a"


# ── again, or broken off ────────────────────────────────────────────────────


def test_dry_run_changes_nothing_and_lists_the_real_run(busy):
    before = tree_of(busy.home)
    planned = busy.upgrade("--dry-run")
    assert tree_of(busy.home) == before and "Nothing was changed" in planned
    done = busy.upgrade()
    for path in busy.texts:
        assert f"{path} -> {moved(path)}" in planned and f"{path} -> {moved(path)}" in done


def test_a_second_run_changes_nothing(busy):
    busy.upgrade()
    before = tree_of(busy.home)
    said = busy.upgrade()
    assert tree_of(busy.home) == before and "->" not in said


STEPS = {"the entry for git": (project_files, "ignore"), "the copy": (backup, "snapshot"), "the new name": (os, "link"), "the old name goes": (os, "unlink")}


@pytest.mark.parametrize("after", [False, True])
@pytest.mark.parametrize("step", STEPS)
def test_a_run_stopped_at_each_step_loses_no_line(busy, monkeypatch, step, after):
    """TST-BR, and the next run finishes it."""
    module, name = STEPS[step]
    real, calls = getattr(module, name), []

    def stopped(*args, **kwargs):
        calls.append(args)
        if len(calls) < 2 or name == "unlink" and not str(args[0]).endswith(OLD):  # the second one: in the middle of the run
            return real(*args, **kwargs)
        if after:
            real(*args, **kwargs)
        raise KeyboardInterrupt
    if name == "snapshot":
        calls.append(())  # there is one for all files
    monkeypatch.setattr(module, name, stopped)
    busy.upgrade(code=1)
    monkeypatch.undo()
    monkeypatch.setenv("HOME", str(busy.home))
    for path, text in busy.texts.items():
        there = [p.read_bytes() for p in (path, moved(path)) if p.exists()]
        assert there and set(there) == {text}, path
    env = {"HOME": str(busy.home), "PATH": os.environ["PATH"], "PYTHONPATH": str(ROOT / "src"), "GIT_CONFIG_GLOBAL": os.devnull}
    done = subprocess.run([sys.executable, "-c", "from ww.dashboard import live; live._processes = lambda: [['1','0','?','1','init']]\n"
                           "from ww.cli import main; main(['upgrade'])"], env=env, capture_output=True, text=True, cwd=busy.home)
    assert done.returncode == 0, done.stdout + done.stderr
    for path, text in busy.texts.items():
        assert not path.exists() and moved(path).read_bytes() == text


def test_without_hard_links_no_half_file(busy, monkeypatch):
    def refused(*args, **kwargs):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(os, "link", refused)
    busy.upgrade()
    for path, text in busy.texts.items():
        assert not path.exists() and moved(path).read_bytes() == text


def test_a_file_that_comes_in_between_is_not_overwritten(machine, monkeypatch):
    app = machine.project()
    write(app / OLD, "mine")
    real = backup.snapshot

    def meanwhile(*args, **kwargs):
        write(app / NEW, "written a moment ago")
        return real(*args, **kwargs)
    monkeypatch.setattr(backup, "snapshot", meanwhile)
    machine.upgrade()
    assert (app / NEW).read_text() == "written a moment ago" and (app / OLD).read_text() == "mine"


def test_without_a_copy_nothing_is_moved(busy, monkeypatch):
    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(shutil, "copy2", full)
    assert "No space left" in busy.upgrade(code=1)
    assert all(path.read_bytes() == text for path, text in busy.texts.items())


# ── the machine waits ───────────────────────────────────────────────────────


def waits(machine, says):
    app = machine.project()
    write(app / OLD, "mine")
    said = machine.upgrade()
    assert says in said and "Nothing was moved" in said and (app / OLD).read_text() == "mine" and not (app / NEW).exists(), said
    assert not machine.backups() and project_files.for_new() == OLD
    return app, said


def test_one_older_session_stops_the_whole_run(machine):
    machine.session("new-1", "own", "above")
    machine.session("old-1")
    _, said = waits(machine, "claude --resume old-1")
    assert "new-1" not in said


def ask(machine, monkeypatch, answer):
    from ww import move_files
    monkeypatch.setattr(move_files, "_is_terminal", lambda: True)
    return machine.upgrade(input=answer)


@pytest.mark.parametrize("answer", ["y\n", "n\n", "\n"])
def test_at_a_terminal_the_user_may_move_with_older_sessions(machine, monkeypatch, answer):
    """Each is named before the question, wherever it runs, and the name for new files is switched with the move."""
    machine.session("old-1")
    machine.session("cx-1", "other", agent="codex")
    app = machine.project()
    write(app / OLD, "mine")
    said = ask(machine, monkeypatch, answer)
    before, _, after = said.partition("Move the files now?")
    assert "claude --resume old-1" in before and "codex resume cx-1" in before and " in /x" in before
    yes = answer.startswith("y")
    assert (app / NEW).exists() is yes and (app / OLD).exists() is not yes and project_files.for_new() == (NEW if yes else OLD)
    assert ("To start again" in after) is yes and "claude --resume old-1" in after


def test_an_older_program_is_no_question(machine, monkeypatch):
    older_hooks(machine.plugin)
    machine.session("old-1")
    app = machine.project()
    write(app / OLD, "mine")
    said = ask(machine, monkeypatch, "y\n")
    assert "Move the files now?" not in said and (app / OLD).exists() and "update it" in said and "old-1" in said


def test_new_files_get_the_new_name_after_the_move(machine):
    machine.upgrade()
    assert project_files.for_new() == OLD, "no project: nobody looked for older sessions"
    machine.project()
    machine.upgrade("--dry-run")
    assert project_files.for_new() == OLD
    machine.upgrade()
    assert project_files.for_new() == NEW, "also when there was nothing to move"


def test_one_older_codex_session_stops_the_whole_run(machine):
    machine.session("cx-1", "other", agent="codex")
    waits(machine, "cx-1")


def test_codex_without_hooks_and_opencode_stop_nothing(machine):
    machine.session("cx-1", agent="codex")
    machine.session("oc-1", "other", agent="opencode")
    machine.session("cc-1", "own")
    app = machine.project()
    write(app / OLD, "mine")
    machine.upgrade()
    assert (app / NEW).read_text() == "mine"


def older_hooks(root):
    text = (ROOT / "hooks/hooks.json").read_text(encoding="utf-8").replace("on-private-context.sh", "on-other.sh")
    return write(root / "hooks/hooks.json", text)


def test_an_older_plugin_stops_the_whole_run(machine):
    older_hooks(machine.plugin)
    waits(machine, "update it")


def test_an_older_plugin_of_codex_stops_the_whole_run(machine):
    older_hooks(machine.home / ".codex/plugins/cache/walter-worker/walter-worker/0.2.0")
    write(machine.home / ".codex/config.toml", '[plugins."walter-worker@walter-worker"]\nenabled = true\n')
    waits(machine, "codex plugin")


def test_an_older_opencode_checkout_stops_the_whole_run(machine):
    write(config.GLOBAL_CONFIG, "opencode:\n  enabled: true\n")
    clone = machine.home / "clone"
    older_hooks(clone)
    (clone / ".opencode/coworker-analytics").mkdir(parents=True)
    write(machine.home / ".config/opencode/opencode.json", json.dumps({"plugin": [str(clone / ".opencode/coworker-analytics")]}))
    waits(machine, str(clone))


@pytest.mark.parametrize("break_it", [
    lambda m, mp: (m.home / ".claude/sessions/7.json").write_text("{half"),
    lambda m, mp: mp.setattr(live, "_processes", lambda: []),
    lambda m, mp: (m.home / ".claude/sessions").chmod(0o000)])
def test_an_unreadable_list_of_sessions_moves_nothing(machine, monkeypatch, break_it):
    break_it(machine, monkeypatch)
    try:
        waits(machine, "cannot be read")
    finally:
        (machine.home / ".claude/sessions").chmod(0o700)


@pytest.mark.parametrize("settings, says", [({"disableAllHooks": True}, "disableAllHooks"),
                                            ({"enabledPlugins": {"walter-worker@walter-worker": False}}, "turned off")])
def test_a_hand_over_that_is_off_stops_the_whole_run(machine, settings, says):
    write(machine.home / ".claude/settings.json", json.dumps(settings))
    waits(machine, says)


def test_dry_run_says_both_who_is_old_and_what_would_move(machine):
    machine.session("old-1")
    app = machine.project()
    write(app / OLD, "mine")
    said = machine.upgrade("--dry-run")
    assert "old-1" in said and f"{app / OLD} -> {app / NEW}" in said


def test_an_older_gate_still_lets_an_edit_through_while_the_machine_waits(machine, tmp_path):
    if subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", "5d5f66bd"], capture_output=True).returncode:
        pytest.skip("this clone has no older commits")
    machine.session("old-1")
    app = machine.project()
    write(app / OLD, "<!-- FEATURE:pay START -->\n<!-- FEATURE:pay END -->\n")
    machine.upgrade()
    old = tmp_path / "old"
    old.mkdir()
    subprocess.run(["tar", "x", "-C", str(old)], input=subprocess.run(["git", "-C", str(ROOT), "archive", "5d5f66bd", "src/ww"], capture_output=True,
                                                                     check=True).stdout, check=True)
    call = {"tool_name": "Write", "tool_input": {"file_path": str(app / "a.py"), "content": "x"}, "session_id": "old-1", "cwd": str(app)}
    said = subprocess.run([sys.executable, str(old / "src/ww/analytics/hooks/feature_gate.py")], input=json.dumps(call), capture_output=True, text=True,
                          env={"HOME": str(machine.home), "PATH": os.environ["PATH"]})
    assert "deny" not in said.stdout and said.returncode == 0


# ── the report, and the way back ────────────────────────────────────────────


def test_the_report_names_what_to_look_at(machine):
    app = machine.project(files={"CLAUDE.md": f"# app\nread {OLD}\n", "AGENTS.md": "@CLAUDE.md\n"})
    write(app / "rules.md", "x")
    write(app / OLD, "one\n@rules.md\n")
    broken = machine.project("broken")
    tracked(broken, NEW)
    write(machine.home / ".codex/config.toml", '[plugins."walter-worker@walter-worker"]\nenabled = true\n')
    write(machine.home / ".codex/plugins/cache/walter-worker/walter-worker/1/hooks/hooks.json", (ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))
    said = machine.upgrade(code=1)
    for title in ("Moved", "Errors", "To look at", "Still to do"):
        assert f"{title}:" in said
    assert f"{app / NEW}:2: @rules.md" in said and f"{app / 'CLAUDE.md'}:2: read {OLD}" in said and "/hooks" in said


def test_the_users_own_files_are_only_read(machine):
    texts = {machine.home / ".claude/CLAUDE.md": f"read {OLD} first\n", machine.home / ".codex/AGENTS.md": "as in\nCLAUDE.md\n"}
    for path, text in texts.items():
        write(path, text)
    machine.project()
    said = machine.upgrade()
    assert f"{machine.home}/.claude/CLAUDE.md:1:" in said and f"{machine.home}/.codex/AGENTS.md:2:" in said
    assert all(path.read_text() == text for path, text in texts.items())


def test_restore_puts_the_old_files_back(busy):
    busy.upgrade()
    with open(moved(busy.app / OLD), "a") as file:
        file.write("a later line\n")
    from click.testing import CliRunner
    from ww.cli import main
    done = CliRunner().invoke(main, ["restore", "project-files", "--yes"])
    assert done.exit_code == 0, done.output
    assert all(path.read_bytes() == text for path, text in busy.texts.items())
    assert moved(busy.app / OLD).read_text().endswith("a later line\n")


def test_purge_says_where_the_private_files_stay(busy):
    busy.upgrade()
    said = "\n".join(purge.closing_notes(busy.home, "linux"))
    assert str(busy.app / NEW) in said and "no agent reads them by itself" in said


def test_what_an_older_program_writes_is_read_too(machine):
    app = machine.project()
    write(app / OLD, "mine\n")
    machine.upgrade()
    write(app / OLD, "written by an older ww\n")
    text = private_context.text_of("own", app, "Codex")
    assert "mine" in text and "written by an older ww" in text and "hold different texts" in private_context.differ(app)


def test_the_start_of_a_session_counts_what_an_upgrade_would_move(busy):
    left = busy.project("left")
    both(left, "a", "b")  # only the user can settle that, so it is no reason to run the command again
    waiting = {str(p) for p in busy.texts if "docs" not in p.parts}
    assert {str(p) for p in private_context.waiting()} == waiting
    busy.upgrade()
    assert private_context.waiting() == []
    assert places.folder().is_dir()
