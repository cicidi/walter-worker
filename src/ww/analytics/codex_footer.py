"""A Codex statusline provider using newline-delimited MCP over stdio."""

import json
import os
import re
import sys
import subprocess
from pathlib import Path

from .codex_meter import Meter
from . import draw_status as draw


URI = "ui://walter-worker/statusline"
TOOL = {
    "name": "statusline",
    "title": "Walter Worker",
    "description": "Show Walter Worker project, branch, and PR status in the Codex footer.",
    "inputSchema": {"type": "object", "properties": {}},
    "_meta": {
        "openai/ui": {"entrypoints": [{"type": "statusline", "resourceUri": URI}]}
    },
}


_STYLE = re.compile(r"\x1b\[([0-9;]*)m")


def xterm_color(index):
    """Convert the renderer's xterm palette to Codex UI colors."""
    if 16 <= index <= 231:
        steps = (0, 95, 135, 175, 215, 255)
        value = index - 16
        rgb = steps[value // 36], steps[value // 6 % 6], steps[value % 6]
    elif 232 <= index <= 255:
        rgb = (8 + (index - 232) * 10,) * 3
    else:
        return "primary"
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def styled_line(line):
    children = []
    start = 0
    props = {}
    for match in _STYLE.finditer(line):
        if match.start() > start:
            part = line[start:match.start()]
            children.append({"type": "text", "props": props, "children": [part]} if props else part)
        codes = match[1].split(";")
        if codes in (["0"], [""]):
            props = {}
        elif codes[-3:-1] == ["38", "5"] and codes[-1].isdigit():
            props = {"color": xterm_color(int(codes[-1]))}
            if "1" in codes[:-3]:
                props["weight"] = "bold"
        start = match.end()
    if start < len(line):
        part = line[start:]
        children.append({"type": "text", "props": props, "children": [part]} if props else part)
    return {"type": "text", "props": {"preserveWhitespace": True}, "children": children}


def quota_items(account):
    limits = account.get("rate_limits") or []
    main = next((item for item in limits if item.get("limit_id") == "codex"), None)
    if main is None and len(limits) == 1:
        main = limits[0]
    if not main:
        return []
    labels = {300: "5h", 10080: "Week"}
    result = []
    for key in ("primary_limit", "secondary_limit"):
        window = main.get(key) or {}
        label = labels.get(window.get("window_minutes"))
        used = window.get("used_percent")
        if label and type(used) in (int, float) and 0 <= used <= 1_000_000:
            result.append(f"{label} {max(0, round(100 - used))}% left")
    return result


def snapshot(thread, meter):
    folder = (thread.get("workspace") or {}).get("cwd") or draw.here()
    data = draw.codex_status(folder, meter.sid)
    if (thread.get("workspace") or {}).get("cwd"):
        data["cwd"] = folder
    model = thread.get("model") or {}
    if model.get("display_name"):
        data["model"] = model
    if model.get("reasoning_level"):
        data["effort"] = {"level": model["reasoning_level"]}
    data["session_name"] = thread.get("name")
    usage = thread.get("usage") or {}
    context = usage.get("context") or {}
    used, window = context.get("used_tokens"), context.get("context_window_size")
    pct = context.get("used_percentage")
    if type(used) is int and type(window) is int and used >= 0 and window > 0:
        data["context_percent"] = min(100, used * 100 // window)
    elif type(pct) in (int, float) and 0 <= pct <= 100:
        data["context_percent"] = int(pct)
    price = meter.enrich(data, (usage.get("cost") or {}).get("total_cost_usd"))
    return data, price


def extras(thread, meter):
    usage = thread.get("usage") or {}
    context = usage.get("context") or {}
    total = usage.get("total") or {}
    fields = []
    used, window = context.get("used_tokens"), context.get("context_window_size")
    if type(used) is int and type(window) is int and window > 0:
        fields.append(f"{used:,}/{window:,}")
    if meter.responses:
        fields.append(f"Calls {len(meter.responses)}")
    for label, key, fallback in (("In", "total_input_tokens", meter.inputs),
                                 ("Out", "output_tokens", meter.outputs),
                                 ("Cached", "cache_read_input_tokens", meter.cached)):
        count = total.get(key, fallback if meter.responses else None)
        if type(count) is int:
            fields.append(f"{label} {count:,}")
    credits = (usage.get("cost") or {}).get("total_credits")
    if credits is not None:
        fields.append(f"{credits} credits")
    for key, field in (("agent", "state"), ("permissions", "display_name"),
                       ("approval", "policy"), ("model", "service_tier_display_name")):
        value = (thread.get(key) or {}).get(field)
        if value:
            fields.append(value)
    return [draw.paint(value, "sky") for value in fields]


def full_view(session):
    meter = Meter(session)
    thread = {"id": session}
    data, cost = snapshot(thread, meter)
    while meter.catching_up:
        previous = meter.offset
        cost = meter.enrich(data)
        if meter.offset <= previous:
            break
    lines = [draw.draw(data, Path.home(), cost, None)]
    details = extras({"usage": {"context": meter.context}}, meter)
    if session:
        details.insert(0, draw.item("Full ID", draw.paint(session, "silver"), "blue"))
    lines.extend(draw.fold(details, draw.columns()))
    return "\n".join(lines)


def available_width():
    pane = os.environ.get("TMUX_PANE", "")
    if os.environ.get("TMUX") and re.fullmatch(r"%[0-9]+", pane):
        try:
            width = subprocess.run(["tmux", "display-message", "-p", "-t", pane, "#{pane_width}"],
                                   timeout=0.1, capture_output=True).stdout
            return max(40, int(width) - 6)
        except (ValueError, OSError, subprocess.SubprocessError):
            pass
    return max(40, draw.columns() - 6) if "COLUMNS" in os.environ else 74


def layout(rows, quotas, details, width):
    """Reserve space for identity and cost before filling spare columns in source order."""
    workspace, usage, repo, session = (list(row) for row in rows)
    if draw.seen("  ".join(filter(None, workspace))) > width:
        workspace[2] = workspace[2].replace("unsupported in Codex", "n/a")
    if draw.seen(workspace[0]) > width // 3 and draw.seen("  ".join(filter(None, workspace))) > width:
        path = _STYLE.sub("", workspace[0]).partition(": ")[2]
        short = Path(path).name or path
        limit = max(10, width // 3 - 17)
        short = short[-limit:]
        while draw.seen(short) > limit:
            short = short[1:]
        workspace[0] = draw.item("📁 project path", draw.paint("…" + short, "teal", True), "green")
    if width < 110:
        usage[2] = re.sub("[█░]{20}", lambda m: m[0][::4], usage[2])
    if draw.seen(session[0]) > width // 2:
        name = _STYLE.sub("", session[0]).partition(": ")[2][:width // 2]
        while name and draw.seen(name) > max(6, width // 2 - 19):
            name = name[:-1]
        session[0] = draw.item("🪪 session name", draw.paint(name + "…", "silver"), "blue")

    lines = [[], [], []]

    # Destructure all fields so a new WW field requires an explicit placement.
    path, feature, lead, pane, user, start = workspace
    model, effort, context, cost, turns, elapsed, average = usage
    branch, upstream, github, mode, edits, changes, tree, commit, last = repo
    title, sid, folder, version = session
    order = workspace + usage + repo + session + quotas + details

    def place(field, *preferred):
        if not field:
            return
        for i in preferred:
            if sum(draw.seen(x) + 2 for _, x in lines[i]) + draw.seen(field) <= width:
                lines[i].append((order.index(field), field))
                return

    place(title, 2)
    place(sid, 2)
    for field in (cost, context, model):
        place(field, 1)
    place(feature, 0)
    place(branch, 2, 0)
    for field in quotas:
        place(field, 1, 0, 2)
    for field in (effort, turns, elapsed):
        place(field, 1, 0, 2)
    for field in (path, start, pane, user, lead):
        place(field, 0, 2)
    for field in (github, mode, upstream, changes, last, folder, version, edits, tree, commit):
        place(field, 2, 0, 1)
    for field in (average, *details):
        place(field, 1, 2, 0)
    return ["  ".join(value for _, value in sorted(line)) for line in lines if line]


_meter = None


def render(state):
    global _meter
    thread = state.get("thread") or {}
    sid = thread.get("id") or ""
    if _meter is None or _meter.sid != sid:
        _meter = Meter(sid)
    data, price = snapshot(thread, _meter)
    rows = draw.status_rows(data, Path.home(), price, None)
    quotas = [draw.paint(q, "yellow") for q in quota_items(state.get("account") or {})]
    lines = layout(rows, quotas, extras(thread, _meter), available_width())
    children = [styled_line(line) for line in lines]
    for row in children:
        row["props"]["maxLines"] = 1
    return {"type": "col", "props": {"gap": 0}, "children": children}


def respond(method, params):
    if method == "initialize":
        return {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": "walter-worker-statusline", "version": "1.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "tools/call":
        if params.get("name") != TOOL["name"]:
            raise ValueError("Unknown tool name")
        return {
            "content": [{"type": "text", "text": f"The statusline resource is {URI}."}]
        }
    if method == "resources/list":
        return {
            "resources": [
                {"name": "footer", "uri": URI, "mimeType": "application/json"}
            ]
        }
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError("Unknown resource URI")
        state = params.get("_meta", {}).get("com.openai/codex-statusline-state", {})
        return {
            "contents": [
                {
                    "uri": URI,
                    "mimeType": "application/json",
                    "text": json.dumps(render(state), ensure_ascii=False),
                }
            ]
        }
    raise KeyError(method)


def main():
    for line in sys.stdin.buffer:
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            request = json.loads(line)
            if not isinstance(request, dict) or not isinstance(
                request.get("method"), str
            ):
                reply["error"] = {"code": -32600, "message": "Invalid request"}
            elif "id" not in request:
                continue
            else:
                reply["id"] = request["id"]
                reply["result"] = respond(request["method"], request.get("params", {}))
        except json.JSONDecodeError:
            reply["error"] = {"code": -32700, "message": "Parse error"}
        except KeyError:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        except (TypeError, ValueError, AttributeError, OSError, OverflowError):
            reply["error"] = {"code": -32602, "message": "Invalid parameters"}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
