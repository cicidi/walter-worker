"""Read just the displayed Codex thread. Never send transcript data anywhere."""
from datetime import datetime
from pathlib import Path
import json
import os
import re
import time

# Standard USD per million tokens, in tenths of a dollar, 2027-01-01.
# https://developers.openai.com/api/docs/pricing
# (ordinary input, cache reads, output), per request including cached input.
RATES = {"gpt-6.2-sol": ((20, 1, 100), (40, 2, 150)),
         "gpt-6.3-astra": ((80, 4, 400), (160, 8, 600))}


class Meter:
    def __init__(self, sid):
        self.sid = sid
        self.root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        self.path = self.identity = self.start = None
        self.offset = self.amount = self.inputs = self.outputs = self.cached = 0
        self.pending = bytearray()
        self.partial = self.catching_up = False
        self.turns = set()
        self.responses = set()
        self.priced = 0
        self.models = {}
        self.model = self.effort = None
        self.context = {}
        self.latest = {}
        self.name = ""
        self.index_version = None

    def refresh(self):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", self.sid):
            return
        try:
            if not self.path or not self.path.exists():
                self.path = next((self.root / "sessions").glob(
                    f"*/*/*/rollout-*-{self.sid}.jsonl"), None)
            if not self.path:
                return
            with self.path.open("rb") as stream:
                stat = os.fstat(stream.fileno())
                key = stat.st_dev, stat.st_ino
                if self.identity and (self.identity != key or stat.st_size < self.offset):
                    path = self.path
                    self.__init__(self.sid)
                    self.path = path
                self.identity = key
                stream.seek(self.offset)
                end = min(stat.st_size, self.offset + 16 * 1024 * 1024)
                while self.offset < end:
                    line = stream.readline(end - self.offset)
                    if not line:
                        break
                    self.offset += len(line)
                    if self.pending or not line.endswith(b"\n"):
                        self.pending.extend(line)
                        if not line.endswith(b"\n"):
                            break
                        line, self.pending = self.pending, bytearray()
                    try:
                        record = json.loads(line)
                        self.consume(record["type"], record["payload"])
                    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                        self.partial = True
                self.catching_up = self.offset < stat.st_size or bool(self.pending)
        except OSError:
            self.partial = True

    def consume(self, kind, p):
        if not isinstance(p, dict) or p.get("thread_id", self.sid) != self.sid:
            return
        turn = p.get("turn_id")
        if kind == "session_meta" and p.get("id") == self.sid and p.get("timestamp"):
            self.start = datetime.fromisoformat(p["timestamp"].replace("Z", "+00:00")).astimezone()
        elif kind == "event_msg" and p.get("type") == "task_started" and turn:
            self.turns.add(turn)
        elif kind == "turn_context":
            self.model, self.effort = p.get("model"), p.get("effort")
            if turn:
                self.models[turn] = self.model
        elif kind == "event_msg" and p.get("type") == "token_count":
            info = p.get("info") or {}
            window = info.get("model_context_window")
            used = (info.get("last_token_usage") or {}).get("input_tokens")
            if type(window) is int and window > 0 and type(used) is int and used >= 0:
                self.context = {"used_tokens": used, "context_window_size": window}
        elif kind == "token_usage_record" and p.get("thread_id") == self.sid:
            rid = p.get("response_id")
            if not rid:
                self.partial = True
                return
            if rid in self.responses:
                return
            usage = p.get("usage")
            if not isinstance(usage, dict):
                self.partial = True
                return
            i, c, o = (usage.get(k) for k in ("input_tokens", "cached_input_tokens", "output_tokens"))
            if not all(type(n) is int and n >= 0 for n in (i, c, o)) or c > i:
                self.partial = True
                return
            self.responses.add(rid)
            totals = p.get("thread_token_usage")
            self.latest = totals if isinstance(totals, dict) else {}
            self.inputs += i
            self.cached += c
            self.outputs += o
            rates = RATES.get(p.get("model") or self.models.get(turn))
            if not rates or usage.get("cache_write_input_tokens"):
                # Cache retention isn't carried by the record.
                self.partial = True
                return
            a, b, d = rates[i > 272000]
            self.amount += (i - c) * a + c * b + o * d
            self.priced += 1

    def price(self, cost):
        if type(cost) in (int, float) and 0 <= cost < float("inf"):
            return cost, None
        if not self.priced:
            return None, None
        missing = self.partial or self.catching_up or any(self.latest.get(k, n) != n for k, n in (
            ("input_tokens", self.inputs), ("output_tokens", self.outputs)))
        return self.amount / 10_000_000, "partial" if missing else "standard"

    def enrich(self, data, cost=None):
        self.refresh()
        # A long tool result can push turn_context out of the bounded tail.
        # Never replace a live snapshot or a more recent tail with an older record.
        if not self.catching_up:
            if self.model:
                data.setdefault("model", {"display_name": self.model})
            if self.effort:
                data.setdefault("effort", {"level": self.effort})
            if self.context:
                percent = self.context["used_tokens"] * 100 // self.context["context_window_size"]
                data.setdefault("context_percent", min(100, percent))
        if self.start:
            data["start"] = self.start.strftime("%H:%M")
            data["cost"] = {"total_duration_ms": max(0, time.time() - self.start.timestamp()) * 1000}
        if self.turns:
            data["turn_count"] = len(self.turns)
        if self.sid and not data.get("session_name"):
            data["session_name"] = self.title() or "-"
        price, data["estimate"] = self.price(cost)
        return price

    def title(self):
        try:
            index = self.root / "session_index.jsonl"
            version = index.stat().st_mtime_ns
            if version == self.index_version:
                return self.name
            with index.open() as stream:
                for line in stream:
                    if self.sid in line:
                        record = json.loads(line)
                        if record.get("id") == self.sid:
                            self.name = record.get("thread_name") or ""
            self.index_version = version
        except (ValueError, OSError, AttributeError):
            pass
        return self.name
