"""One place for our folder and our variables, in Python and in the shell (TST-AA, DSGN-L).

The first half compares coworker/places.py and analytics/hooks/places.sh; the second is the guard.
"""
import ast
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from coworker import places

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "src/coworker/places.py"
SHELL = ROOT / "src/coworker/analytics/hooks/places.sh"
#: The shells that source places.sh: bash for the hooks, sh for setup/coworker-installer.sh. PLACES_BASH adds
#: another one, such as a bash 3.2 for macOS.
SHELLS = [s for s in ("bash", "sh", "dash", os.environ.get("PLACES_BASH")) if s and shutil.which(s)]


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    for name in [n for n in os.environ if n.startswith(("WW_", "COWORKER_"))]:
        monkeypatch.delenv(name)
    return path


def sh(code: str, shell: str = "bash", **env: str) -> str:
    """What `code` prints after places.sh was sourced under set -eu. A message on standard error is a failure."""
    done = subprocess.run([shell, "-euc", f'. "{SHELL}"; {code}'], capture_output=True, text=True,
                          env={**os.environ, **env}, timeout=30)
    assert (done.returncode, done.stderr) == (0, ""), (shell, code, done)
    return done.stdout


def tree(home: Path) -> dict[str, str]:
    """Every path below the home folder and what it is; a link with where it leads."""
    return {str(p.relative_to(home)): f"link to {os.readlink(p)}" if p.is_symlink() else "folder" if p.is_dir() else "file"
            for p in home.rglob("*")}


# ── the folder in the home folder ───────────────────────────────────────────


def _old(home):
    (home / ".coworker").mkdir()


def _new(home):
    (home / ".ww").mkdir()
    (home / ".ww/.walter-worker").touch()


def _foreign(home):
    (home / ".ww").mkdir()


def _link(home, text=".ww"):
    (home / ".coworker").symlink_to(text)


MADE = {".ww": "folder", ".ww/.walter-worker": "file", ".coworker": "link to .ww"}
OLD_MADE = {".coworker": "folder", ".coworker/.walter-worker": "file"}
#: The case: how the home folder looks, the folder that counts, whether a line says why, and what making adds.
HOMES = {
    "neither: a new machine": (lambda h: None, ".ww", False, MADE),
    "only the old one": (_old, ".coworker", False, {}),
    "only the new one": (_new, ".ww", False, {}),
    "the new one and its link": (lambda h: (_new(h), _link(h)), ".ww", False, {}),
    "both are real folders, the new one is ours": (lambda h: (_new(h), _old(h)), ".ww", False, {}),
    "both are real folders, the new one is not ours": (lambda h: (_foreign(h), _old(h)), ".coworker", True, {}),
    "a .ww that is not ours and no old one": (_foreign, ".coworker", True, OLD_MADE),
    "a file .ww that is not ours": (lambda h: (h / ".ww").touch(), ".coworker", True, OLD_MADE),
    "a .ww that leads nowhere": (lambda h: (h / ".ww").symlink_to("/no/such/disk"), ".coworker", True, OLD_MADE),
    "a move stopped before its swap": (lambda h: (_old(h), (h / ".ww").symlink_to(".ww")), ".coworker", False, {}),
    "the same, with a full path in the link":
        (lambda h: (_old(h), (h / ".ww").symlink_to(h / ".ww")), ".coworker", False, {}),
    "a .ww that leads to itself, and no old one": (lambda h: (h / ".ww").symlink_to(".ww"), ".ww", False, MADE),
    "making was stopped after the link": (_link, ".ww", False, MADE),
    "the same, with a full path": (lambda h: _link(h, h / ".ww"), ".ww", False,
                                   {k: v for k, v in MADE.items() if k != ".coworker"}),
    "making was stopped before the marker":
        (lambda h: (_foreign(h), _link(h)), ".coworker", False, {".ww/.walter-worker": "file"}),
    "the new name is a link to the old folder":
        (lambda h: (_old(h), (h / ".ww").symlink_to(".coworker")), ".coworker", False, {}),
    "ours, and .ww is a link to another disk":
        (lambda h: (_new(h), (h / ".ww").rename(h / "disk"), (h / ".ww").symlink_to("disk")), ".ww", False, {}),
    "the old folder is on a disk that is away": (lambda h: _link(h, "/no/such/disk"), ".coworker", False, {}),
}


