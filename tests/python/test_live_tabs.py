"""TST-K: the name of the terminal's tab, and the project or its worktree, for the first lines of a card (ui DSGN-G)."""
import json

import pytest

from coworker.dashboard import live, tabs

PANES = [{"tty_name": "/dev/pts/3", "tab_title": "shop", "title": "vim"}, {"tty_name": "/dev/pts/4", "tab_title": "", "title": "a shell"}]
ITERM = "/dev/ttys001\tnotes\n/dev/ttys002\tdesk\n"


@pytest.fixture
def asked(monkeypatch):
    """What each program prints, and how often it was asked. WezTerm is installed; iTerm2 runs only on a Mac."""
    said, calls = {"wezterm": json.dumps(PANES), "pgrep": "77\n", "osascript": ITERM}, []
    monkeypatch.setattr(tabs, "_kept", {"at": 0.0, "names": {}, "rest": 0.0})
    monkeypatch.setattr(tabs.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(tabs.sys, "platform", "linux")

    def run(*command):
        calls.append(command[0])
        return said[command[0]]
    return said, calls, run


def test_a_tab_has_its_name_or_the_title_of_what_runs_in_it(asked):
    _, calls, run = asked
    assert tabs.names(run) == {"pts/3": "shop", "pts/4": "a shell"}
    tabs.names(run)
    assert calls == ["wezterm"]  # asked once, and not again a moment later


@pytest.mark.parametrize("printed", ["", "no such socket", "{}", "[1]", "null", '[{"title": "no terminal"}]'])
def test_nonsense_from_the_terminal_program_gives_no_name(asked, printed):
    said, _, run = asked
    said["wezterm"] = printed
    assert tabs.names(run) == {}


def test_without_the_program_nothing_is_run(asked, monkeypatch):
    _, calls, run = asked
    monkeypatch.setattr(tabs.shutil, "which", lambda name: None)
    assert tabs.names(run) == {} and calls == []


def test_iterm_is_asked_on_a_mac_only_while_it_runs_and_left_alone_after_a_no(asked, monkeypatch):
    said, calls, run = asked
    monkeypatch.setattr(tabs.shutil, "which", lambda name: None)
    monkeypatch.setattr(tabs.sys, "platform", "darwin")
    assert tabs.names(run) == {"ttys001": "notes", "ttys002": "desk"}
    said.update(pgrep="")
    calls.clear()
    tabs._kept["at"] = 0
    assert tabs.names(run) == {} and calls == ["pgrep"]
    said.update(pgrep="77\n", osascript="")  # the user has not allowed it
    for _ in range(3):
        tabs._kept["at"] = 0
        assert tabs.names(run) == {}
    assert calls.count("osascript") == 1


def test_a_session_has_the_tab_its_tmux_session_is_open_in_or_its_own(monkeypatch):
    entries = [{"sessionId": sid, "pid": pid, "status": "idle"} for sid, pid in (("in-tmux", 11), ("open-nowhere", 12), ("no-tmux", 13), ("elsewhere", 14))]
    said = {"claude": json.dumps(entries),
            "ps": "".join(f"{pid} 1 {tty} 01:00 claude\n" for pid, tty in ((11, "pts/20"), (12, "pts/21"), (13, "pts/4"), (14, "pts/9"))),
            "list-panes": "11\tshop\t0.0\t%1\t/dev/pts/20\n12\taside\t0.0\t%2\t/dev/pts/21\n",
            "list-clients": "/dev/pts/8\tshop\n/dev/pts/3\tshop\n"}  # one of the two terminals is in no tab
    monkeypatch.setattr(live, "_claude", lambda: "claude")
    monkeypatch.setattr(live, "_run", lambda *command: said[command[1] if command[0] == "tmux" else command[0]])
    monkeypatch.setattr(live, "_teammates", lambda *a: {})
    monkeypatch.setattr(live.tabs, "names", lambda run: {"pts/3": "shop tab", "pts/4": "notes tab"})
    found = live._ask_claude()
    assert {sid: entry.get("tab") for sid, entry in found.items()} == {"in-tmux": "shop tab", "open-nowhere": None, "no-tmux": "notes tab", "elsewhere": None}


@pytest.mark.parametrize("project,checkout,above,name", [
    ("shop", "/home/u/code/shop-worktrees/shop-checkout", False, "shop-checkout"),  # a worktree
    ("shop", "/home/u/code/shop", False, "shop"),
    ("Shop", "/home/u/code/shop-pay", False, "shop-pay"),
    ("shop", "/home/u/code/quiet-lake", False, "shop"),  # its folder does not say which project it is of
    ("shop", "/home/u/code/shop-worktrees", True, "shop"),  # the folder that holds the checkouts is none itself
    (None, "/home/u/code/notes", False, "notes"),
    ("shop", None, False, "shop"),
    (None, None, False, ""),
])
def test_a_card_names_the_worktree_or_the_project(project, checkout, above, name):
    assert live.place(project, checkout, above) == name
