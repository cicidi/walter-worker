"""Sessions a script ran, told apart from a person's (analytics-dashboard DSGN-CS)."""

from __future__ import annotations

import json

import pytest

from coworker.analytics import scripted


@pytest.fixture
def wrote(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    place = tmp_path / ".claude" / "projects" / "-p-shop"
    place.mkdir(parents=True)

    def write(sid, *entries, apart=0):
        lines = [json.dumps({"entrypoint": e}, separators=(",", ":")) + "\n" for e in entries]
        (place / f"{sid}.jsonl").write_text(("x" * apart + "\n").join(lines))
    return write


def ran(sid, cwd="/p/shop", prompts=1):
    return scripted.by_script([{"id": sid, "cwd": cwd, "prompts": prompts}]) == {sid}


def test_a_session_is_a_scripts_when_no_person_typed_in_it(wrote):
    wrote("script", "sdk-cli", "sdk-cli")
    wrote("person", "cli", "cli")
    wrote("unmarked")
    assert ran("script") and not ran("person") and not ran("unmarked") and not ran("no-transcript")


def test_a_session_a_person_took_over_is_theirs(wrote):
    far = 2 * scripted.ENDS_BYTES  # the two ends are read apart
    wrote("taken", "sdk-cli", "cli", apart=far)
    wrote("script", "sdk-cli", "sdk-cli", apart=far)
    assert not ran("taken") and ran("script")


def test_one_whose_end_cannot_be_told_is_not_hidden(wrote, tmp_path):
    wrote("s", "sdk-cli")
    with (tmp_path / ".claude" / "projects" / "-p-shop" / "s.jsonl").open("a") as file:
        file.write("x" * 2 * scripted.ENDS_BYTES)
    assert not ran("s")


def test_a_conversation_through_another_program_is_a_persons(wrote):
    wrote("s", "sdk-cli")
    assert ran("s", prompts=0) and ran("s", prompts=1) and not ran("s", prompts=2)


def test_a_transcript_alone_tells_it_too(tmp_path):
    """Capture asks before the session is in the database, so the prompts are counted in the transcript."""
    def transcript(entry, prompts):
        path = tmp_path / f"{entry}-{prompts}.jsonl"
        path.write_text("torn\n" + "".join(json.dumps({"type": "user", "entrypoint": entry, "message": {"content": "do it"}},
                                                      separators=(",", ":")) + "\n" for _ in range(prompts)))
        return path
    assert scripted.ran_by_script(transcript("sdk-cli", 1), "/p/shop")
    assert not scripted.ran_by_script(transcript("sdk-cli", 2), "/p/shop")
    assert not scripted.ran_by_script(transcript("cli", 1), "/p/shop")
    assert scripted.ran_by_script(transcript("cli", 3), "/tmp/smoke")


def test_a_session_that_grew_is_read_again(wrote):
    wrote("s", "sdk-cli")
    assert ran("s")
    wrote("s", "sdk-cli", "cli")
    assert not ran("s")


def test_a_session_in_a_temporary_folder_is_a_trial():
    assert ran("a", "/tmp") and ran("b", "/tmp/x/probe")
    assert not ran("c", "/tmpfiles") and not ran("d", None)
