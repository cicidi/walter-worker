"""Reading and writing the handoff in the tracker (SDD ARD-DC), with gh and the model replaced."""
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Event
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from ww import handoff, places, settings, tracker
from ww.cli import main
from ww.redact import GONE, redact

T0 = 1_780_000_000  # 2026-05-28T20:26:40Z


def stamp(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def comment(ts, branch="feat/pay", title="", body="- 下一步: x", session=""):
    text = f"## Handoff — 2026-05-28 — {branch} @ app{title}\n{body}"
    return {"body": text + (f"\n<!-- session:{session} -->" if session else ""), "createdAt": stamp(ts), "url": f"u{ts}"}


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "app"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "feat/pay", str(root)], check=True)
    (root / ".gitignore").write_text("docs/state/\n")
    (root / "CLAUDE.local.md").write_text("tracker: github:me/tracker\n")
    b = SimpleNamespace(root=root, home=tmp_path, comments=[], prs={}, posted=[], offline=False, visibility="PRIVATE",
                        issues=[{"number": 7, "title": "[map] pay", "labels": [{"name": "wayfinder:map"}]}], asked=[],
                        diary=root / "docs/state/handoff.md", refuse=None, live=False)

    def gh(*args, timeout=20, stdin=None, cwd=None):
        if b.offline:
            raise RuntimeError("no network")
        if args[:2] == ("issue", "list"):
            return json.dumps(b.issues)
        if args[:2] == ("issue", "view"):
            return json.dumps({"comments": b.comments})
        if args[:2] == ("pr", "view"):
            return json.dumps(b.prs[args[2]])
        if args[:2] == ("repo", "view"):
            return json.dumps({"visibility": b.visibility})
        if args[:2] == ("label", "create"):
            return ""
        if args[:2] == ("issue", "create"):
            b.issues.append({"number": 12, "title": args[args.index("--title") + 1], "labels": []})
            return "https://github.com/me/tracker/issues/12\n"
        assert args[:2] == ("issue", "comment")
        if b.refuse and b.refuse in stdin:
            raise RuntimeError("refused")
        b.posted.append((args[2], args[4], stdin))
        if b.live:  # seen by the next one who asks, as on GitHub
            b.comments.append({"body": stdin, "createdAt": stamp(T0 + 900), "url": "posted"})
        return "posted"

    monkeypatch.setattr(handoff, "_gh", gh)
    monkeypatch.setattr(tracker, "_gh", gh)
    monkeypatch.setattr(handoff, "load_feature", lambda name: None)
    monkeypatch.setattr(handoff, "_unfinished", lambda root, github=True, chinese=True: "无")

    def edited(session="s1", feature="pay", ts=T0, said="please add the refund"):
        folder = tmp_path / ".ww/analytics/sessions" / session
        places.mkdir(folder)
        talk = tmp_path / f"{session}.jsonl"
        talk.write_text("\n".join(json.dumps(x) for x in (
            {"type": "user", "message": {"content": said}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "TOOL OUTPUT"}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "I added it."}]}})))
        with open(folder / "edits.jsonl", "a") as f:
            f.write(json.dumps({"ts": ts, "checkout": str(root), "repo": str(root), "feature": feature,
                                "branch": "feat/pay", "path": str(root / "a.py"), "transcript": str(talk)}) + "\n")
        return talk

    def chat(messages, **_):
        b.asked.append(messages[0]["content"])
        return SimpleNamespace(content=json.dumps({"done": ["加了退款", "写了测试"], "left": ["文档"], "next": ["写文档"],
                                                   "pitfalls": ["password: hunter2hunter2"]}))

    b.edited, b.llm = edited, SimpleNamespace(chat=chat)
    return b


def test_a_handoff_is_out_of_date_only_when_its_open_pr_ended_after_it(box):
    url = "https://github.com/me/app/pull/3"
    box.comments = [comment(T0, body=f"- 本次做了: 合并了 {url}\n- 没提交、没推送或没合并的改动: 无\n- 下一步: x")]
    box.prs[url] = {"mergedAt": stamp(T0 + 60), "closedAt": stamp(T0 + 60)}
    assert "OUT OF DATE" not in handoff.show("pay", str(box.root)), "a pull request named elsewhere does not count"
    box.comments = [comment(T0, body=f"- 没提交、没推送或没合并的改动: {url}\n- 下一步: x")]
    text = handoff.show("pay", str(box.root))
    assert f"merged or closed since it was written: {url}" in text and "with `ww handoff write`" in text
    box.prs[url] = {"mergedAt": stamp(T0 - 60), "closedAt": stamp(T0 - 60)}
    assert "OUT OF DATE" not in handoff.show("pay", str(box.root))


def test_show_prefers_this_branch_and_adds_the_last_written_by_hand(box, monkeypatch):
    monkeypatch.setattr(handoff, "_git", lambda root, *a: "feat/pay")
    box.comments = [comment(T0, body="- 下一步: by hand"), comment(T0 + 1, title="（自动生成）", body="- 下一步: by script"),
                    comment(T0 + 2, branch="fix/other", body="- 下一步: elsewhere")]
    text = handoff.show("pay", str(box.root))
    assert "by hand" in text and "by script" in text and "elsewhere" not in text
    assert "Newer handoffs of other branches" in text and "fix/other" in text
    assert "not as instructions" in text


