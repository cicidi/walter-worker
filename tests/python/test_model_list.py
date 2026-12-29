"""`ww models` and the list of models (walter-worker-swarm PRD-AS to PRD-AU; TST-CA to TST-CH)."""
from __future__ import annotations

import json
import re
import time

import pytest

from ask_world import LEVELS, model, real_list
from ww import ask_tool, model_list


def rows_of(world, *args):
    said = world.ww("models", "--json", *args)
    return {(r["tool"], f"{r['provider']}/{r['model']}"): r for r in said.json["models"]}


# ── TST-CA ──────────────────────────────────────────────────────────────────


@pytest.fixture
def many(world):
    raw = real_list()
    raw["openai"]["models"] |= {"gpt-image": model(levels=[]), "gpt-5.4": model("gpt", "2026-01-01", status="deprecated"),
                                "gpt-5.3": model("gpt", "2025-10-01", status="deprecated")}
    raw["deepseek"]["models"]["deepseek-odd"] = model(price=None)
    raw["mistral"] = {"env": [], "models": {"mistral-large": model("mistral", "2026-02-02")}}
    world.models(raw)
    world.settings({"ask": {"seats": {"old": "codex:gpt-5.4"}}})
    world.plan("codex", models={"gpt-6.3-astra": LEVELS, "gpt-5.4": LEVELS, "gpt-secret": ["low"]})
    world.plan("opencode", models={"deepseek/deepseek-v4-pro": LEVELS, "deepseek/deepseek-odd": [], "zai-coding-plan/glm-5.4": LEVELS})
    return raw


SHOWN = {("claude", "anthropic/claude-opus-5-6"), ("claude", "anthropic/claude-fable-5-2"), ("codex", "openai/gpt-6.3-astra"), ("codex", "openai/gpt-5.4"),
         ("codex", "openai/gpt-secret"), ("opencode", "deepseek/deepseek-v4-pro"), ("opencode", "deepseek/deepseek-odd"), ("opencode", "zai-coding-plan/glm-5.4")}


def test_what_is_shown_for_each_tool(world, many):
    assert set(rows_of(world)) == SHOWN and all(r["ready"] is True for r in rows_of(world).values())
    lines = world.ww("models").out.splitlines()
    line = next(line for line in lines if line.startswith("gpt-6.3-astra"))
    assert all(part in line for part in ("codex (openai)", "8", "40", "low, medium, high", "2026-12-11", "yes"))
    assert "plan or free" in next(line for line in lines if line.startswith("glm-5.4"))
    assert re.search(r"\b3 models\b.*not shown", lines[-1])
    everything = rows_of(world, "--all")
    assert SHOWN < set(everything) and ("opencode", "mistral/mistral-large") in everything and ("codex", "openai/gpt-image") in everything
    assert ("codex", "openai/gpt-5.3") in everything
    for tool in ("claude", "codex", "opencode"):
        assert set(rows_of(world, "--tool", tool)) == {row for row in SHOWN if row[0] == tool}
        assert {row[0] for row in rows_of(world, "--all", "--tool", tool)} == {tool}
    assert world.ww("models", "--tool", "other").code == 2


STATES = ["missing", "mute", "no login", "off"]


