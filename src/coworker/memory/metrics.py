"""The evolution score, spec §7: is the agent actually getting "smarter over time"."""

from __future__ import annotations

from datetime import datetime, timezone


def compute_evolution_score() -> int:
    """The evolution score, from the same place the dashboard gets it.

    Higher = agent is getting smarter over time.

    Spec §7 settles where it comes from: "Collection: logged to analytics.db per
    session ... Exact formulas + dashboard -> impl detail, not spec." So this
    delegates rather than keeping a parallel sum.
    """
    try:
        from coworker.dashboard.queries_evolution import evolution_inputs, evolution_score
    except Exception:
        return 0
    try:
        skills, sessions_with_auto, total_sessions = evolution_inputs()
    except Exception:
        return 0
    return evolution_score(skills, sessions_with_auto, total_sessions)


def get_metrics_report() -> str:
    """Generate a human-readable metrics report."""
    return (
        f"# Evolution Metrics Report\n"
        f"> Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC\n\n"
        f"**Evolution Score:** {compute_evolution_score()}/100\n"
    )
