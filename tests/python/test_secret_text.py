"""The key of the stand-in as text in the settings file, or in a file that it names (core-cli IMPL-AH, TST-CD to TST-CH)."""
from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from ww import backup, config, places, settings
from ww.cli import main
from ww.dashboard import app as dashboard
from ww.memory import llm
from ww.models import ProjectCatalog, ProjectEntry

MARK = "s3cret-WORD-of-the-test-0123456789"
DEEPSEEK = next(c for c in llm.FALLBACK_CHAIN if c["provider"] == "deepseek")


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    places.make_folder()
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    for name in places.both_names({key.env: "" for key in settings.KEYS if key.env} | {settings.FILE_ENV: ""}):
        monkeypatch.delenv(name, raising=False)
    for name in ("GLOBAL_DIR", "GLOBAL_CONFIG", "PROJECT_CATALOG_PATH"):
        monkeypatch.setattr(config, name, home / ".ww" / {"GLOBAL_CONFIG": "coworker.yaml", "PROJECT_CATALOG_PATH": "project.yaml"}.get(name, ""))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "the-key-of-the-shell")
    return home


def checkout(folder: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    return folder


def own(data, path=None, mode=0o600):
    """The user's settings file with `data`, at `mode`."""
    path = path or settings.user_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    path.chmod(mode)
    return path


def key_file(path, text=MARK + "\n", mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


def said(home):
    """Everything the page, `config show --json` and `config get` tell of the settings."""
    answer = TestClient(dashboard.app, base_url="http://127.0.0.1:8099", client=("127.0.0.1", 50000)).get("/api/v2/settings")
    assert answer.status_code == 200, answer.text
    shown = CliRunner().invoke(main, ["config", "show", "--json"])
    got = CliRunner().invoke(main, ["config", "get", "llm.auth"])
    return answer.json(), shown.output, got.output


def row(answer, name="llm.auth"):
    return next(r for r in answer["settings"] if r["name"] == name)


def used(name="llm.auth"):
    return settings.secret_or_why(name)


# ── TST-CD: a key as text in the user's file ────────────────────────────────


def test_a_key_as_text_in_the_users_file_is_used_and_never_shown(home, caplog, capfd):
    """TST-CD"""
    own({"llm": {"auth": {"text": MARK}}})
    with caplog.at_level(logging.DEBUG):
        assert used() == (MARK, "")
        assert llm.cloud_key(DEEPSEEK) == MARK
        answer, shown, got = said(home)
    text = json.dumps(answer) + shown + got
    assert MARK not in text + caplog.text + "".join(capfd.readouterr())
    assert row(answer)["kept"] == "text" and row(answer)["there"] is True and "as text" in row(answer)["says"]
    assert "text" in got and "text" in json.dumps([r for r in json.loads(shown)["settings"] if r["key"] == "llm.auth"])


# ── TST-CE: where a key as text is not used ─────────────────────────────────


def test_a_key_as_text_in_a_file_that_others_can_read_is_not_used(home, monkeypatch):
    """TST-CE"""
    file = own({"llm": {"auth": {"text": MARK}}}, mode=0o644)
    value, why = used()
    assert value == "" and MARK not in why and f"chmod 600 {settings.target()}" in why
    assert llm.cloud_key(DEEPSEEK) == "", "a key that is set and leads to no value is not replaced by the shell's"
    answer, _, _ = said(home)
    assert row(answer)["there"] is False and MARK not in json.dumps(answer)
    monkeypatch.setattr(llm, "claude_cli", lambda: None)
    own({"llm": {"auth": {"text": MARK}, "fallback": "deepseek"}}, mode=0o644)
    with pytest.raises(llm.ModelUnavailable) as none:
        llm.LLMClient()._build_provider_list()
    assert "llm.auth leads to no key" in str(none.value) and "chmod 600" in str(none.value) and MARK not in str(none.value)
    file.chmod(0o600)
    assert used() == (MARK, "")


@pytest.mark.parametrize("how", ["the file named by WW_CONFIG", "a link into a checkout"])
def test_a_key_as_text_in_a_file_of_a_git_checkout_is_not_used(home, tmp_path, monkeypatch, how):
    """TST-CE: a file in a checkout can be committed and pushed with the key."""
    repo = checkout(tmp_path / "dotfiles")
    inside = own({"llm": {"auth": {"text": MARK}}}, repo / "ww" / "settings.json")
    if how == "a link into a checkout":
        settings.user_file().symlink_to(inside)
    else:
        monkeypatch.setenv(settings.FILE_ENV, str(inside))
    value, why = used()
    assert value == "" and MARK not in why and "git" in why
    assert llm.cloud_key(DEEPSEEK) == ""


# ── TST-CF: a project's file, the password, and no writing ──────────────────


def test_a_key_as_text_in_a_projects_file_is_not_read(home):
    """TST-CF"""
    folder = home / "project" / "shop"
    (folder / ".git").mkdir(parents=True)
    config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="shop", local_path=str(folder))]))
    own({"llm": {"auth": {"text": MARK}}}, folder / places.FOLDER / "walter-worker.json")
    values, problems = settings.explain(folder)
    assert settings.secret("llm.auth") == "" and MARK not in json.dumps(problems)
    assert any("llm.auth is not read from a project's file" in p for p in problems)


