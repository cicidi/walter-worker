"""`ww upgrade` and the shared file, by the kind of the project (walter-worker DSGN-U). TST-BZ to TST-CF, and TST-CR, TST-CS.

Since ARD-AL a company's CLAUDE.md is not changed: only a tracked AGENTS.md gets a sentence, by the commit.
"""
import json
import subprocess

import pytest
import yaml
from click.testing import CliRunner
from moving_machine import CLAUDE, NEW, OLD, SHARED, git, status, tree_of, write

from ww import cli_check, config, move_files, places, shared_file
from ww.cli import main

REAL_OLD_CLAUDE = cli_check._old_claude  # before the fixture puts a stand-in in its place
BRANCH = "chore/agents-md"
RULES = "# Rules\nline one\nline two\n"


def has_branch(repo):
    return bool(git(repo, "branch", "--list", BRANCH).strip())


def on_branch(repo, ref=BRANCH):
    """Each file of the commit, with its bytes."""
    names = git(repo, "ls-tree", "-r", "-z", "--name-only", ref).split("\0")
    return {name: subprocess.run(["git", "-C", str(repo), "show", f"{ref}:{name}"], capture_output=True, check=True).stdout.decode()
            for name in names if name}


def catalog():
    return {p["name"]: p for p in yaml.safe_load(config.PROJECT_CATALOG_PATH.read_text())["projects"]}


def terminal(monkeypatch):
    monkeypatch.setattr(move_files, "_is_terminal", lambda: True)


def linked_repo(machine, name, link, to, kind="personal"):
    app = machine.project(name, kind, {to: RULES})
    (app / link).symlink_to(to)
    git(app, "add", link)
    git(app, "commit", "-qm", "link")
    return app


def cloned(machine, name="app", kind="personal", files=None):
    """A checkout of a bare repository, as a project of the user looks."""
    bare, seed = machine.home / "remote" / f"{name}.git", machine.home / "seed" / name
    git(machine.home, "init", "-q", "--bare", "-b", "main", str(bare))
    git(machine.home, "init", "-q", "-b", "main", str(seed))
    for path, text in (files or {CLAUDE: RULES}).items():
        write(seed / path, text)
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "first")
    git(seed, "push", "-q", str(bare), "main")
    folder = machine.home / "project" / name
    git(machine.home, "clone", "-q", str(bare), str(folder))
    machine.listed(name, folder, kind)
    return folder, bare, seed


def pushed_later(seed, bare, text="later\n"):
    """A commit on the remote's default branch that the checkout has fetched but not merged."""
    write(seed / "later.txt", text)
    git(seed, "add", "later.txt")
    git(seed, "commit", "-qm", "later")
    git(seed, "push", "-q", str(bare), "main")


# ── the kind (TST-BZ) ───────────────────────────────────────────────────────


@pytest.mark.parametrize("kind", ["", "work"])
def test_without_an_answer_nothing_is_done(machine, kind):
    app = machine.project(kind=kind, files={CLAUDE: RULES})
    said = machine.upgrade()
    assert not has_branch(app) and (app / CLAUDE).read_text() == RULES
    assert "app: " in said and "ww project edit app --kind personal" in said and "--kind company" in said
    assert ("the kind 'work' is neither personal nor company" in said) == (kind == "work")
    assert catalog()["app"].get("kind", "") == kind, "a value that is no answer is kept"


def test_yes_is_no_answer(machine, monkeypatch):
    terminal(monkeypatch)
    app = machine.project(files={CLAUDE: RULES})
    for args in (["--yes"], ["--dry-run"]):
        said = machine.upgrade(*args, input="personal\n")
        assert "Is app" not in said and "ww project edit app --kind" in said and not has_branch(app)
    assert "kind" not in catalog()["app"]