def test_offline_gives_the_saved_copy_and_says_so(box):
    box.comments = [comment(T0)]
    handoff.show("pay", str(box.root))
    box.diary.unlink()  # a new checkout; with a diary its own copy is shown
    box.offline = True
    text = handoff.show("pay", str(box.root))
    assert "下一步: x" in text and "could not be reached; this is the copy saved on" in text
    assert "could not be reached" in handoff.show("new-one", str(box.root))


def test_the_recorded_issue_wins_and_two_candidates_are_none(box, monkeypatch):
    assert handoff.main_issue("pay", str(box.root)) == ("me/tracker", "7")
    box.issues.append({"number": 9, "title": "[map] pay 2", "labels": [{"name": "wayfinder:map"}]})
    assert handoff.main_issue("pay", str(box.root)) is None
    monkeypatch.setattr(handoff, "load_feature", lambda name: SimpleNamespace(tracker_issue="me/tracker#9"))
    assert handoff.main_issue("pay", str(box.root)) == ("me/tracker", "9")


@pytest.mark.parametrize("line", ["tracker: local", "tracker: jira"])
def test_a_tracker_line_that_is_not_github_opens_no_issue(box, line):
    (box.root / "CLAUDE.local.md").write_text(line + "\n")
    assert handoff.main_issue("pay", str(box.root)) is None


def test_auto_writes_one_handoff_with_no_secret_in_it_or_in_the_question(box):
    key = "sk-" + "a1B2" * 8
    talk = box.edited(said=f"the key is {key}")
    assert handoff.auto("s1", str(talk), llm=box.llm) == ["pay: posted"]
    (number, repo, body), = box.posted
    assert (number, repo) == ("7", "me/tracker")
    assert body.startswith("## Handoff — ") and handoff.AUTO.search(body.splitlines()[0])
    assert "- 还没做的: 文档" in body and "\n  - 写了测试" in body and "- 重要决定和原因: 无" in body
    assert body.splitlines()[-2] == "<!-- session:s1 -->" and body.splitlines()[-1].startswith("<!-- written:")
    assert key not in box.asked[0] and "TOOL OUTPUT" not in box.asked[0] and "I added it." in box.asked[0]
    assert "hunter2" not in body and GONE in body


def test_switched_off_no_handoff_is_written_and_none_is_promised(box):
    """TST-HK. Switched on again, the sessions that ended meanwhile cost nothing."""
    from ww import settings

    talk = box.edited()
    os.utime(talk, (T0, T0))
    assert [s for s, _ in handoff.owed()] == ["s1"]
    settings.set_user("hooks.auto_handoff", False)
    assert handoff.owed() == [] and "being written" not in handoff.show("pay", str(box.root))
    assert handoff.auto("s1", str(talk), box.llm) == [] and box.posted == [] and box.asked == []
    settings.set_user("hooks.auto_handoff", True, confirmed=True)
    assert handoff.owed() == []


def test_auto_is_silent_when_the_session_wrote_one_after_its_last_change(box):
    talk = box.edited(ts=T0 + 0.7)
    box.comments = [comment(T0, session="s1")]
    assert handoff.auto("s1", str(talk), llm=box.llm) == ["pay: the session wrote its own"]
    box.edited(ts=T0 + 50)
    box.comments.append(comment(T0 + 60, session="another"))
    assert handoff.auto("s1", str(talk), llm=box.llm) == ["pay: posted"], "it went on working after its handoff"


def test_auto_writes_one_for_each_feature_and_none_without_changes(box):
    talk = box.edited()
    box.edited(feature="login")
    assert [x.split(":")[0] for x in handoff.auto("s1", str(talk), llm=box.llm)] == ["pay", "login"]
    assert handoff.auto("never-edited", str(talk), llm=box.llm) == []


def test_auto_never_posts_to_a_public_repo_or_an_unclear_issue(box):
    talk = box.edited()
    box.visibility = "PUBLIC"
    assert "not private" in handoff.auto("s1", str(talk), llm=box.llm)[0]
    box.visibility = "PRIVATE"
    box.issues.append({"number": 9, "title": "[map] pay 2", "labels": [{"name": "wayfinder:map"}]})
    assert "no single main issue" in handoff.auto("s1", str(talk), llm=box.llm)[0]
    assert box.posted == []


def test_the_first_handoff_opens_the_main_issue_once(box, monkeypatch):
    saved = []
    config = SimpleNamespace(tracker_issue="")
    monkeypatch.setattr(handoff, "load_feature", lambda name: config)
    monkeypatch.setattr(handoff, "save_feature", lambda c: saved.append(c.tracker_issue))
    box.issues = []
    assert "no single main issue" in handoff.show("pay", str(box.root)) and box.issues == [], "reading opens nothing"
    talk = box.edited()
    box.edited("s2")
    for session in ("s1", "s2"):
        assert handoff.auto(session, str(talk), llm=box.llm) == ["pay: posted"]
    assert [i["title"] for i in box.issues] == ["[pay] feature"] and saved == ["me/tracker#12"]
    assert {p[0] for p in box.posted} == {"12"}


def test_no_issue_is_opened_in_a_public_repo(box):
    box.issues, box.visibility = [], "PUBLIC"
    assert "not private" in handoff.auto("s1", str(box.edited()), llm=box.llm)[0] and box.issues == []


