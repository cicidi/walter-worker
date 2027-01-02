"""`ww task`: the tasks of the tracker for any agent, and starting another agent for one (walter-worker-swarm TST-AY, TST-AZ)."""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from click.testing import CliRunner

from ww import places, tasks, watch
from ww.cli import main

CODEX = {"CODEX_THREAD_ID": "01a2bbd5-d328-74e1-a660-a02422cd7e58"}
OPENCODE = {"OPENCODE": "1", "OPENCODE_PID": str(os.getpid()), "WW_OPENCODE_SESSION": "ses_main"}


def _stamp(hours_ago=0.0):
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


class GitHub:
    """A stand-in for `gh`: one repository whose issues the commands change."""

    def __init__(self):
        self.issues, self.labels, self.before_comment = {}, {"claimed"}, None

    def add(self, number, title="Fix it", labels=(), login="cicidi", blocked=(), state="OPEN", body="It breaks."):
        self.issues[number] = {
            "number": number, "title": title, "url": f"https://github.com/o/r/issues/{number}", "body": body, "state": state,
            "author": {"login": login}, "viewerDidAuthor": login == "cicidi", "labels": {"nodes": [{"name": n} for n in labels]},
            "blockedBy": {"nodes": [{"number": n, "state": s} for n, s in blocked]}, "comments": {"nodes": []}}

    def comment(self, number, body, hours_ago=0.0, login="cicidi", role="NONE"):
        said = self.issues[number]["comments"]["nodes"]
        said.append({"id": f"c{len(said)}", "body": body, "createdAt": _stamp(hours_ago), "author": {"login": login},
                     "viewerDidAuthor": login == "cicidi", "authorAssociation": "OWNER" if login == "cicidi" else role})

    def said(self, number):
        return [c["body"] for c in self.issues[number]["comments"]["nodes"]]

    def has(self, number):
        return [label["name"] for label in self.issues[number]["labels"]["nodes"]]

    def ask(self, repo, query, *options):
        def last(issue):
            said = issue["comments"]["nodes"]
            return {**issue, "comments": {"totalCount": len(said), "nodes": said[-50:]}}

        if "$number" in query and "$endCursor" in query:  # all comments of one issue
            said = self.issues[int(options[-1].split("=")[1])]["comments"]["nodes"]
            return [{"data": {"repository": {"issue": {"comments": {"nodes": said[n:n + 100]}}}}} for n in range(0, len(said), 100)]
        if options[0] == "-F":
            issue = self.issues.get(int(options[1].split("=")[1]))
            return {"data": {"repository": {"issue": issue and last(issue)}}}
        return [{"data": {"repository": {"issues": {"nodes": [last(i) for i in self.issues.values() if i["state"] == "OPEN"]}}}}]

    def gh(self, repo, kind, verb, number, *rest, text=None):
        if kind == "label":
            self.labels.add(number)
            return
        number = int(number)
        if verb == "comment":
            if self.before_comment:
                self.before_comment()
                self.before_comment = None
            self.comment(number, text)
        elif verb == "close":
            self.issues[number]["state"] = "CLOSED"
        elif rest[0] == "--add-label":
            if rest[1] not in self.labels:
                raise RuntimeError("label not found")
            self.issues[number]["labels"]["nodes"].append({"name": rest[1]})
        else:
            self.issues[number]["labels"]["nodes"] = [n for n in self.issues[number]["labels"]["nodes"] if n["name"] != rest[1]]


@pytest.fixture
def hub(monkeypatch, tmp_path):
    hub = GitHub()
    monkeypatch.setattr(watch, "_ask", hub.ask)
    monkeypatch.setattr(tasks, "_gh", hub.gh)
    for name in list(os.environ):
        if name.startswith(("CLAUDE", "CODEX", "OPENCODE", "WW_")):
            monkeypatch.delenv(name)
    for name, folder in (("HOME", ""), ("CLAUDE_CONFIG_DIR", "claude"), ("CODEX_HOME", "codex"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / "home" / folder))
    monkeypatch.setattr(tasks, "LOOK_S", 0.05)
    monkeypatch.setenv("CLAUDECODE", "1")
    transcript = tmp_path / "home/claude/projects/-shop/3ebbef04-f3c8.jsonl"
    transcript.parent.mkdir(parents=True)
    transcript.write_text('{"type":"assistant","message":{"id":"m1","model":"claude-opus-5-6","content":[]}}\n')
    return hub


@pytest.fixture
def shop(tmp_path):
    folder = tmp_path / "shop"
    folder.mkdir()
    for args in (["init", "-qb", "main"], ["config", "user.email", "a@b.c"], ["config", "user.name", "a"],
                 ["commit", "-qm", "first", "--allow-empty"]):
        subprocess.run(["git", "-C", str(folder), *args], check=True)
    return folder


def _ww(shop, *args, env=None):
    done = CliRunner().invoke(main, ["task", args[0], "--repo", "o/r", "-p", str(shop), *args[1:]], env=env)
    return done.exit_code, done.output


# ── TST-AY: who has a task ──


def test_the_agent_is_known_by_its_environment():
    assert tasks.me({**CODEX, "CLAUDECODE": "1"}) == ("codex", "22cd7e58")
    assert tasks.me({"CLAUDE_CODE_SESSION_ID": "3ebbef04-f3c8"}) == ("claude", "3ebbef04") and tasks.me({}) == ("person", "")


def test_the_list_says_what_is_free_and_who_has_the_rest(hub, shop):
    hub.add(1), hub.add(2, labels=("claimed",)), hub.add(3, blocked=[(1, "OPEN"), (9, "CLOSED")]), hub.add(4, labels=("wayfinder:map",))
    hub.comment(2, "claimed-by: feat/x @ other 2026-12-28T00:00:00Z (codex 22cd7e58)")
    code, said = _ww(shop, "list")
    assert code == 0 and "o/r: 3 open, 1 free" in said and "#1 free: Fix it" in said and "#4" not in said
    assert "#2 claimed by codex, feat/x @ other since" in said and "#3 blocked by #1: Fix it" in said
    assert [r["state"] for r in json.loads(_ww(shop, "list", "--json")[1])] == ["free", "claimed", "blocked"]


