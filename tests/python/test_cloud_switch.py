"""Where model calls may go (install-and-uninstall DSGN-D): TST-E, TST-F, TST-G and TST-H.

Every test runs in a temporary home with DEEPSEEK_API_KEY and GEMINI_API_KEY set
and a routing variable that would send `claude` elsewhere. `claude` is a fake
command on PATH; the OpenAI client and httpx are replaced, so a request object to
a cloud service is recorded instead of sent.
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from coworker import config, handoff, llm_queue
from coworker import tracker as tracker_mod
from coworker.analytics import outcome
from coworker.analytics.db import get_db
from coworker.cli import main
from coworker.memory import llm
from coworker.memory.mem0_client import NO_MODEL_URL, Mem0Client

REPO = Path(__file__).resolve().parents[2]
CLOUD_HOSTS = ("deepseek", "googleapis", "generativelanguage", "z.ai", "bigmodel")
ROUTING = {"ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic", "ANTHROPIC_MODEL": "deepseek-v4-pro",
           "ANTHROPIC_AUTH_TOKEN": "routed-token", "ANTHROPIC_API_KEY": "routed-key"}
SUMMARY = {"outcome": "Fixed the cart.", "offers": []}


class Machine(SimpleNamespace):
    def claude(self, reply: dict | None) -> None:
        """Make the fake `claude` answer `reply`, or fail when it is None."""
        out = json.dumps({"is_error": False, "result": json.dumps(reply)} if reply is not None
                         else {"is_error": True, "result": "Haiku is down"})
        self.claude_reply.write_text(out)
        self.claude_rc.write_text("0" if reply is not None else "1")

    def asked_claude(self) -> list[str]:
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def cloud(self, value: str) -> None:
        config.GLOBAL_CONFIG.write_text(f"options:\n  tracker_repo: ''\n  cloud_llm: {value}\n")

    def queued(self) -> dict[str, dict]:
        folder = config.GLOBAL_DIR / "llm-queue"
        return {p.stem: json.loads(p.read_text()) for p in folder.glob("*.json")} if folder.is_dir() else {}


@pytest.fixture
def machine(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".coworker").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(config, "GLOBAL_DIR", home / ".coworker")
    monkeypatch.setattr(config, "GLOBAL_CONFIG", home / ".coworker" / "coworker.yaml")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")
    for name, value in ROUTING.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("COWORKER_QDRANT_URL", raising=False)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)

    # The fake `claude`: records whether a routing variable reached it, then answers.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    m = Machine(home=home, calls=tmp_path / "claude-calls", claude_reply=tmp_path / "claude-reply",
                claude_rc=tmp_path / "claude-rc", bin=bin_dir, cloud_requests=[])
    (bin_dir / "claude").write_text(f"""#!/bin/sh
