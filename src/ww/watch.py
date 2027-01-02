"""`ww lead watch` — the issues of a GitHub repository that wait for a lead, one line each (walter-worker-swarm DSGN-P).

A lead runs it under Claude Code's Monitor tool, which gives it each line as a
message. What waits is read from the issues themselves, so nothing is missed or
kept while no lead runs: an issue nobody claimed, or a person's comment after
the lead's last one, also on a pull request of the lead or a closed issue. The lead and the owner write with one GitHub account, so
the lead signs its comments with a mark that GitHub does not show, and so does the agent that reviews its pull requests.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone

import click

EVERY_S = 60
# A mark counts only as the whole last line of a comment, where its writer puts it: a text may quote one, also in its
# last line (`> <!-- … -->`). All 129 marked comments of both repositories had it so (2027-01-02).
MARK = re.compile(r"(?:\A|\n)<!-- (?:session|ww-lead):[^<>\n]*-->\s*\Z")
# The mark of any reviewer: the lead's own `review-<number>` and the owner's review lead alike.
REVIEWER = re.compile(r"(?:\A|\n)<!-- ww-review:[^<>\n]*-->\s*\Z")
WORD = re.compile(r"\s*(?:claimed-by|released|handed-off|done):")
CLAIMED = re.compile(r"\s*claimed-by:")
GIVEN_BACK = re.compile(r"\s*(?:released|handed-off):")
QUERY = """query($owner:String!,$name:String!,$endCursor:String){repository(owner:$owner,name:$name){
issues(first:50,after:$endCursor,states:OPEN,orderBy:{field:CREATED_AT,direction:ASC}){pageInfo{hasNextPage endCursor}
nodes{number title url author{__typename login} viewerDidAuthor labels(first:100){nodes{name}}
comments(last:50){totalCount nodes{id body createdAt author{__typename login} viewerDidAuthor authorAssociation}}}}}}"""
COMMENTS = """query($owner:String!,$name:String!,$number:Int!,$endCursor:String){repository(owner:$owner,name:$name){issue(number:$number){
comments(first:100,after:$endCursor){pageInfo{hasNextPage endCursor}
nodes{id body createdAt author{__typename login} viewerDidAuthor authorAssociation}}}}}"""
SAID = "nodes{id body createdAt author{__typename login} viewerDidAuthor}"
# A review counts from when it was sent, and a remark on a line from when it was published: one can be drafted long before.
REVIEWS = "nodes{id body state createdAt submittedAt author{__typename login} viewerDidAuthor}"  # a change request needs no words
LINE = "nodes{id body createdAt publishedAt author{__typename login} viewerDidAuthor}"
# What is read of a pull request: the newest entries of each list, and all of a list that has more (_whole). A list of the
# newest alone is not enough, as comments the watch leaves out, such as a bot's, can push out one that waits.
PULL = f"""id number title url body createdAt author{{__typename login}} viewerDidAuthor labels(first:100){{nodes{{name}}}}
comments(last:50){{totalCount {SAID}}} reviews(last:30){{totalCount {REVIEWS}}}
reviewThreads(last:30){{totalCount nodes{{id comments(last:10){{totalCount {LINE}}}}}}}"""
# Every pull request that is not merged, open or closed, page by page (ARD-BD): a reply on one must not drop out of view
# when others change.
UNMERGED_PULLS = f"""query($owner:String!,$name:String!,$endCursor:String){{repository(owner:$owner,name:$name){{
pullRequests(first:20,after:$endCursor,states:[OPEN,CLOSED]){{pageInfo{{hasNextPage endCursor}} nodes{{{PULL}}}}}}}}}"""
# A reply on a merged pull request, or on an issue after it was closed. Any reply moves its own to the top.
FINISHED = f"""query($owner:String!,$name:String!){{repository(owner:$owner,name:$name){{
issues(first:30,states:CLOSED,orderBy:{{field:UPDATED_AT,direction:DESC}}){{nodes{{number title url author{{__typename login}} viewerDidAuthor
labels(first:100){{nodes{{name}}}} comments(last:50){{totalCount {SAID}}}}}}}
pullRequests(first:10,states:[MERGED],orderBy:{{field:UPDATED_AT,direction:DESC}}){{nodes{{{PULL}}}}}}}}}"""


def _list(field: str, nodes: str) -> str:
    """The query for all of one list of a pull request, page by page."""
    return ("query($owner:String!,$name:String!,$number:Int!,$endCursor:String){repository(owner:$owner,name:$name){"
            f"pullRequest(number:$number){{{field}(first:100,after:$endCursor){{pageInfo{{hasNextPage endCursor}} {nodes}}}}}}}}}")


LISTS = {"comments": _list("comments", SAID), "reviews": _list("reviews", REVIEWS),
         "reviewThreads": _list("reviewThreads", f"nodes{{id comments(last:10){{totalCount {LINE}}}}}")}
THREAD = f"""query($owner:String!,$name:String!,$id:ID!,$endCursor:String){{repository(owner:$owner,name:$name){{id}}
node(id:$id){{... on PullRequestReviewThread{{comments(first:100,after:$endCursor){{pageInfo{{hasNextPage endCursor}} {LINE}}}}}}}}}"""


def mark(name: str) -> str:
    """What the lead `name` puts at the end of each comment it writes."""
    return f"<!-- ww-lead:{name} -->"


def _ends(written: dict, mark_: str) -> bool:
    """Whether this mark is the whole last line of a comment, as its writer puts it; a text that quotes the mark is not."""
    return written["body"].rstrip().rpartition("\n")[2] == mark_


def review_mark(name: str) -> str:
    """What the agent that reviews a pull request of the lead `name` puts at the end of its review (ARD-BD)."""
    return f"<!-- ww-review:{name} -->"


def _ask(repo: str, query: str, *options: str):
    """What GitHub answers to `query` about owner/name. RuntimeError when it does not."""
    owner, name = repo.split("/")
    try:
        done = subprocess.run(["gh", "api", "graphql", *options, "-f", f"owner={owner}", "-f", f"name={name}",
                               "-f", f"query={query}"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as why:
        raise RuntimeError(str(why)) from why
    if done.returncode:
        raise RuntimeError(done.stderr.strip() or f"gh ended with {done.returncode}")
    try:
        return json.loads(done.stdout)
    except ValueError as why:
        raise RuntimeError(f"gh gave an answer that cannot be read: {why!r}") from why


def _labelled(issue: dict) -> bool:
    return any(label["name"].casefold() == "claimed" for label in issue["labels"]["nodes"])


def whole(repo: str, issue: dict) -> dict:
    """The issue, with all its comments when it has more than were read: else anybody could push a claim or an answer out of view."""
    said = issue["comments"]
    if said.get("totalCount", 0) > len(said["nodes"]):
        pages = _ask(repo, COMMENTS, "--paginate", "--slurp", "-F", f"number={issue['number']}")
        said["nodes"] = [c for page in pages for c in page["data"]["repository"]["issue"]["comments"]["nodes"]]
    return issue


def issues(repo: str) -> list[dict]:
    """The open issues of owner/name, the oldest first, with their last 50 comments, or all where a claim is looked for."""
    pages = _ask(repo, QUERY, "--paginate", "--slurp")
    try:
        return [whole(repo, issue) for page in pages for issue in page["data"]["repository"]["issues"]["nodes"]]
    except (KeyError, TypeError) as why:
        raise RuntimeError(f"gh gave an answer that cannot be read: {why!r}") from why


def _whole(repo: str, pull: dict, field: str) -> list[dict]:
    """All of one list of a pull request: the newest that were read, or all of them when it has more."""
    found = pull[field]
    if found.get("totalCount", 0) <= len(found["nodes"]):
        return found["nodes"]
    pages = _ask(repo, LISTS[field], "--paginate", "--slurp", "-F", f"number={pull['number']}")
    return [n for page in pages for n in page["data"]["repository"]["pullRequest"][field]["nodes"]]


def _remarks(repo: str, thread: dict) -> list[dict]:
    """All remarks of a line thread."""
    found = thread["comments"]
    if found.get("totalCount", 0) <= len(found["nodes"]):
        return found["nodes"]
    pages = _ask(repo, THREAD, "--paginate", "--slurp", "-f", f"id={thread['id']}")
    return [n for page in pages for n in page["data"]["node"]["comments"]["nodes"]]


def _sent(written: dict) -> str | None:
    """When it was sent: a review when it was submitted, a remark on a line when it was published. None while it is a draft."""
    if written.get("state") == "PENDING":
        return None
    for key in ("submittedAt", "publishedAt"):
        if key in written:
            return written[key]
    return written["createdAt"]


def finished(repo: str) -> list[dict]:
    """The 30 closed issues and 10 merged pull requests that changed last, and every pull request that is not merged.

    `kind` says which it is; only a reply makes one wait.
    """
    answer, pages = _ask(repo, FINISHED), _ask(repo, UNMERGED_PULLS, "--paginate", "--slurp")
    try:
        found = answer["data"]["repository"]
        pulls = []
        for pull in [p for page in pages for p in page["data"]["repository"]["pullRequests"]["nodes"]] + found["pullRequests"]["nodes"]:
            reviewed = _whole(repo, pull, "reviews") + [c for t in _whole(repo, pull, "reviewThreads") for c in _remarks(repo, t)]
            said = _whole(repo, pull, "comments") + [{**c, "review": True} for c in reviewed]  # a bot's review counts, its comment does not
            text = [pull, *sorted((c for c in said if _sent(c) and (c["body"].strip() or c.get("state") == "CHANGES_REQUESTED")),
                                  key=_sent)]  # its text comes first: the lead signs it
            pulls.append({**pull, "kind": "pull request ", "comments": {"nodes": text}})
        return [{**whole(repo, issue), "kind": "closed "} for issue in found["issues"]["nodes"]] + pulls
    except (KeyError, TypeError) as why:
        raise RuntimeError(f"gh gave an answer that cannot be read: {why!r}") from why


def _by(written: dict) -> str:
    """Who wrote it, and whether that is the account `gh` is signed in with, which is the owner's."""
    who = (written["author"] or {}).get("login", "a deleted account")
    return f"{who} ({'owner' if written['viewerDidAuthor'] else 'NOT THE OWNER'})"


