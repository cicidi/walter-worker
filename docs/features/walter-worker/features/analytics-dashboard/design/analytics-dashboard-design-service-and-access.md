---
feature: analytics-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Dashboard — Design: service and access

This is a part of the [analytics dashboard design](analytics-dashboard-design.md) (file `analytics-dashboard-design.md`). It describes how the dashboard is started, which address and port it listens on, how the optional password and its lockout work, and what the service file does. Everything here was merged after commit `634adf1`, the commit the entry file was written from, and is stated as the code is at commit `aee499f`.

**Identifiers in this part start at `BA`.** Another session is rewriting the entry files of this folder for tracker ticket 16 and continues their identifier sequence (`DSGN-F`, `QUES-K`, and so on). To avoid giving two things the same identifier, every new identifier in the part files written on 2026-12-12 uses a two-letter block: `PRD-BA`, `DSGN-BA`, `ARD-BA`, `IMPL-BA`, `TST-BA`, `QUES-BA`, and onward. An identifier with one letter, such as PRD-F or QUES-G, refers to the entry files.

The requirements are PRD-BA, PRD-BB, and PRD-BC in the [PRD part](../prd/analytics-dashboard-prd-findings-and-access.md). The pages are in the [pages part](analytics-dashboard-design-pages.md) and the endpoints in the [endpoints part](analytics-dashboard-design-endpoints.md).

Every statement below was read from these files at commit `aee499f`: `src/coworker/cli_analytics.py`, `src/coworker/dashboard/app.py`, `setup/dashboard/coworker-dashboard.service`, `tests/python/test_dashboard_auth.py`, and `tests/python/test_cli.py`. The dashboard was not started to write this document.

## Terms

| Term | Meaning |
|---|---|
| Loopback | The network address of the machine itself: `127.0.0.1`, `::1`, or the name `localhost`. A program that listens only on loopback cannot be reached from another machine. |
| Bind | To tell the operating system which address and port a server listens on. |
| HTTP Basic Auth | A standard login scheme in which the browser sends a user name and a password with every request, in the `Authorization` header. The browser shows its own login box when the server answers with status 401. |
| Lockout | A period in which the server refuses every request from one address, whatever the request carries. |
| systemd user unit | A file that tells systemd, the Linux service manager, how to run a program as a background service of one user, without administrator rights. |
| Drop-in | A small extra file that overrides single lines of a systemd unit without editing the unit itself. |

## DSGN-BA: The start command, the address, and the port

This section implements PRD-BA. It replaces what the entry file's DSGN-A says about the port and about the warning for other hosts.

The dashboard is started with `coworker analytics dashboard`. The command has three options.

| Option | Default | Meaning |
|---|---|---|
| `--port` | `8099` | The port to listen on. Before PR #30 (commit `7e545bf`) the default was 8080. |
| `--host` | `127.0.0.1` | The address to bind. The default is loopback. |
| `--db PATH` | none | Read this analytics database for this run instead of the default one. |

The command decides whether it may start from the host and the password.

| Host | Password set | Result |
|---|---|---|
| `127.0.0.1`, `::1`, or `localhost` | no | Starts. No login is asked for. |
| `127.0.0.1`, `::1`, or `localhost` | yes | Starts. Every request needs the login (DSGN-BB). |
| any other address, for example `0.0.0.0` | no | Does not start. It prints `Refusing to listen on <host> without a password` with the names of the two environment variables, and exits with status 2. |
| any other address | yes | Starts. It prints a warning that the password is visible on untrusted networks, because the dashboard speaks plain HTTP. |

"Password set" means that the environment variable `COWORKER_DASHBOARD_PASSWORD` is not empty when the command runs. On start the command prints the address as `Dashboard: http://localhost:<port>` for the two numeric loopback addresses, and with the given host otherwise.

With `--db`, the command sets the environment variable `COWORKER_ANALYTICS_DB` for the time the server runs and puts the earlier value back when the server stops.

The tests are `test_analytics_dashboard_default_port_is_8099`, `test_the_default_host_is_loopback`, `test_an_explicit_host_is_honoured_and_warned_about`, `test_analytics_dashboard_with_db`, and `test_analytics_dashboard_restores_previous_db` in `tests/python/test_cli.py`, and `test_refuses_to_listen_publicly_without_a_password` and `test_listens_publicly_with_a_password` in `tests/python/test_dashboard_auth.py`.

