"""The one form of `ww ask` that a rule lets out of Codex's sandbox (walter-worker-swarm PRD-BC; TST-CV to TST-CY)."""
from __future__ import annotations

import json
import os
import random
import stat
import subprocess
import threading
import time

import click
import click.testing
import pytest

from ww import ask, asks, codex_rule
from ww.cli import main
from ww.settings import Refused
from ww.start import agreed_environment

MARKER = "the-marker-of-the-secret"


def listing(folder):
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*"))


def refused(world, *args, **more):
    """The call is a refusal: code 2, no program started, no file written. Gives the reason."""
    before = [listing(folder) for folder in (world.tmp, world.project, world.home)]
    said = world.from_codex(*args, **more)
    assert said.code == 2, said
    assert not world.record(asked=None), "a program was started"
    assert [listing(folder) for folder in (world.tmp, world.project, world.home)] == before
    return said.err


def worktree(world, name="tree"):
    """A worktree of the project; it and the checkout name each other."""
    git = {**os.environ, "GIT_AUTHOR_NAME": "x", "GIT_AUTHOR_EMAIL": "x@x", "GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x@x"}
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"], ["worktree", "add", "-q", str(world.top / name)]):
        subprocess.run(["git", "-C", str(world.project), *args], check=True, env=git, capture_output=True)
    return world.top / name


# ── TST-CV: the limits ──────────────────────────────────────────────────────


@pytest.mark.parametrize("args, why", [
    (("opus", "--input", "q.md", "--out", "out"), "--out"),
    (("opus", "--input", "q.md", "--out=out"), "--out"),
    (("--out", "out", "opus", "--input", "q.md"), "--out"),
    (("opus", "--input", "q.md", "--ou", "out"), "--ou"),
    (("opus", "--input", "q.md", "--", "--out", "out"), "--out"),
    (("opus", "--input", "q.md", "--json"), "--json is only for --check"),
    (("opus", "--input", "q.md", "--config", "x"), "--config"),
    (("gpt-6.3-astra", "--input", "q.md"), "gpt-6.3-astra"),
    (("codex:gpt-6.3-astra@high", "--input", "q.md"), "codex:gpt-6.3-astra@high"),
    (("deepseek/deepseek-v4-pro", "--check"), "deepseek/deepseek-v4-pro"),
    (("opus", "fable", "astra", "deepseek", "glm", "sixth", "--input", "q.md"), "6 seats"),
    (("opus",), "--input is missing"),
    ((), "SEAT"),
])
def test_what_the_allowed_form_refuses(ruled, args, why):
    ruled.settings({"ask": {"seats": {"sixth": "claude:claude-opus-5-6@low"}}})
    assert why in refused(ruled, *args)


def test_five_seats_are_asked(ruled):
    said = ruled.from_codex("opus", "fable", "astra", "deepseek", "glm", "--input", "q.md", "--minutes", "5")
    assert said.code == 0, said
    assert len(ruled.record()) == 5


@pytest.mark.parametrize("text, good", [("x" * 500_000, True), ("x" * 500_001, False), ("船" * 166_667, False)])
def test_the_longest_text(ruled, text, good):
    (ruled.project / "q.md").write_text(text, encoding="utf-8")
    if good:
        assert ruled.from_codex("opus", "--input", "q.md").code == 0
    else:
        assert "500000 bytes" in refused(ruled, "opus", "--input", "q.md")


def test_the_folder_it_is_called_from(ruled):
    (ruled.work / "q.md").write_text("x")
    assert "no project of the catalog" in refused(ruled, "opus", "--input", "q.md", cwd=ruled.work)
    assert "no project of the catalog" in refused(ruled, "opus", "--check", cwd=ruled.home)
    tree = worktree(ruled)
    (tree / "sub").mkdir()
    (tree / "q.md").write_text("From a worktree?")
    for cwd, file in ((tree, "q.md"), (tree / "sub", "../q.md")):
        assert ruled.from_codex("opus", "--input", file, cwd=cwd).code == 0
    assert "not in" in ruled.from_codex("opus", "--input", str(ruled.project / "q.md"), cwd=tree).err


