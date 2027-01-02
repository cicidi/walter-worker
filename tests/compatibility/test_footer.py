"""PRD-Q. Compare the actual MCP resource with the shared renderer and replay Codex records."""
import json
import os
import sys
from pathlib import Path
import re
import subprocess

import pytest

from ww.analytics import codex_footer as footer, draw_status as draw
from ww.analytics.codex_meter import Meter


def text(node):
    if isinstance(node, str):
        return node
    return "".join(text(child) for child in node["children"])


def resource(state):
    params = {"uri": footer.URI, "_meta": {"com.openai/codex-statusline-state": state}}
    return json.loads(footer.respond("resources/read", params)["contents"][0]["text"])


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "profile"))
    monkeypatch.setattr(footer, "_meter", None)
    monkeypatch.setattr(draw, "tmux", lambda: "parity")
    monkeypatch.setattr(draw, "version", lambda: "build")
    monkeypatch.setattr(draw, "turns", lambda data: (2, "12:00"))
    monkeypatch.setattr(draw, "pull_requests", lambda *a: draw.item("🔀 PR", "auto"))
    monkeypatch.setattr(draw, "here", lambda: str(tmp_path))
    return tmp_path


@pytest.mark.parametrize("pct,cost,bar,money", [(0, 0, "green", "soft"), (50, 1.5, "yellow", "yellow"),
                                                 (80, 4, "red", "red")])
