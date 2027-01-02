"""The rule for Codex: its conditions, the question of `ww setup`, and how it goes again (walter-worker-swarm PRD-BC; TST-CZ to TST-DB)."""
from __future__ import annotations

import json
import os
import shutil
import tempfile

import pytest

from ww import ask_places, cli_check, codex_rule, installer, places, seats, setup_steps

FACTS = ("Anything the session can read can be sent to these models: it can copy a file into your project or into the temporary folder and have it sent.",
         "The text goes to the companies behind your seats: opus, fable, astra, glm.",
         "Nothing limits how many calls they make.",
         "whichever folder it starts in, and for runs without a person.",
         "Never start Codex in your home folder, or from a shell whose PATH names a folder of a project, such as an active venv",
         "`ww setup --remove` takes this back.")


def no_rule(world, said, *why):
    assert not world.rule.exists() and not (world.home / ".ww/codex-rule.json").exists()
    for words in why:
        assert words in said.out, said


def refused(world, *why, cwd=None, seat="opus"):
    world.forget()
    said = world.from_codex(seat, "--input", "q.md", cwd=cwd)
    assert said.code == 2 and not world.record(asked=None), said
    for words in why:
        assert words in said.err, said


# ── TST-CZ: the conditions ──────────────────────────────────────────────────


NETWORK = '[sandbox_workspace_write]\nnetwork_access = true\n'


def from_a_checkout(w):
    w.patch.setattr(ask_places, "CODE", str(w.top / "checkout/src/ww/ask_places.py"))


def move(w, path, to):
    """Put it there, with a link in its old place."""
    to.parent.mkdir(parents=True, exist_ok=True)
    path.rename(to)
    path.symlink_to(to)


def linked(w, path, to):
    """A folder of the user's that is kept in the project, with a link to it."""
    to.mkdir()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(to)


def tree_of_the_project(w):
    git = w.project / ".git/worktrees/tree"
    git.mkdir(parents=True)
    tree = w.top / "tree"
    tree.mkdir()
    (tree / ".git").write_text(f"gitdir: {git}\n")
    (git / "gitdir").write_text(f"{tree}/.git\n")
    return tree


def link_through_the_project(w):
    """The folder stands outside, and the way to it leads over a link in the project that a session can change."""
    (w.home / ".codex").rename(w.top / "codex-home")
    (w.project / "way").symlink_to(w.top / "codex-home")
    (w.home / ".codex").symlink_to(w.project / "way")


