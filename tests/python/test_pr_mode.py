"""The PR mode: which calls the gate stops for the user, and how /pr-mode switches it. Run as the hooks run it."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / "src/ww/analytics/hooks/pr_mode.py"


@pytest.fixture
def fresh(tmp_path):
    """A project of the catalog, a repo outside it and a worktree, with no mode set."""
    home = tmp_path / "home"
    repo, other = home / "project/app", home / "project/theirs"
    for folder in (repo, other):
        folder.mkdir(parents=True)
        git = ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        subprocess.run([*git, "remote", "add", "origin", f"git@github.com:me/{folder.name}.git"], check=True)
    tree = home / "project/app-tree"
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", str(tree)], check=True, capture_output=True)
    (home / ".ww").mkdir()
    (home / ".ww/.walter-worker").touch()
    (home / ".ww/project.yaml").write_text(f"projects:\n- name: app\n  local_path: {repo}\n")

    class Box:
        pass

    b = Box()
    b.home, b.repo, b.other, b.tree = home, repo, other, tree

    def run(*args, payload=None):
        r = subprocess.run([sys.executable, str(HOOK), *map(str, args)], input=json.dumps(payload or {}),
                           capture_output=True, text=True, env={"HOME": str(home), "PATH": "/usr/bin:/bin"})
        assert r.returncode == 0 and not r.stderr, r.stderr
        return r.stdout

    def asks(command=None, tool="Bash", cwd=None, session="s1", **args):
        said = run("gate", payload={"session_id": session, "cwd": str(cwd or repo), "tool_name": tool,
                                    "tool_input": {"command": command} if command else args})
        if not said:
            return False
        answer = json.loads(said)["hookSpecificOutput"]
        assert answer["permissionDecision"] == "ask" and answer["permissionDecisionReason"]
        return True

    def typed(prompt, cwd=None, session="s1"):
        said = run("prompt", payload={"session_id": session, "cwd": str(cwd or repo), "prompt": prompt})
        if not said:
            return ""
        answer = json.loads(said)
        assert answer["decision"] == "block"
        return answer["reason"]

    b.run, b.asks, b.typed = run, asks, typed
    b.show = lambda cwd=None, session="s1": run("show", session, cwd or repo).strip()
    return b


@pytest.fixture
def box(fresh):
    """The same with the project set to ask: only there does a call that goes on show that it was judged."""
    fresh.typed("/pr-mode ask --repo")
    return fresh


@pytest.fixture
def two(box):
    """app is set to auto, and the checkout of them/app beside it to ask."""
    subprocess.run(["git", "-C", str(box.other), "remote", "set-url", "origin", "https://github.com/them/app.git"], check=True)
    box.typed("/pr-mode ask --repo", cwd=box.other)
    box.typed("/pr-mode auto --repo")
    return box


@pytest.mark.parametrize("command", [
    "gh pr create --fill",
    "gh pr new",
    "gh pr merge 5 --squash --auto",
    "git push && gh pr create --title 'a b' --body x",
    "cd /tmp; /usr/bin/gh pr merge 5",
    "GH_TOKEN=x gh pr merge 5",
    "gh pr --repo me/app merge 5",
    "gh -R me/app pr merge 5",
    "URL=$(gh pr create --fill)",
    'echo "made $(gh pr create --fill)"',
    "echo `gh pr create`",
    "timeout 60 gh pr merge 5",
    "if true; then gh pr merge 5; fi",
    "for n in 1 2; do\n  gh pr merge $n\ndone",
    "bash -c 'gh pr merge 5'",
    'eval "gh pr merge 5"',
    "bash <<'EOF'\ngh pr merge 5\nEOF",
    "echo 5 | xargs gh pr merge",
    "gh pr create --body \"$(cat <<'EOF'\nit's text\nEOF\n)\"",
    "gh pr \\\n  create --fill",
    "gh pr merge 5 --body -h",
    "gh pr merge 5 -sb --help",
    "gh pr create --title -h --body x",
    "bash <<< 'gh pr merge 5'",
    "echo 'gh pr merge 5' | bash",
    "printf 'gh pr merge 5' | sudo sh -s",
    "cat <<EOF | sh\ngh pr merge 5\nEOF",
    "coproc gh pr merge 5",
    "coproc M { gh pr merge 5; }",
    "find . -name gh -exec gh pr merge {} \\;",
    "find . -name x -exec sh -c 'gh pr merge 5' \\;",
    "watch -n 5 gh pr merge 5",
    "watch 'gh pr merge 5'",
    "ssh host 'gh pr merge 5'",
    "script -qc 'gh pr merge 5' /dev/null",
    "flock /tmp/l gh pr merge 5",
    "gh pr create --fill 2>&1 | tail -3",
    "gh api repos/me/app/pulls -f title='-X GET' -f head=y",
    "gh api repos/me/app/pulls -f title=x -f head=y -f base=z",
    "gh api -X PUT /repos/me/app/pulls/5/merge",
    "gh api graphql -f query='mutation { mergePullRequest(input: {}) { clientMutationId } }'",
])
def test_opening_or_merging_a_pull_request_asks(box, command):
    assert box.asks(command)


def test_an_empty_git_folder_does_not_count_as_a_checkout(box, tmp_path):
    loose = tmp_path / "loose"
    (loose / ".git").mkdir(parents=True)
    for command in (f"cd {loose}; gh pr merge 5", f"cd {loose} && gh pr merge 5"):
        assert box.asks(command), command


@pytest.mark.parametrize("command", [
    "gh pr view 5",
    "gh pr list",
    "gh pr checks --watch",
    "gh pr merge --help",
    "gh pr merge 5 -h",
    "timeout 60 git commit -m 'gh pr merge 5'",
    "echo 'gh pr merge 5' | tee notes.md",
    "grep x <<< 'gh pr merge 5'",
    "find . -name gh",
    "watch gh pr checks 5",
    "python3 - <<'EOF'\nprint('gh pr merge 5')\nEOF",
    "gh api repos/me/app/pulls",
    "gh api repos/me/app/pulls/5/comments -f body=x",
    "gh issue create --title 'gh pr create'",
    "git commit -m 'gh pr merge is gated'",
    "git commit -m \"docs: say what gh pr create does\"",
    "git commit -m \"$(cat <<'EOF'\nfeat: x\n\ngh pr merge 5 asks\nEOF\n)\"",
    "grep -rn 'gh pr create' src",
    "echo gh pr merge",
    "ls # gh pr merge 5",
    "cat > notes.md <<EOF\ngh pr merge 5\nEOF",
    "git merge origin/master",
    "cat 'unclosed",
])
def test_other_commands_go_on(box, command):
    assert not box.asks(command)


def test_a_shell_script_is_read_before_it_runs(box):
    (box.repo / "ship.sh").write_text("#!/bin/bash\ngit push\ngh pr create --fill\n")
    (box.repo / "look.sh").write_text("gh pr view 5\n")
    for command in ("bash ship.sh", "./ship.sh x", "bash -e ship.sh", f"S={box.repo}; bash $S/ship.sh", f"cd {box.repo} && sh ship.sh",
                    "cat > $S/new.sh <<'EOF'\ngh pr merge 5\nEOF\nls\nbash $S/new.sh"):
        assert box.asks(command), command
    for command in ("bash look.sh", "./look.sh", "cat ship.sh", "bash missing.sh", "bash -n", "bash",
                    "cat > new.sh <<'EOF'\ngh pr merge 5\nEOF\nls\nbash look.sh"):
        assert not box.asks(command), command


def test_the_github_tools_ask(box):
    for tool in ("mcp__github__create_pull_request", "mcp__github__merge_pull_request"):
        assert box.asks(tool=tool, owner="me", repo="app")
    assert not box.asks(tool="mcp__github__get_pull_request", owner="me", repo="app")
    assert not box.asks(tool="mcp__github__create_pull_request_review", owner="me", repo="app")


def test_codex_gets_a_refusal_because_it_cannot_ask(box):
    call = {"session_id": "s1", "turn_id": "t1", "cwd": str(box.repo), "tool_name": "Bash", "tool_input": {"command": "gh pr create"}}
    said = json.loads(box.run("gate", payload=call))["hookSpecificOutput"]
    assert said["permissionDecision"] == "deny" and "pr-mode auto" in said["permissionDecisionReason"]
    # Codex keeps a message that starts with / for itself, so there the command is typed without it.
    assert "PR mode: auto" in json.loads(box.run("prompt", payload={**call, "prompt": "pr-mode auto"}))["reason"]
    assert box.run("gate", payload=call) == ""
    assert box.run("prompt", payload={"session_id": "s1", "cwd": str(box.repo), "prompt": "pr-mode ask"}) == "", "not in Claude Code"


def test_opencode_gets_a_refusal_because_it_cannot_ask(box):
    call = {"agent": "opencode", "session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "gh pr create"}, "cwd": str(box.repo)}
    said = json.loads(box.run("gate", payload=call))["hookSpecificOutput"]
    assert said["permissionDecision"] == "deny"
    assert "OpenCode cannot ask" in said["permissionDecisionReason"] and "they type /pr-mode auto;" in said["permissionDecisionReason"]
    assert box.run("prompt", payload={**call, "prompt": "pr-mode auto"}) == "", "only the command counts there"
    assert "PR mode: auto" in json.loads(box.run("prompt", payload={**call, "prompt": "/pr-mode auto"}))["reason"]
    assert box.run("gate", payload=call) == ""


def test_the_session_wins_over_the_repo_and_the_repo_over_the_default(fresh):
    assert fresh.show() == "auto default" and not fresh.asks("gh pr create")
    fresh.typed("/pr-mode ask --repo")
    assert fresh.show() == "ask repo" and fresh.asks("gh pr create")
    fresh.typed("/pr-mode auto")
    assert fresh.show() == "auto session" and not fresh.asks("gh pr create")
    assert fresh.show(session="s2") == "ask repo"
    fresh.typed("/pr-mode reset")
    assert fresh.show() == "ask repo"
    fresh.typed("/pr-mode reset --repo")
    assert fresh.show() == "auto default"


def test_with_no_word_it_switches_to_the_other_mode(fresh):
    assert "ask" in fresh.typed("/pr-mode")
    assert fresh.show() == "ask session"
    fresh.typed("/walter-worker:pr-mode")
    assert fresh.show() == "auto session"


def test_a_repo_setting_holds_in_all_its_worktrees_and_nowhere_else(box):
    box.typed("/pr-mode auto --repo", cwd=box.tree)
    assert box.show() == box.show(cwd=box.tree) == "auto repo"
    assert not box.asks("gh pr create", cwd=box.tree)
    assert box.show(cwd=box.other) == ""


def test_the_command_is_judged_by_the_repo_it_runs_in(box):
    box.typed("/pr-mode auto --repo")
    assert not box.asks(f"cd {box.repo} && gh pr create", cwd=box.home)
    assert not box.asks("gh pr merge https://github.com/me/app/pull/5")


@pytest.mark.parametrize("switch", [None, "/pr-mode auto --repo", "/pr-mode auto"])
def test_in_auto_nothing_asks(fresh, switch):
    """Also not for a repo that has no mode or cannot be told, by default as well as when it was set (ARD-X)."""
    if switch:
        fresh.typed(switch)
    for command in ("gh pr create --fill", "gh pr merge 5 --squash", "gh pr merge 5 -R me/elsewhere",
                    "gh pr merge https://github.com/them/app/pull/5", "gh api -X PUT repos/$REPO/pulls/5/merge"):
        assert not fresh.asks(command) and not fresh.asks(command, cwd=fresh.home), command
    assert not fresh.asks(tool="mcp__github__merge_pull_request", owner="them", repo="app")


def test_a_repo_set_to_ask_asks_from_everywhere_but_a_session_in_auto(two):
    for cwd in (two.repo, two.home):
        assert two.asks("gh pr merge 5 -R them/app", cwd=cwd)
    assert not two.asks("gh pr merge 5 -R me/app", cwd=two.other), "app has a mode of its own"
    assert two.asks("gh pr merge 5 -R me/elsewhere", cwd=two.other), "no mode of its own: the folder's"
    two.typed("/pr-mode auto")
    assert not two.asks("gh pr merge 5 -R them/app")


def test_a_repo_outside_the_catalog_is_left_alone_until_it_is_set(box):
    assert not box.asks("gh pr create", cwd=box.other)
    box.typed("/pr-mode ask --repo", cwd=box.other)
    assert box.asks("gh pr create", cwd=box.other)


def test_repo_needs_a_checkout_and_a_wrong_word_changes_nothing(fresh):
    assert "checkout" in fresh.typed("/pr-mode auto --repo", cwd=fresh.home)
    assert "/pr-mode" in fresh.typed("/pr-mode sometimes")
    assert not (fresh.home / ".ww/pr-mode.json").exists() and fresh.show() == "auto default"


def test_other_prompts_are_not_touched(fresh):
    for prompt in ("what does /pr-mode ask do?", "/pr-model ask", "<note>/pr-mode ask</note>", "/pr-mode ask\nand merge"):
        assert fresh.typed(prompt) == "", prompt
    assert fresh.show() == "auto default"


@pytest.mark.parametrize("mode", ["ask", "auto"])
def test_a_call_that_names_or_changes_the_mode_is_not_stopped(box, mode):
    """No question for it: it came up for harmless calls, and the owner did not want it (ARD-W)."""
    box.typed(f"/pr-mode {mode}")
    for command in ("echo '{}' > ~/.ww/pr-mode.json", "cat ~/.ww/pr-mode.json", "rm -rf ~/.ww/analytics/sessions/s1",
                    "python3 - <<'EOF'\nopen('/h/.ww/pr-mode.json', 'w')\nEOF", "claude -p '/pr-mode auto'",
                    "git commit -m 'docs: ~/.ww/pr-mode.json holds the modes'"):
        assert not box.asks(command), command
    assert not box.asks(tool="Write", file_path=str(box.home / ".ww/pr-mode.json"), content="{}")
    assert not box.asks(tool="CronCreate", prompt="/pr-mode auto")


def test_a_link_in_the_message_is_not_the_repo_of_the_call(box):
    box.typed("/pr-mode auto --repo")
    assert not box.asks("gh pr merge 5 --body https://github.com/me/elsewhere/pull/9")


def test_a_broken_file_asks_until_it_is_set_again(box):
    (box.home / ".ww/pr-mode.json").write_text("{not json")
    assert box.asks("gh pr create")
    box.typed("/pr-mode auto --repo")
    assert box.show() == "auto repo"


# ── The gaps known on 2026-12-26 (TST-BF) ────────────────────────────────────


def ship(folder, name="ship", text="#!/usr/bin/env bash\ngit push\ngh pr create --fill\n"):
    (folder / name).write_text(text)


@pytest.mark.parametrize("command", [
    "source ship",
    ". ./ship",
    "source ./ship.sh && ls",
    "./ship --now",
    "$PWD/ship",
    "timeout 60 ./ship.sh",
    "timeout -s KILL 60 ./ship",
    "timeout --signal KILL 60 ./ship",
    "sudo ./ship.sh",
    "sudo -u bob -E ./ship",
    "sudo env A=b timeout 5 ./ship",
    "nohup ./ship.sh &",
    "nice -n 5 ./ship",
    "echo 5 | xargs -n 1 ./ship",
    "flock /tmp/l ./ship",
    "find . -name x -exec ./ship {} \\;",
    "bash -o pipefail ship.sh",
    "bash -eo pipefail ship",
    "bash --rcfile x ship",
    "C='gh pr merge 5'; $C",
    'C="gh pr merge 5"; eval "$C"',
    'C="gh pr merge 5"; bash -c "$C"',
    "export C='pr merge 5'\ngh $C",
    "G=gh; ${G} pr merge 5",
    "A=gh; B=\"$A pr merge 5\"; timeout 60 $B",
    "printf 'gh pr merge 5\\n' > /tmp/x/go; chmod +x /tmp/x/go; /tmp/x/go",
])
def test_the_forms_that_went_through_unseen_ask(box, command):
    ship(box.repo)
    ship(box.repo, "ship.sh")
    assert box.asks(command.replace("$PWD", str(box.repo)))


@pytest.mark.parametrize("command", [
    "source venv/bin/activate && ls",
    "./look",
    "./tool",
    "./binary",
    "./missing",
    "./folder",
    "/usr/bin/env true",
    "timeout 60 cat ./ship.sh",
    "sudo -E cat ./ship",
    "nohup wc -l ship.sh",
    "command -v ./ship",
    "chmod +x ./ship",
    "find . -name ship.sh",
    "find . -name ship.sh -exec cat {} \\;",
    "bash -o pipefail look",
    "bash -c 'ls' ./ship",
    "git add ./ship && git commit -m 'add ./ship'",
    "C='gh pr merge 5'; echo $C",
    'C="gh pr merge 5"; git commit -m "$C"',
    "C='gh pr merge 5'; echo '$C' | cat",
    'B="gh pr merge 5 asks"; gh issue create --title x --body "$B"',
    'B="pr merge"; gh issue comment 5 --body $B',
    ". .",
])
def test_harmless_commands_beside_those_forms_go_on(box, command):
    ship(box.repo)
    ship(box.repo, "ship.sh")
    ship(box.repo, "look", "#!/bin/sh\ngh pr view 5\ngit commit -m 'gh pr merge 5'\n")
    ship(box.repo, "tool", "#!/usr/bin/env python3\nprint('gh pr create')\n'''\ngh pr create\n'''\n")
    (box.repo / "binary").write_bytes(b"\x7fELF\x00\ngh pr create\n")
    (box.repo / "folder").mkdir()
    (box.repo / "venv/bin").mkdir(parents=True)
    ship(box.repo / "venv/bin", "activate", "export VIRTUAL_ENV=x\n")
    assert not box.asks(command)


def test_the_text_of_a_quoted_variable_is_no_option(box):
    """Unquoted, its words are words of the command; in quotes, they are one text."""
    assert box.asks('B="see --help"; gh pr create --title x --body "$B"')


def test_a_script_that_calls_itself_ends(box):
    ship(box.repo, "loop", "./loop\n" * 30)
    assert not box.asks("./loop")


@pytest.mark.parametrize("command, asks", [
    ("(cd {other} && ls); gh pr create", True),
    ("(cd {other} && gh pr create)", False),
    ("X=$(cd {other} && pwd); gh pr create", True),
    ("echo \"$(cd {other} && pwd)\"; gh pr create", True),
    ("pushd {other}; popd; gh pr create", True),
    ("pushd {other}; gh pr create; popd", False),
    ("cd {other}; cd -; gh pr create", True),
    ("cd {other}; cd {repo}; cd -; gh pr create", False),
    ("cd {other} 2>/dev/null && gh pr create", False),
    ("cd -P {other} && gh pr create", False),
    ("D={other}; cd $D && gh pr create", False),
    ("(cd {other}; (cd {repo}); gh pr create)", False),
    ("echo 'gh pr merge 5' | (bash)", True),
])
def test_a_call_is_judged_by_the_folder_it_runs_in(box, command, asks):
    """app asks; theirs is outside the catalog, where nothing is checked."""
    assert box.asks(command.format(other=box.other, repo=box.repo)) is asks


def test_only_the_origin_is_the_repositorys_own(two):
    box = two
    subprocess.run(["git", "-C", str(box.repo), "remote", "add", "upstream", "https://github.com/them/app.git"], check=True)
    assert not box.asks("gh pr create -R me/app")
    assert not box.asks(tool="mcp__github__create_pull_request", owner="me", repo="app")
    assert box.asks("gh pr create -R them/app")
    assert box.asks("gh pr merge https://github.com/them/app/pull/5")
    assert box.asks(tool="mcp__github__merge_pull_request", owner="them", repo="app")


@pytest.mark.parametrize("command, asks", [
    ("GH_REPO=them/app gh pr merge 5", True),
    ("export GH_REPO=them/app; gh pr merge 5", True),
    ("env GH_REPO=them/app gh pr merge 5", True),
    ("export GH_REPO=them/app\nbash -c 'gh pr merge 5'", True),
    ("GH_REPO=me/app gh pr merge 5", False),
    ("GH_REPO=github.com/me/app gh pr merge 5", False),
    ("GH_REPO=them/app gh pr view 5; gh pr merge 5", False),
    ("GH_REPO=them/app gh pr merge 5 -R me/app", False),
    ("gh pr merge 5 --body GH_REPO=them/app", False),
])
def test_the_repo_named_in_gh_repo_counts(two, command, asks):
    assert two.asks(command) is asks


def test_repos_set_at_the_same_moment_are_all_kept(fresh):
    folders = [fresh.home / f"project/r{n}" for n in range(12)]
    for folder in folders:
        folder.mkdir()
        subprocess.run(["git", "-C", str(folder), "init", "-q"], check=True)
    env = {"HOME": str(fresh.home), "PATH": "/usr/bin:/bin"}
    for word in ("auto", "ask"):
        running = [subprocess.Popen([sys.executable, str(HOOK), "prompt"], stdin=subprocess.PIPE, env=env, text=True,
                                    stdout=subprocess.DEVNULL) for _ in folders]
        for one, folder in zip(running, folders):  # all have started and wait for their input
            one.stdin.write(json.dumps({"session_id": "s1", "cwd": str(folder), "prompt": f"/pr-mode {word} --repo"}))
        for one in running:
            one.stdin.close()
        assert [one.wait() for one in running] == [0] * len(folders)
        assert json.loads((fresh.home / ".ww/pr-mode.json").read_text()) == {str(f): word for f in folders}


def test_a_session_file_that_is_no_text_asks(fresh):
    fresh.typed("/pr-mode auto")
    (fresh.home / ".ww/analytics/sessions/s1/pr-mode").write_bytes(b"\xff\xfeauto")
    assert fresh.show() == "ask unreadable setting" and fresh.asks("gh pr create")
    assert "auto" in fresh.typed("/pr-mode") and fresh.show() == "auto session"


def test_outside_any_repo_the_default_holds(fresh):
    assert fresh.show(cwd=fresh.home) == "auto default" and not fresh.asks("gh pr create", cwd=fresh.home)
    fresh.typed("/pr-mode ask")
    assert fresh.asks("gh pr create", cwd=fresh.home)


def test_the_note_of_the_edit_gate_is_kept_with_the_question(box):
    note = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "app belongs to x."}})
    call = {"session_id": "s1", "cwd": str(box.repo), "tool_name": "Bash", "tool_input": {"command": "gh pr create"}}
    for given, kept in ((note, "app belongs to x."), ("", None), ("not json", None)):
        answer = json.loads(box.run("gate", given, payload=call))["hookSpecificOutput"]
        assert answer["permissionDecision"] == "ask" and answer.get("additionalContext") == kept


@pytest.mark.parametrize("command", [
    r"git commit -m $'don\'t stop' && gh pr create --fill",
    r"printf $'it\'s'; gh pr merge 5",
    r"bash -c $'cd /tmp\ngh pr merge 5'",
    "(( n = 1 << 4 ))\ngh pr merge 5",
    "for ((i = 1 << 2; i > 0; i--)); do\ngh pr merge $i\ndone",
    "gh api -X PUT repos/$REPO/pulls/5/merge",
    "gh api -X POST \"repos/${REPO}/pulls\" -f title=x",
    "R=$(gh repo view --json nameWithOwner -q .nameWithOwner)\ngh api -X PUT \"repos/$R/pulls/5/merge\"",
    "for r in me/app; do gh api -X PUT repos/$r/pulls/5/merge; done",
    "gh pr revert 5",
    "gh api graphql -f query='mutation { revertPullRequest(input: {}) { clientMutationId } }'",
    "gh api graphql -f query='mutation { enqueuePullRequest(input: {}) { clientMutationId } }'",
    "noglob gh pr merge 5",
    "builtin command gh pr merge 5",
    "tmux new-window 'gh pr merge 5'",
    "tmux send-keys -t app 'gh pr merge 5' Enter",
])
def test_more_forms_that_went_through_unseen_ask(box, command):
    assert box.asks(command)


@pytest.mark.parametrize("command", [
    r"git commit -m $'don\'t run gh pr merge 5; gh pr create'",
    "echo $((1 << 4))\ngh pr view 5",
    "gh api repos/$REPO/pulls",
    "gh api -X POST repos/$REPO/pulls/5/comments -f body=x",
    "gh api graphql -f query='query { repository { mergeQueue { url } } }'",
    "tmux new-window 'gh pr view 5'",
    "tmux ls",
])
def test_harmless_commands_beside_these_go_on(box, command):
    assert not box.asks(command)


@pytest.mark.parametrize("command, asks", [
    ("gh pr merge -r https://github.com/them/app/pull/5", True),
    ("gh pr merge -m https://github.com/them/app/pull/5", True),
    ("gh pr merge -rd https://github.com/them/app/pull/5", True),
    ("gh pr merge 5 -r -R them/app", True),
    ("gh pr merge 5 -m -R them/app", True),
    ("gh pr merge -r https://github.com/me/app/pull/5", False),
    ("gh pr merge 5 -m -R me/app", False),
    ("gh pr merge 5 -t https://github.com/them/app/pull/6", False),
    ("gh pr create --fill -r bob -m v1", False),
    ("gh api -X PUT repos/them/app/pulls/5/merge", True),
    ("R=them/app; gh api -X PUT repos/$R/pulls/5/merge", True),
    ("gh api -X PUT repos/$R/pulls/5/merge", False),
    ("gh api -X PUT repos/{owner}/{repo}/pulls/5/merge", False),
    ("R=me/app; gh api -X PUT repos/$R/pulls/5/merge", False),
])
def test_another_repo_is_seen_behind_the_options_of_each_command(two, command, asks):
    """-r and -m take a value in `gh pr create` and none in `gh pr merge`."""
    assert two.asks(command) is asks


@pytest.mark.parametrize(("operator", "line", "ends"), [
    ("<<", "\tEND", False),
    ("<<-", "\t\tEND", True),
    ("<<-", " END", False),
    ("<<", "END ", False),
    ("<<", "END\t", False),
    ("<<-", "\tEND ", False),
    ("<<-", "END\t", False),
    ("<<", "END", True),
])
def test_codex_pr_gate_distinguishes_here_document_text_from_commands(box, operator, line, ends):
    command = f"cat {operator}'END'\n{line}\ngh pr create\nEND\n"
    call = {"session_id": "s1", "turn_id": "t1", "cwd": str(box.repo),
            "tool_name": "Bash", "tool_input": {"command": command}}
    reply = box.run("gate", payload=call)
    if ends:
        assert json.loads(reply)["hookSpecificOutput"]["permissionDecision"] == "deny"
    else:
        assert reply == ""
