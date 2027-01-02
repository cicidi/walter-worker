"""mem0 client wrapper — store, retrieve, and manage cross-session memory.

Uses mem0 in library mode (in-process, no Docker/server required).
Hybrid retrieval combines semantic (vector) + BM25 (keyword) + entity matching.
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import places, settings

logger = logging.getLogger(__name__)

# mem0's telemetry module opens a PostHog client at import and a second one
# lazily, so the SDK warns "Multiple active PostHog clients detected for the
# same project API key" on every Stop hook. The setting is read when mem0 is
# imported, so it must be defaulted before `from mem0 import Memory` runs.
# Opt in with the setting memory.telemetry (MEM0_TELEMETRY=true) if you want to send it.
if "MEM0_TELEMETRY" not in os.environ:
    os.environ["MEM0_TELEMETRY"] = "true" if settings.get("memory.telemetry") else "false"
    settings.SET_HERE.add("MEM0_TELEMETRY")


# mem0 also looks for a spaCy model, which walter-worker does not install, and warned at every search
# that it is not there. Its own search works without it.
logging.getLogger("mem0.utils.spacy_models").setLevel(logging.ERROR)


def models_dir() -> Path:
    """Where the fastembed embedding model is kept: ~/.ww/models/.

    fastembed's own default is /tmp/fastembed_cache, which a reboot clears, so
    the model was downloaded again after every restart. mem0 gives no way to
    pass a cache folder, so the folder goes in through fastembed's
    FASTEMBED_CACHE_PATH variable; a value the user set is kept.
    """
    from .. import config

    return config.GLOBAL_DIR / "models"


def _set_model_cache() -> None:
    if "FASTEMBED_CACHE_PATH" not in os.environ:
        places.make_folder()  # fastembed makes the rest of the path
        os.environ["FASTEMBED_CACHE_PATH"] = str(models_dir())


class ConfigError(Exception):
    """Raised when mem0 configuration is invalid (missing keys, bad paths, etc.)."""


class SearchModelMissing(ConfigError):
    """The model that finds notes by meaning is not here yet; the step can be done later (search_model.py)."""


class StoreBusy(ConfigError):
    """Another process has the store open. The embedded store takes one at a time, so the step can be done later."""


class Mem0Error(Exception):
    """Raised when a mem0 operation fails after all retries."""


# mem0's model setting when no cloud model is allowed: an address on this
# machine (the discard port), so even a stray call cannot leave it (DSGN-D).
NO_MODEL_URL = "http://127.0.0.1:9/v1"


#: How long an opening of the embedded store waits for the process that has it.
BUSY_WAIT_SECONDS = 5.0


class Mem0Client:
    """Wrapper around the mem0 Memory instance.

    Provides typed add/search/update/delete/get operations with
    retry logic on transient failures.
    """

    # Whether mem0 may run its own model step (an add with infer=True). Only
    # when `cloud_llm` names a cloud model; otherwise every add is stored as written.
    _infer_allowed = False

    # Why the last search failed, or None. A failed search returns an empty
    # list, which alone reads as "nothing is known about this".
    search_error: str | None = None

    def __init__(self, memory: "Memory", infer_allowed: bool = False) -> None:  # noqa: F821
        self._memory = memory
        self._infer_allowed = infer_allowed

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def from_config(
        cls,
        llm_provider: str = "openai",
        llm_model: str | None = None,
        llm_base_url: str | None = None,
        embedder_provider: str = "fastembed",
        embedder_model: str = "BAAI/bge-small-en-v1.5",
        vector_store_path: str | None = None,
    ) -> "Mem0Client":
        """Create a Mem0Client from a typed configuration.

        Args:
            llm_provider: mem0 provider key for the extraction LLM.
            llm_model: Model name. mem0 calls it only for an add with
                infer=True; walter-worker stores finished lessons with
                infer=False, so the key is optional. Defaults to the model
                of the cloud provider `cloud_llm` allows.
            llm_base_url: Base URL for the OpenAI-compatible API, likewise.
                Both are used only when `cloud_llm` allows a cloud model;
                otherwise mem0 runs without its model step (DSGN-D).
            embedder_provider: mem0 provider key for embeddings (fastembed = local ONNX).
            embedder_model: Model ID for fastembed (BGE-small, 384-dim).
            vector_store_path: Filesystem path for the embedded Qdrant store.
                When omitted, WW_QDRANT_URL (if set) selects a Qdrant
                server instead; otherwise ~/.ww/memory/vector is used.
                Embedded Qdrant locks its folder to one process, so set the
                URL when the dashboard, hooks and MCP servers run together.

        Returns:
            Configured Mem0Client ready for use.

        Raises:
            ConfigError: mem0 init fails.
            SearchModelMissing: the embedding model is not downloaded yet. mem0 would fetch it here.
            StoreBusy: another process still has the embedded store after BUSY_WAIT_SECONDS.
        """
        from . import search_model

        if embedder_model == search_model.NAME and search_model.missing():
            raise SearchModelMissing("the model that finds notes by meaning is not on this machine yet. A session start "
                                     "fetches it in the background (66 MB); by hand: ww memory fetch-model")
        _set_model_cache()
        from mem0 import Memory

        from .llm import cloud_key, cloud_provider

        cloud = cloud_provider()
        if cloud:
            llm_model = llm_model or cloud["model"]
            llm_base_url = llm_base_url or cloud["base_url"]
            # Without a key the client still builds; only an infer=True add fails.
            api_key = cloud_key(cloud) or "unset"
        else:
            llm_model, llm_base_url, api_key = "none", NO_MODEL_URL, "unset"

        url = settings.get("memory.qdrant_url") if vector_store_path is None else ""
        vector_store: dict = {"embedding_model_dims": 384}  # BGE-small embedding dimension
        if url:
            vector_store["url"] = url
        else:
            path = Path(vector_store_path or places.folder() / "memory" / "vector").expanduser()
            places.mkdir(path)
            vector_store.update(path=str(path), on_disk=True)

        config = {
            "llm": {
                "provider": llm_provider,
                "config": {
                    "model": llm_model,
                    "openai_base_url": llm_base_url,
                    "api_key": api_key,
                },
            },
            "embedder": {
                "provider": embedder_provider,
                "config": {"model": embedder_model},
            },
            "vector_store": {"provider": "qdrant", "config": vector_store},
        }

        until = time.monotonic() + BUSY_WAIT_SECONDS
        while True:
            try:
                memory = Memory.from_config(config)
                break
            except Exception as exc:
                if "already accessed by another instance" not in str(exc):
                    raise ConfigError(f"Failed to initialize mem0: {exc}") from exc
                if time.monotonic() >= until:
                    raise StoreBusy("another process has the lesson store open; try again in a moment") from exc
            time.sleep(0.2)

        return cls(memory, infer_allowed=cloud is not None)

    def close(self) -> None:
        """Let go of the store, so that another process can open it."""
        self._memory.vector_store.client.close()

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def add(
        self,
        memory: str,
        user_id: str = "default",
        agent_id: str | None = None,
        run_id: str | None = None,
        metadata: dict | None = None,
        max_retries: int = 3,
        infer: bool = True,
    ) -> str:
        """Add a memory entry. Retries with exponential backoff on failure.

        With `infer` (mem0's default) mem0 runs its own model over the text
        and stores what that model writes. The text goes in as a user message,
        so the result is phrased as something the user said or prefers: a plain
        lesson such as "save the page with curl, then grep -n" came back as
        "User prefers to save pages with curl". Pass infer=False to store text
        that is already a finished lesson exactly as written. When `cloud_llm`
        allows no cloud model, infer is always off.

        Returns:
            The mem0 entry ID string.
        """
        messages = [{"role": "user", "content": memory}]
        kwargs: dict = {"messages": messages, "user_id": user_id}
        if not (infer and self._infer_allowed):
            kwargs["infer"] = False
        if agent_id:
            kwargs["agent_id"] = agent_id
        if run_id:
            kwargs["run_id"] = run_id
        if metadata:
            kwargs["metadata"] = metadata

        last_error: Exception | None = None
        for attempt in range(max_retries):
            try:
                result = self._memory.add(**kwargs)
                # mem0 v2 returns {"results": [{"id": ..., "memory": ..., "event": "ADD"}]}
                if isinstance(result, dict) and "results" in result:
                    results_list = result["results"]
                    if results_list:
                        return str(results_list[0]["id"])
                    # LLM extraction returned nothing — retry without inference
                    logger.debug("mem0 LLM extraction returned empty; retrying with infer=False")
                    kwargs["infer"] = False
                    result = self._memory.add(**kwargs)
                    if isinstance(result, dict) and "results" in result:
                        if result["results"]:
                            return str(result["results"][0]["id"])
                    raise Mem0Error(f"mem0 add returned empty results for: {memory[:100]}")
                if isinstance(result, list):
                    return str(result[0]["id"])
                return str(result["id"])
            except Exception as exc:
                last_error = exc
                logger.warning("mem0 add attempt %d/%d failed: %s", attempt + 1, max_retries, exc)
                if attempt < max_retries - 1:
                    time.sleep(2**attempt)
                continue

        raise Mem0Error(f"mem0 add failed after {max_retries} retries: {last_error}")

    def search(
        self,
        query: str,
        filters: dict | None = None,
        top_k: int = 10,
        user_id: str = "default",
        min_score: float = 0.0,
        track_use: bool = True,
    ) -> list[dict]:
        """Search memory entries using hybrid retrieval.

        Args:
            query: Natural-language search query.
            filters: Key-value filter dict.
            top_k: Maximum number of results.
            user_id: User ID filter (mem0 v2 requires user_id/agent_id/run_id).
            min_score: Minimum relevance score (0.0 = no filter).
            track_use: Count each returned entry as used. Pass False for a
                lookup that is not a recall, such as the duplicate check
                before a lesson is stored.

        Returns:
            List of memory entry dicts (empty list on error or no results).
        """
        effective_filters = dict(filters) if filters else {}
        # mem0 v2 requires at least one of user_id, agent_id, run_id
        if "user_id" not in effective_filters:
            effective_filters["user_id"] = user_id

        kwargs: dict = {"query": query, "top_k": top_k, "filters": effective_filters}
        self.search_error = None
        try:
            result = self._memory.search(**kwargs)
            # mem0 v2 returns {"results": [...]}
            results_list: list[dict] = []
            if isinstance(result, dict) and "results" in result:
                results_list = list(result["results"])
            elif result:
                results_list = list(result)

            # Apply min_score filter
            if min_score > 0.0:
                results_list = [r for r in results_list if r.get("score", 0) >= min_score]

            if track_use:
                self.mark_used(results_list)
            return results_list
        except Exception as exc:
            self.search_error = str(exc) or type(exc).__name__
            logger.error("mem0 search failed: %s", exc)
            return []

    def mark_used(self, entries: list[dict]) -> None:
        """Count each entry as used once more (W-5, C-5). Best effort: counting never fails a search."""
        for entry in entries:
            try:
                meta = entry.get("metadata", {})
                current_count = int(meta.get("use_count", 0))
                entry_id = entry.get("id", "")
                if entry_id:
                    self.update(entry_id, metadata={
                        "use_count": current_count + 1,
                        "last_used": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    })
            except Exception:
                pass

    def list_entries(
        self,
        filters: dict | None = None,
        top_k: int = 100_000,
        user_id: str = "default",
        strict: bool = False,
    ) -> list[dict]:
        """List entries without recording a retrieval.

        Unlike search(), this does not bump use_count or last_used, so a
        caller that inspects entries to decide their lifecycle does not
        refresh the evidence it is reading. The curator's staleness sweep
        used to run through search() and therefore reset last_used on
        exactly the entries it was about to expire.

        Two mem0 details are handled here: get_all rejects a filter with
        no scope key, and its top_k defaults to 20, which would silently
        truncate a larger store. A listing that fails gives an empty list, or
        with `strict` a Mem0Error, for a caller that must tell the two apart.
        """
        effective_filters = dict(filters) if filters else {}
        effective_filters.setdefault("user_id", user_id)
        try:
            result = self._memory.get_all(filters=effective_filters, top_k=top_k)
        except Exception as exc:
            logger.error("mem0 list_entries failed: %s", exc)
            if strict:
                raise Mem0Error(f"the stored memories cannot be listed: {exc}") from exc
            return []

        if isinstance(result, dict) and "results" in result:
            return list(result["results"])
        return list(result) if result else []

    def update(
        self,
        entry_id: str,
        memory: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        """Update a memory entry's content and/or metadata.

        Args:
            entry_id: The mem0 entry ID.
            memory: New content string (if None, content is unchanged).
            metadata: New metadata dict (if None, metadata is unchanged).
        """
        kwargs: dict = {"memory_id": entry_id}
        if memory is not None:
            kwargs["data"] = memory
        if metadata is not None:
            kwargs["metadata"] = metadata
        self._memory.update(**kwargs)

    def delete(self, entry_id: str) -> None:
        """Delete a memory entry. Silently succeeds if entry does not exist."""
        try:
            self._memory.delete(entry_id)
        except (KeyError, Exception):
            pass

    def get(self, entry_id: str) -> dict:
        """Retrieve a single memory entry by ID.

        Returns:
            Memory entry dict as returned by mem0.
        """
        return self._memory.get(entry_id)

    def delete_all(self) -> None:
        """Reset the memory store — removes ALL entries. Irreversible."""
        self._memory.reset()


class BriefClient:
    """A Mem0Client for work that asks the model in between: it has the store open only during each call.

    A training run held it for over an hour, and until then every other reader failed.
    """

    def __getattr__(self, name: str):
        def call(*args, **kwargs):
            client = Mem0Client.from_config()
            try:
                return getattr(client, name)(*args, **kwargs)
            finally:
                client.close()
        return call
