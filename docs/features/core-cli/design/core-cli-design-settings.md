---
feature: core-cli
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Core CLI — Design: the settings file

This is a part of the [core CLI design](core-cli-design.md). It meets the [PRD part on the settings file](../prd/core-cli-prd-settings.md). Clauses continue from the entry file, which ends at DSGN-J. DSGN-K was DSGN-M of install-and-uninstall until 2026-12-25. What is planned for the file and its page is in [another part](core-cli-design-settings-page.md); this part says what is built.

## Design

### DSGN-K One settings file

This implements PRD-O, PRD-P and PRD-Q.

Every setting can be written in `~/.ww/walter-worker.json` (install-and-uninstall ARD-X). The file is optional: without it every setting has its default or the value set in its older place. `WW_CONFIG` names another file, which the tests use. The code is `src/ww/settings.py`.

For one setting, the first place that has a value wins:

| Order | Place | Notes |
|---|---|---|
| 1 | its environment variable | for one run; an empty variable counts as unset |
| 2 | `<project>/.ww/walter-worker.json` | only in a catalog project or a worktree of one, and never for a setting marked "user file only" |
| 3 | `~/.ww/walter-worker.json` | the user's file |
| 4 | the place it had before | the `cloud_llm` and `tracker_repo` options (install-and-uninstall DSGN-C), `sdd_scope` in `coworker.yaml`, the marker files `~/.ww/notify-off` and `feature-notes/off` |
| 5 | the default | |

The tracker keeps the order of install-and-uninstall DSGN-E, in which a project's places come before the machine's: the project's settings file, the project's `tracker:` line, the user's settings file, the global `tracker:` line, the `tracker_repo` option, then the local folder (`src/ww/tracker.py` `resolve`).

The sections, with the settings a project's file may also set in bold:

| Section | Settings |
|---|---|
| top level | `profile`: `work` (default) or `personal` |
| `llm` | `provider` (`claude`, or `off`: never a cloud model through an API; Claude is still asked), `model`, `timeout` (seconds for one answer, 1 to 3600; 120 by default), `fallback` (the `cloud_llm` values), `base_url`, `auth` |
| `tracker` | **`type`**, **`project`** |
| `session.storage` | `type` (`sqlite` only), `path` |
| `memory` | `qdrant_url`, `telemetry`, **`skill_threshold`** (1 to 1000), **`feature_notes`**, `capture` |
| `skills` | **`auto_apply`**, `rules_file`, `dir`, `flags_file` |
| `hooks` | `sdd_scope`, **`feature_gate`**, `feature_gate_skip`, `notify`, `auto_handoff`, `peers`, `rules_file` |
| `dashboard` | `user`, `password`, `web_dir`, `projects_root` |
| `output` | `language`: the language of the text a model writes for the user, such as `English` or `Simplified Chinese`; empty by default, which means the language of the user's messages |
| `ask` | `seats`, **`teams`**, **`team`**, `off`: which models `ww ask` knows by a short name, which of them have which role, and which are never asked |
| `statusline` | `github`: whether the status bar asks GitHub for the pull request of the branch |
| `check` | `tests_checkout`: a walter-worker source checkout whose lint and tests are run twice a day (install-and-uninstall DSGN-G); empty by default |

