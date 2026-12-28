"""Merge worker — enrich, validate, dedup, and merge pending session dumps.

Spec §8.3: single-threaded merge worker triggered by the session-end hook
(ww memory close). Reads pending/<session>.json, puts the facts under
the session's real id, folds what is known, and atomically writes graph.json.
"""

from __future__ import annotations

import difflib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from .. import places
from .graph import Graph, Node, Edge
from .confidence import confidence_to_score
from .storage import (
    PENDING_DIR,
    graph_lock,
    load_graph,
    save_graph,
    write_json_atomic,
)

logger = logging.getLogger(__name__)


def process_pending(pending_path: Path | None = None) -> dict:
    """Merge one session's dump into graph.json and delete it; returns what was added.

    A dump that cannot be merged goes to pending/rejected/, so that it does not
    stop the ones after it.
    """
    pending_path = pending_path or _find_next_pending()
    if pending_path is None:
        return {"status": "no_pending", "added_nodes": 0, "added_edges": 0}
    with graph_lock():
        if not pending_path.exists():  # merged by another process while this one waited
            return {"status": "no_pending", "added_nodes": 0, "added_edges": 0}
        graph = load_graph()
        try:
            dump = json.loads(pending_path.read_text())
            stats = _merge(graph, dump, dump.get("session_id") or pending_path.stem)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            aside = pending_path.parent / "rejected"
            aside.mkdir(exist_ok=True)
            pending_path.replace(aside / pending_path.name)
            logger.error("Set aside %s, which cannot be merged: %s", pending_path.name, exc)
            return {"status": "error", "error": str(exc)}
        save_graph(graph)
        pending_path.unlink()
    logger.info("Merged %s: %s", pending_path.name, stats)
    return stats


def _merge(graph: Graph, dump: dict, session_id: str) -> dict:
    """Add the facts of one session to the graph. A fact that is there already is refreshed, not added again."""
    stats = {"status": "ok", "added_nodes": 0, "added_edges": 0, "graph_misses": 0, "deduped": 0}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    at = {n.id: n.id for n in graph.nodes}  # an id in the dump -> the node that stands for it

    for raw in dump.get("nodes", dump.get("session_nodes", [])):
        said = raw.get("id") or raw.get("label") or "unknown"
        node = _enrich_node({**raw, "id": _own_id(said, raw.get("type"), session_id)}, session_id, now)
        known = node.id in at
        at[said] = at[node.id] = kept = node.id if known else _dedup_and_merge(graph, node)
        if kept == node.id and not known:
            graph.nodes.append(node)
            stats["added_nodes"] += 1
        else:
            stats["deduped"] += 1

    links = {(e.source, e.target, e.relation): e for e in graph.links}
    for raw in dump.get("edges", dump.get("session_edges", [])):
        edge = _enrich_edge(raw, session_id, now)
        edge.source, edge.target = at.get(edge.source), at.get(edge.target)
        if not edge.source or not edge.target or edge.source == edge.target:
            stats["graph_misses"] += 1
            continue
        there = links.get((edge.source, edge.target, edge.relation))
        if there:
            there.last_traversed_at = now
            there.base_weight = max(there.base_weight, edge.base_weight)
            continue
        links[(edge.source, edge.target, edge.relation)] = edge
        graph.links.append(edge)
        stats["added_edges"] += 1
    return stats


def _own_id(said: str, kind: str | None, session_id: str) -> str:
    """The id under the real session. The model does not know the session's id and used to make one up,
    so facts of different sessions shared an id and none led back to its session."""
    return session_id if kind == "session" else f"{session_id}::{said.rsplit('::', 1)[-1]}"


def process_all_pending() -> dict:
    """Process ALL pending session dumps.

    Called on startup or when catching up after a crash.
    Returns aggregate stats.
    """
    total = {"status": "ok", "sessions_processed": 0, "added_nodes": 0, "added_edges": 0, "graph_misses": 0, "deduped": 0, "rejected": 0}
    for pending_path in sorted(PENDING_DIR.glob("*.json")):
        stats = process_pending(pending_path)
        if stats["status"] == "ok":
            total["sessions_processed"] += 1
            total["added_nodes"] += stats["added_nodes"]
            total["added_edges"] += stats["added_edges"]
            total["graph_misses"] += stats.get("graph_misses", 0)
            total["deduped"] += stats.get("deduped", 0)
        elif stats["status"] == "error":
            total["rejected"] += 1
    return total


