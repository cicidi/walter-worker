"""Stands in place of claude, codex or opencode: writes down how it was started and replies as its plan says.

The plan is <name>.json and the record <name>.log, both beside this file. The replies have the form that Claude Code
2.1.349, Codex 0.180.0 and OpenCode 1.19.5 gave on 2026-12-28.
"""
import base64
import json
import os
import re
import sys
import time
from pathlib import Path

me = Path(sys.argv[0]).absolute()
tool, args = me.name, sys.argv[1:]
plan = json.loads((me.parent / f"{tool}.json").read_text())


def say(event):
    # Half a pair of characters can only be said with its number.
    print(json.dumps(event, ensure_ascii="\\ud8" in json.dumps(event)), flush=True)


def note(text=b"", **more):
    files = [a.split("=", 1)[1].strip('"') for a in args if a.startswith("model_catalog_json=")]
    line = {"args": args, "env": dict(os.environ), "cwd": os.getcwd(), "in_cwd": os.listdir(), "pid": os.getpid(),
            "time": time.time(), "text": base64.b64encode(text).decode(), "files": [Path(f).read_text() for f in files], **more}
    with open(me.parent / f"{tool}.log", "a") as log:
        log.write(json.dumps(line) + "\n")


def end(words="", code=0, where=sys.stdout):
    if words:
        print(words, file=where)
    sys.exit(code)


asking = {"claude": "-p", "codex": "exec", "opencode": "run"}[tool] in args[:1]
text = sys.stdin.buffer.read() if asking else b""
note(text, asking=bool(text))
if not text:
    exec(plan.get("check_do", ""))
if plan.get("hang") and not text and plan["hang"] in " ".join(args):
    exec(plan.get("hang_do", ""))
    time.sleep(600)
if plan.get("mute") and not text:
    end(plan["mute"], 9, sys.stderr)

if args[:1] == ["--version"]:
    end({"claude": f"{plan['version']} (Claude Code)", "codex": f"codex-cli {plan['version']}"}.get(tool, plan["version"]))
if args[:1] == ["--help"]:
    end(f"  --effort <level>                      Effort level for the current session\n{'':40}({plan['levels']})\n  --environment <id>  x")
if args[:2] == ["auth", "status"]:
    end(json.dumps({"loggedIn": plan["login"], "authMethod": "claude.ai"}, indent=2), 0 if plan["login"] else 1)
if args[:2] == ["login", "status"]:
    end("Logged in using ChatGPT" if plan["login"] else "Not logged in", 0 if plan["login"] else 1, sys.stderr)
if args[:2] == ["plugin", "list"]:
    end(json.dumps({"installed": [{"pluginId": "walter-worker@walter-worker", "installed": True, "enabled": plan["plugin"]}]
                    if "plugin" in plan else [], "available": []}, indent=2))
if args[:2] == ["execpolicy", "check"]:
    if plan.get("refuses_rules"):
        end(f"Error: failed to parse policy at {args[3]}", 1, sys.stderr)
    begins = json.loads(re.search(r"pattern = (\[.*?\])", Path(args[3]).read_text())[1])
    asked = args[args.index("--") + 1:]
    allowed = asked[:len(begins)] == begins or "allows" in plan and plan["allows"] in " ".join(asked)
    end(json.dumps({"matchedRules": [], **({"decision": "allow"} if allowed else {})}))
if args[:2] == ["debug", "models"]:
    end(json.dumps({"models": [{"slug": name, "supported_reasoning_levels": [{"effort": x, "description": ""} for x in levels],
                                "shell_type": "unified_exec", "base_instructions": "long", "experimental_supported_tools": ["clock"]}
                               for name, levels in plan["models"].items()]}))
if args[:1] == ["models"]:
    if "--refresh" in args:
        print("Models cache refreshed", file=sys.stderr)  # and then the list, as OpenCode 1.19.5 does
    wanted = [a for a in args[1:] if not a.startswith("-")]
    have = [m for m in plan["models"] if m.split("/")[0] in plan["login"] and (not wanted or m.split("/")[0] == wanted[0])]
    if wanted and not have:
        end(f"\x1b[91m\x1b[1mError: \x1b[0mProvider not found: {wanted[0]}", 1, sys.stderr)
    for m in have:
        print(m)
        if "--verbose" in args:
            print(json.dumps({"id": m.split("/", 1)[1], "providerID": m.split("/")[0], "name": m, "status": "active",
                              "variants": {x: {"reasoningEffort": x} for x in plan["models"][m]}}, indent=2))
    end()
