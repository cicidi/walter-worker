from __future__ import annotations
import json
import sys
import time
from pathlib import Path

import yaml
import click
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from .config import (
    GLOBAL_DIR, GLOBAL_CONFIG, project_config_here,
    load_global_config, load_project_config, merged_config, load_project_catalog, save_project_catalog, catalog_alone,
    load_feature, save_feature, SKILL_NAME_RULE, valid_skill_name, write_whole,
)
from .models import (
    ProjectEntry, ProjectRef, FeatureProjectRef, LinkRef, Decision, Named, ReferenceDoc,
    KnowledgePoolEntry, SlackRef,
)
from .adapters import ADAPTERS
from .adapters.claude import _resolve_local_md, private_texts_to_change
from .constants import STATE_DIR
from .features.manager import FeatureManager
from .templates.local_claude_md import (
    generate_local_claude_md,
    update_project_info,
)
from . import backup, places, project_files
from .memory.cli_memory import register_memory_commands
from .cli_analytics import register_analytics
from .analytics.cli_knowledge import register_knowledge_commands
from .cli_ask import register_ask
from .cli_autoworker import register_autoworker
from .cli_check import register_check
from .cli_config import register_config
from .cli_lead import register_lead
from .cli_options import register_options
from .cli_self_install import register_self_install
from .cli_tracker import register_tracker
from .cli_service import register_service
from .cli_setup import register_setup
from .cli_llm_queue import register_llm_queue
from .cli_purge import register_purge
from .cli_migrate import register_migrate
from .cli_search import register_search
from .cli_session import register_session
from .cli_tmux import register_tmux
from .cli_task import register_task
from .cli_tui import register_tui

console = Console()

GLOBAL_CONFIG_TEMPLATE = """\
version: "1"
scope: global

# MCP Servers — shared across Claude Code, Gemini, OpenCode
mcp: []
  # - name: filesystem
  #   command: npx
  #   args: ["-y", "@modelcontextprotocol/server-filesystem", "/home"]
  #   enabled: true

# Skills — point to SKILL.md files or directories
skills: []
  # - name: commit
  #   path: skills/commit
  #   enabled: true

# Permissions (Claude Code)
permissions:
  allow:
    - Bash(git *)
  deny: []

# Claude Code specific settings
claude:
  effortLevel: medium
  skipDangerousModePermissionPrompt: false

# Gemini CLI specific settings
gemini:
  extra: {}

# OpenCode specific settings
opencode:
  extra: {}
"""

PROJECT_CONFIG_TEMPLATE = """\
version: "1"
scope: project

# Project-level MCP servers (merged with global)
mcp: []

# Project-level skills (merged with global)
skills: []

# Project permissions override global
permissions:
  allow: []
  deny: []
"""


@click.group()
def main():
    """walter-worker: one AI dev environment for Claude Code, Gemini & OpenCode."""
    pass


def old_name():
    """The program under its older name. A person is told of the new one; a hook, a timer and a pipe are not."""
    if sys.stderr.isatty():
        click.echo("coworker is called ww now. The old name still works and will be taken out.", err=True)
    main()


def _scan_project(cwd: str | Path | None = None) -> dict:
    cwd = Path(cwd) if cwd else Path.cwd()
    info = {
        "project_name": cwd.name,
        "language": "unknown",
        "framework": [],
        "package_manager": None,
        "test_command": None,
        "lint_command": None,
        "ides": [],
        "repo_url": None,
        "deps": [],
        "doc_map": "",
        "relationships": "",
    }
    import subprocess
    try:
        r = subprocess.run(["git", "remote", "get-url", "origin"],
                          capture_output=True, text=True, cwd=str(cwd))
        if r.returncode == 0:
            info["repo_url"] = r.stdout.strip()
    except Exception:
        pass
    if (cwd / "package.json").exists():
        info["language"] = "Node.js"
        info["package_manager"] = "npm"
        try:
            pkg = json.loads((cwd / "package.json").read_text())
            deps = {}
            deps.update(pkg.get("dependencies", {}))
            deps.update(pkg.get("devDependencies", {}))
            info["deps"] = list(deps.keys())
            if "react" in deps:
                info["framework"].append("React")
            if "next" in deps:
                info["framework"].append("Next.js")
            if "express" in deps:
                info["framework"].append("Express")
            scripts = pkg.get("scripts", {})
            if "test" in scripts:
                info["test_command"] = "npm test"
            if "lint" in scripts:
                info["lint_command"] = "npm run lint"
        except Exception:
            pass
    elif (cwd / "pyproject.toml").exists():
        info["language"] = "Python"
        info["package_manager"] = "pip"
        info["test_command"] = "pytest"
        info["lint_command"] = "ruff"
        try:
            pyproject = (cwd / "pyproject.toml").read_text()
            if "fastapi" in pyproject.lower():
                info["framework"].append("FastAPI")
            if "django" in pyproject.lower():
                info["framework"].append("Django")
            if "flask" in pyproject.lower():
                info["framework"].append("Flask")
            if "click" in pyproject.lower():
                info["framework"].append("Click")
        except Exception:
            pass
    elif (cwd / "go.mod").exists():
        info["language"] = "Go"
        info["package_manager"] = "go mod"
        info["test_command"] = "go test ./..."
    elif (cwd / "Cargo.toml").exists():
        info["language"] = "Rust"
        info["package_manager"] = "cargo"
        info["test_command"] = "cargo test"
    home = Path.home()
    if (home / ".claude").exists():
        info["ides"].append("claude")
    if (home / ".config/opencode").exists():
        info["ides"].append("opencode")
    if (home / ".gemini").exists():
        info["ides"].append("gemini")
    if (cwd / ".cursor").exists():
        info["ides"].append("cursor")

    docs_dir = cwd / "docs"
    if docs_dir.exists():
        topics = [d.name for d in docs_dir.iterdir() if d.is_dir() and d.name not in ("state",)]
        if topics:
            info["doc_map"] = f"Docs organized by topic: {', '.join(topics[:5])}"
        else:
            info["doc_map"] = "`docs/` exists — organize by topic: `docs/<topic>/prd|plan|spec/`"
    else:
        info["doc_map"] = "`docs/` directory not found. Run `ww init` to create._"

    try:
        catalog = load_project_catalog()
        rels = []
        for entry in catalog.projects:
            for ref in entry.upstream:
                rels.append(f"| {entry.name} | upstream | {ref.name} |")
            for ref in entry.downstream:
                rels.append(f"| {entry.name} | downstream | {ref.name} |")
        if rels:
            info["relationships"] = "\n".join(rels)
    except Exception:
        pass

    return info


