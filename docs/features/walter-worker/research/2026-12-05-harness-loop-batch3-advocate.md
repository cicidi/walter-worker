# Advocate report: harness loop, batch 3

Date: 2026-12-05. Reviews `2026-12-05-harness-loop-batch3.md`. Read-only pass; nothing was changed
except this file. The hook was exercised on a copy in a throwaway repo, with `git -c core.hooksPath=.githooks`.

## Fix 1 — the SKILL.md test: AMENDED (the proposed rule is too loose)

Evidence
- The failure is real: `pytest tests/python/test_skill_factory_integration.py -k TestSuperLabSource`
  gives 1 failed, 4 passed, at line 61.
- `spec-html-standard/` is the only folder under the-super-lab `skills/` or `personal-skills/` with no
  `SKILL.md`. It holds three `.md` files, each starting with a `# ` heading, no front matter.
- 23 of the 28 folders there have only `*.md` files at top level (22 of the 27 real skills). Under
  "all top-level entries are `*.md` means not a skill", any of those 22 could lose `SKILL.md`, or have it
  renamed to `skill.md` or `README.md`, and the test would stay green. The test would keep its
  purpose for 5 folders only.
- Installer: `setup/install.sh:419` globs `*/SKILL.md`; `:556-557` skips a folder without `SKILL.md`,
  with no warning. So the installer does not deploy this folder.
- Yet `~/.claude/skills/spec-html-standard/` and `~/.cursor/skills/spec-html-standard/` exist (created
  Nov 26 00:38, files Nov 27 00:39, identical to the source today). The folder never had a committed
  `SKILL.md` (`git log -- skills/spec-html-standard/SKILL.md` is empty) and the skip guard dates from
  7c1a36c (2026-09-24). Origin not determined: a hand copy, or an uncommitted `SKILL.md` present for a
  day. Nothing refreshes those two copies, so they will go stale.

What to change
- Recommended: a named exception. `REFERENCE_FOLDERS = {"spec-html-standard"}` in the test, with a
  comment citing ARD-AJ / ARD-BX. No hole; a second reference folder turns the test red once, visibly.
- If a name list is unwanted: skip a folder only when every top-level entry is `*.md`, none is named
  `skill.md` in any letter case, and none starts with `---`. A renamed `SKILL.md` keeps its front
  matter, so it is caught. Remaining hole: `SKILL.md` deleted from a skill that has sibling `.md` files.
- Outside this batch: decide whether the installer should deploy reference folders. The skills cite
  them by repo path (`spec-write/SKILL.md:31`, `spec-review/SKILL.md:58`, `spec-pipeline/SKILL.md:85`).

## Fix 2 — turn on the pre-commit hook: AMENDED ("no code change" is refuted)

Evidence, from running the hook
- Works on a first commit, on a new file, from a linked worktree and from a subfolder of one.
  Blocks a body change with no bump (exit 1, clear message); passes with a bump.
- Silent block: editing a `SKILL.md` that has no `version:`, removing the `version:` line, or deleting
  a `SKILL.md` all exit 1 with no message. Cause: `set -euo pipefail` plus a `grep` that finds nothing
  inside `$(get_version ...)` at lines 29-30 ends the script before lines 32-35 can print. Deleting a
  skill is legitimate work and would fail with no explanation.
- Hole: line 30 reads the working file, not the index. Body staged, bump made but not staged: the
  commit passes and contains no bump.
- Line 39 ends in `|| true`, so the condition is always true. Harmless, dead.
- All 9 `skills/*/SKILL.md` have a `version:` line today; none would be caught on that ground.
- No tool commits on its own: a grep of `src/coworker`, `setup/*.sh` and `.github` for `git commit`,
  `hooksPath`, `.git/hooks` finds only `skills/walter-worker-fix/SKILL.md:59`, an agent-run commit,
  which is the intended target. The body of `coworker sync` was not read.
- Relative `core.hooksPath = .githooks` is correct for worktrees: git resolves it from each worktree's
  top folder, so each runs its own branch's copy. A worktree whose branch has no `.githooks/` gets no
  check and no warning. The main `.git/config` has no `hooksPath` now.
- `CLAUDE.md`: "Development Loop" (line 56) is inside `<!-- PROTECTED:CRITICAL-RULES -->` (lines 5-61,
  the whole file), and line 27 says not to modify PROTECTED blocks. The block mirrors
  `src/coworker/templates/project_claude_md.py`. Wrong place.
- Not checked: `git rebase`, and whether `coworker upgrade` rewrites the project `CLAUDE.md`.

What to change
- Before turning it on, fix the silent block: end both pipelines in `get_version` (lines 16, 18) with
  `|| true`, and add `--diff-filter=ACMR` on line 6 so deleted files are skipped.
- Read the staged file: `get_version ":$f"` through `git show`, not the working copy.
- Put the note in `README.md` (setup section) or below line 61 of `CLAUDE.md`, not in the block.
- The setting changes behaviour for every session that shares the clone, the co-tenant agent
  included. It is a user decision; the reviewer did not run `git config`.

## Fix 3 — the template's State line: CONFIRMED, with two corrections to the research

Evidence
- No test pins the text: a grep of `tests/` for `state-{taskname}` and `docs/state/state-` is empty;
  `test_templates.py` and `test_local_claude_md.py` assert nothing on `State:` or `docs/state`.
- Existing files are not rewritten. `generate_local_claude_md` has two callers: `cli.py:307` (init,
  only when the file is absent; an existing file gets `update_project_info` only, `cli.py:296-305`)
  and `adapters/claude.py:369` (feature activation, only when the file is absent). `upgrade`
  (`cli.py:723`) does not call it; its body was not read.
- The session-start hook does read `docs/state/todo.md`:
  `src/coworker/analytics/hooks/on-session-start.sh:96`. The research gives the path without `src/coworker/`.
- "Retired" is overstated. `coworker state-update` still exists and still writes
  `docs/state/state-<task>.md` (`cli.py:331-378`, line 360), with tests in `test_state_update.py`.
  Only its Stop-hook registration was removed (`adapters/claude.py:276-283`).
- Other texts: `project_claude_md.py:31-32` and `CLAUDE.md:31-32` name the folder `docs/state/` only,
  which fits `todo.md`. No hit in the rest of `src/coworker/templates/`, in `skills/`, or in
  `setup/install.sh` beyond the folder name (`:600-607`).

What to change
- Make the proposed edit. Add one assertion in `tests/python/test_templates.py` that the template
  names `docs/state/todo.md` and no longer contains `state-{taskname}`.
- Correct the hook path in the research, and say in the commit that `coworker state-update` remains.
  Whether to retire that command is a separate decision.
