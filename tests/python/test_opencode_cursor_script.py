"""setup/opencode-cursor.sh (DSGN-G, IMPL-H): TST-P as far as it runs on Linux here.

A temporary HOME, walter-worker and the-super-lab served from local bare repos
(file:// URLs through WW_REPO_URL and TSL_REPO_URL), the fake `uv` of the installer
tests, a fake `opencode`, a ~/.cursor folder and no `claude` on PATH. The script is
fed to `sh -s --` on stdin, as `curl ... | sh -s -- install` does.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from test_installer import FAKE_UV

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "setup" / "opencode-cursor.sh"
WW_FILES = ("pyproject.toml", "setup/coworker-installer.sh", "setup/opencode-cursor.sh", "src/ww/installer.py",
            "src/ww/places.py", "src/ww/analytics/hooks/places.sh", "src/ww/__init__.py", "skills", ".opencode")


def git(*args, cwd=None):
    # An identity of its own: a CI runner has no global one, and `git commit` exits 128.
    subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=t@example.com", *args],
                   cwd=cwd, check=True, capture_output=True, text=True)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def commit_and_push(work: Path, message: str) -> None:
    git("add", "-A", cwd=work)
    git("commit", "-qm", message, cwd=work)
    git("push", "-q", "origin", "HEAD:master", cwd=work)


def make_repo(tmp: Path, name: str, fill) -> Path:
    """A bare repo `name`.git with master, plus a work clone to change it later."""
    bare = tmp / f"{name}.git"
    git("init", "-q", "--bare", str(bare))
    work = tmp / f"{name}-work"
    git("init", "-q", "-b", "master", str(work))
    git("remote", "add", "origin", str(bare), cwd=work)
    fill(work)
    commit_and_push(work, "init")
    return work


def fill_ww(work: Path) -> None:
    for rel in WW_FILES:
        src, dst = REPO / rel, work / rel
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def fill_tsl(work: Path) -> None:
    write(work / "skills" / "alpha" / "SKILL.md", "---\nname: alpha\n---\n")
    write(work / "skills" / "spec-html-standard" / "STANDARD.md", "standards\n")
    write(work / "skills" / "notes.md", "a file, not a skill\n")
    write(work / "skills" / "empty" / "data.txt", "no markdown, not a skill\n")
    write(work / "import-skills" / "beta" / "SKILL.md", "---\nname: beta\n---\n")
    write(work / "personal-skills" / "gamma" / "SKILL.md", "---\nname: gamma\n---\n")


@pytest.fixture(params=["new machine", "older folder", "moved"])
def env(request, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    if request.param == "older folder":
        (home / ".coworker").mkdir()
    elif request.param == "moved":
        (home / ".ww").mkdir()
        (home / ".ww/.walter-worker").touch()
        (home / ".coworker").symlink_to(".ww")
    fakebin = tmp_path / "fakebin"
    fakebin.mkdir()
    # coworker's Python must find the test venv (and so `coworker`) through a link chain.
    python = f'#!/bin/sh\nexec "{sys.executable}" "$@"\n'
    for name, body in (("uv", FAKE_UV), ("opencode", "#!/bin/sh\nexit 0\n"), ("python", python)):
        (fakebin / name).write_text(body)
        (fakebin / name).chmod(0o755)
    log = tmp_path / "uv.log"
    log.touch()
    ww = make_repo(tmp_path, "walter-worker", fill_ww)
    tsl = make_repo(tmp_path, "the-super-lab", fill_tsl)
    for name in ("user.name", "user.email"):
        git("config", name, "test", cwd=ww)
        git("config", name, "test", cwd=tsl)
    base = {k: v for k, v in os.environ.items()
            if not k.startswith(("CLAUDE_", "XDG_", "FAKE_UV_", "WW_", "COWORKER_"))}
    run_env = {**base,
               "HOME": str(home),
               # No real `claude`, `opencode` or `uv` from the developer's PATH.
               "PATH": f"{fakebin}{os.pathsep}/usr/bin{os.pathsep}/bin",
               "FAKE_UV_LOG": str(log), "FAKE_PYTHON": str(fakebin / "python"),
               "WW_REPO_URL": f"file://{tmp_path / 'walter-worker.git'}",
               "TSL_REPO_URL": f"file://{tmp_path / 'the-super-lab.git'}",
               "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig")}
    (tmp_path / "gitconfig").write_text("[user]\n\tname = test\n\temail = t@example.com\n")

    class Env:
        @property
        def cw(self):  # the folder in use now
            return home / (".ww" if (home / ".ww/.walter-worker").exists() else ".coworker")
        src = property(lambda self: self.cw / "src")
        plugin = property(lambda self: str(self.src / "walter-worker" / ".opencode" / "coworker-analytics"))
    e = Env()
    e.home, e.tmp, e.ww, e.tsl, e.fakebin, e.env = home, tmp_path, ww, tsl, fakebin, run_env
    e.oc_skills = home / ".config" / "opencode" / "skills"
    e.cursor_skills = home / ".cursor" / "skills"
    e.oc_config = home / ".config" / "opencode" / "config.json"
    return e


def run(e, *args):
    """The script from a pipe, in its own session so it has no terminal to ask on."""
    return subprocess.run(["sh", "-s", "--", *args], input=SCRIPT.read_text(), env=e.env,
                          capture_output=True, text=True, start_new_session=True, timeout=120)


def run_with(shell, e, *args):
    return subprocess.run([*shell, "-s", "--", *args], input=SCRIPT.read_text(), env=e.env,
                          capture_output=True, text=True, start_new_session=True, timeout=120)


def links(folder: Path) -> dict:
    return {p.name: os.readlink(p) for p in folder.iterdir() if p.is_symlink()} if folder.is_dir() else {}


def yaml_of(e) -> dict:
    return yaml.safe_load((e.cw / "coworker.yaml").read_text())


def test_a_new_machine_gets_the_folder_with_the_link_and_an_older_folder_stays(env):
    older = (env.home / ".coworker").is_dir() and not (env.home / ".coworker").is_symlink()
    r = run(env, "install", "--cloud-llm", "off")
    assert r.returncode == 0, r.stdout + r.stderr
    if older:
        assert not (env.home / ".coworker").is_symlink() and not os.path.lexists(env.home / ".ww")
    else:
        assert os.readlink(env.home / ".coworker") == ".ww" and (env.home / ".ww/.walter-worker").is_file()
    assert f"{env.cw}/src" in run(env, "help").stdout


def test_what_was_linked_before_the_move_is_still_ours(env):
    """The links and the plugin entry say the older name; update writes the new one, and uninstall takes both."""
    if (env.home / ".coworker").is_symlink() or not (env.home / ".coworker").exists():
        pytest.skip("this is about a machine that moves")
    env.cursor_skills.mkdir(parents=True)
    assert run(env, "install", "--personal", "--cloud-llm", "off").returncode == 0
    before = links(env.cursor_skills)
    assert before and all("/.coworker/src/" in at for at in before.values())
    moved = subprocess.run([sys.executable, "-c", "from ww import folder_move; folder_move.move()"], capture_output=True,
                           text=True, env={**env.env, "PYTHONPATH": str(REPO / "src")})
    assert moved.returncode == 0, moved.stderr
    kept = env.tmp / "kept"
    shutil.copytree(env.home, kept, symlinks=True)
    r = run(env, "update")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Left alone" not in r.stdout
    assert links(env.cursor_skills) == {name: at.replace("/.coworker/", "/.ww/") for name, at in before.items()}
    assert json.loads(env.oc_config.read_text())["plugin"] == [env.plugin]
    # The uninstall right after the move, with no update in between.
    shutil.rmtree(env.home)
    shutil.copytree(kept, env.home, symlinks=True)
    assert run(env, "uninstall").returncode == 0
    assert links(env.cursor_skills) == links(env.oc_skills) == {}
    assert not json.loads(env.oc_config.read_text()).get("plugin")
    assert os.readlink(env.home / ".coworker") == ".ww" and (env.home / ".ww/bin/coworker").exists()


def test_install_update_uninstall_tst_p(env):
    e = env
    e.oc_config.parent.mkdir(parents=True)
    e.oc_config.write_text(json.dumps({"theme": "x", "plugin": [
        "other-plugin", "/old/checkout/.opencode/coworker-analytics"]}))
    old_copy = e.cursor_skills / "alpha"  # an older install copied this skill
    write(old_copy / "SKILL.md", "old copy\n")
    write(e.cw / "coworker.yaml", "# my settings\nversion: '1'\n")
    write(e.cw / "memory" / "keep.txt", "my data\n")

    # install: one command
    r = run(e, "install", "--tracker-repo", "me/tracker", "--cloud-llm", "off")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (e.src / "walter-worker" / ".git").is_dir() and (e.src / "the-super-lab" / ".git").is_dir()
    build = json.loads((e.cw / "build.json").read_text())
    head = subprocess.run(["git", "-C", str(e.src / "walter-worker"), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    assert build["commit"] == head
    assert (e.cw / "bin" / "coworker").exists()

    tsl = e.src / "the-super-lab"
    want = {"alpha": str(tsl / "skills" / "alpha"),
            "spec-html-standard": str(tsl / "skills" / "spec-html-standard"),
            "beta": str(tsl / "import-skills" / "beta"),
            "dashboard": str(e.src / "walter-worker" / "skills" / "dashboard")}
    oc = links(e.oc_skills)
    for name, target in want.items():
        assert oc[name] == target
    assert "gamma" not in oc and "empty" not in oc and "notes.md" not in oc
    cur = links(e.cursor_skills)
    assert "alpha" not in cur and old_copy.is_dir() and (old_copy / "SKILL.md").read_text() == "old copy\n"
    assert {k: v for k, v in want.items() if k != "alpha"}.items() <= cur.items()
    assert str(old_copy) in r.stdout

    cfg = yaml_of(e)
    assert cfg["options"] == {"tracker_repo": "me/tracker", "cloud_llm": "off"}
    assert cfg["opencode"] == {"enabled": True}
    assert (e.cw / "coworker.yaml").read_text().startswith("# my settings\n")
    assert not (e.cw / "first-session-message.shown").exists()
    assert json.loads(e.oc_config.read_text()) == {"theme": "x", "plugin": ["other-plugin", e.plugin]}
    assert "model features (memory extraction, summaries) are off" in r.stdout

    # update: one command; a new skill appears, a removed one disappears
    write(e.tsl / "import-skills" / "delta" / "SKILL.md", "---\nname: delta\n---\n")
    shutil.rmtree(e.tsl / "import-skills" / "beta")
    commit_and_push(e.tsl, "skills change")
    write(e.ww / "src" / "ww" / "__init__.py", "VERSION = 'v2'\n")
    commit_and_push(e.ww, "code change")
    r = run(e, "update")
    assert r.returncode == 0, r.stdout + r.stderr
    new_head = subprocess.run(["git", "-C", str(e.src / "walter-worker"), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    assert new_head != head
    assert json.loads((e.cw / "build.json").read_text())["commit"] == new_head
    for folder in (e.oc_skills, e.cursor_skills):
        now = links(folder)
        assert now["delta"] == str(tsl / "import-skills" / "delta")
        assert "beta" not in now
    assert yaml_of(e)["options"] == {"tracker_repo": "me/tracker", "cloud_llm": "off"}

    # uninstall: one command; only this script's things go
    stranger = e.oc_skills / "mine"
    stranger.symlink_to(e.tmp)
    r = run(e, "uninstall")
    assert r.returncode == 0, r.stdout + r.stderr
    assert not e.src.exists()
    assert links(e.oc_skills) == {"mine": str(e.tmp)}
    assert links(e.cursor_skills) == {}
    assert old_copy.is_dir()
    assert json.loads(e.oc_config.read_text()) == {"theme": "x", "plugin": ["other-plugin"]}
    assert (e.cw / "memory" / "keep.txt").read_text() == "my data\n"
    assert (e.cw / "bin" / "coworker").exists() and (e.cw / "build.json").exists()
    cfg = yaml_of(e)
    assert cfg["options"]["tracker_repo"] == "me/tracker"
    assert cfg["opencode"] == {"enabled": False}
    assert "Kept the rest of" in r.stdout


def test_the_commands_of_the_readme_work_with_both_folder_names(env):
    """TST-FS: each line of the README as a user pastes it; only `curl` is a stand-in, which gives the script of this checkout."""
    lines = [line.split("`")[1] if "`" in line else line
             for line in (REPO / "README.md").read_text().splitlines() if "/setup/opencode-cursor.sh" in line]
    assert [line.split()[-1] for line in lines] == ["install", "update", "uninstall", "uninstall"]
    curl = env.fakebin / "curl"
    curl.write_text(f"#!/bin/sh\nexec cat '{SCRIPT}'\n")
    curl.chmod(0o755)

    def paste(line):
        r = subprocess.run(["sh", "-c", line], env=env.env, capture_output=True, text=True, start_new_session=True, timeout=120)
        assert r.returncode == 0, line + r.stdout + r.stderr

    paste(lines[0])
    write(env.ww / "skills" / "brand-new" / "SKILL.md", "---\nname: brand-new\n---\n")
    write(env.ww / "src" / "ww" / "__init__.py", "VERSION = 'v2'\n")
    commit_and_push(env.ww, "a new skill")
    paste(lines[1])
    clone = env.src / "walter-worker"
    head = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    assert json.loads((env.cw / "build.json").read_text())["commit"] == head
    assert links(env.oc_skills)["brand-new"] == str(clone / "skills" / "brand-new")
    paste(lines[2])
    assert not env.src.exists()
    paste(lines[0])
    curl.unlink()  # no network
    paste(lines[3])
    assert not env.src.exists()


def _own(clone: Path, what: str, tmp: Path) -> str:
    """Puts something of the user's own into the clone; gives the words that name it."""
    if what == "changed":
        write(clone / "pyproject.toml", "mine")
        return "pyproject.toml"
    if what == "new":
        write(clone / "my notes" / "a.txt", "mine")
        return "my notes/"
    if what == "ignored":
        write(clone / ".git" / "info" / "exclude", "CLAUDE.local.md\n")
        write(clone / "CLAUDE.local.md", "mine")
        return "CLAUDE.local.md"
    if what == "hidden by the settings":
        git("config", "status.showUntrackedFiles", "no", cwd=clone)
        write(clone / "a.txt", "mine")
        return "a.txt"
    if what in ("commit", "commit on a branch", "commit without a branch"):
        if what != "commit":
            git("switch", "-q", *(["-c", "mine"] if what == "commit on a branch" else ["--detach"]), cwd=clone)
        git("commit", "-q", "--allow-empty", "-m", "my commit", cwd=clone)
        if what == "commit on a branch":
            git("switch", "-q", "master", cwd=clone)
        return "my commit"
    if what == "stash":
        write(clone / "pyproject.toml", "mine")
        git("stash", "push", "-q", "-m", "my stash", cwd=clone)
        return "my stash"
    if what == "worktree":
        git("worktree", "add", "-q", "--detach", str(tmp / "second tree"), cwd=clone)
        return "second tree"
    if what == "commit in the reflog":
        git("commit", "-q", "--allow-empty", "-m", "my lost commit", cwd=clone)
        git("reset", "-q", "--hard", "HEAD~1", cwd=clone)
        return "my lost commit"
    if what == "commit of a missing worktree":
        git("worktree", "add", "-q", "--detach", str(tmp / "missing"), cwd=clone)
        git("commit", "-q", "--allow-empty", "-m", "my tree commit", cwd=tmp / "missing")
        shutil.rmtree(tmp / "missing")
        return "my tree commit"
    if what in ("skip-worktree", "assume-unchanged"):
        git("update-index", f"--{what}", "pyproject.toml", cwd=clone)
        write(clone / "pyproject.toml", "mine")
        return "pyproject.toml"
    if what == "hook":
        write(clone / ".git" / "hooks" / "pre-push", "mine")
        return "hooks/pre-push"
    (clone / ".git" / "HEAD").write_text("broken")
    return "git cannot read it"


