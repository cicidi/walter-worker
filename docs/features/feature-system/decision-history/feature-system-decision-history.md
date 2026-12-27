---
feature: feature-system
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Feature System — Decision History

Decisions about `coworker feature`. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected.

ARD-Q to ARD-U are in [part 02, the PR mode](feature-system-decision-history-02-pr-mode.md).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| **ARD-K** | 2026-12-25 | walter-worker writes `FEATURE` again, and only that word. Every feature block in a `CLAUDE.local.md` is its own, whatever its name. `WW-FEATURE` is still read. Replaces ARD-I and ARD-J. |
| ~~ARD-J~~ | 2026-12-25 | ~~`coworker feature activate` writes `WW-FEATURE`. A `FEATURE` block counts as walter-worker's own only when its name is a feature on record; any other is left alone.~~ Replaced by ARD-K. |
| ~~ARD-I~~ | 2026-12-25 | ~~walter-worker gets a marker word of its own, `WW-FEATURE`. First step, done: every reader knows it, and its block counts before a `FEATURE` block in the same file. Nothing writes it yet; the writers change in a later release.~~ Replaced by ARD-K. |
| **ARD-H** | 2026-12-14 | A new session is given fixed facts next to the handoff, as the-super-lab's ARD-DD decides. Notes are kept under one name for a repository. |
| **ARD-G** | 2026-12-14 | The hooks enforce a feature before an edit, and read and write the handoff in the tracker, as the-super-lab's ARD-DB and ARD-DC decide. |
| **ARD-F** | 2026-12-07 | Old `INITIATIVE` markers in known `CLAUDE.md` / `CLAUDE.local.md` files are migrated to `FEATURE` by `coworker upgrade`, with a backup. The read-side shims for the old name stay, marked deprecated, and are removed after 0.2.0 (issue #60). Amends ARD-C. |
| ARD-P | 2026-12-05 | Every automated test gets its own rules file and its own project catalog. |
| ARD-O | 2026-12-05 | A switch of a standing rule is written at once into every catalog checkout and worktree whose `CLAUDE.local.md` has an active feature or a rules block. The worktrees come from `git worktree list`. |
| ARD-N | 2026-12-05 | The standing rules are switched on a Rules page of the dashboard, one switch per rule. |
| ARD-M | 2026-12-05 | Activation writes the enabled standing rules into `CLAUDE.local.md` between markers of their own. Activating again replaces the block, and with no rule enabled the block is removed. |
| ARD-L | 2026-12-05 | Standing rules are a short list the user picks by hand and keeps in `~/.coworker/rules.yaml`, with an on-off flag for each. |
| **ARD-E** | 2026-11-24 | The review-fix pass for this backfill is applied as edits larger than the 10-line/200-character limit, authorized by the owner's 2026-11-24 instruction to decide the approach ("你自己看着弄"). |
| **ARD-D** | 2026-11-24 | Where the code does not meet a requirement, the PRD keeps the requirement, the design states what the code does today, and the gap is a design Open Question for the owner to decide. |
| **ARD-A** | 2026-11-24 | The uncommitted 2026-11-04 `initiative-system` drafts are renamed to `feature-system` and rewritten whole in their first commit. Their IDs were never published, so no old-to-new table is kept. |
| **ARD-C** | 2026-09-24 | The "initiative" concept is renamed "feature". The old folder, markers, and command group keep working in place; nothing is migrated automatically. |
| **ARD-B** | 2026-09-24 | Activation writes only the project's `CLAUDE.local.md`, and the block there is the only record of which feature is active. |

## Evidence Appendix

### ARD-K

The owner decided this on 2026-12-25 (session beb7906e): the earlier harness, ai-coworker, is walter-worker's own former name, so no other tool writes the word `FEATURE`, and one word is to be used. That takes away the reason of ARD-I, which was that two tools write the same word.

The rule of ARD-J for telling who owns a `FEATURE` block is dropped with it. Without a second word, keeping that rule would do harm: a leftover block whose feature is no longer on record would stay in the file, and as the first `FEATURE` block it would be read as the active feature.

The readers keep `WW-FEATURE`, because master wrote it from the merge of pull request 163 until this change. Such a block still counts first, and the next activation in that checkout replaces it. No `CLAUDE.local.md` on the owner's machine had one on 2026-12-25. Rejected: a migration of these blocks in `coworker upgrade`, for the same reason.

### ARD-J

**后来的修改。** ARD-K takes this back.

The owner chose the `ww` prefix on 2026-12-25 (session 4f144b5f), which confirms the word of ARD-I. No `CLAUDE.local.md` that shows the clash was at hand, so the rule for old blocks is the AI's: walter-worker keeps a record of each of its features in `~/.coworker/features/`, and a name without a record is not its own.

The cost of a wrong guess is small. A leftover walter-worker block of a feature that was removed stays in the file, but the `WW-FEATURE` block counts first. Rejected: removing every `FEATURE` block, as before, because that deletes the other harness's block.

A session that started before the readers were released (PR #145) reads only `FEATURE`, so its edit gate can refuse edits in a checkout activated after this change. Such a session has to be restarted.

### ARD-I

**后来的修改。** ARD-J carried out the second step. ARD-K takes both back.

The owner's PRD of 2026-12-23, item P1-5 (given in session 4f144b5f on 2026-12-25, not kept in this repository), says the `FEATURE:` marker clashes with the one an earlier harness writes, and asks for a marker that is walter-worker's alone. How the two harnesses clash on a real machine is UNKNOWN here: the earlier harness is not on the machine where this was built, and the PRD's detailed notes were not at hand. Ask the owner for one `CLAUDE.local.md` that shows the clash before the writers change.

The change is split in two because of sessions that are already running. A session keeps the hook files of the plugin version it started with, while the `coworker` command on the machine is rebuilt by the next fresh session. If one release changed the readers and the writers together, `coworker feature activate` would write the new word into a checkout, and an older session's edit gate, which reads only `FEATURE` and `INITIATIVE`, would refuse every edit there. That is inference from how the plugin builds `coworker` (install-and-uninstall design DSGN-B), not an observed failure.

So this step only teaches the readers: the edit gate, the session-start hook, `coworker feature` (the active name, removal), the dashboard's progress page, the merge that protects a block, `coworker purge`, the copy of `CLAUDE.local.md` into a new worktree, and the tech lead's brief (`feature_of` in `src/coworker/lead.py`) (`tests/python/test_own_marker.py`, `tests/hooks/on-session-start.bats`). The word `WW-FEATURE` was chosen by the agent that built this step; the owner may change it before the writers do.

Open for the second step: a block written as `FEATURE` cannot be told apart from the other harness's block of the same form, so the migration needs a rule for which old blocks are walter-worker's. Rejected: changing readers and writers in one release (see above), and reusing the `COWORKER:` prefix of the static and rules blocks (the name is close to the earlier harness's own).

### ARD-H

Five new sessions were asked ten questions on 2026-12-14. None knew the people, the dependencies or every project's path, and a note search from a worktree found 6 notes where the repository had 1277.

Two of the five features had no main issue, so no handoff was ever written for them. The first handoff now opens one.

### ARD-G

The owner decided this on 2026-12-14 after 70 of 84 checkouts turned out to have no feature. The rules and the rejected options are in the-super-lab's spec-driven-development decision history.

Here: the gate fails open, and `CLAUDE.local.md` stays the only record of the active feature (ARD-B).

### ARD-P

Activation writes the enabled rules, so a test that activates a feature would read the developer's own file and pass or fail depending on what is switched on there. After ARD-O a test that switches a rule would also write into the developer's real projects. Rejected: UNKNOWN; the commits name no alternative. Evidence: walter-worker PR #35 (`d44cac8`, the rules file) and PR #42 (`2784a67`, the catalog); the fixtures `_isolate_rules_file` and `_isolate_project_catalog` in `tests/python/conftest.py`.

### ARD-O

After PR #35 a switch changed only the rules file, and a folder got the change at its next activation. Rejected: leaving it that way, because a folder kept old rules until someone activated its feature again. The pull request says the worktrees come from `git worktree list` so that the result does not depend on where worktrees are kept. Why a folder with only a rules block counts too is UNKNOWN (design QUES-Q). Evidence: walter-worker PR #42 (`2784a67`).

### ARD-N

A switch changes a file, so its request follows the dashboard's rule for writes (analytics-dashboard ARD-C). Rejected: UNKNOWN; the pull request names no alternative, and no command was added (design QUES-R). Evidence: walter-worker PR #35 (`d44cac8`).

### ARD-M

A session reads `CLAUDE.local.md` at its start, so the rules reach it there together with the feature. The markers let a later activation replace the block or take it out, so that no old rule stays behind. Rejected: UNKNOWN; the pull request names no other place. Evidence: walter-worker PR #35 (`d44cac8`).

### ARD-L

The description of PR #35 says that the memory store held about 2,600 lessons that no session read. The owner wanted a short list picked by hand. The comment on top of the rules file says what belongs in it: a real habit, a firm requirement, or a safety measure. Rejected: relying on the stored lessons, which had not reached the sessions. Evidence: walter-worker PR #35 (`d44cac8`), its section "Why" as quoted in the draft of PR #141, not read again on 2026-12-25; `_HEADER` in `src/coworker/rules.py`.

### ARD-E

The 2026-11-24 adversarial review of this backfill found one critical, five important, and two worth-discussing findings that touch most sections of the design and the test plan. Applying them as one coherent pass keeps each document consistent with the others at every commit. Rejected: splitting the pass into many edits of at most 10 lines and 200 characters each, which would leave the documents contradicting each other between edits. Evidence: the review report `raw/review/2026-11-24-spec-review-feature-system-gaps.md` (local, not committed).

### ARD-D

The 2026-11-24 fact pass found six places where the code falls short of the requirements (QUES-A to QUES-D and QUES-F) and one standard mismatch (QUES-E). The spec standard's conflict rule is to report and ask, never to pick the spec side or the code side silently. Rejected: lowering the requirements to match the code. Evidence: the design's Open Questions, each citing the code at `a0f4ce0`.

### ARD-A

The drafts claimed a migration command that does not exist, used digit IDs such as `PRD-F1`, and carried the old name that the code had already dropped. Rejected: keeping the old directory name, because every command, marker, and folder in the code now says "feature". Evidence: the drafts in the shared checkout at `docs/features/walter-worker/features/initiative-system/`; `coworker feature --help` at `a0f4ce0`.

### ARD-C

The rename touched the commands, the storage folder, the markers, and the documentation tree. Machines installed earlier hold records under `~/.coworker/initiatives/` and blocks with `INITIATIVE` markers. Reading them in place keeps those machines working without a one-time step the user could miss. Rejected: a forced migration on first run, which would rewrite user files without asking. Evidence: walter-worker commits `4a62aeb` and `4ef6e43`, merged in PR #12 (`ee8c321`).

### ARD-B

The active feature is personal working state: two people on one repository may work on different features. `CLAUDE.local.md` is uncommitted and read by Claude Code at the start of each session, so it is where that state belongs. A separate marker file was rejected because it could disagree with the instruction file the AI actually reads. Evidence: walter-worker commit `4a62aeb`; the `FeatureManager` docstring at `a0f4ce0` ("No global .active marker — single source of truth").

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-24 | Created with ARD-A to ARD-D |
| 0.2 | 2026-11-24 | Review fixes: ARD-E added for the size of the review-fix pass |
| 0.3 | 2026-12-14 | ARD-G: the feature gate and the handoff |
| 0.4 | 2026-12-14 | ARD-H: the fixed facts and one name for notes |
| 0.5 | 2026-12-25 | ARD-I: the marker word `WW-FEATURE`, readers first |
| 0.6 | 2026-12-25 | ARD-J: activation writes `WW-FEATURE` |
| 0.7 | 2026-12-25 | ARD-K: `FEATURE` again; ARD-I and ARD-J replaced |
| 0.8 | 2026-12-25 | ARD-L to ARD-P: the standing rules, decided on 2026-12-05 |
| 0.9 | 2026-12-26 | ARD-Q to ARD-U: the PR mode, in part 02 |
| 0.9.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