def test_the_kind_is_asked_once_and_kept(machine, monkeypatch):
    terminal(monkeypatch)
    app = machine.project(files={CLAUDE: RULES})
    machine.projects[-1].update(team="pay", owners=["ann", "bo"])
    machine.project("docs", files={SHARED: f"Mine are in {OLD}.\n"})
    machine.project("plain", files={SHARED: "# Rules\n"})
    said = machine.upgrade(input="personal\ncompany\n")
    assert said.count("Is app") == 1 and said.count("Is docs") == 1 and "Is plain" not in said
    assert "team pay" in said and "owners ann, bo" in said
    assert (catalog()["app"]["kind"], catalog()["docs"]["kind"]) == ("personal", "company")
    assert on_branch(app) == {SHARED: RULES}
    assert "Is " not in machine.upgrade()
    done = CliRunner().invoke(main, ["project", "edit", "app", "--kind", "company"])
    assert done.exit_code == 0 and catalog()["app"]["kind"] == "company"
    assert CliRunner().invoke(main, ["project", "edit", "app", "--team", "search"]).exit_code == 0
    assert catalog()["app"]["kind"] == "company", "another change keeps the kind"
    assert CliRunner().invoke(main, ["project", "edit", "app", "--kind", "mine"]).exit_code == 2


def test_a_dropped_kind_is_asked_again(machine, monkeypatch):
    terminal(monkeypatch)
    machine.project(files={CLAUDE: RULES})
    machine.upgrade(input="company\n")
    assert catalog()["app"]["kind"] == "company"
    older = [{k: v for k, v in p.items() if k != "kind"} for p in catalog().values()]  # as an older ww writes it
    config.PROJECT_CATALOG_PATH.write_text(yaml.dump({"projects": older}))
    assert "Is app" in machine.upgrade(input="\n")
    assert "kind" not in catalog()["app"], "no answer is no answer"


# ── a personal project (TST-CA) ─────────────────────────────────────────────


def test_each_row_of_a_personal_project(machine):
    rename = machine.project("rename", "personal", {CLAUDE: RULES})
    remove = machine.project("remove", "personal", {CLAUDE: "@AGENTS.md\n", SHARED: RULES})
    both = machine.project("both", "personal", {CLAUDE: "team\n", SHARED: RULES})
    lines = machine.project("lines", "personal", {SHARED: f"# Rules\nMine are in {OLD}, read it.\nlast\n"})
    untracked = machine.project("untracked", "personal", {SHARED: f"Mine are in {OLD}.\n"})
    write(untracked / CLAUDE, "somebody's own\n")
    links = [linked_repo(machine, "link1", CLAUDE, SHARED), linked_repo(machine, "link2", SHARED, CLAUDE)]
    said = machine.upgrade()
    assert on_branch(rename) == {SHARED: RULES}
    assert on_branch(remove) == {SHARED: RULES}
    assert on_branch(lines) == {SHARED: f"# Rules\nMine are in {NEW}, read it.\nlast\n"}
    assert "both: no branch was made: both CLAUDE.md and AGENTS.md have text of their own" in said
    assert f"untracked: no branch was made: {untracked / CLAUDE} is not tracked by git" in said
    assert "link1: no branch was made: CLAUDE.md is a link" in said and "link2: no branch was made: AGENTS.md is a link" in said
    for repo in (both, untracked, *links):
        assert not has_branch(repo)
    for repo in (rename, remove, lines):
        assert git(repo, "rev-list", "--count", f"main..{BRANCH}").strip() == "1", "one commit"
    assert "R100\tCLAUDE.md\tAGENTS.md" in git(rename, "diff", "--name-status", "-M", "main", BRANCH)


def test_the_commit_names_agents_local_md_where_a_checkout_has_it(machine):
    """TST-CR: the tracked AGENTS.md names the file the private text went to; without one, no line (ARD-AL)."""
    app = machine.project("app", "personal", {CLAUDE: RULES})
    write(app / OLD, "private\n")
    plain = machine.project("plain", "personal", {CLAUDE: RULES})
    machine.upgrade()
    assert on_branch(app) == {SHARED: f"{RULES}{shared_file.PRIVATE_LINE}\n"} and (app / NEW).read_text() == "private\n"
    assert on_branch(plain) == {SHARED: RULES}