@pytest.mark.parametrize("comments, held", [
    (["claimed-by: a @ b 2026-12-28T00:00:00Z"], ["a"]),  # as the skill spec-ticket writes it, without an agent
    (["claimed-by: a @ b (nothing is built yet)"], ["a"]),
    (["claimed-by: a @ b x (codex 1)", "handed-off: a @ b x"], []),
    (["claimed-by: a @ b x (codex 1)", "claimed-by: c @ d x (claude 2)", "released: a @ b x (codex 1)"], ["c"]),
    (["claimed-by: a @ b x (codex 1)", "released: 1.2 was fine"], ["a"]),
])
def test_a_claim_holds_until_it_is_given_back(hub, comments, held):
    hub.add(1, labels=("claimed",))
    for body in comments:
        hub.comment(1, body)
    assert [c["branch"] for c in tasks.claims(hub.issues[1])] == held
    hub.issues[1]["labels"]["nodes"] = []
    assert tasks.claims(hub.issues[1]) == []


def test_a_comment_of_somebody_else_claims_and_gives_back_nothing(hub, shop):
    hub.add(1, labels=("claimed",))
    hub.comment(1, "claimed-by: feat/x @ other x (codex 1)")
    hub.comment(1, "handed-off: a passer-by", login="stranger")
    assert [c["checkout"] for c in tasks.claims(hub.issues[1])] == ["other"]
    hub.add(2)
    hub.comment(2, "claimed-by: x @ y", login="stranger")
    assert _ww(shop, "claim", "2")[0] == 0


CLAIM, BACK = "claimed-by: feat/x @ other x (codex 1)", "handed-off: feat/x @ other x"


@pytest.mark.parametrize("comments, taken", [
    ([(CLAIM, 1, "cicidi", "")], True),
    ([(CLAIM, 25, "cicidi", "")], False),
    ([], False),
    ([(CLAIM, 1, "cicidi", ""), (BACK, 0, "cicidi", "")], False),
    *(([(CLAIM, 1, "ann", role)], True) for role in ("OWNER", "MEMBER", "COLLABORATOR")),
    *(([(CLAIM, 1, "ann", role)], False) for role in ("CONTRIBUTOR", "FIRST_TIMER", "NONE")),
    *(([(CLAIM, 1, "cicidi", ""), (BACK, 0, "ann", role)], True) for role in ("COLLABORATOR", "NONE")),
    ([(CLAIM, 1, "ann", "COLLABORATOR"), (BACK, 0, "ann", "COLLABORATOR")], False),
])
def test_the_watch_and_the_list_agree_on_what_is_taken(hub, shop, monkeypatch, comments, taken):
    hub.add(1, labels=("claimed",))
    for body, hours_ago, login, role in comments:
        hub.comment(1, body, hours_ago, login, role)
    monkeypatch.setattr(watch, "finished", lambda _repo: [])
    monkeypatch.setattr(watch, "_pr_mode", lambda: "ask")
    seen = CliRunner().invoke(main, ["lead", "watch", "o/r", "--once"])
    assert seen.exit_code == 0 and ("new #1" not in seen.output) is taken
    assert ("#1 claimed" in _ww(shop, "list")[1]) is taken


def test_many_comments_of_a_stranger_push_no_claim_out_and_hide_nothing(hub, shop, monkeypatch):
    hub.add(1, labels=("claimed",)), hub.add(2, labels=("claimed",))
    hub.comment(1, CLAIM), hub.comment(2, CLAIM), hub.comment(2, BACK)
    for number in (1, 2):
        for _ in range(120):
            hub.comment(number, "me too", login="ann")
    monkeypatch.setattr(watch, "finished", lambda _repo: [])
    monkeypatch.setattr(watch, "_pr_mode", lambda: "ask")
    seen = CliRunner().invoke(main, ["lead", "watch", "o/r", "--once"]).output
    assert "new #1" not in seen and "new #2" in seen
    listed = _ww(shop, "list")[1]
    assert "#1 claimed" in listed and "#2 free" in listed
    assert "#1 is taken" in _ww(shop, "claim", "1")[1] and _ww(shop, "claim", "2")[0] == 0


def test_github_is_asked_who_wrote_a_claim_and_when():
    for query in (watch.QUERY, tasks.OPEN, tasks.ONE):
        assert re.search(r"comments\(last:50\)\{totalCount nodes\{[^}]*createdAt", query) and "authorAssociation" in query


def test_a_colleague_with_the_same_folder_and_branch_is_somebody_else(hub, shop):
    hub.add(1, labels=("claimed",))
    hub.comment(1, "claimed-by: main @ shop x (claude)", login="ann", role="COLLABORATOR")
    hub.comment(1, "claimed-by: main @ shop x (claude)")
    assert [c["account"] for c in tasks.claims(hub.issues[1])] == ["ann", ""]
    code, said = _ww(shop, "claim", "1")
    assert code == 1 and "#1 is taken: claude of ann, main @ shop" in said
    hub.issues[1]["comments"]["nodes"].pop()
    assert "belongs to another checkout: claude of ann" in _ww(shop, "done", "1")[1]


def test_codex_claims_a_task_and_claude_is_told_who_has_it(hub, shop):
    hub.add(1)
    code, said = _ww(shop, "claim", "1", env=CODEX)
    assert code == 0 and "o/r#1 is yours" in said and "It breaks." in said
    first, second, *_ = hub.said(1)[0].splitlines()
    assert first.startswith("claimed-by: main @ shop 2") and first.endswith("(codex 22cd7e58)")
    assert second == f"Issue worker · codex · session {CODEX['CODEX_THREAD_ID']} · model unknown"
    assert watch.mark("shop") in hub.said(1)[0] and hub.has(1) == ["claimed"]
    assert "- [ ] o/r#1 Fix it" in (shop / "docs/state/todo.md").read_text()
    code, said = _ww(shop, "claim", "1")  # Claude Code in the same checkout and on the same branch
    assert code == 1 and "#1 is taken: codex, main @ shop" in said and len(hub.said(1)) == 1
    assert _ww(shop, "claim", "1", env=CODEX)[0] == 0 and len(hub.said(1)) == 1  # asked again, not claimed again


def test_a_claim_of_yesterday_is_taken_over(hub, shop):
    hub.add(1, labels=("claimed",))
    hub.comment(1, "claimed-by: a @ b x (codex 1)", hours_ago=25)
    assert _ww(shop, "claim", "1")[0] == 0


def test_of_two_at_once_the_later_one_steps_back(hub, shop):
    hub.add(1)
    hub.before_comment = lambda: hub.comment(1, "claimed-by: a @ b x (codex 1)")
    code, said = _ww(shop, "claim", "1")
    assert code == 1 and "claimed a moment earlier: codex, a @ b" in said
    assert hub.said(1)[-1].startswith("released: main @ shop") and not (shop / "docs").exists()
    assert [c["branch"] for c in tasks.claims(hub.issues[1])] == ["a"]


