"""`ww purge` (DSGN-G, ARD-M, PRD-G): TST-M in a temporary HOME.

Every test runs against a throwaway HOME with fake systemctl/launchctl on PATH; the real
HOME, systemd and launchd are never touched. A real terminal is not opened: the check that
stdin is a terminal is replaced, except in the test that proves piped input deletes nothing.
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from ww import cli_purge, migrate, purge, tmux_block
from ww.cli import main as cli_main

FAKE = r"""#!/bin/sh
echo "$(basename "$0") $*" >> "$FAKE_CALLS"
exit 0
"""

USER_TOP = "# Personal Working Context\n\nMy own notes, kept.\r\n\n"
FEATURE = ("<!-- FEATURE:demo START -->\n## Active Feature: demo\n\n> text\n"
           "<!-- FEATURE:demo END -->\n\n")
USER_MID = "## Principles\n\n- mine, not coworker's\n\n"
RULES = "<!-- COWORKER:RULES START -->\n## Standing Rules\n- a rule\n<!-- COWORKER:RULES END -->\n\n"
STATIC = "<!-- COWORKER:STATIC START -->\n## Project Catalog\n<!-- COWORKER:STATIC END -->\n"
MEMORY = "<!-- MEMORY:my proj START -->\nremembered\n<!-- MEMORY:my proj END -->\n"
WRONG = "<!-- WRONG-HISTORY START -->\nrule\n<!-- WRONG-HISTORY END -->\n"
USER_END = "tail line\n"
LOCAL_MD = USER_TOP + FEATURE + USER_MID + RULES + STATIC + MEMORY + WRONG + USER_END
KEPT_MD = USER_TOP + USER_MID + USER_END
BLOCK_NAMES = ["FEATURE:demo", "COWORKER:RULES", "COWORKER:STATIC", "MEMORY:my proj",
               "WRONG-HISTORY"]


def snapshot(root: Path) -> dict[str, str]:
    """Every path under root: a hash of a file, the target of a link, or 'dir'."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            p = Path(dirpath) / name
            rel = str(p.relative_to(root))
            if rel == "calls.log":  # the fakes' own record
                continue
            if p.is_symlink():
                out[rel] = "link:" + os.readlink(p)
            elif p.is_dir():
                out[rel] = "dir"
            else:
                out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    cw = home / ".coworker"
    files = {
        "bin/coworker": "#!/bin/sh\n",
        "tools/abc123/lib/thing.py": "x = 1\n" * 100,
        "build.json": '{"build": "abc123"}\n',
        "tracker/issue-1.md": "local tracker item\n",
        "backups/settings.json.bak": "{}\n",
        ".env": "DEEPSEEK_API_KEY=not-a-real-key\n",
        "memory/qdrant-server/storage/segment": "v" * 5000,
        "analytics.db": "d" * 2048,
    }
    for rel, text in files.items():
        (cw / rel).parent.mkdir(parents=True, exist_ok=True)
        (cw / rel).write_text(text)
    project = tmp_path / "projects" / "proj"
    project.mkdir(parents=True)
    (project / "CLAUDE.local.md").write_bytes(LOCAL_MD.encode())
    (project / "CLAUDE.md").write_text("# Project rules\n<!-- COWORKER:STATIC START -->\nold\n"
                                       "<!-- COWORKER:STATIC END -->\n")
    (cw / "project.yaml").write_text(
        f"projects:\n  - name: proj\n    local_path: {project}\n"
        f"  - name: gone\n    local_path: {tmp_path / 'missing'}\n")
    local_bin = home / ".local" / "bin"
    local_bin.mkdir(parents=True)
    (local_bin / "coworker").symlink_to(cw / "bin" / "coworker")
    (local_bin / "other-tool").write_text("not ours\n")
    units = home / ".config" / "systemd" / "user"
    units.mkdir(parents=True)
    for name in ("walter-worker-dashboard.service", "walter-worker-check.service",
                 "walter-worker-check.timer", "unrelated.service"):
        (units / name).write_text(f"[Unit]\nDescription={name}\n")
    (home / ".coworker-notes").write_text("a file next to ~/.coworker, not ours\n")
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("# global rules\n")

    fakebin = tmp_path / "fakebin"
    fakebin.mkdir()
    for name in ("systemctl", "launchctl", "crontab"):
        (fakebin / name).write_text(FAKE)
        (fakebin / name).chmod(0o755)
    calls = tmp_path / "calls.log"
    calls.touch()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("PATH", f"{fakebin}{os.pathsep}/usr/bin:/bin")
    monkeypatch.setenv("FAKE_CALLS", str(calls))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(cli_purge, "_stdin_is_tty", lambda: True)
    assert Path.home() == home  # never the real HOME

    class Env:
        pass
    e = Env()
    e.root, e.home, e.cw, e.project, e.units, e.local_bin = tmp_path, home, cw, project, units, local_bin
    e.calls = lambda: calls.read_text().splitlines()
    return e


