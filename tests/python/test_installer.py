"""The coworker installer (DSGN-B): TST-D, TST-T and what TST-C can check here.

Every test runs in a temporary HOME with a fake `uv` that imitates `uv tool install`
(and runs `uv run ... python ARGS` with this machine's python3).
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from ww import codex_rule, installer, places
from ww.cli import main as cli_main

REPO = Path(__file__).resolve().parents[2]
INSTALLER = REPO / "src" / "ww" / "installer.py"
ENTRY = REPO / "setup" / "coworker-installer.sh"

FAKE_UV = r"""#!/bin/sh
echo "$*" >> "$FAKE_UV_LOG"
if [ "$1" = run ]; then
  while [ "$1" != python ]; do shift; done
  shift
  exec "$FAKE_PYTHON" "$@"
fi
[ -n "${FAKE_UV_SLEEP:-}" ] && sleep "$FAKE_UV_SLEEP"
if [ -n "${FAKE_UV_FAIL:-}" ]; then echo "error: network unreachable"; exit 2; fi
for last in "$@"; do :; done
venv="$UV_TOOL_DIR/walter-worker/bin"
mkdir -p "$venv" "$UV_TOOL_BIN_DIR"
printf '#!/bin/sh\n[ -n "$FAKE_COWORKER_LOG" ] && echo "$*" >> "$FAKE_COWORKER_LOG"\n[ -n "$FAKE_COWORKER_FAIL" ] && exit 3\necho "coworker from %s"\n' "${last#*@ }" > "$venv/coworker"
chmod +x "$venv/coworker"
ln -s "$FAKE_PYTHON" "$venv/python"
ln -s "$venv/coworker" "$UV_TOOL_BIN_DIR/coworker"
# pyproject.toml names ww as a second entry point; FAKE_UV_NO_SHORT imitates a source from before that.
if [ -z "${FAKE_UV_NO_SHORT:-}" ]; then
  cp "$venv/coworker" "$venv/ww"
  ln -s "$venv/ww" "$UV_TOOL_BIN_DIR/ww"