OWN = ["changed", "new", "ignored", "hidden by the settings", "commit", "commit on a branch", "commit without a branch",
       "stash", "worktree", "commit in the reflog", "commit of a missing worktree", "skip-worktree", "assume-unchanged",
       "hook", "unreadable"]


@pytest.mark.parametrize("env", ["moved"], indirect=True)
@pytest.mark.parametrize("name", ["walter-worker", "the-super-lab"])
def test_uninstall_keeps_a_clone_with_own_work(env, name):
    write(env.tsl / "pyproject.toml", "")  # both have a file to change
    commit_and_push(env.tsl, "a file")
    for what in OWN:
        assert run(env, "install", "--cloud-llm", "off").returncode == 0
        clone = env.src / name
        named = _own(clone, what, env.tmp)
        before = {f: f.read_bytes() for f in clone.rglob("*") if f.is_file() and ".git" not in f.parts}
        r = run(env, "uninstall")
        assert r.returncode == 0, r.stdout + r.stderr
        assert named in r.stdout and f'rm -rf "{clone}"' in r.stdout, (what, r.stdout)
        assert before == {f: f.read_bytes() for f in clone.rglob("*") if f.is_file() and ".git" not in f.parts}, what
        assert [f.name for f in env.src.iterdir()] == [name], what   # the other clone went
        assert links(env.oc_skills) == {} and env.plugin not in env.oc_config.read_text()
        shutil.rmtree(clone)
        shutil.rmtree(env.tmp / "second tree", ignore_errors=True)


