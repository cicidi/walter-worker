---
feature: feature-system
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Feature System — Design: the PR mode

This is a part of the [feature system design](feature-system-design.md). It meets the [PRD part on the PR mode](../prd/feature-system-prd-pr-mode.md). Clauses continue from the part [the standing rules](feature-system-design-standing-rules.md), which ends at DSGN-P. Behavior was read from the code at commit `f723df5a`; what IMPL-T changed was read again on 2026-12-26. Unless another file is named, the code is `src/ww/analytics/hooks/pr_mode.py`.

The PR mode is specified here because what a hook asks or refuses belongs to this feature (walter-worker [DSGN-D](../../walter-worker/design/walter-worker-design.md#dsgn-d)).

A hook is a command that Claude Code runs at a fixed moment. Two are used here: `PreToolUse` runs before each tool call and can stop it, and `UserPromptSubmit` runs when the user sends a message and can hold it back.

## Flow

```mermaid
flowchart TD
  A[Claude is about to call a tool] --> C{Does the call open or merge a pull request?}
  C -- no --> GO[The PR mode says nothing]
  C -- yes --> S{Does the session have a mode?}
  S -- ask --> ASK[Claude Code asks the user]
  S -- auto --> GO
  S -- none --> N{Does the call name another repository that has a mode?}
  N -- ask --> ASK
  N -- auto --> GO
  N -- no --> R{Does the repository of its folder have a mode?}
  R -- ask --> ASK
  R -- auto --> GO
  R -- none --> K{Is the folder in a catalog project or in no repository, and a settings file cannot be read?}
  K -- yes --> ASK
  K -- no --> GO
```

## Design

### DSGN-Q The modes and where they are kept

This implements PRD-AD, PRD-AE and PRD-AJ.

| Level | File | Content |
|---|---|---|
| Session | `~/.ww/analytics/sessions/<session id>/pr-mode` | One word, `ask` or `auto` |
| Repository | `~/.ww/pr-mode.json` | One entry for each repository: the path of its original checkout, and the word |

A git worktree is a second folder of the same repository. The path of the original checkout is worked out from the worktree, so all worktrees share one entry. Both files are written to a temporary file and renamed, so a hook never reads half a file. Two sessions that set a repository at the same moment wait for each other: the script holds a lock on `~/.ww/.pr-mode.lock` from reading the file until it is written (QUES-V).

The function `mode_at` gives the mode for a session and a folder. It takes the session's word, or the repository's when the session has none. With neither, the answer is `auto` when the folder is in a project of the catalog (ARD-V) or in no git checkout at all (ARD-X); for any other repository there is no mode, and nothing is checked. With the setting `sdd_scope: all`, every git checkout counts as in the catalog, as for the edit gate (DSGN-G). A missing file and an unknown word in the repository file count as no setting. A repository file that is not valid JSON, and a session file that is not UTF-8 text or holds an unknown word, may have said `ask`: while one is there, the answer there without another setting is `ask`, shown as `ask (unreadable setting)`.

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

In OpenCode only the command `/pr-mode` counts, which OpenCode makes of the skill; `pr-mode` as a message, as in Codex, switches nothing. The plugin hands the words after the command to the script, stops the command with an error, so that no turn starts, and shows the reply as a notice. A subagent's session, and one of which OpenCode does not say whether it is a subagent's, switches nothing. In this way the mode cannot be switched by:

- a prompt that the model sends with the tool `task`, into a new session or an existing one
- the text of another command file, of a skill, or of a prompt from an MCP (Model Context Protocol) server
- what OpenCode itself writes into a session, for example after it shortened the conversation

The check stops a mistake, not a model that means to get around it (ARD-W). These ways to switch the mode, or to switch the checks off, stay open:

- The model's shell can write walter-worker's settings, start `opencode run --command pr-mode` for the session, or send the command to OpenCode's server when that listens on a port. The plugin cannot tell such a command from a typed one.
- The tools `write`, `edit` and `apply_patch` can change walter-worker's settings: `~/.ww/pr-mode.json` holds the modes, and `enabled: false` in `~/.ww/coworker.yaml` ends all checks in OpenCode. OpenCode lets them do so without a question where its permission `external_directory` is `allow`.
- A repository can bring a plugin of its own, as `.opencode/plugin/x.ts`. OpenCode loads it, and it can run the command `/pr-mode` by itself when a session starts.

`skills/pr-mode/SKILL.md` makes the command known to Claude Code. The model cannot start it (`disable-model-invocation: true`). If its text reaches the model after all, it says that the hook did not run and that nothing is to be changed.

The shortcut is an entry in the user's `~/.claude/keybindings.json` that runs `command:pr-mode`; the skill shows the text to copy. It is bound twice, as Ctrl+P then R and as Ctrl+P then Ctrl+R, so that it also works while Ctrl is held down. No command of walter-worker writes this entry, because the file is the user's (QUES-W).

### DSGN-S The question before a call

This implements PRD-AC.

`on-pre-tool.sh` first looks for a few words in the call, and for a program named by its path, so that most calls start no further program. A call that has them goes to `pr_mode.py gate`. When the user has to decide, the script prints `permissionDecision: "ask"` with the reason, and Claude Code shows its permission dialog. For one call only one reply is printed: a refusal by the edit gate (DSGN-G) comes before the question, and a note from that gate is shown together with the question.

Codex has no such question. It reports `ask` as an error and runs the call. When the data of a call has the key `turn_id`, which only Codex sends, the script prints `deny` instead, also when `pr_mode.py` cannot be started. The reason tells the model what the user can do: type `pr-mode auto` as a message. It has no slash, because Codex takes a message that begins with one for a command of its own.

OpenCode has no such question for a plugin either, so there the script also prints `deny`. Its plugin marks what it sends with `"agent": "opencode"`. A call whose tool `bash` names another folder in `workdir` is read as if it began with a `cd` to that folder. A tool of an MCP server is recognized by its name, as in `github_create_pull_request`.

The question holds in Claude Code's default, auto and bypassPermissions modes; the other permission modes were not tried. Where nobody can answer, in `claude -p` and in a subagent, the call does not run. Both were tried in live sessions on 2026-12-26 (ARD-Q). The reason therefore tells Claude to stop and report instead of trying another way.

A call can name its repository with `-R`, with a link, or in the variable `GH_REPO`. When that is not the `origin` of its folder's checkout and the session has no mode, the settings are searched for a checkout with that `origin`, and its mode holds. When there is none, the mode of the folder holds (ARD-X). A call made in a folder outside any repository, as after `cd /tmp`, is judged by the folder the session is in, so that leaving a repository set to `ask` hides nothing. The same goes for a `gh api` path with a variable whose value the command does not give, such as `repos/$REPO/pulls`. In a fork, the original repository counts as another one (QUES-X). An error while the call is judged asks. So does a script that cannot start, or a hook payload that is not JSON, but only for a call that has the words `on-pre-tool.sh` looks for. Otherwise every command would ask while the script is broken (QUES-U).

A call that would switch the mode is not looked for since ARD-W. That Claude leaves the mode alone is written in the skills `pr-mode`, `walter-worker-fix` and `lead-watch`, and nothing enforces it.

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

This implements PRD-AH. `pull_requests` in `src/ww/analytics/draw_status.py` calls `mode_at` and draws, for example, `🔀 PR: ask (repo)` beside the branch. The colors are in the [core CLI design](../../core-cli/design/core-cli-design.md) DSGN-J.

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
| Claude switches the mode by itself, although the skills forbid it | Accepted (ARD-W). The status line shows the mode and what set it |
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
| 0.5.0 | 2026-12-27 | DSGN-S and the flow: no question for a call that would switch the mode (ARD-W) |
| 0.6.0 | 2026-12-27 | DSGN-Q, DSGN-S and the flow: in `auto` another repository or none no longer asks (ARD-X) |
| 0.7.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.8.0 | 2026-12-27 | DSGN-S: in Codex the call is refused (ARD-Y) |
| 0.9.0 | 2026-12-28 | DSGN-R, DSGN-S: OpenCode (ARD-Z) |
| 0.9.1 | 2026-12-28 | DSGN-R: in OpenCode only the command switches, and what stays open (ARD-Z) |
| 0.9.2 | 2026-12-28 | DSGN-R: two more ways that stay open in OpenCode, the edit tools and a plugin of the repository |
