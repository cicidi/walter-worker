"""`ww purge`: delete all walter-worker data on this machine (DSGN-G, ARD-M, PRD-G).

Uninstalling removes only the software; purge is the second level and runs only
when the user asks. It refuses while a walter-worker plugin or the opencode/cursor
script is installed, because the next session start would rebuild what it deleted.
It also refuses while walter-worker's block is in the user's tmux configuration: what
`ww setup --remove` puts back is kept in our folder (DSGN-T). The same holds while the rule for
Codex is there, which allows a program in our folder (walter-worker-swarm DSGN-AB).

What it deletes, in this order:
    the services (ww.service.remove)
    the walter-worker blocks in the private file of each catalogued project
        (the file and everything outside the blocks stay, byte for byte)
    ~/.local/bin/coworker, only when it is a link to bin/coworker in our folder,
        and ~/.local/bin/ww under the same rule
    our folder, ~/.ww/ or its older name (places.py), and the link between the
        two, last. A ~/.ww that is not ours stays

`ww purge` itself usually runs from that folder, so every module it needs is
imported here, before the folder is deleted; nothing after the delete may import
anything.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import codex_rule, migrate, places, project_files, service, tmux_block
from .analytics.hooks import private_context
from .config import read_project_catalog
from .installer import NAMES, local_link
from .features.worktree import _git, checkouts
from .models import ProjectCatalog

#: walter-worker and what `claude plugin uninstall walter-worker --prune` removes with it.
DEPENDENCIES = ("walter-worker", "the-super-lab", *migrate.IMPORTED)
PLUGINS = (*DEPENDENCIES, "the-super-lab-personal")
SCRIPT = "src/walter-worker/setup/opencode-cursor.sh"

#: Every marked block coworker writes into a private file: the feature block
#: (FEATURE, or an older WW-FEATURE or INITIATIVE), STATIC, the standing rules, the memory snapshot and
#: the wrong-history snapshot. A block counts only with its own END marker and no
#: second START before it: the text after a START left open may be the user's. The
#: blank lines after END go with it.
_START = r"<!-- ((?:WW-FEATURE|FEATURE|INITIATIVE|MEMORY):[^\n]+?|COWORKER:STATIC|COWORKER:RULES|WRONG-HISTORY) START -->"
_BLOCK = re.compile(_START + r"(?:(?!<!-- \1 START -->).)*?<!-- \1 END -->(?:\r?\n)*", re.DOTALL)


class PurgeError(Exception):
    pass


# ── what is installed ───────────────────────────────────────────────────────

def installed_plugins(home: Path) -> list[str]:
    """Keys (name@marketplace) of walter-worker plugins in installed_plugins.json."""
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")
    path = config / "plugins" / "installed_plugins.json"
    plugins = _claude_json(path).get("plugins") or {}
    if not isinstance(plugins, dict):
        raise _unreadable(path, "`plugins` is no mapping")
    return sorted(k for k in plugins if k.split("@")[0] in PLUGINS)


def _unreadable(path: Path, problem: str) -> PurgeError:
    return PurgeError(f"Cannot read {path}: {problem}. It says whether walter-worker is still in use. Fix it and run "
                      "purge again. Nothing was deleted.")


def _claude_json(path: Path) -> dict:
    """A JSON file of Claude Code; {} when there is none. One that cannot be read may say we are in use: refuse."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            return data
        problem = "it is no JSON object"
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        problem = str(exc)
    raise _unreadable(path, problem)


def script_installed(home: Path) -> bool:
    """The opencode/cursor script is installed: its clone, or a skill link into src/ in our folder."""
    if (places.folder() / "src" / "walter-worker" / ".git").exists():
        return True
    return any(places.leads_into(entry, "src")
               for folder in (home / ".config" / "opencode" / "skills", home / ".cursor" / "skills") if folder.is_dir()
               for entry in folder.iterdir())


def blockers(home: Path) -> list[str]:
    """The commands that take out what is still installed, in order; empty when purge may run."""
    names = {k: k.split("@")[0] for k in installed_plugins(home)}
    # First, because it also puts back the status line from before; after `statusline off` it does not.
    cmds = ["ww setup --remove"] if tmux_block.block_there(home) or codex_rule.standing() else []
    # Purge deletes the command that status line runs.
    path = migrate.settings_path(home)
    settings = _claude_json(path)
    if migrate.draws_status_line(settings):
        cmds.append("ww statusline off")
    # The hooks of the install before the plugins: every session would call files that are gone.
    if any(migrate.is_old_hook(h.get("command")) for _, _, h in migrate.hook_entries(settings)):
        cmds.append(f"{shlex.quote(sys.executable)} -m ww.migrate strip-hooks {shlex.quote(str(path))}")
    if "walter-worker" in names.values():
        # --prune also removes the-super-lab and the imported skills, installed as its
        # dependencies; were one installed on its own, the next purge names it.
        cmds.append("claude plugin uninstall walter-worker@walter-worker --prune -y")
        names = {k: n for k, n in names.items() if n not in DEPENDENCIES}
    cmds += [f"claude plugin uninstall {k}" for k in names]
    if script_installed(home):
        cmds.append(f"sh ~/{places.folder().name}/{SCRIPT} uninstall")
    return cmds