def run(*args, input=None):
    return CliRunner().invoke(cli_main, ["purge", *args], input=input)


def install_plugins(home: Path, *keys: str, config: Path | None = None):
    f = (config or home / ".claude") / "plugins" / "installed_plugins.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"version": 2, "plugins": {
        k: [{"scope": "user", "installPath": "/x"}] for k in keys}}))


# ── refusing while installed ────────────────────────────────────────────────

def test_refuses_while_plugin_installed_and_names_command(env):
    install_plugins(env.home, "walter-worker@walter-worker", "the-super-lab@walter-worker",
                    "mattpocock-skills@walter-worker", "blader-humanizer@walter-worker",
                    "op7418-humanizer-zh@walter-worker")
    before = snapshot(env.root)
    r = run(input="yes\n")
    assert r.exit_code != 0
    assert "claude plugin uninstall walter-worker@walter-worker --prune -y" in r.output
    assert "the-super-lab@walter-worker" not in r.output.replace("walter-worker@walter-worker", "")
    assert "mattpocock-skills" not in r.output and "humanizer" not in r.output
    assert "Nothing was deleted" in r.output
    assert snapshot(env.root) == before


def test_refuses_for_personal_plugin_alone(env):
    install_plugins(env.home, "the-super-lab-personal@walter-worker", "other@elsewhere")
    r = run(input="yes\n")
    assert r.exit_code != 0
    assert "claude plugin uninstall the-super-lab-personal@walter-worker" in r.output
    assert "other@elsewhere" not in r.output


def test_reads_plugins_from_claude_config_dir(env, monkeypatch):
    config = env.root / "claude-config"
    install_plugins(env.home, "walter-worker@walter-worker", config=config)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    assert run(input="yes\n").exit_code != 0
    assert env.cw.exists()


def test_super_lab_installed_alone_is_named(env):
    install_plugins(env.home, "the-super-lab@walter-worker")
    assert purge.blockers(env.home) == ["claude plugin uninstall the-super-lab@walter-worker"]


def test_imported_skills_installed_alone_are_named(env):
    install_plugins(env.home, "mattpocock-skills@walter-worker", "blader-humanizer@walter-worker")
    assert purge.blockers(env.home) == ["claude plugin uninstall blader-humanizer@walter-worker",
                                        "claude plugin uninstall mattpocock-skills@walter-worker"]


def test_other_plugins_do_not_block(env):
    install_plugins(env.home, "something@other-market")
    assert purge.blockers(env.home) == []


@pytest.mark.parametrize("how", ["clone", "opencode-link", "cursor-link"])
def test_refuses_while_script_installed(env, how):
    src = env.cw / "src" / "walter-worker"
    if how == "clone":
        (src / ".git").mkdir(parents=True)
    else:
        (src / "skills" / "a-skill").mkdir(parents=True)
        folder = env.home / (".config/opencode/skills" if how == "opencode-link" else ".cursor/skills")
        folder.mkdir(parents=True)
        (folder / "a-skill").symlink_to(src / "skills" / "a-skill")
    before = snapshot(env.root)
    r = run(input="yes\n")
    assert r.exit_code != 0
    assert "sh ~/.coworker/src/walter-worker/setup/opencode-cursor.sh uninstall" in r.output
    assert snapshot(env.root) == before


