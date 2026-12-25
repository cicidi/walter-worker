---
feature: skill-commands
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Skill Commands — Test Plan

Each case names the requirement from the [PRD](../prd/skill-commands-prd.md) it covers and the pytest test that implements it at commit `aee499f`. The tests were read, not run, for this document. Tests of the review queue point its folders at a temporary folder; the frontmatter and text checks read the repository's own `skills/` folder.

## Test Cases

| ID | Covers | Case | Pytest test |
|---|---|---|---|
| **TST-A** | PRD-A | Every folder under `skills/` has a non-empty `SKILL.md`; the `init` skill exists and the installer installs it unchanged | `test_skill_factory_integration.py` `test_deployed_skills_have_complete_structure` (skipped without a the-super-lab checkout); `tests/analytics/test_install.py` `test_install_always_installs_the_core_init_skill` |
| **TST-B** | PRD-B | Each bundle skill's frontmatter parses and has the five required fields in the checked form | `test_skill_frontmatter.py` `test_frontmatter_has_required_fields`, once per skill |
| **TST-C** | PRD-B | No bundle skill has a key outside the schema; names are kebab-case and unique; versions have three parts; triggers are lower case; `compatibility` is a list | No test yet; the `status` skill would fail on the extra key, and all nine on `compatibility` (QUES-A, QUES-B, QUES-C) |
| **TST-D** | PRD-C | Every `coworker` command in a skill's code blocks resolves; every `walter-worker-` skill the template names is shipped; no skill names an old repository path | `test_reference_integrity.py` `test_all_skill_code_refs_resolve_in_cli`; `test_upgrade_command.py` `test_every_walter_worker_skill_the_template_names_is_shipped`; `test_repo_hygiene.py` `test_no_shipped_skill_names_the_renamed_repo_as_a_path` |
| **TST-E** | PRD-C | A code block that names a subcommand which does not exist under a real group fails | No test yet; passes wrongly today (QUES-G) |
| **TST-F** | PRD-D | No bundle skill contains `$` followed by a digit | `test_skill_frontmatter.py` `test_no_positional_parameters`, once per skill |
| **TST-G** | PRD-E | A changed skill text with an unchanged version is reported | No pytest test; only the commit hook checks it, and nothing installs or runs the hook (QUES-D; dev-tooling test plan) |
| **TST-H** | PRD-F | `skill new` writes frontmatter that passes the field checks, reports "Created", and reports "Already exists" without overwriting on a second run | `test_skill_frontmatter.py` `test_scaffold_conforms`; `test_cli.py` `test_skill_new`, `test_skill_new_project`, `test_skill_new_duplicate` |
| **TST-I** | PRD-F | `skill new` refuses a NAME that is not kebab-case or that contains a path separator | No test yet; not implemented (QUES-F) |
| **TST-J** | PRD-G | A proposed skill is recorded as `pending` with its name; approval, rejection, and expiry each set the matching status; an approved record is not expired | `test_pending.py` `test_stage_and_list`, `test_approve`, `test_reject`, `test_expire_old_items`, `test_recent_items_not_expired`, `test_already_approved_not_expired` |
| **TST-K** | PRD-G | A promoted skill is written to both command folders, and the two folders hold the same file names | `test_pending.py` `test_promote_writes_to_both`, `test_the_two_dirs_stay_equal` |
| **TST-L** | PRD-G | The promoted `SKILL.md` and `usage.json` hold the origin fields the design lists | No test yet; the two tests above check only that the command files exist |
| **TST-M** | PRD-H | The the-super-lab checkout has both skill folders, each skill folder has a `SKILL.md`, and each has a `name` and a `description` | `test_skill_factory_integration.py` `test_source_has_skill_dirs`, `test_walter_worker_skills_have_skill_md`, `test_source_skills_have_valid_frontmatter` (all skipped without the checkout) |

Not covered today: unknown frontmatter keys and the unchecked schema rules (TST-C), a wrong subcommand in a code block (TST-E), the version rule (TST-G), NAME validation (TST-I), and the contents of a promoted skill (TST-L). Also untested: the record fields `source_session`, `staged_at`, `sandbox_failures`, and `rejected_reason` by name, the note `skill new --project` prints (QUES-I), and the `skill pending`, `approve`, and `reject` commands at the command level, which the core CLI test plan lists as its own gap. The open questions are in the [design](../design/skill-commands-design.md#open-questions).

## Test Execution Order

Run `test_skill_frontmatter.py` first, because the other checks assume the frontmatter parses. Then `test_reference_integrity.py`, `test_repo_hygiene.py`, and `test_upgrade_command.py` in any order, then `test_pending.py`, then `test_cli.py`. `tests/analytics/test_install.py` runs the installer and is the slowest, so it goes last. `test_skill_factory_integration.py` can run at any point.

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%. A skipped test counts as not run: on a machine without a the-super-lab checkout, which includes the automated checks on GitHub, TST-M verifies nothing and TST-A is verified only by the installer test. TST-C, TST-E, TST-G, TST-I, and TST-L have no test, so the parts of PRD-B, PRD-C, PRD-E, PRD-F, and PRD-G they name are not verified by automation. TST-C and TST-E would fail today if written as stated.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |
| PRD-B | TST-B, TST-C |
| PRD-C | TST-D, TST-E |
| PRD-D | TST-F |
| PRD-E | TST-G |
| PRD-F | TST-H, TST-I |
| PRD-G | TST-J, TST-K, TST-L |
| PRD-H | TST-M |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with one or more cases per requirement, mapped to the pytest tests at `aee499f`; untested behavior listed (ARD-G) |
