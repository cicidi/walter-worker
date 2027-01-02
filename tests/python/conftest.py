from __future__ import annotations
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

import pytest
from ask_world import list_service, ruled, world  # noqa: F401 (fixtures for every test that asks other models)
from moving_machine import machine  # noqa: F401 (a fixture for every test of `ww upgrade`)


@pytest.fixture(autouse=True)
def no_memory_of_claude(monkeypatch, tmp_path_factory):
    """The memory search reads Claude Code's own notes; a test must not find those of the person who runs it."""
    monkeypatch.setattr("ww.memory.claude_memory.claude_dir", lambda home: tmp_path_factory.getbasetemp() / "no-claude")


@pytest.fixture
def temp_coworker_dir(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        coworker_dir = Path(tmp) / ".ww"
        coworker_dir.mkdir()
        monkeypatch.setattr(
            "ww.config.GLOBAL_DIR", coworker_dir
        )
        monkeypatch.setattr(
            "ww.cli.GLOBAL_DIR", coworker_dir
        )
        monkeypatch.setattr(
            "ww.config.PROJECT_CATALOG_PATH",
            coworker_dir / "project.yaml",
        )
        yield coworker_dir


@pytest.fixture
def tmux_folder():
    """TMUX_TMPDIR for a tmux server of the test's own; what still runs there at the end is stopped.

    In /tmp and not in tmp_path, because macOS allows about 104 characters for the path of a socket. Resolved, because
    /tmp is a link there and tmux reports the real folder.
    """
    folder = Path(tempfile.mkdtemp(prefix="ww-tmux-", dir="/tmp")).resolve()
    yield folder
    # By the path of the socket, and before the folder goes: without the folder tmux falls back to the user's server.
    for socket in folder.glob(f"tmux-{os.getuid()}/*"):
        subprocess.run(["tmux", "-S", str(socket), "kill-server"], capture_output=True)
    shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture
def temp_claude_md():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "CLAUDE.md"
        path.write_text("# Test Project\n\n## Original content\n")
        yield path


@pytest.fixture
def temp_project_dir():
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


@pytest.fixture
def temp_features_dir(monkeypatch, tmp_path):
    """Redirect FEATURES_DIR to a temp directory for isolated tests."""
    import ww.config as cfg
    init_dir = tmp_path / "features"
    init_dir.mkdir()
    monkeypatch.setattr(cfg, "FEATURES_DIR", init_dir)
    monkeypatch.setattr(
        "ww.features.manager.FEATURES_DIR", init_dir
    )
    yield init_dir


# ---------------------------------------------------------------------------
# mem0 test fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def _mem0_session_dir(tmp_path_factory):
    """Session-scoped temp directory for mem0 global state.

    MEM0_DIR must be set before mem0 is first imported (it's evaluated
    at module load time in mem0.configs.base).  We create one temp dir
    for the entire test session and set the env var once.
    """
    import os
    mem0_dir = tmp_path_factory.mktemp("mem0_session")
    os.environ["MEM0_DIR"] = str(mem0_dir)
    return mem0_dir


@pytest.fixture
def clean_mem0(tmp_path, _mem0_session_dir):
    """Empty mem0 client pointed at a temporary vector store.

    Uses a session-scoped MEM0_DIR to avoid Qdrant file-lock conflicts
    between tests.  Each test still gets its own vector store on disk.
    """
    import os
    from ww.memory.mem0_client import Mem0Client

    # mem0 first, then the key. A venv built with `pip install -e ".[test]"`
    # has no mem0 even when the shell exports DEEPSEEK_API_KEY, and checking
    # the key first sent every consumer of this fixture into from_config and
    # out with ModuleNotFoundError — 47 errors that said nothing about the
    # code, on the machine most likely to run them.
    pytest.importorskip("mem0", reason="mem0ai is in the optional [memory] extra")
    if "DEEPSEEK_API_KEY" not in os.environ:
        pytest.skip("DEEPSEEK_API_KEY not set — required for real mem0 tests")

    client = Mem0Client.from_config(
        vector_store_path=str(tmp_path / "mem0_test"),
    )
    yield client
    # Cleanup: reset the store
    try:
        client.delete_all()
    except Exception:
        pass


@pytest.fixture
def populated_mem0(clean_mem0):
    """mem0 client pre-loaded with 5 test entries across 2 projects."""
    client = clean_mem0
    entries = [
        {
            "memory": "MCP first request 403-times-out; retry once before failing.",
            "metadata": {
                "type": "lesson", "project": "walter-worker", "topic": "mcp",
                "problem": "first-request-403", "provenance": "agent", "state": "active",
            },
        },
        {
            "memory": "Use ruff for linting with E501 ignored for this project.",
            "metadata": {
                "type": "convention", "project": "walter-worker", "topic": "linting",
                "provenance": "agent", "state": "active",
            },
        },
        {
            "memory": "Prefer Chinese for communication; discuss before implementing.",
            "metadata": {
                "type": "preference", "project": "walter-worker", "topic": "communication",
                "provenance": "hand-written", "state": "active",
            },
        },
        {
            "memory": "Docker compose must use v2 syntax; v1 is deprecated.",
            "metadata": {
                "type": "lesson", "project": "skill-factory", "topic": "docker",
                "problem": "v1-deprecation", "provenance": "agent", "state": "active",
            },
        },
        {
            "memory": "Test fixtures should be clean and isolated per test module.",
            "metadata": {
                "type": "lesson", "project": "skill-factory", "topic": "testing",
                "problem": "fixture-isolation", "provenance": "agent", "state": "stale",
            },
        },
    ]
    for entry in entries:
        client.add(
            memory=entry["memory"],
            user_id="default",
            run_id="sess_populated_001",
            metadata=entry["metadata"],
        )
    return client


@pytest.fixture
def real_llm():
    """Real DeepSeek Flash LLMClient. Requires DEEPSEEK_API_KEY."""
    import os
    from ww.memory.llm import LLMClient

    if "DEEPSEEK_API_KEY" not in os.environ:
        pytest.skip("DEEPSEEK_API_KEY not set")
    return LLMClient()


@pytest.fixture(autouse=True)
def _isolate_managed_mcp_store(tmp_path, monkeypatch):
    """Keep adapter syncs out of the real ~/.ww.

    _sync_mcp records which MCP entries it wrote, keyed by the absolute path of
    the file it wrote them to, so it can retire its own later without touching
    the user's. That record lives in the real home, so without this every test
    that calls an adapter's sync — including ones written long before the store
    existed — deposits temp paths into the user's own state file. Autouse
    rather than per-test: the next adapter to sync will need it too, and this
    is the kind of side effect nobody notices until their home directory has
    a hundred stale keys in it.
    """
    monkeypatch.setattr(
        "ww.adapters.claude._managed_mcp_path",
        lambda: tmp_path / "mcp-managed.json",
    )


@pytest.fixture(autouse=True)
def _no_background_notes_refresh(monkeypatch, request):
    """Activating a feature starts a detached process that searches the memory store.

    Left alone, every test that activates a feature would start one against
    the developer's own store. Tests of the function itself ask for it back
    with the `real_notes_refresh` marker.
    """
    if "real_notes_refresh" not in request.keywords:
        monkeypatch.setattr("ww.memory.inject.refresh_in_background", lambda feature: False)


@pytest.fixture(autouse=True)
def _no_real_claude(monkeypatch, request):
    """Unit tests never reach the real `claude` command, which would send test text to Claude Haiku.

    LLMClient's default provider is `claude -p`; with it hidden, a test sees the
    machine as one without Claude. Tests marked `real` keep it.
    """
    if "real" not in request.keywords:
        monkeypatch.setattr("ww.memory.llm.claude_cli", lambda: None)


@pytest.fixture(autouse=True)
def _no_download_of_the_search_model(monkeypatch, request):
    """No test downloads the 66 MB model: to a test it is there, and a process it starts finds no network for it."""
    if "real" not in request.keywords:
        monkeypatch.setattr("ww.memory.search_model.ready", lambda: True)
        monkeypatch.setenv("HF_HUB_OFFLINE", "1")


@pytest.fixture(autouse=True)
def _isolate_analytics_db(tmp_path, monkeypatch):
    """Point the analytics database at a temp file for every test.

    get_db() resolves WW_ANALYTICS_DB, and several code paths read the
    user's real analytics.db when it is unset — the evolution score does, now
    that it computes from the database rather than a JSON store. Without this a
    test asserting "no data scores zero" reads whatever the developer has
    accumulated and fails on their machine only.
    """
    monkeypatch.setenv("WW_ANALYTICS_DB", str(tmp_path / "analytics.db"))


@pytest.fixture(autouse=True)
def _isolate_rules_file(tmp_path, monkeypatch):
    """Point the standing-rules file at a temp path for every test.

    Activating a feature writes the enabled rules into CLAUDE.local.md. Left
    alone, every activation test would pick up the developer's own
    ~/.ww/rules.yaml and assert against whatever they have switched on.
    """
    monkeypatch.setenv("WW_RULES_FILE", str(tmp_path / "rules.yaml"))


@pytest.fixture(autouse=True)
def _isolate_project_catalog(tmp_path, monkeypatch):
    """Point the project catalog at a temp path for every test.

    Switching a rule rewrites CLAUDE.local.md in every catalog project. With
    the developer's own ~/.ww/project.yaml in reach, a test that flips a
    switch would write its test rules into their real project folders.
    """
    monkeypatch.setattr("ww.config.PROJECT_CATALOG_PATH", tmp_path / "project.yaml")