CONDITIONS = {
    "checkout": (from_a_checkout, "a checkout"),
    "settings in a project": (lambda w: move(w, w.settings_file, w.project / "ww.json"), "walter-worker.json"),
    "settings in a worktree": (lambda w: move(w, w.settings_file, tree_of_the_project(w) / "ww.json"), "walter-worker.json"),
    "settings in the temporary folder": (lambda w: move(w, w.settings_file, w.tmp / "ww.json"), "walter-worker.json"),
    "catalog in a project": (lambda w: move(w, w.home / ".ww/project.yaml", w.project / "project.yaml"), "project.yaml"),
    "our folder in a project": (lambda w: w.catalog(w.project, w.home / ".ww"), ".ww"),
    "Codex's folder in a project": (lambda w: move(w, w.home / ".codex", w.project / "codex"), ".codex"),
    "Codex's folder in a worktree": (lambda w: move(w, w.home / ".codex", tree_of_the_project(w) / "codex"), ".codex"),
    "Codex's folder in the temporary folder": (lambda w: move(w, w.home / ".codex", w.tmp / "codex"), ".codex"),
    "Codex's folder over a link in a project": (link_through_the_project, ".codex"),
    "the program over a link in a project": (lambda w: move(w, w.home / ".ww/bin/ww", w.project / "ww"), "bin/ww"),
    "the launcher over a link in a project": (lambda w: move(w, w.home / ".ww/bin/ww-codex", w.project / "ww-codex"), "bin/ww-codex"),
    "a launcher that is not the installer's": (lambda w: (w.home / ".ww/bin/ww-codex").write_text("#!/bin/sh\nexec /usr/bin/python3 \"$@\"\n"),
                                                "ww-codex"),
    "no launcher": (lambda w: (w.home / ".ww/bin/ww-codex").unlink(), "ww-codex"),
    "zsh's first start file in a project": (lambda w: (w.home / ".zshenv").symlink_to(w.project / "zshenv"), ".zshenv"),
    "zsh's start file in a project": (lambda w: (w.home / ".zshrc").symlink_to(w.project / "zshrc"), ".zshrc"),
    "zsh's login file in a project": (lambda w: linked(w, w.home / ".zprofile", w.project / "zprofile"), ".zprofile"),
    "bash's start file in a project": (lambda w: (w.home / ".bashrc").symlink_to(w.project / "bashrc"), ".bashrc"),
    "bash's login file in a project": (lambda w: (w.home / ".bash_profile").symlink_to(w.project / "bash_profile"), ".bash_profile"),
    "the shell's profile in a project": (lambda w: (w.home / ".profile").symlink_to(w.project / "profile"), ".profile"),
    "the records in a project": (lambda w: linked(w, w.home / ".ww/analytics", w.project / "analytics"), "analytics"),
    "Claude Code's folder in a project": (lambda w: linked(w, w.home / ".claude", w.project / "claude"), ".claude"),
    "OpenCode's login in a project": (lambda w: linked(w, w.home / ".local/share/opencode", w.project / "opencode"), "auth.json"),
    "Codex's login in a project": (lambda w: (w.home / ".codex/auth.json").symlink_to(w.project / "auth.json"), "auth.json"),
    "Codex's sandbox with the network": (lambda w: (w.home / ".codex/config.toml").write_text(NETWORK), "network_access"),
    "a profile of Codex whose sandbox has the network": (
        lambda w: (w.home / ".codex/config.toml").write_text('model = "x"\n[profiles.mine.sandbox_workspace_write]\nnetwork_access = true\n'),
        "network_access"),
    "a set of permissions of Codex with the network": (
        lambda w: (w.home / ".codex/config.toml").write_text('default_permissions = "mine"\n[permissions.mine.network]\nenabled = true\n'),
        "permissions.mine.network"),
    "a file of a profile of Codex with the network": (lambda w: (w.home / ".codex/mine.config.toml").write_text(NETWORK), "network_access"),
    "Codex without its sandbox": (lambda w: (w.home / ".codex/config.toml").write_text('sandbox_mode = "danger-full-access"\n'),
                                  "danger-full-access"),
    "a profile of Codex without its sandbox": (
        lambda w: (w.home / ".codex/config.toml").write_text('[profiles.mine]\ndefault_permissions = ":danger-full-access"\n'),
        "danger-full-access"),
    "a file of a profile of Codex in a project": (
        lambda w: (w.home / ".codex/mine.config.toml").symlink_to(w.project / "mine.config.toml"), "the settings of Codex"),
    "Codex's settings in a project": (lambda w: (w.home / ".codex/config.toml").symlink_to(w.project / "config.toml"), "the settings of Codex"),
    "Codex's settings that cannot be read": (lambda w: (w.home / ".codex/config.toml").write_text("[broken"), "config.toml"),
}


@pytest.mark.parametrize("name", CONDITIONS)
def test_a_condition_that_is_not_met(world, name):
    change, why = CONDITIONS[name]
    world.for_a_rule()
    change(world)
    said = world.setup(answers="y\ny\n")
    no_rule(world, said, why)
    assert "Allow it?" not in said.out


@pytest.mark.parametrize("name", CONDITIONS)
def test_the_same_stops_a_call_that_was_allowed(ruled, name):
    change, why = CONDITIONS[name]
    change(ruled)
    refused(ruled, why)


@pytest.mark.parametrize("name, to", [
    ("WW_CONFIG", "other.json"), (places._old_name("WW_CONFIG"), "other.json"), ("HOME", "other-home"), ("CODEX_HOME", "other-codex"),
    ("TMPDIR", "home"), ("TMPDIR", "elsewhere"), ("TMPDIR", "shop")])
def test_a_variable_brings_in_no_other_place(ruled, name, to):
    (ruled.top / to).mkdir(exist_ok=True) if "json" not in to else (ruled.top / to).write_text("{}")
    ruled.patch.setenv(name, str(ruled.top / to))
    ruled.patch.setattr(tempfile, "tempdir", None)
    refused(ruled)


@pytest.mark.parametrize("name", ["CLAUDE_CONFIG_DIR", "XDG_DATA_HOME", "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS", "SHELL"])
def test_a_variable_that_leads_a_tool_into_a_project(world, name):
    world.for_a_rule()
    world.patch.setenv(name, str(world.project / "own"))
    said = world.setup(answers="y\n")
    no_rule(world, said, str(world.project / "own"))
    assert "Allow it?" not in said.out


