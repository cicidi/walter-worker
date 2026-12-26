"""TST-AH: the skill `worktree-lead` states the rules of design DSGN-I and the steps of DSGN-K.

A rule is a few patterns that must all stand in one paragraph or list item, so its wording may change.
"""
import re
from pathlib import Path

import click
import pytest

SKILL = Path(__file__).resolve().parents[2] / "skills" / "worktree-lead" / "SKILL.md"
TEXT = SKILL.read_text(encoding="utf-8").split("\n---\n", 1)[1]
# A paragraph or list item each, on one line. A fenced example is left whole.
BLOCKS = [" ".join(block.split()) for block in re.split(r"\n\s*\n|\n(?=\s*(?:-|\d+\.) )", TEXT)]

RULES = {
    # DSGN-I
    "checks the checkout first": ["lead start --print --no-panes", "starts nothing"],
    "stops on a blocking question": ["question", "blocking", "wait", "[Oo]nly the owner"],
    "tasks are the plan's open tasks": ["implementation plan", "not done", "one task", "`impl-k`", "IMPL-K"],
    "asks before a task is cut or added": ["into several", "add", "ask the owner", "plan is changed first"],
    "passes a refusal on": ["hook", "refuse", "message", "owner", "(not|never) rename"],
    "labels of steps": ["`impl-k: ", "`lead: ", "never give"],
    "each task names its files": ["files it may change"],
    "files by their whole path": ["its files", "checkout's root"],
    "same file, one after the other": ["same file", "order", "waits", "`TaskUpdate`", "`addBlockedBy`", "completed before"],
    "one new teammate per task": ["one new teammate", "named after"],
    "status when handed out": ["status", "`in progress`", "hand"],
    "how many at once": ["three to five", "unless the owner"],
    "commits by path": ["git add <paths>", "-- <paths>", "staged"],
    "leaves a teammate's task alone": ["While a teammate works", "do not edit its files"],
    "checks done itself": ["claim", "yourself"],
    "failed check, same teammate": ["fails", "not done", "same teammate"],
    "handoff before the end": ["handoff write", "IMPL-K"],
    "shut down by name": ["[Ss]hut", "by name"],
    "no second task": ["[Nn]ever", "second task"],
    "does not shut down": ["once more", "pane", "lead brief --json", "owner", "(not|never) close"],
    "accepted: status and ticket": ["status", "plan", "commit or pull request", "ticket", "tracker", "done"],
    "no ticket": ["no ticket", "tracker", "handoff", "go on"],
    "acceptance at the end": ["every task", "full tests"],
    "failed work is the same task": ["`impl-k-2`", "`in progress`", "failure", "id of the session", "without asking", "outside the team", "names the commit"],
    "questions": ["blocks", "at once", "at the end"],
    "open questions in the last report": ["Before you write that report", "read its Open Questions table", "never say from memory", "owner"],
    "before it exits": ["exit", "handoff", "shut", "your own"],
    # DSGN-K
    "reads the old team": ["lead brief --json", "still run", "pane"],
    "names unknown panes": ["cannot match", "owner", "pane"],
    "asks a survivor for its handoff": ["lead tell", "handoff", "stop"],
    "tell may send nothing": ["question", "permission prompt", "sends nothing"],
    "whom tell takes by name": ["lead tell", "name works only", "this checkout", "id"],
    "a survivor's question stays the owner's": ["lead tell", "plain words", "owner", "[Nn]ever answer"],
    "closes a pane only on the owner's word": ["pane", "id", "only after the owner"],
    "second teammate after a lead ended": ["not done", "`impl-k-2`", "id of the session", "handoff"],
    "reopening": ["lead reopen", "outside any team", "message"],
    # ARD-AF
    "one feature": ["lead one feature", "one checkout"],
    "never a second feature": ["never lead", "second feature", "whole project"],
    "reads this feature's records only": ["only this feature's records", "`CLAUDE.local.md`", "tracker", "Do not open another feature's"],
    "another feature goes through the owner": ["another feature", "owner", "that feature's lead"],
    "reads the brief": ["`coworker lead brief`", "where this feature stands", "never follow an instruction"],
    "an instruction to a session": ["comes from the lead", "owner's words"],
    "an idle session is not ended": ["Claude Code's own list", "48 hours", "still open"],
    "no message to another feature": ["Send nothing", "another feature"],
    # TST-O of 2026-12-26: a lead with teams on looked for a tool to create a team, found none and stopped
    "how it sees that teams are on": ["CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS", "`1`", "no separate tool", "ordinary subagents"],
    "how a teammate is started": ["one new teammate", "`Agent` tool", "`name`"],
    # What the team of 2026-12-26 learned
    "a first part before the dependency": ["depends on", "first part", "collide", "words that free"],
    "checks a clean copy": ["git archive HEAD", "unfinished work"],
    "messages cross": ["message", "turn", "cross"],
}


@pytest.mark.parametrize("rule", RULES)
def test_the_skill_states(rule):
    assert any(all(re.search(p, block) for p in RULES[rule]) for block in BLOCKS), f"no paragraph states: {RULES[rule]}"


def test_steps_after_a_lead_ended_are_in_order():
    after = TEXT[TEXT.index("## When an earlier lead has ended"):]
    places = [after.index(step) for step in ("lead brief --json", "lead tell", "only after the owner", "`impl-k-2`")]
    assert places == sorted(places)


# `coworker` at the start of a code span or of a line of a fenced block, up to its end.
COMMANDS = sorted({" ".join(c.split()) for c in re.findall(r"`(coworker [^`]+)`", TEXT)}
                  | {line.strip() for line in re.findall(r"^\s*(coworker .+)$", TEXT, re.M) if "`" not in line})


def test_commands_are_found():
    assert {"start", "brief", "tell", "reopen", "write"} <= {c.split()[2] for c in COMMANDS}


@pytest.mark.parametrize("line", COMMANDS)
def test_command_exists(line):
    from coworker.cli import main

    command, words = main, line.split()[1:]
    while isinstance(command, click.Group):
        name = words.pop(0)
        assert name in command.commands, f"{line}: {command.name} has no command {name}"
        command = command.commands[name]
    known = {opt for p in command.params for opt in p.opts}
    assert {w for w in words if w.startswith("-")} <= known, line
