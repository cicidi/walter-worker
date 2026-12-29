"""Keys in a text, and what keeps a tool out (walter-worker-swarm PRD-AQ; TST-BU to TST-BX)."""
from __future__ import annotations

import json

import pytest

from ask_world import real_list

TOOLS = {"claude": "opus", "codex": "astra", "opencode": "deepseek"}
MARK = "[已删除]"
KEY = "sk-" + "abcdefghij" * 2


def letters(n: int, start: int = 0) -> str:
    """Invented key characters, different for each start."""
    return "".join("aB3dE5gH7jK9mN2pQ4rS6tU8vW"[(start * 7 + k * 5) % 26] for k in range(n))


#: What a key begins with, and how many characters follow at least (the table of PRD-AQ). Put together here, so that no search takes this file for a leak.
BEGINS = {"sk-": 16, **{f"gh{c}_": 20 for c in "pousr"}, "github" + "_pat_": 20, "glpat-": 16, "AIza": 30, "GOCSPX-": 20, "ya29.": 20,
          **{f"xox{c}-": 10 for c in "abeoprs"}, "xapp-": 10, **{f"{c}k_{w}_": 10 for c in "sr" for w in ("live", "test")}, "hf_": 20, "npm_": 20}
FIXED = {"AKIA": 16, "ASIA": 16}


def forms() -> list[tuple[str, str]]:
    """Each secret with the line it stands in."""
    n, found = 0, []

    def add(line: str, length: int, begins: str = "", whole: str = "") -> None:
        nonlocal n
        n += 1
        secret = whole or begins + letters(length, n)
        found.append((secret, line.replace("@@", secret)))

    for begins, length in BEGINS.items():
        add("use @@ now", length, begins)
    for begins, length in FIXED.items():
        add("use @@ now", 0, whole=begins + letters(length, n).upper())
    add("use @@ now", 0, whole=f"SG.{letters(16, 91)}.{letters(16, 92)}")
    add("post to https://@@ now", 0, whole=f"hooks.slack.com/services/{letters(22, 93)}")
    add("use @@ now", 0, whole=f"123456789:{letters(35, 94)}")
    add("use @@ now", 0, whole=f"eyJ{letters(12, 95)}.eyJ{letters(12, 96)}.{letters(12, 97)}")
    words = ("password", "passwd", "passphrase", "secret", "token", "credential", *(f"{w}{sep}key" for w in ("api", "access", "private") for sep in ("_", "-", "")))
    for word in words:
        add(f"{word} = @@", 8)
    for line in ("pwd=@@", "密码：@@", "密钥是@@", "口令为@@", "DB_PASSWORD=@@", "the token is @@", "secret => @@", "run --password @@ now", "<password>@@</password>",
                 "Bearer @@", "Basic @@", "Cookie: @@", "postgres://boat:@@@db.example.com/shop", "curl -u boat:@@ https://example.com"):
        add(line, 12)
    add("Authorization: token @@", 9)
    return found


def one_short() -> list[str]:
    """For each form with a least length, a value that is one character shorter, in a line without a name that says secret."""
    held = [f"use {begins}{letters(length - 1, 200 + n)} now" for n, (begins, length) in enumerate({**BEGINS, **FIXED}.items())]
    return [*held, "password=abc", f"Bearer {letters(11, 300)}"]


def test_one_secret_of_each_form_reaches_no_program(world):  # TST-BU
    lines, wanted = [], []
    closed = "-----BEGIN PRIVATE KEY-----\n" + letters(40, 400) + "\n-----END PRIVATE KEY-----"
    secrets = [(letters(40, 400), closed), *forms()]
    for n, (_, line) in enumerate(secrets):
        lines += [f"ordinary line {n}", line]
        wanted.append(sum(1 + held.count("\n") for held in lines[:-1]) + 1)
    text = "\n".join([*lines, *one_short(), "the end\n"])
    (world.work / "q.md").write_text(text, encoding="utf-8")
    checked = world.ww("ask", "--check", *TOOLS.values(), "--input", "q.md")
    assert checked.code == 0 and world.record() == []
    said = world.ask(*TOOLS.values())
    assert said.code == 0, said.err
    places = world.facts()["replaced"]
    assert [p["line"] for p in places] == wanted
    sentence = f"{len(secrets)} places of the text replaced"
    assert sentence in said.err and sentence in checked.out
    assert all(f"line {p['line']} ({p['kind']})" in said.err and f"line {p['line']} ({p['kind']})" in checked.out for p in places)
    wished = text.replace(closed, MARK)
    for secret, line in secrets[1:]:
        wished = wished.replace(line, line.replace(secret, MARK))
    everything = said.out + said.err + checked.out + checked.err + json.dumps(world.facts(), ensure_ascii=False)
    for tool in TOOLS:
        (start,) = world.record(tool)
        assert start["text"].decode() == wished
        everything += json.dumps([start["args"], start["env"], start["files"]])
    assert [secret for secret, _ in secrets if secret in everything] == []
    assert list(world.tmp.iterdir()) == []