if tool == "codex" and plan.get("unknown"):
    end(plan["unknown"], 1, sys.stderr)
if tool == "codex" and not text:
    end("No prompt provided via stdin.", 1, sys.stderr)

flag = {"claude": "--model"}.get(tool, "-m")
model = args[args.index(flag) + 1]
reply = {**plan["reply"], **plan.get("replies", {}).get(model, {})}
exec(reply.get("do", ""))  # what the case wants done before the answer
if reply.get("stderr"):
    print(reply["stderr"], file=sys.stderr)
pieces, named, tokens = reply.get("pieces", ["OK"]), reply.get("model"), reply.get("tokens", [11, 0, 7, 0])
read, cached, wrote, thought = tokens or [None] * 4
broken = reply.get("over")

if tool == "claude":
    say({"type": "system", "subtype": "init", "model": model, "tools": []})
    if broken:
        say({"type": "system", "subtype": "api_retry", "attempt": 1, "error": broken})
    for n, piece in enumerate(pieces):
        content = [{"type": "thinking", "thinking": f"THINKING{n}"}, {"type": "text", "text": piece}]
        by = reply["models"][n] if "models" in reply else named
        say({"type": "assistant", "message": {"role": "assistant", "model": by, "content": content, "stop_reason": None}})
        say({"type": "system", "subtype": "status", "status": f"NOTE{n}"})
        exec(reply.get("between", ""))
    usage = {"input_tokens": read, "cache_creation_input_tokens": 0, "cache_read_input_tokens": cached,
             "output_tokens": wrote and wrote + thought, "output_tokens_details": {"thinking_tokens": thought}} if tokens else None
    if reply.get("error"):
        say({"type": "result", "subtype": "success", "is_error": True, "api_error_status": 401, "result": reply["error"], "stop_reason": "stop_sequence"})
    elif reply.get("end", True):
        say({"type": "result", "subtype": "success", "is_error": False, "result": "".join(pieces),
             "stop_reason": "max_tokens" if reply.get("cut") else "end_turn", "usage": usage})
elif tool == "codex":
    say({"type": "thread.started", "thread_id": "t"})
    say({"type": "turn.started"})
    if broken:
        say({"type": "error", "message": f"Reconnecting... 1/5 ({broken})"})
    for n, piece in enumerate(pieces):
        say({"type": "item.completed", "item": {"id": f"r{n}", "type": "reasoning", "text": f"THINKING{n}"}})
        say({"type": "item.completed", "item": {"id": f"n{n}", "type": "todo_list", "items": [f"NOTE{n}"]}})
        say({"type": "item.completed", "item": {"id": f"m{n}", "type": "agent_message", "text": piece}})
        exec(reply.get("between", ""))
    if reply.get("rerouted"):
        say({"type": "error", "message": f"model rerouted: {model} -> {reply['rerouted']} (capacity)"})
    if reply.get("cut"):
        reply["error"] = "Incomplete response returned, reason: max_output_tokens"
    if reply.get("error"):
        say({"type": "error", "message": reply["error"]})
        say({"type": "turn.failed", "error": {"message": reply["error"]}})
    elif reply.get("end", True):
        say({"type": "turn.completed", "usage": {"input_tokens": read + cached, "cached_input_tokens": cached,
             "output_tokens": wrote + thought, "reasoning_output_tokens": thought} if tokens else None, **({"model": named} if named else {})})
else:
    say({"type": "step_start", "part": {"type": "step-start"}})
    if broken:
        say({"type": "error", "error": {"name": "APIError", "data": {"message": broken, "isRetryable": True}}})
    for n, piece in enumerate(pieces):
        say({"type": "reasoning", "part": {"type": "reasoning", "text": f"THINKING{n}"}})
        say({"type": "tool_use", "part": {"type": "tool", "tool": f"NOTE{n}"}})
        say({"type": "text", "part": {"type": "text", "text": piece, **({"modelID": named} if named else {})}})
        exec(reply.get("between", ""))
    if reply.get("error"):
        say({"type": "error", "error": {"name": "APIError", "data": {"message": reply["error"], "statusCode": 401}}})
    elif reply.get("end", True):
        part = {"type": "step-finish", "reason": "length" if reply.get("cut") else "stop"}
        if tokens:
            part["tokens"] = {"total": 0, "input": read, "output": wrote, "reasoning": thought, "cache": {"write": 0, "read": cached}}
        say({"type": "step_finish", "part": part})
sys.exit(reply.get("code", 0))