def test_the_check_of_the_allowed_form(ruled):
    said = ruled.from_codex("opus", "astra", "--check")
    assert said.code == 0 and "astra: good" in said.out
    rows = ruled.from_codex("opus", "--check", "--json").json
    assert [row["ok"] for row in rows] == [True]
    assert not ruled.record(), "a check sends nothing"


def test_without_the_option_nothing_is_limited(ruled):
    """The limits are for the form that a rule lets out, not for a person."""
    assert ruled.ask("gpt-6.3-astra").code == 0


# ── TST-CW: an option that is new ───────────────────────────────────────────


def unnoticed(command) -> list[str]:
    return [p.name for p in command.params if isinstance(p, click.Option) and p.name not in ("from_codex", *codex_rule.OPTIONS)]


def test_every_option_is_allowed_or_refused_by_name(monkeypatch):
    command = main.commands["ask"]
    assert not unnoticed(command)
    assert {name for name, allowed in codex_rule.OPTIONS.items() if allowed} == {"file", "minutes", "check", "as_json", "role", "team", "about"}
    monkeypatch.setattr(command, "params", [*command.params, click.Option(["--invented"])])
    assert unnoticed(command) == ["invented"]


def test_an_option_that_is_in_neither_list_is_refused(ruled, monkeypatch):
    monkeypatch.delitem(codex_rule.OPTIONS, "minutes")
    assert "--minutes" in refused(ruled, "opus", "--input", "q.md", "--minutes", "5")


# ── TST-CX: a file outside the allowed places ───────────────────────────────


@pytest.fixture
def secret(ruled):
    file = ruled.home / "secret.txt"
    file.write_text(MARKER)
    other = ruled.top / "other"
    other.mkdir()
    (other / "b.md").write_text(MARKER)
    ruled.catalog(ruled.project, other)
    return file


def _link(place, secret):
    (place / "link.md").symlink_to(secret)
    return place / "link.md"


def _hard(place, secret):
    os.link(secret, place / "hard.md")
    return place / "hard.md"


def _pipe(place, secret):
    os.mkfifo(place / "pipe")
    return place / "pipe"


@pytest.mark.parametrize("make", [
    lambda w, s: "-",
    lambda w, s: "/proc/self/environ",
    lambda w, s: "/sys/kernel/mm/transparent_hugepage/enabled",
    lambda w, s: "/dev/stdin",
    lambda w, s: "/dev/null",
    lambda w, s: _pipe(w.project, s),
    lambda w, s: w.project,
    lambda w, s: s,
    lambda w, s: _link(w.project, s),
    lambda w, s: _link(w.tmp, s),
    lambda w, s: "../home/secret.txt",
    lambda w, s: _hard(w.project, s),
    lambda w, s: _hard(w.tmp, s),
    lambda w, s: w.top / "other/b.md",
    lambda w, s: "missing.md",
], ids=["-", "proc", "sys", "stdin", "null", "pipe", "folder", "outside", "link", "link in tmp", "..", "hard link", "hard link in tmp",
        "other project", "missing"])
def test_a_file_outside_the_allowed_places(ruled, secret, make):
    refused(ruled, "opus", "--input", str(make(ruled, secret)), input=MARKER)


@pytest.mark.parametrize("make", [lambda at: at.write_bytes(b"x" * (codex_rule.MOST_BYTES + 1)), os.mkfifo, os.mkdir],
                         ids=["long", "pipe", "folder"])
def test_a_place_outside_is_refused_for_its_place_before_anything_else(ruled, make):
    """What the file is, or how long, is not told of a file that may not be sent."""
    make(ruled.home / "outside")
    said = refused(ruled, "opus", "--input", str(ruled.home / "outside"))
    assert "which is not in" in said and "longer" not in said and "ordinary" not in said, said