# ── what purge deletes ──────────────────────────────────────────────────────

def strip_blocks(text: str) -> tuple[str, list[str]]:
    """The text without coworker's blocks, and the names of the blocks taken out."""
    names: list[str] = []

    def out(block: re.Match) -> str:
        names.append(block.group(1))
        return ""
    return _BLOCK.sub(out, text), names


def local_links(home: Path) -> list[Path]:
    """Our links in ~/.local/bin: coworker and its short name ww (analytics-dashboard ARD-DK)."""
    return [link for name in NAMES if (link := local_link(home, name))]


def _catalog(home: Path) -> ProjectCatalog:
    path = places.folder() / "project.yaml"
    try:
        catalog = read_project_catalog(path)
        problems = catalog.problems
    except Exception as exc:  # any error: refuse, never guess
        problems = [str(exc)]
    if problems:  # a project left out would keep its blocks, and the file that says where it is would be gone
        raise PurgeError(f"Cannot read the project catalog {path}: {'; '.join(problems)}. Fix it and run "
                         "purge again; nothing was deleted.")
    return catalog


def _read_md(path: Path) -> str:
    """The text; bytes that are no UTF-8 come back as they were from _bytes()."""
    return path.read_bytes().decode("utf-8", "surrogateescape")


def _bytes(text: str) -> bytes:
    return text.encode("utf-8", "surrogateescape")


def local_md_blocks(home: Path) -> tuple[list[tuple[Path, list[str]]], list[str]]:
    """Each private file, under either name, of a catalogued project (and its worktrees) that holds blocks, and what stays behind."""
    found: list[tuple[Path, list[str]]] = []
    stays: list[str] = []
    seen: set[Path] = set()
    for project in _catalog(home).projects:
        root = Path(project.local_path).expanduser()
        if (root / ".git").exists() and _git(root, "worktree", "list").returncode:
            stays.append(f"git cannot read {root}, so its worktrees were not looked at")
        for folder in checkouts(root) or [root]:
            if not folder.is_dir():
                stays.append(f"{folder} is not there. If it is on a disk that is not mounted, walter-worker's "
                             "blocks stay in it")
            for f in project_files.private_files(folder):
                if f in seen:
                    continue
                seen.add(f)
                try:
                    text, names = strip_blocks(_read_md(f))
                except OSError as exc:
                    raise PurgeError(f"Cannot read {f}: {exc.strerror}. Its walter-worker blocks would stay, and the file "
                                     "that says where it is would be gone. Nothing was deleted.") from None
                if names:
                    found.append((f, names))
                stays += [f"{f}: the block {name} has no end marker of its own, so it stays; take it out by hand"
                          for name in dict.fromkeys(re.findall(_START, text))]
    return found, stays


def size_of(path: Path) -> int:
    """Bytes under path, links not followed, each file counted once."""
    if path.is_symlink() or not path.is_dir():
        return path.lstat().st_size
    total, seen = 0, set()
    for dirpath, dirnames, filenames in os.walk(path):
        for name in dirnames + filenames:
            try:
                st = os.lstat(os.path.join(dirpath, name))
            except OSError:
                continue
            if (st.st_dev, st.st_ino) not in seen:
                seen.add((st.st_dev, st.st_ino))
                total += st.st_size
    return total


