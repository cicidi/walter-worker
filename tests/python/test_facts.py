"""The fixed facts a new session is given (SDD ARD-DD, PIPE-H-M)."""
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from ww import facts as f
from ww import places
from ww.cli import main
from ww.memory.capture import resolve_project
from ww.models import FeatureConfig, FeatureProjectRef, ProjectCatalog, ProjectEntry


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, capture_output=True)


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    repo = tmp_path / "project" / "app-worktrees" / "app"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "master")
    git(repo, "commit", "-q", "--allow-empty", "-m", "first step")
    tree = repo.parent / "pay"
    git(repo, "worktree", "add", "-q", "-b", "feat/pay", str(tree))
    (tmp_path / "project" / "lib").mkdir()
    b = SimpleNamespace(repo=repo, tree=tree, home=tmp_path, config=FeatureConfig(
        name="pay", projects=[{"name": "app"}, {"name": "lib"}, {"name": "gone"}, {"name": "listed"}],
        people=[{"name": "Ann", "note": "owner"}], decisions=[{"date": "2026-01-01", "decision": "old one"}]))
    (tmp_path / "elsewhere").mkdir()
    catalog = ProjectCatalog(projects=[ProjectEntry(name="listed", local_path=str(tmp_path / "elsewhere"))])
    monkeypatch.setattr(f, "load_feature", lambda name: b.config)
    monkeypatch.setattr(f, "load_project_catalog", lambda: catalog)
    return b


def test_places_people_and_the_state_of_the_checkout(box):
    (box.tree / "new.txt").write_text("x")
    text = f.facts("pay", str(box.tree))
    assert f"This checkout: {box.tree}; branch feat/pay; 1 files not committed" in text
    assert f"Main checkout of this repo: {box.repo}" in text and "first step" in text
    assert f"app (peer) at {box.repo}" in text, "found beside the checkout, without a catalog entry"
    assert f"lib (peer) at {box.home}/project/lib" in text
    assert f"listed (peer) at {box.home}/elsewhere" in text
    assert "gone (peer) at a place that is not known" in text
    assert "People: Ann (owner)" in text
    assert "Depends on: none recorded" in text and "--add-dependency" in text


def test_each_project_in_scope_comes_with_its_context_and_its_stack(box, monkeypatch):
    """A feature's first session can name team, channels, upstream and downstream without asking (P2-7)."""
    there = box.home / "elsewhere"
    (there / "pyproject.toml").write_text('[project]\ndependencies = ["fastapi"]\n')
    catalog = ProjectCatalog(projects=[
        ProjectEntry(name="listed", local_path=str(there), team="payments", owners=["ann", "bob"], oncall="pay-oncall",
                     refs={"slack": [{"channel": "#pay"}, {"channel": "#pay-alerts"}]},
                     upstream=[{"name": "ledger"}], downstream=[{"name": "shop"}, {"name": "mail"}],
                     deploy={"env": "prod", "region": "west"}),
        ProjectEntry(name="app", local_path=str(box.repo))])
    monkeypatch.setattr(f, "load_project_catalog", lambda: catalog)
    text = f.facts("pay", str(box.tree))
    assert ("- Context of listed: team payments; owners ann, bob; on-call pay-oncall; Slack #pay, #pay-alerts; "
            "upstream ledger; downstream shop, mail; deploy env=prod, region=west; "
            "stack by scan Python (FastAPI), tests pytest, lint ruff") in text
    assert "Context of app" not in text, "a project of which nothing is known gets no line"
    assert "Context of lib" not in text and "Context of gone" not in text, "nor one that is not in the catalog"
    assert text.index("- Projects:") < text.index("- Context of listed") < text.index("- People:")
    assert "- Not in the project catalog: lib, gone. To record one: ww project add" in text


