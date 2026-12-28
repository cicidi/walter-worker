"""The model that finds notes by meaning, fetched in the background (memory-platform DSGN-A, PRD-AD).

mem0 downloads it (66 MB) when it is used for the first time, which made the first
Stop on a new machine wait. The SessionStart hook runs `ww memory fetch-model`
in a process of its own instead, and nothing else fetches the model: until it is
there, capture waits in ~/.ww/llm-queue/ and the curator stays due.
"""

from __future__ import annotations

import fcntl
import json
import os
import shutil
from importlib import metadata
from pathlib import Path

from .. import places

NAME = "BAAI/bge-small-en-v1.5"
SHORT = NAME.rsplit("/", 1)[1]  # part of the name of its folder, whichever source fastembed took it from
STAMP = ".search-model.json"  # written after a whole download: fastembed's version and the size of each file


def folder() -> Path:
    from .mem0_client import models_dir

    return Path(os.environ.get("FASTEMBED_CACHE_PATH") or models_dir())


def installed() -> str | None:
    """The version of fastembed, or None without the memory extra. Imports nothing, so a hook can ask."""
    try:
        return metadata.version("fastembed")
    except metadata.PackageNotFoundError:
        return None


def ready() -> bool:
    """Whether the whole model is there, as the last download by this version of fastembed left it."""
    try:
        stamp = json.loads((folder() / STAMP).read_text(encoding="utf-8"))
        return stamp["fastembed"] == installed() and all(
            (folder() / name).stat().st_size == size for name, size in stamp["files"].items())
    except (OSError, ValueError, KeyError):
        return False


def missing() -> bool:
    """Whether a step that needs the model has to be put off. False without the memory extra: it never comes then."""
    return bool(installed()) and not ready()


def _load() -> None:
    """Have fastembed load the model, which downloads it when it is not there."""
    from .mem0_client import _set_model_cache

    _set_model_cache()
    try:  # the certificates the system trusts, such as those of a company's proxy, and the system's way to check them
        import truststore

        truststore.inject_into_ssl()
    except ImportError:
        pass
    from fastembed import SparseTextEmbedding, TextEmbedding

    TextEmbedding(NAME)
    try:
        SparseTextEmbedding("Qdrant/bm25")  # small word lists; mem0 searches without them when they are missing
    except Exception:  # noqa: BLE001
        pass


def fetch() -> str:
    """Download the model, unless it is there or another process is at it. Returns a line for the log, or nothing."""
    if not missing():
        return ""
    here = folder()
    places.mkdir(here)
    with open(here / ".search-model.lock", "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return "another session is fetching the search model"
        if ready():
            return ""
        try:
            _load()
        except Exception:  # noqa: BLE001
            # fastembed takes what a broken-off download left for the whole model, which then does not load.
            left = list(here.glob(f"*{SHORT}*/snapshots"))
            if not left:
                raise
            for snapshots in left:
                shutil.rmtree(snapshots)
            _load()
        files = {str(p.relative_to(here)): p.stat().st_size for p in here.glob(f"*{SHORT}*/**/*")
                 if p.suffix in (".onnx", ".json") and p.is_file()}
        (here / STAMP).write_text(json.dumps({"fastembed": installed(), "files": files}), encoding="utf-8")
    return "fetched the search model"
