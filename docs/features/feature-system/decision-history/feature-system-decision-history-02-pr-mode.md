---
feature: feature-system
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Feature System — Decision History, part 02 (the PR mode)

This is a part of the [decision history](feature-system-decision-history.md). It holds the decisions of 2026-12-26 about the PR mode. The behavior is in the [design part](../design/feature-system-design-pr-mode.md). Identifiers continue from the entry file, which ends at ARD-P. All of these decisions were made in session f38101fc.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-Z | 2026-12-28 | The feature gate and the PR mode hold in OpenCode too, subagents included. The owner. Where OpenCode differs from Claude Code it is treated as Codex is: in `ask` the call is refused. The mode is switched there by the command `/pr-mode` and by no message. |
| ARD-Y | 2026-12-27 | The feature gate and the PR mode hold in Codex too. Codex cannot ask, so in `ask` it refuses the call. |
| ARD-X | 2026-12-27 | In `auto` no call asks because it names another repository or runs outside any. Only a repository that is itself set to `ask` still asks. The owner. It replaces the first exception of ARD-V. |
| ARD-W | 2026-12-27 | A call that would switch the mode is not held back any more. The owner. It takes out the check behind ARD-S. |
| ARD-V | 2026-12-27 | Without a setting the mode is `auto`. It is still `ask` where the repository cannot be told, or where a settings file cannot be read. It replaces the default of ARD-R. The owner. |
| ARD-U | 2026-12-26 | The settings are files under `~/.coworker/`, not in the repository. |
| ARD-T | 2026-12-26 | A shell script is read before it runs, and an error while judging a call asks. Calls that another program makes are accepted as a known limit for now (design QUES-T). |
| ARD-S | 2026-12-26 | Only the user switches the mode, with `/pr-mode` or Ctrl+P then R. The prompt hook carries it out without a turn of the model. |
| ARD-R | 2026-12-26 | The mode is set for a session or for a repository, and the session wins. Without a setting it is `ask`, and only in projects of the catalog. |
| ARD-Q | 2026-12-26 | A hook asks before a pull request is opened or merged. The mode is `ask` or `auto`. |

## Evidence Appendix

### ARD-Z

**Depends on:** ARD-Y

The owner decided in cicidi/walter-worker#273 that a session of any of the three tools can be the main one, so the same checks must hold in each. A run of OpenCode 1.19.5 on 2026-12-28 showed that its plugin can stop a call with a reason that the model reads. That the call is refused and not asked about was chosen by the AI, for the reason given in ARD-Y.

That only the command `/pr-mode` switches the mode was chosen by the AI after a review on 2026-12-28. The plugin first took a message `pr-mode auto` for the user's word, as in Codex. In a real OpenCode a model sent that message into its own session with the tool `task`, and a command file of a repository did it too. OpenCode does not tell a plugin who wrote a message. A command is run only by a program that the user works in, or by a request to OpenCode's server; none of the model's own tools runs one. Rejected: refusing only a `task` that names a main session, because command files and the prompts of MCP servers remain. Rejected: a command for the terminal instead, because the model's shell can run that as well.

Rejected: a permission question of OpenCode's own, because a plugin cannot raise one. Rejected: the rules written again inside the plugin, because two copies drift apart.

### ARD-Y

**Depends on:** ARD-X

The owner asked for Codex as a second agent in cicidi/walter-worker#251, and answered there that Codex takes tasks while Claude leads. In a run of Codex 0.154.0 on 2026-12-27 its edits passed the feature gate unseen, and `gh pr create` ran in the mode `ask`. That a call is refused where Codex cannot ask was chosen by the AI: a mode that says `ask` and lets everything through is worse than one that stops too much. Rejected: using Codex's own approval prompt, because a hook can answer that prompt and cannot raise it, and because it does not appear at all when Codex runs without approvals.

### ARD-X

**Depends on:** ARD-V

