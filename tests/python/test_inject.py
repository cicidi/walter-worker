"""Tests for ww.memory.inject — CLAUDE.local.md snapshot injection."""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from ww import places
from ww.memory.inject import (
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
        from ww.memory.inject import feature_query
        assert feature_query("sdd", "spec  first\nthen code", "", "", "IMPL-AK done") == "sdd spec first then code IMPL-AK done"

    def test_searches_only_the_features_projects_and_does_not_count_as_a_use(self):
        from ww.memory.inject import pick_for_feature
        client = self._client({"a": [self._note("alpha rule about tests", 0.9, "a")]})
        pick_for_feature(client, "q", ["a", "b"])
        calls = client.search.call_args_list
        assert [c.kwargs["filters"] for c in calls] == [
            {"project": "a", "state": "active"}, {"project": "b", "state": "active"}]
        assert all(c.kwargs["track_use"] is False for c in calls)

    def test_takes_the_best_scores_across_projects_up_to_the_limit(self):
        from ww.memory.inject import pick_for_feature
        client = self._client({
            "a": [self._note("one fish", 0.5, "a"), self._note("two birds", 0.9, "a")],
            "b": [self._note("three cats", 0.7, "b")],
        })
        picked = pick_for_feature(client, "q", ["a", "b"], limit=2, rules_only=False)
        assert [r["memory"] for r in picked] == ["two birds", "three cats"]

    def test_skips_a_note_that_mostly_repeats_one_already_picked(self):
        from ww.memory.inject import pick_for_feature
        client = self._client({"a": [
            self._note("always run the full suite before a commit", 0.9, "a"),
            self._note("always run the full suite before any commit", 0.8, "a"),
            self._note("docs edits stay under ten lines", 0.7, "a"),
        ]})
        picked = pick_for_feature(client, "q", ["a"], limit=5, rules_only=False)
        assert [r["score"] for r in picked] == [0.9, 0.7]

    def test_a_note_stored_in_two_languages_is_picked_once(self):
        """No ordinary word is shared; the file names are."""
        from ww.memory.inject import pick_for_feature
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
        from ww.memory.inject import states_a_user_rule
        assert states_a_user_rule(self._note(text, 0.9)) is kept

    def test_a_preference_always_counts(self):
        from ww.memory.inject import states_a_user_rule
        assert states_a_user_rule(self._note("plain wording, short sentences", 0.9, type_="preference"))

    def test_rules_only_is_the_default_and_fills_the_limit_from_lower_ranks(self):
        from ww.memory.inject import pick_for_feature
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
        from ww.memory.inject import feature_block
        block = feature_block("sdd", [self._note("x" * 400, 0.9, "the-lab", "convention")])
        lines = block.splitlines()
        assert lines[0] == "<!-- MEMORY:sdd START -->" and lines[-1] == "<!-- MEMORY:sdd END -->"
        assert "possibly outdated" in block
        note = next(line for line in lines if line.startswith("- ["))
        assert note.startswith("- [convention · the-lab · 2026-11-20] ")
        assert len(note) <= len("- [convention · the-lab · 2026-11-20] ") + 160 and note.endswith("…")

    def test_block_says_so_when_nothing_matches(self):
        from ww.memory.inject import feature_block
        assert "no stored note matches" in feature_block("sdd", [])


class TestNotesFile:
    """The file the SessionStart hook reads, and the process that fills it."""

    @pytest.fixture(autouse=True)
    def _home(self, tmp_path, monkeypatch):
        monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
        self.home = tmp_path

    def test_written_in_one_step_and_leaves_no_temp_file(self):
        from ww.memory.inject import write_feature_notes
        path = write_feature_notes("sdd", "old")
        write_feature_notes("sdd", "new block")
        assert path == self.home / ".ww/memory/feature-notes/sdd.md"
        assert path.read_text(encoding="utf-8") == "new block\n"
        assert [p.name for p in path.parent.iterdir()] == ["sdd.md"]

    @pytest.mark.parametrize("name", ["../x", "a/b", "", ".hidden", "a b", "Sdd", "a.b"])
    def test_a_name_that_is_not_a_plain_file_name_is_refused(self, name):
        from ww.memory.inject import notes_file
        with pytest.raises(ValueError):
            notes_file(name)

    @pytest.mark.real_notes_refresh
    def test_refresh_starts_a_detached_process_and_logs_its_output(self, monkeypatch):
        from ww.memory import inject
        calls = []
        monkeypatch.setattr(inject.subprocess, "Popen", lambda *a, **k: calls.append((a, k)))
        assert inject.refresh_in_background("sdd") is True
        (argv,), kwargs = calls[0]
        assert argv == inject.refresh_argv("sdd") and argv[-4:] == ["memory", "feature-notes", "sdd", "--write"]
        assert kwargs["start_new_session"] is True
        log = self.home / ".ww/logs/feature-notes.log"
        assert kwargs["stdout"].name == str(log)
        # The log says when and for which feature, so an error under it can be placed.
        assert re.fullmatch(r"\[\d{4}-\d\d-\d\d \d\d:\d\d\] sdd: looking up notes\n", log.read_text(encoding="utf-8"))

    def test_the_refresh_command_line_really_runs_and_ignores_the_folder_it_starts_in(self, tmp_path):
        """Run the real argv. A `types.py` in the folder must not shadow the standard module."""
        import os
        import subprocess

        from ww.memory import inject
        (tmp_path / "types.py").write_text("raise SystemExit(\"imported from the project folder\")\n")
        argv = inject.refresh_argv("sdd")
        env = {**os.environ, "PYTHONPATH": str(Path(inject.__file__).parents[2])}
        result = subprocess.run(argv[:-2] + ["--help"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr or result.stdout
        assert "--write" in result.stdout

    @pytest.mark.real_notes_refresh
    def test_refresh_does_nothing_when_switched_off_or_the_name_is_odd(self, monkeypatch):
        from ww.memory import inject
        calls = []
        monkeypatch.setattr(inject.subprocess, "Popen", lambda *a, **k: calls.append(a))
        assert inject.refresh_in_background("../x") is False
        places.mkdir(self.home / ".ww/memory/feature-notes")
        (self.home / ".ww/memory/feature-notes/off").touch()
        assert inject.refresh_in_background("sdd") is False
        assert calls == []

    @pytest.mark.real_notes_refresh
    def test_refresh_that_cannot_start_is_not_an_error(self, monkeypatch):
        from ww.memory import inject

        def boom(*a, **k):
            raise OSError("no such interpreter")
        monkeypatch.setattr(inject.subprocess, "Popen", boom)
        assert inject.refresh_in_background("sdd") is False


class TestFeatureNotesCommand:
    """`ww memory feature-notes --write`."""

    @pytest.fixture(autouse=True)
    def _setup(self, tmp_path, monkeypatch):
        from ww.config import FeatureConfig
        monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
        self.home = tmp_path
        self.found = [{"id": "1", "memory": "User requires a review line in every commit", "score": 0.9,
                       "created_at": "2026-11-20T10:00:00Z", "metadata": {"type": "convention", "project": "lab"}}]
        feature = FeatureConfig(name="sdd", description="spec first")
        feature.projects = [type("P", (), {"name": "lab"})()]
        monkeypatch.setattr("ww.config.load_feature", lambda name: feature if name == "sdd" else None)
        client = MagicMock()
        client.search.side_effect = lambda **k: self.found
        monkeypatch.setattr("ww.memory.mem0_client.Mem0Client.from_config", lambda: client)

    def _run(self, *args):
        from click.testing import CliRunner
        from ww.cli import main
        return CliRunner().invoke(main, ["memory", "feature-notes", *args])

    def test_without_write_nothing_is_saved(self):
        result = self._run("sdd")
        assert result.exit_code == 0, result.output
        assert "User requires a review line" in result.output
        assert not (self.home / ".ww/memory/feature-notes").exists()

    def test_write_saves_the_block(self):
        result = self._run("sdd", "--write")
        assert result.exit_code == 0, result.output
        saved = (self.home / ".ww/memory/feature-notes/sdd.md").read_text(encoding="utf-8")
        assert saved.startswith("<!-- MEMORY:sdd START -->") and "User requires a review line" in saved
        assert "saved 1 notes" in result.output

    def test_an_empty_search_does_not_wipe_the_saved_notes(self):
        self._run("sdd", "--write")
        self.found = []
        result = self._run("sdd", "--write")
        assert "failed or found nothing" in result.output and "left as it is" in result.output
        assert "User requires" in (self.home / ".ww/memory/feature-notes/sdd.md").read_text(encoding="utf-8")

    def test_switched_off_saves_nothing(self):
        places.mkdir(self.home / ".ww/memory/feature-notes")
        (self.home / ".ww/memory/feature-notes/off").touch()
        result = self._run("sdd", "--write")
        assert "switched off" in result.output
        assert not (self.home / ".ww/memory/feature-notes/sdd.md").exists()
        assert "User requires" not in result.output  # no search was made

    def test_the_setting_is_asked_before_the_file_named_off(self):
        """memory.feature_notes in walter-worker.json decides first, as it does in the session-start hook."""
        import json
        from pathlib import Path

        from ww.memory import inject
        places.mkdir(self.home / ".ww/memory/feature-notes")
        (self.home / ".ww/memory/feature-notes/off").touch()
        assert inject.notes_switched_off() is True
        file = Path(places.env("WW_CONFIG"))
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({"memory": {"feature_notes": True}}))
        assert inject.notes_switched_off() is False
        (self.home / ".ww/memory/feature-notes/off").unlink()
        file.write_text(json.dumps({"memory": {"feature_notes": False}}))
        assert inject.notes_switched_off() is True

    def test_unknown_feature_is_an_error(self):
        assert self._run("nope").exit_code != 0


@pytest.mark.parametrize("there", [None, "CLAUDE.local.md"])
def test_the_private_file_of_the_home_folder_is_written(tmp_path, monkeypatch, there):
    """walter-worker TST-BE, TST-BF: the blocks of `ww memory refresh` and of the autoworker, in the home folder."""
    from click.testing import CliRunner

    from ww.autoworker.engine import AutoWorkerAgent
    from ww.cli import main
    from ww.memory import mem0_client, wrong_history

    def no_store():  # not the one that may run on this machine
        raise RuntimeError("no store")
    monkeypatch.setattr(mem0_client.Mem0Client, "from_config", no_store)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(wrong_history, "extract_rules", lambda *_: [
        {"severity": "critical", "category": "git", "rule": "Look first", "date": "2026-12-28", "summary": "x"}])
    if there:
        (tmp_path / there).write_text("# Mine\n")
    AutoWorkerAgent(None, None, state_dir=str(tmp_path / "state"))._inject_wrong_history()
    file = tmp_path / (there or "CLAUDE.local.md")
    assert "Look first" in file.read_text()
    assert CliRunner().invoke(main, ["memory", "refresh"]).exit_code == 0
    assert [p.name for p in tmp_path.glob("*.local.md")] == [file.name]
