"""MCP server for Memory Graph — exposes graph query as a native tool.

Claude Code can call query_memory_graph directly instead of running
ww memory query as a bash command.

Usage (add to ~/.ww/coworker.yaml):
  mcp:
    - name: memory-graph
      command: python3
      args: ["-m", "ww.memory.mcp_server"]
"""

from __future__ import annotations

import json
import sys
import logging

logging.basicConfig(level=logging.ERROR, stream=sys.stderr)
logger = logging.getLogger(__name__)


def query_graph(query: str, top_k: int = 10, budget: int = 2000) -> list[dict]:
    """Query the memory graph for relevant nodes."""
    from .storage import load_graph
    from .query import query as graph_query
    g = load_graph()
    if not g.nodes:
        return []
    result = graph_query(g, query, mode="graph", top_k=top_k, budget=budget)
    return result["results"]


def graph_stats() -> dict:
    """Return graph statistics."""
    from .storage import load_graph
    g = load_graph()
    node_types = {}
    for n in g.nodes:
        t = n.type or "unknown"
        node_types[t] = node_types.get(t, 0) + 1
    return {
        "total_nodes": len(g.nodes),
        "total_edges": len(g.links),
        "by_type": node_types,
    }


def search_mem0(query: str, top_k: int = 5, min_score: float = 0.3) -> list[dict]:
    """Search mem0 vector memory for relevant past lessons and patterns, and Claude Code's own memory."""
    from . import claude_memory
    from .mem0_client import Mem0Client
    own, unread = claude_memory.find(query, limit=min(top_k, claude_memory.SHOWN))
    try:
        client = Mem0Client.from_config()
        results = client.search(query=query, top_k=top_k, min_score=min_score)
        if client.search_error:
            raise RuntimeError(client.search_error)
    except Exception as exc:
        if not own:
            raise
        raise RuntimeError(f"{exc}\nOnly Claude's own memory could be searched. {claude_memory.said(own, unread)}") from exc
    return [
        {"memory": r.get("memory", ""), "type": r.get("metadata", {}).get("type", "?"), "score": r.get("score", 0)}
        for r in results
    ] + own + ([{"error": claude_memory.said([], unread)}] if unread else [])


def handle_request(req: dict) -> dict | None:
    """Handle a single JSON-RPC request. A tool that fails answers with an error, not with an empty result."""
    try:
        return _handle(req)
    except Exception as e:
        logger.error("%s failed: %s", req.get("method", ""), e)
        return {
            "jsonrpc": "2.0", "id": req.get("id"),
            "result": {
                "isError": True,
                "content": [{"type": "text", "text": f"The search failed, so this says nothing about the question: {e}"}],
            },
        }


def _handle(req: dict) -> dict | None:
    """Handle a single JSON-RPC request. Returns response or None for notifications."""
    method = req.get("method", "")
    req_id = req.get("id")

    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "memory-graph", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            },
        }

    if method == "notifications/initialized":
        return None

    if method == "tools/list":
        return {
            "jsonrpc": "2.0", "id": req_id,
            "result": {
                "tools": [
                    {
                        "name": "query_memory_graph",
                        "description": "Query the project's memory knowledge graph. Returns relevant code nodes, document references, and their relationships. Use this to find which files relate to a feature, what calls what, or architectural patterns. Results are cut by token budget (default 2000).",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "query": {
                                    "type": "string",
                                    "description": "What to search for — a feature name, file path, concept, or question",
                                },
                                "top_k": {
                                    "type": "integer",
                                    "description": "Max results (default 10)",
                                    "default": 10,
                                },
                                "budget": {
                                    "type": "integer",
                                    "description": "Token budget for results (default 2000)",
                                    "default": 2000,
                                },
                            },
                            "required": ["query"],
                        },
                    },
                    {
                        "name": "search_memory",
                        "description": "Search past session memories (mem0 vector store) and Claude Code's own memory files (source \"claude\", with the file that holds the whole note). Returns relevant lessons, patterns, conventions, and decisions from all past sessions. Use this to find prior experience, mistakes to avoid, or successful approaches.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "query": {
                                    "type": "string",
                                    "description": "What to search for — describe the problem, pattern, or topic",
                                },
                                "top_k": {
                                    "type": "integer",
                                    "description": "Max results (default 5)",
                                    "default": 5,
                                },
                                "min_score": {
                                    "type": "number",
                                    "description": "Minimum relevance score 0-1 (default 0.3). Lower = more results but less relevant.",
                                    "default": 0.3,
                                },
                            },
                            "required": ["query"],
                        },
                    },
                    {
                        "name": "memory_graph_stats",
                        "description": "Get statistics about the memory graph: total nodes, edges, and breakdown by type.",
                        "inputSchema": {"type": "object", "properties": {}},
                    },
                ]
            },
        }

    if method == "tools/call":
        params = req.get("params", {})
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})

        if tool_name == "query_memory_graph":
            results = query_graph(
                arguments.get("query", ""),
                arguments.get("top_k", 10),
                arguments.get("budget", 2000),
            )
            return {
                "jsonrpc": "2.0", "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(results, indent=2, ensure_ascii=False)}],
                },
            }

        if tool_name == "search_memory":
            results = search_mem0(
                arguments.get("query", ""),
                arguments.get("top_k", 5),
                arguments.get("min_score", 0.3),
            )
            return {
                "jsonrpc": "2.0", "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(results, indent=2, ensure_ascii=False)}],
                },
            }

        if tool_name == "memory_graph_stats":
            stats = graph_stats()
            return {
                "jsonrpc": "2.0", "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(stats, indent=2, ensure_ascii=False)}],
                },
            }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown method: {method}"}}


def main():
    """Run the MCP server on stdio."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle_request(req)
        if resp:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