def test_the_password_as_text_stays_refused(home):
    """TST-CF: only the key of the stand-in may be text (ARD-AC)."""
    own({"dashboard": {"password": {"text": MARK}}})
    value, why = used("dashboard.password")
    assert value == "" and MARK not in why


@pytest.mark.parametrize("form", [{"text": MARK}, {"path": "secrets/llm.auth"}])
def test_nothing_writes_a_new_form_yet(home, form):
    """TST-CF: a value on the command line stands in the shell's history; the user writes these forms by hand."""
    with pytest.raises(settings.Refused) as refused:
        settings.set_user("llm.auth", form)
    assert MARK not in str(refused.value)
    done = CliRunner().invoke(main, ["config", "set", "llm.auth", json.dumps(form)])
    assert done.exit_code == 1 and MARK not in done.output and not settings.user_file().exists()


# ── TST-CG: a key in a file of its own ──────────────────────────────────────


@pytest.mark.parametrize("where", ["secrets/llm.auth", "absolute", "~/keys/stand-in"])
def test_a_key_in_a_file_of_its_own_is_read_alone(home, where):
    """TST-CG: a relative path counts from the folder of the settings file; one line end is left out."""
    at = {"secrets/llm.auth": settings.user_file().parent / "secrets" / "llm.auth", "absolute": home / "elsewhere" / "key",
          "~/keys/stand-in": home / "keys" / "stand-in"}[where]
    key_file(at)
    own({"llm": {"auth": {"path": str(at) if where == "absolute" else where}}})
    assert used() == (MARK, "") and llm.cloud_key(DEEPSEEK) == MARK
    answer, shown, got = said(home)
    assert MARK not in json.dumps(answer) + shown + got
    assert row(answer)["kept"] == "path" and row(answer)["there"] is True


def test_a_key_file_that_cannot_be_used_says_why(home, tmp_path):
    """TST-CG"""
    at = settings.user_file().parent / "secrets" / "llm.auth"
    own({"llm": {"auth": {"path": "secrets/llm.auth"}}})
    value, why = used()
    assert value == "" and "not there" in why and "secrets/llm.auth" not in why and llm.cloud_key(DEEPSEEK) == ""
    key_file(at, mode=0o644)
    value, why = used()
    assert value == "" and f"chmod 600 {at}" in why and MARK not in why
    key_file(at, text="\n")
    assert used()[0] == "" and "empty" in used()[1]
    repo = checkout(tmp_path / "repo")
    inside = key_file(repo / "key")
    own({"llm": {"auth": {"path": str(inside)}}})
    value, why = used()
    assert value == "" and "git" in why and MARK not in why


