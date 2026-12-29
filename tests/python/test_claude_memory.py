"""Claude Code's own memory in the answers of the memory search (memory-platform DSGN-C, PRD-AJ, TST-AZ)."""
from __future__ import annotations

import json
import os
import re
import time
from collections import Counter
from datetime import datetime

import pytest
from click.testing import CliRunner

from ww.analytics.lookups import answer
from ww.memory import claude_memory

SHOP = "-home-u-project-shop-worktrees-shop"


@pytest.fixture
def own(monkeypatch, tmp_path):
    """Claude Code's folder with notes of two projects, and a way to add one."""
    home = tmp_path / "claude"
    monkeypatch.setattr(claude_memory, "claude_dir", lambda _: home)
    monkeypatch.chdir(tmp_path)

    def add(folder, name, says, body="", at=None):
        path = (at or home / "projects" / folder / "memory") / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'---\nname: {name}\ndescription: "{says}"\nmetadata:\n  type: project\n---\n\n{body}\n', encoding="utf-8")
        return path

    add(SHOP, "refund-window", "Refunds are allowed for 30 days", "The clerk decides after that. See [the law].")
    add(SHOP, "tests-need-redis", "Start redis before the test run", "退款窗口是三十天")
    add("-home-u-code-old-site", "deploy-by-hand", "The site is copied to the server by hand")
    (home / "projects" / SHOP / "memory" / "MEMORY.md").write_text(
        "# Memory Index\n\n- [Refunds](refund-window.md) — refund window\n", encoding="utf-8")
    return home, add


@pytest.fixture
def ask(own, monkeypatch, temp_coworker_dir, tmp_path):
    from ww.cli import main
    from ww.memory import storage
    from ww.memory.mem0_client import Mem0Client

    class Backend:
        error = None
        notes: list[dict] = []

        def search(self, **kwargs):
            if self.error:
                raise self.error
            return {"results": self.notes}

        def get_all(self, **kwargs):
            return {"results": []}

    backend = Backend()
    monkeypatch.setattr(Mem0Client, "from_config", classmethod(lambda cls: cls(backend)))
    monkeypatch.setattr(storage, "GRAPH_PATH", tmp_path / "graph.json")
    return backend, lambda *args: CliRunner().invoke(main, ["memory", *args])


def _names(*args, **kwargs):
    return [note["name"] for note in claude_memory.find(*args, **kwargs)[0]]


def test_the_note_that_holds_the_words_is_found_with_its_file(own):
    found, unread = claude_memory.find("refund window")
    assert unread == [] and [n["name"] for n in found] == ["refund-window"], "the index is not a note of its own"
    assert found[0]["project"] == "shop" and found[0]["type"] == "project" and found[0]["source"] == "claude"
    assert found[0]["memory"] == "Refunds are allowed for 30 days" and found[0]["file"].endswith("/refund-window.md")
    assert "_all" not in found[0]


def test_nothing_that_fits_is_nothing(own):
    assert _names("apple pie recipe") == [] and _names("?!") == []


def test_a_word_in_the_text_and_a_chinese_question_are_found(own):
    assert _names("clerk decides") == ["refund-window"]
    assert _names("退款窗口") == ["tests-need-redis"]


@pytest.mark.parametrize("words", ["memory memories", "issue issues", "file files", "query queries", "cookie cookies", "branch branches",
                                   "cache caches", "process processes", "status statuses", "alias aliases", "string strings",
                                   "id ids", "pr prs", "api apis", "change changes changed changing", "save saves saved saving",
                                   "fail fails failed failing", "bus buses", "gas gases", "lens lenses", "bias biases biased", "alias aliased", "canvas canvases",
                                   "focus focuses focused", "free frees freed", "agree agreed", "use uses used using", "stop stops stopped stopping",
                                   "plan plans planned planning", "log logs logged logging", "commit committed", "setting settings", "guide guides guided", "quote quoted",
                                   "fuel fueled", "call called calling", "pass passed", "add added adding"])
def test_a_word_finds_its_plural_and_the_other_way_round(own, words):
    for held in words.split():
        own[1](SHOP, "note", f"Zebra {held}")
        assert {asked: _names(asked) for asked in words.split()} == dict.fromkeys(words.split(), ["note"]), held


