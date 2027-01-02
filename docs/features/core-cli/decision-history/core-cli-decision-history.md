---
feature: core-cli
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Core CLI — Decision History

Decisions about the configuration commands. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. ARD-Q to ARD-AB, on one settings file and its page, are in [part 02](core-cli-decision-history-02-settings-page.md).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-P | 2026-12-27 | A skill that `sync` installed is bound to its source: it is removed when it is dropped there or from the configuration. Skills of `personal-skills/` are not bound. |
| ARD-O | 2026-12-26 | The status line stays part of walter-worker and stays off until the user switches it on, which the README says plainly. It shows the installed version of walter-worker, the path of the project, and the name and the ID of the session apart. |
| ARD-N | 2026-12-07 | No shipped skill holds a dollar sign followed by a digit, and a test fails on one. |
| ~~ARD-H~~ | 2026-11-24 | ~~`upgrade` merges three-way against `~/.coworker/claude-md-base.md`, the template as last written. A section both sides changed is a conflict and keeps the user's text.~~ Replaced by [install-and-uninstall ARD-K](../../install-and-uninstall/decision-history/install-and-uninstall-decision-history.md): no `CLAUDE.md` is written. |
| **ARD-G** | 2026-11-24 | `sync` no longer adds `coworker state-update` as a Claude Code Stop hook, and removes that hook where an earlier release added it. The command stays for manual use. |
| **ARD-F** | 2026-11-24 | The review-fix pass for this backfill is applied as edits larger than the 10-line/200-character limit, authorized by the owner's 2026-11-24 instruction to decide the approach ("你自己看着弄"). |
| **ARD-D** | 2026-11-24 | Where the code does not meet a requirement, the PRD keeps the requirement, the design states what the code does today, and the gap is a design Open Question for the owner to decide. |
| **ARD-A** | 2026-11-24 | The uncommitted 2026-11-04 drafts are rewritten whole in their first commit. Their IDs were never published, so no old-to-new table is kept. |
| ARD-M | 2026-09-25 | Each `coworker` command in a code block of a shipped skill must exist. Text outside code blocks is not checked. |
| ARD-L | 2026-09-25 | A skill that the global `CLAUDE.md` template names is shipped here, and a test fails when one is not. `init` is shipped here too. |
| **ARD-E** | 2026-09-25 | `restore` exposes the backups that mutating commands take, by path, folder name, or label. |
| **ARD-B** | 2026-09-25 | `sync` records each MCP server it writes in `~/.coworker/mcp-managed.json` and removes a server only when that record shows it wrote it and the entry is unchanged. Settings writes are atomic and skipped when nothing changes. |
| ARD-K | 2026-08-02 | This repository keeps only skills that work with walter-worker itself. General development skills live in the-super-lab. |
| ARD-J | 2026-07-08 | A commit that changes the text of a shipped skill must change its `version`; a commit hook in the repository refuses it otherwise. |
| **ARD-C** | 2026-07-07 | Every command that overwrites a user-visible file first copies it under `~/.coworker/backups/<timestamp>-<label>/`, keeping at most twenty copies per label. |
| ARD-I | 2026-07-07 | Shipped skills have one shape of frontmatter, written in `skills/SCHEMA.md`. `coworker skill new` writes it, and a test checks the required fields. |

## Evidence Appendix

### ARD-P

**Depends on:** none

The owner on 2026-12-27: a skill that walter-worker brought in and later removed is to be removed too, and the same holds for the-super-lab except its personal folder. `sync` could not tell its own skills from the user's, so it now keeps a record, as it does for MCP servers. The AI's choices: an edited copy is removed as well, but always after a backup; a skill that only a project named is left by a global `sync`, because from another folder it is always missing from the configuration; when the whole source folder is away, nothing is removed. Rejected: removing by name without a record, which could delete a skill the user made. Skills installed as plugins need nothing here: Claude Code replaces the plugin's folder.

### ARD-O

**后来的修改。** claude-status-bar ARD-C (2026-12-26): `coworker setup` switches the status line on.

The owner asked for the version in the status line, for the status line's code to be in walter-worker, and for it not to be installed by default, with a plain statement of how to install it (session `fc763524`, 2026-12-26). The code has been here since 2026-12-25 and was off by default already; the version, the colors in the design, and the plain statement are new. Showing the commit and the day is the AI's choice, because the package's version number does not change.

On the same day the owner asked for the first place to show the project's path instead of its name, and for the session's name and ID as two items with some space between them. The folder is then the same as the project's path in most sessions, so it is shown only when it differs (the AI's choice).

### ARD-N

An AI tool replaces `$1`, `$2` and so on with the words the user typed after a skill's name. A shell snippet in the skill `walter-worker-upgrade` used them as shell variables, so calling the skill with words after its name changed the snippet. The rule outlived that skill, which was removed on 2026-12-16. Rejected: UNKNOWN; the commit names no alternative. Evidence: walter-worker commit `271e684` (issue #58).

### ARD-H

**后来的修改。** install-and-uninstall ARD-K (2026-12-15) ended the merge into `~/.claude/CLAUDE.md`; the merge code stays without a caller.

With only the user's file and the new template, `upgrade` could not tell a user's line from an old template line, so it overwrote a section both had changed (QUES-M). The installer writes the first base when it creates `CLAUDE.md`, and `upgrade` rewrites it after each run; a conflicted section keeps its old base. Without a base, the old two-way rule stays, but the plan lists the lines an overwrite replaces. Rejected: UNKNOWN; the commit names no alternative. Evidence: walter-worker PR #21, `src/coworker/semantic_merge.py:270-282` at `f917bbf`.

