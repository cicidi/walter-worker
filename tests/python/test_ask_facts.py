"""`facts.json` (walter-worker-swarm PRD-AR; TST-BY and TST-BZ)."""
from __future__ import annotations

import errno
import json
import os
import re
import time

import pytest

from ww import ask, folder_move


@pytest.mark.parametrize("hard_links", [True, False])
def test_answer_name_is_created_only_by_atomic_publication(tmp_path, monkeypatch, hard_links):
    folder = tmp_path / "answers"
    folder.mkdir()
    answer = folder / "astra.md"
    real_make = ask._make
    real_link = os.link
    drafts = []

    def record_make(file, data):
        assert file != answer
        real_make(file, data)
        drafts.append(file)
        assert not answer.exists()

    def link(source, target, **kwargs):
        assert source.read_bytes() == b"complete answer"
        assert not target.exists()
        if not hard_links:
            raise OSError(errno.EOPNOTSUPP, "hard links unavailable")
        real_link(source, target, **kwargs)

    monkeypatch.setattr(ask, "_make", record_make)
    monkeypatch.setattr(ask.os, "link", link)
    ask.save_answer(folder, answer.name, "complete answer")

    assert len(drafts) == 1
    assert list(folder.iterdir()) == [answer]
    assert answer.read_bytes() == b"complete answer"


@pytest.mark.parametrize("existing", ["file", "symlink"])
def test_atomic_fallback_keeps_a_destination_created_during_publication(tmp_path, monkeypatch, existing):
    folder = tmp_path / "answers"
    folder.mkdir()
    answer = folder / "astra.md"
    outside = tmp_path / "outside"

    def no_link(*_, **__):
        if existing == "symlink":
            answer.symlink_to(outside)
        else:
            answer.write_bytes(b"earlier answer")
        raise OSError(errno.EOPNOTSUPP, "hard links unavailable")

    monkeypatch.setattr(ask.os, "link", no_link)
    with pytest.raises(FileExistsError):
        ask.save_answer(folder, answer.name, "complete answer")

    assert list(folder.iterdir()) == [answer]
    if existing == "symlink":
        assert answer.readlink() == outside
        assert not outside.exists()
    else:
        assert answer.read_bytes() == b"earlier answer"


@pytest.mark.parametrize("rename_available", [True, False])
def test_ask_claims_output_folder_atomically_without_hard_links(world, monkeypatch, rename_available):
    # Darwin distinguishes ENOTSUP from EOPNOTSUPP, unlike the Linux test host.
    monkeypatch.setattr(ask.errno, "ENOTSUP", 45)
    real_link = os.link
    folder = world.work / "out"

    def no_output_link(source, target, **kwargs):
        if target.parent == folder or target.parent == folder.relative_to(world.work):
            raise OSError(errno.ENOTSUP, "hard links unavailable")
        real_link(source, target, **kwargs)

    def no_rename(*_):
        raise OSError(errno.EINVAL, "unsupported rename flags")

    monkeypatch.setattr(ask.os, "link", no_output_link)
    if not rename_available:
        monkeypatch.setattr(folder_move, "_rename_with_flags", no_rename)
    world.plan("codex", reply={"model": "gpt-6.3-astra"})
    said = world.ask("astra")
    if rename_available:
        assert said.code == 0
        assert world.facts()["seats"][0]["ok"]
        assert sorted(p.name for p in folder.iterdir()) == ["astra.md", "facts.json"]
    else:
        assert said.code == 2 and "cannot publish atomically" in said.err
        assert not world.record("codex", asked=True)
        assert not list(folder.iterdir())


def test_atomic_fallback_failure_reports_the_codex_seat_and_removes_the_draft(world, monkeypatch):
    real_link = os.link

    def no_answer_link(source, target, **kwargs):
        if target.name == "astra.md":
            raise OSError(errno.EOPNOTSUPP, "hard links unavailable")
        real_link(source, target, **kwargs)

    def no_rename(*_):
        raise OSError(errno.EINVAL, "unsupported rename flags")

    monkeypatch.setattr(ask.os, "link", no_answer_link)
    monkeypatch.setattr(folder_move, "_rename_with_flags", no_rename)
    world.plan("codex", reply={"model": "gpt-6.3-astra"})
    assert world.ask("astra", "opus").code == 1
    astra, opus = world.facts()["seats"]
    assert not astra["ok"] and astra["file"] is None
    assert "cannot publish atomically" in astra["reason"]
    assert opus["ok"] and opus["file"] == "opus.md"
    assert sorted(p.name for p in (world.work / "out").iterdir()) == ["facts.json", "opus.md"]


