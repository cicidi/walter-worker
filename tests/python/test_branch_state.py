"""The status bar says where the work of a branch stands: on the remote, on GitHub, and here (claude-status-bar DSGN-D, DSGN-E)."""
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path

import pytest
from click.testing import CliRunner

from ww import places, settings
from ww.analytics import branch_state, draw_status
from ww.cli import main

GRAY, NOW = 243, 1_800_000_000


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("COLUMNS", "400")
    monkeypatch.delenv("TMUX", raising=False)
    for name in ("NAME", "EMAIL"):
        for who in ("AUTHOR", "COMMITTER"):
            monkeypatch.setenv(f"GIT_{who}_{name}", "t@example.invalid")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return folder


def git(folder, *args, **env):
    return subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True, env={**os.environ, **env}).stdout.strip()


def commit(folder, title="one", **env):
    git(folder, "commit", "-q", "--allow-empty", "-m", title, **env)


@pytest.fixture
def shop(tmp_path):
    """A repository whose branch `cart` is on the remote."""
    git(tmp_path, "init", "-q", "--bare", "-b", "main", "remote.git")
    git(tmp_path, "init", "-q", "-b", "main", "shop")
    folder = tmp_path / "shop"
    commit(folder)
    git(folder, "remote", "add", "origin", str(tmp_path / "remote.git"))
    git(folder, "push", "-q", "-u", "origin", "main")
    git(folder, "switch", "-q", "-c", "cart")
    git(folder, "push", "-q", "-u", "origin", "cart")
    return folder


def colored(folder):
    data = {"session_id": "abc-123", "prompt_id": "p1", "workspace": {"current_dir": str(folder)}}
    said = CliRunner().invoke(main, ["statusline", "draw"], input=json.dumps(data))
    assert said.exit_code == 0 and "ww statusline:" not in said.output, said.output
    return said.output


def bare(text):
    return re.sub(r"\033\[[0-9;]*m", "", text)


def item(folder, name):
    """The value of one item of the bar; None when the item is not there."""
    found = re.search(rf"(?:^|\s){name}: (.*?)(?:  |$)", bare(colored(folder)), re.M)
    return found and found[1].strip()


# ── on the remote (TST-F) ───────────────────────────────────────────────────


def test_the_branch_is_compared_with_the_one_it_follows(shop):
    assert item(shop, "remote") == "in sync"
    commit(shop, "two")
    commit(shop, "three")
    assert item(shop, "remote") == "↑2"
    git(shop, "push", "-q")
    git(shop, "reset", "-q", "--hard", "HEAD~1")
    assert item(shop, "remote") == "↓1"
    commit(shop, "four")
    commit(shop, "five")
    assert item(shop, "remote") == "↑2 ↓1"
    git(shop, "config", "status.aheadBehind", "false")
    git(shop, "config", "status.branch", "false")
    assert item(shop, "remote") == "↑2 ↓1", "a setting of the user's own for git status changes nothing"


def test_a_branch_that_is_on_no_remote(shop, tmp_path):
    git(shop, "switch", "-q", "-c", "new", "--no-track")
    assert item(shop, "remote") == "not pushed"
    git(shop, "switch", "-q", "-c", "here", "--track", "main")
    assert item(shop, "remote") == "not pushed", "it follows a branch of this machine"
    git(shop, "clone", "-q", str(tmp_path / "remote.git"), str(tmp_path / "copy"))
    git(tmp_path / "copy", "switch", "-q", "--orphan", "main2")
    git(tmp_path / "copy", "config", "branch.main2.remote", "origin")
    git(tmp_path / "copy", "config", "branch.main2.merge", "refs/heads/main2")
    assert item(tmp_path / "copy", "remote") == "not pushed", "it has no commit yet"
    git(shop, "switch", "-q", "--detach")
    assert item(shop, "remote") is None and item(shop, "branch") == "(detached)"
    git(shop, "switch", "-q", "main")
    git(shop, "remote", "remove", "origin")
    assert item(shop, "remote") is None
    (tmp_path / "plain").mkdir()
    assert item(tmp_path / "plain", "remote") is None and item(tmp_path / "plain", "local_change") == "-"


def test_a_branch_pushed_without_u_is_compared_with_its_own_copy(shop):
    git(shop, "switch", "-q", "-c", "fix/a", "--track", "origin/main")
    commit(shop, "two")
    assert item(shop, "remote") == "↑1 (origin/main)", "nothing says it was pushed"
    git(shop, "push", "-q", "origin", "HEAD:refs/heads/fix/a")
    assert item(shop, "remote") == "in sync"
    commit(shop, "three")
    assert item(shop, "remote") == "↑1"


def test_a_branch_deleted_on_the_remote_is_gone(shop, tmp_path):
    git(tmp_path / "remote.git", "branch", "-D", "cart")
    git(shop, "fetch", "-q", "--prune")
    assert item(shop, "remote") == "gone"


def test_a_branch_git_keeps_no_copy_of_is_not_called_unpushed(shop):
    git(shop, "config", "branch.cart.merge", "refs/pull/7/head")
    git(shop, "update-ref", "-d", "refs/remotes/origin/cart")
    assert item(shop, "remote") == "-"


