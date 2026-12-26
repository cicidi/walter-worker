"""Tests for coworker.memory.metrics: the evolution score, and no figure that nothing measures."""

from __future__ import annotations

from coworker.memory.metrics import compute_evolution_score, get_metrics_report


def test_no_data_scores_zero():
    """The score once paid 20 of 100 for the absence of problems, on a machine that never ran a session.

    It comes from analytics.db, which the conftest points at a temp file.
    """
    assert compute_evolution_score() == 0


def test_the_score_is_the_dashboards():
    from coworker.dashboard.queries_evolution import evolution_inputs, evolution_score

    assert compute_evolution_score() == evolution_score(*evolution_inputs())


def test_the_report_holds_the_score_and_no_rate_that_nothing_measures():
    """Seven rates were read from a file that no code wrote, so each said N/A."""
    report = get_metrics_report()
    assert "**Evolution Score:** 0/100" in report
    assert "N/A" not in report and "Rate" not in report and "Trips" not in report
