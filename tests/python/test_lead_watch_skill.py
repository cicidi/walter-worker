"""TST-AV: the skill `lead-watch` states the rules of design DSGN-P, and what it names exists."""
import re
from pathlib import Path

import pytest

from ww import watch
from ww.cli import main

SKILLS = Path(__file__).resolve().parents[2] / "skills"
TEXT = (SKILLS / "lead-watch" / "SKILL.md").read_text(encoding="utf-8").split("\n---\n", 1)[1]
# A paragraph, list item or table row each, on one line.
BLOCKS = [" ".join(block.split()) for block in re.split(r"\n\s*\n|\n(?=\s*(?:-|\d+\.|\|) )", TEXT)]

RULES = {
    "naming the source is the go": ["Naming the source is the go", "do not ask before each"],
    "a teammate never writes at the source": ["The source", "Lead|Watches", "Never writes there"],
    # ARD-AW
    "the lead hands out every piece": ["The work", "every piece, also the smallest", "repairs nothing itself"],
    "at most three, the rest wait": ["one new teammate", "at most three at once", "wait in line"],
    "the lead reads little": ["Reads", "last lines of checks", "No code, log or diff", "context must stay small"],
    "a short report": ["The end", "at most ten lines"],
    "with agent teams off": ["agent teams off", "background subagent does the same"],
    "the teammate finds and fixes": [r"\d\. The teammate reads", "the cause", "commits"],
    "a fresh agent reads the diff": ["run the checks again", "fresh agent reads the diff", "findings only", "same teammate"],
    "the merge tests the checks": ["tests the result of every check itself", r"`if .*gh pr checks .*; then gh pr merge .*; fi`", "`set -e`"],
    "a failed check is looked into": ["failed check is looked into first", "looks unstable"],
    "leaves work of others alone": ["being fixed", "leave it alone"],
    "the owner's issue is started at once, another's is not": [r"\(owner\)", "at once", "NOT THE OWNER", "only after the owner said yes"],
    "the owner's skill or prompt decides": ["owner's skill or prompt decides", "leave open"],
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


def test_the_mark_is_the_one_the_watch_looks_for():
    assert watch.mark("<folder>") in TEXT


def test_the_command_and_its_options_exist():
    known = {opt for p in main.commands["lead"].commands["watch"].params for opt in p.opts}
    assert set(re.findall(r"ww lead watch[^`]*?(--\w+)", TEXT)) <= known and "--label" in known


def test_the_lead_is_sent_here_when_told_to_watch():
    text = (SKILLS / "worktree-lead" / "SKILL.md").read_text(encoding="utf-8")
    assert "use the skill `lead-watch`" in " ".join(text.split()) and "`issue-170`" in text
