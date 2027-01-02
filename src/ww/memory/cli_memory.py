"""Memory CLI — graph and memory management subcommands.

Wired into the main coworker CLI via register_memory_commands(main).
"""

from __future__ import annotations

import os
from pathlib import Path

import click
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from .. import project_files

console = Console()


def _short_path(path: str) -> str:
    """Show a source path relative to the working directory when it is under it.

    This used to strip a hardcoded absolute checkout prefix, so it only ever
    shortened anything on the machine that prefix named; everywhere else the
    full path was printed instead.
    """
    if not path:
        return ""
    try:
        rel = os.path.relpath(path, Path.cwd())
    except ValueError:  # Windows: path and cwd on different drives
        return path
    return path if rel.startswith("..") else rel


def _load_graph():
    """The memory graph; a damaged file is an error that names it, not a traceback."""
    from ww.memory import storage

    try:
        return storage.load_graph()
    except storage.DamagedGraph as exc:
        raise click.ClickException(str(exc))


def _asked(ctx, param, value: str) -> str:
    if not value.strip():
        raise click.BadParameter("it is empty")
    return value


def register_memory_commands(main_group: click.Group) -> None:
    """Register the 'memory' subcommand group on the main CLI."""

    @main_group.group()
    def memory():
        """Manage memory graph and session capture."""
        pass

    @memory.command("init")
    @click.option("--graphify-dir", default=None, help="Path to graphify-out/ directory")
    @click.option(
        "--force",
        is_flag=True,
        help="Rebuild from scratch, discarding the graph already on disk",
    )
    def memory_init(graphify_dir, force):
        """Initialize the memory graph from Graphify output.

        Creates ~/.ww/memory/graph.json seeded with code/document
        structure from Graphify.

        It will not touch a graph that already holds nodes. This builds a fresh
        graph and saves it over the file, so re-running it erased everything the
        memory platform had accumulated — and it used to claim existing edges
        were preserved, which was never true. `ww memory sync` is the
        command that merges new Graphify output into an existing graph.
        """
        from pathlib import Path
        from .. import backup
        from ww.memory.graphify_sync import init_graph_from_graphify
        from ww.memory.storage import GRAPH_PATH, graph_lock, save_graph

        try:
            existing = _load_graph()
        except click.ClickException as exc:
            if not force:
                raise click.ClickException(f"{exc.message}\n--force copies it to the backups and builds a new one.")
            existing = None
        if existing and existing.nodes and not force:
            console.print(
                f"[yellow]Graph already holds {len(existing.nodes)} node(s); "
                f"leaving it alone.[/yellow]"
            )
            console.print(
                "  [cyan]ww memory sync[/cyan] merges new Graphify output into it."
            )
            console.print(
                "  [cyan]--force[/cyan] rebuilds from scratch and discards it."
            )
            return

        gf_path = Path(graphify_dir) if graphify_dir else None
        if gf_path:
            gf_path = gf_path / "graph.json" if gf_path.is_dir() else gf_path

        graph = init_graph_from_graphify(gf_path)
        # A graph that cannot be read is of no use to anybody, so an empty one may take its place.
        if not graph.nodes and existing is not None:
            raise click.ClickException("No Graphify output found, so nothing was changed. Run 'graphify .' first.")
        with graph_lock():
            if GRAPH_PATH.exists():
                backup.snapshot([GRAPH_PATH], "memory-init")
            save_graph(graph)
        console.print(
            f"[green]Graph initialized:[/green] {len(graph.nodes)} nodes, "
            f"{len(graph.links)} edges (schema v{graph.schema_version})"
        )
        if not graph.nodes:
            console.print("It is empty, because no Graphify output was found. The facts of sessions come in as they end; "
                          "for the code, run 'graphify .', then: ww memory sync")

    @memory.command("sync")
    @click.option("--graphify-dir", default=None, help="Path to graphify-out/ directory")
    @click.option("--scan", "repo", default=None, type=click.Path(exists=True, file_okay=False),
                  help="Scan this repository now, and again every week")
    def memory_sync(graphify_dir, repo):
        """Bring the code and documents of the memory graph up to date.

        With --scan, Graphify reads what is committed in the repository, and
        the result replaces the code part: what is gone from the repository
        goes from the graph. Facts of sessions stay. The old graph is copied
        to the backups first.

        Without it, existing Graphify output is added, and nothing is removed.
        """
        import subprocess
        from pathlib import Path
        from ww.memory.graphify_sync import load_graphify_output, rescan, sync_graphify_skeleton
        from ww.memory.storage import DamagedGraph, graph_lock, save_graph

        if repo:
            try:
                done = rescan(Path(repo))
            except DamagedGraph as exc:
                raise click.ClickException(str(exc))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                raise click.ClickException(f"The scan failed, the graph is unchanged: {exc}")
            console.print(
                f"[green]Scan complete:[/green] {done['path']} at {done['commit'][:7]}. {done['removed']} old nodes removed. "
                f"Graph now has {done['nodes']} nodes, {done['links']} edges."
            )
            return

        gf_path = Path(graphify_dir) if graphify_dir else None
        if gf_path:
            gf_path = gf_path / "graph.json" if gf_path.is_dir() else gf_path

        data = load_graphify_output(gf_path)
        if data is None:
            console.print("[yellow]No Graphify output found. Run 'graphify .' first.[/yellow]")
            return

        with graph_lock():
            graph = _load_graph()
            added = sync_graphify_skeleton(graph, data)
            save_graph(graph)
        console.print(
            f"[green]Sync complete:[/green] {added} new items. "
            f"Graph now has {len(graph.nodes)} nodes, {len(graph.links)} edges."
        )

    @memory.command("close")
    @click.argument("session_id", required=False, default=None)
    def memory_close(session_id):
        """Merge a session's pending graph data into graph.json.

        With an id, only that session's dump is merged; with none, every
        pending dump is. Reads pending/<session_id>.json, enriches, dedups and
        merges into graph.json.

        Called by the session-end hook after `memory capture` has written the
        dump. The id used to be required and then ignored — the command always
        processed all of them — so a typo succeeded and closing one session
        drained every other one too.
        """
        from ww.memory.merge_worker import process_all_pending, process_pending
        from ww.memory.storage import PENDING_DIR, DamagedGraph

        if session_id:
            path = PENDING_DIR / f"{session_id}.json"
            if not path.exists():
                raise click.ClickException(
                    f"No pending dump for session {session_id!r}."
                )
        try:
            stats = process_pending(path) if session_id else process_all_pending()
        except DamagedGraph as exc:
            raise click.ClickException(f"{exc}\nThe dumps stay in {PENDING_DIR}.")
        if stats["status"] == "error":
            raise click.ClickException(
                f"The dump of {session_id} cannot be merged and is now in {PENDING_DIR / 'rejected'}: {stats['error']}"
            )
        sessions = stats.get("sessions_processed", int(stats["status"] == "ok"))
        rejected = stats.get("rejected", 0)

        if rejected:
            console.print(f"[yellow]{rejected} dump(s) cannot be merged and are now in {escape(str(PENDING_DIR / 'rejected'))}[/yellow]")
        if sessions:
            console.print(
                f"[green]Session close processed:[/green] "
                f"{sessions} sessions, "
                f"+{stats['added_nodes']} nodes, +{stats['added_edges']} edges, "
                f"{stats['deduped']} deduped, {stats['graph_misses']} misses"
            )
        elif not rejected:
            console.print("[yellow]No pending sessions to process.[/yellow]")

    @memory.command("query")
    @click.argument("question", callback=_asked)
    @click.option("--top-k", "-k", type=click.IntRange(min=1), default=50, help="Max results per source (default: 50)")
    @click.option("--budget", default=2000, help="Token budget per section (default: 2000)")
    @click.option("--min-score", default=0.3, type=float, help="Min score for vector results (default: 0.3)")
    @click.option("--mode", default="both", type=click.Choice(["graph", "vector", "both"]),
                  help="Search mode (default: both)")
    def memory_query(question, top_k, mode, budget, min_score):
        """Query the memory graph + vector memory, and Claude Code's own memory.

        Graph search: graphify seed scoring → BFS traversal (max depth 6)
        with decay-weighted ranking. Results cut by token budget.
        Vector search: mem0 hybrid retrieval with min_score quality filter.
        Claude's own memory: its notes that hold the words of the question, at most 5; not with --mode graph.
        """
        from ww.memory.graph import Graph
        from ww.memory.query import query as graph_query

        graph = Graph()
        if mode != "vector":
            try:
                graph = _load_graph()
            except click.ClickException as exc:
                if mode == "graph":
                    raise
                click.echo(f"{exc.message}\nOnly the notes were searched.")
        # Only a graph-only request is blocked by an empty graph. This guard
        # used to run before the mode check, so `--mode vector` — which does not
        # read the graph at all, and is exactly what a user wants when the graph
        # is empty — was refused for a reason that did not apply to it.
        if mode == "graph" and not graph.nodes:
            console.print("[dim]Graph is empty. Run 'ww memory init' first.[/dim]")
            return

        mem0 = None
        if mode in ("vector", "both"):
            try:
                from ww.memory.mem0_client import Mem0Client
                mem0 = Mem0Client.from_config()
            except Exception:
                console.print("[dim]mem0 not available — vector search skipped[/dim]")

        result = graph_query(
            graph, question, mode=mode, mem0_client=mem0,
            top_k=top_k, min_score=min_score, budget=budget,
        )

        graph_results = result["graph_results"]
        vector_results = result["vector_results"]

        # Graph results
        if graph_results:
            t = Table(title=f"🔗 Knowledge Graph ({len(graph_results)} results)")
            t.add_column("#", style="dim")
            t.add_column("Label", style="cyan")
            t.add_column("Type")
            t.add_column("File")
            t.add_column("W", justify="right")
            for i, r in enumerate(graph_results, 1):
                label = escape(r.get("label", "")[:120])
                source = escape(_short_path(r.get("source_file") or "")[:50])
                t.add_row(
                    str(i), label, r.get("type", ""),
                    source,
                    f"{r.get('path_weight', 0):.2f}"
                )
            console.print(t)

        # Vector/mem0 results
        if vector_results:
            console.print()
            t2 = Table(title=f"🧠 Session Memory ({len(vector_results)} results)")
            t2.add_column("#", style="dim")
            t2.add_column("Memory")
            t2.add_column("Type")
            t2.add_column("Score", justify="right")
            for i, r in enumerate(vector_results, 1):
                meta = r.get("metadata", {})
                t2.add_row(
                    str(i), escape(r.get("memory", "")[:120]),
                    escape(meta.get("type", "")),
                    f"{r.get('score', 0):.2f}"
                )
            console.print(t2)
        if mem0 is not None and mem0.search_error:
            click.echo(f"The search of the notes failed, so this says nothing about them: {mem0.search_error}")

        own = ""
        if mode != "graph":
            from ww.memory import claude_memory

            hits, unread = claude_memory.find(question, limit=min(top_k, claude_memory.SHOWN))
            own = f" | Claude's own: {len(hits)}"
            if hits or unread:
                click.echo("\n" + claude_memory.said(hits, unread))

        console.print(
            f"[dim]Graph: {result['stats']['graph_hits']} | "
            f"Vector: {result['stats']['vector_hits']}{own} | "
            f"Shown: {len(graph_results)} + {len(vector_results)} (budget: {budget}T, min-score: {min_score})[/dim]"
        )

    @memory.command("metrics")
    def memory_metrics():
        """Show the evolution metrics report — is the agent getting smarter?"""
        from ww.memory.metrics import get_metrics_report

        console.print(get_metrics_report())

    @memory.command("capture")
    def memory_capture():
        """Session-end capture: read the hook payload on stdin, then reconcile.

        process_session_end is the loop's session-end stage — it back-fills
        missed captures from the transcript and assesses whether a pattern is
        skill-worthy — and nothing called it. The design reserved
        `ww memory close` for this, but that name went to the graph
        command, so the stage was unreachable rather than missing.

        Reads {"session_id", "transcript_path"} from stdin: the same flat
        payload every Claude Code hook receives. Its "cwd", when present,
        names the project if the transcript does not (the OpenCode plugin's).

        Wired to the Stop hook by setup/install.sh. That is one LLM call per
        session — the cheap half of capture. process_turn, the per-PostToolUse
        half, is an LLM call per tool call and stays unwired.

        Exits 0 without a word when no model may be asked, so a machine that is
        not set up is quiet rather than reporting the same thing after every
        session. A genuine failure exits non-zero, says why, and leaves its
        kind in ~/.ww/memory/audit.log.
        """
        import json as _json
        import sys

        raw = sys.stdin.read()
        if not raw.strip():
            raise click.ClickException("No hook payload on stdin")

        try:
            payload = _json.loads(raw)
        except _json.JSONDecodeError as exc:
            raise click.ClickException(f"Invalid JSON on stdin: {exc}")

        session_id = payload.get("session_id") or ""
        transcript_path = payload.get("transcript_path") or ""
        if not session_id:
            raise click.ClickException("Hook payload has no session_id")
        if not transcript_path:
            raise click.ClickException("Hook payload has no transcript_path")

        from ww import settings

        if not settings.get("memory.capture"):
            console.print("Not captured: memory.capture is off (ww config set memory.capture true).")
            return

        from ww.llm_queue import put
        from ww.memory.capture import capture_session
        from ww.memory.llm import model_available
        from ww.memory.mem0_client import SearchModelMissing, StoreBusy

        job = {"session_id": session_id, "transcript_path": transcript_path, "cwd": payload.get("cwd") or ""}

        if not model_available():
            return  # no `claude` command and no cloud model allowed: model features are off (DSGN-D)
        try:
            result = capture_session(**job)
        except SearchModelMissing:
            put("capture", session_id, job)
            console.print("Queued: the search model is still to be fetched; done at a later session start or end.")
            return
        except StoreBusy:
            put("capture", session_id, job)
            console.print("Queued: another process has the lesson store open; done at a later session start or end.")
            return
        except Exception as exc:
            raise click.ClickException(f"{session_id}: {exc}")

        if result.unavailable is not None:
            if result.unavailable.retry_later:
                put("capture", session_id, job)
                console.print("Queued: Haiku did not answer and cloud_llm is off; retried at the next session start or end.")
            return
        if result.error:
            raise click.ClickException(result.error)

        console.print(
            f"Reconciled: {result.reconciled}, "
            f"Lessons: {len(result.lessons)}, "
            f"Skills staged: {len(result.skills_staged)}"
        )

    @memory.command("stats")
    def memory_stats():
        """Show memory graph statistics."""
        from ww.memory.decay import compute_effective_weight, query_filter
        from datetime import datetime, timezone

        graph = _load_graph()
        if not graph.nodes:
            console.print("[dim]Graph is empty.[/dim]")
            return

        now = datetime.now(timezone.utc)

        # Count by type and provenance
        type_counts: dict[str, int] = {}
        prov_counts: dict[str, int] = {}
        for n in graph.nodes:
            type_counts[n.type] = type_counts.get(n.type, 0) + 1
            prov_counts[n.provenance] = prov_counts.get(n.provenance, 0) + 1

        # Edge weight distribution
        normal = stale = suppressed = 0
        for e in graph.links:
            ew = compute_effective_weight(e.base_weight, e.last_traversed_at, now)
            qf = query_filter(ew)
            if qf == "normal":
                normal += 1
            elif qf == "stale":
                stale += 1
            else:
                suppressed += 1

        table = Table(title="Memory Graph Stats")
        table.add_column("Metric", style="cyan")
        table.add_column("Value")

        table.add_row("Schema version", graph.schema_version)
        table.add_row("Total nodes", str(len(graph.nodes)))
        for t, c in sorted(type_counts.items()):
            table.add_row(f"  {t}", str(c))
        table.add_row("Total edges", str(len(graph.links)))
        for p, c in sorted(prov_counts.items()):
            table.add_row(f"  {p}", str(c))
        table.add_row("Edge health", f"{normal} normal, {stale} stale, {suppressed} suppressed")

        console.print(table)


    # ── session capture + mem0 operations ───────────────────────────────
    # Moved here from the orphaned coworker/cli_memory.py, which nothing
    # imported: its `train` was referenced by the dashboard and by
    # memory/metrics.py, so the CLI told users to run a command that did
    # not exist. Its sync/close were dropped - the live ones are different
    # commands with the same names.
    @memory.command("search")
    @click.argument("query", callback=_asked)
    @click.option("--project", default=None, help="Filter by project")
    @click.option("--limit", type=click.IntRange(min=1), default=10,
                  help="Max results: this many of the stored notes and this many of Claude's own (default: 10)")
    @click.option("--days", type=click.IntRange(min=1, max=36500), default=None, help="Only notes of the last N days")
    @click.option("--all", "everything", is_flag=True, help="Notes of all time, without looking at recent ones first")
    def memory_search(query, project, limit, days, everything):
        """Search cross-session memory: the last 10 days first, then 30 days, then all (newest session first).

        Claude Code's own memory is searched too and comes first, whatever its age unless --days is given.
        """
        from collections import Counter

        from ww.analytics.normalize import without_container
        from ww.memory import claude_memory
        from ww.memory.mem0_client import Mem0Client

        if project:
            # app-worktrees holds the checkouts of app; its notes are kept under app.
            project = without_container(project)
        # Before the store, which can be missing or fail: these notes need nothing of it.
        own, unread = claude_memory.find(query, project, days, limit)
        if own or unread:
            click.echo(claude_memory.said(own, unread) + "\n")

        try:
            mem0 = Mem0Client.from_config()
        except Exception as e:
            if own:  # an answer all the same, as with `ww memory query`
                click.echo(f"Only Claude's own memory was searched: {e}")
                return
            # The search did not happen, so the exit status must not claim it
            # did. This printed the reason and returned 0.
            raise click.ClickException(f"mem0 unavailable: {e}")

        filters = {"project": project} if project else {}
        from ww.memory import recent

        steps = (None,) if everything else ((days,) if days else recent.STEPS)
        fetched = mem0.search(query=query, filters=filters if filters else None,
                              top_k=limit if everything else limit * recent.WIDER, track_use=False)
        if getattr(mem0, "search_error", None):
            raise click.ClickException(f"The search failed, so this says nothing about the question: {mem0.search_error}")
        results, period = recent.pick(fetched, limit, steps)
        mem0.mark_used(results)
        if not results and project and not mem0.list_entries(filters={"project": project}, top_k=1):
            # Seven searches in December 2026 named a project that has no notes, and each agent took it for "not known".
            names = Counter((e.get("metadata") or {}).get("project") for e in mem0.list_entries(top_k=100_000))
            known = ", ".join(name for name, _ in names.most_common(12) if name)
            if known:  # an empty store, or one that could not be read, says nothing about the name
                click.echo(f'No notes are kept under the project "{project}", so this says nothing about the question. '
                           f"Search again without --project, or with one of: {known}")
                return
        if not results and fetched:
            click.echo(f"No matching memories in the last {steps[-1]} days; search again without --days.")
            return
        if not results:
            console.print("[dim]No matching memories found.[/dim]" if not own else "[dim]No session notes match.[/dim]")
            return
        click.echo(recent.said(period, steps) + "\n")
        for r in results:
            meta = r.get("metadata", {})
            when = str(r.get("created_at") or "")[:10]
            session = str(meta.get("source_session") or "")[:8]
            console.print(
                f"[bold]{escape(str(meta.get('topic', '?')))}[/bold] "
                f"[dim]({escape(str(meta.get('type', '?')))}, {escape(str(meta.get('state', '?')))}"
                f"{', ' + when if when else ''}{', session ' + escape(session) if session else ''})[/dim]"
            )
            # Not through rich: it reads [brackets] as markup and breaks a long path or command.
            click.echo(f"  {r.get('memory', '')}\n")


    @memory.command("feature-notes")
    @click.argument("feature")
    @click.option("--context", default="", help="More words about the work at hand, added to the search text.")
    @click.option("--limit", default=None, type=int, help="How many notes (default 5).")
    @click.option("--all-kinds", is_flag=True,
                  help="Also show notes that are not something the user said (facts about files, session details).")
    @click.option("--write", "write", is_flag=True,
                  help="Save the notes for the SessionStart hook, which gives them to new sessions on FEATURE.")
    def memory_feature_notes(feature, context, limit, all_kinds, write):
        """Show the stored notes that are given to sessions on FEATURE.

        Without --write it prints the block and writes nothing. With --write it
        saves the block to ~/.ww/memory/feature-notes/FEATURE.md;
        `ww feature activate` and `start` do that in the background.
        An empty file named `off` in that folder turns the notes off.
        A search that finds nothing leaves the saved file as it is, because a
        search that failed also comes back empty; delete the file to clear it.
        The search does not count as a use of the notes it finds.
        """
        from ww.config import load_feature
        from ww.memory.inject import (
            FEATURE_NOTES, feature_block, feature_query, notes_switched_off, pick_for_feature, write_feature_notes,
        )
        from ww.memory.mem0_client import Mem0Client

        config = load_feature(feature)
        if config is None:
            raise click.ClickException(f"no feature named {feature}")
        projects = [p.name for p in config.projects]
        if not projects:
            raise click.ClickException(f"feature {feature} lists no project, so there is nothing to search")
        if write and notes_switched_off():
            click.echo(f"{feature}: notes are switched off; nothing searched or saved")
            return
        try:
            mem0 = Mem0Client.from_config()
        except Exception as e:
            raise click.ClickException(f"mem0 unavailable: {e}")
        query = feature_query(config.name, config.description, config.goal, config.approach, context)
        notes = pick_for_feature(mem0, query, projects, limit or FEATURE_NOTES, rules_only=not all_kinds)
        click.echo(f"search text ({len(query)} characters): {query}")
        click.echo(f"projects: {', '.join(projects)}")
        click.echo(f"scores: {', '.join(format(r.get('score') or 0, '.3f') for r in notes) or '-'}")
        click.echo("")
        block = feature_block(config.name, notes)
        click.echo(block)
        if not write:
            return
        if not notes:
            # A search that failed also comes back empty (Mem0Client.search
            # logs the error and returns nothing). Do not let it wipe a file
            # that holds notes.
            click.echo(f"{feature}: the search failed or found nothing; the saved file is left as it is")
        else:
            click.echo(f"{feature}: saved {len(notes)} notes to {write_feature_notes(config.name, block)}")

    @memory.command("refresh")
    def memory_refresh():
        """Refresh the memory snapshot and the wrong-history rules in the private file of the home folder."""
        from ww.memory.inject import build_snapshot, inject_into_local_md
        from ww.memory.mem0_client import Mem0Client
        from ww.memory.wrong_history import build_snapshot as build_wh_snapshot, inject_into_local_md as inject_wh

        try:
            local_md = project_files.private_file_for_writing(Path.home())
        except project_files.NotWritten as error:
            raise click.ClickException(str(error)) from None
        changed = False

        # Memory snapshot
        try:
            mem0 = Mem0Client.from_config()
            snapshot = build_snapshot(mem0)
            if inject_into_local_md(str(local_md), snapshot):
                changed = True
                console.print("[green]Memory snapshot refreshed.[/green]")
        except Exception as e:
            console.print(f"[yellow]Memory snapshot skipped (mem0 unavailable): {e}[/yellow]")

        # Wrong-history rules
        try:
            wh_snapshot = build_wh_snapshot()
            if inject_wh(str(local_md), wh_snapshot):
                changed = True
                console.print("[green]Wrong-history rules injected.[/green]")
        except Exception as e:
            console.print(f"[yellow]Wrong-history injection failed: {e}[/yellow]")

        if changed:
            from ww.adapters.claude import take_out_of_others
            take_out_of_others(local_md)
        else:
            console.print("[dim]Both snapshots unchanged.[/dim]")


    @memory.command("fetch-model")
    def memory_fetch_model():
        """Download the model that finds notes by meaning (66 MB), once.

        The SessionStart hook runs this in the background; no other step downloads it.
        """
        from datetime import datetime

        from ww.memory import search_model

        try:
            done = search_model.fetch()
        except Exception as exc:  # noqa: BLE001 - the library raises many kinds; the next session start tries again
            raise click.ClickException(f"{datetime.now():%Y-%m-%d %H:%M} the search model was not fetched: {exc}")
        if done:
            click.echo(f"{datetime.now():%Y-%m-%d %H:%M} {done}")

    @memory.command("curate")
    @click.option("--if-due", is_flag=True,
                  help="Run only when the 7-day interval (spec §4.3) has elapsed")
    @click.option("--state", "state_path", default=None, help="Override the last-run stamp path")
    @click.option("--export", "export_path", default=None, help="Override the MEMORY.md export path")
    def memory_curate(if_due, state_path, export_path):
        """Run curator maintenance: mark stale, archive, score, export MEMORY.md."""
        from ww.memory.curator import (
            DEFAULT_EXPORT_PATH,
            is_due,
            mark_ran,
            run_curator,
        )

        if if_due and not is_due(state_path=state_path):
            console.print("[dim]Curator not due (last run within 7 days).[/dim]")
            return

        from ww.memory.mem0_client import Mem0Client

        try:
            mem0 = Mem0Client.from_config()
        except Exception as e:
            # --if-due is how the Stop hook calls this, once per session; it
            # must stay quiet, or an unconfigured machine reports the same
            # missing key after every session. Invoked by hand, the curator
            # did not run and the exit status should say so.
            if if_due:
                console.print(f"[dim]Curator skipped (mem0 unavailable): {e}[/dim]")
                return
            raise click.ClickException(f"mem0 unavailable: {e}")

        stats = run_curator(mem0, export_path=export_path or DEFAULT_EXPORT_PATH)
        # Only a clean run counts as "ran", so a failing one retries next session.
        if not stats.get("errors"):
            mark_ran(state_path=state_path)

        if stats.get("errors"):
            console.print(f"[yellow]Curator finished with errors: {stats['errors']}[/yellow]")
        console.print(
            f"[green]Curator:[/green] {stats.get('revived', 0)} active again, {stats['stale_marked']} stale, "
            f"{stats['archived']} archived, {stats.get('scored', 0)} scored, "
            f"{stats['exported_entries']} exported"
        )

    @memory.command("train")
    @click.option("--limit", default=None, type=int, help="Max sessions to process")
    @click.option("--target-skills", default=10, type=int, help="Target skills to stage")
    @click.option("--target-experiences", default=10, type=int, help="Target experiences to store")
    @click.option("--skip-existing/--no-skip-existing", default=True, help="Skip sessions with existing entries")
    def memory_train(limit, target_skills, target_experiences, skip_existing):
        """Batch-train mem0 from all past sessions in analytics.db."""
        from ww.memory.train import AWAY_AFTER, run_training_pipeline
        from ww.memory.mem0_client import BriefClient, Mem0Client
        from ww.memory.llm import LLMClient, model_available
        from ww.analytics.db import get_db

        if not model_available():
            console.print("[red]The model is not available: there is no `claude` command and "
                          "cloud_llm allows no cloud model with its key set.[/red]")
            return
        try:
            Mem0Client.from_config().close()
            mem0 = BriefClient()  # others read the store while the model works
            llm = LLMClient()
            db = get_db()
        except Exception as e:
            console.print(f"[red]Setup failed: {e}[/red]")
            return

        console.print("[bold]Starting training pipeline...[/bold]")
        stats = run_training_pipeline(
            mem0,
            llm,
            db,
            limit=limit,
            skip_existing=skip_existing,
            target_skills=target_skills,
            target_experiences=target_experiences,
        )
        console.print(
            f"[green]Training complete: {stats['sessions_processed']} sessions, "
            f"{stats['lessons_extracted']} lessons[/green]"
        )
        if stats.get("stopped"):
            click.echo(f"The model gave no answer for {AWAY_AFTER} sessions in a row, so training stopped. "
                       "Run it again when the model answers.")
        if waiting := stats.get("queued", 0) + stats.get("waiting", 0):
            click.echo(f"{waiting} session{' waits' if waiting == 1 else 's wait'} in the queue; "
                       "tried again at a later session start or end, or with ww llm-queue retry.")
        if stats["errors"]:
            console.print(f"[yellow]{len(stats['errors'])} error{'' if len(stats['errors']) == 1 else 's'}[/yellow]")
            for line in stats["errors"][:5]:
                click.echo(line)


    @memory.command("validate")
    @click.argument("task", required=False)
    @click.option("--task-file", default=None, type=click.Path(exists=True), help="Path to file containing task definition")
    @click.option("--compare-baseline/--no-compare-baseline", is_flag=True, default=False, help="Run A/B comparison")
    def memory_validate(task, task_file, compare_baseline):
        """Run Claude SDK validation harness — A/B comparison of baseline vs memory-augmented agent."""
        if not task and not task_file:
            console.print("[red]Provide a task description or --task-file[/red]")
            return

        from ww.memory.validate import run_validation

        console.print("[bold]Running validation harness...[/bold]")
        report = run_validation(task or "", task_file=task_file)
        console.print("\n[bold]Results:[/bold]")
        console.print(f"  Baseline tool calls:     {report['baseline']['tool_calls']}")
        console.print(f"  Memory-augmented calls:  {report['with_memory']['tool_calls']}")
        console.print(f"  Tool call reduction:     {report['tool_call_reduction']}")
        console.print(f"  Baseline assumptions:    {report['baseline']['incorrect_assumptions']} incorrect")
        console.print(f"  Memory assumptions:      {report['with_memory']['incorrect_assumptions']} incorrect")
        console.print(f"  Skills invoked:          {', '.join(report['with_memory']['skills_invoked']) or 'none'}")
        console.print(f"  Experiences retrieved:   {', '.join(report['with_memory']['experiences_retrieved']) or 'none'}")
        console.print(f"  [bold]Verdict: {report['verdict'].upper()}[/bold]")
        console.print(f"  Elapsed: {report['elapsed_seconds']}s")


    @memory.command("wrong-history")
    @click.argument("action", type=click.Choice(["record", "index"]))
    @click.option("--summary", default=None, help="One-line summary of the mistake")
    @click.option("--rule", "prevention_rule", default=None, help="Prevention rule")
    @click.option("--severity", default="high", type=click.Choice(["critical", "high", "medium", "low"]))
    @click.option("--category", default="code-quality", type=click.Choice(["tool-use", "code-quality", "process", "communication", "design"]))
    @click.option("--what", "what_happened", default="", help="What happened")
    @click.option("--why", "root_cause", default="", help="Root cause")
    @click.option("--fix", "fix_desc", default="", help="What was done to fix it")
    def memory_wrong_history(action, summary, prevention_rule, severity, category, what_happened, root_cause, fix_desc):
        """Manage wrong-history entries — record mistakes or rebuild index."""
        from ww.memory.wrong_history import record_entry, _rebuild_index

        if action == "index":
            count, path = _rebuild_index()
            console.print(
                f"[green]Wrong-history INDEX rebuilt:[/green] {count} entries -> {path.resolve()}", soft_wrap=True
            )
            return

        if action == "record":
            if not summary or not prevention_rule:
                raise click.UsageError("--summary and --rule are required for record")
            path, created = record_entry(
                summary=summary,
                prevention_rule=prevention_rule,
                severity=severity,
                category=category,
                what_happened=what_happened,
                root_cause=root_cause,
                fix=fix_desc,
            )
            if created:
                click.echo(f"Created wrong-history entry: {path.resolve()}")
            elif path:
                click.echo(f"Already recorded: {path.resolve()}")
            else:
                console.print("[red]Failed to create entry[/red]")

    @memory.command("qdrant-steps")
    def memory_qdrant_steps():
        """Print the manual steps for an optional Qdrant server on this system."""
        from ww.qdrant_steps import steps

        click.echo(steps(), nl=False)