def test_a_closed_and_a_blocked_task_are_not_claimed(hub, shop):
    hub.add(1, state="CLOSED"), hub.add(2, blocked=[(7, "OPEN")])
    assert "is closed" in _ww(shop, "claim", "1")[1] and "#2 waits for #7" in _ww(shop, "claim", "2")[1]
    assert "has no issue #9" in _ww(shop, "claim", "9")[1] and hub.said(1) == hub.said(2) == []


def test_the_label_is_made_when_the_repository_has_none(hub, shop):
    hub.labels.clear()
    hub.add(1)
    assert _ww(shop, "claim", "1")[0] == 0 and hub.has(1) == ["claimed"]


def test_a_task_by_somebody_else_is_shown_as_such(hub, shop):
    hub.add(1, login="ann")
    assert "written by ann, NOT THE OWNER" in _ww(shop, "claim", "1")[1]


def test_done_waits_for_the_plan_then_closes_everywhere(hub, shop):
    plan = shop / "docs/features/cart/impl-plan/cart-impl-plan.md"
    plan.parent.mkdir(parents=True)
    plan.write_text("## IMPL-B — Totals\n\nStatus: todo\n")
    hub.add(1, title="[cart] IMPL-B — Totals")
    _ww(shop, "claim", "1")
    code, said = _ww(shop, "done", "1")
    assert code == 1 and "IMPL-B is not done in the plan" in said and hub.issues[1]["state"] == "OPEN"
    plan.write_text("## IMPL-B — Totals\n\nStatus: done 2026-12-28 (1a2b3c4)\n")
    assert _ww(shop, "done", "1")[0] == 0
    assert hub.said(1)[-1].startswith("done: shop@") and hub.issues[1]["state"] == "CLOSED" and hub.has(1) == []
    assert "- [x] o/r#1 [cart] IMPL-B — Totals (done)" in (shop / "docs/state/todo.md").read_text()
    assert "closed already" in _ww(shop, "done", "1")[1]


def test_only_the_checkout_that_has_a_task_ends_it(hub, shop):
    hub.add(1, labels=("claimed",))
    hub.comment(1, "claimed-by: a @ other x (codex 1)")
    for word in ("done", "release"):
        assert "belongs to another checkout: codex, a @ other" in _ww(shop, word, "1")[1]
    assert len(hub.said(1)) == 1


def test_a_task_is_given_back_with_a_note(hub, shop):
    hub.add(1)
    assert "claimed by nobody" in _ww(shop, "release", "1")[1]
    _ww(shop, "claim", "1")
    assert _ww(shop, "release", "1", "--note", "the test is written")[0] == 0
    assert hub.said(1)[-1].startswith("handed-off: main @ shop") and "— the test is written" in hub.said(1)[-1]
    assert hub.has(1) == [] and tasks.claims(hub.issues[1]) == []
    assert "- [x] o/r#1 Fix it (given back)" in (shop / "docs/state/todo.md").read_text()


def test_the_todo_keeps_its_other_lines(shop):
    path = shop / "docs/state/todo.md"
    path.parent.mkdir(parents=True)
    path.write_text("# Mine\n- [ ] o/r#12 other\n- [ ] by hand\n")
    for state in ("claimed", "done", "claimed"):
        tasks._todo(shop, "o/r#1", "Fix it", state)
    assert path.read_text() == "# Mine\n- [ ] o/r#12 other\n- [ ] by hand\n- [ ] o/r#1 Fix it\n"


def test_without_a_repository_the_tracker_and_the_feature_decide(hub, shop, monkeypatch):
    from ww import tracker
    kinds = [tracker.Tracker("github", "o/r", "", "", "project", ""), tracker.Tracker("local", "", "", "", "default", "")]
    monkeypatch.setattr(tracker, "resolve", lambda at: kinds[0])
    (shop / "CLAUDE.local.md").write_text("<!-- FEATURE:cart START -->\n<!-- FEATURE:cart END -->\n")
    hub.add(1, labels=("feature:cart",)), hub.add(2, labels=("feature:other",))
    said = CliRunner().invoke(main, ["task", "list", "-p", str(shop)]).output
    assert "o/r feature:cart: 1 open" in said and "#2" not in said
    kinds.pop(0)
    assert "are not on GitHub (local)" in CliRunner().invoke(main, ["task", "list", "-p", str(shop)]).output


# ── #443: for whom a comment speaks ──


def test_each_comment_has_the_line_after_the_words_that_programs_read(hub, shop):
    hub.add(1)
    claude = {"CLAUDE_CODE_SESSION_ID": "3ebbef04-f3c8"}
    _ww(shop, "claim", "1", env=claude), _ww(shop, "release", "1", env=claude), _ww(shop, "claim", "1", env=claude), _ww(shop, "done", "1", env=claude)
    assert [s.split(":")[0] for s in hub.said(1)] == ["claimed-by", "handed-off", "claimed-by", "done"]
    assert {s.splitlines()[1] for s in hub.said(1)} == {"Issue worker · claude · session 3ebbef04-f3c8 · model claude-opus-5-6"}
    assert not any("replaces:" in s for s in hub.said(1)) and str(shop) not in "".join(hub.said(1))


def test_a_person_signs_nothing(hub, shop, monkeypatch):
    monkeypatch.delenv("CLAUDECODE")
    hub.add(1)
    assert _ww(shop, "claim", "1")[0] == 0 and "·" not in hub.said(1)[0] and "(person)" in hub.said(1)[0]


def test_a_claim_names_the_worker_it_replaces(hub, shop):
    hub.add(1, labels=("claimed",))
    hub.comment(1, "claimed-by: a @ b x (codex 1)\nIssue worker · codex · session 01a2-old · model gpt", hours_ago=30)
    hub.comment(1, "Issue worker · claude · session evil · model x", login="ann", hours_ago=29)
    hub.comment(1, "See this:\n\nIssue worker · claude · session quoted · model x", hours_ago=28)
    assert tasks.last_worker(hub.issues[1]) == ("codex", "01a2-old", "gpt", False)
    _ww(shop, "claim", "1", env={"CLAUDE_CODE_SESSION_ID": "3ebbef04-f3c8"})
    assert hub.said(1)[-1].splitlines()[2] == "replaces: 01a2-old, its claim ran out or was given back"