def test_uninstall_removes_a_clone_with_only_what_its_use_leaves(env):
    assert run(env, "install", "--cloud-llm", "off").returncode == 0
    clone = env.src / "walter-worker"
    git("checkout", "-q", "--detach", cwd=env.ww)
    git("commit", "-q", "--allow-empty", "-m", "a release on no branch", cwd=env.ww)
    git("tag", "v1", cwd=env.ww)
    git("push", "-q", "origin", "v1", cwd=env.ww)
    git("fetch", "-q", "--tags", cwd=clone)
    shutil.copy(REPO / ".gitignore", clone / ".git" / "info" / "exclude")
    for left in ("build/lib/a.py", "src/walter_worker.egg-info/PKG-INFO", "src/ww/__pycache__/a.pyc",
                 ".opencode/coworker-analytics/node_modules/a/index.js"):
        write(clone / left, "x")
    git("worktree", "add", "-q", "--detach", str(env.tmp / "gone"), cwd=clone)
    shutil.rmtree(env.tmp / "gone")
    r = run(env, "uninstall")
    assert r.returncode == 0 and not env.src.exists(), r.stdout + r.stderr


@pytest.mark.parametrize("env", ["moved"], indirect=True)
def test_uninstall_touches_nothing_but_its_clones(env):
    """Something else in src/, and folders that the user put elsewhere and linked."""
    assert run(env, "install", "--cloud-llm", "off").returncode == 0
    write(env.src / "my-tool" / "a.txt", "mine")
    elsewhere = env.tmp / "elsewhere"
    (env.src / "the-super-lab").rename(elsewhere)
    (env.src / "the-super-lab").symlink_to(elsewhere)
    r = run(env, "uninstall")
    assert r.returncode == 0 and "my-tool" in r.stdout
    assert [f.name for f in env.src.iterdir()] == ["my-tool"] and (elsewhere / "skills" / "alpha").is_dir()
    shutil.rmtree(env.src)
    assert run(env, "install", "--cloud-llm", "off").returncode == 0
    far = env.tmp / "far"
    env.src.rename(far)
    env.src.symlink_to(far)
    assert run(env, "uninstall").returncode == 0
    assert not os.path.lexists(env.src) and (far / "walter-worker" / ".git").is_dir()