def _by_bot(written: dict) -> bool:
    return (written["author"] or {}).get("__typename") == "Bot"


def _by_reviewer(written: dict) -> bool:
    """Whether a review agent wrote it: a reviewer's mark at the end, from the owner's account, which it shares."""
    return written["viewerDidAuthor"] and bool(REVIEWER.search(written["body"]))


def _by_session(written: dict) -> bool:
    """Whether one of the owner's own sessions wrote it. Anybody can copy the mark and the words, so from another account neither counts."""
    return written["viewerDidAuthor"] and bool(MARK.search(written["body"]) or WORD.match(written["body"]))


def _offered(issue: dict, own: list[int]) -> bool:
    """Whether an issue without a claim is offered to the lead whose comments on it are at `own`: not while the lead has it,
    and when it left the issue to somebody's old claim, not for 24 hours or until it is given back."""
    from .tasks import FRESH, at, counts

    said = issue["comments"]["nodes"]
    if not own or GIVEN_BACK.match(said[own[-1]]["body"]):
        return True
    words = [said[n]["body"] for n in own if CLAIMED.match(said[n]["body"]) or GIVEN_BACK.match(said[n]["body"])]
    if words and CLAIMED.match(words[-1]):
        return False
    if any(counts(c) and GIVEN_BACK.match(c["body"]) for c in said[own[-1] + 1:]):
        return True
    claimed = _labelled(issue) or any(counts(c) and CLAIMED.match(c["body"]) for c in said)
    return claimed and datetime.now(timezone.utc) - at(said[own[-1]]) >= FRESH


