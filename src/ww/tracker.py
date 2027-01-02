"""Where tracker items go (DSGN-E).

The order, first match wins:

1. a `tracker:` line in the project's private file, then in ~/.claude/CLAUDE.md
   (the owner's existing machines name their tracker there);
2. the `tracker_repo` option, when the repository is private and `gh` is logged in;
3. otherwise the local folder ~/.ww/tracker/<feature>/ (map.md and
   issues/NN-<slug>.md), with a message for the user when the option was refused.

Every GitHub item a machine creates carries its `host:<name>` label (ww.machine).
`ww tracker resolve` prints the decision as JSON for the skills.
"""

from __future__ import annotations

import fcntl
import json
import re
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from . import places, project_files, settings
from .config import FEATURE_NAME_RE
from .machine import host_label
from .options import read_options

LINE = re.compile(r"(?m)^tracker:[ \t]*(\S+)[ \t]*(?:#.*)?\r?$")
# A comment or a code block that begins a line: what stands in it is switched off, or an example.
NOT_MEANT = re.compile(r"(?ms)^<!--.*?-->|^ {0,3}(```|~~~).*?^ {0,3}\1")
REPO = re.compile(r"^[\w.-]+/[\w.-]+$")
VISIBILITY_TTL = 24 * 3600
GH_TIMEOUT = 5
CONFIGURE = "/plugin configure walter-worker@walter-worker"


@dataclass(frozen=True)
class Tracker:
    kind: str        # github, jira or local
    repo: str        # owner/repo for github, else ""
    path: str        # the local tracker root, ~/.ww/tracker
    host_label: str  # host:<machine name>
    source: str      # project-settings, project, settings, global-claude-md, option or default
    message: str     # for the user, or ""


def root() -> Path:
    return places.folder() / "tracker"


def _gh(*args: str, timeout: float = GH_TIMEOUT, cwd: str | None = None) -> str:
    r = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=timeout, cwd=cwd)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300] or "gh failed")
    return r.stdout


def _line(checkout: str) -> tuple[str, str] | None:
    """(source, value) of the first `tracker:` line, or None."""
    said = [("project", text) for _, text in project_files.private_texts(checkout)]
    with suppress(OSError):
        said.append(("global-claude-md", (Path.home() / ".claude" / "CLAUDE.md").read_text(encoding="utf-8-sig", errors="replace")))
    return next(((source, found[1]) for source, text in said if (found := LINE.search(NOT_MEANT.sub("", text)))), None)


def line_in(path: Path) -> str:
    """The value of the `tracker:` line in this file, or ""."""
    try:
        found = LINE.search(NOT_MEANT.sub("", path.read_text(encoding="utf-8-sig", errors="replace")))
    except OSError:
        return ""
    return found[1] if found else ""


def named_in(line: str) -> tuple[str, str]:
    """The kind and the repository that a `tracker:` line names. A checkout of its own is not looked for."""
    kind, _, repo = line.partition(":")
    if line in ("github", "jira", "local") or kind == "github" and REPO.match(repo):
        return kind, repo
    return "local", ""


def of_machine() -> tuple[str, str] | None:
    """What the machine's own `tracker:` line names, or None. It counts after the user's settings file."""
    line = line_in(Path.home() / ".claude" / "CLAUDE.md")
    return named_in(line) if line else None


def _own_repo(checkout: str) -> str:
    """owner/repo of the checkout on GitHub, or "" when it is not known."""
    try:
        return _gh("repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner", cwd=checkout).strip()
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        return ""


def logged_in() -> bool:
    """Whether gh has a token for github.com. Reads the stored token only: no network."""
    try:
        _gh("auth", "token", "--hostname", "github.com")
        return True
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        return False


def _visibility_cache() -> Path:
    return places.folder() / "tracker-visibility.json"


def visibility(repo: str, now: float | None = None) -> str:
    """PRIVATE, PUBLIC or INTERNAL; "" when it cannot be read.

    A private result is kept for a day, so a session start does not always wait on the
    network. Any other result is asked again next time, so a repository made private
    is used at once.
    """
    now = time.time() if now is None else now
    path = _visibility_cache()
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))
        cache = cache if isinstance(cache, dict) else {}
    except (OSError, ValueError):
        cache = {}
    kept = cache.get(repo)
    if isinstance(kept, dict) and isinstance(kept.get("at"), (int, float)) and 0 <= now - kept["at"] < VISIBILITY_TTL:
        return str(kept.get("visibility") or "")
    try:
        seen = str(json.loads(_gh("repo", "view", repo, "--json", "visibility"))["visibility"]).upper()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return ""
    if seen == "PRIVATE":
        cache[repo] = {"visibility": seen, "at": now}
    else:
        cache.pop(repo, None)
    try:
        places.mkdir(path.parent)
        path.write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        pass
    return seen


