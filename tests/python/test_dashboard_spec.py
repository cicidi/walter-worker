"""The design names every endpoint the dashboard has, and none that it lacks (analytics-dashboard DSGN-C)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from coworker.dashboard.app import app

DESIGN = Path(__file__).resolve().parents[2] / "docs/features/walter-worker/features/analytics-dashboard/design"
PLANNED: set[str] = set()  # endpoints the design describes and the code does not have yet


def plain(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path.split("?")[0])


def test_the_design_and_the_code_name_the_same_endpoints():
    if not DESIGN.is_dir():
        pytest.skip("the specs are not in this checkout")
    text = "".join(p.read_text(encoding="utf-8") for p in sorted(DESIGN.glob("*.md")))
    named = {plain(p) for p in re.findall(r"`(?:GET |POST )?(/api/[^`\s]*[^`\s/])`", text)}
    there = {plain(r.path) for r in app.routes if r.path.startswith("/api/")}
    assert sorted(there - named) == [], "in the code, not in the design"
    assert sorted(named - there - PLANNED) == [], "in the design, not in the code"
    assert not PLANNED & there, "built since: take it off PLANNED"