@pytest.fixture(params=HOMES.values(), ids=HOMES)
def case(request, home):
    make, name, says_why, adds = request.param
    make(home)
    return home, name, says_why, adds


def test_the_folder_that_counts_is_the_same_in_python_and_in_the_shell(case):
    home, name, says_why, _ = case
    before = tree(home)
    assert places.folder() == home / name
    why = places.why_old()
    assert bool(why) == says_why and "\n" not in why
    for shell in SHELLS:
        assert sh('ww_folder; printf "%s|%s" "$ww_dir" "$ww_why_old"', shell) == f"{home / name}|{why}", shell
    assert tree(home) == before, "asking made something"


@pytest.mark.parametrize("by", ["python", *SHELLS])
def test_making_the_folder(case, by):
    home, name, _, adds = case
    before = tree(home)
    made = str(places.make_folder()) if by == "python" else sh('ww_make_folder; printf %s "$ww_dir"', by)
    after = tree(home)
    assert after == {**before, **adds}
    # A making that was stopped is finished, and then the new name counts.
    assert made == str(home / (".ww" if ".ww/.walter-worker" in after else name)) == str(places.folder())
    assert sh('ww_make_folder; printf "%s|%s" "$ww_dir" "$ww_why_old"') == f"{made}|{places.why_old()}"
    assert places.make_folder() == Path(made) and tree(home) == after, "a second run changed something"


def test_an_old_folder_that_appears_while_the_new_one_is_made_is_used(home, monkeypatch):
    """An older hook runs `mkdir -p ~/.coworker/…` after we saw that nothing is there."""
    _old(home)
    (home / ".coworker/kept").touch()
    before = tree(home)
    monkeypatch.setattr(places, "folder", lambda: home / ".ww")
    assert places.make_folder() == home / ".coworker"
    late = 'ww_folder() { _ww_home=$HOME; _ww_new=$HOME/.ww; _ww_old=$HOME/.coworker; ww_dir=$_ww_new; ww_why_old=; }; '
    for shell in SHELLS:
        assert sh(late + 'ww_make_folder; printf %s "$ww_dir"', shell) == str(home / ".coworker")
    assert tree(home) == before


def test_a_home_folder_that_does_not_exist_yet_is_made(home):
    for number, make in enumerate((lambda: places.make_folder(), lambda: sh("ww_make_folder"))):
        os.environ["HOME"] = str(home / str(number) / "new")
        make()
        assert tree(home / str(number) / "new") == MADE


def test_sessions_that_make_the_folder_at_once_get_the_same_one(home):
    """Each writes its own file into the folder it was given, and all of them are in one folder afterwards."""
    in_python = "import sys; sys.path.insert(0, sys.argv[1]); from coworker import places as p; (p.make_folder() / sys.argv[2]).touch()"
    in_shell = f'. "{SHELL}"; ww_make_folder; : >"$ww_dir/$1"'
    for turn in range(15):
        at = home / str(turn)
        at.mkdir()
        answers, stop = set(), threading.Event()

        def ask():
            while not stop.is_set():
                answers.add(sh('ww_folder; printf %s "$ww_dir"', HOME=str(at)))

        reader = threading.Thread(target=ask)
        reader.start()
        started = [subprocess.Popen([sys.executable, "-c", in_python, str(ROOT / "src"), f"python{n}"] if n % 2
                                    else [SHELLS[n % len(SHELLS)], "-euc", in_shell, "sh", f"shell{n}"],
                                    env={**os.environ, "HOME": str(at)}, stderr=subprocess.PIPE, text=True) for n in range(8)]
        failed = [(p.args, err) for p in started for err in [p.communicate()[1]] if p.returncode or err]
        stop.set()
        reader.join()
        assert not failed
        files = {f"{'python' if n % 2 else 'shell'}{n}": "file" for n in range(8)}
        assert tree(at) == {**MADE, **{f".ww/{name}": kind for name, kind in files.items()}}
        assert {os.path.realpath(a) for a in answers} == {str(at / ".ww")}


