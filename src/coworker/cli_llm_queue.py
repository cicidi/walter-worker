"""`coworker llm-queue` — model jobs that wait for Haiku (DSGN-D)."""

from __future__ import annotations

import click


def register_llm_queue(main_group: click.Group) -> None:
    @main_group.group("llm-queue")
    def llm_queue():
        """Model jobs that wait in ~/.coworker/llm-queue/ because Haiku failed and cloud_llm is off."""

    @llm_queue.command("retry")
    def retry():
        """Redo each waiting job once; drop one after three failed retries (run by the session hooks)."""
        from .llm_queue import retry as run

        for line in run():
            click.echo(line)

