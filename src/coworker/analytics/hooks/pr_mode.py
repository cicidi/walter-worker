"""The PR mode: whether Claude stops for the user before it opens or merges a pull request.

ask: the call waits for the user's yes, in every permission mode, also in auto mode.
auto: the call goes on.

A mode is set for one session or for one repo and all its worktrees. The session wins
over the repo. With neither, it is ask in a project of the coworker catalog, and nothing
is checked elsewhere (install-and-uninstall DSGN-L). A call whose repo cannot be told asks.

    pr_mode.py gate           PreToolUse payload on stdin: the JSON that asks, or nothing
    pr_mode.py prompt         UserPromptSubmit payload on stdin: carries out /pr-mode
    pr_mode.py show SID DIR   "ask repo", for a status line; nothing where nothing is checked

Only the user switches the mode: there is no coworker command for it, and a tool call that
would change it asks too. A shell script is read before it runs. This stops a mistake, not
a call that is hidden, such as one made by a Python program.

Only the standard library, like every hook.
"""
import json
import os
import re
import sys
import tempfile

if __package__:
    from . import feature_gate
else:
    import feature_gate

MODES = ("ask", "auto")
USAGE = "/pr-mode [ask | auto | reset] [--repo]. With no word it switches to the other mode."
PROMPT = re.compile(r"/(?:walter-worker:)?pr-mode((?:[ \t]+[^\s]+)*)\s*")
SHELLS = ("sh", "bash", "zsh", "dash")
# Programs that run the command they are given as arguments, and those that take it as one text.
WRAPPERS = ("sudo", "doas", "env", "command", "nohup", "exec", "time", "timeout", "xargs", "nice", "ionice", "stdbuf",
            "setsid", "unbuffer", "caffeinate", "coproc", "find", "fd", "watch", "parallel", "script", "su", "ssh", "flock")
TEXT_WRAPPERS = ("watch", "parallel", "script", "su", "ssh", "flock")
KEYWORDS = ("then", "do", "else", "elif", "if", "while", "until", "!", "{", "time")
# What follows these words is no argument: the target of a redirection, the text of a here-document or here-string.
ASIDE = (">", "<<<")
# The options of `gh pr create`, `gh pr merge` and `gh api` that take a value: what follows is no option.
VALUES = {"pr": ("aBbFHlmprTtAR", ("assignee", "base", "body", "body-file", "head", "label", "milestone", "project", "recover",
                                   "reviewer", "template", "title", "author-email", "match-head-commit", "subject", "repo")),
          "api": ("fFHXqtpR", ("field", "raw-field", "header", "method", "jq", "template", "preview", "input", "cache",
                               "hostname", "repo"))}
RUNNERS = ("Bash", "Monitor")
EDITORS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# The tools that open or merge a pull request on an MCP server for GitHub.
MCP = re.compile(r"mcp__.*(?:create_pull_request|merge_pull_request|enable_pull_request_auto_?merge)", re.I)
# What a shell command that changes the mode holds: its files, this script, or the command typed into a terminal.
SWITCHES = re.compile(r"\bpr-mode\.json\b|sessions/[^/\s]+/pr-mode\b|pr_mode(?:\.py)?[\"']?\s+prompt|"
                      r"send-keys.*/(?:walter-worker:)?pr-mode\b", re.S)
# Programs that change no file but the one their output is sent to, and git and gh, whose texts may name the files.
READERS = ("cat", "grep", "egrep", "rg", "ls", "stat", "head", "tail", "wc", "jq", "less", "file", "test", "[", "[[", "diff",
           "echo", "printf", "cd", "git", "gh")
LATER = re.compile(r"\s*/(?:walter-worker:)?pr-mode\b")  # a prompt that a tool sends as if the user typed it


# ── the mode ────────────────────────────────────────────────────────────────


def session_file(session):
    if not re.fullmatch(r"[\w-]{1,100}", session or ""):
        return ""
    return os.path.join(feature_gate.HOME, ".coworker", "analytics", "sessions", session, "pr-mode")


def repo_file():
    return os.path.join(feature_gate.HOME, ".coworker", "pr-mode.json")


def repo_modes():
    try:
        with open(repo_file(), encoding="utf-8") as f:
            found = json.load(f)
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def session_mode(session):
    try:
        with open(session_file(session), encoding="utf-8") as f:
            said = f.read().strip()
    except OSError:
        return ""
    return said if said in MODES else ""


def repo_at(folder):
    """The original checkout of the repo that holds `folder`, or ""."""
    root = feature_gate.checkout_of(os.path.realpath(folder))
    return os.path.realpath(feature_gate.repo_of(root)) if root else ""


