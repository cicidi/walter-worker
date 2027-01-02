"""The feature a session works on, and how far that feature's spec has got.

Implements DSGN-CH to DSGN-CL of the analytics-dashboard design (part "live
sessions"). A feature's spec is a folder below docs/features/ that holds one
folder per document type. The documents are read as they are in the session's
own checkout, so work that is neither committed nor published counts. Nothing
is written.

The counts rest on marks in the documents: identifiers such as ARD-B, a
`Status:` line in each task, and a Result column in the table of tests. A task
or a test without its mark is counted apart, not taken as undone.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from .. import project_files
from ..templates.local_claude_md import active_feature

SOFTWARE = ("prd", "design", "impl-plan", "test-plan", "decision-history")
RESEARCH = ("proposal", "synthesis", "judgment-log", "monitoring-plan", "verification")
OLDER = ("spec",)  # one document that holds the requirements and the design, from before the two were parted
KINDS = SOFTWARE + RESEARCH + OLDER
PAGES = Path("docs/book/html")
BUILT_S = 5  # a checkout writes a document and its page in any order; a page older by less is not out of date

_SPEC = re.compile(r"^(/.+/docs/features/.+?)/(?:" + "|".join(KINDS) + r")/[^/]+\.md$")
_CELLS = re.compile(r"(?<!\\)\|")
_RULE = re.compile(r"^\|[\s:|-]+\|?$")
_ANSWERED = re.compile(r"(?:\d{4}-\d\d-\d\d\s*)?(?:decided|answered|closed|resolved|已定|已决定|已回答|已解决|已答|已关闭|不再适用)", re.I)
_TASK = re.compile(r"^(#{2,4}) (~~)?\**(IMPL-[A-Z]+(?:-[A-Z]+)?)\b")
_TEST = re.compile(r"^(#{2,4}) (~~)?\**(TST-[A-Z]+(?:-[A-Z]+)?)\b")
_HEADING = re.compile(r"^(#{1,6}) ")
_STATUS = re.compile(r"^[\s*>-]*(?:status|状态)[\s*]*[:：][\s*]*(.+)", re.I)
_STATUS_BEFORE = re.compile(r"现状[：:]\s*(.+)")  # how plans said it before the status line
_FENCE = re.compile(r"(?ms)^(```|~~~).*?^\1[^\n]*$")  # an example is no task
_RESULT = re.compile(r"^[\s*>-]*(?:result|结果)[\s*]*[:：][\s*]*(.+)", re.I)
# The first word of a mark, and what it means. The failures stand first: 未通过 holds 通过.
_TASK_WORDS = (("done", ("done", "已完成", "完成")), ("doing", ("in progress", "进行中")),
               ("todo", ("todo", "not started", "未开始", "还没做")), ("dropped", ("dropped", "不做")))
_TEST_WORDS = (("failed", ("fail", "失败", "未通过", "不通过")), ("passed", ("pass", "通过")),
               ("todo", ("not run", "未跑", "没跑")), ("dropped", ("n/a", "不适用")))

_read: dict[Path, tuple] = {}  # spec folder → (its files as they were when read, what was counted)


def spec_folder(path: str) -> Path | None:
    """The spec folder a document is in. None for a file that is no spec document."""
    found = _SPEC.match(path or "")
    return Path(found[1]) if found else None


def checkout_of(folder: Path) -> Path:
    """The top of the repository a folder is in, or the folder itself. A folder .git without HEAD is none, as for git."""
    for at in (folder, *folder.parents):
        if os.path.isfile(at / ".git") or os.path.lexists(at / ".git" / "HEAD"):  # os.path: a .git that cannot be entered is none, no error
            return at
    return folder


def _root(spec: Path) -> Path:
    """The folder that holds docs/features/ for a spec folder."""
    text = str(spec)
    return Path(text[:text.index("/docs/features/")])


def _beside(checkout: Path) -> list[Path]:
    """The checkouts in the same folder as this one, the main one first: its .git is a folder."""
    return [git.parent for git in sorted(checkout.parent.glob("*/.git"), key=lambda git: (not git.is_dir(), git))]


def _standing(spec: Path, here: Path | None) -> Path | None:
    """The spec folder itself, or the same one elsewhere when its checkout has gone.

    A worktree is renamed, or removed after its branch is merged. Its documents
    are then in the session's own checkout or in one beside the old worktree.
    The main checkout, whose .git is a folder, is looked in before the others.
    """
    if spec.is_dir():
        return spec
    root = _root(spec)
    return next((at / spec.relative_to(root) for at in ([here] if here else []) + _beside(root)
                 if (at / spec.relative_to(root)).is_dir()), None)


def _active(checkout: Path) -> str | None:
    """The feature `ww feature activate` wrote into the checkout's private file."""
    return active_feature(project_files.feature_text(checkout))


