from __future__ import annotations
import copy
import fcntl
import json
import os
import shutil
import re
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import click

from ..config import leaves_folder, write_whole
from ..models import CoworkerConfig, ProjectCatalog, FeatureConfig
from ..templates.local_claude_md import MARKER_DIALECT, active_feature
from .. import backup, places, project_files

if TYPE_CHECKING:
    from ..rules import Rule

CLAUDE_GLOBAL_DIR = Path.home() / ".claude"
CLAUDE_GLOBAL_SETTINGS = CLAUDE_GLOBAL_DIR / "settings.json"
CLAUDE_GLOBAL_SKILLS = CLAUDE_GLOBAL_DIR / "skills"
CLAUDE_GLOBAL_MCP = Path.home() / ".claude.json"
# walter-worker's own skills, in the repo next to src/. Absent when the package
# is installed from a wheel; sync then installs the central copies as they are.
BUNDLED_SKILLS = Path(__file__).resolve().parents[3] / "skills"

STATIC_START = "<!-- COWORKER:STATIC START -->"
STATIC_END = "<!-- COWORKER:STATIC END -->"
FEATURE_MARKER_RE = re.compile(
    rf"<!-- {MARKER_DIALECT}:.*? START -->.*?<!-- {MARKER_DIALECT}:.*? END -->",
    re.DOTALL,
)


def _resolve_local_md(project_dir: Path | None) -> Path:
    try:
        return project_files.private_file_for_writing(project_dir or Path.cwd())
    except project_files.NotWritten as error:
        raise click.ClickException(str(error)) from None


def private_texts_to_change(folder: Path) -> dict[Path, str]:
    """The private files of the folder with their texts, for a command that changes them."""
    try:
        for file in (files := project_files.private_files(folder)):
            project_files.may_be_written(file)
    except project_files.NotWritten as error:
        raise click.ClickException(str(error)) from None
    return {file: file.read_text(encoding="utf-8") for file in files}


#: The blocks that walter-worker writes into a private file. The feature blocks are of one kind: one feature is active.
_BLOCK_NAME = r"(?:WW-FEATURE|FEATURE|INITIATIVE):\S+|MEMORY:[^\r\n]+?|COWORKER:STATIC|COWORKER:RULES|WRONG-HISTORY"
# A UTF-8 BOM belongs to the file, so leave it outside the removable block.
_MARKER_OPEN = r"(?:^|(?<=\A\ufeff))[ \t]*<!--[ \t]*"
_START_CLOSE = r"[ \t]+START[ \t]*-->[ \t]*\r?$"
_MANAGED_START = rf"{_MARKER_OPEN}(?:{_BLOCK_NAME}){_START_CLOSE}"
_COMPLETE_BLOCK = re.compile(
    rf"{_MARKER_OPEN}(?P<name>{_BLOCK_NAME}){_START_CLOSE}"
    rf"(?:(?!{_MANAGED_START}).)*?"
    rf"{_MARKER_OPEN}(?P=name)[ \t]+END[ \t]*-->[ \t]*(?:\r?\n|\Z)",
    re.MULTILINE | re.DOTALL,
)


def _kind(name: str) -> str:
    return "feature" if re.match(r"(?:WW-FEATURE|FEATURE|INITIATIVE):", name) else name


def take_out_of_others(target: Path) -> list[Path]:
    """Take the kinds of block that the written file holds out of the other private files beside it, so that each stands once.

    An older session reads only one name, and Claude Code would get a block twice from both. A block without its end stays.
    """
    kinds = {_kind(name) for name in _COMPLETE_BLOCK.findall(Path(target).read_text(encoding="utf-8"))}
    changed = []
    for other in project_files.others(Path(target)):
        with other.open(encoding="utf-8", newline="") as file:
            before = file.read()
        text = _COMPLETE_BLOCK.sub(lambda block: "" if _kind(block["name"]) in kinds else block[0], before)
        if text != before:
            write_whole(other, text)
            changed.append(other)
    return changed


