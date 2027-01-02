"""on-notification.sh: a desktop notification when Claude is waiting for the user.

The user often runs several sessions at once (two or more in about half of the
active 10-minute windows, up to ten), and nothing told them which one was
waiting. The hook hands the notifier the folder name and Claude's message.
"""
import json
import os
import stat
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "src" / "ww" / "analytics" / "hooks" / "on-notification.sh"


def _fake_bin(tmp_path: Path) -> tuple[Path, Path]:
    """A PATH dir with a notify-send that records its arguments, one per line."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = tmp_path / "notify.log"
    script = bindir / "notify-send"
    script.write_text(f'#!/bin/sh\nfor a in "$@"; do printf "%s\\n" "$a"; done >> "{log}"\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    # The hooks do nothing until ~/.ww/bin/coworker exists (install-and-uninstall DSGN-B);
    # each test's HOME is tmp_path.
    coworker = tmp_path / ".ww" / "bin" / "coworker"
    coworker.parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / ".ww" / ".walter-worker").touch()
    coworker.write_text("#!/bin/sh\nexit 0\n")
    coworker.chmod(coworker.stat().st_mode | stat.S_IEXEC)
    return bindir, log


def _run(payload: dict, home: Path, path: str, **extra) -> subprocess.CompletedProcess:
    env = {**os.environ, "HOME": str(home), "PATH": path, **extra}
    for k in ("WW_NOTIFY", "TMUX", "TERM_PROGRAM"):
        if k not in extra:
            env.pop(k, None)
    return subprocess.run(
        ["/bin/bash", str(HOOK)], input=json.dumps(payload), text=True,
        env=env, capture_output=True, timeout=30,
    )


def _payload(**kw) -> dict:
    return {"session_id": "s1", "hook_event_name": "Notification",
            "cwd": "/home/u/project/stock", "message": "Claude needs your permission to use Bash",
            "notification_type": "permission_prompt", **kw}


def test_notifies_with_folder_and_message(tmp_path):
    bindir, log = _fake_bin(tmp_path)
    proc = _run(_payload(), tmp_path, f"{bindir}:/usr/bin:/bin")
    assert proc.returncode == 0, proc.stderr
    args = log.read_text().splitlines()
    assert any("stock" in a for a in args), args
    assert "Claude needs your permission to use Bash" in args


def test_message_with_shell_characters_arrives_unchanged(tmp_path):
    bindir, log = _fake_bin(tmp_path)
    msg = 'say "hi" $(touch pwned) `id` ; done'
    _run(_payload(message=msg), tmp_path, f"{bindir}:/usr/bin:/bin")
    assert msg in log.read_text().splitlines()
    assert not (tmp_path / "pwned").exists()


def test_off_switch_file_silences_it(tmp_path):
    bindir, log = _fake_bin(tmp_path)
    off = tmp_path / ".ww" / "notify-off"
    off.parent.mkdir(parents=True, exist_ok=True)
    off.touch()
    proc = _run(_payload(), tmp_path, f"{bindir}:/usr/bin:/bin")
    assert proc.returncode == 0
    assert not log.exists()


def test_the_settings_file_silences_it(tmp_path):
    """hooks.notify in walter-worker.json (ww/settings.py); the variable, when set, is asked first."""
    bindir, log = _fake_bin(tmp_path)
    file = tmp_path / ".ww" / "walter-worker.json"
    file.write_text(json.dumps({"hooks": {"notify": False}}))
    path = f"{bindir}:/usr/bin:/bin"
    assert _run(_payload(), tmp_path, path, WW_CONFIG=str(file)).returncode == 0
    assert not log.exists()
    assert _run(_payload(), tmp_path, path, WW_CONFIG=str(file), WW_NOTIFY="1").returncode == 0
    assert log.exists()


def test_env_switch_silences_it(tmp_path):
    bindir, log = _fake_bin(tmp_path)
    env = {**os.environ, "HOME": str(tmp_path), "PATH": f"{bindir}:/usr/bin:/bin", "WW_NOTIFY": "0"}
    subprocess.run(["/bin/bash", str(HOOK)], input=json.dumps(_payload()), text=True,
                   env=env, capture_output=True, timeout=30)
    assert not log.exists()


def test_no_notifier_installed_is_silent_success(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    # python3 must stay reachable; give only a dir holding a python3 link.
    os.symlink("/usr/bin/python3", empty / "python3")
    proc = _run(_payload(), tmp_path, str(empty))
    assert proc.returncode == 0
    assert proc.stdout == "" and proc.stderr == ""


def test_bad_json_is_silent_success(tmp_path):
    bindir, log = _fake_bin(tmp_path)
    env = {**os.environ, "HOME": str(tmp_path), "PATH": f"{bindir}:/usr/bin:/bin"}
    proc = subprocess.run(["/bin/bash", str(HOOK)], input="not json", text=True,
                          env=env, capture_output=True, timeout=30)
    assert proc.returncode == 0


def test_second_alert_within_cooldown_is_dropped(tmp_path):
    bindir, log = _fake_bin(tmp_path)
    path = f"{bindir}:/usr/bin:/bin"
    _run(_payload(), tmp_path, path)
    _run(_payload(message="second"), tmp_path, path)
    assert "second" not in log.read_text().splitlines()
    _run(_payload(session_id="other", message="other session"), tmp_path, path)
    assert "other session" in log.read_text().splitlines()


def test_terminal_with_its_own_alerts_is_skipped(tmp_path):
    bindir, log = _fake_bin(tmp_path)
    _run(_payload(), tmp_path, f"{bindir}:/usr/bin:/bin", TERM_PROGRAM="ghostty")
    assert not log.exists()


def test_title_names_the_tmux_session(tmp_path):
    bindir, log = _fake_bin(tmp_path)
    tmux = bindir / "tmux"
    tmux.write_text("#!/bin/sh\necho stock-main\n")
    tmux.chmod(0o755)
    _run(_payload(), tmp_path, f"{bindir}:/usr/bin:/bin", TMUX="/tmp/tmux-1/default,1,0")
    assert any("stock-main" in a for a in log.read_text().splitlines())


def test_a_permission_codex_asks_for_is_told_without_its_command(tmp_path):
    bindir, log = _fake_bin(tmp_path)
    ask = {"session_id": "c1", "hook_event_name": "PermissionRequest", "cwd": "/home/u/project/stock", "turn_id": "t1", "tool_name": "Bash"}
    proc = _run({**ask, "tool_input": {"command": "rm secret"}}, tmp_path, f"{bindir}:/usr/bin:/bin")
    assert proc.returncode == 0 and proc.stdout == ""  # an answer would decide for the user
    assert log.read_text().splitlines() == ["--app-name=Codex", "Codex · stock", "Codex asks before it uses Bash"]
    _run({**ask, "session_id": "c2", "tool_input": {"command": "x", "description": "It needs the network"}}, tmp_path, f"{bindir}:/usr/bin:/bin")
    assert log.read_text().splitlines()[-1] == "It needs the network"


def test_concurrent_codex_permission_requests_share_one_alert(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    bindir, log = _fake_bin(tmp_path)
    # Hold both hooks at the directory creation before either can write a stamp.
    mkdir = bindir / "mkdir"
    mkdir.write_text("""#!/bin/sh
case "$2" in
    */notify)
        touch "$HOME/ready-$$"
        i=0
        while [ "$i" -lt 100 ]; do
            i=$((i + 1))
            [ "$(ls "$HOME"/ready-* | wc -l)" -ge 2 ] && break
            sleep 0.01
        done ;;
esac
exec /bin/mkdir "$@"
""")
    mkdir.chmod(0o755)
    payload = _payload(hook_event_name="PermissionRequest", turn_id="t1", tool_name="Bash")
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(_run, payload, tmp_path, f"{bindir}:/usr/bin:/bin") for _ in range(2)]
        for job in jobs:
            result = job.result()
            assert result.returncode == 0 and result.stdout == result.stderr == ""
    assert log.read_text().splitlines().count("--app-name=Codex") == 1
