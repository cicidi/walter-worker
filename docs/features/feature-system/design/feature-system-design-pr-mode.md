---
feature: feature-system
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Feature System — Design: the PR mode

This is a part of the [feature system design](feature-system-design.md). It meets the [PRD part on the PR mode](../prd/feature-system-prd-pr-mode.md). Clauses continue from the part [the standing rules](feature-system-design-standing-rules.md), which ends at DSGN-P. Behavior was read from the code at commit `f723df5a`; what IMPL-T changed was read again on 2026-12-26. Unless another file is named, the code is `src/coworker/analytics/hooks/pr_mode.py`.

The PR mode is specified here because what a hook asks or refuses belongs to this feature (walter-worker [DSGN-D](../../walter-worker/design/walter-worker-design.md#dsgn-d)).

A hook is a command that Claude Code runs at a fixed moment. Two are used here: `PreToolUse` runs before each tool call and can stop it, and `UserPromptSubmit` runs when the user sends a message and can hold it back.

## Flow

```mermaid
flowchart TD
  A[Claude is about to call a tool] --> B{Would the call switch the PR mode?}
  B -- yes --> ASK[Claude Code asks the user]
  B -- no --> C{Does the call open or merge a pull request?}
  C -- no --> GO[The PR mode says nothing]
  C -- yes --> S{Does the session have a mode?}
  S -- ask --> ASK
  S -- auto --> GO
  S -- none --> N{Does the call name a repository that is not the origin of its folder?}
  N -- yes --> ASK
  N -- no --> F{Is its folder in a git checkout?}
  F -- no --> ASK
  F -- yes --> R{Does the repository have a mode?}
  R -- ask --> ASK
  R -- auto --> GO
  R -- none --> K{Is the project in the catalog, and a settings file cannot be read?}
  K -- yes --> ASK
  K -- no --> GO
```

## Design

### DSGN-Q The modes and where they are kept

This implements PRD-AD, PRD-AE and PRD-AJ.

| Level | File | Content |
|---|---|---|
| Session | `~/.coworker/analytics/sessions/<session id>/pr-mode` | One word, `ask` or `auto` |
| Repository | `~/.coworker/pr-mode.json` | One entry for each repository: the path of its original checkout, and the word |

A git worktree is a second folder of the same repository. The path of the original checkout is worked out from the worktree, so all worktrees share one entry. Both files are written to a temporary file and renamed, so a hook never reads half a file. Two sessions that set a repository at the same moment wait for each other: the script holds a lock on `~/.coworker/.pr-mode.lock` from reading the file until it is written (QUES-V).

The function `mode_at` gives the mode for a session and a folder. It takes the session's word, or the repository's when the session has none. With neither, the answer is `auto` when the folder is in a project of the catalog (ARD-V), and `ask` when it is in no git checkout at all, because no repository can be told; for any other repository there is no mode, and nothing is checked. With the setting `sdd_scope: all`, every git checkout counts as in the catalog, as for the edit gate (DSGN-G). A missing file and an unknown word in the repository file count as no setting. A repository file that is not valid JSON, and a session file that is not UTF-8 text or holds an unknown word, may have said `ask`: while one is there, the answer in a project of the catalog without another setting is `ask`, shown as `ask (unreadable setting)`.

### DSGN-R The command `/pr-mode`

This implements PRD-AF.

| The user types | Effect |
|---|---|
| `/pr-mode` | Switches this session to the other mode |
| `/pr-mode ask`, `/pr-mode auto` | Sets this session |
| `/pr-mode reset` | Drops the session's setting |
| the same with `--repo` | Does it for the repository of the session's folder |

The hook `on-user-prompt.sh` hands a message that names `pr-mode` to `pr_mode.py prompt`. When the whole message is the command, the script carries it out and answers with `decision: block`: Claude Code shows the reply, and the message does not reach the model. The hook ends there, before it records the prompt. Otherwise the dashboard would show the session as working on a turn that never began. Any other message goes on as usual.

The reply names the mode, what set it, and what it means. An unknown word, or `--repo` outside a git checkout, changes nothing and says so. When `--repo` is used in a session that has a setting of its own, the reply says that the session's setting still wins.

`skills/pr-mode/SKILL.md` makes the command known to Claude Code. The model cannot start it (`disable-model-invocation: true`). If its text reaches the model after all, it says that the hook did not run and that nothing is to be changed.

The shortcut is an entry in the user's `~/.claude/keybindings.json` that runs `command:pr-mode`; the skill shows the text to copy. It is bound twice, as Ctrl+P then R and as Ctrl+P then Ctrl+R, so that it also works while Ctrl is held down. No command of walter-worker writes this entry, because the file is the user's (QUES-W).

### DSGN-S The question before a call

This implements PRD-AC and PRD-AG.

`on-pre-tool.sh` first looks for a few words in the call, and for a program named by its path, so that most calls start no further program. A call that has them goes to `pr_mode.py gate`. When the user has to decide, the script prints `permissionDecision: "ask"` with the reason, and Claude Code shows its permission dialog. For one call only one reply is printed: a refusal by the edit gate (DSGN-G) comes before the question, and a note from that gate is shown together with the question.

The question holds in Claude Code's default, auto and bypassPermissions modes; the other permission modes were not tried. Where nobody can answer, in `claude -p` and in a subagent, the call does not run. Both were tried in live sessions on 2026-12-26 (ARD-Q). The reason therefore tells Claude to stop and report instead of trying another way.

A call can name its repository with `-R`, with a link, or in the variable `GH_REPO`. A call that names a repository other than the `origin` of its folder's checkout asks, unless the session itself is set to `auto`. So does a `gh api` path with a variable whose value the command does not give, such as `repos/$REPO/pulls`. In a fork, the original repository therefore counts as another one (QUES-X). An error while the call is judged asks too. So does a script that cannot start, or a hook payload that is not JSON, but only for a call that has the words `on-pre-tool.sh` looks for. Otherwise every command would ask while the script is broken (QUES-U).

These calls would switch the mode and ask in both modes:

- a shell command, or a shell script it runs, that writes, moves or deletes one of the two files, by its path or after a `cd` into its folder;
- one that deletes or moves a folder with such a file in it;
- one that runs `pr_mode.py prompt`, or types `/pr-mode` into a terminal with `tmux send-keys`;
- one that starts `claude` with a prompt beginning with `/pr-mode`;
- an edit of one of the two files with an editing tool;
- a tool that sends a prompt beginning with `/pr-mode` later on, such as `CronCreate`.

Reading the files with a common program such as `cat`, `grep` or `jq`, or writing about them in a commit message or a note, does not ask. Other programs that name the files, such as `sed`, ask even when they only read. A folder is only checked for `rm`, `mv`, `unlink` and `trash`; `find <folder> -delete` is not found. walter-worker's own hook scripts name `pr_mode.py prompt`; running one by hand asks only when the command itself names `pr-mode`.

### DSGN-T Which calls are found

This implements PRD-AI.

| Kind | Calls that count |
|---|---|
| `gh pr` | `create`, `new`, `merge` and `revert`, which opens one, with any options; not with `--help`. Each is read with its own options: `-r` and `-m` take a value in `create` and none in `merge` |
| `gh api` | `POST` to `repos/<owner>/<name>/pulls`; `PUT` to `…/pulls/<number>/merge`; the GraphQL requests that create a pull request, revert or merge one, put one in the merge queue, or switch on automatic merging |
| MCP tools | The tools of a GitHub server that create or merge a pull request or switch on automatic merging |

In the tools `Bash` and `Monitor` the class `Reader` splits the shell text into its commands. Text in quotes stays one word, so a commit message that mentions `gh pr merge` is not a call. The search goes on inside these places, up to five levels deep:

- command substitutions, and programs that start another one, such as `sudo`, `timeout`, `xargs`, `find`, `ssh` and `tmux`;
- the text given to `bash -c` or `eval`, sent to a shell through a pipe, or written in a here-document (lines of input inside the command itself);
- a shell script that the command runs: as the argument of a shell, even after its options (`bash -o pipefail ship`), with `source` or `.`, or by its path (`./ship`), even behind another program (`timeout 60 ./ship`). The file is read first, up to 200,000 bytes. A file started by its path counts as a shell script when its name ends in `.sh`, when its first line names a shell, or when it has no such line and is text. A script that the same command writes just before is known from its text;
- a variable whose value the same command gave, as in `C='gh pr merge 5'; $C`.

Text in `$'…'` is read as one word, even with `\'` in it, and `<<` inside `(( ))` starts no here-document.

`cd`, `cd -`, `pushd`, `popd` and the end of a subshell are followed, so that a call is judged by the folder it runs in. A `cd` inside `eval` or inside a script read with `source` holds only there.

Calls that other programs make are not found. On 2026-12-26 the gate let `curl -X POST` to GitHub's address for pull requests, `python3 -c` with `gh pr create` inside, and `hub pull-request` go on. This stays so (ARD-T). A program that is not in the list of those that start another one, such as `op run --`, hides the call as well.

### DSGN-U The mode in the status line

This implements PRD-AH. `pull_requests` in `src/coworker/analytics/draw_status.py` calls `mode_at` and draws, for example, `🔀 PR: ask (repo)` beside the branch. The colors are in the [core CLI design](../../core-cli/design/core-cli-design.md) DSGN-J.

Claude Code redraws the line after a message, but `/pr-mode` starts no turn. For the switch to show within seconds, `statusLine` in `~/.claude/settings.json` needs `refreshInterval`, a number of seconds. `ww statusline on` writes 5. Where the line was switched on before that, running the command once more adds the number; a number that the user chose is kept.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Which modes and levels there are, and the shortcut | 人决定 | ARD-Q, ARD-R, ARD-S |
| Whether the question holds in each permission mode | AI 查 | ARD-Q |
| Which forms of a call are found | AI 查完人决定 | ARD-T, QUES-T |
| What a hook that cannot start should do | 人决定 | QUES-U |

## Further Notes

The skill `walter-worker-fix` had a merge rule of its own; it now follows the PR mode. A written rule in a user's `CLAUDE.md` still holds beside the PR mode, because the mode only decides whether Claude Code stops.

## Drawbacks

The shell reader is a small copy of a shell's rules and has to grow with every new form of the call. With the shortcut, Ctrl+P in the input box waits for a second key, so it can have no other use there.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A form of the call is not found, and a pull request is opened without the question | New forms get a test case first. PR #180 closed the gaps found after PR #177, and IMPL-T those of QUES-T, QUES-X and QUES-Y |
| A harmless command asks, and the user gets used to saying yes | Quoted text is not read as a command. TST-AP and TST-BF hold the known harmless forms |
| A session left in `auto` is forgotten | The status line shows `auto` in yellow, and a new session starts without a setting of its own |

## Open Questions

The feature has one table of open questions, in the [entry file](feature-system-design.md#open-questions). QUES-T to QUES-Z there are about the PR mode. All are answered and built.

## Reversibility

`/pr-mode reset`, with and without `--repo`, drops the settings. `/pr-mode auto --repo` ends the questions in one repository. Taking the shortcut out of `~/.claude/keybindings.json` frees Ctrl+P again. A pull request opened in `auto` can be closed; a merge can only be undone by a further commit.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Written from the code at `f723df5a`, after walter-worker PRs #177 and #180 |
| 0.2 | 2026-12-26 | DSGN-Q to DSGN-U: the gaps of QUES-T to QUES-Z are closed (IMPL-T) |
| 0.3 | 2026-12-26 | DSGN-S, DSGN-T: more forms are found, and `gh pr merge` is read with its own options (TST-BK) |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.4.0 | 2026-12-27 | DSGN-Q and the flow: the default is `auto`; an unreadable file asks (ARD-V) |
