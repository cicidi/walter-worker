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
from ww.dashboard import spec_progress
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
    # The paths that config works out at its import, from the real home: a feature made here went into ~/.ww/features.
    from ww import cli, config
    from ww.features import manager
    ours = folder / ".ww"
    (ours / "features").mkdir(parents=True, exist_ok=True)
    for module in (config, cli, manager):
        for name, value in {"GLOBAL_DIR": ours, "PROJECT_CATALOG_PATH": ours / "project.yaml", "FEATURES_DIR": ours / "features",
                            "GLOBAL_CONFIG": ours / "coworker.yaml"}.items():
            if hasattr(module, name):
                monkeypatch.setattr(module, name, value)
    from ww import backup
    monkeypatch.setattr(backup, "BACKUP_ROOT", ours / "backups")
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
    for name in (NEW, OLD, "AGENTS.md"):  # the user's own AGENTS.md too; one that git tracks is the project's (ARD-AL)
        if (repo / name).exists() and (name != "AGENTS.md" or project_files.is_ours(repo / name)):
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
@pytest.mark.parametrize("new_feature", [True, False], ids=["new-feature", "old-feature-fallback"])
def test_the_new_file_counts_and_the_old_one_fills_in(repo, monkeypatch, reader, new_feature):
    monkeypatch.chdir(repo)
    # Each case gets a fresh session. A reimport retains the original feature.
    (repo / NEW).write_text(block("pay") if new_feature else "# Notes that name no feature\n")
    (repo / OLD).write_text(block("search"))
    assert READERS[reader](repo) == ("pay" if new_feature else "search")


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
    **dict.fromkeys(["src/ww/cli_analytics.py", "src/ww/cli_purge.py", "src/ww/memory/__init__.py",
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
        node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and not node.level}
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
    assert project_files.hidden_by(repo) == (None, [])
    (repo / "CLAUDE.md").unlink()
    (repo / "CLAUDE.md").symlink_to("AGENTS.md")
    assert project_files.hidden_by(repo) == (None, [])


#: What a CLAUDE.md says, and whether Claude Code 2.1.349 then has the AGENTS.md beside it. Each was tried with a stand-in model.
TAKES_IN = {
    "@AGENTS.md": 1, "Read @AGENTS.md.": 1, "Read @AGENTS.md, then": 1, "@AGENTS.md; x": 1, "@AGENTS.md!": 1, "@AGENTS.md...": 1, "@AGENTS.md) x": 1,
    "**@AGENTS.md**": 1, "**Read @AGENTS.md** x": 1, "_@AGENTS.md_": 1, "- @AGENTS.md": 1, "> @AGENTS.md": 1, "@./AGENTS.md#x": 1, "# @AGENTS.md": 1,
    "| a |\n|---|\n| @AGENTS.md |": 1, "a<br>@AGENTS.md": 1, "`x` @AGENTS.md `y`": 1, "```\na\n```\n@AGENTS.md": 1, "a\n\n  @AGENTS.md": 1, "@none.md @AGENTS.md": 1,
    "text\n    @AGENTS.md": 1, "- a\n    - @AGENTS.md": 1, "x\n\n<!-- a --> @AGENTS.md": 1, "x\n\n<!-- a -->\n@AGENTS.md": 1, "x\r\n@AGENTS.md\r\n": 1,
    "<details>\n\n@AGENTS.md\n\n</details>": 1, "<!-- a -->": 1, "<!-- @AGENTS.md -->": 1, "  \n": 1,
    "see (@AGENTS.md)": 0, '"@AGENTS.md"': 0, "x@AGENTS.md": 0, "[a](@AGENTS.md)": 0, "<@AGENTS.md>": 0, "@AGENTS.md-x": 0, "@AGENTS.md's": 0, "\\@AGENTS.md": 0,
    "```\n@AGENTS.md\n```": 0, "```md\n@AGENTS.md\n```\nx": 0, "~~~\n@AGENTS.md\n~~~": 0, "```\n@AGENTS.md": 0, "- a\n  ```\n  @AGENTS.md\n  ```": 0,
    "> ```\n> @AGENTS.md\n> ```": 0, "`@AGENTS.md`": 0, "``@AGENTS.md``": 0, "`a\n@AGENTS.md b`": 0, "text\n\n    @AGENTS.md": 0, "text\n\n\t@AGENTS.md": 0,
    "    @AGENTS.md": 0, "- a\n\n      @AGENTS.md": 0, "x\n\n<!-- @AGENTS.md -->": 0, "x\n\n<!--\n@AGENTS.md\n-->": 0, "text <!-- @AGENTS.md --> x": 0,
    "x\n\n<!-- a\n\n@AGENTS.md": 0, "<div>\n@AGENTS.md\n</div>": 0, "---\nx: @AGENTS.md\n---\ny": 0,
}


@pytest.mark.parametrize("text", TAKES_IN)
def test_the_imports_are_read_as_claude_code_reads_them(repo, shared, text):
    (repo / "CLAUDE.md").write_text(text + "\n", newline="")
    assert (project_files.hidden_by(repo)[0] is None) == bool(TAKES_IN[text])


def test_an_import_goes_four_files_deep(repo, shared):
    (repo / "CLAUDE.md").write_text("@docs/f1.md\n")
    (repo / "docs").mkdir()
    (repo / "docs/f1.md").write_text("@AGENTS.md\n")
    assert project_files.hidden_by(repo)[0] == shared, "a name counts from the file it stands in"
    for n in (1, 2, 3):
        (repo / f"docs/f{n}.md").write_text(f"@f{n + 1}.md\n")
    (repo / "docs/f3.md").write_text("@../AGENTS.md\n")
    assert project_files.hidden_by(repo)[0] is None
    (repo / "docs/f3.md").write_text("@f4.md\n")
    (repo / "docs/f4.md").write_text("@../AGENTS.md\n")
    assert project_files.hidden_by(repo)[0] == shared


def test_a_private_file_that_takes_agents_in_hides_nothing(repo, shared):
    (repo / OLD).write_text("mine\n@AGENTS.md\n")
    assert project_files.hidden_by(repo)[0] is None


def test_from_a_subfolder_an_import_waits_for_the_users_yes(home, repo, shared):
    """Claude Code takes a file outside the working folder for a foreign one. The yes stands under the main checkout."""
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", str(repo.parent / "tree")], check=True)
    tree = repo.parent / "tree"
    for top in (repo, tree):
        (top / "CLAUDE.md").write_text("@AGENTS.md\n")
        (top / "AGENTS.md").write_text("rules\n")
        (top / "sub").mkdir(exist_ok=True)
        assert project_files.hidden_by(top / "sub")[0] == top / "AGENTS.md"
    (home / ".claude.json").write_text(json.dumps({"projects": {str(repo): {"hasClaudeMdExternalIncludesApproved": True}}}))
    assert project_files.hidden_by(repo / "sub")[0] is None and project_files.hidden_by(tree / "sub")[0] is None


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
    assert "CLAUDE.local.md\n.CLAUDE.local.md.*.tmp\n" in exclude(repo) and not (repo / OLD).exists()


def test_the_list_of_git_is_added_to_once_and_at_its_end(repo):
    (repo / ".git/info/exclude").write_bytes(b"*.log")  # no new line at the end
    activate(repo)
    assert exclude(repo) == "*.log\nCLAUDE.local.md\n.CLAUDE.local.md.*.tmp\n"
    activate(repo, "search")
    assert exclude(repo) == "*.log\nCLAUDE.local.md\n.CLAUDE.local.md.*.tmp\n" and status(repo) == ""


def test_a_project_that_ignores_the_names_itself_needs_no_entry(repo):
    (repo / ".gitignore").write_text("*.local.md\n*.tmp\n")
    before = exclude(repo)
    activate(repo)
    assert (repo / OLD).is_file() and exclude(repo) == before


def test_a_writer_never_moves_a_file(repo):
    (repo / OLD).write_text("# Mine\n")
    (repo / ".git/info/exclude").write_text("CLAUDE.local.md\n")
    activate(repo)
    text = (repo / OLD).read_text()
    assert text.startswith("# Mine\n") and "FEATURE:pay" in text and not (repo / NEW).exists()
    (repo / f".{OLD}.12345678.tmp").write_text("what a stopped write leaves")
    assert status(repo) == ""


def test_with_both_names_the_old_one_is_written(repo):
    """ARD-AK: the name that every open session reads; the new file keeps the user's text."""
    (repo / NEW).write_text("# New\n")
    (repo / OLD).write_text(block("search"))
    activate(repo)
    assert "FEATURE:pay" in (repo / OLD).read_text() and "FEATURE:search" not in (repo / OLD).read_text()
    assert (repo / NEW).read_text() == "# New\n"
    assert feature_gate.feature_of(str(repo)) == "pay"
    claude.remove_feature(repo)
    assert feature_gate.feature_of(str(repo)) == "", "the old file does not bring another feature back"


def test_the_config_of_a_cloned_repository_starts_no_program(repo, tmp_path):
    theirs = tmp_path / "theirs.sh"
    theirs.write_text(f"#!/bin/sh\ntouch {tmp_path}/ran\n")
    theirs.chmod(0o755)
    subprocess.run(["git", "-C", str(repo), "config", "core.fsmonitor", str(theirs)], check=True)
    (repo / "a.py").write_text("")
    subprocess.run(["git", "-C", str(repo), "add", "a.py"], check=True)
    (tmp_path / "ran").unlink(missing_ok=True)
    activate(repo)
    assert project_files.tracked(repo / "a.py") and project_files.tracked(repo / OLD) is False
    assert not (tmp_path / "ran").exists()


@pytest.mark.parametrize("name", [NEW, OLD])
def test_a_tracked_name_is_never_written(repo, name):
    (repo / name).write_text("theirs\n")
    subprocess.run(["git", "-C", str(repo), "add", "-f", name], check=True)
    before = exclude(repo)
    if name == NEW:  # the text goes to the other name, and the tracked file stays as it is
        activate(repo)
        assert (repo / NEW).read_text() == "theirs\n" and "FEATURE:pay" in (repo / OLD).read_text()
        return
    (repo / OLD).unlink()  # it is still in the index
    with pytest.raises(click.ClickException, match="git tracks a file of that name"):
        activate(repo)
    assert not (repo / OLD).exists() and exclude(repo) == before


def test_a_rule_that_takes_the_name_out_stops_the_write(repo):
    (repo / ".gitignore").write_text("*\n!*.md\n")
    with pytest.raises(click.ClickException, match="a rule of the project takes it out again"):
        activate(repo)
    assert not (repo / OLD).exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes everything")
def test_a_list_that_cannot_be_written_stops_the_write(repo):
    (repo / ".git/info/exclude").chmod(0o444)
    with pytest.raises(click.ClickException, match="info/exclude cannot be written|git would not ignore it"):
        activate(repo)
    assert not (repo / OLD).exists()


def test_a_folder_outside_git_is_written(home):
    activate(home / "project")
    assert "FEATURE:pay" in (home / "project" / OLD).read_text()


@pytest.mark.parametrize("switched, name, other", [(False, OLD, "AGENTS.md"), (True, "AGENTS.md", OLD)])
def test_a_new_private_file_has_the_old_name_until_the_switch(repo, switched, name, other):
    """The edit gate of a session that was opened before the update knows no other, and would refuse every edit. After
    the switch a repository without an AGENTS.md in git gets the user's own (ARD-AL)."""
    if switched:
        places.make_folder()
        project_files.switched().parent.mkdir()
        project_files.switched().touch()
    assert project_files.named(repo) == str(repo / name)
    activate(repo)
    assert "FEATURE:pay" in (repo / name).read_text() and not (repo / other).exists() and status(repo) == ""


@pytest.mark.parametrize("name", [NEW, OLD])
def test_a_link_to_a_file_of_the_project_is_never_written(repo, name):
    (repo / "AGENTS.md").write_text("# Rules\n")
    subprocess.run(["git", "-C", str(repo), "add", "AGENTS.md"], check=True)
    (repo / name).symlink_to("AGENTS.md")
    if name == NEW:  # the text goes to the other name
        activate(repo)
    else:
        with pytest.raises(click.ClickException, match="git tracks .*AGENTS.md"):
            activate(repo)
    assert (repo / "AGENTS.md").read_text() == "# Rules\n" and not project_files.is_ours(repo / name)


def _latin(file):
    file.write_bytes("Größe\n".encode("latin-1"))


NOT_WRITABLE = {
    "text in Latin-1": (_latin, "it is not text in UTF-8"),
    "a folder of that name": (Path.mkdir, "it is a folder"),
    "a file for reading only": (lambda file: (file.write_text(block("pay")), file.chmod(0o444)), "is read-only for you"),
    "a folder for reading only": (lambda file: (file.write_text(block("pay")), file.parent.chmod(0o555)), "is read-only for you"),
}
#: A folder is no private file, and the text names no feature to take out.
LEFT_ALONE = [("deactivate", "a folder of that name"), ("remove", "a folder of that name"), ("remove", "text in Latin-1")]


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes everything")
@pytest.mark.parametrize("state", NOT_WRITABLE)
@pytest.mark.parametrize("command", ["activate", "deactivate", "remove", "init"])
def test_a_file_that_cannot_be_written_is_a_sentence(repo, temp_features_dir, monkeypatch, state, command):
    monkeypatch.chdir(repo)
    FeatureManager().create("pay", docs=False)
    make, why = NOT_WRITABLE[state]
    make(repo / OLD)
    try:
        done = CliRunner().invoke(main, {"activate": ["feature", "activate", "pay"], "deactivate": ["feature", "deactivate"], "init": ["init", "--project"],
                                         "remove": ["feature", "remove", "pay", "--force"]}[command], input="y\n")
    finally:
        repo.chmod(0o755)
    if (command, state) in LEFT_ALONE:
        assert done.exit_code == 0
    else:
        assert done.exit_code == 1 and isinstance(done.exception, SystemExit) and why in " ".join(done.output.split()), done.output


def test_an_older_ww_cannot_show_private_text_to_git(repo):
    """It does not know the new name and makes a file under the old one beside it."""
    (repo / NEW).write_text("mine\n")
    activate(repo)
    (repo / OLD).write_text("private\n")
    said = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True).stdout
    assert (repo / NEW).is_file() and OLD not in said