@pytest.mark.parametrize("name, value, good", [
    ("LD_LIBRARY_PATH", "/opt/x:", False), ("LD_LIBRARY_PATH", ":/opt/x", False), ("LD_LIBRARY_PATH", "/opt/x;lib", False),
    ("LD_LIBRARY_PATH", "/opt/x:{project}/lib", False), ("LD_LIBRARY_PATH", "{tmp}", False), ("LD_LIBRARY_PATH", "/opt/x:/opt/y", True),
    ("LD_LIBRARY_PATH", "", True), ("LD_PRELOAD", "libm.so.6 {project}/a.so", False), ("LD_PRELOAD", "/opt/a.so:/opt/b.so", True),
    ("LD_AUDIT", "{project}/a.so", False), ("ZDOTDIR", "{project}", False), ("ZDOTDIR", "$HOME/zsh", True), ("BASH_ENV", "bashenv", False),
    ("BASH_ENV", "~/.bashenv", True), ("GCONV_PATH", "{project}", False), ("LOCPATH", "{project}", False)])
def test_a_variable_that_the_system_reads_before_the_program(world, name, value, good):
    """Nothing can be done against it during a call, so setup says no while it is set."""
    world.for_a_rule()
    world.patch.setattr(codex_rule, "LOADER", (name,))  # what the machine of the test has set is another matter
    world.patch.setenv(name, value.format(project=world.project, tmp=world.tmp))
    said = world.setup(answers="y\n")
    if good:
        assert world.rule.is_file(), said
    else:
        no_rule(world, said, name)
        assert "Allow it?" not in said.out


def test_a_home_folder_whose_name_is_not_utf_8(world):
    home = world.top / os.fsdecode(b"home-\xff")
    world.home.rename(home)
    world.home = home
    world.patch.setenv("HOME", str(home))
    world.patch.setattr("ww.config.PROJECT_CATALOG_PATH", home / ".ww/project.yaml")
    world.for_a_rule()
    no_rule(world, world.setup(answers="y\n"), "UTF-8")


def test_a_temporary_folder_that_a_session_swaps_for_a_link(ruled, tmp_path):
    """The path is the same, and it leads somewhere else by now."""
    ruled.tmp.rename(ruled.top / "was-tmp")
    ruled.tmp.symlink_to(ruled.home / "docs")
    (ruled.home / "docs").mkdir()
    refused(ruled, "temporary files")


@pytest.mark.parametrize("folder", ["home", ".", "home/.cache/x", "shop/tmp"])
def test_a_temporary_folder_that_is_too_wide(world, folder):
    world.for_a_rule()
    (world.top / folder).mkdir(parents=True, exist_ok=True)
    world.patch.setenv("TMPDIR", str(world.top / folder))
    world.patch.setattr(tempfile, "tempdir", None)
    said = world.setup(answers="y\n")
    no_rule(world, said, "temporary files")
    assert "Allow it?" not in said.out


def test_a_folder_that_only_names_a_checkout_is_no_worktree(ruled):
    false = ruled.top / "false"
    false.mkdir()
    (ruled.project / ".git/worktrees/false").mkdir(parents=True)
    (false / ".git").write_text(f"gitdir: {ruled.project}/.git/worktrees/false\n")
    (false / "q.md").write_text("x")
    (ruled.bin / "git").write_text(f"#!/bin/sh\ntouch {ruled.top}/git-was-started\n")
    (ruled.bin / "git").chmod(0o755)
    refused(ruled, "no project of the catalog", cwd=false)
    assert not (ruled.top / "git-was-started").exists()


def test_without_the_record_the_form_refuses(ruled):
    (ruled.home / ".ww/codex-rule.json").unlink()
    refused(ruled, "ww setup")
    (ruled.home / ".ww/codex-rule.json").write_text("[]")
    refused(ruled, "ww setup")


def test_every_link_on_the_way_counts(world):
    (world.top / "real/sub").mkdir(parents=True)
    (world.top / "real/sub/program").touch()
    (world.project / "way").symlink_to(world.top / "real")
    (world.top / "start").symlink_to(world.project / "way")
    assert ask_places.session_can_write(world.top / "start/sub/program", world.home.parent) == world.project
    assert ask_places.session_can_write(world.top / "real/sub/program", world.home.parent) is None


# ── TST-DA: the question ────────────────────────────────────────────────────


