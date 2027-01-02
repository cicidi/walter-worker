"""The known data of the browser tests, for the dashboard in the terminal."""
import asyncio
import importlib.util
import time
from pathlib import Path

import pytest
from textual.pilot import Pilot, WaitForScreenTimeout

from ww.tui.gone import gone

_spec = importlib.util.spec_from_file_location("browser_board", Path(__file__).parents[1] / "browser" / "conftest.py")
_browser = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_browser)
board = _browser.board
client_parity = _browser.client_parity


@pytest.fixture(autouse=True)
def nobody_waits_for_a_widget_that_is_gone(monkeypatch):
    """Before each pause and key Textual's Pilot waits until every widget has answered. One that is taken away by a job
    that is broken off itself (a page left while it empties itself) never does, and the test ended after 30 seconds."""
    async def answered(pilot, timeout=30.0):
        app, there, end = pilot.app, set(), time.monotonic() + timeout
        asked = [w for w in (app, *app.screen.walk_children(with_self=True)) if w.call_later(lambda w=w: there.add(w))]
        while not all(w in there or gone(w) for w in asked):
            if app._exception_event.is_set():
                return False
            if time.monotonic() > end:
                raise WaitForScreenTimeout(f"no answer from {[w for w in asked if w not in there]}")
            await asyncio.sleep(0.002)
        return True
    monkeypatch.setattr(Pilot, "_wait_for_screen", answered)
