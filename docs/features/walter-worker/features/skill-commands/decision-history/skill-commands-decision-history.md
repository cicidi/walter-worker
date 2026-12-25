---
feature: skill-commands
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Skill Commands — Decision History

Decisions about the skills this repository ships and the rules they must meet. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. Only decisions that are in effect at commit `aee499f` are listed, and each names the commit that shows it. Where a commit names no rejected option, the entry says UNKNOWN.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-G | 2026-12-12 | This sub-feature is written from the code at `aee499f`. It specifies the bundle skills, their frontmatter schema, the checks on their text, and the review-queue records. What the `coworker skill` commands do stays in the core CLI design, and gaps are recorded as Open Questions. |
| ARD-F | 2026-12-07 | No bundle skill contains a dollar sign followed by a digit, and a test fails on one. |
| ARD-E | 2026-09-25 | Every `coworker` command a bundle skill shows in a fenced code block must exist in the command-line tool. Text outside code blocks is not checked. |
| ARD-D | 2026-09-25 | `init`, `walter-worker-fix`, and `walter-worker-upgrade` are bundle skills, and tests fail when the installer or the global template needs a skill that is not shipped. |
| ARD-C | 2026-08-02 | This repository keeps only operational skills, the ones that wrap `coworker` commands. General development skills live in the-super-lab. |
| ARD-B | 2026-07-08 | A commit that changes a bundle skill's text must change its `version`; a commit hook in the repository refuses the commit otherwise. |
| ARD-A | 2026-07-07 | Bundle skills share one frontmatter shape, written in `skills/SCHEMA.md`: five required fields and three optional ones. `coworker skill new` writes that shape, and a test checks the required fields of every bundle skill. |

## Evidence Appendix

### ARD-G

Three areas of the command-line tool had little or no specification on 2026-12-12, and the parent decision ARD-B already says a backfill states what the code does today and records each gap as an Open Question. The five `coworker skill` commands were specified on 2026-11-24 in the core CLI design, clause DSGN-F, so repeating them here would give one fact two homes. Rejected: moving the command clauses out of the core CLI design into this feature, which would need edits to existing documents larger than a backfill writer may make. Evidence: the backfill task brief of 2026-12-12 (session note); the [parent decision history](../../../decision-history/walter-worker-decision-history.md), entry ARD-B; `docs/features/walter-worker/features/core-cli/design/core-cli-design.md` at `aee499f`.

### ARD-F

An AI tool replaces `$1`, `$2`, and so on in a skill's text with the words the user typed after the skill's name. The upgrade skill's shell snippet used them as ordinary shell variables, so invoking the skill with arguments rewrote the snippet. Rejected: UNKNOWN; the commit names no alternative. Evidence: walter-worker commit `271e684`, which closes issue #58; `tests/python/test_skill_frontmatter.py` `test_no_positional_parameters` at `aee499f`.

### ARD-E

The reference check first covered only the setup scripts and left skills out on purpose, because skill prose gives too many false matches. That gap is where the drift happened: the `knowledge` skill told users to run `coworker knowledge summarize` while no such command existed, and no test could see it. Limiting the scan to fenced code blocks keeps the false matches out, since a code block is where a skill tells someone to run something. Rejected: leaving skills out of the check, and scanning prose as well. Evidence: walter-worker commit `6da17ab`; the command itself was added in `9ad28ac`.

### ARD-D

A consolidation pass (`e964925`) deleted `skills/init/SKILL.md` although the installer's step "always install the core init skill" reads that file, so every install logged "not found" and installed nothing. The same pass dropped `walter-worker-fix` and `walter-worker-upgrade` although section 9 of the global `CLAUDE.md` template tells the agent to invoke them; they survived only on the author's machine. Both commits restore the files and add a test that fails next time. Rejected: treating the two maintenance skills as general development skills that belong in the-super-lab; the commit says they are walter-worker's own operational skills. Evidence: walter-worker commits `cffd203` and `170f530`.

### ARD-C

The commit message states the rule: walter-worker "now only owns skills that wrap 'coworker' CLI", and it moves fifteen general development skills, such as `auto-tdd`, `research`, and `wayfinder`, to the-super-lab. Rejected: keeping every skill in this repository, which was the state after the consolidation of the same day (`e964925`). The reason for the split is UNKNOWN beyond that sentence. Evidence: walter-worker commit `7c3ad43`; the installer began reading skills from a the-super-lab checkout in `7c1a36c` (2026-09-24).

### ARD-B

The schema says a version "must be bumped when the skill body changes", and the hook was added the next day to hold commits to it. The reason given in the commit is one line, "blocks commits that modify SKILL.md content without bumping the version: field". Rejected: UNKNOWN; the commit names no alternative. The hook is a file in the repository that each clone must turn on, and at `aee499f` nothing turns it on; that state is recorded in the design as QUES-D and in the dev-tooling design, not here. Evidence: walter-worker commit `758fdd8`; `skills/SCHEMA.md` at `aee499f`.

### ARD-A

Before this commit the thirty skills then in the repository declared the same facts in different places: trigger phrases under `metadata.triggers` or `aliases`, the usage text under `metadata.when_to_use`, and some had no version. The commit writes one shape into `skills/SCHEMA.md`, migrates all thirty skills with `scripts/migrate_frontmatter.py`, changes the `skill new` scaffold to emit the shape, and adds the frontmatter test. Rejected: UNKNOWN; the commit names no alternative, and the shapes above are what it replaced. On 2026-09-25 four skills (`dashboard`, `knowledge`, `memory`, and `project`) were found with triggers nested under `metadata` and no `version` or `when-to-use`, and were corrected in `97d114e`. Evidence: walter-worker commit `3c04eda`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-A to ARD-G |
