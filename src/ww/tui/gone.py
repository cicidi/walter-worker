"""What a widget still has to do when it is taken away."""
from __future__ import annotations

from functools import wraps

from textual.app import App


def gone(widget) -> bool:
    """Textual marks a widget with all that is in it first, then takes the inner ones away, and the widget itself last.
    One that is put in after the mark carries none, so those above it are asked too. The program itself is gone while it closes."""
    if isinstance(widget, App):
        return not widget.is_running
    return not widget.is_attached or any(node._pruning for node in widget.ancestors_with_self)


def while_shown(job):
    """For a worker of a widget or of the program: what fails because it was left meanwhile is no failure. Textual would end the program."""
    @wraps(job)
    async def run(self, *args, **kw):
        try:
            return await job(self, *args, **kw)
        except Exception:
            if not gone(self):
                raise
    return run