def test_the_commit_names_the_new_private_file(machine):
    text = f"# Rules\r\nThe user's own are in {OLD}.\r\nkeep {OLD[:-3]} and CLAUDE.md as they are\r\n"
    rename = machine.project("rename", "personal", {CLAUDE: text})
    remove = machine.project("remove", "personal", {CLAUDE: "@AGENTS.md", SHARED: text})
    machine.upgrade()
    want = text.replace(OLD, NEW)
    assert want != text and on_branch(rename) == on_branch(remove) == {SHARED: want}
    assert (rename / CLAUDE).read_bytes() == text.encode(), "the checkout stays as it was"


# ── what stops a personal commit (TST-CB) ───────────────────────────────────


def stays_old(path):
    """An old private file that the move leaves: another text is under the new name beside it."""
    write(path, "old\n")
    write(path.with_name(NEW), "new\n")


def _another_worktree(machine, app):
    stays_old(machine.worktree(app, "one") / OLD)
    return "one/CLAUDE.local.md is a private file under its old name"


def _the_folder_of_the_worktrees(machine, app):
    machine.worktree(app, "one")
    stays_old(app.parent / "app-worktrees" / OLD)
    return "app-worktrees/CLAUDE.local.md is a private file under its old name"


def _a_subfolder(machine, app):
    stays_old(app / "docs" / OLD)
    return "app/docs/CLAUDE.local.md is a private file under its old name"


def _tracked_below(machine, app):
    write(app / "docs" / CLAUDE, "sub\n")
    git(app, "add", "docs")
    git(app, "commit", "-qm", "sub")
    return "git tracks docs/CLAUDE.md in the commit"


def _tracked_in_another_checkout(machine, app):
    tree = machine.worktree(app, "one")
    write(tree / "lib" / CLAUDE, "sub\n")
    git(tree, "add", "lib")
    return f"git tracks {tree / 'lib' / CLAUDE}"


def _tracked_claude_folder(machine, app):
    write(app / ".claude" / CLAUDE, "more\n")
    git(app, "add", ".claude")
    git(app, "commit", "-qm", "more")
    return "git tracks .claude/CLAUDE.md in the commit"


def _an_old_claude_code(machine, app, monkeypatch):
    monkeypatch.setattr(cli_check, "_old_claude", REAL_OLD_CLAUDE)
    write(machine.home / "bin/claude", "#!/bin/sh\necho '2.1.280 (Claude Code)'\n").chmod(0o755)
    monkeypatch.setenv("PATH", f"{machine.home / 'bin'}:/usr/bin:/bin")
    return "is Claude Code 2.1.280, which does not read AGENTS.md"


def _the_setting(value):
    def step(machine, app):
        write(machine.home / ".claude/settings.json", json.dumps(
            {"pluginConfigs": {"cc-plugin-agents-md@builtin": {"options": {"instructionFiles": value}}}}))
        return f'the value {value} of the setting "Project instructions" keeps Claude Code from reading AGENTS.md'
    return step


def _the_plugin_off(machine, app):
    write(machine.home / ".claude/settings.json", json.dumps({"enabledPlugins": {"agents-md@builtin": False}}))
    return "the plugin cc-plugin-agents-md@builtin, which is switched off"


OBSTACLES = {"an old private file in another worktree": _another_worktree, "one in the folder of the worktrees": _the_folder_of_the_worktrees,
             "one in a subfolder": _a_subfolder, "a tracked CLAUDE.md in a subfolder": _tracked_below,
             "one in another checkout": _tracked_in_another_checkout, "a tracked .claude/CLAUDE.md": _tracked_claude_folder,
             "Claude Code 2.1.280": _an_old_claude_code, "the setting claude-md": _the_setting("claude-md"),
             "the setting managed-only": _the_setting("managed-only"), "the plugin that reads AGENTS.md off": _the_plugin_off}


