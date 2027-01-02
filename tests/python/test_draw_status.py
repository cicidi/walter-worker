"""`ww statusline draw | on | off`: the status line walter-worker ships (PRD 2026-12-23 P2-3)."""
import json
import os
import re
import subprocess

import pytest
from click.testing import CliRunner

from ww import backup, places
from ww.analytics import draw_status
from ww.cli import main
from ww.migrate import draw_command


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    (folder / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(folder))
    places.mkdir(folder / ".ww/bin")
    (folder / ".ww/bin/ww").touch(0o755)
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("TMUX", raising=False)
    monkeypatch.setattr(backup, "BACKUP_ROOT", tmp_path / "backups")
    return folder


def told(folder, **more):
    return {"session_id": "abc-123", "prompt_id": "p1", "session_name": "demo",
            "model": {"id": "claude-x[1m]", "display_name": "Model X"}, "effort": {"level": "high"},
            "cost": {"total_cost_usd": 1.5, "total_duration_ms": 3_700_000, "total_api_duration_ms": 4000,
                     "total_lines_added": 7, "total_lines_removed": 2},
            "context_window": {"total_input_tokens": 262_144, "context_window_size": 200_000},
            "workspace": {"current_dir": str(folder)}, **more}


def draw(data):
    text = data if isinstance(data, str) else json.dumps(data)
    said = CliRunner().invoke(main, ["statusline", "draw"], input=text)
    assert said.exit_code == 0, said.output
    return re.sub(r"\033\[[0-9;]*m", "", said.output)


def test_it_draws_the_session_and_keeps_the_figures(home, tmp_path):
    folder = tmp_path / "shop"
    folder.mkdir()
    (folder / "CLAUDE.local.md").write_text(
        "<!-- FEATURE:theirs START -->\n<!-- FEATURE:theirs END -->\n<!-- WW-FEATURE:mine START -->\n<!-- WW-FEATURE:mine END -->\n")
    said = draw(told(folder))
    for part in ("project path: ", "feature: mine", "model: Model X", "effort: high", "█████░░░░░░░░░░░░░░░ 25%", "cost: $1.50",
                 "turns: 1", "elapsed: 1h1m", "avg_api: 4.0s", "claude_change: +7/-2", "session name: demo      session ID: abc-123"):
        assert part in said, part
    kept = json.loads((home / ".ww/analytics/status/abc-123.json").read_text())
    assert (kept["cost"], kept["window"]) == (1.5, 1_048_576)


def test_a_turn_is_counted_once_for_each_prompt(home, tmp_path):
    transcript = tmp_path / "t.jsonl"
    transcript.write_text('{"type":"user","timestamp":"2026-01-01T10:00:00Z"}\n{"type":"user","toolUseResult":1}\n{"type":"user"}\n')
    for prompt, count in (("p1", 2), ("p1", 2), ("p2", 3)):
        assert f"turns: {count}" in draw(told(tmp_path, prompt_id=prompt, transcript_path=str(transcript)))


def test_a_stopped_turn_is_not_counted_as_one_more(home, tmp_path):
    transcript = tmp_path / "t.jsonl"
    said = ["fix it", "[Request interrupted by user]", "[Request interrupted by user for tool use]", 'why "[Request interrupted by user]"?']
    transcript.write_text("".join(json.dumps({"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": t}]}},
                                             separators=(",", ":")) + "\n" for t in said))
    assert "turns: 2" in draw(told(tmp_path, transcript_path=str(transcript)))


def test_another_model_behind_the_router_is_priced_at_its_own_rate(tmp_path):
    transcript = tmp_path / "t.jsonl"
    use = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    data = {"cost": {"total_cost_usd": 90}, "transcript_path": str(transcript)}
    transcript.write_text(json.dumps({"message": {"model": "deepseek-v4-flash", "usage": use}}) + "\nnot json \"usage\"\n")
    assert draw_status.real_cost(data) == pytest.approx(0.42)
    transcript.write_text(json.dumps({"message": {"model": "claude-x", "usage": use}, "note": {"model": "glm"}}) + "\n")
    assert draw_status.real_cost(data) == 90, "only Claude answered, so Claude Code's own figure stands"
    assert draw_status.real_cost({**data, "transcript_path": str(tmp_path / "none")}) == 90
    # One reply stands on a line for each of its parts, and each line repeats its usage.
    said = [json.dumps({"message": {"id": reply, "model": "deepseek-v4-flash", "usage": use}}) + "\n" for reply in "aaab"]
    transcript.write_text("".join(said))
    assert draw_status.real_cost(data) == pytest.approx(0.84)


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], check=True,
                   capture_output=True)


