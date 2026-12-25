---
feature: autoworker
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Auto-worker — The Polish-Loop Scripts (Design)

This page is a part of the [auto-worker design](autoworker-design.md). It specifies three shell scripts under `scripts/` that the entry design does not mention: `polish-loop-driver.sh`, `polish-loop-qa.sh` and `polish-loop-driver-probe.sh`. Their requirements are PRD-G and PRD-H in the [polish-loop PRD part](../prd/autoworker-prd-polish-loop.md). Decisions are ARD-F to ARD-H in the [decision history, part 2](../decision-history/autoworker-decision-history-02-2026-12.md).

Everything below was read from the scripts at commit `aee499f`. The scripts were not run. A statement marked "inference" was reasoned from the script text and from how bash, git and `timeout` behave. The scripts have no tests, and no command, hook, installer step or other script in the repository calls them, so they run only when a person starts them.

The polish loop is a second unattended loop, separate from `coworker run --loop` (DSGN-A to DSGN-C). `coworker run` starts headless Claude Code sessions from Python. The polish loop starts OpenCode sessions from a shell script. OpenCode is another AI coding tool with a command line. The project's `CHANGELOG.md` entry of 2026-07-08 describes the intended pipeline as a manager model, a worker model, a tester that runs pytest, and a reviewer model, working in a separate worktree and then pushing. Of these, the repository holds only the driver that starts the manager and the tester script. What the manager is told to do is not in the repository (QUES-K).

## Design

### DSGN-E — The driver, `polish-loop-driver.sh`

The driver runs one manager cycle at a time, up to a cap. In one cycle it starts `opencode run --dir <repository> -m <model> <prompt>` and waits for it. The prompt is the whole content of the file `docs/state/RUNNER.md` in the repository. The driver takes no arguments. Five environment variables change its behaviour:

| Variable | Default | Meaning |
|---|---|---|
| `POLISH_REPO` | The checkout the script is in (ARD-G) | The repository the manager works on |
| `POLISH_MANAGER_MODEL` | `zai-coding-plan/glm-5.4` (ARD-F) | The model name given to OpenCode |
| `POLISH_INTERVAL` | 1800 | Seconds from the start of one cycle to the start of the next |
| `POLISH_MAX_CYCLES` | 20 | The most cycles one start of the driver runs |
| `POLISH_CYCLE_TIMEOUT` | 1500 | Seconds after which a cycle's OpenCode session is told to stop |

The driver uses these files, all inside the repository:

| File | Used for |
|---|---|
| `docs/state/RUNNER.md` | Read at each cycle as the manager's prompt. The driver never writes it. |
| `docs/state/polish-loop.md` | The manager's state file. The driver only searches it for the halt marker. |
| `docs/state/loop.log` | The driver appends its own lines and all output of each OpenCode session. |
| `.polish-loop-stop` | The stop file. The driver only checks whether it exists. |

At start the driver creates `docs/state/` and `docs/state/tasks/` when they are missing, and logs a start line with the repository, interval, cap and model. `.gitignore` at `aee499f` ignores `docs/state/` and `.polish-loop-stop`, so none of these files is committed.

The loop ends in one of four ways, which implement PRD-G:

- The stop file exists when a cycle is about to begin. The check is made only between cycles, so a running cycle and the wait after it are not interrupted.
- After a cycle, the state file contains the text `LOOP-HALT: no actionable tasks`. The manager is expected to write that line; the driver does not.
- The number of cycles reaches the cap.
- The driver cannot change into the repository folder.

A cycle whose OpenCode session fails, or is stopped by the time limit, does not end the loop. Its exit status is written to the log as `rc=<status>` with the elapsed seconds, and the next cycle runs after the wait. After each cycle the driver sleeps for the rest of the interval, if any is left. With the defaults a cycle is cut off at 25 minutes and cycles start 30 minutes apart, so one start of the driver lasts at most about 10 hours.

Limits, all inferences from the script text:

- The driver's own exit status is 0 however the cycles ended, so a caller cannot tell a run of failed cycles from a healthy one (QUES-P).
- The driver never deletes the stop file. A stop file left from an earlier run makes the next start log "STOP file present at cycle 0" and exit at once.
- When `docs/state/RUNNER.md` is missing, the driver still starts OpenCode, with an empty prompt, in every cycle up to the cap (QUES-K).
- The time limit sends one stop signal and no forced kill. A session that ignores the signal keeps the cycle running.
- What the manager may change in the repository is set by the user's OpenCode permissions, which this repository does not control. This is UNKNOWN from the code.

The per-cycle time limit was added on 2026-07-08 in commit `02b8799`; the commit gives no reason for the number 1500.

### DSGN-F — The test gate, `polish-loop-qa.sh`

`polish-loop-qa.sh <worktree-folder> [pytest-target]` decides whether a change may be committed. Its header states the contract: exit status 0 means the tests pass and a commit is allowed. It is a plain script, so the answer does not depend on a model. The pytest target defaults to `tests`. A missing first argument prints a usage line and exits 1.

The gate changes into the worktree folder, prints `git status --short`, and then makes three checks in order. The first failure ends the script. This implements PRD-H.

| Order | Check | Exit status on failure |
|---|---|---|
| 1 | `python3 -m pytest <target> -q` passes | pytest's own exit status |
| 2 | No line containing `PROTECTED:` is removed from a Markdown file | 2 |
| 3 | No added line looks like a secret | 3 |