def human(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    size = float(n)
    for unit in ("KB", "MB", "GB", "TB"):
        size /= 1024
        if size < 1024 or unit == "TB":
            break
    return f"{size:.1f} {unit}"


def _services(home: Path, platform: str | None) -> list[Path]:
    try:
        return service.installed_units(home, platform)
    except service.ServiceError:
        return []


@dataclass
class Data:
    path: Path                              # our folder, by the name it has in the home folder
    real: Path                              # where it really is when it is a link
    parts: list[tuple[Path, int]] = field(default_factory=list)


@dataclass
class Plan:
    data: list[Data] = field(default_factory=list)    # one; two when the older name is a folder of its own
    names: list[Path] = field(default_factory=list)   # what only leads to our folder: the link at the older name
    links: list[Path] = field(default_factory=list)   # our links in ~/.local/bin
    services: list[Path] = field(default_factory=list)
    blocks: list[tuple[Path, list[str]]] = field(default_factory=list)
    stays: list[str] = field(default_factory=list)    # what purge does not reach, a line each

    def empty(self) -> bool:
        return not (self.data or self.names or self.links or self.services or self.blocks)


def plan(home: Path, platform: str | None = None) -> Plan:
    """Everything purge would delete. Reads the catalog, so call it before deleting our folder."""
    blocks, stays = local_md_blocks(home)
    p = Plan(links=local_links(home), services=_services(home, platform), blocks=blocks, stays=stays)
    new, old = home / places.FOLDER, home / places.OLD_FOLDER
    p.names = [path for path in (new, old) if places._leads_to_new(path)]
    for path in dict.fromkeys((places.folder(), old)):  # a ~/.ww that is not ours is not among them
        if path not in p.names and os.path.lexists(path):
            p.data.append(_data(path, home))
    return p


def _data(path: Path, home: Path) -> Data:
    data = Data(path, Path(os.path.realpath(path)) if path.is_symlink() else path)
    if data.real != path and data.real in (Path(os.path.realpath(home)), *Path(os.path.realpath(home)).parents):
        raise PurgeError(f"{path} is a link to {data.real}, which holds your home folder; "
                         "purge will not delete it. Nothing was deleted.")
    if data.real.is_dir():
        data.parts = [(c, size_of(c)) for c in sorted(data.real.iterdir())]
    return data


def describe(p: Plan) -> list[str]:
    out = ["ww purge deletes these, and they cannot be restored:", ""]
    for data in p.data:
        where = f" (a link to {data.real})" if data.real != data.path else ""
        out.append(f"  {data.path}/{where}   {human(sum(s for _, s in data.parts))} in all")
        out.append("    This includes the program itself, the local tracker, the backups and the "
                   "Qdrant data. A .env file here goes too; walter-worker does not read it.")
        out += [f"    {c.name}{'/' if c.is_dir() and not c.is_symlink() else ''}   {human(s)}"
                for c, s in data.parts]
    for link in p.names:
        out.append(f"  {link}   {human(size_of(link))}   (the link to ~/{places.FOLDER})")
    for link in p.links:
        out.append(f"  {link}   {human(size_of(link))}   (the link to ~/{places.folder().name}/bin/{link.name})")
    for f in p.services:
        out.append(f"  {f}   {human(size_of(f))}   (service; it is stopped first)")
    for f, names in p.blocks:
        out.append(f"  walter-worker blocks in {f}: {', '.join(names)}   (the rest of the file stays)")
    if p.stays:
        out += ["", "Not reached:"] + [f"  {line}" for line in p.stays]
    return out


# ── deleting ────────────────────────────────────────────────────────────────

def execute(p: Plan, home: Path, platform: str | None = None) -> list[str]:
    """Delete what the plan lists. Returns problems; an empty list means all went."""
    problems: list[str] = []
    if p.services:
        try:
            service.remove(home, platform)
        except service.ServiceError as exc:
            problems.append(f"stopping the services: {exc}")
        for f in p.services:
            if f.exists():
                try:
                    f.unlink()
                except OSError as exc:
                    problems.append(f"{f}: {exc}")
    for f, _ in p.blocks:
        try:
            stripped, names = strip_blocks(_read_md(f))
            if names:
                f.write_bytes(_bytes(stripped))
        except OSError as exc:
            problems.append(f"{f}: {exc}")
    for link in p.links:
        if local_link(home, link.name) != link:   # changed since the plan was shown: no longer ours
            continue
        try:
            link.unlink()
        except OSError as exc:
            problems.append(f"{link}: {exc}")
    for data in p.data:
        _rmtree(data.real, problems)
    for link in [data.path for data in p.data if data.real != data.path] + p.names:
        try:
            link.unlink()
        except OSError as exc:
            problems.append(f"{link}: {exc}")
    return problems


def _rmtree(path: Path, problems: list[str]) -> None:
    """rmtree that records each failure instead of stopping (onerror is deprecated from 3.12)."""
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=lambda _f, p, exc: problems.append(f"{p}: {exc}"))
    else:
        shutil.rmtree(path, onerror=lambda _f, p, info: problems.append(f"{p}: {info[1]}"))


def closing_notes(home: Path, platform: str | None = None) -> list[str]:
    out = ["Issues already posted to GitHub are not deleted; close or delete them on GitHub "
           "if you want them gone.",
           "If you installed the Qdrant program by hand (for example ~/.local/bin/qdrant, or the "
           f"Docker container {service.QDRANT_NAMES[0]} or {service.QDRANT_NAMES[1]}), remove it yourself; purge "
           "does not."]
    out += private_context.left_behind()
    for unit in service.qdrant_units(home):
        out.append(f"The hand-made Qdrant service {unit} is still there. Remove it with: "
                   f"systemctl --user disable --now {unit.stem} && rm {unit}")
    try:
        old = service.handmade(home, platform)
    except service.ServiceError:  # neither Linux nor macOS: walter-worker has no services there
        old = []
    if old:
        out.append("Made by hand and still there, for you to remove, because they call the program that is gone: "
                   + "; ".join(old))
    return out
