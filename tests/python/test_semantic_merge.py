# tests/python/test_semantic_merge.py
import pytest

from coworker.semantic_merge import (
    classify_sections,
    apply_merge,
    verify_protected,
    protected_ranges,
    parse_sections,
    sections_to_text,
    _is_placeholder,
    SectionClassification,
    OVERWRITE,
    MERGE_ADD,
    KEEP,
    OUTDATED,
    CONFLICT,
    next_base,
)

CURRENT = """# Project CLAUDE.md

## Identity
python, fastapi

## My Custom Rules
my custom content

<!-- PROTECTED -->
do not touch
<!-- END PROTECTED -->

## Context Management
old version
"""

FUTURE = """# Project CLAUDE.md

## Identity
python, fastapi, pydantic

## Context Management
new version

## Workflow Heuristics
new workflow guide
"""


class TestClassifySections:
    def test_overwrite_identity(self):
        c = classify_sections(CURRENT, FUTURE)
        identity = [x for x in c if x.category == OVERWRITE and "Identity" in x.heading]
        assert len(identity) == 1

    def test_overwrite_context_mgmt(self):
        c = classify_sections(CURRENT, FUTURE)
        ctx = [x for x in c if x.category == OVERWRITE and "Context Management" in x.heading]
        assert len(ctx) == 1

    def test_keep_custom_rules(self):
        c = classify_sections(CURRENT, FUTURE)
        keeps = [x for x in c if x.category == KEEP]
        headings = [x.heading for x in keeps]
        assert any("Custom Rules" in h for h in headings)

    def test_merge_add_workflow(self):
        c = classify_sections(CURRENT, FUTURE)
        adds = [x for x in c if x.category == MERGE_ADD]
        assert any("Workflow Heuristics" in x.heading for x in adds)

    def test_protected_block_kept(self):
        c = classify_sections(CURRENT, FUTURE)
        protected = [x for x in c if "PROTECTED" in x.current_content]
        assert len(protected) >= 1
        assert protected[0].category == KEEP


class TestApplyMerge:
    def test_merged_contains_overwrite(self):
        c = classify_sections(CURRENT, FUTURE)
        result = apply_merge(c, CURRENT, FUTURE)
        assert "pydantic" in result
        assert "new version" in result

    def test_merged_keeps_custom(self):
        c = classify_sections(CURRENT, FUTURE)
        result = apply_merge(c, CURRENT, FUTURE)
        assert "my custom content" in result

    def test_merged_adds_new_sections(self):
        c = classify_sections(CURRENT, FUTURE)
        result = apply_merge(c, CURRENT, FUTURE)
        assert "new workflow guide" in result

    def test_merged_keeps_protected(self):
        c = classify_sections(CURRENT, FUTURE)
        result = apply_merge(c, CURRENT, FUTURE)
        assert "do not touch" in result

    def test_no_duplicate_headings(self):
        c = classify_sections(CURRENT, FUTURE)
        result = apply_merge(c, CURRENT, FUTURE)
        assert result.count("## Identity") == 1


class TestIsPlaceholder:
    """Cover _is_placeholder including all patterns and the line-37 fallthrough."""

    def test_empty_body_returns_false(self):
        assert _is_placeholder("") is False
        assert _is_placeholder("   ") is False
        assert _is_placeholder("\n") is False

    def test_none_configured_placeholder(self):
        assert _is_placeholder("_(none configured)_") is True

    def test_repo_url_placeholder(self):
        assert _is_placeholder("_Repo URL auto-discovered by AI._") is True

    def test_coworker_init_placeholder(self):
        assert _is_placeholder("_(run `ww init` to scan docs/ structure)_") is True
        assert _is_placeholder("_(run `coworker init` to scan docs/ structure)_") is True  # written before the name ww

    def test_none_configured_add_shared_placeholder(self):
        assert _is_placeholder(
            "_(none configured — add shared wikis, Slack channels, design docs)_"
        ) is True

    def test_placeholder_inside_larger_body(self):
        """Placeholder detection is substring-based, not exact match."""
        assert _is_placeholder("Some text\n_(none configured)_\nmore text") is True

    def test_non_placeholder_body_returns_false(self):
        """Line 37: stripped body that doesn't match any pattern -> False."""
        assert _is_placeholder("This is actual content") is False
        assert _is_placeholder("## Section\nbody text") is False


