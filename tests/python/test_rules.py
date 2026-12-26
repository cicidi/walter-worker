"""Standing rules: the file, the CLAUDE.local.md block, and the dashboard switch."""
from __future__ import annotations

import pytest
import yaml
from coworker import backup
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
    set_enabled,
)
from fastapi.testclient import TestClient

HEADERS = {"X-Coworker-Dashboard": "1"}


def save_rules(rules: list[Rule]) -> None:
    rules_mod.rules_path().write_text(yaml.safe_dump({"rules": [r.model_dump() for r in rules]}, sort_keys=False))


@pytest.fixture
def two_rules():
    save_rules([
        Rule(id="explicit-add", text="Stage explicit paths only.", category="safety", enabled=True),
        Rule(id="new-file", text="Write derived content to a new file.", category="habit", enabled=False),
    ])


def test_a_missing_file_means_no_rules():
    assert load_rules() == []
    assert build_rules_block([]) is None


def test_the_rules_are_read_in_the_order_of_the_file(two_rules):
    loaded = load_rules()
    assert [r.id for r in loaded] == ["explicit-add", "new-file"]
    assert [r.enabled for r in loaded] == [True, False]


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
    assert "<!-- FEATURE:demo START -->" in text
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
    assert "<!-- FEATURE:demo START -->" in text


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


# ── Nothing of the user's is lost (PRD-AX, TST-BE) ───────────────────────────

BY_HAND = """\
# My rules, sorted by how much they hurt.
owner: me            # an extra key
rules:
  - id: explicit-add
    text: "Stage explicit paths only."
    enabled: true    # since the lost commit
    since: 2026-11-04

  # The next one is on trial.
  - {id: new-file, text: 'Write to a new file.', enabled: no, why: [a, b]}
  - text: >
      A folded text
      of two lines.
    id: folded
    note: no switch here yet
notes: |
  enabled: false
"""


def one_line_changed(before: str, after: str) -> tuple[str, str]:
    old, new = before.splitlines(), after.splitlines()
    assert len(old) == len(new)
    (pair,) = [(a, b) for a, b in zip(old, new) if a != b]
    return pair


def test_a_switch_changes_only_the_line_of_its_rule():
    path = rules_mod.rules_path()
    path.write_text(BY_HAND)
    set_enabled("explicit-add", False)
    assert one_line_changed(BY_HAND, path.read_text()) == (
        "    enabled: true    # since the lost commit", "    enabled: false    # since the lost commit")
    set_enabled("explicit-add", True)
    assert path.read_text() == BY_HAND
    set_enabled("new-file", True)
    assert "{id: new-file, text: 'Write to a new file.', enabled: true, why: [a, b]}" in path.read_text()


def test_a_rule_without_the_key_gets_one_line_more():
    path = rules_mod.rules_path()
    path.write_text(BY_HAND)
    assert set_enabled("folded", True).enabled is True
    assert path.read_text() == BY_HAND.replace("    id: folded\n", "    enabled: true\n    id: folded\n")
    assert [r.enabled for r in load_rules()] == [True, False, True]


def test_a_rule_on_one_line_without_the_key_is_switched():
    path = rules_mod.rules_path()
    path.write_text("rules: [{id: a, text: b}]  # short\n")
    set_enabled("a", True)
    assert path.read_text() == "rules: [{id: a, enabled: true, text: b}]  # short\n"


def test_a_switch_is_backed_up_and_one_to_the_same_value_writes_nothing():
    path = rules_mod.rules_path()
    path.write_text(BY_HAND)
    path.chmod(0o600)
    set_enabled("explicit-add", True)
    assert not backup.BACKUP_ROOT.exists()
    set_enabled("explicit-add", False)
    (kept,) = [p for p in backup.BACKUP_ROOT.rglob("rules.yaml")]
    assert kept.read_text() == BY_HAND
    assert path.stat().st_mode & 0o777 == 0o600


def test_line_ends_a_byte_order_mark_and_a_link_stay(tmp_path):
    """The file can come from Windows, or be a link into a folder of dotfiles."""
    real = tmp_path / "dotfiles-rules.yaml"
    before = b"\xef\xbb\xbf# r\xc3\xa8gles\r\nrules:\r\n- id: a\r\n  text: b\r\n  enabled: false\r\n"
    real.write_bytes(before)
    rules_mod.rules_path().symlink_to(real)
    set_enabled("a", True)
    assert real.read_bytes() == before.replace(b"false", b"true")
    assert rules_mod.rules_path().is_symlink()


SHARED = """\
defaults: &on true
rules:
- {id: a, text: x, enabled: *on}
- {id: b, text: y, enabled: *on}
"""


def test_a_switch_that_would_change_more_is_refused():
    """The value stands in one place and is used in three: changing it would switch two rules."""
    path = rules_mod.rules_path()
    path.write_text(SHARED)
    with pytest.raises(rules_mod.NotSwitched, match="'a'.*by hand"):
        set_enabled("a", False)
    answer = TestClient(app).post("/api/v2/rules/a?enabled=false", headers=HEADERS)
    assert answer.status_code == 409 and "by hand" in answer.json()["detail"]
    assert path.read_text() == SHARED and not backup.BACKUP_ROOT.exists()


OPEN = f"# mine\n\n{RULES_START}\nold rule\n\nMy own note, below a marker that lost its end.\n"


def test_a_file_without_the_end_marker_is_left_and_named_by_an_activation(two_rules, tmp_path):
    target = tmp_path / "CLAUDE.local.md"
    target.write_text(OPEN)
    actions = inject_feature(FeatureConfig(name="demo"), project_dir=tmp_path)
    text = target.read_text()
    assert text.startswith(OPEN.rstrip()) and "Stage explicit paths only." not in text
    assert "<!-- FEATURE:demo START -->" in text, "the feature is active all the same"
    (said,) = [a for a in actions if str(target) in a]
    assert RULES_END in said and "not written" in said


@pytest.mark.parametrize("last", [True, False])
def test_a_switch_skips_a_file_without_the_end_marker_and_names_it(two_rules, catalog_project, last):
    repo, tree = catalog_project
    (repo / "CLAUDE.local.md").write_text(OPEN)
    rule = "new-file?enabled=true" if last else "explicit-add?enabled=false"
    body = TestClient(app).post(f"/api/v2/rules/{rule}", headers=HEADERS).json()
    assert body["synced"] == [str(tree / "CLAUDE.local.md")]
    assert body["skipped"] == [str(repo / "CLAUDE.local.md")]
    assert (repo / "CLAUDE.local.md").read_text() == OPEN


def test_text_between_a_lone_marker_and_a_whole_block_stays(two_rules, tmp_path):
    whole = f"{RULES_START}\nold\n{RULES_END}\n"
    (tmp_path / "CLAUDE.local.md").write_text(OPEN + whole)
    inject_feature(FeatureConfig(name="demo"), project_dir=tmp_path)
    assert (tmp_path / "CLAUDE.local.md").read_text().startswith((OPEN + whole).rstrip())


def test_a_rule_is_written_as_its_text_stands_every_time(tmp_path):
    text = r"Match \d and \1, never C:\new or \g<0>."
    save_rules([Rule(id="r", text=text, enabled=True)])
    for _ in range(3):
        inject_feature(FeatureConfig(name="demo"), project_dir=tmp_path)
        assert f"- **[habit]** {text}\n" in (tmp_path / "CLAUDE.local.md").read_text()
