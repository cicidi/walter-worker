"""The feature a session works on and how far its spec has got (analytics-dashboard DSGN-CH to DSGN-CL)."""
import os
from pathlib import Path

from fastapi.testclient import TestClient

from ww.dashboard import app as dashboard
from ww.dashboard import live, spec_progress

DECISIONS = """# History
## Decision Log
| ID | Date | Decision |
|---|---|---|
| ARD-C | 2026-12-13 | Third, replaces [ARD-B](#ard-b) |
| ~~**ARD-B**~~ | 2026-12-12 | ~~Second~~ |
| **ARD-A** | 2026-12-11 | First |
"""
DESIGN = """# Design
## Open Questions
| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| **QUES-A** | One \\| two? | Decided on 2026-12-12: one | me | no |
| QUES-B | Which? | 已决定：第二个 | me | 是 |
| QUES-C | Why? | Not decided | me | yes: the plan needs it |
| QUES-D | When? | 未定 | me | 否 |
| ~~QUES-E~~ | Gone | Not decided | me | yes |
"""
PLAN = """# Plan
## Acceptance Criteria
Status: done is not a task's mark here.
## IMPL-A — first
Text.

Status: done 2026-12-13 (PR #1)
## IMPL-B — second
**状态：** 进行中
### A part of the second
## IMPL-C — third
Status: todo
## IMPL-D — fourth
**目标：** 做完。现状：已完成（2026-12-01）。
## IMPL-E — no mark
Verify: the status of the server is 200.
## ~~IMPL-F — dropped~~
Status: todo
## Change Log
Status: done
"""
TESTS = """# Tests
| ID | Covers | Case | Result |
|---|---|---|---|
| **TST-A** | PRD-A | x | pass 2026-12-13 |
| TST-B | PRD-B | x | fail 2026-12-13: wrong |
| TST-C | PRD-C | x | not run |
| TST-D | PRD-D | x | 未通过 |
| TST-E | PRD-E | x | 通过 |
| TST-F | PRD-F | x | |

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |

### TST-G — a section of its own
Result: pass 2026-12-13
"""


