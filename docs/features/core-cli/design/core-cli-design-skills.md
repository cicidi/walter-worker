---
feature: core-cli
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Core CLI — Design: the shipped skills

This is a part of the [core CLI design](core-cli-design.md). It meets the [PRD part on the shipped skills](../prd/core-cli-prd-skills.md). Clauses continue from the part [the settings file](core-cli-design-settings.md), which ends at DSGN-K. Everything here was read from the code at `07fe388`; where the code or a skill does not meet a requirement, an open question says so.

What the `ww skill` commands do is DSGN-F in the entry file.

## Implementation Decisions

The checks read the files in `skills/` of the repository, not the copies on a machine. They prove what ships, and nothing about what is installed.

## Design

### DSGN-L — The skills in `skills/`

This implements PRD-R. The folder holds the schema file and eleven skill folders, each with one file, `SKILL.md`.

| Skill | Version | What it is for | What it uses is specified in |
|---|---|---|---|
| `dashboard` | 0.1.3 | Open the dashboard, import sessions, look after the background service | [analytics-dashboard](../../ui/features/web-dashboard/design/web-dashboard-design.md) |
| `feature` | 0.3.0 | Create, edit, activate and list features, and move the session into a feature's checkout | [feature-system](../../feature-system/design/feature-system-design.md) |
| `init` | 0.1.0 | Scan a project and write its configuration | DSGN-A |
| `knowledge` | 0.1.0 | Summarize recorded sessions into the database, or into note cards for the note program Obsidian | [memory-platform](../../memory-platform/design/memory-platform-design.md) DSGN-G, for the database |
| `lead-watch` | 0.1.0 | Watch GitHub issues or a Slack channel as a lead, and handle what arrives | [walter-worker-swarm](../../walter-worker-swarm/design/walter-worker-swarm-design.md) DSGN-P |
| `memory` | 0.2.0 | Search stored memories and the knowledge graph | [memory-platform](../../memory-platform/design/memory-platform-design.md) |
| `pr-mode` | 0.2.0 | Switch whether Claude asks before it opens or merges a pull request | [feature-system](../../feature-system/design/feature-system-design-pr-mode.md) DSGN-R |
| `project` | 0.1.0 | Keep the project catalog | DSGN-E |
| `status` | 0.2.0 | Run `ww status` and explain its sections | DSGN-D |
| `walter-worker-fix` | 0.2.1 | Fix walter-worker's own code: find the cause, change, test, open a pull request, distribute | this row |
| `worktree-lead` | 0.3.3 | Lead one feature, and the sessions that work on its plan | [walter-worker-swarm](../../walter-worker-swarm/design/walter-worker-swarm-design.md) DSGN-I |