def test_no_control_character_of_a_name_or_a_commit_reaches_the_terminal(home, tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "fix \033]0;TITLE\007 \033[2J it")
    said = draw(told(tmp_path, session_name="a\033[2Jb\nc\x9bd"))
    assert not re.search(r"[\x00-\x09\x0b-\x1f\x7f-\x9f]", said) and "session name: a [2Jb c d" in said
    assert "last_commit: fix  ]0;TITLE" in said


def test_drawing_does_not_write_the_index_of_git(home, tmp_path):
    (tmp_path / "a").write_text("a\n")
    git(tmp_path, "init", "-q")
    (tmp_path / ".git/info/exclude").write_text("home\n")
    git(tmp_path, "add", "a")
    git(tmp_path, "commit", "-q", "-m", "a")
    os.utime(tmp_path / "a", (1, 1))
    before = (tmp_path / ".git/index").read_bytes()
    assert "local_change: clean" in draw(told(tmp_path))
    assert (tmp_path / ".git/index").read_bytes() == before
    (tmp_path / "a").write_text("a\nb\n")
    assert "local_change: 1 file +1/-0" in draw(told(tmp_path))


@pytest.mark.parametrize("model, reported, size", [
    ("claude-x", 200_000, 200_000), ("claude-x", 1_000_000, 1_000_000), ("glm-5", 200_000, 1_048_576),
    ("anthropic/claude-ccr-1[2m]", 200_000, 2_097_152)])
def test_the_window_is_the_models_own(model, reported, size):
    assert draw_status.window({"model": {"id": model}, "context_window": {"context_window_size": reported}}) == size


def test_a_narrow_terminal_gets_more_lines_and_no_item_is_split(home, tmp_path, monkeypatch):
    monkeypatch.setenv("COLUMNS", "50")
    lines = draw(told(tmp_path)).splitlines()
    assert len(lines) > 4 and sum("cost: $1.50" in line for line in lines) == 1


@pytest.mark.parametrize("text", ["", "not json", "[]", "{}", '{"cost": "x", "model": 7, "workspace": null}'])
def test_it_never_fails(home, text):
    draw(text)


def settings(home):
    return json.loads((home / ".claude/settings.json").read_text())


def test_on_and_off_change_only_the_status_line(home, tmp_path):
    (home / ".claude/settings.json").write_text('{"model": "x"}')
    said = CliRunner().invoke(main, ["statusline", "on"])
    assert said.exit_code == 0 and settings(home)["statusLine"]["command"] == draw_command()
    assert list((tmp_path / "backups").rglob("settings.json"))
    assert "already" in CliRunner().invoke(main, ["statusline", "on"]).output
    CliRunner().invoke(main, ["statusline", "off"])
    assert settings(home) == {"model": "x"}


def test_on_has_the_line_drawn_again_every_five_seconds(home):
    CliRunner().invoke(main, ["statusline", "on"])
    assert settings(home)["statusLine"]["refreshInterval"] == 5
    for held, after in ((None, 5), (30, 30)):  # one set before the interval was, and one the user chose
        line = {"type": "command", "command": draw_command(), "padding": 2} | ({"refreshInterval": held} if held else {})
        (home / ".claude/settings.json").write_text(json.dumps({"statusLine": line}))
        assert CliRunner().invoke(main, ["statusline", "on"]).exit_code == 0
        assert settings(home)["statusLine"] == line | {"refreshInterval": after}


def test_the_users_own_status_line_is_kept_unless_it_is_replaced_by_name(home):
    own = {"statusLine": {"type": "command", "command": "bash mine.sh"}}
    (home / ".claude/settings.json").write_text(json.dumps(own))
    assert CliRunner().invoke(main, ["statusline", "on"]).exit_code == 1
    CliRunner().invoke(main, ["statusline", "off"])
    assert settings(home) == own
    before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    said = CliRunner().invoke(main, ["statusline", "on", "--replace", "--dry-run"]).output
    assert "would be switched on" in said and "bin/ww statusline draw" in said and "Nothing was changed." in said
    assert {p: p.read_bytes() for p in home.rglob("*") if p.is_file()} == before
    CliRunner().invoke(main, ["statusline", "on", "--replace"])
    assert settings(home)["statusLine"]["command"] == draw_command()


