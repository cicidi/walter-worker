"""Tests for coworker.memory.inject — CLAUDE.local.md snapshot injection."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from coworker.memory.inject import (
    build_snapshot,
    inject_into_local_md,
    remove_snapshot,
)


class TestBuildSnapshot:
    def test_empty_results(self):
        mock_client = MagicMock()
        mock_client.search.return_value = []
        snapshot = build_snapshot(mock_client, project="test-project")
        assert "<!-- MEMORY:test-project START -->" in snapshot
        assert "No stored memories yet" in snapshot
        assert "<!-- MEMORY:test-project END -->" in snapshot

    def test_with_entries(self):
        mock_client = MagicMock()
        mock_client.search.return_value = [
            {"memory": "Use ruff for linting", "metadata": {"type": "convention"}},
            {"memory": "Prefer Chinese", "metadata": {"type": "preference"}},
            {"memory": "MCP 403 retry pattern", "metadata": {"type": "lesson"}},
        ]
        snapshot = build_snapshot(mock_client, project="test")
        assert "Use ruff" in snapshot
        assert "Prefer Chinese" in snapshot
        assert "MCP 403" in snapshot
        assert snapshot.count("- 📋") >= 1
        assert snapshot.count("- ⚙️") >= 1
        assert snapshot.count("- 🔧") >= 1

    def test_search_error_handled_gracefully(self):
        mock_client = MagicMock()
        mock_client.search.side_effect = RuntimeError("search down")
        snapshot = build_snapshot(mock_client)
        assert "No stored memories yet" in snapshot


class TestInjectIntoLocalMd:
    def test_creates_file_if_missing(self, tmp_path):
        path = tmp_path / "CLAUDE.local.md"
        snapshot = "<!-- MEMORY:test START -->\ncontent\n<!-- MEMORY:test END -->"
        result = inject_into_local_md(str(path), snapshot, project="test")
        assert result is True
        assert path.exists()
        assert "content" in path.read_text()

    def test_replaces_existing_block(self, tmp_path):
        path = tmp_path / "CLAUDE.local.md"
        path.write_text("some content\n<!-- MEMORY:test START -->\nold\n<!-- MEMORY:test END -->\nmore")
        snapshot = "<!-- MEMORY:test START -->\nnew\n<!-- MEMORY:test END -->"
        result = inject_into_local_md(str(path), snapshot, project="test")
        assert result is True
        content = path.read_text()
        assert "new" in content
        assert "old" not in content
        assert "some content" in content
        assert "more" in content

    def test_appends_if_no_existing_block(self, tmp_path):
        path = tmp_path / "CLAUDE.local.md"
        path.write_text("existing content")
        snapshot = "<!-- MEMORY:test START -->\nnew snapshot\n<!-- MEMORY:test END -->"
        result = inject_into_local_md(str(path), snapshot, project="test")
        assert result is True
        content = path.read_text()
        assert "existing content" in content
        assert "new snapshot" in content

    def test_no_change_if_block_identical(self, tmp_path):
        path = tmp_path / "CLAUDE.local.md"
        snapshot = "<!-- MEMORY:test START -->\nsame\n<!-- MEMORY:test END -->"
        path.write_text("before\n" + snapshot + "\nafter")
        result = inject_into_local_md(str(path), snapshot, project="test")
        assert result is False

    def test_different_project_markers(self, tmp_path):
        path = tmp_path / "CLAUDE.local.md"
        path.write_text("<!-- MEMORY:proj-a START -->\na\n<!-- MEMORY:proj-a END -->")
        snapshot_b = "<!-- MEMORY:proj-b START -->\nb\n<!-- MEMORY:proj-b END -->"
        result = inject_into_local_md(str(path), snapshot_b, project="proj-b")
        assert result is True
        content = path.read_text()
        assert "proj-a" in content
        assert "proj-b" in content


class TestRemoveSnapshot:
    def test_removes_existing_block(self, tmp_path):
        path = tmp_path / "CLAUDE.local.md"
        path.write_text("before\n<!-- MEMORY:test START -->\nblock\n<!-- MEMORY:test END -->\nafter")
        result = remove_snapshot(str(path), project="test")
        assert result is True
        content = path.read_text()
        assert "before" in content
        assert "after" in content
        assert "block" not in content

    def test_noop_if_no_block(self, tmp_path):
        path = tmp_path / "CLAUDE.local.md"
        path.write_text("no markers here")
        result = remove_snapshot(str(path), project="test")
        assert result is False

    def test_noop_if_file_missing(self, tmp_path):
        result = remove_snapshot(str(tmp_path / "nonexistent.md"), project="test")
        assert result is False


class TestNotesForAFeature:
    """Which stored notes a feature gets, and how they are shown."""

    @staticmethod
    def _note(text, score, project="p", type_="lesson", id_=None):
        return {"id": id_ or text, "memory": text, "score": score, "created_at": "2026-11-20T10:00:00Z",
                "metadata": {"type": type_, "project": project}}

    def _client(self, by_project):
        client = MagicMock()
        client.search.side_effect = lambda query, filters, top_k, track_use: by_project.get(filters["project"], [])
        return client

    def test_query_joins_what_the_feature_says_and_skips_empty_fields(self):
        from coworker.memory.inject import feature_query
        assert feature_query("sdd", "spec  first\nthen code", "", "", "IMPL-AK done") == "sdd spec first then code IMPL-AK done"

    def test_searches_only_the_features_projects_and_does_not_count_as_a_use(self):
        from coworker.memory.inject import pick_for_feature
        client = self._client({"a": [self._note("alpha rule about tests", 0.9, "a")]})
        pick_for_feature(client, "q", ["a", "b"])
        calls = client.search.call_args_list
        assert [c.kwargs["filters"] for c in calls] == [
            {"project": "a", "state": "active"}, {"project": "b", "state": "active"}]
        assert all(c.kwargs["track_use"] is False for c in calls)

    def test_takes_the_best_scores_across_projects_up_to_the_limit(self):
        from coworker.memory.inject import pick_for_feature
        client = self._client({
            "a": [self._note("one fish", 0.5, "a"), self._note("two birds", 0.9, "a")],
            "b": [self._note("three cats", 0.7, "b")],
        })
        picked = pick_for_feature(client, "q", ["a", "b"], limit=2, rules_only=False)
        assert [r["memory"] for r in picked] == ["two birds", "three cats"]

    def test_skips_a_note_that_mostly_repeats_one_already_picked(self):
        from coworker.memory.inject import pick_for_feature
        client = self._client({"a": [
            self._note("always run the full suite before a commit", 0.9, "a"),
            self._note("always run the full suite before any commit", 0.8, "a"),
            self._note("docs edits stay under ten lines", 0.7, "a"),
        ]})
        picked = pick_for_feature(client, "q", ["a"], limit=5, rules_only=False)
        assert [r["score"] for r in picked] == [0.9, 0.7]

    def test_a_note_stored_in_two_languages_is_picked_once(self):
        """No ordinary word is shared; the file names are."""
        from coworker.memory.inject import pick_for_feature
        client = self._client({"a": [
            self._note("同一 concern 出现在两条路径：wayfinder-import 既在 sdd-spec-wayfinder-import.md 又在 features/wayfinder-import/", 0.9, "a"),
            self._note("In the repository, wayfinder-import exists both as sdd-spec-wayfinder-import.md and under features/wayfinder-import/", 0.8, "a"),
            self._note("The build order is build_reader.py then build_site.py", 0.7, "a"),
        ]})
        picked = pick_for_feature(client, "q", ["a"], limit=5, rules_only=False)
        assert [r["score"] for r in picked] == [0.9, 0.7]

    @pytest.mark.parametrize("text, kept", [
        ("User's rule for SDD repos: spec writing has a single entry point", True),
        ("User requires that every change bundle carries a review line", True),
        ("The user prefers plain wording", True),
        ("用户要求：先确认问的是文件内容还是 feature 的范围", True),
        ("用户指出：机器门只扫描一个目录", True),
        ("In the user's repository, wayfinder-import exists in two places", False),
        ("The user's session on December 5, 2026 is tagged with a feature", False),
        ("User's repository keeps specs under docs/features", False),
        ("As of November 6, 2026, the README names three commands", False),
        ("在该仓库中，harness 的 Oracle 定义在 SPEC-STANDARD.md", False),
    ])
    def test_only_what_the_user_said_counts_as_a_rule(self, text, kept):
        from coworker.memory.inject import states_a_user_rule
        assert states_a_user_rule(self._note(text, 0.9)) is kept

    def test_a_preference_always_counts(self):
        from coworker.memory.inject import states_a_user_rule
        assert states_a_user_rule(self._note("plain wording, short sentences", 0.9, type_="preference"))

    def test_rules_only_is_the_default_and_fills_the_limit_from_lower_ranks(self):
        from coworker.memory.inject import pick_for_feature
        client = self._client({"a": [
            self._note("In the repository the oracle lives in one file", 0.95, "a"),
            self._note("User's rule: run the review before the commit", 0.80, "a"),
            self._note("As of November the judge was DeepSeek", 0.75, "a"),
            self._note("用户要求：文档改动不超过十行", 0.70, "a"),
        ]})
        picked = pick_for_feature(client, "q", ["a"], limit=2)
        assert [r["score"] for r in picked] == [0.80, 0.70]
        assert client.search.call_args.kwargs["top_k"] == 16

    def test_block_is_marked_short_and_says_notes_can_be_outdated(self):
        from coworker.memory.inject import feature_block
        block = feature_block("sdd", [self._note("x" * 400, 0.9, "the-lab", "convention")])
        lines = block.splitlines()
        assert lines[0] == "<!-- MEMORY:sdd START -->" and lines[-1] == "<!-- MEMORY:sdd END -->"
        assert "possibly outdated" in block
        note = next(line for line in lines if line.startswith("- ["))
        assert note.startswith("- [convention · the-lab · 2026-11-20] ")
        assert len(note) <= len("- [convention · the-lab · 2026-11-20] ") + 160 and note.endswith("…")

    def test_block_says_so_when_nothing_matches(self):
        from coworker.memory.inject import feature_block
        assert "no stored note matches" in feature_block("sdd", [])