class TestProtectedRanges:
    """Cover protected_ranges edge cases: unclosed markers (line 164-165)
    and end-without-start (silently ignored)."""

    def test_unclosed_marker_protects_to_eof(self):
        """Lines 164-165: start marker with no end — protects through end of file."""
        text = (
            "## Intro\n"
            "regular text\n"
            "<!-- PROTECTED -->\n"
            "secret content\n"
            "more secret content\n"
        )
        ranges = protected_ranges(text)
        assert ranges == [(3, 6)], f"Expected [(3,6)], got {ranges}"

    def test_end_without_start_ignored(self):
        """End marker without prior start is silently skipped."""
        text = (
            "## Intro\n"
            "some text\n"
            "<!-- END PROTECTED -->\n"
            "more text\n"
        )
        ranges = protected_ranges(text)
        assert ranges == []

    def test_nested_protected_blocks(self):
        """Nested protected markers produce overlapping ranges."""
        text = (
            "<!-- PROTECTED -->\n"
            "outer content\n"
            "<!-- PROTECTED -->\n"
            "inner content\n"
            "<!-- END PROTECTED -->\n"
            "outer still\n"
            "<!-- END PROTECTED -->\n"
        )
        ranges = protected_ranges(text)
        assert len(ranges) == 2
        assert ranges[0] == (3, 5)   # inner pair
        assert ranges[1] == (1, 7)   # outer pair


class TestSectionsToText:
    """Cover the line-137 early-return when header and sections are empty."""

    def test_empty_input_returns_empty_string(self):
        """Line 137: sections_to_text with empty header and no sections."""
        result = sections_to_text("", [])
        assert result == ""


class TestParseSectionsEdgeCases:
    """Cover parse_sections edge cases including heading-inside-fence
    (exercising line 109-110 header accumulation)."""

    def test_fenced_heading_not_treated_as_section(self):
        """A heading (#, ##, ###) inside a fenced code block before the
        first real heading should be treated as header content, not a section."""
        text = (
            "Preamble text\n"
            "```\n"
            "## Not a real heading\n"
            "body in fence\n"
            "```\n"
            "## Real Heading\n"
            "real body\n"
        )
        header, sections = parse_sections(text)
        assert "## Not a real heading" in header, (
            "Fenced heading should appear in header"
        )
        assert len(sections) == 1
        assert sections[0].heading == "## Real Heading"


class TestClassifySectionsEdgeCases:
    """Cover classification edges: placeholder KEEP (lines 214-215)."""

    def test_placeholder_future_triggers_keep(self):
        """Lines 213-215: when future body is a placeholder,
        the section is classified as KEEP with current content preserved."""
        current = (
            "## Active Feature: test\n"
            "_(none configured)_\n"
        )
        future = (
            "## Active Feature: test\n"
            "_(none configured)_\n"
        )
        # current == future, so it's already KEEP via the equality branch.
        # Force the placeholder path: modify current so it differs.
        current = (
            "## Active Feature: test\n"
            "user's real feature content\n"
        )
        # future still has the placeholder — the tool template
        c = classify_sections(current, future)
        section = [x for x in c if x.heading == "## Active Feature: test"]
        assert len(section) == 1
        assert section[0].category == KEEP, (
            "Placeholder future body should not overwrite user content"
        )
        assert section[0].current_content == "user's real feature content\n"

    def test_non_placeholder_different_body_triggers_overwrite(self):
        """Contrast: when future body is NOT a placeholder and differs,
        classification is OVERWRITE."""
        current = (
            "## Context Management\n"
            "old version\n"
        )
        future = (
            "## Context Management\n"
            "new version\n"
        )
        c = classify_sections(current, future)
        section = [x for x in c if x.heading == "## Context Management"]
        assert len(section) == 1
        assert section[0].category == OVERWRITE


class TestApplyMergeEdgeCases:
    """Cover apply_merge edges: OUTDATED (line 292) and unknown class (line 303)."""

    def test_outdated_classification_kept_as_is(self):
        """Line 292: OUTDATED classification keeps the original section."""
        classifications = [
            SectionClassification(
                heading="## Old Section",
                category=OUTDATED,
                current_content="old body\n",
            ),
        ]
        result = apply_merge(classifications, "## Old Section\nold body\n", "")
        assert "## Old Section" in result
        assert "old body" in result

    def test_unknown_classification_raises_value_error(self):
        """Line 303: a classification with an unknown category raises ValueError."""
        classifications = [
            SectionClassification(
                heading="## Bogus",
                category="UNKNOWN_CATEGORY",
                current_content="body\n",
            ),
        ]
        current = "## Bogus\nbody\n"
        with pytest.raises(ValueError, match="Unknown classification"):
            apply_merge(classifications, current, "")

    def test_merge_add_preserved_in_output(self):
        """MERGE_ADD sections are appended when they do not exist in current."""
        classifications = [
            SectionClassification(
                heading="## New Section",
                category=MERGE_ADD,
                future_content="new content\n",
            ),
        ]
        result = apply_merge(classifications, "## Existing\nold content\n", "")
        assert "## New Section" in result
        assert "new content" in result
        assert "## Existing" in result