def test_settings_that_cannot_be_read_are_not_changed(home):
    (home / ".claude/settings.json").write_text("{broken")
    assert CliRunner().invoke(main, ["statusline", "on"]).exit_code == 1
    assert (home / ".claude/settings.json").read_text() == "{broken"


def test_purge_asks_to_switch_it_off_first(home):
    from ww import purge

    CliRunner().invoke(main, ["statusline", "on"])
    assert purge.blockers(home) == ["ww statusline off"]


def test_on_needs_the_command_it_sets(home):
    (home / ".ww/bin/ww").unlink()
    (home / ".claude/settings.json").write_text('{"statusLine": {"command": "mine"}}')
    said = CliRunner().invoke(main, ["statusline", "on", "--replace"])
    assert said.exit_code == 1 and settings(home) == {"statusLine": {"command": "mine"}}


def test_the_order_of_the_words_does_not_matter_and_an_unknown_one_is_refused(home):
    assert CliRunner().invoke(main, ["statusline", "--replace", "on"]).exit_code == 0
    assert settings(home)["statusLine"]["command"] == draw_command()
    assert CliRunner().invoke(main, ["statusline", "ON"]).exit_code == 2


def test_a_commit_message_in_another_encoding_does_not_take_the_line_away(home, tmp_path):
    import subprocess

    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    run = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*run, "commit", "-q", "--allow-empty", "-m", "\u4e2d\u6587"], check=True)
    subprocess.run([*run, "config", "i18n.logOutputEncoding", "GBK"], check=True)
    assert "project path: " in draw(told(repo)) and "/repo " in draw(told(repo)) and "folder:" not in draw(told(repo))
    (repo / "docs").mkdir()
    assert "/repo " in (inside := draw(told(repo / "docs"))) and "/repo/docs" in inside.split("folder:")[1]