def _pr_mode() -> str:
    """The mode that /pr-mode set for this session or its repository, or its default."""
    from .analytics.hooks import pr_mode

    found = pr_mode.mode_at(os.environ.get("CLAUDE_CODE_SESSION_ID", ""), os.getcwd())
    return found[0] if found else pr_mode.DEFAULT


def waiting(found: list[dict], name: str, labels: tuple[str, ...] = ()) -> dict[str, str]:
    """What waits for the lead `name`: a key that changes with it, and its line. Open issues count when they carry all `labels`."""
    from .tasks import claims  # the one rule for a claim; tasks imports this file

    lines, asked = {}, {label.casefold() for label in labels}  # GitHub takes Bug and bug for one label
    for issue in found:
        has, kind = {label["name"].casefold() for label in issue["labels"]["nodes"]}, issue.get("kind", "")
        if not kind and not has.issuperset(asked):
            continue
        comments = issue["comments"]["nodes"]
        own = [n for n, c in enumerate(comments) if c["viewerDidAuthor"] and _ends(c, mark(name))]
        after = [c for c in comments[own[-1] + 1:] if not _by_session(c) and (c.get("review") or not _by_bot(c))] if own else []
        # The line names the latest review since the lead's answer, else the last entry; the key is the newest entry's,
        # so anything new shows again (review of #435).
        pick = next((c for c in reversed(after) if c.get("review") or _by_reviewer(c)), after[-1]) if after else None
        if pick and _by_reviewer(pick):
            key, what = after[-1]["id"], f"review on {kind}#{issue['number']} by the review agent"
        elif pick and pick.get("review") and pick["viewerDidAuthor"]:
            # The owner's own reviewing agent writes so too, without a mark: the line cannot say which one it was (ARD-BD).
            key, what = after[-1]["id"], f"review on {kind}#{issue['number']} from the owner's account"
        elif pick:
            said = "review" if pick.get("review") else "answer"
            key, what = after[-1]["id"], f"{said} on {kind}#{issue['number']} by {_by(pick)}"
        elif not kind and not claims(issue) and _offered(issue, own):
            key, what = f"new {issue['number']}", f"new #{issue['number']} by {_by(issue)}"
            what += ", labelled claimed but no claim holds" if "claimed" in has else ""
        else:
            continue
        title = "".join(c if c.isprintable() else " " for c in issue["title"])[:200]
        lines[key] = f"{what}: {title} {issue['url']}"
    return lines