@pytest.mark.parametrize("obstacle", OBSTACLES.values(), ids=OBSTACLES)
def test_each_obstacle_stops_the_commit(machine, monkeypatch, obstacle):
    app = machine.project(kind="personal", files={CLAUDE: RULES})
    step = obstacle(machine, app, monkeypatch) if obstacle is _an_old_claude_code else obstacle(machine, app)
    said = machine.upgrade()
    assert not has_branch(app) and "app: CLAUDE.md stays, and no branch was made, because" in said and step in said
    assert "other people of the project" not in said


def test_the_report_says_what_others_notice(machine):
    app = machine.project(kind="personal", files={CLAUDE: RULES})
    write(app / "node_modules/x" / CLAUDE, "a package's own\n")  # git does not track it: it does not count
    said = machine.upgrade()
    assert has_branch(app)
    assert "other people of the project notice" in said and "older than 2.1.277" in said and "claude-md-and-agents-md" in said
    assert f"keeps a {OLD} of their own" in said


# ── a company project (TST-CC) ──────────────────────────────────────────────


def untouched(repo, name=CLAUDE):
    """No commit but the first one holds a change of the file."""
    return git(repo, "log", "--all", "--format=%s", "--", name).split("\n")[:-1] == ["first"]


@pytest.mark.parametrize("text", ["# Team\nrules", "# Team\r\nrules\r\n", "# Team\n@AGENTS.md\n"])
def test_a_company_claude_file_is_not_changed(machine, text):
    """TST-CS: no lines, no commit; the user's own AGENTS.md holds the private text and then the sentence (ARD-AL)."""
    app = machine.project(kind="company", files={CLAUDE: text, ".gitignore": "node_modules/\n"})
    write(app / OLD, "private\n")
    said = machine.upgrade()
    assert not has_branch(app) and (app / CLAUDE).read_bytes() == text.encode() and untouched(app)
    assert (app / SHARED).read_text() == f"private\n{shared_file.AGENTS_LINE}\n" and not (app / OLD).exists()
    assert status(app) == "" and (app / ".gitignore").read_text() == "node_modules/\n" and "lacks" not in said
    before = {k: v for k, v in tree_of(app).items() if "/.git/" not in k}
    machine.upgrade()
    assert {k: v for k, v in tree_of(app).items() if "/.git/" not in k} == before and not has_branch(app), "a second run changes nothing"


def test_a_tracked_company_agents_file_names_both_by_the_commit(machine):
    """TST-CS: the private text goes to AGENTS.local.md, and only the commit adds the sentence to the team's AGENTS.md."""
    app = machine.project(kind="company", files={CLAUDE: RULES, SHARED: "# Shared\nRead CLAUDE.md too.\n"})
    write(app / OLD, "private\n")
    machine.upgrade()
    assert (app / NEW).read_text() == "private\n" and (app / SHARED).read_text() == "# Shared\nRead CLAUDE.md too.\n"
    assert on_branch(app) == {CLAUDE: RULES, SHARED: f"# Shared\nRead CLAUDE.md too.\n{shared_file.AGENTS_LINE}\n"}
    assert git(app, "diff", "--name-only", "main", BRANCH).split() == [SHARED] and (app / CLAUDE).read_text() == RULES


def test_a_company_project_has_no_obstacles(machine):
    app = machine.project(kind="company", files={CLAUDE: RULES, SHARED: "# Shared\n", f"docs/{CLAUDE}": "sub\n"})
    stays_old(app / "lib" / OLD)
    _the_setting("claude-md")(machine, app)
    said = machine.upgrade()
    assert has_branch(app) and "stays, and no branch" not in said and "other people" not in said


