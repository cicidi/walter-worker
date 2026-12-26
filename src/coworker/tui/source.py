"""Where the terminal pages get their data: the functions behind the web pages' addresses, called in this process.

No server has to run, and a figure cannot differ from the web page's, because
it comes from the same function. Every text is cleaned on its way: a prompt or
a file name can hold the characters that steer a terminal.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import HTTPException

from ..dashboard import app as web
from ..dashboard import queries_v2
from .fmt import harmless

class Refused(Exception):
    """The dashboard said no, with its reason."""


def clean(value):
    if isinstance(value, str):
        return harmless(value.replace("\r\n", "\n").replace("\t", "    "))
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


@dataclass
class Source:
    """The global filters, and one method to ask with."""
    filters: dict = field(default_factory=lambda: {"ide": "", "model": "", "project": "", "days": 0, "mine": False})

    answers: list | None = None  # given a list, it keeps what was answered, to tell whether a page has changed

    def scope(self, **over) -> queries_v2.Filters:
        return web._filters(**{**self.filters, **over})

    def ask(self, name: str, *args, **kw):
        """Calls web.api_<name>. A refusal of the server becomes a sentence."""
        try:
            answer = clean(getattr(web, "api_" + name)(*args, **kw))
        except HTTPException as e:
            raise Refused(clean(str(e.detail))) from None
        if self.answers is not None:
            self.answers.append(answer)
        return answer

    def words(self) -> str:
        f = self.filters
        parts = [p for p in (f["ide"], f["model"], f["project"] and "project " + f["project"]) if p]
        return ", ".join([*parts, f"last {f['days']} days" if f["days"] else "all time", *(["only your own sessions"] if f["mine"] else [])])