# ── TST-CH: the copies before a change ──────────────────────────────────────


def test_a_copy_holds_no_key_and_going_back_keeps_the_key_there_now(home, capfd):
    """TST-CH"""
    own({"llm": {"auth": {"text": MARK}}, "hooks": {"peers": True}})
    settings.set_user("hooks.peers", False)
    copy = backup.find(settings.COPIES) / str(settings.target()).lstrip("/")
    assert MARK not in copy.read_text() and json.loads(copy.read_text())["llm"]["auth"] == settings.REMOVED
    assert copy.stat().st_mode & 0o077 == 0
    later = MARK + "-new"
    held = json.loads(settings.user_file().read_text())
    held["llm"]["auth"] = {"text": later}
    own(held)
    backup.restore(settings.COPIES)
    back = json.loads(settings.user_file().read_text())
    assert back["hooks"]["peers"] is True and back["llm"]["auth"] == {"text": later}
    assert used() == (later, "") and os.stat(settings.target()).st_mode & 0o077 == 0
    for made in Path(backup.BACKUP_ROOT).rglob("*"):
        if made.is_file():
            assert MARK not in made.read_text(errors="ignore"), made
    assert MARK not in "".join(capfd.readouterr())


def test_going_back_to_a_copy_without_a_key_today_takes_the_removed_one_out(home):
    """TST-CH: `[secret removed]` never becomes a key."""
    own({"llm": {"auth": {"text": MARK}}})
    settings.set_user("hooks.peers", False)
    own({"hooks": {"peers": False}})
    backup.restore(settings.COPIES)
    assert "auth" not in json.loads(settings.user_file().read_text()).get("llm", {})


# ── TST-CI: walter-worker's record of each tool call ────────────────────────

RECORD = Path(__file__).resolve().parents[2] / "src" / "ww" / "analytics" / "hooks" / "record.py"


def record(tmp_path, kind, payload, out=None):
    """What record.py, the hooks' recorder, writes for one call; the recorder runs as the hooks run it."""
    out = out or tmp_path / "sessions" / "s1" / "tools.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(["python3", str(RECORD), kind, str(out.parent / ".seq"), str(out)], input=json.dumps(payload),
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return out, done.stdout


@pytest.mark.parametrize("form", ["text", "path"])
def test_the_record_of_a_tool_call_leaves_the_key_out_and_is_for_the_user_alone(home, tmp_path, form):
    """TST-CI: the key that llm.auth names is taken out of arguments and results before they are written; mode 600."""
    if form == "text":
        own({"llm": {"auth": {"text": MARK}}})
    else:
        key_file(settings.user_file().parent / "secrets" / "llm.auth")
        own({"llm": {"auth": {"path": "secrets/llm.auth"}}})
    call = {"session_id": "s1", "tool_name": "Bash", "tool_use_id": "c1", "tool_input": {"command": f"echo {MARK}", "description": MARK}}
    out, said = record(tmp_path, "before", call)
    record(tmp_path, "after", call | {"tool_response": {"stdout": f"the key is {MARK}\n"}})
    text = out.read_text()
    assert MARK not in text + said and text.count(settings.REMOVED) == 3
    assert [json.loads(line)["phase"] for line in text.splitlines()] == ["before", "after"]
    assert out.stat().st_mode & 0o777 == 0o600


def test_a_record_that_others_could_read_is_closed_and_a_broken_file_lets_the_call_through(home, tmp_path):
    """TST-CI: a record of an older version was mode 664; a settings file that is no JSON removes nothing and stops nothing."""
    out = tmp_path / "sessions" / "s1" / "tools.jsonl"
    out.parent.mkdir(parents=True)
    out.write_text("")
    out.chmod(0o664)
    settings.user_file().write_text("{ not json")
    record(tmp_path, "after", {"tool_name": "Read", "tool_response": "plain"}, out)
    assert out.stat().st_mode & 0o777 == 0o600 and json.loads(out.read_text())["result"] == "plain"