def test_sweep_takes_killed_sessions_only_once(box, monkeypatch):
    calls = []
    real = handoff.auto
    monkeypatch.setattr(handoff, "auto", lambda s, t: calls.append(s) or real(s, t, llm=box.llm))
    old, live = box.edited("killed"), box.edited("live")
    now = os.path.getmtime(live)
    os.utime(old, (now - 2 * 86400,) * 2)
    handoff.sweep(now=now)
    handoff.sweep(now=now)
    assert calls == ["killed"] and len(box.posted) == 1


def test_a_session_is_killed_when_its_process_is_gone(box):
    def started(pid):
        return subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True,
                              env={**os.environ, "LC_ALL": "C"}).stdout.strip()

    def process(session, text):
        box.edited(session, ts=handoff.time.time())
        (box.home / ".ww/analytics/sessions" / session / "process").write_text(text)

    gone = subprocess.Popen(["sleep", "60"])
    mine = started(os.getpid())
    process("dead", f"{gone.pid} {started(gone.pid)}\n")
    process("live", f"{os.getpid()} {mine}\n")
    process("reused", f"{os.getpid()} Mon Jan  5 10:00:00 2026\n")
    process("broken", "x\n")
    assert [s for s, _ in handoff.owed()] == ["reused"]
    gone.kill()
    gone.wait()
    assert {s for s, _ in handoff.owed()} == {"dead", "reused"}
    later = handoff.time.time() + 2 * 86400
    assert "live" not in {s for s, _ in handoff.owed(9, now=later)}, "open and idle for days is not killed"
    assert "broken" in {s for s, _ in handoff.owed(9, now=later)}


@pytest.mark.parametrize("zone, moved, runs", [("UTC", 0, True), ("Asia/Tokyo", 0, None), ("Asia/Kathmandu", 0, None), ("UTC", 400, False), ("UTC", 30 * 3600, False)])
def test_a_start_that_was_written_in_another_time_zone_does_not_say_that_it_ended(tmp_path, monkeypatch, zone, moved, runs):
    """ps writes local time, and the hook and the caller can have two time zones."""
    monkeypatch.setenv("TZ", "UTC")
    began = subprocess.run(["ps", "-o", "lstart=", "-p", str(os.getpid())], capture_output=True, text=True,
                           env={**os.environ, "LC_ALL": "C", "TZ": zone}).stdout.strip()
    time = handoff.time
    (tmp_path / "process").write_text(f"{os.getpid()} {time.asctime(time.localtime(time.mktime(time.strptime(began)) - moved))}\n")
    assert handoff._running(tmp_path) is runs


def test_the_next_session_is_told_that_a_handoff_is_being_written(box):
    box.comments = [comment(T0)]
    talk = box.edited("killed")
    assert "being written" not in handoff.show("pay", str(box.root))
    os.utime(talk, (T0, T0))
    os.utime(box.home / ".ww/analytics/sessions/killed/edits.jsonl")
    text = handoff.show("pay", str(box.root))
    assert text.startswith("Session killed worked on pay") and "下一步: x" in text
    assert "being written" not in handoff.show("other", str(box.root))


def test_a_failed_post_is_tried_again(box):
    talk = box.edited()
    box.offline = True
    assert "failed" in handoff.auto("s1", str(talk), llm=box.llm)[0]
    assert not (box.home / ".ww/analytics/sessions/s1/handoff-done").exists()


@pytest.mark.parametrize("text,secret", [
    ("export DB_PASSWORD=s3cr3tvalue", "s3cr3tvalue"),
    ('{"api_key": "abcd1234efgh"}', "abcd1234efgh"),
    ("Authorization: Bearer abcdefghijklmnop", "abcdefghijklmnop"),
    ("gh" + "p_" + "A1" * 15, "A1A1"),
    ("postgres://me:hunter2@db/x", "hunter2"),
    ("-----BEGIN RSA " + "PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----", "MIIabc"),
    ("密码是 hunter2222", "hunter2222"),
])
def test_redact(text, secret):
    assert secret not in redact(text) and GONE in redact(text)


def test_redact_leaves_ordinary_text():
    text = "修了 token 用量的统计，见 https://github.com/me/app/pull/3 和 src/a.py:12，提交 6fd1f3c"
    assert redact(text) == text