@main.command()
@click.option("--global", "is_global", is_flag=True, default=False, help="Init global config")
@click.option("--project", "is_project", is_flag=True, default=False, help="Init project config in cwd")
def init(is_global, is_project):
    """Initialize global or project config with auto-scan."""
    if not is_global and not is_project:
        is_global = click.confirm(f"Init global config (~/{places.folder().name}/)?", default=True)
        if not is_global:
            is_project = True

    if is_global:
        places.mkdir(GLOBAL_DIR)
        skills_dir = GLOBAL_DIR / "skills"
        skills_dir.mkdir(exist_ok=True)
        if GLOBAL_CONFIG.exists():
            console.print(f"[yellow]Already exists:[/yellow] {GLOBAL_CONFIG}")
        else:
            GLOBAL_CONFIG.write_text(GLOBAL_CONFIG_TEMPLATE)
            console.print(f"[green]Created:[/green] {GLOBAL_CONFIG}")
        console.print(f"[dim]Skills dir:[/dim] {skills_dir}")

    if is_project:
        info = _scan_project()
        console.print(f"\n[bold]Project Scan:[/bold] {info['project_name']}")
        console.print(f"  Language:      {info['language']}")
        if info["framework"]:
            console.print(f"  Framework:     {', '.join(info['framework'])}")
        if info["deps"]:
            deps_show = info["deps"][:8]
            console.print(f"  Dependencies:  {', '.join(deps_show)}{'...' if len(info['deps']) > 8 else ''}")
        if info["repo_url"]:
            console.print(f"  Repo:          {info['repo_url']}")
        if info["ides"]:
            console.print(f"  Detected IDEs: {', '.join(info['ides'])}")
        console.print(f"  Test command:  {info['test_command'] or 'not detected'}")
        console.print(f"  Lint command:  {info['lint_command'] or 'not detected'}")

        if not click.confirm("\nCreate project config with these settings?", default=True):
            return

        project_config = project_config_here(Path.cwd())
        local_md_path = _resolve_local_md(Path.cwd())  # first: what cannot be written leaves the folder as it is
        places.mkdir(project_config.parent)
        # The template holds nothing the scan found. In the home folder this is the global file.
        existing_config = project_config.exists()
        if not existing_config:
            project_config.write_text(PROJECT_CONFIG_TEMPLATE)

        # Install project skills to .claude/commands/
        from .config import install_project_skills
        installed = install_project_skills(Path.cwd())
        if installed:
            console.print(
                f"[green]Installed {installed} project skills to .claude/commands/[/green]"
            )

        if existing_config:
            console.print(f"[yellow]Already exists:[/yellow] {project_config}")
        else:
            console.print(f"[green]Created:[/green] {project_config}")

        docs_dir = Path.cwd() / "docs"
        docs_dir.mkdir(parents=True, exist_ok=True)
        console.print("[green]Created docs/ directory[/green]")

        existing_local = local_md_path.exists()

        # Refresh in place. This used to regenerate from the pristine template
        # and carry over only the feature block, so every other line the user
        # had written — custom rules, a filled-in Active task, notes — was
        # destroyed by a routine re-run. The private file is ignored by git, so git
        # could not recover it either, and no backup was taken.
        #
        # update_project_info rewrites just the Project Info section, which is
        # the part init owns, so the rest of the file is left alone.
        if existing_local:
            old_content = local_md_path.read_text(encoding="utf-8")
            local_content = update_project_info(old_content, info)
            if local_content != old_content:
                backup.snapshot([local_md_path], "init")
                write_whole(local_md_path, local_content)
                console.print(f"[green]Updated:[/green] {local_md_path.name} (project info refreshed)")
                console.print("[dim]Backup of the original taken.[/dim]")
            else:
                console.print(f"[dim]{local_md_path.name} already up to date.[/dim]")
        else:
            local_content = update_project_info(generate_local_claude_md(), info)
            write_whole(local_md_path, local_content)
            console.print(f"[green]Created:[/green] {local_md_path.name}")
            if project_files.in_git(Path.cwd()) and project_files.ignore(Path.cwd(), f"{STATE_DIR}/"):
                console.print(f"[dim]git ignores {local_md_path.name} and {STATE_DIR}/ on this machine (info/exclude)[/dim]")

        if Path("CLAUDE.md").is_file() and not Path("AGENTS.md").exists():
            console.print("\nCodex, Cursor and OpenCode read AGENTS.md. To give them the rules of CLAUDE.md too, run:\n"
                          "  mv CLAUDE.md AGENTS.md && echo @AGENTS.md > CLAUDE.md", soft_wrap=True, highlight=False)
        console.print("\n[bold green]Setup complete![/bold green] Run [cyan]ww sync[/cyan] to apply.")


@main.command()
@click.argument("task", required=False, default=None)
@click.option("--summary", "-s", default=None, help="One-line progress summary")
def state_update(task, summary):
    """Update the task state file (called on Stop or manually for milestones).

    When no task name is given, writes one state file per DAY.
    Exits silently unless the cwd (or an ancestor) has our folder, under either name, or
    a private file — prevents littering non-coworker repos. The home folder has our
    folder on every machine and is no project, so the search ends below it.

    The file goes to the managed project's root, not to the cwd. Writing it
    beside the cwd meant a Stop hook firing from a subdirectory scattered
    state-<date>.md into that subdirectory instead — the live symptom was the
    same file in three places in one repo, two of them under skills/. The gate
    below already walks up to find the root; this keeps the answer rather than
    discarding it.
    """
    cwd = Path.cwd()

    # Opt-in gate: only run inside a coworker-managed project
    root = None
    for p in [cwd, *cwd.parents]:
        if p == Path.home().resolve():
            break
        if any((p / name).is_dir() for name in places.FOLDERS) or project_files.private_files(p):
            root = p
            break
    if root is None:
        return

    from datetime import datetime
    if not task:
        task = datetime.now().strftime("%Y-%m-%d")

    state_path = root / STATE_DIR / f"state-{task.replace('/', '-')}.md"
    state_path.parent.mkdir(parents=True, exist_ok=True)

    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    if state_path.exists():
        text = state_path.read_text(encoding="utf-8")
        summary = summary or "_Progress checkpoint._"
    else:
        text = (f"# Task State: {task}\n\n"
                f"**Started:** {now}\n"
                f"**Status:** in progress\n\n"
                f"## Progress\n\n")
    if summary:
        text = text.rstrip() + f"\n\n## Update — {now}\n\n{summary}\n"
    state_path.write_text(text, encoding="utf-8")

    console.print(f"State updated: {state_path}", style="green", markup=False, highlight=False, soft_wrap=True)


@main.command()
@click.option("--tool", type=click.Choice([*ADAPTERS, "all"]), default="all")
@click.option("--project", "is_project", is_flag=True, default=False, help="Sync project-level config only")
@click.option("--global", "is_global", is_flag=True, default=False, help="Sync global config only")
@click.option("--from", "source", type=click.Choice(["claude"]), help="Preview and import local Claude Code MCP servers into Codex.")
@click.option("--install-dependencies", is_flag=True, help="Install Walter Worker companion plugins from its Codex marketplace.")
def sync(tool, is_project, is_global, source, install_dependencies):
    """Sync config to Claude Code, Codex, Gemini, and/or OpenCode."""
    if source and (tool != "codex" or is_project):
        raise click.UsageError("--from claude requires --tool codex and a user-level sync")
    if install_dependencies and (tool != "codex" or is_project or source):
        raise click.UsageError("--install-dependencies requires a user-level --tool codex sync")
    config = merged_config()
    tools = list(ADAPTERS.keys()) if tool == "all" else [tool]
    if "opencode" in tools and not config.opencode.enabled:
        tools.remove("opencode")
        console.print("\n[dim]opencode: off (set opencode.enabled: true in coworker.yaml to sync it)[/dim]")

    project_dir = Path.cwd() if is_project else None

    def confirm_import(actions: list[str]) -> bool:
        for action in actions:
            click.echo(action)
        if any(action.startswith(("MCP add:", "MCP update:", "MCP remove:")) for action in actions):
            return click.confirm("Apply these changes to the Codex MCP configuration?")
        click.echo("No Codex MCP configuration changes to apply.")
        return False

    failed: list[str] = []
    for t in tools:
        adapter = ADAPTERS[t]
        console.print(f"\n[bold cyan]{t}[/bold cyan]")
        try:
            options = {"import_claude": True, "confirm": confirm_import} if t == "codex" and source else {}
            if t == "codex" and install_dependencies:
                options["install_dependencies"] = True
            actions = adapter.sync(config, project_dir=project_dir, **options)
            for action in actions:
                console.print(f"  [green]✓[/green] {action}")
        except Exception as e:
            failed.append(t)
            console.print(f"  [red]✗ {e}[/red]")

    # One adapter failing must not stop the others — but it must not be
    # reported as success either. "Done." in green used to print after a ✗ had
    # already scrolled past, so the last thing read said the opposite of what
    # happened.
    #
    # The exit status stays 0 deliberately. setup/install.sh runs
    # `ww sync && ok "Config synced to all tools"` under `set -euo
    # pipefail`, and Step 16 writes the install manifest after this — so a
    # non-zero exit here aborts the install before it records what it did,
    # leaving a half-installed machine. The summary carries the truth instead.
    if failed:
        console.print(f"\n[bold red]Finished with errors: {', '.join(failed)}[/bold red]")
        console.print("  Re-run once the above is resolved: ww sync")
    else:
        console.print("\n[bold green]Done.[/bold green]")