@pytest.mark.parametrize("publish", ["answer", "facts"])
@pytest.mark.parametrize("failure_at", ["write", "close"])
def test_failed_write_removes_its_draft(tmp_path, monkeypatch, publish, failure_at):
    folder = tmp_path / "answers"
    folder.mkdir()
    facts = folder / ask.FACTS
    facts.write_bytes(b'{"ended": null}')
    error = OSError(errno.ENOSPC, "No space left on device")

    class FullFile:
        def __init__(self, fd, mode, **kwargs):
            self.held = open(fd, mode, **kwargs)

        def __enter__(self):
            return self

        def write(self, data):
            self.held.write(data[:1])
            if failure_at == "write":
                raise error

        def __exit__(self, *_):
            self.held.close()
            if failure_at == "close":
                raise error

    monkeypatch.setattr(ask, "open", FullFile, raising=False)
    with pytest.raises(OSError) as caught:
        if publish == "facts":
            ask.replace_facts(folder, {"ended": "now"})
        else:
            ask.save_answer(folder, "astra.md", "some text")
    assert caught.value is error
    assert list(folder.iterdir()) == [facts]
    assert facts.read_bytes() == b'{"ended": null}'


def test_answer_creation_keeps_existing_drafts_and_answers(tmp_path, monkeypatch):
    draft = tmp_path / ".astra.md.fixed"
    draft.write_bytes(b"another call's draft")
    monkeypatch.setattr(ask, "_draft", lambda *_: draft)
    answer = tmp_path / "astra.md"

    with pytest.raises(FileExistsError):
        ask.save_answer(tmp_path, answer.name, "first answer")
    assert draft.read_bytes() == b"another call's draft"
    assert not answer.exists()

    draft.unlink()
    ask.save_answer(tmp_path, answer.name, "first answer")
    with pytest.raises(FileExistsError):
        ask.save_answer(tmp_path, answer.name, "second answer")
    assert answer.read_text() == "first answer"
    assert not draft.exists()


@pytest.mark.parametrize("publish", ["answer", "facts"])
def test_final_writable_close_error_prevents_publication(tmp_path, monkeypatch, publish):
    folder = tmp_path / "answers"
    folder.mkdir()
    facts = folder / ask.FACTS
    facts.write_bytes(b'{"ended": null}')
    writable = set()
    real_open, real_dup, real_close = os.open, os.dup, os.close
    error = OSError(errno.EIO, "final writable close failed")

    def track_open(file, flags, *args):
        fd = real_open(file, flags, *args)
        if flags & os.O_ACCMODE == os.O_WRONLY:
            writable.add(fd)
        return fd

    def track_dup(fd):
        duplicate = real_dup(fd)
        if fd in writable:
            writable.add(duplicate)
        return duplicate

    def fail_last_writable_close(fd):
        real_close(fd)
        if fd in writable:
            writable.remove(fd)
            if not writable:
                raise error

    with monkeypatch.context() as patch:
        patch.setattr(ask.os, "open", track_open)
        patch.setattr(ask.os, "dup", track_dup)
        patch.setattr(ask.os, "close", fail_last_writable_close)
        with pytest.raises(OSError) as caught:
            if publish == "facts":
                ask.replace_facts(folder, {"ended": "now"})
            else:
                ask.save_answer(folder, "astra.md", "some text")
    assert caught.value is error
    assert list(folder.iterdir()) == [facts]
    assert facts.read_bytes() == b'{"ended": null}'


