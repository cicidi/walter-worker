# Research: harness loop, batch 3 (three small fixes)

Date: 2026-12-05. Written before any change, for an adversarial review (global CLAUDE.md section 0.5).

## Fix 1 — a test that is red on the developer's machine and skipped everywhere else

**Now.** `tests/python/test_skill_factory_integration.py::TestSuperLabSource::test_walter_worker_skills_have_skill_md`
walks `~/project/the-super-lab/skills/` and fails when a folder with top-level files has no
`SKILL.md`. It fails on `spec-html-standard/`, which holds three standard files
(`SPEC-PRESENTATION.md`, `SPEC-HTML-STANDARD.md`, `MERMAID-PATTERNS.md`) and no `SKILL.md`.

**Evidence.**
- The folder is deliberate: the-super-lab's decision history (ARD-AJ, ARD-BX) puts the
  presentation standards there.
- The installer's rule is "a skill is a folder with `SKILL.md`": `setup/install.sh:419` globs
  `skills/*/SKILL.md`. the-super-lab's own checker does the same (`tools/check_skills.py:41,119`).
- The next test in the same class, `test_source_skills_have_valid_frontmatter`, already skips
  folders without `SKILL.md`.
- Cost of leaving it: `~/.coworker/scripts/code-scanner.py` runs every 30 minutes and has
  logged "CRITICAL: Tests: 1 failing" each time (`/tmp/code-scanner-cron.log`); another
  session's `docs/state/todo.md` says "every full run deselects it".

**Proposed.** Keep the test's purpose (catch a skill that lost its `SKILL.md`) and accept a
folder of reference documents: a folder whose top-level entries are all `*.md` files is not a
skill. A folder with anything else (scripts, `tests/`, sub-folders) and no `SKILL.md` still fails.

## Fix 2 — the pre-commit hook is never run

**Now.** `.githooks/pre-commit` blocks a commit that changes a `SKILL.md` without changing its
`version:`. `git config core.hooksPath` is unset in `~/project/walter-worker` and `.git/hooks`
holds only samples. No workflow, test or installer step runs the hook (`grep -rn pre-commit`
finds only the hook itself); CI lints it with shellcheck (PR #38).

**Proposed.** Run `git config core.hooksPath .githooks` in the main clone (worktrees share the
setting). Add one line to `CLAUDE.md` under "Development Loop" telling a fresh clone to do the
same. No code change.

**Risk.** From then on a session that edits a `SKILL.md` without a version bump is stopped at
commit. That is what the hook is for; `--no-verify` remains.

## Fix 3 — the project template still points at the retired state file

**Now.** `src/coworker/templates/local_claude_md.py:30` writes
"State: `docs/state/state-{taskname}.md`" into every new `CLAUDE.local.md`. The Stop hook that
wrote those files was retired (`adapters/claude.py:276-279`), and
`analytics/hooks/on-session-start.sh` now reads `docs/state/todo.md` and asks the agent to
keep it current.

**Proposed.** Change the line to "State: `docs/state/todo.md` (unfinished work; read at
session start)". Existing `CLAUDE.local.md` files are not rewritten.

**To check.** Whether a test pins the old text, and whether `coworker upgrade` or
`coworker init` would rewrite that line in existing files.

## Outcome (after the adversarial review)

The review is in `2026-12-05-harness-loop-batch3-advocate.md`.

- Fix 1, amended: the "all `*.md`" rule was too loose (22 of the 27 real skills are
  markdown-only). The test now skips a named set, `REFERENCE_ONLY_DIRS = {"spec-html-standard"}`.
- Fix 2, not done: turning the hook on changes every session that shares the clone, so it
  waits for the user. The review also found that the hook exits 1 with no message when a
  `SKILL.md` is deleted or has no `version:`, and that it reads the working file instead of
  the index. Those must be fixed before it is turned on.
- Fix 3, done as proposed, with one assertion added in `tests/python/test_templates.py`.
  Correction to the research: `coworker state-update` still exists and still writes
  `docs/state/state-<task>.md` when called by hand (`cli.py:360`).

Verified: whole suite with no test deselected and `COWORKER_DASHBOARD_PASSWORD` unset —
1236 passed (before: the same run needed one test deselected).