**Secrets** (`llm.auth`, `dashboard.password`) are never text in the file, except the key of the stand-in ([ARD-AC](../decision-history/core-cli-decision-history-02-settings-page.md#ard-ac)). A secret is a reference: `{"env": "NAME"}` names an environment variable, `{"command": "..."}` a command whose output is the secret; it gets no input. `ww config show` prints the reference and whether the variable is set, never the value. A plain string is refused (`tests/python/test_settings.py`). Who needs to know whether a secret is missing or only cannot be read asks `settings.secret_or_why`, which gives the reason; the dashboard closes then (web-dashboard DSGN-A).

`llm.auth` also takes `{"text": ...}` and `{"path": ...}`, with the limits of [DSGN-Z](core-cli-design-secrets.md#dsgn-z); `ww config set` refuses both (`tests/python/test_secret_text.py`).

**Commands.** `ww config show` lists every setting, its value and where the value came from, and names each setting in a file whose value was not used, with what it takes; the value itself is not repeated, because it can be a key in the wrong place; `--json` gives the same as JSON. `ww config get KEY` prints one value. `ww config set KEY VALUE` writes one setting into the user's file and keeps the rest; a file that is not valid JSON is left as it is. A change that opens or sends something is asked about first; without a terminal it needs `--yes` ([DSGN-W](core-cli-design-settings-page.md#dsgn-w)). A settings file that is a link stays a link; one that leads nowhere is not followed.

**A change does not get lost.** Whoever changes the user's file holds a lock from reading it to writing it (`settings.py`, `alone`). The lock lies beside the file that all links lead to, so two names of one file have one lock. A command waits 30 seconds for it and says so, as for the project catalog; a page waits 2 seconds and is refused. A caller can hand over the value that it saw, and is refused when the setting has another one by now. Before each change but the very first, the file is copied under the label `config`; the last 20 copies stay, and `ww restore config` brings the last one back under the same lock. A refused change, and one that changes nothing, make no copy. `to_default` takes a setting out of the file. For `llm.fallback`, `hooks.sdd_scope`, `hooks.notify` and `memory.feature_notes` it writes the default instead, because an older `ww` asks their older place when the file does not name them.

**Forms.** A setting can stand in its section or under its dotted name, `{"hooks.notify": false}`; `config set` replaces either form. A list may be written as text with commas between the names. `ask.seats` and `ask.teams` are JSON objects; `config set` checks what is in them and replaces the whole object in the user's file.

**Put together by name.** `ask.seats` and `ask.teams` are the only settings for which the first place does not win as a whole. Each name in them is looked up by itself, in the order above, so the names that come with walter-worker stay when the user adds one.

**On and off.** An on/off setting accepts true, on, yes, 1, false, off, no and 0; any other word is refused, except in an environment variable, where it means on. A number outside the range of its setting is refused too.

**The language of generated text.** `src/ww/language.py` turns `output.language` into the words a prompt uses, and every prompt whose answer the user reads takes them from there: the outcome summary, the session notes, the handoff, the skill drafts and the description of a picture. No prompt names a language itself; `tests/python/test_language.py` fails when one does. The headings of a handoff, which no model writes, are in Chinese or in English, whichever fits the setting or, without one, the text of the handoff. A skill's name stays English, because it is typed as a command. So does the report of `ww task run`, which goes into an issue (walter-worker-swarm ARD-BJ). Only the user's own file sets the language, because the value goes into prompts.

**Hooks** do not import the package. The edit gate, the skill gate, the session-start hook and the notification hook read the JSON file with Python's standard library, and any error lets the call through. They accept every form the package accepts (`src/ww/analytics/hooks/feature_gate.py`, `skill_gate.py`, `on-session-start.sh`, `on-notification.sh`).

**Who reads the settings.** What a setting changes is described with the feature that reads it:

| Setting | Written in |
|---|---|
| `llm` | [memory-platform design](../../memory-platform/design/memory-platform-design.md) DSGN-J |
| `hooks.sdd_scope`, `hooks.feature_gate`, `hooks.feature_gate_skip`, `hooks.auto_handoff`, `skills.auto_apply`, `skills.rules_file` | [feature-system design](../../feature-system/design/feature-system-design.md) DSGN-K |
| `ask` | [walter-worker-swarm design](../../walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md) DSGN-S |
| `memory.capture` | [memory-platform design](../../memory-platform/design/memory-platform-design.md) DSGN-A |
| `hooks.peers` | [walter-worker-swarm design](../../walter-worker-swarm/design/walter-worker-swarm-design.md) DSGN-J |
| `hooks.rules_file` | [feature-system design](../../feature-system/design/feature-system-design-standing-rules.md) DSGN-L |
| `statusline.github` | [claude-status-bar design](../../ui/features/claude-status-bar/design/claude-status-bar-design-branch-state.md#dsgn-e) DSGN-E |
| `profile`, `check.tests_checkout`, the plugin options, the tracker's places | [install-and-uninstall design](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-G, DSGN-C, DSGN-E |

## Open Questions

The feature has one table of open questions, in the [entry file](core-cli-design.md#open-questions). QUES-Y there is about the settings file; it is answered. A file that still holds `tracker.url` or `tracker.auth` still works, and `ww config show` says that they are not settings.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | DSGN-M of install-and-uninstall moved here as DSGN-K (parent ARD-C) |
| 0.2 | 2026-12-25 | `hooks.rules_file` added to the settings and their readers |
| 0.3 | 2026-12-26 | The settings `memory.capture`, `hooks.auto_handoff` and `hooks.peers` |
| 0.4 | 2026-12-26 | DSGN-K: `tracker.url` and `tracker.auth` are gone (QUES-Y) |
| 0.5 | 2026-12-26 | DSGN-K: the forms a value may have; what `config set` refuses and keeps |
| 0.5.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.6.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.7.0 | 2026-12-27 | DSGN-K: `output.language` (memory-platform ARD-Y) |
| 0.8.0 | 2026-12-28 | DSGN-K: `llm.timeout`, and a number out of its range is refused |
| 0.9.0 | 2026-12-28 | DSGN-K: the section `ask`, and settings that are put together by name (cicidi/walter-worker#272) |
| 0.9.1 | 2026-12-28 | DSGN-K: a secret that is set and cannot be read has a reason (from IMPL-U of cicidi/walter-worker#302) |
| 0.10.0 | 2026-12-28 | DSGN-K: `statusline.github` (claude-status-bar PRD-P) |
| 0.10.1 | 2026-12-28 | The introduction names the part on the settings page |
| 0.11.0 | 2026-12-28 | DSGN-K: the lock, the copy before a change, the value that was seen, and back to the default; `memory.skill_threshold` has limits (core-cli IMPL-W, cicidi/walter-worker#302) |
| 0.12.0 | 2026-12-28 | DSGN-K: `ww config set` asks before some changes, `--yes`; a remark does not repeat the value; the command of a secret gets no input (core-cli IMPL-X) |
| 0.13.0 | 2027-01-01 | DSGN-K: llm.auth takes text and path (IMPL-AH) |
| 0.13.1 | 2027-01-02 | DSGN-K: the report of `ww task run` is in English (cicidi/walter-worker#443) |