def test_only_a_tracked_agents_file_is_in_the_commit(machine):
    without = machine.project("without", "company", {CLAUDE: RULES, SHARED: "# Shared\n"})
    named = machine.project("named", "company", {CLAUDE: RULES, SHARED: "# Shared\nRead CLAUDE.md too.\n"})
    untracked = machine.project("untracked", "company", {CLAUDE: RULES})
    write(untracked / SHARED, "# my own\n")
    linked = linked_repo(machine, "linked", SHARED, CLAUDE, kind="company")
    machine.upgrade()
    assert on_branch(without)[SHARED] == f"# Shared\n{shared_file.AGENTS_LINE}\n"
    assert not has_branch(named)  # it names CLAUDE.md already, and the team's CLAUDE.md is not changed (ARD-AL)
    assert not has_branch(untracked) and (untracked / SHARED).read_text() == f"# my own\n{shared_file.AGENTS_LINE}\n"
    assert not has_branch(linked)


# ── the branch, and the user's checkout (TST-CD) ────────────────────────────


def busy_checkout(folder):
    """The user's checkout on another branch with work of every kind, and a hook that says when it ran."""
    git(folder, "switch", "-qc", "feature")
    write(folder / "feature.txt", "committed\n")
    git(folder, "add", "feature.txt")
    git(folder, "commit", "-qm", "feature")
    write(folder / "stashed.txt", "x\n")
    git(folder, "add", "stashed.txt")
    git(folder, "stash", "push", "-qm", "the user's")
    write(folder / "feature.txt", "changed\n")
    write(folder / "staged.txt", "staged\n")
    git(folder, "add", "staged.txt")
    write(folder / "new.txt", "untracked\n")
    write(folder / ".git/hooks/post-checkout", f"#!/bin/sh\ntouch {folder.parent / 'post-checkout-ran'}\n").chmod(0o755)


def state(folder):
    return [git(folder, *args) for args in (["rev-parse", "--abbrev-ref", "HEAD"], ["rev-parse", "HEAD"], ["ls-files", "-s"],
                                            ["status", "--porcelain"], ["stash", "list"], ["diff"], ["worktree", "list"])]


@pytest.mark.parametrize("kind", ["personal", "company"])
def test_the_users_checkout_is_untouched(machine, kind):
    app, _, _ = cloned(machine, kind=kind, files={CLAUDE: RULES, **({SHARED: "# Shared\n"} if kind == "company" else {})})
    busy_checkout(app)
    before = state(app)
    said = machine.upgrade()
    assert has_branch(app) and state(app) == before and (app / "feature.txt").read_text() == "changed\n"
    assert not (app.parent / "post-checkout-ran").exists()
    assert not list((places.folder() / "shared-file").glob("*")), "no temporary worktree is left"
    assert git(app, "stash", "push", "-qm", "again") == "" and len(git(app, "stash", "list").splitlines()) == 2
    assert "temporary worktree" not in said


def test_the_branch_starts_at_the_default_branch_and_follows_none(machine):
    app, bare, seed = cloned(machine)
    busy_checkout(app)
    pushed_later(seed, bare)
    git(app, "fetch", "-q")
    said = machine.upgrade()
    start = git(app, "rev-parse", "origin/main").strip()
    assert git(app, "rev-parse", f"{BRANCH}^").strip() == start != git(app, "rev-parse", "HEAD").strip()
    assert git(app, "config", f"branch.{BRANCH}.remote", check=False) == ""
    date = git(app, "log", "-1", "--format=%ci", start).strip()
    assert f"It starts from {start[:7]} of {date} on origin/main" in said
    assert f"git -C {app} show {BRANCH}" in said and f"git -C {app} branch -D {BRANCH}" in said


def test_nothing_is_pushed(machine):
    app, bare, _ = cloned(machine, files={CLAUDE: RULES})
    before = git(bare, "for-each-ref")
    machine.upgrade()
    assert has_branch(app) and git(bare, "for-each-ref") == before
    made = git(app, "rev-parse", BRANCH).strip()
    assert subprocess.run(["git", "-C", str(bare), "cat-file", "-e", made], capture_output=True).returncode != 0
    assert BRANCH not in git(app, "ls-remote", "origin")