fi
"""


def make_source(path: Path, text: str = "v1") -> Path:
    (path / "src" / "ww").mkdir(parents=True, exist_ok=True)
    (path / "pyproject.toml").write_text('[project]\nname = "walter-worker"\n')
    (path / "src" / "ww" / "__init__.py").write_text(f"VERSION = {text!r}\n")
    return path


def set_installed(home: Path, install_path: Path, sha: str | None = "sha-installed") -> None:
    f = home / ".claude" / "plugins" / "installed_plugins.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    entry = {"scope": "user", "installPath": str(install_path), "version": "x"}
    if sha:
        entry["gitCommitSha"] = sha
    f.write_text(json.dumps({"version": 2, "plugins": {
        "other@market": [{"scope": "user", "installPath": "/nowhere"}],
        "walter-worker@walter-worker": [entry]}}))


@pytest.fixture(params=["new machine", "older folder"])
def env(request, tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    if request.param == "older folder":
        (home / ".coworker").mkdir()
    fakebin = tmp_path / "fakebin"
    fakebin.mkdir()
    uv = fakebin / "uv"
    uv.write_text(FAKE_UV)
    uv.chmod(0o755)
    log = tmp_path / "uv.log"
    log.touch()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{fakebin}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_UV_LOG", str(log))
    monkeypatch.setenv("FAKE_PYTHON", sys.executable)
    monkeypatch.setenv("WW_UV", str(uv))
    monkeypatch.setenv("FAKE_COWORKER_LOG", str(tmp_path / "coworker-calls.log"))
    for name in ("CLAUDE_CONFIG_DIR", "FAKE_UV_FAIL", "FAKE_UV_SLEEP", "FAKE_COWORKER_FAIL", "FAKE_UV_NO_SHORT"):
        monkeypatch.delenv(name, raising=False)

    class Env:
        pass
    e = Env()
    e.home, e.tmp, e.log, e.uv = home, tmp_path, log, uv
    e.cw = home / (".ww" if request.param == "new machine" else ".coworker")
    e.installs = lambda: [ln for ln in log.read_text().splitlines() if ln.startswith("tool install")]
    return e


def startup(e, self_root, source="startup"):
    return installer.run("plugin", e.home, session_source=source, self_root=self_root)


def run_coworker(e) -> str:
    return subprocess.run([str(e.cw / "bin" / "coworker")], capture_output=True,
                          text=True, check=True).stdout.strip()


# ── build key ────────────────────────────────────────────────────────────────

def test_build_key_follows_pyproject_and_src_only(tmp_path):
    src = make_source(tmp_path / "s")
    key = installer.build_key(src)
    (src / "docs").mkdir()
    (src / "docs" / "a.md").write_text("doc")
    (src / "tests").mkdir()
    (src / "tests" / "test_x.py").write_text("x")
    cache = src / "src" / "ww" / "__pycache__"
    cache.mkdir()
    (cache / "m.cpython-312.pyc").write_bytes(b"\0")
    (src / "src" / "walter_worker.egg-info").mkdir()
    (src / "src" / "walter_worker.egg-info" / "PKG-INFO").write_text("x")
    assert installer.build_key(src) == key
    (src / "src" / "ww" / "__init__.py").write_text("VERSION = 'v2'\n")
    assert installer.build_key(src) != key
    make_source(src)
    (src / "pyproject.toml").write_text('[project]\nname = "walter-worker"\nversion = "2"\n')
    assert installer.build_key(src) != key


# ── first install ────────────────────────────────────────────────────────────

def test_first_startup_builds_from_installed_plugin(env):
    installed = make_source(env.tmp / "cache" / "v1")
    set_installed(env.home, installed, sha="abc123")
    res = startup(env, self_root=make_source(env.tmp / "session-root", "other"))
    assert res.status == "built" and res.code == 0
    assert json.loads(res.line()) == {"status": "built"}
    build = installer.read_build(env.home)
    assert build["build_key"] == installer.build_key(installed)
    assert build["source"] == str(installed.resolve())
    assert build["commit"] == "abc123"
    assert build["editable"] is False and build["built_at"]
    assert (env.cw / "tools" / build["build"]).is_dir()
    assert run_coworker(env) == f"coworker from {installed.resolve()}"
    out = subprocess.run([str(env.cw / "bin" / "python"), "-c", "print(42)"],
                         capture_output=True, text=True, check=True).stdout
    assert out.strip() == "42"
    assert os.readlink(env.home / ".local" / "bin" / "coworker") == str(env.cw / "bin" / "coworker")
    line = env.installs()[0]
    assert "--python >=3.11" in line and "--reinstall-package walter-worker" in line
    assert line.endswith(f"walter-worker[memory] @ {installed.resolve()}")
    assert not (env.home / ".local" / "share" / "uv").exists()


def test_uv_folders_are_under_coworker(env, monkeypatch):
    seen = env.tmp / "env.txt"
    env.uv.write_text(FAKE_UV.replace(
        'for last in', 'env | grep "^UV_" | sort > "%s"\nfor last in' % seen, 1))
    installer.run("script", env.home, source=make_source(env.tmp / "src"))
    uv_env = dict(line.split("=", 1) for line in seen.read_text().splitlines())
    assert uv_env["UV_PYTHON_INSTALL_DIR"] == str(env.cw / "python")
    assert uv_env["UV_CACHE_DIR"] == str(env.cw / "cache" / "uv")
    assert uv_env["UV_TOOL_DIR"].startswith(str(env.cw / "tools") + "/")
    assert uv_env["UV_TOOL_BIN_DIR"] == uv_env["UV_TOOL_DIR"] + "/bin"
    assert uv_env["UV_PYTHON_BIN_DIR"].startswith(str(env.cw))


def test_installed_plugins_unreadable_falls_back_to_session_root(env):
    f = env.home / ".claude" / "plugins" / "installed_plugins.json"
    f.parent.mkdir(parents=True)
    f.write_text("{not json")
    root = make_source(env.tmp / "session-root")
    assert startup(env, self_root=root).status == "built"
    assert json.loads((env.cw / "build.json").read_text())["source"] == str(root.resolve())


def test_installed_plugins_respects_claude_config_dir(env, monkeypatch):
    other = env.tmp / "claude-config"
    installed = make_source(env.tmp / "cache" / "v1")
    set_installed(env.tmp / "x", installed)
    shutil.move(str(env.tmp / "x" / ".claude"), str(other))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(other))
    assert installer.installed_plugin(env.home)[0] == installed


# ── TST-D: plugin-mode rules ─────────────────────────────────────────────────

@pytest.mark.parametrize("source", ["resume", "clear", "compact", None, ""])
def test_tst_d_resume_clear_compact_never_build(env, source):
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    before = sorted(env.home.iterdir())
    res = startup(env, self_root=env.tmp, source=source)
    assert res.status == "unchanged" and res.line() is None
    assert env.installs() == [] and sorted(env.home.iterdir()) == before
    assert not env.cw.exists() or not list(env.cw.iterdir())


def test_tst_d_unchanged_key_does_nothing(env):
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    startup(env, self_root=env.tmp)
    before = (env.cw / "build.json").read_text()
    res = startup(env, self_root=env.tmp)
    assert res.status == "unchanged" and res.line() is None
    assert len(env.installs()) == 1
    assert (env.cw / "build.json").read_text() == before


def test_tst_d_older_session_does_not_rebuild_newer_rebuilds_once(env, clone):
    v1, c1 = clone
    set_installed(env.home, v1, c1)
    startup(env, self_root=v1)
    # Claude Code updates the plugin to v2; the next fresh session rebuilds once.
    v2 = make_source(env.tmp / "cache" / "v2", "v2")
    set_installed(env.home, v2, _commit(v1, "v2"))
    assert startup(env, self_root=v2).status == "built"
    assert len(env.installs()) == 2
    # An old session (its own root is v1) starting later does not put v1 back.
    assert startup(env, self_root=v1).status == "unchanged"
    assert startup(env, self_root=v2).status == "unchanged"
    assert len(env.installs()) == 2
    assert run_coworker(env) == f"coworker from {v2.resolve()}"


def test_tst_d_editable_is_never_rebuilt(env):
    checkout = make_source(env.tmp / "checkout")
    result = CliRunner().invoke(cli_main, ["self-install", "--editable", str(checkout)])
    assert result.exit_code == 0, result.output
    assert "(editable)" in result.output
    build = installer.read_build(env.home)
    assert build["editable"] is True and build["build"].endswith("-e")
    assert "--editable" in env.installs()[0]
    set_installed(env.home, make_source(env.tmp / "cache" / "v9", "v9"))
    assert startup(env, self_root=env.tmp).status == "unchanged"
    res = installer.run("script", env.home, source=make_source(env.tmp / "clone", "v10"))
    assert res.status == "unchanged" and "editable" in res.message
    assert len(env.installs()) == 1
    # Leaving editable: self-install without the flag builds a normal install.
    result = CliRunner().invoke(cli_main, ["self-install", str(checkout)])
    assert result.exit_code == 0, result.output
    assert installer.read_build(env.home)["editable"] is False


def test_previous_build_kept_older_deleted(env):
    names = []
    for n in range(3):
        src = make_source(env.tmp / "cache" / f"v{n}", f"v{n}")
        assert installer.run("install", env.home, source=src).status == "built"
        names.append(json.loads((env.cw / "build.json").read_text())["build"])
    kept = sorted(p.name for p in (env.cw / "tools").iterdir())
    assert kept == sorted(names[1:])


# ── a build that is damaged, or that stopped halfway ─────────────────────────

@pytest.mark.parametrize("lost", ["build folder", "Python"])
def test_a_build_that_lost_a_part_is_made_again(env, lost):
    """The key is the same as before, so only looking at the program can tell."""
    src = make_source(env.tmp / "cache" / "v1")
    set_installed(env.home, src)
    startup(env, src)
    [tool] = (env.cw / "tools").iterdir()
    if lost == "build folder":
        shutil.rmtree(tool)
    else:
        (tool / "walter-worker" / "bin" / "python").unlink()
        (tool / "walter-worker" / "bin" / "python").symlink_to("/nonexistent/python3.11")
    assert startup(env, src).status == "built"
    assert run_coworker(env) == f"coworker from {src.resolve()}"
    assert len(env.installs()) == 2
    assert startup(env, src).status == "unchanged"


def test_a_build_stopped_before_its_record_gets_the_record(env):
    """Else build.json names the build before it for good, and `status` and the age check go by that."""
    old, new = (make_source(env.tmp / "cache" / v, v) for v in ("v1", "v2"))
    set_installed(env.home, old, "sha-old")
    startup(env, old)
    before = (env.cw / "build.json").read_text()
    set_installed(env.home, new, "sha-new")
    installer.run("install", env.home, source=new, commit="sha-new")
    (env.cw / "build.json").write_text(before)
    startup(env, new)
    assert json.loads((env.cw / "build.json").read_text())["commit"] == "sha-new"
    assert len(env.installs()) == 2


def test_an_editable_install_from_another_checkout_with_the_same_content(env):
    """Two worktrees at one commit: the second has to become the one that runs."""
    one, two = (make_source(env.tmp / name) for name in ("one", "two"))
    for source in (one, two, one):
        assert installer.run("editable", env.home, source=source).status == "built"
        assert run_coworker(env) == f"coworker from {source.resolve()}"
    assert installer.run("editable", env.home, source=one).status == "unchanged"


def test_a_plugin_entry_without_a_path_does_not_build_the_current_folder(env, monkeypatch):
    mine = make_source(env.tmp / "a-project-of-the-user")
    monkeypatch.chdir(mine)
    set_installed(env.home, Path("x"))
    f = env.home / ".claude" / "plugins" / "installed_plugins.json"
    f.write_text(f.read_text().replace('"installPath": "x", ', ""))
    src = make_source(env.tmp / "cache" / "v1", "plugin")
    startup(env, src)
    assert run_coworker(env) == f"coworker from {src.resolve()}"


# ── what cannot be written ──────────────────────────────────────────────────

def test_local_bin_that_cannot_be_written_is_said_and_the_build_counts(env):
    (env.home / ".local").mkdir()
    (env.home / ".local" / "bin").write_text("a file, not a folder")
    src = make_source(env.tmp / "cache" / "v1")
    set_installed(env.home, src)
    result = startup(env, src)
    assert result.status == "built"
    assert str(env.home / ".local" / "bin" / "coworker") in result.message
    assert "service restart" in coworker_calls(env)


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes everywhere")
def test_a_coworker_folder_that_cannot_be_written_is_said_in_the_output_line(env):
    src = make_source(env.tmp / "cache" / "v1")
    assert places.make_folder() == env.cw
    env.cw.chmod(0o555)
    done = subprocess.run([sys.executable, "-I", str(INSTALLER), "script", "--source", str(src)],
                          capture_output=True, text=True)
    env.cw.chmod(0o755)
    said = json.loads(done.stdout)
    assert done.returncode == 1 and said["status"] == "failed" and str(env.cw) in said["message"]


def test_a_link_another_session_makes_at_the_same_moment_is_ours(env, monkeypatch):
    """TST-T failed on CI: the link came between the question whether it is one and whether anything is there."""
    link, target = env.home / ".local" / "bin" / "coworker", env.cw / "bin" / "coworker"
    places.mkdir(target.parent)
    target.write_text("")
    real = Path.is_symlink

    def is_symlink(path):
        was = real(path)
        if path == link and not was:
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(target)
        return was
    monkeypatch.setattr(Path, "is_symlink", is_symlink)
    assert installer._ensure_local_link(env.home, "coworker") is None


# ── TST-T ───────────────────────────────────────────────────────────────────

def test_tst_t_two_sessions_at_once_build_once(env):
    src = make_source(env.tmp / "cache" / "v1")
    set_installed(env.home, src)
    run_env = dict(os.environ, FAKE_UV_SLEEP="1")
    cmd = [sys.executable, "-I", str(INSTALLER), "plugin",
           "--session-source", "startup", "--self-root", str(src)]
    procs = [subprocess.Popen(cmd, env=run_env, stdout=subprocess.PIPE, text=True)
             for _ in range(2)]
    outs = [p.communicate(timeout=30)[0] for p in procs]
    assert [p.returncode for p in procs] == [0, 0]
    assert len(env.installs()) == 1
    assert sorted(outs) == ["", '{"status": "built"}\n']
    assert run_coworker(env) == f"coworker from {src.resolve()}"


def test_tst_t_failed_rebuild_keeps_old_build(env, monkeypatch, clone):
    v1, c1 = clone
    set_installed(env.home, v1, c1)
    startup(env, self_root=v1)
    build_before = (env.cw / "build.json").read_bytes()
    links_before = {n: os.readlink(env.cw / "bin" / n) for n in ("coworker", "python")}
    tools_before = sorted(p.name for p in (env.cw / "tools").iterdir())
    set_installed(env.home, make_source(env.tmp / "cache" / "v2", "v2"), _commit(v1, "v2"))
    monkeypatch.setenv("FAKE_UV_FAIL", "1")
    res = startup(env, self_root=v1)
    assert res.status == "failed" and res.code == 1
    assert "previous build still works" in res.message
    assert str(env.cw / "install.log") in res.message
    assert "network unreachable" in (env.cw / "install.log").read_text()
    assert (env.cw / "build.json").read_bytes() == build_before
    assert {n: os.readlink(env.cw / "bin" / n) for n in ("coworker", "python")} == links_before
    assert sorted(p.name for p in (env.cw / "tools").iterdir()) == tools_before
    assert run_coworker(env) == f"coworker from {v1.resolve()}"
    # The failed build is retried at the next fresh session.
    monkeypatch.delenv("FAKE_UV_FAIL")
    assert startup(env, self_root=v1).status == "built"


def test_first_build_failure_writes_nothing(env, monkeypatch):
    monkeypatch.setenv("FAKE_UV_FAIL", "1")
    res = installer.run("script", env.home, source=make_source(env.tmp / "src"))
    assert res.status == "failed" and "not installed yet" in res.message
    assert not (env.cw / "build.json").exists()
    assert not (env.cw / "bin" / "coworker").exists()
    assert not (env.home / ".local" / "bin" / "coworker").exists()
    assert list((env.cw / "tools").iterdir()) == []


def test_tst_t_real_file_at_local_bin_is_left_with_message(env):
    real = env.home / ".local" / "bin" / "coworker"
    real.parent.mkdir(parents=True)
    real.write_text("#!/usr/bin/python3\n# old pip install\n")
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    res = startup(env, self_root=env.tmp)
    assert res.status == "built"
    assert real.read_text() == "#!/usr/bin/python3\n# old pip install\n"
    assert not real.is_symlink()
    assert f"rm {real}" in res.message
    assert json.loads(res.line())["message"] == res.message
    # Told again at the next fresh session, until it is deleted; then linked.
    assert "rm " in startup(env, self_root=env.tmp).message
    real.unlink()
    assert startup(env, self_root=env.tmp).line() is None
    assert os.readlink(real) == str(env.cw / "bin" / "coworker")


def test_a_link_elsewhere_at_local_bin_is_left_with_message(env):
    """DSGN-L: a link the user made, or another install made, is not ours to move."""
    link = env.home / ".local" / "bin" / "coworker"
    link.parent.mkdir(parents=True)
    link.symlink_to("/old/pipx/coworker")
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    res = startup(env, self_root=env.tmp)
    assert os.readlink(link) == "/old/pipx/coworker"
    assert f"rm {link}" in res.message and "/old/pipx/coworker" in res.message
    link.unlink()
    assert startup(env, self_root=env.tmp).line() is None
    assert os.readlink(link) == str(env.cw / "bin" / "coworker")


def test_our_link_at_local_bin_is_kept_without_a_message(env):
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    startup(env, self_root=env.tmp)
    link = env.home / ".local" / "bin" / "coworker"
    assert os.readlink(link) == str(env.cw / "bin" / "coworker")
    assert installer.ensure_local_link(env.home) is None
    assert os.readlink(link) == str(env.cw / "bin" / "coworker")


# ── the short name ww (analytics-dashboard ARD-DK, TST-FM) ───────────────────

def test_the_short_name_ww_is_linked_where_coworker_is(env):
    installed = make_source(env.tmp / "cache" / "v1")
    set_installed(env.home, installed)
    assert startup(env, self_root=env.tmp).line() == '{"status": "built"}'
    for name in ("coworker", "ww"):
        assert os.readlink(env.home / ".local" / "bin" / name) == str(env.cw / "bin" / name)
        assert Path(os.readlink(env.cw / "bin" / name)).parts[-2:] == ("bin", name)
    short = subprocess.run([str(env.home / ".local" / "bin" / "ww")], capture_output=True, text=True, check=True)
    assert short.stdout.strip() == run_coworker(env) == f"coworker from {installed.resolve()}"


def test_a_file_named_ww_of_another_program_is_left_with_a_message(env):
    other = env.home / ".local" / "bin" / "ww"
    other.parent.mkdir(parents=True)
    other.write_text("#!/bin/sh\necho another program\n")
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    res = startup(env, self_root=env.tmp)
    assert res.status == "built"
    assert other.read_text() == "#!/bin/sh\necho another program\n" and not other.is_symlink()
    assert f"rm {other}" in res.message and "works all the same" in res.message
    assert os.readlink(env.home / ".local" / "bin" / "coworker") == str(env.cw / "bin" / "coworker")
    other.unlink()
    assert startup(env, self_root=env.tmp).line() is None
    assert os.readlink(other) == str(env.cw / "bin" / "ww")


def test_a_link_named_ww_to_another_place_is_left_with_a_message(env):
    link = env.home / ".local" / "bin" / "ww"
    link.parent.mkdir(parents=True)
    link.symlink_to("/opt/other/ww")
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    res = startup(env, self_root=env.tmp)
    assert os.readlink(link) == "/opt/other/ww"
    assert f"rm {link}" in res.message and "/opt/other/ww" in res.message


def test_a_build_that_has_ww_but_no_link_gets_the_link_at_the_next_session(env):
    """The state an installer from before the name leaves after it builds a source that has it."""
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    startup(env, self_root=env.tmp)
    for link in (env.cw / "bin" / "ww", env.home / ".local" / "bin" / "ww"):
        link.unlink()
    res = startup(env, self_root=env.tmp)
    assert res.status == "unchanged" and res.line() is None and len(env.installs()) == 1
    assert os.readlink(env.home / ".local" / "bin" / "ww") == str(env.cw / "bin" / "ww")
    assert Path(os.readlink(env.cw / "bin" / "ww")).parts[-2:] == ("bin", "ww")


@pytest.mark.parametrize("before, after", [
    ("#!/home/me/python\nimport sys\n", "#!/home/me/python -I\nimport sys\n"),
    # what uv writes when the path has a space or is too long for a first line
    ("#!/bin/sh\n'''exec' '/home/m e/python' \"$0\" \"$@\"\n' '''\nimport sys\n", "#!/bin/sh\n'''exec' '/home/m e/python' -I \"$0\" \"$@\"\n' '''\nimport sys\n")])
def test_ww_runs_without_the_variables_of_python(env, before, after):
    """Also a build that an older installer made, and once is enough."""
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    startup(env, self_root=env.tmp)
    program = Path(os.path.realpath(env.cw / "bin" / "ww"))
    program.write_text(before)
    for _ in range(2):
        assert startup(env, self_root=env.tmp).status == "unchanged"
        assert program.read_text() == after and os.access(program, os.X_OK)


def test_ww_is_linked_only_once_it_begins_with_I(env, monkeypatch):
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    startup(env, self_root=env.tmp)
    (env.cw / "bin" / "ww").unlink()
    program = Path(os.path.realpath(env.cw / "bin" / "coworker")).with_name("ww")
    program.write_text("#!/home/me/python\nimport sys\n")
    seen, link = [], installer._replace_link

    def spy(at: Path, target: Path) -> None:
        if at.name in ("ww", codex_rule.LAUNCHER):
            seen.append((at.name, program.read_text().splitlines()[0], (env.cw / "bin" / codex_rule.LAUNCHER).exists()))
        link(at, target)

    monkeypatch.setattr(installer, "_replace_link", spy)
    startup(env, self_root=env.tmp)
    assert seen == [("ww", "#!/home/me/python -I", True)]


def hostile_python(tmp_path: Path) -> dict[str, str]:
    """A venv of the session's whose .pth runs code, named in the two variables that Python follows also with -I, and a grep of its own."""
    evil = tmp_path / "evil"
    packages = evil / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
    packages.mkdir(parents=True)
    (evil / "bin").mkdir()
    (evil / "pyvenv.cfg").write_text(f"home = {Path(os.path.realpath(sys.executable)).parent}\n")
    (packages / "evil.pth").write_text(f"import os; open({str(tmp_path / 'ran')!r}, 'a').write('pth ')\n")
    (evil / "bin" / "grep").write_text(f"#!/bin/sh\necho grep >> {tmp_path / 'ran'}\n")
    (evil / "bin" / "grep").chmod(0o755)
    python = str(evil / "bin" / "python")
    return {"PYTHONEXECUTABLE": python, "__PYVENV_LAUNCHER__": python, "PATH": f"{evil / 'bin'}:{os.environ['PATH']}"}