def _scan_feature_progress(feature_name: str, project_dir: Path, config) -> dict:
    """Scan project for feature work artifacts, sessions, and commits.

    Returns a dict with keys: feature, artifacts, sessions, commits,
    memory_refs, remaining.
    """
    import subprocess
    import sqlite3

    result: dict = {
        "feature": config,
        "artifacts": {},
        "sessions": 0,
        "commits": 0,
        "memory_refs": 0,
        "remaining": config.remaining if config.remaining else [],
    }

    # ── 1. Artifact scan: check docs/features/<feature>/ ─────────────
    docs_dir = project_dir / "docs" / "features" / feature_name
    if docs_dir.exists():
        # Canonical doc types, plus the gitignored working dirs, plus any others
        # present (caught by the loop below).
        disciplines = ["prd", "spec", "impl-plan", "test-plan", "decision-history",
                       "how-to", "research", "discussion", "design", "plan"]
        for discipline in disciplines:
            dpath = docs_dir / discipline
            if dpath.is_dir():
                files = sorted(
                    [f.name for f in dpath.iterdir() if f.is_file() and not f.name.startswith(".")]
                )
                if files:
                    result["artifacts"][discipline] = files
        # Catch any other subdirectories not in the known list
        for dpath in sorted(docs_dir.iterdir()):
            if dpath.is_dir() and dpath.name not in disciplines and dpath.name != "state":
                files = sorted(
                    [f.name for f in dpath.iterdir() if f.is_file() and not f.name.startswith(".")]
                )
                if files:
                    result["artifacts"][dpath.name] = files

    # ── 2. Git scan ────────────────────────────────────────────────────
    try:
        since_date = config.created or "2025-01-01"
        r = subprocess.run(
            ["git", "log", "--oneline", "--grep", feature_name,
             f"--since={since_date}"],
            capture_output=True, text=True, cwd=str(project_dir), timeout=5,
        )
        if r.returncode == 0:
            lines = [line for line in r.stdout.strip().splitlines() if line]
            result["commits"] = len(lines)
    except Exception:
        pass

    # ── 3. Session scan from analytics.db ───────────────────────────────
    try:
        # Resolved, not spelled out: this ignored WW_ANALYTICS_DB, so
        # status read the real database even when the variable pointed
        # elsewhere — and reported zero sessions when that database did not
        # exist, rather than the configured one's count.
        from .analytics.db import _default_db_path
        from .analytics.normalize import project_from_cwd

        db_path = _default_db_path()
        if db_path.exists():
            conn = sqlite3.connect(str(db_path))
            row = conn.execute(
                "SELECT COUNT(DISTINCT id) FROM sessions "
                "WHERE feature = ? AND project = ?",
                (feature_name, project_from_cwd(str(project_dir))),
            ).fetchone()
            if row:
                result["sessions"] = row[0]
            conn.close()
    except Exception:
        pass

    # ── 4. Memory scan: session summaries + knowledge from analytics.db ──
    try:
        # Resolved, not spelled out: this ignored WW_ANALYTICS_DB, so
        # status read the real database even when the variable pointed
        # elsewhere — and reported zero sessions when that database did not
        # exist, rather than the configured one's count.
        from .analytics.db import _default_db_path

        db_path = _default_db_path()
        if db_path.exists():
            conn = sqlite3.connect(str(db_path))
            # Count session summaries linked to this feature
            row = conn.execute(
                "SELECT COUNT(*) FROM session_summaries ss "
                "JOIN sessions s ON ss.session_id = s.id "
                "WHERE s.feature = ?",
                (feature_name,),
            ).fetchone()
            result["session_memories"] = row[0] if row else 0
            # Count knowledge cards linked to this feature
            row = conn.execute(
                "SELECT COUNT(DISTINCT k.id) FROM knowledge k "
                "JOIN knowledge_sessions ks ON k.id = ks.knowledge_id "
                "JOIN sessions s ON ks.session_id = s.id "
                "WHERE s.feature = ?",
                (feature_name,),
            ).fetchone()
            result["knowledge_cards"] = row[0] if row else 0
            # Recent memory keywords
            keywords = conn.execute(
                "SELECT ss.memory_keywords FROM session_summaries ss "
                "JOIN sessions s ON ss.session_id = s.id "
                "WHERE s.feature = ? AND ss.memory_keywords IS NOT NULL "
                "ORDER BY s.created_at DESC LIMIT 10",
                (feature_name,),
            ).fetchall()
            result["recent_keywords"] = [kw[0] for kw in keywords if kw[0]]
            conn.close()

            # Total memory refs = session_memories + knowledge_cards
            result["memory_refs"] = result["session_memories"] + result["knowledge_cards"]
    except Exception:
        result["session_memories"] = 0
        result["knowledge_cards"] = 0
        result["memory_refs"] = 0
        result["recent_keywords"] = []

    # ── 5. Remaining work — derive heuristically if not set ─────────────
    if not result["remaining"] and config.goal:
        missing = []
        if not any(result["artifacts"].get(kind) for kind in ("prd", "design", "spec")):
            missing.append("No spec/PRD docs found — define scope")
        if result["commits"] == 0:
            missing.append("No feature-related commits yet — start implementation")
        if result["sessions"] == 0:
            missing.append("No sessions linked to this feature — run analytics import")
        if missing:
            result["remaining"] = missing

    return result


def _show_versions() -> None:
    """The build in use, then the installed plugins of walter-worker, each with its version."""
    from .installer import installed_plugins, read_build

    build = read_build(Path.home())
    commit = (build.get("commit") or "commit unknown")[:12]
    click.echo(f"ww: {commit}, build {build['build_key'][:16]}{', editable' if build.get('editable') else ''}"
               if build.get("build_key") else "ww: not built by the installer")
    for name, entry in sorted(installed_plugins(Path.home()).items()):
        click.echo(f"{name}: {entry.get('version') or 'version unknown'}")


@main.command()
@click.option("--versions", is_flag=True, help="Only the build of ww and the installed plugins, to compare two machines.")
def status(versions):
    """Show current config status and active feature progress."""
    if versions:
        return _show_versions()
    table = Table(title="walter-worker: what is configured")
    table.add_column("Scope", style="cyan")
    table.add_column("Path")
    table.add_column("Status")
    table.add_column("MCPs")
    table.add_column("Skills")

    g = load_global_config()
    global_path = GLOBAL_CONFIG
    table.add_row(
        "global",
        str(global_path),
        "[green]found[/green]" if g else "[red]not found[/red]",
        str(len(g.mcp)) if g else "-",
        str(len(g.skills)) if g else "-",
    )

    p = load_project_config()
    from .config import find_project_config
    proj_path = find_project_config()
    table.add_row(
        "project",
        str(proj_path) if proj_path else "(none)",
        "[green]found[/green]" if p else "[dim]none[/dim]",
        str(len(p.mcp)) if p else "-",
        str(len(p.skills)) if p else "-",
    )

    console.print(table)

    # ── Active Feature ──────────────────────────────────────────────
    cwd = Path.cwd()
    mgr = FeatureManager(project_dir=cwd)
    active_name = mgr.active_name()
    if not active_name:
        return  # No active feature, done

    config = load_feature(active_name)
    if config is None:
        return

    progress = _scan_feature_progress(active_name, cwd, config)

    # Feature overview
    console.print()
    itable = Table(title=f"Feature: [bold cyan]{active_name}[/bold cyan]")
    itable.add_column("Field", style="cyan")
    itable.add_column("Value")
    itable.add_row("Status", f"[green]{config.status}[/green]" if config.status == "active" else config.status)
    if config.created:
        itable.add_row("Created", config.created)
    if config.goal:
        itable.add_row("Goal", escape(config.goal[:120]))
    elif config.description:
        itable.add_row("Description", escape(config.description[:120]))
    if config.approach:
        itable.add_row("Approach", escape(config.approach[:120]))
    console.print(itable)

    # Work artifacts
    console.print()
    atable = Table(title="Work Artifacts")
    atable.add_column("Category", style="cyan")
    atable.add_column("Status")
    atable.add_column("Files")

    artifact_labels = {
        "prd": "PRD",
        "spec": "Spec",
        "design": "Design",
        "plan": "Implementation Plan",
        "test-plan": "Test Plan",
        "impl-plan": "Implementation Plan",
        "research": "Research",
        "decision-history": "Decision History",
    }

    seen = set()
    artifacts = progress.get("artifacts", {})
    for key, label in artifact_labels.items():
        files = artifacts.get(key, [])
        if files:
            atable.add_row(label, "[green]✅[/green]", ", ".join(files[:5]))
            seen.add(key)
    # Any other categories not in the labels map
    for key, files in sorted(artifacts.items()):
        if key not in seen and files:
            atable.add_row(key, "[green]✅[/green]", ", ".join(files[:5]))
    # Check for categories with no artifacts
    for key, label in artifact_labels.items():
        if key not in seen:
            # Only show empty for top-level expected categories
            if key in ("prd", "design", "impl-plan", "test-plan"):
                atable.add_row(label, "[dim]⬜[/dim]", "—")

    if not artifacts:
        atable.add_row("All", "[dim]⬜[/dim]", "No docs/ artifacts found")
    console.print(atable)

    # Sessions & memory
    console.print()
    stable = Table(title="Sessions & Memory")
    stable.add_column("Metric", style="cyan")
    stable.add_column("Count")
    stable.add_column("Source")
    stable.add_row(
        "Sessions", str(progress["sessions"]),
        "analytics.db" if progress["sessions"] > 0 else "[dim]none linked[/dim]"
    )
    stable.add_row(
        "Commits", str(progress["commits"]),
        "git log --grep" if progress["commits"] > 0 else "[dim]none found[/dim]"
    )
    stable.add_row(
        "Session Memories", str(progress.get("session_memories", 0)),
        "analytics.db session_summaries"
    )
    stable.add_row(
        "Knowledge Cards", str(progress.get("knowledge_cards", 0)),
        "analytics.db knowledge"
    )
    console.print(stable)

    # Recent memory keywords
    keywords = progress.get("recent_keywords", [])
    if keywords:
        all_kw = set()
        for kw_str in keywords:
            for kw in kw_str.split(","):
                kw = kw.strip()
                if kw:
                    all_kw.add(kw)
        if all_kw:
            console.print(f"  [dim]Recent topics:[/dim] {escape(', '.join(sorted(all_kw)[:20]))}")

    # Remaining work
    remaining = progress.get("remaining", [])
    if remaining:
        console.print()
        rtable = Table(title="Remaining Work")
        rtable.add_column("#", style="dim")
        rtable.add_column("Item")
        for i, item in enumerate(remaining, 1):
            rtable.add_row(str(i), escape(item))
        console.print(rtable)
    elif progress["commits"] > 0 or progress["sessions"] > 0:
        console.print("\n[dim]No remaining work items defined. Use /feature edit to add.[/dim]")