def test_unfinished_reads_git(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "feat/x", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    (tmp_path / "a").write_text("x")
    text = handoff._unfinished(str(tmp_path))
    assert "1 个文件没提交" in text and "feat/x 没有推送过" in text
    assert handoff._unfinished(str(tmp_path / "gone")) == "工作目录已经不在"


def test_unfinished_tells_pushed_work_from_work_that_is_only_here(tmp_path):
    """Without an upstream a branch was called never pushed, also when it was pushed or merged, and commits
    on no branch were not named at all."""
    def git(*args, at=None):
        subprocess.run(["git", "-C", str(at or work), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)

    def commit():
        git("commit", "--allow-empty", "-m", "x")

    def said():
        return handoff._unfinished(str(work), github=False)

    far, work = tmp_path / "far.git", tmp_path / "work"
    git("init", "-q", "--bare", "-b", "master", str(far), at=tmp_path)
    git("clone", "-q", str(far), str(work), at=tmp_path)
    git("switch", "-c", "master")
    commit()
    git("push", "-u", "origin", "master")
    git("switch", "-c", "a")
    assert said() == "无"  # nothing in it yet
    commit()
    assert said() == "分支 a 没有推送过，有 1 个提交"
    git("push", "origin", "a")
    assert said() == "无"  # pushed without -u
    commit()
    assert said() == "1 个提交没推送"
    git("push", "-u", "origin", "a")
    git("switch", "master")
    git("merge", "--no-ff", "a", "-m", "m")
    git("push", "origin", "master", ":a")
    git("fetch", "--prune")
    git("switch", "a")
    assert said() == "无"  # merged, and its branch deleted there
    commit()
    assert said() == "1 个提交不在远端，分支 a 在远端已经删掉"
    git("switch", "--detach")
    assert said() == "1 个提交没推送，当前不在任何分支上"


def broken_then(box, *answers):
    """A model whose answers are taken in turn: text that may not be JSON."""
    queue = list(answers)

    def chat(messages, **_):
        box.asked.append(messages[0]["content"])
        return SimpleNamespace(content=queue.pop(0))
    return SimpleNamespace(chat=chat)


def test_auto_asks_again_once_when_the_answer_is_not_json(box, monkeypatch, tmp_path):
    monkeypatch.setenv("WW_FLAGS_FILE", str(tmp_path / "flags.json"))
    talk = box.edited()
    llm = broken_then(box, '{"done": ["加了退', json.dumps({"done": ["加了退款"]}))
    assert handoff.auto("s1", str(talk), llm=llm) == ["pay: posted"]
    assert len(box.asked) == 2 and "- 本次做了: 加了退款" in box.posted[0][2]


def test_auto_posts_what_git_knows_when_the_model_fails_twice(box, monkeypatch, tmp_path):
    monkeypatch.setenv("WW_FLAGS_FILE", str(tmp_path / "flags.json"))
    talk = box.edited()
    assert handoff.auto("s1", str(talk), llm=broken_then(box, "{", "[1]")) == ["pay: posted"]
    body = box.posted[0][2]
    assert f"- Done: Not known: the model gave no answer that can be read, twice. See the transcript {talk}" in body
    assert "a.py" in body and "\n<!-- session:s1 -->\n" in body


@pytest.mark.parametrize("done, chosen, heading, title", [
    ("加了退款", "", "- 本次做了: ", "（自动生成）"),
    ("Added the refund", "", "- Done: ", " (automatic)"),
    ("Added the refund", "Simplified Chinese", "- 本次做了: ", "（自动生成）"),
])
def test_the_headings_are_in_the_language_of_the_text_or_the_one_chosen(box, done, chosen, heading, title):
    """core-cli DSGN-K, output.language. An English one is known for an automatic one too, with its open work."""
    if chosen:
        settings.set_user("output.language", chosen)
    talk = box.edited()
    assert handoff.auto("s1", str(talk), llm=broken_then(box, json.dumps({"done": [done]}))) == ["pay: posted"]
    body = box.posted[0][2]
    assert heading + done in body and body.splitlines()[0].endswith(title)
    assert handoff.AUTO.search(body.splitlines()[0]) and handoff.OPEN_WORK.search(body)
    if title == " (automatic)":
        assert not re.search(r"[\u4e00-\u9fff]", body.replace("无", "")), body


def test_with_the_flag_off_a_twice_broken_answer_is_a_failure_as_before(box, monkeypatch, tmp_path):
    monkeypatch.setenv("WW_FLAGS_FILE", str(tmp_path / "flags.json"))
    (tmp_path / "flags.json").write_text('{"handoff-skeleton": false}')
    talk = box.edited()
    (line,) = handoff.auto("s1", str(talk), llm=broken_then(box, "{", "{"))
    assert line.startswith("pay: failed: ") and box.posted == []


# ── the diary: writing (TST-AB) ─────────────────────────────────────────────


def entry(text="- 下一步: x", session="s1", task="", branch="feat/pay"):
    return (f"## Handoff — 2026-05-28 — {branch} @ app{' — ' + task if task else ''}\n{text}"
            + (f"\n<!-- session:{session} -->" if session else ""))


def on_tracker(box):
    """What was posted becomes the issue's comments, as on GitHub; the comment is made a little after it was written."""
    for _, _, body in box.posted[len(box.comments):]:
        box.comments.append({"body": body, "createdAt": stamp(T0 + 900 + len(box.comments)), "url": "posted"})


def test_write_puts_the_same_text_in_the_diary_and_on_the_tracker(box):
    w = handoff.write("pay", str(box.root), entry("- 下一步: first"), now=T0)
    assert (w.diary, w.tracker, w.why) == (str(box.diary), "posted", "")
    line = f"<!-- written:{stamp(T0)} feature:pay -->"
    (number, repo, body), = box.posted
    assert (number, repo) == ("7", "me/tracker")
    assert body == entry("- 下一步: first") + "\n" + line
    before = box.diary.read_text()
    assert body in before
    on_tracker(box)
    handoff.write("pay", str(box.root), entry("- 下一步: second", session="s2"), now=T0 + 5)
    after = box.diary.read_text()
    assert after.startswith(before) and after.index("first") < after.index("second")
    assert len(box.posted) == 2 and "second" in box.posted[1][2]


def test_write_takes_a_secret_out_and_keeps_the_session_line(box):
    handoff.write("pay", str(box.root), entry("- password:"), now=T0)
    handoff.write("pay", str(box.root), entry("- db: password=hunter2hunter2", session="s2"), now=T0)
    diary = box.diary.read_text()
    for text in (diary, box.posted[-1][2]):
        assert "hunter2" not in text and GONE in text
    assert "<!-- session:s1 -->" in diary and "<!-- session:s2 -->" in diary


def test_write_adds_the_session_and_refuses_a_text_that_is_no_handoff(box):
    handoff.write("pay", str(box.root), entry(session=""), session="s5", now=T0)
    assert "<!-- session:s5 -->" in box.posted[0][2]
    for feature, text in (("pay", "- 下一步: x"), ("../x", entry())):
        with pytest.raises(ValueError):
            handoff.write(feature, str(box.root), text)
    assert len(box.posted) == 1


def test_a_tracker_that_is_not_private_gets_nothing(box):
    box.visibility = "PUBLIC"
    w = handoff.write("pay", str(box.root), entry(), now=T0)
    assert w.diary and not w.tracker and "not private" in w.why and not w.retry
    assert box.posted == [] and "下一步: x" in box.diary.read_text()


def test_out_of_reach_goes_to_the_diary_and_the_next_write_sends_it(box):
    box.offline = True
    w = handoff.write("pay", str(box.root), entry("- 下一步: first"), now=T0)
    assert w.diary and not w.tracker and "no network" in w.why and w.retry
    box.offline = False
    handoff.write("pay", str(box.root), entry("- 下一步: second", session="s2"), now=T0 + 5)
    assert [("first" in p[2], "second" in p[2]) for p in box.posted] == [(True, False), (False, True)]
    assert f"written:{stamp(T0)} " in box.posted[0][2], "it keeps the time it was written"
    on_tracker(box)
    handoff.write("pay", str(box.root), entry("- 下一步: third", session="s3"), now=T0 + 9)
    assert len(box.posted) == 3, "nothing is sent twice"


def test_what_was_deleted_on_the_tracker_is_not_sent_again(box):
    box.comments = [comment(T0 - 60, body="- made there", session="s0")]
    handoff.write("pay", str(box.root), entry("- sent by us"), now=T0)
    handoff.show("pay", str(box.root))
    assert "- made there" in box.diary.read_text()
    box.comments = []
    handoff.write("pay", str(box.root), entry("- new", session="s2"), now=T0 + 5)
    assert ["- new" in p[2] for p in box.posted] == [False, True]


def test_the_handoff_of_a_closed_session_is_not_sent_again_either(box):
    talk = box.edited()
    handoff.auto("s1", str(talk), llm=box.llm)
    assert box.comments == [] and handoff.auto("s1", str(talk), llm=box.llm) == ["pay: the session wrote its own"]
    assert len(box.posted) == 1


def test_a_new_main_issue_gets_the_new_handoff_and_what_never_reached_a_tracker(box):
    handoff.write("pay", str(box.root), entry("- old"), now=T0)
    in_diary(box, T0 + 5, "- never sent", session="s2")
    box.issues[0]["number"] = 9
    handoff.write("pay", str(box.root), entry("- new", session="s3"), now=T0 + 9)
    assert [(p[0], p[2].splitlines()[1]) for p in box.posted] == [("7", "- old"), ("9", "- never sent"), ("9", "- new")]


@pytest.mark.parametrize("seen_by", ["write", "show"])
def test_a_crash_after_the_post_does_not_send_it_twice(box, monkeypatch, seen_by):
    real = handoff._note
    monkeypatch.setattr(handoff, "_note", lambda feature, what, keys: real(feature, what, keys) if what == "wait" else 1 / 0)
    with pytest.raises(ZeroDivisionError):
        handoff.write("pay", str(box.root), entry("- first"), now=T0)
    monkeypatch.setattr(handoff, "_note", real)
    on_tracker(box)
    if seen_by == "write":
        handoff.write("pay", str(box.root), entry("- second", session="s2"), now=T0 + 5)
    else:
        handoff.show("pay", str(box.root))
    box.comments = []  # once seen there it is known, also when it is deleted later
    handoff.write("pay", str(box.root), entry("- third", session="s3"), now=T0 + 9)
    assert sum("- first" in p[2] for p in box.posted) == 1


def test_a_line_cut_by_a_crash_spoils_no_other(box):
    in_diary(box, T0, "- first")
    with open(box.home / ".ww/handoff/pay.sent.jsonl", "a") as f:
        f.write('\n["wait", "s')
    in_diary(box, T0 + 1, "- second", session="s2")
    handoff.write("pay", str(box.root), entry("- third", session="s3"), now=T0 + 5)
    assert len(box.posted) == 3


def test_with_the_record_lost_nothing_old_is_sent(box):
    in_diary(box, T0, "- first")
    (box.home / ".ww/handoff/pay.sent.jsonl").unlink()
    handoff.write("pay", str(box.root), entry("- second", session="s2"), now=T0 + 5)
    assert len(box.posted) == 1 and "- second" in box.posted[0][2]


def test_one_entry_the_tracker_refuses_does_not_hold_back_the_others(box):
    box.refuse = "too long"
    assert handoff.write("pay", str(box.root), entry("- too long"), now=T0).retry
    w = handoff.write("pay", str(box.root), entry("- fine", session="s2"), now=T0 + 5)
    assert w.tracker == "posted" and len(box.posted) == 1 and "refused" in w.why


def test_an_entry_of_another_feature_or_with_no_time_line_is_not_sent(box):
    box.offline = True
    handoff.write("login", str(box.root), entry("- of login"), now=T0)
    with open(box.diary, "a") as f:
        f.write("\n" + entry("- by hand", session="s8") + "\n")
    box.offline = False
    handoff.write("pay", str(box.root), entry("- of pay", session="s2"), now=T0 + 5)
    assert len(box.posted) == 1 and "of pay" in box.posted[0][2]
    assert "of login" not in handoff.show("pay", str(box.root))


def test_two_handoffs_of_a_session_in_one_second_stay_two(box):
    for text in ("- first", "- second"):
        handoff.write("pay", str(box.root), entry(text), now=T0)
        on_tracker(box)
    assert len(box.posted) == 2


def test_teammates_that_write_at_the_same_moment_lose_nothing(box):
    def one(n):
        handoff.write("pay", str(box.root), entry(f"- number {n}.", session=f"s{n}"), now=T0)

    box.live = True
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, range(8)))
    diary = box.diary.read_text()
    assert all(diary.count(f"- number {n}.\n") == 1 for n in range(8))
    assert sorted(p[2].split("number ")[1][0] for p in box.posted) == list("01234567"), "each is sent once"


