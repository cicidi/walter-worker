---
feature: skill-commands
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Skill Commands — Implementation Plan

This plan was written after the code shipped. Each task records a unit of work that exists at commit `aee499f`, what it depends on, what it blocks, and the test that proves it. Behavior is defined in the [design](../design/skill-commands-design.md).

## Global Constraints

A bundle skill is plain text: nothing in this feature runs a skill or contacts the network. Every check reads the files in the repository's `skills/` folder, or runs the command-line tool in a temporary folder, and must pass without an API key. A check that needs the the-super-lab checkout skips when the checkout is absent instead of failing. The skills at `aee499f` do not meet every schema rule; the exceptions are open questions in the [design](../design/skill-commands-design.md#open-questions), among them QUES-A, QUES-B, and QUES-D.

## Acceptance Criteria

No open question of this feature is blocking. The feature is done when the tasks below are done, the pytest tests in their Verify lines pass, and each open question in the design is fixed or explicitly accepted by the owner.

## Execution order

IMPL-A first, because the schema decides what the scaffold writes and what the skills must contain. IMPL-B and IMPL-C depend on IMPL-A and can proceed in parallel. IMPL-D depends on IMPL-B, because the text checks read the skills that IMPL-B brings into shape. IMPL-E and IMPL-F depend on nothing and can run at any time.

## IMPL-A — Schema file and frontmatter check

Write the frontmatter rules in `skills/SCHEMA.md` and check the five required fields of every folder under `skills/` (DSGN-B). Depends on: nothing. Blocks: IMPL-B and IMPL-C.

Verify: `tests/python/test_skill_frontmatter.py` `test_frontmatter_has_required_fields` passes for each of the nine skills.

## IMPL-B — The nine bundle skills

Keep the nine skills listed in the design in `skills/`, each with frontmatter in the schema's shape (DSGN-A). Depends on: IMPL-A. Blocks: IMPL-D.

Verify: `tests/python/test_skill_frontmatter.py` `test_frontmatter_has_required_fields` passes, and `tests/analytics/test_install.py` `test_install_always_installs_the_core_init_skill` passes.

## IMPL-C — The `skill new` scaffold

Make `coworker skill new` write frontmatter in the schema's shape and print how to register the skill (DSGN-D). Depends on: IMPL-A. Blocks: nothing.

Verify: `tests/python/test_skill_frontmatter.py` `test_scaffold_conforms` passes, and `tests/python/test_cli.py` `test_skill_new`, `test_skill_new_duplicate`, and `test_skill_new_project` pass.

## IMPL-D — Checks on a skill's text

Check code-block commands against the command-line tool, template-named skills against `skills/`, and every skill for old repository paths and for `$` followed by a digit (DSGN-C). Depends on: IMPL-B. Blocks: nothing.

Verify: `tests/python/test_reference_integrity.py` `test_all_skill_code_refs_resolve_in_cli`, `tests/python/test_upgrade_command.py` `test_every_walter_worker_skill_the_template_names_is_shipped`, `tests/python/test_repo_hygiene.py` `test_no_shipped_skill_names_the_renamed_repo_as_a_path`, and `tests/python/test_skill_frontmatter.py` `test_no_positional_parameters` pass.

## IMPL-E — Review-queue record and promoted skill

Write the record fields and status changes of a proposed skill, and the files of a promoted one (DSGN-E). The commands that call this work are the core CLI's task for `skill`. Depends on: nothing. Blocks: nothing.

Verify: `tests/python/test_pending.py` `test_stage_and_list`, `test_approve`, `test_reject`, `test_expire_old_items`, `test_already_approved_not_expired`, and `test_promote_writes_to_both` pass.

## IMPL-F — Checks against the-super-lab

Check that the the-super-lab checkout has its two skill folders, that each skill folder has a `SKILL.md`, and that each `SKILL.md` has a `name` and a `description` (DSGN-B). Depends on: nothing. Blocks: nothing.

Verify: on a machine with the checkout, `tests/python/test_skill_factory_integration.py` `test_source_has_skill_dirs`, `test_walter_worker_skills_have_skill_md`, and `test_source_skills_have_valid_frontmatter` pass; without it they are reported as skipped.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created as a record of shipped work at `aee499f`, with Verify lines (ARD-G) |
