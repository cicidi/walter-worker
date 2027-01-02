---
feature: walter-worker
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# walter-worker — Decision History

Decisions that span walter-worker's areas. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. Decisions about one area live in that area's own decision history. ARD-V to ARD-AJ, about the two files of a project, are in [part 02](walter-worker-decision-history-02-project-files.md).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-AG | 2026-12-28 | One job runs on a Mac: the test files that failed there because of the tests. It runs after a push to `master` and not for a pull request. ARD-N holds for the rest: no pull request waits for a Mac. |
| ARD-U | 2026-12-28 | A feature is finished only when it works in Claude Code and in Codex, or when its specification names what Codex does not allow. The owner. |
| ARD-T | 2026-12-28 | A session of OpenCode gets the edit gate, the PR mode and the private context, as one of Codex has them. The owner. The scripts of the hooks decide, and the plugin inside OpenCode only passes on. |
| ~~ARD-S~~ | 2026-12-28 | ~~`AGENTS.md` holds the rules of a project for every agent, and `CLAUDE.md` only takes them in. The private context stays in `CLAUDE.local.md`. The owner.~~ Replaced by [ARD-V](walter-worker-decision-history-02-project-files.md#ard-v). |
| ARD-R | 2026-12-27 | The list of walter-worker's features stands in the specification, the README shows it, and a feature that is completed gets a picture. The owner. |
| ARD-Q | 2026-12-26 | While the old name goes: a new machine has the link `~/.coworker` too; a project's `.ww/` is read before its `.coworker/` and nothing there is moved; the old names end only when nothing uses them, and the-super-lab is changed first. The owner. |
| ARD-P | 2026-12-26 | The name `coworker` is given up; everything says `ww`. The owner. |
| ARD-O | 2026-12-26 | tmux and the Claude status bar belong to walter-worker. Two features are new: `tmux`, and `ui` with the sub-features claude-status-bar, web-dashboard and terminal-dashboard. |
| ARD-N | 2026-12-26 | Tests run on the system the work is done on: Linux for work done on Linux, the Mac for work done on a Mac. GitHub checks on Linux only, and nothing waits for a Mac. |
| ARD-M | 2026-12-26 | The specifications have two levels and the order of a book. Every area of walter-worker is a feature at the top level again, and this feature keeps the overview, the shared rules and the glossary. A feature has at most three sub-features, and a sub-feature has none. `docs/INDEX.md` gives the order. |
| ARD-L | 2026-12-26 | Documents that newer specifications replaced, or that are not walter-worker's, are deleted and not kept as history. Git keeps them at commit `07fe388`. The wrong-history folder stays. |
| ARD-K | 2026-12-25 | The five areas for which pull request 141 proposed new features are written into the feature that owns their code: standing rules into feature-system, the health check into install-and-uninstall, skill commands into core-cli, the knowledge commands into memory-platform, developer tooling into this feature. Pull request 141 is closed without a merge. |
| ARD-C | 2026-12-25 | Every area of walter-worker is a sub-feature of it: install-and-uninstall, memory-platform, autoworker and walter-worker-swarm move here from the top level. A requirement stands with the feature that owns its code, so the settings part of install-and-uninstall is divided. No new feature is made. Legacy documents stay in place and are marked as history. |
| ARD-J | 2026-12-05 | The commit hook for skill versions is not turned on. That waits for the owner, and its defects are fixed first. |
| ARD-I | 2026-12-05 | The lint check is a CI job that runs `ruff check src tests` with ruff fixed at version 0.15.21. |
| **ARD-B** | 2026-11-24 | The specifications are backfilled from the code at `a0f4ce0`: each sub-feature states what the code does today, keeps its requirements, and records every gap as an Open Question for the owner. |
| **ARD-A** | 2026-11-24 | The parent keeps entry documents that link every sub-feature and every legacy document as a part; the legacy documents are not renamed or removed without the owner's decision. |
| ARD-H | 2026-09-25 | The shell tests of the setup scripts and of the hooks run in CI as a job of their own. |
| ARD-G | 2026-09-25 | The test suite must pass on a machine that is not the author's: the `test` extra installs what loading the suite needs, and a test that needs more skips. |
| ARD-F | 2026-07-07 | A mistake that shipped without an error gets a test that fails when it is made again, besides the fix. |
| ARD-E | 2026-07-07 | A test that needs an installed walter-worker installs it into a temporary home folder, without the network. |
| ARD-D | 2026-07-07 | GitHub checks every pull request and every push to `master`: the Python tests, a build and install of the package, and a lint of the shell scripts. |

## Evidence Appendix

<a id="ard-ag"></a>

### ARD-AG

**Depends on:** ARD-N

cicidi/walter-worker#299 asks for the job on 2026-12-28. Three Python tests and one shell test file had failed on a Mac. They did not reckon with its login profile, with the time it takes to start a new program, with bash 3.2 or with a system without `timeout`, and a run on Linux does not show that (#292, #299). That the job runs only after a push was chosen by the AI, so that the reason of ARD-N stays met. The owner has not confirmed that point.

The job asks for `macos-15-intel`. Its first run asked for `macos-latest`, got no machine and was cancelled by GitHub after 15 minutes, before a step ran (run 52443248499). Between 2026-12-16 and 2026-12-26 this happened to 53 of 262 jobs of this repository on `macos-latest` and to 2 of 262 on `macos-15-intel`; half of the others waited more than 207 and more than 10 seconds. What is given up: nothing runs on Apple Silicon. GitHub ends the Intel machines in 2027, as Homebrew's notice in run 52446644628 says; then the job has to change again.

Rejected: the job on every pull request, because on 2026-12-26 pull requests waited for a free Mac (ARD-N); the whole suite on a Mac, because it took 14 minutes there on 2026-12-28 (run 52367611818).

<a id="ard-u"></a>

### ARD-U

**Depends on:** none

The owner's rule, written in cicidi/walter-worker#275 on 2026-12-28. Answering a waiting session from the Live page had been built for Claude Code only, and nothing in the specifications said that this left the feature unfinished.

Rejected: nothing else was weighed. OpenCode is not in the rule; the agent proposed this in the issue.

<a id="ard-t"></a>

### ARD-T

**Depends on:** ARD-S

The owner decided it in cicidi/walter-worker#273 on 2026-12-28: a session of any of the three tools can be the main one. That the plugin only passes on was chosen by the AI, so that a rule changed for Claude Code holds in OpenCode on the same day.

Rejected: writing the private context into a file that OpenCode reads by itself, because it would stand in the repository or in the user's own settings.

<a id="ard-s"></a>

### ARD-S

**Depends on:** none

The owner chose it in cicidi/walter-worker#251 on 2026-12-28. Codex, Cursor, Gemini CLI and OpenCode share the name `AGENTS.md`, so one file serves all of them, and Claude Code takes it in with one line.

Rejected: `agent.md`, `~/.agent.md` and `agent.local.md`, the names first written in the issue, because Codex read none of them when tried.

<a id="ard-r"></a>

### ARD-R

**Depends on:** none

The owner asked for it in cicidi/walter-worker#253: the README should have a feature list, the list should be in the specification, and a feature that is completed should also have a picture. That a test compares the two copies, and that a script draws the pictures with invented data, was chosen by the session that built it: the repository is public (PRD-W), and a picture made by hand is not made again when the program changes.

Rejected: a list in the README alone, because the owner wants it in the specification; pictures of the owner's own dashboard, because they show real sessions.

### ARD-Q

The owner said yes to all three on 2026-12-26 (session 3b33cd4c), after a review had argued against DSGN-L. The link: the-super-lab reads `~/.coworker` in its skill spec-publish and in its commit check, so a new machine without the link breaks them. Rejected: changing the-super-lab first and waiting for it. The project's folder: three checkouts on the owner's machine hold a `coworker.yaml` there. Rejected: leaving that folder on the old name. The end: ARD-P rejects keeping both names, and the plan named no end for the link, the package and the variables. Rejected: deciding it when IMPL-R comes up.

### ARD-P

The owner, 2026-12-26: take the name `coworker` away and use `ww` for all. The work is one ticket (cicidi/agent-job-tracker#157), because installed hooks, timers and the data folder hold the old name and have to be moved without a break.

Rejected: keeping both names for good.

### ARD-N

The owner decided it on 2026-12-26, so that a pull request no longer waits for another system. On that day the checks of pull request 171 waited for a free Mac at GitHub each time; two jobs were cancelled after 15 minutes, before a single test ran, and showed as failed (run 51927366214). walter-worker still has to work on macOS (install-and-uninstall PRD-A). What is given up: a change made on Linux that breaks on a Mac is not seen until somebody works on a Mac. This changes the systems that the jobs of ARD-D and ARD-H run on, and the macOS jobs of commit `45d7045`.

### ARD-O

The owner, 2026-12-26: a team lead is part of walter-worker, so tmux is needed on every machine, and what the user sees gets one feature. The reasons and the rejected options are in [tmux ARD-A](../../tmux/decision-history/tmux-decision-history.md) and [ui ARD-A](../../ui/decision-history/ui-decision-history.md).

This changes one point of ARD-M: the dashboard's chapter is now `ui`, and the dashboard has no sub-features any more. The rest holds: two levels, at most three sub-features.

### ARD-M

**后来的修改。** ARD-O (2026-12-26) replaces the sentence that splits analytics-dashboard into live-sessions, session-history and usage-graphs.

The owner asked on 2026-12-26 for features in the order of a book: from simple to complex, from installing to using, from the pages the user sees to what works behind them. A parent has no more than three sub-features; a parent with more moves them to the level above. Three levels are avoided. This feature had eight sub-features, and analytics-dashboard was about to need sub-features of its own, which would have been a third level.

The eight move to `docs/features/<name>/`. Their names, their tracker labels and all identifiers stay the same. analytics-dashboard is split into live-sessions, session-history and usage-graphs ([ARD-DO](../../ui/features/web-dashboard/decision-history/web-dashboard-decision-history.md#ard-do)). No other feature is split.

This changes one point of ARD-C and walter-worker-swarm ARD-AE: where the features stand. The owner was told that this takes back a move of the day before, and agreed again. The rest of ARD-C holds: a requirement stands with the feature that owns its code, and no new feature is made for an area.

Rejected: numbers in the folder names, because the names are used by the feature marker, the branches and the tracker labels; grouping the eight under three or four new parents, which makes a third level for the dashboard.

### ARD-L

The owner asked on 2026-12-25 to clean up the specifications first and to delete what has nothing to do with walter-worker, and approved the list of 104 files. The deleted documents are claude-md, computer-config, setup-deploy, self-evolving-agent except its wrong-history folder, the research notes of memory-platform, and the early documents in this feature's own folders. The computer-config documents were copied to the computer-config repository first.

The 21 daily decision records were read before they were deleted. Most entries repeat a git commit and give "committed change" as the reason. Three decisions in them still hold, and each has its place today: a skill draft needs a person's approval (memory-platform ARD-E), the review loop ends by time and not by a budget (autoworker PRD-B), and no command writes a `CLAUDE.md` (install-and-uninstall ARD-K). The others were replaced later or concern other projects.

This changes ARD-A and ARD-C, which kept the older documents in place, linked as parts and marked as history. Rejected: keeping them that way, because there were about as many of them as of the current documents, which made the current ones hard to find; and moving wrong-history as well, because the code names its folder.

### ARD-K

The owner decided this on 2026-12-25 (session beb7906e). The drafts of pull request 141 were written on 2026-12-12 from the code at `aee499f`; since then more than 300 commits had changed the code, and 23 of their ids had been given to other things. Each area was therefore checked against the code at `07fe388`, shortened, and given new ids. The pull request's additional pages for seven features that already existed are not taken over; they stay on its branch, `docs/30-spec-backfill`, unchecked.

Rejected: five new features, because the owner wants none (ARD-C); merging the pull request and resolving its conflicts, because its text describes older code.

### ARD-C

The owner asked on 2026-12-25 whether new features were needed to give the recent pull requests a proper home, and approved this plan after seeing where each of pull requests 124 to 163 is specified. None was needed. Four areas stood at the top level although this feature's PRD already counted two of them as its own; the PRD still named setup-deploy, which install-and-uninstall had replaced on 2026-12-15; and it did not name walter-worker-swarm at all. Pull requests 144 and 154 had put the settings file, the model switch, the edit gate and the skill rules into the install specification.

The owner's approval covers the larger edits this takes (restructure). The moved text keeps its wording; only identifiers changed, and [install-and-uninstall](../../install-and-uninstall/prd/install-and-uninstall-prd-settings.md#moved-requirements) lists each old id with its new one. Nothing was checked against the code again.

**后来的修改。** The areas are at the top level again: [ARD-M](#ard-m).

Rejected: new features for standing rules, the health check, skill commands, session knowledge and developer tooling, as pull request 141 proposes, because the owner wants no new feature; moving self-evolving-agent, because the code writes to its folder (`src/coworker/constants.py`); moving computer-config, which is outside this feature by the PRD.

**后来的修改。** The older documents are no longer kept in place: [ARD-L](#ard-l).

### ARD-J

A research note proposed setting `core.hooksPath` in the main clone. Its outcome was "not done", because the setting changes every session that shares the clone, "so it waits for the user". The review of the note ran the hook and found defects that "must be fixed before it is turned on". Rejected for now: turning it on at once. Evidence: research (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch3.md` at `07fe388`) and its review (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch3-advocate.md` at `07fe388`). The rule behind the hook is core-cli ARD-J.

### ARD-I

`ruff check tests` reported 73 findings; two were results that a test assigned and never checked. The commit cleared them and added the job so that they cannot pile up again. Rejected: an open version, because "a new ruff release" could "turn master red" (comment in `.github/workflows/ci.yml`). Why no format check was added is UNKNOWN. Evidence: walter-worker PR #51, commit `78f0335`.

### ARD-B

Seven areas had uncommitted 2026-11-04 drafts that claimed behavior the code does not have, and the independent reviews of the backfilled specifications reproduced data-loss bugs in the code. The spec standard's conflict rule is to report and ask, never to pick the spec side or the code side silently. Rejected: writing intended behavior as if it shipped, which is how the drafts went wrong. Evidence: each sub-feature's ARD on the same rule, and walter-worker PR #17, which fixes three of the reproduced bugs.

### ARD-A

The legacy documents predate the current standard. Renaming or folding them is a restructure, which needs the owner's authorization; linking them as parts satisfies the rule that an entry document links each part, without touching their content. Rejected: deleting them, which would lose history the sub-features have not yet absorbed. Evidence: parent design QUES-A.

**后来的修改。** The owner decided to delete the older documents, so none is linked as a part: [ARD-L](#ard-l).

### ARD-H

pytest does not collect `.bats` files and no job ran them, so nine of the sixteen installer tests had been failing unnoticed. The hooks had no test at all; the first one found two silent failures. Rejected: running the shell tests by hand, which is how they went stale. Evidence: commits `543c7c2` and `84458f9`.

### ARD-G

CI installed the `test` extra and ran pytest, and neither step could have succeeded for anyone but the author, because loading the suite needs `networkx` and `openai`. The commit calls this "green here, red everywhere". A second commit made the mem0 tests look for the package before the key. Rejected: UNKNOWN; the commits name no alternative. Evidence: commits `f2086ae` and `663d189`.

### ARD-F

The installer called `coworker import-mcp`, which never existed, and the error was swallowed. The commit that removed the call added a test that looks up every `coworker` command in the setup scripts. A later one says that untracking the scratch files "alone would not survive the next `git add -A`". Rejected: fixing only the one case. Evidence: commits `d64f86e` and `99c6442`.

### ARD-E

The install tests used the developer's real home folder. The commit ran the installer into a throwaway one, with a stand-in for the skill repository. That installer is gone since commit `695b0da`; the tests of its successor, `tests/python/test_installer.py`, follow the same rule. The rule was widened to single files after a test replaced the real project catalog (PR #25, commit `67434cf`). Rejected: UNKNOWN; the commits name no alternative. Evidence: commit `c924024`, the first lines of `tests/conftest.py`.

### ARD-D

The first workflow had these three jobs. The comment on the build job gives its reason: it guards against what "works in dev" and is "broken when packaged". The browser job came later (analytics-dashboard ARD-CH), and so did the macOS machines (install-and-uninstall DSGN-I). Rejected: UNKNOWN; the commit names no alternative. Evidence: commit `96b5e46`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft by another agent (never committed) |
| 0.2 | 2026-11-24 | Written as the parent entry with ARD-A and ARD-B; the 21 legacy records linked as parts |
| 0.3 | 2026-12-25 | ARD-C: the areas are regrouped under this feature |
| 0.4 | 2026-12-25 | ARD-D to ARD-J: decisions about the developer tooling, made between 2026-07-07 and 2026-12-05 |
| 0.5 | 2026-12-25 | ARD-K: the five areas of pull request 141 go into existing features |
| 0.6 | 2026-12-26 | ARD-L: older documents are deleted; the list of daily decision records is removed |
| 0.7 | 2026-12-26 | ARD-M: two levels, in the order of a book; the areas are at the top level again |
| 0.8 | 2026-12-26 | ARD-O added (tmux and ui) |
| 0.9 | 2026-12-26 | ARD-N: tests run on the system the work is done on |
| 0.10 | 2026-12-26 | ARD-P added |
| 0.11 | 2026-12-26 | ARD-Q added |
| 0.11.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.12.0 | 2026-12-27 | ARD-R added |
| 0.13.0 | 2026-12-28 | ARD-S added |
| 0.14.0 | 2026-12-28 | ARD-T added |
| 0.15.0 | 2026-12-28 | ARD-U added |
| 0.16.0 | 2026-12-28 | ARD-AG added |
| 0.16.1 | 2026-12-28 | ARD-AG: the kind of Mac |
| 0.17.0 | 2026-12-28 | Part 02 added, ARD-V to ARD-Z; ARD-S is replaced by ARD-V (cicidi/walter-worker#286) |
| 0.17.1 | 2026-12-28 | Part 02 goes to ARD-AF (cicidi/walter-worker#286) |
| 0.17.2 | 2026-12-28 | Part 02 goes to ARD-AI (cicidi/walter-worker#286) |
| 0.17.3 | 2026-12-28 | Part 02 goes to ARD-AJ (cicidi/walter-worker#286) |
| 0.17.4 | 2026-12-28 | Part 02 goes to ARD-AK (cicidi/walter-worker#286) |