def test_refuses_while_the_block_is_in_the_tmux_configuration(env):
    """TST-BF. setup --remove comes before statusline off: only then the status line from before is put back."""
    conf = env.home / ".tmux.conf"
    conf.write_text(tmux_block.BLOCK + "set -g mouse on\n")
    (env.home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": migrate.draw_command()}}))
    assert purge.blockers(env.home) == ["ww setup --remove", "ww statusline off"]
    (env.home / ".claude" / "settings.json").unlink()
    before = snapshot(env.root)
    r = run(input="yes\n")
    assert r.exit_code != 0
    assert "  ww setup --remove\n" in r.output and "Nothing was deleted" in r.output
    assert snapshot(env.root) == before
    conf.write_text("set -g mouse on\n")
    assert run(input="yes\n").exit_code == 0
    assert not env.cw.exists() and conf.read_text() == "set -g mouse on\n"


def test_foreign_skill_links_do_not_block(env):
    folder = env.home / ".cursor" / "skills"
    folder.mkdir(parents=True)
    (env.root / "elsewhere").mkdir()
    (folder / "x").symlink_to(env.root / "elsewhere")
    assert not purge.script_installed(env.home)


# ── listing ─────────────────────────────────────────────────────────────────

SIZE = r"\d+(\.\d)? (B|KB|MB|GB|TB)"


def test_dry_run_lists_every_path_with_sizes(env):
    before = snapshot(env.root)
    r = run("--dry-run")
    assert r.exit_code == 0, r.output
    out = r.output
    assert "Type yes" not in out
    assert re.search(rf"{re.escape(str(env.cw))}/\s+{SIZE} in all", out)
    assert "the program itself, the local tracker, the backups and the Qdrant data. " \
           "A .env file here goes too; walter-worker does not read it." in out
    assert "API keys" not in out  # keys are read from the environment only
    for child in ("bin/", "tools/", "build.json", "tracker/", "backups/", ".env", "memory/",
                  "analytics.db", "project.yaml"):
        assert re.search(rf"^    {re.escape(child)}\s+{SIZE}$", out, re.M), child
    assert re.search(rf"{re.escape(str(env.local_bin / 'coworker'))}\s+{SIZE}", out)
    for unit in ("walter-worker-dashboard.service", "walter-worker-check.service",
                 "walter-worker-check.timer"):
        assert re.search(rf"{re.escape(str(env.units / unit))}\s+{SIZE}", out)
    assert "unrelated.service" not in out
    assert f"walter-worker blocks in {env.project / 'CLAUDE.local.md'}: " + ", ".join(BLOCK_NAMES) in out
    assert "CLAUDE.md:" not in out.replace("CLAUDE.local.md:", "")
    assert "other-tool" not in out
    assert snapshot(env.root) == before


def test_dry_run_while_installed_shows_both(env):
    install_plugins(env.home, "walter-worker@walter-worker")
    r = run("--dry-run")
    assert r.exit_code == 0
    assert "claude plugin uninstall walter-worker@walter-worker --prune -y" in r.output
    assert str(env.cw) in r.output


def test_unreadable_catalog_refuses(env):
    (env.cw / "project.yaml").write_text("projects: [unclosed\n")
    before = snapshot(env.root)
    r = run(input="yes\n")
    assert r.exit_code != 0
    assert "Cannot read the project catalog" in r.output
    assert snapshot(env.root) == before


# ── confirmation ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("answer", ["no\n", "\n", "", "y\n", "yes please\n", "YESS\n"])
def test_any_answer_but_yes_deletes_nothing(env, answer):
    before = snapshot(env.root)
    r = run(input=answer)
    assert r.exit_code != 0
    assert "Type yes" in r.output
    assert "Nothing was deleted" in r.output
    assert snapshot(env.root) == before
    assert env.calls() == []


def test_no_terminal_deletes_nothing_even_with_yes(env, monkeypatch):
    monkeypatch.setattr(cli_purge, "_stdin_is_tty", lambda: False)
    before = snapshot(env.root)
    r = run(input="yes\n")
    assert r.exit_code != 0
    assert "Nothing was deleted" in r.output
    assert snapshot(env.root) == before


# ── deleting ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("answer", ["yes\n", "  YES \n"])
def test_yes_deletes_everything_listed_and_nothing_else(env, answer):
    before = snapshot(env.root)
    claude_md = (env.project / "CLAUDE.md").read_bytes()
    r = run(input=answer)
    assert r.exit_code == 0, r.output
    assert not env.cw.exists()
    assert not (env.local_bin / "coworker").exists() and not (env.local_bin / "coworker").is_symlink()
    for unit in ("walter-worker-dashboard.service", "walter-worker-check.service",
                 "walter-worker-check.timer"):
        assert not (env.units / unit).exists()
    assert any("disable --now" in c for c in env.calls())
    assert (env.project / "CLAUDE.local.md").read_bytes() == KEPT_MD.encode()
    assert (env.project / "CLAUDE.md").read_bytes() == claude_md
    assert "Issues already posted to GitHub are not deleted" in r.output
    assert "Qdrant program by hand" in r.output
    after = snapshot(env.root)
    gone = {k for k in before if k not in after}
    changed = {k for k in after if after[k] != before.get(k)}
    expected_gone = {k for k in before if k == "home/.coworker" or k.startswith("home/.coworker/")}
    expected_gone |= {"home/.local/bin/coworker"} | {
        f"home/.config/systemd/user/{u}" for u in (
            "walter-worker-dashboard.service", "walter-worker-check.service",
            "walter-worker-check.timer")}
    assert gone == expected_gone
    assert changed == {"projects/proj/CLAUDE.local.md"}


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the fixture writes systemd units")
@pytest.mark.parametrize("answer,deleted", [(b"no\n", False), (b"yes\n", True)])
def test_real_terminal(env, answer, deleted):
    """The real program on a real pseudo-terminal, not CliRunner: the prompt and the answer."""
    import pty
    master, slave = pty.openpty()
    proc = subprocess.Popen(
        [sys.executable, "-c", "from ww.cli import main; main()", "purge"],
        stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env={**os.environ, "PYTHONPATH": str(Path(purge.__file__).parents[1])})
    os.close(slave)
    os.write(master, answer)
    out = proc.communicate(timeout=60)[0].decode()
    os.close(master)
    assert "Type yes to delete all of this" in out
    assert (proc.returncode == 0) == deleted, out
    assert env.cw.exists() != deleted
    assert ("Issues already posted to GitHub are not deleted" in out) == deleted


def test_real_file_at_local_bin_is_kept(env):
    link = env.local_bin / "coworker"
    link.unlink()
    link.write_text("#!/bin/sh\necho old pip install\n")
    assert "(the link to" not in run("--dry-run").output
    r = run(input="yes\n")
    assert r.exit_code == 0, r.output
    assert link.read_text() == "#!/bin/sh\necho old pip install\n"
    assert not env.cw.exists()


def test_link_to_somewhere_else_is_kept(env):
    link = env.local_bin / "coworker"
    link.unlink()
    link.symlink_to(env.local_bin / "other-tool")
    assert run(input="yes\n").exit_code == 0
    assert link.is_symlink()


def _short_name(env) -> Path:
    """The second name of the program, as the installer leaves it (analytics-dashboard ARD-DK, TST-FM)."""
    (env.cw / "bin" / "ww").write_text("#!/bin/sh\n")
    (env.local_bin / "ww").symlink_to(env.cw / "bin" / "ww")
    return env.local_bin / "ww"


def test_the_short_name_ww_is_listed_and_removed_with_coworker(env):
    short = _short_name(env)
    listed = run("--dry-run").output
    assert f"{short} " in listed and "(the link to ~/.coworker/bin/ww)" in listed
    assert "(the link to ~/.coworker/bin/coworker)" in listed
    assert short.is_symlink()                         # a dry run deletes nothing
    assert run(input="yes\n").exit_code == 0
    for gone in (short, env.local_bin / "coworker"):
        assert not gone.exists() and not gone.is_symlink()
    assert (env.local_bin / "other-tool").read_text() == "not ours\n"


@pytest.mark.parametrize("kind", ["file", "link"])
def test_a_ww_of_another_program_is_kept(env, kind):
    short = _short_name(env)
    short.unlink()
    if kind == "file":
        short.write_text("#!/bin/sh\necho another program\n")
    else:
        short.symlink_to(env.local_bin / "other-tool")
    assert "bin/ww)" not in run("--dry-run").output
    assert run(input="yes\n").exit_code == 0
    assert short.is_symlink() if kind == "link" else short.read_text() == "#!/bin/sh\necho another program\n"
    assert not env.cw.exists()


def test_nothing_is_imported_after_coworker_is_deleted(env, monkeypatch):
    """purge runs from ~/.coworker/bin/coworker: once that is gone, no module can be loaded."""
    class NoImports:
        def find_spec(self, name, path=None, target=None):
            raise ImportError(f"import of {name} after ~/.coworker was deleted")

    real = purge.execute

    def execute_then_block(*a, **kw):
        result = real(*a, **kw)
        sys.meta_path.insert(0, NoImports())
        return result

    monkeypatch.setattr(purge, "execute", execute_then_block)
    try:
        r = run(input="yes\n")
    finally:
        sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, NoImports)]
    assert r.exit_code == 0, (r.output, r.exception)
    assert "Issues already posted to GitHub are not deleted" in r.output