cat > /dev/null
if env | grep -qE '^(ANTHROPIC_BASE_URL|ANTHROPIC_MODEL|ANTHROPIC_AUTH_TOKEN|ANTHROPIC_API_KEY)='; then echo routed >> "{m.calls}"; else echo direct >> "{m.calls}"; fi
cat "{m.claude_reply}"
exit $(cat "{m.claude_rc}")
""")
    (bin_dir / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr("coworker.memory.llm.claude_cli", lambda: shutil.which("claude"))
    m.claude(None)
    m.cloud("off")

    # A cloud client records where it would go and answers from there.
    class FakeOpenAI:
        def __init__(self, base_url=None, api_key=None, **_):
            m.cloud_requests.append(base_url)
            reply = SimpleNamespace(content=json.dumps(SUMMARY), model_extra=None)
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: SimpleNamespace(
                choices=[SimpleNamespace(message=reply)], usage=None)))

    monkeypatch.setattr(llm, "OpenAI", FakeOpenAI)

    def no_network(self, request, **_):
        m.cloud_requests.append(str(request.url))
        raise AssertionError(f"a request left the machine: {request.url}")

    monkeypatch.setattr(httpx.Client, "send", no_network)

    # mem0 stand-in: records the config it is built with and each add.
    m.mem0_configs, m.mem0_adds = [], []

    class Memory:
        @classmethod
        def from_config(cls, cfg):
            m.mem0_configs.append(cfg)
            return cls()

        def add(self, **kw):
            m.mem0_adds.append(kw)
            return {"results": [{"id": "m1", "memory": "x", "event": "ADD"}]}

        def search(self, *a, **k):
            return {"results": []}

    monkeypatch.setitem(sys.modules, "mem0", types.SimpleNamespace(Memory=Memory))
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", str(tmp_path / "models"))
    return m


@pytest.fixture
def session(machine, tmp_path, monkeypatch):
    """Session s1 in analytics.db, with its transcript."""
    monkeypatch.setenv("COWORKER_ANALYTICS_DB", str(tmp_path / "a.db"))
    conn = get_db()
    conn.execute("INSERT INTO sessions (id, ide, created_at) VALUES ('s1', 'claude-code', '2026-12-01')")
    conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('s1', ?, ?, ?, '2026-12-01')",
                     [(1, "user", "The cart is broken. Fix it."), (2, "assistant", "Found the fault in the total.")])
    conn.commit()
    conn.close()
    transcript = tmp_path / "s1.jsonl"
    transcript.write_text("\n".join(json.dumps(x) for x in (
        {"type": "user", "cwd": "/work/app", "message": {"content": "The cart is broken. Fix it." + " x" * 300}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Found the fault."}]}})) + "\n")
    return transcript


@pytest.fixture
def tracker(machine, session, monkeypatch):
    """A session that edited a feature checkout, with a private GitHub tracker and gh replaced."""
    root = machine.home / "app"
    root.mkdir()
    (root / "CLAUDE.local.md").write_text("tracker: github:me/tracker\n")
    posted = []

    def gh(*args, timeout=20, stdin=None):
        if args[:2] == ("issue", "list"):
            return json.dumps([{"number": 7, "title": "[map] pay", "labels": [{"name": "wayfinder:map"}]}])
        if args[:2] == ("issue", "view"):
            return json.dumps({"comments": []})
        if args[:2] == ("repo", "view"):
            return json.dumps({"visibility": "PRIVATE"})
        posted.append(args)
        return "posted"

    monkeypatch.setattr(handoff, "_gh", gh)
    # The tracker module asks gh on its own (login, visibility); it must never reach the real one.
    monkeypatch.setattr(tracker_mod, "_gh", lambda *args, timeout=20, cwd=None: gh(*args, timeout=timeout))
    monkeypatch.setattr(handoff, "load_feature", lambda name: None)
    monkeypatch.setattr(handoff, "_unfinished", lambda root, github=True: "无")
    folder = machine.home / ".coworker/analytics/sessions/s1"
    folder.mkdir(parents=True)
    (folder / "edits.jsonl").write_text(json.dumps({
        "ts": 1_780_000_000, "checkout": str(root), "repo": str(root), "feature": "pay", "branch": "feat/pay",
        "path": str(root / "a.py"), "transcript": str(session)}) + "\n")
    return posted


def _no_cloud(machine):
    assert machine.cloud_requests == [], "a cloud model was asked although cloud_llm is off"
    assert machine.asked_claude() and set(machine.asked_claude()) == {"direct"}, "Haiku, without the routing variables"


# ── TST-E: cloud_llm off, keys set, Haiku fails ──────────────────────────────


def test_tst_e_memory_capture_queues_and_sends_nothing_out(machine, session):
    payload = json.dumps({"session_id": "s1", "transcript_path": str(session), "cwd": "/work/app"})
    result = CliRunner().invoke(main, ["memory", "capture"], input=payload)
    assert result.exit_code == 0, result.output
    assert "Queued" in result.output
    _no_cloud(machine)
    job = machine.queued()["capture-s1"]
    assert job["kind"] == "capture" and job["attempts"] == 0 and job["created"]
    assert job["payload"] == {"session_id": "s1", "transcript_path": str(session), "cwd": "/work/app"}


def test_memory_capture_switched_off_asks_nobody_and_drops_what_waits(machine, session):
    """web-dashboard TST-HK: the setting memory.capture."""
    from coworker import llm_queue, settings

    payload = json.dumps({"session_id": "s1", "transcript_path": str(session), "cwd": "/work/app"})
    CliRunner().invoke(main, ["memory", "capture"], input=payload)
    asked = len(machine.asked_claude())
    settings.set_user("memory.capture", False)
    result = CliRunner().invoke(main, ["memory", "capture"], input=payload)
    assert result.exit_code == 0 and "memory.capture is off" in result.output
    assert "done capture-s1" in " ".join(llm_queue.retry()) and machine.queued() == {}
    assert len(machine.asked_claude()) == asked


def test_tst_e_mem0_runs_without_its_model_step(machine):
    client = Mem0Client.from_config(vector_store_path=str(machine.home / "vec"))
    model = machine.mem0_configs[-1]["llm"]["config"]
    assert model["openai_base_url"] == NO_MODEL_URL and model["api_key"] == "unset"
    assert not any(host in json.dumps(machine.mem0_configs) for host in CLOUD_HOSTS)
    client.add(memory="a lesson")  # infer is mem0's default; with no model allowed it is off
    assert machine.mem0_adds[-1]["infer"] is False
    assert machine.cloud_requests == []


def test_tst_e_session_summary_queues_and_sends_nothing_out(machine, session):
    assert outcome.after_end("s1", session) == ["s1: no summary yet, Haiku did not answer; queued"]
    _no_cloud(machine)
    assert machine.queued()["summary-s1"]["payload"] == {"session_id": "s1", "transcript": str(session)}
    assert outcome.read("s1") is None


def test_tst_e_handoff_queues_and_sends_nothing_out(machine, session, tracker):
    lines = handoff.auto("s1", str(session))
    assert len(lines) == 1 and lines[0].startswith("pay: failed: ")
    _no_cloud(machine)
    assert not [a for a in tracker if a[:2] == ("issue", "comment")], "nothing posted without a summary"
    assert machine.queued()["handoff-s1"]["payload"] == {"session": "s1", "transcript": str(session)}


def test_tst_e_dashboard_button_says_the_model_is_not_available(machine, session):
    r = TestClient(app_()).post("/api/sessions/s1/summary", headers={"X-Coworker-Dashboard": "1"})
    assert r.status_code == 503 and "model is not available" in r.json()["detail"]
    _no_cloud(machine)
    assert machine.queued() == {}, "an interactive caller is told, not queued"


def test_tst_e_knowledge_says_the_model_is_not_available(machine, session):
    result = CliRunner().invoke(main, ["knowledge", "summarize", "s1"])
    assert result.exit_code != 0 and "model is not available" in result.output
    _no_cloud(machine)
    assert machine.queued() == {}


def test_tst_e_without_claude_model_features_are_off(machine, session, monkeypatch):
    monkeypatch.setattr("coworker.memory.llm.claude_cli", lambda: None)  # an opencode-only machine
    payload = json.dumps({"session_id": "s1", "transcript_path": str(session)})
    result = CliRunner().invoke(main, ["memory", "capture"], input=payload)
    assert result.exit_code == 0 and result.output == ""
    assert outcome.after_end("s1", session) == ["s1: no summary, NoKey"]
    with pytest.raises(llm.ModelUnavailable) as caught:
        llm.LLMClient().chat([{"role": "user", "content": "hi"}])
    assert caught.value.retry_later is False
    assert machine.queued() == {} and machine.cloud_requests == [] and machine.asked_claude() == []


def test_walter_workers_own_calls_of_claude_are_no_sessions(machine, session, tmp_path):
    """PRD-Z: sessions of scripts are captured, so its own must stay out, or each would be summarised by the next.

    The stand-in for Claude Code runs the SessionEnd hook and keeps a transcript unless the call turns both off.
    """
    kept, hooked = tmp_path / "own.jsonl", tmp_path / "session-end"
    (machine.bin / "claude").write_text(f"""#!/bin/sh