def test_what_another_project_says_of_this_one_counts_too(box, monkeypatch):
    """`api` names `web` downstream: then `web` has `api` upstream, whether or not its own entry says so."""
    catalog = ProjectCatalog(projects=[
        ProjectEntry(name="listed", local_path=str(box.home / "elsewhere"), upstream=[{"name": "ledger"}]),
        ProjectEntry(name="api", local_path="/nowhere/api", downstream=[{"name": "listed"}, {"name": "listed"}]),
        ProjectEntry(name="ledger", local_path="/nowhere/ledger", downstream=[{"name": "listed"}]),
        ProjectEntry(name="shop", local_path="/nowhere/shop", upstream=[{"name": "listed"}])])
    monkeypatch.setattr(f, "load_project_catalog", lambda: catalog)
    assert "- Context of listed: upstream ledger, api; downstream shop" in f.facts("pay", str(box.tree))


def test_a_project_folder_that_cannot_be_scanned_costs_only_its_stack(box, monkeypatch):
    """A file named docs made the scan raise, and with it every fact was lost."""
    there = box.home / "elsewhere"
    (there / "pyproject.toml").write_text("[project]\n")
    (there / "docs").write_text("not a folder")
    catalog = ProjectCatalog(projects=[ProjectEntry(name="listed", local_path=str(there), team="payments")])
    monkeypatch.setattr(f, "load_project_catalog", lambda: catalog)
    text = f.facts("pay", str(box.tree))
    assert "- Context of listed: team payments" in text and "People: Ann (owner)" in text

    def broken(path):
        raise PermissionError(path)
    monkeypatch.setattr("ww.cli._scan_project", broken)
    assert "- Context of listed: team payments\n" in f.facts("pay", str(box.tree)) + "\n"


def test_the_context_of_many_projects_leaves_room_for_the_rest(box, monkeypatch):
    """Eight full entries took the whole 3000 characters; people, documents and decisions were cut away."""
    names = [f"service-{n}" for n in range(8)]
    box.config.projects = [FeatureProjectRef(name=n) for n in names]
    long = {"team": "payments-platform", "owners": [f"owner-number-{n}" for n in range(6)], "oncall": "pay-oncall-rotation",
            "refs": {"slack": [{"channel": f"#pay-channel-{n}"} for n in range(5)]},
            "deploy": {f"fact{n}": "a-value-of-some-length" for n in range(8)}}
    catalog = ProjectCatalog(projects=[ProjectEntry(name=n, local_path=f"/nowhere/{n}", **long) for n in names])
    monkeypatch.setattr(f, "load_project_catalog", lambda: catalog)
    text = f.facts("pay", str(box.tree))
    about = [line for line in text.splitlines() if line.startswith("- Context of ")]
    assert about and all(len(line) <= f.CONTEXT_LINE + 40 for line in about), "one project's line has an end"
    assert sum(len(line) for line in about) <= f.CONTEXT + 200, "and all of them together have one"
    assert "- Context of service-0: team payments-platform; owners owner-number-0" in text
    assert "ww project show" in text and "service-7" in text, "the ones left out are named, with where to read them"
    assert "People: Ann (owner)" in text and "(cut; all of it" not in text


def test_documents_and_the_latest_decisions(box):
    folder = box.tree / "docs/features/shop/features/pay"
    (folder / "prd").mkdir(parents=True)
    (folder / "decision-history").mkdir()
    (folder / "raw").mkdir()
    (folder / "raw" / "draft.md").write_text("x")
    (folder / "prd" / "pay-prd.md").write_text("x")
    (folder / "ab").mkdir()
    (folder / "ab" / "VERDICTS.md").write_text("x")
    (box.tree / "docs/state").mkdir()
    (box.tree / "docs/state/todo.md").write_text("x")
    (box.tree / "docs/state/state-empty.md").write_text("# Task State\n\n**Started:** now\n\n_Progress checkpoint._\n")
    (folder / "decision-history" / "pay-decision-history.md").write_text(
        "## Decision Log\n\n| ID | Date | Decision |\n|---|---|---|\n| **ARD-B** | 2026-03-01 | take cards |\n"
        "| ~~ARD-A~~ | 2026-02-01 | ~~cash only~~ |\n\n## Change Log\n\n| 2026-09-09 | edited |\n")
    text = f.facts("pay", str(box.tree))
    assert f"Documents in {folder}: prd/pay-prd.md, decision-history/pay-decision-history.md, ab/VERDICTS.md" in text
    assert f"Newest state notes: {box.tree}/docs/state/todo.md\n" in text + "\n"
    assert "draft" not in text and "cash" not in text and "edited" not in text
    assert text.index("2026-03-01 ARD-B: take cards") < text.index("2026-01-01 old one")