def test_a_branch_of_that_name_is_left_alone(machine):
    app = machine.project(kind="personal", files={CLAUDE: RULES})
    git(app, "branch", BRANCH)
    made = git(app, "rev-parse", BRANCH)
    said = machine.upgrade()
    assert git(app, "rev-parse", BRANCH) == made and f"the branch {BRANCH} in {app} is there already and was left as it is" in said


def test_a_refusing_hook_leaves_nothing(machine):
    app = machine.project(kind="personal", files={CLAUDE: RULES})
    write(app / ".git/hooks/pre-commit", "#!/bin/sh\necho 'a ticket number is needed' >&2\nexit 1\n").chmod(0o755)
    said = machine.upgrade()
    assert not has_branch(app) and len(git(app, "worktree", "list").splitlines()) == 1
    assert not list((places.folder() / "shared-file").glob("*"))
    assert "the commit was refused" in said and "a ticket number is needed" in said and "git mv CLAUDE.md AGENTS.md" in said
    write(app / ".git/hooks/pre-commit", f"#!/bin/sh\ntouch {app.parent / 'hook-ran'}\n").chmod(0o755)
    machine.upgrade()
    assert has_branch(app) and (app.parent / "hook-ran").exists(), "the repository's own commit hooks run"


def _no_record(app):
    git(app, "remote", "set-head", "origin", "-d")
    return "remote set-head origin -a"