def test_the_uninstall_works_with_a_build_that_has_no_package_ww(env):
    """The clone was updated and the program was not: the helpers then read the source in the clone (walter-worker TST-AE)."""
    env.oc_config.parent.mkdir(parents=True)
    assert run(env, "install", "--cloud-llm", "off").returncode == 0
    site = [p for p in sys.path if Path(p).name in ("site-packages", "dist-packages")]
    older = f"import sys; sys.path[:0] = {site!r}; exec(sys.argv.pop(1))"  # -S: not the editable install of this checkout
    python = env.cw / "bin/python"
    python.unlink()
    python.write_text(f"""#!/bin/sh
[ "$1 $2" = "-I -c" ] || exit 9
shift 2
exec "{sys.executable}" -I -S -c "{older}" "$@"
""")
    python.chmod(0o755)
    assert subprocess.run([str(python), "-I", "-c", "import yaml, click"]).returncode == 0
    assert subprocess.run([str(python), "-I", "-c", "import ww"], capture_output=True).returncode == 1
    shutil.copytree(REPO / "src/ww", env.src / "walter-worker/src/ww", dirs_exist_ok=True)
    r = run(env, "uninstall")
    assert r.returncode == 0, r.stdout + r.stderr
    assert not json.loads(env.oc_config.read_text()).get("plugin") and yaml_of(env)["opencode"] == {"enabled": False}


