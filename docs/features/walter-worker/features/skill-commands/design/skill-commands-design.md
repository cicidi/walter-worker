---
feature: skill-commands
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Skill Commands — Design

Requirements are in the [PRD](../prd/skill-commands-prd.md). Decisions are in the [decision history](../decision-history/skill-commands-decision-history.md). Behavior below was read from the code, the skills, and the tests at commit `aee499f`; every file path in this document names a file at that commit. Where the code or a skill does not meet a requirement, the gap is an Open Question, and this document does not pick a side.

This feature implements part of PRD-B of the [parent walter-worker PRD](../../../prd/walter-worker-prd.md). Terms such as skill, command, and hook are defined in the [parent glossary](../../../design/walter-worker-design.md#glossary); terms used only here are in [Terms](#terms).

## Problem Statement

walter-worker ships skills of its own, and for a long time nothing said what a correct one looks like. Skills declared their trigger phrases in three different places in the frontmatter, some had no version, and a consolidation pass deleted three skills that the installer and the global `CLAUDE.md` template still pointed at (commits `3c04eda`, `cffd203`, `170f530`). One skill told users to run `coworker knowledge summarize` for months while no such command existed (`6da17ab`). A skill is plain text, so none of these mistakes fails loudly: the user only finds out when the AI tool follows the text.

## Solution

One written schema, `skills/SCHEMA.md`, fixes the frontmatter shape. A set of pytest checks reads every bundle skill and fails when a required field is missing, when a code block names a command the command-line tool does not have, when the global template names a skill that is not shipped, or when the text contains a pattern an AI tool would rewrite. `coworker skill new` scaffolds a file that already passes the frontmatter check. Proposed skills wait as JSON records that carry their origin and their status.

## User Stories

The user stories are in the [PRD](../prd/skill-commands-prd.md#user-stories).

## Implementation Decisions

The checks run over the files in `skills/` of the repository, not over the copies on a user's machine, so they prove what ships and nothing about what is installed (ARD-A, ARD-E). The reference check reads only fenced code blocks, which are the lines between two lines that start with three backticks, because a sentence such as "show current coworker config status" would otherwise be read as an invocation of `coworker config` (ARD-E). Only the operational skills live in this repository (ARD-C).

## Design

### DSGN-A — The bundle skills

At `aee499f` the folder `skills/` holds nine skill folders and the schema file. Each skill folder holds exactly one file, `SKILL.md`. This implements PRD-A.

| Skill | Version | What it is for (from its `SKILL.md`) |
|---|---|---|
| `dashboard` | 0.1.2 | Starting the analytics dashboard, importing session data, and starting or stopping the import daemon, through `coworker analytics` |
| `feature` | 0.3.0 | Creating, editing, activating, deactivating, listing, showing, and removing features through `coworker feature`, and moving the session into a feature's worktree |
| `init` | 0.1.0 | Running `coworker init` to scan a project and write its configuration |
| `knowledge` | 0.1.0 | Summarizing recorded sessions through `coworker knowledge`, and a second branch that writes note cards into an Obsidian vault |
| `memory` | 0.2.0 | Searching stored memories and the knowledge graph through `coworker memory query`, `search`, and `stats` |
| `project` | 0.1.0 | Managing the project catalog through `coworker project` |
| `status` | 0.2.0 | Running `coworker status` and explaining its sections |
| `walter-worker-fix` | 0.2.0 | Fixing walter-worker's own source: analyze, edit, test, commit on a branch, open a pull request, then distribute |
| `walter-worker-upgrade` | 0.2.0 | Updating the installation: pull the latest code, run the installer again, merge template changes with `coworker upgrade`, restart the dashboard, and verify |

Seven skills wrap `coworker` commands and two maintain the installation, which is the split ARD-C and ARD-D record. The commands each skill wraps are specified in the feature that owns them: the [core CLI](../../core-cli/design/core-cli-design.md), the [feature system](../../feature-system/design/feature-system-design.md), the [analytics dashboard](../../analytics-dashboard/design/analytics-dashboard-design.md), the [memory platform](../../../../memory-platform/design/memory-platform-design.md), and [session knowledge](../../session-knowledge/design/session-knowledge-design.md). How a bundle skill reaches Claude Code and OpenCode is in the [setup and deploy design](../../setup-deploy/design/setup-deploy-design.md), clause DSGN-C: a bundle skill is installed as a Claude Code command when the user selects it, and `init` is always installed.

The `knowledge` skill's text describes more than the code does. That gap is tracked in the [session knowledge design](../../session-knowledge/design/session-knowledge-design.md#open-questions) as its open question QUES-I, because the missing behavior belongs to those commands.

### DSGN-B — The frontmatter schema

`skills/SCHEMA.md` says every skill's `SKILL.md` must begin with YAML frontmatter (YAML is a plain-text format of `key: value` lines). The table lists each rule in that file and what checks it today. The check is `tests/python/test_skill_frontmatter.py` `test_frontmatter_has_required_fields`, which runs once per folder under `skills/`.

| Field | Required | Rule in `SCHEMA.md` | Checked today |
|---|---|---|---|
| `name` | yes | Lower-case words joined by dashes (kebab-case), unique within the repository | Only that the key is present |
| `version` | yes | A semantic version such as `0.1.0`; it must change when the skill's body changes | That it is a non-empty text value. The change rule is checked only by a commit hook that is not installed (DSGN-C) |
| `description` | yes | Plain text that says what the skill does | Only that the key is present |
| `triggers` | yes | A list of lower-case phrases; the skill is relevant when any of them appears in the request | That it is a list with at least one item |
| `when-to-use` | yes | Plain text that says in which situation the skill applies | That it is non-empty text |
| `aliases` | no | Other trigger phrases, kept for older skills | Not checked |
| `license` | no | A license identifier such as `MIT` | Not checked |
| `compatibility` | no | A list of the AI tools the skill is written for | Not checked |
| any other key | — | Not permitted | Not checked |

The check also fails when the file does not start with `---`, has no closing `---`, or the text between them is not a YAML mapping. Because YAML reads `0.2` as a number, a two-part version fails the check; a three-part version such as `0.2.0` is read as text and passes.

Read against the schema by hand at `aee499f`, all nine bundle skills have the five required fields in the checked form. Two things do not match the schema and no check catches them. The `status` skill carries a key the schema does not name, `user-invocable: true` (QUES-A). All nine skills write `compatibility` as one comma-separated text value such as `claude-code,opencode`, where the schema's example and rule show a list (QUES-B). Kebab-case, uniqueness, the version's format, and lower-case triggers are true of the nine skills today but are not checked (QUES-C). These rules implement PRD-B, except for QUES-A, QUES-B, and QUES-C.

walter-worker's own code reads only three of the fields. `init --project` reads `name` and `description` when it lists a project's skills (`src/coworker/config.py`). The installer reads `name` when it builds its skill menu (`setup/install.sh`). The dashboard reads `description` and `when-to-use` when it shows one skill (`src/coworker/dashboard/app.py`). Which fields each AI tool reads is UNKNOWN from this repository; the schema file says the AI reads `description`, `triggers`, and `when-to-use`.

Skills from the-super-lab follow a smaller contract. `tests/python/test_skill_factory_integration.py` requires that the checkout has `CONVENTIONS.md`, a `skills/` folder, and a `personal-skills/` folder. It also requires that every skill folder in `skills/` with at least one file at its top level has a `SKILL.md`, except the folder named `spec-html-standard`, which holds reference documents. Finally, every `SKILL.md` in either folder must have frontmatter with a `name` and a `description`. The whole file is skipped when the checkout is absent. It looks at `$THE_SUPER_LAB_DIR`, or `~/project/the-super-lab` when that variable is unset; it does not try the second location the installer falls back to (QUES-H). This implements PRD-H on machines that have the checkout.

### DSGN-C — Checks on a skill's text

| What must hold | Check | Limits |
|---|---|---|
| A `coworker` command shown in a code block exists | `tests/python/test_reference_integrity.py` `test_all_skill_code_refs_resolve_in_cli` | Reads only fenced code blocks and skips comment lines. A reference passes when its first word is a real top-level command or group, so a wrong subcommand under a real group passes (QUES-G). Text outside code blocks is never checked |
| Every skill the global template names is shipped | `tests/python/test_upgrade_command.py` `TestTemplateSkillReferences` | Looks only for names that start with `walter-worker-` |
| The `init` skill exists and is installed unchanged | `tests/analytics/test_install.py` `test_install_always_installs_the_core_init_skill` | Runs the installer against a temporary home folder |
| No skill names the skill repository's old name as a path | `tests/python/test_repo_hygiene.py` `test_no_shipped_skill_names_the_renamed_repo_as_a_path` | Looks for four fixed strings, such as `project/skill-factory` and `SKILL_FACTORY_DIR` |
| No skill contains `$` followed by a digit | `tests/python/test_skill_frontmatter.py` `test_no_positional_parameters` | Applies to every line of the file, inside and outside code blocks (ARD-F) |

These checks implement PRD-C and PRD-D within the limits in the third column.

PRD-E, the rule that a version changes with the text, has one mechanism: the commit hook `.githooks/pre-commit`, which refuses a commit that stages a changed `skills/*/SKILL.md` whose `version` is unchanged (ARD-B). Its behavior and its defects are specified in the [dev-tooling design](../../dev-tooling/design/dev-tooling-design.md), clause DSGN-E. Nothing installs that hook, and the checks that run on every pull request do not compare versions, so today a skill's text can change without a version change and nothing reports it (QUES-D). PRD-E is therefore not enforced.

### DSGN-D — The file `skill new` writes

Where `coworker skill new NAME` writes, and that it refuses to overwrite, is stated in the [core CLI design](../../core-cli/design/core-cli-design.md), clause DSGN-F. This clause adds what the file contains and what the command prints (`src/coworker/cli.py`, the `skill new` command).

The new `SKILL.md` has frontmatter with `name` set to NAME exactly as typed, `version: 0.1.0`, a placeholder `description`, two `triggers` (NAME and the placeholder "add a trigger phrase here"), and a placeholder `when-to-use`. The body has a title and two sections, "When to use" and "Steps", with placeholder lines. `tests/python/test_skill_frontmatter.py` `test_scaffold_conforms` proves the frontmatter passes the same field checks as a bundle skill. This implements PRD-F for a NAME that is already kebab-case.

The command does not register the skill. After writing a global skill it prints the three lines to add under `skills:` in `coworker.yaml` and notes that the path is relative to `~/.coworker`; until the user adds them, `coworker skill list` does not show the new skill. After writing a project skill with `--project` it prints a note that nothing discovers a project's `.coworker/skills/` folder, so the skill is not seen until something is pointed at it (QUES-I). The command exits with status 0 in every case, including when the file already exists.

NAME is not checked. A NAME with capital letters or spaces produces a `name` the schema forbids, a NAME that contains `/` or `..` creates the folder outside the skills folder, and a NAME with a colon produces frontmatter that is not valid YAML (QUES-F; read from the code, not reproduced).

### DSGN-E — The review-queue record and the promoted skill

A proposed skill is one JSON file, `~/.coworker/pending/skills/<id>.json`, where the id is the skill's name in lower case with spaces turned into dashes. Who writes it, and the limit on how many are written per day, is in the [memory platform design](../../../../memory-platform/design/memory-platform-design.md), clause DSGN-F. The fields are below (`src/coworker/memory/pending.py`).

| Field | Written when | Meaning |
|---|---|---|
| `name`, `description` | The skill is proposed | What the model proposed |
| `tool_call_count` | The skill is proposed | How many tool calls the pattern had in the session |
| `source_session` | The skill is proposed | The id of the session, or of the training run, that proposed it |
| `staged_at` | The skill is proposed | The time in UTC, in the form `2026-12-12T08:00:00Z` |
| `status` | Every change | `pending`, `approved`, `rejected`, or `expired` |
| `approved_at`, `rejected_at`, `expired_at` | The matching change | The time of that change in UTC |
| `sandbox_failures`, `rejected_reason` | An approval fails its safety check | The list of reasons, and the same reasons joined into one text |

| From | To | Caused by |
|---|---|---|
| `pending` | `approved` | `coworker skill approve` or the dashboard's approve action, when the safety check passes |
| `pending` | `rejected` | `coworker skill reject`, the dashboard's reject action, or an approval whose safety check fails |
| `pending` | `expired` | The weekly curator, for a record proposed more than 30 days ago (memory platform DSGN-D) |

Only the curator looks at the current status before it acts. Approve and reject act on a record in any status, which the core CLI design tracks as its QUES-Q. No command deletes a record; proposing a skill with the same name again replaces the file. An approval first writes `approved`, then runs the safety check, and rewrites the record as `rejected` when the check fails. The safety check itself is described in the core CLI design, clause DSGN-F.

A passed approval creates the promoted skill in `~/.coworker/skills/<id>/`. Three facts about it are not stated elsewhere. First, the `SKILL.md` it writes, only when none is there, has frontmatter with just `name` and `description` and a two-line body that names the source session; it does not meet `skills/SCHEMA.md`, and the description is written into the frontmatter without quoting (QUES-E). Second, the file `usage.json` beside it is rewritten on every approval and records `provenance` as `agent`, the tool-call count, the proposal time, the approval time, and the source session. Third, that file's `state` is written as `pending`, with a code comment saying it needs user approval to become active, although the user has just approved it; the dashboard can change the state afterwards (QUES-J). These records implement PRD-G.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether `user-invocable` and a text-valued `compatibility` are allowed in frontmatter | 人决定 | QUES-A, QUES-B |
| Which frontmatter fields each AI tool actually reads | AI 查 | UNKNOWN; `skills/SCHEMA.md` names three, the tools' own documentation was not checked |
| Whether the version rule should be checked on every pull request | 人决定 | QUES-D; dev-tooling QUES-A |
| Whether a promoted skill must meet the schema | 人决定 | QUES-E |
| Whether the README's list of six operational skills should name all nine | 人决定 | Further Notes; `README.md` at `aee499f` |

## Testing Decisions

Every check reads the files in the repository or runs the command-line tool in a temporary folder; none needs a network or an API key. The checks against the-super-lab skip when its checkout is absent, so a clean machine and the automated checks on GitHub verify nothing about PRD-H. The cases are in the [test plan](../test-plan/skill-commands-test-plan.md).

## Out of Scope

The behavior of the five `coworker skill` commands, skill deployment, the proposal limit, and the dashboard's actions are specified in the features the [PRD](../prd/skill-commands-prd.md#out-of-scope) names. Changing an existing skill automatically and rolling a promoted skill back to an earlier text do not exist: the module that holds the review queue says in its own header that only creation is implemented (`src/coworker/memory/pending.py`).

## Further Notes

`README.md` at `aee499f` lists six operational skills (`/dashboard`, `/feature`, `/project`, `/memory`, `/knowledge`, `/status`); nine ship. The parent PRD's Out of Scope says skills are written in the-super-lab and walter-worker only deploys them, which is no longer true of the nine bundle skills. `scripts/migrate_frontmatter.py`, the script that moved the skills to the schema in `3c04eda`, is described in the [dev-tooling design](../../dev-tooling/design/dev-tooling-design.md), clause DSGN-F.

## Alternatives Considered

Keeping trigger phrases under a nested `metadata` key, where some skills had them, was replaced by one top-level shape (ARD-A; the commit names no other alternative). Leaving skills out of the reference check, on the ground that skill prose gives too many false matches, was the earlier choice and was reversed after it hid a missing command; checking prose as well as code blocks was rejected for the same false matches (ARD-E). Keeping general development skills in this repository was rejected in favor of the-super-lab (ARD-C).

## Drawbacks

The schema is prose in a Markdown file and the test is a separate list of required keys, so the two can drift. Most schema rules are not checked at all. The reference check trusts the first word of a command. A skill's meaning is in its prose, which no check reads.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A skill names a command that was renamed or removed | The reference check fails for a changed top-level command; a changed subcommand is not caught (QUES-G) |
| A bundle skill is deleted while the installer or the template still needs it | Two checks fail: the template check and the `init` install check (ARD-D) |
| An installed copy is older than the repository and nobody can tell | Not mitigated: the version rule is not enforced (QUES-D) |
| A proposed skill with a harmful name or description is promoted | The safety check in the core CLI design, with the gaps its QUES-Q and QUES-W record; the unquoted description is QUES-E here |
| The schema and the skills drift apart | Partly mitigated by the required-field check; the remaining rules are QUES-A to QUES-C |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | `skills/status/SKILL.md` has the key `user-invocable: true`, and `SCHEMA.md` says no other keys are permitted. Remove the key, or add it to the schema? | Found by reading the nine skills at `aee499f`. No check looks for unknown keys. | cicidi | no |
| QUES-B | All nine skills write `compatibility` as comma-separated text; the schema shows a list. Which form is the rule? | Found at `aee499f`. No code reads the field. | cicidi | no |
| QUES-C | Kebab-case names, unique names, the version's format, lower-case triggers, and "no other keys" are schema rules with no check. Add them to the frontmatter test? | The nine skills meet the first four today; `status` breaks the last (QUES-A). | cicidi | no |
| QUES-D | A skill's text can change without a version change, because the only check is a commit hook that nothing installs. Check versions on every pull request, or turn the hook on? | Not enforced at `aee499f`. The hook's own state and defects are dev-tooling QUES-A and QUES-B. | cicidi | no |
| QUES-E | A promoted skill's `SKILL.md` has only `name` and `description`, written without quoting, so it does not meet the schema and a description with a colon can produce invalid YAML. Does the schema apply to promoted skills? | Read from `src/coworker/memory/pending.py` at `aee499f`; the YAML failure is not reproduced. The frontmatter test covers only the repository's `skills/` folder. | cicidi | no |
| QUES-F | `skill new` does not check NAME, so it can write a name the schema forbids, a folder outside the skills folder, or invalid YAML. Validate NAME as kebab-case? | Read from `src/coworker/cli.py` at `aee499f`; not reproduced. The same gap for `skill approve` is core-cli QUES-W. | cicidi | no |
| QUES-G | The reference check accepts any command whose first word is a real command or group, so `coworker analytics` followed by a subcommand that does not exist passes. Check the full command? | Read from `tests/python/test_reference_integrity.py` at `aee499f`. | cicidi | no |
| QUES-H | The the-super-lab checks look only at `$THE_SUPER_LAB_DIR` or `~/project/the-super-lab`, while the installer also falls back to `~/project/the-super-lab-worktrees/the-super-lab` since commit `271e684`. Use the installer's rule in the test? | On a machine with only the second layout the checks skip. | cicidi | no |
| QUES-I | `skill new --project` writes into a folder that, as the command itself prints, nothing discovers. Keep the option? | Stated by the command's own output at `aee499f`. | cicidi | no |
| QUES-J | A promoted skill's `usage.json` says `state: pending` right after the user approved it. Should approval write `active`? | Read from `src/coworker/memory/pending.py` at `aee499f`. The dashboard lists skills from this file and can change the state. | cicidi | no |

## Reversibility

A bundle skill, the schema, and each check are files under version control and can be reverted. A file written by `skill new` is removed by deleting its folder. A review-queue record can be moved to `rejected` with `coworker skill reject`, but no command returns it to `pending` or deletes it. A promoted skill is removed by deleting `~/.coworker/skills/<id>/` and the two command files, `~/.claude/commands/<id>.md` and `~/.opencode/instructions/<id>.md`, by hand; no command does it.

## Terms

| Term | Meaning |
|---|---|
| Bundle skill | A skill shipped in this repository's own `skills/` folder, as opposed to one from the-super-lab |
| Frontmatter | The block of `key: value` lines between two `---` lines at the top of a Markdown file |
| Schema | `skills/SCHEMA.md`, the written rules for a bundle skill's frontmatter |
| Scaffold | To create a new file with placeholder content in the right shape |
| Review queue | The folder `~/.coworker/pending/skills/`, one JSON record per proposed skill |
| Promoted skill | A proposed skill the user approved, written under `~/.coworker/skills/` and copied into the AI tools' command folders |
| Operational skill | A skill that wraps `coworker` commands or maintains the installation |
| the-super-lab | The separate repository that holds the general development skills |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`; gaps recorded as QUES-A to QUES-J (ARD-G) |
