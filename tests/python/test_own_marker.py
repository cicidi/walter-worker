"""walter-worker writes FEATURE and still reads WW-FEATURE, which it wrote for a short time (feature-system ARD-K).

In a file that has both, the WW-FEATURE block is the one that counts.
"""
import importlib.util
import re
from pathlib import Path

import pytest

from coworker import lead, purge
from coworker.adapters import claude
from coworker.dashboard import spec_progress
from coworker.features import manager
from coworker.models import FeatureConfig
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


def test_the_brief_reads_the_own_marker(tmp_path):
    assert lead.feature_of(checkout(tmp_path, OWN))["feature"] == "mine"
    assert lead.feature_of(checkout(tmp_path, SHARED + OWN))["feature"] == "mine"
    assert lead.feature_of(checkout(tmp_path, SHARED))["feature"] == "theirs"


@pytest.mark.parametrize("before", [OWN, SHARED, OWN + SHARED, SHARED + OWN, OWN.replace("WW-FEATURE", "INITIATIVE")])
def test_activation_writes_feature_and_replaces_every_older_block(tmp_path, before, temp_features_dir):
    """TST-T: whatever block was there, one FEATURE block is left, and the user's own text stays."""
    folder = checkout(tmp_path, "# notes\n\n" + before + "\nmy own line\n")
    manager_ = manager.FeatureManager(project_dir=folder)
    manager.save_feature(FeatureConfig(name="next"))
    manager_.activate("next")
    text = (folder / "CLAUDE.local.md").read_text()
    assert re.findall(r"<!-- (\S+) (?:START|END) -->", text) == ["FEATURE:next"] * 2
    assert "# notes" in text and "my own line" in text
    assert gate().feature_of(str(folder)) == "next"

    manager_.deactivate()
    text = (folder / "CLAUDE.local.md").read_text()
    assert "FEATURE:" not in text and "my own line" in text


def test_a_block_left_open_does_not_take_the_text_after_it():
    text = "<!-- FEATURE:theirs START -->\nopen\n" + OWN + "my line\n"
    out = local_claude_md.inject_feature_into_local_md(text, SHARED.replace("theirs", "next"))
    assert "WW-FEATURE:mine" not in out and "my line" in out and out.count("<!-- FEATURE:next START") == 1
    text = "<!-- WW-FEATURE:old START -->\nopen\nmy line\n" + SHARED
    assert "my line" in local_claude_md.drop_feature_blocks(text)



def test_a_block_left_open_and_a_whole_one_of_the_same_name():
    """What stands between the two may be the user's."""
    text = "<!-- FEATURE:theirs START -->\nopen\nmy line\n" + SHARED
    for out in (local_claude_md.drop_feature_blocks(text), purge.strip_blocks(text)[0],
                local_claude_md.remove_feature_from_local_md(text, "theirs"),
                local_claude_md.inject_feature_into_local_md(text, SHARED)):
        assert "my line" in out
        assert out.count("<!-- FEATURE:theirs END -->") <= 1



@pytest.mark.parametrize("text", [
    "<!-- FEATURE:old START -->\nMY NOTES\n",
    "<!-- FEATURE:theirs START -->\nMY NOTES\n" + SHARED + "MORE\n<!-- FEATURE:theirs END -->\nend\n",
])
def test_an_open_block_stops_activation_and_deactivation_and_is_named(tmp_path, text):
    """It would stay the active feature, and the next run could take the user's text as its block."""
    f = tmp_path / "CLAUDE.local.md"
    f.write_text(text)
    for act in (lambda: claude.inject_feature(FeatureConfig(name="next", description="d"), tmp_path),
                lambda: claude.remove_feature(tmp_path)):
        with pytest.raises(claude.OpenBlock, match="FEATURE:(old|theirs)"):
            act()
        assert f.read_text() == text


def test_an_upgrade_does_not_change_which_feature_is_active():
    from coworker.marker_migration import migrate_text

    old = "<!-- INITIATIVE:old START -->\n<!-- INITIATIVE:old END -->\n"
    assert local_claude_md.active_feature(migrate_text(SHARED + old)) == "theirs"
    assert local_claude_md.active_feature(migrate_text(OWN + old)) == "mine"


def test_the_tracker_issue_is_read_from_the_chosen_block(tmp_path):
    theirs = SHARED.replace("theirs\n<!--", "theirs\nTracker issue: other/repo#1\n<!--")
    ours = OWN.replace("mine\n<!--", "mine\nTracker issue: me/repo#2\n<!--")
    assert "other/repo#1" in theirs and "me/repo#2" in ours
    assert lead.feature_of(checkout(tmp_path, theirs + ours)) == {"feature": "mine", "tracker_issue": "me/repo#2"}
    assert lead.feature_of(checkout(tmp_path, theirs + OWN))["tracker_issue"] == ""
