"""Standing rules: the file, the CLAUDE.local.md block, and the dashboard switch."""
from __future__ import annotations

import pytest
from coworker import rules as rules_mod
from coworker.adapters.claude import inject_feature
from coworker.dashboard.app import app
from coworker.models import FeatureConfig
from coworker.rules import (
    RULES_END,
    RULES_START,
    Rule,
    build_rules_block,
    load_rules,
    save_rules,
    set_enabled,
)
from fastapi.testclient import TestClient

HEADERS = {"X-Coworker-Dashboard": "1"}


@pytest.fixture
def two_rules():
    save_rules([
        Rule(id="explicit-add", text="Stage explicit paths only.", category="safety", enabled=True),
        Rule(id="new-file", text="Write derived content to a new file.", category="habit", enabled=False),
    ])


def test_a_missing_file_means_no_rules():
    assert load_rules() == []
    assert build_rules_block([]) is None


def test_rules_survive_a_save_and_load(two_rules):
    loaded = load_rules()
    assert [r.id for r in loaded] == ["explicit-add", "new-file"]
    assert [r.enabled for r in loaded] == [True, False]
    assert rules_mod.rules_path().read_text().startswith("# Standing rules")


def test_set_enabled_writes_the_file(two_rules):
    assert set_enabled("new-file", True).enabled is True
    assert [r.enabled for r in load_rules()] == [True, True]


def test_set_enabled_rejects_an_unknown_rule(two_rules):
    with pytest.raises(KeyError):
        set_enabled("no-such-rule", True)


def test_the_block_holds_only_enabled_rules(two_rules):
    block = build_rules_block(load_rules())
    assert block.startswith(RULES_START) and block.endswith(RULES_END)
    assert "Stage explicit paths only." in block
    assert "Write derived content" not in block


def test_activating_a_feature_writes_the_enabled_rules(two_rules, tmp_path):
    actions = inject_feature(FeatureConfig(name="demo"), project_dir=tmp_path)
    text = (tmp_path / "CLAUDE.local.md").read_text()
    assert "<!-- WW-FEATURE:demo START -->" in text
    assert "Stage explicit paths only." in text
    assert "Write derived content" not in text
    assert any("1 standing rule" in a for a in actions)


def test_activating_twice_keeps_one_block(two_rules, tmp_path):
    inject_feature(FeatureConfig(name="demo"), project_dir=tmp_path)
    first = (tmp_path / "CLAUDE.local.md").read_text()
    inject_feature(FeatureConfig(name="demo"), project_dir=tmp_path)
    second = (tmp_path / "CLAUDE.local.md").read_text()
    assert second.count(RULES_START) == 1
    assert second[second.index(RULES_START):] == first[first.index(RULES_START):]


def test_switching_every_rule_off_removes_the_block(two_rules, tmp_path):
    inject_feature(FeatureConfig(name="demo"), project_dir=tmp_path)
    set_enabled("explicit-add", False)
    inject_feature(FeatureConfig(name="demo"), project_dir=tmp_path)
    text = (tmp_path / "CLAUDE.local.md").read_text()
    assert RULES_START not in text and "Stage explicit paths only." not in text
    assert "<!-- WW-FEATURE:demo START -->" in text


def test_no_rules_file_leaves_the_local_md_without_a_block(tmp_path):
    actions = inject_feature(FeatureConfig(name="demo"), project_dir=tmp_path)
    assert RULES_START not in (tmp_path / "CLAUDE.local.md").read_text()
    assert not any("standing rule" in a for a in actions)


# ── Dashboard ────────────────────────────────────────────────────────────────


def test_the_api_lists_rules_with_counts(two_rules):
    body = TestClient(app).get("/api/v2/rules").json()
    assert body["total"] == 2 and body["enabled"] == 1
    assert body["path"] == str(rules_mod.rules_path())
    assert [r["id"] for r in body["rules"]] == ["explicit-add", "new-file"]