cat > /dev/null
case " $* " in *" --safe-mode "*) ;; *) touch "{hooked}" ;; esac
case " $* " in *" --no-session-persistence "*) ;; *) touch "{kept}" ;; esac
echo called >> "{machine.calls}"
cat "{machine.claude_reply}"
""")
    machine.claude({**SUMMARY, "lessons": []})
    payload = json.dumps({"session_id": "s1", "transcript_path": str(session)})
    assert CliRunner().invoke(main, ["memory", "capture"], input=payload).exit_code == 0
    assert outcome.after_end("s1", session) == ["s1: summarised by haiku"]
    assert len(machine.asked_claude()) == 2 and not hooked.exists() and not kept.exists()

    # And if a hook ran all the same: without a transcript no model is asked.
    own = json.dumps({"session_id": "own", "transcript_path": str(kept), "cwd": tempfile.gettempdir()})
    assert CliRunner().invoke(main, ["memory", "capture"], input=own).exit_code == 1
    assert outcome.after_end("own", kept) == ["own: nothing to summarise"]
    assert len(machine.asked_claude()) == 2


def app_():
    from coworker.dashboard.app import app

    return app


# ── TST-F: cloud_llm deepseek, Haiku fails ───────────────────────────────────


def test_tst_f_deepseek_stands_in_and_gemini_is_never_asked(machine, session):
    machine.cloud("deepseek")
    answer = llm.LLMClient(max_retries=1).chat([{"role": "user", "content": "hi"}])
    assert answer.provider == "deepseek"
    assert outcome.generate("s1")["outcome"] == "Fixed the cart."
    assert machine.cloud_requests == ["https://api.deepseek.com"] * 2
    assert machine.queued() == {}
    Mem0Client.from_config(vector_store_path=str(machine.home / "vec"))
    assert machine.mem0_configs[-1]["llm"]["config"]["openai_base_url"] == "https://api.deepseek.com"


def test_tst_f_gemini_alone_when_it_is_chosen(machine):
    machine.cloud("gemini")
    assert llm.LLMClient(max_retries=1).chat([{"role": "user", "content": "hi"}]).provider == "gemini"
    assert machine.cloud_requests == ["https://generativelanguage.googleapis.com/v1beta/openai"]


def test_tst_f_zai_is_no_backup_for_the_client(machine):
    machine.cloud("zai")
    with pytest.raises(llm.ModelUnavailable) as caught:
        llm.LLMClient(max_retries=1).chat([{"role": "user", "content": "hi"}])
    assert caught.value.retry_later is True and machine.cloud_requests == []


# ── TST-G: the queue ─────────────────────────────────────────────────────────


def test_tst_g_a_job_is_retried_at_three_session_events_then_dropped_with_one_line(machine, session):
    outcome.after_end("s1", session)
    assert len(machine.asked_claude()) == 1
    for attempt in (1, 2):
        assert llm_queue.retry() == []
        assert machine.queued()["summary-s1"]["attempts"] == attempt
    result = CliRunner().invoke(main, ["llm-queue", "retry"])
    assert result.exit_code == 0
    lines = result.output.splitlines()
    assert len(lines) == 1 and "dropped summary-s1 after 3 failed attempts" in lines[0]
    assert machine.queued() == {} and len(machine.asked_claude()) == 4
    assert llm_queue.retry() == [], "a dropped job is not tried again"
    assert machine.cloud_requests == []


def test_tst_g_a_job_that_works_on_retry_is_done_and_removed(machine, session, tracker):
    outcome.after_end("s1", session)
    handoff.auto("s1", str(session))
    payload = json.dumps({"session_id": "s1", "transcript_path": str(session)})
    CliRunner().invoke(main, ["memory", "capture"], input=payload)
    assert set(machine.queued()) == {"summary-s1", "handoff-s1", "capture-s1"}
    machine.claude({**SUMMARY, "done": ["fixed"], "lessons": []})
    lines = llm_queue.retry()
    assert sorted(line.split()[-1] for line in lines) == ["capture-s1", "handoff-s1", "summary-s1"]
    assert all(" done " in line for line in lines)
    assert machine.queued() == {} and llm_queue.count() == 0
    assert outcome.read("s1")["outcome"] == "Fixed the cart."
    assert [a for a in tracker if a[:2] == ("issue", "comment")], "the handoff was posted"
    assert machine.cloud_requests == []


def test_tst_g_a_second_failure_does_not_queue_the_job_twice(machine, session):
    outcome.after_end("s1", session)
    outcome.after_end("s1", session)
    assert list(machine.queued()) == ["summary-s1"] and machine.queued()["summary-s1"]["attempts"] == 0


def test_tst_g_the_dashboard_shows_how_many_wait(machine, session, monkeypatch):
    from coworker.dashboard.queries_memory_roi import memory_roi

    outcome.after_end("s1", session)
    data = memory_roi(mem0_client=SimpleNamespace(list_entries=lambda top_k: []),
                      memory_dir=machine.home / "m", home=machine.home)
    assert data["llm_queue"] == 1


# ── TST-H: scripts, autoworker and memory validate ───────────────────────────


@pytest.fixture
def scripts(machine, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / "scripts"))
    for name in ("decision_extractor", "gap_filler"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    return importlib.import_module("decision_extractor"), importlib.import_module("gap_filler")


def test_tst_h_the_scripts_ask_haiku_and_never_deepseek(machine, scripts):
    extractor, filler = scripts
    machine.claude({"decisions": [{"decision": "use Haiku"}], "is_trivial": False})
    data = extractor.extract_decisions_from_text(extractor.get_llm_client(), "x" * 200, {})
    assert data["decisions"] == [{"decision": "use Haiku"}]
    assert filler.generate_doc(filler.get_llm(), "prd", "demo", [{"decision": "d"}])
    machine.claude(None)
    assert "error" in extractor.extract_decisions_from_text(extractor.get_llm_client(), "x" * 200, {})
    assert machine.cloud_requests == []
    assert set(machine.asked_claude()) == {"direct"}


def test_tst_h_the_scripts_use_deepseek_only_when_it_is_chosen(machine, scripts):
    extractor, _ = scripts
    for cloud, expected in (("gemini", []), ("deepseek", ["https://api.deepseek.com"])):
        machine.cloud(cloud)
        extractor.extract_decisions_from_text(extractor.get_llm_client(), "x" * 200, {})
        assert machine.cloud_requests == expected


def _polish(machine, tmp_path, cloud_line):
    repo = tmp_path / "repo"
    (repo / "docs/state").mkdir(parents=True)
    (repo / "docs/state/RUNNER.md").write_text("run")
    (machine.bin / "opencode").write_text(f"#!/bin/sh\necho \"$@\" >> \"{tmp_path}/opencode-calls\"\n")
    (machine.bin / "opencode").chmod(0o755)
    config.GLOBAL_CONFIG.write_text(f"mcp: []\noptions:\n  tracker_repo: ''\n{cloud_line}\nclaude: {{}}\n")
    env = {**os.environ, "POLISH_REPO": str(repo), "POLISH_MAX_CYCLES": "1", "POLISH_INTERVAL": "0"}
    r = subprocess.run(["bash", str(REPO / "scripts/polish-loop-driver.sh")], capture_output=True, text=True,
                       env=env, timeout=30)
    return r, tmp_path / "opencode-calls"


@pytest.mark.parametrize("cloud_line", ["  cloud_llm: off", "  cloud_llm: deepseek", "", "  tracker: x"])
def test_tst_h_the_polish_loop_stops_unless_zai(machine, tmp_path, cloud_line):
    r, calls = _polish(machine, tmp_path, cloud_line)
    assert r.returncode == 1 and "not started" in r.stderr and "not zai" in r.stderr
    assert not calls.exists(), "opencode was started"


@pytest.mark.parametrize("cloud_line", ["  cloud_llm: zai", "  cloud_llm: 'ZAI'"])
def test_tst_h_the_polish_loop_runs_with_zai(machine, tmp_path, cloud_line):
    r, calls = _polish(machine, tmp_path, cloud_line)
    assert r.returncode == 0, r.stderr
    assert "zai-coding-plan/glm" in calls.read_text()


@pytest.mark.parametrize("file, cloud_line, runs", [
    ({"llm": {"fallback": "zai"}}, "  cloud_llm: off", True),          # the file allows it
    ({"llm": {"fallback": "off"}}, "  cloud_llm: zai", False),         # the file is asked before the option
    ({"llm": {"provider": "off", "fallback": "zai"}}, "  cloud_llm: zai", False),  # no model at all
    ({"hooks": {"notify": False}}, "  cloud_llm: zai", True),          # the file says nothing of it
])
def test_the_polish_loop_asks_walter_worker_json_first(machine, tmp_path, monkeypatch, file, cloud_line, runs):
    settings_file = tmp_path / "walter-worker.json"
    settings_file.write_text(json.dumps(file))
    monkeypatch.setenv("COWORKER_CONFIG", str(settings_file))
    r, calls = _polish(machine, tmp_path, cloud_line)
    assert (r.returncode == 0 and calls.exists()) if runs else (r.returncode == 1 and not calls.exists()), r.stderr


@pytest.mark.parametrize("target", ["coworker.autoworker.engine._spawn_agent", "coworker.memory.validate._run_agent"])
def test_tst_h_autoworker_and_validate_call_claude_without_routing(machine, monkeypatch, target):
    module_name, func = target.rsplit(".", 1)
    module = importlib.import_module(module_name)
    seen = {}

    def run(cmd, **kw):
        seen.update(cmd=cmd, env=kw["env"])
        return subprocess.CompletedProcess(cmd, 0, stdout='{"result": "ok"}', stderr="")

    monkeypatch.setattr(module.subprocess, "run", run)
    getattr(module, func)("do the task", work_dir=str(machine.home))
    assert seen["cmd"][:2] == ["claude", "-p"]
    assert not set(ROUTING) & set(seen["env"])
    assert seen["env"]["COWORKER_FEATURE_GATE"] == "off" and seen["env"]["HOME"] == str(machine.home)