@pytest.mark.parametrize("asked, held", [("new", "news"), ("it", "its"), ("io", "ios"), ("state", "stats status statute"),
                                         ("process", "processor proceed"), ("not", "note"), ("plan", "plane"), ("local", "locale"), ("past", "paste"),
                                         ("str", "string"), ("quit", "quite"), ("suit", "suite"), ("guid", "guide"), ("set", "setting settings"), ("proceed", "process"),
                                         ("gas", "ga"), ("10", "10s"), ("she", "sh"), ("记", "记忆"), ("忆记", "记忆")])
def test_a_word_does_not_find_another_word(own, asked, held):
    own[1](SHOP, "zebra", held)
    assert _names(asked) == []
    own[1](SHOP, "zebra", asked)
    assert [name for word in held.split() for name in _names(word)] == []


def test_a_project_limits_the_notes(own):
    assert _names("deploy site by hand") == ["deploy-by-hand"]
    assert _names("deploy site by hand", project="shop") == []
    assert _names("deploy site by hand", project="old-site") == ["deploy-by-hand"], "a folder outside ~/project/"
    assert _names("refund window", project="op") == []


def test_days_look_at_the_last_change(own):
    path = own[0] / "projects" / SHOP / "memory" / "refund-window.md"
    os.utime(path, (time.time() - 40 * 86400,) * 2)
    assert _names("refund window", days=30) == [] and _names("refund window", days=60) == ["refund-window"]


@pytest.fixture
def zone(monkeypatch):
    """Sets the time zone of this machine; UTC+n is `XXX-n`."""
    def to(name):
        monkeypatch.setenv("TZ", name)
        time.tzset()
    yield to
    monkeypatch.undo()
    time.tzset()


def _changed(own, at):
    os.utime(own[0] / "projects" / SHOP / "memory" / "refund-window.md", (at, at))
    return claude_memory.find("refund window")[0][0]["changed"]


def test_the_date_is_the_local_one(own, zone):
    zone("XXX8")
    evening = datetime(2026, 3, 10, 20).timestamp()
    assert _changed(own, evening) == "2026-03-10"
    zone("XXX-9")
    assert _changed(own, evening) == "2026-03-11"


@pytest.mark.parametrize("name", ["XXX8", "XXX-9", "UTC0"])
def test_a_day_is_the_last_24_hours_in_every_zone(own, zone, name):
    zone(name)
    _changed(own, time.time() - 23 * 3600)
    assert _names("refund window", days=1) == ["refund-window"]
    _changed(own, time.time() - 25 * 3600)
    assert _names("refund window", days=1) == []


def _label(question, project=None):
    return [note["project"] for note in claude_memory.find(question, project)[0]]


def test_a_project_elsewhere_has_the_last_part_of_its_path_as_its_name(own):
    own[1]("-Users-u-code-other", "note", "Zebra stripes")
    own[1]("C--Users-u-code-ledger", "note", "Giraffe spots")
    own[1]("-home-u---", "note", "Lion mane")  # a folder named in Chinese, which is gone
    assert _label("zebra stripes") == ["other"] and _label("giraffe spots") == ["ledger"] and _label("lion mane") == ["unknown"]


def test_a_dash_in_the_name_of_a_project_is_kept_where_it_is_known(own, tmp_path):
    assert _label("deploy site by hand") == ["site"], "the slug alone does not tell old-site from old/site"
    assert _label("deploy site by hand", "old-site") == ["old-site"]
    there = tmp_path / "co.de" / "old-site"
    there.mkdir(parents=True)
    (tmp_path / "co").mkdir()
    own[1](re.sub("[^A-Za-z0-9]", "-", str(there)), "note", "Zebra stripes")
    assert _label("zebra stripes") == ["old-site"] == _label("zebra stripes", "old-site"), "the folder is there"
    assert _label("zebra stripes", "site") == [], "that is another project"


def test_two_folders_with_the_same_dashes_are_both_named(own, tmp_path):
    (tmp_path / "old" / "site").mkdir(parents=True)
    (tmp_path / "old-site").mkdir()
    own[1](re.sub("[^A-Za-z0-9]", "-", str(tmp_path / "old-site")), "note", "Zebra stripes")
    assert _label("zebra stripes") == ["old-site or site"], "nothing tells which of them it was"
    assert _label("zebra stripes", "site") == ["site"] and _label("zebra stripes", "old-site") == ["old-site"]
    assert _label("zebra stripes", "old-site or site") == ["old-site or site"], "the label itself finds it too"


