"""Graphify integration — import code/document skeleton into memory graph.

Spec §5: imports Graphify's output (nodes + links) into the memory graph.
Graphify provides the static skeleton; capture sessions add dynamic experience.
We never modify Graphify's file — we copy relevant nodes + edges.

Schedule: `memory sync --scan REPO` once by hand, then the weekly curator
scans the same repository again (memory platform DSGN-I).
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .graph import Graph, Node, Edge
from .confidence import confidence_to_score

logger = logging.getLogger(__name__)

DEFAULT_GRAPHIFY_DIR = Path("graphify-out")
DEFAULT_GRAPHIFY_FILE = DEFAULT_GRAPHIFY_DIR / "graph.json"


def load_graphify_output(path: Path | None = None) -> dict | None:
    """Load Graphify's output JSON.

    Returns None if Graphify hasn't been run yet (no graphify-out/ directory).
    """
    path = path or DEFAULT_GRAPHIFY_FILE
    if not path.exists():
        logger.info("Graphify output not found at %s — skipping sync", path)
        return None
    try:
        return json.loads(path.read_text())
    except Exception as exc:
        logger.warning("Failed to read Graphify output: %s", exc)
        return None


def scan_repo(repo: Path) -> tuple[dict, dict]:
    """Run Graphify on what is committed in `repo`. Returns its output and where it was read from.

    It reads an export in a temporary folder: nothing is written into the
    repository, and no untracked file gets into the graph. `graphify update`
    needs no model, and it gets no key, so nothing leaves the machine.
    """
    git = ["git", "-c", "safe.bareRepository=explicit", "-C", str(repo)]
    commit = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=30).stdout.strip()
    top = subprocess.run([*git, "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True, timeout=30).stdout.strip()
    env = {k: v for k, v in os.environ.items() if not k.endswith(("_API_KEY", "_TOKEN"))}
    with tempfile.TemporaryDirectory(prefix="coworker-scan-") as tmp:
        code = Path(tmp) / "code"
        code.mkdir()
        tar = Path(tmp) / "code.tar"
        subprocess.run(["git", "-c", "safe.bareRepository=explicit", "-C", top, "archive", "-o", str(tar), commit],
                       check=True, capture_output=True, timeout=60)
        subprocess.run(["tar", "-xf", str(tar), "-C", str(code)], check=True, capture_output=True, timeout=60)
        subprocess.run(["graphify", "update", "."], cwd=code, env=env, check=True, capture_output=True, timeout=300)
        data = json.loads((code / DEFAULT_GRAPHIFY_FILE).read_text())
    if not data.get("nodes"):
        raise ValueError(f"Graphify found nothing in {top}")
    return data, {"path": top, "commit": commit, "at": datetime.now(timezone.utc).isoformat()}


def replace_skeleton(graph: Graph, graphify_data: dict, scan: dict) -> int:
    """Make the code part equal to a full scan: what the scan no longer holds goes. Returns the nodes removed.

    Facts of sessions stay. A link that is still there keeps its weight.
    """
    sync_graphify_skeleton(graph, graphify_data)
    ids = {n["id"] for n in graphify_data["nodes"]}
    ends = {(link["source"], link["target"]) for link in graphify_data.get("links", [])}
    before = len(graph.nodes)
    graph.nodes = [n for n in graph.nodes if n.provenance != "graphify" or n.id in ids]
    left = {n.id for n in graph.nodes}
    graph.links = [e for e in graph.links if e.source in left and e.target in left
                   and (e.provenance != "graphify" or (e.source, e.target) in ends)]
    graph.scan = scan
    return before - len(graph.nodes)


def rescan(repo: Path | None = None) -> dict | None:
    """Scan `repo`, or the repository of the last scan, and save the graph. None when none was ever scanned."""
    from .. import backup
    from . import storage

    path = repo or storage.load_graph().scan.get("path")
    if not path:
        return None
    data, scan = scan_repo(Path(path))  # outside the lock: it takes seconds
    with storage.graph_lock():
        graph = storage.load_graph()
        if storage.GRAPH_PATH.exists():
            backup.snapshot([storage.GRAPH_PATH], "memory-scan")
        removed = replace_skeleton(graph, data, scan)
        storage.save_graph(graph)
    return {**scan, "removed": removed, "nodes": len(graph.nodes), "links": len(graph.links)}


def sync_graphify_skeleton(graph: Graph, graphify_data: dict) -> int:
    """Merge Graphify's static skeleton into the memory graph.

    Spec §5.2 — idempotent merge:
        - New nodes → added to graph
        - Existing nodes → metadata updated, weights preserved
        - New edges → added with confidence_score as base_weight
        - Existing edges → skipped (preserve our weights)

    Args:
        graph: The current memory graph (mutated in place).
        graphify_data: Dict with "nodes" and "links" keys from Graphify.

    Returns:
        Number of new items added (nodes + edges).
    """
    new_nodes = graphify_data.get("nodes", [])
    new_links = graphify_data.get("links", [])
    existing_ids = {n.id for n in graph.nodes}
    existing_edge_keys = {(e.source, e.target, e.relation) for e in graph.links}

    added = 0

    # Merge nodes
    for raw_node in new_nodes:
        node_id = raw_node["id"]
        if node_id in existing_ids:
            # Update metadata, preserve session-derived fields
            for existing in graph.nodes:
                if existing.id == node_id:
                    existing.label = raw_node.get("label", node_id)
                    existing.community = str(raw_node.get("community")) if raw_node.get("community") is not None else None
                    # Keep existing source_file if the new one is empty
                    if raw_node.get("source_file"):
                        existing.source_file = raw_node.get("source_file")
                    break
        else:
            node_type = _infer_node_type(raw_node)
            graph.nodes.append(Node(
                id=node_id,
                type=node_type,
                provenance="graphify",
                label=raw_node.get("label", node_id),
                source_file=raw_node.get("source_file", raw_node.get("file_path")),
                community=str(raw_node.get("community")) if raw_node.get("community") is not None else None,
                metadata=raw_node.get("metadata", {}),
            ))
            added += 1

    # Merge edges
    for link in new_links:
        source = link["source"]
        target = link["target"]
        relation = link.get("relation", "references")
        # Map Graphify relation types to our allowed set
        VALID_RELATIONS = {"calls","imports","implements","references","depends_on","tried","pivoted_to","modifies","contradicts","verifies","discusses","contains"}
        if relation not in VALID_RELATIONS:
            relation = "references"  # fallback for unknown relations like "defines", "has", etc.
        key = (source, target, relation)

        if key in existing_edge_keys:
            # Existing edge — preserve our weights
            continue

        confidence = link.get("confidence", "INFERRED")
        score = confidence_to_score(confidence)
        graph.links.append(Edge(
            source=source,
            target=target,
            relation=relation,
            confidence=confidence,
            confidence_score=score,
            base_weight=score,
            last_traversed_at=None,
            source_file=link.get("source_file"),
            provenance="graphify",
        ))
        added += 1

    new_edge_count = len([
        link for link in new_links
        if (link["source"], link["target"], link.get("relation", "references"))
        not in existing_edge_keys
    ])
    logger.info("Graphify sync: added %d items (%d nodes, %d edges)",
                added, new_edge_count, new_edge_count)

    return added


def init_graph_from_graphify(graphify_path: Path | None = None) -> Graph:
    """Create a new graph seeded from Graphify's output.

    Used on first install when no graph.json exists.
    """
    data = load_graphify_output(graphify_path)
    graph = Graph(schema_version="1.0")
    if data:
        sync_graphify_skeleton(graph, data)
        logger.info("Initialized graph from Graphify: %d nodes, %d edges",
                     len(graph.nodes), len(graph.links))
    else:
        logger.info("No Graphify output found — starting with empty graph")
    return graph


def _infer_node_type(raw_node: dict) -> str:
    """Infer node type from Graphify's output fields."""
    file_type = raw_node.get("file_type", raw_node.get("type", ""))
    if file_type in ("code", "py", "ts", "js", "go", "rs", "java", "rb"):
        return "code"
    if file_type in ("document", "doc", "md", "mdx", "rst", "rationale"):  # rationale: the text of a docstring
        return "document"
    # Heuristic: if the id contains a file extension, it's code
    node_id = raw_node.get("id", "")
    if any(node_id.endswith(ext) for ext in (".py", ".ts", ".js", ".go", ".rs")):
        return "code"
    if any(node_id.endswith(ext) for ext in (".md", ".mdx", ".rst")):
        return "document"
    return "code"  # default