# ── Enrichment ──────────────────────────────────────────────────────────────


def _enrich_node(raw_node: dict, session_id: str, now: str) -> Node:
    """Add provenance, timestamps, and defaults to a raw session node."""
    return Node(
        id=raw_node.get("id", f"{session_id}::unknown"),
        type=raw_node.get("type", "session"),
        provenance="capture",
        label=raw_node.get("label", raw_node.get("id", "")),
        source_file=raw_node.get("source_file"),
        related_file=raw_node.get("related_file"),
        last_seen=now,
        session_count=1,
        metadata={**(raw_node.get("metadata") or {}), "sessions": [session_id]},
    )


def _enrich_edge(raw_edge: dict, session_id: str, now: str) -> Edge:
    """Add base_weight, last_traversed_at, and provenance to a raw edge.

    Spec §4.2: base_weight = confidence_to_score(confidence).
    Spec §3.3 v1-gap: last_traversed_at is refreshed here so decay fires in v1.
    """
    confidence = raw_edge.get("confidence", "AMBIGUOUS")
    score = confidence_to_score(confidence)
    return Edge(
        source=raw_edge["source"],
        target=raw_edge["target"],
        relation=raw_edge.get("relation", "references"),
        confidence=confidence,
        confidence_score=score,
        base_weight=score,
        last_traversed_at=now,  # refreshed on every session reference (v1 decay trigger)
        source_file=raw_edge.get("source_file"),
        provenance="capture",
    )


# ── Dedup ───────────────────────────────────────────────────────────────────


def _dedup_and_merge(graph: Graph, new_node: Node) -> str:
    """Deduplicate a session node against existing graph nodes.

    Spec §4.3: same type + related_file + similar label (>0.7) → merge.
    Returns the effective node ID (existing if merged, new_node.id if unique).

    _similarity is pinned to difflib.SequenceMatcher (spec §4.3 review #7).
    """
    if new_node.type == "session":  # two sessions are two, however alike their labels
        return new_node.id
    for existing in graph.nodes:
        if existing.type != new_node.type:
            continue
        if existing.related_file and new_node.related_file:
            if existing.related_file != new_node.related_file:
                continue
        if _similarity(existing.label, new_node.label) > 0.7:
            # Merge: increment count, update timestamp
            existing.session_count = existing.session_count + 1
            existing.last_seen = new_node.last_seen
            sessions = existing.metadata.setdefault("sessions", [])
            sessions.extend(s for s in new_node.metadata.get("sessions", []) if s not in sessions)
            return existing.id
    return new_node.id


def _similarity(a: str, b: str) -> float:
    """Label similarity in [0, 1]. 1.0 = identical.

    Pinned to difflib.SequenceMatcher so the 0.7 threshold has a single,
    reproducible meaning (spec §4.3 review #7).
    """
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()


# ── Helpers ─────────────────────────────────────────────────────────────────


def _find_next_pending() -> Path | None:
    """Find the next pending session dump to process."""
    if not PENDING_DIR.exists():
        return None
    files = sorted(PENDING_DIR.glob("*.json"))
    return files[0] if files else None


def write_session_pending(session_id: str, session_nodes: list[dict], session_edges: list[dict]) -> Path:
    """Write a raw session dump to the pending directory.

    Spec §4.2: capture.py calls this — writes raw data only. No enrichment.
    The merge worker enriches + dedups + merges later.

    Returns the path to the pending file.
    """
    places.mkdir(PENDING_DIR)
    dump = {
        "session_id": session_id,
        "nodes": session_nodes,
        "edges": session_edges,
    }
    path = PENDING_DIR / f"{session_id}.json"
    write_json_atomic(path, dump)
    logger.info("Wrote session pending: %s (%d nodes, %d edges)",
                session_id, len(session_nodes), len(session_edges))
    return path