def test_a_slow_git_does_not_hold_the_line_up(home, tmp_path, monkeypatch):
    import time

    slow = tmp_path / "bin"
    slow.mkdir()
    (slow / "git").write_text("#!/bin/sh\nexec sleep 5\n")
    (slow / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{slow}:/usr/bin:/bin")
    monkeypatch.setattr(draw_status, "GIT_SECONDS", 0.3)
    began = time.monotonic()
    assert "model: Model X" in draw(told(tmp_path))
    assert time.monotonic() - began < 3


def test_half_a_surrogate_in_the_session_name_is_drawn(home, tmp_path):
    assert "session name:" in draw(told(tmp_path, session_name="a\ud800"))


def test_it_names_the_walter_worker_that_is_installed(home, tmp_path):
    assert "walter-worker:" not in draw(told(tmp_path))  # not built by the installer
    build = home / ".ww/build.json"
    for broken in ("no json", "[]", '{"commit": null, "built_at": "2026-12-26T12:00:00+00:00"}', '{"commit": "352aff046e23", "built_at": 3}'):
        build.write_text(broken)
        said = draw(told(tmp_path))
        assert "session name: demo" in said and "walter-worker:" not in said
    build.write_text('{"commit": "352aff046e23b07991b5a534b1651a06767d522d", "built_at": "2026-12-26T12:00:00+00:00"}')
    assert re.search(r"walter-worker: 352aff0 12-2[67]", draw(told(tmp_path)))


def test_it_shows_the_pr_mode_and_what_set_it(home, tmp_path, monkeypatch):
    monkeypatch.setattr(draw_status.pr_mode.feature_gate, "HOME", str(home))
    folder = tmp_path / "shop"
    (folder / ".git").mkdir(parents=True)
    (folder / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    assert "PR:" not in draw(told(folder)), "a repo outside the catalog is not checked"
    (home / ".ww/project.yaml").write_text(f"projects:\n- name: shop\n  local_path: {folder}\n")
    assert "PR: auto (default)" in draw(told(folder))
    kept = home / ".ww/analytics/sessions/abc-123/pr-mode"
    kept.parent.mkdir(parents=True)
    kept.write_text("ask\n")
    assert "PR: ask (session)" in draw(told(folder))


def test_it_says_whether_the_session_is_a_lead(home, tmp_path):
    from ww.analytics.db import init_db

    assert "Agent Lead: false" in draw(told(tmp_path)), "without a store"
    assert "Agent Lead: true" in draw(told(tmp_path, session_name="shop-lead"))
    conn = init_db()
    add = "INSERT INTO sessions (id, ide, created_at, team, agent_name, lead_session) VALUES (?, 'claude-code', '2026-12-28', ?, 'page', ?)"
    conn.execute(add, ("m1", "session-other", "another"))
    conn.commit()
    assert "Agent Lead: false" in draw(told(tmp_path))
    conn.execute(add, ("m2", "session-old", "abc-123"))
    conn.commit()
    assert "Agent Lead: true" in draw(told(tmp_path)), "it has a teammate"
    assert "Agent Lead: false" in draw(told(tmp_path, session_id="m2")), "a teammate is no lead"
    mark = home / ".ww/analytics/sessions/s9/lead"
    mark.parent.mkdir(parents=True)
    mark.touch()
    assert "Agent Lead: true" in draw(told(tmp_path, session_id="s9")), "it used a skill of a lead"


def test_the_status_line_says_when_the_private_context_was_not_loaded(home, tmp_path):
    """walter-worker TST-AV."""
    folder = tmp_path / "shop"
    folder.mkdir()
    (folder / "CLAUDE.local.md").write_text("old\n")
    assert "private context not loaded" not in draw(told(folder)), "Claude Code reads the old name itself"
    (folder / "AGENTS.local.md").write_text("new\n")
    assert "private context not loaded" in draw(told(folder))
    sessions = home / ".ww/analytics/sessions/abc-123"
    sessions.mkdir(parents=True, exist_ok=True)
    for part in ("own", "above"):
        (sessions / f"private-{part}").touch()
    assert "private context not loaded" not in draw(told(folder))
    (sessions / "private-own").write_text(f"?{folder}/AGENTS.local.md\n")  # git gave no answer
    assert "private context not loaded" in draw(told(folder))


def test_codex_terminal_status_uses_shared_checkout_and_native_context(home, tmp_path, monkeypatch):
    repo = tmp_path / "shared"
    subprocess.run(["git", "init", "-q", "-b", "parity", str(repo)], check=True)
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    tracked = repo / "tracked.txt"
    tracked.write_text("original\n")
    subprocess.run([*git, "add", "tracked.txt"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "baseline"], check=True)
    tracked.write_text("staged\n")
    subprocess.run([*git, "add", "tracked.txt"], check=True)
    tracked.write_text("unstaged\n")
    (repo / "CLAUDE.local.md").write_text("<!-- FEATURE:parity START -->\n<!-- FEATURE:parity END -->\n")
    sid = "parity-codex"
    profile = home / ".codex"
    monkeypatch.setenv("CODEX_HOME", str(profile))
    monkeypatch.setenv("CODEX_THREAD_ID", sid)
    profile.mkdir()
    config = profile / "config.toml"
    config.write_text('[tui]\nstatus_line = ["model-with-reasoning"]\n')
    session = profile / "sessions/2026/12/31" / f"rollout-test-{sid}.jsonl"
    session.parent.mkdir(parents=True)
    events = [
        {"type": "session_meta", "payload": {"id": sid, "cwd": str(repo)}},
        {"type": "turn_context", "payload": {"model": "gpt-test", "effort": "high"}},
        {"type": "event_msg", "payload": {"type": "token_count", "info": {
            "model_context_window": 100, "last_token_usage": {"input_tokens": 27},
        }}},
    ]
    session.write_text("".join(json.dumps(event) + "\n" for event in events))
    mode = home / ".ww/analytics/sessions" / sid / "pr-mode"
    mode.parent.mkdir(parents=True)
    mode.write_text("ask")
    before = config.read_bytes()
    got = CliRunner().invoke(main, ["statusline", "codex"])
    assert got.exit_code == 0, got.output
    for fragment in ("feature: parity", "branch: parity", "PR: ask (session)", "baseline",
                     "1 staged, 1 unstaged, 1 untracked", "model: gpt-test", "27%",
                     "cost: unknown", "Agent Lead: unsupported in Codex"):
        assert fragment in got.output, fragment
    claude = draw(told(repo, session_id=sid))
    assert "feature: parity" in claude and "branch: parity" in claude and "PR: ask (session)" in claude
    assert config.read_bytes() == before
