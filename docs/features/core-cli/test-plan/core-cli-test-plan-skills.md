---
feature: core-cli
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Core CLI — Test Plan: the shipped skills

This is a part of the [test plan](core-cli-test-plan.md). It tests the [PRD part on the shipped skills](../prd/core-cli-prd-skills.md) and DSGN-L to DSGN-P of the [design part](../design/core-cli-design-skills.md). Identifiers go on from the part [the settings file](core-cli-test-plan-settings.md), which ends at TST-AA.

A result of pass 2026-12-25 means that the named tests passed on that day on Linux, at commit `07fe388`. File names without a folder are in `tests/python/`.

## Test Cases

| ID | Covers | Case | How it runs | Result |
|---|---|---|---|---|
| TST-AB | PRD-R | Every folder in `skills/` has a `SKILL.md`, and the plugin takes its skills from that folder | `test_plugin_packaging.py` `test_plugin_skills_are_the_skills_folder` | pass 2026-12-25 |
| TST-AC | PRD-S | The frontmatter of each shipped skill can be read and has the five required fields | `test_skill_frontmatter.py` `test_frontmatter_has_required_fields`, once for each skill | pass 2026-12-25 |
| TST-AD | PRD-S | No shipped skill has a field outside the schema; names are unique and in lower case with dashes; versions have three parts; triggers are in lower case; `compatibility` is a list | No test yet. By hand: three skills have a field outside the schema, and `compatibility` is a list in none (QUES-Z, QUES-AA); the other rules hold | fail 2026-12-25: a field outside the schema, and `compatibility` as text |
| TST-AE | PRD-T | Each command in a code block has a real first word; each skill the template names is shipped; no skill names a path of the-super-lab's old name | `test_reference_integrity.py` `test_all_skill_code_refs_resolve_in_cli`; `test_upgrade_command.py` `test_every_walter_worker_skill_the_template_names_is_shipped`; `test_repo_hygiene.py` `test_no_shipped_skill_names_the_renamed_repo_as_a_path` | pass 2026-12-25 |
| TST-AF | PRD-T | Each command in a code block is real with its subcommand | No test yet (QUES-AF). By hand: every such command was looked up in the command tree, and all exist | pass 2026-12-25 |
| TST-AG | PRD-U | No shipped skill holds `$` followed by a digit | `test_skill_frontmatter.py` `test_no_positional_parameters`, once for each skill | pass 2026-12-25 |
| TST-AH | PRD-V | A changed text comes with a changed version | No test yet (QUES-AC). By hand, with `git diff aee499f..07fe388 -- skills`: of the five skills that changed and stayed, only `dashboard` has a new version | fail 2026-12-25: four versions did not change |
| TST-AI | PRD-W | `skill new` writes the five required fields and says how the skill is found, or that nothing finds it | `test_skill_frontmatter.py` `test_scaffold_conforms`; `test_cli.py` `test_skill_new`, `test_skill_new_project`, `test_project_says_nothing_discovers_that_directory`, `test_global_says_which_base_the_path_is_relative_to` | pass 2026-12-25 |
| TST-AJ | PRD-W | `skill new` refuses a NAME that is not in lower case with dashes, or that leaves the skills folder | No test yet. By hand, in a temporary home folder: `My Skill`, `foo: bar` and `a/../../../escaped` are all accepted (QUES-AE) | fail 2026-12-25: every NAME is accepted |
| TST-AK | PRD-X | A proposal is recorded as `pending`; after 30 days it is `expired`, unless it was decided; the same approved file goes to both command folders, or only to Claude Code's when opencode is off | `test_pending.py` `test_stage_and_list`, `test_expire_old_items`, `test_recent_items_not_expired`, `test_already_approved_not_expired`, `test_the_two_dirs_stay_equal`, `test_with_opencode_off_only_the_claude_dir_gets_it`. Approving and rejecting are TST-J | pass 2026-12-25 |
| TST-AL | PRD-Y | A checkout of the-super-lab has its skill folders, and each skill has a `SKILL.md` with a `name` and a `description` | `test_skill_factory_integration.py` `test_source_has_skill_dirs`, `test_walter_worker_skills_have_skill_md`, `test_source_skills_have_valid_frontmatter`, with `THE_SUPER_LAB_DIR` naming a checkout | pass 2026-12-25 |
| TST-AM | PRD-X | The record of a proposal and the `usage.json` of an approved skill hold the fields of DSGN-P | No test yet. By hand, in a temporary home folder: one approved and one refused proposal | pass 2026-12-25 |

## Test Execution Order

TST-AC first, because the other checks of a skill read a file whose frontmatter is sound. The rest can run in any order.

## Expected Pass Threshold

Every case with a test must pass. TST-AD, TST-AH and TST-AJ fail today; each belongs to an open question that does not block. TST-AL counts as not run where it is skipped, which includes the checks on GitHub.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-R | TST-AB |
| PRD-S | TST-AC, TST-AD |
| PRD-T | TST-AE, TST-AF |
| PRD-U | TST-AG |
| PRD-V | TST-AH |
| PRD-W | TST-AI, TST-AJ |
| PRD-X | TST-AK, TST-AM, TST-J |
| PRD-Y | TST-AL |
| PRD-AF | TST-J |

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | TST-AB to TST-AM |
| 0.2 | 2026-12-26 | Traceability of PRD-AF |
