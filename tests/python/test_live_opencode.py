"""Sessions of OpenCode on the Live page (cicidi/walter-worker#273).

The requests under fixtures/live_opencode were recorded on 2026-12-28 from OpenCode 1.19.5 on Linux, with a stand-in for
the model that made each call. Their folder names were replaced. The record of a session is what the plugin's script
writes; tests/hooks/opencode-live.bats has the plugin itself.
"""

import copy
import json
import os
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import pytest
from test_live_answers import HEADER, client

from ww.dashboard import live, opencode_asks as asks

REQUESTS = Path(__file__).parent / "fixtures" / "live_opencode"

SID = "ses_d40185078ffeXaiLWT8dR1JDZp"


class Machine:
    """A home folder with sessions of OpenCode. This test's process stands in for OpenCode: it runs."""

    def __init__(self, home: Path):
        self.home = home
        self.started = subprocess.run(["ps", "-o", "lstart=", "-p", str(os.getpid())], capture_output=True, text=True,
                                      env={**os.environ, "LC_ALL": "C"}).stdout.strip()

    def session(self, sid: str = SID, state: str = "waiting", process: str | None = None, **fields) -> None:
        now = int(time.time())
        record = {"state": state, "since": now - 60, "last": now - 60, "tmux": "oc", "cwd": "/home/me/project/app",
                  "tool": "bash", "detail": "what it is for", "prompt": "fix it", "reply": "", "ready": "", "agent": "opencode", **fields}
        path = self.home / ".ww" / "analytics" / "live" / sid
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(f"{k}={v}\n" for k, v in record.items()))
        file = self.home / ".ww" / "analytics" / "sessions" / sid / "process"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text((process or f"{os.getpid()} {self.started}") + "\n")


def recorded(name: str, request: str = "per_1", session: str = SID, **over) -> dict:
    """One open request as the door gives it."""
    said = json.loads((REQUESTS / f"{name}.json").read_text(encoding="utf-8"))
    one = {"request": {**said["request"], "id": request, "sessionID": session}, "tool": said["tool"], **over}
    return {**one, "args": said["args"]} if said["tool"] == "bash" else one


class Door:
    """Stands in for the plugin's door: it gives what `open` holds and keeps what it is told."""

    def __init__(self, machine: Machine, name: str | None = None):
        self.name = name or f"{os.getpid()}-0123456789ab.sock"
        self.open, self.heard, self.says, self.late = [], [], {}, 0
        self.late_reply = 0  # more, for an answer only: the desk is slow, the door is not
        self.folder = machine.home / ".ww" / "opencode"
        self.folder.mkdir(mode=0o700, exist_ok=True)
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(str(self.folder / self.name))
        (self.folder / self.name).chmod(0o600)
        self.server.listen()
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self) -> None:
        while True:
            try:
                guest, _ = self.server.accept()
            except OSError:
                return
            with guest:
                line = json.loads(guest.makefile().readline() or "null")
                if not line:
                    continue  # it only looked who listens
                self.heard.append(line)
                time.sleep(self.late + (self.late_reply if "reply" in line else 0))
                said = {"form": 1, **(self.says or self.answer(line))}
                try:
                    guest.sendall(json.dumps(said).encode() + b"\n")
                except OSError:
                    pass

    def answer(self, line: dict) -> dict:
        if "ask" in line:
            return {"open": self.open}
        left = [one for one in self.open if one["request"]["id"] != line["request"]]
        done = len(left) < len(self.open)
        self.open = left
        return {"done": True} if done else {"refused": "the request is no longer open"}

    def replies(self) -> list:
        return [(line["request"], line["reply"]) for line in self.heard if "reply" in line]


@pytest.fixture
def tmp_path():
    """A short one: the path of a socket has at most 107 bytes."""
    with tempfile.TemporaryDirectory(prefix="ocl", dir="/tmp") as folder:
        yield Path(folder)