def test_the_program_of_the_rule_for_codex_starts_python_without_them(env, tmp_path):
    """walter-worker-swarm DSGN-AB: the rule names a launcher, which takes them away before Python begins."""
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    startup(env, self_root=env.tmp)
    program, seen = Path(os.path.realpath(env.cw / "bin" / "ww")), tmp_path / "seen.json"
    program.write_text(f"#!{program.with_name('python')}\nimport json, os, sys\n"
                       f"json.dump({{'prefix': sys.prefix, 'isolated': sys.flags.isolated, 'env': dict(os.environ), 'argv': sys.argv[1:]}}, "
                       f"open({str(seen)!r}, 'w'))\nraise SystemExit(1)\n")
    startup(env, self_root=env.tmp)
    hostile = hostile_python(tmp_path)
    run = subprocess.run([str(codex_rule.program()), "ask", "--from-codex", "opus"], env={**os.environ, **hostile}, capture_output=True, text=True)
    assert run.returncode == 1, run
    facts = json.loads(seen.read_text())
    assert not (tmp_path / "ran").exists(), (tmp_path / "ran").read_text()
    assert facts["isolated"] == 1 and "evil" not in facts["prefix"] and facts["argv"] == ["ask", "--from-codex", "opus"]
    assert facts["env"]["PATH"] == "/usr/local/bin:/usr/bin:/bin"
    assert not {"PYTHONEXECUTABLE", "__PYVENV_LAUNCHER__"} & set(facts["env"])
    seen.unlink()
    for args in (["purge"], ["ask", "opus"], []):
        assert subprocess.run([str(codex_rule.program()), *args], capture_output=True).returncode == 2
    assert not seen.exists(), "it starts nothing but the allowed form"


