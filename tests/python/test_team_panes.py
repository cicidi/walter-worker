"""The hook that moves teammates' panes out of the lead's window (walter-worker-swarm TST-AS), in a tmux server of its own."""
import json
import os
import shutil
import subprocess
import sys
import time

import pytest

from ww.analytics.hooks import team_panes

pytestmark = pytest.mark.skipif(not shutil.which("tmux"), reason="tmux is not installed")
LEAD = "1234abcd-0000-4000-8000-000000000000"


@pytest.fixture
def home(tmp_path, tmux_folder):
    """A server with a lead's window; `mate` starts a stand-in for a teammate beside the lead."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("TMUX", "CLAUDE"))} | {"TMUX_TMPDIR": str(tmux_folder)}
    checkout = tmp_path / "pay"
    checkout.mkdir()

    class Home:
        def tmux(self, *args):
            return subprocess.run(["tmux", *args], env=env, check=True, capture_output=True, text=True).stdout.strip()

        def mate(self, name, team="session-1234abcd"):
            # A plain sleep under the command line that Claude Code gives a teammate.
            return self.tmux("split-window", "-d", "-t", self.lead, "-P", "-F", "#{pane_id}",
                             f"exec -a 'claude --agent-id {name}@{team}' sleep 60")

        def hook(self, **more):
            given = {"session_id": LEAD, "cwd": str(checkout), "tool_name": "Agent", **more}
            return subprocess.Popen([sys.executable, "-I", team_panes.__file__, "shop-pay-swarm"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, env={**env, "TMUX": self.socket, "TMUX_PANE": self.lead}), json.dumps(given)

        def run(self, times=1, **more):
            started = [self.hook(**more) for _ in range(times)]
            for process, given in started:
                process.stdin.write(given)
                process.stdin.close()
            for process, _ in started:
                assert process.stdout.read() == "" and process.wait(30) == 0

        def places(self):
            return dict(line.split() for line in self.tmux("list-panes", "-a", "-F", "#{pane_id} #{session_name}:#{window_index}").splitlines())

        def sizes(self, session):
            return [tuple(map(int, line.split())) for line in
                    self.tmux("list-panes", "-t", session, "-F", "#{pane_width} #{pane_height} #{pane_top}").splitlines()]

        def wait(self, true):
            until = time.monotonic() + 10
            while not true():
                assert time.monotonic() < until, self.sizes("shop-pay-swarm")
                time.sleep(0.1)

    it = Home()
    it.tmux("-f", "/dev/null", "new-session", "-d", "-s", "home", "-x", "200", "-y", "50", "sleep 60")
    it.tmux("set-option", "-g", "default-shell", shutil.which("bash"))
    it.lead = it.tmux("list-panes", "-t", "home", "-F", "#{pane_id}")
    it.socket = it.tmux("display-message", "-p", "#{socket_path},#{pid},0")
    yield it
    it.tmux("kill-server")


def test_the_teams_panes_move_together_and_nothing_else_does(home):
    own, other = home.tmux("split-window", "-d", "-t", home.lead, "-P", "-F", "#{pane_id}", "sleep 60"), home.mate("x", "session-ffffffff")
    first, second = home.mate("impl-a"), home.mate("impl-b")
    time.sleep(0.5)
    home.run(times=2)  # two teammates started in one step: two hooks at once
    stay = {home.lead: "home:0", own: "home:0", other: "home:0"}
    assert home.places() == {**stay, first: "shop-pay-swarm:0", second: "shop-pay-swarm:0"}
    third = home.mate("impl-c")
    time.sleep(0.5)
    home.run()
    assert home.places() == {**stay, **dict.fromkeys((first, second, third), "shop-pay-swarm:0")}
    for pane in (first, second, third):
        home.tmux("kill-pane", "-t", pane)
    assert home.tmux("list-sessions", "-F", "#{session_name}") == "home"


def test_after_clear_the_team_is_the_one_claude_code_names(home):
    """A lead that used /clear has a new session id and still its first team (#170)."""
    mate, other = home.mate("impl-a", "session-0ld0ld00"), home.mate("x", "session-ffffffff")
    time.sleep(0.5)
    home.run()
    assert home.places()[mate] == "home:0"  # nothing but the id to go by
    home.run(tool_response={"status": "teammate_spawned", "name": "impl-a", "team_name": "session-0ld0ld00"})
    assert home.places() == {home.lead: "home:0", other: "home:0", mate: "shop-pay-swarm:0"}


@pytest.mark.parametrize("count, width, height, rows", [
    (2, 200, 50, [2]), (3, 200, 50, [2, 1]), (4, 200, 50, [2, 2]), (5, 200, 50, [3, 2]), (6, 200, 50, [3, 3]), (7, 201, 53, [3, 2, 2]),
    (2, 80, 60, [1, 1]), (6, 80, 60, [2, 2, 2])])
def test_the_panes_share_the_window_evenly(home, count, width, height, rows):
    home.tmux("new-session", "-d", "-s", "even", "-x", str(width), "-y", str(height), "sleep 60")
    for _ in range(count - 1):
        home.tmux("split-window", "-d", "-t", "even", "sleep 60")
        home.tmux("select-layout", "-t", "even", "tiled")
    home.tmux("select-layout", "-t", "even", team_panes.layout(count, width, height))
    tops, sizes = {}, home.sizes("even")
    for w, h, top in sizes:
        tops.setdefault(top, []).append((w, h))
    assert [len(tops[top]) for top in sorted(tops)] == rows
    for row in tops.values():
        assert max(w for w, _ in row) - min(w for w, _ in row) <= 1
    assert max(h for _, h, _ in sizes) - min(h for _, h, _ in sizes) <= 1


def test_the_rest_share_the_window_when_a_teammate_leaves(home):
    first, *others = [home.mate(name) for name in "abc"]
    ends = home.tmux("split-window", "-d", "-t", home.lead, "-P", "-F", "#{pane_id}",
                     "exec -a 'claude --agent-id d@session-1234abcd' sleep 4")
    time.sleep(0.5)
    home.run()
    assert set(home.places().values()) == {"home:0", "shop-pay-swarm:0"} and len(home.sizes("shop-pay-swarm")) == 4
    home.tmux("resize-pane", "-t", first, "-x", "40")  # a size the owner chose stays while the team is the same
    time.sleep(1)
    assert 40 in [w for w, _, _ in home.sizes("shop-pay-swarm")]
    home.wait(lambda: ends not in home.places())  # it ended by itself
    home.wait(lambda: sorted(w for w, _, _ in home.sizes("shop-pay-swarm")) == [99, 100, 200])
    home.tmux("kill-pane", "-t", others[0])  # as Claude Code closes one
    home.wait(lambda: sorted(home.sizes("shop-pay-swarm")) == [(99, 50, 0), (100, 50, 0)])
    home.tmux("set-hook", "-wu", "-t", "shop-pay-swarm", "window-layout-changed")  # one goes and one comes before tmux could ask
    home.tmux("kill-pane", "-t", others[1])
    home.mate("e")
    time.sleep(0.5)
    home.run()
    assert sorted(home.sizes("shop-pay-swarm")) == [(99, 50, 0), (100, 50, 0)]
    assert "window-layout-changed" not in home.tmux("show-hooks", "-w", "-t", "home")


def test_a_session_of_that_name_is_used_again(home):
    old = home.tmux("new-session", "-d", "-s", "shop-pay-swarm", "-P", "-F", "#{pane_id}", "sleep 60")
    mate = home.mate("impl-a")
    time.sleep(0.5)
    home.run()
    assert home.places() == {home.lead: "home:0", old: "shop-pay-swarm:0", mate: "shop-pay-swarm:0"}


def test_a_number_sign_in_the_name_is_no_format(home, monkeypatch):
    mate = home.mate("impl-a")
    monkeypatch.setenv("TMUX", home.socket)
    team_panes.move([mate], home.lead, "C#Project-swarm", "/")
    assert home.places()[mate] == "C#Project-swarm:0"


def test_without_a_teammate_nothing_is_made(home):
    home.run()
    assert home.places() == {home.lead: "home:0"}


def test_a_pane_without_room_beside_the_others_gets_a_window_of_its_own(home):
    home.tmux("resize-window", "-t", "home", "-x", "20", "-y", "7")
    panes = []
    for name in "abcdefgh":
        panes.append(home.mate(name))
        time.sleep(0.3)
        home.run()
    places = home.places()
    assert {places[p].split(":")[0] for p in panes} == {"shop-pay-swarm"} and len({places[p] for p in panes}) > 1


def test_input_that_cannot_be_read_disturbs_nobody():
    done = subprocess.run([sys.executable, "-I", team_panes.__file__], input="{", capture_output=True, text=True)
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