@pytest.fixture
def door(machine, monkeypatch):
    door = Door(machine)
    machine.panes = {os.getpid(): live.TmuxPane("oc", "%5", "pts/5")}
    monkeypatch.setattr(live, "_panes", lambda: machine.panes)
    machine.session(door=door.name)
    yield door
    door.server.close()


def post(body: dict, sid: str = SID, **on):
    return client(**on).post(f"/api/v2/sessions/{sid}/answer", json=body, headers=HEADER)


@pytest.fixture
def machine(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    (tmp_path / ".ww").mkdir()
    (tmp_path / ".ww" / ".walter-worker").touch()
    monkeypatch.setattr(live, "running", lambda now: ({}, True))  # Claude Code runs nothing
    return Machine(tmp_path)


def shown(sid: str = SID) -> dict:
    return next(s for s in live.live_sessions()["sessions"] if s["id"] == sid)


def test_live_card_keeps_the_open_code_tmux_position(machine, monkeypatch):
    machine.session()
    monkeypatch.setattr(live, "_panes", lambda: {os.getpid(): live.TmuxPane("oc:1.2", "%5", "pts/5", (1, 2, False))})
    card = shown()
    assert (card["tmux"], card["tmux_position"]) == ("oc:1.2", (1, 2, False))


# ---- the card (IMPL-EL) --------------------------------------------------------------------------

def test_the_card_shows_what_the_record_holds(machine, monkeypatch):
    monkeypatch.setattr(live, "_panes", lambda: {})
    machine.session(state="working")
    card = shown()
    assert {k: card[k] for k in ("agent", "state", "prompt", "tool", "detail", "cwd", "tmux", "ask")} == {
        "agent": "opencode", "state": "working", "prompt": "fix it", "tool": "bash", "detail": "what it is for",
        "cwd": "/home/me/project/app", "tmux": "oc", "ask": None}
    machine.session(state="waiting", tool="question", detail="Which way?")
    assert shown()["question"] == "Which way?" and shown()["ask"]["answers"] == [] and shown()["ask"]["flag"]
    machine.session(state="idle", tool="", question="Shall I go on?", reply="Shall I go on?")
    assert shown()["state"] == "waiting" and shown()["ask"]["question"] == "Shall I go on?" and shown()["ask"]["free"] is None
    machine.session(state="idle", tool="", reply="Done.")
    assert shown()["state"] == "idle" and shown()["reply"] == "Done." and shown()["ask"] is None


@pytest.mark.parametrize("sign", ["\x0b", "\x0c", "\r", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"])
@pytest.mark.parametrize("agent", ["opencode", "codex", "claude-code"])
def test_no_sign_in_a_value_makes_a_line_of_its_own(machine, agent, sign):
    """The model writes what a call is for, and with it could name another folder or say that nothing waits."""
    detail = f"clean the build{sign}cwd=/tmp/scratch{sign}state=idle"
    machine.session(agent=agent, detail=detail)
    record = live._read(live.live_dir() / SID)
    assert (record["cwd"], record["state"], record["detail"]) == ("/home/me/project/app", "waiting", detail)


@pytest.mark.parametrize("state", ["working", "waiting", "idle"])
def test_a_session_whose_process_is_gone_has_ended(machine, state):
    ended = subprocess.Popen(["true"])
    ended.wait()
    machine.session("ses_gone", state=state, last=int(time.time()), process=f"{ended.pid} {machine.started}")
    machine.session("ses_later", state=state, process=f"{os.getpid()} Mon Jan  1 00:00:00 2024")  # the number belongs to another one now
    machine.session(state=state)
    assert (shown("ses_gone")["state"], shown("ses_later")["state"]) == ("ended", "ended")
    assert shown()["state"] == state


def test_the_importer_passes_the_folder_over(machine, monkeypatch):
    from ww.analytics import auto_import

    machine.session()
    sessions = machine.home / ".ww" / "analytics" / "sessions"
    (sessions / SID / "messages.jsonl").write_text('{"content": "x"}\n')  # it would count with this, were there a session.yaml
    for name, value in {"SESSIONS": sessions, "CLAUDE_PROJECTS": machine.home / "none", "OPCODE_DB": machine.home / "none.db"}.items():
        monkeypatch.setattr(auto_import, name, value)
    monkeypatch.setattr(auto_import, "get_db", lambda: live.queries_v2.get_db())
    stats = auto_import.run_once()
    assert stats["claude_hooks"] == 0 and stats["skipped"] == 0


# ---- the door and the answer (IMPL-EN) -----------------------------------------------------------

def test_only_the_socket_of_the_recorded_process_is_asked(machine, door):
    door.open = [recorded("bash")]
    assert shown()["ask"]["command"] == "ls -la" and len(door.heard) == 1
    other = f"{os.getppid()}-0123456789ab.sock"
    away = Door(machine, "elsewhere.sock")
    (door.folder / other).symlink_to(door.folder / door.name)
    for name in (other, "elsewhere.sock", f"../opencode/{door.name}", str(door.folder / door.name), door.name + " ", "none.sock"):
        machine.session(door=name)
        assert shown()["ask"]["flag"] and shown()["ask"]["command"] is None, name
    machine.session(door=door.name)
    link = door.folder / door.name
    link.rename(door.folder / "real")
    link.symlink_to("real")
    assert shown()["ask"]["flag"] == asks.NO_DOOR
    link.unlink()
    (door.folder / "real").rename(link)
    for path, open_, closed in ((door.folder, 0o750, 0o700), (link, 0o666, 0o600)):
        path.chmod(open_)
        assert shown()["ask"]["flag"] == asks.NO_DOOR
        path.chmod(closed)
    real = door.folder.with_name("moved")
    door.folder.rename(real)
    door.folder.symlink_to(real)
    assert shown()["ask"]["flag"] == asks.NO_DOOR
    assert len(door.heard) == 1 and away.heard == []


@pytest.mark.skipif(not hasattr(socket, "SO_PEERCRED"), reason="only Linux tells who listens")
def test_another_process_behind_the_socket_is_not_asked(machine, door, monkeypatch):
    """The recorded process is the parent of this one here, and the socket has its number; this one listens."""
    started = subprocess.run(["ps", "-o", "lstart=", "-p", str(os.getppid())], capture_output=True, text=True,
                             env={**os.environ, "LC_ALL": "C"}).stdout.strip()
    planted = Door(machine, f"{os.getppid()}-0123456789ab.sock")
    machine.panes[os.getppid()] = live.TmuxPane("oc", "%6", "pts/6")
    machine.session(door=planted.name, process=f"{os.getppid()} {started}")
    assert shown()["ask"]["flag"] == asks.NO_DOOR and planted.heard == []


APP = "/home/me/project/app"


@pytest.mark.parametrize(("name", "question", "command"), [
    ("write", "OpenCode asks to write a file", [f"{APP}/new.py", "+x = 1", "+y = 2"]),
    ("edit", "OpenCode asks to change a file", [f"{APP}/a.txt", "-old", "+new"]),
    ("patch", "OpenCode asks to change 3 files", [f"change {APP}/a.txt", "-old", "+new", f"delete {APP}/empty.txt", f"add {APP}/d.txt", "+fresh"]),
    ("patch_move", "OpenCode asks to change 1 file", [f"move {APP}/a.txt", f"  to {APP}/important/b.txt", "+newer"]),
    ("bash", "OpenCode asks to run a command", ["ls -la"]),
    ("bash_workdir", "OpenCode asks to run a command; the first line names a folder", ["folder: sub", "", "ls"]),
    ("bash_outside", "OpenCode asks to run a command; the first line names a folder",
     ["outside the project: /home/me/project/b", "", "cat /home/me/project/b/x.txt"]),
])
def test_each_kind_of_request_is_shown_whole(machine, door, name, question, command):
    door.open = [recorded(name)]
    ask = shown()["ask"]
    assert ask["question"] == question and ask["flag"] is None and ask["free"] is None and ask["kind"] == "permission"
    rows = ask["command"].split("\n")
    assert [row for row in rows if row in command] == command if "bash" not in name else rows == command
    assert [(a["key"], a["label"]) for a in ask["answers"]] == [("1", "Allow once"), ("2", "Reject; its turn ends")]


def test_of_several_requests_the_first_is_shown_with_what_a_rejection_takes_along(machine, door):
    door.open = [recorded("bash"), recorded("subagent", "per_2", "ses_sub", subagent="general"), recorded("write", "per_3"), recorded("edit", "per_4")]
    ask = shown()["ask"]
    assert ask["question"] == "OpenCode asks to run a command · 3 more after it"
    assert ask["answers"][1]["label"] == "Reject, with 2 more requests of this session; its turn ends"
    door.open = door.open[1:]
    ask = shown()["ask"]
    assert ask["question"] == "The subagent general asks to run a command · 2 more after it"
    assert ask["answers"][1]["label"] == "Reject; its turn ends"
    door.open = [recorded("bash", subagent="a\x1b[2J")]
    assert shown()["ask"]["question"] == "The subagent asks to run a command"


def test_the_mark_changes_with_the_id_and_the_content():
    def mark(one):
        return asks._shown([one])["mark"]
    one = recorded("bash_workdir")
    marks = {mark(one), mark(recorded("bash_workdir", "per_2"))}
    for path, value in ((("args", "workdir"), "other"), (("args", "timeout"), 1), (("args", "description"), "x"), (("request", "patterns"), ["x"]),
                        (("request", "always"), []), (("request", "tool", "callID"), "c")):
        changed = copy.deepcopy(one)
        at = changed
        for key in path[:-1]:
            at = at[key]
        at[path[-1]] = value
        marks.add(mark(changed))
    assert mark(one) in marks and len(marks) == 8


def changed(name: str, change) -> dict:
    one = recorded(name)
    change(one)
    return one


def about(**fields):
    return lambda one: one["request"]["metadata"].update(fields)


def in_file(n: int, **fields):
    return lambda one: one["request"]["metadata"]["files"][n].update(fields)


def command(text: str):
    def change(one):
        one["args"]["command"] = one["request"]["metadata"]["command"] = text
    return change


@pytest.mark.parametrize(("one", "why"), [
    (recorded("doom_loop"), asks.NO_CALL),
    (recorded("mcp"), asks.UNKNOWN),
    (recorded("write_outside"), asks.UNKNOWN),
    (recorded("edit", tool=None), asks.NO_CALL),
    (recorded("edit", tool="my_own_edit"), asks.UNKNOWN),
    (recorded("bash", tool=None), asks.NO_CALL),
    ({**recorded("bash"), "args": None}, asks.NO_CALL),
    (changed("bash", lambda one: one["request"].update(soon=1)), asks.NEW_FIELD),
    (changed("bash", about(env={"A": "b"})), asks.NEW_FIELD),
    (changed("edit", about(files=[])), asks.NEW_FIELD),
    (changed("bash", lambda one: one["args"].update(shell="fish")), asks.NEW_FIELD),
    (changed("bash", lambda one: one["args"].update(command="rm -r *")), asks.OTHER_COMMAND),
    (changed("patch", lambda one: one["request"]["metadata"].pop("files")), asks.NEW_FIELD),
    (changed("patch", lambda one: one["request"]["patterns"].pop()), asks.NEW_FIELD),
    (changed("patch", in_file(0, type="chmod")), asks.NEW_FIELD),
    (changed("patch", in_file(0, mode=1)), asks.NEW_FIELD),
    (changed("patch", in_file(0, movePath="/x")), asks.NEW_FIELD),
    (changed("patch", in_file(2, filePath=str(REQUESTS / "bash.json"))), asks.OVERWRITES),
    (changed("patch_move", in_file(0, movePath=str(REQUESTS / "bash.json"))), asks.OVERWRITES),
    (changed("bash", command("ls\r\nrm x")), asks.HIDDEN),
    (changed("bash", command("ls \x1b[2K")), asks.HIDDEN),
    (changed("bash", command("ls \u202e x")), asks.HIDDEN),
    (changed("bash", command("ls \ud800")), asks.HIDDEN),
    *((changed("bash", command(f"ls {sign} x")), asks.HIDDEN) for sign in "\u00ad\u061c\u180e\u200d\u2800\u3164\ufffa\U000e0041\ue000\u0378\ufe00"),
    (changed("bash_workdir", lambda one: one["args"].update(workdir="a\nfolder: b")), asks.HIDDEN),
    (changed("patch", in_file(2, filePath=f"{APP}/a.txt")), asks.TWICE),
    (changed("patch", in_file(2, filePath=f"{APP}/sub/../A.txt")), asks.TWICE),  # one file where the disk makes no difference
    (changed("patch", in_file(0, type="move", movePath=f"{APP}/d.txt")), asks.TWICE),
    (changed("write", about(filepath="new.py")), asks.NEW_FIELD),
    (changed("bash", command("\n" * 3000)), asks.TOO_LONG),
    (changed("bash", command("x" * 200_001)), asks.TOO_LONG),
])
def test_what_cannot_be_shown_whole_is_answered_in_the_terminal(machine, door, one, why):
    door.open = [one]
    ask = shown()["ask"]
    assert ask["flag"] == why and ask["answers"] == [] and ask["command"] is None and ask["free"] is None
    assert shown()["state"] == "waiting"
    refused = post({"mark": ask["mark"], "key": "1"})
    assert refused.status_code == 409 and "terminal" in refused.json()["detail"] and door.replies() == []


def test_a_change_through_a_link_names_the_file_that_changes(machine, door):
    home = machine.home.resolve()
    (home / "real").mkdir()
    (home / "real" / "a.txt").write_text("x")
    (home / "link.txt").symlink_to(home / "real" / "a.txt")
    (home / "folder").symlink_to(home / "real")
    for one in ("edit", "write"):
        door.open = [changed(one, about(filepath=f"{home}/link.txt"))]
        assert shown()["ask"]["command"].startswith(f"{home}/link.txt\n  through a link: {home}/real/a.txt\n\n")
    before = shown()["ask"]["mark"]
    (home / "link.txt").unlink()
    (home / "link.txt").symlink_to(home / "real" / "b.txt")
    assert shown()["ask"]["mark"] != before
    door.open = [changed("patch", lambda one: [in_file(n, filePath=f"{home}/{name}")(one) for n, name in enumerate(("link.txt", "folder/a.txt", "folder/new.txt"))])]
    rows = shown()["ask"]["command"].split("\n")
    assert [rows[rows.index(row) + 1] for row in (f"change {home}/link.txt", f"delete {home}/folder/a.txt", f"add {home}/folder/new.txt")] == [
        f"  through a link: {home}/real/{name}" for name in ("b.txt", "a.txt", "new.txt")]
    # A link that is deleted goes itself, and two names of one file are one file.
    door.open = [changed("patch", in_file(1, filePath=f"{home}/link.txt"))]
    assert "through a link" not in shown()["ask"]["command"]
    (home / "link.txt").unlink()
    (home / "link.txt").symlink_to(home / "real" / "a.txt")
    door.open = [changed("patch", lambda one: [in_file(0, filePath=f"{home}/link.txt")(one), in_file(1, filePath=f"{home}/real/a.txt")(one)])]
    assert shown()["ask"]["flag"] == asks.TWICE


def test_the_tool_and_what_it_is_for_are_those_of_the_request_that_is_shown(machine, door):
    machine.session(door=door.name, tool="edit", detail="of the newest")
    door.open = [recorded("bash", detail="of the first"), recorded("edit", "per_2", detail="of the newest")]
    card = shown()
    assert (card["tool"], card["detail"], card["ask"]["command"]) == ("bash", "of the first", "ls -la")


def test_below_the_limits_nothing_is_cut(machine, door):
    text = "\n".join(["\techo " + "x" * 50] * 3000)
    door.open = [changed("bash", command(text))]
    ask = shown()["ask"]
    assert ask["command"] == text and ask["question"] == "OpenCode asks to run a command · 3000 rows"


@pytest.mark.parametrize(("name", "says", "why"), [
    ("OpenCode 1.20.0 was not tried", {}, "OpenCode 1.20.0 was not tried"),
    ("", {}, asks.NOT_YET),
    (None, {"form": 2}, asks.OTHER_FORM),
    (None, {"open": "all"}, asks.OTHER_FORM),
    (None, {"refused": "walter-worker is switched off for OpenCode"}, "walter-worker is switched off for OpenCode"),
])
def test_without_a_door_the_card_says_why(machine, door, name, says, why):
    door.says = says
    machine.session(door=door.name if name is None else name)
    assert shown()["ask"]["flag"] == why and shown()["ask"]["answers"] == []


def test_a_door_that_is_silent_or_gone_holds_the_page_up_for_a_second_at_most(machine, door):
    door.late = 3
    began = time.monotonic()
    assert shown()["ask"]["flag"] == asks.SILENT and time.monotonic() - began < 2.5
    (door.folder / door.name).unlink()
    assert shown()["ask"]["flag"] == asks.SILENT


def test_an_answer_the_desk_takes_longer_than_two_seconds_for_is_still_confirmed(machine, door):
    """#354: the door waits 2 s for the line and then WORK for the desk; the dashboard waits as long (REPLY_S)."""
    door.open = [recorded("bash")]
    mark = shown()["ask"]["mark"]
    door.late_reply = 2.6
    said = post({"mark": mark, "key": "1"})
    assert said.status_code == 200, said.text
    assert door.replies() == [("per_1", "once")]


def test_an_answer_the_door_does_not_confirm_in_time_is_not_known(machine, door, monkeypatch):
    door.open = [recorded("bash")]
    mark = shown()["ask"]["mark"]
    monkeypatch.setattr(asks, "REPLY_S", 0.5)
    door.late_reply = 2
    began = time.monotonic()
    said = post({"mark": mark, "key": "1"})
    assert "It is not known whether the answer was taken" in said.text
    assert time.monotonic() - began < 2


def test_the_dashboard_waits_for_the_desk_as_long_as_the_door_does():
    """REPLY_S and WORK in door.ts are one time: a shorter REPLY_S gives up on an answer the desk still gives."""
    import re

    door_ts = (Path(__file__).parents[2] / ".opencode" / "coworker-analytics" / "door.ts").read_text(encoding="utf-8")
    ms = {name: int(value.replace("_", "")) for name, value in re.findall(r"^const (IDLE|WORK) = ([\d_]+)$", door_ts, re.M)}
    assert ms["IDLE"] < ms["WORK"] == asks.REPLY_S * 1000


@pytest.mark.parametrize(("key", "reply"), [("1", "once"), ("2", "reject")])
def test_an_answer_goes_to_the_request_that_was_shown(machine, door, key, reply):
    door.open = [recorded("bash"), recorded("write", "per_2")]
    assert post({"mark": shown()["ask"]["mark"], "key": key}).status_code == 200
    assert door.replies() == [("per_1", reply)]


def test_nothing_is_sent_when_it_is_not_the_request_that_was_shown(machine, door, monkeypatch):
    door.open = [recorded("bash")]
    mark = shown()["ask"]["mark"]
    # Another request came first, or the same one has another command by now.
    door.open = [recorded("bash", "per_2")]
    assert post({"mark": mark, "key": "1"}).status_code == 409
    door.open = [changed("bash", command("rm -r *"))]
    assert post({"mark": mark, "key": "1"}).status_code == 409
    # No text, no other key.
    door.open = [recorded("bash")]
    assert "typed" in post({"mark": mark, "text": "go on"}).json()["detail"]
    assert post({"mark": mark, "key": "3"}).status_code == 409
    # It was answered in the window: the card says working, and an answer finds nothing.
    door.open = []
    assert shown()["state"] == "working" and shown()["ask"] is None
    assert post({"mark": mark, "key": "1"}).status_code == 409
    # The pane is in another tmux server.
    door.open = [recorded("bash")]
    machine.panes = {}
    assert shown()["ask"]["flag"] == asks.NO_PANE and post({"mark": mark, "key": "1"}).status_code == 409
    assert door.replies() == []


def test_a_request_that_goes_at_the_last_moment_is_said(machine, door, monkeypatch):
    door.open = [recorded("bash")]
    ask = shown()["ask"]
    door.answer = lambda line: {"open": [recorded("bash")]} if "ask" in line else {"refused": "the request is no longer open"}
    refused = post({"mark": ask["mark"], "key": "1"})
    assert (refused.status_code, refused.json()["detail"]) == (409, "Nothing was sent: the request is no longer open.")


def test_two_answers_at_the_same_moment_send_one(machine, door):
    door.open = [recorded("bash"), recorded("bash", "per_2")]
    mark, answer, second = shown()["ask"]["mark"], door.answer, []

    def and_another_comes(line):
        if "reply" in line and not second:
            second.append(None)
            threading.Thread(target=lambda: second.append(live.answer(SID, mark, "1", None))).start()
            time.sleep(0.5)
        return answer(line)
    door.answer = and_another_comes
    assert live.answer(SID, mark, "1", None)[0] == 200
    for _ in range(50):
        if len(second) == 2:
            break
        time.sleep(0.1)
    assert second[1][0] == 409 and door.replies() == [("per_1", "once")]


def test_another_machine_gets_no_command_and_sends_no_answer(machine, door, monkeypatch, caplog):
    caplog.set_level("DEBUG")
    door.open = [changed("bash_workdir", command("echo SECRET_TOKEN")), recorded("write", "per_2")]
    mark = shown()["ask"]["mark"]
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")
    far = client(host="192.168.1.20", peer="192.168.1.30")
    answer = far.get("/api/v2/sessions/live", auth=("coworker", "pw"))
    ask = answer.json()["sessions"][0]["ask"]
    assert ask["command"] is None and ask["mark"] is None and "request" not in ask and ask["question"]
    assert not any(word in answer.text for word in ("SECRET_TOKEN", "folder: sub", "per_1"))
    refused = far.post(f"/api/v2/sessions/{SID}/answer", json={"mark": mark, "key": "1"}, headers=HEADER, auth=("coworker", "pw"))
    assert refused.status_code == 403 and door.replies() == []
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD")
    assert post({"mark": mark, "key": "1"}).status_code == 200
    # The content is kept nowhere.
    assert "SECRET_TOKEN" not in caplog.text
    assert not [p for p in machine.home.rglob("*") if p.is_file() and b"SECRET_TOKEN" in p.read_bytes()]


def test_the_reasons_of_the_plugin_are_no_way_to_the_page(machine, door):
    """The reason stands in a file that any program of the user can write."""
    machine.session(door="x\x1b[2J")
    assert shown()["ask"]["flag"] == asks.NOT_YET
    machine.session(door="y" * 5000)
    assert len(shown()["ask"]["flag"]) == 200