class TestVerifyProtected:
    """Cover verify_protected: truncation (lines 320-321) and modification
    (line 325)."""

    def test_truncated_protected_span_detected(self):
        """Lines 320-321: when merged document is shorter than the protected
        span, a truncation violation is reported."""
        original = (
            "## Safe\n"
            "ok\n"
            "<!-- PROTECTED -->\n"
            "line one\n"
            "line two\n"
            "line three\n"
            "<!-- END PROTECTED -->\n"
        )
        # Merged is truncated — the protected span extends past its end.
        merged = (
            "## Safe\n"
            "ok\n"
            "<!-- PROTECTED -->\n"
            "line one\n"
        )
        violations = verify_protected(original, merged)
        assert len(violations) >= 1
        assert any("truncated" in v for v in violations)

    def test_modified_protected_span_detected(self):
        """Line 325: when protected content differs, a modification violation
        is reported."""
        original = (
            "## Safe\n"
            "ok\n"
            "<!-- PROTECTED -->\n"
            "secret content\n"
            "<!-- END PROTECTED -->\n"
        )
        merged = (
            "## Safe\n"
            "ok\n"
            "<!-- PROTECTED -->\n"
            "changed content\n"
            "<!-- END PROTECTED -->\n"
        )
        violations = verify_protected(original, merged)
        assert len(violations) >= 1
        assert any("modified" in v for v in violations)

    def test_no_violations_when_protected_intact(self):
        """Happy path: identical protected spans yield no violations."""
        original = (
            "## Safe\n"
            "ok\n"
            "<!-- PROTECTED -->\n"
            "secret content\n"
            "<!-- END PROTECTED -->\n"
        )
        violations = verify_protected(original, original)
        assert violations == []


    def test_line_shift_above_untouched_span_is_not_a_violation(self):
        """The check compared spans at their old line numbers, so a section
        above that grew by one line reported an untouched span as modified."""
        original = (
            "## Above\n"
            "old\n"
            "<!-- PROTECTED -->\n"
            "secret content\n"
            "<!-- END PROTECTED -->\n"
        )
        merged = (
            "## Above\n"
            "new\n"
            "one more line\n"
            "<!-- PROTECTED -->\n"
            "secret content\n"
            "<!-- END PROTECTED -->\n"
        )
        assert verify_protected(original, merged) == []

    def test_removed_protected_span_detected(self):
        original = (
            "## Safe\n"
            "<!-- PROTECTED -->\n"
            "secret content\n"
            "<!-- END PROTECTED -->\n"
        )
        violations = verify_protected(original, "## Safe\n")
        assert len(violations) == 1


class TestMarkerDialectProtection:
    """Both marker dialects must survive a merge.

    `ww upgrade` merges the generated CLAUDE.md over the user's file.
    A block written before the initiative→feature rename carries INITIATIVE
    markers; if the protection check only recognised FEATURE, the merge would
    overwrite the user's active context without warning.
    """

    @pytest.mark.parametrize("dialect", ["FEATURE", "INITIATIVE"])
    def test_marker_block_is_kept(self, dialect):
        current = (
            f"## Active {dialect.title()}: demo\n"
            f"<!-- {dialect}:demo START -->\n"
            "the user's real active context\n"
            f"<!-- {dialect}:demo END -->\n"
        )
        # The tool's generated future has a placeholder body for this section.
        future = "## Active Feature: demo\n_(none configured)_\n"

        classifications = classify_sections(current, future)
        section = [
            x for x in classifications
            if x.heading.startswith(("## Active Feature", "## Active Initiative"))
        ]
        assert section, f"section not classified for dialect {dialect}"
        assert section[0].category == KEEP, (
            f"{dialect} marker block must be protected, got {section[0].category}"
        )
        assert "the user's real active context" in section[0].current_content


