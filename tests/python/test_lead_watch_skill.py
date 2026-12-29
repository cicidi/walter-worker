"""TST-AV: the skill `lead-watch` states the rules of design DSGN-P, and what it names exists."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from ww import watch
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
    "a fresh agent reads the diff": ["run the checks again", "fresh agent reads the diff", "findings only", "same teammate"],
    "an own checkout": ["starts in your folder", "absolute path of its own checkout", "checks and `git archive` are there"],
    "after the teammate is gone": ["merge conflict or a failed check", "new one", "`issue-170-2`"],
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
    "merges in auto": ["`auto`", "At once", "checks have passed", "no conflict"],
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
GH = """#!/bin/sh
case "$2" in
  view) [ "$SAYS" ] && echo "$SAYS" ;;
  checks) exit "$CHECKS" ;;
  merge) case "$*" in *"--match-head-commit $NOW"*) echo "$3" >> "$MERGED" ;; *) exit 1 ;; esac ;;
esac
"""


@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("case, merges", [
    ("all passed", True), ("the first check failed", False), ("the last check failed", False),
    ("one failed on GitHub", False), ("one is pending", False), ("no checks", False), ("gh fails", False),
    ("the head moved before", False), ("the head moved meanwhile", False), ("a file is not committed", False),
])
def test_the_merge_command(case, merges, shell, tmp_path):
    if not shutil.which(shell):
        pytest.skip(f"{shell} is not installed")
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
    command = command.replace("<checkout>", str(repo)).replace("<number>", "12").replace("/tmp/pr-", f"{tmp_path}/pr-")
    assert "<" not in command
    other = "0" * 40
    env = {**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}", "MERGED": str(tmp_path / "merged"),
           "SAYS": {"gh fails": "", "the head moved before": other}.get(case, head),
           "NOW": other if "moved" in case else head,
           "CHECKS": {"one failed on GitHub": "1", "one is pending": "8", "no checks": "1"}.get(case, "0")}
    ran = subprocess.run([shell, "-c", command], env=env, capture_output=True, text=True)
    assert (tmp_path / "merged").exists() is merges
    assert (ran.returncode == 0) is merges and ("not merged" in ran.stdout) is not merges, ran.stderr


def test_the_pr_mode_sees_the_merge(tmp_path):
    (command,) = re.findall(r"```bash\n(.*?)```", TEXT, re.S)
    assert any(pr_mode.pull_request(run.words) for run in pr_mode.runs(re.sub("<.*?>", "12", command), str(tmp_path)))


def test_the_mark_is_the_one_the_watch_looks_for():
    assert watch.mark("<folder>") in TEXT


def test_the_command_and_its_options_exist():
    known = {opt for p in main.commands["lead"].commands["watch"].params for opt in p.opts}
    assert set(re.findall(r"ww lead watch[^`]*?(--\w+)", TEXT)) <= known and "--label" in known


def test_the_lead_is_sent_here_when_told_to_watch():
    text = (SKILLS / "worktree-lead" / "SKILL.md").read_text(encoding="utf-8")
    assert "use the skill `lead-watch`" in " ".join(text.split()) and "`issue-170`" in text
