"""Tests for coworker.memory.capture — per-turn and session-end capture."""

from __future__ import annotations

import os

import pytest
from coworker.memory.capture import EXTRACTION_PROMPT, SESSION_END_PROMPT, TurnResult, SessionEndResult, process_turn


class TestTurnResult:
    def test_default_values(self):
        r = TurnResult()
        assert r.lessons_extracted == 0
        assert r.lessons == []
        assert r.state_delta is None
        assert r.error is None

    def test_with_lessons(self):
        r = TurnResult(lessons_extracted=2, lessons=[{"memory": "test"}], state_delta="fixed bug")
        assert r.lessons_extracted == 2


class TestSessionEndResult:
    def test_default_values(self):
        r = SessionEndResult()
        assert r.reconciled == 0
        assert r.skills_staged == []

    def test_with_skills(self):
        r = SessionEndResult(reconciled=3, skills_staged=["test-skill"])
        assert r.reconciled == 3
        assert "test-skill" in r.skills_staged


class TestPrompts:
    def test_extraction_prompt_has_placeholders(self):
        assert "{existing_lessons}" in EXTRACTION_PROMPT
        assert "{tool}" in EXTRACTION_PROMPT
        assert "{tool_input}" in EXTRACTION_PROMPT
        assert "{tool_result}" in EXTRACTION_PROMPT
        assert "{recent_context}" in EXTRACTION_PROMPT

    def test_session_end_prompt_is_non_empty(self):
        assert len(SESSION_END_PROMPT) > 100
        assert "lessons" in SESSION_END_PROMPT.lower()
        assert "skill_candidates" in SESSION_END_PROMPT.lower()


@pytest.mark.real
class TestProcessTurnReal:
    def test_extracts_from_meaningful_event(self, clean_mem0, real_llm, tmp_path):
        if "DEEPSEEK_API_KEY" not in os.environ:
            pytest.skip("DEEPSEEK_API_KEY not set")

        tool_event = {
            "tool": "Edit",
            "input": {"file_path": "src/auth.py"},
            "result": "Added retry logic with exponential backoff for token refresh",
            "session_id": "sess_test",
        }
        recent = [
            {"role": "user", "content": "fix the token refresh bug in auth.py"},
            {"role": "tool", "tool": "Read", "content": "def refresh_token(): ..."},
        ]

        result = process_turn(
            clean_mem0, real_llm, tool_event, recent, "sess_test",
            audit_dir=str(tmp_path),
        )

        assert result is not None
        assert isinstance(result, TurnResult)
        assert (tmp_path / "audit.log").exists()
        content = (tmp_path / "audit.log").read_text()
        assert "sess_test" in content

    def test_trivial_event_no_crash(self, clean_mem0, real_llm, tmp_path):
        if "DEEPSEEK_API_KEY" not in os.environ:
            pytest.skip("DEEPSEEK_API_KEY not set")

        tool_event = {
            "tool": "Bash",
            "input": {"command": "git status"},
            "result": "nothing to commit, working tree clean",
            "session_id": "sess_test",
        }

        result = process_turn(
            clean_mem0, real_llm, tool_event, [], "sess_test",
            audit_dir=str(tmp_path),
        )

        assert result is not None
        # Most trivial events should produce 0 lessons
        assert result.lessons_extracted >= 0

    def test_with_state_dir(self, clean_mem0, real_llm, tmp_path):
        if "DEEPSEEK_API_KEY" not in os.environ:
            pytest.skip("DEEPSEEK_API_KEY not set")

        state_dir = tmp_path / "state"
        tool_event = {
            "tool": "Write",
            "input": {"file_path": "src/new_module.py"},
            "result": "Created new module with 200 lines",
            "session_id": "sess_test",
        }

        result = process_turn(
            clean_mem0, real_llm, tool_event, [], "sess_test",
            state_dir=str(state_dir), audit_dir=str(tmp_path),
        )

        assert result is not None