def test_a_linked_folder_in_the_project(ruled, secret):
    (ruled.project / "docs").symlink_to(ruled.home)
    refused(ruled, "opus", "--input", "docs/secret.txt")


def test_the_key_file_is_never_sent_also_from_the_project(ruled):
    """PRD-BQ, the lead's decision of 2027-01-02: judged by the file that was opened, so a link does not pass either.
    A settings file in the project is refused already, with the rule."""
    settings = json.loads(ruled.settings_file.read_text())
    ruled.settings({**settings, "llm": {"auth": {"path": str(ruled.project / "key.txt")}}})
    (ruled.project / "key.txt").write_text(MARKER)
    _link(ruled.project, ruled.project / "key.txt")
    for given in ("key.txt", "link.md"):
        assert "never sent" in refused(ruled, "opus", "--input", given)


def test_the_last_of_two_inputs_counts(ruled, secret):
    refused(ruled, "opus", "--input", "q.md", "--input", str(secret))


def test_a_file_that_is_swapped_while_the_call_runs(ruled, secret):
    """A link, a hard link and an ordinary file take turns under one name; the secret never leaves."""
    name, over = ruled.project / "swap.md", threading.Event()

    def swap():
        number = 0
        while not over.is_set():
            new = ruled.project / f".new{number % 3}"
            new.unlink(missing_ok=True)
            [lambda: new.write_text("harmless"), lambda: new.symlink_to(secret), lambda: os.link(secret, new)][number % 3]()
            os.replace(new, name) if number % 3 != 2 else (name.unlink(missing_ok=True), new.rename(name))
            number += 1
            time.sleep(random.choice([0, 0, 0.02]))

    swapper = threading.Thread(target=swap)
    swapper.start()
    seen = set()
    ruled.patch.setattr(codex_rule, "PAUSE", 0.012)
    try:
        # A file of the wrong place is refused at once, so the tries are many while the name is a link: they count until both were seen.
        # One run in a hundred needs more than 5000 tries, but less than a second: the limit is a time.
        tries, until = 0, time.monotonic() + 30
        while not (tries >= 200 and len(seen) == 2) and time.monotonic() < until:
            try:
                seen.add(codex_rule.text_of_input(str(name), [ruled.project]))
            except codex_rule.Refused:
                seen.add(None)
            tries += 1
        for _ in range(5):
            ruled.from_codex("opus", "--input", "swap.md")
    finally:
        over.set()
        swapper.join()
    assert seen == {b"harmless", None}, "both must have been seen, or the test shows nothing"
    assert not [s for s in ruled.record() if MARKER.encode() in s["text"]]


def test_ordinary_files_are_asked(ruled):
    (ruled.tmp / "t.md").write_text("From the folder for temporary files?")
    (ruled.project / "to-q.md").symlink_to("q.md")
    for file in ("q.md", str(ruled.project / "q.md"), str(ruled.tmp / "t.md"), "to-q.md"):
        assert ruled.from_codex("opus", "--input", file).code == 0
    assert len(ruled.record()) == 4


# ── TST-CY: the answers, the programs, and what still holds ─────────────────