### ARD-G

Called by the hook without a summary, the command only appended an empty progress line after every reply, and from an unmanaged repository it wrote under `~/docs/state/` (QUES-L). Rejected: UNKNOWN; the commit names no alternative. Evidence: walter-worker PR #19, `src/coworker/adapters/claude.py:242-261` at `b03f596`.

### ARD-F

The spec standard limits each AI edit under `docs/` to 10 lines and 200 characters unless a human authorizes a larger change and the authorization is recorded as an ARD. The 2026-11-24 review found false sentences and missing behavior across the design, implementation plan, and test plan, and the owner told the agent to decide the approach. Rejected: applying the pass as a long series of edits within the limit. Evidence: the review report `../raw/review/2026-11-24-spec-review-core-cli-gaps.md` (local, not committed).

### ARD-D

The 2026-11-24 fact pass found eleven gaps between the requirements and the code (QUES-A to QUES-K), one of which crashes `upgrade`. The spec standard's conflict rule is to report and ask, never to pick a side silently. Rejected: lowering the requirements to match the code. Evidence: the design's Open Questions, each citing the code at `a0f4ce0`.

### ARD-A

The drafts claimed a Cursor adapter and secret references through environment variables, neither of which exists, and used digit IDs such as `PRD-F1`. Rejected: correcting them in many small edits, which would have kept false sentences in place across intermediate states. Evidence: the drafts in the shared checkout at `docs/features/walter-worker/features/core-cli/`; the adapters at `a0f4ce0`.

### ARD-M

At first the check of commands covered only the setup scripts. It left skills out on purpose, because their prose gives false matches. So nobody saw that the skill `knowledge` named `coworker knowledge summarize` while that command did not exist. A code block is where a skill tells someone to run something, so reading only code blocks keeps the false matches out. Rejected: leaving skills out, and reading the prose as well. Evidence: walter-worker commit `6da17ab`.

### ARD-L

A clean-up (`e964925`) dropped `init`, which the installer of that time copied on every run, and `walter-worker-fix` and `walter-worker-upgrade`, which the template tells the agent to use. After that they existed only on the author's machine. Rejected: treating them as general skills for the-super-lab, because they are walter-worker's own. The installer went away in December 2026 and `walter-worker-upgrade` with it (`695b0da`, `b40eaa4`); the test of the template stays. Evidence: walter-worker commits `cffd203` and `170f530`.

### ARD-E

Install, upgrade, sync, and the feature commands printed where their backup went, but no command could act on it; the restore function existed and nothing called it. Rejected: asking users to copy files back by hand from the mirrored paths. Evidence: walter-worker commit `7fff3b7`.

### ARD-B

Syncing MCP configuration used to replace the user's servers, and could never retire a server walter-worker itself had written, because it could not tell its own entries from the user's. JSON has no comments, so ownership cannot be marked inside the file. Rejected: markers inside JSON keys, which would leak into each tool's configuration. Evidence: walter-worker commits `33e5e4c` (managed record) and `68d4109` (permissions union, MCP location, atomic writes).

### ARD-K

The commit says that walter-worker "now only owns skills that wrap 'coworker' CLI" and moves fifteen others, such as `auto-tdd` and `research`, to the-super-lab. The reason is UNKNOWN beyond that sentence. Rejected: keeping every skill here, as it was until then. Evidence: walter-worker commit `7c3ad43`.

### ARD-J

The schema says that a version must change when the text does, and the hook came the next day to hold commits to it. Rejected: UNKNOWN; the commit names no alternative. Nothing installs the hook (QUES-AC). Evidence: walter-worker commit `758fdd8`, `.githooks/pre-commit`.

### ARD-C

Several commands rewrote files the user also edits: the global `CLAUDE.md`, project instruction files, and tool settings. Without a copy, a bad merge or sync was not recoverable. Rejected: relying on the user's version control, because most of these files live outside any repository. Evidence: walter-worker commit `8d670d1`.

### ARD-I

The thirty skills of that time gave the same facts in different places: the trigger phrases under `metadata.triggers` or `aliases`, the usage under `metadata.when_to_use`, and some had no version. The commit writes one shape, moves all thirty to it, and adds the test. Rejected: UNKNOWN; the commit names no alternative. Evidence: walter-worker commit `3c04eda`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-24 | Created with ARD-A to ARD-E |
| 0.2 | 2026-11-24 | Review fixes: added ARD-F, which authorizes the review-fix pass as larger edits |
| 0.3 | 2026-11-24 | Added ARD-G (PR #19) and ARD-H (PR #21) |
| 0.4 | 2026-12-25 | Added ARD-I to ARD-N, about the shipped skills, from the commits that made them |
| 0.5 | 2026-12-25 | ARD-H marked as replaced by install-and-uninstall ARD-K |
| 0.6 | 2026-12-26 | ARD-O |
| 0.7 | 2026-12-26 | ARD-O: "off by default" changed by claude-status-bar ARD-C |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.8.0 | 2026-12-27 | ARD-P added |
| 0.9.0 | 2026-12-28 | Part 02 added: ARD-Q to ARD-AB (cicidi/walter-worker#302) |