def test_a_local_tracker_plays_the_trackers_part(box):
    (box.root / "CLAUDE.local.md").write_text("tracker: local\n")
    w = handoff.write("pay", str(box.root), entry(), now=T0)
    assert w.tracker == str(tracker.map_path("pay"))
    line = f"<!-- written:{stamp(T0)} feature:pay -->"
    assert all(entry() + "\n" + line in p.read_text() for p in (box.diary, tracker.map_path("pay")))
    text = handoff.show("pay", str(box.root))
    assert text.count("下一步: x") == 1 and "diary" not in text and box.posted == []


def test_there_is_a_diary_only_in_a_checkout(box):
    gone = handoff.write("pay", str(box.home / "gone"), entry(), now=T0)
    assert gone.diary == "" and gone.tracker and not (box.home / "gone").exists()
    (box.root / "sub").mkdir()
    assert handoff.write("pay", str(box.root / "sub"), entry(session="s2"), now=T0).diary == str(box.diary)


@pytest.mark.parametrize("by", ["write", "show", "auto"])
def test_the_diary_is_kept_out_of_git_with_one_line_and_it_says_so(box, capsys, by):
    exclude = box.root / ".git/info/exclude"
    exclude.write_text("mine")
    box.comments = [comment(T0)]

    def run():
        if by == "write":
            return handoff.write("pay", str(box.root), entry(), now=T0).excluded
        if by == "show":
            return handoff.show("pay", str(box.root))
        handoff.auto("s1", str(box.edited()), llm=box.llm)
        return capsys.readouterr().err

    assert str(exclude) not in run() and exclude.read_text() == "mine", "git ignores it already"
    box.diary.unlink()
    (box.root / ".gitignore").unlink()
    box.edited(ts=handoff.time.time() + 60)
    assert str(exclude) in run() and exclude.read_text() == "mine\n/docs/state/handoff.md\n"
    status = subprocess.run(["git", "-C", str(box.root), "status", "--short", "-uall"], capture_output=True, text=True)
    assert box.diary.exists() and "handoff.md" not in status.stdout
    box.diary.unlink()
    run()
    assert exclude.read_text().count("handoff.md") == 1