Claude Code gets the folder as the skills of the `walter-worker` plugin ([install-and-uninstall](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-A). The skill `walter-worker-upgrade` was removed on 2026-12-16 (commit `b40eaa4`), because a plugin is updated by Claude Code itself.

### DSGN-M — The frontmatter schema

This implements PRD-S and PRD-Y. `skills/SCHEMA.md` holds the rules, for the shipped skills only. `tests/python/test_skill_frontmatter.py` checks them for every shipped skill.

| Field | Required | Rule in `SCHEMA.md` | What the test checks |
|---|---|---|---|
| `name` | yes | lower-case words joined by dashes, unique in the repository | its form, and that no two are the same |
| `version` | yes | a semantic version such as `0.1.0`, changed when the text changes | three numbers; that it changes with the text is DSGN-N |
| `description` | yes | plain text: what the skill does | it is there |
| `triggers` | yes | a list of lower-case phrases that make the skill relevant | it is a list with at least one item, all in lower case |
| `when-to-use` | yes | plain text: in which situation the skill applies | it is text and not empty |
| `aliases` | no | more trigger phrases, kept for older skills | nothing |
| `license` | no | a license identifier such as `MIT` | nothing |
| `compatibility` | no | the AI tools the skill is written for, as text with commas | its form |
| `user-invocable` | no | `true` or `false`: whether the user can type the skill as a command | its form |
| `disable-model-invocation` | no | `true` or `false`: whether only the user can start the skill; `pr-mode` has it | its form |
| any other | not permitted | | there is none |

walter-worker's own code reads three of the fields: `init --project` reads `name` and `description` (`src/ww/config.py`), and the dashboard reads `description` and `when-to-use` (`src/ww/dashboard/app.py`). Which fields each AI tool reads is UNKNOWN from this repository.

The skills of the-super-lab follow a smaller contract (PRD-Y), checked by `tests/python/test_skill_factory_integration.py`. Each folder in its `skills/` with a file at the top level needs a `SKILL.md`; the folder `spec-html-standard`, which holds reference documents, is the one exception. Each `SKILL.md` in `skills/`, `import-skills/` and `personal-skills/` needs a `name` and a `description`. The checkout is the folder in `$THE_SUPER_LAB_DIR`, else `~/project/the-super-lab`, else `~/project/the-super-lab-worktrees/the-super-lab`, which `ww feature start` makes. Without one these tests are skipped.

### DSGN-N — Checks on the text of a skill

| What must hold | Test | What it does not see |
|---|---|---|
| A `ww` command in a code block exists (PRD-T) | `test_reference_integrity.py` `test_all_skill_code_refs_resolve_in_cli` | The words are followed through the command tree, so a wrong subcommand fails; options and arguments are not checked. Text outside code blocks and comment lines are not read (ARD-M) |
| Each skill that the global template names is shipped (PRD-T) | `test_upgrade_command.py` `test_every_walter_worker_skill_the_template_names_is_shipped` | Names that do not start with `walter-worker-` |
| No skill names a path of the-super-lab's old name (PRD-T) | `test_repo_hygiene.py` `test_no_shipped_skill_names_the_renamed_repo_as_a_path` | It looks for fixed strings only |
| No `$` followed by a digit (PRD-U) | `test_skill_frontmatter.py` `test_no_positional_parameters` | Nothing: it reads every line |

CI enforces PRD-V. The job `lint` of each pull request runs `.githooks/pre-commit`, which refuses a skill whose text changed and whose version did not (QUES-AC). The same script works as a commit hook for anyone who installs it. How it works is described on the page about [developer tools](../../walter-worker/design/walter-worker-design-dev-tooling.md), DSGN-I.

### DSGN-O — The file `skill new` writes

This implements PRD-W. A NAME that is not in small letters, digits and dashes is refused (PRD-AG). Where the file goes is in DSGN-F.

The frontmatter has the five required fields: `name` is NAME as typed, `version` is `0.1.0`, and the other three hold text to replace. The body has the sections "When to use" and "Steps".

The command does not register the skill. It prints the lines to add under `skills:` in `coworker.yaml`; until they are there, `ww skill list` does not show the skill. It exits with 0, even when the file already exists. The option `--project` is gone, because nothing looks into a project's `.ww/skills/` (QUES-AH).

### DSGN-P — The record of a proposed skill, and of an approved one

This implements PRD-X. The code is `src/ww/memory/pending.py`. Who proposes a skill and the limit of three a day are in [memory-platform](../../memory-platform/design/memory-platform-design.md) DSGN-F. The limit does not apply to an offer that the user keeps from a session's page ([analytics-dashboard](../../ui/features/web-dashboard/design/web-dashboard-design-session-page.md) DSGN-L).

A proposed skill is one file, `~/.ww/pending/skills/<id>.json`. The id is the name in lower case with spaces turned into dashes, and it holds small letters, digits and dashes only (PRD-AG).

| Field | Written | Meaning |
|---|---|---|
| `name`, `description` | at the proposal | what was proposed |
| `tool_call_count` | at the proposal | the number of tool calls in the session; for the training run, the number of sessions with the pattern |
| `source_session` | at the proposal | the session, or the training run, it came from |
| `staged_at` | at the proposal | the time in UTC |
| `status` | at each change | `pending`, `approved`, `rejected` or `expired` |
| `approved_at`, `rejected_at`, `expired_at` | at that change | the time in UTC |
| `sandbox_failures`, `rejected_reason` | when the safety check fails | the reasons as a list, and as one text |

| From | To | Caused by |
|---|---|---|
| `pending` | `approved` | `ww skill approve`, or the Evolution page, when the safety check passes |
| `pending` | `rejected` | `ww skill reject`, the Evolution page, or an approval whose safety check fails |
| `pending` | `expired` | the weekly curator, 30 days after the proposal |

An approval of a `rejected` record is refused (QUES-Q), and the curator looks only at `pending` ones. An approval runs the check first. When it fails, the record becomes `rejected`, with the reasons, so such a record has no `approved_at` and no `rejected_at`. When it passes, the record becomes `approved` only after the skill is in its place. No command deletes a record. A new proposal of the same name replaces the file; only an offer from a session's page is refused when the name is taken.

An approved skill gets a folder with two files (DSGN-F). `SKILL.md` is written once, and a later approval does not change it. Its frontmatter has a `name` and a `description` only; the schema does not apply to it (QUES-AD). `usage.json` is written at each approval, except that of a skill that is approved already and still in its place, which changes nothing: `provenance` is `agent`, `total_calls` is the count of the proposal, `created_at` and `promoted_at` are the two times, `source_session` is copied, and `state` is `active`, so the Evolution page counts the skill at once.

## Open Questions

The feature has one table of open questions, in the [entry file](core-cli-design.md#open-questions). QUES-Z to QUES-AI there are about this part.

## Reversibility

A shipped skill, the schema and the tests are files under version control. An approved skill is removed by hand: the folder `~/.ww/skills/<id>/`, `~/.claude/commands/<id>.md` and, where opencode is switched on, `~/.opencode/instructions/<id>.md`. No command does it.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | DSGN-L to DSGN-P, written from the code at `07fe388` |
| 0.2 | 2026-12-26 | DSGN-L: the skill `pr-mode` |
| 0.3 | 2026-12-26 | DSGN-O, DSGN-P: the rule for names (PRD-AG) |
| 0.4 | 2026-12-26 | DSGN-M to DSGN-P: the schema, the checks, `skill new` and approvals, as built by IMPL-S |
| 0.5 | 2026-12-26 | PRD-V is checked in CI (QUES-AC, walter-worker IMPL-I) |
| 0.6 | 2026-12-26 | The program is called `ww` (walter-worker PRD-X) |
| 0.6.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.6.2 | 2026-12-27 | DSGN-P: the check runs before anything is recorded, and `approved` is written last, as in the code; approving an approved skill again changes nothing |
| 0.7.0 | 2026-12-27 | DSGN-L: the skill `lead-watch`; `pr-mode` 0.2.0 |
| 0.8.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