class TestProtectedMarkerSpellings:
    """Both PROTECTED spellings must delimit one span, not run to EOF.

    The start pattern used to match an end marker written as
    `<!-- PROTECTED END -->`, because `PROTECTED[^>]*` swallowed the "END" too.
    That opened a second span running to EOF, and the end pattern - which only
    knew `<!-- END PROTECTED -->` - never closed it. Everything after the block
    was silently over-protected: pinned to its old content, with no update ever
    applied and no violation reported.
    """

    CANONICAL = ("<!-- PROTECTED -->", "<!-- END PROTECTED -->")
    START_END = ("<!-- PROTECTED START -->", "<!-- PROTECTED END -->")

    def _doc(self, start, end):
        return (
            "# T\n\n## Notes\n\nmine\n\n"
            f"{start}\nsecret\n{end}\n\n"
            "## Stale\n\nold tool content\n"
        )

    @pytest.mark.parametrize("spelling", [CANONICAL, START_END])
    def test_one_span_not_two(self, spelling):
        ranges = protected_ranges(self._doc(*spelling))
        assert ranges == [(7, 9)], (
            f"{spelling[0]} should delimit exactly one span, got {ranges}"
        )

    @pytest.mark.parametrize("spelling", [CANONICAL, START_END])
    def test_content_after_block_still_updates(self, spelling):
        current = self._doc(*spelling)
        future = "# T\n\n## Stale\n\nNEW tool content\n"

        merged = apply_merge(classify_sections(current, future), current, future)

        assert "secret" in merged, "protected content must survive"
        assert "NEW tool content" in merged, (
            "a section after the protected block must still receive updates; "
            "the block used to extend to EOF and pin it"
        )

    def test_end_marker_does_not_start_a_span(self):
        """`<!-- PROTECTED END -->` must never be read as a start marker."""
        from coworker.semantic_merge import _PROTECTED_END_RE, _PROTECTED_START_RE

        end_marker = "<!-- PROTECTED END -->"
        assert _PROTECTED_END_RE.search(end_marker)
        assert not _PROTECTED_START_RE.search(end_marker)


class TestThreeWayMerge:
    """With a base (the template as last written), upgrade can tell the
    user's edits from the template's. Without one it could not, and a section
    both sides changed was overwritten, discarding the user's lines (QUES-M)."""

    BASE = "# T\n\n## Rules\n- one\n- two\n- three\n"

    @staticmethod
    def _cat(cls, heading="## Rules"):
        return next(c for c in cls if c.heading == heading)

    def test_user_reworded_template_unchanged_is_kept(self):
        current = self.BASE.replace("- two", "- two, my way")
        c = self._cat(classify_sections(current, self.BASE, self.BASE))
        assert c.category == KEEP

    def test_without_base_the_same_edit_was_overwritten(self):
        current = self.BASE.replace("- two", "- two, my way")
        c = self._cat(classify_sections(current, self.BASE.replace("- one", "- one!")))
        assert c.category == OVERWRITE
        # Listed before writing. Without a base, the old template line it
        # replaces cannot be told apart from the user's, so both are shown.
        assert c.at_risk == ["- one", "- two, my way"]

    def test_template_reworded_user_untouched_is_overwritten(self):
        future = self.BASE.replace("- one", "- one, reworded")
        c = self._cat(classify_sections(self.BASE, future, self.BASE))
        assert c.category == OVERWRITE
        assert c.at_risk == []

    def test_both_changed_is_a_conflict(self):
        current = self.BASE.replace("- two", "- two, my way")
        future = self.BASE.replace("- one", "- one, reworded")
        c = self._cat(classify_sections(current, future, self.BASE))
        assert c.category == CONFLICT
        assert c.at_risk == ["- two, my way"]

    def test_conflict_merge_keeps_the_users_section(self):
        current = self.BASE.replace("- two", "- two, my way")
        future = self.BASE.replace("- one", "- one, reworded")
        cls = classify_sections(current, future, self.BASE)
        assert "- two, my way" in apply_merge(cls, current, future)

    def test_next_base_keeps_old_base_for_a_conflict(self):
        current = self.BASE.replace("- two", "- two, my way") + "\n## Other\nx\n"
        future = self.BASE.replace("- one", "- one, reworded") + "\n## Other\ny\n"
        base = self.BASE + "\n## Other\nx\n"
        cls = classify_sections(current, future, base)
        nb = next_base(cls, future, base)
        # The conflict section keeps its old base, so it is reported again
        # next time instead of being read as "template unchanged".
        assert "- one\n" in nb and "- one, reworded" not in nb
        assert "## Other\ny" in nb

    def test_next_base_omits_a_conflict_with_no_old_base(self):
        current = "# T\n\n## Rules\n- one\n- mine\n- two\n"
        future = "# T\n\n## Rules\n- one\n- two\n\n## New\nz\n"
        cls = classify_sections(current, future)
        assert self._cat(cls).category == CONFLICT
        nb = next_base(cls, future, None)
        assert "## Rules" not in nb
        assert "## New\nz" in nb