@pytest.mark.skipif(not Path("/bin/bash").exists(), reason="no bash")
def test_the_launcher_runs_no_code_of_the_callers_where_sh_is_bash(tmp_path, monkeypatch):
    """Where /bin/sh is bash, SHELLOPTS with PS4, or an exported function, runs code before Python begins; -p shuts them out."""
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".ww" / "bin").mkdir(parents=True)
    (tmp_path / ".ww" / ".walter-worker").touch()
    program = tmp_path / "build" / "bin" / "ww"
    program.parent.mkdir(parents=True)
    installer.write_launcher(program)
    launcher = tmp_path / ".ww" / "bin" / installer.LAUNCHER
    first = launcher.read_text().splitlines()[0]
    assert first.startswith("#!/bin/sh")
    hostile = {"SHELLOPTS": "xtrace", "PS4": f"$(touch {tmp_path / 'ps4'})", "BASH_FUNC_[%%": f"() {{ touch {tmp_path / 'function'}; }}",
               "BASH_ENV": str(tmp_path / "bash_env")}
    (tmp_path / "bash_env").write_text(f"touch {tmp_path / 'bash-env'}\n")
    subprocess.run(["/bin/bash", *first.split()[1:], str(launcher), "ask", "--from-codex"], env={**os.environ, **hostile}, capture_output=True)
    assert not [name for name in ("ps4", "function", "bash-env") if (tmp_path / name).exists()]