class TestSkillThresholdIsConfigurable:
    """COWORKER_SKILL_THRESHOLD was documented and inert.

    capture.process_session_end compared candidate tool counts against a
    literal 10, so setting the variable changed nothing. The prompt states the
    same rule to the model, which is why it went unnoticed: the two agreed
    until you tried to configure either. The threshold now lives in one place
    and both read it.
    """

    def test_capture_uses_the_configured_threshold(self, monkeypatch, tmp_path):
        import json as _json

        from coworker.memory import capture
        from coworker.memory.llm import LLMResponse

        staged = []

        class _Mem0:
            def search(self, **kw):
                return []

            def add(self, **kw):
                return {"results": [{"id": "m", "memory": "x", "event": "ADD"}]}

        monkeypatch.setattr(capture, "_stage_skill", lambda c, s: staged.append(c))

        transcript = tmp_path / "t.txt"
        transcript.write_text("x" * 600)

        def run(threshold):
            staged.clear()
            monkeypatch.setenv("COWORKER_SKILL_THRESHOLD", str(threshold))

            class _LLM:
                def chat(self, messages, **kw):
                    return LLMResponse(content=_json.dumps({
                        "lessons": [],
                        "skill_candidates": [
                            {"name": "mid", "description": "d", "tool_call_count": 5}
                        ],
                    }), model="f", provider="f")

            capture.process_session_end(
                mem0_client=_Mem0(), llm_client=_LLM(),
                session_id="s1", transcript_path=str(transcript),
            )
            return list(staged)

        assert run(3), "a candidate above the configured threshold must be staged"
        assert not run(10), "and one below it must not be"

    def test_the_default_is_ten(self, monkeypatch):
        from coworker.memory.capture import _get_skill_threshold

        monkeypatch.delenv("COWORKER_SKILL_THRESHOLD", raising=False)
        assert _get_skill_threshold() == 10


class TestMemoriesAreTaggedWithTheRealProject:
    """Capture tagged every memory with the literal "walter-worker".

    That is the tool's own name, not the project the session ran in. So
    `memory search --project <their project>` matched nothing the capture stage
    had stored, and the injected snapshot was labelled with someone else's
    project name. inject.build_snapshot filtered on the same literal, which is
    why the two agreed and nothing looked wrong.
    """

    def test_the_transcript_names_the_project(self, tmp_path):
        from coworker.memory.capture import project_cwd, resolve_project

        transcript = '{"cwd": "/home/x/project/my-app"}\n{"cwd": "/other"}'
        assert resolve_project(project_cwd(transcript)) == "my-app"

    def test_a_transcript_without_a_cwd_falls_back(self):
        from coworker.memory.capture import project_cwd, resolve_project

        assert project_cwd("not json\n") == ""
        assert resolve_project("") == "walter-worker"

    def test_the_reader_filters_on_the_same_project(self, monkeypatch, tmp_path):
        """inject must look for what capture wrote, not for the tool's name."""
        from coworker.memory import inject

        seen = {}

        class _Mem0:
            def search(self, **kw):
                seen.update(kw.get("filters") or {})
                return []

        (tmp_path / "my-app").mkdir()
        monkeypatch.chdir(tmp_path / "my-app")
        inject.build_snapshot(_Mem0())

        assert seen.get("project") == "my-app", (
            "the snapshot filters on the cwd's project, which is what capture tags"
        )