One message is wrong in one case. For `--host localhost` the command prints the warning line `Listening on localhost with a password`, also when no password is set, because the warning is printed for every host other than the two numeric loopback addresses (QUES-BD).

## DSGN-BB: The optional password

This section implements the first half of PRD-BB.

The login is off by default. It is on when the environment variable `COWORKER_DASHBOARD_PASSWORD` is not empty. The user name is the value of `COWORKER_DASHBOARD_USER`, or `coworker` when that variable is not set. The server reads both variables on every request. They belong to the running process, so changing the password means restarting the process with the new value.

**Where the password is stored.** walter-worker does not store the password anywhere. It exists only in the environment of the dashboard process. When the dashboard runs as the service of DSGN-BD, systemd reads the variable from the file `~/.zshrc.secrets`, which holds plain `KEY=value` lines and is the user's own file. No code at `aee499f` writes the password to that file, hashes it, or checks its strength.

**What needs the login.** When the login is on, it covers every request the server receives: every page file, every `/api` address, the automatic API description pages `/docs` and `/openapi.json`, and the WebSocket address `/ws`.

**What the server answers.**

| Request | Answer |
|---|---|
| No `Authorization` header | Status 401 with the header `WWW-Authenticate: Basic realm="coworker dashboard", charset="UTF-8"` and the text `Authentication required`. The browser then shows its login box. |
| Wrong user name or wrong password | The same 401 answer. The failure is counted for the lockout (DSGN-BC). |
| Right user name and password | The request is served. |
| A WebSocket connection without the right login | The connection is closed with code 1008. |

The server compares the user name and the password each in constant time and always compares both, so the time an answer takes does not reveal which of the two was wrong.