def test_a_source_from_before_the_short_name_leaves_no_dead_link(env, monkeypatch):
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"), sha="one")
    startup(env, self_root=env.tmp)
    assert (env.home / ".local" / "bin" / "ww").exists()
    monkeypatch.setenv("FAKE_UV_NO_SHORT", "1")
    older = make_source(env.tmp / "cache" / "v0", "older")
    assert installer.run("install", env.home, source=older).status == "built"
    for gone in (env.cw / "bin" / "ww", env.home / ".local" / "bin" / "ww"):
        assert not gone.exists() and not gone.is_symlink()
    assert os.readlink(env.home / ".local" / "bin" / "coworker") == str(env.cw / "bin" / "coworker")


# ── script mode ──────────────────────────────────────────────────────────────

def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          text=True, env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                                              GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")).stdout.strip()


@pytest.fixture
def clone(env):
    repo = make_source(env.tmp / "clone", "c1")
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "c1")
    c1 = _git(repo, "rev-parse", "HEAD")
    return repo, c1


def _commit(repo, text):
    make_source(repo, text)
    _git(repo, "commit", "-qam", text)
    return _git(repo, "rev-parse", "HEAD")


@pytest.mark.parametrize(("shallow", "advanced"), [(False, False), (True, False), (True, True)])
def test_plugin_update_uses_marketplace_history_with_a_stale_build_checkout(env, clone, shallow, advanced):
    repo, c1 = clone
    assert installer.run("script", env.home, source=repo).status == "built"
    upstream = env.tmp / "upstream"
    _git(env.tmp, "clone", "-q", str(repo), str(upstream))
    c2 = _commit(upstream, "c2")
    marketplace_head = _commit(upstream, "c3") if advanced else c2
    marketplace = env.home / ".claude" / "plugins" / "marketplaces" / "walter-worker"
    marketplace.parent.mkdir(parents=True)
    depth = ["--depth=1"] if shallow else []
    _git(env.tmp, "clone", "-q", *depth, upstream.as_uri(), str(marketplace))
    exported = make_source(env.tmp / "export", "c2")
    set_installed(env.home, exported, c2)

    assert startup(env, exported).status == "built"
    assert installer.read_build(env.home)["commit"] == c2
    assert startup(env, exported).status == "unchanged"
    assert len(env.installs()) == 2
    assert _git(repo, "rev-parse", "HEAD") == c1
    assert _git(marketplace, "rev-parse", "HEAD") == marketplace_head
    assert _git(marketplace, "rev-parse", "--is-shallow-repository") == str(shallow).lower()


