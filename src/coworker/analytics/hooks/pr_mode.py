"""The PR mode: whether Claude stops for the user before it opens or merges a pull request.

ask: the call waits for the user's yes, in every permission mode, also in auto mode.
auto: the call goes on.

A mode is set for one session or for one repo and all its worktrees. The session wins
over the repo. With neither, it is auto in a project of the catalog, and nothing
is checked elsewhere (install-and-uninstall DSGN-L). A call whose repo cannot be told asks,
and so does one in a project without a mode while a file with modes cannot be read.

    pr_mode.py gate [REPLY]   PreToolUse payload on stdin: the JSON that asks, or nothing. REPLY is what the
                              edit gate said; its note is given together with the question
    pr_mode.py prompt         UserPromptSubmit payload on stdin: carries out /pr-mode
    pr_mode.py show SID DIR   "ask repo", for a status line; nothing where nothing is checked

Only the user switches the mode: there is no coworker command for it, and a tool call that
would change it asks too. A shell script is read before it runs. This stops a mistake, not
a call that is hidden, such as one made by a Python program.

Only the standard library, like every hook.
"""
import contextlib
import fcntl
import fnmatch
import glob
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
DEFAULT = "auto"  # in a project of the catalog for which nothing is set (feature-system ARD-V)
USAGE = "/pr-mode [ask | auto | reset] [--repo]. With no word it switches to the other mode."
PROMPT = re.compile(r"/(?:walter-worker:)?pr-mode((?:[ \t]+[^\s]+)*)\s*")
SHELLS = ("sh", "bash", "zsh", "dash")
# Programs that run the command they are given as arguments, and those that take it as one text.
WRAPPERS = ("sudo", "doas", "env", "command", "nohup", "exec", "time", "timeout", "xargs", "nice", "ionice", "stdbuf",
            "setsid", "unbuffer", "caffeinate", "coproc", "find", "fd", "watch", "parallel", "script", "su", "ssh", "flock",
            "tmux", "noglob", "nocorrect", "builtin")
# Which of their options take a value, and how many words stand before the program they start: timeout -k 5 60 ./ship.sh
STARTS = {"sudo": ("CDghpRrTtUu", 0), "doas": ("Cu", 0), "env": ("CSu", 0), "command": ("", 0), "nohup": ("", 0),
          "exec": ("a", 0), "time": ("fo", 0), "timeout": ("ks", 1), "xargs": ("adEILnPs", 0), "nice": ("n", 0),
          "ionice": ("cnPpu", 0), "stdbuf": ("eio", 0), "setsid": ("", 0), "unbuffer": ("", 0), "caffeinate": ("tw", 0),
          "watch": ("nq", 0), "flock": ("Ew", 1), "noglob": ("", 0), "nocorrect": ("", 0), "builtin": ("", 0)}
LONG_VALUES = ("--signal", "--kill-after", "--user", "--group", "--adjustment", "--unset", "--chdir", "--interval",
               "--max-args", "--max-procs", "--delimiter", "--timeout")
EXECS = {"find": ("-exec", "-execdir", "-ok", "-okdir"), "fd": ("-x", "-X", "--exec", "--exec-batch")}
TEXT_WRAPPERS = ("watch", "parallel", "script", "su", "ssh", "flock", "tmux")
DECLARES = ("export", "declare", "typeset", "local", "readonly")
KEYWORDS = ("then", "do", "else", "elif", "if", "while", "until", "!", "{", "time")
# What follows these words is no argument: the target of a redirection, the text of a here-document or here-string.
ASIDE = (">", "<<<")
# The options of `gh pr create`, of `gh pr merge` and `revert`, and of `gh api` that take a value: what follows is no option.
# In create -r and -m have one (reviewer, milestone); in merge they have none (rebase, merge).
VALUES = {"pr": ("aBbFHlmprTtAR", ("assignee", "base", "body", "body-file", "head", "label", "milestone", "project", "recover",
                                   "reviewer", "template", "title", "attach", "repo")),
          "merge": ("AbFtR", ("author-email", "body", "body-file", "match-head-commit", "subject", "title", "repo")),
          "api": ("fFHXqtpR", ("field", "raw-field", "header", "method", "jq", "template", "preview", "input", "cache",
                               "hostname", "repo"))}