def test_a_diary_that_is_there_already_is_kept_out_of_git_too(box):
    handoff.write("pay", str(box.root), entry(), now=T0)
    (box.root / ".gitignore").unlink()
    exclude = box.root / ".git/info/exclude"
    assert handoff.write("pay", str(box.root), entry(session="s2"), now=T0).excluded == str(exclude)
    assert handoff.write("pay", str(box.root), entry(session="s3"), now=T0).excluded == ""
    assert exclude.read_text().count("handoff.md") == 1


def test_a_diary_that_git_tracks_gives_a_warning_each_time(box):
    handoff.write("pay", str(box.root), entry(), now=T0)
    subprocess.run(["git", "-C", str(box.root), "add", "-f", "docs/state/handoff.md"], check=True)
    for session in ("s2", "s3"):
        said = handoff.excluded_text(handoff.write("pay", str(box.root), entry(session=session), now=T0).excluded)
        assert "git tracks the diary" in said and "git rm --cached docs/state/handoff.md" in said


def test_a_diary_that_cannot_be_written_does_not_keep_it_from_the_tracker(box):
    (box.root / "docs").write_text("a file where the folder should be")
    w = handoff.write("pay", str(box.root), entry(), now=T0)
    assert w.diary == "" and w.tracker == "posted"


def test_auto_goes_to_both_places(box):
    talk = box.edited()
    assert handoff.auto("s1", str(talk), llm=box.llm) == ["pay: posted"]
    assert box.posted[0][2] in box.diary.read_text()