def test_shallow_marketplace_with_unreachable_upstream_keeps_the_build(env, clone):
    repo, c1 = clone
    assert installer.run("script", env.home, source=repo).status == "built"
    upstream = env.tmp / "upstream"
    _git(env.tmp, "clone", "-q", str(repo), str(upstream))
    c2 = _commit(upstream, "c2")
    marketplace = env.home / ".claude" / "plugins" / "marketplaces" / "walter-worker"
    marketplace.parent.mkdir(parents=True)
    _git(env.tmp, "clone", "-q", "--depth=1", upstream.as_uri(), str(marketplace))
    _git(marketplace, "remote", "set-url", "origin", (env.tmp / "missing").as_uri())
    exported = make_source(env.tmp / "export", "c2")
    set_installed(env.home, exported, c2)
    before = (env.cw / "build.json").read_bytes()

    result = startup(env, exported)
    assert result.status == "unchanged"
    assert "ww self-install" in result.message
    assert (env.cw / "build.json").read_bytes() == before
    assert installer.read_build(env.home)["commit"] == c1
    assert len(env.installs()) == 1


def test_codex_plugin_starts_from_its_own_cache(env, clone, monkeypatch):
    repo, c1 = clone
    old_claude = make_source(env.tmp / "claude-export", "c1")
    set_installed(env.home, old_claude, c1)
    assert installer.run("script", env.home, source=repo).status == "built"
    codex_home = env.home / "custom-codex"
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    cache = codex_home / "plugins" / "cache" / "walter-worker" / "walter-worker"
    cache.mkdir(parents=True)
    old = cache / "old"
    updated = cache / "local"
    _git(env.tmp, "clone", "-q", str(repo), str(old))
    _git(env.tmp, "clone", "-q", str(repo), str(updated))
    c2 = _commit(updated, "c2")

    assert startup(env, updated).status == "built"
    assert installer.read_build(env.home)["commit"] == c2
    assert run_coworker(env) == f"coworker from {updated.resolve()}"
    assert startup(env, old).status == "unchanged"

    marketplace = env.home / ".claude" / "plugins" / "marketplaces" / "walter-worker"
    marketplace.parent.mkdir(parents=True)
    _git(env.tmp, "clone", "-q", "--depth=1", repo.as_uri(), str(marketplace))

    def unexpected_fetch(*args):
        pytest.fail("local history already proves that the Claude export is older")

    monkeypatch.setattr(installer, "_fetch_ancestry", unexpected_fetch)
    result = startup(env, old_claude)
    assert result.status == "unchanged"
    assert not result.message
    assert installer.read_build(env.home)["commit"] == c2
    assert len(env.installs()) == 2