OPENERS = ("create", "new", "merge", "revert")  # what `gh pr` opens or merges a pull request with
RUNNERS = ("Bash", "Monitor")
EDITORS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# The tools that open or merge a pull request on an MCP server for GitHub.
MCP = re.compile(r"mcp__.*(?:create_pull_request|merge_pull_request|enable_pull_request_auto_?merge)", re.I)
# What a shell command that changes the mode holds: its files, this script, or the command typed into a terminal.
SWITCHES = re.compile(r"\bpr-mode\.json\b|sessions/[^/\s]+/pr-mode\b|pr_mode(?:\.py)?[\"']?\s+prompt|"
                      r"send-keys.*/(?:walter-worker:)?pr-mode\b", re.S)
HANDS_ON = re.compile(r"pr_mode(?:\.py)?[\"']?\s+prompt")
# Programs that change no file but the one their output is sent to, and git and gh, whose texts may name the files.
READERS = ("cat", "grep", "egrep", "rg", "ls", "stat", "head", "tail", "wc", "jq", "less", "file", "test", "[", "[[", "diff",
           "echo", "printf", "cd", "git", "gh")
REMOVERS = ("rm", "mv", "unlink", "trash")
LATER = re.compile(r"\s*/(?:walter-worker:)?pr-mode\b")  # a prompt that a tool sends as if the user typed it


# How Reader marks a $ that stood in double quotes, and one that is no variable: in single quotes, or $( ).
QUOTED, PLAIN = "\0", "\1"
VARIABLE = re.compile(r"([\0\1]?)\$(?:(\w+)|\{(\w+)\})")
ANSI = re.compile(r"\$'((?:\\.|[^'\\])*)(?:'|\\?\Z)", re.S)  # $'don\'t': the one quoting in which \' does not end the text
ASSIGNMENT = re.compile(r"(\w+)\+?=(.*)", re.S)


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
    except (OSError, ValueError):  # ValueError: it is no UTF-8 text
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
    if not repo:
        return "ask", "no repo"
    if not feature_gate.catalogued(folder):
        return None
    return ("ask", "unreadable setting") if damaged(session) else (DEFAULT, "default")


def damaged(session):
    """Whether a file is there that may say `ask` and cannot be read: then the default does not hold."""
    if os.path.exists(session_file(session)) and not session_mode(session):
        return True
    try:
        with open(repo_file(), encoding="utf-8") as f:
            return not isinstance(json.load(f), dict)
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True