def test_handmade_qdrant_unit_is_named_and_kept(env):
    unit = env.units / "coworker-qdrant.service"
    unit.write_text("[Unit]\n")
    r = run(input="yes\n")
    assert r.exit_code == 0
    assert f"systemctl --user disable --now coworker-qdrant && rm {unit}" in r.output
    assert unit.exists()


def test_macos_launch_agents_are_removed(env, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    agents = env.home / "Library" / "LaunchAgents"
    agents.mkdir(parents=True)
    for label in ("com.walter-worker.dashboard", "com.walter-worker.check", "com.other.app"):
        (agents / f"{label}.plist").write_text("<plist/>\n")
    out = run("--dry-run").output
    assert "com.walter-worker.dashboard.plist" in out and "com.other.app" not in out
    r = run(input="yes\n")
    assert r.exit_code == 0, r.output
    assert sorted(p.name for p in agents.iterdir()) == ["com.other.app.plist"]
    assert any(c.startswith("launchctl bootout") for c in env.calls())


def test_worktrees_of_a_catalogued_project_are_covered(env, tmp_path):
    git = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]
    repo = env.project
    subprocess.run([*git, "init", "-q", str(repo)], check=True)
    (repo / ".gitignore").write_text("CLAUDE.local.md\n")
    subprocess.run([*git, "-C", str(repo), "add", ".gitignore", "CLAUDE.md"], check=True)
    subprocess.run([*git, "-C", str(repo), "commit", "-qm", "init"], check=True)
    wt = tmp_path / "projects" / "proj-wt"
    subprocess.run([*git, "-C", str(repo), "worktree", "add", "-q", str(wt)], check=True)
    (wt / "CLAUDE.local.md").write_text("mine\n\n" + FEATURE)
    r = run(input="yes\n")
    assert r.exit_code == 0, r.output
    assert (wt / "CLAUDE.local.md").read_text() == "mine\n\n"


