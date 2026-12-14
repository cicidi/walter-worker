"""Which calls ask memory a question, and what came back (analytics-dashboard DSGN-CW)."""
import json

import pytest

from coworker.analytics.lookups import answer, opens_file, questions, searched_in


def bash(command):
    return json.dumps({"command": command})


@pytest.mark.parametrize("command,asked", [
    ('coworker memory search "charge retry" --project orders --limit 10 2>&1 | head -40', ["charge retry"]),
    ("cd /p && timeout 60 coworker memory query 'two words' --mode both", ["two words"]),
    ("coworker memory query --mode graph retries", ["retries"]),
    ('( time timeout 60 coworker memory search "a" )\ncoworker memory query "b"', ["a", "b"]),
    ("coworker memory search --help", []),
    ("coworker memory stats", []),
    ("grep -rn 'coworker memory search \"x\"' docs", []),
    ("cat > note.md <<'EOF'\ncoworker memory search \"x\"\nEOF\necho done", []),
])
def test_a_mention_of_the_command_is_no_lookup(command, asked):
    assert questions("Bash", bash(command)) == asked


@pytest.mark.parametrize("command,projects", [
    ('coworker memory search "a" --project stock --limit 10 2>&1 | head', ["stock"]),
    ("coworker memory search --project='x y' b; coworker memory search c --project z", ["x y", "z"]),
    ("coworker memory search a; ls --project no", []),
    ("coworker memory query a", []),
])
def test_the_project_a_search_was_limited_to(command, projects):
    assert searched_in("Bash", bash(command)) == projects


def test_the_memory_tools_are_lookups_and_other_calls_are_not():
    assert questions("mcp__memory-graph__search_memory", '{"query": "tabs"}') == ["tabs"]
    assert questions("Read", '{"file_path": "coworker memory search x"}') == []
    assert questions("Bash", "not json") == []


@pytest.mark.parametrize("text,verdict", [
    ("retries (lesson, active)\n  Retry with a key", "found"),
    ("Graph: 3 | Vector: 0 | Shown: 3 + 0 (budget: 2000T)", "found"),
    ('[{"memory": "x", "score": 0.7}]', "found"),
    ("No matching memories found.", "nothing"),
    ('No notes are kept under the project "x", so this says nothing about the question.', "nothing"),
    ("Graph: 0 | Vector: 0 | Shown: 0 + 0 (budget: 2000T)", "nothing"),
    ("[]", "nothing"),
    ("No matching memories found.\n---\nGraph: 9 | Shown: 5 + 0", "found"),  # two lookups in one command
    ("The tool use was rejected", "unknown"), ("", "unknown"), (None, "unknown"),
])
def test_the_answer(text, verdict):
    assert answer(text) == verdict


@pytest.mark.parametrize("tool,args,opened", [
    ("Read", "{}", True), ("Grep", "{}", True), ("Edit", "{}", False),
    ("Bash", bash("cd /p && grep -rn x src"), True), ("Bash", bash("cat a.py"), True),
    ("Bash", bash("pytest -q | tail -3"), False),  # cuts output, opens nothing
    ("Bash", bash("git commit -F - <<'E'\ncat a.py\nE"), False),
])
def test_opening_a_file(tool, args, opened):
    assert opens_file(tool, args) is opened