class TestSessionEndHasRoomForItsOwnResponse:
    """process_session_end asked for 1000 output tokens.

    Its prompt asks for lessons, skill candidates, graph nodes and graph edges
    in one JSON object, so a real session ran to the cap mid-string:
    finish_reason was "length" and json.loads raised "Unterminated string
    starting at ...". The Stop hook then exited 1 and the capture was lost.
    engine.py already asked for 4000 for the same prompt.
    """

    def test_a_response_larger_than_a_thousand_tokens_still_parses(self, tmp_path):
        import json as _json

        from coworker.memory import capture
        from coworker.memory.llm import LLMResponse

        transcript = tmp_path / "t.txt"
        transcript.write_text("x" * 600)
        full = _json.dumps(
            {"lessons": [], "skill_candidates": [], "session_nodes": [], "session_edges": []}
        )

        class _Mem0:
            def add(self, **kw):
                return {"results": [{"id": "m", "memory": "x", "event": "ADD"}]}

        class _LLM:
            max_tokens = None

            def chat(self, messages, **kw):
                self.max_tokens = kw.get("max_tokens")
                # A model that runs out of room returns a cut-off string.
                if self.max_tokens < 4000:
                    return LLMResponse(content=full[: len(full) // 2], model="f", provider="f")
                return LLMResponse(content=full, model="f", provider="f")

        llm = _LLM()
        result = capture.process_session_end(
            mem0_client=_Mem0(),
            llm_client=llm,
            session_id="s1",
            transcript_path=str(transcript),
        )

        assert result.error is None, result.error
        assert llm.max_tokens >= 4000


class TestSessionEndErrorIsAudited:
    def test_exception_text_reaches_the_audit_log(self, tmp_path):
        from coworker.memory import capture

        class _LLM:
            def chat(self, messages, **kw):
                raise RuntimeError("provider said 429")

        t = tmp_path / "t.txt"
        t.write_text("x")
        capture.process_session_end(mem0_client=object(), llm_client=_LLM(), session_id="s1",
                                    transcript_path=str(t), audit_dir=str(tmp_path))
        line = (tmp_path / "audit.log").read_text()
        assert 'error reason="RuntimeError: provider said 429"' in line


class TestLessonsAreStoredAsWritten:
    """mem0's own rewrite turned every lesson into "User prefers ...".

    The text reaches mem0 as a user message, so its inference model phrased the
    result as the user's wish. Measured on 2026-12-05: 2,392 of 2,595 stored
    lessons were attributed to the user. Capture now stores the lesson text
    exactly as the extraction model wrote it.
    """

    def _run(self, tmp_path, content):
        from coworker.memory import capture
        from coworker.memory.llm import LLMResponse

        transcript = tmp_path / "t.txt"
        transcript.write_text("x" * 600)
        calls = []

        class _Mem0:
            def add(self, **kw):
                calls.append(kw)
                return "m"

        class _LLM:
            def chat(self, messages, **kw):
                return LLMResponse(content=content, model="f", provider="f")

        result = capture.process_session_end(
            mem0_client=_Mem0(), llm_client=_LLM(), session_id="s1", transcript_path=str(transcript)
        )
        return result, calls

    def test_session_end_lessons_skip_mem0_inference(self, tmp_path):
        import json as _json

        reply = _json.dumps({"lessons": [{"memory": "Quote globs in zsh.", "type": "lesson"}]})
        result, calls = self._run(tmp_path, reply)
        assert result.error is None
        assert [c["memory"] for c in calls] == ["Quote globs in zsh."]
        assert calls[0]["infer"] is False

    def test_the_client_passes_infer_false_through(self):
        from unittest.mock import MagicMock

        from coworker.memory.mem0_client import Mem0Client

        memory = MagicMock()
        memory.add.return_value = {"results": [{"id": "m1", "memory": "x", "event": "ADD"}]}
        client = Mem0Client.__new__(Mem0Client)
        client._memory = memory
        assert client.add(memory="x", infer=False) == "m1"
        assert memory.add.call_args.kwargs["infer"] is False
        client.add(memory="x")
        assert "infer" not in memory.add.call_args.kwargs

    def test_the_prompts_carry_the_lesson_rules(self):
        from coworker.memory import capture

        for prompt in (capture.EXTRACTION_PROMPT, capture.SESSION_END_PROMPT):
            assert "only when the user said so" in prompt
            assert "one-off facts" in prompt
        # EXTRACTION_PROMPT goes through str.format, so the rules must not add braces.
        assert "{" not in capture.LESSON_RULES


class TestACutOffReplyKeepsItsCompleteLessons:
    """About a third of captures failed on "Unterminated string": the reply
    stopped mid-way and the whole object was thrown out."""

    def test_complete_lessons_before_the_break_are_stored(self, tmp_path):
        reply = (
            '{"lessons": [{"memory": "First lesson.", "type": "lesson"}, '
            '{"memory": "Second lesson.", "type": "convention"}, {"memory": "Third less'
        )
        result, calls = TestLessonsAreStoredAsWritten()._run(tmp_path, reply)
        assert result.error is None
        assert [c["memory"] for c in calls] == ["First lesson.", "Second lesson."]
        assert result.reconciled == 2

    def test_a_reply_with_no_complete_lesson_is_still_an_error(self, tmp_path):
        result, calls = TestLessonsAreStoredAsWritten()._run(tmp_path, '{"lessons": [{"memory": "Fir')
        assert result.error and "Unterminated" in result.error
        assert calls == []

    def test_a_reply_that_is_not_json_is_still_an_error(self, tmp_path):
        result, calls = TestLessonsAreStoredAsWritten()._run(tmp_path, "sorry, no")
        assert result.error
        assert calls == []