# ── TST-CJ: a value that is not used, and a key pasted in the wrong place ───


@pytest.mark.parametrize("raw", [{"text": ""}, MARK, {"txt": MARK}, {"text": MARK, "env": "X"}, {"env": MARK}, [MARK]],
                         ids=["empty text", "bare text", "wrong name", "two forms", "key as a name", "a list"])
def test_a_value_that_is_refused_does_not_send_the_shells_key(home, monkeypatch, raw):
    """TST-CJ: it may be meant for another address than llm.base_url; the reason does not repeat it."""
    own({"llm": {"auth": raw, "fallback": "deepseek"}})
    assert llm.cloud_key(DEEPSEEK) == ""
    answer, shown, got = said(home)
    assert MARK not in json.dumps(answer) + shown + got and row(answer)["there"] is not True
    monkeypatch.setattr(llm, "claude_cli", lambda: None)
    with pytest.raises(llm.ModelUnavailable) as none:
        llm.LLMClient()._build_provider_list()
    assert "llm.auth" in str(none.value) and "DEEPSEEK_API_KEY is not set" not in str(none.value) and MARK not in str(none.value)


def test_a_key_pasted_as_the_path_is_never_shown(home, monkeypatch):
    """TST-CJ: a path that leads to no file may be the key itself."""
    own({"llm": {"auth": {"path": MARK}, "fallback": "deepseek"}})
    value, why = used()
    assert value == "" and "not there" in why and MARK not in why
    answer, shown, got = said(home)
    assert MARK not in json.dumps(answer) + shown + got and "file" in row(answer)["says"]
    monkeypatch.setattr(llm, "claude_cli", lambda: None)
    with pytest.raises(llm.ModelUnavailable) as none:
        llm.LLMClient()._build_provider_list()
    assert MARK not in str(none.value)


@pytest.mark.parametrize("form", ["text", "path"])
def test_what_a_copy_holds_in_place_of_a_key_is_never_used_as_one(home, form):
    """TST-CJ: a copy that the user put back by hand holds `[secret removed]`."""
    if form == "text":
        own({"llm": {"auth": {"text": settings.REMOVED}}})
    else:
        key_file(home / "key", text=settings.REMOVED + "\n")
        own({"llm": {"auth": {"path": str(home / "key")}}})
    value, why = used()
    assert value == "" and "copy" in why and llm.cloud_key(DEEPSEEK) == ""


# ── TST-CK: what a key file may be ──────────────────────────────────────────


def test_a_key_file_is_a_plain_file_of_a_key_alone(home):
    """TST-CK: a folder gets no chmod advice; a file that holds more than a key is not read; spaces around are left out."""
    at = home / "keys"
    at.mkdir(mode=0o755)
    own({"llm": {"auth": {"path": str(at)}}})
    value, why = used()
    assert value == "" and "plain file" in why and "chmod" not in why
    key_file(at / "big", text="x" * 100_000)
    own({"llm": {"auth": {"path": str(at / "big")}}})
    assert used()[0] == "" and "more than" in used()[1]
    key_file(at / "short", text="abc\n")
    own({"llm": {"auth": {"path": str(at / "short")}}})
    assert used()[0] == "" and "16" in used()[1]
    key_file(at / "spaced", text=f"  {MARK} \r\n\n")
    own({"llm": {"auth": {"path": str(at / "spaced")}}})
    assert used() == (MARK, "")


def test_a_pipe_as_the_key_file_does_not_hang(home):
    """TST-CK: opening a pipe that nobody writes waits for ever; the page would hang."""
    import threading

    pipe = home / "pipe"
    os.mkfifo(pipe, 0o600)
    own({"llm": {"auth": {"path": str(pipe)}}})
    got = []
    reader = threading.Thread(target=lambda: got.append(used()), daemon=True)
    reader.start()
    reader.join(5)
    if reader.is_alive():  # free the thread, then fail
        with open(os.open(pipe, os.O_WRONLY | os.O_NONBLOCK), "w"):
            pass
        pytest.fail("reading the key file waited for a pipe")
    assert got[0][0] == "" and "plain file" in got[0][1]


