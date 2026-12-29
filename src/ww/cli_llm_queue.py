"""`ww llm-queue` — model jobs that wait for Haiku (DSGN-D)."""

from __future__ import annotations

import click


def register_llm_queue(main_group: click.Group) -> None:
    @main_group.group("llm-queue")
    def llm_queue():
        """Model jobs that wait in ~/.ww/llm-queue/ because Haiku failed and cloud_llm is off."""

    @llm_queue.command("retry")
    def retry():
        """Redo each waiting job once; drop one after three failed retries (run by the session hooks).

        Starts no job after five minutes; what is left waits for the next run.
        Ends at the first job the model does not answer. Such a run counts as a failed retry once a day at most.
        """
        from .llm_queue import count
        from .llm_queue import retry as run

        for line in run():
            click.echo(line)
        if left := count():
            click.echo(f"{left} job{'' if left == 1 else 's'} still wait{'s' if left == 1 else ''}.")

