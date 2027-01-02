"""`ww lead watch`: which issues wait for a lead, and what is printed when (walter-worker-swarm TST-AU)."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone

import pytest
from click.testing import CliRunner

from ww import watch
from ww.cli import main

ME = "app-lead-checkout"


def _comment(body, id="c1", login="cicidi"):
    return {"id": id, "body": body, "viewerDidAuthor": login == "cicidi", "author": {"login": login},
            "authorAssociation": "OWNER" if login == "cicidi" else "NONE", "createdAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def _issue(number=7, labels=("bug",), comments=(), login="cicidi", title="It breaks"):
    return {"number": number, "title": title, "url": f"https://github.com/o/r/issues/{number}", "viewerDidAuthor": login == "cicidi",
            "author": {"login": login}, "labels": {"nodes": [{"name": n} for n in labels]},
            "comments": {"nodes": list(comments)}}


def _lines(*found, labels=()):
    return list(watch.waiting(list(found), ME, labels).values())


ASKED = _comment(f"Which browser?\n\n{watch.mark(ME)}", "q")


def test_an_issue_nobody_claimed_waits():
    assert _lines(_issue()) == ["new #7 by cicidi (owner): It breaks https://github.com/o/r/issues/7"]
    assert _lines(_issue(labels=("bug", "claimed"), comments=[_claim(lead="another")])) == []


def test_the_line_says_whether_the_owner_wrote_it():
    assert "by ann (NOT THE OWNER)" in _lines(_issue(login="ann"))[0]


def test_only_issues_with_all_labels():
    both, one = _issue(1, ("bug", "project:app")), _issue(2, ("bug",))
    assert [line[:6] for line in _lines(both, one, labels=("bug", "project:app"))] == ["new #1"]


def test_a_label_is_the_same_in_capitals_as_on_github():
    assert _lines(_issue(labels=("Bug",)), labels=("bug",)) and _lines(_issue(labels=("bug",)), labels=("BUG",))
    assert _lines(_issue(labels=("bug", "Claimed"), comments=[_claim(lead="another")])) == []


def test_an_issue_the_lead_asked_on_waits_only_when_a_person_answered():
    for labels in (("bug",), ("bug", "claimed")):
        assert _lines(_issue(labels=labels, comments=[ASKED])) == []
        said = _lines(_issue(labels=labels, comments=[ASKED, _comment("Firefox", "a", "ann")]))
        assert said == ["answer on #7 by ann (NOT THE OWNER): It breaks https://github.com/o/r/issues/7"]
        thanks = _comment(f"Thanks\n{watch.mark(ME)}", "t")
        assert _lines(_issue(labels=labels, comments=[ASKED, _comment("Firefox", "a"), thanks])) == []


@pytest.mark.parametrize("body", ["claimed-by: fix/7 @ app 2026-12-27T00:00:00Z", "handed-off: fix/7", "## Handoff\n<!-- session:1 -->",
                                  "Mine\n<!-- ww-lead:another -->"])
def test_what_a_session_wrote_is_no_answer(body):
    assert "answer" not in "".join(_lines(_issue(labels=("claimed",), comments=[ASKED, _comment(body, "x")])))


@pytest.mark.parametrize("body", ["done: it was the cache", "handed-off: anything @ x", "claimed-by: fix/7 @ app 2026-12-27T00:00:00Z",
                                  "done: r@1a2b3c4", "## Handoff\n<!-- session:1 -->", "Mine\n<!-- ww-lead:another -->", f"Mine\n{watch.mark(ME)}"])
def test_nobody_but_the_owner_can_hide_a_comment(body):
    said = _lines(_issue(labels=("claimed",), comments=[ASKED, _comment(body, "a", "ann")]))
    assert said == ["answer on #7 by ann (NOT THE OWNER): It breaks https://github.com/o/r/issues/7"]
    assert "answer" not in "".join(_lines(_issue(labels=("claimed",), comments=[ASKED, _comment(body, "a")]))), "with the owner's account sessions write so"


def test_the_leads_mark_from_another_account_is_not_the_leads():
    copied = _comment(f"Not needed\n{watch.mark(ME)}", "a", "ann")
    assert _lines(_issue(comments=[copied]))[0].startswith("new #7"), "the lead has not written here"
    assert _lines({**_issue(12, (), [_comment(watch.mark(ME), "p12", "ann"), _comment("Merge it", "b", "ann")]), "kind": "pull request "}) == []


def test_a_bots_comment_is_no_answer_and_hides_none():
    bot = _comment("Coverage is 91%", "b", "github-actions")
    bot["author"]["__typename"] = "Bot"
    assert _lines(_issue(comments=[ASKED, bot])) == []
    pull = {**_issue(12, (), [ASKED, bot]), "kind": "pull request "}
    assert _lines(pull) == []
    assert "by ann" in _lines(_issue(comments=[ASKED, _comment("Firefox", "a", "ann"), bot]))[0]


def test_github_is_asked_whether_a_bot_wrote_it():
    for query in (watch.QUERY, watch.FINISHED):
        assert query.count("author{__typename login}") == query.count("author{") > 0


def _claim(hours_ago=0, lead=ME, id="k"):
    at = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    return {**_comment(f"claimed-by: fix/7 @ app\n{watch.mark(lead)}", id), "createdAt": at.strftime("%Y-%m-%dT%H:%M:%SZ")}


def test_an_issue_given_back_waits_again():
    back = _comment(f"handed-off: fix/7 @ app\n{watch.mark(ME)}", "b")
    assert _lines(_issue(comments=[_claim(), back])) == ["new #7 by cicidi (owner): It breaks https://github.com/o/r/issues/7"]
    assert _lines(_issue(labels=("claimed",), comments=[_claim(), back]))[0].startswith("new #7")
    assert _lines(_issue(labels=("claimed",), comments=[_claim(), _comment("Also in Safari", "a")]))[0].startswith("answer on #7")


def test_an_old_claim_is_offered_to_other_leads_and_the_line_says_so():
    for hours, said in ((23, []), (25, ["new #7 by cicidi (owner), labelled claimed but no claim holds: It breaks https://github.com/o/r/issues/7"])):
        assert _lines(_issue(labels=("claimed",), comments=[_claim(hours, "another")])) == said
        assert _lines(_issue(labels=("claimed",), comments=[_claim(hours)])) == [], "the lead that works on it is not offered it again"


def _ago(body, hours, id="l", login="cicidi", role="OWNER"):
    at = datetime.now(timezone.utc) - timedelta(hours=hours)
    return {**_comment(body, id, login), "createdAt": at.strftime("%Y-%m-%dT%H:%M:%SZ"), "authorAssociation": role}


def test_an_issue_left_to_its_old_claim_is_offered_again():
    old, left = _claim(30, "another"), f"Left alone, its branch still moves.\n{watch.mark(ME)}"
    back = "handed-off: fix/7 @ app\n<!-- ww-lead:another -->"
    for labels in (("claimed",), ()):  # also when the label was taken off
        assert _lines(_issue(labels=labels, comments=[old, _ago(left, 2)])) == []
        assert _lines(_issue(labels=labels, comments=[old, _ago(left, 25)]))[0].startswith("new #7"), "a day later"
        assert _lines(_issue(labels=labels, comments=[old, _ago(left, 2), _ago(back, 1)]))[0].startswith("new #7"), "given back since"
    stranger = _ago("handed-off: x @ y", 1, "s", "ann", "NONE")
    assert _lines(_issue(labels=("claimed",), comments=[old, _ago(left, 2), stranger]))[0].startswith("answer on #7 by ann")


def test_the_leads_own_claim_is_not_offered_again_when_another_gives_back():
    lost = _ago("released: fix/7b @ app\n<!-- ww-lead:another -->", 29)
    asked = _ago(f"Which browser?\n{watch.mark(ME)}", 28)
    for comments in ([_claim(30), lost], [_claim(30), asked], [_claim(30), asked, lost]):
        assert _lines(_issue(labels=("claimed",), comments=comments)) == []


def test_another_leads_question_is_not_this_leads():
    others = _comment("Which?\n<!-- ww-lead:another -->", "q")
    assert _lines(_issue(labels=("claimed",), comments=[_claim(lead="another"), others, _comment("That one", "a")])) == []


def test_a_title_stays_on_one_line():
    assert "\n" not in _lines(_issue(title="a\nnew #8 by cicidi (owner): b"))[0]


def test_a_deleted_account():
    assert "a deleted account (NOT THE OWNER)" in _lines({**_issue(login="ghost"), "author": None})[0]


def _said(body, at, id="c1", login="cicidi"):
    return {**_comment(body, id, login), "createdAt": f"2026-12-27T{at}:00Z"}


def _pull(body=f"The fix\n\n{watch.mark(ME)}", comments=(), reviews=(), threads=()):
    return {**_issue(12, labels=(), title="fix: it breaks"), "id": "p12", "body": body, "createdAt": "2026-12-27T10:00:00Z",
            "comments": {"nodes": list(comments)}, "reviews": {"nodes": list(reviews)},
            "reviewThreads": {"totalCount": len(threads), "nodes": [{"comments": {"nodes": list(t)}} for t in threads]}}


def _later(monkeypatch, pulls=(), closed=(), done=(), pages=None, threads=None, asked=None, lists=None):
    """The lines for pull requests and closed issues, as GitHub gives them: the pull requests that are not merged in
    `pages`, one page each, the merged ones in `done`. `lists` holds the whole lists that are read when a pull request or
    an issue says it has more: "comments", "reviews", "reviewThreads" (also `threads`), "thread" and "issue", in pages."""
    answer = {"data": {"repository": {"pullRequests": {"nodes": list(done)}, "issues": {"nodes": list(closed)}}}}
    open_ = [{"data": {"repository": {"pullRequests": {"nodes": list(page)}}}} for page in (pages or [pulls])]
    lists = {**({"reviewThreads": threads} if threads else {}), **(lists or {})}

    def whole(field, page):
        if field == "reviewThreads":
            page = [{"id": f"t{n}", "comments": {"totalCount": len(c), "nodes": list(c)}} for n, c in enumerate(page)]
        if field == "thread":
            return {"data": {"node": {"comments": {"nodes": page}}}}
        if field == "issue":
            return {"data": {"repository": {"issue": {"comments": {"nodes": page}}}}}
        return {"data": {"repository": {"pullRequest": {field: {"nodes": page}}}}}

    def run(argv, **_):
        query = next(a for a in argv if a.startswith("query="))
        if asked is not None:
            asked.append(argv)
        field = ("thread" if "PullRequestReviewThread" in query else "issue" if "issue(number" in query
                 else next((f for f in ("reviewThreads", "reviews", "comments") if f"pullRequest(number:$number){{{f}(" in query), None))
        said = open_ if "states:[OPEN,CLOSED]" in query else [whole(field, page) for page in lists[field]] if field else answer
        return subprocess.CompletedProcess(argv, 0, json.dumps(said), "")
    monkeypatch.setattr(watch.subprocess, "run", run)
    return _lines(*watch.finished("o/r"), labels=("bug",))


@pytest.mark.parametrize("where", ["comments", "reviews", "threads"])
def test_a_reply_on_the_leads_pull_request_waits(monkeypatch, where):
    reply = _said("Not in Safari", "11:00")
    said = {where: [[reply]] if where == "threads" else [reply]}
    # A review or line remark of the owner's account may be the owner's reviewing agent: it cannot be told apart (ARD-BD).
    what = "answer on pull request #12 by cicidi (owner)" if where == "comments" else "review on pull request #12 from the owner's account"
    assert _later(monkeypatch, [_pull(**said)]) == [f"{what}: fix: it breaks https://github.com/o/r/issues/12"]
    done = _said(f"Mended\n{watch.mark(ME)}", "11:30", "c2")
    assert _later(monkeypatch, [_pull(**{**said, "comments": [*said.get("comments", []), done]})]) == [], "the lead answered"


def test_a_pull_request_with_nothing_for_the_lead_does_not_wait(monkeypatch):
    reply = _said("Not in Safari", "11:00")
    assert _later(monkeypatch, [_pull(body="Of another session", comments=[reply])]) == []
    assert _later(monkeypatch, [_pull()]) == []
    assert _later(monkeypatch, [_pull(reviews=[_said("", "11:00")])]) == [], "an approval without a word"


def test_a_reply_on_a_closed_issue_waits(monkeypatch):
    closed = _issue(labels=(), comments=[ASKED, _comment("It is back")])
    assert _later(monkeypatch, closed=[closed]) == ["answer on closed #7 by cicidi (owner): It breaks https://github.com/o/r/issues/7"]
    assert _later(monkeypatch, closed=[_issue(labels=("bug",))]) == [], "a closed one is never new"


class _Stop(Exception):
    pass


def _run(monkeypatch, readings, *args, modes=("ask",)):
    """The output of a watch that gets `readings` and `modes` one after the other and is then stopped."""
    left, mode = list(readings), list(modes)
    monkeypatch.setattr(watch, "_pr_mode", lambda: mode.pop(0) if len(mode) > 1 else mode[0])

    def read(_repo):
        one = left.pop(0)
        if isinstance(one, Exception):
            raise one
        return one

    def sleep(_seconds):
        if not left:
            raise _Stop

    monkeypatch.setattr(watch, "issues", read)
    monkeypatch.setattr(watch, "finished", lambda _repo: [])
    monkeypatch.setattr(watch.time, "sleep", sleep)
    return CliRunner().invoke(main, ["lead", "watch", "o/r", *args])


def test_each_is_printed_once_and_again_when_it_comes_back(monkeypatch):
    one, claimed = [_issue()], [_issue(labels=("claimed",), comments=[_claim(lead="another")])]
    done = _run(monkeypatch, [one, one, claimed, one])
    assert done.output.count("new #7") == 2 and isinstance(done.exception, _Stop)


def test_trouble_is_said_once_and_so_is_its_end(monkeypatch):
    off = RuntimeError("no\nnetwork")
    done = _run(monkeypatch, [[_issue()], off, off, [_issue()]])
    assert done.output.splitlines()[2:] == ["cannot read o/r, still trying: no network", "o/r can be read again"]


def test_the_pr_mode_is_said_first_and_when_it_changes(monkeypatch):
    done = _run(monkeypatch, [[_issue()]] * 4, modes=("ask", "ask", "auto"))
    assert [line[:12] for line in done.output.splitlines()] == ["PR mode: ask", "new #7 by ci", "PR mode: aut"]


def test_the_pr_mode_is_the_sessions(monkeypatch):
    from ww.analytics.hooks import pr_mode

    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s1")
    monkeypatch.setattr(pr_mode, "mode_at", lambda session, _folder: ("auto", "session") if session == "s1" else None)
    assert watch._pr_mode() == "auto"
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    assert watch._pr_mode() == pr_mode.DEFAULT


def test_once_ends_and_fails_when_github_cannot_be_read(monkeypatch):
    assert _run(monkeypatch, [[_issue()]], "--once").exit_code == 0
    assert _run(monkeypatch, [RuntimeError("no network")], "--once").exit_code == 1


@pytest.mark.parametrize("repo", ["app", "o/r/x", "o/r;ls", "https://github.com/o/r"])
def test_a_repository_is_owner_and_name(repo):
    assert CliRunner().invoke(main, ["lead", "watch", repo, "--once"]).exit_code == 2


def test_the_pages_of_github_are_read_together(monkeypatch):
    def page(*found):
        return {"data": {"repository": {"issues": {"nodes": list(found)}}}}

    def run(argv, **_):
        return subprocess.CompletedProcess(argv, 0, json.dumps([page(_issue(1)), page(_issue(2))]), "")

    monkeypatch.setattr(watch.subprocess, "run", run)
    assert [i["number"] for i in watch.issues("o/r")] == [1, 2]


@pytest.mark.parametrize("code, out", [(1, ""), (0, "<html>"), (0, '[{"data": {"repository": null}}]')])
def test_an_answer_that_cannot_be_used_is_trouble(monkeypatch, code, out):
    monkeypatch.setattr(watch.subprocess, "run", lambda argv, **_: subprocess.CompletedProcess(argv, code, out, "bad"))
    with pytest.raises(RuntimeError):
        watch.issues("o/r")


# TST-FA: change requests, bot reviewers and the review agent (ARD-BD).
def _bot(said):
    return {**said, "author": {**said["author"], "__typename": "Bot"}}


def test_github_is_asked_for_the_state_of_a_review():
    assert "reviews(last:30){totalCount nodes{id body state " in " ".join(watch.FINISHED.split())


def test_a_change_request_without_words_waits(monkeypatch):
    asked = {**_said("", "11:00", "r1", "bob"), "state": "CHANGES_REQUESTED"}
    assert _later(monkeypatch, [_pull(reviews=[asked])]) == [
        "review on pull request #12 by bob (NOT THE OWNER): fix: it breaks https://github.com/o/r/issues/12"]
    assert _later(monkeypatch, [_pull(reviews=[{**asked, "state": "APPROVED"}])]) == [], "an approval without a word"
    assert _later(monkeypatch, [_pull(reviews=[{**asked, "state": "COMMENTED"}])]) == [], "an empty review that holds line remarks"


@pytest.mark.parametrize("where", ["reviews", "threads"])
def test_a_bots_review_or_line_remark_waits(monkeypatch, where):
    said = _bot({**_said("Use a context manager here", "11:00", "b1", "copilot"), "state": "COMMENTED"})
    found = _later(monkeypatch, [_pull(**{where: [[said]] if where == "threads" else [said]})])
    assert found == ["review on pull request #12 by copilot (NOT THE OWNER): fix: it breaks https://github.com/o/r/issues/12"]


def test_a_bots_comment_on_a_pull_request_still_does_not_wait(monkeypatch):
    assert _later(monkeypatch, [_pull(comments=[_bot(_said("Coverage is 91%", "11:00", "b1", "codecov"))])]) == []


def test_the_review_agent_is_named_as_such(monkeypatch):
    body = f"review: changes {'a' * 40}\n\n1. The test does not fail without the fix.\n\n{watch.review_mark(ME)}"
    assert _later(monkeypatch, [_pull(comments=[_said(body, "11:00", "v1")])]) == [
        "review on pull request #12 by the review agent: fix: it breaks https://github.com/o/r/issues/12"]
    copied = _said(body, "11:00", "v1", "ann")
    assert _later(monkeypatch, [_pull(comments=[copied])]) == [
        "answer on pull request #12 by ann (NOT THE OWNER): fix: it breaks https://github.com/o/r/issues/12"], "anybody can copy the mark"
    answered = _said(f"1. fixed in {'b' * 7}\n{watch.mark(ME)}", "11:30", "c2")
    assert _later(monkeypatch, [_pull(comments=[_said(body, "11:00", "v1"), answered])]) == [], "the lead answered"


def test_the_visible_line_of_an_agent_changes_nothing(monkeypatch):
    """TST-LT: the line that says who speaks stands second in a verdict and a claim, else first; the hidden marks count (ARD-BJ)."""
    def who(role):
        return f"{role} · codex · session 01a2bbd5-d328-74e1-a660-a02422cd7e58 · model gpt-6.3-astra"
    verdict = _said(f"review: changes {'a' * 40}\n{who('PR reviewer')}\n\n1. X\n\n{watch.review_mark(ME)}", "11:00", "v1")
    pull = {"body": f"{who('Issue lead')}\n\nThe fix\n\n{watch.mark(ME)}"}
    assert _later(monkeypatch, [_pull(**pull, comments=[verdict])])[0].startswith("review on pull request #12 by the review agent")
    for line in ("", f"{who('PR reviewer')}\n"):  # as a review lead posts it (ARD-BI), before and with the line
        posted = _said(f"review: changes {'a' * 40}\n{line}1. [blocking] a.py:3 - X\n\nreviewed by: gpt-6.3-astra, high\n"
                       "<!-- ww-review:walter-worker-github-pr-review -->", "11:00", "v2")
        assert _later(monkeypatch, [_pull(**pull, comments=[posted])])[0].startswith("review on pull request #12 by the review agent")
    answer = _said(f"{who('Issue lead')}\n\n1. fixed in {'b' * 7}\n\n{watch.mark(ME)}", "11:30", "c2")
    assert _later(monkeypatch, [_pull(**pull, comments=[verdict, answer])]) == []
    claim = _comment(f"claimed-by: fix/7 @ app 2027-01-02T10:00Z\n{who('Issue lead')}\n\n{watch.mark(ME)}")
    worker = _comment(f"{who('Issue worker')}\nreplaces: 30ac9916, it cannot be opened\n\n{watch.mark(ME)}", "c2")
    assert _lines(_issue(labels=("bug", "claimed"), comments=[claim, worker])) == []
    bare = _comment(f"{who('Issue worker')}\n\nDone.", "c3")
    assert _lines(_issue(comments=[ASKED, bare]))[0].startswith("answer on #7 by cicidi (owner)"), "without a mark it is the owner's"


def test_a_review_of_the_owners_account_is_named_apart_from_a_comment(monkeypatch):
    review = {**_said("1. The test passes without the fix.", "11:00", "r1"), "state": "COMMENTED"}
    assert _later(monkeypatch, [_pull(reviews=[review])]) == [
        "review on pull request #12 from the owner's account: fix: it breaks https://github.com/o/r/issues/12"]
    asked = {**_said("", "11:00", "r2"), "state": "CHANGES_REQUESTED"}
    assert _later(monkeypatch, [_pull(reviews=[asked])])[0].startswith("review on pull request #12 from the owner's account")
    other = {**review, "author": {"login": "bob"}, "viewerDidAuthor": False}
    assert _later(monkeypatch, [_pull(reviews=[other])])[0].startswith("review on pull request #12 by bob (NOT THE OWNER)")


# Every pull request that is not merged is read, however many others changed since (ARD-BD, review of cicidi/walter-worker#435).
def test_every_unmerged_pull_request_is_read_page_by_page(monkeypatch):
    asked, answer = [], _said("Not in Safari", "11:00", "c1", "bob")
    quiet = [{**_pull(), "number": n, "id": f"p{n}"} for n in range(100, 120)]
    found = _later(monkeypatch, pages=[quiet, [_pull(comments=[answer])]], asked=asked)
    assert found == ["answer on pull request #12 by bob (NOT THE OWNER): fix: it breaks https://github.com/o/r/issues/12"]
    opened = [a for a in asked if any("states:[OPEN,CLOSED]" in x for x in a)]
    assert len(opened) == 1 and "--paginate" in opened[0], "gh reads the pages of the open ones"


def test_merged_pull_requests_are_still_read(monkeypatch):
    assert _later(monkeypatch, done=[_pull(comments=[_said("Still broken", "11:00", "c1", "bob")])])[0].startswith(
        "answer on pull request #12 by bob")


def test_only_the_merged_ones_are_limited():
    """The owner: every pull request that is not merged (ARD-BD); a closed one may be opened again."""
    text = " ".join(watch.FINISHED.split())
    assert "pullRequests(first:10,states:[MERGED]" in text and "states:[OPEN,CLOSED]" in " ".join(watch.UNMERGED_PULLS.split())
    assert "after:$endCursor" in watch.UNMERGED_PULLS and "pageInfo{hasNextPage endCursor}" in watch.UNMERGED_PULLS


@pytest.mark.parametrize("page", [0, 1])
def test_a_closed_unmerged_pull_request_is_read_beyond_the_merged_ones(monkeypatch, page):
    merged = [{**_pull(), "number": n, "id": f"p{n}", "createdAt": "2027-01-02T12:00:00Z"} for n in range(200, 210)]
    closed = {**_pull(reviews=[{**_said("Reopen it: the bug is back", "11:00", "r1", "bob"), "state": "COMMENTED"}]), "state": "CLOSED"}
    quiet = [{**_pull(), "number": n, "id": f"q{n}"} for n in range(100, 120)]
    pages = [[closed]] if page == 0 else [quiet, [closed]]
    assert _later(monkeypatch, done=merged, pages=pages) == [
        "review on pull request #12 by bob (NOT THE OWNER): fix: it breaks https://github.com/o/r/issues/12"]


def test_a_reply_in_an_old_line_thread_is_found_beyond_the_last_ones(monkeypatch):
    """GitHub gives the newest threads; a reply in an older one would be cut off without the further pages."""
    old = [_said(f"Point {n}", "10:30", f"t{n}", "bob") for n in range(31)]
    reply = _said("Still wrong", "11:00", "r1", "bob")
    done = _said(f"1. fixed\n{watch.mark(ME)}", "10:45", "c2")
    shown = {**_pull(comments=[done], threads=[[c] for c in old[1:]]), "reviewThreads": {"totalCount": 31, "nodes": [
        {"comments": {"nodes": [c]}} for c in old[1:]]}}
    assert _later(monkeypatch, [shown], threads=[[[old[0], reply]], [[c] for c in old[1:]]]) == [
        "review on pull request #12 by bob (NOT THE OWNER): fix: it breaks https://github.com/o/r/issues/12"]
    assert _later(monkeypatch, [shown], threads=[[[old[0]]], [[c] for c in old[1:]]]) == [], "nothing after the lead's answer"


# The review of cicidi/walter-worker#435 at 7737712a (ARD-BD): whole lists, the time a remark was sent, whole marks.
def _bots(n, at="11:"):
    return [_bot(_said(f"Coverage {k}", f"{at}{10 + k}", f"b{k}", "codecov")) for k in range(n)]


def test_a_cut_list_of_comments_is_read_whole(monkeypatch):
    answered = _said(f"Mended\n{watch.mark(ME)}", "10:30", "c0")
    reply = _said("Not in Safari", "10:40", "c1", "bob")
    shown = {**_pull(comments=_bots(2)), "comments": {"totalCount": 4, "nodes": _bots(2)}}
    assert _later(monkeypatch, [shown], lists={"comments": [[answered, reply, *_bots(2)]]}) == [
        "answer on pull request #12 by bob (NOT THE OWNER): fix: it breaks https://github.com/o/r/issues/12"]


def test_a_cut_list_of_reviews_is_read_whole(monkeypatch):
    review = {**_said("1. Wrong", "11:00", "r1", "bob"), "state": "COMMENTED", "submittedAt": "2026-12-27T11:00:00Z"}
    shown = {**_pull(), "reviews": {"totalCount": 1, "nodes": []}}
    assert _later(monkeypatch, [shown], lists={"reviews": [[review]]})[0].startswith("review on pull request #12 by bob")


def test_a_cut_line_thread_is_read_whole(monkeypatch):
    remark = _said("Still wrong", "10:40", "l0", "bob")
    sessions = [_said(f"note {k}\n<!-- session:s{k} -->", f"11:{10 + k}", f"s{k}") for k in range(10)]
    shown = {**_pull(), "reviewThreads": {"totalCount": 1, "nodes": [{"id": "t0", "comments": {"totalCount": 11, "nodes": sessions}}]}}
    assert _later(monkeypatch, [shown], lists={"thread": [[remark, *sessions]]})[0].startswith("review on pull request #12 by bob")


@pytest.mark.parametrize("state", [None, "CLOSED"])
def test_a_cut_list_of_an_issue_is_read_whole(monkeypatch, state):
    """Bots' comments pushed the person's answer, and the lead's question, out of the last ones read."""
    full = [ASKED, _comment("Firefox", "a", "ann"), *_bots(2)]
    issue = {**_issue(comments=_bots(2)), "comments": {"totalCount": 4, "nodes": _bots(2)}}
    if state:
        assert _later(monkeypatch, closed=[issue], lists={"issue": [full]}) == [
            "answer on closed #7 by ann (NOT THE OWNER): It breaks https://github.com/o/r/issues/7"]
        return
    pages = [{"data": {"repository": {"issue": {"comments": {"nodes": full}}}}}]
    monkeypatch.setattr(watch, "_ask", lambda repo, query, *o: pages)
    assert _lines(watch.whole("o/r", issue)) == ["answer on #7 by ann (NOT THE OWNER): It breaks https://github.com/o/r/issues/7"]


