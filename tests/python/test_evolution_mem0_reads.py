"""The Evolution page reads mem0 without recording a retrieval.

Mem0Client.search() bumps use_count and last_used on every hit. The overview
counted experiences with search(top_k=1000), so each page load rewrote 1000
entries (about 16 s, past the page's 8 s timeout), capped the count at 1000,
and refreshed last_used on entries the curator was about to expire.
"""

from __future__ import annotations

from coworker.dashboard import queries_evolution as qe


class FakeMem0:
    def __init__(self, entries):
        self.entries = entries
        self.list_calls = []

    def search(self, *a, **kw):
        raise AssertionError("search() bumps use_count; the dashboard must not call it")

    def list_entries(self, filters=None, top_k=1000, user_id="default"):
        self.list_calls.append((dict(filters or {}), top_k))
        out = [e for e in self.entries
               if all(e["metadata"].get(k) == v for k, v in (filters or {}).items())]
        return out[:top_k]


def _entry(i, provenance="agent", state="active", created="2026-11-01T00:00:00Z"):
    return {"id": f"id{i}", "memory": f"lesson {i}", "created_at": created,
            "metadata": {"provenance": provenance, "state": state, "topic": "t",
                         "project": "p", "use_count": i, "last_used": ""}}


def test_overview_counts_every_agent_entry_past_1000():
    fake = FakeMem0([_entry(i) for i in range(2500)] + [_entry(9999, provenance="manual")])
    assert qe._count_agent_experiences(fake) == 2500