def mode_at(session, folder):
    """(mode, where it comes from); None where nothing is checked."""
    mine = session_mode(session)
    if mine:
        return mine, "session"
    repo = repo_at(folder)
    said = repo_modes().get(repo) if repo else None
    if said in MODES:
        return said, "repo"
    return ("ask", "default") if not repo or feature_gate.catalogued(folder) else None


def save(path, text):
    """Write and rename, so a hook never reads half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, mid = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".pr-mode-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(mid, path)


# ── /pr-mode ────────────────────────────────────────────────────────────────


def switch(words, session, folder):
    """Carry out what the user typed after /pr-mode; what to tell them."""
    whole = "--repo" in words
    words = [w for w in words if w != "--repo"]
    if len(words) > 1 or (words and words[0] not in (*MODES, "reset")):
        return "Nothing changed. " + USAGE
    repo, path = repo_at(folder), session_file(session)
    if whole and not repo:
        return f"Nothing changed: {folder} is not in a git checkout, so there is no repo to set."
    if not whole and not path:
        return "Nothing changed: Claude Code did not say which session this is."
    if whole:
        modes = repo_modes()
        now = modes.get(repo) or (mode_at("", folder) or ("auto",))[0]
    else:
        now = (mode_at(session, folder) or ("auto",))[0]
    new = words[0] if words else "auto" if now == "ask" else "ask"
    if whole:
        modes.pop(repo, None)
        if new != "reset":
            modes[repo] = new
        save(repo_file(), json.dumps(modes, indent=2, sort_keys=True) + "\n")
    elif new != "reset":
        save(path, new + "\n")
    elif os.path.exists(path):
        os.remove(path)
    found = mode_at(session, folder)
    if not found:
        return "PR mode: not checked in this repo."
    does = "Claude stops for your yes before it opens or merges a pull request." if found[0] == "ask" else \
        "Claude opens and merges pull requests without stopping."
    note = " The repo's setting is saved, but this session has its own; /pr-mode reset drops it." \
        if whole and found[1] == "session" else ""
    return f"PR mode: {found[0]} ({found[1]}). {does}{note}"


# ── reading a shell command ─────────────────────────────────────────────────


class Reader:
    """The simple commands of a shell text, each a list of words, with those inside $( ) and ` `.
    Quoted text stays one word, so a message that mentions a command is not one. A redirection
    leaves the word > before its target; a here-document or here-string is one word after <<<."""

    def __init__(self, text):
        self.text, self.at, self.commands = text, 0, []

    def read(self, closer=""):
        text, words, word, line = self.text, [], None, len(self.commands)
        waiting = []  # here-documents whose text begins on the next line

        def end_word():
            nonlocal word
            if word is not None:
                words.append(word)
            word = None

        def end_command():
            nonlocal words
            end_word()
            if words:
                self.commands.append(words)
            words = []

        while self.at < len(text):
            c = text[self.at]
            if c == closer:
                self.at += 1
                break
            if c == "\\":
                if text[self.at + 1:self.at + 2] != "\n":
                    word = (word or "") + text[self.at + 1:self.at + 2]
                self.at += 2
            elif c == "'":
                end = text.find("'", self.at + 1)
                end = len(text) if end < 0 else end
                word = (word or "") + text[self.at + 1:end]
                self.at = end + 1
            elif c == '"':
                self.at += 1
                word = (word or "") + self.quoted()
            elif text.startswith("$(", self.at) or (c == "`" and closer != "`"):
                self.at += 2 if c == "$" else 1
                self.read(")" if c == "$" else "`")
                word = (word or "") + "$"
            elif c == "#" and word is None:
                end = text.find("\n", self.at)
                self.at = len(text) if end < 0 else end
            elif text.startswith("<<<", self.at):
                end_word()
                words.append("<<<")
                self.at += 3
            elif text.startswith("<<", self.at):
                end_word()
                found = re.compile(r"<<-?[ \t]*(?:'([^']*)'|\"([^\"]*)\"|\\?([^\s;&|()<>]+))").match(text, self.at)
                if found:
                    waiting.append(found[1] or found[2] or found[3] or "")
                self.at = found.end() if found else self.at + 2
            elif c == "\n":
                end_command()
                self.at += 1
                for mark in waiting:
                    self.document(mark, self.commands[line:])
                waiting, line = [], len(self.commands)
            elif c in ";&|()":
                end_command()
                self.at += 1
            elif c == ">":
                end_word()
                words.append(">")
                self.at = re.compile(r">+[|&]?").match(text, self.at).end()
            elif c == "<" or c.isspace():
                end_word()
                self.at += 1
            else:
                word = (word or "") + c
                self.at += 1
        end_command()
        return self.commands

    def quoted(self):
        """The text up to the closing double quote; commands inside it are read."""
        text, said = self.text, ""
        while self.at < len(text) and text[self.at] != '"':
            if text[self.at] == "\\":
                said += text[self.at + 1:self.at + 2]
                self.at += 2
            elif text.startswith("$(", self.at) or text[self.at] == "`":
                closer = ")" if text[self.at] == "$" else "`"
                self.at += 2 if closer == ")" else 1
                self.read(closer)
                said += "$"
            else:
                said += text[self.at]
                self.at += 1
        self.at += 1
        return said

    def document(self, mark, commands):
        found = re.compile(rf"^\t*{re.escape(mark)}[ \t]*$", re.M).search(self.text, self.at)
        body = self.text[self.at:found.start() if found else len(self.text)]
        self.at = found.end() if found else len(self.text)
        for words in commands:  # which of them reads it is not told apart
            words += ["<<<", body]


def programs(words):
    """The commands that `words` runs, without what stands before the program: keywords, assignments, sudo, timeout 60."""
    while words and (words[0] in KEYWORDS or re.match(r"\w+\+?=", words[0])):
        words = words[1:]
    found = [words] if words else []
    if words and os.path.basename(words[0]) in WRAPPERS:
        found += [words[i:] for i, word in enumerate(words) if i and os.path.basename(word) in ("gh", "eval", *SHELLS)]
    return found


def options(words):
    """The arguments of gh: those that are no option, and (option, its value or "") for each that is."""
    kind = next((w for w in words if w in VALUES), "pr")
    short, long = VALUES[kind]
    plain, found, i = [], [], 0
    while i < len(words):
        word = words[i]
        i += 1
        if word in ASIDE:
            i += 1
        elif word.startswith("--"):
            name, has, value = word[2:].partition("=")
            if not has and name in long:
                value = words[i] if i < len(words) else ""
                i += 1
            found.append((name, value))
        elif word.startswith("-") and len(word) > 1:
            at = next((n for n, c in enumerate(word) if n and c in short), 0)  # -sb x: s, and b with its value
            found += [(c, "") for c in word[1:at or None]]
            if at:
                value = word[at + 1:].removeprefix("=")
                if not value and i < len(words):
                    value = words[i]
                    i += 1
                found.append((word[at], value))
        else:
            plain.append(word)
    return plain, found


def pull_request(words):
    """Whether `gh <words>` opens or merges a pull request, and the owner/repo it names, or ""."""
    plain, given = options(words)
    names = {name: value for name, value in given}
    if "help" in names or "h" in names:
        return False, ""
    if plain[:1] == ["pr"] and plain[1:2] and plain[1] in ("create", "new", "merge"):
        link = next((m for w in plain[2:] if (m := re.match(r"https://[^/]+/([^/]+/[^/]+)/pull/", w))), None)
        return True, link[1] if link else names.get("R") or names.get("repo") or ""
    if plain[:1] != ["api"]:
        return False, ""
    if "graphql" in plain:
        return bool(re.search(r"\b(?:create|merge)PullRequest\b|\benablePullRequestAutoMerge\b", " ".join(words))), ""
    path = next((m for w in plain[1:] if (m := re.search(r"repos/([^/]+/[^/]+)/pulls(/\d+/merge|/[^/]+/merge)?/?$", w))), None)
    if not path:
        return False, ""
    sends = {"f", "F", "field", "raw-field", "input"} & set(names)
    method = (names.get("X") or names.get("method") or ("POST" if sends else "GET")).upper()
    return method == ("PUT" if path[2] else "POST"), "" if "{" in path[1] or "$" in path[1] else path[1]


def script(words, folder, known, written):
    """The text of the shell script a command runs, or "". `written` holds the files the same text wrote before."""
    if os.path.basename(words[0]) in SHELLS:
        words = [w for w in words[1:] if not w.startswith("-")]
    elif not ("/" in words[0] and (words[0] in written or words[0].endswith(".sh"))):
        return ""
    if not words or words[0] in ASIDE:
        return ""
    if words[0] in written:
        return written[words[0]]
    path = re.sub(r"\$(?:(\w+)|\{(\w+)\})", lambda m: known.get(m[1] or m[2], m[0]), words[0])
    try:
        with open(os.path.join(folder, os.path.expanduser(os.path.expandvars(path))), encoding="utf-8", errors="replace") as f:
            return f.read(200_000)
    except (OSError, ValueError):
        return ""


def calls(text, folder, depth=0):
    """(folder, owner/repo or "") of every pull request the shell text opens or merges."""
    found, spoken = [], []  # spoken: what the command before said, which `| bash` runs
    known, written = {}, {}
    for line in Reader(text).read():
        known.update(m.groups() for m in (re.fullmatch(r"(\w+)=(.*)", w, re.S) for w in line) if m)
        for words in programs(line):
            name, texts = os.path.basename(words[0]), []
            if name in ("cd", "pushd") and len(words) > 1:
                step = os.path.join(folder, os.path.expanduser(os.path.expandvars(words[-1])))
                folder = step if os.path.isdir(step) else folder
            elif name == "gh":
                hit, repo = pull_request(words[1:])
                if hit:
                    found.append((folder, repo))
            elif name == "eval":
                texts = [" ".join(words[1:])]
            elif name in SHELLS:
                texts = [b for a, b in zip(words, words[1:]) if a == "<<<" or re.fullmatch(r"-\w*c", a)] + spoken
                texts.append(script(words, folder, known, written))
            elif name in TEXT_WRAPPERS:
                texts = [w for w in words[1:] if " " in w]
            else:
                texts = [script(words, folder, known, written)]
            for one in texts if depth < 5 else []:
                found += calls(one, folder, depth + 1)
        first, body = os.path.basename(line[0]), [b for a, b in zip(line, line[1:]) if a == "<<<"]
        spoken = line[1:] if first in ("echo", "printf") else body if first == "cat" else []
        if ">" in line[:-1]:
            written[line[line.index(">") + 1]] = "\n".join(spoken)
            spoken = []
    return found


# ── the gate ────────────────────────────────────────────────────────────────


def is_repo(folder, name):
    """Whether the checkout at `folder` has owner/repo `name` as its origin."""
    try:
        with open(os.path.join(repo_at(folder), ".git", "config"), encoding="utf-8", errors="replace") as f:
            urls = re.findall(r"(?m)^\s*url\s*=\s*(.+?)(?:\.git)?/?\s*$", f.read())
    except OSError:
        return False
    return any(re.split(r"[:/]", u)[-2:] == name.lower().split("/")[-2:] for u in map(str.lower, urls))


def asks_at(session, folder, name):
    if name and not is_repo(folder, name):  # another repo than the folder's: only the session's own mode counts
        return session_mode(session) != "auto"
    return (mode_at(session, folder) or ("auto",))[0] == "ask"


def switches(command):
    """Whether a shell command could change the mode. Reading its files, or writing about them, does not."""
    if not SWITCHES.search(command) and "pr-mode" not in command:
        return False
    for line in Reader(command).read():
        if any(a == ">" and SWITCHES.search(b) for a, b in zip(line, line[1:])):
            return True
        if any(os.path.basename(words[0]) not in READERS for words in programs(line)[:1]) and SWITCHES.search(" ".join(line)):
            return True
    return False


def changes_mode(tool, args):
    if tool in RUNNERS:
        return switches(str(args.get("command") or ""))
    if tool in EDITORS:
        path = os.path.realpath(os.path.expanduser(str(args.get("file_path") or "")))
        sessions = os.path.join(feature_gate.HOME, ".coworker", "analytics", "sessions")
        return path == repo_file() or (feature_gate.inside(path, sessions) and os.path.basename(path) == "pr-mode")
    return any(isinstance(v, str) and LATER.match(v) for v in args.values())


def gate(payload):
    tool, args = str(payload.get("tool_name") or ""), payload.get("tool_input") or {}
    session, folder = str(payload.get("session_id") or ""), payload.get("cwd") or os.getcwd()
    if changes_mode(tool, args):
        return "This would switch the PR mode, which only the user does (they type /pr-mode)."
    if tool in RUNNERS:
        found = calls(str(args.get("command") or ""), folder)
    elif MCP.fullmatch(tool):
        found = [(folder, f"{args['owner']}/{args['repo']}" if args.get("owner") and args.get("repo") else "")]
    else:
        return ""
    if not any(asks_at(session, *one) for one in found):
        return ""
    return ("PR mode is ask: opening or merging a pull request needs the user's yes. "
            "If nobody can answer here, stop and report it; do not try another way. "
            "The user switches the mode with /pr-mode.")


def main(args):
    if args[0] == "show":
        print(*(mode_at(args[1], args[2]) or ()))
        return
    payload = json.load(sys.stdin)
    if args[0] == "prompt":
        typed = PROMPT.fullmatch(str(payload.get("prompt") or ""))
        if typed:
            said = switch(typed[1].split(), str(payload.get("session_id") or ""), payload.get("cwd") or os.getcwd())
            print(json.dumps({"decision": "block", "reason": said}))
        return
    try:
        reason = gate(payload)
    except Exception as error:  # noqa: BLE001 - a call it cannot judge is the user's to judge
        reason = f"The PR mode could not be checked ({type(error).__name__}), so this call needs the user's yes."
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main(sys.argv[1:])