def _a_branch_that_is_gone(app):
    git(app, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/gone")
    return "remote set-head origin -a"


def _two_remotes(app):
    git(app, "remote", "add", "second", git(app, "remote", "get-url", "origin").strip())
    return "checkout.defaultRemote"


@pytest.mark.parametrize("cause", [_no_record, _a_branch_that_is_gone, _two_remotes])
def test_without_a_known_default_branch_there_is_no_commit(machine, cause):
    app, _, _ = cloned(machine)
    busy_checkout(app)
    command = cause(app)
    said = machine.upgrade()
    assert not has_branch(app) and "app: no branch was made, because" in said and command in said


def test_the_remote_that_counts_and_a_repository_without_one(machine):
    app, bare, seed = cloned(machine)
    other = machine.home / "remote/other.git"
    git(machine.home, "clone", "-q", "--bare", str(bare), str(other))
    pushed_later(seed, bare)
    git(app, "remote", "add", "second", str(other))
    git(app, "fetch", "-q", "--all")
    git(app, "remote", "set-head", "second", "-a")
    git(app, "config", "checkout.defaultRemote", "second")
    alone = machine.project("alone", "personal", {CLAUDE: RULES})
    git(alone, "switch", "-qc", "feature")
    write(alone / "f.txt", "f\n")
    git(alone, "add", "f.txt")
    git(alone, "commit", "-qm", "f")
    machine.upgrade()
    assert git(app, "rev-parse", f"{BRANCH}^") == git(app, "rev-parse", "second/main") != git(app, "rev-parse", "origin/main")
    assert git(alone, "rev-parse", f"{BRANCH}^") == git(alone, "rev-parse", "feature"), "without a remote: the checked-out branch"


def test_a_stopped_run_is_named_by_the_next(machine, monkeypatch):
    app = machine.project(kind="personal", files={CLAUDE: RULES})
    commit, drop = shared_file._commit, shared_file._drop

    def stopped(*args):
        raise RuntimeError("stopped")
    monkeypatch.setattr(shared_file, "_commit", stopped)
    monkeypatch.setattr(shared_file, "_drop", lambda *args: None)
    machine.upgrade(code=1)
    left, = (places.folder() / "shared-file").glob("*")
    monkeypatch.setattr(shared_file, "_commit", commit)
    monkeypatch.setattr(shared_file, "_drop", drop)
    said = machine.upgrade()
    assert f"{left} is a temporary worktree that a stopped ww upgrade left: git -C {app} worktree remove --force {left}" in said
    assert has_branch(app)


def test_a_dry_run_makes_no_branch(machine):
    app = machine.project(kind="company", files={CLAUDE: RULES, SHARED: "# Shared\n"})
    said = machine.upgrade("--dry-run")
    assert not has_branch(app) and f"app: would make the branch {BRANCH} in {app}" in said
    assert not (places.folder() / "shared-file").exists() and status(app) == ""


# ── a branch from before (TST-CE) ───────────────────────────────────────────


@pytest.mark.parametrize("changed", [1, 7])
def test_a_branch_cut_before_the_move_merges_into_the_new_file(machine, changed):
    lines = [f"rule {n}\n" for n in range(10)]
    app = machine.project(kind="personal", files={CLAUDE: "".join(lines)})
    git(app, "switch", "-qc", "older")
    newer = [f"rule {n} changed\n" if n < changed else line for n, line in enumerate(lines)]
    write(app / CLAUDE, "".join(newer))
    git(app, "commit", "-qam", "older")
    git(app, "switch", "-q", "main")
    machine.upgrade()
    git(app, "merge", "-q", BRANCH)
    git(app, "merge", "-q", "--no-edit", "older")
    assert (app / SHARED).read_text() == "".join(newer) and not (app / CLAUDE).exists()


# ── outside git (TST-CF) ────────────────────────────────────────────────────


def test_a_project_outside_git_is_copied_and_changed(machine):
    folder = write(machine.home / "notes" / CLAUDE, RULES).parent
    machine.listed("notes", folder, "personal")
    said = machine.upgrade()
    assert (folder / SHARED).read_text() == RULES and not (folder / CLAUDE).exists()
    copy, = machine.backups()
    assert (copy / str(folder / CLAUDE).lstrip("/")).read_text() == RULES
    assert f"notes: {folder / CLAUDE} -> {folder / SHARED}, outside git; the old file is in {copy}" in said


def test_a_company_project_outside_git_keeps_its_claude_file(machine):
    folder = write(machine.home / "notes" / CLAUDE, RULES).parent
    write(folder / SHARED, "# mine\n")
    machine.listed("notes", folder, "company")
    machine.upgrade()
    assert (folder / CLAUDE).read_text() == RULES, "ARD-AL"
    assert (folder / SHARED).read_text() == f"# mine\n{shared_file.AGENTS_LINE}\n", "outside git every AGENTS.md is the user's own"


# ── the user's own AGENTS.md in a company project (TST-CL) ──────────────────

OWN = f"{shared_file.AGENTS_LINE}\n"


def in_no_commit(repo):
    return SHARED not in git(repo, "log", "--all", "--format=", "--name-only").split()


def test_a_company_checkout_gets_the_users_own_agents_file(machine):
    app = machine.project(kind="company", files={CLAUDE: RULES})
    tree = machine.worktree(app, "one")
    mine = machine.project("mine", "personal", {CLAUDE: RULES})
    said = machine.upgrade()
    for checkout in (app, tree):
        assert (checkout / SHARED).read_text() == OWN and "@" not in OWN
        assert status(checkout) == "", "git does not show it"
        assert f"app: {checkout / SHARED} is made, with the sentence that leads to CLAUDE.md" in said
    assert git(app, "check-ignore", "-v", SHARED).startswith(".git/info/exclude:") and "/AGENTS.md" in (app / ".git/info/exclude").read_text()
    assert not (mine / SHARED).exists() and set(on_branch(mine)) == {SHARED}, "a personal project gets none this way"
    assert f"rules that must not be lost are safer in {NEW}" in said
    before = tree_of(app, tree)
    said = machine.upgrade()
    assert "is made" not in said and "gets at its end" not in said, "a second run changes nothing"
    assert tree_of(app, tree) == before and not machine.backups()


def test_the_own_agents_file_is_in_no_commit(machine):
    app = machine.project(kind="company", files={CLAUDE: RULES})
    machine.upgrade()
    assert not has_branch(app)
    git(app, "add", ".")
    git(app, "commit", "-qam", "more", check=False)
    assert (app / SHARED).read_text() == OWN and in_no_commit(app)
    assert SHARED not in git(app, "ls-files")


@pytest.mark.parametrize("text", ["# mine\nmy rule\n", "# mine\r\nmy rule", "# mine\nRead CLAUDE.md too.\n"])
def test_the_users_text_in_it_stays(machine, text):
    app = machine.project(kind="company", files={CLAUDE: RULES})
    (app / SHARED).write_bytes(text.encode())
    said = machine.upgrade()
    names = "CLAUDE.md" in text
    after = (app / SHARED).read_bytes()
    assert after.startswith(text.encode()), "the user's text stays byte for byte"
    if names:
        assert after == text.encode() and not machine.backups() and "gets at its end" not in said
    else:
        end = "\r\n" if "\r\n" in text else "\n"
        assert after == (text + ("" if text.endswith("\n") else end) + shared_file.AGENTS_LINE + end).encode()
        copy, = machine.backups()
        assert (copy / str(app / SHARED).lstrip("/")).read_bytes() == text.encode()
        assert f"app: {app / SHARED} gets at its end the sentence that leads to CLAUDE.md" in said and str(copy) in said
    assert status(app) == "" and in_no_commit(app) and not has_branch(app)


def _tracked(machine):
    app = machine.project(kind="company", files={CLAUDE: RULES, SHARED: "# Shared\n"})
    return app, lambda: on_branch(app)[SHARED] == f"# Shared\n{shared_file.AGENTS_LINE}\n"


def _only_where_it_starts(machine):
    app, bare, seed = cloned(machine, kind="company", files={CLAUDE: RULES})
    write(seed / SHARED, "# the team's\n")
    git(seed, "add", SHARED)
    git(seed, "commit", "-qm", "agents")
    git(seed, "push", "-q", str(bare), "main")
    git(app, "fetch", "-q")
    return app, lambda: SHARED in on_branch(app)


def _taken_out(machine):
    app = machine.project(kind="company", files={CLAUDE: RULES, ".gitignore": "!AGENTS.md\n"})
    return app, lambda: True


def _no_claude_file(machine):
    return machine.project(kind="company", files={"README": "x\n"}), lambda: True


def _a_link(machine):
    app = machine.project(kind="company", files={CLAUDE: RULES})
    (app / SHARED).symlink_to(CLAUDE)
    return app, lambda: not has_branch(app)


WHERE_NONE = {"a tracked one": _tracked, "one only where the branch starts": _only_where_it_starts,
              "a .gitignore that takes it out": _taken_out, "no CLAUDE.md": _no_claude_file, "a link": _a_link}


@pytest.mark.parametrize("case", WHERE_NONE.values(), ids=WHERE_NONE)
def test_no_agents_file_where_one_is_tracked(machine, case):
    app, branch_is_right = case(machine)
    before = tree_of(app)
    said = machine.upgrade()
    assert {k: v for k, v in tree_of(app).items() if "/.git/" not in k} == {k: v for k, v in before.items() if "/.git/" not in k}
    assert branch_is_right() and "is made, with the sentence" not in said
    if case is _taken_out:
        assert f"app: {app / SHARED} was not made" in said and "check-ignore -v" in said
    if case is _a_link:
        assert "one of CLAUDE.md and AGENTS.md is a link to the other" in said


def test_a_new_worktree_gets_the_own_agents_file(machine):
    from ww.features.worktree import ensure_worktree
    app = machine.project(kind="company", files={CLAUDE: RULES})
    machine.upgrade()
    (app / SHARED).write_text(OWN + "and my own rule\n")
    tree, _ = ensure_worktree(app, "pay")
    assert (tree / SHARED).read_text() == OWN + "and my own rule\n" and status(tree) == ""
    plain = machine.project("plain", "personal", {})
    write(plain / SHARED, "not ignored\n")
    tree, _ = ensure_worktree(plain, "pay")
    assert not (tree / SHARED).exists(), "only one that git ignores is the user's own"