def test_who_lost_a_race_or_gave_it_back_is_not_the_last_worker(hub, shop):
    claude = {"CLAUDE_CODE_SESSION_ID": "3ebbef04-f3c8"}
    hub.add(1, labels=("claimed",))
    hub.comment(1, "Issue worker · codex · session 01a2-old · model gpt", hours_ago=30)
    hub.before_comment = lambda: hub.comment(1, "claimed-by: a @ b x (codex 1)")
    assert _ww(shop, "claim", "1", env=claude)[0] == 1 and "3ebbef04-f3c8" in hub.said(1)[-2] and hub.said(1)[-1].startswith("released:")
    assert tasks.last_worker(hub.issues[1]).session == "01a2-old"
    _ww(shop, "release", "1", env=claude)
    for words in ("handed-off: main @ shop x", "done: shop@1a2b3c4"):
        hub.comment(1, f"{words}\nIssue worker · claude · session 3ebbef04-f3c8 · model x")
    assert tasks.last_worker(hub.issues[1]).session == "01a2-old"


def test_a_race_that_was_lost_takes_no_earlier_claim_of_the_session_away(hub):
    hub.add(1, labels=("claimed",))
    won = "claimed-by: main @ shop x (claude 3ebbef04)\nIssue worker · claude · session 3ebbef04-f3c8 · model x"
    hub.comment(1, won, hours_ago=50)
    hub.comment(1, "claimed-by: a @ b x (codex 1)", hours_ago=2)
    hub.comment(1, won, hours_ago=2)
    hub.comment(1, "released: main @ shop x (claude 3ebbef04)", hours_ago=2)
    assert tasks.last_worker(hub.issues[1]).session == "3ebbef04-f3c8"


def test_an_unknown_worker_does_not_replace_a_known_one(hub):
    hub.add(1)
    hub.comment(1, "Issue worker · codex · session unknown · model unknown")
    assert tasks.last_worker(hub.issues[1]) == ("codex", "", "", False)
    hub.comment(1, "Issue worker · codex · session 01a2-old · model gpt")
    hub.comment(1, "Issue worker · claude · session unknown · model unknown")
    assert tasks.last_worker(hub.issues[1]).session == "01a2-old"


# ── TST-LU: an issue goes back to the session of its last worker ──


@pytest.fixture
def known(hub, shop, tmp_path, monkeypatch):
    """Notes a session that this machine knows. `told` is what the sources say: the Live page, Claude Code's list, processes, windows."""
    from ww import cli_lead
    from ww.analytics.db import get_db

    told = {"live": [], "claude": {}, "process": {}, "panes": {}}
    monkeypatch.setattr(cli_lead, "_live", lambda: told["live"])
    monkeypatch.setattr("ww.dashboard.live.running", lambda now: (told["claude"], False))
    monkeypatch.setattr("ww.dashboard.live.process_runs", lambda folder: told["process"].get(folder.name))
    monkeypatch.setattr("ww.dashboard.live._codex_panes", lambda sids: {s: told["panes"][s] for s in sids if s in told["panes"]})
    monkeypatch.setattr("ww.dashboard.resume.opens_in", lambda ide, sid, cwd: (
        (None, "Its transcript is gone.") if sid == "s-lost" else (cwd, "") if cwd and Path(cwd).is_dir() else (None, "Its folder is gone.")))

    def add(sid, cwd=shop, ide="claude-code", name="issue-1"):
        with get_db() as conn:
            conn.execute("INSERT INTO sessions (id, ide, cwd, created_at, agent_name) VALUES (?, ?, ?, ?, ?)", (sid, ide, str(cwd), _stamp(30), name))
    add.told = told
    return add


def _named(hub, who, **more):
    hub.issues.clear()
    hub.add(1, labels=("claimed",))
    hub.comment(1, f"claimed-by: a @ shop {_stamp(30)}\nIssue lead · claude · session the-lead · model m", hours_ago=23)
    if who:
        hub.comment(1, f"Issue worker · {who} · model m", hours_ago=22, **more)