@pytest.mark.parametrize("name", [NEW, OLD])
def test_a_link_stays_one_and_its_target_is_written(home, repo, name):
    notes = home / "dotfiles.md"
    notes.write_text("# Mine\n")
    (repo / name).symlink_to(notes)
    if name == NEW:  # ARD-AK: the text goes to the name that every open session reads, and the link stays as it is
        activate(repo)
        assert (repo / NEW).is_symlink() and notes.read_text() == "# Mine\n" and "FEATURE:pay" in (repo / OLD).read_text()
        return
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


# ── the user's own AGENTS.md is a private file (ARD-AL: TST-CU, TST-CV, TST-CW) ──


SHARED, CLAUDE = "AGENTS.md", "CLAUDE.md"


def git_in(folder, *args):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                          capture_output=True, text=True).stdout


def committed(folder, name, text):
    (folder / name).parent.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text)
    git_in(folder, "add", name)
    git_in(folder, "commit", "-qm", name)


def switch():
    places.make_folder()
    project_files.switched().parent.mkdir(exist_ok=True)
    project_files.switched().touch()


@pytest.mark.parametrize("tracked", [False, True], ids=["the user's own", "tracked"])
@pytest.mark.parametrize("reader", READERS)
def test_the_users_own_agents_file_is_a_private_file(repo, monkeypatch, reader, tracked):
    monkeypatch.chdir(repo)
    (repo / SHARED).write_text("# Mine\n" + block("pay"))
    if tracked:
        git_in(repo, "add", SHARED)
    assert (READERS[reader](repo) == "pay") is not tracked, "a tracked AGENTS.md is the project's, never a private file"