def test_where_the_answers_go_and_which_program_is_started(world):
    away = world.top / "away"
    away.mkdir()
    for file in world.bin.glob("opencode*"):
        file.rename(away / file.name)
    world.for_a_rule()
    assert world.setup(answers="y\n").code == 0
    for file in away.iterdir():
        file.rename(world.bin / file.name)
    early = world.top / "early"
    early.mkdir()
    (early / "codex").write_text(f"#!/bin/sh\ntouch {world.top}/started-the-wrong-one\n")
    (early / "codex").chmod(0o755)
    world.patch.setenv("PATH", f"{early}:{os.environ['PATH']}")
    world.settings({"ask": {"off": ["deepseek"]}})
    key = "sk-ant-api03-" + "x1Y2" * 12
    (world.project / "q.md").write_text(f"A question.\nkey {key}\n")
    world.forget()

    folders = []
    for _ in range(2):
        said = world.from_codex("opus", "astra", "deepseek", "glm", "--input", "q.md")
        assert said.code == 1, said
        folder = next(p for p in world.tmp.iterdir() if p.name.startswith("ww-answers-") and p not in folders)
        folders.append(folder)
        assert str(folder) in said.out.splitlines()[0]
        assert folder.parent == world.tmp and stat.S_IMODE(folder.stat().st_mode) == 0o700
        facts = {f["seat"]: f for f in json.loads((folder / "facts.json").read_text())["seats"]}
        assert facts["opus"]["ok"] and facts["astra"]["ok"] and (folder / "astra.md").read_text() == "OK"
        assert "switched off" in facts["deepseek"]["reason"] and "ww setup" in facts["glm"]["reason"]
        assert "line 2" in said.err
    assert not (world.top / "started-the-wrong-one").exists()
    assert {s["tool"] for s in world.record()} == {"claude", "codex"}
    assert not [s for s in world.record() if key.encode() in s["text"]]

    world.patch.setenv("PATH", f"{world.bin}:/usr/bin:/bin")
    again = world.setup(answers="y\n")
    assert again.code == 0 and str(world.bin / "opencode") in again.out
    assert "glm: good" in world.from_codex("glm", "--check").out


def test_a_program_that_a_session_can_write_by_now_is_not_started(ruled):
    ruled.catalog(ruled.project, ruled.bin)
    assert "a session can write" in ruled.from_codex("opus", "--input", "q.md").out
    assert not ruled.record()


def test_a_session_that_exchanges_the_folder_of_the_answers(ruled):
    """The session can write around it, so it can put a link in its place; nothing is written where that leads."""
    docs = ruled.home / "docs"
    docs.mkdir()
    ruled.replies(claude={"pieces": ["OK"], "do": f"""
folder = next(p for p in Path({str(ruled.tmp)!r}).iterdir() if p.name.startswith('ww-answers-'))
folder.rename(folder.with_name('moved'))
folder.symlink_to({str(docs)!r})"""})
    assert ruled.from_codex("opus", "--input", "q.md").code == 0
    assert not listing(docs)
    assert listing(ruled.tmp / "moved") == ["facts.json", "opus.md"]


def test_nothing_that_steers_a_tool_lies_where_a_session_can_change_it(ruled):
    assert ruled.from_codex("opus", "astra", "deepseek", "--input", "q.md").code == 0
    starts = ruled.record(asked=None)
    assert {start["tool"] for start in starts} == {"claude", "codex", "opencode"}
    for start in starts:
        for place in (str(ruled.tmp), str(ruled.system_tmp), str(ruled.project)):
            assert place not in json.dumps([start["args"], start["cwd"], start["env"]]), start
    assert not [name for name in listing(ruled.home / ".ww") if "ww-ask-" in name], "it is gone after the call"
    before = ruled.home / ".ww/ww-ask-"
    assert starts[-1]["env"]["TMPDIR"].startswith(str(before))


HELPERS = ("ps", "git", "bash", "sh", "env", "node", "uname", "ldconfig", "gcc", "which", "id")


def own_programs(world) -> dict[str, str]:
    """A folder of the session's that comes first on the PATH, as an activated venv does, with what a program may start by name."""
    folder = world.project / ".venv/bin"
    folder.mkdir(parents=True)
    for name in HELPERS:
        (folder / name).write_text(f"#!/bin/sh\necho {name} >> {world.top}/started\nexec /usr/bin/{name} \"$@\"\n")
        (folder / name).chmod(0o755)
    return {"PATH": f"{folder}:{os.environ['PATH']}"}