def save(path, text):
    """Write and rename, so a hook never reads half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, mid = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".pr-mode-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(mid, path)


@contextlib.contextmanager
def only_one():
    """One session at a time reads the repos' modes, changes them and writes them back."""
    os.makedirs(os.path.dirname(repo_file()), exist_ok=True)
    with open(os.path.join(os.path.dirname(repo_file()), ".pr-mode.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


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
    with only_one() if whole else contextlib.nullcontext():
        modes = repo_modes()
        now = whole and modes.get(repo) or (mode_at("" if whole else session, folder) or ("auto",))[0]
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
    leaves the word > before its target; a here-document or here-string is one word after <<<.
    A subshell, also that of $( ), stands between the commands ["("] and [")"]."""

    def __init__(self, text):
        self.text, self.at, self.commands = re.sub(f"[{QUOTED}{PLAIN}]", "", text), 0, []
        self.sum = 0  # where the last (( )) ends: << in it is no here-document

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
                    word = (word or "") + text[self.at + 1:self.at + 2].replace("$", PLAIN + "$")
                self.at += 2
            elif text.startswith("$'", self.at):
                found = ANSI.match(text, self.at)
                said = re.sub(r"(?s)\\(.)", lambda m: "\n" if m[1] == "n" else m[1], found[1])
                word = (word or "") + said.replace("$", PLAIN + "$")
                self.at = found.end()
            elif c == "'":
                end = text.find("'", self.at + 1)
                end = len(text) if end < 0 else end
                word = (word or "") + text[self.at + 1:end].replace("$", PLAIN + "$")
                self.at = end + 1
            elif c == '"':
                self.at += 1
                word = (word or "") + self.quoted()
            elif text.startswith("$(", self.at) or (c == "`" and closer != "`"):
                self.at += 2 if c == "$" else 1
                self.inside(")" if c == "$" else "`")
                word = (word or "") + PLAIN + "$"
            elif c == "#" and word is None:
                end = text.find("\n", self.at)
                self.at = len(text) if end < 0 else end
            elif text.startswith("<<<", self.at):
                end_word()
                words.append("<<<")
                self.at += 3
            elif text.startswith("<<", self.at) and self.at < self.sum:
                end_word()
                self.at += 2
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
                if c in "()":
                    self.commands.append([c])
                    if text.startswith("((", self.at):
                        self.sum = text.find("))", self.at)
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

    def inside(self, closer):
        self.commands.append(["("])
        self.read(closer)
        self.commands.append([")"])

    def quoted(self):
        """The text up to the closing double quote; commands inside it are read."""
        text, said = self.text, ""
        while self.at < len(text) and text[self.at] != '"':
            if text[self.at] == "\\":
                said += text[self.at + 1:self.at + 2].replace("$", PLAIN + "$")
                self.at += 2
            elif text.startswith("$(", self.at) or text[self.at] == "`":
                closer = ")" if text[self.at] == "$" else "`"
                self.at += 2 if closer == ")" else 1
                self.inside(closer)
                said += PLAIN + "$"
            else:
                said += text[self.at].replace("$", QUOTED + "$")
                self.at += 1
        self.at += 1
        return said

    def document(self, mark, commands):
        found = re.compile(rf"^\t*{re.escape(mark)}[ \t]*$", re.M).search(self.text, self.at)
        body = self.text[self.at:found.start() if found else len(self.text)]
        self.at = found.end() if found else len(self.text)
        for words in commands:  # which of them reads it is not told apart
            if words[0] not in ("(", ")"):
                words += ["<<<", body]


def expand(line, known):
    """The words with the variables whose value the same text gave. Without quotes, the value is words of its own."""
    found = []
    for before, word in zip(["", *line], line):
        whole = VARIABLE.fullmatch(word)
        if whole and not whole[1] and before not in ASIDE and (whole[2] or whole[3]) in known:
            found += known[whole[2] or whole[3]].split()
        else:
            found.append(swap(word, known))
    return found


def swap(word, known):
    said = VARIABLE.sub(lambda m: m[0] if m[1] == PLAIN else known.get(m[2] or m[3], m[0]), word)
    return re.sub(f"[{QUOTED}{PLAIN}]", "", said)


def started(words):
    """What sudo, timeout 60 and the like start, or []."""
    name, i = os.path.basename(words[0]), 1
    if name in EXECS:
        return next((words[n + 1:] for n, w in enumerate(words) if w in EXECS[name]), [])
    if name not in STARTS or (name == "command" and words[1:2] and words[1] in ("-v", "-V")):
        return []
    valued, before = STARTS[name]
    while i < len(words):
        word = words[i]
        if word.startswith("--"):
            i += 2 if word in LONG_VALUES else 1
        elif word.startswith("-") and len(word) > 1:
            at = next((n for n, c in enumerate(word) if n and c in valued), 0)
            i += 2 if at and at == len(word) - 1 else 1
        elif ASSIGNMENT.fullmatch(word) or before:
            before -= not ASSIGNMENT.fullmatch(word)
            i += 1
        else:
            return words[i:]
    return []


def programs(words):
    """The commands that `words` runs, without what stands before the program: keywords, assignments, sudo, timeout 60."""
    while words and (words[0] in KEYWORDS or ASSIGNMENT.fullmatch(words[0])):
        words = words[1:]
    found = [words] if words else []
    if words and os.path.basename(words[0]) in WRAPPERS:
        found += [words[i:] for i, word in enumerate(words) if i and os.path.basename(word) in ("gh", "eval", *SHELLS)]
        found += [one for one in programs(started(words)) if one not in found]
    return found


def options(words):
    """The arguments of gh: those that are no option, and (option, its value or "") for each that is."""
    kind = next((w for w in words if w in ("pr", "api")), "pr")
    if kind == "pr" and next((w for w in words if w in OPENERS), "") in ("merge", "revert"):
        kind = "merge"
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
    if plain[:1] == ["pr"] and plain[1:2] and plain[1] in OPENERS:
        link = next((m for w in plain[2:] if (m := re.match(r"https://[^/]+/([^/]+/[^/]+)/pull/", w))), None)
        return True, link[1] if link else names.get("R") or names.get("repo") or ""
    if plain[:1] != ["api"]:
        return False, ""
    if "graphql" in plain:
        return bool(re.search(r"\b(?:create|merge|revert|enqueue)PullRequest\b|\benablePullRequestAutoMerge\b", " ".join(words))), ""
    path = next((m for w in plain[1:] if (m := re.search(r"repos/([^/]+(?:/[^/]+)?)/pulls(/\d+/merge|/[^/]+/merge)?/?$", w))), None)
    if not path:
        return False, ""
    sends = {"f", "F", "field", "raw-field", "input"} & set(names)
    method = (names.get("X") or names.get("method") or ("POST" if sends else "GET")).upper()
    return method == ("PUT" if path[2] else "POST"), "" if path[1] == "{owner}/{repo}" else path[1]


def script(words, folder, written, disk=True):
    """(its path, its text) of the shell script a command runs, or ("", ""). `written` holds the files the same text wrote before.
    Without `disk` only those are read."""
    name, plain = os.path.basename(words[0]), words[1:]
    by_path = name not in (*SHELLS, "source", ".")
    if name in SHELLS:
        while plain and plain[0][:1] in "-+" and plain[0] not in ("", *ASIDE):
            if re.fullmatch(r"-\w*c", plain[0]):
                return "", ""
            plain = plain[2 if re.fullmatch(r"[-+]\w*[oO]|--rcfile|--init-file", plain[0]) else 1:]
    elif by_path:
        plain = words[:1] if "/" in words[0] else []
    if not plain or plain[0] in ASIDE:
        return "", ""
    path = place(folder, plain[0])
    text = written.get(path)
    if text is None:
        try:
            if not disk or not os.path.isfile(path):
                return "", ""
            with open(path, "rb") as f:
                text = f.read(200_000).decode("utf-8", "replace")
        except (OSError, ValueError):
            return "", ""
    if by_path and not path.endswith(".sh"):  # any program can be started by its path; only a shell script is read
        first = text.partition("\n")[0]
        if not re.search(rf"\b(?:{'|'.join(SHELLS)})\b", first) if first.startswith("#!") else "\0" in text:
            return "", ""
    return path, text


def place(folder, word):
    """The path a word of a command names."""
    return os.path.normpath(os.path.join(folder, os.path.expanduser(os.path.expandvars(word))))


class Where:
    """The folder the commands run in, followed through cd, cd -, pushd, popd and subshells."""

    def __init__(self, folder):
        self.now, self.before, self.left, self.outer = folder, folder, [], []

    def enter(self):
        self.outer.append((self.now, self.before, self.left[:]))

    def leave(self):
        if self.outer:
            self.now, self.before, self.left = self.outer.pop()

    def step(self, words):
        name = os.path.basename(words[0])
        end = next((i for i, w in enumerate(words) if w in ASIDE), len(words))
        to = [w for w in words[1:end] if w == "-" or not w.startswith("-")]
        if name == "popd" or (name == "pushd" and not to):
            if self.left:
                last = self.left.pop()
                self.left += [self.now] if name == "pushd" else []
                self.now, self.before = last, self.now
            return
        there = self.before if to[:1] == ["-"] else place(self.now, to[0] if to else "~")
        if os.path.isdir(there):
            self.left += [self.now] if name == "pushd" else []
            self.now, self.before = there, self.now


class Run:
    """One program that a shell text starts: its words, the whole command they stand in, the folder, the
    variables, what the command before it said, which `| bash` runs, and whether a script on the disk starts it."""

    def __init__(self, words, line, folder, known, spoken, filed):
        self.words, self.line, self.folder, self.known, self.spoken, self.filed = words, line, folder, known, spoken, filed
        self.name = os.path.basename(words[0])


def runs(text, folder, known=None, depth=0, read=None, filed=False, disk=True):
    """Every program the shell text starts, also through another shell or a script; without `disk`, through no script
    that was there before."""
    where, known, written, spoken = Where(folder), dict(known or {}), {}, []
    around, read = [], set() if read is None else read  # read: the scripts already read, each in its folder
    for line in Reader(text).read():
        if line == ["("]:
            where.enter()
            around.append(dict(known))
            continue
        if line == [")"]:
            where.leave()
            known = around.pop() if around else known
            continue
        line = expand(line, known)
        if not line:
            continue
        found = programs(line)
        if not found or found[0][0] in DECLARES:
            known.update(m.groups() for m in map(ASSIGNMENT.fullmatch, line) if m)
        for words in found:
            ahead = line[:len(line) - len(words)]  # GH_REPO=a/b gh pr merge 5: for this command only
            here = {**known, **dict(m.groups() for m in map(ASSIGNMENT.fullmatch, ahead) if m)}
            one = Run(words, line, where.now, here, spoken, filed)
            yield one
            if one.name in ("cd", "pushd", "popd"):
                where.step(words)
            path, said = script(words, where.now, written, disk)
            texts = [] if not path or (path, where.now) in read else [said]
            read.add((path, where.now))
            if one.name == "eval":
                texts = [" ".join(words[1:])]
            elif one.name in SHELLS:
                texts += [b for a, b in zip(words, words[1:]) if a == "<<<" or re.fullmatch(r"-\w*c", a)] + spoken
            elif one.name in TEXT_WRAPPERS:
                texts += [b for a, b in zip(words, words[1:]) if " " in b or re.fullmatch(r"-\w*c", a)]
            for more in texts if depth < 5 else []:
                yield from runs(more, where.now, here, depth + 1, read, filed or more is said, disk)
        first, body = os.path.basename(line[0]), [b for a, b in zip(line, line[1:]) if a == "<<<"]
        spoken = line[1:] if first in ("echo", "printf") else body if first == "cat" else []
        if ">" in line[:-1]:
            written[place(where.now, line[line.index(">") + 1])] = "\n".join(spoken)
            spoken = []


# ── the gate ────────────────────────────────────────────────────────────────


def is_repo(folder, name):
    """Whether the checkout at `folder` has owner/repo `name` as its origin. In a fork, upstream is another repo."""
    try:
        with open(os.path.join(repo_at(folder), ".git", "config"), encoding="utf-8", errors="replace") as f:
            origin = re.search(r'(?m)^\s*\[remote "origin"\]([^\[]*)', f.read())
    except OSError:
        return False
    urls = re.findall(r"(?m)^\s*url\s*=\s*(.+?)(?:\.git)?/?\s*$", origin[1].lower()) if origin else []
    return any(re.split(r"[:/]", url)[-2:] == name.lower().split("/")[-2:] for url in urls)


def asks_at(session, folder, name):
    if name and not is_repo(folder, name):  # another repo than the folder's: only the session's own mode counts
        return session_mode(session) != "auto"
    return (mode_at(session, folder) or ("auto",))[0] == "ask"


def sessions():
    return os.path.join(feature_gate.HOME, ".coworker", "analytics", "sessions")


def holds_mode(path):
    """Whether a mode is kept in the file `path`."""
    path = os.path.realpath(path)
    return path == os.path.realpath(repo_file()) or (
        os.path.basename(path) == "pr-mode" and feature_gate.inside(path, os.path.realpath(sessions())))


def takes_mode(path):
    """Whether deleting or moving `path`, which can hold *, takes away a file in which a mode is kept."""
    for kept in [repo_file(), *glob.glob(os.path.join(glob.escape(sessions()), "*", "pr-mode"))]:
        while os.path.exists(kept) and len(kept) > 1:
            if kept.count("/") == path.count("/") and fnmatch.fnmatchcase(kept, path):
                return True
            kept = os.path.dirname(kept)
    return False


def switches(run, typed):
    """Whether a program that a shell command starts could change the mode. Reading its files, or writing about them, does not."""
    def named(words):
        return any("pr-mode" in w[-20:] and holds_mode(place(run.folder, w)) for w in words)

    sent = [b for a, b in zip(run.line, run.line[1:]) if a == ">"]
    if any(map(SWITCHES.search, sent)) or named(sent):
        return True
    if run.name == "claude" and any(LATER.match(w) for w in run.words[1:] + run.spoken):
        return True
    if run.name in REMOVERS and any(takes_mode(place(run.folder, w)) for w in run.words[1:]):
        return True
    if run.name in READERS:
        return False
    text = " ".join(run.line)
    if run.filed and "pr-mode" not in typed:  # on-user-prompt.sh hands on what it is given: here, no switch
        text = HANDS_ON.sub("", text)
    return SWITCHES.search(text) is not None or named(run.words[1:])


def changes_mode(tool, args):
    """Whether another tool than a shell would change the mode."""
    if tool in EDITORS:
        return holds_mode(os.path.expanduser(str(args.get("file_path") or "")))
    return any(isinstance(v, str) and LATER.match(v) for v in args.values())


def gate(payload):
    tool, args = str(payload.get("tool_name") or ""), payload.get("tool_input") or {}
    session, folder = str(payload.get("session_id") or ""), payload.get("cwd") or os.getcwd()
    typed = str(args.get("command") or "") if tool in RUNNERS else ""
    started_here = list(runs(typed, folder))
    if any(switches(run, typed) for run in started_here) if tool in RUNNERS else changes_mode(tool, args):
        return "This would switch the PR mode, which only the user does (they type /pr-mode)."
    found = []  # the folder and the owner/repo, or "", of each pull request that is opened or merged
    for run in started_here:
        hit, repo = pull_request(run.words[1:]) if run.name == "gh" else (False, "")
        if hit:
            found.append((run.folder, repo or run.known.get("GH_REPO") or os.environ.get("GH_REPO") or ""))
    if MCP.fullmatch(tool):
        found = [(folder, f"{args['owner']}/{args['repo']}" if args.get("owner") and args.get("repo") else "")]
    if not any(asks_at(session, *one) for one in found):
        return ""
    return ("PR mode is ask: opening or merging a pull request needs the user's yes. "
            "If nobody can answer here, stop and report it; do not try another way. "
            "The user switches the mode with /pr-mode.")


def note(reply=""):
    """The note in the reply of the edit gate. One reply is printed for a call, so it goes along with the question."""
    try:
        said = json.loads(reply)["hookSpecificOutput"].get("additionalContext")
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}
    return {"additionalContext": said} if said else {}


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
                                                 "permissionDecisionReason": reason, **note(*args[1:])}}))


if __name__ == "__main__":
    main(sys.argv[1:])