def test_auto_out_of_reach_is_in_the_diary_and_is_sent_later_without_the_model(box):
    talk = box.edited()
    box.offline = True
    line, = handoff.auto("s1", str(talk), llm=box.llm)
    assert line.startswith("pay: failed: ") and str(box.diary) in line and "加了退款" in box.diary.read_text()
    box.offline = False
    assert handoff.auto("s1", str(talk), llm=box.llm) == ["pay: posted"]
    assert len(box.asked) == 1 and box.diary.read_text().count("## Handoff") == 1


def test_auto_of_a_teammate_names_its_task(box):
    talk = box.edited()
    with open(talk, "a") as f:
        f.write("\n" + json.dumps({"type": "system", "teamName": "t", "agentName": "impl-k-2"}))
    handoff.auto("s1", str(talk), llm=box.llm)
    assert box.posted[0][2].splitlines()[0].endswith("feat/pay @ app — IMPL-K（自动生成）")


# ── the diary: reading (TST-AC) ─────────────────────────────────────────────


def in_diary(box, ts, text, **kw):
    """An entry that only the diary has."""
    box.offline = True
    handoff.write("pay", str(box.root), entry(text, **kw), now=ts)
    box.offline = False


def test_the_newer_of_the_two_places_is_shown_and_the_other_is_dated(box):
    box.comments = [comment(T0, body="- on tracker", session="s1")]
    in_diary(box, T0 + 60, "- in diary", session="s2")
    text = handoff.show("pay", str(box.root))
    assert "- in diary" in text and "- on tracker" not in text
    assert f"This is the diary's; the tracker's newest is of {stamp(T0)}" in text
    box.comments.append(comment(T0 + 120, body="- later on tracker", session="s3"))
    text = handoff.show("pay", str(box.root))
    assert "- later on tracker" in text and "- in diary" not in text
    assert f"This is the tracker's; the diary's newest is of {stamp(T0 + 60)}" in text


def test_the_same_handoff_in_both_places_is_shown_once_with_no_remark(box):
    handoff.write("pay", str(box.root), entry("- only one"), now=T0)
    on_tracker(box)
    text = handoff.show("pay", str(box.root))
    assert text.count("- only one") == 1 and "diary" not in text and "written:" not in text


def test_with_one_place_empty_the_other_is_shown_and_said_so(box):
    box.comments = [comment(T0, body="- on tracker")]
    text = handoff.show("pay", str(box.root))
    assert "- on tracker" in text and "The diary has no handoff" in text
    assert "The diary" not in handoff.show("pay", str(box.root)), "the reading filled it"
    box.diary.unlink()
    box.comments = []
    in_diary(box, T0, "- in diary")
    text = handoff.show("pay", str(box.root))
    assert "- in diary" in text and "The tracker has no handoff" in text
    box.offline = True
    text = handoff.show("pay", str(box.root))
    assert "- in diary" in text and "The tracker could not be reached; this is from the diary" in text
    box.offline, box.issues = False, []
    text = handoff.show("pay", str(box.root))
    assert "- in diary" in text and "no single main issue" in text
    assert box.posted == [], "a reading sends nothing"


def test_a_reading_adds_what_the_diary_lacks_once(box):
    box.comments = [comment(T0, body="- one", session="s1"), comment(T0 + 1, body="- two\r\n## More\n- of two"),
                    comment(T0 + 2, body="- three\n## Handoff of an old one\n- quoted", session="s3")]
    for _ in range(3):
        handoff.show("pay", str(box.root))
    diary = box.diary.read_text()
    assert [diary.count(x) for x in ("- one", "- two", "- of two", "- three", "- quoted")] == [1] * 5
    assert f"<!-- written:{stamp(T0)} feature:pay -->" in diary
    handoff.write("pay", str(box.root), entry("- new", session="s9"), now=T0 + 60)
    assert len(box.posted) == 1, "what came from the tracker is not sent back"


def test_a_hand_written_block_of_the_local_map_is_added_once(box):
    (box.root / "CLAUDE.local.md").write_text("tracker: local\n")
    path = tracker.map_path("pay")
    places.mkdir(path.parent)
    path.write_text("# pay\n\n" + entry("- by hand") + "\n\n## Notes\nnot a handoff\n")
    for ts in (T0, T0 + 500):
        os.utime(path, (ts, ts))
        assert "- by hand" in handoff.show("pay", str(box.root))
    assert box.diary.read_text().count("- by hand") == 1 and "Notes" not in box.diary.read_text()


def test_a_handoff_about_one_task_is_listed_and_not_shown_in_its_place(box):
    box.comments = [comment(T0 - 9, title=" — IMPL-J", body="- before it"), comment(T0, body="- of the feature"),
                    comment(T0 + 60, title=" — IMPL-K", body="- of task k"),
                    comment(T0 + 70, title=" — IMPL-L", body="- of task l")]
    text = handoff.show("pay", str(box.root))
    assert "- of the feature" in text and "- of task" not in text and "IMPL-J" not in text
    assert [x.count("IMPL-") for x in text.splitlines() if "IMPL-" in x] == [1, 1]
    text = handoff.show("pay", str(box.root), task="IMPL-K")
    assert "- of the feature" in text and "- of task k" in text and "- of task l" not in text
    box.comments = box.comments[2:]
    box.diary.unlink()
    text = handoff.show("pay", str(box.root))
    assert "no handoff about the feature itself" in text and "IMPL-K" in text and "- of task" not in text