def test_a_decision_is_shown_as_it_was_written(box):
    """A bar in the text cut off all before it, a row that names `~~` was left out, and a long row ended without a sign."""
    folder = box.tree / "docs/features/pay/decision-history"
    folder.mkdir(parents=True)
    (folder / "pay-decision-history.md").write_text(
        "## Decision Log\n\n| ID | Date | Decision |\n|---|---|---|\n"
        "| ARD-D | 2026-03-04 | Use `a \\| b` as the separator, because the old one breaks |\n"
        "| ARD-C | 2026-03-03 | An old name is shown between `~~` in the page |\n"
        f"| ARD-B | 2026-03-02 | long {'x' * 300} |\n"
        "| ~~**ARD-A**~~ | 2026-03-01 | ~~cash only~~ |\n")
    text = f.facts("pay", str(box.tree))
    assert "2026-03-04 ARD-D: Use `a | b` as the separator, because the old one breaks\n" in text
    assert "ARD-C: An old name is shown between `~~` in the page" in text
    row = next(line for line in text.splitlines() if "ARD-B" in line)
    assert row.endswith("x…") and len(row) <= 224
    assert "cash" not in text


def test_the_other_checkouts_are_named_and_only_those_of_the_feature_when_there_are_many(box):
    second = box.repo.parent / "pay-2"
    git(box.repo, "worktree", "add", "-q", "-b", "feat/pay-2", str(second))
    assert f.other_checkouts("pay", str(box.tree)) == [f"{second} [feat/pay-2]"]
    for n in range(f.FEW):
        git(box.repo, "worktree", "add", "-q", "-b", f"x{n}", str(box.repo.parent / f"x{n}"))
    assert f.other_checkouts("pay", str(box.tree)) == []
    (second / "CLAUDE.local.md").write_text("<!-- FEATURE:pay START -->\n")
    assert f.other_checkouts("pay", str(box.tree)) == [f"{second} [feat/pay-2]"]


def test_it_is_cut_at_the_limit_and_says_where_the_rest_is(box):
    box.config.people[0].note = "x" * 5000
    text = f.facts("pay", str(box.tree))
    assert len(text) < f.LIMIT + 80 and text.endswith("ww feature facts pay)")


def test_a_folder_that_is_no_repo_and_an_unknown_feature(box):
    box.config = None
    text = f.facts("pay", str(box.home / "project" / "lib"))
    assert "no git branch" in text


def test_all_worktrees_of_a_repo_keep_their_notes_under_one_name(box):
    assert resolve_project(str(box.tree)) == resolve_project(str(box.repo)) == "app"
    assert resolve_project(str(box.home / "project" / "lib")) == "lib"
    assert resolve_project("/no/such/place") == "place"


def test_the_folder_of_the_worktrees_and_a_removed_worktree_keep_notes_under_the_repo(box):
    """A session in app-worktrees kept its notes under that name, and a search for app did not find them."""
    held = box.home / "project" / "app-worktrees"
    tree = held / "fix-1"
    git(box.repo, "worktree", "add", "-q", "-b", "fix-1", str(tree))
    assert resolve_project(str(held)) == resolve_project(str(tree)) == "app"
    git(box.repo, "worktree", "remove", str(tree))
    assert resolve_project(str(tree)) == resolve_project(str(tree / "docs")) == "app"
    assert resolve_project("/all/gone/app-worktrees/fix-1") == "app"
    assert resolve_project(str(box.repo / "removed" / "raw")) == "app"