def test_coworker_dir_as_a_link_deletes_its_target(env, tmp_path):
    real = tmp_path / "data-disk" / "coworker"
    real.parent.mkdir()
    env.cw.rename(real)
    env.cw.symlink_to(real)
    (env.local_bin / "coworker").unlink()
    r = run(input="yes\n")
    assert r.exit_code == 0, r.output
    assert not env.cw.is_symlink() and not real.exists()
    assert real.parent.exists()


def test_coworker_dir_linked_to_home_is_refused(env):
    shutil.rmtree(env.cw)
    env.cw.symlink_to(env.home)
    before = snapshot(env.root)
    r = run(input="yes\n")
    assert r.exit_code != 0
    assert "purge will not delete it" in r.output
    assert snapshot(env.root) == before


def test_nothing_to_purge(env):
    shutil.rmtree(env.cw)
    (env.local_bin / "coworker").unlink()
    for unit in ("walter-worker-dashboard.service", "walter-worker-check.service",
                 "walter-worker-check.timer"):
        (env.units / unit).unlink()
    r = run(input="yes\n")
    assert r.exit_code == 0
    assert "Nothing to purge" in r.output


# ── units ───────────────────────────────────────────────────────────────────

def test_strip_blocks_keeps_everything_else_byte_for_byte():
    text, names = purge.strip_blocks(LOCAL_MD)
    assert text == KEPT_MD
    assert names == BLOCK_NAMES