def test_mkdir_makes_our_folder_the_right_way_and_any_other_as_it_is(home, tmp_path):
    places.mkdir(tmp_path / "elsewhere/a")
    assert (tmp_path / "elsewhere/a").is_dir() and tree(home) == {}
    places.mkdir(places.folder() / "analytics/live")
    places.mkdir(places.folder() / "analytics/live")
    assert tree(home) == {**MADE, ".ww/analytics": "folder", ".ww/analytics/live": "folder"}


# ── the variables ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("new, old, value, holder", [
    (None, None, "default", ""),
    ("n", None, "n", "WW_NOTIFY"),
    (None, "o", "o", "COWORKER_NOTIFY"),
    ("n", "o", "n", "WW_NOTIFY"),
    ("", "o", "o", "COWORKER_NOTIFY"),  # an empty variable is no value, as in settings.py
    ("", "", "default", ""),
    ("a  b $HOME \"'*`", "o", "a  b $HOME \"'*`", "WW_NOTIFY"),
])
def test_the_new_variable_counts_before_the_old_one(home, monkeypatch, new, old, value, holder):
    for name, given in (("WW_NOTIFY", new), ("COWORKER_NOTIFY", old)):
        if given is not None:
            monkeypatch.setenv(name, given)
    assert (places.env("WW_NOTIFY", "default"), places.env_name("WW_NOTIFY")) == (value, holder)
    assert places.env("WW_NOTIFY") == (value if holder else "")
    assert places.old_variables() == (["COWORKER_NOTIFY"] if old is not None else [])
    for shell in SHELLS:
        assert sh('ww_env WW_NOTIFY default; printf %s "$ww_value"', shell) == value
        assert sh('ww_env WW_NOTIFY; printf %s "$ww_value"', shell) == (value if holder else "")


def test_a_variable_that_is_not_ours_is_read_as_it_is(home, monkeypatch):
    monkeypatch.setenv("MEM0_TELEMETRY", "1")
    assert places.env("MEM0_TELEMETRY") == "1" and places.env("PLAIN_NAME", "none") == "none"
    assert places.both_names({"MEM0_TELEMETRY": "1"}) == {"MEM0_TELEMETRY": "1"}


def test_a_program_we_start_gets_both_names():
    given = {"PATH": "/bin", "WW_A": "new", "COWORKER_A": "old", "COWORKER_B": "old", "WW_C": "new", "WW_D": "",
             "COWORKER_D": "old"}
    assert places.both_names(given) == {"PATH": "/bin", "WW_A": "new", "COWORKER_A": "new", "WW_B": "old",
                                        "COWORKER_B": "old", "WW_C": "new", "COWORKER_C": "new", "WW_D": "old",
                                        "COWORKER_D": "old"}


# ── the folder in a project ─────────────────────────────────────────────────


def _put(folder: Path, *names: str) -> None:
    for name in names:
        (folder / name).mkdir(parents=True, exist_ok=True)
        (folder / name / "coworker.yaml").touch()


def test_both_names_are_tried_in_each_folder_on_the_way_up(home):
    """One walk for each name would find ~/.ww first and skip the project's .coworker."""
    project = home / "code/project"
    (project / "src/deep").mkdir(parents=True)
    _new(home)
    _put(home, ".ww")
    _put(home / "code", ".ww")
    _put(project, ".coworker")

    def found(start, **kw):
        return [str(p.parent.relative_to(home)) for p in places.project_files("coworker.yaml", start, **kw)]

    assert found(project / "src/deep") == ["code/project/.coworker", "code/.ww", ".ww"]
    _put(project, ".ww")
    assert found(project / "src/deep") == ["code/project/.ww", "code/project/.coworker", "code/.ww", ".ww"]
    # settings.py stops at the home folder; feature_gate.py looks in one folder only.
    assert found(project, stop=home) == ["code/project/.ww", "code/project/.coworker", "code/.ww"]
    assert found(project, stop=project.parent) == ["code/project/.ww", "code/project/.coworker"]
    assert list(places.project_files("walter-worker.json", project)) == []


