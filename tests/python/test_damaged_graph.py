"""A damaged graph.json: every command names it, no fact is lost, and `init --force` replaces it (memory-platform DSGN-B)."""

import json

import pytest
from click.testing import CliRunner

from ww import backup
from ww.cli import main
from ww.memory import merge_worker, storage

DAMAGED = ['{"nodes": [{"id"', "", "[]", '{"nodes": null}', '{"nodes": [{"foo": 1}]}', '{"schema_version": "9.0"}']
DUMP = {"session_id": "s1", "nodes": [{"id": "a", "label": "A", "type": "concept"}], "edges": []}


@pytest.fixture
def run(monkeypatch, tmp_path):
    pending = tmp_path / "pending"
    pending.mkdir()
    (pending / "s1.json").write_text(json.dumps(DUMP))
    (tmp_path / "out.json").write_text('{"nodes": [{"id": "x.py", "label": "x"}], "links": []}')
    monkeypatch.setattr(storage, "GRAPH_PATH", tmp_path / "graph.json")
    monkeypatch.setattr(storage, "PENDING_DIR", pending)
    monkeypatch.setattr(merge_worker, "PENDING_DIR", pending)
    monkeypatch.setattr(backup, "BACKUP_ROOT", tmp_path / "backups")
    return lambda *args: CliRunner().invoke(main, ["memory", *args])


@pytest.mark.parametrize("text", DAMAGED)
def test_every_command_names_it_and_changes_nothing(run, tmp_path, text):
    graph = tmp_path / "graph.json"
    graph.write_text(text)
    out = str(tmp_path / "out.json")
    for args in (("close",), ("close", "s1"), ("init", "--graphify-dir", out), ("sync", "--graphify-dir", out), ("stats",)):
        result = run(*args)
        assert result.exit_code == 1 and isinstance(result.exception, SystemExit), (args, result.output)
        assert str(graph) in result.output.replace("\n", ""), args
    assert graph.read_text() == text
    assert (tmp_path / "pending" / "s1.json").exists()


def test_force_backs_it_up_and_the_waiting_facts_are_merged(run, tmp_path):
    (tmp_path / "graph.json").write_text("{broken")
    result = run("init", "--force", "--graphify-dir", str(tmp_path / "out.json"))
    assert result.exit_code == 0, result.output
    assert [p.read_text() for p in (tmp_path / "backups").rglob("graph.json")] == ["{broken"]
    assert run("close").exit_code == 0
    assert {n.label for n in storage.load_graph().nodes} == {"x", "A"}


def test_a_dump_set_aside_is_said(run, tmp_path):
    pending = tmp_path / "pending"
    (pending / "s2.json").write_text("{broken")
    result = run("close")
    assert "1 sessions" in result.output and "1 dump(s) cannot be merged" in result.output
    (pending / "s3.json").write_text("{broken")
    result = run("close", "s3")
    assert result.exit_code == 1 and "s3" in result.output
    (pending / "s4.json").write_text("{broken")
    assert "No pending" not in run("close").output