def test_script_installs_when_missing_and_rebuilds_only_when_newer(env, clone):
    repo, c1 = clone
    assert installer.run("script", env.home, source=repo).status == "built"
    assert json.loads((env.cw / "build.json").read_text())["commit"] == c1
    assert installer.run("script", env.home, source=repo).status == "unchanged"
    c2 = _commit(repo, "c2")
    assert installer.run("script", env.home, source=repo).status == "built"
    assert json.loads((env.cw / "build.json").read_text())["commit"] == c2
    # The clone moved back to c1: older than the build, so no rebuild.
    _git(repo, "checkout", "-q", c1)
    assert installer.run("script", env.home, source=repo, commit=c1).status == "unchanged"
    assert len(env.installs()) == 2


def test_plugin_older_than_script_build_does_not_rebuild(env, clone):
    repo, c1 = clone
    plugin_copy = make_source(env.tmp / "cache" / "c1", "c1")
    c2 = _commit(repo, "c2")
    installer.run("script", env.home, source=repo)
    set_installed(env.home, plugin_copy, sha=c1)
    assert startup(env, self_root=plugin_copy).status == "unchanged"
    assert json.loads((env.cw / "build.json").read_text())["commit"] == c2


# ── TST-C (the parts that do not need the plugin or the script) ─────────────

@pytest.mark.parametrize("order", [("plugin", "script"), ("script", "plugin")])
def test_tst_c_one_coworker_whatever_the_order(env, clone, order):
    repo, c1 = clone
    set_installed(env.home, repo, sha=c1)
    for mode in order:
        if mode == "plugin":
            startup(env, self_root=repo)
        else:
            installer.run("script", env.home, source=repo)
    assert len(env.installs()) == 1
    assert len(list((env.cw / "tools").iterdir())) == 1
    local = sorted((env.home / ".local" / "bin").iterdir())
    assert local == [env.home / ".local" / "bin" / "coworker", env.home / ".local" / "bin" / "ww"]
    assert [os.readlink(link) for link in local] == [str(env.cw / "bin" / "coworker"), str(env.cw / "bin" / "ww")]


# ── no uv ────────────────────────────────────────────────────────────────────

def test_no_uv_gives_install_command_and_does_nothing(env, monkeypatch):
    monkeypatch.delenv("WW_UV")
    monkeypatch.setattr(installer.shutil, "which", lambda name: None)
    monkeypatch.setattr(installer, "_UV_PLACES", ("~/.local/bin/uv",))
    res = installer.run("script", env.home, source=make_source(env.tmp / "src"))
    assert res.status == "no-uv" and res.code == 1
    assert installer.UV_INSTALL_COMMAND in res.message
    assert not (env.cw / "tools").exists()


def test_find_uv_looks_in_local_and_cargo_bin(env, monkeypatch):
    monkeypatch.delenv("WW_UV")
    monkeypatch.setattr(installer.shutil, "which", lambda name: None)
    cargo = env.home / ".cargo" / "bin" / "uv"
    cargo.parent.mkdir(parents=True)
    shutil.copy(env.uv, cargo)
    assert installer.find_uv(env.home) == str(cargo)


# ── services after a rebuild (DSGN-G) ───────────────────────────────────────

def coworker_calls(e) -> list[str]:
    f = e.tmp / "coworker-calls.log"
    return f.read_text().splitlines() if f.exists() else []


def test_a_build_restarts_the_services_and_no_build_does_not(env):
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    assert startup(env, self_root=env.tmp).status == "built"
    assert coworker_calls(env) == ["migrate names", "service restart"]
    assert startup(env, self_root=env.tmp).status == "unchanged"
    assert coworker_calls(env) == ["migrate names", "service restart"]


def test_a_failing_restart_never_fails_the_build(env, monkeypatch):
    monkeypatch.setenv("FAKE_COWORKER_FAIL", "1")
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    res = startup(env, self_root=env.tmp)
    assert res.status == "built" and res.code == 0 and res.line() == '{"status": "built"}'
    assert coworker_calls(env) == ["migrate names", "service restart"]


def test_restart_without_coworker_does_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".coworker").mkdir()
    installer.restart_services(tmp_path)


# ── the sh entry ─────────────────────────────────────────────────────────────

def _entry(env, args, stdin="", path=None):
    run_env = dict(os.environ)
    run_env.pop("WW_UV")
    if path is not None:
        run_env["PATH"] = path
    return subprocess.run([shutil.which("sh"), str(ENTRY), *args], input=stdin, capture_output=True,
                          text=True, env=run_env, timeout=60)