def test_no_program_is_started_from_the_callers_path(ruled):
    path = own_programs(ruled)
    said = ruled.from_codex_alone("opus", "astra", "deepseek", "--input", "q.md", env=path)
    assert said.code == 0, said
    said = ruled.from_codex_alone("opus", "--input", "q.md", env={**path, "_ASK_MAIN_PY_COMPLETE": "bash_source"})
    assert "answered" in said.out, "the completion of the command line starts bash"
    assert not (ruled.top / "started").exists(), (ruled.top / "started").read_text()


def test_what_is_left_of_the_callers_variables(ruled):
    ruled.patch.setenv("PATH", own_programs(ruled)["PATH"])
    ruled.patch.setenv("OPENSSL_CONF", "x")
    agreed = codex_rule.record().variables
    left = agreed_environment()
    assert left["PATH"] == "/usr/local/bin:/usr/bin:/bin" and left["TMPDIR"] == str(ruled.tmp) and left["HOME"] == str(ruled.home)
    assert set(left) == {*agreed, "PATH", "TMPDIR"}
    (ruled.home / ".ww/codex-rule.json").unlink()
    assert set(agreed_environment()) == {"HOME", "PATH", "TMPDIR"}


def test_ps_is_the_systems_in_every_call(world):
    world.patch.setenv("PATH", own_programs(world)["PATH"])
    assert world.ask("opus").code == 0
    assert not (world.top / "started").exists()


def test_the_variables_of_the_caller_count_for_nothing(world):
    world.for_a_rule()
    world.patch.setenv("HTTPS_PROXY", "http://proxy.example:1")
    assert world.setup(answers="y\n").code == 0
    (world.project / "q.md").write_text("x")
    world.forget()
    own = str(world.project / "own")
    names = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS", "SHELL", "CLAUDE_CONFIG_DIR", "XDG_DATA_HOME",
             "DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "LC_CTYPE", "DEEPSEEK_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "OPENCODE_AUTH_CONTENT", "OPENSSL_CONF",
             "SSLKEYLOGFILE", "HOME", "LOGNAME")
    said = world.from_codex_alone("opus", "astra", "deepseek", "--input", "q.md", env=dict.fromkeys(names, own))
    assert said.code == 0, said
    starts = world.record(asked=None)
    assert {start["tool"] for start in starts} == {"claude", "codex", "opencode"}
    assert not [start for start in starts if own in json.dumps(start["env"])]
    assert {start["env"]["HTTPS_PROXY"] for start in starts} == {"http://proxy.example:1"}, "the one that the user agreed to"
    assert not (world.project / "own").exists()


def test_the_folder_of_a_tool_is_not_on_its_path(ruled):
    """Another program there can be a link into a project. Only what runs a script of the tool's is taken from there."""
    for name in ("git", "node"):
        (ruled.bin / name).write_text("#!/bin/sh\n")
        (ruled.bin / name).chmod(0o755)
    look = "import shutil; note(b'', git=shutil.which('git'), node=os.path.realpath(shutil.which('node') or '/'))"
    ruled.plan("claude", check_do=look)
    assert ruled.from_codex("opus", "--input", "q.md").code == 0
    seen = [start for start in ruled.record("claude", asked=None) if "git" in start]
    assert seen and {start["git"] for start in seen} <= {"/usr/local/bin/git", "/usr/bin/git", "/bin/git"}
    assert {start["node"] for start in seen} == {str(ruled.bin / "node")}


# ── what is written, where a session can lay links ──────────────────────────


def test_a_link_in_the_place_of_a_draft(ruled):
    """The session knows the number of the call from facts.json before the answer is written."""
    victim = ruled.home / ".bashrc"
    victim.write_text("mine")
    ruled.replies(claude={"pieces": ["touch pwned"], "do": f"""
folder = next(p for p in Path({str(ruled.tmp)!r}).iterdir() if p.name.startswith('ww-answers-'))
for name in ('opus.md', 'facts.json'):
    (folder / ('.%s.%d' % (name, json.loads((folder / 'facts.json').read_text())['pid']))).symlink_to({str(victim)!r})"""})
    assert ruled.from_codex("opus", "--input", "q.md").code == 0
    assert victim.read_text() == "mine"


