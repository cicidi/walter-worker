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
    assert value == "" and "secrets/llm.auth" in why and llm.cloud_key(DEEPSEEK) == ""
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
    assert MARK not in copy.read_text() and json.loads(copy.read_text())["llm"]["auth"] == {"text": "[secret removed]"}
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
