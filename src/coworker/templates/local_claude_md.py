# src/coworker/templates/local_claude_md.py
import re

from .. import places

LOCAL_CLAUDE_MD_TEMPLATE = """# Personal Working Context

This file is NOT committed to git. Your personal working context for this project.

## Config

- Project Catalog: ~/.ww/project.yaml

## Project Info

_(auto-discovered by `ww init`)_

<!-- FEATURE_PLACEHOLDER -->

## Reference Docs

_(feature reference docs appear here when activated)_

## Principles

_(project-specific principles — add yours here)_

## Current Task

Active task: _(none)_
Goal: _(what this task is trying to achieve)_
State: `docs/state/todo.md` (unfinished work; read at session start)
Docs convention: `docs/features/<feature>/<doc-type>/`

## Current Workflow

Approach: _(e.g., TDD, direct impl, brainstorming → spec)_
Testing: _(how this task is tested)_
Skills: _(set during feature activation)_
"""

FEATURE_PLACEHOLDER = "<!-- FEATURE_PLACEHOLDER -->"
# Written before the initiative→feature rename. Still read so an existing
# CLAUDE.local.md keeps working, and upgraded on its next write or by the
# migration in marker_migration.py. Deprecated, remove after 0.2.0.
LEGACY_FEATURE_PLACEHOLDER = "<!-- INITIATIVE_PLACEHOLDER -->"

# Marker dialect: FEATURE is what we write. WW-FEATURE was written for a short time on 2026-12-25
# (feature-system ARD-K), INITIATIVE before the rename; both are still read.
# Shared with the Claude adapter so both agree on what counts as a block.
# Deprecated, remove after 0.2.0: INITIATIVE is read only until
# marker_migration.py has run on every machine.
MARKER_DIALECT = "(?:WW-FEATURE|FEATURE|INITIATIVE)"


def active_feature(content: str) -> str | None:
    """The feature whose block is in `content`. A WW-FEATURE block counts first."""
    for word in ("WW-FEATURE", "(?:FEATURE|INITIATIVE)"):
        found = re.search(rf"<!--\s*{word}:(\S+)\s+START\s*-->", content)
        if found:
            return found.group(1)
    return None

_FEATURE_ANY_RE = re.compile(
    rf"<!--\s*({MARKER_DIALECT}):(\S+)\s+START\s*-->"
    # Its own END, and no second START before it: a block left open must not take the text up to the next one.
    r"(?:(?!<!--\s*\1:\2\s+START\s*-->).)*?<!--\s*\1:\2\s+END\s*-->\n?",
    re.DOTALL,
)


def open_feature_block(content: str) -> str | None:
    """The marker, such as `FEATURE:name`, of a feature block without an end marker of its own."""
    found = re.search(rf"<!--\s*({MARKER_DIALECT}:\S+)\s+START\s*-->", drop_feature_blocks(content))
    return found.group(1) if found else None


def drop_feature_blocks(content: str) -> str:
    return _FEATURE_ANY_RE.sub("", content)


def generate_local_claude_md() -> str:
    """The text of a new CLAUDE.local.md. It names the folder in use."""
    return LOCAL_CLAUDE_MD_TEMPLATE.strip().replace(f"~/{places.FOLDER}/", f"~/{places.folder().name}/")


def update_project_info(content: str, project_info: dict) -> str:
    lines = []
    if project_info.get("repo_url"):
        lines.append(f"- Repo: {project_info['repo_url']}")
    if project_info.get("language") and project_info["language"] != "unknown":
        lines.append(f"- Language: {project_info['language']}")
    if project_info.get("framework"):
        fw = project_info["framework"] if isinstance(project_info["framework"], str) else ", ".join(project_info["framework"])
        lines.append(f"- Framework: {fw}")
    if project_info.get("deps"):
        deps_show = project_info["deps"][:5]
        deps_str = ", ".join(deps_show)
        if len(project_info["deps"]) > 5:
            deps_str += f" (+{len(project_info['deps']) - 5} more)"
        lines.append(f"- Dependencies: {deps_str}")
    if project_info.get("ides"):
        lines.append(f"- IDEs: {', '.join(project_info['ides'])}")
    if project_info.get("test_command"):
        lines.append(f"- Test: {project_info['test_command']}")
    if project_info.get("lint_command"):
        lines.append(f"- Lint: {project_info['lint_command']}")

    if not project_info.get("repo_url") and not lines:
        return content

    if lines:
        new_section = "## Project Info\n\n" + "\n".join(lines) + "\n"
    else:
        new_section = "## Project Info\n\n_(auto-discovered by `ww init`)_\n"

    pattern = re.compile(
        rf"## Project Info\n.*?(?=\n(?:<!--\s*{MARKER_DIALECT}_PLACEHOLDER\s*-->|## ))",
        re.DOTALL,
    )
    if pattern.search(content):
        return pattern.sub(new_section, content)
    for placeholder in (FEATURE_PLACEHOLDER, LEGACY_FEATURE_PLACEHOLDER):
        if placeholder in content:
            return content.replace(
                placeholder, new_section + "\n" + FEATURE_PLACEHOLDER
            )
    return content


def inject_feature_into_local_md(content: str, feature_block: str) -> str:
    cleaned = drop_feature_blocks(content)
    # A legacy placeholder is replaced and upgraded to the current spelling.
    for placeholder in (FEATURE_PLACEHOLDER, LEGACY_FEATURE_PLACEHOLDER):
        if placeholder in cleaned:
            return cleaned.replace(
                placeholder,
                feature_block.strip() + "\n\n" + FEATURE_PLACEHOLDER,
            )
    return cleaned.rstrip() + "\n\n" + feature_block.strip() + "\n"


def remove_feature_from_local_md(content: str, name: str) -> str:
    escaped = re.escape(name)
    pattern = re.compile(
        rf"<!--\s*({MARKER_DIALECT}):" + escaped + r"\s+START\s*-->"
        r"(?:(?!<!--\s*\1:" + escaped + r"\s+START\s*-->).)*?<!--\s*\1:" + escaped + r"\s+END\s*-->\n?",
        re.DOTALL,
    )
    result = pattern.sub("", content)
    return result.rstrip() + "\n"