def test_in_the_home_folder_only_the_folder_that_counts_is_searched(home, monkeypatch):
    _put(home, ".ww", ".coworker")  # a .ww without the marker is not ours
    monkeypatch.chdir(home)
    assert list(places.project_files("coworker.yaml")) == [home / ".coworker/coworker.yaml"]
    (home / ".ww/.walter-worker").touch()
    assert list(places.project_files("coworker.yaml")) == [home / ".ww/coworker.yaml"]


# ── a script that has no package ────────────────────────────────────────────


def test_the_module_works_when_it_is_loaded_by_its_path(home):
    code = ("import importlib.util as u, sys; s = u.spec_from_file_location('places', sys.argv[1]); "
            "m = u.module_from_spec(s); s.loader.exec_module(m); print(m.make_folder())")
    done = subprocess.run([sys.executable, "-I", "-c", code, str(MODULE)], capture_output=True, text=True)
    assert (done.stdout.strip(), done.stderr) == (str(home / ".ww"), "")


def test_the_module_is_python_3_9_and_needs_only_the_standard_library():
    found = ast.parse(MODULE.read_text(encoding="utf-8"), feature_version=(3, 9))
    used = {a.name for n in ast.walk(found) if isinstance(n, ast.Import) for a in n.names}
    used |= {"." * n.level + (n.module or "") for n in ast.walk(found) if isinstance(n, ast.ImportFrom)}
    assert {name.split(".")[0] for name in used} <= sys.stdlib_module_names


# ── the guard: nobody else writes the names ─────────────────────────────────

#: Files that keep the old name on purpose, each with its reason (DSGN-L, "The exceptions").
KEEPS_THE_OLD_NAME = {
    "src/coworker/places.py": "the one place for Python",
    "src/coworker/analytics/hooks/places.sh": "the one place for the shell",
    "tests/python/test_places.py": "tests both names, and holds this list",
    "tests/conftest.py": "keeps the developer's own variables, old and new, away from the tests",
    "hooks/hooks.json": "a line of JSON cannot ask; the link ~/.coworker leads to the folder",
    ".opencode/coworker-analytics/session-end.ts": "OpenCode runs it without our Python or shell; the link",
    "setup/opencode-cursor.sh": "runs from `curl | sh` without a checkout; the link",
    "setup/qdrant/coworker-qdrant.service": "a unit file cannot ask; the link",
    "src/coworker/tmux/tmux.conf": "tmux reads it as it is; the link",
    "src/coworker/tmux/restore_on_start.sh": "tmux starts it as it was shipped; the link",
    "src/coworker/tmux_block.py": "writes the block in the user's tmux file; the link",
}