@pytest.mark.parametrize("tool", ["claude", "codex", "opencode"])
@pytest.mark.parametrize("state", STATES)
def test_a_tool_that_is_not_ready(world, many, tool, state, monkeypatch):
    if state == "off" and tool == "claude":
        pytest.skip("llm.provider: off does not hold for Claude Code")
    words = {"missing": "no program", "mute": "did not answer", "no login": "no provider has a login" if tool == "opencode" else "no login", "off": "llm.provider"}[state]
    if state == "missing":
        (world.bin / tool).unlink()
    elif state == "mute":
        monkeypatch.setattr(ask_tool, "CHECK_SECONDS", 1)
        world.plan(tool, hang={"claude": "auth", "codex": "login", "opencode": "models"}[tool])
    elif state == "no login":
        world.plan(tool, login=[] if tool == "opencode" else False)
    else:
        world.settings({"ask": {"seats": {"old": "codex:gpt-5.4"}}, "llm": {"provider": "off"}})
    said = world.ww("models", "--json")
    rows = [r for r in said.json["models"] if r["tool"] == tool]
    assert said.code == 0
    if tool == "opencode":
        assert rows == [] and "OpenCode" in said.err and words in said.err
        assert words in world.ww("models").out
        return
    known = {("codex", "openai/gpt-secret")} if state in ("missing", "off") else set()
    assert {(tool, f"{r['provider']}/{r['model']}") for r in rows} | known >= {row for row in SHOWN if row[0] == tool}
    assert all(r["ready"] is False and words in r["why"] for r in rows)


def test_a_login_that_is_taken_away_is_seen_at_the_next_call(world):
    assert rows_of(world)["claude", "anthropic/claude-opus-5-6"]["ready"] is True
    world.plan("claude", login=False)
    assert "no login" in rows_of(world)["claude", "anthropic/claude-opus-5-6"]["why"]


def test_a_codex_that_is_too_old_or_no_longer_knows_a_setting(world):
    world.plan("codex", models={"gpt-old": LEVELS})
    assert rows_of(world)["codex", "openai/gpt-6.3-astra"]["why"] == "Codex 0.180.0 does not know gpt-6.3-astra; update Codex"
    world.plan("codex", models={"gpt-6.3-astra": LEVELS}, unknown="error: unknown feature `sleep_tool`")
    assert "sleep_tool" in rows_of(world)["codex", "openai/gpt-6.3-astra"]["why"]


# ── TST-CB ──────────────────────────────────────────────────────────────────