def test_all_labels_are_read():
    assert all("labels(first:100)" in q and "labels(first:50)" not in q for q in (watch.QUERY, watch.FINISHED, watch.PULL))


def test_a_review_counts_from_when_it_was_sent(monkeypatch):
    """Drafted at 10:00 and sent at 11:00, after the lead's answer of 10:30: it waits."""
    answered = _said(f"Mended\n{watch.mark(ME)}", "10:30", "c0")
    review = {**_said("1. Wrong", "10:00", "r1", "bob"), "state": "COMMENTED", "submittedAt": "2026-12-27T11:00:00Z"}
    line = {**_said("Here", "10:00", "l1", "bob"), "publishedAt": "2026-12-27T11:00:00Z"}
    assert _later(monkeypatch, [_pull(comments=[answered], reviews=[review])])[0].startswith("review on pull request #12 by bob")
    assert _later(monkeypatch, [_pull(comments=[answered], threads=[[line]])])[0].startswith("review on pull request #12 by bob")


def test_what_is_not_sent_yet_is_not_shown(monkeypatch):
    pending = {**_said("1. Draft", "11:00", "r1"), "state": "PENDING", "submittedAt": None}
    draft = {**_said("Draft remark", "11:00", "l1"), "publishedAt": None}
    assert _later(monkeypatch, [_pull(reviews=[pending], threads=[[draft]])]) == []