# ── TST-CL: copies and going back to one ────────────────────────────────────


@pytest.mark.parametrize("raw", [MARK, {"env": MARK}, {"txt": MARK}, {"text": MARK, "more": 1}, [MARK], {"path": MARK}],
                         ids=["bare text", "key as a name", "wrong name", "two fields", "a list", "a path"])
def test_a_copy_holds_no_key_in_any_shape(home, raw):
    """TST-CL: allowed or not; of the password as well."""
    own({"llm": {"auth": raw}, "dashboard": {"password": {"text": MARK}}})
    settings.set_user("hooks.peers", False)
    copy = backup.find(settings.COPIES) / str(settings.target()).lstrip("/")
    assert MARK not in copy.read_text() and copy.stat().st_mode & 0o777 == 0o600


def test_a_copy_is_written_without_the_key_from_the_start(home, monkeypatch):
    """TST-CL: a copy of the whole file that is then cleaned holds the key for a moment, and with the file's mode."""
    own({"llm": {"auth": {"text": MARK}}}, mode=0o600)
    whole = []
    monkeypatch.setattr(backup.shutil, "copy2", lambda src, dst, **kw: whole.append(src))
    settings.set_user("hooks.peers", False)
    assert all(Path(src).resolve() != settings.target() for src in whole)


def test_going_back_keeps_the_file_closed_and_a_key_that_no_copy_has(home, capfd):
    """TST-CL: a key added after the copy is in no copy; the copy of an older version was mode 664."""
    own({"hooks": {"peers": True}})
    settings.set_user("hooks.peers", False)
    copy = backup.find(settings.COPIES) / str(settings.target()).lstrip("/")
    copy.chmod(0o664)
    own({"hooks": {"peers": False}, "llm": {"auth": {"text": MARK}}})
    backup.restore(settings.COPIES)
    back = json.loads(settings.user_file().read_text())
    assert back["hooks"]["peers"] is True and back["llm"]["auth"] == {"text": MARK}
    assert settings.target().stat().st_mode & 0o777 == 0o600
    printed = "".join(capfd.readouterr())
    assert "llm.auth" in printed and MARK not in printed


@pytest.mark.parametrize("flat", [True, False], ids=["flat name", "in sections"])
def test_going_back_to_a_copy_with_a_reference_keeps_todays_key_in_its_place_and_says_so(home, capfd, flat):
    """TST-CL: the copy names a variable, the file holds a key as text now; the flat name "llm.auth" stays flat."""
    def shaped(value):
        return {"llm.auth": value} if flat else {"llm": {"auth": value}}
    own(shaped({"env": "A_VARIABLE"}) | {"hooks": {"peers": True}})
    settings.set_user("hooks.peers", False)
    held = json.loads(settings.user_file().read_text())
    own({**held, **shaped({"text": MARK})})
    backup.restore(settings.COPIES)
    back = json.loads(settings.user_file().read_text())
    assert back["hooks"]["peers"] is True and (back["llm.auth"] if flat else back["llm"]["auth"]) == {"text": MARK}
    printed = "".join(capfd.readouterr())
    assert "llm.auth stays" in printed and MARK not in printed


def test_going_back_to_a_copy_that_had_a_key_says_that_todays_stays(home, capfd):
    """TST-CL: the copy's key was removed; the one there now, another, stays, and the restore says so."""
    own({"llm": {"auth": {"text": MARK}}, "hooks": {"peers": True}})
    settings.set_user("hooks.peers", False)
    own({"llm": {"auth": {"text": MARK + "-new"}}, "hooks": {"peers": False}})
    backup.restore(settings.COPIES)
    assert json.loads(settings.user_file().read_text())["llm"]["auth"] == {"text": MARK + "-new"}
    printed = "".join(capfd.readouterr())
    assert "llm.auth stays" in printed and MARK not in printed