@pytest.mark.parametrize("case", ["close", "write and close", "replacement at close"])
def test_descriptor_close_error_cleans_up_and_preserves_the_first_error(tmp_path, monkeypatch, case):
    folder = tmp_path / "answers"
    folder.mkdir()
    write_error = OSError(errno.ENOSPC, "write failed")
    close_error = OSError(errno.EIO, "close failed")
    real_close = os.close
    real_open = os.open
    descriptor = pin = None
    draft = folder / ".astra.md.fixed"

    class File:
        def __init__(self, fd, mode, **kwargs):
            nonlocal descriptor
            descriptor = fd
            self.held = open(fd, mode, **kwargs)

        def __enter__(self):
            return self

        def write(self, data):
            self.held.write(data[:1])
            if case == "write and close":
                raise write_error

        def __exit__(self, *_):
            self.held.close()

    def pin_file(file, flags, *args):
        nonlocal pin
        fd = real_open(file, flags, *args)
        if file == draft and not flags & os.O_CREAT:
            pin = fd
        return fd

    def fail_close(fd):
        real_close(fd)
        if fd == descriptor:
            if case == "replacement at close":
                original = draft.stat()
                draft.unlink()
                draft.write_bytes(b"another writer")
                assert os.path.samestat(original, os.fstat(pin))
            raise close_error

    with monkeypatch.context() as patch:
        patch.setattr(ask, "open", File, raising=False)
        patch.setattr(ask.os, "close", fail_close)
        patch.setattr(ask.os, "open", pin_file)
        patch.setattr(ask, "_draft", lambda *_: draft)
        with pytest.raises(OSError) as caught:
            ask.save_answer(folder, "astra.md", "some text")
    assert caught.value is (write_error if case == "write and close" else close_error)
    if case == "replacement at close":
        assert list(folder.iterdir()) == [draft]
        assert draft.read_bytes() == b"another writer"
    else:
        assert list(folder.iterdir()) == []


