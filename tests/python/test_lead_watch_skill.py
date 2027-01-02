"""TST-AV: the skill `lead-watch` states the rules of design DSGN-P, and what it names exists."""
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
    "point by point, with evidence": ["point by point", "`fixed in <sha>`", "`disagree:`", "evidence", "No disagreement without evidence"],
    "a new verdict on the new head": ["new verdict", "new head"],
    "two rounds, then the owner": ["two rounds", "When you do not understand", "owner's word counts"],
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
                                                  "name the window to the owner", "go on with 4", "same checkout"],
    "the old session stops first": ["does not work on", "same files"],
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
    "one role": ["one role", "never signs as its reviewer"],
    "the worker is named": ["`ww task whoami --as worker`", "reports", "comment of its own"],
    "the next worker is named": ["`replaces: <old session id>, <why>`", "never change", "earlier comment"],
    "the last worker first": ["Before you give out an issue, also one whose claim ran out or was given back, run `ww task worker <number>`, "
                              "with `--repo <owner/name>` when"],
    "the last worker: message, reopen, new": ["It runs now: send it a message. It has ended: open it with `ww lead reopen <session> --run`",
                                              "Only when `ww task worker` says that a new session takes the issue does one", "same checkout"],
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
])
def test_the_merge_command(case, merges, shell, tmp_path):
    for tool in (shell, "jq"):
        if not shutil.which(tool):
            pytest.skip(f"{tool} is not installed")
    (command,) = re.findall(r"```bash\n(.*?gh pr merge.*?)```", TEXT, re.S)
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
    reviewer = "walter-worker-github-pr-review" if case == "the reviewer's folder is filled in" else "app"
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
    reviews = {"an approval that says who speaks": [marked(f"review: approve {head}\n{who}\n\n1. Fine.\n")],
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
    (command,) = re.findall(r"```bash\n(.*?)```", TEXT, re.S)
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
