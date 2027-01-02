"""Where tracker items go (DSGN-E, TST-J), with a fake gh on PATH and a temporary HOME."""
import json
import os
import subprocess
from types import SimpleNamespace

import pytest
import yaml
from click.testing import CliRunner

from ww import handoff, machine, places, tracker

FAKE_GH = """#!/bin/sh
echo "$*" >> "$FAKE_GH_LOG"
[ -n "$FAKE_GH_FAIL" ] && { echo "gh must not be called" >&2; exit 1; }
case "$1 $2" in
  "auth token") [ "$FAKE_GH_AUTH" = ok ] && { echo not-a-real-token; exit 0; }
                echo "You are not logged into any GitHub hosts." >&2; exit 1 ;;
  "repo view")
    case "$*" in *nameWithOwner*) echo me/code; exit 0 ;; esac
    [ "$FAKE_GH_VIS" = fail ] && { echo "could not resolve host" >&2; exit 1; }
    echo "{\\"visibility\\": \\"$FAKE_GH_VIS\\"}"; exit 0 ;;
esac
echo "unexpected: $*" >&2; exit 1
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A temporary HOME with a fake gh first on PATH. `home.calls()` lists the gh calls made."""
    monkeypatch.setenv("HOME", str(tmp_path))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(FAKE_GH)
    (bin_dir / "gh").chmod(0o755)
    log = tmp_path / "gh-calls"
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_GH_LOG", str(log))
    monkeypatch.setenv("FAKE_GH_AUTH", "ok")
    monkeypatch.setenv("FAKE_GH_VIS", "PRIVATE")
    monkeypatch.delenv("FAKE_GH_FAIL", raising=False)
    root = tmp_path / "app"
    root.mkdir()

    def option(repo):
        places.make_folder()
        (tmp_path / ".ww" / "coworker.yaml").write_text(yaml.safe_dump({"options": {"tracker_repo": repo}}))

    def calls():
        return log.read_text().splitlines() if log.exists() else []

    return SimpleNamespace(path=tmp_path, root=root, option=option, calls=calls)


def resolved(home):
    t = tracker.resolve(str(home.root))
    return t.kind, t.repo, t.source


# ── the order of DSGN-E ─────────────────────────────────────────────────────


def test_empty_option_is_the_local_folder_with_no_gh_call(home):
    t = tracker.resolve(str(home.root))
    assert (t.kind, t.repo, t.source, t.message) == ("local", "", "default", "")
    assert t.path == str(home.path / ".ww" / "tracker")
    assert home.calls() == []


def test_private_repo_and_logged_in_is_github(home):
    home.option("me/tracker")
    t = tracker.resolve(str(home.root))
    assert (t.kind, t.repo, t.source, t.message) == ("github", "me/tracker", "option", "")


@pytest.mark.parametrize("seen,said", [("PUBLIC", "is public"), ("INTERNAL", "is internal"),
                                       ("fail", "could not be read")])
def test_a_repo_that_is_not_private_is_refused_and_the_user_told(home, monkeypatch, seen, said):
    home.option("me/tracker")
    monkeypatch.setenv("FAKE_GH_VIS", seen)
    t = tracker.resolve(str(home.root))
    assert (t.kind, t.repo, t.source) == ("local", "", "option")
    assert said in t.message and "Only a private repository is used" in t.message
    assert "/plugin configure walter-worker@walter-worker" in t.message


def test_logged_out_is_local_for_the_session_and_the_user_told(home, monkeypatch):
    home.option("me/tracker")
    monkeypatch.setenv("FAKE_GH_AUTH", "none")
    t = tracker.resolve(str(home.root))
    assert (t.kind, t.source) == ("local", "option")
    assert "gh is not logged in" in t.message and "for this session" in t.message
    assert not any(c.startswith("repo view") for c in home.calls()), "visibility needs no asking when logged out"


def test_an_option_that_is_not_owner_repo_is_refused(home):
    home.option("just-a-name")
    t = tracker.resolve(str(home.root))
    assert t.kind == "local" and "not owner/repo" in t.message and home.calls() == []