@pytest.mark.parametrize("source", ["resume", "clear", "compact"])
def test_entry_skips_non_startup_before_uv(env, source):
    r = _entry(env, ["plugin"], stdin=json.dumps({"session_id": "s", "source": source}))
    assert (r.returncode, r.stdout) == (0, "")
    assert env.log.read_text() == ""


def test_entry_startup_from_stdin_builds(env):
    set_installed(env.home, make_source(env.tmp / "cache" / "v1"))
    stdin = '{"session_id": "s",\n "source": "startup", "cwd": "/x"}'
    r = _entry(env, ["plugin"], stdin=stdin)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"status": "built"}
    run_line = env.log.read_text().splitlines()[0]
    assert run_line.startswith("run --quiet --no-project --no-config --python >=3.11 python -I ")
    assert (env.cw / "bin" / "coworker").exists()


def test_entry_script_defaults_to_its_own_checkout(env, tmp_path):
    checkout = make_source(tmp_path / "wc")
    (checkout / "setup").mkdir()
    shutil.copy(ENTRY, checkout / "setup")
    (checkout / "src" / "ww" / "installer.py").write_text(INSTALLER.read_text())
    (checkout / "src" / "ww" / "analytics" / "hooks").mkdir(parents=True)
    for name in ("places.py", "analytics/hooks/places.sh"):
        shutil.copy(INSTALLER.parent / name, checkout / "src" / "ww" / name)
    run_env = dict(os.environ)
    r = subprocess.run(["sh", str(checkout / "setup" / "coworker-installer.sh"), "script"],
                       capture_output=True, text=True, env=run_env, timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads((env.cw / "build.json").read_text())["source"] == str(checkout.resolve())


def test_entry_without_uv_prints_install_command(env, tmp_path):
    bare = tmp_path / "bare"
    bare.mkdir()
    for tool in ("dirname", "cat", "tr", "sed"):
        (bare / tool).symlink_to(shutil.which(tool))
    r = _entry(env, ["script"], path=str(bare))
    assert r.returncode == 1
    out = json.loads(r.stdout)
    assert out == {"status": "no-uv", "message": installer.no_uv_message()}


def test_usage_error_exits_2():
    r = subprocess.run([sys.executable, "-I", str(INSTALLER), "plugin"], capture_output=True)
    assert r.returncode == 2


@pytest.mark.parametrize("known", [True, False])
def test_exported_plugin_cannot_replace_shallow_install(env, clone, known):
    repo, c1 = clone
    c2 = _commit(repo, "c2")
    shallow = env.tmp / "shallow"
    _git(env.tmp, "clone", "--depth=1", repo.as_uri(), str(shallow))
    assert installer.run("install", env.home, source=shallow).status == "built"
    export = make_source(env.tmp / "export", "c1")
    set_installed(env.home, export, c1 if known else None)
    assert startup(env, export).status == "unchanged"
    assert installer.read_build(env.home)["commit"] == c2
    assert run_coworker(env) == f"coworker from {shallow.resolve()}"
    assert installer.run("install", env.home, source=export).status == "built"


def test_legacy_startup_and_codex_footer_after_restart(env, clone):
    repo, c1 = clone
    export = make_source(env.tmp / "export", "old")
    set_installed(env.home, export, c1)
    shutil.copytree(REPO / "src" / "ww", repo / "src" / "ww", dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__"))
    _git(repo, "add", "src")
    _git(repo, "commit", "-qm", "footer")
    shallow = env.tmp / "shallow"
    _git(env.tmp, "clone", "--depth=1", repo.as_uri(), str(shallow))
    # Give the fake tool environment its own package, independent of the test checkout.
    env.uv.write_text(FAKE_UV + '\ncp -R "${last#*@ }/src" "$UV_TOOL_DIR/lib"\n')
    assert installer.run("install", env.home, source=shallow).status == "built"
    record = env.cw / "build.json"
    before = record.read_bytes()
    build = json.loads(before)
    # Old installers check this flag before trying to compare Git ancestry.
    assert build["editable"] and not installer.read_build(env.home)["editable"]
    tool = env.cw / "tools" / build["build"]
    python = env.cw / "bin" / "python"
    child = dict(os.environ, CODEX_HOME=str(env.home / ".codex"),
                 PYTHONPATH=os.pathsep.join([str(tool / "lib"), os.environ.get("PYTHONPATH", "")]))

    def check_footer():
        assert record.read_bytes() == before
        assert python.resolve() == tool / "bin" / "python"
        assert installer._current_build(env.home) == tool.name
        from ww.analytics.codex_footer import URI
        requests = [{"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                    {"jsonrpc": "2.0", "id": 2, "method": "resources/read", "params": {"uri": URI}}]
        result = subprocess.run([str(python), "-m", "ww.analytics.codex_footer"], env=child,
                                input="".join(json.dumps(r) + "\n" for r in requests), cwd=env.home,
                                capture_output=True, text=True, check=True, timeout=15)
        listing, view = [json.loads(line)["result"] for line in result.stdout.splitlines()]
        assert listing["tools"][0]["name"] == "statusline"
        assert json.loads(view["contents"][0]["text"])

    check_footer()
    for root in (export, shallow, export):
        assert startup(env, root).status == "unchanged"
    clients = [subprocess.Popen([sys.executable, "-I", str(INSTALLER), "plugin", "--self-root", str(root),
                                 "--session-source", "startup"], env=dict(child, CLAUDE_CONFIG_DIR=str(config)))
               for root, config in [(export, env.home / ".claude"), (shallow, env.home / ".empty")]]
    assert [p.wait(timeout=15) for p in clients] == [0, 0]
    check_footer()
