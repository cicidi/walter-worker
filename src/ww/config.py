from __future__ import annotations
import errno
import fcntl
import glob
import logging
import os
import re
import sys
import time
import uuid
from contextlib import contextmanager, suppress
from functools import lru_cache
from pathlib import Path
from typing import Any, TextIO
import click
import yaml
from pydantic import ValidationError
from . import places
from .models import CoworkerConfig, FeatureConfig, ProjectCatalog, ProjectEntry

logger = logging.getLogger(__name__)

GLOBAL_DIR = places.folder()
GLOBAL_CONFIG = GLOBAL_DIR / "coworker.yaml"
PROJECT_CONFIG_NAME = "coworker.yaml"


def find_project_config() -> Path | None:
    """Walk up from cwd to the nearest coworker.yaml in a .ww/ or, after it, a folder of the old name.

    The home folder is no project: the file there is the global one.
    """
    return next(places.project_files(PROJECT_CONFIG_NAME, stop=Path.home()), None)


def project_config_here(project: Path) -> Path:
    """The coworker.yaml of this one project, or where to make it: in .ww/, or beside what its old folder holds.

    In the home folder it is the user's own file.
    """
    project = project.resolve()
    if project == Path.home().resolve():
        return places.folder() / PROJECT_CONFIG_NAME
    found = next(places.project_files(PROJECT_CONFIG_NAME, project, stop=project.parent), None)
    kept = next((name for name in places.FOLDERS if (project / name).is_dir()), places.FOLDER)
    return found or project / kept / PROJECT_CONFIG_NAME


def load_config(path: Path) -> CoworkerConfig:
    with open(path) as f:
        data = yaml.safe_load(f) or {}
    return CoworkerConfig(**data)


def load_global_config() -> CoworkerConfig | None:
    if GLOBAL_CONFIG.exists():
        return load_config(GLOBAL_CONFIG)
    return None


def opencode_enabled() -> bool:
    """Whether this machine turned on OpenCode support (opencode.enabled in the global coworker.yaml)."""
    config = load_global_config()
    return bool(config and config.opencode.enabled)


def load_project_config() -> CoworkerConfig | None:
    path = find_project_config()
    if path:
        return load_config(path)
    return None


def merged_config() -> CoworkerConfig:
    """Project config overrides global config."""
    base = load_global_config() or CoworkerConfig()
    project = load_project_config()
    if not project:
        return base

    # merge: project MCP + skills append to global, project permissions override
    merged = base.model_copy(deep=True)
    for skill in merged.skills:
        skill.base = GLOBAL_CONFIG.parent

    # add project MCP servers (deduplicate by name)
    existing_names = {s.name for s in merged.mcp}
    for server in project.mcp:
        if server.name not in existing_names:
            merged.mcp.append(server)
        else:
            # project overrides global for same-name server
            merged.mcp = [server if s.name == server.name else s for s in merged.mcp]

    # add project skills (deduplicate by name)
    existing_skills = {s.name for s in merged.skills}
    for skill in project.skills:
        if skill.name not in existing_skills:
            merged.skills.append(skill.model_copy(update={"base": find_project_config().parents[1]}))

    # project permissions override global
    if project.permissions.allow:
        merged.permissions.allow = project.permissions.allow
    if project.permissions.deny:
        merged.permissions.deny = project.permissions.deny

    return merged


def write_whole(path: Path, text: str, like: Path | None = None, tmp: Path | None = None, new_mode: int = 0o666) -> None:
    """Write a file in one step: when that fails, what stood there is as it was. A link stays one, and the mode and the
    group stay. A new file gets `new_mode`, less what the umask takes.

    With `like` the file has to be new: FileExistsError when there is one, also one that came a moment ago, and nobody
    may read it who may not read `like`. `tmp` is where it is written first; only a caller that nobody else can be
    beside gives a name of its own, to clear away what a killed run left. The other names are cleared a minute later.
    """
    path = path.resolve()  # it may be a link into the user's own dotfiles
    if not like and path.exists() and not os.access(path, os.W_OK):
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(path))
    _clear_unfinished(path)
    tmp = tmp or path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    model = like or path
    was = model.stat() if model.exists() else None
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, new_mode if was is None else 0o600)
    try:
        with open(fd, "w", encoding="utf-8") as out:
            if was:  # before the text: a killed run leaves nothing that others may read
                _same_rights(fd, was, 0o600 if like else 0)
            out.write(text)
        if like:
            os.link(tmp, path)
        else:
            os.replace(tmp, path)
    finally:
        with suppress(OSError):
            tmp.unlink()