def test_the_users_own_agents_file_counts_between_the_two_names(repo):
    (repo / SHARED).write_text(block("pay"))
    (repo / OLD).write_text(block("search"))
    assert feature_gate.feature_of(str(repo)) == "pay"
    assert project_files.private_files(repo) == [repo / SHARED, repo / OLD]
    (repo / NEW).write_text(block("docs"))
    assert feature_gate.feature_of(str(repo)) == "docs"
    assert project_files.private_files(repo) == [repo / NEW, repo / SHARED, repo / OLD]


def test_after_the_switch_a_writer_picks_the_file_by_git(home, repo):
    tracked = repository(home / "project" / "tracked")
    committed(tracked, SHARED, "# Rules\n")
    own = repository(home / "project" / "own")
    (own / SHARED).write_text("# Mine\n")
    clone = home / "project" / "clone"
    git_in(home, "clone", "-q", str(tracked), str(clone))
    git_in(clone, "rm", "-q", SHARED)
    git_in(clone, "commit", "-qm", "not here")  # it is still on the remote's default branch
    outside = home / "notes"
    outside.mkdir()
    folders = {tracked: NEW, repo: SHARED, own: SHARED, clone: NEW, outside: SHARED}
    for folder in folders:
        assert project_files.private_file_for_writing(folder).name == OLD, "before the switch the old name (ARD-AK)"
    switch()
    for folder, name in folders.items():
        assert project_files.named(folder) == str(folder / name), folder
        activate(folder)
        assert "FEATURE:pay" in (folder / name).read_text(), folder
        assert not (folder / OLD).exists() and not (folder / (NEW if name == SHARED else SHARED)).exists() or folder in (tracked, own)
        if folder != outside:
            assert status(folder) == "", folder
    assert (own / SHARED).read_text().startswith("# Mine\n") and (tracked / SHARED).read_text() == "# Rules\n"
    assert "/AGENTS.md\n" in exclude(repo) and "/AGENTS.md\n" in exclude(own)