Checks 2 and 3 read `git diff fix/fix-plan-round1...HEAD`. The branch name is written in the script. The three dots mean: the changes committed on the current branch since it left that branch. Changes that are not yet committed are not in that diff (QUES-M).

Check 2 protects marked blocks. A protected block is a part of a Markdown file between marker comments such as `<!-- PROTECTED:CRITICAL-RULES -->`, which the project's `CLAUDE.md` uses for rules that tools must not rewrite. Editing or deleting a marker shows in a diff as a removed line, so the gate fails on any removed line that contains `PROTECTED:`. Added lines are allowed, because a new file may add a protected block or mention the word (ARD-H). A change inside a block that leaves both marker lines untouched is not detected.

Check 3 fails when an added line matches one of three patterns, ignoring letter case: `sk-` followed by at least 20 letters or digits; `api_key` or `apikey`, an equals sign, and a quoted value of at least 8 characters; or `password`, an equals sign, and an opening quote.

On success the gate prints "OK — all gates passed" and exits 0. Limits, all inferences from the script text:

- If the branch `fix/fix-plan-round1` does not exist in the repository, `git diff` fails, and checks 2 and 3 pass without having checked anything (QUES-L).
- pytest's exit statuses 2 and 3 mean an interrupted run and an internal error. They are the same numbers the gate uses for checks 2 and 3 (QUES-N).
- When check 2 or 3 fails, the gate prints the matching lines. For check 3 that is the line that looks like a secret (QUES-O).
- The lines after the pytest call that test its exit status never run, because the script already stops on the first failing command.

### DSGN-G — The probe script, and what leaves the machine

`polish-loop-driver-probe.sh` is the first 12 lines of the driver followed by one line that prints the repository folder the driver would use. It starts no session and writes no file. It is stored without the executable bit, so it runs only as `bash scripts/polish-loop-driver-probe.sh`. Commit `640d173` added it together with the change that made the driver default to its own checkout, and that commit's message says the default was verified from two locations. That it is a leftover of this check is an inference (QUES-Q).

The parent walter-worker PRD-H requires that content leaves the machine only where a design documents it. For these scripts:

| What is sent | To which service | When |
|---|---|---|
| The content of `docs/state/RUNNER.md`, and whatever the manager session then reads from the repository or receives from the commands it runs | The model provider that OpenCode has configured under the name `zai-coding-plan`, for the default model. The provider's address is set in OpenCode, not in this repository, so it is UNKNOWN from the code. | Once per cycle of the driver |
| Anything a worker or reviewer model receives | UNKNOWN. The changelog names a worker model and a reviewer model, but nothing in the repository starts them; the manager's prompt would. Ask the owner for `docs/state/RUNNER.md`. | UNKNOWN |

The driver itself makes no network call; OpenCode does. The test gate makes no network call of its own; it runs the project's tests and local git commands. The log `docs/state/loop.log` holds the full output of every manager session and stays on the machine.

## Open Questions

These rows continue the feature's tracker, whose rows QUES-A to QUES-J are in the [entry design](autoworker-design.md#open-questions).

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-K | The manager's prompt, `docs/state/RUNNER.md`, is not in the repository, because `docs/state/` is ignored by git. What the manager is told to do is therefore UNKNOWN, and on a fresh clone the driver starts OpenCode with an empty prompt in every cycle. Commit a template of the prompt, and stop when the file is missing? | Found in `scripts/polish-loop-driver.sh` and `.gitignore` at `aee499f`. The empty-prompt case is an inference; the script was not run. | cicidi | no |
| QUES-L | The test gate compares with the fixed branch `fix/fix-plan-round1`. In a repository without that branch, the protected-block check and the secret check pass without checking anything. Take the base branch as an argument, and fail when it does not exist? | Inference from `scripts/polish-loop-qa.sh` at `aee499f`: a failed `git diff` inside the condition counts as "nothing found". | cicidi | no |
| QUES-M | The gate's header says exit 0 means a commit is allowed, but its two diff checks read only changes that are already committed. A change that is still uncommitted passes both checks unseen. Check the working tree too? | Inference from `git diff <base>...HEAD` in `scripts/polish-loop-qa.sh` at `aee499f`. The pytest check does run on the working tree. | cicidi | no |
| QUES-N | The gate exits with pytest's own status when tests fail, and pytest uses 2 and 3 for an interrupted run and an internal error. The gate uses the same numbers for a removed protected marker and a possible secret. Give the gate's own checks numbers pytest does not use? | Found in `scripts/polish-loop-qa.sh` at `aee499f`. | cicidi | no |
| QUES-O | When the secret check fails, the gate prints the line that looks like a secret. An agent that runs the gate receives that line and sends it to its model provider. Print the file name and not the line? | Inference from `scripts/polish-loop-qa.sh` at `aee499f`. Relevant to the parent walter-worker PRD-H. | cicidi | no |
| QUES-P | The driver exits 0 however its cycles ended and keeps going after a failed or timed-out cycle until the cap. This is the same kind of gap as QUES-A for `coworker run`. Stop after repeated failures, and exit non-zero? | Found in `scripts/polish-loop-driver.sh` at `aee499f`. | cicidi | no |
| QUES-Q | Nothing in the repository calls the three scripts, none has a test, and the probe script only prints one folder. Keep the polish loop and give it tests and a documented prompt, or remove the scripts? | Found by searching the repository at `aee499f` for `polish-loop`. | cicidi | no |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with DSGN-E to DSGN-G and QUES-K to QUES-Q, read from the scripts at `aee499f` |