def expected(program) -> str:
    return (f'prefix_rule(\n    pattern = ["{program}", "ask", "--from-codex"],\n    decision = "allow",\n'
            '    justification = "walter-worker: ask other models",\n)\n')


@pytest.mark.parametrize("folder", places.FOLDERS)
def test_yes_writes_the_rule(world, folder):
    world.for_a_rule()
    if folder != places.FOLDER:
        (world.home / ".ww").rename(world.home / folder)
        (world.home / folder / ".walter-worker").unlink()
        world.patch.setattr(ask_places, "CODE", str(world.home / folder / "tools/build/lib/ww/ask_places.py"))
        world.patch.setattr("ww.config.PROJECT_CATALOG_PATH", world.home / folder / "project.yaml")
        world.settings_file = world.home / folder / "walter-worker.json"
        world.launcher()
    world.settings({"ask": {"off": ["deepseek"]}})
    said = world.setup(answers="y\n")
    assert said.code == 0, said
    program = world.home / folder / "bin/ww-codex"
    before, question = said.out.split("Let Codex sessions ask other models without a question?")
    for words in (str(world.rule), *expected(program).splitlines(), *(str(world.bin / tool) for tool in ("claude", "codex", "opencode"))):
        assert words in before
    one_line = " ".join(question.split())
    for fact in FACTS:
        assert fact in one_line
    assert "deepseek" not in question and "Allow it? [y/N]" in question
    assert "Codex" in one_line.split("Allow it?")[1] and "keeps" in one_line.split("Allow it?")[1]
    lines = world.rule.read_text().splitlines(True)
    assert "".join(line for line in lines if not line.startswith("#")).strip() + "\n" == expected(program)
    again = world.setup(answers="")
    assert "in place" in again.out and "Allow it?" not in again.out
    said = world.from_codex("opus", "--check")
    assert said.code == 0, said


@pytest.mark.parametrize("args, answers", [((), "n\n"), ((), "\n"), (("--yes",), "y\n"), (("--dry-run",), "y\n"), ((), None)])
def test_everything_else_writes_nothing(world, args, answers):
    world.for_a_rule()
    said = world.setup(*args, answers=answers)
    no_rule(world, said, str(world.rule))
    assert said.code == 0


@pytest.mark.parametrize("change, why", [
    (lambda w: w.plan("codex", plugin=False), "plugin is not on in Codex"),
    (lambda w: w.plans["codex"].pop("plugin") is None or w.plan("codex"), "plugin is not on in Codex"),
])
def test_when_no_rule_is_needed(world, change, why):
    world.for_a_rule()
    change(world)
    said = world.setup(answers="y\n")
    no_rule(world, said, why)
    assert "Allow it?" not in said.out


@pytest.mark.parametrize("plan, why", [
    ({"refuses_rules": True}, "failed to parse policy"), ({"allows": " purge"}, "purge"), ({"allows": "bin/ww-codex ask opus"}, "ask opus"),
    ({"allows": "ww ask --from-codex"}, "ww ask --from-codex")])
def test_a_codex_that_reads_the_rule_otherwise(world, plan, why):
    world.for_a_rule()
    world.plan("codex", **plan)
    said = world.setup(answers="y\n")
    assert said.code == 1
    no_rule(world, said, why)


def test_a_file_that_was_changed_is_shown_and_asked_about(ruled):
    ruled.rule.write_text("# mine\n")
    said = ruled.setup(answers="\n")
    assert "# mine" in said.out and ruled.rule.read_text() == "# mine\n"
    said = ruled.setup(answers="y\ny\n")
    assert said.code == 0 and "prefix_rule" in ruled.rule.read_text()


def test_another_version_of_codex_proves_the_rule_again(ruled):
    ruled.plan("codex", version="0.181.0")
    said = ruled.setup(answers="y\n")
    assert said.code == 0 and "Allow it?" not in said.out
    assert json.loads((ruled.home / ".ww/codex-rule.json").read_text())["codex_version"] == "0.181.0"
    ruled.plan("codex", version="0.182.0", refuses_rules=True)
    assert ruled.setup("--yes").code == 1
    assert "0.182.0" in ruled.setup(answers="n\n").out