def _same_rights(fd: int, was: os.stat_result, more: int) -> None:
    mode = was.st_mode & 0o777 | more
    if os.fstat(fd).st_gid != was.st_gid:
        try:
            os.fchown(fd, -1, was.st_gid)
        except OSError:  # not a group of this user: the one it has now may do what everybody may
            mode &= 0o707 | (mode & 0o007) << 3
    os.fchmod(fd, mode)


def _clear_unfinished(path: Path) -> None:
    """Remove what killed runs left. A younger one can belong to another ww that is writing at this moment."""
    for left in path.parent.glob(f".{glob.escape(path.name)}.{'[0-9a-f]' * 8}.tmp"):
        with suppress(OSError):
            if time.time() - left.stat().st_mtime > 60:
                left.unlink()


def _yaml(data: Any) -> str:
    return yaml.dump(data, default_flow_style=False, allow_unicode=True)


def save_config(config: CoworkerConfig, path: Path) -> None:
    places.mkdir(path.parent)
    write_whole(path, _yaml(config.model_dump(exclude_none=True)))


# ── Skill Discovery ──────────────────────────────────────────────────────────

SKILL_NAME_RULE = "the name of a skill holds small letters, digits and dashes only, and starts with a letter or a digit"


def valid_skill_name(name: str) -> bool:
    return re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) is not None


def leaves_folder(name: str) -> bool:
    """Whether a file or folder of this name would lie somewhere else than in the folder it is put in."""
    return name in ("", ".", "..") or "/" in name


def discover_project_skills(project_root: Path) -> list:
    """Scan project_root/skills/*/SKILL.md and return Skill objects."""
    from .models import Skill

    skills_dir = project_root / "skills"
    if not skills_dir.is_dir():
        return []

    found: list[Skill] = []
    for skill_dir in sorted(skills_dir.iterdir()):
        if not skill_dir.is_dir():
            continue
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            continue
        try:
            name, description = _parse_skill_frontmatter(skill_md)
            if name:
                found.append(Skill(
                    name=name,
                    path=f"skills/{skill_dir.name}",
                    description=description or f"Project skill: {name}",
                    enabled=True,
                ))
        except Exception:
            logger.warning("Failed to parse skill: %s", skill_md, exc_info=True)

    return found


def _parse_skill_frontmatter(skill_md: Path) -> tuple[str | None, str | None]:
    """Parse name and description from SKILL.md YAML frontmatter."""
    content = skill_md.read_text()
    # Extract YAML frontmatter between --- markers
    if not content.startswith("---"):
        return None, None
    end = content.find("---", 3)
    if end == -1:
        return None, None
    try:
        fm = yaml.safe_load(content[3:end])
    except yaml.YAMLError:
        return None, None
    if not isinstance(fm, dict):
        return None, None
    return fm.get("name"), fm.get("description")


# The two IDE command directories install.sh keeps identical in project mode —
# its step 11 mirrors the first into the second. Writing to only the first left
# OpenCode, and anything else reading that directory, without the project's
# skills.
PROJECT_IDE_COMMAND_DIRS = (".claude/commands", ".opencode/instructions")