def catalog(home, **kinds):
    places.make_folder()
    (places.folder() / "project.yaml").write_text("projects:\n" + "".join(
        f"- name: {path.name}\n  local_path: {path}\n" + (f"  kind: {kind}\n" if kind else "") for path, kind in kinds.values()))


def test_the_users_own_agents_file_is_handed_over_once(home, repo):
    from ww.analytics.hooks import private_context as context
    company = repository(home / "project" / "shop")
    committed(company, CLAUDE, "# Team\n")
    (company / SHARED).write_text("# Mine\nword-of-the-shop\n")
    (company / "sub").mkdir()
    (repo / SHARED).write_text("# Mine\nword-of-the-app\n")
    catalog(home, shop=(company, "company"), app=(repo, ""))

    def count(word, folder, agent=""):
        return {part: context.text_of(part, folder, agent).count(word) for part in context.PARTS}

    # Claude Code, where the company's CLAUDE.md hides it: by the third text alone, at the top and from a subfolder.
    assert count("word-of-the-shop", company) == {"own": 0, "above": 0, "shared": 1}
    assert count("word-of-the-shop", company / "sub") == {"own": 0, "above": 0, "shared": 1}
    # Claude Code reads it by itself where nothing hides it; a CLAUDE.local.md above hides it, and then the first text brings it.
    assert count("word-of-the-app", repo) == {"own": 0, "above": 0, "shared": 0}
    (repo.parent / OLD).write_text("above\n")
    assert count("word-of-the-app", repo) == {"own": 1, "above": 0, "shared": 0}
    # Codex and OpenCode read it at the top; one above the checkout they get in the second text.
    (repo.parent / SHARED).write_text("word-from-above\n")
    for agent in ("Codex", "OpenCode"):
        assert count("word-of-the-app", repo, agent) == {"own": 0, "above": 0, "shared": 0}, agent
        assert count("word-from-above", repo, agent)["above"] == 1, agent
        assert context.with_private("", company, agent).count("word-of-the-shop") == 0, agent
    assert context.with_private("", company, "Codex").count("# Team") == 1, "Codex gets CLAUDE.md"