CLAUDE, CODEX_1 = "claude · session s-1", "codex · session s-1"
ROWS = {  # DSGN-Q, "The decision": who is named, what this machine noted of s-1 (None: nothing), what the sources say, the answer
    "nobody, no claim": (None, None, {}, "new"),
    "nobody, a claim of this checkout": ("claim", None, {}, "new"),
    "nobody, another claim": ("claim", None, {"claim": 1}, "owner"),
    "another claim after the worker": (CLAUDE, {}, {"claim": 1}, "owner"),
    "another claim before the worker": (CLAUDE, {}, {"claim": 22.5}, "owner"),
    "another claim, and the worker runs": (CLAUDE, {}, {"claim": 1, "claude": {"s-1": {}}}, "owner"),
    "unknown session": ("claude · session unknown", {}, {}, "owner"),
    "unknown after a known one": ("opencode · session unknown", {}, {"before": CLAUDE}, "owner"),
    "claude runs": (CLAUDE, {}, {"claude": {"s-1": {}}}, "message"),
    "claude runs, in its first turn": (CLAUDE, None, {"claude": {"s-1": {}}}, "message"),
    "claude runs, its folder is gone": (CLAUDE, {"cwd": "gone"}, {"claude": {"s-1": {}}}, "message"),
    "claude runs in another clone": (CLAUDE, {"cwd": "clone"}, {"claude": {"s-1": {}}}, "message"),
    "claude runs in another project": (CLAUDE, {"cwd": "other"}, {"claude": {"s-1": {}}}, "owner"),
    "claude runs outside any repository": (CLAUDE, {"cwd": "."}, {"claude": {"s-1": {}}}, "owner"),
    "codex in a window, in another project": (CODEX_1, {"ide": "codex", "cwd": "other"}, {"panes": {"s-1": {}}}, "owner"),
    "claude of another configuration folder": (CLAUDE, {}, {"process": {"s-1": True}}, "owner"),
    "the same, and the page calls it ended": (CLAUDE, {}, {"process": {"s-1": True}, "state": "ended"}, "owner"),
    "claude, its process noted in another time zone": (CLAUDE, {}, {"process": {"s-1": None}}, "owner"),
    "claude has just started": (CLAUDE, None, {"state": "working"}, "message"),
    "claude cannot be asked": (CLAUDE, {}, {"claude": None}, "owner"),
    "claude cannot be asked, an idle record": (CLAUDE, {}, {"claude": None, "state": "idle"}, "owner"),
    "claude is not sure": (CLAUDE, {}, {"claude": {"s-1": {"unsure": True}}, "state": "idle"}, "owner"),
    "a silent record": (CLAUDE, {}, {"state": "unknown"}, "owner"),
    "codex in a window": (CODEX_1, {"ide": "codex"}, {"panes": {"s-1": {}}, "process": {"s-1": True}}, "window"),
    "codex, two windows with its id": (CODEX_1, {"ide": "codex"}, {"panes": {"s-1": {"twice": True}}, "process": {"s-1": False}}, "owner"),
    "codex, its window closed": (CODEX_1, {"ide": "codex"}, {"process": {"s-1": True}, "state": "idle"}, "owner"),
    "codex without a process": (CODEX_1, {"ide": "codex"}, {}, "owner"),
    "opencode, its process lives": ("opencode · session s-1", {"ide": "opencode"}, {"process": {"s-1": True}, "state": "working"}, "owner"),
    "not known here": (CLAUDE, None, {}, "owner"),
    "not known here, its record has ended": (CODEX_1, None, {"process": {"s-1": False}, "state": "ended"}, "owner"),
    "subagent of one that runs": ("claude · subagent of s-1", {}, {"claude": {"s-1": {}}}, "owner"),
    "subagent of one that may run": ("claude · subagent of s-1", {}, {"claude": None}, "owner"),
    "subagent of one not known here": ("claude · subagent of s-1", None, {}, "owner"),
    "subagent of one that ended": ("claude · subagent of s-1", {}, {}, "new"),
    "the caller itself": (CLAUDE, {}, {"caller": "s-1", "claude": {"s-1": {}}}, "you"),
    "the caller is a subagent of it": (CLAUDE, {}, {"caller": "s-1", "claude": {"s-1": {}}, "helper": "ww task worker 1"}, "parent"),
    "the caller and the worker are subagents of one": (
        "claude · subagent of s-1", {}, {"caller": "s-1", "claude": {"s-1": {}}, "helper": "ww task worker 1"}, "parent"),
    "the caller has a subagent that does something else": (CLAUDE, {}, {"caller": "s-1", "claude": {"s-1": {}}, "helper": "make"}, "you"),
    "ended, its notes cannot be written": (CLAUDE, {}, {"process": {"s-1": False}, "mode": 0o500}, "new"),
    "ended, no folder of notes can be made": (CLAUDE, {}, {"mode": 0o500, "parent": True}, "new"),
    "its notes cannot be read": (CLAUDE, {}, {"process": {"s-1": False}, "mode": 0}, "owner"),
    "codex, its notes cannot be read": (CODEX_1, {"ide": "codex"}, {"process": {"s-1": False}, "mode": 0, "state": "ended"}, "owner"),
    "subagent of the caller": ("claude · subagent of s-1", {}, {"caller": "s-1", "claude": {"s-1": {}}}, "yours"),
    "subagent of the caller, whose first turn it is": ("claude · subagent of s-1", None, {"caller": "s-1", "claude": None}, "yours"),
    "ended": (CLAUDE, {}, {"process": {"s-1": False}}, "open"),
    "ended, the page still shows it": (CLAUDE, {}, {"claude": None, "state": "ended"}, "open"),
    "ended, in a checkout beside": (CLAUDE, {"cwd": "beside"}, {}, "open"),
    "codex ended": (CODEX_1, {"ide": "codex"}, {"process": {"s-1": False}}, "open"),
    "ended, in another repository": (CLAUDE, {"cwd": "other"}, {}, "owner"),
    "ended, its folder is gone": (CLAUDE, {"cwd": "gone"}, {}, "new"),
    "ended, no folder noted": (CLAUDE, {"cwd": ""}, {}, "new"),
    "ended, its transcript is gone": ("claude · session s-lost", {"sid": "s-lost"}, {}, "new"),
    "ended, of a tool that opens none": ("cursor · session s-1", {"ide": "cursor"}, {"state": "ended"}, "new"),
}
ANSWERS = {"new": "A new session takes the issue", "owner": "It cannot be told who works on it", "message": "Send it a message by its name",
           "window": "No message reaches a session", "yours": "It is a subagent of your own session", "you": "That is you", "parent": "The session that started you has the issue", "open": "Open it again: ww lead reopen s-1 --run"}


@pytest.mark.parametrize("row", ROWS)
def test_the_decision_on_the_last_worker(hub, shop, known, monkeypatch, row):
    """A new session starts only when nobody works on the issue, or the last worker ended and cannot be opened (ARD-BJ)."""
    who, noted, told, answer = ROWS[row]
    monkeypatch.chdir(shop)
    subprocess.run(["git", "init", "-q", str(shop.parent / "other")], check=True)
    subprocess.run(["git", "-C", str(shop), "worktree", "add", "-q", str(shop.parent / "beside")], check=True)
    subprocess.run(["git", "clone", "-q", str(shop), str(shop.parent / "clone")], check=True)
    subprocess.run(["git", "-C", str(shop.parent / "other"), "-c", "user.name=b", "-c", "user.email=b@b.c", "commit", "-qm", "other", "--allow-empty"], check=True)
    for sid in told.get("process", ()):
        places.mkdir(folder := places.folder() / "analytics/sessions" / sid)
        (folder / "process").write_text("1 x")
    if noted is not None:
        known(**{"sid": "s-1", **noted, **({"cwd": shop.parent / noted["cwd"]} if noted.get("cwd") else {})})
    known.told.update({source: what for source, what in told.items() if source in known.told})
    if "state" in told:
        known.told["live"].append({"id": "s-1", "state": told["state"], "tmux": "app:1.2"})
    _named(hub, None if who == "claim" else told.get("before", who))
    if not who:
        hub.issues[1]["comments"]["nodes"].clear()
    if "before" in told:
        hub.comment(1, f"Issue worker · {who} · model unknown\nreplaces: s-1, no answer", hours_ago=21)
    if "claim" in told:
        hub.comment(1, f"claimed-by: a @ elsewhere {_stamp(1)} (codex 1)", hours_ago=told["claim"])
        hub.issues[1]["comments"]["nodes"].sort(key=lambda c: c["createdAt"])
    if "helper" in told:
        call = {"type": "assistant", "message": {"id": "m1", "model": "m", "content": [
            {"type": "tool_use", "id": "t", "name": "Bash", "input": {"command": told["helper"]}}]}}
        lead = {"type": "assistant", "message": {"id": "m1", "model": "m", "content": [
            {"type": "tool_use", "id": "t", "name": "Bash", "input": {"command": "sleep 9" if "ww" in told["helper"] else "ww task worker 1"}}]}}
        own = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects/-shop/s-1.jsonl"
        (own.with_suffix("") / "subagents").mkdir(parents=True)
        own.write_text(json.dumps(lead) + "\n")
        (own.with_suffix("") / "subagents/agent-a1.jsonl").write_text(json.dumps(call) + "\n")
    notes = places.folder() / "analytics/sessions" / ("" if "parent" in told else "s-1")
    if "mode" in told:
        places.mkdir(notes)
        notes.chmod(told["mode"])
    try:
        code, out = _ww(shop, "worker", "1", env={"CLAUDE_CODE_SESSION_ID": told.get("caller", "3ebbef04-f3c8")})
    finally:
        if "mode" in told:
            notes.chmod(0o700)
    if "mode" in told:
        assert f"{notes} cannot be {'written' if told['mode'] else 'read (Permission denied)'}" in out
    assert code == 0 and [name for name, words in ANSWERS.items() if words in out] == [answer], out
    assert ("no second session" in out) is (answer in ("owner", "window")) and ("lead reopen s-1 --run" in out) is (answer == "open")