def named(checkout: Path, feature: str) -> Path | None:
    """The spec folder of that name, the one nearest the top."""
    base = checkout / "docs" / "features"
    folders = [base / feature, *base.glob(f"*/features/{feature}"), *base.glob(f"*/features/*/features/{feature}")]
    return next((f for f in folders if any((f / kind).is_dir() for kind in KINDS)), None)


def _lines(path: Path) -> int | None:
    try:
        return len(path.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return None


def _meaning(text: str | None, words) -> str | None:
    said = (text or "").strip(" *`").lower()
    return next((meaning for meaning, starts in words if said.startswith(starts)), None)


def _rows(text: str):
    """Every row of every table, as (the header's cells, the row's cells)."""
    header, before = [], ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("|"):
            if _RULE.match(line):
                header = [c.strip(" *").lower() for c in _CELLS.split(before.strip("|"))]
            elif header:
                yield header, [c.strip() for c in _CELLS.split(line.strip("|"))]
        else:
            header = []
        before = line


def _sections(text: str, heading: re.Pattern):
    """Every section whose heading matches, as (the match, the lines below it)."""
    found, body, depth = None, [], 0
    for line in text.splitlines():
        level = _HEADING.match(line)
        if level and (not found or len(level[1]) <= depth or heading.match(line)):
            if found:
                yield found, body
            found, body, depth = heading.match(line), [], len(level[1])
        elif found:
            body.append(line)
    if found:
        yield found, body


def _identifier(cell: str, prefix: str) -> tuple[str, bool] | None:
    """The identifier a row starts with, and whether the row is struck."""
    found = re.match(r"(~~)?[\s*\[]*(~~)?(" + prefix + r"-[A-Z]+(?:-[A-Z]+)?)\b", cell)
    return (found[3], bool(found[1] or found[2])) if found else None


def _tally(marks: dict[str, str | None], *names: str) -> dict[str, int]:
    values = [mark for mark in marks.values() if mark != "dropped"]  # given up, so nothing is left to do
    return {"total": len(values), **{name: values.count(name) for name in names}, "unmarked": values.count(None)}


def _count(texts: dict[str, str]) -> dict:
    """The counts of DSGN-CJ, from the text of each document type."""
    texts = {kind: _FENCE.sub("", text) for kind, text in texts.items()}
    decisions = {}
    for kind, prefix in (("decision-history", "ARD"), ("judgment-log", "KJ")):
        for _, cells in _rows(texts.get(kind, "")):
            if found := _identifier(cells[0], prefix):
                decisions.setdefault(*found)
    questions = {}
    for text in texts.values():
        for _, cells in _rows(text):
            found = _identifier(cells[0], "QUES")
            if found and len(cells) >= 4:
                closed = found[1] or bool(_ANSWERED.match(cells[2].strip(" *`")))
                blocks = cells[-1].strip(" *").lower().startswith(("yes", "是"))
                questions.setdefault(found[0], "answered" if closed else "blocking" if blocks else "open")
    tasks = {}
    for found, body in _sections(texts.get("impl-plan", ""), _TASK):
        if not found[2]:
            said = next((m[1] for form in (_STATUS, _STATUS_BEFORE) for line in body if (m := form.search(line))), None)
            tasks[found[3]] = tasks.get(found[3]) or _meaning(said, _TASK_WORDS)
    tests = {}
    for header, cells in _rows(texts.get("test-plan", "")):
        if (found := _identifier(cells[0], "TST")) and not found[1]:
            at = next((i for i, name in enumerate(header) if name in ("result", "结果")), None)
            said = cells[at] if at is not None and at < len(cells) else None
            tests[found[0]] = tests.get(found[0]) or _meaning(said, _TEST_WORDS)
    for found, body in _sections(texts.get("test-plan", ""), _TEST):
        if not found[2]:
            said = next((m[1] for line in body if (m := _RESULT.match(line))), None)
            tests[found[3]] = tests.get(found[3]) or _meaning(said, _TEST_WORDS)
    answered = list(questions.values())
    return {
        "decisions": list(decisions.values()).count(False) if {"decision-history", "judgment-log"} & set(texts) else None,
        "questions": {"total": len(answered), "answered": answered.count("answered"),
                      "blocking": answered.count("blocking")},
        "tasks": _tally(tasks, "done", "doing"),
        "tests": _tally(tests, "passed", "failed"),
    }


def stage(kinds, counts: dict) -> str:
    """The stage a feature has reached: the first row of DSGN-CJ's table that applies."""
    tasks, tests = counts["tasks"], counts["tests"]
    if any(kind in RESEARCH for kind in kinds):
        return "research"
    if not {"design", "spec"} & set(kinds):
        return "requirements"
    if "impl-plan" not in kinds:
        return "design"
    if not tasks["done"] and not tasks["doing"]:
        return "design" if counts["questions"]["blocking"] else "planned"
    if tasks["done"] < tasks["total"]:
        return "building"
    return "done" if tests["total"] and tests["passed"] == tests["total"] else "testing"


def progress(spec: Path) -> dict | None:
    """A spec folder's documents, counts and stage. None when it holds no document."""
    root = _root(spec)
    files, seen = {}, []
    for kind in KINDS:
        for path in sorted((spec / kind).rglob("*.md")):
            if "raw" in path.relative_to(spec).parts:
                continue
            page = root / PAGES / path.relative_to(root / "docs" / "features").with_suffix(".html")
            try:
                written = path.stat().st_mtime
            except OSError:
                continue  # removed while the folder was being read
            built = page.stat().st_mtime if page.is_file() else None
            files.setdefault(kind, []).append((path, page, written, built))
            seen.append((path, written, built))
    if not files:
        return None
    if _read.get(spec, (None,))[0] == seen:
        return _read[spec][1]
    texts, documents = {}, []
    for kind, entries in files.items():
        parts = [path.read_text(encoding="utf-8", errors="replace") for path, *_ in entries]
        texts[kind] = "\n\n".join(parts)
        # The entry file is named after the feature; the others are its parts.
        entries = sorted(entries, key=lambda e: (e[0].name != f"{spec.name}-{kind}.md", e[0].name))
        page = next((str(e[1].relative_to(root / PAGES)) for e in entries if e[3] is not None), None)
        documents.append({"type": kind, "lines": sum(len(p.splitlines()) for p in parts), "page": page,
                          "file": str(entries[0][0].relative_to(root)),
                          # Out of date: a file has no page, or was changed after its page was built.
                          "stale": any(at is None or written > at + BUILT_S for *_, written, at in entries)})
    any_page = any(at is not None for *_, at in seen)
    for document in documents:
        document["stale"] = any_page and document["stale"]
    counts = _count(texts)
    found = {
        "feature": spec.name,
        "path": str(spec),
        "stage": stage(files, counts),
        "documents": documents,
        **counts,
        "stale": any(d["stale"] for d in documents),
    }
    _read[spec] = (seen, found)
    return found


def of_session(edited: str | None, cwd: str | None, worked: tuple[str, str] | None = None,
               captured: str | None = None) -> tuple[dict | None, dict, Path | None]:
    """The feature a session works on, the length of its rule files, and its checkout.

    `edited` is the spec document or spec folder the session wrote to last. It
    names the feature first; `worked`, the feature and the checkout of the last
    file it changed, comes next, and the marker in its folder last (DSGN-CH).
    """
    here = checkout_of(Path(cwd)) if cwd else None
    spec = None
    if edited and "/docs/features/" in edited:
        spec = _standing(spec_folder(edited) or Path(edited), here)
    name = None
    if not spec and worked:
        name, at = worked[0], Path(worked[1])
        # The checkout can be gone: a worktree is removed once its branch is merged.
        places = [at, *([here] if here else []), *_beside(at)]
        spec = next((found for place in places if (found := named(place, name))), None)
        here = at if at.is_dir() else here
    elif not spec and here:
        name = _active(here) if captured is None else captured
        spec = named(here, name) if name else None
    checkout = _root(spec) if spec else here
    found = progress(spec) if spec else None
    if not found and name:
        found = {"feature": name, "stage": None}
    private = Path(project_files.named(checkout)) if checkout else None
    rules = {"local": _lines(private), "name": private.name} if private else {}
    return found, rules, checkout