class OpenBlock(click.ClickException):
    """A block has its start marker and no end marker, so nobody can say where it ends."""


def _refuse_open_feature(content: str, target: Path) -> None:
    """It would stay the active feature, and the next run could take the user's text below it as its block."""
    from ..templates.local_claude_md import open_feature_block

    if marker := open_feature_block(content):
        raise OpenBlock(f"{target}: the block {marker} has no end marker of its own. Add <!-- {marker} END --> where it "
                        f"ends, or delete the marker <!-- {marker} START -->. The file was not changed")


def _block_pattern(start: str, end: str) -> re.Pattern:
    """A block from its start to its own end marker, with the blank lines that follow."""
    first, last = re.escape(start), re.escape(end)
    return re.compile(rf"{first}(?:(?!{first}).)*?{last}\n*", re.DOTALL)


def _refuse_open_block(content: str, start: str, end: str) -> None:
    if start in _block_pattern(start, end).sub("", content):
        raise OpenBlock(f"the end marker {end} is missing. Add it below the block that starts with {start}, "
                        "or delete that start marker")


def _replace_or_append_block(
    content: str, start: str, end: str, new_block: str
) -> str:
    """Replace content between start..end markers with new_block, as its text stands.

    A start marker without its end marker raises OpenBlock: what follows it may
    be the user's.

    Idempotent: every branch produces the same text for a given block, and the
    pattern consumes the blank lines that follow END. Leaving them behind made
    the block's own trailing newline stack on top of them, so each call added
    one blank line to the file - a CLAUDE.md grew by a byte on every sync.
    """
    _refuse_open_block(content, start, end)
    pattern = _block_pattern(start, end)
    block_text = new_block.rstrip("\n") + "\n\n"
    if pattern.search(content):
        return pattern.sub(lambda _: block_text, content)
    return content.rstrip() + "\n\n" + block_text


def _had_block(content: str, start: str) -> bool:
    return start in content


class UnreadableSettings(click.ClickException):
    """A tool's settings file that sync cannot read, and so leaves as it is."""


def _read_settings(path: Path) -> dict:
    """The settings in a tool's own file; {} when the file is missing or empty."""
    if not path.exists():
        return {}
    try:
        text = path.read_text(encoding="utf-8-sig")
        data = json.loads(text) if text.strip() else {}
    except (OSError, ValueError) as error:
        raise UnreadableSettings(f"{path} cannot be read as JSON and was not changed: {error}") from None
    if not isinstance(data, dict):
        raise UnreadableSettings(f"{path} does not hold a JSON object and was not changed")
    return data


def _merge_extra(existing: dict, extra: dict) -> None:
    """Set the configured keys. A map is merged, so the user's other keys inside it stay."""
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(existing.get(key), dict):
            _merge_extra(existing[key], value)
        else:
            existing[key] = copy.deepcopy(value)


def _write_json_atomic(path: Path, data: object) -> bool:
    """Write JSON to path atomically (tmp + rename), keeping a backup.

    Returns True if the file was changed. When the serialised content already
    matches what is on disk, neither the backup nor the write happens. Sync runs
    on every install, and it was re-backing-up identical settings.json each
    time: 1813 json-sync backups on this machine held only 44 distinct
    contents, one of them 645 times over.

    A symlink is written through, to the file it points at, and an existing
    file keeps its permission bits. A rename onto the link would replace it
    with a plain file, and the temp file is created 0600.
    """
    if path.is_symlink():
        path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False)  # what the user wrote stays readable
    mode = None
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == payload:
                return False
        except OSError:
            pass  # unreadable — fall through and rewrite it
        backup.snapshot([path], "json-sync")
        mode = path.stat().st_mode & 0o777
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
    return True


def _managed_mcp_path() -> Path:
    """Where we remember which MCP entries are ours."""
    return places.folder() / "mcp-managed.json"