@pytest.mark.parametrize("repo", ["none", "clean", "dirty"])
def test_claude_fields_in_codex_resource(workspace, monkeypatch, pct, cost, bar, money, repo):
    folder = workspace / "nested"
    folder.mkdir()
    if repo != "none":
        subprocess.run(["git", "init", "-q", "-b", "check", str(workspace)], check=True)
        if repo == "dirty":
            (folder / "new").touch()
    monkeypatch.setattr(footer, "available_width", lambda: 1000)
    monkeypatch.setattr(draw, "github", lambda *a: draw.item("🐙 github", draw.paint("#9 stale", "gray"), "blue"))
    thread = dict(id="12345678-test", name="test-lead", workspace={"cwd": str(folder)},
                  model={"display_name": "Sol", "reasoning_level": "high"},
                  usage={"context": {"used_tokens": pct, "context_window_size": 100}, "cost": {"total_cost_usd": cost}})
    expected = draw.status_rows(dict(cwd=str(folder), session_name=thread["name"], session_id=thread["id"],
                                     model=thread["model"], effort={"level": "high"},
                                     context_window={"total_input_tokens": pct}), workspace, cost, 100)
    actual = resource({"thread": thread})
    nodes = [node for row in actual["children"] for node in row["children"] if isinstance(node, dict)]
    labels = [text(node) for node in nodes]
    for group in expected:
        for field in group:
            if not field or any(k in field for k in ("start:", "turns:", "elapsed:", "avg_api:", "claude_change:")):
                continue
            if repo == "none" and "branch:" in field:
                continue
            for ref in footer.styled_line(field)["children"]:
                if isinstance(ref, dict):
                    assert ref in nodes, field
    assert "🪪 session name:" in labels and "session ID:" in labels
    assert "👑 Agent Lead:" in labels and "true" in labels
    assert "🖥️ tmux:" in labels and "💬 last_commit:" in labels
    assert labels.index("🤖 model:") < labels.index("🧠 effort:") < labels.index("💭 ctx:") < labels.index("💰 cost:")
    assert labels.index("🌿 branch:") < labels.index("🐙 github:") < labels.index("🪪 session name:")
    assert "📂 folder:" in labels if repo != "none" else "📂 folder:" not in labels
    if repo == "none":
        assert "no Git repository" in text(actual["children"][2])
    assert nodes[labels.index("Sol")]["props"] == {"color": "#ffaf87", "weight": "bold"}
    for value, color in [("$%.2f" % cost, money), ("█" * (pct // 5) + "░" * (20 - pct // 5), bar), ("#9 stale", "gray")]:
        assert nodes[labels.index(value)]["props"]["color"] == footer.xterm_color(draw.COLORS[color])


@pytest.mark.parametrize("plain", [False, True])
@pytest.mark.parametrize("width", [80, 120, 153, 200])
def test_terminal_width_and_overflow(workspace, monkeypatch, width, plain):
    if plain:
        monkeypatch.setenv("NO_COLOR", "1")
    else:
        monkeypatch.delenv("NO_COLOR", raising=False)
    project = workspace / ("很长的路径" * 7)
    subprocess.run(["git", "init", "-q", "-b", "check", str(project)], check=True)
    (project / "new").touch()
    monkeypatch.setattr(footer, "available_width", lambda: width - 6)
    folder = project / "nested"
    folder.mkdir()
    thread = dict(id="12345678-test", name="会话 ABC " * 20, model={"display_name": "GPT-6.3 Astra"},
                  workspace={"cwd": str(folder)},
                  usage={"context": {"used_tokens": 70, "context_window_size": 100}, "cost": {"total_cost_usd": 12}})
    account = {"rate_limits": [{"limit_id": "codex",
                              "primary_limit": {"used_percent": 17, "window_minutes": 300},
                              "secondary_limit": {"used_percent": 34, "window_minutes": 10080}}]}
    rows = resource({"thread": thread, "account": account})["children"]
    assert len(rows) == 4
    for row in rows:
        assert draw.seen(text(row)) <= width - 6
        assert row["props"]["maxLines"] == 1
    for line, expected in zip(map(text, rows), (
        ("project path:", "feature:"),
        ("model: GPT-6.3 Astra", "ctx:", "70%", "cost: $12.00"),
        ("branch: check", "local_change:"),
        ("session name:", "session ID: 12345678"),
    ), strict=True):
        assert all(field in line for field in expected)
    default = "\n".join(map(text, rows))
    full = footer.full_view(thread["id"])
    assert "12345678-test" in full
    labels = ("project path:", "feature:", "Agent Lead:", "tmux:", "user:", "start:",
              "model:", "effort:", "ctx:", "cost:", "turns:", "elapsed:", "avg_api:",
              "branch:", "PR:", "session change:", "local_change:", "worktree:",
              "last_commit:", "session name:", "session ID:", "walter-worker:")
    assert "branch: check" in default and "model:" in default
    for label in labels:
        assert label in full
    group_labels = (labels[:6], labels[6:13] + ("5h 83% left", "Week 66% left", "70/100"),
                    labels[13:19], labels[19:])
    for index, expected in enumerate(group_labels):
        visible = [label for label in expected if label in default]
        assert all(label in text(rows[index]) for label in visible)
        assert visible == sorted(visible, key=text(rows[index]).index)
    if width >= 153:
        assert "5h 83% left" in text(rows[1])
        assert ("Week 66% left" in text(rows[1])) == (width == 200)
    visible = [label for label in labels if label in default]
    assert visible == sorted(visible, key=default.index)


@pytest.mark.parametrize("missing_context", [False, True])
def test_narrow_workspace_keeps_context_warning_and_shortens_agent_lead(workspace, monkeypatch, missing_context):
    project = workspace / "project" / "walter-worker"
    project.mkdir(parents=True)
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(footer, "available_width", lambda: 74)
    monkeypatch.setattr(draw.roster, "leads", lambda *args: False)
    monkeypatch.setattr(draw.private_context, "unanswered", lambda sid: [project] if missing_context else [])
    monkeypatch.setattr(draw.private_context, "not_handed_over", lambda *args: [])
    state = {"thread": {"id": "narrow-workspace", "workspace": {"cwd": str(project)}}}

    rows = resource(state)["children"]
    line = text(rows[0])
    assert "project path:" in line and "feature: none" in line
    assert len(rows) == 4 and draw.seen(line) <= 74
    if missing_context:
        warning = "⚠️ private context not loaded"
        assert warning in line
        node = next(node for node in rows[0]["children"] if isinstance(node, dict) and text(node) == warning)
        assert node["props"] == {"color": footer.xterm_color(draw.COLORS["red"]), "weight": "bold"}
    else:
        assert "Agent Lead: n/a" in line


def test_narrow_workspace_keeps_the_path_when_the_feature_cannot_fit(workspace, monkeypatch):
    project = workspace / "project" / "walter-worker"
    project.mkdir(parents=True)
    monkeypatch.setattr(footer, "available_width", lambda: 74)
    monkeypatch.setattr(draw, "feature", lambda *_: "walter-worker-swarm")
    monkeypatch.setattr(draw.private_context, "unanswered", lambda sid: [project])
    monkeypatch.setattr(draw.private_context, "not_handed_over", lambda *args: [])
    state = {"thread": {"id": "long-feature", "workspace": {"cwd": str(project)}}}

    line = text(resource(state)["children"][0])
    assert "⚠️ private context not loaded" in line
    assert "project path: …ter-worker" in line
    assert "feature:" not in line
    assert draw.seen(line) <= 74


def test_codex_quota_does_not_displace_shared_usage_fields(workspace, monkeypatch):
    monkeypatch.setattr(footer, "available_width", lambda: 74)
    thread = dict(id="quota-test", model={"display_name": "Sol", "reasoning_level": "high"},
                  workspace={"cwd": str(workspace)},
                  usage={"context": {"used_tokens": 70, "context_window_size": 100}, "cost": {"total_cost_usd": 12}})
    account = {"rate_limits": [{"limit_id": "codex", "primary_limit": {"used_percent": 17, "window_minutes": 300}}]}
    for state in ({"thread": thread}, {"thread": thread, "account": account}):
        line = text(resource(state)["children"][1])
        assert all(field in line for field in ("model: Sol", "effort: high", "ctx:", "70%", "cost: $12.00"))
        assert "5h 83% left" not in line


def test_long_model_and_branch_leave_room_for_context_and_cost(workspace, monkeypatch):
    branch = "checkout/" + "很长的分支" * 12
    subprocess.run(["git", "init", "-q", "-b", branch, str(workspace)], check=True)
    monkeypatch.setattr(footer, "available_width", lambda: 74)

    def estimate(self, data, *_):
        data["estimate"] = "partial"
        return 12

    monkeypatch.setattr(Meter, "enrich", estimate)
    thread = dict(id="long-fields", model={"display_name": "模型" * 5},
                  workspace={"cwd": str(workspace)},
                  usage={"context": {"used_tokens": 70, "context_window_size": 100}})
    rows = resource({"thread": thread})["children"]
    usage_row, repo_row = map(text, rows[1:3])
    assert draw.seen(usage_row) <= 74 and draw.seen(repo_row) <= 74
    assert re.search(r"model: 模型.+….*ctx:.*70%.*cost: ~\$12.00 API partial", usage_row)
    assert re.search(r"branch: checkout/很长的分支.+…", repo_row)


def test_branch_that_fits_alone_leaves_room_for_pr_and_local_changes(workspace, monkeypatch):
    branch = "topic-" + "a" * 44
    subprocess.run(["git", "init", "-q", "-b", branch, str(workspace)], check=True)
    monkeypatch.setattr(footer, "available_width", lambda: 74)
    monkeypatch.setattr(draw, "github", lambda *_: draw.item("🐙 github", "no PR"))
    rows = resource({"thread": {"id": "branch-width", "workspace": {"cwd": str(workspace)}}})["children"]
    line = text(rows[2])
    assert draw.seen(line) <= 74
    assert re.search(r"branch: topic-a+….*github: no PR.*local_change: clean", line)


def test_branch_keeps_its_width_when_local_changes_cannot_fit(workspace, monkeypatch):
    branch = "fix/450-codex-fixed-line"
    subprocess.run(["git", "init", "-q", "-b", branch, str(workspace)], check=True)
    monkeypatch.setattr(footer, "available_width", lambda: 74)
    monkeypatch.setattr(draw, "github", lambda *_: draw.item("🐙 github", "#452 open, checks passed"))
    rows = resource({"thread": {"id": "branch-width", "workspace": {"cwd": str(workspace)}}})["children"]
    line = text(rows[2])
    assert draw.seen(line) <= 74
    assert f"branch: {branch}" in line
    assert "github: #452 open, checks passed" in line
    assert "local_change:" not in line


@pytest.mark.parametrize("failure", ["missing", "dubious ownership"])
def test_git_failure_does_not_report_no_repository(workspace, monkeypatch, failure):
    subprocess.run(["git", "init", "-q", str(workspace)], check=True)
    monkeypatch.setattr(footer, "available_width", lambda: 74)

    def fail(args, **_):
        if failure == "missing":
            raise FileNotFoundError("git")
        return subprocess.CompletedProcess(args, 128, "", f"fatal: {failure}\n")

    monkeypatch.setattr(draw.subprocess, "run", fail)
    rows = resource({"thread": {"id": "git-error", "workspace": {"cwd": str(workspace)}}})["children"]
    assert "branch: -" in text(rows[2])
    assert "no Git repository" not in text(rows[2])


def usage(rid, model="gpt-6.2-sol", n=272000):
    return dict(thread_id="abc", response_id=rid, model=model,
                usage=dict(input_tokens=n, cached_input_tokens=100000, output_tokens=1000,
                           reasoning_output_tokens=500, cache_write_input_tokens=0))


def test_pricing():
    m = Meter("abc")
    assert m.price(None) == (None, None)
    for p in [usage("1"), usage("1"), usage("2", "gpt-6.3-astra", 272001), dict(usage("3"), thread_id="other")]:
        m.consume("token_usage_record", p)
    assert m.price(None) == (3.256016, "standard")
    assert m.price(0) == (0, None)
    assert m.price(1.25) == (1.25, None)
    m.consume("token_usage_record", usage("4", "other"))
    assert m.price(None)[1] == "partial"


def test_resume_switch_truncation_and_partial_writes(workspace):
    folder = workspace / "profile/sessions/2027/01/01"
    folder.mkdir(parents=True)
    log = folder / "rollout-test-abc.jsonl"
    events = [("session_meta", dict(id="abc", timestamp="2027-01-01T00:00:00Z")),
              ("event_msg", dict(type="task_started", turn_id="t")),
              ("event_msg", dict(type="task_started", turn_id="t")),
              ("token_usage_record", usage("1")), ("token_usage_record", usage("2"))]
    log.write_text("\n".join(json.dumps(dict(type=k, payload=p)) for k, p in events))
    m = Meter("abc")
    m.refresh()
    assert m.priced == 1
    with log.open("a") as f:
        f.write("\n")
    m.refresh()
    assert m.priced == 2
    for sid in ["abc", "xyz", "abc"]:
        got = text(resource({"thread": {"id": sid}}))
        assert ("~$0.73 API" in got) == (sid == "abc")
    full = re.sub(r"\x1b\[[0-9;]*m", "", footer.full_view("abc"))
    assert "turns: 1" in full and "Calls 2" in full and "elapsed: unknown" not in full
    assert "session change: unknown" in full and "avg_api: unknown" in full
    log.write_text("")
    m.refresh()
    assert not m.responses


def test_stdio_mcp_discovers_provider_and_switches_threads(workspace):
    tool = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    messages = [tool]
    for number, sid in enumerate(("aaaaaaaa-test", "bbbbbbbb-test"), start=2):
        state = {"thread": {"id": sid, "name": sid, "workspace": {"cwd": str(workspace)},
                            "usage": {"cost": {"total_cost_usd": number}}},
                 "account": {"rate_limits": [{"limit_id": "codex",
                             "primary_limit": {"used_percent": 17, "window_minutes": 300}}]}}
        messages.append({"jsonrpc": "2.0", "id": number, "method": "resources/read",
                         "params": {"uri": footer.URI, "_meta": {"com.openai/codex-statusline-state": state}}})
    env = {**os.environ, "COLUMNS": "153", "PYTHONPATH": str(Path(footer.__file__).resolve().parents[2])}
    env.pop("TMUX", None)
    output = subprocess.run([sys.executable, "-m", "ww.analytics.codex_footer"], cwd=workspace, env=env,
                            input="".join(json.dumps(m) + "\n" for m in messages), check=True,
                            capture_output=True, text=True, timeout=10)
    listing, one, two = [json.loads(line)["result"] for line in output.stdout.splitlines()]
    assert listing["tools"][0]["_meta"]["openai/ui"]["entrypoints"][0]["resourceUri"] == footer.URI
    for response, sid, amount in ((one, "aaaaaaaa", "2"), (two, "bbbbbbbb", "3")):
        rendered = text(json.loads(response["contents"][0]["text"]))
        assert "session ID: " + sid in rendered
        assert f"cost: ${amount}.00" in rendered and "5h 83% left" in rendered
        assert "session name: " + sid + "-test" in rendered


def test_bad_usage_and_unknown_cache_write_retention():
    m = Meter("abc")
    p = usage("bad")
    p["usage"]["input_tokens"] = -1
    m.consume("token_usage_record", p)
    p = usage("write")
    p["usage"]["cache_write_input_tokens"] = 30
    m.consume("token_usage_record", p)
    assert m.price(None) == (None, None)
    m.consume("token_usage_record", usage("valid"))
    assert m.price(None) == (0.364, "partial")


def test_long_turn_keeps_model_effort_and_capacity_but_live_snapshot_wins(workspace):
    folder = workspace / "profile/sessions/2027/01/01"
    folder.mkdir(parents=True)
    events = [
        ("session_meta", {"id": "abc", "cwd": str(workspace)}),
        ("turn_context", {"turn_id": "old", "model": "previous", "effort": "low"}),
        ("turn_context", {"turn_id": "new", "model": "current", "effort": "high"}),
        ("event_msg", {"type": "token_count", "info": {"model_context_window": 1000,
                                                       "last_token_usage": {"input_tokens": 850}}}),
        ("response_item", {"output": "x" * draw.CODEX_STATUS_TAIL}),
    ]
    path = folder / "rollout-test-abc.jsonl"
    path.write_text("".join(json.dumps({"type": k, "payload": p}) + "\n" for k, p in events))
    full = re.sub(r"\x1b\[[0-9;]*m", "", footer.full_view("abc"))
    for expected in ("model: current", "effort: high", "85%", "850/1,000"):
        assert expected in full
    live = {"id": "abc", "model": {"display_name": "live", "reasoning_level": "medium"},
            "usage": {"context": {"used_tokens": 1, "context_window_size": 10}}}
    data, _ = footer.snapshot(live, Meter("abc"))
    assert data["model"]["display_name"] == "live"
    assert data["effort"]["level"] == "medium"
    assert data["context_percent"] == 10


@pytest.mark.parametrize("bad", [{}, None, {"input_tokens": 10, "cached_input_tokens": 11, "output_tokens": 2},
                                 {"input_tokens": -1, "cached_input_tokens": 0, "output_tokens": 2}])
def test_invalid_usage_allows_one_valid_retry(bad):
    meter = Meter("abc")
    record = usage("retry")
    meter.consume("token_usage_record", dict(record, usage=bad))
    assert not meter.responses
    record["usage"] = dict(input_tokens=10, cached_input_tokens=3, output_tokens=2)
    for _ in range(2):
        meter.consume("token_usage_record", record)
    assert (meter.inputs, meter.cached, meter.outputs, meter.priced) == (10, 3, 2, 1)


@pytest.mark.parametrize("terminated", [True, False])
def test_large_record_read_budget(tmp_path, monkeypatch, terminated):
    meter = Meter("abc")
    path = meter.path = tmp_path / "rollout.jsonl"
    budget = 16 * 1024 * 1024

    def line(rid):
        return json.dumps(dict(type="token_usage_record", payload=usage(rid))).encode()

    first = line("first") + b" " * (budget + 128)
    path.write_bytes(first + (b"\n" if terminated else b""))
    opened = Path.open
    reads = []

    class Counted:
        def __enter__(self):
            self.stream = opened(path, "rb")
            return self

        def __exit__(self, *args):
            self.stream.close()

        def __getattr__(self, name):
            return getattr(self.stream, name)

        def readline(self, *args):
            data = self.stream.readline(*args)
            reads.append(len(data))
            return data

        def __iter__(self):
            return iter(self.readline, b"")

    monkeypatch.setattr(Path, "open", lambda p, *a, **kw: Counted() if p == path and a == ("rb",)
                        else opened(p, *a, **kw))
    meter.refresh()
    assert sum(reads) == meter.offset == budget
    assert meter.catching_up and not meter.responses
    reads.clear()
    meter.refresh()
    assert sum(reads) == len(first) + int(terminated) - budget
    assert meter.priced == int(terminated)
    with path.open("ab") as stream:
        stream.write((b"" if terminated else b"\n") + line("second") + b"\n")
    meter.refresh()
    meter.refresh()
    assert meter.priced == 2 and not meter.catching_up
    assert sum(reads) + budget == path.stat().st_size


@pytest.mark.parametrize("used,window,percent,fields", [
    (-1, 100, 25, []),
    (0, 100, 0, ["0/100"]),
    (400, 1000, 40, ["400/1,000"]),
    (1, 0, 25, []),
    (1, -100, 25, []),
])
def test_context_counts_and_percentage_agree(workspace, monkeypatch, used, window, percent, fields):
    monkeypatch.setattr(draw, "paint", lambda value, color: value)
    thread = {"usage": {"context": {"used_tokens": used, "context_window_size": window, "used_percentage": 25}}}
    meter = Meter("abc")
    data, _ = footer.snapshot(thread, meter)
    assert data["context_percent"] == percent
    assert footer.extras(thread, meter) == fields
