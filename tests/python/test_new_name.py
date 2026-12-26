"""TST-Z of walter-worker: what an earlier version installed runs `ww` after an upgrade (cicidi/agent-job-tracker#157)."""
import json
import subprocess
import sys

import pytest
from click.testing import CliRunner

from coworker import backup, cli, migrate, service, tmux_block
from coworker.analytics import lookups

OLD_LINE = {"type": "command", "command": "~/.coworker/bin/coworker statusline draw", "padding": 1}


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    (folder / ".coworker/bin").mkdir(parents=True)
    (folder / ".coworker/bin/ww").touch(0o755)
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(backup, "BACKUP_ROOT", tmp_path / "backups")
    monkeypatch.setattr(service, "_run", lambda cmd, check=True: subprocess.CompletedProcess(cmd, 0, "", ""))
    return folder


def settings(home, line):
    path = home / ".claude/settings.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"model": "x", "statusLine": line}))
    return path


def names():
    said = CliRunner().invoke(cli.main, ["migrate", "names"])
    assert said.exit_code == 0, said.output
    return said.output


def test_the_status_line_the_service_and_tmux_run_ww(home):
    at = settings(home, OLD_LINE)
    unit = service.systemd_dir(home) / service.SD_DASHBOARD
    unit.parent.mkdir(parents=True)
    unit.write_text(f"[Service]\nEnvironment=MINE=1\nExecStart={home}/.coworker/bin/coworker analytics dashboard\n")
    conf = tmux_block.folder(home) / "tmux.conf"
    conf.parent.mkdir(parents=True)
    conf.write_text("run ~/.coworker/bin/coworker tmux note\n")
    tmux_block.save_kept(home, {})
    said = names()
    assert json.loads(at.read_text()) == {"model": "x", "statusLine": {**OLD_LINE, "command": migrate.DRAW}}
    assert unit.read_text() == f"[Service]\nEnvironment=MINE=1\nExecStart={home}/.coworker/bin/ww analytics dashboard\n"
    assert conf.read_bytes() == (tmux_block.SHIPPED / "tmux.conf").read_bytes() and b"bin/coworker" not in conf.read_bytes()
    assert str(at) in said and str(unit) in said and str(conf) in said
    assert [json.loads(p.read_text())["statusLine"] for p in backup.BACKUP_ROOT.rglob("*settings.json*")] == [OLD_LINE]
    assert names() == "Nothing runs the old name.\n"


def test_what_is_the_users_own_stays(home):
    at = settings(home, {"type": "command", "command": "~/my-line.sh"})
    before = at.read_bytes()
    assert names() == "Nothing runs the old name.\n"
    assert at.read_bytes() == before and not tmux_block.folder(home).exists()


def test_a_build_without_ww_changes_nothing(home):
    at = settings(home, OLD_LINE)
    (home / ".coworker/bin/ww").unlink()
    assert names() == "Nothing runs the old name.\n"
    assert json.loads(at.read_text())["statusLine"] == OLD_LINE


def test_the_line_under_the_old_name_is_still_known_as_ours():
    assert migrate.draws_status_line({"statusLine": OLD_LINE})
    assert migrate.draws_status_line({"statusLine": {"command": migrate.DRAW}})
    assert not migrate.draws_status_line({"statusLine": {"command": "coworker-line"}})


@pytest.mark.parametrize("person", [True, False])
def test_the_old_name_tells_a_person_and_no_hook(monkeypatch, capsys, person):
    monkeypatch.setattr(cli, "main", lambda: print("the answer"))
    monkeypatch.setattr(sys.stderr, "isatty", lambda: person, raising=False)
    cli.old_name()
    out, err = capsys.readouterr()
    assert out == "the answer\n"
    assert ("is called ww now" in err) is person and (person or not err)


@pytest.mark.parametrize("name", ["ww", "coworker"])
def test_a_question_to_the_memory_counts_under_both_names(name):
    call = {"command": f"cd /x && {name} memory search 'tmux restore' --project shop"}
    assert lookups.questions("Bash", call) == ["tmux restore"]
    assert lookups.searched_in("Bash", call) == ["shop"]