The tests are `test_no_password_configured_means_no_prompt`, `test_password_set_rejects_anonymous_with_a_login_prompt`, `test_wrong_password_and_wrong_user_are_rejected`, `test_right_credentials_pass`, and `test_websocket_needs_credentials_too` in `tests/python/test_dashboard_auth.py`. The test setup removes both variables from the environment before every test (`tests/conftest.py`, PR #47, commit `742985a`), because a password in the developer's shell had made 49 tests fail with status 401.

**Limits.** The password travels with every request and is only encoded, not encrypted, so on a network it can be read unless the connection itself is protected. The dashboard offers no encrypted connection of its own. The service file's comment recommends a private network (VPN) or a proxy that adds encryption (QUES-BB).

## DSGN-BC: The lockout after wrong passwords

This section implements the second half of PRD-BB. It was added by PR #34 (commit `7891f52`).

The rule has two numbers: 10 failures and 300 seconds.

1. A failure is a request that carries an `Authorization` header and does not have the right user name and password. A request without that header is not a failure. A browser's first request never carries a login, so it must not count.
2. The server keeps the times of the failures of each client address for 300 seconds.
3. While an address has 10 or more failures inside the last 300 seconds, the server answers every request from that address with status 429, the text `Too many wrong passwords. Try again later.`, and a `Retry-After` header with the number of seconds left. This also applies to a request with the right password, so that someone who guesses cannot tell when a guess was right. A WebSocket connection from that address is closed with code 1008.
4. The lockout ends when the oldest of the counted failures is 300 seconds old. Requests during the lockout are not counted as new failures, so the lockout does not extend itself.

The tests are `test_too_many_wrong_passwords_lock_the_address_out`, `test_the_lockout_ends_after_the_window`, `test_requests_without_credentials_do_not_count_as_guesses`, and `test_a_few_typos_do_not_lock_out` in `tests/python/test_dashboard_auth.py`.

**Boundaries.** The failure times are kept in the memory of the server process and are measured with a clock that only that process has. A restart of the dashboard clears every lockout. The address is the one the connection comes from. Inference, not shown by a test: when the dashboard runs behind a proxy, every user arrives from the proxy's address and shares one counter, so one person's wrong passwords lock everyone out (QUES-BC). When more than 10,000 addresses have failures on record, the server drops the addresses whose last failure is older than 300 seconds, so the record cannot grow without limit.

## DSGN-BD: The service file

This section implements PRD-BC. It was added by PR #30 (commit `7e545bf`) and its comments were extended by PR #34 (commit `7891f52`).

The file `setup/dashboard/coworker-dashboard.service` is a systemd user unit. It runs the dashboard as a background service of the user, outside any AI coding session, so closing a session does not stop the dashboard. The unit does the following.

| Line of the unit | What it does |
|---|---|
| `ExecStart=%h/.local/bin/coworker analytics dashboard --host 127.0.0.1 --port 8099` | Starts the dashboard on loopback, port 8099. `%h` is the user's home folder. |
| `EnvironmentFile=-%h/.zshrc.secrets` | Loads environment variables from `~/.zshrc.secrets`. The leading `-` makes the file optional. This is where the dashboard password and the API key that the lesson store needs come from. |
| `Environment=COWORKER_QDRANT_URL=http://localhost:6333` | Makes the dashboard read the lesson store through the Qdrant server on port 6333 instead of opening the store's files itself, so the dashboard never holds the lock on those files. Qdrant is the database that holds the stored lessons. |
| `Wants=coworker-qdrant.service` and `After=network.target coworker-qdrant.service` | Asks systemd to start the Qdrant service too, and to start the dashboard after it. The dashboard still starts when Qdrant is missing. |
| `Restart=on-failure` and `RestartSec=5` | Restarts the dashboard five seconds after it ends with an error. |
| `WantedBy=default.target` | When the unit is enabled, starts it with the user's systemd session. |

**How it is installed.** The installer does not install this unit. The comment at the top of the file gives the two commands the user runs by hand: copy the file to `~/.config/systemd/user/`, then run `systemctl --user daemon-reload` and `systemctl --user enable --now coworker-dashboard`. Three other places read or use the unit once it is installed: the `coworker check` command reads the port from the installed unit and its drop-ins, the upgrade skill restarts the service when it is enabled, and the dashboard skill tells the agent to open the address of a running service instead of starting a second dashboard. Whether the service starts at boot before the user logs in depends on a systemd setting called lingering; no file in the repository sets or mentions it, so that is UNKNOWN (QUES-BE).

**Two documented changes, each made with a drop-in.** The file's comments describe them; no code applies them.

- Access from another machine: put `COWORKER_DASHBOARD_PASSWORD=...` into `~/.zshrc.secrets`, and override the start line with `--host 0.0.0.0`. The login user is `coworker`. Without the password the start command refuses (DSGN-BA).
- A copy of the code that is separate from the working checkout: clone the `master` branch to `~/.coworker/deploy/walter-worker`, point `PYTHONPATH` at its `src` folder, and add a line that runs `git pull --ff-only` before every start. The comment gives the reason: with the usual editable installation the service runs whatever branch is checked out in the working folder, so a half-finished branch goes live at the next restart. The pull line is written so that the service still starts when the network is down.

No test covers the unit file. `tests/python/test_cli.py` and `tests/python/test_dashboard_auth.py` cover only the start command it calls.

## DSGN-BE: What the password does and does not change for write requests

The entry file's write guard is unchanged at `aee499f`: every request that changes something must carry the header `X-Coworker-Dashboard: 1`, and the server answers 403 without it. One address was added under the same guard, the rule switch of the [endpoints part](analytics-dashboard-design-endpoints.md) (DSGN-BN).

The entry file's open questions QUES-G (the server does not check the `Host` header) and QUES-H (the WebSocket does not check where a connection comes from) are still open in the code at `aee499f`. When a password is set, both the page and the WebSocket need the login, which narrows both gaps. When no password is set, which is the default, nothing changed.

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-BB | Should the dashboard offer an encrypted connection, or refuse a non-loopback bind unless one is in front of it? | Open. With a password the dashboard listens on any address over plain HTTP; the start command prints a warning and the unit file recommends a VPN or a proxy. | cicidi | no |
| QUES-BC | Should the lockout count per user or per forwarded address when the dashboard runs behind a proxy? | Open. The lockout counts per connection address. Inference: behind a proxy all users share one counter. No proxy setup is documented or tested. | cicidi | no |
| QUES-BD | Should `--host localhost` without a password print the line `Listening on localhost with a password`? | Open; this is a wrong message, not a wrong behaviour. The warning is printed for every host except `127.0.0.1` and `::1`, and `localhost` is allowed without a password. | cicidi | no |
| QUES-BE | Should the installer install and enable the service unit, and should the service start at boot before login? | Open. At `aee499f` the user installs the unit by hand. Whether lingering is enabled on the owner's machine is UNKNOWN; ask the owner to run `loginctl show-user $USER -p Linger`. | cicidi | no |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-BA to DSGN-BE for PRs #30, #34, and #47, and QUES-BB to QUES-BE |