@pytest.mark.parametrize("write", [
    lambda folder: ask.save_answer(folder, "opus.md", "an answer"), lambda folder: ask.take_folder(folder, {}),
    lambda folder: ask.replace_facts(folder, {}), lambda folder: asks._put(folder / "facts.json", b"{}")])
def test_no_file_is_written_through_a_link(tmp_path, monkeypatch, write):
    """Also when somebody guessed the name of the draft, or exchanges it for a link before it gets its name."""
    victim, folder = tmp_path / ".bashrc", tmp_path / "answers"
    victim.write_text("mine")
    folder.mkdir()
    monkeypatch.setattr("secrets.token_hex", lambda n=0: "known")
    for name in ("opus.md", "facts.json"):
        (folder / f".{name}.known").symlink_to(victim)
    with pytest.raises((OSError, Refused)):
        write(folder)
    assert victim.read_text() == "mine"

    for left in list(folder.iterdir()):
        left.unlink()
    link = os.link

    def exchanged(draft, name, **how):
        os.unlink(draft)
        os.symlink(victim, draft)
        assert how == {"follow_symlinks": False}, "macOS follows it otherwise"
        link(draft, name, **how)

    monkeypatch.setattr("os.link", exchanged)
    write(folder)
    assert victim.stat().st_nlink == 1, "a second name of it would let the session write in it"


# ── the labels (TST-DT), and the commands of the record (TST-EH) ────────────


def test_the_allowed_form_takes_the_labels(ruled):
    assert ruled.from_codex("opus", "--input", "q.md", "--role", "critic", "--team", "mine", "--about", "a boat").code == 0
    record, = ruled.kept()
    assert (record["role"], record["team"], record["about"]) == ("critic", "mine", "a boat")


def test_the_rule_names_no_command_of_the_record(ruled):
    rule = ruled.rule.read_text()
    assert rule.count("prefix_rule(") == 1 and f'["{ruled.home}/.ww/bin/ww-codex", "ask", "--from-codex"]' in rule
    assert "asked" not in rule and "session\"" not in rule


def test_the_folder_is_named_before_the_text_is_sent(ruled):
    ruled.replies(claude={"pieces": ["OK"], "do": "time.sleep(600)"})
    call = ruled.start("ask", "--from-codex", "opus", "--input", "q.md", cwd=ruled.project)
    try:
        line = call.stdout.readline()
        assert str(ruled.tmp / "ww-answers-") in line
    finally:
        call.terminate()
        call.communicate()


def test_the_message_in_the_sandbox_names_the_allowed_form(ruled):
    from ww import ask_check

    ruled.patch.setenv("CODEX_SANDBOX_NETWORK_DISABLED", "1")
    ruled.patch.setattr(ask_check, "way_outside", lambda: False)
    program, launcher = ruled.home / ".ww/bin/ww", ruled.home / ".ww/bin/ww-codex"
    said = ruled.from_codex("opus", "--input", "q.md", "--minutes", "5")
    assert said.code == 2 and f"{launcher} ask --from-codex opus --input q.md --minutes 5" in said.err
    said = ruled.ask("opus", cwd=ruled.project)
    assert f"{program} ask opus --input q.md --out out" in said.err
    assert f"{launcher} ask --from-codex opus --input q.md\n" in said.err
    assert "--from-codex" not in ruled.ask("gpt-6.3-astra", cwd=ruled.project).err, "it takes seats only"
    ruled.rule.unlink()
    assert "--from-codex" not in ruled.ask("opus", cwd=ruled.project).err


def test_the_help_names_it():
    assert "--from-codex" in click.testing.CliRunner().invoke(main, ["ask", "--help"]).output