def test_ordinary_sentences_arrive_unchanged(world):  # TST-BV
    page = ("The token is refreshed every hour\n--token-budget 4000\nmax_tokens: 4000\nBearer tokens are sent in a header\nBasic auth is enough here\n"
            "$DB_PASSWORD\nthe password is hunter\n密码是每小时更新一次的\n密码为空时登录失败\n-----BEGIN PRIVATE KEY-----\nis how such a file begins.\nThen come the lines.\n")
    (world.work / "q.md").write_text(page, encoding="utf-8")
    assert world.ask("astra").code == 0
    assert world.record("codex")[0]["text"].decode() == page and world.facts()["replaced"] == []
    keys = ["MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7" + c * 12 for c in "abc"]
    after = "These sentences come after it.\nAnd so does this one.\n"
    (world.work / "q.md").write_text("\n".join(["-----BEGIN PRIVATE KEY-----", *keys, after]))
    assert world.ask("astra", out="out2").code == 0
    got = world.record("codex")[1]["text"].decode()
    assert got.endswith(after) and MARK in got and not any(key in got for key in keys) and "BEGIN" not in got


@pytest.mark.parametrize("words", [f"Wrong key: {KEY} was refused", "x" * 279 + f" the key {KEY} " + "y" * 700])
@pytest.mark.parametrize("tool", TOOLS)
def test_what_a_tool_says_is_shown_without_keys(world, tool, words):  # TST-BW
    world.plan(tool, reply={"error": words})
    said = world.ask(TOOLS[tool])
    (seat,) = world.facts()["seats"]
    assert said.code == 1 and len(seat["reason"]) <= 300 and (MARK in seat["reason"] or len(words) > 300)
    world.plan(tool, mute=words)
    checked = world.ww("ask", "--check", "--json", TOOLS[tool])
    assert checked.code == 2 and len(checked.json[0]["reason"]) <= 300
    everything = said.out + said.err + seat["reason"] + checked.out + checked.err
    assert KEY not in everything and KEY[:8] not in everything


def test_an_answer_that_looks_like_a_key_is_left_as_it_is(world):  # TST-BW
    world.plan("codex", reply={"pieces": [f"An example is {KEY}."]})
    assert world.ask("astra").code == 0 and (world.work / "out/astra.md").read_text() == f"An example is {KEY}."


def test_llm_provider_off_keeps_codex_and_opencode_out(world, list_service):  # TST-BX
    list_service(real_list())
    for off, opus in (([], True), (["anthropic"], False)):
        world.settings({"llm": {"provider": "off"}, "ask": {"off": off}})
        world.models(real_list(), days=8)
        world.forget()
        list_service.requests.clear()
        said = world.ask("opus", "astra", "glm")
        assert said.code == (1 if opus else 2) and (world.work / "out").exists() is opus
        for name in ("astra", "glm"):
            assert f"{name}: not asked, llm.provider is off" in said.out
        assert len(list_service.requests) == 1
        world.models(real_list(), days=8)
        shown = world.ww("models", "--json")
        assert shown.code == 0 and len(list_service.requests) == 2
        rows = shown.json["models"]
        assert {r["tool"] for r in rows} == {"claude", "codex"}
        assert all("llm.provider" in r["why"] and r["ready"] is False for r in rows if r["tool"] == "codex")
        assert "OpenCode" in shown.err and "llm.provider" in shown.err
        assert world.record("codex", asked=None) == world.record("opencode", asked=None) == []
        assert bool(world.record("claude", asked=None)) is opus