def test_with_several_remotes_the_one_it_is_pushed_to_counts(shop, tmp_path):
    git(tmp_path, "init", "-q", "--bare", "fork.git")
    git(shop, "remote", "add", "fork", str(tmp_path / "fork.git"))
    git(shop, "switch", "-q", "-c", "gift", "--no-track")
    git(shop, "push", "-q", "origin", "gift")
    commit(shop, "two")
    git(shop, "push", "-q", "fork", "gift")
    assert item(shop, "remote") == "↑1", "origin, when nothing says where it is pushed"
    git(shop, "config", "remote.pushDefault", "fork")
    assert item(shop, "remote") == "in sync"


def test_same_name_upstream_and_push_remote_use_the_selected_copy(shop, tmp_path, monkeypatch):
    git(tmp_path, "init", "-q", "--bare", "fork.git")
    git(shop, "remote", "add", "fork", str(tmp_path / "fork.git"))
    git(shop, "push", "-q", "fork", "cart")
    earlier = git(shop, "rev-parse", "HEAD")
    commit(shop, "two")
    latest = git(shop, "rev-parse", "HEAD")
    git(shop, "push", "-q", "origin", "cart")
    git(shop, "config", "branch.cart.pushRemote", "fork")

    selected = []
    monkeypatch.setattr(branch_state, "question", lambda held, remote, branch: remote)

    def github(remote, folder, commit):
        selected.append((remote, commit))
        return ""

    monkeypatch.setattr(draw_status, "github", github)

    def check(expected, remote, tip):
        assert item(shop, "remote") == expected
        rows = draw_status.status_rows({"client": "codex", "cwd": str(shop)}, Path.home(), None, None)
        assert f"📡 remote: {expected}" in [bare(field) for field in rows[2]]
        assert selected[-2:] == [(remote, tip), (remote, tip)]

    check("↑1", "fork", earlier)
    git(shop, "update-ref", "refs/remotes/origin/cart", earlier)
    git(shop, "push", "-q", "fork", "cart")
    check("in sync", "fork", latest)
    git(shop, "reset", "-q", "--hard", earlier)
    check("↓1", "fork", latest)

    real_git = draw_status.git

    def unavailable(folder, *args, **kwargs):
        if args[0] == "rev-list":
            return None
        return real_git(folder, *args, **kwargs)

    monkeypatch.setattr(draw_status, "git", unavailable)
    check("-", "fork", latest)
    git(shop, "config", "branch.cart.pushRemote", "origin")
    check("in sync", "origin", earlier)

    monkeypatch.setattr(draw_status, "git", real_git)
    address = "https://example.invalid/other/cart.git"
    git(shop, "config", "branch.cart.pushRemote", address)
    check("-", address, "")
    git(shop, "config", "branch.cart.pushRemote", "origin")
    git(shop, "config", "remote.origin.fetch", "+refs/heads/cart:refs/remotes/origin/mirror")
    git(shop, "reset", "-q", "--hard", latest)
    git(shop, "update-ref", "refs/remotes/origin/mirror", latest)
    check("↑1", "origin", earlier)

    git(shop, "update-ref", "-d", "refs/remotes/origin/cart")
    git(shop, "update-ref", "refs/remotes/origin/mirror", earlier)
    check("↑1", "origin", earlier)

    def upstream_unavailable(folder, *args, **kwargs):
        if args[0] == "rev-parse" and args[-1].endswith("@{upstream}"):
            return None
        return real_git(folder, *args, **kwargs)

    monkeypatch.setattr(draw_status, "git", upstream_unavailable)
    check("-", "origin", "")


def test_a_remote_whose_name_has_a_slash(shop, tmp_path):
    git(shop, "remote", "rename", "origin", "team/a")
    git(shop, "switch", "-q", "-c", "fix/b", "--no-track")
    git(shop, "push", "-q", "team/a", "fix/b")
    commit(shop, "two")
    assert item(shop, "remote") == "↑1"
    git(shop, "switch", "-q", "cart")
    assert item(shop, "remote") == "in sync"


def test_tracking_ref_updated_after_status_uses_the_selected_tip(shop, monkeypatch):
    old_tip = git(shop, "rev-parse", "HEAD")
    commit(shop, "new local commit")
    new_tip = git(shop, "rev-parse", "HEAD")
    real_git = draw_status.git
    compared = []
    monkeypatch.setattr(branch_state, "question", lambda held, remote, branch: remote)
    monkeypatch.setattr(draw_status, "github", lambda remote, folder, tip: compared.append((remote, tip)) or "")

    def fetch_after_status(folder, *args, **kwargs):
        result = real_git(folder, *args, **kwargs)
        if args[0] == "status":
            assert "# branch.ab +1 -0" in result
            git(shop, "update-ref", "refs/remotes/origin/cart", new_tip)
        return result

    monkeypatch.setattr(draw_status, "git", fetch_after_status)
    assert item(shop, "remote") == "in sync"
    git(shop, "update-ref", "refs/remotes/origin/cart", old_tip)
    rows = draw_status.status_rows({"client": "codex", "cwd": str(shop)}, Path.home(), None, None)
    assert "📡 remote: in sync" in [bare(field) for field in rows[2]]
    assert compared == [("origin", new_tip), ("origin", new_tip)]