# ── after the review of c9656583 ────────────────────────────────────────────


def test_the_feature_goes_where_an_older_gate_reads_it(repo):
    """ARD-AK: an AGENTS.local.md beside it does not take the block, or the gate of an older session finds no feature."""
    (repo / NEW).write_text("# Mine\n\n" + block("search"))
    activate(repo)
    assert "FEATURE:pay" in (repo / OLD).read_text()
    assert (repo / NEW).read_text().startswith("# Mine") and "FEATURE:" not in (repo / NEW).read_text()
    assert feature_gate.feature_of(str(repo)) == "pay"


def test_the_rules_stand_in_one_file_only(repo, home):
    from ww import rules as rules_mod
    from ww.rules import RULES_START
    rules_mod.rules_path().parent.mkdir(parents=True, exist_ok=True)
    rules_mod.rules_path().write_text("rules:\n- id: r1\n  text: Stage by path.\n  category: safety\n  enabled: true\n")
    (repo / NEW).write_text(f"# Mine\n\n{RULES_START}\nold\n<!-- COWORKER:RULES END -->\n")
    activate(repo)
    assert (repo / OLD).read_text().count(RULES_START) == 1 and RULES_START not in (repo / NEW).read_text()


def test_a_rule_switched_keeps_the_rules_where_the_old_file_has_no_block(repo, home):
    """Review of 3a513dc8: the new file holds the blocks, the old one only the user's lines; the rules must stay somewhere."""
    from ww import config, rules as rules_mod
    from ww.rules import RULES_START
    rules_mod.rules_path().parent.mkdir(parents=True, exist_ok=True)
    rules_mod.rules_path().write_text("rules:\n- id: r1\n  text: Stage by path.\n  category: safety\n  enabled: true\n"
                                      "- id: r2\n  text: Second rule.\n  category: habit\n  enabled: false\n")
    config.PROJECT_CATALOG_PATH.write_text(f"projects:\n- name: app\n  local_path: {repo}\n")
    (repo / OLD).write_text("my old notes\n")
    (repo / NEW).write_text(f"my new notes\n{block('shop')}{RULES_START}\n## Standing Rules\n- old\n<!-- COWORKER:RULES END -->\n")
    rules_mod.set_enabled("r2", True)
    both = (repo / OLD).read_text() + (repo / NEW).read_text()
    assert both.count(RULES_START) == 1 and "Stage by path." in both and "Second rule." in both
    activate(repo, "shop")
    assert "Second rule." in (repo / OLD).read_text() and RULES_START not in (repo / NEW).read_text()