#: Files that still have to change, under the task that does it. Only the lead edits this list: when a task is
#: accepted its files go, and one that names the old name on purpose moves to the list above with its reason.
WAITS_FOR = {
    "IMPL-L": """
        hooks/session-start.sh
        src/coworker/analytics/hooks/common.sh
        src/coworker/analytics/hooks/feature_gate.py
        src/coworker/analytics/hooks/on-correction.py
        src/coworker/analytics/hooks/on-notification.sh
        src/coworker/analytics/hooks/on-pre-tool.sh
        src/coworker/analytics/hooks/on-session-end.sh
        src/coworker/analytics/hooks/on-session-start.sh
        src/coworker/analytics/hooks/pr_mode.py
        src/coworker/analytics/hooks/skill_gate.py
        src/coworker/analytics/hooks/status_line.py
        tests/analytics/test_hooks.py
        tests/analytics/test_notification_hook.py
        tests/hooks/on-pre-tool.bats
        tests/hooks/on-session-end.bats
        tests/hooks/on-session-start.bats
        tests/hooks/on-stop.bats
        tests/hooks/on-user-prompt.bats
        tests/hooks/opencode-record.bats
        tests/hooks/opencode-session-end.bats
        tests/python/test_correction_detector.py
        tests/python/test_facts.py
        tests/python/test_feature_gate.py
        tests/python/test_plugin_packaging.py
        tests/python/test_pr_mode.py
        tests/python/test_session_start_peers.py
        tests/python/test_skill_flow.py
        tests/python/test_state_update.py
        tests/python/test_status_line.py
        tests/python/test_tst_v_non_interference.py
    """,
    "IMPL-M": """
        src/coworker/analytics/auto_import.py
        src/coworker/analytics/draw_status.py
        src/coworker/analytics/import_data.py
        src/coworker/analytics/outcome.py
        src/coworker/analytics/relations.py
        src/coworker/analytics/repair.py
        src/coworker/analytics/status_line.py
        src/coworker/dashboard/app.py
        src/coworker/dashboard/link_specs.py
        src/coworker/dashboard/live.py
        src/coworker/dashboard/queries_evolution.py
        src/coworker/dashboard/queries_memory_roi.py
        src/coworker/dashboard/static/app/pages-memory.js
        src/coworker/tui/pages.py
        tests/analytics/test_e2e_setup.py
        tests/analytics/test_smoke.py
        tests/browser/conftest.py
        tests/browser/test_pages.py
        tests/python/test_dashboard.py
        tests/python/test_dashboard_auth.py
        tests/python/test_dashboard_graphs.py
        tests/python/test_dashboard_v2.py
        tests/python/test_draw_status.py
        tests/python/test_forked_session.py
        tests/python/test_live_answers.py
        tests/python/test_live_teams.py
        tests/python/test_outcome.py
        tests/python/test_session_relations.py
        tests/python/test_session_search.py
        tests/python/test_web_site.py
        tests/tui/test_tui.py
    """,
    "IMPL-N": """
        scripts/migrate_features.py
        scripts/migrate_mem0_to_qdrant_server.py
        scripts/seed_dashboard.py
        src/coworker/adapters/claude.py
        src/coworker/autoworker/engine.py
        src/coworker/autoworker/rules.py
        src/coworker/cli.py
        src/coworker/cli_analytics.py
        src/coworker/cli_config.py
        src/coworker/cli_llm_queue.py
        src/coworker/cli_options.py
        src/coworker/cli_tracker.py
        src/coworker/config.py
        src/coworker/facts.py
        src/coworker/flags.py
        src/coworker/handoff.py
        src/coworker/llm_queue.py
        src/coworker/machine.py
        src/coworker/memory/audit.py
        src/coworker/memory/capture.py
        src/coworker/memory/cli_memory.py
        src/coworker/memory/curator.py
        src/coworker/memory/inject.py
        src/coworker/memory/llm.py
        src/coworker/memory/mcp_server.py
        src/coworker/memory/mem0_client.py
        src/coworker/memory/pending.py
        src/coworker/memory/safety.py
        src/coworker/memory/search_model.py
        src/coworker/memory/storage.py
        src/coworker/memory/train.py
        src/coworker/memory/validate.py
        src/coworker/options.py
        src/coworker/rules.py
        src/coworker/settings.py
        src/coworker/skill_import.py
        src/coworker/switches.py
        src/coworker/templates/global_claude_md.py
        src/coworker/templates/local_claude_md.py
        src/coworker/tmux_sessions.py
        src/coworker/tracker.py
        tests/python/test_adapter_sync_safety.py
        tests/python/test_audit.py
        tests/python/test_capture.py
        tests/python/test_capture_failures.py
        tests/python/test_catalog.py
        tests/python/test_claude_adapter.py
        tests/python/test_cli.py
        tests/python/test_cloud_switch.py
        tests/python/test_config.py
        tests/python/test_curator.py
        tests/python/test_flags.py
        tests/python/test_gemini_adapter.py
        tests/python/test_handoff.py
        tests/python/test_init_command.py
        tests/python/test_inject.py
        tests/python/test_mem0_model_cache.py
        tests/python/test_mem0_qdrant_url.py
        tests/python/test_no_harm.py
        tests/python/test_options.py
        tests/python/test_pending.py
        tests/python/test_search_model.py
        tests/python/test_settings.py
        tests/python/test_setup.py
        tests/python/test_skill_names.py
        tests/python/test_switches.py
        tests/python/test_tmux_block.py
        tests/python/test_tmux_conf.py
        tests/python/test_tmux_restore.py
        tests/python/test_tmux_sessions.py
        tests/python/test_tracker.py
        tests/python/test_tst_n_no_claude_md_writes.py
        tests/python/tmux_server.py
    """,
    "IMPL-O": """
        setup/coworker-installer.sh
        setup/qdrant/README.md
        setup/uninstall.sh
        src/coworker/backup.py
        src/coworker/cli_check.py
        src/coworker/cli_migrate.py
        src/coworker/cli_purge.py
        src/coworker/cli_self_install.py
        src/coworker/installer.py
        src/coworker/migrate.py
        src/coworker/purge.py
        src/coworker/qdrant_steps.py
        src/coworker/service.py
        tests/python/test_cli_check.py
        tests/python/test_installer.py
        tests/python/test_migrate.py
        tests/python/test_new_name.py
        tests/python/test_opencode_cursor_script.py
        tests/python/test_purge.py
        tests/python/test_qdrant_steps.py
        tests/python/test_repo_hygiene.py
        tests/python/test_service.py
        tests/python/test_upgrade_command.py
        tests/setup/test_uninstall.bats
    """,
    "IMPL-P": """
        .github/workflows/ci.yml
        tests/field/drive.py
        tests/field/evidence.py
        tests/field/selftest.py
        tests/field/world.py
        tests/python/conftest.py
    """,
    "IMPL-Q": """
        .claude-plugin/plugin.json
        .gitignore
        CHANGELOG.md
        README.md
        coworker-blueprint.md
        skills/dashboard/SKILL.md
        skills/init/SKILL.md
        skills/knowledge/SKILL.md
        skills/project/SKILL.md
        web/README.md
    """,
}

