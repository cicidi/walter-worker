"""`ww team show` (walter-worker-swarm PRD-AW; TST-CK to TST-CM)."""
from __future__ import annotations

import json
import subprocess

import pytest


def seats_of(shown):
    return {role: [seat["seat"] for seat in seats] for role, seats in shown["roles"].items()}


def test_the_three_teams_that_come_with_walter_worker(world):  # TST-CK
    said = world.ww("team", "show")
    assert said.code == 0
    shown = said.json
    assert (shown["team"], shown["from"], shown["chosen_by"]) == ("claude", "walter-worker", "walter-worker")
    assert seats_of(shown) == {"main": ["opus"], "critic": ["fable"], "test-plan": ["fable"]}
    assert shown["roles"]["main"] == [{"seat": "opus", "tool": "claude", "provider": "anthropic", "model": "claude-opus-5-6", "level": "high"}]
    for name, roles in (("claude-codex", {"main": ["opus"], "critic": ["astra"], "test-plan": ["astra"]}),
                        ("big-group", {"main": ["opus"], "critic": ["astra"], "test-plan": ["glm", "deepseek", "astra"]})):
        shown = world.ww("team", "show", name).json
        assert (shown["from"], shown["chosen_by"], seats_of(shown)) == ("walter-worker", "command line", roles)
    assert world.record(asked=None) == []


def test_a_projects_team_in_that_project_and_the_users_elsewhere(world, tmp_path):  # TST-CL
    a, b, user = world.project, tmp_path / "other", str(world.settings_file)
    (a / "below").mkdir()
    b.mkdir()
    world.settings({"ask": {"team": "mine", "teams": {"mine": {"main": "fable", "critic": "opus"}, "claude": {"main": "glm"}}}})
    theirs = {"ask": {"team": "ours", "teams": {"ours": {"main": "astra"}, "mine": {"main": "deepseek"}}}}
    file = str(world.project_settings(a, theirs))
    world.project_settings(b, theirs)
    for here in (a, a / "below"):
        shown = world.ww("team", "show", cwd=here).json
        assert (shown["team"], shown["from"], shown["chosen_by"]) == ("ours", file, file)
        shown = world.ww("team", "show", "mine", cwd=here).json
        assert (shown["from"], shown["chosen_by"], seats_of(shown)) == (file, "command line", {"main": ["deepseek"]})
    for here in (b, world.home):
        shown = world.ww("team", "show", cwd=here).json
        assert (shown["team"], shown["from"], shown["chosen_by"]) == ("mine", user, user)
        assert world.ww("team", "show", "mine", cwd=here).json["from"] == user
    assert seats_of(world.ww("team", "show", "claude", cwd=world.home).json) == {"main": ["glm"]}
    assert world.ww("team", "show", "big-group", cwd=world.home).json["from"] == "walter-worker"


def test_a_worktree_of_a_project_reads_its_own_file(world, tmp_path):  # TST-CL
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(world.project)]
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"], ["worktree", "add", "-q", str(tmp_path / "tree")]):
        subprocess.run([*git, *args], check=True, capture_output=True)
    world.project_settings(world.project, {"ask": {"team": "ours", "teams": {"ours": {"main": "astra"}}}})
    file = world.project_settings(tmp_path / "tree", {"ask": {"team": "theirs", "teams": {"theirs": {"main": "glm"}}}})
    shown = world.ww("team", "show", cwd=tmp_path / "tree").json
    assert (shown["team"], shown["from"]) == ("theirs", str(file))


def test_a_broken_team_stops_only_the_command_that_asks_for_it(world):  # TST-CM
    world.settings({"ask": {"teams": {"评审组": {"评审": ["glm", "astra"]}, "direct": {"main": "codex:gpt-6.3-astra"}, "none": {"main": []},
                                      "twice": {"main": ["opus", "opus"]}, "empty": {}, "ghost": {"judge": "nobody"}, "text": "opus"}}})
    said = world.ww("team", "show", "评审组")
    assert said.code == 0 and "评审" in said.out and seats_of(said.json) == {"评审": ["glm", "astra"]}
    for name, words in (("direct", ["main", "codex:gpt-6.3-astra"]), ("none", ["main"]), ("twice", ["main", "opus"]), ("empty", ["role"]),
                        ("ghost", ["judge", "nobody"]), ("text", []), ("nothing", ["评审组", "claude", "big-group"])):
        said = world.ww("team", "show", name)
        assert (said.code, said.out) == (2, ""), name
        assert all(word in said.err for word in [name, *words]), said.err


@pytest.mark.parametrize("broken", [5, ["mine"], {"a": 1}])
def test_a_broken_name_of_the_team_stops_only_the_call_that_needs_it(world, broken):
    world.settings({"ask": {"team": broken}})
    said = world.ww("team", "show")
    assert (said.code, said.out) == (2, "") and "ask.team" in said.err
    assert world.ww("team", "show", "claude").code == 0


def test_the_settings_file_is_not_written(world):
    text = json.dumps({"ask": {"team": "claude"}})
    world.settings(text)
    world.ww("team", "show")
    assert world.settings_file.read_text() == text


@pytest.mark.parametrize("name", ["", "x" * 41, "a\nb", "a\x1b[31mb", "a\u202eb", "a\ud800b", " "])
@pytest.mark.parametrize("what", ["role", "team"])
def test_a_name_of_a_role_or_a_team_that_nobody_can_read(world, what, name):
    """The names can come from a project's file that somebody else wrote, and they are printed."""
    held = {"mine": {name: "opus"}} if what == "role" else {name: {"main": "opus"}}
    world.settings({"ask": {"team": "mine" if what == "role" else name, "teams": held}})
    said = world.ww("team", "show")
    assert (said.code, said.out) == (2, "") and "40 characters" in said.err or what == "team" and name == "" and said.code == 2
    assert len(said.err.splitlines()) == 1 and "\x1b" not in said.err and "\u202e" not in said.err


def test_the_longest_name_and_one_with_spaces_are_good(world):
    world.settings({"ask": {"team": "船" * 40, "teams": {"船" * 40: {"second reader": "opus"}}}})
    assert seats_of(world.ww("team", "show").json) == {"second reader": ["opus"]}
