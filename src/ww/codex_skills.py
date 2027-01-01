"""Mirror local Claude skills and commands into the Codex user skills directory."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import yaml

from . import migrate, places, skill_import
from .tmux_block import write_atomic

_FRONT = re.compile(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*\r?\n", re.M | re.S)
_NON_NAME = re.compile(r"[^a-z0-9-]+")


def _name(kind: str, logical: str) -> str:
    slug = _NON_NAME.sub("-", logical.lower()).strip("-")
    name = f"source-{kind}-{slug or 'skill'}"
    if len(name) <= 64:
        return name
    suffix = hashlib.sha256(name.encode()).hexdigest()[:12]
    return f"{name[:51].rstrip('-')}-{suffix}"


def _convert(path: Path, name: str) -> bytes:
    text = path.read_text(encoding="utf-8")
    match = _FRONT.match(text)
    body = text
    front = {}
    if match:
        try:
            front = yaml.safe_load(match[1])
        except yaml.YAMLError:
            pass
        body = text[match.end():]
    description = front.get("description") if isinstance(front, dict) else None
    if not isinstance(description, str) or not description.strip():
        description = f"Run the Claude Code skill or command {path.parent.name if path.name == 'SKILL.md' else path.stem}."
    header = yaml.safe_dump({"name": name, "description": description}, sort_keys=False, allow_unicode=True)
    return f"---\n{header}---\n{body}".encode()


def candidates(home: Path) -> dict[str, tuple[Path, dict[str, Path]]]:
    claude = migrate.claude_dir(home)
    result = {}
    skills = claude / "skills"
    for paths in skill_import.skills_in(skills).values():
        for path in paths:
            # skill_import stops at a skill root, including the roots of imported plugin skills.
            files = skill_import._files(path)
            if "SKILL.md" in files:
                result[_name("skill", path.relative_to(skills.resolve()).as_posix())] = (files["SKILL.md"], files)
    commands = claude / "commands"
    root = commands.resolve()
    for path in sorted(commands.rglob("*.md")):
        logical = path.relative_to(commands)
        if path.is_file() and path.resolve().is_relative_to(root) and not any(x.startswith(".") for x in logical.parts):
            result[_name("command", logical.with_suffix("").as_posix())] = (path, {})
    return result


def _read_record(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(record, dict):
            return record
    except (OSError, ValueError):
        pass
    raise ValueError("Could not read the Walter Worker Codex skill sync record")


def skill_gaps(home: Path) -> tuple[list[str], list[str]]:
    """Compare local user skill sources in both directions."""
    from .config import _parse_skill_frontmatter

    root = home / ".agents" / "skills"
    generated = candidates(home)
    native = {}
    for paths in skill_import.skills_in(root).values():
        for path in paths:
            file = path / "SKILL.md"
            name, _ = _parse_skill_frontmatter(file)
            if isinstance(name, str) and name:
                native[name] = path
    claude = set(generated)
    for source, _ in generated.values():
        name, _ = _parse_skill_frontmatter(source)
        if isinstance(name, str) and name:
            claude.add(name)
        claude.add(source.parent.name if source.name == "SKILL.md" else source.stem)
    needs_codex = [name for name in generated if not (root / name / "SKILL.md").is_file() and name not in native]
    needs_claude = sorted(native.keys() - claude)
    return needs_codex, needs_claude


def sync_skills(home: Path) -> list[str]:
    sources = candidates(home)
    if not sources:
        return []
    root = home / ".agents" / "skills"
    marker = places.folder() / "codex-skills.json"
    record = _read_record(marker)
    changed = []
    kept = []
    for name, (source, files) in sources.items():
        target = root / name
        if target.is_symlink():
            kept.append(name)
            continue
        before = skill_import._everything(target)
        if target.exists() and record.get(name) != skill_import._digest(before):
            kept.append(name)
            continue
        data = {relative: path.read_bytes() for relative, path in files.items() if relative != "SKILL.md"}
        data["SKILL.md"] = _convert(source, name)
        if any(path.is_symlink() for path in target.rglob("*")):
            kept.append(name)
            continue
        touched = False
        for relative, content in data.items():
            path = target / relative
            if relative not in before or path.read_bytes() != content:
                executable = relative in files and bool(files[relative].stat().st_mode & 0o100)
                write_atomic(path, content, 0o700 if executable else 0o600)
                touched = True
        for stale in before.keys() - data.keys():
            before[stale].unlink()
            touched = True
        record[name] = skill_import._digest(skill_import._everything(target))
        if touched:
            changed.append(name)
    if changed:
        write_atomic(marker, (json.dumps(record, indent=2) + "\n").encode(), 0o600)
    actions = [f"Codex skills written: {', '.join(changed)}"] if changed else []
    if kept:
        actions.append(f"Codex skills kept as edited locally: {', '.join(kept)}")
    return actions