def test_opencode_config_changes_only_by_our_entry(env):
    """DSGN-L: an update leaves the file as it is; install then uninstall gives back the same content."""
    e = env
    e.oc_config.parent.mkdir(parents=True)
    original = {"theme": "x", "model": "café"}
    e.oc_config.write_text(json.dumps(original))
    assert run(e, "install", "--tracker-repo", "", "--cloud-llm", "off").returncode == 0
    assert json.loads(e.oc_config.read_text()) == {**original, "plugin": [e.plugin]}
    mine = '{"theme":"x","model":"café","plugin":["%s"]}' % e.plugin
    e.oc_config.write_text(mine)
    assert run(e, "update").returncode == 0
    assert e.oc_config.read_text() == mine, "nothing to change, so not rewritten"
    assert run(e, "uninstall").returncode == 0
    assert json.loads(e.oc_config.read_text()) == original


def test_opencode_config_is_copied_first_and_replaced_in_one_step(env):
    """QUES-O: as `ww sync` does. Through a link, and with the file's own permission bits."""
    e = env
    real = e.home / "dotfiles" / "opencode.json"
    write(real, '{"theme": "x"}')
    real.chmod(0o640)
    e.oc_config.parent.mkdir(parents=True)
    e.oc_config.symlink_to(real)
    inode = real.stat().st_ino
    r = run(e, "install", "--tracker-repo", "", "--cloud-llm", "off")
    assert r.returncode == 0, r.stdout + r.stderr
    copies = [p.read_text() for p in (e.cw / "backups").rglob("opencode.json")]
    assert copies == ['{"theme": "x"}']
    assert e.oc_config.is_symlink() and real.stat().st_ino != inode
    assert real.stat().st_mode & 0o777 == 0o640
    assert json.loads(real.read_text())["plugin"] == [e.plugin]
    assert [p.name for p in real.parent.iterdir()] == ["opencode.json"]


