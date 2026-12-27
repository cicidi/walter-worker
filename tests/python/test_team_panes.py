"""The hook that moves teammates' panes out of the lead's window (walter-worker-swarm TST-AS), in a tmux server of its own."""
import json
import os
import shutil
import subprocess
import sys
import time

import pytest

from coworker.analytics.hooks import team_panes

pytestmark = pytest.mark.skipif(not shutil.which("tmux"), reason="tmux is not installed")
LEAD = "1234abcd-0000-4000-8000-000000000000"


@pytest.fixture
def home(tmp_path):
    """A server with a lead's window; `mate` starts a stand-in for a teammate beside the lead."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("TMUX", "CLAUDE"))} | {"TMUX_TMPDIR": str(tmp_path)}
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


def test_a_session_of_that_name_is_used_again(home):
    old = home.tmux("new-session", "-d", "-s", "shop-pay-swarm", "-P", "-F", "#{pane_id}", "sleep 60")
    mate = home.mate("impl-a")
    time.sleep(0.5)
    home.run()
    assert home.places() == {home.lead: "home:0", old: "shop-pay-swarm:0", mate: "shop-pay-swarm:0"}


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