def _from_line(value: str, checkout: str) -> tuple[str, str, str]:
    """(kind, repo, message) for the value of a `tracker:` line."""
    kind, repo = named_in(value)
    if value == "github":
        return kind, _own_repo(checkout), ""
    if repo or value == kind:
        return kind, repo, ""
    return "local", "", (f"The line 'tracker: {value}' names no tracker walter-worker knows (github, "
                         f"github:<owner>/<repo>, jira, local); tracker items stay in {root()}.")


def _named(checkout: str) -> tuple[str, str, str] | None:
    """(source, kind, repo) when walter-worker.json names the tracker (ww/settings.py), else None.

    A project's own file is asked before its `tracker:` line; the user's file
    after that line and before every older place.
    """
    kind, repo = settings.find("tracker.type", checkout), settings.find("tracker.project", checkout)
    layers = {kind.layer, repo.layer}
    if "project" in layers:
        source = "project-settings"
    elif "user" in layers:
        source = "settings"
    else:
        return None
    # A repository named with no type means GitHub: nothing else takes one.
    name = kind.value if kind.layer in ("project", "user") else "github"
    return source, name, repo.value if name == "github" else ""


def resolve(checkout: str) -> Tracker:
    """Where the tracker items of the checkout go. Makes no gh call when the answer is local by default."""
    label, path = host_label(), str(root())
    found, named = _line(checkout), _named(checkout)
    if named and (named[0] == "project-settings" or not (found and found[0] == "project")):
        source, kind, repo = named
        if kind != "github":
            return Tracker(kind, "", path, label, source, "")
        if not repo:
            return Tracker("github", _own_repo(checkout), path, label, source, "")
        where, how = f"The setting tracker.project '{repo}'", "in walter-worker.json (ww config show)"
    elif found:
        kind, repo, message = _from_line(found[1], checkout)
        return Tracker(kind, repo, path, label, found[0], message)
    else:
        source, repo = "option", read_options(places.folder() / "coworker.yaml").tracker_repo
        if not repo:
            return Tracker("local", "", path, label, "default", "")
        where, how = f"The tracker_repo option '{repo}'", f"with {CONFIGURE}"

    def local(message: str) -> Tracker:
        return Tracker("local", "", path, label, source, message)

    if not REPO.match(repo):
        return local(f"{where} is not owner/repo, so tracker items stay in {path}. Fix it {how}.")
    if not logged_in():
        return local(f"gh is not logged in, so tracker items stay in {path} for this session, not in {repo}. "
                     "Run gh auth login to use the repository.")
    seen = visibility(repo)
    if seen != "PRIVATE":
        why = f"is {seen.lower()}" if seen else "has a visibility that could not be read"
        return local(f"The tracker repository {repo} {why}. Only a private repository is used, so tracker items "
                     f"stay in {path}. Make it private, or name a private one {how}.")
    return Tracker("github", repo, path, label, source, "")


# ── the local folder ────────────────────────────────────────────────────────


def feature_dir(feature: str) -> Path:
    if not FEATURE_NAME_RE.match(feature):
        raise ValueError(f"not a feature name: {feature!r}")
    return root() / feature


def map_path(feature: str) -> Path:
    return feature_dir(feature) / "map.md"


@contextmanager
def appending(path: Path, title: str) -> Iterator[TextIO]:
    """The file opened to add to its end, locked: several sessions can write at the same time."""
    places.mkdir(path.parent)
    with open(path, "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        if f.seek(0, 2) == 0:
            f.write(f"# {title}\n")
        yield f


def append_handoff(feature: str, text: str) -> Path:
    """Append a handoff, which carries its time line, to the feature's map.md, as a comment on the map issue would be."""
    path = map_path(feature)
    with appending(path, feature) as f:
        f.write(f"\n{text.rstrip()}\n")
    return path