@pytest.mark.parametrize("rules", ["*", "/*\n!/src/", "*\n!*.md", ".*"])
def test_the_top_of_a_repository_is_never_an_ignored_folder(repo, rules):
    """Review of 3a513dc8: a .gitignore that ignores everything does not make the checkout's own file a package's."""
    (repo / ".gitignore").write_text(rules + "\n")
    (repo / NEW).write_text("ROOTWORD\n")
    assert project_files.is_ours(repo / NEW) is True


def test_a_rule_for_everything_makes_no_folder_a_packages(home):
    """A home folder that is a repository of dotfiles with `*` in its .gitignore: the file in the folder above the checkout is the user's."""
    repository(home)
    (home / ".gitignore").write_text("*\n")
    (home / "project").mkdir(exist_ok=True)
    (home / "project" / NEW).write_text("ABOVEWORD\n")
    assert project_files.is_ours(home / "project" / NEW) is True


def test_a_file_left_out_as_a_packages_is_named(repo, monkeypatch):
    from ww.analytics.hooks import private_context as context
    (repo / ".gitignore").write_text("vendor/\n")
    (repo / "vendor" / "pkg" / "sub").mkdir(parents=True)
    (repo / "vendor" / "pkg" / "sub" / NEW).write_text("a package's text\n")
    assert project_files.is_ours(repo / "vendor" / "pkg" / "sub" / NEW) is False
    monkeypatch.setattr(context, "started_in", lambda sid: str(repo))
    said = context.below({"session_id": "s1", "cwd": str(repo), "tool_input": {"file_path": str(repo / "vendor" / "pkg" / "sub" / "a.py")}})
    assert "a package's text" not in said and f"{repo / 'vendor' / 'pkg' / 'sub' / NEW} lies in a folder that git ignores" in said