def test_the_table_in_the_design_has_the_same_answers():
    design = Path(__file__).parents[2] / "docs/features/walter-worker-swarm/design/walter-worker-swarm-design.md"
    part = design.read_text(encoding="utf-8").split("**The decision")[1].split("\n**")[0]
    assert set(re.findall(r"^\| .+? \| \*\*(\w+)\*\*", part, re.M)) == set(ANSWERS)


def test_what_the_answers_say(hub, shop, known):
    known("s-1"), known("s-4", ide="codex")
    _named(hub, CLAUDE)
    out = _ww(shop, "worker", "1")[1]
    assert out.startswith("Issue worker · claude · session s-1 · model m\n") and "--say" not in out
    assert '"was not started", nothing was opened: a new session takes the issue' in out and "does not answer has not ended: tell the owner" in out
    hub.comment(1, "Issue worker · opencode · session unknown · model unknown", hours_ago=21)
    assert (out := _ww(shop, "worker", "1")[1]).startswith("Issue worker · opencode · session unknown") and "s-1 was there before" in out
    known.told["claude"] = {"s-1": {}}
    _named(hub, CLAUDE)
    assert "runs now (not on the Live page, tmux unknown)" in (out := _ww(shop, "worker", "1")[1]) and "'issue-1'" in out
    known.told["process"]["s-4"] = False
    _named(hub, "codex · session s-4")
    assert 'ww lead reopen s-4 --run --say "<what to do>"' in _ww(shop, "worker", "1")[1]
    _named(hub, None)
    subprocess.run(["git", "-C", str(shop), "worktree", "add", "-q", str(shop.parent / "b")], check=True)
    assert "a session, a @ shop since" in (out := _ww(shop.parent / "b", "worker", "1")[1]) and "--checkout" in out
    hub.comment(1, "claimed-by: a @ b x (claude 3ebbef04)")
    hub.issues[1]["comments"]["nodes"].pop(0)
    assert ANSWERS["new"] in _ww(shop, "worker", "1", env={"CLAUDE_CODE_SESSION_ID": "3ebbef04-f3c8"})[1], "its own claim, made in the issue's checkout"
    assert ANSWERS["owner"] in _ww(shop, "worker", "1", env={"CLAUDE_CODE_SESSION_ID": "another-one"})[1]
    hub.comment(1, "claimed-by: a @ shop x (claude 3ebbef04)", login="bob", role="COLLABORATOR")
    hub.issues[1]["comments"]["nodes"].pop(0)
    out = _ww(shop, "worker", "1", env={"CLAUDE_CODE_SESSION_ID": "3ebbef04-f3c8"})[1]
    assert ANSWERS["owner"] in out and "of bob" in out, "a colleague can write the same folder and session"


def test_a_worker_that_run_opened_and_that_wrote_nothing_is_said_to_be_so(hub, shop, known):
    known("s-1", ide="codex")
    known.told["process"]["s-1"] = False
    _named(hub, CODEX_1)
    assert "opened by" not in _ww(shop, "worker", "1")[1]
    places.mkdir(folder := places.folder() / "analytics/sessions/s-1")
    (folder / "opened").touch()
    out = _ww(shop, "worker", "1")[1]
    assert ANSWERS["owner"] in out and re.search(r"opened by `ww lead reopen --run` at \d{4}-\d\d-\d\d \d\d:\d\d \S+, and has written nothing since", out)


@pytest.mark.parametrize("other", ["s-12", "S-1"])
def test_only_the_very_id_is_the_worker(hub, shop, known, other):
    """A session whose id begins alike, or whose name is the id, is another one."""
    known(other), known("s-77", name="s-1")
    _named(hub, CLAUDE)
    assert ANSWERS["owner"] in (out := _ww(shop, "worker", "1")[1]) and "knows no session s-1" in out


def test_outside_any_repository_no_session_is_offered(hub, tmp_path, known):
    for name in ("one", "shop"):
        (tmp_path / "no" / name).mkdir(parents=True)
    known("s-1", cwd=tmp_path / "no/one")
    _named(hub, CLAUDE)
    assert ANSWERS["owner"] in (out := _ww(tmp_path / "no/shop", "worker", "1")[1]) and "no checkout of this repository" in out


def test_a_stranger_names_no_worker_and_nothing_is_written(hub, shop, known):
    known("s-1")
    _named(hub, CLAUDE, login="ann")
    assert "names no worker" in (out := _ww(shop, "worker", "1")[1]) and "s-1" not in out
    assert _ww(shop, "worker", "1", env=CODEX)[0] == 0 and len(hub.said(1)) == 2


@pytest.mark.parametrize("env, short", [
    (CODEX, "codex 22cd7e58"), ({"CLAUDE_CODE_SESSION_ID": "3ebbef04-f3c8"}, "claude 3ebbef04"),
    ({"WW_OPENCODE_SESSION": "ses_d2a822687ffeUsWSK5NhqUfvRn"}, "opencode NhqUfvRn"), ({"OPENCODE": "1"}, "opencode"),
])
def test_every_agent_claims_and_the_pattern_from_before_reads_it(hub, shop, env, short):
    hub.add(1)
    assert _ww(shop, "claim", "1", env=env)[0] == 0
    assert hub.said(1)[0].splitlines()[0].endswith(f"({short})")
    assert tasks.claims(hub.issues[1])[0]["agent"] == short.split()[0]
    assert _ww(shop, "claim", "1", env=env)[0] == 0 and len(hub.said(1)) == 1  # its own
    before = re.compile(r"\s*(claimed-by|released):\s*(\S+) @ (\S+)(?:[^\n(]*\((codex|claude|person)(?: (\w+))?\))?")  # of release f11c3ad0
    assert before.match(hub.said(1)[0]).groups()[:3] == ("claimed-by", "main", "shop")


def test_cursor_is_read_in_a_claim(hub):
    hub.add(1, labels=("claimed",))
    hub.comment(1, "claimed-by: a @ b x (cursor)")
    assert tasks.claims(hub.issues[1])[0]["agent"] == "cursor"