@pytest.mark.parametrize("line,want", [
    ("tracker: github:me/proj", ("github", "me/proj", "project")),
    ("tracker: github", ("github", "me/code", "project")),
    ("tracker: jira", ("jira", "", "project")),
    ("tracker: local", ("local", "", "project")),
])
def test_tst_j_the_project_line_wins_over_the_option(home, line, want):
    home.option("me/tracker")
    (home.root / "CLAUDE.local.md").write_text(f"# notes\n{line}\n")
    assert resolved(home) == want


def test_a_project_line_that_names_nothing_known_stays_local_with_a_message(home):
    (home.root / "CLAUDE.local.md").write_text("tracker: trello\n")
    t = tracker.resolve(str(home.root))
    assert (t.kind, t.source) == ("local", "project") and "trello" in t.message


@pytest.mark.parametrize("text, want", [
    (b"tracker: github:me/x  # mine\n", ("github", "me/x")),
    (b"\xef\xbb\xbftracker: jira\n", ("jira", "")),
    (b"# Caf\xe9\ntracker: jira\n", ("jira", "")),
])
def test_a_line_is_found_beside_a_comment_and_odd_bytes(home, text, want):
    (home.root / "CLAUDE.local.md").write_bytes(text)
    assert resolved(home) == (*want, "project")


@pytest.mark.parametrize("off", ["<!--\ntracker: jira\n-->", "<!-- tracker: jira -->", "```yaml\ntracker: jira\n```", "  ~~~\ntracker: jira\n  ~~~"])
def test_a_line_in_a_comment_or_a_code_block_does_not_count(home, off):
    (home.root / "CLAUDE.local.md").write_text(f"# Notes\n{off}\n")
    assert resolved(home) == ("local", "", "default")
    (home.root / "CLAUDE.local.md").write_text(f"<!-- FEATURE:x START -->\n{off}\ntracker: github:me/x\n<!-- FEATURE:x END -->\n")
    assert resolved(home) == ("github", "me/x", "project")


def test_an_empty_line_names_nothing_and_takes_no_word_from_below(home):
    (home.root / "CLAUDE.local.md").write_text("tracker:\n\nNotes\n")
    assert resolved(home) == ("local", "", "default")


def test_the_global_claude_md_line_comes_after_the_project_and_before_the_option(home):
    home.option("me/tracker")
    (home.path / ".claude").mkdir()
    (home.path / ".claude" / "CLAUDE.md").write_text("tracker: github:me/global\n")
    assert resolved(home) == ("github", "me/global", "global-claude-md")
    (home.root / "CLAUDE.local.md").write_text("tracker: local\n")
    assert resolved(home) == ("local", "", "project")


# ── the visibility cache ────────────────────────────────────────────────────


def test_a_private_result_is_kept_for_a_day(home):
    assert tracker.visibility("me/t", now=1000) == "PRIVATE"
    assert tracker.visibility("me/t", now=1000 + 23 * 3600) == "PRIVATE"
    assert len(home.calls()) == 1
    assert tracker.visibility("me/t", now=1000 + 24 * 3600 + 1) == "PRIVATE"
    assert len(home.calls()) == 2, "a day later it is asked again"


def test_a_public_or_unreadable_result_is_asked_again(home, monkeypatch):
    monkeypatch.setenv("FAKE_GH_VIS", "PUBLIC")
    assert tracker.visibility("me/t", now=1000) == "PUBLIC"
    monkeypatch.setenv("FAKE_GH_VIS", "fail")
    assert tracker.visibility("me/t", now=1001) == ""
    monkeypatch.setenv("FAKE_GH_VIS", "PRIVATE")
    assert tracker.visibility("me/t", now=1002) == "PRIVATE", "made private, it is used at once"
    assert len(home.calls()) == 3


def test_a_repo_made_public_is_kept_private_no_longer_than_a_day(home, monkeypatch):
    tracker.visibility("me/t", now=1000)
    monkeypatch.setenv("FAKE_GH_VIS", "PUBLIC")
    assert tracker.visibility("me/t", now=2000) == "PRIVATE"
    assert tracker.visibility("me/t", now=1000 + 24 * 3600) == "PUBLIC"


