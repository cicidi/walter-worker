---
feature: standing-rules
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Standing Rules — Design

Requirements are in the [PRD](../prd/standing-rules-prd.md). Decisions are in the [decision history](../decision-history/standing-rules-decision-history.md). Behavior below was read from the code at commit `aee499f`; each section names the files it was read from. Where the code does not meet a requirement, the gap is an Open Question. Terms shared by all walter-worker specifications are in the [glossary](../../../design/walter-worker-design.md#glossary); terms used only here are in [Terms](#terms).

## Problem Statement

The memory store held about 2,600 lessons that no session read, so what the user had learned did not reach the next session (walter-worker PR #35). The owner wanted a short, hand-picked list of rules instead, each one switched on or off on its own, and written into a project's `CLAUDE.local.md` together with the active feature. After the first version shipped, a switch changed only the rules file, and a folder got the change the next time its feature was activated (walter-worker PR #42).

## Solution

One YAML file in the user's home folder holds the rules. Activating a feature writes the enabled rules into the folder's `CLAUDE.local.md` as one block between two markers, so a second write replaces the block instead of adding another. The dashboard shows the rules and flips one flag at a time; after each flip the same block is rewritten in every project folder and worktree that already takes the rules.

## User Stories

The user stories are in the [PRD](../prd/standing-rules-prd.md#user-stories).

## Implementation Decisions

The rules block is written by the same code path on activation and on a switch, so both produce the same text for the same rules file (ARD-B, ARD-D). The switch is an HTTP request to the dashboard and has no command-line form. The rules file is written through a temporary file and a rename, so a reader never sees half a file; each `CLAUDE.local.md` is written in place. No write in this feature takes the backup that the parent design's second shared rule asks for (QUES-A, QUES-D).

## Design

### DSGN-A — The rules file

The rules live in `~/.coworker/rules.yaml`. When the environment variable `COWORKER_RULES_FILE` is set, its value is the path used instead; no other setting moves the file. No command creates the file or adds a rule to it: the user writes it by hand (QUES-F). A missing file, an empty file, and a file without a `rules` list all mean that there are no rules.

The file holds one key, `rules`, a list. Each item has these fields.

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | A short name for the rule, used by the switch |
| `text` | yes | The sentence the session is given |
| `category` | no, default `habit` | Free text; the Rules page knows `safety`, `requirement`, and `habit` |
| `enabled` | no, default off | Whether the rule is written into project folders |
| `evidence` | no | A note on why the rule exists, shown on the Rules page |
| `added` | no | The date the rule was added, shown on the Rules page |

The file is not checked beyond these types. An item without an `id` or a `text`, or a file that is not valid YAML, makes every reader fail with a Python error (QUES-C). Two rules may share an id; nothing rejects that, and a switch then changes only the first of them. Keys the table does not list are ignored when the file is read.

This implements PRD-A. Read from `src/coworker/rules.py:28-51`; the duplicate-id case was reproduced with scratch files on 2026-12-12.

### DSGN-B — The rules block

The block is the text between the marker lines `<!-- COWORKER:RULES START -->` and `<!-- COWORKER:RULES END -->`. Inside it are the heading `## Standing Rules`, one quoted line that says the rules are curated by the user in `~/.coworker/rules.yaml` and that each one is to be followed, and one list item per enabled rule in the order of the file. An item is the category in bold square brackets followed by the rule's text, for example `- **[safety]** Stage files by explicit path.` Rules that are switched off do not appear. When no rule is enabled there is no block at all.

Read from `src/coworker/rules.py:16-17,78-92`; `tests/python/test_rules.py` `test_the_block_holds_only_enabled_rules`.

### DSGN-C — Writing the block on activation

`coworker feature start` and `coworker feature activate` both end in the activation described in the [feature-system design](../../feature-system/design/feature-system-design.md) (its DSGN-D), which writes the feature's block into the folder's `CLAUDE.local.md`. In the same write, the rules block is applied to the text, by these rules.

| State of the file | At least one rule enabled | No rule enabled |
|---|---|---|
| Holds a complete rules block | The block is replaced in place | The block and the blank lines after it are removed |
| Holds no rules marker | The block is added at the end of the file, after one blank line | The text is not changed |
| Holds the START marker without the END marker | Everything from the START marker to the end of the file is replaced by the new block (QUES-B) | The text is not changed, so the lone START marker stays |

When at least one rule is enabled, the command prints `injected N standing rule(s) into CLAUDE.local.md` as one of its result lines, where N is the number of enabled rules. With none enabled it prints nothing about rules. Activating twice with the same rules file leaves one block with the same text. This implements PRD-B and PRD-C.

Text outside the block is kept, with two exceptions that concern only white space: the blank lines directly after the block are reduced to one, and white space at the end of the file is trimmed to a single line break. PRD-G is not met in the START-without-END case, where the user's text after the marker is deleted (QUES-B).

Deactivating a feature removes the feature's block only. The rules block stays in the file (QUES-E). A new worktree that `feature start` creates begins with a copy of the original checkout's `CLAUDE.local.md`, so it starts with that folder's rules block, and the activation that follows rewrites it.

The rules file is read after the previous feature's block has been removed and before the new text is written. An unreadable rules file therefore stops activation with a Python error and leaves the folder with no active feature: the old block is gone and the new one was never written (QUES-C).

Read from `src/coworker/adapters/claude.py:40-64,385-427,462-484`, `src/coworker/features/manager.py:97-108`, `src/coworker/features/worktree.py:106-111`, and `src/coworker/cli.py:1228-1232,1385-1388`. The START-without-END case, the kept block after deactivation, and the failed activation were reproduced with scratch files on 2026-12-12.

### DSGN-D — The Rules page and the read interface

The dashboard's request `GET /api/v2/rules` returns the rules file's path, the number of rules, the number that are enabled, and every rule with its six fields, in the order of the file. It needs no special header. Who may reach the dashboard at all is decided by the dashboard itself; see the [analytics-dashboard design](../../analytics-dashboard/design/analytics-dashboard-design.md).

The Rules page shows the count of enabled rules as "N of M", the path of the rules file, and the rules in four groups: Safety, Requirements, Habits, and Other, where Other holds every rule whose category is none of `safety`, `requirement`, and `habit`. A group without rules is not shown. Each rule shows its switch, its text, its evidence when present, its id, and its added date when present. With no rules the page says to add them to the rules file and that each needs an id and a text. The page says that a session that is already open keeps its old rules until it is restarted. The filter bar that drives the other dashboard pages does not apply to this page.

This implements PRD-D. Read from `src/coworker/dashboard/app.py:672-683` and `src/coworker/dashboard/static/app/pages-rules.js`; `tests/python/test_rules.py` `test_the_api_lists_rules_with_counts`.

### DSGN-E — The switch

The request `POST /api/v2/rules/<id>?enabled=true` (or `enabled=false`) switches one rule. Like every dashboard request that changes something, it must carry the header `X-Coworker-Dashboard: 1`, which a page on another website cannot send; the rule is owned by the analytics-dashboard design (its DSGN-D).

| Request | Answer | Effect |
|---|---|---|
| Without the header | 403 | Nothing changes |
| With an id that no rule has | 404, with the message `Rule '<id>' not found` | Nothing changes |
| With a known id | 200, with the rule's six fields and `synced`, the list of files written by DSGN-F | The flag is set, the rules file is saved, and then the folders are written |

Saving rewrites the whole rules file: a fixed five-line comment that explains the file, then every rule with all six fields. Comments the user wrote and keys outside the six fields are not kept, and no backup is taken (QUES-A). The save goes through a temporary file beside the rules file and a rename. A switch to the value the rule already has still saves the file and still runs DSGN-F; `synced` is then empty when no folder's text changes.

On the Rules page, a click on a switch sends this request. On success the page updates the count and shows "Written to N folders" beside the switch when N is at least one. On failure it shows "Not saved:" followed by the error, and the switch keeps its old position.

This implements PRD-E. Read from `src/coworker/rules.py:54-75`, `src/coworker/dashboard/app.py:686-696`, and `pages-rules.js`; `tests/python/test_rules.py` `test_the_api_switches_a_rule`, `test_the_switch_needs_the_dashboard_header`, and `test_switching_an_unknown_rule_is_a_404`. The loss of comments and unknown keys was reproduced with scratch files on 2026-12-12.

### DSGN-F — The folders that take the rules

After a switch is saved, the rules block is rewritten in every folder that takes the rules. The folders looked at come from the project catalog, `~/.coworker/project.yaml` (see the [core-cli design](../../core-cli/design/core-cli-design.md), its DSGN-E). For each catalog project, the path is the project's local path.

| The catalog path is | Folders looked at |
|---|---|
| Missing | None |
| A folder that is not a git checkout | That folder only |
| A git checkout | Every folder `git worktree list` reports: the original checkout and each of its worktrees, wherever they are kept |

A folder takes the rules when it has a `CLAUDE.local.md` that contains either the rules START marker or a feature START marker of the form `<!-- FEATURE:<name> START -->`. In such a file the block is applied exactly as in DSGN-C, and the file is written only when its text changes. A folder whose file has neither marker, or that has no `CLAUDE.local.md`, is left alone. The reply lists the full path of every file written.

These boundaries follow from the rule above. They were read from the code and are not covered by a test.

- A folder where a feature is active, but whose project is not in the catalog, is not reached by a switch. It gets the change at its next activation.
- A folder that was deactivated keeps its rules block, so it still takes the rules. Once every rule is switched off, its block is removed; when a rule is switched on again, the folder has neither marker and is no longer reached (QUES-E).
- A file that still carries only the old `INITIATIVE` marker is not recognised as having an active feature. `coworker upgrade` rewrites those markers (feature-system DSGN-F).
- An edit made by hand in the rules file is not written to any folder by itself. It reaches a folder at the next activation there, or reaches every folder at the next switch of any rule, because a switch rewrites each block from the whole file (QUES-F).

The files are written in place, one after another, before the request returns. No backup is taken, although these files belong to projects other than the one the user is looking at (QUES-D). This implements PRD-F; PRD-G is not met for the reasons in QUES-B and QUES-D.

Read from `src/coworker/adapters/claude.py:430-459` and `src/coworker/features/worktree.py:44-57`; `tests/python/test_rules.py` `test_a_switch_is_written_into_the_project_and_its_worktree`, `test_switching_the_last_rule_off_and_on_again_still_reaches_the_folder`, `test_a_folder_without_a_feature_is_left_alone`, and `test_a_switch_that_changes_nothing_reports_no_folder`.

### DSGN-G — Test isolation

Every pytest test runs with `COWORKER_RULES_FILE` pointed at a file in the test's own temporary folder, and with the project catalog path pointed into that folder too. Without the first, every test that activates a feature would read the developer's own rules and assert against whatever is switched on. Without the second, a test that flips a switch would write its test rules into the developer's real project folders. This implements PRD-H.

Read from `tests/python/conftest.py:228-247` and `tests/conftest.py:71-84`.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether the rules should also be written for Gemini CLI, which does not read `CLAUDE.local.md` | 人决定 | UNKNOWN; activation writes only `CLAUDE.local.md` (`src/coworker/features/manager.py:105-106` at `aee499f`) |
| Whether a command should create the rules file, add a rule, or switch one | 人决定 | QUES-F |
| Whether a deactivated folder should keep its rules block | 人决定 | QUES-E |
| How to back up many `CLAUDE.local.md` files in one switch so that one `coworker restore` brings all of them back | AI 查完人决定 | QUES-D; feature-system QUES-J records the same problem for `feature remove` |
| Whether two writers of one `CLAUDE.local.md` can overwrite each other, since activation, the switch, and the memory commands all read the whole file and write it back | AI 查 | `docs/features/memory-platform/research/2026-12-05-memory-on-feature-advocate.md` (line 62); QUES-D |
| Whether different projects should get different rules | 人决定 | UNKNOWN; no pull request discusses it |

## Testing Decisions

The file, the block, activation, the two dashboard requests, and the folder sweep are tested with pytest in `tests/python/test_rules.py`, using FastAPI's test client and real git worktrees in a temporary folder. The Rules page itself has no automated test; PRs #35 and #42 record that it was opened in a browser by hand. The cases are in the [test plan](../test-plan/standing-rules-test-plan.md).

## Out of Scope

Feature activation itself, the project catalog, the dashboard's access control, and the other three things called "rules" (wrong-history rules, the critical-rules block, and the review loop's validation rules) have their own specifications, linked from the [PRD](../prd/standing-rules-prd.md#overview).

## Further Notes

The comment at the top of `src/coworker/rules.py` still says that the next activation picks a switch up. That was true after PR #35 and stopped being true with PR #42; the comment was not updated.

The quoted line inside the block always names `~/.coworker/rules.yaml`, also when `COWORKER_RULES_FILE` points somewhere else.

A code comment says that OpenCode reads the same `CLAUDE.local.md` (`src/coworker/features/manager.py:105` at `aee499f`). Whether OpenCode in fact loads that file was not verified here.

## Alternatives Considered

Relying on the memory store to carry the user's rules was rejected: its lessons were not read by sessions (PR #35). Leaving a switch to take effect at the next activation was shipped in PR #35 and replaced by the immediate write in PR #42, because a folder kept old rules until someone activated its feature again. Finding a project's worktrees from a folder naming convention was not used: PR #42 says the worktrees come from `git worktree list` so that the result does not depend on where worktrees are kept. Other options the owner may have weighed are UNKNOWN; the pull requests name none.

## Drawbacks

Every folder gets the same rules; a rule cannot be on for one project and off for another. A session that is already open keeps the rules it started with. A switch writes files in many projects in one request, so its duration grows with the number of catalog projects and worktrees (inference from the code: one `git worktree list` per catalog project, all before the reply). A hand edit of the rules file is silent until the next activation or switch.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A switch erases the user's comments in the rules file | None today (QUES-A) |
| A damaged block makes a switch delete the user's text in many folders at once | None today (QUES-B); a complete block is replaced without touching other text (DSGN-C) |
| A typing mistake in the rules file breaks feature activation in every project | None today (QUES-C) |
| A request from another website flips a switch | The switch requires the dashboard header (DSGN-E); the limits of that header are analytics-dashboard QUES-G |
| A switch fails partway, after the rules file is saved and some folders are written | None today; the next switch or activation rewrites each block from the file (inference from the code) |
| A test writes into the developer's real projects | Every test gets its own rules file and project catalog (DSGN-G) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | A switch rewrites the whole rules file with no backup, and the rewrite drops the user's comments and any key outside the six fields. PRD-G and the parent design's second shared rule are not met. Keep the user's text and back the file up? | Reproduced with scratch files on 2026-12-12; `src/coworker/rules.py:54-75` at `aee499f`. The same class of gap as core-cli QUES-T. | cicidi | yes |
| QUES-B | When a `CLAUDE.local.md` holds the rules START marker without the END marker, writing the block deletes everything after the START marker, with no backup. A switch does this in every folder that takes the rules, in one request. Refuse to write such a file, or stop at the next heading? | Reproduced with scratch files on 2026-12-12; `src/coworker/adapters/claude.py:60-63,426` at `aee499f`. The same class of gap as core-cli QUES-S. | cicidi | yes |
| QUES-C | The rules file is not validated. A rule without an id or a text, or invalid YAML, makes `feature start` and `feature activate` stop with a Python error after the old feature block was removed, so the folder is left with no active feature. Read from the code and not reproduced: the Rules page and the switch would fail in the same way. Two rules may share an id. Report a one-line error that names the file, and read the rules before changing anything? | The failed activation was reproduced with scratch files on 2026-12-12; `src/coworker/features/manager.py:97-108` and `src/coworker/rules.py:46-51` at `aee499f`. | cicidi | no |
| QUES-D | A switch overwrites `CLAUDE.local.md` in every catalog project and worktree, in place, with no backup and no lock. Feature-system PRD-J asks for a backup before a command changes that file in another project, and the parent design's second shared rule asks for one before any overwrite. Add the backup, and write through a temporary file? | Found in `src/coworker/adapters/claude.py:445-459` at `aee499f`. Activation in the current folder also takes no backup, which feature-system DSGN-E already states. | cicidi | no |
| QUES-E | Deactivating a feature leaves the rules block in the file, and such a folder keeps receiving switches until every rule is off; after that it is no longer reached. The Rules page says a switch is written to folders "that have an active feature". Should deactivation remove the block, or is the block meant to outlive the feature? | Reproduced with scratch files on 2026-12-12. PR #42 chose "an active feature or a rules block" on purpose but gives no reason for the second half. | cicidi | no |
| QUES-F | The comment that every save writes at the top of the rules file tells the user to edit `enabled` there, but a hand edit reaches no folder until the next activation or switch, and no command creates the file, adds a rule, switches one, or rewrites the blocks. Is a `coworker rules` command wanted? | Found in `src/coworker/rules.py:19-25` at `aee499f`; `src/coworker/cli.py` has no rules command at that commit. | cicidi | no |

## Reversibility

A switch is undone by switching the rule back, which rewrites the same folders. Switching every rule off removes the block from every folder that takes the rules. Deleting or emptying the rules file and activating again removes the block from that folder. What a switch drops from the rules file (comments and unknown keys, QUES-A) and what a damaged block loses (QUES-B) cannot be brought back by the tool, because no backup is taken. Removing the feature from the code would leave the blocks in place; they are plain text between two markers and can be deleted by hand.

## Terms

| Term | Meaning |
|---|---|
| Standing rule | One sentence, kept in the rules file, that the user wants every session to follow |
| Rules file | `~/.coworker/rules.yaml`, or the path in `COWORKER_RULES_FILE` |
| Rules block | The text between `<!-- COWORKER:RULES START -->` and `<!-- COWORKER:RULES END -->` in a `CLAUDE.local.md` |
| Switch | Changing one rule's `enabled` flag, from the Rules page or by its HTTP request |
| Project catalog | `~/.coworker/project.yaml`, the list of the user's projects kept by `coworker project` |
| Worktree | A second working folder of the same git repository, on its own branch, made with `git worktree add` |
| Checkout | A folder that holds a git repository's files: the original clone or one of its worktrees |
| Dashboard header | `X-Coworker-Dashboard: 1`, which the dashboard requires on every request that changes something |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Written from the code at `aee499f`, after PRs #35 and #42 shipped; gaps recorded as QUES-A to QUES-F (ARD-F) |
