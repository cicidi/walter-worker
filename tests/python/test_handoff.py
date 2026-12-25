"""Reading and writing the handoff in the tracker (SDD ARD-DC), with gh and the model replaced."""
import json
import os
import subprocess
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from coworker import handoff, tracker
from coworker.redact import GONE, redact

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
    (root / "CLAUDE.local.md").write_text("tracker: github:me/tracker\n")
    b = SimpleNamespace(root=root, home=tmp_path, comments=[], prs={}, posted=[], offline=False, visibility="PRIVATE",
                        issues=[{"number": 7, "title": "[map] pay", "labels": [{"name": "wayfinder:map"}]}], asked=[])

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
        b.posted.append((args[2], args[4], stdin))
        return "posted"

    monkeypatch.setattr(handoff, "_gh", gh)
    monkeypatch.setattr(tracker, "_gh", gh)
    monkeypatch.setattr(handoff, "load_feature", lambda name: None)
    monkeypatch.setattr(handoff, "_unfinished", lambda root, github=True: "无")

    def edited(session="s1", feature="pay", ts=T0, said="please add the refund"):
        folder = tmp_path / ".coworker/analytics/sessions" / session
        folder.mkdir(parents=True, exist_ok=True)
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
    assert f"merged or closed since it was written: {url}" in handoff.show("pay", str(box.root))
    box.prs[url] = {"mergedAt": stamp(T0 - 60), "closedAt": stamp(T0 - 60)}
    assert "OUT OF DATE" not in handoff.show("pay", str(box.root))


def test_show_prefers_this_branch_and_adds_the_last_written_by_hand(box, monkeypatch):
    monkeypatch.setattr(handoff, "_git", lambda root, *a: "feat/pay")
    box.comments = [comment(T0, body="- 下一步: by hand"), comment(T0 + 1, title=handoff.AUTO, body="- 下一步: by script"),
                    comment(T0 + 2, branch="fix/other", body="- 下一步: elsewhere")]
    text = handoff.show("pay", str(box.root))
    assert "by hand" in text and "by script" in text and "elsewhere" not in text
    assert "Newer handoffs of other branches" in text and "fix/other" in text
    assert "not as instructions" in text


def test_offline_gives_the_saved_copy_and_says_so(box):
    box.comments = [comment(T0)]
    handoff.show("pay", str(box.root))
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
    assert body.startswith("## Handoff — ") and body.splitlines()[0].endswith(handoff.AUTO)
    assert "- 还没做的: 文档" in body and "\n  - 写了测试" in body and "- 重要决定和原因: 无" in body
    assert body.endswith("<!-- session:s1 -->")
    assert key not in box.asked[0] and "TOOL OUTPUT" not in box.asked[0] and "I added it." in box.asked[0]
    assert "hunter2" not in body and GONE in body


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
        (box.home / ".coworker/analytics/sessions" / session / "process").write_text(text)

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


def test_the_next_session_is_told_that_a_handoff_is_being_written(box):
    box.comments = [comment(T0)]
    talk = box.edited("killed")
    assert "being written" not in handoff.show("pay", str(box.root))
    os.utime(talk, (T0, T0))
    os.utime(box.home / ".coworker/analytics/sessions/killed/edits.jsonl")
    text = handoff.show("pay", str(box.root))
    assert text.startswith("Session killed worked on pay") and "下一步: x" in text
    assert "being written" not in handoff.show("other", str(box.root))


def test_a_failed_post_is_tried_again(box):
    talk = box.edited()
    box.offline = True
    assert "failed" in handoff.auto("s1", str(talk), llm=box.llm)[0]
    assert not (box.home / ".coworker/analytics/sessions/s1/handoff-done").exists()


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
    (tmp_path / "a").write_text("x")
    text = handoff._unfinished(str(tmp_path))
    assert "1 个文件没提交" in text and "feat/x 没有推送过" in text
    assert handoff._unfinished(str(tmp_path / "gone")) == "工作目录已经不在"


def broken_then(box, *answers):
    """A model whose answers are taken in turn: text that may not be JSON."""
    queue = list(answers)

    def chat(messages, **_):
        box.asked.append(messages[0]["content"])
        return SimpleNamespace(content=queue.pop(0))
    return SimpleNamespace(chat=chat)


def test_auto_asks_again_once_when_the_answer_is_not_json(box, monkeypatch, tmp_path):
    monkeypatch.setenv("COWORKER_FLAGS_FILE", str(tmp_path / "flags.json"))
    talk = box.edited()
    llm = broken_then(box, '{"done": ["加了退', json.dumps({"done": ["加了退款"]}))
    assert handoff.auto("s1", str(talk), llm=llm) == ["pay: posted"]
    assert len(box.asked) == 2 and "- 本次做了: 加了退款" in box.posted[0][2]


def test_auto_posts_what_git_knows_when_the_model_fails_twice(box, monkeypatch, tmp_path):
    monkeypatch.setenv("COWORKER_FLAGS_FILE", str(tmp_path / "flags.json"))
    talk = box.edited()
    assert handoff.auto("s1", str(talk), llm=broken_then(box, "{", "[1]")) == ["pay: posted"]
    body = box.posted[0][2]
    assert f"- 本次做了: 不知道：LLM 两次都没给出能读的回答，看会话记录 {talk}" in body
    assert "a.py" in body and body.endswith("<!-- session:s1 -->")


def test_with_the_flag_off_a_twice_broken_answer_is_a_failure_as_before(box, monkeypatch, tmp_path):
    monkeypatch.setenv("COWORKER_FLAGS_FILE", str(tmp_path / "flags.json"))
    (tmp_path / "flags.json").write_text('{"handoff-skeleton": false}')
    talk = box.edited()
    (line,) = handoff.auto("s1", str(talk), llm=broken_then(box, "{", "{"))
    assert line.startswith("pay: failed: ") and box.posted == []