def test_personal_skills_only_on_request_and_kept_by_update(env):
    e = env
    (e.home / ".cursor").mkdir()
    assert run(e, "install", "--personal", "--cloud-llm", "deepseek").returncode == 0
    personal = str(e.src / "the-super-lab" / "personal-skills" / "gamma")
    assert links(e.oc_skills)["gamma"] == personal
    assert links(e.cursor_skills)["gamma"] == personal
    assert yaml_of(e)["options"] == {"tracker_repo": "", "cloud_llm": "deepseek"}
    r = run(e, "update")
    assert r.returncode == 0, r.stdout + r.stderr
    assert links(e.cursor_skills)["gamma"] == personal
    assert "model features" not in r.stdout


def settings_of(e) -> dict:
    file = e.cw / "walter-worker.json"
    return json.loads(file.read_text()) if file.is_file() else {}


def test_personal_skills_follow_the_profile(env):
    """PRD 2026-12-23 P0-2: they are linked only where the settings say this is a personal machine."""
    e = env
    (e.home / ".cursor").mkdir()
    write(e.cw / "walter-worker.json", json.dumps({"profile": "personal", "hooks": {"notify": False}}))
    assert run(e, "install", "--cloud-llm", "off").returncode == 0
    assert "gamma" in links(e.cursor_skills) and "gamma" in links(e.oc_skills)

    write(e.cw / "walter-worker.json", json.dumps({"profile": "work", "hooks": {"notify": False}}))
    r = run(e, "update")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "gamma" not in links(e.cursor_skills) and "gamma" not in links(e.oc_skills)
    assert "alpha" in links(e.cursor_skills)  # the other skills stay
    assert settings_of(e) == {"profile": "work", "hooks": {"notify": False}}  # the file is left as it was


def test_personal_on_the_command_line_is_kept_as_the_profile(env):
    e = env
    (e.home / ".cursor").mkdir()
    assert run(e, "install", "--cloud-llm", "off").returncode == 0
    assert "gamma" not in links(e.cursor_skills) and settings_of(e) == {}  # asked for nothing: nothing written
    r = run(e, "update", "--personal")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "gamma" in links(e.cursor_skills) and settings_of(e) == {"profile": "personal"}


def test_links_from_before_the_profile_make_the_machine_personal_once(env):
    e = env
    (e.home / ".cursor").mkdir()
    assert run(e, "install", "--personal", "--cloud-llm", "off").returncode == 0
    (e.cw / "walter-worker.json").unlink()  # as a machine set up before the profile existed
    assert run(e, "update").returncode == 0
    assert "gamma" in links(e.cursor_skills) and settings_of(e) == {"profile": "personal"}


def test_install_twice_behaves_like_update_and_keeps_options(env):
    e = env
    assert run(e, "install", "--tracker-repo", "me/t").returncode == 0
    r = run(e, "install")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "already in" in r.stdout
    assert yaml_of(e)["options"] == {"tracker_repo": "me/t", "cloud_llm": "off"}


def test_claude_code_plugin_present_means_no_options_asked(env):
    e = env
    write(e.home / ".claude" / "plugins" / "installed_plugins.json",
          json.dumps({"version": 2, "plugins": {"walter-worker@walter-worker": [{}]}}))
    r = run(e, "install", "--tracker-repo", "me/t")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "/plugin configure walter-worker@walter-worker" in r.stdout
    assert "options" not in (yaml_of(e) if (e.cw / "coworker.yaml").exists() else {})


def test_no_opencode_no_cursor_links_nothing(env):
    e = env
    (e.fakebin / "opencode").unlink()
    r = run(e, "install")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Neither opencode nor cursor" in r.stdout
    assert not e.oc_skills.exists() and not e.cursor_skills.exists()
    assert "opencode" not in yaml_of(e)


