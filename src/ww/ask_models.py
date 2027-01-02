"""`ww models`: which models there are, and which of them this machine can ask (walter-worker-swarm PRD-AS, PRD-AU)."""
from __future__ import annotations

import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import seats
from .ask_check import Checker, list_for, list_problem
from .ask_run import Programs
from .ask_tool import Tool, reason
from .model_list import Models
from .seats import PROVIDERS, Seat
from .settings import Refused

HEAD = ("MODEL", "TOOL", "PRICE IN/OUT", "LEVELS", "RELEASED", "READY")


class Look:
    """One `ww models`. Afterwards `data` is what --json prints; `remarks` are about the settings, the list and the tools."""

    def __init__(self, every: bool, only: str | None, now_please: bool) -> None:
        self.every, self.names = every, [only] if only else list(PROVIDERS)
        self.remarks: list[str] = []
        self.unknown = ""  # why nothing can be said about what is ready
        self.programs = Programs()
        self.configured = self._setting(lambda: list(seats.configured().values()), None)
        self.off = self._setting(lambda: seats.usable("ask.off"), [], unknown=True)
        self.provider = self._setting(lambda: seats.usable("llm.provider"), "", unknown=True)
        # Whether a tool may be asked at all: not when a switch that keeps texts from it may have been missed.
        self.start = bool(self.provider) and not seats.file_problem()
        self.now_please = now_please
        self.told: list[str] = []  # why a tool shows no model

    def _setting(self, read, other, unknown: bool = False):
        """A setting; when it cannot be used, `other` and a remark, for the list is shown all the same (PRD-AM)."""
        try:
            return read()
        except Refused as exc:
            if str(exc) not in self.remarks:
                self.remarks.append(str(exc))
            if unknown:
                self.unknown = self.unknown or str(exc)
            return other

    def look(self) -> None:
        models = list_for(self.configured, self.now_please)
        self.remarks += list_problem(models)
        with tempfile.TemporaryDirectory(prefix="ww-ask-", ignore_cleanup_errors=True) as scratch:
            self.checker = Checker(self.off, self.provider, models, self.programs, Path(scratch))
            self.remarks += self.checker.no_model
            with ThreadPoolExecutor(len(self.names)) as pool:
                found = self.programs.results(pool, [pool.submit(self._of_tool, name) for name in PROVIDERS if name in self.names])
        rows = [row for of_tool in found for row in of_tool]
        listed = {(p, m) for p, held in models.rows.items() for m, row in held.items() if not row["gone"]}
        shown = {(row["provider"], row["model"]) for row in rows}
        self.data = {"fetched": _time(models.fetched), "problem": reason(models.problem), "compared": _time(models.compared),
                     **self._changes(models), "seats": self._seats(models), "not_shown": len(listed - shown), "models": rows}

    # ── the models of one tool ──────────────────────────────────────────────

    def _of_tool(self, name: str) -> list[dict]:
        tool, models = self.checker.tools[name], self.checker.models
        why, known = self._ask(tool)
        if name == "opencode":
            providers = list(models.rows) if self.every else []
            providers += [p for p in known if p not in providers]
            if not known:
                self.told.append(f"No model of OpenCode is shown: {why or 'no provider has a login; `opencode auth login` makes one'}")
        else:
            providers = [PROVIDERS[name]]
        used = {seat.full for seat in self.configured or [] if seat.tool == name}
        found = []
        for provider in providers:
            held, own = models.rows.get(provider, {}), known.get(provider, {})
            for model in dict.fromkeys([*held, *own]):
                row, seat = held.get(model), Seat("", name, provider, model)
                if row and row["gone"] and model not in own:
                    continue
                hidden = row and (row["going_away"] and seat.full not in used or name == "codex" and not row["levels"] and model not in own)
                if self.every or not hidden:
                    found.append(self._row(tool, seat, row, own.get(model), why))
        return sorted(sorted(found, key=lambda r: r["model"]), key=lambda r: r["released"] or "", reverse=True)

    def _ask(self, tool: Tool) -> tuple[str, dict[str, dict[str, list[str]]]]:
        """Why nothing of the tool is ready, or ""; and the models that it knows itself, by provider."""
        if not self.start:
            return self.unknown, {}
        provider = PROVIDERS[tool.name]
        known: dict[str, dict[str, list[str]]] = {}
        why = []

        def own_models() -> None:
            known.update(tool.all_offers() if not provider else {provider: tool.offers(provider) or {}})

        def ready() -> None:
            if not why and known.get(provider):
                tool.ready(Seat("", tool.name, provider, next(iter(known[provider]))))

        try:
            # A provider that is switched off as a whole needs no question to its tool.
            self.checker.usable(tool, Seat("", tool.name, provider, ""))
        except Refused as exc:
            return reason(str(exc)), known
        # Without a login the models that the tool knows are shown all the same, so each step is tried.
        for step in ([lambda: tool.login(provider), own_models, ready] if provider else [own_models]):
            try:
                step()
            except Refused as exc:
                why.append(reason(str(exc)))
        return (why or [""])[0], known

    def _row(self, tool: Tool, seat: Seat, row: dict | None, own: list[str] | None, why: str) -> dict:
        levels = own if own is not None else (row or {}).get("levels", [])
        if self.unknown:
            ready, why = None, self.unknown
        else:
            if not why or seats.switched_off(seat, self.off):
                why = ""
                try:
                    self.checker.usable(tool, seat)
                    levels = self.checker.levels(tool, seat)
                except Refused as exc:
                    why = reason(str(exc))
            ready = not why
        facts = row or {}
        return {"tool": seat.tool, "provider": seat.provider, "model": seat.model, "price_in": facts.get("price_in"), "price_out": facts.get("price_out"),
                "levels": levels, "released": facts.get("released"), "going_away": bool(facts.get("going_away")), "ready": ready, "why": why}

    # ── what changed ────────────────────────────────────────────────────────

    def _changes(self, models: Models) -> dict:
        """The new and the gone models of the providers that the user can have, and how many others there are."""
        mine = {"anthropic", "openai", *self.checker.tools["opencode"].logged_in}
        shown = {key: [n for n in getattr(models, key) if self.every or n.partition("/")[0] in mine] for key in ("new", "gone")}
        return {**shown, "changes_not_shown": sum(len(getattr(models, key)) - len(shown[key]) for key in shown)}

    def _seats(self, models: Models) -> list[dict]:
        self.sentences = [f"{seat.name}: {self.checker.about_state(seat)}" for seat in self.configured or [] if models.state(seat)]
        return [{"seat": seat.name, "model": seat.full, "state": models.state(seat),
                 "newest": f"{seat.provider}/{newest}" if (newest := models.newest(seat)) else None}
                for seat in self.configured or [] if models.state(seat)]

    # ── the table ───────────────────────────────────────────────────────────

    def lines(self) -> list[str]:
        data = self.data
        rows = [HEAD, *map(_cells, data["models"])] if data["models"] else []
        wide = [max(len(row[n]) for row in rows) for n in range(len(HEAD) - 1)] if rows else []
        said = ["  ".join([*(cell.ljust(width) for cell, width in zip(row, wide)), row[-1]]) for row in rows]
        said += ["", *self.told, *self.sentences]
        day = (data["compared"] or "")[:10]
        said += [f"{word} since {day}: {', '.join(data[key])}" for key, word in (("new", "New"), ("gone", "Gone")) if data[key]]
        if data["changes_not_shown"]:
            said.append(f"{data['changes_not_shown']} other changes; `ww models --all` names them")
        return [*said, f"{data['not_shown']} models of the list are not shown" + ("" if self.every else "; `ww models --all` shows every model")]


def _time(at: float | None) -> str | None:
    return None if at is None else datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def price(row: dict) -> str:
    """What a million tokens cost, read and written."""
    prices = [row["price_in"], row["price_out"]]
    return "plan or free" if prices == [0, 0] else "unknown" if prices == [None, None] else " / ".join("?" if p is None else f"${p:g}" for p in prices)


def _cells(row: dict) -> tuple[str, ...]:
    ready = {True: "yes", False: row["why"], None: f"unknown: {row['why']}"}[row["ready"]]
    return row["model"], f"{row['tool']} ({row['provider']})", price(row), ", ".join(row["levels"]) or "-", row["released"] or "unknown", ready