# ── the machine name and its label ──────────────────────────────────────────


def test_machine_yaml_is_made_on_first_use_and_never_changes_by_itself(home, monkeypatch):
    monkeypatch.setattr(machine.platform, "system", lambda: "Linux")
    monkeypatch.setattr(machine.socket, "gethostname", lambda: "Box One")
    first = machine.machine()
    stored = yaml.safe_load((home.path / ".ww" / "machine.yaml").read_text())
    assert stored == first and first["name"] == "Box One" and len(first["id"]) == 32
    int(first["id"], 16)
    monkeypatch.setattr(machine.socket, "gethostname", lambda: "renamed-by-the-network")
    assert machine.machine() == first
    assert machine.host_label() == "host:box-one"


def test_the_user_may_rename_the_machine(home):
    places.make_folder()
    (home.path / ".ww" / "machine.yaml").write_text("name: Work Mac\nid: abc\n")
    assert machine.machine() == {"name": "Work Mac", "id": "abc"}
    assert machine.host_label() == "host:work-mac"


def test_a_missing_id_is_added_and_the_name_kept(home):
    places.make_folder()
    (home.path / ".ww" / "machine.yaml").write_text("name: kept\n")
    m = machine.machine()
    assert m["name"] == "kept" and m["id"] and machine.machine() == m


def test_macos_takes_the_local_host_name(home, monkeypatch):
    (home.path / "bin" / "scutil").write_text("#!/bin/sh\necho Walters-MacBook-Pro\n")
    (home.path / "bin" / "scutil").chmod(0o755)
    monkeypatch.setattr(machine.platform, "system", lambda: "Darwin")
    assert machine.machine()["name"] == "Walters-MacBook-Pro"


def test_the_label_is_lowercased_dashed_and_at_most_50_characters():
    assert machine.host_label("My  Mac Mini") == "host:my-mac-mini"
    long = machine.host_label("x" * 80)
    assert len(long) == 50 and long.startswith("host:x")


# ── GitHub: the host label on create and in queries ─────────────────────────


@pytest.fixture
def github(home, monkeypatch):
    """A tracker on GitHub through a recording gh."""
    places.make_folder()
    (home.path / ".ww" / "machine.yaml").write_text("name: here\nid: 1\n")
    (home.root / "CLAUDE.local.md").write_text("tracker: github:me/tracker\n")
    g = SimpleNamespace(issues=[], made=[])

    def gh(*args, timeout=20, stdin=None, cwd=None):
        g.made.append(args)
        if args[:2] == ("issue", "list"):
            return json.dumps(g.issues)
        if args[:2] == ("issue", "create"):
            return "https://github.com/me/tracker/issues/12\n"
        return ""

    monkeypatch.setattr(handoff, "_gh", gh)
    monkeypatch.setattr(handoff, "load_feature", lambda name: None)
    return g


def issue(number, *labels):
    return {"number": number, "title": "[map] pay", "labels": [{"name": n} for n in ("wayfinder:map", *labels)]}


def test_the_main_issue_is_made_with_the_host_label(home, github):
    assert handoff.main_issue("pay", str(home.root), create=True) == ("me/tracker", "12")
    assert ("label", "create", "host:here", "--repo", "me/tracker", "--force") in github.made
    made = next(a for a in github.made if a[:2] == ("issue", "create"))
    labels = [made[i + 1] for i, a in enumerate(made) if a == "--label"]
    assert labels == ["feature:pay", "host:here"]


def test_queries_find_this_machines_and_older_unlabelled_issues_only(home, github):
    github.issues = [issue(5, "host:elsewhere")]
    assert handoff.main_issue("pay", str(home.root)) is None, "another machine's map is not ours"
    github.issues = [issue(5, "host:elsewhere"), issue(6)]
    assert handoff.main_issue("pay", str(home.root)) == ("me/tracker", "6"), "made before host labels: every machine"
    github.issues = [issue(5, "host:elsewhere"), issue(7, "host:here")]
    assert handoff.main_issue("pay", str(home.root)) == ("me/tracker", "7")
    listed = next(a for a in github.made if a[:2] == ("issue", "list"))
    assert listed[listed.index("--label") + 1] == "feature:pay"


