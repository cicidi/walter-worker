"""The names of a project's two files: who reads which, and what hides AGENTS.md (walter-worker DSGN-S, DSGN-W).

TST-AI, TST-AJ, TST-AN and TST-BI.
"""
import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from ww import facts, lead, places, project_files
from ww.analytics import draw_status, import_data
from ww.analytics.db import get_db
from ww.adapters import claude
from ww.analytics.hooks import feature_gate
from ww.cli import main
from ww.dashboard import live, spec_progress
from ww.features.manager import FeatureManager
from ww.memory import inject, wrong_history
from ww.models import FeatureConfig

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "src/ww/project_files.py"
NEW, OLD = "AGENTS.local.md", "CLAUDE.local.md"


def block(feature, more=""):
    return f"<!-- FEATURE:{feature} START -->\n## Active Feature: {feature}\n{more}<!-- FEATURE:{feature} END -->\n"


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    (folder / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return folder


def repository(path):
    path.mkdir(parents=True, exist_ok=True)
    git = ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    return path


@pytest.fixture
def repo(home):
    return repository(home / "project" / "app")


# ── reading ─────────────────────────────────────────────────────────────────


def _imported(repo):
    folder = repo.parent / "recorded"
    folder.mkdir(exist_ok=True)
    (folder / "session.yaml").write_text(f'session_id: s1\ncwd: "{repo}"\nbranch: main\n')
    conn = get_db(repo.parent / "a.db")
    import_data.import_session(folder, conn)
    return conn.execute("SELECT feature FROM sessions").fetchone()[0]


def _seen_by_others(repo):
    for n in range(facts.FEW + 1):
        if not (repo.parent / f"tree{n}").exists():
            subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", str(repo.parent / f"tree{n}")], check=True)
    for name in (NEW, OLD):
        if (repo / name).exists():
            (repo.parent / "tree1" / name).write_text((repo / name).read_text())
    return "pay" if [f.split()[0] for f in facts.other_checkouts("pay", str(repo))] == [str(repo.parent / "tree1")] else ""


def _state_update(repo):
    os.chdir(repo)
    CliRunner().invoke(main, ["state-update"], catch_exceptions=False)
    return "pay" if (repo / "docs/state").is_dir() else ""


READERS = {
    "the edit gate and the PR mode": lambda repo: feature_gate.feature_of(str(repo)),
    "the lead and the task gate": lambda repo: lead.feature_of(repo)["feature"],
    "the status line": lambda repo: draw_status.feature(str(repo)),
    "ww feature": lambda repo: FeatureManager(project_dir=repo).active_name(),
    "the dashboards": spec_progress._active,
    "the import of a session": _imported,
    "the facts of other checkouts": _seen_by_others,
    "ww state-update": _state_update,
}


@pytest.mark.parametrize("names", [(NEW,), (OLD,), (NEW, OLD)], ids=["new", "old", "both"])
@pytest.mark.parametrize("reader", READERS)
def test_each_reader_finds_the_feature(repo, monkeypatch, reader, names):
    monkeypatch.chdir(repo)
    for name in names:
        (repo / name).write_text(block("pay"))
    assert READERS[reader](repo) == "pay"


@pytest.mark.parametrize("reader", [r for r in READERS if r not in ("the facts of other checkouts", "ww state-update")])
def test_the_new_file_counts_and_the_old_one_fills_in(repo, monkeypatch, reader):
    monkeypatch.chdir(repo)
    (repo / NEW).write_text(block("pay"))
    (repo / OLD).write_text(block("search"))
    assert READERS[reader](repo) == "pay"
    (repo / NEW).write_text("# Notes that name no feature\n")
    assert READERS[reader](repo) == "search"


def test_a_tracker_issue_goes_with_its_feature(repo):
    (repo / NEW).write_text(block("pay"))
    (repo / OLD).write_text(block("search", "Tracker issue: me/app#7\n"))
    assert lead.feature_of(repo) == {"feature": "pay", "tracker_issue": ""}
    (repo / OLD).write_text(block("pay", "Tracker issue: me/app#7\n"))
    assert lead.feature_of(repo) == {"feature": "pay", "tracker_issue": "me/app#7"}
    (repo / NEW).write_text(block("pay", "Tracker issue: me/app#8\n"))
    assert lead.feature_of(repo) == {"feature": "pay", "tracker_issue": "me/app#8"}


def test_a_file_that_cannot_be_read_does_not_hide_the_other(repo):
    (repo / NEW).mkdir()  # a folder of that name is no file
    (repo / OLD).write_text(block("pay"))
    assert project_files.feature_text(repo) and project_files.named(repo) == str(repo / OLD)


# ── the guard ───────────────────────────────────────────────────────────────

#: The files of the program that still say the old private name, and why. A new one is a mistake.
STAYS = {
    "src/ww/project_files.py": "the module",
    ".opencode/coworker-analytics/index.ts": "looks for both names; it cannot load the module",
    "src/ww/semantic_merge.py": "a comment about Claude Code's own files",
    "src/ww/marker_migration.py": "ww upgrade, IMPL-Z",
    **dict.fromkeys(["src/ww/cli.py", "src/ww/cli_analytics.py", "src/ww/cli_purge.py", "src/ww/memory/__init__.py",
                     "src/ww/memory/inject.py", "src/ww/memory/validate.py", "src/ww/memory/wrong_history.py",
                     "src/ww/autoworker/engine.py", "src/ww/features/worktree.py",
                     "src/ww/rules.py", "src/ww/settings.py", "src/ww/templates/global_claude_md.py",
                     "src/ww/templates/local_claude_md.py", "src/ww/templates/project_claude_md.py", "src/ww/tui/pages.py",
                     "src/ww/dashboard/static/app/pages-memory.js", "src/ww/dashboard/static/app/pages-rules.js",
                     "skills/dashboard/SKILL.md", "skills/init/SKILL.md", "skills/project/SKILL.md",
                     "skills/worktree-lead/SKILL.md"], "words, IMPL-AC"),
}


def test_only_the_listed_places_name_an_old_file():
    said = subprocess.run(["git", "-C", str(ROOT), "grep", "-lF", "--untracked", OLD, "--", "src", "hooks", ".opencode", "skills"],
                          capture_output=True, text=True).stdout.split()
    assert set(said) == set(STAYS), "a file that names it must ask project_files, and one that does not any more leaves the list"


def test_the_module_loads_alone(repo):
    """As the hooks load it: by its path, with a python3 that has nothing of the package."""
    tree = ast.parse(MODULE.read_text(encoding="utf-8"), feature_version=(3, 9))
    names = {n.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for n in node.names} | {
        node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert names <= set(sys.stdlib_module_names)
    (repo / NEW).write_text(block("pay"))
    code = ("import importlib.util as u, sys; s = u.spec_from_file_location('p', sys.argv[1]); m = u.module_from_spec(s); "
            "s.loader.exec_module(m); print(m.named(sys.argv[2]))")
    said = subprocess.run([sys.executable, "-I", "-S", "-c", code, str(MODULE), str(repo)], capture_output=True, text=True)
    assert (said.stdout.strip(), said.stderr) == (str(repo / NEW), "")


# ── what hides AGENTS.md (TST-BI) ───────────────────────────────────────────


def setting(home, value):
    (home / ".claude/settings.json").write_text(json.dumps(
        {"pluginConfigs": {"cc-plugin-agents-md@builtin": {"options": {"instructionFiles": value}}}}))


HIDES = {
    "a CLAUDE.md": "project/app/CLAUDE.md",
    "a .claude/CLAUDE.md": "project/app/.claude/CLAUDE.md",
    "a private file beside it": "project/app/CLAUDE.local.md",
    "a private file in the folder above": "project/CLAUDE.local.md",
    "a private file in the home folder": "CLAUDE.local.md",
    "a CLAUDE.md in the subfolder": "project/app/sub/CLAUDE.md",
}


@pytest.fixture
def shared(repo):
    (repo / "AGENTS.md").write_text("# Rules\n")
    (repo / "sub").mkdir()
    return repo / "AGENTS.md"


@pytest.mark.parametrize("name", HIDES.values(), ids=HIDES)
def test_hidden_by_names_each_file_that_hides(home, repo, shared, name):
    file = home / name
    file.parent.mkdir(exist_ok=True)
    file.write_text("# Text of its own, me@AGENTS.md\n")
    assert project_files.hidden_by(repo / "sub") == (shared, [str(file)])


def test_a_claude_file_that_takes_agents_in_hides_nothing(repo, shared):
    (repo / "CLAUDE.md").write_text("# Ours\n\n@AGENTS.md\n")
    assert project_files.hidden_by(repo) == (None, [])
    (repo / OLD).write_text("mine\n")
    assert project_files.hidden_by(repo / "sub") == (None, [])
    (repo / "CLAUDE.md").unlink()
    (repo / "CLAUDE.md").symlink_to("AGENTS.md")
    assert project_files.hidden_by(repo) == (None, [])


def test_the_users_own_file_hides_nothing(home, repo, shared):
    (home / ".claude/CLAUDE.md").write_text("# Mine\n")
    assert project_files.hidden_by(repo) == (None, [])
    assert project_files.hidden_by(home / "project") == (None, []), "no AGENTS.md there"


@pytest.mark.parametrize("name", HIDES.values(), ids=HIDES)
def test_with_the_setting_for_both_nothing_hides(home, repo, shared, name):
    (home / name).parent.mkdir(exist_ok=True)
    (home / name).write_text("text\n")
    setting(home, "claude-md-and-agents-md")
    assert project_files.hidden_by(repo / "sub") == (None, [])


@pytest.mark.parametrize("value", ["claude-md", "managed-only"])
def test_a_setting_hides_it_without_any_file(home, repo, shared, value):
    setting(home, value)
    hidden, causes = project_files.hidden_by(repo)
    assert hidden == shared and len(causes) == 1 and value in causes[0]


def test_the_value_counts_only_where_claude_code_reads_it(home, repo, shared):
    """Claude Code 2.1.349 says it itself: "project settings are not read"."""
    (repo / "CLAUDE.md").write_text("text\n")
    options = {"options": {"instructionFiles": "claude-md-and-agents-md"}}
    (repo / ".claude").mkdir()
    (repo / ".claude/settings.json").write_text(json.dumps({"pluginConfigs": {"cc-plugin-agents-md@builtin": options}}))
    assert project_files.hidden_by(repo)[0] == shared
    (home / ".claude/settings.json").write_text(json.dumps({"pluginConfigs": {"agents-md@builtin": options}}))
    assert project_files.hidden_by(repo) == (None, [])
    (repo / ".claude/settings.json").write_text(json.dumps({"enabledPlugins": {"cc-plugin-agents-md@builtin": False}}))
    assert "switched off" in project_files.hidden_by(repo)[1][0]


# ── writing (TST-BE to TST-BH) ──────────────────────────────────────────────


def status(repo):
    return subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True).stdout


def activate(folder, name="pay"):
    return claude.inject_feature(FeatureConfig(name=name), project_dir=folder)


def exclude(repo):
    return (repo / ".git/info/exclude").read_text()


def test_git_ignores_the_name_before_the_file_is_made(repo, monkeypatch):
    def stopped(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(claude, "write_whole", stopped)
    with pytest.raises(KeyboardInterrupt):
        activate(repo)
    assert "AGENTS.local.md\n.AGENTS.local.md.*.tmp\n" in exclude(repo) and not (repo / NEW).exists()


def test_the_list_of_git_is_added_to_once_and_at_its_end(repo):
    (repo / ".git/info/exclude").write_bytes(b"*.log")  # no new line at the end
    activate(repo)
    assert exclude(repo) == "*.log\nAGENTS.local.md\n.AGENTS.local.md.*.tmp\nCLAUDE.local.md\n"
    activate(repo, "search")
    assert exclude(repo) == "*.log\nAGENTS.local.md\n.AGENTS.local.md.*.tmp\nCLAUDE.local.md\n" and status(repo) == ""


def test_a_project_that_ignores_the_names_itself_needs_no_entry(repo):
    (repo / ".gitignore").write_text("*.local.md\n*.tmp\n")
    before = exclude(repo)
    activate(repo)
    assert (repo / NEW).is_file() and exclude(repo) == before


def test_a_writer_never_moves_a_file(repo):
    (repo / OLD).write_text("# Mine\n")
    (repo / ".git/info/exclude").write_text("CLAUDE.local.md\n")
    activate(repo)
    text = (repo / OLD).read_text()
    assert text.startswith("# Mine\n") and "FEATURE:pay" in text and not (repo / NEW).exists()
    (repo / f".{OLD}.12345678.tmp").write_text("what a stopped write leaves")
    assert status(repo) == ""


def test_with_both_names_the_new_one_is_written(repo):
    (repo / NEW).write_text("# New\n")
    (repo / OLD).write_text(block("search"))
    activate(repo)
    assert "FEATURE:pay" in (repo / NEW).read_text() and (repo / OLD).read_text() == block("search")
    assert feature_gate.feature_of(str(repo)) == "pay"
    claude.remove_feature(repo)
    assert feature_gate.feature_of(str(repo)) == "", "the old file does not bring another feature back"


def test_a_tracked_name_is_never_written(repo):
    (repo / NEW).write_text("theirs\n")
    subprocess.run(["git", "-C", str(repo), "add", "-f", NEW], check=True)
    before = exclude(repo)
    with pytest.raises(click.ClickException, match="git tracks a file of that name"):
        activate(repo)
    (repo / NEW).unlink()  # it is still in the index
    with pytest.raises(click.ClickException, match="git tracks a file of that name"):
        activate(repo)
    assert not (repo / NEW).exists() and exclude(repo) == before


def test_a_rule_that_takes_the_name_out_stops_the_write(repo):
    (repo / ".gitignore").write_text("*\n!*.md\n")
    with pytest.raises(click.ClickException, match="a rule of the project takes it out again"):
        activate(repo)
    assert not (repo / NEW).exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes everything")
def test_a_list_that_cannot_be_written_stops_the_write(repo):
    (repo / ".git/info/exclude").chmod(0o444)
    with pytest.raises(click.ClickException, match="info/exclude cannot be written|git would not ignore it"):
        activate(repo)
    assert not (repo / NEW).exists()


def test_a_folder_outside_git_is_written(home):
    activate(home / "project")
    assert "FEATURE:pay" in (home / "project" / NEW).read_text()


def test_an_older_ww_cannot_show_private_text_to_git(repo):
    """It does not know the new name and makes a file under the old one beside it."""
    activate(repo)
    (repo / OLD).write_text("private\n")
    said = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True).stdout
    assert (repo / NEW).is_file() and OLD not in said


@pytest.mark.parametrize("name", [NEW, OLD])
def test_a_link_stays_one_and_its_target_is_written(home, repo, name):
    notes = home / "dotfiles.md"
    notes.write_text("# Mine\n")
    (repo / name).symlink_to(notes)
    activate(repo)
    assert (repo / name).is_symlink() and "FEATURE:pay" in notes.read_text() and notes.read_text().startswith("# Mine\n")
    notes.unlink()  # its target is missing: the text goes there and not into a second file
    activate(repo)
    assert notes.is_file() and [n for n in (NEW, OLD) if os.path.lexists(repo / n)] == [name]


WRITERS = {
    "a feature": lambda repo: activate(repo, "search"),
    "the end of a feature": claude.remove_feature,
    "the memory": lambda repo: inject.inject_into_local_md(str(repo / NEW), "<!-- MEMORY:x START -->\n<!-- MEMORY:x END -->", "x"),
    "the past mistakes": lambda repo: wrong_history.inject_into_local_md(str(repo / NEW), "new"),
    "ww init": lambda repo: CliRunner().invoke(main, ["init", "--project"], input="y\n", catch_exceptions=False),
}


@pytest.mark.parametrize("writer", WRITERS)
def test_a_full_disk_loses_nothing(repo, monkeypatch, writer):
    """The file used to be emptied before it was written."""
    from ww import config

    monkeypatch.chdir(repo)
    (repo / NEW).write_text(before := "# Mine\n\n## Project Info\n\n- Repo: old\n\n" + block("pay"))
    real = open

    def full(file, mode="r", *args, **kwargs):
        stream = real(file, mode, *args, **kwargs)
        if isinstance(file, int):  # write_whole opened the temporary file itself
            def write(text):
                stream.buffer.write(text[:10].encode())
                raise OSError(28, "No space left on device")
            stream.write = write
        return stream
    monkeypatch.setattr(config, "open", full, raising=False)
    try:
        WRITERS[writer](repo)
    except OSError as error:
        assert error.errno == 28
    else:
        raise AssertionError("nothing was written, so nothing is proved")
    assert (repo / NEW).read_text() == before
    assert sorted(p.name for p in repo.iterdir() if p.name.startswith(".AGENTS")) == []


@pytest.mark.parametrize("marks, told", [((), True), (("private-own",), False)])
def test_a_new_file_names_the_session_that_cannot_see_it(repo, monkeypatch, capsys, marks, told):
    folder = places.folder() / "analytics/sessions/abc-1"
    places.mkdir(folder)
    for mark in marks:
        (folder / mark).touch()
    (repo / "sub").mkdir()
    running = [{"id": "abc-1", "name": "tidy", "cwd": str(repo / "sub"), "state": "idle", "agent": "claude-code"},
               {"id": "abc-2", "name": "elsewhere", "cwd": str(repo.parent), "state": "idle", "agent": "claude-code"},
               {"id": "abc-3", "name": "over", "cwd": str(repo), "state": "ended", "agent": "claude-code"}]
    monkeypatch.setattr(live, "live_sessions", lambda quick: {"sessions": running})
    activate(repo)
    said = capsys.readouterr().err
    assert ("The session tidy" in said and "claude --resume abc-1" in said) is told
    assert "elsewhere" not in said and "over" not in said
    activate(repo, "search")
    assert capsys.readouterr().err == "", "the file is there now"
