"""The usual forms of keys and passwords, as they stand in prompts, commands and stored tool calls (memory-platform PRD-L)."""
import json
import time

import pytest

from coworker.redact import GONE, redact

PW = "Zq7hunterX9wv"  # made up
LONG = "a1B2" * 9


@pytest.mark.parametrize("text", [
    json.dumps({"command": f'export API_KEY="{PW}"'}),
    json.dumps({"command": f"export API_KEY='{PW}'"}),
    json.dumps({"body": json.dumps({"password": PW})}),
    json.dumps({"a": json.dumps({"b": json.dumps({"password": PW})})}),
    json.dumps({"password": f'ab"{PW}'}),
    f"mysql --password {PW} db", f"mysql --password={PW} db", f"tool --api-key '{PW}'", f"tool --token {PW}",
    f"curl -u bob:{PW} https://x.example", f"curl -s --user bob:{PW} https://x.example",
    f"redis://:{PW}@db/0", f"postgres://bob:Zq7@{PW}@db/x",
    f"Authorization: token {PW}", f"Authorization: Basic {PW}", f"Cookie: a=1; sessionid={PW}",
    f"passphrase: {PW}", f"private_key={PW}", f"pwd={PW}", f":password => '{PW}'", f"**Password:** {PW}", f"password: `{PW}`",
    f"<password>{PW}</password>", f"password=ab12,{PW}", f"password=ab12;{PW}",
    f"密码为{PW}", f"密码 {PW}", f"密碼：{PW}", f"密碼是 {PW}", f"密鑰是{PW}", f"我的 token 是 {PW}", f"尤其是password={PW}", f"password: {PW}=$FOO", f"password: ${PW}", f"我的token是{PW}",
])
def test_a_named_secret_is_taken_out(text):
    assert PW not in redact(text) and GONE in redact(text)


@pytest.mark.parametrize("secret", [
    "npm" + f"_{LONG}", "SG" + f".{LONG}.{LONG}", "xapp" + f"-1-A0-{LONG}", "GOCSPX" + f"-{LONG}", "ya29" + f".{LONG}",
    "123456789" + ":AA" + "a1B2" * 8 + "a", "hooks.slack.com/services/" + f"T000/B000/{LONG}",
    "-----BEGIN PGP " + f"PRIVATE KEY BLOCK-----\n{LONG}\n-----END PGP PRIVATE KEY BLOCK-----",
])
def test_a_key_of_a_known_form_is_taken_out_without_a_name(secret):
    assert LONG[:8] not in redact(f"use {secret} here")


@pytest.mark.parametrize("text", [
    "tokens: 118234", "max_tokens=4096", "cache_read_input_tokens: 90210", '{"output_tokens": 5120}', "tool --max-tokens 4096",
    "token=$GITHUB_TOKEN", "password: ${DB_PASSWORD}", "PWD=/home/me/project", "pwd: ~/project",
    "tests/test_token.py: 12 passed", "docker run -u 1000:1000 x", "https://example.com:8080/a@b", "密码是什么？", "忘记密码 怎么办",
    "尤其是 token 用量很高", "结果也是这样的，token 用了很多", "<subagent_tokens>125235</subagent_tokens>", "contextTokens: 1,234,567",
])
def test_ordinary_text_stays(text):
    assert redact(text) == text


def test_what_stands_around_a_secret_stays():
    assert redact(json.dumps({"command": f'export API_KEY="{PW}" && make'})) == \
        '{"command": "export API_KEY=%s && make"}' % GONE


@pytest.mark.parametrize("piece", ["a", "password", "password ", "token: ", " ", "\\", '\\"', "密码 ", "--token", "curl ", "://", "a:", "<token>", "Cookie:"])
def test_a_long_text_takes_no_long_time(piece):
    start = time.perf_counter()
    redact(piece * (200_000 // len(piece)))
    assert time.perf_counter() - start < 3