def test_other_variables_need_another_yes(ruled):
    """They decide what a call works with, so they are named, and no value is shown: it can hold a password."""
    ruled.patch.setenv("TERM", "another")
    assert "in place" in ruled.setup().out, "that one is no matter"
    ruled.patch.setenv("HTTPS_PROXY", "http://me:secret@proxy.example:1")
    said = ruled.setup(answers="\n")
    assert "differ from what you agreed to in: HTTPS_PROXY." in said.out and "Allow it?" in said.out and "secret" not in said.out, said
    assert ruled.rule.is_file() and "HTTPS_PROXY" not in codex_rule.record().variables
    assert ruled.setup(answers="y\n").code == 0 and codex_rule.record().variables["HTTPS_PROXY"]
    assert "in place" in ruled.setup().out


def test_without_codex_there_is_no_step(world):
    world.for_a_rule()
    (world.bin / "codex").unlink()
    assert setup_steps.codex_rule_step(world.home) is None


def test_setup_has_the_step():
    assert "codex_rule_step" in setup_steps.setup_steps.__code__.co_names


# ── TST-DB: taking it out ───────────────────────────────────────────────────


@pytest.fixture
def beside(ruled):
    file = ruled.rule.with_name("default.rules")
    file.write_text('prefix_rule(pattern=["ls"], decision="allow")\n')
    return file


@pytest.mark.parametrize("elsewhere", [False, True])
def test_remove(ruled, beside, elsewhere):
    before = beside.read_bytes()
    if elsewhere:
        ruled.patch.setenv("CODEX_HOME", str(ruled.top / "other-codex"))
    said = ruled.setup("--remove", answers="y\n")
    assert said.code == 0 and str(ruled.rule) in said.out
    assert not ruled.rule.exists() and beside.read_bytes() == before
    assert [p.name for p in ruled.rule.parent.iterdir()] == ["default.rules"]
    assert not (ruled.home / ".ww/codex-rule.json").exists()


def test_remove_finds_a_rule_whose_record_is_gone(ruled):
    (ruled.home / ".ww/codex-rule.json").unlink()
    assert ruled.setup("--remove", answers="y\n").code == 0 and not ruled.rule.exists()


def test_remove_asks_about_a_changed_file(ruled):
    ruled.rule.write_text("# mine\n")
    for args, answers in ((("--yes",), None), ((), "y\nn\n")):
        said = ruled.setup("--remove", *args, answers=answers)
        assert "# mine" in said.out and ruled.rule.exists()
    assert ruled.setup("--remove", answers="y\ny\n").code == 0
    assert not ruled.rule.exists()


def test_remove_works_beside_a_broken_tmux_configuration(ruled):
    from ww import tmux_block

    def broken(home):
        raise tmux_block.BlockError("broken")

    ruled.patch.setattr(tmux_block, "block_there", broken)
    ruled.setup("--remove", answers="y\n")
    assert not ruled.rule.exists()


def test_purge_and_an_editable_install_refuse(ruled, monkeypatch):
    from ww import purge

    assert purge.blockers(ruled.home)[0] == "ww setup --remove"
    monkeypatch.setattr(installer, "run", lambda *a, **k: pytest.fail("it was built"))
    said = ruled.ww("self-install", "--editable", str(ruled.project))
    assert said.code == 1 and "ww setup --remove" in said.err
    ruled.setup("--remove", answers="y\n")
    assert "ww setup --remove" not in purge.blockers(ruled.home)


STATES = {
    "condition": (lambda w: move(w, w.settings_file, w.project / "ww.json"), "walter-worker.json"),
    "plugin": (lambda w: w.plan("codex", plugin=False), "plugin"),
}


def test_check(world):
    assert cli_check.check_codex_rule(world.home) is None
    world.for_a_rule()
    world.setup(answers="y\n")
    assert cli_check.check_codex_rule(world.home)[0]
    world.patch.setenv("PATH", "/usr/bin:/bin")  # as in a timer
    assert cli_check.check_codex_rule(world.home)[0]
    world.plan("codex", version="0.181.0")
    ok, said = cli_check.check_codex_rule(world.home)
    assert not ok and "0.180.0" in said and "0.181.0" in said


@pytest.mark.parametrize("state", STATES)
def test_check_and_setup_see_a_rule_that_should_not_stand(ruled, state):
    change, why = STATES[state]
    change(ruled)
    ok, said = cli_check.check_codex_rule(ruled.home)
    assert not ok and why in said
    said = ruled.setup(answers="\n")
    assert why in said.out and str(ruled.rule) in said.out and ruled.rule.exists()
    text = ruled.rule.read_text()
    ruled.rule.write_text("# mine\n")
    said = ruled.setup("--yes")
    assert "# mine" in said.out and ruled.rule.exists()
    ruled.rule.write_text(text)
    assert ruled.setup("--yes").code == 0 and not ruled.rule.exists()