def test_custom_upstream_stays_on_the_branch_seen_by_status(shop, tmp_path, monkeypatch):
    git(tmp_path, "init", "-q", "--bare", "fork.git")
    git(shop, "remote", "add", "fork", str(tmp_path / "fork.git"))
    git(shop, "switch", "-q", "-c", "side")
    commit(shop, "side only")
    git(shop, "push", "-q", "-u", "fork", "side")
    git(shop, "switch", "-q", "cart")
    cart_tip = git(shop, "rev-parse", "HEAD")
    git(shop, "config", "remote.origin.fetch", "+refs/heads/cart:refs/remotes/origin/mirror")
    git(shop, "update-ref", "refs/remotes/origin/mirror", cart_tip)
    git(shop, "update-ref", "-d", "refs/remotes/origin/cart")

    real_git = draw_status.git
    compared = []
    monkeypatch.setattr(branch_state, "question", lambda held, remote, branch: remote)
    monkeypatch.setattr(draw_status, "github", lambda remote, folder, tip: compared.append((remote, tip)) or "")

    def switch_after_status(folder, *args, **kwargs):
        result = real_git(folder, *args, **kwargs)
        if args[0] == "status":
            assert "# branch.head cart" in result
            assert "# branch.upstream origin/mirror" in result
            git(shop, "switch", "-q", "side")
        return result

    monkeypatch.setattr(draw_status, "git", switch_after_status)
    assert item(shop, "remote") == "in sync"
    git(shop, "switch", "-q", "cart")
    rows = draw_status.status_rows({"client": "codex", "cwd": str(shop)}, Path.home(), None, None)
    assert "📡 remote: in sync" in [bare(field) for field in rows[2]]
    assert compared == [("origin", cart_tip), ("origin", cart_tip)]


def test_a_worktree_and_a_folder_inside_show_their_branch(shop, tmp_path):
    git(shop, "worktree", "add", "-q", "-b", "side", "--no-track", str(tmp_path / "side"))
    assert (item(tmp_path / "side", "remote"), item(shop, "remote")) == ("not pushed", "in sync")
    (shop / "docs").mkdir()
    (shop / "note").write_text("x")
    assert item(shop / "docs", "local_change") == "1 file", "the whole project counts"