def test_the_api_switches_a_rule(two_rules):
    client = TestClient(app)
    res = client.post("/api/v2/rules/new-file?enabled=true", headers=HEADERS)
    assert res.status_code == 200 and res.json()["enabled"] is True
    assert [r.enabled for r in load_rules()] == [True, True]
    res = client.post("/api/v2/rules/new-file?enabled=false", headers=HEADERS)
    assert res.json()["enabled"] is False
    assert [r.enabled for r in load_rules()] == [True, False]


def test_the_switch_needs_the_dashboard_header(two_rules):
    res = TestClient(app).post("/api/v2/rules/new-file?enabled=true")
    assert res.status_code in (400, 403)
    assert [r.enabled for r in load_rules()] == [True, False]


def test_switching_an_unknown_rule_is_a_404(two_rules):
    res = TestClient(app).post("/api/v2/rules/nope?enabled=true", headers=HEADERS)
    assert res.status_code == 404


# ── A switch reaches the folders that already take the rules ─────────────────


def _git(cwd, *args):
    import subprocess

    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


@pytest.fixture
def catalog_project(tmp_path, monkeypatch):
    """A catalog project with one worktree; both have an active feature."""
    from coworker import config
    from coworker.models import ProjectCatalog, ProjectEntry

    monkeypatch.setattr(config, "GLOBAL_DIR", tmp_path / "global")
    repo = tmp_path / "proj"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "-c", "user.email=t@example.com", "-c", "user.name=t",
         "commit", "-q", "--allow-empty", "-m", "init")
    tree = tmp_path / "proj-worktrees" / "feat-a"
    _git(repo, "worktree", "add", "-q", "-b", "feat/feat-a", str(tree))
    for folder in (repo, tree):
        inject_feature(FeatureConfig(name="feat-a", description="d"), project_dir=folder)
    config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="proj", local_path=str(repo))]))
    return repo, tree


def test_a_switch_is_written_into_the_project_and_its_worktree(two_rules, catalog_project):
    repo, tree = catalog_project
    res = TestClient(app).post("/api/v2/rules/new-file?enabled=true", headers=HEADERS)
    assert sorted(res.json()["synced"]) == sorted(str(f / "CLAUDE.local.md") for f in (repo, tree))
    for folder in (repo, tree):
        text = (folder / "CLAUDE.local.md").read_text()
        assert "Write derived content to a new file." in text
        assert text.count(RULES_START) == 1 and "Active Feature: feat-a" in text


def test_switching_the_last_rule_off_and_on_again_still_reaches_the_folder(two_rules, catalog_project):
    repo, _ = catalog_project
    client = TestClient(app)
    client.post("/api/v2/rules/explicit-add?enabled=false", headers=HEADERS)
    assert RULES_START not in (repo / "CLAUDE.local.md").read_text()
    client.post("/api/v2/rules/explicit-add?enabled=true", headers=HEADERS)
    assert "Stage explicit paths only." in (repo / "CLAUDE.local.md").read_text()


def test_a_folder_without_a_feature_is_left_alone(two_rules, catalog_project, tmp_path):
    from coworker import config
    from coworker.models import ProjectEntry

    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "CLAUDE.local.md").write_text("# mine\n")
    catalog = config.load_project_catalog()
    catalog.projects.append(ProjectEntry(name="plain", local_path=str(plain)))
    catalog.projects.append(ProjectEntry(name="gone", local_path=str(tmp_path / "gone")))
    config.save_project_catalog(catalog)

    res = TestClient(app).post("/api/v2/rules/new-file?enabled=true", headers=HEADERS)
    assert len(res.json()["synced"]) == 2
    assert (plain / "CLAUDE.local.md").read_text() == "# mine\n"


def test_a_switch_that_changes_nothing_reports_no_folder(two_rules, catalog_project):
    res = TestClient(app).post("/api/v2/rules/explicit-add?enabled=true", headers=HEADERS)
    assert res.json()["synced"] == []