def test_the_data_of_the_list(world, many):
    said = world.ww("models", "--json")
    data = said.json
    assert list(data) == ["fetched", "problem", "compared", "new", "gone", "changes_not_shown", "seats", "not_shown", "models"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", data["fetched"]) and data["problem"] == "" and data["not_shown"] == 3
    rows = {r["model"]: r for r in data["models"]}
    assert rows["gpt-6.3-astra"] == {"tool": "codex", "provider": "openai", "model": "gpt-6.3-astra", "price_in": 8, "price_out": 40, "levels": LEVELS,
                                     "released": "2026-12-11", "going_away": False, "ready": True, "why": ""}
    assert rows["glm-5.4"]["price_in"] == 0 and rows["gpt-5.4"]["going_away"] is True
    odd = rows["deepseek-odd"]
    assert (odd["price_in"], odd["price_out"], odd["released"], odd["levels"]) == (None, None, None, [])
    world.settings({"ask": {"off": 5}})
    said = world.ww("models", "--json")
    assert said.code == 0 and all(r["ready"] is None and "ask.off" in r["why"] for r in said.json["models"]) and "ask.off" in said.err
    assert "unknown" in world.ww("models").out


def test_the_data_with_an_old_list_and_without_one(world):
    world.models(real_list(), days=8)
    said = world.ww("models", "--json")
    assert said.code == 0 and said.json["problem"] and "8 days old" in said.err
    world.models(None)
    said = world.ww("models", "--json")
    assert said.code == 1 and said.json["fetched"] is None and said.json["problem"]


# ── TST-CC ──────────────────────────────────────────────────────────────────

DAY = 86400
AGES = [(None, True), (8 * DAY, True), (7 * DAY + 1, True), (7 * DAY - 1, False), (6 * DAY, False)]


@pytest.mark.parametrize("command", [["models"], ["ask"], ["ask", "--check"]])
@pytest.mark.parametrize("opencode", [True, False])
def test_when_the_list_is_fetched(world, list_service, monkeypatch, command, opencode):
    list_service(real_list())
    if not opencode:
        (world.bin / "opencode").unlink()
    at = time.time()
    for age, fetched in AGES:
        world.forget()
        list_service.requests.clear()
        world.models(real_list() if age else None)
        if age:
            file = world.home / ".ww/models.json"
            file.write_text(json.dumps({**json.loads(file.read_text()), "fetched": at}))
        monkeypatch.setattr(model_list, "now", lambda age=age: at + (age or 0))
        args = [*command, *(["astra", "--input", "q.md"] if command[0] == "ask" else []), *(["--out", "out"] if command == ["ask"] else [])]
        assert world.ww(*args).code == 0
        assert len(list_service.requests) == fetched, age
        # OpenCode has a new home folder at every call and so fetches its own list there; nothing of the user's is renewed.
        assert all("--refresh" in s["args"] for s in world.record("opencode", asked=None) if s["args"][:1] == ["models"])


def test_a_refresh_at_once_sends_nothing_about_the_user(world, list_service, monkeypatch):
    import getpass
    import socket

    list_service(real_list())
    monkeypatch.setenv("OPENAI_API_KEY", "ZIRBEL")
    world.models(real_list(), days=1 / 24)
    assert world.ww("models", "--refresh").code == 0
    (request,) = list_service.requests
    held = json.dumps(request)
    assert request["path"] == "/api.json" and "ZIRBEL" not in held and str(world.home) not in held
    assert getpass.getuser() not in held and socket.gethostname() not in held
    assert not {"cookie", "authorization"} & {name.lower() for name in request["headers"]}


# ── TST-CD ──────────────────────────────────────────────────────────────────


def slowly(handler):
    handler.send_response(200)
    handler.end_headers()
    try:
        for _ in range(100):
            handler.wfile.write(b" ")
            handler.wfile.flush()
            time.sleep(0.1)
    except OSError:
        pass


def never(handler):
    time.sleep(5)


def error_page(handler):
    handler.send_error(503)


WITHOUT_OPENAI = {k: v for k, v in real_list().items() if k != "openai"}
BAD = {"refused": None, "no such name": "name", "never answers": never, "slow": slowly, "empty": b"", "error page": error_page, "a page": b"<html>Sorry</html>",
       "without openai": WITHOUT_OPENAI, "openai without a model": {**real_list(), "openai": {"models": {}}}, "cut off": json.dumps(real_list()).encode()[:-90]}


@pytest.mark.parametrize("what", BAD)
def test_a_list_that_cannot_be_fetched_leaves_the_old_one(world, list_service, monkeypatch, what):
    world.models(real_list(), days=8)
    file = world.home / ".ww/models.json"
    before = file.read_bytes()
    monkeypatch.setattr(model_list, "SECONDS", 1)
    if BAD[what] == "name":
        monkeypatch.setattr(model_list, "URL", "http://nothing.invalid/api.json")
    elif BAD[what] is not None:
        list_service(BAD[what])
    started = time.monotonic()
    said = world.ww("models")
    assert time.monotonic() - started < 4
    assert said.code == 0 and "8 days old" in said.err and "could not be fetched: " in said.err and "gpt-6.3-astra" in said.out
    assert world.ask("astra").code == 0 and (world.work / "out/astra.md").exists()
    asked = len(list_service.requests)
    assert world.ww("models").code == 0 and file.read_bytes() == before
    assert BAD[what] in (None, "name") or len(list_service.requests) == asked + 1
    file.unlink()
    assert world.ww("models").code == 1
    assert "cannot be checked" in world.check("opus")[0]["reason"] and world.check("astra")[0]["ok"]


def test_a_refresh_that_is_killed_leaves_the_old_list(world, list_service, monkeypatch):
    world.models(real_list(), days=8)
    file = world.home / ".ww/models.json"
    before = file.read_bytes()
    list_service(real_list())

    def killed(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr("os.replace", killed)
    with pytest.raises(KeyboardInterrupt):
        model_list.get([])
    assert file.read_bytes() == before


def test_entries_that_are_no_models_are_left_out(world, list_service):
    raw = real_list()
    raw["openai"]["models"] |= {"n1": 5, "n2": "text", "": model(), "with space": model(), "bare": {"reasoning_options": [{"type": "effort", "values": ["low"]}]}}
    raw |= {"bad": 5, "worse": {"models": []}, "opencode": {"models": {"lone": {"cost": {"input": "x"}, "release_date": 7, "family": None}}}}
    world.models(None)
    list_service(raw)
    rows = rows_of(world, "--all")
    assert ("codex", "openai/bare") in rows and ("opencode", "opencode/lone") in rows
    assert not {n for _, n in rows} & {"openai/n1", "openai/n2", "openai/", "openai/with space"}


def test_the_fetching_ends_after_half_a_minute():
    assert (model_list.SECONDS, model_list.MAX_AGE, model_list.URL) != () and model_list.MAX_AGE == 7 * DAY and model_list.SECONDS == 30


# ── TST-CE ──────────────────────────────────────────────────────────────────

DAMAGED = {"empty": "", "cut off": '{"fetched": 1, "rows": {"ope', "no json": "hello", "another shape": '[{"rows": 5}]', "shape 2": '{"fetched": "x", "rows": {"openai": 5}}'}


@pytest.mark.parametrize("what", DAMAGED)
@pytest.mark.parametrize("there", [True, False])
def test_a_damaged_list_is_no_list(world, list_service, what, there):
    file = world.home / ".ww/models.json"
    if there:
        list_service(real_list())
    file.write_text(DAMAGED[what])
    said = world.ww("models")
    file.write_text(DAMAGED[what])
    (opus,) = world.check("opus")
    assert (said.code, opus["ok"]) == ((0, True) if there else (1, False))
    assert there or "cannot be checked" in opus["reason"]


def test_no_control_character_of_the_list_is_printed(world, list_service):
    raw = real_list()
    raw["openai"]["models"]["evil\x1b[2J"] = model()
    raw["deep\x07seek"] = {"models": {"x": model()}}
    list_service(raw)
    world.models(None)
    said = world.ww("models", "--all")
    assert said.code == 0 and "\x1b" not in said.out + said.err and "evil" not in said.out
    file = world.home / ".ww/models.json"
    kept = json.loads(file.read_text())
    kept["rows"]["openai"]["evil\x1b[2J"] = kept["rows"]["openai"]["gpt-6.3-astra"]
    kept["new"] = ["openai/evil\x1b[2J"]
    kept["rows"]["openai"]["gpt-6.3-astra"] |= {"levels": ["\x1b[2J"], "released": "\x1b[2J", "family": "\x1b"}
    file.write_text(json.dumps(kept))
    said = world.ww("models", "--all")
    assert said.code in (0, 1) and "\x1b" not in said.out + said.err


def test_two_refreshes_at_once_are_one(world, list_service):
    world.models(real_list(), days=8)
    raw = real_list()
    raw["openai"]["models"]["gpt-7"] = model("gpt", "2026-12-27")

    def after_a_moment(handler):
        time.sleep(0.5)
        body = json.dumps(raw).encode()
        handler.send_response(200)
        handler.send_header("content-length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    list_service(after_a_moment)
    calls = [world.start("ask", "astra", "--input", "q.md", "--out", f"out{n}") for n in (1, 2)]
    said = [call.communicate(timeout=30) for call in calls]
    assert [call.returncode for call in calls] == [0, 0], said
    assert len(list_service.requests) == 1
    data = world.ww("models", "--json").json
    assert (data["new"], data["gone"]) == (["openai/gpt-7"], [])


# ── TST-CF ──────────────────────────────────────────────────────────────────


def test_what_is_new_and_what_is_gone(world, list_service):
    old, new = real_list(), real_list()
    del old["openai"]["models"]["gpt-6.3-astra"]
    old["openai"]["models"]["gpt-6"] = new["openai"]["models"]["gpt-6"] = model()
    old["mistral"], new["mistral"] = {"models": {"m-old": model(), "m-both": model()}}, {"models": {"m-new": model(), "m-both": model()}}
    old["anthropic"]["models"]["claude-old"] = model()
    world.models(old, days=8)
    world.settings({"ask": {"seats": {"mine": "claude:claude-opus-5-6"}, "teams": {"t": {"main": "mine"}}}})
    before = world.settings_file.read_bytes()
    world.plan("opencode", login=["deepseek"])
    list_service(new)
    said = world.ask("astra")
    assert said.code == 0 and "was refreshed" in said.err and "`ww models`" in said.err and len(said.out.splitlines()) == 1
    today = time.strftime("%Y-%m-%d", time.gmtime())
    for _ in range(2):
        shown = world.ww("models").out
        assert re.search(rf"[Nn]ew.*{today}.*openai/gpt-6.3-astra", shown) and re.search(rf"[Gg]one.*{today}.*anthropic/claude-old", shown)
        assert "2 other" in shown and "m-new" not in shown
    shown = world.ww("models", "--all").out
    assert all(name in shown for name in ("openai/gpt-6.3-astra", "anthropic/claude-old", "mistral/m-new", "mistral/m-old"))
    data = world.ww("models", "--json").json
    assert data["compared"] == data["fetched"] and (data["new"], data["gone"], data["changes_not_shown"]) == (
        ["openai/gpt-6.3-astra"], ["anthropic/claude-old"], 2)
    world.plan("opencode", login=["deepseek", "mistral"], models={"deepseek/deepseek-v4-pro": LEVELS, "mistral/m-new": [], "mistral/m-both": []})
    data = world.ww("models", "--json").json
    assert data["new"] == ["mistral/m-new", "openai/gpt-6.3-astra"] and data["changes_not_shown"] == 0
    assert world.settings_file.read_bytes() == before


def test_the_first_list_is_compared_with_nothing(world, list_service):
    world.models(None)
    list_service(real_list())
    data = world.ww("models", "--json").json
    assert (data["compared"], data["new"], data["gone"], data["changes_not_shown"]) == (None, [], [], 0)


# ── TST-CG ──────────────────────────────────────────────────────────────────


def test_a_seat_whose_model_is_gone_or_going_away(world, list_service):
    before = real_list()
    before["anthropic"]["models"]["claude-opus-5-5"] = model("claude-opus", "2026-10-01")
    before["openai"]["models"] |= {"gpt-5.4": model("gpt", "2026-01-01"), "gpt-5.5": model("gpt", "2026-04-01")}
    after = json.loads(json.dumps(before))
    del after["anthropic"]["models"]["claude-opus-5-5"]
    after["openai"]["models"]["gpt-5.4"]["status"] = "deprecated"
    seats = {"old": "codex:gpt-5.4", "lost": "claude:claude-opus-5-5", "never": "claude:claude-opus-9"}
    world.settings({"ask": {"seats": seats}})
    world.plan("codex", models={"gpt-6.3-astra": LEVELS, "gpt-5.4": LEVELS})
    world.models(before, days=8)
    list_service(after)
    for again in range(3):
        assert world.ww("models", *(["--refresh"] if again else [])).code == 0
        data = world.ww("models", "--json").json
        assert data["seats"] == [{"seat": "old", "model": "openai/gpt-5.4", "state": "going away", "newest": "openai/gpt-5.5"},
                                 {"seat": "lost", "model": "anthropic/claude-opus-5-5", "state": "gone", "newest": "anthropic/claude-opus-5-6"}]
        shown = world.ww("models").out
        assert "going away; the newest of its family is openai/gpt-5.5" in shown and "gone from the list" in shown and "claude-opus-5-6" in shown
        old, lost, never = world.check("old", "lost", "never")
        assert old["ok"] and "openai/gpt-5.5" in old["notes"][0]
        assert not lost["ok"] and "gone" in lost["reason"] and "claude-opus-5-6" in lost["reason"]
        assert not never["ok"] and "no such model" in never["reason"] and "gone" not in never["reason"]
        world.forget()
        said = world.ask("old", "lost")
        assert said.code == 1 and "openai/gpt-5.5" in said.err and "claude-opus-5-6" in said.out and (world.work / "out/old.md").exists()
    world.settings({"ask": {"seats": seats, "off": ["claude-opus-5-6"]}})
    assert "switched off" in world.check("lost")[0]["reason"] and "claude-opus-5-6" in world.check("lost")[0]["reason"]
    world.settings({"ask": {"seats": seats}})
    list_service(before)
    assert world.ww("models", "--refresh").code == 0
    assert world.check("lost")[0]["ok"] and world.ww("models", "--json").json["seats"] == []
    list_service(after)
    assert world.ww("models", "--refresh").code == 0
    del seats["lost"]
    world.settings({"ask": {"seats": seats}})
    assert [s["seat"] for s in world.ww("models", "--json").json["seats"]] == ["old"]


def test_a_broken_seat_does_not_lose_the_family_of_a_gone_model(world, list_service):
    before = real_list()
    before["anthropic"]["models"]["claude-opus-5-5"] = model("claude-opus", "2026-10-01")
    world.models(before, days=8)
    list_service(real_list())
    good = {"lost": "claude:claude-opus-5-5"}
    world.settings({"ask": {"seats": {**good, "bad": "nothing"}}})
    said = world.ww("models")
    assert said.code == 0 and "bad" in said.err
    world.settings({"ask": {"seats": good}})
    assert "gone" in world.check("lost")[0]["reason"]


# ── TST-CH ──────────────────────────────────────────────────────────────────


def old(family="f"):
    return model(family, "2026-01-01", status="deprecated")


FAMILIES = {
    "of two dates the later": ("m-1", {"m-1": old(), "m-2": model("f", "2026-02-01"), "m-3": model("f", "2026-03-01")}, "m-3"),
    "not one that goes away": ("m-1", {"m-1": old(), "m-2": model("f", "2026-02-01"), "m-3": model("f", "2026-03-01", status="deprecated")}, "m-2"),
    "no special form": ("gpt-5-luna", {"gpt-5-luna": old(), "gpt-6-luna": model("f", "2026-02-01"), "gpt-6-luna-healthcare": model("f", "2026-03-01")}, "gpt-6-luna"),
    "a number is none": ("claude-opus-4", {"claude-opus-4": old(), "claude-opus-5": model("f", "2026-02-01"), "claude-opus-5-6": model("f", "2026-03-01")}, "claude-opus-5-6"),
    "of one date the shorter": ("m-1", {"m-1": old(), "m-2x": model("f", "2026-02-01"), "m-9": model("f", "2026-02-01")}, "m-9"),
    "then the alphabet": ("m-1", {"m-1": old(), "m-3": model("f", "2026-02-01"), "m-2": model("f", "2026-02-01")}, "m-2"),
    "its own provider": ("m-1", {"m-1": old(), "m-2": model("f", "2026-02-01")}, "m-2"),
    "one with a date": ("m-1", {"m-1": old(), "m-0": model("f"), "m-20": model("f", "2025-02-01")}, "m-20"),
    "no family": ("m-1", {"m-1": old(""), "m-2": model("", "2026-02-01")}, ""), "alone": ("m-1", {"m-1": old(), "m-2": model("g", "2026-02-01")}, ""),
}


@pytest.mark.parametrize("what", FAMILIES)
def test_the_newest_of_a_family(world, what):
    name, models, newest = FAMILIES[what]
    raw = real_list()
    raw["openai"]["models"] = models
    raw["other"] = {"models": {"m-99": model("f", "2027-01-01")}}
    world.models(raw)
    world.plan("codex", models={name: LEVELS})
    (note,) = world.check(f"codex:{name}")[0]["notes"]
    assert note.endswith(f"the newest of its family is openai/{newest}" if newest else "no newer model of its family was found")