def _load_managed_mcp(mcp_path: Path) -> dict:
    """Entries we wrote to `mcp_path`, keyed by name, exactly as we wrote them."""
    try:
        doc = json.loads(_managed_mcp_path().read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            return {}
        entry = doc.get(str(mcp_path), {})
        return entry if isinstance(entry, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


#: Keys kept in the managed-MCP store. It is keyed by the absolute path of the
#: file we synced, so without a bound it grows by one entry for every distinct
#: path ever touched — a deleted project, a temp checkout, every test run — and
#: nothing ever removed them.
_MAX_MANAGED_MCP_TARGETS = 32


def _save_managed_mcp(mcp_path: Path, entries: dict) -> None:
    """Record what we wrote to `mcp_path`.

    Written through a temp file and a rename: a crash in the middle of an
    in-place write left an empty record, and after that no sync could tell
    which servers were ours, so a retired one stayed for ever. The file is
    0600 because an entry can carry `env` values.
    """
    path = _managed_mcp_path()
    if path.is_symlink():
        path = path.resolve()
    places.mkdir(path.parent)
    # The registry inode changes on replace. Keep a stable lock across all targets.
    with path.with_name(f".{path.name}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _update_managed_mcp(path, mcp_path, entries)


def _update_managed_mcp(path: Path, mcp_path: Path, entries: dict) -> None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            doc = {}
    except (OSError, json.JSONDecodeError):
        doc = {}

    doc[str(mcp_path)] = entries

    # Drop targets that no longer exist — their entries can never be pruned
    # anyway, since the file they describe is gone. The one we are recording
    # is always kept: on a first sync it does not exist yet, and dropping it
    # here would silently discard the record we just made.
    live = {
        k: v for k, v in doc.items()
        if k == str(mcp_path) or Path(k).exists()
    }
    if len(live) > _MAX_MANAGED_MCP_TARGETS:
        others = [k for k in live if k != str(mcp_path)]
        keep = others[len(others) - (_MAX_MANAGED_MCP_TARGETS - 1):]
        live = {**{k: live[k] for k in keep}, str(mcp_path): entries}

    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(live, indent=2) + "\n")
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def _sync_mcp(config: CoworkerConfig, mcp_path: Path, moved: dict | None = None) -> list[str]:
    """Write MCP servers to mcp_path, and retire the ones we no longer ship.

    `moved` are servers found in settings.json, where Claude Code does not read
    them (QUES-O). One whose name mcp_path has already is not taken.

    Merging by name alone meant a server dropped from coworker.yaml stayed in
    the user's config for ever, because removing entries risks deleting ones
    the user added. Remembering what we wrote separates the two: we prune our
    own, and leave everything else untouched.

    Only the `mcpServers` key is ours. `~/.claude.json` is Claude Code's own
    state file (projects, usage counters, onboarding); every other key is
    written back as it was read. A file that does not hold a JSON object is
    left alone: Claude Code rewrites its file about once a minute, and a read
    that lands in the middle of a write must not replace it.
    """
    doc: dict = {}
    if mcp_path.exists():
        try:
            doc = json.loads(mcp_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            doc = None
        if not isinstance(doc, dict):
            return [f"  [warn] MCP sync skipped: {mcp_path} does not hold a JSON object; left untouched"]
    servers = doc.get("mcpServers")
    before = dict(servers) if isinstance(servers, dict) else {}
    existing_mcp = {**before, **{k: v for k, v in (moved or {}).items() if k not in before}}

    ours = {}
    for server in config.mcp:
        if not server.enabled:
            continue
        entry: dict = {"command": server.command, "args": server.args}
        if server.env:
            entry["env"] = server.env
        ours[server.name] = entry

    # Prune, but only what is unambiguously ours: a name we wrote before, that
    # we no longer produce, and that still holds byte-for-byte what we wrote.
    # If the user has edited it since, it is theirs now.
    managed = _load_managed_mcp(mcp_path)
    removed = []
    for name, written in managed.items():
        if name in ours:
            continue
        if existing_mcp.get(name) == written:
            existing_mcp.pop(name)
            removed.append(name)

    merged = {**existing_mcp, **ours}  # our entries win on name collision
    if merged != before:
        _write_json_atomic(mcp_path, {**doc, "mcpServers": merged})
    _save_managed_mcp(mcp_path, ours)

    added = [k for k in ours if k not in existing_mcp]
    updated = [k for k in ours if k in existing_mcp]
    actions = []
    if added:
        actions.append(f"MCP servers added: {', '.join(added)}")
    if updated:
        actions.append(f"MCP servers kept: {', '.join(updated)}")
    if removed:
        actions.append(f"MCP servers removed: {', '.join(sorted(removed))}")
    if taken := [k for k in moved or {} if k in merged and k not in before and k not in ours]:
        actions.append(f"MCP servers moved from settings.json to {mcp_path}: {', '.join(taken)}")
    if left := [k for k, v in (moved or {}).items() if merged.get(k, v) != v]:
        actions.append(f"MCP servers taken out of settings.json, because {mcp_path} has others of the same name: {', '.join(left)}")
    return actions


def _managed_skills_path() -> Path:
    """Where we remember which skill files sync installed (ARD-P)."""
    return places.folder() / "skills-managed.json"


def _managed_skills() -> dict:
    """{skills folder: {skill: [files below the skill's folder]}}"""
    try:
        doc = json.loads(_managed_skills_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def _remove_skill(dest: Path, files: list) -> str:
    """Take out the files sync installed, after a backup. A file somebody else put there stays, and so does its folder."""
    ours = [dest / f for f in files if isinstance(f, str) and not leaves_folder(dest.name)
            and (dest / f).is_file() and (dest / f).resolve().is_relative_to(dest.resolve())]
    if ours:
        backup.snapshot(ours, "skill-sync")
    for file in ours:
        file.unlink()
    for folder in sorted({p for f in ours for p in f.parents if p.is_relative_to(dest)}, reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()
    if dest.exists():
        return f"  removed the files of skill '{dest.name}'; others are left in {dest}"
    return f"  removed skill '{dest.name}', which is no longer configured or no longer exists at its source"


def _refresh_bundled_copy(name: str, central: Path) -> bool:
    """Bring the central copy of one of walter-worker's own skills up to date.

    ~/.ww/skills/ holds a copy of each of these skills that was made once
    and never updated, and sync installs from that copy. The repo is where the
    skills are edited, so its files replace the copy's. The files it replaces are
    copied to ~/.ww/backups/ first: the user can have edited them. Returns
    True when a file changed.
    """
    source = BUNDLED_SKILLS / name
    if not (source / "SKILL.md").is_file() or not central.is_dir():
        return False
    differ = [(f, central / f.name) for f in source.iterdir() if f.is_file() and not (
        (central / f.name).is_file() and (central / f.name).read_bytes() == f.read_bytes())]
    if replaced := [target for _, target in differ if target.exists()]:
        backup.snapshot(replaced, "skill-sync")
    for f, target in differ:
        shutil.copy2(f, target)
    return bool(differ)


def sync(config: CoworkerConfig, project_dir: Path | None = None) -> list[str]:
    """Sync the config to Claude Code. Returns list of actions taken."""
    actions = []

    if project_dir:
        settings_path = project_dir / ".claude" / "settings.json"
        skills_dir = project_dir / ".claude" / "skills"
        mcp_path = project_dir / ".mcp.json"
    else:
        settings_path = CLAUDE_GLOBAL_SETTINGS
        skills_dir = CLAUDE_GLOBAL_SKILLS
        mcp_path = CLAUDE_GLOBAL_MCP

    # --- settings.json ---
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    existing = _read_settings(settings_path)

    # Permissions: union-merge — never remove user's entries
    if config.permissions.allow:
        existing["permissions"] = existing.get("permissions") or {}
        user_allow = set(existing["permissions"].get("allow") or [])
        existing["permissions"]["allow"] = sorted(user_allow | set(config.permissions.allow))
    if config.permissions.deny:
        existing["permissions"] = existing.get("permissions") or {}
        user_deny = set(existing["permissions"].get("deny") or [])
        existing["permissions"]["deny"] = sorted(user_deny | set(config.permissions.deny))

    # MCP servers → ~/.claude.json or .mcp.json (Claude Code reads MCP from
    # these files, NOT from settings.json).  Remove stale mcpServers from
    # settings.json if present. An empty list still runs when we wrote servers
    # there before: skipping it left the last server we shipped in place for good.
    # The user's own servers in settings.json move there (QUES-O); while they cannot, they stay.
    moved = existing.get("mcpServers")
    moved = moved if isinstance(moved, dict) else {}
    if config.mcp or moved or _load_managed_mcp(mcp_path):
        mcp_actions = _sync_mcp(config, mcp_path, moved)
        actions.extend(mcp_actions)
    if not (moved and "[warn]" in actions[0]):
        existing.pop("mcpServers", None)
    # effortLevel and skipDangerousModePermissionPrompt are deliberately not
    # touched: both are the user's own settings, and popping them made the
    # user's configuration disappear silently on every sync. mcpServers above
    # is different — Claude Code reads MCP from ~/.claude.json, not from here.

    # Earlier releases added `coworker state-update` as a Stop hook. Called
    # without --summary it only ever appended an empty "Progress checkpoint"
    # line, every turn, and from an unmanaged repo it walked up to $HOME. Sync
    # now removes it; the command still works when called by hand.
    def _is_state_update(h):
        return isinstance(h, dict) and h.get("command") == "coworker state-update"

    before = (existing.get("hooks") or {}).get("Stop") or []
    stop_hooks = []
    for g in before:
        if _is_state_update(g) and "hooks" not in g:
            continue
        if isinstance(g, dict) and isinstance(g.get("hooks"), list):
            kept = [h for h in g["hooks"] if not _is_state_update(h)]
            if not kept:
                continue
            g = {**g, "hooks": kept}
        stop_hooks.append(g)
    if stop_hooks != before:
        existing["hooks"]["Stop"] = stop_hooks

    _write_json_atomic(settings_path, existing)
    actions.append(f"updated {settings_path}")

    # --- skills ---
    skills_dir.mkdir(parents=True, exist_ok=True)
    record = _managed_skills()
    old = record.get(str(skills_dir))
    old = old if isinstance(old, dict) else {}
    managed, wanted = {}, set()  # what sync installed and still stands for; what must not be removed
    for skill in config.skills:
        if not skill.enabled:
            continue
        if leaves_folder(skill.name):
            actions.append(f"  [warn] skill not installed, its name is a path: {skill.name}")
            continue
        skill_path = Path(skill.path)
        if not skill_path.is_absolute():
            central = places.folder()
            base = skill.base or project_dir or central
            skill_path = base / skill.path
            if base == central and _refresh_bundled_copy(skill.name, skill_path):
                actions.append(
                    f"  refreshed '{skill.name}' from {BUNDLED_SKILLS / skill.name}"
                )
        # Skills of the-super-lab's personal-skills/ are not bound to it: sync never removes one (ARD-P).
        personal = "personal-skills" in skill_path.parts
        if not skill_path.exists():
            actions.append(f"  [warn] skill path not found: {skill_path}")
            if personal or not skill_path.parent.is_dir():  # not deleted at its source: the whole source is away
                wanted.add(skill.name)
            continue
        wanted.add(skill.name)
        dest = skills_dir / skill.name
        if dest.is_symlink():
            # The installer links this folder to the skill's source. Copying
            # into it writes through the link and replaced the source's
            # SKILL.md with the older central copy.
            actions.append(
                f"  skill '{skill.name}' is linked to {dest.resolve()} — left alone"
            )
            continue
        if skill_path.resolve() in (dest.resolve(), (dest / "SKILL.md").resolve()):
            actions.append(f"  skill '{skill.name}' is already in {dest}")
            continue
        if dest.resolve().is_relative_to(skill_path.resolve()):
            actions.append(f"  [warn] skill not installed, its folder holds the folder of the skills: {skill_path}")
            continue
        try:
            if skill_path.is_dir():
                shutil.copytree(skill_path, dest, dirs_exist_ok=True, ignore_dangling_symlinks=True,
                                ignore=shutil.ignore_patterns(".git", "__pycache__"))
            else:
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copy2(skill_path, dest / skill_path.name)
        except OSError as error:  # shutil.Error too: the other skills are still installed
            actions.append(f"  [warn] skill '{skill.name}' not installed completely: {error}")
            continue
        actions.append(f"  installed skill '{skill.name}' → {dest}")
        # A global sync also installs the skills of the project it runs in; from another folder they
        # are not in the configuration, which does not mean that somebody dropped them.
        if not personal and (project_dir or skill.base in (None, places.folder())):
            files = [skill_path.name] if skill_path.is_file() else [
                f.relative_to(skill_path).as_posix() for f in skill_path.rglob("*")
                if f.is_file() and not {".git", "__pycache__"} & set(f.relative_to(skill_path).parts)]
            managed[skill.name] = sorted({*files, *old.get(skill.name, [])})

    for name, files in old.items():
        dest = skills_dir / name
        if name in managed:
            continue
        if name in wanted:
            managed[name] = files
        elif dest.is_dir() and not dest.is_symlink():
            actions.append(_remove_skill(dest, files))
    if managed != old:
        places.mkdir(_managed_skills_path().parent)
        _write_json_atomic(_managed_skills_path(), {**record, str(skills_dir): managed})

    return actions


# ── Context injection ───────────────────────────────────────────────────────


def inject_static_context(
    catalog: ProjectCatalog, project_dir: Path | None = None
) -> list[str]:
    """Write the STATIC block into the project's private file.

    walter-worker writes no CLAUDE.md (DSGN-F). The file is created when it is
    missing; only the block between the STATIC markers is ever replaced. A
    STATIC block an earlier release left in CLAUDE.md is the user's to remove.
    """
    actions = []
    block = _build_static_block(catalog)
    target = _resolve_local_md(project_dir)

    content = target.read_text(encoding="utf-8") if target.exists() else ""
    had_block = _had_block(content, STATIC_START)
    if content:
        try:
            content = _replace_or_append_block(content, STATIC_START, STATIC_END, block)
        except OpenBlock as error:
            raise OpenBlock(f"{target} is left as it is: {error}") from None
    else:
        content = block

    target.parent.mkdir(parents=True, exist_ok=True)
    write_whole(target, content)
    take_out_of_others(target)

    verb = "updated" if had_block else "injected"
    actions.append(f"{verb} static context in {target.name}")
    return actions


def inject_feature(
    config: FeatureConfig, project_dir: Path | None = None
) -> list[str]:
    from ..rules import load_rules

    rules = load_rules()  # first: a wrong rules file changes nothing
    actions = []
    block = _build_feature_block(config)
    target = _resolve_local_md(project_dir)

    if target.exists():
        content = target.read_text(encoding="utf-8")
    else:
        from ..templates.local_claude_md import generate_local_claude_md
        content = generate_local_claude_md()

    _refuse_open_feature(content, target)
    from ..templates.local_claude_md import inject_feature_into_local_md
    updated = inject_feature_into_local_md(content, block)
    try:
        updated, rule_count = _apply_rules_block(updated, rules)
    except OpenBlock as error:  # the feature is active all the same
        rule_count = 0
        actions.append(f"standing rules not written into {target}: {error}")
    target.parent.mkdir(parents=True, exist_ok=True)
    write_whole(target, updated)
    for other in take_out_of_others(target):
        actions.append(f"took the blocks of {target.name} out of {other.name}, so that each stands once")
    actions.append(f"injected feature '{config.name}' into {target.name}")
    if rule_count:
        actions.append(f"injected {rule_count} standing rule(s) into {target.name}")
    return actions


def _apply_rules_block(content: str, rules: list[Rule]) -> tuple[str, int]:
    """Write the enabled standing rules into the text, replacing the old block.

    With no rule enabled the block is taken out, so switching every rule off
    and activating again leaves no stale rules behind.
    """
    from ..rules import RULES_END, RULES_START, build_rules_block

    block = build_rules_block(rules)
    if block is None:
        _refuse_open_block(content, RULES_START, RULES_END)
        pattern = _block_pattern(RULES_START, RULES_END)
        if not pattern.search(content):
            return content, 0
        return pattern.sub("", content).rstrip() + "\n", 0
    updated = _replace_or_append_block(content, RULES_START, RULES_END, block)
    return updated.rstrip() + "\n", sum(1 for r in rules if r.enabled)


_FEATURE_MARK = re.compile(r"<!-- (?:WW-FEATURE|FEATURE):\S+ START -->")


def rules_blocks(rules: list[Rule]) -> tuple[dict[Path, str], list[str]]:
    """The new text of every private file that these rules change. Writes nothing.

    A private file, under either name, takes the rules when it has an active
    feature or a rules block. The folders looked at are each catalog project's checkout
    and that repo's worktrees. Returns the new texts, and the files to leave
    as they are because the end marker of the rules block is missing.
    """
    from ..config import load_project_catalog
    from ..features.worktree import checkouts
    from ..rules import RULES_START, RulesError

    changed: dict[Path, str] = {}
    skipped: list[str] = []
    targets = [file for project in load_project_catalog().projects
               for folder in checkouts(Path(project.local_path).expanduser()) for file in project_files.private_files(folder)]
    texts: dict[Path, str] = {}
    for target in dict.fromkeys(targets):
        try:
            texts[target] = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise RulesError(f"Nothing was changed, because {target} cannot be read as UTF-8 text: {error}") from None
    blocks = {target for target, content in texts.items() if RULES_START in content or _FEATURE_MARK.search(content)}
    for target, content in texts.items():
        if target not in blocks:
            continue
        # With both names in one folder the rules stand once, in the file that every open session reads (ARD-AK). They leave
        # the other only when that one takes them: it has blocks of walter-worker. Otherwise they stay where they are.
        beside = target.with_name(project_files.FOR_NEW)
        try:
            updated, _ = _apply_rules_block(content, [] if beside != target and beside in blocks else rules)
        except OpenBlock:
            skipped.append(str(target))
            continue
        if updated != content:
            changed[target] = updated
    return changed, skipped


def remove_feature(project_dir: Path | None = None) -> list[str]:
    """Take the active feature out of the private file; when both names are there, out of both, or the old one would count."""
    from ..templates.local_claude_md import remove_feature_from_local_md

    texts = private_texts_to_change(project_dir or Path.cwd())
    if not texts:
        return ["no private file found, nothing to remove"]
    for target, content in texts.items():
        _refuse_open_feature(content, target)
    actions = []
    for target, content in texts.items():
        name = active_feature(content)
        updated = remove_feature_from_local_md(content, name) if name else content
        if updated != content:
            write_whole(target, updated)
            actions.append(f"removed feature '{name}' from {target.name}")
    return actions or [f"no feature in {next(iter(texts)).name}"]


def _remove_all_feature_blocks(content: str) -> str:
    result = FEATURE_MARKER_RE.sub("", content)
    # collapse multiple blank lines left by removed blocks
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.rstrip() + "\n"


def _build_static_block(catalog: ProjectCatalog) -> str:
    lines = [STATIC_START, "## Project Catalog", ""]
    if not catalog.projects:
        lines.append("_(no projects configured)_")
    else:
        lines.append("| Project | Path | Upstream | Downstream |")
        lines.append("|---------|------|----------|------------|")
        for p in catalog.projects:
            up = ", ".join(u.name for u in p.upstream) or "-"
            down = ", ".join(d.name for d in p.downstream) or "-"
            lines.append(f"| {p.name} | {p.local_path} | {up} | {down} |")

        lines.append("")
        lines.append("### Knowledge Pools")
        for p in catalog.projects:
            if p.knowledge_pool:
                entries = []
                for kp in p.knowledge_pool:
                    if kp.url:
                        entries.append(f"{kp.type} ({kp.url})")
                    elif kp.path:
                        entries.append(f"{kp.type} ({kp.path})")
                if entries:
                    lines.append(f"- {p.name}: {', '.join(entries)}")

        lines.append("")
        lines.append("### Refs")
        for p in catalog.projects:
            ref_parts = []
            if p.refs.slack:
                ref_parts.append(
                    f"Slack: {', '.join(s.channel for s in p.refs.slack)}"
                )
            if p.refs.github:
                ref_parts.append(
                    f"GitHub: {', '.join(f'{g.owner}/{g.repo}' for g in p.refs.github)}"
                )
            if p.refs.reddit:
                ref_parts.append(
                    f"Reddit: {', '.join(r.subreddit for r in p.refs.reddit)}"
                )
            if ref_parts:
                lines.append(f"- {p.name}: {'; '.join(ref_parts)}")

    lines.append("")
    lines.append("## Docs Directory Structure")
    lines.append("")
    from ..constants import DOCS_DISCIPLINES
    disciplines = ", ".join(DOCS_DISCIPLINES)
    lines.append(f"Docs organized by feature: `docs/features/<feature>/{{{disciplines}}}/`")
    lines.append("")
    lines.append("Each feature creates its own docs folder with prd/plan/spec subdirectories.")
    lines.append("")
    lines.append("## Skills of walter-worker")
    lines.append("")
    lines.append("The skills are installed to IDE skill directories. Check available")
    lines.append("skills before writing ad-hoc instructions. Use `ww skill list` to")
    lines.append("see installed skills.")
    lines.append("")
    lines.append("Skills must have a matching trigger phrase to be invoked.")
    lines.append("")
    lines.append(STATIC_END)
    return "\n".join(lines) + "\n"


def _build_feature_block(config: FeatureConfig) -> str:
    start = f"<!-- FEATURE:{config.name} START -->"
    end = f"<!-- FEATURE:{config.name} END -->"
    lines = [start, f"## Active Feature: {config.name}", ""]
    if config.tracker_issue:
        # Inside the block, so it changes with the feature.
        lines.append(f"Tracker issue: {config.tracker_issue}")
        lines.append("")
    if config.description:
        lines.append(f"> {config.description}")
        lines.append("")

    if config.goal:
        lines.append("### Goal")
        lines.append(config.goal)
        lines.append("")

    if config.approach:
        lines.append("### Approach")
        lines.append(config.approach)
        lines.append("")

    if config.testing:
        lines.append("### Testing")
        lines.append(config.testing)
        lines.append("")

    if config.recommended_skills:
        lines.append("### Recommended Skills")
        lines.append("_User-reviewed skills for this feature. Invoke when relevant._")
        lines.append("")
        for skill in config.recommended_skills:
            lines.append(f"- `{skill}`")
        lines.append("")

    if config.projects:
        lines.append("### Projects in scope")
        lines.append("| Project | Role | Branches |")
        lines.append("|---------|------|----------|")
        for p in config.projects:
            branches = ", ".join(p.branches) if p.branches else "-"
            lines.append(f"| {p.name} | {p.role} | {branches} |")
        lines.append("")

    if config.decisions:
        lines.append("### Key Decisions")
        for d in config.decisions:
            lines.append(f"- {d.date}: {d.decision}" + (f" (by {d.by})" if d.by else ""))
            if d.rationale:
                lines.append(f"  - {d.rationale}")
        lines.append("")

    if config.reference_docs:
        lines.append("### Reference Docs")
        for rd in config.reference_docs:
            lines.append(f"- `{rd.path}` — {rd.title}")
        lines.append("")

    if config.links:
        lines.append("### Links")
        for link in config.links:
            lines.append(f"- [{link.title}]({link.url})")
            if link.description:
                lines.append(f"  - {link.description}")
        lines.append("")

    lines.append(end)
    return "\n".join(lines) + "\n"