# ── TST-J: a handoff with no tracker repo stays on this machine ─────────────


def session(home, ts=1_780_000_000.0):
    subprocess.run(["git", "init", "-q", "-b", "feat/pay", str(home.root)], check=True)
    folder = home.path / ".ww/analytics/sessions/s1"
    places.mkdir(folder)
    talk = home.path / "s1.jsonl"
    talk.write_text(json.dumps({"type": "user", "message": {"content": "please add the refund"}}))
    (folder / "edits.jsonl").write_text(json.dumps({
        "ts": ts, "checkout": str(home.root), "repo": str(home.root), "feature": "pay", "branch": "feat/pay",
        "path": str(home.root / "a.py"), "transcript": str(talk)}) + "\n")
    return talk


def llm():
    answer = json.dumps({"done": ["加了退款"], "next": ["写文档"]})
    return SimpleNamespace(chat=lambda messages, **_: SimpleNamespace(content=answer))


def test_tst_j_a_handoff_goes_to_the_local_map_and_nothing_to_github(home, monkeypatch):
    monkeypatch.setenv("FAKE_GH_FAIL", "1")
    monkeypatch.setattr(handoff, "load_feature", lambda name: None)
    talk = session(home)
    map_md = home.path / ".ww" / "tracker" / "pay" / "map.md"
    assert handoff.auto("s1", str(talk), llm=llm()) == [f"pay: written to {map_md}"]
    text = map_md.read_text()
    assert text.startswith("# pay\n") and "## Handoff — " in text and "- 本次做了: 加了退款" in text
    assert "<!-- session:s1 -->" in text and "<!-- written:" in text
    shown = handoff.show("pay", str(home.root))
    assert f"Last handoff of the feature pay ({map_md})" in shown and "写文档" in shown
    assert "written:" not in shown
    assert handoff.auto("s1", str(talk), llm=llm()) == ["pay: the session wrote its own"]
    assert home.calls() == [], "with no tracker repo gh is never called"


def test_tst_j_with_the_project_line_the_project_line_wins(home, monkeypatch):
    home.option("me/tracker")
    (home.root / "CLAUDE.local.md").write_text("tracker: local\n")
    monkeypatch.setattr(handoff, "load_feature", lambda name: None)
    monkeypatch.setenv("FAKE_GH_FAIL", "1")
    talk = session(home)
    assert handoff.auto("s1", str(talk), llm=llm())[0].startswith("pay: written to ")
    assert home.calls() == []


def test_a_refused_option_writes_locally_and_says_why(home, monkeypatch):
    home.option("me/tracker")
    monkeypatch.setenv("FAKE_GH_VIS", "PUBLIC")
    monkeypatch.setattr(handoff, "load_feature", lambda name: None)
    line, = handoff.auto("s1", str(session(home)), llm=llm())
    assert "written to " in line and "me/tracker is public" in line
    assert not any(c.startswith("issue") for c in home.calls())


def test_a_hand_written_local_handoff_is_read_too(home):
    path = tracker.map_path("pay")
    places.mkdir(path.parent)
    path.write_text("# pay\nphase: Map\n\n## Handoff — 2026-12-01 — feat/pay @ app\n- 下一步: by hand\n"
                    "<!-- session:s9 -->\n\n## Notes\nnot a handoff\n")
    found = handoff.local_handoffs("pay")
    assert len(found) == 1 and found[0]["body"].endswith("<!-- session:s9 -->") and "Notes" not in found[0]["body"]
    assert "by hand" in handoff.show("pay", str(home.root)) and home.calls() == []


# ── the shared contract ─────────────────────────────────────────────────────