def install_project_skills(project_root: Path) -> int:
    """Install project skills into both IDE command directories.

    Returns the number of skills installed.
    """
    skills = discover_project_skills(project_root)
    if not skills:
        return 0

    installed = 0
    for skill in skills:
        src = project_root / skill.path / "SKILL.md"
        if not src.exists():
            continue
        if leaves_folder(skill.name):
            logger.warning("Skill not installed, its name is a path: %s in %s", skill.name, src)
            continue

        targets = [
            project_root / rel / f"{skill.name}.md"
            for rel in PROJECT_IDE_COMMAND_DIRS
        ]
        # Skip only when every target already has it, so a skill installed
        # before the second directory existed still gets mirrored.
        pending = [dst for dst in targets if not dst.exists()]
        if not pending:
            continue

        content = src.read_text()
        for dst in pending:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(content)
        installed += 1
        logger.info(
            "Installed skill: %s -> %s",
            skill.name,
            ", ".join(str(d.parent.relative_to(project_root)) for d in pending),
        )

    return installed


# ── Project Catalog ─────────────────────────────────────────────────────────

PROJECT_CATALOG_PATH = GLOBAL_DIR / "project.yaml"


class CatalogError(click.ClickException):
    """The whole catalog cannot be read. In a command the message is printed without a stack trace."""


def _catalog_data(path: Path) -> list[Any]:
    text, line, reason = "", 0, ""
    try:
        text = path.read_text(encoding="utf-8")
        data = yaml.safe_load(text) or {}
    except UnicodeDecodeError as e:
        line, reason = e.object[:e.start].count(b"\n") + 1, "this is no UTF-8 text"
    except yaml.reader.ReaderError as e:
        line, reason = text[:e.position].count("\n") + 1, "a character that YAML does not allow"
    except yaml.MarkedYAMLError as e:
        line, reason = e.problem_mark.line + 1 if e.problem_mark else 1, e.problem or "not readable"
    if reason:
        raise CatalogError(f"The project catalog {path} is no valid YAML, line {line}: {reason}")
    entries = (data.get("projects") or []) if isinstance(data, dict) else data
    if not isinstance(data, dict) or not isinstance(entries, list):
        raise CatalogError(f"The project catalog {path} has no list of projects under `projects:`")
    return entries


def read_project_catalog(path: Path) -> ProjectCatalog:
    """The catalog in `path`. A project that is written wrongly costs only itself (core-cli PRD-AA)."""
    catalog = ProjectCatalog()
    for number, entry in enumerate(_catalog_data(path) if path.exists() else [], 1):
        try:
            catalog.projects.append(ProjectEntry.model_validate(entry))
        except ValidationError as e:
            name = entry.get("name") if isinstance(entry, dict) else None
            what = "; ".join(f"field '{'.'.join(map(str, p['loc']))}': {p['msg']}" if p["loc"] else p["msg"]
                             for p in e.errors())
            catalog.wrong.append(entry)
            catalog.problems.append(f"{path}: project {repr(name) if isinstance(name, str) else f'entry {number}'} "
                                    f"cannot be read and is left out; it stays in the file. {what}")
    return catalog


@lru_cache(maxsize=None)
def _tell(problem: str) -> None:
    """Once in a process: a command reads the catalog several times, and the dashboard every few seconds."""
    print(problem, file=sys.stderr)


def load_project_catalog() -> ProjectCatalog:
    catalog = read_project_catalog(PROJECT_CATALOG_PATH)
    for problem in catalog.problems:
        _tell(problem)
    return catalog


#: How long a command waits for another one that holds the catalog or the settings, in seconds.
LOCK_PATIENCE = 30


class NotTaken(Exception):
    """A lock that could not be had; the message says why, and that nothing was changed. `busy`: another program holds it."""

    def __init__(self, text: str, busy: bool = False):
        super().__init__(text)
        self.busy = busy


def take_lock(path: Path, patience: float, tell: bool = True) -> TextIO:
    """The lock file, held until it is closed. `tell`: say so once when another program has it."""
    try:
        places.mkdir(path.parent)
        lock = open(path, "a")  # not "w": that would empty a file it is a link to
    except OSError as error:
        raise NotTaken(f"{path} cannot be opened: {error.strerror}. Nothing was changed.") from None
    try:
        _wait_for(lock, path, patience, tell)
    except BaseException:
        lock.close()
        raise
    return lock