def test_strip_blocks_leaves_unclosed_and_foreign_markers():
    text = ("a\n<!-- FEATURE:x START -->\nno end\n<!-- PROTECTED START -->\nuser\n"
            "<!-- PROTECTED END -->\n<!-- FEATURE:y START -->\n<!-- FEATURE:z END -->\n")
    assert purge.strip_blocks(text) == (text, [])


def test_strip_blocks_old_initiative_marker():
    text = "a\n<!-- INITIATIVE:old START -->\nx\n<!-- INITIATIVE:old END -->\nb\n"
    assert purge.strip_blocks(text) == ("a\nb\n", ["INITIATIVE:old"])


@pytest.mark.parametrize("n,text", [(0, "0 B"), (1023, "1023 B"), (1024, "1.0 KB"),
                                    (5 * 1024 ** 3 + 600 * 1024 ** 2, "5.6 GB"),
                                    (3 * 1024 ** 4, "3.0 TB")])
def test_human(n, text):
    assert purge.human(n) == text


# ── what cannot be read, and what purge does not reach ──────────────────────

OPEN, CLOSE = "<!-- COWORKER:RULES START -->", "<!-- COWORKER:RULES END -->"


def test_the_blocks_go_from_both_names(env):
    """walter-worker TST-AM."""
    new, old = env.project / "AGENTS.local.md", env.project / "CLAUDE.local.md"
    new.write_bytes(LOCAL_MD.encode())
    r = run(input="yes\n")
    assert r.exit_code == 0, r.output
    assert new.read_bytes() == old.read_bytes() == KEPT_MD.encode()
    assert str(new) in r.output and str(old) in r.output


def test_text_after_a_block_left_open_is_kept(env):
    """The next whole block of the same name must not take the user's text above it along."""
    f = env.project / "CLAUDE.local.md"
    f.write_text(f"top\n{OPEN}\nold\nMY NOTES\n{OPEN}\nnew\n{CLOSE}\nend\n")
    r = run(input="yes\n")
    assert r.exit_code == 0, r.output
    assert f.read_text() == f"top\n{OPEN}\nold\nMY NOTES\nend\n"
    assert f"{f}: the block COWORKER:RULES has no end marker of its own" in r.output


def test_a_file_in_another_encoding_loses_only_the_blocks(env):
    f = env.project / "CLAUDE.local.md"
    f.write_bytes(f"caf\xe9\r\n{OPEN}\r\nx\r\n{CLOSE}\r\n\r\nend\r\n".encode("latin-1"))
    assert run(input="yes\n").exit_code == 0
    assert f.read_bytes() == b"caf\xe9\r\nend\r\n"


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads everything")
def test_a_file_that_cannot_be_read_refuses(env):
    f = env.project / "CLAUDE.local.md"
    f.chmod(0)
    r = run(input="yes\n")
    f.chmod(0o644)
    assert r.exit_code == 1 and str(f) in r.output and "Nothing was deleted" in r.output
    assert (env.cw / "project.yaml").is_file()