@pytest.mark.parametrize("slug", ["-home-jane", "-Users-jane", "-root", "C--Users-jane"])
def test_a_home_folder_does_not_show_whose_it_is(own, slug):
    own[1](slug, "note", "Zebra stripes")
    assert _label("zebra stripes") == ["home"] == _label("zebra stripes", "home") and _label("zebra stripes", "jane") == []


def test_the_disk_is_listed_once_and_only_for_what_is_shown(own, tmp_path, monkeypatch):
    listed, scandir, listdir = Counter(), os.scandir, os.listdir

    def counted(real):
        def to(path="."):
            if not str(path).startswith(str(own[0])):  # the notes themselves are read, whatever the label
                listed[str(path)] += 1
            return real(path)
        return to

    slug = re.sub("[^A-Za-z0-9]", "-", str(tmp_path / "work"))
    for n in range(30):
        (tmp_path / "work" / f"repo{n}").mkdir(parents=True)
        own[1](f"{slug}-repo{n}", "note", "Zebra stripes" if n < 20 else "Lion mane")
        own[1](f"{slug}-gone-{n}", "note", "Zebra stripes")
    monkeypatch.setattr(os, "scandir", counted(scandir))
    monkeypatch.setattr(os, "listdir", counted(listdir))
    assert len(claude_memory.find("zebra stripes", limit=100)[0]) == 50
    assert listed[str(tmp_path / "work")] == 1 == max(listed.values())
    listed.clear()
    assert _names("quokka") == [] and _names("zebra stripes", "elsewhere") == [] and not listed, "nothing to name"


def test_an_index_that_holds_notes_itself_is_searched(own):
    (own[0] / "projects" / SHOP / "memory" / "MEMORY.md").write_text("# Memory\n\nInvoices are printed on Fridays\n", encoding="utf-8")
    assert _names("invoices printed") == ["MEMORY"]


def test_a_memory_moved_by_the_setting_is_searched(own, tmp_path):
    home, add = own
    add("", "moved-note", "Coupons expire at midnight", at=tmp_path / "elsewhere")
    (home / "settings.json").write_text(json.dumps({"autoMemoryDirectory": str(tmp_path / "elsewhere")}), encoding="utf-8")
    assert _names("coupons expire") == ["moved-note"] == _names("coupons expire", project="shop")
    (home / "settings.json").write_text("{broken", encoding="utf-8")
    assert _names("coupons expire") == []


def test_a_moved_memory_belongs_to_all_projects_also_when_asked_from_the_home_folder(own, tmp_path, monkeypatch):
    home, add = own
    add("", "moved-note", "Coupons expire at midnight", at=tmp_path / "elsewhere")
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"autoMemoryDirectory": str(tmp_path / "elsewhere")}), encoding="utf-8")
    monkeypatch.setattr(claude_memory, "claude_dir", lambda _: tmp_path / ".claude")
    assert _label("coupons expire") == [""], "the dashboard's service runs there"


def test_a_damaged_note_does_not_stop_the_search(own):
    folder = own[0] / "projects" / SHOP / "memory"
    (folder / "bad.md").write_bytes(b"---\nname: [\n---\nvoucher \xff rules")
    (folder / "gone.md").symlink_to(folder / "nowhere.md")
    found, unread = claude_memory.find("voucher rules")
    assert [n["name"] for n in found] == ["bad"] and unread == [str(folder / "gone.md")]
    assert "could not be read" in claude_memory.said([], unread)


@pytest.mark.parametrize("line, name", [("created: 2026-02-30", "voucher"), ("tags: " + "[" * 5000, "bad"), ("name: \"\\ud800x\"", "\ufffdx"),
                                        ("name: \"\\ud83d\\ude00\"", "\U0001f600"), ("name: [a, b]", "bad")])
def test_a_note_with_a_strange_head_costs_only_itself(own, ask, line, name):
    folder = own[0] / "projects" / SHOP / "memory"
    head = line if line.startswith("name") else f"name: voucher\n{line}"
    (folder / "bad.md").write_text(f"---\n{head}\n---\nvoucher rules\n", encoding="utf-8")
    assert _names("voucher rules") == [name]
    json.dumps(claude_memory.find("voucher rules")[0], ensure_ascii=False).encode("utf-8")
    assert ask[1]("search", "voucher rules").exit_code == 0 and _names("refund window") == ["refund-window"]