def test_refresh_reports_no_new_links_when_every_skill_is_left_alone(env):
    e = env
    assert run(e, "install", "--cloud-llm", "off").returncode == 0
    names = sorted(links(e.oc_skills))
    assert names
    for name in names:
        (e.oc_skills / name).unlink()
        write(e.oc_skills / name / "mine.txt", "mine\n")
    r = run(e, "update")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Skills linked into" not in r.stdout
    assert "No new skill links" in r.stdout
    assert f"0 new links, {len(names)} left alone" in r.stdout
    assert links(e.oc_skills) == {}
    assert all((e.oc_skills / name / "mine.txt").read_text() == "mine\n" for name in names)


def test_refresh_reports_linked_and_left_alone_counts_together(env):
    e = env
    write(e.oc_skills / "alpha" / "mine.txt", "mine\n")
    r = run(e, "install", "--cloud-llm", "off")
    assert r.returncode == 0, r.stdout + r.stderr
    made = links(e.oc_skills)
    assert "alpha" not in made and (e.oc_skills / "alpha" / "mine.txt").read_text() == "mine\n"
    assert "Skills linked into:" in r.stdout
    assert f"({len(made)} linked, 1 left alone)" in r.stdout
    assert str(e.oc_skills / "alpha") in r.stdout


def test_refresh_reports_zero_links_when_no_skill_is_found(env):
    e = env
    for root in (e.ww / "skills", e.tsl / "skills", e.tsl / "import-skills", e.tsl / "personal-skills"):
        shutil.rmtree(root, ignore_errors=True)
    commit_and_push(e.ww, "no skills")
    commit_and_push(e.tsl, "no skills")
    r = run(e, "install", "--cloud-llm", "off")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Skills linked into" not in r.stdout
    assert "No new skill links" in r.stdout
    assert "0 new links, no candidate skills" in r.stdout
    assert links(e.oc_skills) == {}


def test_refresh_counts_each_link_once_when_two_sources_share_a_skill(env):
    e = env
    write(e.ww / "skills" / "alpha" / "SKILL.md", "---\nname: alpha\n---\n")
    write(e.ww / "skills" / "zeta" / "SKILL.md", "---\nname: zeta\n---\n")
    commit_and_push(e.ww, "add alpha and zeta")
    r = run(e, "install", "--cloud-llm", "off")
    assert r.returncode == 0, r.stdout + r.stderr
    made = links(e.oc_skills)
    assert made.get("alpha") == str(e.src / "the-super-lab" / "skills" / "alpha")
    assert made.get("zeta") == str(e.src / "walter-worker" / "skills" / "zeta")
    assert f"({len(made)} linked)" in r.stdout
    assert f"({len(made) + 1} linked" not in r.stdout


def test_refresh_reports_links_that_failed_and_counts_only_real_links(env):
    e = env
    shutil.rmtree(e.ww / "skills", ignore_errors=True)
    shutil.rmtree(e.tsl / "skills")
    write(e.tsl / "skills" / "alpha" / "SKILL.md", "---\nname: alpha\n---\n")
    write(e.tsl / "skills" / "delta" / "SKILL.md", "---\nname: delta\n---\n")
    shutil.rmtree(e.tsl / "import-skills", ignore_errors=True)
    shutil.rmtree(e.tsl / "personal-skills", ignore_errors=True)
    commit_and_push(e.ww, "no skills")
    commit_and_push(e.tsl, "two skills")
    e.oc_skills.mkdir(parents=True)
    e.oc_skills.chmod(0o500)
    try:
        r = run(e, "install", "--cloud-llm", "off")
        assert r.returncode == 0, r.stdout + r.stderr
        assert links(e.oc_skills) == {}
        assert "Skills linked into" not in r.stdout
        assert "0 new links, 2 failed" in r.stdout
        assert "Could not link or remove, because ln -s or rm failed:" in r.stdout
        assert str(e.oc_skills / "alpha") in r.stdout
    finally:
        e.oc_skills.chmod(0o700)