def _repo(_ctx, _param, value: str) -> str:
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", value):
        raise click.BadParameter("a repository is written owner/name")
    return value


@click.command("watch")
@click.argument("repo", callback=_repo)
@click.option("--label", "labels", multiple=True, help="Only issues with this label; given twice, with both")
@click.option("--every", type=click.IntRange(min=30), default=EVERY_S, show_default=True, help="Seconds between two readings")
@click.option("--once", is_flag=True, help="Read once, print what waits and end")
def watch_cmd(repo, labels, every, once):
    """Print a line for each issue of REPO (owner/name) that waits for this checkout's lead. Reads only.

    An issue waits when no claim of the last 24 hours holds on it, or when a person commented after the lead's
    last comment, also after it was closed and on a pull request the lead signed. On such a pull request a change request,
    a bot's review or line remark, and the review agent's verdict wait too; a review of the owner's account is named apart. It runs until it is stopped; what still waits is printed again at the next start.
    The first line is the mode of /pr-mode, and so is one more when the mode changes.
    """
    from pathlib import Path

    from . import lead

    name = Path(lead._checkout(Path.cwd())).name
    known, trouble, mode = set(), "", ""
    while True:
        if mode != (mode := _pr_mode()):
            click.echo(f"PR mode: {mode}")
        try:
            now = waiting(issues(repo) + finished(repo), name, labels)
        except RuntimeError as why:
            said = " ".join(str(why).split())[:300]
            if once:
                raise click.ClickException(said) from why
            if said != trouble:  # said once, not at each reading
                click.echo(f"cannot read {repo}, still trying: {said}")
            trouble = said
        else:
            if trouble:
                click.echo(f"{repo} can be read again")
            trouble = ""
            for key, line in now.items():
                if key not in known:
                    click.echo(line)
            known = set(now)
        if once:
            return
        time.sleep(every)