def test_edit_records_people_and_dependencies_once(monkeypatch, tmp_path):
    from ww import config
    monkeypatch.setattr(config, "FEATURES_DIR", tmp_path / "features")
    run = CliRunner().invoke
    run(main, ["feature", "activate", "one", "--create", "-p", str(tmp_path)])
    for role in ("guest", "owner"):
        assert run(main, ["feature", "edit", "one", "--add-person", f"Ann|{role}", "--add-person", "Bo"]).exit_code == 0
    assert run(main, ["feature", "edit", "one", "--add-dependency", "|x"]).exit_code != 0
    saved = config.load_feature("one")
    assert [(p.name, p.note) for p in saved.people] == [("Ann", "owner"), ("Bo", "")]


HOOK = Path(__file__).resolve().parents[2] / "src" / "ww" / "analytics" / "hooks" / "on-session-start.sh"


@pytest.fixture
def started(tmp_path):
    """What the real session-start hook tells a session, by the folder it starts in (walter-worker-swarm TST-X)."""
    home = tmp_path / "home"
    box = home / "project" / "app-worktrees"
    for repo in (box / "app", box / "pay", home / "project" / "other-worktrees" / "other"):
        repo.mkdir(parents=True)
        git(repo, "init", "-q")
    own = home / ".ww"
    (own / "bin").mkdir(parents=True)
    (own / ".walter-worker").touch()
    # `other` is told things because the entry `all` holds it, and is no project with a folder of checkouts.
    (own / "project.yaml").write_text(
        f"projects:\n- name: the-app\n  local_path: {box}/app\n- name: all\n  local_path: {home}/project\n")
    # The feature's facts and handoff only have to be recognized.
    coworker = own / "bin" / "coworker"
    coworker.write_text("""#!/usr/bin/env bash
case "$1 $2" in
  "feature facts") echo "FACTS OF $3" ;;
  "handoff show") echo "HANDOFF OF $3" ;;
esac
""")
    coworker.chmod(0o755)

    def start(folder):
        # Without a build the hook takes the `ww` on the PATH: the developer's own must not answer.
        path = os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep) if not (Path(p) / "ww").exists())
        env = {**os.environ, **places.both_names({"WW_CONFIG": ""}), "HOME": str(home), "PATH": path}
        done = subprocess.run(["bash", str(HOOK)], input=json.dumps({"session_id": "s1", "cwd": str(folder), "source": "startup"}),
                              capture_output=True, text=True, env=env, cwd=folder)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)["hookSpecificOutput"].get("additionalContext", "")

    return SimpleNamespace(start=start, box=box, home=home, coworker=coworker)


def test_a_session_in_a_folder_of_checkouts_leads_nothing(started):
    said = started.start(started.box)
    assert "is not a project" in said and str(started.box / "pay") in said
    assert "leads no feature" in said and "ww lead start --checkout" in said and "tech lead" not in said


def test_a_feature_named_in_the_folder_of_checkouts_is_not_the_sessions(started):
    (started.box / "CLAUDE.local.md").write_text("<!-- FEATURE:search START -->\n<!-- FEATURE:search END -->\n")
    said = started.start(started.box)
    assert "is not a project" in said and "leads no feature" in said
    assert "Feature: search" not in said and "FACTS OF" not in said and "HANDOFF OF" not in said


def test_a_session_in_a_checkout_has_its_own_feature(started):
    (started.box / "CLAUDE.local.md").write_text("<!-- FEATURE:search START -->\n<!-- FEATURE:search END -->\n")
    (started.box / "pay" / "CLAUDE.local.md").write_text("<!-- FEATURE:pay START -->\n<!-- FEATURE:pay END -->\n")
    inside = started.start(started.box / "pay")
    assert "Feature: pay" in inside and "FACTS OF pay" in inside and "leads no feature" not in inside


@pytest.mark.parametrize("broken", ["#!/usr/bin/env bash\necho half a line\nexit 2\n", None])
def test_a_command_that_fails_or_is_missing_is_not_spoken_of(started, broken):
    """The session starts as in any other folder that holds checkouts."""
    started.coworker.write_text(broken) if broken else started.coworker.unlink()
    said = started.start(started.box)
    assert "is not a project" in said and "half a line" not in said
