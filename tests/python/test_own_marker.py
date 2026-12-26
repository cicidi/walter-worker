"""walter-worker's own feature marker, WW-FEATURE, is read wherever FEATURE is (PRD 2026-12-23 P1-5).

Nothing writes it yet. Every reader has to know it first: a session that is already running
keeps the hooks it started with, and would see no feature in a file written the new way.
In a file that has both, walter-worker's own block is the one that counts.
"""
import importlib.util
from pathlib import Path

from coworker import lead, purge
from coworker.adapters import claude
from coworker.dashboard import spec_progress
from coworker.features import manager
from coworker.semantic_merge import KEEP, classify_sections
from coworker.templates import local_claude_md

GATE = Path(__file__).resolve().parents[2] / "src/coworker/analytics/hooks/feature_gate.py"
OWN = "<!-- WW-FEATURE:mine START -->\n## Active Feature: mine\n<!-- WW-FEATURE:mine END -->\n"
SHARED = "<!-- FEATURE:theirs START -->\n## Active Feature: theirs\n<!-- FEATURE:theirs END -->\n"


def gate():
    spec = importlib.util.spec_from_file_location("feature_gate_for_marker", GATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def checkout(tmp_path, text):
    (tmp_path / "CLAUDE.local.md").write_text(text, encoding="utf-8")
    return tmp_path


def test_the_edit_gate_reads_the_own_marker(tmp_path):
    assert gate().feature_of(str(checkout(tmp_path, "# notes\n" + OWN))) == "mine"


def test_the_own_marker_counts_before_the_shared_one(tmp_path):
    for text in (OWN + SHARED, SHARED + OWN):
        folder = checkout(tmp_path, text)
        assert gate().feature_of(str(folder)) == "mine"
        assert manager._extract_active_name(text) == "mine"
        assert spec_progress._active(folder) == "mine"
        assert local_claude_md.active_feature(text) == "mine"


def test_the_shared_and_the_older_marker_are_still_read(tmp_path):
    assert local_claude_md.active_feature(SHARED) == "theirs"
    assert local_claude_md.active_feature("<!-- INITIATIVE:old START -->\n") == "old"
    assert local_claude_md.active_feature("# nothing\n") is None
    assert gate().feature_of(str(checkout(tmp_path, SHARED))) == "theirs"


def test_two_own_blocks_are_no_feature_for_the_gate(tmp_path):
    two = OWN + OWN.replace("mine", "other")
    assert gate().feature_of(str(checkout(tmp_path, two))) == ""


def test_an_own_block_is_dropped_removed_and_purged_like_a_feature_block(tmp_path):
    text = "# notes\n\n" + OWN + "\nafter\n"
    assert "WW-FEATURE" not in local_claude_md.drop_feature_blocks(text)
    assert "WW-FEATURE" not in local_claude_md.remove_feature_from_local_md(text, "mine")
    assert purge.strip_blocks(text)[1] == ["WW-FEATURE:mine"]
    assert claude.FEATURE_MARKER_RE.search(text)
    assert claude._FEATURE_MARK.search(text)


def test_a_merge_keeps_a_section_with_an_own_block():
    current = ("## Active Feature: mine\n<!-- WW-FEATURE:mine START -->\n"
               "the user's real active context\n<!-- WW-FEATURE:mine END -->\n")
    future = "## Active Feature: mine\n_(none configured)_\n"
    section = [x for x in classify_sections(current, future) if x.heading.startswith("## Active Feature")]
    assert section and section[0].category == KEEP
    assert "the user's real active context" in section[0].current_content


def test_the_tech_lead_brief_reads_the_own_marker(tmp_path):
    assert lead.feature_of(checkout(tmp_path, OWN))["feature"] == "mine"
    assert lead.feature_of(checkout(tmp_path, SHARED + OWN))["feature"] == "mine"
    assert lead.feature_of(checkout(tmp_path, SHARED))["feature"] == "theirs"
