"""The gate that refuses an edit in a checkout with no feature (SDD ARD-DB), run as the hook runs it.

It acts only in catalog projects and their worktrees (install-and-uninstall DSGN-L): the box puts
the repo in the catalog, and the tests of other folders leave theirs out.
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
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


# ── the project's two files (walter-worker TST-AL, TST-AU, TST-BK) ───────────


@pytest.mark.parametrize("name", ["AGENTS.local.md", "CLAUDE.local.md"])
def test_an_edit_of_either_private_file_needs_no_feature(box, name):
    assert box.call("Write", file_path=box.repo / name) == {}
    assert box.call("apply_patch", cwd=box.repo, turn_id="t1", command=PATCH.format(f"*** Add File: {name}\n+x")) == {}
    (box.home / "notes.md").touch()
    (box.repo / name).symlink_to(box.home / "notes.md")
    assert box.call("Edit", file_path=box.repo / name) == {}
    assert denied(box.call("Write", file_path=box.repo / "a.py"))


def test_an_edit_of_the_users_own_agents_file_needs_no_feature(box):
    """ARD-AL: an AGENTS.md that git does not track is the user's private file; a tracked one is the project's (TST-CV)."""
    (box.repo / "AGENTS.md").write_text("# Mine\n")
    assert box.call("Edit", file_path=box.repo / "AGENTS.md") == {}
    assert box.call("apply_patch", cwd=box.repo, turn_id="t1", command=PATCH.format("*** Update File: AGENTS.md\n+x")) == {}
    subprocess.run(["git", "-C", str(box.repo), "add", "AGENTS.md"], check=True)
    assert denied(box.call("Edit", file_path=box.repo / "AGENTS.md"))
    assert denied(box.call("apply_patch", cwd=box.repo, turn_id="t2", command=PATCH.format("*** Update File: AGENTS.md\n+x")))


@pytest.fixture
def private(box):
    """A checkout with a feature in the private file under its new name, and the two marks of the hand-over."""
    (box.repo / "AGENTS.local.md").write_text(BLOCK.format("pay"))

    def mark(sid, *parts):
        folder = box.home / ".ww/analytics/sessions" / sid
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "session.yaml").write_text(f'session_id: "{sid}"\ncwd: "{box.repo}"\n')
        for part in parts:
            (folder / f"private-{part}").touch()
    box.mark = mark
    return box


def test_a_missing_hand_over_refuses_the_first_edit_once(private):
    private.mark("s1")
    reply = private.call("Edit", file_path=private.repo / "a.py")
    assert denied(reply) and str(private.repo / "AGENTS.local.md") in reply["permissionDecisionReason"]
    assert not denied(private.call("Edit", file_path=private.repo / "a.py"))
    private.mark("s2", "own", "above")
    assert not denied(private.call("Edit", session="s2", file_path=private.repo / "a.py"))


def test_only_the_part_that_is_missing_is_named(private):
    (private.home / "project/AGENTS.local.md").write_text("above\n")
    private.mark("s1", "own")
    why = private.call("Edit", file_path=private.repo / "a.py")["permissionDecisionReason"]
    assert str(private.home / "project/AGENTS.local.md") in why and str(private.repo / "AGENTS.local.md") not in why


def test_a_session_with_nothing_to_read_is_not_refused(box):
    (box.repo / "CLAUDE.local.md").write_text(BLOCK.format("pay"))
    assert not denied(box.call("Edit", file_path=box.repo / "a.py")), "Claude Code reads the old name itself"


def test_the_same_state_is_refused_once_for_all_sessions(private):
    private.mark("s1")
    private.mark("s2")
    assert denied(private.call("Edit", file_path=private.repo / "a.py"))
    assert not denied(private.call("Edit", session="s2", file_path=private.repo / "a.py"))
    (private.home / "AGENTS.local.md").write_text("one more\n")
    assert denied(private.call("Edit", session="s2", file_path=private.repo / "a.py")), "another state"


def test_two_edits_at_once_lock_nobody_out(private):
    private.mark("s1")
    with ThreadPoolExecutor(2) as pool:
        first = list(pool.map(lambda n: private.call("Edit", file_path=private.repo / f"{n}.py"), range(2)))
    assert any(map(denied, first))
    assert not any(denied(private.call("Edit", file_path=private.repo / f"{n}.py")) for n in range(2))


def test_a_missing_shared_text_is_refused_once(private):
    """walter-worker TST-CM: in a company project the third text is like a private one. Without a kind there is none."""
    (private.repo / "CLAUDE.md").write_text("# Team\n")
    (private.repo / "AGENTS.md").write_text("# Mine\n")
    private.mark("s1", "own", "above")
    assert not denied(private.call("Edit", file_path=private.repo / "a.py")), "no kind, no third text"
    (private.home / ".ww/project.yaml").write_text(f"projects:\n- name: app\n  local_path: {private.repo}\n  kind: company\n")
    private.mark("s2", "own", "above")
    reply = private.call("Edit", session="s2", file_path=private.repo / "a.py")
    assert denied(reply) and str(private.repo / "AGENTS.md") in reply["permissionDecisionReason"]
    assert "It is refused only once" in reply["permissionDecisionReason"]
    assert not denied(private.call("Edit", session="s2", file_path=private.repo / "a.py"))
    private.mark("s3", "own", "above")
    reply = private.call("apply_patch", session="s3", cwd=private.repo, turn_id="t1", command=PATCH.format("*** Add File: b.py\n+x"))
    assert denied(reply) and str(private.repo / "CLAUDE.md") in reply["permissionDecisionReason"], "Codex misses the other file"
    private.mark("s4", "own", "above", "shared")
    (private.repo / "AGENTS.md").write_text("# Mine, changed\n")
    assert not denied(private.call("Edit", session="s4", file_path=private.repo / "a.py"))


def test_opencode_is_never_refused_for_a_mark(private):
    assert not denied(private.call("edit", agent="opencode", cwd=private.repo, file_path=private.repo / "a.py"))
    assert not denied(private.call("Edit", agent="opencode", cwd=private.repo, file_path=private.repo / "a.py"))


def test_the_private_file_can_always_be_edited(private):
    private.mark("s1")
    assert private.call("Edit", file_path=private.repo / "AGENTS.local.md") == {}


def test_a_hidden_agents_file_refuses_the_first_edit_once(private):
    private.mark("s1", "own", "above")
    private.mark("s2", "own", "above")
    shared = private.repo / "AGENTS.md"
    for sid in ("s1", "s2"):
        (private.home / ".ww/analytics/sessions" / sid / "agents-hidden").write_text(f"{shared}\n{private.repo}/CLAUDE.md")
    reply = private.call("Edit", file_path=private.repo / "a.py")
    assert denied(reply) and str(shared) in reply["permissionDecisionReason"]
    assert not denied(private.call("Edit", file_path=private.repo / "a.py"))
    assert not denied(private.call("Edit", session="s2", file_path=private.repo / "a.py"))


def _transcript(box, *files):
    path = box.tmp / "t.jsonl"
    rows = [{"type": "user", "text": '"attachment":{"type":"instructions"'},
            {"type": "attachment", "attachment": {"type": "instructions", "files": [{"path": str(f), "type": "Project", "content": "x"} for f in files]}}]
    path.write_text("".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows))
    return str(path)


@pytest.mark.parametrize("guessed", [True, False])
@pytest.mark.parametrize("loaded", [True, False])
def test_what_the_transcript_says_was_loaded_counts(private, guessed, loaded):
    """walter-worker TST-DE: at the start nobody can know it, so the first edit looks it up."""
    private.mark("s1", "own", "above")
    shared, claude = private.repo / "AGENTS.md", private.repo / "CLAUDE.md"
    shared.write_text("# Rules\n")
    claude.write_text("x\n")
    folder = private.home / ".ww/analytics/sessions/s1"
    (folder / "agents-there").write_text(str(shared))
    if guessed:
        (folder / "agents-hidden").write_text(f"{shared}\n{claude}")
    said = _transcript(private, claude, *([shared] if loaded else []))
    reply = private.call("Edit", file_path=private.repo / "a.py", transcript_path=said)
    assert denied(reply) is not loaded
    assert loaded or f"did not load {shared}" in reply["permissionDecisionReason"] and str(claude) in reply["permissionDecisionReason"]
    assert not denied(private.call("Edit", file_path=private.repo / "a.py", transcript_path=said))


def test_a_transcript_that_says_nothing_leaves_the_guess(private):
    private.mark("s1", "own", "above")
    (private.repo / "AGENTS.md").write_text("# Rules\n")
    folder = private.home / ".ww/analytics/sessions/s1"
    (folder / "agents-there").write_text(f"{private.repo}/AGENTS.md")
    (private.tmp / "t.jsonl").write_text('{"type":"user"}\n')
    assert not denied(private.call("Edit", file_path=private.repo / "a.py", transcript_path=str(private.tmp / "t.jsonl")))
    assert (folder / "agents-there").exists()


def test_a_file_git_says_nothing_about_refuses_the_first_edit_once(private):
    """walter-worker TST-DC."""
    private.mark("s1", "own", "above")
    (private.home / ".ww/analytics/sessions/s1/private-own").write_text(f"?{private.repo}/AGENTS.local.md\n")
    reply = private.call("Edit", file_path=private.repo / "a.py")
    assert denied(reply) and "git does not say whether" in reply["permissionDecisionReason"]
    assert not denied(private.call("Edit", file_path=private.repo / "a.py"))


CLAUDE_FILES = ["CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md", "sub/CLAUDE.md"]


@pytest.fixture
def with_agents(private):
    private.mark("s1", "own", "above")
    (private.repo / "AGENTS.md").write_text("# Rules\n")
    return private


def test_a_private_file_under_the_old_name_may_be_made(with_agents):
    """As long as new private files get that name (project_files.for_new)."""
    edit = dict(file_path=with_agents.repo / "CLAUDE.local.md")
    assert not denied(with_agents.call("Write", **edit))
    write_mark = with_agents.home / ".ww/status/new-names"
    write_mark.parent.mkdir(exist_ok=True)
    write_mark.touch()
    reply = with_agents.call("Write", **edit)
    assert denied(reply) and f"into {with_agents.repo}/AGENTS.local.md instead" in reply["permissionDecisionReason"]


@pytest.mark.parametrize("name", [n for n in CLAUDE_FILES if n != "CLAUDE.local.md"])
def test_a_new_claude_file_is_refused_beside_agents(with_agents, name):
    box = with_agents
    right = {"sub/CLAUDE.md": "sub/AGENTS.md"}.get(name, "AGENTS.md")
    for reply in (box.call("Write", file_path=box.repo / name),
                  box.call("apply_patch", cwd=box.repo, turn_id="t1", command=PATCH.format(f"*** Add File: {name}\n+x"))):
        assert denied(reply) and f"into {box.repo / right} instead" in reply["permissionDecisionReason"]


@pytest.mark.parametrize("name, line", [("CLAUDE.md", "@AGENTS.md"), (".claude/CLAUDE.md", "@../AGENTS.md"), ("sub/CLAUDE.md", "@../AGENTS.md")])
def test_a_claude_file_that_takes_agents_in_may_be_made(with_agents, name, line):
    box = with_agents
    patch = PATCH.format(f"*** Add File: {name}\n+# Ours\n+{line}")
    assert not denied(box.call("apply_patch", cwd=box.repo, turn_id="t1", command=patch))
    payload = {"session_id": "s1", "cwd": str(box.repo), "tool_name": "Write",
               "tool_input": {"file_path": str(box.repo / name), "content": f"# Ours\n{line}\n"}}
    said = subprocess.run([sys.executable, str(GATE)], input=json.dumps(payload), capture_output=True, text=True,
                          env={"HOME": str(box.home), "PATH": os.environ["PATH"]})
    assert '"deny"' not in said.stdout


@pytest.mark.parametrize("name", CLAUDE_FILES)
def test_without_agents_a_claude_file_may_be_made(with_agents, name):
    box = with_agents
    (box.home / ".claude").mkdir(exist_ok=True)
    (box.home / ".claude/settings.json").write_text(json.dumps(
        {"pluginConfigs": {"cc-plugin-agents-md@builtin": {"options": {"instructionFiles": "claude-md-and-agents-md"}}}}))
    assert not denied(box.call("Write", file_path=box.repo / name)), "the setting for both"
    (box.home / ".claude/settings.json").unlink()
    (box.repo / "CLAUDE.md").write_text("ours\n")
    assert not denied(box.call("Edit", file_path=box.repo / "CLAUDE.md")), "it is there already"
    (box.repo / "CLAUDE.md").unlink()
    (box.repo / "AGENTS.md").unlink()
    assert not denied(box.call("Write", file_path=box.repo / name)), "no AGENTS.md"
    (box.repo / "AGENTS.md").touch()
    (box.home / ".ww/project.yaml").write_text("projects: []\n")
    assert not denied(box.call("Write", file_path=box.repo / name)), "outside the catalog"