@pytest.mark.parametrize("rel", ["plugins/installed_plugins.json", "settings.json"])
def test_a_broken_claude_file_refuses(env, rel):
    """It may say that a plugin is installed, or that the status line is ours."""
    f = env.home / ".claude" / rel
    f.parent.mkdir(exist_ok=True)
    f.write_text('{"plugins": ')
    r = run(input="yes\n")
    assert r.exit_code == 1 and str(f) in r.output and "Nothing was deleted" in r.output
    assert env.cw.is_dir()


def test_refuses_while_old_hooks_call_coworker(env):
    """Every session would run hooks that are gone."""
    settings = env.home / ".claude" / "settings.json"
    settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": f"{env.cw}/analytics/hooks/on-stop.sh"},
        {"type": "command", "command": "mine"}]}]}}))
    r = run(input="yes\n")
    assert r.exit_code == 1 and env.cw.is_dir()
    [command] = [line.strip() for line in r.output.splitlines() if "strip-hooks" in line]
    subprocess.run(shlex.split(command), check=True, capture_output=True)  # there is no ~/.coworker/bin/python here
    assert json.loads(settings.read_text())["hooks"]["Stop"] == [{"hooks": [{"type": "command", "command": "mine"}]}]
    assert run(input="yes\n").exit_code == 0


def test_handmade_dashboard_and_cron_lines_are_named(env):
    (env.units / "coworker-dashboard.service").write_text("[Service]\n")
    crontab = env.root / "fakebin" / "crontab"
    crontab.write_text('#!/bin/sh\necho "*/30 * * * * coworker check"\n')
    crontab.chmod(0o755)
    r = run(input="yes\n")
    assert r.exit_code == 0
    after = r.output.split("Purged.")[1]
    assert "coworker-dashboard.service" in after and "crontab: */30 * * * * coworker check" in after


def test_a_project_folder_that_is_not_there_is_named(env):
    """On a disk that is not mounted its blocks would stay, and the file that says where it is goes."""
    assert f"{env.root / 'missing'} is not there" in run("--dry-run").output


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads everything")
def test_a_closed_data_folder_is_said_without_a_traceback(env):
    env.cw.chmod(0)
    r = run("--dry-run")
    env.cw.chmod(0o755)
    assert r.exit_code == 1 and isinstance(r.exception, SystemExit) and str(env.cw) in r.output


@pytest.mark.parametrize("content", ['{"plugins": 5}', '{"plugins": [{"a": 1}]}'])
def test_a_plugin_list_of_another_shape_refuses(env, content):
    install_plugins(env.home)
    (env.home / ".claude" / "plugins" / "installed_plugins.json").write_text(content)
    r = run(input="yes\n")
    assert r.exit_code == 1 and "Nothing was deleted" in r.output


def test_a_crontab_that_is_not_utf8_does_not_stop_purge(env):
    (env.root / "fakebin" / "crontab").write_text("#!/bin/sh\nprintf '# caf\\351\\n'\n")
    assert run(input="yes\n").exit_code == 0
    assert not env.cw.exists()


def test_worktrees_out_of_reach_are_named(env):
    git = ["git", "-C", str(env.project), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    subprocess.run([*git, "worktree", "add", "-q", str(env.root / "disk" / "wt")], check=True)
    (env.root / "disk").rename(env.root / "away")
    assert f"{env.root / 'disk' / 'wt'} is not there" in run("--dry-run").output
    (env.root / "fakebin" / "git").write_text("#!/bin/sh\necho dubious ownership >&2; exit 128\n")
    (env.root / "fakebin" / "git").chmod(0o755)
    assert f"git cannot read {env.project}" in run("--dry-run").output