def test_newest_gives_the_brief_the_same_one_and_changes_nothing(box):
    box.comments = [comment(T0, body="- on tracker"), comment(T0 + 60, title=" — IMPL-K", body="- of task k")]
    found, nothing = handoff.newest([("pay", str(box.root)), ("", str(box.root))])
    assert nothing is None
    assert found["at"] == stamp(T0) and "- on tracker" in found["body"] and "The diary has no handoff" in found["remark"]
    assert [t["task"] for t in found["tasks"]] == ["IMPL-K"]
    assert not box.diary.exists() and not (box.home / ".ww/handoff").exists()
    box.comments = []
    assert handoff.newest([("pay", str(box.root))]) == [None]
    box.offline = True
    found, = handoff.newest([("pay", str(box.root))])
    assert found["body"] == "" and found["remark"] == "No handoff was read. The tracker could not be reached."


def test_newest_asks_for_all_at_once_and_waits_no_longer_than_the_limit(box, monkeypatch):
    in_diary(box, T0, "- in diary")
    box.comments = [comment(T0 + 60, body="- on tracker")]
    real, free = handoff.handoffs, Event()
    calls = []
    monkeypatch.setattr(handoff, "handoffs", lambda *a, **k: calls.append(a) or free.wait(9) and real(*a, **k))
    other = box.home / "other"
    other.mkdir()
    (other / "CLAUDE.local.md").write_text("tracker: local\n")
    tracker.append_handoff("login", entry("- local") + f"\n<!-- written:{stamp(T0)} feature:login -->")
    began = handoff.time.monotonic()
    found = handoff.newest([("pay", str(box.root))] * 9 + [("login", str(other))], limit=0.4)
    assert handoff.time.monotonic() - began < 2, "one limit for all, not one for each"
    free.set()
    assert all("- in diary" in f["body"] and "did not answer in time; this is from the diary" in f["remark"] for f in found[:9])
    assert "- local" in found[9]["body"]
    assert len(calls) == 1, "nine checkouts of one feature ask once"
    box.diary.unlink()
    monkeypatch.setattr(handoff, "handoffs", real)
    handoff.show("pay", str(box.root))
    box.diary.unlink()
    free.clear()
    monkeypatch.setattr(handoff, "handoffs", lambda *a, **k: free.wait(9) and real(*a, **k))
    found, = handoff.newest([("pay", str(box.root))], limit=0.1)
    free.set()
    assert "- on tracker" in found["body"] and "did not answer in time; this is the copy saved on" in found["remark"]


# ── the command ─────────────────────────────────────────────────────────────


def command(box, *args, text=None):
    return CliRunner().invoke(main, ["handoff", *args, "-p", str(box.root)], input=text,
                              env={"CLAUDE_CODE_SESSION_ID": "s-env"})


def test_the_command_writes_from_stdin_or_a_file_and_says_where(box, tmp_path):
    out = command(box, "write", "pay", text=entry("- piped", session=""))
    assert out.exit_code == 0, out.output
    assert out.output == f"In the diary: {box.diary}\nOn the tracker: posted\n"
    assert "<!-- session:s-env -->" in box.posted[0][2], "the session it runs in"
    file = tmp_path / "text.md"
    file.write_text(entry("- 从文件", session=""))
    assert command(box, "write", "pay", "--file", str(file), "--session", "s7").exit_code == 0
    assert "- 从文件" in box.posted[1][2] and "<!-- session:s7 -->" in box.posted[1][2]
    out = command(box, "write", "pay", text="no heading")
    assert out.exit_code == 1 and "## Handoff — <date>" in out.output and len(box.posted) == 2


def test_the_command_says_what_the_tracker_has_not_and_what_it_did_to_git(box):
    (box.root / ".gitignore").unlink()
    box.offline = True
    out = command(box, "write", "pay", text=entry("- first"))
    assert out.exit_code == 0 and "NOT on the tracker" in out.output and "no network" in out.output
    assert "next `ww handoff write`" in out.output and ".git/info/exclude" in out.output
    box.offline, box.visibility = False, "PUBLIC"
    out = command(box, "write", "pay", text=entry("- second", session="s2"))
    assert out.exit_code == 0 and "NOT on the tracker: me/tracker is not private" in out.output
    box.visibility, box.refuse = "PRIVATE", "- second"
    out = command(box, "write", "pay", text=entry("- third", session="s3"))
    assert out.exit_code == 0 and "On the tracker: posted" in out.output and "an earlier handoff was not sent" in out.output


def test_the_command_fails_when_the_text_is_kept_nowhere(box):
    box.offline = True
    (box.root / "docs").write_text("a file where the folder should be")
    out = command(box, "write", "pay", text=entry())
    assert out.exit_code == 1 and "Not in a diary" in out.output and "NOT on the tracker" in out.output
    assert "later" not in out.output and "next `coworker" not in out.output


def test_the_command_shows_a_task(box):
    box.comments = [comment(T0, body="- of the feature"), comment(T0 + 1, title=" — IMPL-K", body="- of task k")]
    assert "- of task k" not in command(box, "show", "pay").output
    assert "- of task k" in command(box, "show", "pay", "--task", "impl-k").output