def test_refresh_reports_failed_removal_of_old_links(env):
    e = env
    shutil.rmtree(e.ww / "skills", ignore_errors=True)
    shutil.rmtree(e.tsl / "skills")
    write(e.tsl / "skills" / "alpha" / "SKILL.md", "---\nname: alpha\n---\n")
    write(e.tsl / "skills" / "delta" / "SKILL.md", "---\nname: delta\n---\n")
    shutil.rmtree(e.tsl / "import-skills", ignore_errors=True)
    shutil.rmtree(e.tsl / "personal-skills", ignore_errors=True)
    commit_and_push(e.ww, "no skills")
    commit_and_push(e.tsl, "two skills")
    assert run(e, "install", "--cloud-llm", "off").returncode == 0
    assert sorted(links(e.oc_skills)) == ["alpha", "delta"]
    shutil.rmtree(e.tsl / "skills" / "delta")
    commit_and_push(e.tsl, "delta is gone")
    e.oc_skills.chmod(0o500)
    try:
        r = run(e, "update")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "Skills linked into" not in r.stdout
        assert "0 new links, 2 failed" in r.stdout
        failed = r.stdout.split("Could not link or remove, because ln -s or rm failed:", 1)[1]
        assert str(e.oc_skills / "alpha") in failed
        assert str(e.oc_skills / "delta") in failed
        assert subprocess.run(["git", "-C", str(e.tsl), "status", "--porcelain"],
                              capture_output=True, text=True, check=True).stdout == ""
    finally:
        e.oc_skills.chmod(0o700)


def test_refresh_reports_skipped_count_when_nothing_is_linked_and_links_failed(env):
    e = env
    shutil.rmtree(e.ww / "skills", ignore_errors=True)
    shutil.rmtree(e.tsl / "skills")
    write(e.tsl / "skills" / "alpha" / "SKILL.md", "---\nname: alpha\n---\n")
    write(e.tsl / "skills" / "delta" / "SKILL.md", "---\nname: delta\n---\n")
    shutil.rmtree(e.tsl / "import-skills", ignore_errors=True)
    shutil.rmtree(e.tsl / "personal-skills", ignore_errors=True)
    commit_and_push(e.ww, "no skills")
    commit_and_push(e.tsl, "two skills")
    write(e.oc_skills / "alpha" / "mine.txt", "mine\n")
    e.oc_skills.chmod(0o500)
    try:
        r = run(e, "install", "--cloud-llm", "off")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "Skills linked into" not in r.stdout
        assert "0 new links, 1 failed, 1 left alone" in r.stdout
    finally:
        e.oc_skills.chmod(0o700)


@pytest.mark.parametrize("shell", [["sh"], ["bash", "--posix"]])
def test_uninstall_reports_a_skills_folder_it_cannot_clean(env, shell):
    e = env
    assert run(e, "install", "--cloud-llm", "off").returncode == 0
    assert "alpha" in links(e.oc_skills)
    e.oc_skills.chmod(0o500)
    try:
        r = run_with(shell, e, "uninstall")
        assert r.returncode == 0, r.stdout + r.stderr
        assert str(e.oc_skills / "alpha") in r.stdout
        assert "Skill links removed from opencode and cursor." not in r.stdout
        assert "Some skill links were not removed" in r.stdout
        assert json.loads(e.oc_config.read_text()).get("plugin", []) == []
        assert not e.src.exists()
        assert yaml_of(e)["opencode"] == {"enabled": False}
    finally:
        e.oc_skills.chmod(0o700)


def test_refresh_counts_a_skipped_target_once_when_two_sources_share_a_skill(env):
    e = env
    write(e.ww / "skills" / "alpha" / "SKILL.md", "---\nname: alpha\n---\n")
    commit_and_push(e.ww, "add alpha")
    write(e.oc_skills / "alpha" / "mine.txt", "mine\n")
    r = run(e, "install", "--cloud-llm", "off")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "1 left alone" in r.stdout
    assert r.stdout.count(str(e.oc_skills / "alpha")) == 1
    assert not (e.oc_skills / "alpha").is_symlink()
    assert (e.oc_skills / "alpha" / "mine.txt").read_text() == "mine\n"


@pytest.mark.parametrize("args", [["install", "--cloud-llm", "openai"], ["frobnicate"], []])
def test_bad_arguments_exit_2(env, args):
    r = run(env, *args)
    assert r.returncode == 2
    assert not env.src.exists()


def test_help(env):
    r = run(env, "--help")
    assert r.returncode == 0 and "install" in r.stdout and "uninstall" in r.stdout


def test_failed_clone_exits_non_zero(env):
    e = env
    e.env["TSL_REPO_URL"] = f"file://{e.tmp / 'missing.git'}"
    r = run(e, "install")
    assert r.returncode == 1
    assert "could not clone" in r.stderr


def test_update_before_install_exits_non_zero(env):
    r = run(env, "update")
    assert r.returncode == 1 and "Run install first" in r.stderr