def test_a_mark_counts_only_at_the_end(monkeypatch):
    quoted = _said(f"You wrote {watch.mark(ME)} and then nothing.", "11:00", "c1")
    assert _later(monkeypatch, [_pull(comments=[quoted])])[0].startswith("answer on pull request #12 by cicidi (owner)")
    session = _said("It says <!-- session:1 --> in the middle.", "11:00", "c2")
    assert _later(monkeypatch, [_pull(comments=[session])])[0].startswith("answer on pull request #12 by cicidi (owner)")
    other = {**_said(f"review: changes {'a' * 40}\n\n1. X\n\n{watch.review_mark('another')}", "11:00", "r1"), "state": "COMMENTED"}
    assert _later(monkeypatch, [_pull(reviews=[other])])[0].startswith("review on pull request #12 by the review agent")
    owners = _said(f"review: changes {'a' * 40}\n\n1. X\n\n<!-- ww-review:walter-worker-github-pr-review -->\n", "11:00", "c4")
    assert _later(monkeypatch, [_pull(comments=[owners])])[0].startswith("review on pull request #12 by the review agent"), "the owner's reviewer"
    for last in (f"> {watch.review_mark(ME)}", f"Thanks {watch.review_mark(ME)}", f"> {watch.mark(ME)}", f"Thanks {watch.mark(ME)}",
                 "> <!-- session:1 -->", "Thanks <!-- session:1 -->"):
        signed = _said(f"review: approve {'a' * 40}\n\n{last}\n", "11:00", "c5")
        assert _later(monkeypatch, [_pull(comments=[signed])])[0].startswith("answer on pull request #12 by cicidi (owner)"), last
    stranger = {**owners, "viewerDidAuthor": False, "author": {"__typename": "User", "login": "eve"}}
    assert _later(monkeypatch, [_pull(comments=[stranger])])[0].startswith("answer on pull request #12 by eve")
    inside = _said(f"It quotes {watch.review_mark(ME)} here.", "11:00", "c3")
    assert _later(monkeypatch, [_pull(comments=[inside])])[0].startswith("answer on pull request #12 by cicidi (owner)")