def test_resolve_prints_the_contract(home):
    from ww.cli import main
    (home.root / "CLAUDE.local.md").write_text("tracker: github\n")
    r = CliRunner().invoke(main, ["tracker", "resolve", "--project", str(home.root)])
    assert r.exit_code == 0
    out = json.loads(r.output)
    assert list(out) == ["kind", "repo", "path", "host_label", "source", "message"]
    assert out["kind"] == "github" and out["repo"] == "me/code" and out["source"] == "project"
    assert out["path"] == str(home.path / ".ww" / "tracker") and out["host_label"].startswith("host:")
    r = CliRunner().invoke(main, ["tracker", "label"])
    assert r.exit_code == 0 and r.output.strip() == out["host_label"]


def test_resolve_takes_a_folder_inside_the_checkout_for_the_checkout(home, monkeypatch):
    """Asked in a folder below, the items went to the global tracker instead of the project's."""
    from ww.cli import main
    deep = home.root / "src" / "deep"
    deep.mkdir(parents=True)
    (home.root / ".git").mkdir()
    (home.root / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (home.root / "CLAUDE.local.md").write_text("tracker: github:me/proj\n")
    monkeypatch.chdir(deep)
    for args in ([], ["--project", str(deep)], ["--project", ""]):
        assert json.loads(CliRunner().invoke(main, ["tracker", "resolve", *args]).output)["repo"] == "me/proj"
    r = CliRunner().invoke(main, ["tracker", "resolve", "--project", str(home.path / "nowhere")])
    assert r.exit_code == 1 and "There is no folder" in r.output


# ── walter-worker.json names the tracker (PRD 2026-12-23 P0-3) ──────────────


def named(folder, **tracker_section):
    file = folder if folder.suffix == ".json" else folder / ".ww" / "walter-worker.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"tracker": tracker_section}))


def test_the_users_settings_file_is_asked_before_the_older_places(home):
    from ww import settings

    home.option("me/from-the-option")
    (home.path / ".claude").mkdir()
    (home.path / ".claude" / "CLAUDE.md").write_text("tracker: github:me/from-claude-md\n")
    named(settings.user_file(), type="github", project="me/from-settings")
    assert resolved(home) == ("github", "me/from-settings", "settings")
    (home.root / "CLAUDE.local.md").write_text("tracker: local\n")
    assert resolved(home) == ("local", "", "project")  # the project's own line still decides for the project


def test_a_repository_in_the_settings_file_must_be_private_too(home, monkeypatch):
    from ww import settings

    named(settings.user_file(), project="me/open")  # no type: a repository means GitHub
    monkeypatch.setenv("FAKE_GH_VIS", "PUBLIC")
    t = tracker.resolve(str(home.root))
    assert (t.kind, t.repo, t.source) == ("local", "", "settings")
    assert "The tracker repository me/open is public" in t.message and "walter-worker.json" in t.message


def test_a_catalog_projects_own_settings_file_decides_for_that_project(home):
    from ww import config, settings
    from ww.models import ProjectCatalog, ProjectEntry

    config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="app", local_path=str(home.root))]))
    named(settings.user_file(), type="github", project="me/mine")
    (home.root / "CLAUDE.local.md").write_text("tracker: github:me/from-the-line\n")
    named(home.root, type="local")
    assert resolved(home) == ("local", "", "project-settings")
    named(home.root, type="github")  # no repository of its own: the one the user's file names
    assert resolved(home) == ("github", "me/mine", "project-settings")
    named(settings.user_file(), type="local")  # none named anywhere: the checkout's own, as the bare line means
    assert resolved(home) == ("github", "me/code", "project-settings")


def test_with_no_settings_file_nothing_changed(home):
    home.option("me/tracker")
    assert resolved(home) == ("github", "me/tracker", "option")


def test_the_tracker_line_is_read_from_the_new_file(home):
    """walter-worker TST-AJ, TST-AK."""
    home.option("me/tracker")
    (home.root / "AGENTS.local.md").write_text("tracker: github:me/proj\n")
    assert resolved(home) == ("github", "me/proj", "project")
    (home.root / "CLAUDE.local.md").write_text("tracker: jira\n")
    assert resolved(home) == ("github", "me/proj", "project")
    (home.root / "AGENTS.local.md").write_text("no line here\n")
    assert resolved(home) == ("jira", "", "project")