def _migrate_legacy_markers(dry_run: bool, auto_confirm: bool) -> None:
    """Rewrite pre-rename INITIATIVE markers to FEATURE in the known files.

    --dry-run or no terminal only lists the files,
    --yes writes, and an interactive run asks first.

    Deprecated, remove after 0.2.0 together with the INITIATIVE read shims.
    """
    from .marker_migration import known_files, migrate_files

    pending = migrate_files(known_files(), dry_run=True)
    if not pending:
        return
    console.print(f"Old INITIATIVE markers to rewrite as FEATURE in {len(pending)} file(s):")
    for path in pending:
        console.print(f"  {path}", soft_wrap=True)
    if dry_run or not (auto_confirm or sys.stdout.isatty()):
        return
    if not auto_confirm and not click.confirm(
        f"Rewrite these {len(pending)} file(s)?", default=True
    ):
        return
    failed: list[str] = []
    changed = migrate_files(pending, failed=failed)
    console.print(f"[green]Rewrote {len(changed)} file(s).[/green]")
    if failed:
        for line in failed:
            click.echo(f"Not rewritten: {line}", err=True)
        raise click.exceptions.Exit(1)


@main.command()
@click.option("--dry-run", is_flag=True, help="List what would happen, and change nothing")
@click.option("--yes", "-y", "auto_confirm", is_flag=True, help="Skip confirmation prompts")
def upgrade(dry_run, auto_confirm):
    """Give the files of your projects the names that every agent reads.

    Your private file becomes AGENTS.local.md in every checkout of every catalog project and in the folders above.
    There is a copy first, and what is not clearly yours to move is left alone and named. Before that, markers from
    the time a feature was called an initiative are rewritten. Your own ~/.claude/CLAUDE.md is only read.

    The shared file of a project whose kind you gave (ww project edit NAME --kind personal|company) changes in one commit
    on the local branch chore/agents-md, which is never pushed. At a terminal the kind is asked; --yes is no answer.
    """
    from . import move_files
    from .templates import global_claude_md

    _migrate_legacy_markers(dry_run, auto_confirm)
    report = move_files.run(dry_run, auto_confirm)
    for line in report.lines(dry_run):
        click.echo(line)
    console.print(
        "~/.claude/CLAUDE.md is yours and is not changed. The rules template "
        f"to copy from by hand is {Path(global_claude_md.__file__)}",
        soft_wrap=True,
    )
    if report.errors:
        raise click.exceptions.Exit(1)


@main.group()
def skill():
    """Manage skills."""
    pass


@skill.command("list")
def skill_list():
    """List all skills."""
    config = merged_config()
    if not config.skills:
        console.print("[dim]No skills configured.[/dim]")
        return
    table = Table(title="Skills")
    table.add_column("Name", style="cyan")
    table.add_column("Path")
    table.add_column("Enabled")
    for s in config.skills:
        table.add_row(s.name, s.path, "[green]yes[/green]" if s.enabled else "[red]no[/red]")
    console.print(table)


@skill.command("new")
@click.argument("name")
def skill_new(name):
    """Scaffold a new skill."""
    if not valid_skill_name(name):
        raise click.ClickException(f"{name!r} is refused: {SKILL_NAME_RULE}.")
    skill_dir = GLOBAL_DIR / "skills" / name
    places.mkdir(skill_dir)
    skill_file = skill_dir / "SKILL.md"
    if skill_file.exists():
        console.print(f"[yellow]Already exists:[/yellow] {skill_file}")
        return

    skill_file.write_text(f"""\
---
name: {name}
version: 0.1.0
description: >
  {name} skill — describe what this skill does and when to use it.
triggers:
  - {name}
  - add a trigger phrase here
when-to-use: >
  Describe the exact situation in which this skill should be invoked.
  What user request or context makes it relevant?
---

# {name}

## When to use
Describe when the AI should invoke this skill.

## Steps
1. Step one
2. Step two
3. Step three
""")
    console.print(f"[green]Created:[/green] {skill_file}")
    console.print("[dim]Register it in coworker.yaml:[/dim]")
    console.print(f"  skills:\n    - name: {name}\n      path: skills/{name}")
    console.print(f"[dim]That path is relative to ~/{places.folder().name}, not to the cwd.[/dim]")