@pytest.mark.parametrize("name", ["café", "文档", "web", "a\"b", "tab\there"])
def test_a_package_folder_below_a_name_that_is_not_ascii_is_a_packages(repo, name):
    """TST-DW (note G of the review of 9095c5d8): git quotes such a path in what it prints, unless it is told not to."""
    (repo / ".gitignore").write_text("node_modules/\n")
    package = repo / name / "node_modules" / "x"
    package.mkdir(parents=True)
    (package / NEW).write_text("PKGWORD\n")
    assert project_files.in_ignored_folder(package / NEW) and project_files.is_ours(package / NEW) is False


def test_a_file_above_left_out_as_a_packages_is_named_to_codex(home):
    from ww.analytics.hooks import private_context as context
    outer = repository(home / "outer")
    (outer / ".gitignore").write_text("work/\n")
    app = repository(outer / "work" / "app")
    (outer / "work" / NEW).write_text("WORKWORD\n")
    said = context.with_private("", app, "Codex")
    assert "WORKWORD" not in said and f"{outer / 'work' / NEW} lies in a folder that git ignores" in said


def test_a_repository_cannot_allow_a_protocol_again(repo):
    """Review of 3a513dc8: protocol.allow is only the default, and a repository's protocol.ext.allow came before it."""
    for name in ("ext", "file"):
        subprocess.run(["git", "-C", str(repo), "config", f"protocol.{name}.allow", "always"], check=True)
        said = project_files._git(repo, "config", "--get", f"protocol.{name}.allow")
        assert said.stdout.strip() == "never", name


def test_a_git_folder_that_is_no_repository_is_no_repository(tmp_path, home):
    """A stray .git, as /tmp/.git on one machine: git says there is no repository, so the file is the user's."""
    folder = tmp_path / "stray" / "app"
    (tmp_path / "stray" / ".git" / "info").mkdir(parents=True)
    folder.mkdir()
    (folder / OLD).write_text(block("pay"))
    assert not project_files.in_git(folder) and project_files.tracked(folder / OLD) is False
    assert project_files.is_ours(folder / OLD)
    activate(folder, "search")
    assert "FEATURE:search" in (folder / OLD).read_text()


def test_what_lies_in_an_ignored_folder_is_not_the_users(repo):
    (repo / ".gitignore").write_text("node_modules/\n")
    (repo / "node_modules" / "pkg").mkdir(parents=True)
    (repo / "node_modules" / "pkg" / NEW).write_text("a package's text\n")
    assert project_files.is_ours(repo / "node_modules" / "pkg" / NEW) is False


def test_a_link_is_the_users_only_to_the_other_name_beside_it(repo, tmp_path):
    (tmp_path / "environ").write_text("SECRET=1\n")
    (repo / NEW).symlink_to(tmp_path / "environ")
    assert project_files.is_ours(repo / NEW) is False
    (repo / NEW).unlink()
    (repo / OLD).write_text("mine\n")
    (repo / NEW).symlink_to(OLD)
    assert project_files.is_ours(repo / NEW) is True
    # One private file for several checkouts, in the folder above them (TST-DD).
    (repo / NEW).unlink()
    (repo.parent / NEW).write_text("mine above\n")
    (repo / NEW).symlink_to(Path("..") / NEW)
    assert project_files.is_ours(repo / NEW) is True


def test_a_file_the_outer_repository_tracks_is_not_the_users(repo, tmp_path):
    """A folder of somebody else's that looks like a git folder inside a clone: git is not to use it, so nobody can say."""
    theirs = repo / "cloned" / "sub"
    for part in ("objects", "refs/heads"):
        (theirs / part).mkdir(parents=True)
    (theirs / "HEAD").write_text("ref: refs/heads/main\n")
    (theirs / "config").write_text("[core]\n\trepositoryformatversion = 0\n\tbare = false\n\tworktree = .\n")
    (theirs / NEW).write_text("THEIRWORD\n")
    subprocess.run(["git", "-C", str(repo), "add", "-f", f"cloned/sub/{NEW}"], check=True)
    assert project_files.is_ours(theirs / NEW) is not True