def test_check_when_codex_is_gone(ruled):
    shutil.rmtree(ruled.bin)
    assert not cli_check.check_codex_rule(ruled.home)[0]


# ── the seats that the yes was for ──────────────────────────────────────────


def agreed_with_deepseek_off(world):
    world.for_a_rule()
    world.settings({"ask": {"off": ["deepseek"]}})
    assert world.setup(answers="y\n").code == 0
    (world.project / "q.md").write_text("x")
    world.forget()


def test_the_record_keeps_the_seats_that_the_question_named(world):
    agreed_with_deepseek_off(world)
    assert codex_rule.record().seats == {name: codex_rule.target(seat) for name, seat in seats.configured().items() if name != "deepseek"}


@pytest.mark.parametrize("change, name, shown", [
    (lambda w: w.settings({"ask": {"off": ["deepseek"], "seats": {"mine": "claude:claude-opus-5-6@high"}}}), "mine",
     ("not agreed to", "claude:anthropic/claude-opus-5-6@high")),
    (lambda w: w.settings({"ask": {"off": ["deepseek"], "seats": {"opus": "claude:claude-fable-5-2@high"}}}), "opus",
     ("claude:anthropic/claude-opus-5-6@high", "claude:anthropic/claude-fable-5-2@high")),
    (lambda w: w.settings({}), "deepseek", ("not agreed to", "opencode:deepseek/deepseek-v4-pro@high"))],
    ids=["a seat added", "a seat led elsewhere", "a provider switched on"])
def test_a_seat_that_the_yes_was_not_for_is_refused(world, change, name, shown):
    """What the dashboard lets a browser of this machine change, and so perhaps a session: the seats and ask.off."""
    agreed_with_deepseek_off(world)
    change(world)
    refused(world, name, "ww setup", seat=name)
    ok, said = cli_check.check_codex_rule(world.home)
    assert not ok and name in said
    assert world.from_codex("fable", "--input", "q.md").code == 0, "the others stay as they were"
    said = world.setup(answers="y\n")
    assert "Allow it?" in said.out, "setup asks again"
    line = next(line for line in said.out.splitlines() if f"{name}:" in line)
    assert all(words in line for words in shown), "setup shows the old and the new target"
    assert codex_rule.record().seats[name] == codex_rule.target(seats.configured()[name])


def test_a_record_from_before_the_seats_refuses_each_one(ruled):
    file = ruled.home / ".ww/codex-rule.json"
    held = json.loads(file.read_text())
    del held["seats"]
    file.write_text(json.dumps(held))
    refused(ruled, "opus", "ww setup")
    assert "Allow it?" in ruled.setup(answers="\n").out


def test_a_record_whose_seats_are_not_an_object_counts_as_none(ruled):
    file = ruled.home / ".ww/codex-rule.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "seats": ["opus"]}))
    refused(ruled, "needs your yes")


def test_the_question_says_that_the_sandbox_is_without_the_network(world):
    world.for_a_rule()
    (world.home / ".codex/config.toml").write_text('[sandbox_workspace_write]\nnetwork_access = false\n')
    said = world.setup(answers="y\n")
    assert said.code == 0 and world.rule.is_file(), said
    assert "network_access" in " ".join(said.out.split())


def test_a_seat_that_was_agreed_to_is_answered_after_it_was_off_for_a_while(ruled):
    """The yes was for it, so switching it off and on again widens nothing (PRD-BC)."""
    ruled.settings({"ask": {"off": ["deepseek"]}})
    ruled.settings({})
    assert ruled.from_codex("deepseek", "--input", "q.md").code == 0


def test_the_call_asks_the_seats_that_allow_compared(ruled, monkeypatch):
    """The dashboard can change a seat between the look at the record and the call; the call keeps to what was looked at."""
    real, reads = seats.configured, []

    def flipping():
        reads.append(1)
        found = real()
        return found if len(reads) == 1 else {**found, "opus": seats.read("claude:claude-fable-5-2@high", "opus")}

    monkeypatch.setattr(seats, "configured", flipping)
    said = ruled.from_codex("opus", "--input", "q.md")
    assert said.code == 0, said
    asked = json.dumps([start["args"] for start in ruled.record("claude")])
    assert "claude-opus-5-6" in asked and "claude-fable-5-2" not in asked, asked
