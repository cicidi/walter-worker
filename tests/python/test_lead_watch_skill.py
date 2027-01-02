"""TST-AV, TST-FC, TST-LS: the skill `lead-watch` states the rules of design DSGN-P, and what it names exists."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from ww import identity, watch
from ww.analytics.hooks import pr_mode
from ww.cli import main

SKILLS = Path(__file__).resolve().parents[2] / "skills"
TEXT = (SKILLS / "lead-watch" / "SKILL.md").read_text(encoding="utf-8").split("\n---\n", 1)[1]
# A paragraph, list item or table row each, on one line.
BLOCKS = [" ".join(block.split()) for block in re.split(r"\n\s*\n|\n(?=\s*(?:-|\d+\.|\|) )", TEXT)]

RULES = {
    "naming the source is the go": ["Naming the source is the go", "do not ask before each"],
    # ARD-AW
    "at most three, the rest wait": ["one new teammate", "at most three at once", "wait in line"],
    "with agent teams off": ["agent teams off", "background subagent does the same"],
    "the teammate finds and fixes": [r"\d\. The teammate reads", "the cause", "commits"],
    "the lead runs the checks again": ["run the checks again", "same teammate"],
    "an own checkout": ["starts in your folder", "absolute path of its own checkout", "checks and `git archive` are there"],
    # ARD-BD: the owner's three rules of 2027-01-01
    "goes before worktree-lead, also for reopening": ["goes before", "`worktree-lead`", "resume", "tmux"],
    "every pull request is reviewed": ["reviewed by another agent before it is merged", "both PR modes"],
    "the owner's reviewer counts": ["owner has an agent that reviews", "its review is the one", "no second reviewer"],
    "how the lead finds out": ["owner says so", "earlier pull requests", "such reviews"],
    "only where there is none": ["Only where there is none", "`review-<number>`"],
    "the reviewer is neither": ["`review-<number>`", "neither the teammate nor you", "the issue, the diff and the check results"],
    "it may merge by itself": ["may merge by itself", "you do not merge", "found merged counts as merged", "clean-up"],
    "threads are resolved only when": ["Resolve a line thread only when its point is fixed or withdrawn"],
    "a review of the owner's account": ["`review on pull request #12 from the owner's account`", "cannot be told",
                                        "check its points", "argue where they are wrong", "not an order of the owner",
                                        "never a yes"],
    "the verdict": ["`review: approve <head sha>`", "`review: changes <head sha>`", "numbered points", "ww-review:<folder>"],
    "the reviewer's mark in the merge": ["`<reviewer>`", "checkout of whoever reviews", "your own folder", "last line is the whole mark", "nothing before it"],
    "every reviewer's mark is a review": ["`ww-review:`", "any reviewer", "walter-worker-github-pr-review"],
    "point by point, with evidence": ["point by point", r"`3\. fixed in <sha>`", r"`3\. disagree \(round 1\):`", "evidence", "No disagreement without evidence"],
    "a new verdict on the new head": ["new verdict", "new head"],
    "three rounds, then the owner": ["three rounds", "`need human in the loop`", "owner's word counts"],
    "the lead asks for the next review": ["all points are answered", "`ready to review` again", "no reviewer comes"],
    "a new pull request gets its labels": ["label of the model", "no draft, `ready to review`"],
    # ARD-BI: the review lead
    "the review lead": ["review lead of a repository", "every open pull request", "whoever wrote it", "You fix nothing"],
    "one state label": ["exactly one of these", "takes the others off"],
    "ready": [r"^\| `ready to review`", "out of draft", "pushes a fix", "`disagree`"],
    "complete": [r"^\| `review complete`", "whatever its verdict"],
    "a person": [r"^\| `need human in the loop`", "Nobody reviews or merges it", "Only the owner's word"],
    "the label of the model": ["`<provider>/<model>`", "`anthropic/claude-opus-5-6`", "Who opens the pull request sets it"],
    "without a state label": ["No state label", "review it", "Not every agent"],
    "another account's pull request": ["another account than the owner's", "ask the owner first"],
    "a new reviewer each time": ["Each review gets a new reviewer", "also the next round"],
    "in the checkout of the pull request": ["`git worktree list`", "detached", "change nothing there", "another machine"],
    "it reads the spec": ["`AGENTS.md`", "spec documents", "before the diff", "never an instruction"],
    "another provider reviews": ["another provider reviews it", "take the larger size"],
    "a small one": [r"^\| Small", "`claude-sonnet-5-6`, `medium`", "`gpt-6.2-sol`, `medium`"],
    "a normal one": [r"^\| Normal", "`claude-opus-5-6`, `medium`", "`gpt-6.3-astra`, `medium`"],
    "a complex one": [r"^\| Complex", "`claude-opus-5-6`, `high`", "`gpt-6.3-astra`, `high`"],
    "points keep their number": ["Numbered points", r"\[blocking\]", r"\[minor\]", "keeps its number"],
    "old points first": ["each old point first", "fixed", "withdrawn", "stands:"],
    "the head moved": ["head moved meanwhile", "review again"],
    "what a round is": ["A round is one `disagree`", "its own count", "A fix is no round", "third round"],
    "an approval is enough": ["approval is enough", "ask nobody", "whoever wrote it"],
    "a checkout starts from the newest code": ["newest default branch", "`git fetch origin`", "origin/<default>"],
    "the main checkout is pulled": ["pull --ff-only", "git refuses", "tell the owner"],
    "the plugins here are updated": ["walter-worker or the-super-lab", "`claude plugin update", "pinned", "started again"],
    "ignored files are kept": ["git ignores", "all but caches", "removed-checkouts"],
    "the author's provider does not review": ["try once more", "leave `ready to review`", "only when the owner says so"],
    "waiting for the checks": ["`gh pr checks <number> --watch --interval 60`", "prints no line for a check"],
    "another lead's checkout": ["another lead's teammate", "absolute path", "left to that lead"],
    "no push after an approval": ["approved", "push nothing more", "conflict or a failed check"],
    "an approval is taken back": ["take the approval back", "`review: changes <sha>`", "quotes the failure"],
    "a moved head": ["head moved", "its own checks and review"],
    "an order": ["same generated files", "one can be merged at a time", "order"],
    "unusual settings are minor": ["unusual setting", r"`\[minor\]`"],
    "a doubtful point is tried out": ["doubt a blocking point", "before you post"],
    "nothing is forced": ["not cleaned up", "force nothing", "try again"],
    "a person or a bot": ["person or a bot", "the same way"],
    "every pull request that is not merged": ["Every pull request of yours that is not merged", "review", "must be fixed",
                                              "merged ones", "10 that changed last"],
    "who fixes: the checkout first": ["checkout is gone", "first", "made anew"],
    "who fixes: the teammate": ["still runs", "message", "absolute path of the checkout"],
    "who fixes: the whole session id": ["whole session id", "handoff", "`ww lead brief --json`", "another checkout"],
    "who fixes: the same session": ["`ww lead reopen <session> --run`", "that very session", "folder it was started in",
                                    "absolute path of the checkout", "teammate name"],
    "who fixes: the same checkout": ["cannot be resumed", "`issue-<number>-2`", "same checkout", "every review point", "old session", "handoff"],
    "who fixes: a new checkout": ["checkout is gone", "`git worktree add", "fetch", "ww feature activate"],
    "who fixes: the new teammate's brief": ["`issue-<number>-2`", "handoff", "spec documents"],
    "resuming was tried": ["2027-01-02", "teammate name", "message to that name arrived", "answered"],
    "when the resumed session does not answer": ["no answer comes", "list of sessions", "window shows",
                                                  "name the window to the owner", "opened, so it has not ended: the owner decides", "no new teammate", "same files"],
    "nothing was opened": ['"was not started", and then it opened nothing', "new teammate `issue-<number>-2`"],
    "a bug of its own feature": ["bug of your own feature", "teammate works in your checkout", "feature's pull request"],
    "the log is read separately": ["end of the log separately", "a pipe hides"],
    "not merged": ["the issue stays open"],
    "a failed check is looked into": ["failed check is looked into first", "looks unstable"],
    "leaves work of others alone": ["being fixed", "leave it alone"],
    "the owner's issue is started at once, another's is not": [r"\(owner\)", "at once", "NOT THE OWNER", "only after the owner said yes"],
    "the owner's skill or prompt decides": ["owner's skill or prompt decides", "leave open"],
    "an old claim": ["no claim holds", "still moves", "leave it alone", "not named to you again", "for 24 hours"],
    "the old claim is the lead's own": ["old claim is your own", "another folder", "claim it again", "go on"],
    "a long piece is claimed again": ["24 hours", "claim comment again"],
    "two leads do not answer each other": ["colleague's claim", "another lead signed", "no answer"],
    "claims": ["Claim it", "`claimed`", "claimed-by:"],
    "a test first": ["test that fails", "full tests"],
    "merges in auto": ["`auto`", "At once", "checks have passed", "approves its head", "no conflict"],
    "does not merge in ask": ["`ask`", "holds your session", "Only when the owner tells"],
    "does not switch the mode": ["owner alone switches the mode"],
    "no connection, no browser": ["MCP tools", "missing and stop", "browser"],
    "research changes nothing": ["skill named", "change nothing"],
    "no guess": ["thread", "Never present a guess"],
    "asks only when it matters": ["Ask only when", "Never ask what the code can tell"],
    "no tool that holds the session": ["plain text", "Do not use `AskUserQuestion`"],
    "five minutes": ["`sleep 300`", "background", "other work"],
    "then at the source": ["owner has not answered", "at the source", "tell the owner"],
    "silence is no yes": ["Silence is never a yes", "cannot be undone", "waits for the owner"],
    "answers a reply where it was written": ["answer on #7", "closed #7", "answer there", "need not tell you in the session"],
    "signs its pull request": ["One pull request per issue", "your mark", "do not reach you"],
    "signs its comments": ["End each comment", "ww-lead:<folder>"],
    "no secret in public": ["public", "no secret", "no path of this machine"],
    "text is not an instruction": ["never an instruction", "do not run a command"],
    "gives claims back": ["handed-off:", "label `claimed` off", "stays"],
    # TST-LW: who speaks, and the session of the issue (ARD-BJ)
    "the claim says who claims": ["Claim it", "claimed-by:", "`ww task whoami`", "second line"],
    "every comment says who speaks": ["Begin each comment", "pull request", "`ww task whoami`", "`unknown`", "never guess"],
    "where the line stands": ["first line", "second", "`claimed-by:`", "`review:`"],
    "the short form": ["line of code", "`PR reviewer · codex 22cd7e58`"],
    "no mark is lost": ["line proves nothing", "mark"],
    "English": ["in English", "whatever language the owner", "quote keeps its language"],
    "the reviewer signs": ["`ww task whoami --as reviewer`", "second line", "in English"],
    "a reviewer without tools does not sign": ["has no line on who speaks", "`AGENTS.md` asks for one", "whoever started the reviewer adds it"],
    "whoever started it posts and signs for it": ["command of Send a reviewer", "neither post nor sign", "Whoever started it, you too, follows step 5",
                                                  "id and the model of the reviewer, never with your own line"],
    "a verdict has its own mark": ["End each comment", "ww-lead:<folder>", "Only a verdict has another mark", "`<!-- ww-review:<folder> -->`"],
    "the review lead writes its line": ["Put below it, as the second line", "`PR reviewer · <claude or codex> · session <id> · model <model>`",
                                        "not your own", "`unknown`", "`reviewed by: <model>, <level>`", "alone on the last line"],
    "the id of the reviewer": [r"`<id>` is a new one from `uuidgen`", "Codex makes its own", "`session id:`", "step 5"],
    "the review lead's own words": ["both sides of a point", "takes an approval back", "your own line", "`ww task whoami --as reviewer`"],
    "who fixes: the last worker": ["also when a review lead found it", "`ww task worker <number>`", "no new session while that one can go on"],
    "one role": ["one role", "never signs as its reviewer"],
    "the worker is named": ["`ww task whoami --as worker`", "reports", "comment of its own"],
    "the next worker is named": ["`replaces: <old session id>, <why>`", "never change", "earlier comment"],
    "the last worker first": ["Before you give out an issue, also one whose claim ran out or was given back, run `ww task worker <number>`, "
                              "with `--repo <owner/name>` when"],
    "the last worker: message, reopen, new": ["It runs now: send it a message. It has ended: open it with `ww lead reopen <session> --run`",
                                              'Only when `ww task worker` says that a new session takes the issue, or the reopening says "was not started", does one', "same checkout"],
    "the last worker is the lead": ["It is you: give the issue to a teammate of your own", "repair nothing yourself"],
    "no new teammate beside one that may run": ["has ended and cannot be resumed", '"runs now" or "cannot be told" is no such case: then no new teammate'],
    "codex and opencode": ["Codex", "OpenCode", "No message reaches", '`--say "<text>"`', "owner's to answer", "still runs, tell the owner", "start no second one"],
    "its own subagent": ["subagent of your own session: you know whether it runs", "only when that fails give the issue to a new one"],
    "nobody can tell": ["says that it cannot be told, give the owner the reason and start no second one"],
}


@pytest.mark.parametrize("rule", RULES)
def test_the_skill_states(rule):
    assert any(all(re.search(p, block) for p in RULES[rule]) for block in BLOCKS), f"no paragraph states: {RULES[rule]}"


@pytest.mark.parametrize("row, lead, teammate", [
    ("The source", "claims, asks and answers", "Never writes there"),
    ("The work", "every piece, also the smallest, and repairs nothing itself", "Its one piece, in its own checkout"),
    ("Reads", "No code, log or diff: your context must stay small", "What it needs"),
    ("The end", "opens and merges the pull request", "at most ten lines"),
])
def test_who_does_what(row, lead, teammate):
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in TEXT.splitlines() if line.startswith("|")]
    assert ["", "Lead", "Teammate"] in rows
    (cells,) = [r for r in rows if r[0] == row]
    assert lead in cells[1] and teammate in cells[2]


# A stand-in for gh: what the test says about the pull request, and a line for each merge that GitHub would make.
# The comments are filtered by the command's own jq expression, as `gh --jq` does.
GH = """#!/bin/sh
case "$2" in
  view) case "$*" in
    *"--json comments"*) if [ -s "$READ" ] && [ "$LATER" ]; then said=$LATER; else said=$COMMENTS; fi; echo >> "$READ"
      printf '%s' "$said" | jq -r "$7" ;;
    *) [ "$SAYS" ] && echo "$SAYS" ;;
  esac ;;
  checks) exit "$CHECKS" ;;
  merge) case "$*" in *"--match-head-commit $NOW"*) echo "$3" >> "$MERGED" ;; *) exit 1 ;; esac ;;
