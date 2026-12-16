"""The fastembed model is kept under ~/.coworker/models/, never in /tmp (DSGN-D).

fastembed's default cache is /tmp/fastembed_cache, which a reboot clears, so
the embedding model was downloaded again after every restart.
"""

from __future__ import annotations

import os
import sys
import tomllib
import types
from pathlib import Path

import pytest
from coworker.memory import mem0_client
from coworker.memory.mem0_client import Mem0Client

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def no_cache_env(monkeypatch):
    """Start without FASTEMBED_CACHE_PATH and take back whatever the test sets."""
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", "")
    monkeypatch.delenv("FASTEMBED_CACHE_PATH")


@pytest.fixture
def seen_cache(monkeypatch, tmp_path, temp_coworker_dir, no_cache_env):
    """Stand-in `mem0` that records FASTEMBED_CACHE_PATH when mem0 builds its embedder."""
    seen: list[str | None] = []

    class Memory:
        @classmethod
        def from_config(cls, config):
            seen.append(os.environ.get("FASTEMBED_CACHE_PATH"))
            return cls()

    monkeypatch.setitem(sys.modules, "mem0", types.SimpleNamespace(Memory=Memory))
    monkeypatch.delenv("COWORKER_QDRANT_URL", raising=False)
    return seen


def test_models_dir_is_under_the_coworker_home(temp_coworker_dir):
    assert mem0_client.models_dir() == temp_coworker_dir / "models"


def test_embedder_cache_is_the_coworker_home_not_tmp(seen_cache, temp_coworker_dir, tmp_path):
    Mem0Client.from_config(vector_store_path=str(tmp_path / "vec"))
    cache = Path(seen_cache[-1])
    assert cache == temp_coworker_dir / "models"
    assert "fastembed_cache" not in str(cache)
    assert not str(cache).startswith("/tmp/fastembed")


def test_a_cache_path_the_user_set_is_kept(seen_cache, monkeypatch, tmp_path):
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", str(tmp_path / "mine"))
    Mem0Client.from_config(vector_store_path=str(tmp_path / "vec"))
    assert seen_cache[-1] == str(tmp_path / "mine")


def test_memory_extra_declares_fastembed_and_graphify():
    extra = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["optional-dependencies"]["memory"]
    names = {d.split(">")[0].split("=")[0].split("<")[0].strip() for d in extra}
    assert {"fastembed", "graphifyy", "mem0ai"} <= names