@contextmanager
def catalog_alone():
    """Hold it from reading the catalog to writing it: otherwise the slower of two commands drops what the other wrote."""
    try:
        lock = take_lock(GLOBAL_DIR / ".project.yaml.lock", LOCK_PATIENCE)
    except NotTaken as error:
        raise CatalogError(str(error)) from None
    with lock:
        yield


def _wait_for(lock: TextIO, path: Path, patience: float, tell: bool) -> None:
    end, told = time.monotonic() + patience, not tell
    while True:
        try:
            return fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if time.monotonic() > end:
                raise NotTaken(f"Another ww still holds {path}. Nothing was changed. Try again later.", busy=True) from None
        except OSError as error:
            raise NotTaken(f"{path} cannot be locked: {error.strerror}. Nothing was changed.") from None
        if not told:
            print(f"Waiting for another ww that holds {path} ...", file=sys.stderr)
            told = True
        time.sleep(0.1)


def save_project_catalog(catalog: ProjectCatalog) -> None:
    places.mkdir(GLOBAL_DIR)
    data = catalog.model_dump(exclude_none=True)
    data["projects"] += catalog.wrong
    try:
        write_whole(PROJECT_CATALOG_PATH, _yaml(data))
    except OSError as error:
        raise CatalogError(f"{PROJECT_CATALOG_PATH} cannot be written and stays as it was: {error.strerror}") from None


# ── Feature (global) ──────────────────────────────────────────────────────

FEATURES_DIR = GLOBAL_DIR / "features"
# Pre-rename location. Still resolved so that upgrading the tool does not orphan
# an existing data directory; scripts/migrate_features.py moves it across.
# Deprecated, remove after 0.2.0 together with that script.
LEGACY_FEATURES_DIR = GLOBAL_DIR / "initiatives"
#: Kebab-case feature names. The one definition: features/manager.py
#: imported its own copy of this pattern, so the rule that decides what a
#: feature may be called existed twice and could drift.
FEATURE_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def _features_dir() -> Path:
    """Feature config directory, honouring the pre-rename location.

    Reads *and* writes follow the legacy directory while it is the only one
    present, so an unmigrated machine neither loses data nor splits it across
    two trees. Once features/ exists, it wins.
    """
    if not FEATURES_DIR.exists() and LEGACY_FEATURES_DIR.exists():
        return LEGACY_FEATURES_DIR
    places.mkdir(FEATURES_DIR)
    return FEATURES_DIR


def _validate_feature_name(name: str) -> str:
    if not name or not FEATURE_NAME_RE.match(name):
        raise ValueError(
            f"Invalid feature name: {name!r}. "
            f"Must be kebab-case (e.g. 'my-project')."
        )
    return name


def _safe_feature_path(name: str) -> Path:
    return _features_dir() / f"{_validate_feature_name(name)}.yaml"


def list_features() -> list[FeatureConfig]:
    d = _features_dir()
    results = []
    for f in sorted(d.glob("*.yaml")):
        try:
            with open(f) as fh:
                data = yaml.safe_load(fh) or {}
            results.append(FeatureConfig(**data))
        except Exception as e:
            results.append(
                FeatureConfig(name=f.stem, description=f"[error: {e}]")
            )
    return results


def load_feature(name: str) -> FeatureConfig | None:
    path = _safe_feature_path(name)
    if not path.exists():
        return None
    with open(path) as f:
        data = yaml.safe_load(f) or {}
    return FeatureConfig(**data)


def save_feature(config: FeatureConfig) -> None:
    path = _safe_feature_path(config.name)
    try:
        write_whole(path, _yaml(config.model_dump(exclude_none=True)))
    except OSError as error:
        raise click.ClickException(f"{path} cannot be written, nothing was changed: {error.strerror}") from None


def feature_path(name: str) -> Path:
    return _safe_feature_path(name)


def feature_exists(name: str) -> bool:
    return _safe_feature_path(name).exists()