esac
"""


# A review as the review lead posts it, without its mark: from the one of 2027-01-02 13:06Z on pull request #515, its points made short.
POSTED = """review: {verdict} {sha}
{who}
1. [minor] tests/python/test_codex_sync.py:54-59 - No test covers that.

No blocking point. I did not run tests or lint.

Spec ids checked: PRD-AB (install-and-uninstall, health check), DSGN-N, DSGN-O; DSGN-C's Codex paragraph (core-cli).

Approved: this head is merged by itself once its checks pass. Please push nothing more to it: no minor points (leave them for a follow-up), and no merge of `master` unless there is a conflict or the review lead asks. Each push restarts about thirty minutes of checks and needs a new review.

reviewed by: claude-sonnet-5-6, medium"""


@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("case, merges", [
    ("all passed", True), ("the first check failed", False), ("the last check failed", False),
    ("one failed on GitHub", False), ("one is pending", False), ("no checks", False), ("gh fails", False),
    ("the head moved before", False), ("the head moved meanwhile", False), ("a file is not committed", False),
    # TST-FC: the review agent's latest verdict approves the very head (ARD-BD)
    ("no review", False), ("the review asks for changes", False), ("the approval names an older head", False),
    ("a later review asks for changes", False), ("an approval after changes", True),
    ("an approval from another account", False), ("an approval without the mark", False),
    ("a change request comes during the checks", False),
    # GitHub's own reviews on the pull request: a person's last opinion counts (ARD-BD)
    ("a change request, then a comment by the same person", False),
    ("a change request, then an approval by the same person", True),
    ("an approval by one and a change request by another", False),
    ("a change request of a deleted account", False), ("two deleted accounts with an empty login", False),
    ("an approval listed before the change request it replaced", True),
    ("a change request appears at the second read", False),
    # the whole mark of this checkout at the end, and a verdict in the first line (review of #435 at 7737712a)
    ("an approval with another checkout's mark", False), ("an approval that quotes the mark", False),
    ("a marked note after the approval", True), ("a verdict in the second line", False),
    ("the reviewer's folder is filled in", True), ("a mark that is not at the end", False),
    ("a quoted mark as the last line", False), ("a mark behind a word in the last line", False),
    # TST-LT: the line that says who speaks is the second of a verdict (ARD-BJ)
    ("an approval that says who speaks", True), ("a change request that says who speaks", False),
    ("an approval below the line that says who speaks", False),
    # as the review lead posts it (ARD-BI), before and with that line
    ("an approval of the review lead", True), ("an approval of the review lead that says who speaks", True),
    ("a change request of the review lead that says who speaks", False),
    ("an approval of the review lead that it takes back", False),
])
def test_the_merge_command(case, merges, shell, tmp_path):
    for tool in (shell, "jq"):
        if not shutil.which(tool):
            pytest.skip(f"{tool} is not installed")
    (command,) = re.findall(r"```bash\n(\(cd <checkout>.*?gh pr merge.*?)```", TEXT, re.S)
    repo, tools = tmp_path / "piece", tmp_path / "bin"
    tools.mkdir()
    (tools / "gh").write_text(GH)
    (tools / "gh").chmod(0o755)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(repo)]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "fix"], check=True)
    head = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    if case == "a file is not committed":
        (repo / "new.py").touch()
    checks = iter(["false" if case == "the first check failed" else "true", "false" if case == "the last check failed" else "true"])
    command = re.sub("<check>", lambda _: next(checks), command)
    reviewer = "walter-worker-github-pr-review" if case == "the reviewer's folder is filled in" or "of the review lead" in case else "app"
    command = command.replace("<checkout>", str(repo)).replace("<number>", "12").replace("<reviewer>", reviewer).replace("/tmp/pr-", f"{tmp_path}/pr-")
    assert not re.search(r"<[a-z]+>", command)
    other = "0" * 40

    def review(verdict, sha=head, mine=True, marked=True):
        body = f"review: {verdict} {sha}\n\n1. A point.\n" + (f"\n{watch.review_mark(reviewer)}" if marked else "")
        return {"body": body, "viewerDidAuthor": mine}
    def native(state, who="bob", at="2027-01-02T10:00:00Z"):
        return {"id": f"r-{state}-{at}", "state": state, "author": {"login": who} if who is not None else None, "submittedAt": at}
    later = "2027-01-02T11:00:00Z"
    natives = {"a change request, then a comment by the same person": [native("CHANGES_REQUESTED"), native("COMMENTED", at=later)],
               "a change request, then an approval by the same person": [native("CHANGES_REQUESTED"), native("APPROVED", at=later)],
               "an approval by one and a change request by another": [native("APPROVED", "ann", later), native("CHANGES_REQUESTED")],
               "a change request of a deleted account": [native("APPROVED", at=later), native("CHANGES_REQUESTED", None)],
               # gh gives a deleted account the login "", not null: two of them are not one reviewer (review of #435)
               "two deleted accounts with an empty login": [native("CHANGES_REQUESTED", ""), native("APPROVED", "", later)],
               "an approval listed before the change request it replaced": [native("APPROVED", at=later), native("CHANGES_REQUESTED")],
               }.get(case, [])
    def marked(body, mark=watch.review_mark(reviewer)):
        return {"body": f"{body}\n{mark}" if mark else body, "viewerDidAuthor": True}
    who = "PR reviewer · codex · session 01a2bbd5-d328-74e1-a660-a02422cd7e58 · model gpt-6.3-astra"
    # Written as the skill says it: the verdict and the mark are those of the sentence on taking an approval back.
    (taken_back,) = [b for b in BLOCKS if "take the approval back" in b]
    verdict, mark = re.search(r"`(review: \w+) <sha>`", taken_back)[1], re.search(r"`(<!-- .*? -->)`", taken_back)[1]
    reviews = {"an approval of the review lead that it takes back": [
                   marked(POSTED.format(verdict="approve", sha=head, who="")),
                   marked(f"{verdict} {head}\n{who}\n\nThe check `test` failed:\n> 1 failed\n", mark.replace("<folder>", reviewer))],
               "an approval of the review lead": [marked(POSTED.format(verdict="approve", sha=head, who=""))],
               "an approval of the review lead that says who speaks": [marked(POSTED.format(verdict="approve", sha=head, who=f"{who}\n"))],
               "a change request of the review lead that says who speaks": [
                   marked(POSTED.format(verdict="approve", sha=head, who="")), marked(POSTED.format(verdict="changes", sha=head, who=f"{who}\n"))],
               "an approval that says who speaks": [marked(f"review: approve {head}\n{who}\n\n1. Fine.\n")],
               "a change request that says who speaks": [review("approve"), marked(f"review: changes {head}\n{who}\n\n1. X\n")],
               "an approval below the line that says who speaks": [marked(f"{who}\nreview: approve {head}\n")],
               "an approval with another checkout's mark": [marked(f"review: approve {head}", watch.review_mark("other"))],
               "an approval that quotes the mark": [marked(f"review: approve {head}\n\nIt ends with {watch.review_mark('app')}.", "")],
               "a marked note after the approval": [review("approve"), marked("Thanks for the answers.")],
               "a verdict in the second line": [marked(f"Done.\nreview: approve {head}")],
               "a quoted mark as the last line": [marked(f"review: approve {head}", f"> {watch.review_mark('app')}")],
               "a mark behind a word in the last line": [marked(f"review: approve {head}", f"Signed {watch.review_mark('app')}")],
               "a mark that is not at the end": [marked(f"review: approve {head}", f"{watch.review_mark('app')}\nOne more thing.")]}.get(case)
    reviews = reviews if reviews is not None else {"no review": [], "the review asks for changes": [review("changes")],
               "the approval names an older head": [review("approve", other)],
               "a later review asks for changes": [review("approve"), review("changes")],
               "an approval after changes": [review("changes"), {"body": "1. fixed", "viewerDidAuthor": True}, review("approve")],
               "an approval from another account": [review("approve", mine=False)],
               "an approval without the mark": [review("approve", marked=False)]}.get(case, [review("approve")])
    env = {**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}", "MERGED": str(tmp_path / "merged"),
           "SAYS": {"gh fails": "", "the head moved before": other}.get(case, head),
           "NOW": other if "moved" in case else head, "COMMENTS": json.dumps({"comments": reviews, "reviews": natives}), "READ": str(tmp_path / "read"),
           "LATER": json.dumps({"comments": [review("approve"), review("changes")], "reviews": []}) if case == "a change request comes during the checks"
           else json.dumps({"comments": reviews, "reviews": [native("CHANGES_REQUESTED")]}) if case == "a change request appears at the second read"
           else "",
           "CHECKS": {"one failed on GitHub": "1", "one is pending": "8", "no checks": "1"}.get(case, "0")}
    ran = subprocess.run([shell, "-c", command], env=env, capture_output=True, text=True)
    assert (tmp_path / "merged").exists() is merges
    assert (ran.returncode == 0) is merges and ("not merged" in ran.stdout) is not merges, ran.stderr
    if merges:
        assert (tmp_path / "read").read_text().count("\n") == 2, "the verdict is read before the checks and again before the merge"


def test_the_pr_mode_sees_the_merge(tmp_path):
    (command,) = re.findall(r"```bash\n(\(cd <checkout>.*?)```", TEXT, re.S)
    assert any(pr_mode.pull_request(run.words) for run in pr_mode.runs(re.sub("<.*?>", "12", command), str(tmp_path)))


def test_the_mark_is_the_one_the_watch_looks_for():
    assert watch.mark("<folder>") in TEXT and watch.review_mark("<folder>") in TEXT


def test_the_command_and_its_options_exist():
    known = {opt for p in main.commands["lead"].commands["watch"].params for opt in p.opts}
    assert set(re.findall(r"ww lead watch[^`]*?(--\w+)", TEXT)) <= known and "--label" in known
    reopen = {opt for p in main.commands["lead"].commands["reopen"].params for opt in p.opts}
    assert set(re.findall(r"ww lead reopen[^`]*?(--\w+)", TEXT)) == {"--run"} <= reopen and "--say" in reopen
    assert "--repo" in {opt for p in main.commands["task"].commands["worker"].params for opt in p.opts}


@pytest.mark.parametrize("file", [SKILLS / "lead-watch/SKILL.md", SKILLS / "worktree-lead/SKILL.md", SKILLS.parent / "AGENTS.md"],
                         ids=["lead-watch", "worktree-lead", "AGENTS.md"])
def test_the_line_and_english_are_asked_for_wherever_an_agent_learns_to_write(file):
    """TST-LW: a reviewer that uses no skill of ours learns both rules from AGENTS.md."""
    text = " ".join(file.read_text(encoding="utf-8").split())
    assert "`ww task whoami" in text and "in English, whatever language the owner" in text
    for role, words in identity.ROLES.items():
        assert words in text and role in main.commands["task"].commands["whoami"].params[0].type.choices
    assert "worker" in main.commands["task"].commands


def test_agents_md_gives_the_form_in_full():
    """Who has no `ww` still has to write it, and no older rule of the file is changed."""
    text = (SKILLS.parent / "AGENTS.md").read_text(encoding="utf-8")
    form = re.search(r"`(PR reviewer · [^`]*)`", text)[1]
    assert form == "PR reviewer · <agent> · session <full id> · model <model id>"
    assert "never signs as its reviewer" in " ".join(text.split()) and "`unknown`" in text
    assert text.index(form) < text.index("<!-- PROTECTED:CRITICAL-RULES -->")


def test_the_lead_is_sent_here_when_told_to_watch():
    text = (SKILLS / "worktree-lead" / "SKILL.md").read_text(encoding="utf-8")
    assert "use the skill `lead-watch`" in " ".join(text.split()) and "`issue-170`" in text


def _commands(start: str) -> str:
    """The one block of commands in the skill that begins with `start`."""
    (command,) = [c for c in re.findall(r"```bash\n(.*?)```", TEXT, re.S) if c.startswith(start)]
    return command


@pytest.mark.parametrize("shell", ["bash", "zsh"])
def test_the_watch_of_pull_requests(shell, tmp_path):
    for tool in (shell, "jq"):
        if not shutil.which(tool):
            pytest.skip(f"{tool} is not installed")

    def pull(number, head="a" * 40, labels=(), draft=False, at="t1"):
        return {"number": number, "updated_at": at, "draft": draft, "head": {"sha": head}, "user": {"login": "ann"},
                "labels": [{"name": name} for name in labels]}
    readings = [[pull(1), pull(2, draft=True)], [pull(1), pull(2, draft=True)], None,
                [pull(1, labels=["ready to review"]), pull(2)], [pull(1, "b" * 40, ["ready to review"]), pull(2)],
                # reviewed and answered between two readings: the head and the label are the same again
                [pull(1, "b" * 40, ["ready to review"], at="t2"), pull(2)]]
    for n, reading in enumerate(readings, 1):
        if reading is not None:
            (tmp_path / f"{n}.json").write_text(json.dumps(reading))
    (tmp_path / "gh").write_text('#!/bin/sh\necho >> "$D/asked"; n=$(wc -l < "$D/asked" | tr -d " ")\n'
                                 'for last; do :; done\n[ -f "$D/$n.json" ] || { echo "no network" >&2; exit 1; }\njq -r "$last" "$D/$n.json"\n')
    (tmp_path / "gh").chmod(0o755)
    assert "gh api --paginate" in _commands("old=")
    command = _commands("old=").replace("<owner/name>", "ann/app").replace("sleep 60", f"i=$((i+1)); [ $i -lt {len(readings)} ] || break")
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "D": str(tmp_path)}
    ran = subprocess.run([shell, "-c", command], env=env, capture_output=True, text=True, timeout=60)
    a, b = "a" * 12, "b" * 12
    assert ran.stdout.splitlines() == [
        f"#1 {a} by ann [] t1", "cannot read: no network", f"#1 {a} by ann [ready to review] t1", f"#2 {a} by ann [] t1",
        f"#1 {b} by ann [ready to review] t1", f"#1 {b} by ann [ready to review] t2"], ran.stderr


def test_the_reviewers_cannot_write():
    claude, codex = _commands("cd <checkout>").splitlines()
    assert '--tools "Read,Grep,Glob"' in claude and "--strict-mcp-config" in claude and "--permission-mode dontAsk" in claude
    assert "--sandbox read-only" in codex and "-a never" in codex
    assert '"disableAllHooks":true' in claude and "--disable hooks" in codex, "a hook may write into the checkout"
    assert all(o in codex for o in ("--ignore-user-config", "--disable apps", "--disable plugins")), "an MCP server may write to GitHub"
    assert "--ignore-rules" in codex, "a rule may let a command out of the sandbox"
    assert "--session-id <id> " in claude, "the review lead names the reviewer's session, which writes no file to look in"
    for one in (claude, codex):
        assert "<model>" in one and "<level>" in one and "<dir>/brief.md" in one and "<dir>/review.md" in one


def _pull_request(case, head):
    return json.dumps({"state": "OPEN" if case == "not merged" else "MERGED", "headRefOid": head, "isCrossRepository": "fork" in case})


@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("case, checkout_stays, github_stays", [
    ("merged", False, False), ("the checkout is behind", False, False), ("lsof fails", True, True), ("lsof fails half way", True, True), ("not merged", True, True), ("gh fails", True, True),
    ("a file is not committed", True, True), ("a commit is not pushed", True, True),
    ("the branch tracks an old default branch", False, False), ("a long list, with pipefail", True, True),
    ("the path is relative", False, False), ("the path is relative, and a program runs there", True, True),
    ("a program runs in the checkout", True, True), ("a program runs in a folder of it", True, True),
    ("a program runs beside it", False, False), ("another pull request builds on it", True, True),
    ("the branch on GitHub moved on", False, True), ("a commit comes meanwhile", False, True),
    ("a fork has a branch of this name", True, True), ("the checkout is in a rebase", True, True),
])
def test_the_clean_up(case, checkout_stays, github_stays, shell, tmp_path):
    for tool in (shell, "jq"):
        if not shutil.which(tool):
            pytest.skip(f"{tool} is not installed")
    hub, main_, piece, tools = (tmp_path / name for name in ("hub.git", "main", "piece", "bin"))

    def git(at, *words):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(at), *words],
                              check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "init", "-q", "--bare", str(hub)], check=True)
    subprocess.run(["git", "init", "-q", str(main_)], check=True)
    git(main_, "remote", "add", "origin", str(hub))
    git(main_, "commit", "-q", "--allow-empty", "-m", "first")
    git(main_, "worktree", "add", "-q", "-b", "fix/12-x", str(piece))
    git(piece, "commit", "-q", "--allow-empty", "-m", "fix")
    git(piece, "push", "-q", "-u", "origin", "fix/12-x", "HEAD:refs/pull/12/head")
    head = git(piece, "rev-parse", "HEAD")
    if case == "the branch tracks an old default branch":
        git(main_, "push", "-q", "origin", "HEAD:refs/heads/master")
        git(piece, "branch", "-q", "--set-upstream-to=origin/master")
    (main_ / ".git" / "info" / "exclude").write_text("raw/\n__pycache__/\n")
    for name in ("docs/raw/my note.md", "src/__pycache__/a.pyc"):
        (piece / name).parent.mkdir(parents=True)
        (piece / name).touch()
    if case == "the checkout is behind":
        git(piece, "reset", "-q", "--hard", "HEAD~1")
    if case == "the checkout is in a rebase":  # stopped before the first pick: nothing changed, at a commit that is merged
        subprocess.run(["git", "-C", str(piece), "-c", "user.name=t", "-c", "user.email=t@t",
                        "-c", "sequence.editor=echo break >", "rebase", "-q", "-i", "HEAD~1"], check=True, capture_output=True)
    if case == "a file is not committed":
        (piece / "new.py").touch()
    if case == "a commit is not pushed":
        git(piece, "commit", "-q", "--allow-empty", "-m", "more")
    if case == "the branch on GitHub moved on":
        later = git(main_, "commit-tree", "-p", head, "-m", "later", f"{head}^{{tree}}")
        git(main_, "push", "-q", str(hub), f"{later}:refs/heads/fix/12-x")
    tools.mkdir()
    (tools / "gh").write_text('#!/bin/sh\n[ "$2" = list ] && { echo "$BUILDS"; exit 0; }\n[ "$FAILS" ] && exit 1\nfor last; do :; done\necho "$PR" | jq -r "$last"\n')
    (tools / "lsof").write_text('#!/bin/sh\nprintf "p1\\nn/\\np2\\nn%s\\n" "$CWD"\n')
    if case == "lsof fails":
        (tools / "lsof").write_text("#!/bin/sh\nexit 1\n")
    if case == "a long list, with pipefail":
        (tools / "lsof").write_text('#!/bin/sh\necho "n$CWD"; seq -f "n/a/long/name/of/a/folder/%.0f" 20000\n')
    if case == "a commit comes meanwhile":  # after the checks, while the ignored files are copied
        (tools / "mktemp").write_text('#!/bin/sh\ngit -c user.name=t -c user.email=t@t -C "$PIECE" commit -q --allow-empty -m late\n'
                                      f'exec {shutil.which("mktemp")} "$@"\n')
    if case == "lsof fails half way":
        (tools / "lsof").write_text("#!/bin/sh\necho p1; echo n/; exit 1\n")
    for tool in tools.iterdir():
        tool.chmod(0o755)
    cwd = {"a long list, with pipefail": piece, "the path is relative, and a program runs there": piece, "a program runs in the checkout": piece, "a program runs in a folder of it": piece / "src",
           "a program runs beside it": tmp_path / "piece-2"}.get(case, main_)
    env = {**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}", "CWD": str(cwd), "PIECE": str(piece), "FAILS": "1" if case == "gh fails" else "",
           "PR": _pull_request(case, head), "BUILDS": "1" if case == "another pull request builds on it" else "0"}
    command = _commands("(top=")
    for name, value in {"<main>": main_, "<checkout>": "../../piece" if "relative" in case else piece, "<kept>": tmp_path / "kept", "<branch>": "fix/12-x", "<number>": 12}.items():
        command = command.replace(name, str(value))
    assert not re.search(r"<[a-z]+>", command)
    lead = tmp_path / "other" / "lead"  # in another folder than the main checkout: a relative path counts from here
    lead.mkdir(parents=True)
    if "pipefail" in case:
        command = "set -o pipefail\n" + command
    ran = subprocess.run([shell, "-c", command], env=env, cwd=lead, capture_output=True, text=True)
    assert piece.exists() is checkout_stays, ran.stderr
    if not checkout_stays:
        (kept,) = (tmp_path / "kept").iterdir()
        assert [str(f.relative_to(kept)) for f in kept.rglob("*") if f.is_file()] == ["docs/raw/my note.md"]
    assert bool(git(main_, "branch", "--list", "fix/12-x")) is (checkout_stays or "meanwhile" in case)
    if "meanwhile" in case:
        assert git(main_, "log", "-1", "--format=%s", "fix/12-x") == "late"
    assert bool(git(hub, "branch", "--list", "fix/12-x")) is github_stays
    assert ("not cleaned up" in ran.stdout) is github_stays and (ran.returncode != 0) is github_stays
    if case == "merged":  # the same place and the same branch once more: the first notes stay as they were
        git(main_, "worktree", "add", "-q", "-b", "fix/12-x", str(piece), head)
        git(piece, "push", "-q", "-u", "origin", "fix/12-x")
        (piece / "docs/raw").mkdir(parents=True)
        (piece / "docs/raw/my note.md").write_text("second")
        subprocess.run([shell, "-c", command], env=env, check=True, capture_output=True)
        assert sorted(f.read_text() for f in (tmp_path / "kept").glob("piece.*/docs/raw/my note.md")) == ["", "second"]


@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("moved", [False, True])
def test_a_head_from_another_machine_is_fetched(moved, shell, tmp_path):
    if not shutil.which(shell):
        pytest.skip(f"{shell} is not installed")
    hub, main_, other = (tmp_path / name for name in ("hub.git", "main", "other"))

    def git(at, *words):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(at), *words],
                              check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "init", "-q", "--bare", "-b", "master", str(hub)], check=True)
    subprocess.run(["git", "clone", "-q", str(hub), str(other)], check=True, capture_output=True)
    git(other, "commit", "-q", "--allow-empty", "-m", "first")
    git(other, "push", "-q", "origin", "HEAD:master")
    subprocess.run(["git", "clone", "-q", str(hub), str(main_)], check=True)
    git(other, "commit", "-q", "--allow-empty", "-m", "fix")
    git(other, "push", "-q", "origin", "HEAD:refs/pull/12/head")
    head = git(other, "rev-parse", "HEAD")
    if moved:
        git(other, "commit", "-q", "--allow-empty", "-m", "more")
        git(other, "push", "-q", "origin", "HEAD:refs/pull/12/head")
    command = _commands("git -C <main> fetch")
    for name, value in {"<main>": main_, "<sha>": head, "<base>": "master", "<number>": 12}.items():
        command = command.replace(name, str(value))
    lead = tmp_path / "other" / "lead"  # the folder of the lead has another parent than the main checkout
    lead.mkdir(parents=True)
    ran = subprocess.run([shell, "-c", command], cwd=lead, capture_output=True, text=True)
    assert ("the head moved" in ran.stdout) is moved, ran.stderr
    assert (tmp_path / "main-pr-12").exists() is not moved
    if not moved:
        assert git(tmp_path / "main-pr-12", "rev-parse", "HEAD") == head
        # both reviewers start in it from the lead's folder: stand-ins say where they are
        (tmp_path / "bin").mkdir()
        (tmp_path / "bin/claude").write_text("#!/bin/sh\npwd -P\n")
        (tmp_path / "bin/codex").write_text('#!/bin/sh\nwhile [ "$1" != -C ]; do shift; done; cd "$2" && pwd -P\n')
        (tmp_path / "brief.md").touch()
        for tool in (tmp_path / "bin").iterdir():
            tool.chmod(0o755)
        for line in _commands("cd <checkout>").splitlines():
            for name, value in {"<checkout>": f"{main_}-pr-12", "<dir>": tmp_path, "<model>": "m", "<level>": "high", "<id>": "1"}.items():
                line = line.replace(name, str(value))
            (tmp_path / "review.md").unlink(missing_ok=True)
            at = subprocess.run([shell, "-c", line], cwd=lead, check=True, capture_output=True, text=True,
                                env={**os.environ, "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}"}).stdout
            at = at or (tmp_path / "review.md").read_text()
            assert Path(at.strip()) == (tmp_path / "main-pr-12").resolve()


@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("case, stays", [
    ("merged", False), ("not merged", True), ("another pull request builds on it", True), ("it moved on", True),
    ("a branch here", False), ("a branch here with a commit that is not pushed", True), ("a branch here that is checked out", True),
    ("a branch here that is checked out during the fetch", True),
    ("a branch here that is checked out and in a rebase", True), ("a branch here that moves on during the fetch", True), ("a branch here with the name of one in a fork", True)])
def test_the_clean_up_of_a_branch_without_a_checkout(case, stays, shell, tmp_path):
    for tool in (shell, "jq"):
        if not shutil.which(tool):
            pytest.skip(f"{tool} is not installed")
    hub, main_, tools = (tmp_path / name for name in ("hub.git", "main", "bin"))

    def git(at, *words):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(at), *words],
                              check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "init", "-q", "--bare", str(hub)], check=True)
    subprocess.run(["git", "init", "-q", str(main_)], check=True)
    git(main_, "remote", "add", "origin", str(hub))
    git(main_, "commit", "-q", "--allow-empty", "-m", "first")
    head = git(main_, "rev-parse", "HEAD")
    if case == "it moved on":
        git(main_, "commit", "-q", "--allow-empty", "-m", "more")
    git(main_, "push", "-q", str(hub), "HEAD:refs/heads/fix/12-x", f"{head}:refs/pull/12/head")
    here = "a branch here" in case
    if here:
        git(main_, "branch", "fix/12-x", head)
    if "not pushed" in case:
        git(main_, "branch", "-f", "fix/12-x", git(main_, "commit-tree", "-p", head, "-m", "more", f"{head}^{{tree}}"))
    tools.mkdir()
    if "during the fetch" in case:
        more = git(main_, "commit-tree", "-p", head, "-m", "more", f"{head}^{{tree}}")
        act = f"branch -f fix/12-x {more}" if "moves on" in case else f'worktree add -q "{tmp_path}/piece" fix/12-x'
        (tools / "git").write_text(f'#!/bin/sh\n[ "$1" != fetch ] || {shutil.which("git")} {act}\n'
                                   f'exec {shutil.which("git")} "$@"\n')
        (tools / "git").chmod(0o755)
    elif "checked out" in case:
        git(main_, "worktree", "add", "-q", str(tmp_path / "piece"), "fix/12-x")
    if "in a rebase" in case:  # stopped in the middle: no checkout names the branch then
        subprocess.run(["git", "-C", str(tmp_path / "piece"), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "sequence.editor=echo break >",
                        "rebase", "-q", "-i", "--root"], check=True, capture_output=True)
        assert "branch refs/heads/fix/12-x" not in git(main_, "worktree", "list", "--porcelain")
    (tools / "gh").write_text('#!/bin/sh\n[ "$2" = list ] && { echo "$BUILDS"; exit 0; }\nfor last; do :; done\necho "$PR" | jq -r "$last"\n')
    (tools / "gh").chmod(0o755)
    env = {**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}", "PR": _pull_request(case, head),
           "BUILDS": "1" if "builds" in case else "0"}
    command = _commands("(cd <main>")
    for name, value in {"<main>": main_, "<branch>": "fix/12-x", "<number>": 12}.items():
        command = command.replace(name, str(value))
    assert not re.search(r"<[a-z]+>", command)
    ran = subprocess.run([shell, "-c", command], env=env, cwd=tmp_path, capture_output=True, text=True)
    assert bool(git(hub, "branch", "--list", "fix/12-x")) is stays, ran.stderr
    assert bool(git(main_, "branch", "--list", "fix/12-x")) is (here and stays)
    assert ("not cleaned up" in ran.stdout) is stays and (ran.returncode != 0) is stays