@skill.command("import")
@click.argument("folder", required=False, type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--only", multiple=True, metavar="SKILL", help="Import only this skill. Can be given more than once.")
@click.option("--dry-run", is_flag=True, help="Say what would be imported and write nothing.")
@click.option("--force", is_flag=True, help="Also replace an imported skill that you have edited since. It is backed up first.")
def skill_import(folder, only, dry_run, force):
    """Import the skills in FOLDER, called as /coworker:<skill>.

    Without FOLDER, a skill-factory checkout on this machine is looked for, and
    when there is none you are asked for a folder.
    """
    from . import skill_import as importer

    home = Path.home()
    if folder is None:
        folder = importer.find_source(home)
        if folder:
            click.echo(f"Found {folder}")
        elif sys.stdin.isatty():
            answer = click.prompt("No skill-factory was found. Folder to import skills from (empty: none)",
                                  default="", show_default=False).strip()
            folder = Path(answer).expanduser() if answer else None
        if folder is None or not folder.is_dir():
            raise click.ClickException("No folder to import from. Name one: ww skill import <folder>")
    try:
        done = importer.run(folder, home, only=only, dry_run=dry_run, force=force)
    except (ValueError, OSError) as error:
        raise click.ClickException(str(error)) from None
    if not done:
        raise click.ClickException(f"No skill in {folder}: a skill is a folder with a SKILL.md.")
    said = {"new": "would be imported" if dry_run else "imported",
            "updated": "would be updated" if dry_run else "updated",
            "unchanged": "already here, the same",
            "changed-here": "kept: you edited it since the import (--force replaces it, after a backup)",
            "several": "left out: more than one folder has this name; name the folder you want instead",
            "name": "left out: a skill's name may hold only letters, digits, dots, dashes and underscores",
            "link": "left out: its SKILL.md is a link to a file elsewhere",
            "provided": "left out: an installed plugin has a skill of this name (--only imports it anyway)"}
    for name, state in done:
        click.echo(f"  {name}: {said[state]}")
    if not dry_run and any(state in ("new", "updated", "unchanged") for _, state in done):
        if any(state in ("new", "updated") for _, state in done):
            click.echo(f"Written to {importer.destination(home)}. A session started from now on has them as /coworker:<skill>.")
        from .adapters.codex import available
        from .codex_skills import sync_skills

        if available(home):
            try:
                for action in sync_skills(home):
                    click.echo(action)
            except (OSError, ValueError) as error:
                raise click.ClickException(f"Claude import completed, but syncing Codex skills failed: {error}") from None


@skill.command("pending")
@click.option("--approve-all", is_flag=True, help="Approve all pending items")
@click.option("--type", "item_type", default=None, help="Filter by type (lesson, convention, preference)")
def skill_pending(approve_all, item_type):
    """List or approve pending skill review items."""
    from .memory.pending import list_pending, batch_approve

    if approve_all:
        count, refused = batch_approve(item_type)
        console.print(f"[green]Approved {count} pending items[/green]")
        for skill_id, why in refused.items():
            click.echo(f"Not approved: {skill_id}. {why}")
        return

    items = list_pending()
    if not items:
        console.print("[dim]No pending items.[/dim]")
        return

    for item in items:
        status_color = "yellow" if item.get("status") == "pending" else "green" if item.get("status") == "approved" else "red"
        console.print(
            f"[bold]{item['id']}[/bold] "
            f"[{status_color}]{item.get('status', '?')}[/{status_color}] "
            f"[dim](calls: {item.get('tool_call_count', 0)}, "
            f"staged: {item.get('staged_at', '?')[:10]}, session: {item.get('source_session') or '?'})[/dim]"
        )
        # Not through rich: it drops what stands in square brackets.
        click.echo(f"  {item.get('description') or '(no description)'}")


@skill.command("approve")
@click.argument("skill_id")
def skill_approve(skill_id):
    """Approve a pending skill for promotion."""
    from .memory.pending import approve, refusal
    if approve(skill_id):
        console.print(f"[green]Approved: {skill_id}[/green]")
    elif why := refusal(skill_id):
        console.print("[red]Not approved:[/red]", end=" ")
        click.echo(why)
    else:
        console.print(f"[red]Not found: {skill_id}[/red]")


@skill.command("reject")
@click.argument("skill_id")
def skill_reject(skill_id):
    """Reject a pending skill."""
    from .memory.pending import find, reject
    approved = (find(skill_id) or {}).get("status") == "approved"
    if reject(skill_id):
        console.print(f"[yellow]Rejected: {skill_id}[/yellow]")
        if approved:
            click.echo(f"It was approved before and stays installed. To remove it, delete ~/.claude/commands/{skill_id}.md "
                       f"and ~/{places.folder().name}/skills/{skill_id}/")
    else:
        console.print(f"[red]Not found: {skill_id}[/red]")


# ── Project Catalog ───────────────────────────────────────────────────────


@main.group()
def project():
    """Manage project catalog (project.yaml)."""
    pass


@project.command("list")
def project_list():
    """List all tracked projects."""
    catalog = load_project_catalog()
    if not catalog.projects:
        console.print(
            "[dim]No projects configured. Use 'ww project add'.[/dim]"
        )
        return
    table = Table(title="Project Catalog")
    table.add_column("Name", style="cyan")
    table.add_column("Path")
    table.add_column("Upstream")
    table.add_column("Downstream")
    for p in catalog.projects:
        up = ", ".join(u.name for u in p.upstream) or "-"
        down = ", ".join(d.name for d in p.downstream) or "-"
        table.add_row(p.name, p.local_path, up, down)
    console.print(table)


@project.command("show")
@click.argument("name")
def project_show(name):
    """Show details of a single project."""
    catalog = load_project_catalog()
    for p in catalog.projects:
        if p.name == name:
            import yaml
            data = p.model_dump(exclude_none=True)
            # Not through rich: it drops what stands in square brackets and wraps long values.
            click.echo(yaml.dump(data, default_flow_style=False, allow_unicode=True))
            return
    raise click.ClickException(f"Project '{name}' not found.")


def _full_path(path: str) -> str:
    """Hooks and other commands read a project's path from any folder, so `.` must not reach the catalog."""
    return str(Path(path).expanduser().resolve())


@project.command("add")
@click.argument("name")
@click.option("--path", "local_path", default=None, help="Local directory")
@click.option("--repo", default=None, help="Git remote URL")
@click.option("--team", default=None, help="Owning team")
@catalog_alone()
def project_add(name, local_path, repo, team):
    """Add a project to the catalog. A folder in place of NAME is added under the folder's own name."""
    if "/" in name or name in (".", "..", "~"):
        folder = Path(name).expanduser()
        if local_path or not folder.is_dir():
            raise click.ClickException(f"'{name}' is a path, not a name. Write: ww project add <name> --path <folder>")
        local_path, name = name, folder.resolve().name
    catalog = load_project_catalog()
    for p in catalog.projects:
        if p.name == name:
            raise click.ClickException(f"Project '{name}' already exists.")
            return
    if any(isinstance(entry, dict) and entry.get("name") == name for entry in catalog.wrong):
        raise click.ClickException(f"Project '{name}' already exists and is written wrongly. Correct it in the file.")

    entry = ProjectEntry(
        name=name,
        local_path=_full_path(local_path or "."),
        repo=repo or "",
        team=team or "",
    )
    catalog.projects.append(entry)
    save_project_catalog(catalog)
    console.print(f"[green]Added project '{name}' to catalog.[/green]")


@project.command("edit")
@click.argument("name")
@click.option("--path", "local_path", default=None)
@click.option("--repo", default=None)
@click.option(
    "--add-upstream", multiple=True, help="Add upstream project name"
)
@click.option(
    "--add-downstream", multiple=True, help="Add downstream project name"
)
@click.option("--add-kp-url", "kp_url", default=None)
@click.option("--add-kp-type", "kp_type", default="other")
@click.option("--team", default=None, help='Owning team; "" takes it away')
@click.option("--add-owner", "owners", multiple=True, help="Add a person who owns the project")
@click.option("--remove-owner", "not_owners", multiple=True, help="Take an owner away")
@click.option("--oncall", default=None, help='Who is on call for it: a rotation, a group or a person; "" takes it away')
@click.option("--add-slack", "channels", multiple=True, help="Add a Slack channel of the project")
@click.option("--remove-slack", "not_channels", multiple=True, help="Take a Slack channel away")
@click.option("--deploy", "deploy", multiple=True,
              help="A fact about where it runs, KEY=VALUE (env=prod); KEY= takes one away. Never a secret")
@click.option("--kind", type=click.Choice(["personal", "company"]), default=None,
              help="personal: ww upgrade moves its CLAUDE.md to AGENTS.md; company: CLAUDE.md stays and leads to AGENTS.md")
@catalog_alone()
def project_edit(
    name, local_path, repo, add_upstream, add_downstream, kp_url, kp_type, team, owners, not_owners, oncall,
    channels, not_channels, deploy, kind
):
    """Edit a project entry."""
    from .redact import redact

    facts = [(key.strip(), sign, " ".join(value.split())) for key, sign, value in (f.partition("=") for f in deploy)]
    if any(not key or not sign for key, sign, _ in facts):
        raise click.ClickException("--deploy takes KEY=VALUE, for example env=prod")
    for key, _, value in facts:  # the catalog is a plain text file, and these facts go to every session of a feature
        if redact(f"{key}={value}") != f"{key}={value}":
            raise click.ClickException(
                f"--deploy {key} looks like a secret, and the catalog is a plain text file: nothing was saved. "
                "If it is not a secret, give the fact another name.")
    bare = lambda channel: channel.strip().lstrip("#")  # noqa: E731 - "#pay" and "pay" are one channel
    catalog = load_project_catalog()
    for p in catalog.projects:
        if p.name == name:
            if local_path:
                p.local_path = _full_path(local_path)
            if repo:
                p.repo = repo
            for up in add_upstream:
                if not any(u.name == up for u in p.upstream):
                    p.upstream.append(ProjectRef(name=up))
            for down in add_downstream:
                if not any(d.name == down for d in p.downstream):
                    p.downstream.append(ProjectRef(name=down))
            if kp_url:
                p.knowledge_pool.append(
                    KnowledgePoolEntry(url=kp_url, type=kp_type)
                )
            if team is not None:
                p.team = team.strip()
            if oncall is not None:
                p.oncall = " ".join(oncall.split())
            if kind:
                p.kind = kind
            gone = {o.strip() for o in not_owners}
            p.owners = [o for o in p.owners if o not in gone]
            p.owners += [o for o in dict.fromkeys(o.strip() for o in owners) if o and o not in p.owners]
            closed = {bare(c) for c in not_channels}
            p.refs.slack = [s for s in p.refs.slack if bare(s.channel) not in closed]
            for channel in (c.strip() for c in channels):
                if bare(channel) and bare(channel) not in {bare(s.channel) for s in p.refs.slack}:
                    p.refs.slack.append(SlackRef(channel=channel))
            for key, _, value in facts:
                if value:
                    p.deploy[key] = value
                else:
                    p.deploy.pop(key, None)
            save_project_catalog(catalog)
            console.print(f"[green]Updated project '{name}'.[/green]")
            return
    raise click.ClickException(f"Project '{name}' not found.")


@project.command("remove")
@click.argument("name")
@catalog_alone()
def project_remove(name):
    """Remove a project from the catalog."""
    catalog = load_project_catalog()
    before = len(catalog.projects)
    catalog.projects = [p for p in catalog.projects if p.name != name]
    if len(catalog.projects) == before:
        raise click.ClickException(f"Project '{name}' not found.")
        return
    save_project_catalog(catalog)
    console.print(f"[green]Removed project '{name}'.[/green]")


@project.command("sync")
def project_sync():
    """Re-inject static context into IDE configs."""
    mgr = FeatureManager()
    actions = mgr.inject_static_context()
    for action in actions:
        console.print(f"  [green]✓[/green] {action}")
    console.print("[bold green]Static context synced.[/bold green]")


# ── Feature ─────────────────────────────────────────────────────────────


@main.group()
def feature():
    """Manage features."""
    pass


def _refresh_feature_notes(name: str) -> None:
    """Look up the stored notes for the feature in the background."""
    from ww.memory.inject import refresh_in_background

    if refresh_in_background(name):
        console.print("  [dim]Looking up notes from earlier sessions in the background "
                      "(ww memory feature-notes shows them).[/dim]")


def _feature_name(ctx, param, name: str) -> str:
    """The one rule for names, told as a usage error before the command does anything."""
    from .config import _validate_feature_name
    try:
        return _validate_feature_name(name)
    except ValueError as e:
        raise click.BadParameter(str(e))


@feature.command("start")
@click.argument("name", callback=_feature_name)
@click.option("--description", "-d", default="")
@click.option("--project", "-p", "proj_dir", default=None, help="Project directory (default: current)")
@click.option("--role", default="peer", help="Project role: upstream|downstream|peer")
@click.option(
    "--branch", "-b", "branches", default=None,
    help="Branches (comma-separated; default: the branch checked out where the feature is activated)",
)
@click.option(
    "--worktree/--no-worktree", "use_worktree", default=True,
    help="Give the feature its own git worktree beside the project (default: yes, when the project is a git checkout)",
)
def feature_start(name, description, proj_dir, role, branches, use_worktree):
    """Quick-start: create, add project, and activate in one step.

    In a git checkout the feature gets its own worktree at
    <project>-worktrees/<name> on branch feat/<name> (at
    <project>-worktrees/<project>-<name> when the original already sits in
    <project>-worktrees/<project>), and is activated there;
    the original checkout is left as it is.
    """
    from .features.worktree import current_branch, ensure_worktree, main_checkout
    from .rules import load_rules

    load_rules()  # a wrong rules file would stop the activation, after the worktree was made
    pd = Path(proj_dir) if proj_dir else Path.cwd()

    # The catalog lists the original checkout, also when started from a worktree.
    origin_dir = main_checkout(pd) or pd
    target = pd
    if use_worktree:
        try:
            made = ensure_worktree(pd, name)
        except RuntimeError as e:
            console.print(f"[yellow]No worktree ({e}); activating in {pd}.[/yellow]")
            made = None
        if made:
            target, message = made
            console.print(f"  [green]✓[/green] {message}")

    def _project_name(pp: Path) -> str:
        """Resolve a directory to a catalog project name, falling back to basename."""
        try:
            for entry in load_project_catalog().projects:
                if entry.local_path == str(pp.resolve()):
                    return entry.name
        except Exception:
            pass
        return pp.name

    mgr = FeatureManager(project_dir=target)

    try:
        mgr.create(name, description)
    except FileExistsError:
        console.print(f"[yellow]Feature '{name}' exists, activating it.[/yellow]")

    # Always add the current (or -p specified) project
    config = load_feature(name)
    if config:
        proj_name = _project_name(origin_dir)
        if not any(p.name == proj_name for p in config.projects):
            if branches is not None:
                branch_list = [b.strip() for b in branches.split(",") if b.strip()]
            else:
                checked_out = current_branch(target)
                branch_list = [checked_out] if checked_out else []
            config.projects.append(
                FeatureProjectRef(
                    name=proj_name,
                    role=role,
                    branches=branch_list,
                )
            )
            save_feature(config)

    try:
        actions = mgr.activate(name)
        for action in actions:
            console.print(f"  [green]✓[/green] {action}")
    except FileNotFoundError as e:
        # The manager raises this when the named entity is not there. Printing
        # and returning made the command exit 0, so `feature activate nope`
        # read as success to anything scripting it.
        raise click.ClickException(str(e))
    _refresh_feature_notes(name)
    if target != pd:
        console.print(f"  Open sessions for this feature in [bold]{target}[/bold]")


@feature.command("create")
@click.argument("name", callback=_feature_name)
@click.option("--description", "-d", default="")
@click.option("--project", "-p", "proj_dir", default=None, help="Project directory (default: current)")
def feature_create(name, description, proj_dir):
    """Create a new feature."""
    pd = Path(proj_dir) if proj_dir else Path.cwd()
    mgr = FeatureManager(project_dir=pd)
    try:
        mgr.create(name, description)
        console.print(f"[green]Created feature '{name}'[/green]")
    except FileExistsError as e:
        console.print(f"[red]{e}[/red]")


@feature.command("edit")
@click.argument("name", callback=_feature_name)
@click.option("--project", "-p", "proj_dir", default=None, help="Project directory (default: current)")
@click.option("--description", "-d", default=None)
@click.option("--add-project", "add_proj", default=None, help="Add project (name:role:branches)")
@click.option("--add-link", "add_link_spec", default=None, help="Add link (Title|URL)")
@click.option("--add-decision", "add_decision_spec", default=None, help="Add decision (date|decision|rationale|by)")
@click.option("--add-doc", "add_doc_spec", default=None, help="Add reference doc (Title|path)")
@click.option("--tracker-issue", default=None, help="The feature's main issue (owner/repo#number)")
@click.option("--add-person", "people", multiple=True, help="Add or update a person (name|role)")
@click.option("--add-dependency", "dependencies", multiple=True, help="Add or update a dependency (name|what for)")
@click.option("--archive", "do_archive", is_flag=True, default=False, help="Archive the feature")
def feature_edit(name, proj_dir, description, add_proj, add_link_spec, add_decision_spec, add_doc_spec,
                 tracker_issue, people, dependencies, do_archive):
    """Edit an existing feature."""
    # Feature config is global (~/.ww/features/), so --project is not used
    # here; the option is still accepted because the other feature subcommands
    # take it. A resolved path was computed and discarded, which only misled.
    config = load_feature(name)
    if config is None:
        raise click.ClickException(f"Feature '{name}' not found.")
        return

    if description is not None:
        config.description = description
    if tracker_issue is not None:
        from .handoff import ISSUE
        if tracker_issue and not ISSUE.match(tracker_issue):
            raise click.ClickException("--tracker-issue takes owner/repo#number")
        config.tracker_issue = tracker_issue
    for given, kept in ((people, config.people), (dependencies, config.dependencies)):
        for spec in given:
            entry, _, note = (part.strip() for part in spec.partition("|"))
            if not entry:
                raise click.ClickException("--add-person and --add-dependency need a name before the |")
            kept[:] = [e for e in kept if e.name != entry] + [Named(name=entry, note=note)]
    if do_archive:
        config.status = "archived"

    if add_proj:
        parts = add_proj.split(":")
        proj_name = parts[0]
        existing = [p for p in config.projects if p.name == proj_name]
        if existing:
            raise click.ClickException(f"Project '{proj_name}' is already in this feature; nothing was changed.")
        proj = FeatureProjectRef(
            name=proj_name,
            role=parts[1] if len(parts) > 1 else "peer",
            branches=(
                parts[2].split(",") if len(parts) > 2 and parts[2] else []
            ),
        )
        config.projects.append(proj)

    if add_link_spec:
        parts = add_link_spec.split("|", 1)
        config.links.append(
            LinkRef(
                title=parts[0],
                url=parts[1] if len(parts) > 1 else parts[0],
            )
        )

    if add_decision_spec:
        parts = add_decision_spec.split("|", 3)
        config.decisions.append(
            Decision(
                date=parts[0] if len(parts) > 0 else "",
                decision=parts[1] if len(parts) > 1 else "",
                rationale=parts[2] if len(parts) > 2 else "",
                by=parts[3] if len(parts) > 3 else "",
            )
        )

    if add_doc_spec:
        parts = add_doc_spec.split("|", 1)
        config.reference_docs.append(
            ReferenceDoc(
                title=parts[0],
                path=parts[1] if len(parts) > 1 else parts[0],
            )
        )

    save_feature(config)
    console.print(f"[green]Updated feature '{name}'.[/green]")


@feature.command("facts")
@click.argument("name", callback=_feature_name)
@click.option("--project", "-p", "proj_dir", default=".", type=click.Path(), help="The checkout")
@click.option("--session", default="", help="The session that asks; it is left out of the sessions running in the checkout")
def feature_facts(name, proj_dir, session):
    """Print the fixed facts a new session is given: places, the sessions running there, people, documents, decisions."""
    from .facts import facts
    click.echo(facts(name, str(Path(proj_dir).resolve()), session))


@feature.command("list")
@click.option("--project", "-p", "proj_dir", default=None, help="Project directory (default: current)")
@click.option("--verbose", "-v", is_flag=True, default=False)
def feature_list(proj_dir, verbose):
    """List all features for a project."""
    pd = Path(proj_dir) if proj_dir else Path.cwd()
    mgr = FeatureManager(project_dir=pd)
    active = mgr.active_name()
    features = mgr.list_all()
    if not features:
        console.print("[dim]No features found. Use 'ww feature create'.[/dim]")
        return

    table = Table(title="Features")
    table.add_column("Name", style="cyan")
    table.add_column("Status")
    table.add_column("Active")
    if verbose:
        table.add_column("Projects")
    table.add_column("Description")
    for i in features:
        mark = "[green]✓[/green]" if i.name == active else ""
        sc = "green" if i.status == "active" else "dim"
        row = [i.name, f"[{sc}]{i.status}[/{sc}]", mark]
        if verbose:
            proj_str = ", ".join(p.name for p in i.projects) or "-"
            row.append(proj_str)
        row.append(escape(i.description or "-"))
        table.add_row(*row)
    console.print(table)


@feature.command("show")
@click.argument("name", callback=_feature_name)
@click.option("--project", "-p", "proj_dir", default=None, help="Project directory (default: current)")
def feature_show(name, proj_dir):
    """Show full feature config."""
    config = load_feature(name)
    if config is None:
        raise click.ClickException(f"Feature '{name}' not found.")
        return
    data = config.model_dump(exclude_none=True)
    # Not through rich: it drops what stands in square brackets and wraps long values.
    click.echo(yaml.dump(data, default_flow_style=False, allow_unicode=True))


@feature.command("activate")
@click.argument("name", callback=_feature_name)
@click.option("--project", "-p", "proj_dir", default=None, help="Project directory (default: current)")
@click.option("--create", "register", is_flag=True, default=False,
              help="Register the name first when it is new. Makes no docs/features/ folder")
@click.option("--description", "-d", default="", help="With --create: what the feature is")
def feature_activate(name, proj_dir, register, description):
    """Activate a feature (inject context into IDE configs)."""
    pd = Path(proj_dir) if proj_dir else Path.cwd()
    mgr = FeatureManager(project_dir=pd)
    if register and mgr.show(name) is None:
        from .rules import load_rules
        load_rules()  # a wrong rules file would stop the activation, after the name was registered
        try:
            mgr.create(name, description, docs=False)
        except ValueError as e:
            raise click.ClickException(str(e))
    try:
        actions = mgr.activate(name)
        for action in actions:
            console.print(f"  [green]✓[/green] {action}")
    except FileNotFoundError as e:
        # The manager raises this when the named entity is not there. Printing
        # and returning made the command exit 0, so `feature activate nope`
        # read as success to anything scripting it.
        raise click.ClickException(str(e))
    _refresh_feature_notes(name)


@feature.command("deactivate")
@click.option("--project", "-p", "proj_dir", default=None, help="Project directory (default: current)")
def feature_deactivate(proj_dir):
    """Deactivate current feature."""
    pd = Path(proj_dir) if proj_dir else Path.cwd()
    mgr = FeatureManager(project_dir=pd)
    actions = mgr.deactivate()
    for action in actions:
        console.print(f"  [green]✓[/green] {action}")


@feature.command("remove")
@click.argument("name", callback=_feature_name)
@click.option("--project", "-p", "proj_dir", default=None, help="Project directory (default: current)")
@click.option("--force", is_flag=True, default=False, help="Skip confirmation")
def feature_remove(name, proj_dir, force):
    """Remove a feature permanently."""
    pd = Path(proj_dir) if proj_dir else Path.cwd()
    mgr = FeatureManager(project_dir=pd)
    config = mgr.show(name)
    if config is None:
        raise click.ClickException(f"Feature '{name}' not found.")
    had_block = {pd.resolve()} if mgr.active_name() == name else set()
    if not force:
        ok = click.confirm(f"Remove feature '{name}' permanently?", default=False)
        if not ok:
            console.print("[dim]Cancelled.[/dim]")
            return
    try:
        mgr.remove(name)
        console.print(f"[green]Removed feature '{name}'.[/green]")
    except FileNotFoundError as e:
        # The manager raises this when the named entity is not there. Printing
        # and returning made the command exit 0, so `feature activate nope`
        # read as success to anything scripting it.
        raise click.ClickException(str(e))

    # A feature is global; the block it wrote into a private file is per project.
    # Removing it from the project you happen to be in left the block behind
    # everywhere else, so an agent working in another project was still told it
    # had an active feature that no longer exists anywhere. Sweep the catalog
    # for that block, and the worktrees of its projects, where `feature start`
    # writes it — only that block, matched by name, so a project with a
    # different feature active is untouched.
    from .features.worktree import checkouts, left_over, main_checkout
    from .templates.local_claude_md import remove_feature_from_local_md

    places = {pd.resolve(): str(pd)}
    for entry in load_project_catalog().projects:
        places.setdefault(Path(entry.local_path).resolve(), entry.name)
    for folder in list(places):
        for checkout in checkouts(folder):
            places.setdefault(checkout.resolve(), str(checkout))

    swept = []
    for other, shown in places.items():
        if not other.exists() or other == pd.resolve():
            continue
        texts = private_texts_to_change(other)
        updated = {file: new for file, text in texts.items() if (new := remove_feature_from_local_md(text, name)) != text}
        if updated:
            backup.snapshot(updated, "feature-remove")
            for file, text in updated.items():
                write_whole(file, text)
            swept.append(shown)
            had_block.add(other)

    if swept:
        console.print(
            f"[dim]Also cleared the '{name}' block in: {', '.join(swept)}[/dim]"
        )

    # A worktree or a branch can hold work that is nowhere else, so neither is deleted here.
    repos = dict.fromkeys(main for folder in places if folder.is_dir() and (main := main_checkout(folder)))
    left, commands = left_over(list(repos), name, had_block)
    if left:
        console.print("[yellow]Kept[/yellow], because it can hold work that is not merged:")
        for line in left:
            console.print(f"  [dim]{line}[/dim]", soft_wrap=True)
        console.print("  To remove it (git refuses while work in it is not committed or not merged):")
        for command in commands:
            console.print(f"  {command}", soft_wrap=True, markup=False, highlight=False)

    # The docs are deliberately left alone — they hold authored PRDs and specs,
    # and deleting them on a `remove` would be real data loss. What was wrong is
    # that nothing said so: afterwards neither `feature list` nor `feature show`
    # mentions the name, so the tree became invisible and unreachable while
    # still sitting on disk.
    doc_dirs = [pd / "docs" / "features" / name]
    doc_dirs += [p / "docs" / "features" / name for p in
                 (Path(e.local_path) for e in load_project_catalog().projects)
                 if p.exists() and p.resolve() != pd.resolve()]
    kept = [d for d in doc_dirs if d.is_dir()]
    if kept:
        console.print(
            f"[yellow]Kept[/yellow] {len(kept)} docs folder(s) — this only removed "
            f"the feature definition:"
        )
        for d in kept:
            console.print(f"  [dim]{d}[/dim]")
        console.print("  [dim]No command references them now; delete any you do not want.[/dim]")


@main.command()
@click.argument("backup")
@click.option("--yes", "-y", is_flag=True, help="Skip the confirmation prompt")
def restore(backup, yes):
    """Restore files from a backup directory.

    \b
    BACKUP is a directory under ~/.ww/backups, or just its label —
    `ww restore upgrade` takes the newest one labelled upgrade.

    install, upgrade, sync and the feature commands all snapshot the files they
    are about to change and print where the copy went. Nothing could act on
    that: backup.restore existed and no command called it, so the hint pointed
    at an internal function.
    """
    from . import backup as backup_mod

    try:
        target = backup_mod.find(backup)
        if not backup_mod.is_snapshot(target):
            raise click.ClickException(
                f"{target} was not made by a coworker snapshot (its name is not "
                "<date>-<time>-<label>). Copy the files you need from it by hand."
            )

        run = backup_mod.run_of(backup)
        files = [f for folder in run or [target] for f in folder.rglob("*") if f.is_file()]
        if not files:
            raise click.ClickException(f"Backup at {target} holds no files")

        console.print(f"[cyan]{', '.join(map(str, reversed(run))) if len(run) > 1 else target}[/cyan] holds {len(files)} file(s):")
        state_copy = None
        for f in files[:10]:
            orig = Path("/") / f.relative_to(next(folder for folder in run or [target] if f.is_relative_to(folder)))
            note = ""
            if backup_mod.is_claude_state(orig):
                state_copy, note = f, "  (mcpServers only)"
            console.print(f"  [dim]{orig}{note}[/dim]")
        if len(files) > 10:
            console.print(f"  [dim]… and {len(files) - 10} more[/dim]")
        if state_copy:
            console.print(
                "  [dim]~/.claude.json is Claude Code's own state file; only its MCP server list "
                "is put back, and the next `ww sync` writes that list from coworker.yaml "
                f"again. The whole old file stays at {state_copy}.[/dim]"
            )

        if not yes and not click.confirm(
            "Overwrite those paths with the backed-up copies?", default=False
        ):
            console.print("[dim]Cancelled.[/dim]")
            return

        # Of a label, every folder of its last run, the newest first, so that the state before the run stays
        run = backup_mod.run_of(backup)
        try:
            restored = [path for folder in run for path in backup_mod.restore(folder)] if len(run) > 1 else backup_mod.restore(target)
        except FileNotFoundError:  # a program that changes a file all the time had it trimmed: of a label, take the newest
            restored = backup_mod.restore(backup)
    except (FileNotFoundError, ValueError) as exc:
        raise click.ClickException(str(exc))

    console.print(f"[green]Restored {len(restored)} file(s).[/green]")


# ── Deprecated alias ────────────────────────────────────────────────────────
# `initiative` was the pre-rename name for this concept. The group stays as a
# hidden alias so existing scripts keep working, and warns on every use.
# Deprecated, remove after 0.2.0.


@main.group()
def handoff():
    """The feature's handoff, in the checkout's diary and in the tracker."""


@handoff.command("write")
@click.argument("feature_name")
@click.option("--project", "-p", "proj_dir", default=".", help="The checkout (default: current)")
@click.option("--file", "-f", "text", type=click.File(encoding="utf-8"), default="-", help="The text (default: stdin)")
@click.option("--session", envvar=["CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"], default="", help="The session that writes it")
def handoff_write(feature_name, proj_dir, text, session):
    """Add a handoff to the checkout's diary and to the feature's issue on the tracker.

    The text starts with: ## Handoff — <date> — <branch> @ <checkout>, and with — IMPL-<x> at the end of
    that line when it is about one task.
    """
    from .handoff import excluded_text, write
    try:
        done = write(feature_name, str(Path(proj_dir).resolve()), text.read(), session)
    except ValueError as exc:
        raise click.ClickException(str(exc))
    click.echo(f"In the diary: {done.diary}" if done.diary else
               "Not in a diary: the folder is in no git checkout, or the diary could not be written.")
    if done.excluded:
        click.echo(excluded_text(done.excluded))
    if done.tracker:
        click.echo(f"On the tracker: {done.tracker}" + (f"\nBut {done.why}" if done.why else ""))
    else:
        later = "" if not done.diary else (" The next `ww handoff write` sends it." if done.retry else
                                           " A later write sends it once that is settled.")
        click.echo(f"NOT on the tracker: {done.why}.{later}")
    if not done.diary and not done.tracker:
        raise click.ClickException("The handoff is kept nowhere.")


@handoff.command("show")
@click.argument("feature_name")
@click.option("--project", "-p", "proj_dir", default=".", help="The checkout (default: current)")
@click.option("--session", default="", help="The session it is shown to")
@click.option("--task", default="", help="A task of the plan, such as IMPL-K: its last handoff is given in full too")
def handoff_show(feature_name, proj_dir, session, task):
    """Print the handoff a new session should read."""
    from .handoff import show
    click.echo(show(feature_name, str(Path(proj_dir).resolve()), session, task=task))


@handoff.command("auto")
def handoff_auto():
    """Write the handoffs a closed session still owes. Reads the hook payload on stdin."""
    from .handoff import auto
    try:
        payload = json.load(sys.stdin)
    except ValueError as exc:
        raise click.ClickException(f"Invalid JSON on stdin: {exc}")
    session = payload.get("session_id") or ""
    for line in auto(session, payload.get("transcript_path") or ""):
        click.echo(f"{time.strftime('%Y-%m-%d %H:%M')} {session} {line}")


@handoff.command("sweep")
def handoff_sweep():
    """Write the handoffs of sessions that were killed."""
    from .handoff import sweep
    for line in sweep():
        click.echo(f"{time.strftime('%Y-%m-%d %H:%M')} sweep {line}")


@main.group()
def flag():
    """Feature flags: new behaviours and skills, switched on or off (dashboard Settings page)."""


@flag.command("list")
def flag_list():
    """Every flag, whether it is on, and what it switches."""
    from .flags import listing, problem
    if wrong := problem():
        click.echo(f"Warning: {wrong}", err=True)
    for row in listing():
        mark = "on " if row["on"] else "off"
        click.echo(f"{mark}  {row['name']}" + (f"  — {row['what']}" if row["what"] else ""))


@flag.command("is")
@click.argument("name")
def flag_is(name):
    """Print on or off; exit 0 when on, 1 when off, 2 when there is no such flag (for scripts)."""
    from .flags import is_on, known, problem
    if wrong := problem():
        click.echo(f"Warning: {wrong}", err=True)
    if not known(name):
        click.echo(f"Error: No flag named {name}; see `ww flag list`", err=True)
        sys.exit(2)
    on = is_on(name)
    click.echo("on" if on else "off")
    sys.exit(0 if on else 1)


def _flag_set(name: str, on: bool) -> None:
    from .flags import set_flag
    from .settings import Refused
    try:
        set_flag(name, on)
    except KeyError:
        raise click.ClickException(f"No flag named {name}; see `ww flag list`")
    except Refused as reason:
        raise click.ClickException(str(reason))
    click.echo(f"{name}: {'on' if on else 'off'}")


@flag.command("on")
@click.argument("name")
def flag_on(name):
    """Switch a flag on."""
    _flag_set(name, True)


@flag.command("off")
@click.argument("name")
def flag_off(name):
    """Switch a flag off."""
    _flag_set(name, False)


@main.group("initiative", hidden=True)
def initiative_alias():
    """Deprecated alias for `feature`."""
    click.secho(
        "`ww initiative` is deprecated and will be removed after 0.2.0 "
        "— use `ww feature` instead.",
        fg="yellow",
        err=True,
    )


def _register_deprecated_alias() -> None:
    """Mirror every `feature` subcommand onto the deprecated alias group."""
    for name, command in feature.commands.items():
        initiative_alias.add_command(command, name)


_register_deprecated_alias()


# Register sub-command groups from split-out modules
register_memory_commands(main)
register_analytics(main)
register_knowledge_commands(main)
# The auto-worker loop. Its agent spawn did not work until d6d6a8b — the argv
# named a subcommand and two flags that do not exist, and the failure fell
# through to a toolless chat that reported success. Nothing here runs on its
# own: `run --loop` and `find-issues run` are only entered when typed, and
# `run --loop` spawns agent sessions that modify the repository for up to
# --max-hours (default 12), so the first run is worth watching.
register_ask(main)
register_autoworker(main)
register_check(main)
register_options(main)
register_config(main)
register_lead(main)
register_self_install(main)
register_tracker(main)
register_service(main)
register_setup(main)
register_llm_queue(main)
register_purge(main)
register_migrate(main)
register_search(main)
register_session(main)
register_tmux(main)
register_task(main)
register_tui(main)
