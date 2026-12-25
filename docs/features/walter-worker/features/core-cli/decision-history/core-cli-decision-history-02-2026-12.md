---
feature: core-cli
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Core CLI — Decision History, part 2: December 2026

This part belongs to the [decision history](core-cli-decision-history.md). It records the decisions that walter-worker PRs merged between commits `634adf1` and `aee499f` put into effect for the configuration commands. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected; an option the evidence does not show is written UNKNOWN. Behavior is in the design parts [file safety](../design/core-cli-design-file-safety.md) and [templates](../design/core-cli-design-templates.md).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-N | 2026-12-07 | The marker migration in `upgrade` lists the files first and follows the same asking rule as the template merge: a dry run or a run without a terminal only lists, `-y` writes, and an interactive run asks. |
| ARD-P | 2026-12-05 | The local template's `State:` line names `docs/state/todo.md`, the file the session-start hook reads, and no longer the per-task state file of the retired Stop hook. |
| ARD-O | 2026-12-05 | The global template's Golden Rule tells the agent to act when it is over 80% confident and to ask first only below that, or before an action that is hard to undo or reaches outside the machine. |
| ARD-M | 2026-12-05 | For a skill the walter-worker repository ships, `sync` installs the repository's version: it refreshes the copy under `~/.coworker/skills/` from the repository before installing. |
| ARD-L | 2026-12-05 | `sync` leaves a skill alone when its installed folder is a symbolic link, and says so. |
| ARD-K | 2026-12-05 | All three adapters write their settings file through one atomic, backed-up write, and save the record of written servers after it, by rename. The MCP step also runs when the `mcp` list is empty but the record holds servers, so the last server is retired. |
| ARD-J | 2026-12-05 | `restore` puts back only the `mcpServers` key of `~/.claude.json`, accepts only folders with the snapshot name form, and first copies the files it will overwrite to a `pre-restore` backup. |
| ARD-I | 2026-12-05 | In `~/.claude.json`, `sync` changes only the `mcpServers` key and writes every other key back as read. A file that does not hold a JSON object is left untouched with a warning. |

## Evidence Appendix

### ARD-N

The first version of the migration (commit `4bff338`) rewrote the marker files without asking when `upgrade` ran in a terminal without `-y`, while the template merge in the same command asks before it writes. The two steps of one command now follow one rule. Rejected: rewriting without asking in an interactive run, which is what the first commit on the branch did; `792da85` changed it before the merge. Evidence: walter-worker commits `4bff338` and `792da85`, merged in PR #64 (`1750d70`); issue #60. The decision to migrate at all is feature-system ARD-F.

### ARD-P

The template named `docs/state/state-{taskname}.md`, a file only the `coworker state-update` Stop hook wrote, and that hook was retired by ARD-G. The session-start hook reads `docs/state/todo.md`, so the template now points a new project at the file that is actually read. Rejected: UNKNOWN; the commit and its review name no alternative. Evidence: walter-worker PR #48 (`f6f760f`); `docs/features/walter-worker/research/2026-12-05-harness-loop-batch3-advocate.md` at `aee499f`, which confirmed that the hook reads `todo.md` and asked for the test.

### ARD-O

The earlier Golden Rule told the agent to ask one or two clarifying questions before every prompt and to wait for the answer. The commit states that the owner works the other way: do the work when over 80% confident and ask only below that or before something hard to undo. The rule also now points to plan mode for a change that touches several files and has no specification, and says that a discussion is not a work order. Rejected: keeping the ask-before-every-prompt rule. Evidence: walter-worker PR #39 (`7e35877`), which also changed the installer test to check the new wording.

### ARD-M

`~/.coworker/skills/` holds a copy of each of walter-worker's own skills that was made once and never updated. `sync` installed that copy, so a skill edited in the repository kept reaching Claude Code in its old form, and the dashboard, which reads the same copies, showed the old text. Rejected: UNKNOWN; the commit names no alternative. Evidence: walter-worker PR #45 (`7c3164a`). The refresh takes no backup, which QUES-Y in the design part records.

### ARD-L

The upgrade procedure of that time linked `~/.claude/skills/<name>` to the skill's folder in the repository for walter-worker's own skills. `sync` copied the older central copy into that folder, the copy went through the link, and six `SKILL.md` files in the repository were replaced. Rejected: UNKNOWN; the commit names no alternative. Evidence: walter-worker PR #40 (`266df60`).

### ARD-K

The OpenCode adapter opened its file for writing twice in a row, so a crash between the two left an empty or half-written file, and it took no backup (QUES-E). The record of written servers was also written in place; a broken record reads as empty, and then every server walter-worker wrote counts as the user's for good. The MCP step was skipped whenever the `mcp` list was empty, so the last server could never be retired; the review found the same guard in the Claude Code adapter, which the first proposal had missed. Rejected: writing the MCP key "only when non-empty or already present", because it breaks the pinned test for a list in which every server is disabled; and writing the record through the shared settings write, because that step takes a backup and writes no trailing newline. Evidence: walter-worker PRs #49 (`11ddbf0`) and #51 (`78f0335`); `docs/features/walter-worker/research/2026-12-05-harness-loop-batch4-advocate.md` and `2026-12-05-harness-loop-batch6-advocate.md` at `aee499f`.

### ARD-J

Copying a backed-up `~/.claude.json` over the live file threw away everything Claude Code had written since the backup, to undo a change to one key. `restore` also took any folder under the backup root; the hand-made `pristine` folder holds its files at the top level, so restoring it targeted `/CLAUDE.md`. A restore had no undo. Rejected: copying the whole backed-up file when the live file does not parse, because that state most likely means Claude Code is writing it; and a new flag for restoring the whole file, in favor of printing where the whole old file stays. Evidence: walter-worker PR #49 (`11ddbf0`); `docs/features/walter-worker/research/2026-12-05-harness-loop-batch4-advocate.md` at `aee499f`, sections 1 and 5.

### ARD-I

`sync` read only the `mcpServers` key of `~/.claude.json` and wrote back a file that held nothing else. The file is Claude Code's own state file, so every global sync since 2026-07-07 dropped its project list, usage counters, and onboarding state. Rejected: keeping the earlier behavior for a file that is not valid JSON, which was to replace it; the adversarial review changed this to "leave it untouched and warn", because a read can land in the middle of one of Claude Code's writes. Evidence: walter-worker PR #46 (`c5e29ce`); `docs/features/walter-worker/research/2026-12-05-sync-wipes-claude-json.md` at `aee499f`, section "Outcome".

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-I to ARD-P, from PRs #39, #40, #45, #46, #48, #49, #51, and #64 |
