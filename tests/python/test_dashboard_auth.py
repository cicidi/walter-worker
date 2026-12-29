"""Dashboard password (HTTP Basic Auth) and the refuse-to-expose guard.

The dashboard serves session prompts, file paths and memories, and has
endpoints that change state. With WW_DASHBOARD_PASSWORD set, every
HTTP and WebSocket request must carry the credentials. Listening beyond
loopback without a password is refused outright.
"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
import types

import pytest
from click.testing import CliRunner
from ww.cli import main
from ww.dashboard.app import app
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


def _basic(user: str, password: str) -> dict:
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    monkeypatch.delenv("WW_DASHBOARD_USER", raising=False)
    from ww.dashboard import app as app_module
    app_module._auth_failures.clear()  # wrong-password counts must not leak between tests
    return TestClient(app)


def test_no_password_configured_means_no_prompt(client):
    assert client.get("/").status_code == 200


def test_password_set_rejects_anonymous_with_a_login_prompt(client, monkeypatch):
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
    r = client.get("/")
    assert r.status_code == 401
    assert r.headers["www-authenticate"].startswith("Basic ")
    assert client.get("/api/v2/filters").status_code == 401


def test_wrong_password_and_wrong_user_are_rejected(client, monkeypatch):
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
    assert client.get("/", headers=_basic("coworker", "nope")).status_code == 401
    assert client.get("/", headers=_basic("admin", "s3cret")).status_code == 401
    assert client.get("/", headers={"Authorization": "Basic !!!"}).status_code == 401


def test_right_credentials_pass(client, monkeypatch):
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
    assert client.get("/", headers=_basic("coworker", "s3cret")).status_code == 200
    monkeypatch.setenv("WW_DASHBOARD_USER", "walter")
    assert client.get("/", headers=_basic("walter", "s3cret")).status_code == 200


@pytest.mark.parametrize("password", ["", "s3cret"])
def test_no_websocket_is_offered(client, monkeypatch, password):
    """Browsers let any website open a WebSocket to this machine, so there is none to open."""
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", password)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers=_basic("coworker", password)):
            pass


@pytest.mark.parametrize("host, status", [
    ("localhost:8099", 200), ("127.0.0.1:8099", 200), ("[::1]:8099", 200), ("LOCALHOST", 200),
    ("evil.example:8099", 403), ("localhost.evil.example", 403), ("127.0.0.1.evil.example:8099", 403), ("", 403)])
def test_without_a_password_only_a_local_name_is_answered(client, monkeypatch, host, status):
    """DNS rebinding: a foreign name that points at this machine would let its site read everything."""
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    for path in ("/", "/api/v2/filters", "/docs"):
        assert client.get(path, headers={"host": host}).status_code == status
    r = client.post("/api/evolution/reject/none", headers={"host": host, "X-Coworker-Dashboard": "1"})
    assert r.status_code == (404 if status == 200 else 403)


def test_with_a_password_any_name_is_answered_after_the_login(client, monkeypatch):
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
    assert client.get("/", headers={"host": "my-desktop.lan:8099"}).status_code == 401
    assert client.get("/", headers={"host": "my-desktop.lan:8099", **_basic("coworker", "s3cret")}).status_code == 200


def _password_in_file(monkeypatch, tmp_path, text):
    """A settings file with this text; `text` that is no str is the reference of the password."""
    file = tmp_path / "walter-worker.json"
    file.write_text(text if isinstance(text, str) else json.dumps({"dashboard": {"password": text}}))
    monkeypatch.setenv("WW_CONFIG", str(file))


UNREADABLE = [
    ({"command": "false"}, "exit code 1"), ({"command": ""}, "could not be started"), ({"command": "  "}, "could not be started"),
    ({"command": "true"}, "printed nothing"),
    ({"command": "no-such-program-SECRET"}, "could not be started"), ({"command": "echo 'SECRET"}, "could not be started"),
    ({"command": "sh -c 'sleep 5; echo SECRET'"}, "took longer"), ({"env": "BOARD_PW_NOT_SET"}, "BOARD_PW_NOT_SET is not set"),
    ('{"dashboard": {"password": "SECRET"}}', "never as text"), ('{"dashboard.password": {"env": "X"},}', "is not read")]


@pytest.mark.parametrize("reference, why", UNREADABLE)
def test_a_password_that_cannot_be_read_closes_the_dashboard(client, monkeypatch, tmp_path, reference, why):
    from ww import settings
    monkeypatch.setattr(settings, "SECRET_SECONDS", 0.3, raising=False)
    _password_in_file(monkeypatch, tmp_path, reference)
    for path in ("/", "/api/v2/filters", "/docs", "/static/app.js"):
        for headers in ({"host": "localhost:8099"}, {"host": "evil.example"}, _basic("coworker", ""), _basic("coworker", "None")):
            r = client.get(path, headers=headers)
            assert r.status_code == 503 and why in r.text and "SECRET" not in r.text, (path, headers, r.text)
    r = client.post("/api/evolution/reject/none", headers={"host": "localhost", "X-Coworker-Dashboard": "1"})
    assert r.status_code == 503


def test_a_password_that_cannot_be_read_is_asked_for_again(client, monkeypatch, tmp_path):
    """The command fails only sometimes: closed while it fails, a login when it works, never open."""
    _password_in_file(monkeypatch, tmp_path, {"command": f"cat {tmp_path / 'key'}"})
    assert client.get("/").status_code == 503
    (tmp_path / "key").write_text("s3cret\n")
    assert client.get("/").status_code == 401
    assert client.get("/", headers=_basic("coworker", "s3cret")).status_code == 200
    (tmp_path / "key").unlink()
    assert client.get("/", headers=_basic("coworker", "s3cret")).status_code == 503


def test_a_password_that_cannot_be_read_gives_the_network_no_reason(monkeypatch, tmp_path):
    _password_in_file(monkeypatch, tmp_path, {"env": "BOARD_PW_NOT_SET"})
    r = TestClient(app, base_url="http://192.0.2.7:8099").get("/", headers={"host": "localhost"})
    assert r.status_code == 503 and "BOARD_PW" not in r.text and "ww check" in r.text


@pytest.mark.parametrize("text", [None, "{}", '{"dashboard": {"user": "walter"}}', '{"profile": "work",}'])
def test_without_a_password_the_loopback_use_stays(client, monkeypatch, tmp_path, text):
    if text:
        _password_in_file(monkeypatch, tmp_path, text)
    assert client.get("/", headers={"host": "localhost:8099"}).status_code == 200


async def _status(address: str = "127.0.0.1", host: str = "localhost:8099") -> int:
    """The answer to a request that came in on this address. Not every TestClient can take an IPv6 one."""
    sent = []

    async def receive():
        await asyncio.Event().wait()  # nothing more comes, and nobody hangs up

    async def send(message):
        sent.append(message)

    await app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
               "path": "/", "raw_path": b"/", "query_string": b"", "root_path": "", "headers": [(b"host", host.encode())],
               "client": ("192.0.2.9", 50000), "server": (address, 8099)}, receive, send)
    return sent[0]["status"]


def test_without_a_password_the_network_gets_nothing_under_any_name():
    """Host is written by the one who asks; the address the request came in on is not."""
    for address in ("192.0.2.7", "2001:db8::7"):
        for host in ("localhost:8099", "127.0.0.1", "[::1]", "evil.example"):
            assert asyncio.run(_status(address, host)) == 403
    for address in ("127.0.0.1", "127.0.1.1", "::1"):
        assert asyncio.run(_status(address)) == 200


def test_the_password_is_read_once_for_all_who_wait_and_never_in_the_event_loop(monkeypatch):
    """A slow command must not stop the server, nor may many requests without a login use up its threads."""
    from ww import settings
    running, most, reads = [], [], []

    def slow(name):
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()  # there is one only in the thread of the event loop
        running.append(1)
        most.append(len(running))
        reads.append(name)
        time.sleep(0.5)
        running.pop()
        return "s3cret", ""

    monkeypatch.setattr(settings, "secret_or_why", slow)

    async def crowd():
        first = asyncio.create_task(_status())
        await asyncio.sleep(0.05)
        first.cancel()  # the one who asked first goes away; the others still get their answer
        return await asyncio.gather(*(_status() for _ in range(120)))

    assert asyncio.run(crowd()) == [401] * 120
    assert max(most) == 1 and len(reads) == 1
    assert asyncio.run(_status()) == 401 and len(reads) == 2  # it is not kept


@pytest.fixture
def fake_uvicorn(monkeypatch):
    ran = {}
    mod = types.ModuleType("uvicorn")
    mod.run = lambda app, **kw: ran.update(kw)
    monkeypatch.setitem(sys.modules, "uvicorn", mod)
    return ran


def test_refuses_to_listen_publicly_without_a_password(fake_uvicorn, monkeypatch):
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    r = CliRunner().invoke(main, ["analytics", "dashboard", "--host", "0.0.0.0"])
    assert r.exit_code != 0
    assert "WW_DASHBOARD_PASSWORD" in r.output
    assert fake_uvicorn == {}


def test_listens_publicly_with_a_password(fake_uvicorn, monkeypatch):
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
    r = CliRunner().invoke(main, ["analytics", "dashboard", "--host", "0.0.0.0"])
    assert r.exit_code == 0
    assert fake_uvicorn["host"] == "0.0.0.0"


def test_the_start_takes_the_password_of_the_settings_file(fake_uvicorn, monkeypatch, tmp_path):
    _password_in_file(monkeypatch, tmp_path, {"command": "echo s3cret"})
    r = CliRunner().invoke(main, ["analytics", "dashboard", "--host", "0.0.0.0"])
    assert r.exit_code == 0 and fake_uvicorn["host"] == "0.0.0.0" and "s3cret" not in r.output


@pytest.mark.parametrize("host", ["127.0.0.1", "0.0.0.0"])
def test_the_start_says_why_the_dashboard_is_closed(fake_uvicorn, monkeypatch, tmp_path, host):
    """It starts, so it opens by itself when the password can be read, and `ww check` gets the reason."""
    _password_in_file(monkeypatch, tmp_path, {"env": "BOARD_PW_NOT_SET"})
    r = CliRunner().invoke(main, ["analytics", "dashboard", "--host", host])
    assert r.exit_code == 0 and fake_uvicorn["host"] == host
    assert "closed" in r.output and "BOARD_PW_NOT_SET is not set" in " ".join(r.output.split())


# ── Repeated wrong passwords are locked out ──────────────────────────────────

@pytest.fixture
def clock(monkeypatch):
    """A clock the test moves by hand, and a clean failure record."""
    from ww.dashboard import app as app_module
    now = {"t": 1000.0}
    monkeypatch.setattr(app_module, "_now", lambda: now["t"])
    app_module._auth_failures.clear()
    yield now
    app_module._auth_failures.clear()


def test_too_many_wrong_passwords_lock_the_address_out(client, monkeypatch, clock):
    from ww.dashboard import app as app_module
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
    for _ in range(app_module.AUTH_FAIL_LIMIT):
        assert client.get("/", headers=_basic("coworker", "guess")).status_code == 401

    locked = client.get("/", headers=_basic("coworker", "guess"))
    assert locked.status_code == 429
    assert int(locked.headers["retry-after"]) > 0
    # The right password does not get through either until the lockout ends,
    # so a guesser cannot tell when it has hit the right one.
    assert client.get("/", headers=_basic("coworker", "s3cret")).status_code == 429


def test_the_lockout_ends_after_the_window(client, monkeypatch, clock):
    from ww.dashboard import app as app_module
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
    for _ in range(app_module.AUTH_FAIL_LIMIT):
        client.get("/", headers=_basic("coworker", "guess"))
    assert client.get("/", headers=_basic("coworker", "s3cret")).status_code == 429

    clock["t"] += app_module.AUTH_FAIL_WINDOW + 1

    assert client.get("/", headers=_basic("coworker", "s3cret")).status_code == 200


def test_requests_without_credentials_do_not_count_as_guesses(client, monkeypatch, clock):
    """A browser's first request never carries credentials; it must not lock anyone out."""
    from ww.dashboard import app as app_module
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
    for _ in range(app_module.AUTH_FAIL_LIMIT * 3):
        assert client.get("/").status_code == 401
    assert client.get("/", headers=_basic("coworker", "s3cret")).status_code == 200


def test_a_few_typos_do_not_lock_out(client, monkeypatch, clock):
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
    for _ in range(3):
        client.get("/", headers=_basic("coworker", "typo"))
    assert client.get("/", headers=_basic("coworker", "s3cret")).status_code == 200