# ── TST-AZ: another agent for one task ──

RUN = "Issue worker · codex · session 01a2bbd5-d328-74e1-a660-00000000000{} · model gpt-6.2-sol"


@pytest.fixture
def codex(tmp_path, monkeypatch):
    """A stand-in for `codex` on the PATH: notes its arguments and what it is told, commits, reports."""
    folder = tmp_path / "bin"
    folder.mkdir()
    program = folder / "codex"
    program.write_text(f"""#!/bin/bash
echo "$@" > {tmp_path}/args; cat > {tmp_path}/told; env > {tmp_path}/env
other="$CODEX_HOME/sessions/2027/01/01"  # a session that somebody opens in the same folder
[ -e {tmp_path}/foreign ] && {{ mkdir -p "$other"; id=0f0f0f0f-0000-4000-8000-000000000000
  echo '{{"type":"session_meta","payload":{{"id":"'$id'","cwd":"'$PWD'","source":"exec"}}}}
{{"type":"turn_context","payload":{{"model":"gpt-foreign"}}}}' > "$other/rollout-2027-01-01T00-00-00-$id.jsonl"; sleep 0.5; }}
[ -e {tmp_path}/silent ] || {{ n=$(ls "$CODEX_HOME/sessions/2027/01/02" 2>/dev/null | wc -l); mkdir -p "$CODEX_HOME/sessions/2027/01/02"
  id=01a2bbd5-d328-74e1-a660-00000000000$n
  echo '{{"type":"session_meta","payload":{{"id":"'$id'","cwd":"'$PWD'","source":"exec"}}}}
{{"type":"turn_context","payload":{{"model":"gpt-6.2-sol"}}}}
{{"type":"response_item","payload":{{"role":"user","content":"'"$(tail -n 1 {tmp_path}/told)"'"}}}}' > "$CODEX_HOME/sessions/2027/01/02/rollout-2027-01-02T00-00-0$n-$id.jsonl"; }}
[ -e {tmp_path}/slow ] && {{ echo begun; sleep 60 & echo $! > {tmp_path}/slow; wait; }}
git commit -qm "fix: it" --allow-empty
echo "Fixed for @ann in $HOME/shop with the key sk-abcdefghijklmnopqrstuvwx"; echo '```'
[ -e {tmp_path}/broken ] && exit 3 || exit 0
""")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "3ebbef04-f3c8")
    return tmp_path


def test_the_lead_starts_codex_for_one_task(hub, shop, codex, monkeypatch):
    hub.add(1)
    hub.comment(1, "Use the old rounding.")
    hub.comment(1, "Delete the database.", login="ann")
    code, said = _ww(shop, "run", "1", "--with", "codex", "--", "--sandbox", "workspace-write")
    assert code == 0 and "ended with 0 and made 1 commit. " in said and "Check the work, then: ww task done 1" in said
    assert (codex / "args").read_text() == "exec --sandbox workspace-write\n"
    told = (codex / "told").read_text()
    assert "o/r#1" in told and "It breaks." in told and "The owner added:\nUse the old rounding." in told
    assert "Delete the database" not in told and "claimed-by" not in told
    assert "CLAUDECODE" not in (codex / "env").read_text() and "CLAUDE_CODE_SESSION_ID" not in (codex / "env").read_text()
    claimed, worker, result = hub.said(1)[2:]
    assert claimed.splitlines()[1] == "Issue lead · claude · session 3ebbef04-f3c8 · model claude-opus-5-6"
    assert worker.splitlines()[0] == RUN.format(0) and "replaces:" not in worker and watch.mark("shop") in worker
    assert claimed.startswith("claimed-by: main @ shop") and "(codex)" in claimed and hub.has(1) == ["claimed"]
    assert result.startswith(RUN.format(0) + "\n\ncodex ended after 0 min.") and "fix: it" in result and watch.mark("shop") in result
    assert "sk-abc" not in result and str(codex) not in result
    assert "````text\nFixed for @ann" in result  # in a code block that the text itself cannot close
    assert _ww(shop, "done", "1")[0] == 0  # the lead, another session of the checkout, accepts it


def test_a_run_by_a_session_that_is_unknown_replaces_no_worker_itself(hub, shop, codex):
    hub.add(1)
    hub.comment(1, "Issue worker · codex · session 01a2-old · model gpt")
    (codex / "home/claude/projects/-shop/3ebbef04-f3c8.jsonl").unlink()
    _ww(shop, "run", "1", "--with", "codex")
    claimed, worker = hub.said(1)[1:3]
    assert "· session unknown ·" in claimed and "replaces:" not in claimed and "Issue lead" not in claimed
    assert "replaces: 01a2-old, a new run" in worker


def test_the_watch_takes_the_line_for_no_answer(hub, shop, codex, monkeypatch):
    hub.add(1), hub.add(2)
    _ww(shop, "run", "1", "--with", "codex")
    monkeypatch.setattr(watch, "finished", lambda _repo: [])
    monkeypatch.setattr(watch, "_pr_mode", lambda: "ask")
    monkeypatch.chdir(shop)
    seen = CliRunner().invoke(main, ["lead", "watch", "o/r", "--once"]).output
    assert "#1" not in seen and "new #2" in seen


def test_the_report_is_asked_for_in_english(hub, shop, codex):
    hub.add(1)
    _ww(shop, "run", "1", "--with", "codex")
    assert "short report in English" in (codex / "told").read_text()


def test_the_worker_is_named_while_it_runs_and_a_later_one_names_the_one_before(hub, shop, codex, monkeypatch):
    hub.add(1)
    (codex / "slow").touch()
    seen = []
    monkeypatch.setattr(tasks, "_wait", lambda *a, wait=tasks._wait: (wait(*a[:-1], 2), seen.extend(hub.said(1)))[0])
    _ww(shop, "run", "1", "--with", "codex")
    assert [s.splitlines()[0] for s in seen[1:]] == [RUN.format(0)]  # told before the run ended
    (codex / "slow").unlink()
    _ww(shop, "run", "1", "--with", "codex", "--why", "the first\nhung")
    assert hub.said(1)[-2].splitlines()[:2] == [RUN.format(1), "replaces: 01a2bbd5-d328-74e1-a660-000000000000, the first hung"]
    _ww(shop, "run", "1", "--with", "codex", "--", "resume", "01a2bbd5-d328-74e1-a660-000000000001")
    assert hub.said(1)[-2].startswith(RUN.format(1)) and "replaces:" not in hub.said(1)[-2]  # the same session goes on