def test_git_never_fetches(shop, tmp_path, monkeypatch):
    log, tools = tmp_path / "calls", tmp_path / "tools"
    tools.mkdir()
    real = shutil.which("git")
    (tools / "git").write_text(f'#!/bin/sh\necho "$*" >> "{log}"\nexec "{real}" "$@"\n')
    (tools / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    (shop / "note").write_text("x")
    colored(shop)
    calls = log.read_text().splitlines()
    assert len(calls) > 3 and not re.search(r"\b(fetch|pull|ls-remote|push)\b", " ".join(c.split(str(shop), 1)[1] for c in calls))
    assert all("--no-optional-locks" in call for call in calls)


# ── here (TST-G, TST-H) ─────────────────────────────────────────────────────


def test_the_changed_files_are_counted_before_the_lines(shop):
    for name in ("a", "b"):
        (shop / name).write_text("1\n")
    (shop / ".gitignore").write_text("*.log\n")
    git(shop, "add", "a", "b", ".gitignore")
    commit(shop)
    assert item(shop, "local_change") == "clean"
    (shop / "x.log").write_text("ignored")
    assert item(shop, "local_change") == "clean"
    (shop / "a").write_text("1\n2\n")
    git(shop, "add", "a")
    assert item(shop, "local_change") == "1 file +1/-0", "a staged line is not committed either"
    (shop / "b").write_text("")
    git(shop, "config", "core.quotePath", "false")
    (shop / "new\u2028\nname").write_text("1\n2\n3\n")
    assert item(shop, "local_change") == "3 files +1/-1"


def test_new_files_alone_have_no_lines(shop):
    git(shop, "config", "status.showUntrackedFiles", "no")
    (shop / "new").mkdir()
    for name in "ab":
        (shop / "new" / name).write_text("1\n")
    assert item(shop, "local_change") == "2 files"


@pytest.mark.parametrize("seconds, said", [(-90, "0m"), (30, "0m"), (720, "12m"), (3599, "59m"), (3 * 3600, "3h"), (86399, "23h"), (2 * 86400, "2d")])
def test_the_last_commit_says_how_long_ago_it_was(shop, monkeypatch, seconds, said):
    commit(shop, "the cart", GIT_COMMITTER_DATE=f"{NOW - seconds} +0000", GIT_AUTHOR_DATE="1700000000 +0000")
    monkeypatch.setattr(time, "time", lambda: float(NOW))
    assert item(shop, "last_commit") == f"the cart {said}"


# ── on GitHub (TST-I, TST-J, TST-K) ─────────────────────────────────────────


@pytest.fixture
def github(tmp_path, shop, monkeypatch):
    """A stand-in `gh` that notes what it is asked and says what the test told it to; the remote is on github.com."""
    git(shop, "remote", "set-url", "origin", "https://you:pass-word@github.com/you/shop.git")
    tools = tmp_path / "bin"
    tools.mkdir()
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")

    class GitHub:
        log = tmp_path / "asked"

        def script(self, text):
            (tools / "gh").write_text(f'#!/bin/sh\necho "$*" >> "{self.log}"\n{text}\n')
            (tools / "gh").chmod(0o755)

        def says(self, *pulls):
            """An answer without a commit is about the one that is checked out."""
            pulls = [{"headRefOid": git(shop, "rev-parse", "HEAD")} | one for one in pulls]
            (tmp_path / "answer").write_text(json.dumps(pulls))
            self.script(f'cat "{tmp_path}/answer"')

        def asked(self):
            return self.log.read_text().splitlines() if self.log.exists() else []

        def gone(self):
            """No `gh` at all, also not the one this machine may have."""
            alone = tmp_path / "git-alone"
            alone.mkdir()
            (alone / "git").symlink_to(shutil.which("git"))
            monkeypatch.setenv("PATH", str(alone))

    stand_in = GitHub()
    stand_in.says()
    return stand_in


def pull(number=12, state="OPEN", draft=False, checks=(), owner="you", crossing=False):
    return {"number": number, "state": state, "isDraft": draft, "isCrossRepository": crossing, "headRepositoryOwner": {"login": owner},
            "statusCheckRollup": [{"__typename": "CheckRun", "name": f"c{n}", "workflowName": "CI", "status": s, "conclusion": c}
                                  for n, (s, c) in enumerate(checks)]}


def files(suffix=".json"):
    return sorted((places.folder() / "analytics" / "github").glob(f"*{suffix}"))


def answer_times():
    times = {}
    for file in files():
        with suppress(FileNotFoundError):
            times[file] = file.stat().st_mtime_ns
    return times


def answered(folder):
    """Draw once, wait for the process beside the bar, and give what the bar says then."""
    before = answer_times()
    colored(folder)
    until = time.monotonic() + 20
    while answer_times() == before:
        assert time.monotonic() < until, "nobody asked"
        time.sleep(0.02)
    return item(folder, "github")


def aged(seconds):
    """As if the last question had begun and been answered that long ago."""
    for lock in files(".lock"):
        lock.write_text(str(time.time() - seconds))
    for file in files():
        kept = json.loads(file.read_text())
        file.write_text(json.dumps(kept | {k: kept[k] - seconds for k in ("tried", "answered") if k in kept}))


DONE, FAILED, SKIPPED, RUNS = ("COMPLETED", "SUCCESS"), ("COMPLETED", "FAILURE"), ("COMPLETED", "SKIPPED"), ("IN_PROGRESS", "")


@pytest.mark.parametrize("pulls, said", [
    ([], "no PR"),
    ([pull()], "#12 open"),
    ([pull(checks=[DONE, SKIPPED])], "#12 open, checks passed"),
    ([pull(checks=[DONE, RUNS])], "#12 open, checks running"),
    ([pull(checks=[RUNS, FAILED, DONE])], "#12 open, checks failed"),
    ([pull(draft=True, checks=[DONE])], "#12 draft, checks passed"),
    ([pull(state="MERGED", checks=[FAILED])], "#12 merged"),
    ([pull(state="CLOSED", draft=True)], "#12 closed"),
    ([pull(14, "CLOSED"), pull(12), pull(9, "MERGED")], "#12 open"),
    ([pull(9, "CLOSED"), pull(14, "MERGED")], "#14 merged"),
    ([pull(owner="stranger", crossing=True)], "no PR")])
def test_the_pull_request_and_its_checks(shop, github, pulls, said):
    github.says(*pulls)
    assert answered(shop) == said


def test_before_the_first_answer_it_says_that_it_asks(shop, github, monkeypatch):
    monkeypatch.setattr(branch_state, "start", lambda asked: None)
    assert f"\033[38;5;{GRAY}masking\033[0m" in colored(shop)


def test_a_merged_pull_request_does_not_speak_for_newer_commits(shop, github, tmp_path):
    github.says(pull(7, "MERGED"))
    assert answered(shop) == "#7 merged"
    commit(shop, "after the merge")
    assert (item(shop, "remote"), item(shop, "github")) == ("↑1", "#7 merged"), "what is not pushed, remote says"
    git(shop, "push", "-q", str(tmp_path / "remote.git"), "HEAD:cart")
    git(shop, "update-ref", "refs/remotes/origin/cart", "HEAD")
    assert (item(shop, "remote"), item(shop, "github")) == ("in sync", "#7 merged, newer commits")
    git(shop, "update-ref", "-d", "refs/remotes/origin/cart")
    assert (item(shop, "remote"), item(shop, "github")) == ("gone", "#7 merged, newer commits"), "they are nowhere else"
    git(shop, "reset", "-q", "--hard", "HEAD~1")
    assert (item(shop, "remote"), item(shop, "github")) == ("gone", "#7 merged")


def test_checks_of_an_older_commit_are_not_shown_for_the_new_one(shop, github):
    github.says(pull(checks=[DONE]))
    assert answered(shop) == "#12 open, checks passed"
    commit(shop, "two")
    assert item(shop, "github") == "#12 open, checks passed", "it is not pushed yet"
    git(shop, "update-ref", "refs/remotes/origin/cart", "HEAD")
    assert f"\033[38;5;{GRAY}mchecks outdated\033[0m" in colored(shop)
    aged(61)
    github.says(pull(checks=[RUNS]))
    assert answered(shop) == "#12 open, checks running"
    github.says(pull())
    aged(61)
    assert answered(shop) == "#12 open"
    commit(shop, "three")
    git(shop, "update-ref", "refs/remotes/origin/cart", "HEAD")
    assert item(shop, "github") == "#12 open", "nothing was said of checks, so nothing is outdated"


def test_a_commit_that_is_only_on_github(shop, github):
    """Pushed from elsewhere and not fetched here: the checks are those of the pull request all the same."""
    github.says(pull(checks=[DONE]) | {"headRefOid": "ab" * 20})
    assert answered(shop) == "#12 open, checks passed"
    aged(61)
    github.says(pull(state="MERGED") | {"headRefOid": "ab" * 20})
    assert answered(shop) == "#12 merged, at another commit"


def test_the_newest_run_of_a_check_counts():
    def run(conclusion, began, ended="", name="test", flow="CI"):
        return {"__typename": "CheckRun", "name": name, "workflowName": flow, "conclusion": conclusion, "status": "COMPLETED" if conclusion else "QUEUED",
                "startedAt": f"2026-12-28T{began}:00Z", "completedAt": f"2026-12-28T{ended}:00Z" if ended else "0001-01-01T00:00:00Z"}
    failed, passed = run("FAILURE", "01:00", "01:10"), run("SUCCESS", "02:00", "02:10")
    assert branch_state.checks([failed, passed]) == branch_state.checks([passed, failed]) == "passed"
    assert branch_state.checks([run("SUCCESS", "01:00", "01:10"), run("FAILURE", "02:00", "02:10")]) == "failed"
    assert branch_state.checks([failed, run("", "02:00")]) == "running"
    assert branch_state.checks([failed, run("", "02:00") | {"startedAt": "0001-01-01T00:00:00Z"}]) == "running", "it has not begun"
    assert branch_state.checks([failed, passed | {"workflowName": "Docs"}]) == branch_state.checks([failed, passed | {"name": "lint"}]) == "failed"
    # A push and its pull request start the same workflow side by side. gh tells them apart by the event, which it does not hand on.
    assert branch_state.checks([failed, run("SUCCESS", "01:01", "01:09")]) == "failed"
    old, new = ({"__typename": "StatusContext", "context": "ci/x", "state": state, "startedAt": f"2026-12-28T{began}:00Z"}
                for state, began in (("FAILURE", "01:00"), ("SUCCESS", "02:00")))
    assert branch_state.checks([new, old]) == "passed"


def test_an_answer_that_was_cut_off_does_not_say_there_is_none(shop, github):
    strangers = [pull(n, owner="stranger", crossing=True) for n in range(branch_state.LIMIT)]
    github.says(*strangers)
    assert answered(shop) == "-"
    assert f"--limit {branch_state.LIMIT} " in github.asked()[0]
    aged(61)
    github.says(*strangers[1:], pull(3))
    assert answered(shop) == "#3 open"


def test_a_strangers_branch_does_not_show_the_pull_request_of_ours(shop, github):
    git(shop, "config", "branch.cart.merge", "refs/pull/3/head")
    assert item(shop, "remote") == "-" and item(shop, "github") is None
    git(shop, "config", "branch.cart.merge", "refs/heads/patch")
    git(shop, "config", "branch.cart.remote", "https://github.com/stranger/shop.git")
    assert item(shop, "remote") == "-" and item(shop, "github") is None
    time.sleep(0.3)
    assert not github.asked()


def test_a_check_that_another_run_replaced_does_not_count():
    old = {"__typename": "CheckRun", "name": "test", "workflowName": "CI", "status": "COMPLETED", "conclusion": "CANCELLED"}
    assert branch_state.checks([old, old | {"conclusion": "SUCCESS"}]) == "passed"
    assert branch_state.checks([old, old]) == "failed", "and none came after them"
    assert branch_state.checks([old, old | {"name": "lint", "conclusion": "SUCCESS"}]) == "failed"
    assert branch_state.checks([{"__typename": "StatusContext", "context": "ci/x", "state": "PENDING"}]) == "running"
    assert branch_state.checks([{"__typename": "StatusContext", "context": "ci/x", "state": "ERROR"}]) == "failed"
    assert branch_state.checks([]) == branch_state.checks(None) == ""


@pytest.mark.parametrize("url, repo", [
    ("git@github.com:you/shop.git", "you/shop"), ("https://github.com/You/Shop", "you/shop"), ("https://x:tok@github.com/you/shop.git/", "you/shop"),
    ("ssh://git@github.com/you/shop.js.git", "you/shop.js"), ("ssh://git@ssh.github.com:443/you/shop.git", "you/shop"),
    ("git@gitlab.com:you/shop.git", ""), ("https://github.com.evil.example/you/shop", ""), ("https://evil.example/github.com/you/shop", ""),
    ("/srv/github.com/you/shop", ""), ("git@github.com:you/shop.git\n--x", ""), ("", "")])
def test_which_addresses_are_on_github(url, repo):
    assert branch_state.repository(url) == repo


def test_the_question_goes_to_the_repository_gh_would_take():
    held = {"remote.origin.url": "git@github.com:me/shop", "remote.upstream.url": "https://github.com/them/shop"}
    assert branch_state.question(held, "origin", "fix") == ("them/shop", "me", "fix"), "a fork, with a remote for the original"
    assert branch_state.question(held | {"remote.origin.gh-resolved": "base"}, "origin", "fix") == ("me/shop", "", "fix")
    assert branch_state.question(held | {"remote.origin.gh-resolved": "Others/shop"}, "origin", "fix") == ("others/shop", "me", "fix")
    assert branch_state.question({"remote.origin.url": "git@github.com:me/shop"}, "https://github.com/friend/shop", "fix") == ("me/shop", "friend", "fix")
    assert branch_state.question({"remote.origin.url": "/srv/shop"}, "origin", "fix") is None
    assert branch_state.question(held, "", "fix") is None, "the branch is not on a remote"


def test_a_fork_shows_its_own_pull_request_and_no_other(shop, github):
    git(shop, "remote", "add", "upstream", "https://github.com/them/shop")
    github.says(pull(7), pull(8, owner="stranger", crossing=True), pull(9, owner="You", crossing=True))
    assert answered(shop) == "#9 open"
    assert "-R github.com/them/shop" in github.asked()[0] and "--head=cart" in github.asked()[0]


def test_nothing_is_asked_for_a_branch_that_is_not_on_github(shop, github):
    git(shop, "switch", "-q", "-c", "1234", "--no-track")
    assert item(shop, "remote") == "not pushed" and item(shop, "github") is None
    git(shop, "switch", "-q", "-c", "fix", "--track", "origin/main")
    assert item(shop, "github") is None, "that would be the pull request of main"
    git(shop, "switch", "-q", "cart")
    git(shop, "remote", "set-url", "origin", "git@gitlab.com:you/shop.git")
    assert item(shop, "github") is None
    time.sleep(0.3)
    assert not github.asked() and not files(".lock")


def test_the_bar_does_not_wait_for_a_slow_gh(shop, github, tmp_path):
    def drawn():
        """The bar as the program of this checkout draws it, and how long that took. A `ww` on PATH can be another one."""
        began = time.monotonic()
        said = subprocess.run([sys.executable, "-c", "from ww.start import main; main()", "statusline", "draw"],
                              input=json.dumps({"workspace": {"current_dir": str(shop)}}), capture_output=True, text=True,
                              env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")}).stdout
        return bare(said), time.monotonic() - began

    answered(shop)
    aged(100)
    settings.set_user("statusline.github", False)
    usual = drawn()[1]  # a busy machine starts the program slowly
    settings.set_user("statusline.github", True)
    github.script(f'echo $$ > "{tmp_path}/pid"\nexec sleep 10')
    said, took = drawn()
    assert "github: " in said and took < usual + 5, "its output is closed too, or Claude Code would wait for it"
    until = time.monotonic() + 10
    while not (tmp_path / "pid").exists() or not (tmp_path / "pid").read_text().strip():
        assert time.monotonic() < until
        time.sleep(0.02)
    os.kill(int((tmp_path / "pid").read_text()), 9)


def test_many_drawings_within_a_minute_start_one_question(shop, github, tmp_path):
    git(shop, "worktree", "add", "-q", "--force", str(tmp_path / "again"), "cart")
    held = branch_state.remotes(draw_status.git(str(shop), *branch_state.REMOTES))
    asked = branch_state.question(held, "origin", "cart")
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(lambda _: branch_state.start(asked), range(60)))
    until = time.monotonic() + 20
    while not files():
        assert time.monotonic() < until, "nobody asked"
        time.sleep(0.02)
    assert item(tmp_path / "again", "github") == "no PR"
    colored(shop)
    time.sleep(0.5)
    assert len(github.asked()) == 1 and len(files()) == 1
    aged(61)
    answered(shop)
    assert len(github.asked()) == 2


def test_a_gh_that_hangs_is_stopped_with_all_it_started(shop, github, tmp_path, monkeypatch):
    github.script(f'sleep 30 &\necho $! > "{tmp_path}/pid"\nsleep 30')
    monkeypatch.setattr(branch_state, "ANSWER_SECONDS", 0.5)
    places.mkdir(places.folder() / "analytics" / "github")
    began = time.monotonic()
    branch_state.ask(("you/shop", "", "cart"))
    assert time.monotonic() - began < 5
    kept = json.loads(files()[0].read_text())
    assert kept["failed"] and "answered" not in kept
    assert gone(int((tmp_path / "pid").read_text()))


def gone(pid):
    for _ in range(100):
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
        if not state or state.startswith("Z"):
            return True
        time.sleep(0.05)
    return False


@pytest.mark.parametrize("kill", [signal.SIGTERM, signal.SIGKILL])
def test_gh_does_not_outlive_the_process_that_asks(shop, github, tmp_path, kill):
    github.script(f'sleep 30 &\necho $PPID $$ $! > "{tmp_path}/pids.new"\nmv "{tmp_path}/pids.new" "{tmp_path}/pids"\nsleep 30')
    colored(shop)
    until = time.monotonic() + 20
    while not (tmp_path / "pids").exists():
        assert time.monotonic() < until, "nobody asked"
        time.sleep(0.02)
    asker, *others = map(int, (tmp_path / "pids").read_text().split())
    os.kill(asker, kill)
    assert [gone(pid) for pid in others] == [True, True]


def test_an_old_answer_is_gray_and_says_its_age(shop, github):
    github.says(pull(checks=[DONE]))
    assert answered(shop) == "#12 open, checks passed"
    assert f"\033[38;5;{GRAY}m#12 open" not in colored(shop)
    aged(59)  # nobody asks again yet
    assert item(shop, "github") == "#12 open, checks passed"
    aged(601)
    for lock in files(".lock"):
        lock.write_text(str(time.time()))
    assert f"\033[38;5;{GRAY}m#12 open, checks passed (11m ago)\033[0m" in colored(shop)


@pytest.mark.parametrize("how", ["missing", "not logged in", "no json", "another shape", "a number that is text"])
def test_after_a_failure_the_answer_is_gray(shop, github, how):
    github.says(pull())
    assert answered(shop) == "#12 open"
    aged(120)
    if how == "missing":
        github.gone()
    else:
        github.script({"not logged in": "echo 'To get started, run: gh auth login' >&2; exit 4", "no json": "echo hello",
                       "another shape": "echo '{\"message\": \"x\"}'",
                       "a number that is text": "echo '[{\"number\": \"\\u001b[2J\", \"state\": \"OPEN\"}]'"}[how])
    assert answered(shop) == "#12 open (2m ago)"
    assert f"\033[38;5;{GRAY}m#12 open (2m ago)" in colored(shop)


def test_without_any_answer_it_says_so(shop, github):
    github.script("exit 1")
    assert re.fullmatch(r"no answer \(\d+s ago\)", answered(shop))
    assert f"\033[38;5;{GRAY}mno answer" in colored(shop)


def test_gh_can_ask_nothing_and_has_no_terminal(shop, github, tmp_path, monkeypatch):
    monkeypatch.setenv("GH_FORCE_TTY", "1")
    github.script(f'env > "{tmp_path}/env"\nif read x; then echo typed; fi\n(: < /dev/tty) 2>/dev/null && echo terminal\necho "[]"')
    assert answered(shop) == "no PR"
    given = (tmp_path / "env").read_text()
    assert "GH_PROMPT_DISABLED=1" in given and "GH_FORCE_TTY" not in given


def test_the_file_is_the_users_alone_and_holds_no_password(shop, github):
    before = os.umask(0)
    try:
        github.says(pull() | {"title": "a secret title"})
        answered(shop)
    finally:
        os.umask(before)
    folder = files()[0].parent
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    held = list(folder.iterdir())
    assert {f.suffix for f in held} == {".json", ".lock"} and all(stat.S_IMODE(f.stat().st_mode) == 0o600 for f in held)
    assert not any(word in f.read_text() + f.name for f in held for word in ("pass-word", "secret", "cart"))
    assert "pass-word" not in github.asked()[0]


@pytest.mark.parametrize("text", ["", "[]", "3", '{"answered": "x"}', '{"answered": 1e999, "tried": 1}', '{"answered": 1, "tried": 1, "number": "\\u001b[2J", "state": "open"}',
                                  '{"answered": 1, "tried": 1}', '{"answered": 1, "tried": 1, "number": 3, "state": "merged", "checks": "", "commit": "--all"}', '{"answered": 1, "tried": 1, "number": 3, "state": "\\u001b[2J"}', '{"answered": 1, "tried": 1, "number": 3, "state": ["open"]}'])
def test_a_damaged_file_does_no_harm(shop, github, text):
    answered(shop)
    files()[0].write_text(text)
    said = colored(shop)
    assert "github: " in bare(said) and "\033[2J" not in said and "[2J" not in bare(said)
    files(".lock")[0].write_text("no time")
    assert answered(shop) == "no PR", "and it is asked again"


def test_the_name_of_a_branch_is_never_a_path(shop, github):
    name = "a/$(touch${IFS}y)&#12"
    git(shop, "switch", "-q", "-c", name, "--no-track")
    git(shop, "update-ref", f"refs/remotes/origin/{name}", "HEAD")
    assert answered(shop) == "no PR"
    assert f"--head={name} " in github.asked()[0]
    assert re.fullmatch(r"[0-9a-f]+\.json", files()[0].name)


def test_with_the_setting_off_gh_is_never_started(shop, github):
    settings.set_user("statusline.github", False)
    assert item(shop, "github") is None and item(shop, "remote") == "in sync"
    time.sleep(0.5)
    assert not github.asked() and not files(".lock")


@pytest.mark.parametrize("text", ['{"statusline": {"github": false}', '{"statusline": {"github": "flase"}}', '{"statusline": false}', "[]"])
def test_a_setting_that_cannot_be_read_does_not_switch_it_on(shop, github, text):
    places.mkdir(settings.user_file().parent)
    settings.user_file().write_text(text)
    assert item(shop, "github") is None
    settings.user_file().write_text('{"something": {"else": 1}}')
    assert item(shop, "github") is not None, "what is wrong with another setting changes nothing"


def test_a_failed_write_leaves_nothing(shop, github, monkeypatch):
    answered(shop)
    before = sorted(files()[0].parent.iterdir())

    def full(*_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(os, "replace", full)
    with pytest.raises(OSError):
        branch_state.ask(("you/shop", "", "cart"))
    assert sorted(files()[0].parent.iterdir()) == before


def test_answer_times_ignores_a_file_removed_after_listing(tmp_path, monkeypatch):
    kept = tmp_path / "kept.json"
    gone = tmp_path / "gone.json"
    gone.touch()
    kept.touch()

    def listed():
        paths = sorted(tmp_path.glob("*.json"))
        gone.unlink()
        return paths

    monkeypatch.setattr(sys.modules[__name__], "files", listed)
    assert answer_times() == {kept: kept.stat().st_mtime_ns}


def test_the_files_of_a_branch_nobody_shows_any_more_are_removed(shop, github):
    answered(shop)
    aged(61)
    folder = files()[0].parent
    left = [folder / name for name in ("a" * 32 + ".json", "a" * 32 + ".lock", ".answer.x")]
    recent = folder / ("b" * 32 + ".json")
    for file in (*left, recent):
        file.touch()
    for file, days in [(file, 8) for file in left] + [(recent, 6)]:
        os.utime(file, (time.time() - days * 86400,) * 2)
    answered(shop)
    until = time.monotonic() + 20
    while any(file.exists() for file in left):
        assert time.monotonic() < until, "old cache files were not removed"
        time.sleep(0.02)
    assert recent.exists() and len(list(folder.iterdir())) == 3


# ── speed and safety (TST-L) ────────────────────────────────────────────────


def test_a_git_that_never_answers(shop, tmp_path, monkeypatch):
    slow = tmp_path / "slow"
    slow.mkdir()
    (slow / "git").write_text("#!/bin/sh\nexec sleep 5\n")
    (slow / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{slow}:{os.environ['PATH']}")
    monkeypatch.setattr(draw_status, "GIT_SECONDS", 0.3)
    began = time.monotonic()
    said = bare(colored(shop))
    assert time.monotonic() - began < 3
    for name in ("branch", "remote", "local_change", "last_commit"):
        assert re.search(rf"{name}: -( |$)", said, re.M), name


def test_a_repository_with_too_many_files_still_shows_the_branch(shop, tmp_path, monkeypatch):
    tools = tmp_path / "tools"
    tools.mkdir()
    real = shutil.which("git")
    (tools / "git").write_text(f'#!/bin/sh\ncase "$*" in *porcelain*) exec sleep 5;; esac\nexec "{real}" "$@"\n')
    (tools / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    monkeypatch.setattr(draw_status, "GIT_SECONDS", 1.0)
    monkeypatch.setattr(branch_state, "start", lambda asked: None)
    git(shop, "remote", "set-url", "origin", "git@github.com:you/shop")
    said = bare(colored(shop))
    assert "github: asking " in said, "the pull request does not depend on the files"
    assert "branch: cart " in said and "local_change: - " in said and "remote: - " in said and "last_commit: one " in said


def test_a_pushed_branch_without_upstream_keeps_its_count_after_status_timeout(shop, monkeypatch):
    git(shop, "branch", "--unset-upstream")
    commit(shop, "two")
    tip = git(shop, "rev-parse", "refs/remotes/origin/cart")
    real_git = draw_status.git
    selected = []

    def timeout(folder, *args, **kwargs):
        if args[0] == "status":
            return None
        return real_git(folder, *args, **kwargs)

    def github(remote, folder, commit):
        selected.append((remote, commit))
        return ""

    monkeypatch.setattr(draw_status, "git", timeout)
    monkeypatch.setattr(branch_state, "question", lambda held, remote, branch: remote)
    monkeypatch.setattr(draw_status, "github", github)
    assert item(shop, "remote") == "↑1"
    rows = draw_status.status_rows({"client": "codex", "cwd": str(shop)}, Path.home(), None, None)
    assert "📡 remote: ↑1" in [bare(field) for field in rows[2]]
    assert selected == [("origin", tip), ("origin", tip)]


def test_a_commit_at_the_same_moment_does_not_fail(shop):
    (shop / "a").write_text("0")
    git(shop, "add", "a")
    commit(shop)
    stop, errors = threading.Event(), []

    def drawing():
        while not stop.is_set():
            draw_status.draw({"workspace": {"current_dir": str(shop)}}, Path.home(), 0, 200_000)

    beside = threading.Thread(target=drawing)
    beside.start()
    try:
        for n in range(1, 60):
            (shop / "a").write_text(str(n))
            os.utime(shop / "a", (n + 1, n + 1))
            try:
                git(shop, "commit", "-qam", str(n))
            except subprocess.CalledProcessError as error:
                errors.append(error.stderr)
    finally:
        stop.set()
        beside.join()
    assert errors == []
