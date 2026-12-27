"""The two graphs the dashboard draws from the user's own files (PRD 2026-12-23 P2-4)."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coworker import settings
from coworker.dashboard import graphs
from coworker.models import ProjectCatalog, ProjectEntry


@pytest.fixture
def catalog(monkeypatch):
    held = ProjectCatalog(projects=[
        ProjectEntry(name="shop", local_path="/p/shop", team="store", upstream=[{"name": "pay"}, {"name": "ledger"}]),
        ProjectEntry(name="pay", local_path="/p/pay", downstream=[{"name": "shop"}, {"name": "mail"}],
                     upstream=[{"name": "ledger"}, {"name": "pay"}]),
        ProjectEntry(name="alone", local_path="/p/alone")])
    monkeypatch.setattr(graphs, "load_project_catalog", lambda: held)


def rules(text, name="skill-rules.yaml"):
    """Write the skill-order file and name it in the settings file the tests use."""
    file = settings.user_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    order = file.parent / name
    if text is not None:
        order.write_text(text)
    file.write_text(json.dumps({"skills": {"rules_file": str(order)}}))
    return str(order)


def test_an_edge_goes_from_the_upstream_project_to_the_one_that_needs_it(catalog):
    graph = graphs.project_graph()
    assert [n["name"] for n in graph["nodes"]] == ["shop", "pay", "alone", "ledger", "mail"]
    assert graph["edges"] == [{"from": "pay", "to": "shop"}, {"from": "ledger", "to": "shop"},
                              {"from": "ledger", "to": "pay"}, {"from": "pay", "to": "mail"}], \
        "said from both sides it is one edge, and a project is not upstream of itself"
    by_name = {n["name"]: n for n in graph["nodes"]}
    assert by_name["shop"] == {"name": "shop", "listed": True, "team": "store"}
    assert by_name["mail"] == {"name": "mail", "listed": False, "team": ""}, "named by an entry, not in the catalog"


def test_a_catalog_that_cannot_be_read_says_so(monkeypatch):
    def broken():
        raise ValueError("not YAML")
    monkeypatch.setattr(graphs, "load_project_catalog", broken)
    assert graphs.project_graph() == {"problem": "the project catalog cannot be read", "left_out": [], "nodes": [], "edges": []}


def test_the_skill_order_file_gives_what_must_run_before_what():
    file = rules("rules:\n  spec-write: [wayfinder]\n  /team:implement:\n    requires: [spec-write, spec-review, 7]\n  odd: nothing\n")
    order = graphs.skill_order()
    assert (order["file"], order["problem"]) == (file, "")
    assert order["edges"] == [{"from": "wayfinder", "to": "spec-write"}, {"from": "spec-write", "to": "implement"},
                              {"from": "spec-review", "to": "implement"}]
    assert [n["name"] for n in order["nodes"]] == ["wayfinder", "spec-write", "implement", "spec-review"]


def test_the_rules_may_be_json_and_need_no_rules_key():
    rules(json.dumps({"deploy": ["test"]}), name="order.json")
    assert graphs.skill_order()["edges"] == [{"from": "test", "to": "deploy"}]


def test_no_file_named_and_a_file_that_cannot_be_used():
    empty = {"nodes": [], "edges": [], "ignored": [], "waits_for_itself": []}
    assert graphs.skill_order() == {"file": "", "problem": "", **empty}
    file = rules(None)
    assert graphs.skill_order() == {"file": file, "problem": "the file cannot be read", **empty}
    rules("a: [1\n")
    said = graphs.skill_order()
    assert said["problem"].startswith("the file cannot be parsed") and said["edges"] == []


@pytest.mark.parametrize("text", ["a: !!int ''\n", "a: !!timestamp x\n", "[" * 3000, "- a\n", "just text\n"])
def test_a_file_the_parser_chokes_on_is_a_problem_and_not_an_error(text):
    rules(text)
    said = graphs.skill_order()
    assert said["problem"] and said["edges"] == []


def test_a_name_that_cannot_be_sent_as_text_does_not_break_the_route():
    from coworker.dashboard import app as dashboard

    rules('{"a": ["\\ud800"]}', name="order.json")
    assert TestClient(dashboard.app).get("/api/v2/skills/order").status_code == 200


def test_the_order_is_read_as_the_skill_gate_reads_it(monkeypatch):
    """Of two rules for one skill the first counts, a skill can wait for itself, and a rule that is no list is not used."""
    import importlib.util

    gate_file = Path(graphs.__file__).parents[1] / "analytics/hooks/skill_gate.py"
    monkeypatch.syspath_prepend(gate_file.parent)  # as when it runs as a script: it imports the hooks beside it
    spec = importlib.util.spec_from_file_location("skill_gate_for_graphs", gate_file)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    file = rules("implement: [a]\nteam:implement: [b]\np:review: [q:review]\ncommit: code-review\n")
    said = graphs.skill_order()
    assert (said["edges"], said["waits_for_itself"], said["ignored"]) == (
        [{"from": "a", "to": "implement"}], ["review"], ["commit"])
    assert (gate.required("implement", file), gate.required("review", file), gate.required("commit", file)) == (["a"], ["review"], [])


def test_the_page_can_ask_for_both(catalog):
    from coworker.dashboard import app as dashboard

    rules("b: [a]\n")
    client = TestClient(dashboard.app)
    projects, order = client.get("/api/v2/projects/graph"), client.get("/api/v2/skills/order")
    assert (projects.status_code, order.status_code) == (200, 200)
    assert {"from": "ledger", "to": "pay"} in projects.json()["edges"]
    assert order.json()["edges"] == [{"from": "a", "to": "b"}]