def _spec(checkout: Path, feature="login", **kinds) -> Path:
    (checkout / ".git").mkdir(parents=True, exist_ok=True)
    (checkout / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    folder = checkout / "docs" / "features" / "shop" / "features" / feature
    for kind, text in kinds.items():
        kind = kind.replace("_", "-")
        (folder / kind).mkdir(parents=True, exist_ok=True)
        (folder / kind / f"{feature}-{kind}.md").write_text(text, encoding="utf-8")
    return folder


def _full(checkout: Path) -> Path:
    return _spec(checkout, prd="# PRD\n", design=DESIGN, impl_plan=PLAN, test_plan=TESTS, decision_history=DECISIONS)


def test_documents_decisions_and_questions_are_counted(tmp_path):
    spec = _full(tmp_path / "repo")
    (spec / "design" / "login-design-part.md").write_text("a\nb\n", encoding="utf-8")  # a part counts with its entry
    (spec / "design" / "raw").mkdir()
    (spec / "design" / "raw" / "notes.md").write_text("x\n" * 100, encoding="utf-8")
    found = spec_progress.progress(spec)
    lengths = {d["type"]: d["lines"] for d in found["documents"]}
    assert lengths["prd"] == 1 and lengths["design"] == len(DESIGN.splitlines()) + 2
    assert found["decisions"] == 2  # a struck one no longer holds
    # An escaped bar does not split a cell; a blocking question that is answered blocks nothing.
    assert found["questions"] == {"total": 5, "answered": 3, "blocking": 1}


def test_tasks_and_tests_are_counted_by_their_marks(tmp_path):
    found = spec_progress.progress(_full(tmp_path / "repo"))
    assert found["tasks"] == {"total": 5, "done": 2, "doing": 1, "unmarked": 1}
    assert found["tests"] == {"total": 7, "passed": 3, "failed": 2, "unmarked": 1}


def test_the_stage_follows_from_the_counts():
    def stage(kinds, done=0, doing=0, total=2, passed=0, tests=2, blocking=0):
        return spec_progress.stage(kinds, {"tasks": {"done": done, "doing": doing, "total": total},
                                           "tests": {"passed": passed, "total": tests},
                                           "questions": {"blocking": blocking}})
    full = ("prd", "design", "impl-plan", "test-plan")
    assert stage(("prd",)) == "requirements"
    assert stage(("prd", "design")) == "design"
    assert stage(full, blocking=1) == "design"
    assert stage(full) == "planned"
    assert stage(full, doing=1, blocking=1) == "building"  # a question does not take back what is started
    assert stage(full, done=2) == "testing"
    assert stage(full, done=2, tests=0) == "testing"
    assert stage(full, done=2, passed=2) == "done"
    assert stage(("proposal", "synthesis")) == "research"


def test_a_change_shows_at_the_next_request(tmp_path):
    repo = tmp_path / "repo"
    spec = _full(repo)
    assert spec_progress.progress(spec)["stale"] is False  # no pages at all: nothing is out of date
    pages = repo / "docs/book/html/shop/features/login"
    for kind in ("prd", "design", "impl-plan", "test-plan", "decision-history"):
        (pages / kind).mkdir(parents=True)
        (pages / kind / f"login-{kind}.html").write_text("<body></body>", encoding="utf-8")
    found = spec_progress.progress(spec)
    assert found["stale"] is False
    assert found["documents"][0]["page"] == "shop/features/login/prd/login-prd.html"

    plan = spec / "impl-plan" / "login-impl-plan.md"
    plan.write_text(PLAN.replace("Status: todo\n## IMPL-D", "Status: done\n## IMPL-D"), encoding="utf-8")
    later = plan.stat().st_mtime + 60
    os.utime(plan, (later, later))
    found = spec_progress.progress(spec)
    assert found["tasks"]["done"] == 3 and found["stale"] is True


def test_the_spec_edited_last_names_the_feature(tmp_path):
    here, other = tmp_path / "here", tmp_path / "other"
    _spec(here, feature="active", prd="# PRD\n")
    (here / "CLAUDE.local.md").write_text("<!-- FEATURE:active START -->\n", encoding="utf-8")
    spec = _spec(other, feature="login", prd="# PRD\n")
    inside = here / "src"
    inside.mkdir()

    edited = str(spec / "prd" / "login-prd.md")
    assert spec_progress.of_session(edited, str(inside))[0]["feature"] == "login"
    assert spec_progress.of_session(str(spec), str(inside))[0]["feature"] == "login"  # as the hook records it
    assert spec_progress.of_session(None, str(inside))[0]["feature"] == "active"
    # A marked feature without a spec keeps its name; a folder without a marker has no feature.
    (here / "CLAUDE.local.md").write_text("<!-- INITIATIVE:idea START -->\n", encoding="utf-8")
    assert spec_progress.of_session(None, str(here))[0] == {"feature": "idea", "stage": None}
    assert spec_progress.of_session(None, str(other))[0] is None
    assert spec_progress.of_session(None, None) == (None, {}, None)
    # The worktree it was edited in has gone: the same spec in a checkout beside it.
    gone = str(tmp_path / "gone" / "docs/features/shop/features/login/prd/login-prd.md")
    assert spec_progress.of_session(gone, str(here))[0]["path"] == str(spec)
    assert spec_progress.spec_folder(str(spec / "raw" / "notes.md")) is None


def test_the_last_change_names_the_feature_before_the_folder_does(tmp_path):
    """A session that looks into another checkout was shown with that checkout's feature."""
    here, other = tmp_path / "here", tmp_path / "other"
    _spec(here, feature="active", prd="# PRD\n")
    (here / "CLAUDE.local.md").write_text("<!-- FEATURE:active START -->\n", encoding="utf-8")
    spec = _spec(other, feature="login", prd="# PRD\n")
    (other / ".git").mkdir(exist_ok=True)
    found, _, checkout = spec_progress.of_session(None, str(here), ("login", str(other)))
    assert found["path"] == str(spec) and checkout == other
    # A worktree that has gone: the feature's spec is in a checkout beside it.
    assert spec_progress.of_session(None, str(here), ("login", str(tmp_path / "gone")))[0]["path"] == str(spec)
    assert spec_progress.of_session(None, str(here), ("new", str(other)))[0] == {"feature": "new", "stage": None}
    edited = str(here / "docs/features/shop/features/active/prd/active-prd.md")
    assert spec_progress.of_session(edited, str(here), ("login", str(other)))[0]["feature"] == "active"


def test_a_single_spec_document_is_shown_and_stands_for_the_design(tmp_path):
    folder = tmp_path / "docs/features/talks/spec"
    folder.mkdir(parents=True)
    (folder / "talks-spec.md").write_text("# Spec\n\n| ID | Question | Answer | Owner | Blocking |\n|---|---|---|---|---|\n"
                                          "| QUES-A | why? | not yet | me | no |\n", encoding="utf-8")
    assert spec_progress.spec_folder(str(folder / "talks-spec.md")) == folder.parent
    found = spec_progress.progress(folder.parent)
    assert [d["type"] for d in found["documents"]] == ["spec"]
    assert found["stage"] == "design" and found["questions"]["total"] == 1


def test_the_rule_file_is_that_of_the_checkout(tmp_path):
    here, other = tmp_path / "here", tmp_path / "other"
    (here / ".git").mkdir(parents=True)
    (here / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (here / "CLAUDE.md").write_text("a\nb\n", encoding="utf-8")
    spec = _spec(other, prd="# PRD\n")
    (other / "AGENTS.local.md").write_text("a\nb\nc\n", encoding="utf-8")
    (here / "src").mkdir()
    assert spec_progress.of_session(None, str(here / "src"))[1] == {"local": None, "name": "CLAUDE.local.md"}
    assert spec_progress.of_session(str(spec), str(here))[1] == {"local": 3, "name": "AGENTS.local.md"}


def test_a_checkout_named_by_the_board_has_its_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "checkouts", {})
    asked = []
    monkeypatch.setattr(live, "live_sessions", lambda: asked.append(1))
    repo = tmp_path / "repo"
    _full(repo)
    page = repo / "docs/book/html/shop/features/login/prd/login-prd.html"
    page.parent.mkdir(parents=True)
    page.write_text("<html><body><h1>PRD</h1></body></html>", encoding="utf-8")
    (repo / "docs/book/html/site.css").write_text("body {}", encoding="utf-8")
    (repo / "secret.txt").write_text("secret", encoding="utf-8")
    client = TestClient(dashboard.app)

    assert client.get("/checkouts/repo/site.css").status_code == 404 and asked  # not named yet; the board was asked
    work = live._work(str(repo / "docs/features/shop/features/login/prd/login-prd.md"), None)
    url = work["spec"]["url"]
    assert url == "/checkouts/repo/shop/features/login/prd/login-prd.html"
    body = client.get(url).text
    assert "<h1>PRD</h1>" in body and 'aria-label="Site"' in body  # with the way back up
    assert client.get("/checkouts/repo/site.css").text == "body {}"
    for outside in ("..%2f..%2f..%2fsecret.txt", "%2e%2e/%2e%2e/%2e%2e/secret.txt", "shop/..%2f..%2f..%2f..%2fsecret.txt"):
        answer = client.get("/checkouts/repo/" + outside)
        assert answer.status_code == 404 and "secret" not in answer.text
    # A second checkout whose folder has the same name gets the folder above into its name.
    assert live._checkout_name(tmp_path / "x" / "repo") == "x-repo"


def test_the_other_forms_of_a_mark(tmp_path):
    """A status line comes before the older 现状; an example, a dropped task and a case that does not apply are left out."""
    plan = ("## IMPL-A — x\n\n**状态：** 已完成 2026-12-13（PR #1）\n\n现状：未开始的部分见下。\n\n## IMPL-B — x\n\n现状：已完成\n\n"
            "## IMPL-C — x\n\nStatus: dropped 2026-12-13 (ARD-B)\n\n## IMPL-D — x\n\n进行中的事很多。\n\n"
            "```\n## IMPL-Z — example\nStatus: todo\n```\n")
    tests = ("| ID | Case |\n|---|---|\n| TST-A | listed first without a result |\n\n| ID | **Result** |\n|---|---|\n"
             "| TST-A | pass 2026-12-13 |\n| TST-B | n/a: no such system |\n\n### TST-C-A — x\n\nResult: pass 2026-12-13\n\n"
             "### TST-C-B — x\n\nResult: fail 2026-12-13: wrong\n")
    found = spec_progress.progress(_spec(tmp_path, **{"impl-plan": plan, "test-plan": tests}))
    assert found["tasks"] == {"total": 3, "done": 2, "doing": 0, "unmarked": 1}
    assert found["tests"] == {"total": 3, "passed": 2, "failed": 1, "unmarked": 0}
    assert found["decisions"] is None  # there is no decision history: not recorded, so not 0