OLD_NAME = re.compile(r"(?<!\w)\.coworker\b|\bCOWORKER_[A-Z]")
#: The new folder written as a fixed path in code. It is wrong on a machine that has not moved, so code asks places.
FIXED_PATH = re.compile(r"""["'](?:~?/)?\.ww(?![\w-])|HOME\}?"?/\.ww(?![\w-])""")
CODE = ("src/", "hooks/", "setup/", "scripts/", ".opencode/")


def names_them(path: str, text: str) -> bool:
    return bool(OLD_NAME.search(text) or path.startswith(CODE) and FIXED_PATH.search(text))


def test_the_guard_knows_a_name_when_it_sees_one():
    for text in ('Path.home() / ".coworker"', "~/.coworker/bin/ww", r"\.coworker/", '"COWORKER_NOTIFY"', "$COWORKER_UV"):
        assert names_them("README.md", text), text
    for text in ('Path.home() / ".ww"', '"$HOME/.ww/bin"', "${HOME}/.ww", '"$HOME"/.ww', "os.path.expanduser('~/.ww/x')"):
        assert names_them("src/coworker/x.py", text) and not names_them("tests/x.py", text), text
    for text in ("from src.coworker import x", "world.coworker('lead')", "import coworker", "# kept in ~/.ww/bin", "'.ww-card'"):
        assert not names_them("src/coworker/x.py", text), text


def test_only_the_files_on_the_list_name_the_folder_or_an_old_variable():
    """docs/ is left out: its specifications describe the old names, and its history keeps them."""
    waiting = [path for listed in WAITS_FOR.values() for path in listed.split()]
    listed = [*KEEPS_THE_OLD_NAME, *waiting]
    assert len(listed) == len(set(listed)), "a file is on the list twice"
    files = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", ".", ":!docs"],
                           cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
    found = {f for f in files if (ROOT / f).is_file()
             and names_them(f, (ROOT / f).read_text(encoding="utf-8", errors="ignore"))}
    more, less = sorted(found - set(listed)), sorted(set(listed) - found)
    assert not more, f"use coworker/places.py or analytics/hooks/places.sh instead of a fixed name: {more}"
    assert not less, f"these no longer name it, take them off the list: {less}"