def test_a_file_name_that_is_no_text_costs_only_itself(own):
    folder = own[0] / "projects" / SHOP / "memory"
    (folder / os.fsdecode(b"caf\xe9.md")).write_text("voucher rules", encoding="utf-8")
    (folder / os.fsdecode(b"gone\xe9.md")).symlink_to(folder / "nowhere.md")
    json.dumps(claude_memory.find("voucher rules"), ensure_ascii=False).encode("utf-8")


def test_no_folder_of_claude_is_no_error(monkeypatch, tmp_path):
    monkeypatch.setattr(claude_memory, "claude_dir", lambda _: tmp_path / "none")
    assert claude_memory.find("anything") == ([], [])


def test_both_commands_show_it_and_nothing_is_written(own, ask):
    before = {p: p.read_bytes() for p in own[0].rglob("*") if p.is_file()}
    for args in (("search", "refund window"), ("query", "refund window"), ("query", "refund window", "--mode", "vector")):
        result = ask[1](*args)
        assert result.exit_code == 0, result.output
        assert "Claude's own memory (1)" in result.output and "refund-window.md" in result.output, args
        assert "No matching memories" not in result.output and answer(result.output) == "found"
    assert "Claude's own" not in ask[1]("query", "refund window", "--mode", "graph").output
    assert "No matching memories" in ask[1]("search", "apple pie").output
    assert {p: p.read_bytes() for p in own[0].rglob("*") if p.is_file()} == before


def test_as_many_notes_are_shown_as_were_asked_for(own, ask):
    from ww.memory.mcp_server import search_mem0

    for n in range(8):
        own[1](SHOP, f"zebra-{n}", "Zebra stripes")
    for args, shown in ((("search", "zebra", "--limit", "20"), 8), (("search", "zebra", "--limit", "3"), 3), (("query", "zebra"), 5)):
        assert f"Claude's own memory ({shown})" in ask[1](*args).output, args
    assert (len(search_mem0("zebra", top_k=20)), len(search_mem0("zebra"))) == (8, 5)
    assert "at most 5" in " ".join(ask[1]("query", "--help").output.split())


def test_a_failed_store_still_shows_it_and_is_still_a_failure(ask):
    ask[0].error = RuntimeError("the store is gone")
    result = ask[1]("search", "refund window")
    assert result.exit_code == 1 and "refund-window.md" in result.output and "the store is gone" in result.output


@pytest.fixture
def no_store(ask, monkeypatch):
    from ww.memory.mem0_client import Mem0Client, SearchModelMissing

    def missing(cls):
        raise SearchModelMissing("the model is not on this machine yet")

    monkeypatch.setattr(Mem0Client, "from_config", classmethod(missing))
    return ask[1]


def test_a_missing_store_is_a_notice_when_a_note_was_found(no_store):
    result = no_store("search", "refund window")
    assert result.exit_code == 0, result.output
    assert "refund-window.md" in result.output and "Error" not in result.output
    assert "Only Claude's own memory was searched: the model is not on this machine yet" in result.output


def test_a_missing_store_is_a_failure_when_nothing_was_found(no_store, own):
    result = no_store("search", "apple pie")
    assert result.exit_code == 1 and "mem0 unavailable: the model is not on this machine yet" in result.output
    (own[0] / "projects" / SHOP / "memory" / "gone.md").symlink_to("nowhere.md")
    result = no_store("search", "apple pie")
    assert result.exit_code == 1 and "gone.md" in result.output, "a file that could not be read is no match"


def test_the_server_answers_with_it(ask):
    from ww.memory.mcp_server import handle_request

    def call():
        return handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                               "params": {"name": "search_memory", "arguments": {"query": "refund window"}}})["result"]

    found = json.loads(call()["content"][0]["text"])
    assert [(n["source"], n["name"]) for n in found] == [("claude", "refund-window")]
    ask[0].error = RuntimeError("the store is gone")
    failed = call()
    assert failed["isError"] and "the store is gone" in failed["content"][0]["text"] and "refund-window.md" in failed["content"][0]["text"]


def test_more_days_than_there_were_is_said_without_a_traceback(ask):
    done = ask[1]("search", "refund window", "--days", "99999999999")
    assert done.exit_code == 2 and "36500" in done.output
    assert ask[1]("search", "refund window", "--days", "36500").exit_code == 0