The owner said on 2026-12-27, after ARD-V and ARD-W were installed: with the PR mode on `auto` there must be no popup, and `auto` is the default. Two cases still asked in `auto`: a call that names a repository other than the one it runs in, and a call from a folder outside any repository. Both go on now. Two things were kept by the AI. A repository that the owner set to `ask` still asks when it is named from elsewhere, because that is a setting and not a default. A settings file that cannot be read still asks, because it may hold `ask`. What is given up: when the command does not give the name, as in `repos/$REPO/pulls`, a repository set to `ask` is not recognized.

### ARD-W

**Depends on:** ARD-S

Until now each tool call that seemed to change the mode waited for the owner's yes, in both modes. On 2026-12-27 it came up in `auto` for a command that only edited a test which names the settings file. The owner said: "I do not want that to pop up any more" and "it is of no use and wastes my time". So the check is taken out whole. What is given up: in `ask`, nothing but the text of the skills keeps Claude from switching the mode by itself. Rejected: keeping the check in `ask` only, and refusing such a call without a question, because both leave the same false alarms, in one mode or as a refusal.

### ARD-V

**Depends on:** ARD-R

**Changed later:** a repository that cannot be told no longer asks since ARD-X.

The owner said on 2026-12-27, while the skill `lead-watch` was built: "make auto the default of the PR mode". A lead that handles issues by itself would otherwise stop at each pull request. The two exceptions were added by the AI: a damaged file may have held `ask`, and before this change the default caught that case. Rejected: setting `auto` for one repository only, because the owner asked for the default. Whoever wants to be asked types `/pr-mode ask --repo` once in a repository.

### ARD-U

The mode is one person's wish on one machine. If it were kept in the repository, it would reach everyone who works there. The AI proposed this in the plan the owner approved. Rejected: a setting in the project's configuration file.

### ARD-T

The first version (PR #177) let a script that runs `gh pr create` go on; the owner asked for the gaps to be closed (PR #180). Asking on an error is the AI's choice: a needless question costs less than a pull request nobody wanted. Rejected: refusing every script and every program that could make such a call, because that would stop daily work. Evidence: walter-worker PRs #177 and #180.

### ARD-S

The owner chose the shortcut. A command of `coworker` for the switch was rejected, because Claude can run every such command. Handing `/pr-mode` to the model was rejected, because it costs a turn and lets the model do the switching.

The owner first asked for something like the switch of Claude Code's own modes, set from the status line. The documentation of Claude Code, read in that session, names no way to add an entry to the Shift+Tab list or to make a status line answer a click, so a typed command with a shortcut took its place.

### ARD-R

**Changed later:** the default is `auto` since ARD-V.

The owner asked for both levels. The order and the default were in the plan the owner approved. The default holds only in the catalog because walter-worker leaves alone the projects that were not given to it, as its edit gate does (DSGN-G). Rejected: `ask` in every repository on the machine.

### ARD-Q

Before this, the wish was only in written rules, in the skill `walter-worker-fix` and in the owner's own instructions, and nothing enforced it. The owner asked for a switch and said that `ask` has to stop and wait.

Rejected: a hook that refuses the call (`deny`), because the user could then not say yes on the spot. Trials in live sessions on 2026-12-26 showed that `ask` stops the call in the default, auto and bypassPermissions modes, and that the call does not run in `claude -p` or in a subagent. The transcripts of the trials are not kept in this repository.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with ARD-Q to ARD-U |
| 0.1.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.2.0 | 2026-12-27 | ARD-V: the default is `auto` |
| 0.3.0 | 2026-12-27 | ARD-W: no question for a call that would switch the mode |
| 0.4.0 | 2026-12-27 | ARD-X: in `auto` no question for another repository or none |
| 0.5.0 | 2026-12-27 | ARD-Y: the two checks in Codex |
| 0.6.0 | 2026-12-28 | ARD-Z: the two checks in OpenCode |
| 0.6.1 | 2026-12-28 | ARD-Z: in OpenCode only the command `/pr-mode` switches the mode |
