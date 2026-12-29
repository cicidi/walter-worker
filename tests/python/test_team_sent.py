"""The text as it was sent is kept, or nothing is sent (walter-worker-swarm PRD-BP; TST-KD)."""
from __future__ import annotations

import json

import pytest

KEY = "sk-ant-api03-" + "a" * 40


def test_the_text_as_it_was_sent(team):
    team.settings({"ask": {"seats": {"sent": "codex:gpt-6.3-astra@high"}, "teams": {"x": {"main": "opus", "critic": ["sent", "fable"]}}}})
    team.begin("--team", "x")
    there = (f"at = {str(team.run)!r}; step = max(name for name in os.listdir(at) if name[0] == '0')\n"
             "json.dump(sorted(os.listdir(os.path.join(at, step))), open(sys.argv[0] + '.there', 'w'))")
    team.replies(codex={"pieces": ["The answer"], "do": there}, claude={"do": there})
    for step, text, sent in (("01-critic", f"The key is {KEY}.\r\nEnd", None), ("02-critic", "/usage\n", "\n/usage\n")):
        team.world.forget()
        team.write("q.md", "")
        (team.work / "q.md").write_bytes(text.encode())
        assert team.step("critic").code == 0
        kept = (team.run / step / "sent.txt").read_bytes()
        assert {start["text"] for start in team.record()} == {kept} and len(team.record()) == 2
        assert kept == sent.encode() if sent else KEY.encode() not in kept and kept.startswith(b"The key is ") and kept.endswith(b"\r\nEnd")
        assert (team.run / step / "sent.md").read_text() == "The answer"
        for tool in ("codex", "claude"):
            assert json.loads((team.bin / f"{tool}.there").read_text())[:3] == ["facts.json", "sent.txt", "session.json"]


@pytest.mark.parametrize("file", ["sent.txt", "session.json"])
@pytest.mark.parametrize("how", ["a full disk", "a file in the way", "a link in the way"])
def test_what_cannot_be_kept_is_not_sent(team, file, how):
    from ww import ask

    team.begin("--team", "three", "--texts", "3")
    outside = team.work / "outside"
    outside.write_text("mine")
    save, take = ask.save_answer, ask.take_folder

    def full(folder, name, text):
        if name == file:
            raise OSError(28, "No space left on device")
        save(folder, name, text)

    def take_and_put(folder, facts):
        take(folder, facts)
        (folder / file).symlink_to(outside) if "link" in how else (folder / file).write_text("in the way")

    with team.patch.context() as patch:
        if how == "a full disk":
            patch.setattr("ww.team_step.save_answer", full)
        else:
            patch.setattr("ww.ask.take_folder", take_and_put)
        said = team.step("test-plan")
    assert said.code == 1 and team.record() == [] and team.steps() == ["01-test-plan"], said.err
    facts = team.facts("run/01-test-plan")
    assert facts["ended"] and all(seat["ok"] is False and file in seat["reason"] and seat["model_answered"] is None for seat in facts["seats"])
    assert {seat["reason"] for seat in team.kept()[0]["seats"]} == {"answer not saved"}
    assert outside.read_text() == "mine" and (how != "a file in the way" or (team.run / "01-test-plan" / file).read_text() == "in the way")
    assert team.step("test-plan").code == 0 and team.steps() == ["01-test-plan", "02-test-plan"]