def test_an_unanswered_review_is_named_behind_a_later_comment(monkeypatch):
    """A change request, then a plain comment, before one look: the line names the review (review of #435, watch.py:226)."""
    asked = {**_said("", "11:00", "r1", "bob"), "state": "CHANGES_REQUESTED"}
    plain = _said("Any news?", "11:10", "c2", "ann")
    line = _later(monkeypatch, [_pull(comments=[plain], reviews=[asked])])
    assert line == ["review on pull request #12 by bob (NOT THE OWNER): fix: it breaks https://github.com/o/r/issues/12"]
    assert list(watch.waiting(watch.finished("o/r"), ME)) == ["c2"], "the key is that of the newest entry"
    answered = _said(f"Mended\n{watch.mark(ME)}", "11:20", "c3")
    assert _later(monkeypatch, [_pull(comments=[plain, answered], reviews=[asked])]) == [], "both answered"
    first = _said("Any news?", "10:50", "c2", "ann")
    assert _later(monkeypatch, [_pull(comments=[first], reviews=[asked])]) == line, "a review last, as before"


def test_both_kinds_of_review_each_behind_a_comment_of_the_owner(monkeypatch):
    """A native change request and a marked `review: changes`, each followed by a plain comment of the owner (review of #435)."""
    native = {**_said("", "11:00", "r1", "bob"), "state": "CHANGES_REQUESTED"}
    marked = _said(f"review: changes {'a' * 40}\n\n1. X\n\n{watch.review_mark(ME)}\n", "11:10", "c2")
    plain = [_said("Look at this", "11:05", "c1"), _said("And this", "11:15", "c3")]
    pull = _pull(comments=[plain[0], marked, plain[1]], reviews=[native])
    assert _later(monkeypatch, [pull]) == [
        "review on pull request #12 by the review agent: fix: it breaks https://github.com/o/r/issues/12"]
    assert list(watch.waiting(watch.finished("o/r"), ME)) == ["c3"], "the key is that of the newest entry"
    answered = _said(f"Both fixed in 1234567\n{watch.mark(ME)}", "11:20", "c4")
    assert _later(monkeypatch, [_pull(comments=[plain[0], marked, plain[1], answered], reviews=[native])]) == []
