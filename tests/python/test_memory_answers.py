"""What `coworker memory search`, `query` and the memory MCP server answer with (memory-platform DSGN-C)."""
from __future__ import annotations

import json

import pytest
from click.testing import CliRunner

from coworker.memory.graph import Graph, Node

NOTE = "Read [/etc/shop] with list[int], never [bold]twice[/bold], and keep " + "/a/long/path" * 12 + " in one piece"


@pytest.fixture
def run(monkeypatch, temp_coworker_dir, tmp_path):
    from coworker.cli import main
    from coworker.memory import storage
    from coworker.memory.mem0_client import Mem0Client

    class Backend:
        """In the place of mem0's Memory."""
        error: Exception | None = None

        def search(self, **kwargs):
            if self.error:
                raise self.error
            return {"results": [{"id": "1", "memory": NOTE, "score": 0.9, "metadata": {"topic": "paths[/x]", "type": "lesson"}}]}

        def get_all(self, **kwargs):
            return {"results": []}

        def update(self, **kwargs):
            pass

    backend = Backend()
    monkeypatch.setattr(Mem0Client, "from_config", classmethod(lambda cls: cls(backend)))
    monkeypatch.setattr(storage, "GRAPH_PATH", tmp_path / "graph.json")
    return backend, lambda *args: CliRunner().invoke(main, ["memory", *args])


def _graph(tmp_path, *labels):
    from coworker.memory.storage import graph_to_dict

    nodes = [Node(id=str(i), type="concept", provenance="capture", label=label, source_file="src/[/a]/pay.py")
             for i, label in enumerate(labels)]
    (tmp_path / "graph.json").write_text(json.dumps(graph_to_dict(Graph(nodes=nodes))), encoding="utf-8")


def _ask(name, **arguments):
    from coworker.memory.mcp_server import handle_request

    return handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": name, "arguments": arguments}})["result"]


def test_a_note_is_printed_as_it_was_written(run):
    result = run[1]("search", "paths")
    assert result.exit_code == 0, result.output
    assert NOTE in result.output and "paths[/x]" in result.output


def test_a_query_prints_brackets_as_text(run, tmp_path):
    _graph(tmp_path, "pay with [/v1/pay]")
    result = run[1]("query", "pay")
    assert result.exit_code == 0, result.output
    assert "[/v1/pay]" in result.output and "[/etc/shop]" in result.output


def test_a_search_that_failed_is_not_an_empty_one(run):
    run[0].error = RuntimeError("the store is gone")
    result = run[1]("search", "paths")
    assert result.exit_code == 1 and "the store is gone" in result.output
    assert "No matching" not in result.output


def test_a_query_whose_note_search_failed_says_so(run, tmp_path):
    _graph(tmp_path, "pay")
    run[0].error = RuntimeError("the store is gone")
    result = run[1]("query", "pay")
    assert result.exit_code == 0 and "the store is gone" in result.output and "Knowledge Graph (1" in result.output


def test_a_damaged_graph_is_named_and_does_not_stop_the_notes(run, tmp_path):
    (tmp_path / "graph.json").write_text("{broken", encoding="utf-8")
    for args in (("stats",), ("query", "x", "--mode", "graph")):
        result = run[1](*args)
        assert result.exit_code == 1 and isinstance(result.exception, SystemExit) and "graph.json" in result.output
    assert "[/etc/shop]" in run[1]("query", "x", "--mode", "vector").output
    both = run[1]("query", "x").output
    assert "[/etc/shop]" in both and "graph.json" in both


@pytest.mark.parametrize("args", [("search", "x", "--limit", "0"), ("query", "x", "--top-k", "-1"), ("search", " "), ("query", "")])
def test_a_question_that_cannot_be_answered_is_an_error(run, args):
    assert run[1](*args).exit_code == 2


def test_one_long_fact_does_not_hide_the_others():
    from coworker.memory.query import _cut_by_budget

    cut = _cut_by_budget([{"label": "x" * 9000}, {"label": "short"}], 2000)
    assert [c["label"] for c in cut] == ["short"]


def test_the_server_tells_a_failure_from_an_empty_answer(run, tmp_path):
    run[0].error = RuntimeError("the store is gone")
    (tmp_path / "graph.json").write_text("{broken", encoding="utf-8")
    for name in ("search_memory", "query_memory_graph", "memory_graph_stats"):
        answer = _ask(name, query="x")
        assert answer["isError"] is True, name
    assert "the store is gone" in _ask("search_memory", query="x")["content"][0]["text"]
    run[0].error = None
    (tmp_path / "graph.json").unlink()
    assert json.loads(_ask("query_memory_graph", query="x")["content"][0]["text"]) == []
    assert "isError" not in _ask("search_memory", query="x")


def test_status_prints_the_goal_as_it_was_written(monkeypatch, temp_coworker_dir, tmp_path):
    from coworker import cli
    from coworker.config import FeatureConfig

    config = FeatureConfig(name="f", goal="serve [/v1/pay]", approach="use list[int]")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.FeatureManager, "active_name", lambda self: "f")
    monkeypatch.setattr(cli, "load_feature", lambda name: config)
    result = CliRunner().invoke(cli.main, ["status"])
    assert result.exit_code == 0, result.output
    assert "[/v1/pay]" in result.output and "list[int]" in result.output