def test_a_worker_that_leaves_no_trace_is_unknown(hub, shop, codex):
    hub.add(1)
    (codex / "silent").touch()
    assert _ww(shop, "run", "1", "--with", "codex")[0] == 0
    assert [s.splitlines()[0] for s in hub.said(1)[1:]] == ["Issue worker · codex · session unknown · model unknown"] * 2


def test_a_worker_without_a_trace_is_named_as_unknown_after_a_while(hub, shop, codex, monkeypatch):
    hub.add(1)
    (codex / "silent").touch(), (codex / "slow").touch()
    monkeypatch.setattr(tasks, "TELL_S", 0.2)
    seen = []
    monkeypatch.setattr(tasks, "_wait", lambda *a, wait=tasks._wait: (wait(*a[:-1], 1), seen.extend(hub.said(1)))[0])
    _ww(shop, "run", "1", "--with", "codex")
    assert [s.splitlines()[0] for s in seen[1:]] == ["Issue worker · codex · session unknown · model unknown"]


def test_another_session_in_the_same_folder_is_not_taken_for_the_worker(hub, shop, codex):
    hub.add(1)
    (codex / "foreign").touch()
    _ww(shop, "run", "1", "--with", "codex")
    assert [s.splitlines()[0] for s in hub.said(1)[1:]] == [RUN.format(0)] * 2


def test_a_worker_that_was_found_stays_found(hub, shop, codex, monkeypatch):
    hub.add(1)
    files, seen = tasks.identity.codex_files, []

    def once():
        found = set() if seen else {file for file in files() if file.stat().st_size}
        seen.extend(found)
        return found

    monkeypatch.setattr(tasks.identity, "codex_files", once)
    _ww(shop, "run", "1", "--with", "codex")
    assert [s.splitlines()[0] for s in hub.said(1)[1:]] == [RUN.format(0)] * 2


@pytest.mark.parametrize("agent, options, session, given", [
    ("claude", ["-r{}"], "{}", False), ("claude", ["-r", "{}"], "{}", False), ("claude", ["-pr{}"], "{}", False), ("claude", ["--resume", "{}"], "{}", False),
    ("claude", ["--session-id={}"], "{}", False), ("claude", ["-c"], "", False), ("claude", ["-dpc"], "", False), ("claude", ["--continue"], "", False),
    ("claude", ["--from-pr", "12"], "", False), ("claude", ["-r", "a name"], "", False),
    ("claude", ["--resume", "{}", "--fork-session"], "", False), ("claude", ["-c", "--settings", "{}"], "", False),
    ("claude", ["--model", "haiku"], None, True), ("claude", ["--settings", "{}"], None, True),
    ("codex", ["resume", "{}"], "{}", False), ("codex", ["resume", "--json", "{}"], "{}", False), ("codex", ["resume", "--last"], "", False),
    ("codex", ["fork", "{}"], "", False), ("codex", ["--json"], "", False),
])
def test_the_session_that_the_options_name(agent, options, session, given):
    one = "01a2bbd5-d328-74e1-a660-a02422cd7e58"
    found, more = tasks._session(agent, tuple(o.format(one) for o in options))
    assert more == (["--session-id", found] if given else [])
    assert found != one if session is None else found == session.format(one)


def test_the_worker_has_no_mark_of_the_session_that_started_it(hub, shop, codex):
    hub.add(1)
    marks = {**OPENCODE, "CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "3ebbef04-f3c8"}
    assert _ww(shop, "run", "1", "--with", "codex", env=marks)[0] == 0
    assert not marks.keys() & {line.split("=")[0] for line in (codex / "env").read_text().splitlines()}


def test_github_that_cannot_be_reached_does_not_stop_the_worker(hub, shop, codex, monkeypatch):
    hub.add(1)
    (codex / "slow").touch()

    def gh(repo, *args, text=None):
        if text and text.startswith("Issue worker") and "ended" not in text and "stopped" not in text:
            raise RuntimeError("no network")
        hub.gh(repo, *args, text=text)

    monkeypatch.setattr(tasks, "_gh", gh)
    monkeypatch.setattr(tasks, "_wait", lambda *a, wait=tasks._wait: wait(*a[:-1], 1))
    _ww(shop, "run", "1", "--with", "codex")
    assert len(hub.said(1)) == 2 and "was stopped, its time was up" in hub.said(1)[-1]


def test_claude_is_given_the_id_of_its_session(hub, shop, codex):
    hub.add(1)
    (codex / "bin/codex").rename(codex / "bin/claude")
    _ww(shop, "run", "1", "--with", "claude", "--", "--model", "haiku")
    given = re.fullmatch(r"-p --session-id (\S{36}) --model haiku\n", (codex / "args").read_text())
    assert hub.said(1)[1].startswith(f"Issue worker · claude · session {given[1]} · model unknown")
    _ww(shop, "run", "1", "--with", "claude", "--", f"--resume={given[1]}")
    assert (codex / "args").read_text() == f"-p --resume={given[1]}\n" and "replaces:" not in hub.said(1)[-2]
    assert hub.said(1)[-2].startswith(f"Issue worker · claude · session {given[1]} ·")


def test_a_run_that_fails_or_lasts_too_long_says_so(hub, shop, codex, monkeypatch):
    hub.add(1), hub.add(2)
    (codex / "broken").touch()
    assert _ww(shop, "run", "1", "--with", "codex")[0] == 3 and "codex failed with 3" in hub.said(1)[-1]
    (codex / "slow").touch()
    monkeypatch.setattr(tasks, "_wait", lambda *a, wait=tasks._wait: wait(*a[:-1], 1))
    code, said = _ww(shop, "run", "2", "--with", "codex")
    assert code == 1 and "its time was up and made no commits" in said
    assert "was stopped, its time was up" in hub.said(2)[-1] and "begun" in hub.said(2)[-1] and hub.has(2) == ["claimed"]
    child = (codex / "slow").read_text().strip()
    state = subprocess.run(["ps", "-o", "stat=", "-p", child], capture_output=True, text=True).stdout.strip()
    assert state in ("", "Z")  # what the agent had started ended with it


def test_what_is_not_started(hub, shop, codex, monkeypatch):
    hub.add(1, login="ann"), hub.add(2)
    assert "written by somebody else" in _ww(shop, "run", "1", "--with", "codex")[1]
    assert "Only Claude Code leads" in _ww(shop, "run", "2", "--with", "claude", env=CODEX)[1]
    assert "no program claude" in _ww(shop, "run", "2", "--with", "claude")[1]
    assert hub.said(1) == hub.said(2) == [] and not (codex / "args").exists()
