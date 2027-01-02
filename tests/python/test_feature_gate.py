"""The gate that refuses an edit in a checkout with no feature (SDD ARD-DB), run as the hook runs it.

It acts only in catalog projects and their worktrees (install-and-uninstall DSGN-L): the box puts
the repo in the catalog, and the tests of other folders leave theirs out.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ww import places

GATE = Path(__file__).resolve().parents[2] / "src/ww/analytics/hooks/feature_gate.py"
BLOCK = "<!-- FEATURE:{0} START -->\n## Active Feature: {0}\n<!-- FEATURE:{0} END -->\n"


@pytest.fixture
def box(tmp_path):
    home = tmp_path / "home"
    repo = home / "project" / "app"
    repo.mkdir(parents=True)
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    (home / ".ww").mkdir()
    (home / ".ww/.walter-worker").touch()
    (home / ".ww/project.yaml").write_text(f"projects:\n- name: app\n  local_path: {repo}\n")
    tools = tmp_path / "bin"
    tools.mkdir()
    # `feature activate F -p DIR` writes the block; `handoff show` prints a line.
    (tools / "ww").write_text(
        '#!/usr/bin/env bash\n'
        'if [[ "$1 $2" == "feature activate" ]]; then\n'
        '  printf "<!-- FEATURE:%s START -->\\n<!-- FEATURE:%s END -->\\n" "$3" "$3" > "$5/CLAUDE.local.md"\n'
        'else echo "HANDOFF $3"; fi\n')
    (tools / "ww").chmod(0o755)

    class Box:
        pass

    b = Box()
    b.home, b.repo, b.tmp = home, repo, tmp_path

    def call(tool, session="s1", cwd=None, env=None, **more):
        args = {k: more.pop(k) for k in ("file_path", "command", "notebook_path") if k in more}
        payload = {"session_id": session, "cwd": str(cwd or home), "tool_name": tool,
                   "tool_input": {k: str(v) for k, v in args.items()}, "transcript_path": "/t.jsonl", **more}
        r = subprocess.run([sys.executable, str(GATE)], input=json.dumps(payload), capture_output=True, text=True,
                           env={"HOME": str(home), "PATH": f"{tools}:{os.environ['PATH']}", **(env or {})})
        assert r.returncode == 0 and not r.stderr
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout else {}

    b.call = call
    b.log = lambda s="s1": [json.loads(x) for x in
                            (home / f".ww/analytics/sessions/{s}/edits.jsonl").read_text().splitlines()]
    return b


def denied(reply):
    return reply.get("permissionDecision") == "deny"


def test_an_edit_without_a_feature_is_refused_and_the_same_edit_passes_after(box):
    edit = dict(file_path=box.repo / "new" / "a.py")
    reply = box.call("Write", **edit)
    assert denied(reply)
    assert f"ww feature activate <name> -p {box.repo}" in reply["permissionDecisionReason"]
    (box.repo / "CLAUDE.local.md").write_text(BLOCK.format("pay"))
    reply = box.call("Write", **edit)
    assert not denied(reply) and "belongs to the feature pay" in reply["additionalContext"]
    # The start folder had no feature, so the handoff comes with the first edit.
    assert "HANDOFF pay" in reply["additionalContext"]
    assert box.call("Write", **edit) == {}, "the note comes once for a checkout"
    assert [r["feature"] for r in box.log()] == ["pay", "pay"]


@pytest.mark.parametrize("text", ["", "# notes\n", BLOCK.format("a") + BLOCK.format("b")])
def test_only_exactly_one_block_counts(box, text):
    (box.repo / "CLAUDE.local.md").write_text(text)
    assert denied(box.call("Edit", file_path=box.repo / "a.py"))


PATCH = "*** Begin Patch\n{0}\n*** End Patch"


@pytest.mark.parametrize("change", ["*** Add File: a.py\n+x", "*** Update File: a.py\n@@\n-x\n+y", "*** Delete File: a.py",
                                    "*** Update File: /tmp/a.py\n*** Move to: {repo}/a.py\n@@\n-x\n+y",
                                    "*** Add File: /tmp/a.py\n+x\n*** Add File: a.py\n+x"])
def test_an_edit_in_codex_is_checked(box, change):
    patch = PATCH.format(change.replace("{repo}", str(box.repo)))
    calls = [("apply_patch", box.repo, patch), ("Bash", box.repo, f"apply_patch <<'EOF'\n{patch}\nEOF"),
             ("Bash", box.home, f"cd {box.repo} && apply_patch <<'EOF'\n{patch}\nEOF")]
    for tool, cwd, command in calls:
        assert denied(box.call(tool, cwd=cwd, command=command, turn_id="t1")), command
    (box.repo / "CLAUDE.local.md").write_text(BLOCK.format("pay"))
    for tool, cwd, command in calls:
        assert not denied(box.call(tool, cwd=cwd, command=command, turn_id="t1")), command
    assert {r["path"] for r in box.log()} == {str(box.repo / "a.py")}


@pytest.mark.parametrize("space", ["", "\t", " \t ", "\u00a0"])
def test_a_patch_without_a_plain_space_before_the_name(box, space):
    """OpenCode takes it."""
    assert denied(box.call("apply_patch", agent="opencode", cwd=box.home, command=f"*** Begin Patch\n*** Add File:{space}{box.repo}/a.py\n+x\n*** End Patch"))


def test_what_codex_may_change_without_a_feature(box):
    text = PATCH.format("*** Add File: CLAUDE.local.md\n+*** Add File: a.py")
    assert box.call("apply_patch", cwd=box.repo, command=text, turn_id="t1") == {}
    assert box.call("Bash", cwd=box.repo, command=f"cat <<'EOF'\n{PATCH.format('*** Add File: a.py')}\nEOF", turn_id="t1") == {}, "only shown"


def test_what_is_let_through(box):
    assert box.call("Write", file_path=box.repo / "CLAUDE.local.md") == {}
    assert box.call("Write", file_path="/tmp/x.py") == {}
    assert box.call("Edit", file_path=box.home / ".claude/CLAUDE.md") == {}
    assert box.call("Edit", file_path=box.home / "notes/a.md") == {}, "no repo and not in the catalog"
    assert box.call("Read", file_path=box.repo / "a.py") == {}
    assert box.call("Bash", command="git log --grep commit", cwd=box.repo) == {}
    assert box.call("Edit", file_path=box.repo / "a.py", env={"WW_FEATURE_GATE": "off"}) == {}


@pytest.mark.parametrize("command", [
    "git commit -m x", "cd {repo} && git add a && git commit -m x", "git -C {repo} commit -m x",
    'git -C "{repo}" -c user.name=x commit', "cd {repo}; npm test && git commit -am x"])
def test_a_commit_is_checked_where_it_runs(box, command):
    cwd = box.repo if "{repo}" not in command else box.home
    assert denied(box.call("Bash", command=command.format(repo=box.repo), cwd=cwd))


def test_a_catalog_project_that_is_no_repo_is_checked(box):
    photos = box.home / "project" / "photos"
    photos.mkdir()
    with open(box.home / ".ww/project.yaml", "a") as f:
        f.write(f"- name: photos\n  local_path: {photos}\n")
    assert denied(box.call("Write", file_path=photos / "sub/a.md"))


def test_a_new_worktree_takes_the_feature_the_session_used_in_that_repo(box):
    tree = box.home / "project" / "app-fix"
    subprocess.run(["git", "-C", str(box.repo), "worktree", "add", "-q", str(tree)], check=True)
    assert denied(box.call("Edit", file_path=tree / "a.py")), "nothing known yet: ask"
    (box.repo / "CLAUDE.local.md").write_text(BLOCK.format("pay"))
    box.call("Edit", file_path=box.repo / "a.py")
    reply = box.call("Edit", file_path=tree / "a.py")
    assert "the hook filled in" in reply["additionalContext"] and "pay" in reply["additionalContext"]
    assert "FEATURE:pay" in (tree / "CLAUDE.local.md").read_text()
    (tree / "CLAUDE.local.md").unlink()
    assert denied(box.call("Edit", session="other", file_path=tree / "a.py")), "another session knows nothing"


def test_a_repo_outside_the_catalog_is_left_alone(box):
    other = box.home / "project" / "theirs"
    other.mkdir()
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    assert box.call("Write", file_path=other / "a.py") == {}
    assert box.call("Bash", command="git commit -m x", cwd=other) == {}
    assert not (box.home / ".ww/analytics/sessions/s1/edits.jsonl").exists(), "nothing is logged"
    assert not (other / "CLAUDE.local.md").exists()


def test_a_repo_in_the_catalog_without_a_feature_is_refused(box):
    assert denied(box.call("Write", file_path=box.repo / "a.py"))


def test_a_worktree_outside_the_catalog_counts_as_its_repo(box):
    tree = box.home / "work" / "elsewhere"
    subprocess.run(["git", "-C", str(box.repo), "worktree", "add", "-q", str(tree)], check=True)
    assert denied(box.call("Edit", file_path=tree / "a.py"))


@pytest.mark.parametrize("line", ["sdd_scope: all\n", "sdd_scope: 'all'  # every repo\n"])
def test_sdd_scope_all_steers_every_checkout(box, line):
    other = box.home / "project" / "theirs"
    other.mkdir()
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    (box.home / ".ww/coworker.yaml").write_text("options:\n  cloud_llm: off\n" + line)
    assert denied(box.call("Write", file_path=other / "a.py"))


def test_sdd_scope_other_values_keep_the_catalog(box):
    other = box.home / "project" / "theirs"
    other.mkdir()
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    (box.home / ".ww/coworker.yaml").write_text("sdd_scope: catalog\n")
    assert box.call("Write", file_path=other / "a.py") == {}


def test_no_catalog_means_no_refusal(box):
    (box.home / ".ww/project.yaml").unlink()
    assert box.call("Edit", file_path=box.repo / "a.py") == {}


def test_a_subagent_is_told_to_report_not_to_ask(box):
    reply = box.call("Edit", file_path=box.repo / "a.py", agent_id="a1")
    assert denied(reply) and "You are a subagent" in reply["permissionDecisionReason"]


def test_a_broken_payload_lets_the_call_through(box):
    r = subprocess.run([sys.executable, str(GATE)], input="{", capture_output=True, text=True)
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")


# ── the user's settings (ww/settings.py, PRD 2026-12-23 P1-8) ─────────


def settings(folder, **hooks):
    (folder / ".ww").mkdir(exist_ok=True)
    (folder / ".ww/walter-worker.json").write_text(json.dumps({"hooks": hooks}))


def test_the_gate_can_be_switched_off_for_the_machine(box):
    settings(box.home, feature_gate=False)
    assert box.call("Write", file_path=box.repo / "a.py") == {}
    assert denied(box.call("Write", file_path=box.repo / "a.py", env={"WW_FEATURE_GATE": "on"})), \
        "the variable is asked first"


def test_a_catalog_project_can_switch_the_gate_off_for_itself(box):
    """A notes folder in the catalog: its memory and records are wanted, a feature for every edit is not."""
    notes = box.home / "project" / "notes"
    notes.mkdir()
    with open(box.home / ".ww/project.yaml", "a") as f:
        f.write(f"- name: notes\n  local_path: {notes}\n")
    assert denied(box.call("Write", file_path=notes / "today.md"))
    settings(notes, feature_gate=False)
    assert box.call("Write", file_path=notes / "today.md") == {}
    assert denied(box.call("Write", file_path=box.repo / "a.py")), "the other projects keep the gate"


def test_a_projects_own_file_can_also_keep_the_gate_when_the_machine_has_it_off(box):
    settings(box.home, feature_gate=False)
    settings(box.repo, feature_gate=True)
    assert denied(box.call("Write", file_path=box.repo / "a.py"))


def test_a_projects_new_folder_is_asked_before_its_old_one(box):
    old = box.repo / places.OLD_FOLDER
    old.mkdir()
    (old / "walter-worker.json").write_text(json.dumps({"hooks": {"feature_gate": False}}))
    assert box.call("Write", file_path=box.repo / "a.py") == {}, "a project with only the old folder goes on"
    settings(box.repo, feature_gate=True)
    assert denied(box.call("Write", file_path=box.repo / "a.py"))


def test_only_the_projects_top_folder_is_asked(box):
    settings(box.repo.parent, feature_gate=False)
    (box.repo / "src").mkdir()
    settings(box.repo / "src", feature_gate=False)
    assert denied(box.call("Write", file_path=box.repo / "src/a.py"))


def test_our_folder_needs_no_feature_under_either_name(box):
    """The home folder is a checkout of a catalog project, as with dotfiles kept in git."""
    subprocess.run(["git", "init", "-q", str(box.home)], check=True)
    (box.home / ".ww/project.yaml").write_text(f"projects:\n- name: all\n  local_path: {box.home / 'project'}\n")
    (box.home / ".ww/coworker.yaml").write_text("sdd_scope: all\n")
    assert denied(box.call("Write", file_path=box.home / "notes.md"))
    for name in places.FOLDERS:
        assert box.call("Write", file_path=box.home / name / "rules.yaml") == {}


def test_the_gate_runs_with_a_build_that_has_no_places(box):
    """A resumed session does not build: the new hook then runs with the package of an earlier version."""
    older = box.tmp / "older/coworker"
    older.mkdir(parents=True)
    (older / "__init__.py").touch()
    assert denied(box.call("Edit", file_path=box.repo / "a.py", env={"PYTHONPATH": str(older.parent)}))


def test_folders_named_in_the_skip_list_need_no_feature(box):
    (box.repo / "scratch").mkdir()
    settings(box.home, feature_gate_skip=[str(box.repo / "scratch"), "~/project/elsewhere"])
    assert box.call("Write", file_path=box.repo / "scratch/try.py") == {}
    assert denied(box.call("Write", file_path=box.repo / "a.py"))


def test_the_skip_list_counts_when_the_gate_is_said_to_be_on(box):
    (box.repo / "scratch").mkdir()
    settings(box.home, feature_gate=True, feature_gate_skip=[str(box.repo / "scratch")])
    assert box.call("Write", file_path=box.repo / "scratch/try.py") == {}
    assert denied(box.call("Write", file_path=box.repo / "a.py"))


def test_the_file_of_a_repo_outside_the_catalog_is_not_asked(box):
    """With steering in every checkout, a cloned repository cannot switch the gate off for itself."""
    other = box.home / "project" / "theirs"
    other.mkdir()
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    settings(box.home, sdd_scope="all")
    assert denied(box.call("Write", file_path=other / "a.py")), "hooks.sdd_scope all steers every checkout"
    settings(other, feature_gate=False)
    assert denied(box.call("Write", file_path=other / "a.py"))


def test_the_scope_in_the_settings_file_wins_over_coworker_yaml(box):
    other = box.home / "project" / "theirs"
    other.mkdir()
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    (box.home / ".ww/coworker.yaml").write_text("sdd_scope: all\n")
    settings(box.home, sdd_scope="catalog")
    assert box.call("Write", file_path=other / "a.py") == {}


def test_a_settings_file_that_cannot_be_read_changes_nothing(box):
    (box.home / ".ww/walter-worker.json").write_text("{ not json")
    assert denied(box.call("Write", file_path=box.repo / "a.py"))


# ── which commits a shell command makes, and where ──────────────────────────


@pytest.mark.parametrize("command", [
    "rg 'git commit' docs", 'echo "then run git commit -m x"', "git log --grep 'git commit'", "# git commit\nls",
    "cat > note.md <<'E'\nrun git commit -m x\nE", "git commit-graph write"])
def test_a_command_that_only_names_a_commit_is_let_through(box, command):
    assert box.call("Bash", command=command, cwd=box.repo) == {}


@pytest.fixture
def other(box):
    """A second catalog repo, which has a feature."""
    folder = box.home / "project" / "other"
    folder.mkdir()
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    with open(box.home / ".ww/project.yaml", "a") as f:
        f.write(f"- name: other\n  local_path: {folder}  # the second one\n")
    (folder / "CLAUDE.local.md").write_text(BLOCK.format("pay"))
    return folder


@pytest.mark.parametrize("command", [
    "W={repo} && cd $W && git commit -m x", "W={repo}; git -C \"$W\" commit -m x",
    "cd {other} && git commit -m x && cd {repo} && git commit -m x", "(cd {other} && ls); cd {repo} && git commit",
    "bash -c 'cd {repo} && git commit -m x'", "pushd {repo} && git commit -m x",
    "git --git-dir {repo}/.git -C {repo} commit -m x",
    "cat > /tmp/ww-gate-ship.sh <<'E'\ncd {repo}\ngit commit -m x\nE\nbash /tmp/ww-gate-ship.sh"])
def test_every_commit_is_checked_in_its_own_folder(box, other, command):
    reply = box.call("Bash", command=command.format(repo=box.repo, other=other), cwd=other)
    assert denied(reply) and str(box.repo) in reply["permissionDecisionReason"]
    assert not (box.home / ".ww/analytics/sessions/s1/edits.jsonl").exists(), "a refused call changed nothing"


def test_a_script_that_was_there_before_is_not_read(box):
    """A test script commits in folders it makes itself; which, cannot be told."""
    (box.repo / "test.sh").write_text("cd $(mktemp -d) && git init && git commit --allow-empty -m x\n")
    assert box.call("Bash", command="bash test.sh  # it does a commit", cwd=box.repo) == {}


def test_a_commit_after_a_subshell_is_in_the_folder_before_it(box, other):
    reply = box.call("Bash", command=f"(cd {box.repo} && ls); git commit -m x", cwd=other)
    assert not denied(reply) and [r["checkout"] for r in box.log()] == [str(other)]


def test_two_commits_are_both_logged(box, other):
    (box.repo / "CLAUDE.local.md").write_text(BLOCK.format("app"))
    reply = box.call("Bash", command=f"git commit -m x; cd {box.repo} && git commit -m x", cwd=other)
    assert "feature pay" in reply["additionalContext"] and "feature app" in reply["additionalContext"]
    assert [r["feature"] for r in box.log()] == ["pay", "app"]


# ── where a checkout is ─────────────────────────────────────────────────────


def test_a_worktree_of_a_repo_in_a_folder_named_modules_is_checked(box):
    repo = box.home / "modules" / "app"
    repo.parent.mkdir()
    box.repo.rename(repo)
    (box.home / ".ww/project.yaml").write_text(f"projects:\n- name: app\n  local_path: {repo}\n")
    tree = box.home / "work" / "fix"
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", str(tree)], check=True)
    assert denied(box.call("Edit", file_path=tree / "a.py"))


@pytest.mark.parametrize("target", ["../../.git/modules/lib", "/x/.git/worktrees/fix/modules/lib"])
def test_a_submodule_belongs_to_the_checkout_around_it(box, target):
    (box.repo / "lib").mkdir()
    (box.repo / "lib/.git").write_text(f"gitdir: {target}\n")
    (box.repo / "CLAUDE.local.md").write_text(BLOCK.format("pay"))
    box.call("Edit", file_path=box.repo / "lib/a.c")
    assert [r["checkout"] for r in box.log()] == [str(box.repo)]


def test_a_local_file_that_is_a_link_can_be_changed(box):
    (box.repo / "notes.md").write_text("")
    (box.repo / "CLAUDE.local.md").symlink_to(box.repo / "notes.md")
    assert box.call("Edit", file_path=box.repo / "CLAUDE.local.md") == {}


def test_a_handoff_that_cannot_be_read_costs_only_the_handoff(box):
    (box.repo / "CLAUDE.local.md").write_text(BLOCK.format("pay"))
    (box.tmp / "bin/ww").write_text("#!/bin/sh\nexit 3\n")
    said = box.call("Edit", file_path=box.repo / "a.py")["additionalContext"]
    assert "belongs to the feature pay" in said and f"ww handoff show pay -p {box.repo}" in said
    box.call("Edit", file_path=box.repo / "a.py", session="s2", env={"CW": "/no/such/program"})
    assert box.log("s2")
    reply = box.call("Edit", file_path=box.repo / "a.py", session="s3", env={"CW": "/no/such/program"})
    assert "belongs to the feature pay" in reply["additionalContext"]


def test_an_empty_folder_git_is_no_checkout(tmp_path):
    """A sandbox of Codex leaves empty .git folders as mount points, also in /tmp; git takes them for no repository."""
    from ww import handoff
    from ww.analytics.hooks import feature_gate
    from ww.dashboard import spec_progress

    inside = tmp_path / "scratch" / "deep"
    inside.mkdir(parents=True)
    (tmp_path / ".git").mkdir()
    assert feature_gate.checkout_of(str(inside)) == ""
    assert spec_progress.checkout_of(inside) == inside
    assert handoff.diary_path(str(inside)) is None
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    assert feature_gate.checkout_of(str(inside)) == str(tmp_path) and spec_progress.checkout_of(inside) == tmp_path
    assert handoff.diary_path(str(inside)) == tmp_path / handoff.DIARY
