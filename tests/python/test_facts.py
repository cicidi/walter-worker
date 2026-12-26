"""The fixed facts a new session is given (SDD ARD-DD, PIPE-H-M)."""
import subprocess
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from coworker import facts as f
from coworker.cli import main
from coworker.memory.capture import resolve_project
from coworker.models import FeatureConfig, ProjectCatalog, ProjectEntry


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
            "stack Python (FastAPI), tests pytest, lint ruff") in text
    assert "Context of app" not in text, "a project of which nothing is known gets no line"
    assert "Context of lib" not in text and "Context of gone" not in text, "nor one that is not in the catalog"
    assert text.index("- Projects:") < text.index("- Context of listed") < text.index("- People:")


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
    assert len(text) < f.LIMIT + 80 and text.endswith("coworker feature facts pay)")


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
    from coworker import config
    monkeypatch.setattr(config, "FEATURES_DIR", tmp_path / "features")
    run = CliRunner().invoke
    run(main, ["feature", "activate", "one", "--create", "-p", str(tmp_path)])
    for role in ("guest", "owner"):
        assert run(main, ["feature", "edit", "one", "--add-person", f"Ann|{role}", "--add-person", "Bo"]).exit_code == 0
    assert run(main, ["feature", "edit", "one", "--add-dependency", "|x"]).exit_code != 0
    saved = config.load_feature("one")
    assert [(p.name, p.note) for p in saved.people] == [("Ann", "owner"), ("Bo", "")]