def test_failed_write_leaves_a_replacement_file_alone(tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    draft = folder / ".astra.md.fixed"
    answer = folder / "astra.md"
    error = OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(ask, "_draft", lambda *_: draft)

    class ReplacedFile:
        def __init__(self, fd, mode, **kwargs):
            self.held = open(fd, mode, **kwargs)

        def __enter__(self):
            return self

        def write(self, data):
            replacement = folder / "replacement"
            replacement.write_bytes(b"another writer")
            replacement.replace(draft)
            raise error

        def __exit__(self, *_):
            self.held.close()

    monkeypatch.setattr(ask, "open", ReplacedFile, raising=False)
    with pytest.raises(OSError) as caught:
        ask.save_answer(folder, answer.name, "some text")
    assert caught.value is error
    assert list(folder.iterdir()) == [draft]
    assert draft.read_bytes() == b"another writer"


def test_the_facts_hold_every_field(world):  # TST-BY
    world.plan("codex", reply={"model": "gpt-6.3-astra", "tokens": [100, 900, 50, 200]})
    world.plan("opencode", login=["deepseek"], reply={"error": "Insufficient balance"})
    names = ["astra", "deepseek/deepseek-v4-pro", "glm"]
    assert world.ask(*names).code == 1
    facts = world.facts()
    assert list(facts) == ["call", "started", "ended", "pid", "replaced", "seats"]
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", facts[k]) for k in ("started", "ended")) and facts["ended"] >= facts["started"]
    assert facts["pid"] == os.getpid() and facts["replaced"] == []
    good, failed, unasked = facts["seats"]
    assert [s["seat"] for s in facts["seats"]] == names
    assert type(good.pop("seconds")) is int
    assert good == {"seat": "astra", "tool": "codex", "provider": "openai", "model_asked": "gpt-6.3-astra", "model_answered": "gpt-6.3-astra",
                    "level_asked": "high", "ok": True, "reason": "", "tokens_in": 1000, "tokens_out": 250, "file": "astra.md", "limits": []}
    assert failed["ok"] is False and "Insufficient balance" in failed["reason"] and type(failed["seconds"]) is int and failed["file"] is None
    assert unasked["ok"] is False and "no login" in unasked["reason"]
    assert [unasked[k] for k in ("seconds", "model_answered", "tokens_in", "tokens_out", "file")] == [None] * 5


def test_what_a_tool_does_not_tell_is_unknown(world):  # TST-BY
    for tool, seat in {"claude": "claude-opus-5-6", "codex": "gpt-6.3-astra", "opencode": "deepseek/deepseek-v4-pro"}.items():
        world.plan(tool, reply={"tokens": None})
        assert world.ask(seat, out=tool).code == 0
        (facts,) = world.facts(tool)["seats"]
        assert [facts[k] for k in ("model_answered", "tokens_in", "tokens_out", "level_asked")] == ["unknown", "unknown", "unknown", None]


def test_the_facts_while_the_seats_are_asked_and_after_a_kill(world):  # TST-BZ
    file, go = world.work / "out/facts.json", world.top / "go"
    world.plan("claude", reply={"do": f"note(b'', facts=os.path.exists({str(file)!r}))"})
    world.plan("codex", reply={"do": f"note(b'', facts=os.path.exists({str(file)!r}))\nwhile not os.path.exists({str(go)!r}): time.sleep(0.02)"})
    call = world.start("ask", "opus", "astra", "--input", "q.md", "--out", "out")
    readings, until = [], time.time() + 20
    try:
        while not (world.work / "out/opus.md").exists() or len(world.record("codex")) == 0:
            assert time.time() < until and call.poll() is None
            if file.exists():
                readings.append(json.loads(file.read_text()))
        time.sleep(0.2)
        readings.append(json.loads(file.read_text()))
        call.kill()
        call.wait()
        after = json.loads(file.read_text())
    finally:
        go.touch()
        call.kill()
        call.communicate()
        for start in world.record("codex"):  # nobody ends it after the kill, so it ends itself; its folder goes with the test
            while os.path.exists(f"/proc/{start['pid']}"):
                time.sleep(0.02)
    for facts in (*readings, after):
        assert facts["ended"] is None and facts["seats"][1]["ok"] is None and facts["seats"][1]["seconds"] is None
    assert after["pid"] == call.pid and not os.path.exists(f"/proc/{call.pid}")
    assert (world.work / "out/opus.md").read_text() == "OK"
    assert [r["facts"] for r in world.record(asked=None) if "facts" in r] == [True, True]


# ── What the service says of itself never costs an answer (TST-HW) ──────────

SAID = {
    "a broken pair of characters": ({"model": "gpt-\ud800-x"}, "gpt- -x"),
    "a word for the terminal": ({"model": "gpt\x1b[31m-x\n\x07y"}, "gpt-x y"),
    "a text without end": ({"model": "x" * 5000}, "x" * 97 + "..."),
    "no text": ({"model": ["a"]}, "unknown"),
}


@pytest.mark.parametrize("what", SAID)
def test_the_model_that_answered_is_cleaned_and_cut(world, what):
    """Another name than the asked one is a failure, and a name that is none is unknown."""
    reply, name = SAID[what]
    world.plan("codex", reply=reply)
    said = world.ask("opus", "astra")
    opus, astra = world.facts()["seats"]
    assert world.facts()["ended"] and opus["ok"] and astra["model_answered"] == name
    assert said.code == (0 if name == "unknown" else 1) and astra["ok"] is (name == "unknown")
    assert len(max(said.out.splitlines(), key=len)) < 400 and "\x1b" not in said.out + said.err


@pytest.mark.parametrize("tool, seat", {"claude": "opus", "codex": "astra", "opencode": "deepseek"}.items())
@pytest.mark.parametrize("tokens", [["11", "x", [1], {}], [-1, 0, -7, 0], [10 ** 300, 0, 10 ** 300, 0], [1.5, 0, 2.5, 0]])
def test_numbers_that_are_none_are_unknown(world, tool, seat, tokens):
    world.plan(tool, reply={"tokens": tokens})
    if tokens[0] == "11":  # the stand-in adds them up itself, so it says them as they are
        world.plan(tool, reply={"tokens": ["11", "", "7", ""]})
    assert world.ask(seat).code == 0
    (facts,) = world.facts()["seats"]
    assert facts["ok"] and (facts["tokens_in"], facts["tokens_out"]) == ("unknown", "unknown")


def test_a_seat_whose_name_is_not_utf_8_is_refused_before_anything_is_sent(world):
    call = world.start("ask", "opus", os.fsdecode(b"deepseek/deepseek-\xff"), "--input", "q.md", "--out", "out")
    err = call.communicate(timeout=30)[1]
    assert call.returncode == 2 and "Traceback" not in err and len(err.splitlines()) == 1
    assert world.record(asked=None) == [] and not (world.work / "out").exists()


def test_a_folder_whose_name_is_not_utf_8_costs_no_answer(world):
    out = os.fsdecode(b"out-\xff")
    call = world.start("ask", "opus", "astra", "--input", "q.md", "--out", out)
    err = call.communicate(timeout=30)[1]
    assert call.returncode == 0 and "Traceback" not in err
    assert world.facts(out)["ended"] and all(seat["ok"] for seat in world.facts(out)["seats"])
