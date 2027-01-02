---
feature: claude-status-bar
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Claude Status Bar — Design

How walter-worker meets the [PRD](../prd/claude-status-bar-prd.md). The items about the branch are in a [part of their own](claude-status-bar-design-branch-state.md). Decisions are in the [decision history](../decision-history/claude-status-bar-decision-history.md). DSGN-A was core-cli DSGN-J until 2026-12-26.

## Problem Statement

The owner's bar was a shell script in `~/.claude/`, not under version control. It used `stat -c` and `date -d`, which a Mac does not have, and it would have to be copied to every machine by hand.

## Solution

The program `ww` draws the bar itself. `ww setup` switches it on during installation.

## User Stories

In the [PRD](../prd/claude-status-bar-prd.md#user-stories).

## Implementation Decisions

ARD-A and ARD-B in the [decision history](../decision-history/claude-status-bar-decision-history.md).

## Codex terminal status (#338)

Codex CLI 0.180.0 offers its own status fields through `/statusline`.
`ww statusline codex [SESSION_ID]` shows the additional Walter Worker fields
without changing either client's preferences. The user can invoke it from
a terminal in the checkout or supply a session ID from Codex. The command
uses `CODEX_THREAD_ID` when the caller supplies it in the environment.

The renderer shares the Claude view's checkout, feature, PR mode, git and
cached GitHub status paths. Worktree counts show staged, unstaged and
untracked files separately. Branch divergence uses the last fetched Git
refs. GitHub checks are read from the existing cache while its background
refresh runs. The two-second Git budget applies to both clients.

The [Codex provider](../../../../../../src/ww/analytics/codex_footer.py) reads the displayed thread from the MCP resource request and shares the four groups from [draw_status](../../../../../../src/ww/analytics/draw_status.py). Each group gets one line with its own width budget. The workspace line gives the private-context warning first priority. It reserves space for the feature only when at least part of the path ending can share the line with the warning and feature. The other lines reserve space for model and usage, branch and changes, and session identity. The adapter shortens long paths and titles and keeps whole fields in display order. The host controls the available height. The [terminal probe](../../../../../../tests/compatibility/terminals.py) checks which lines remain visible. Fields that do not fit are available through `ww statusline codex SESSION_ID` when recorded. Quotas and live permissions come from the host snapshot alone.

To use the provider with a managed installation, set the following keys in the corresponding tables of the Codex configuration. Replace the command with the absolute path to the installed WW Python. Preserve other keys and any user-selected provider. Restart Codex to reload the server.

```toml
[mcp_servers.walter-worker-statusline]
command = "/absolute/path/to/.ww/bin/python"
args = ["-m", "ww.analytics.codex_footer"]
env_vars = ["TMUX", "TMUX_PANE", "COLUMNS", "CODEX_HOME"]

[tui]
status_line_provider = { server = "walter-worker-statusline", tool = "statusline" }
```

The [session meter](../../../../../../src/ww/analytics/codex_meter.py) counts distinct started turns and response IDs separately. Elapsed time includes idle time. A positive WW lead mark is shown when available. Session edits and average API time remain unknown without matching telemetry. A host USD amount takes priority. The label `~$… API` indicates an estimate using [standard API rates](https://developers.openai.com/api/docs/pricing) for Sol 6.2 and Astra 6.3. Unknown models and writes without retention information leave the estimate partial or unavailable. Subscription charges and speed premiums are outside this estimate.

## Design

<a id="dsgn-a"></a>

### DSGN-A — `ww statusline`

Claude Code runs the command in the setting `statusLine` and shows what it prints under the prompt. After a backup of `settings.json`, `ww statusline on` sets that setting to `~/.ww/bin/ww statusline draw`, drawn again every 5 seconds (`refreshInterval`). An interval of the user's own is kept. A status line of the user's own is kept, unless `--replace` is given. With `--dry-run`, `on` and `off` say what would change and change nothing. `off` removes the setting again, but only when it is this one. `on` changes nothing when `~/.ww/bin/ww` is not there. This meets PRD-D and PRD-E.

`draw` (`src/ww/analytics/draw_status.py`) prints the four rows of PRD-A. It uses the Python standard library, `git` and `tmux`, and sends nothing itself; a process beside it asks GitHub about the branch (DSGN-E). All calls of git together take at most two seconds, and none of them writes to the repository: a refreshed index could make a commit fail that is made at the same moment. A control character in a name or a commit title is shown as a space. On an error it prints one line with the kind of error, and never fails. An item that does not fit goes to the next line whole (PRD-B).

For a session whose model a router put in Claude's place, two figures differ from what Claude Code reports (PRD-C). The cost is worked out from the tokens in the transcript and the price of each model, each reply counted once although the transcript repeats its tokens on several lines, and the context is measured against that model's own size. The prices are a table in the file, taken from the owner's script on 2026-12-25; they are not looked up, so they can be out of date.

The version is the first seven characters of the commit that the installed `ww` was built from, and the day of the build, both from `~/.ww/build.json`. The version of the package is not shown, because it has been 0.1.0 since the start. Without that file, as in a development install, the item is left out.

A session is a lead (PRD-H) when one of three things holds. `leads` in `src/ww/analytics/roster.py` looks at them in this order:

1. It used one of the skills for leads, `worktree-lead` or `lead-watch`. The hooks then put the empty file `lead` into the session's folder, `~/.ww/analytics/sessions/<session id>/`. It stays when the session is resumed. A subagent that uses the skill leaves no mark.
2. Its name ends in `-lead`, as the sessions that `ww lead start` starts.
3. The database has a teammate that names it as its lead.

The database is opened for reading only. When it is busy for 0.2 seconds, the bar goes on without it. The Live page takes the first of the three as well, so that a lead without teammates has its mark there too.

Each item is a sign and a name in one color, and its value in another. The numbers are those of the 256 terminal colors; they come close to Benjamin Blue, the owner's theme.

| Row | Items, each with the color of its value |
|---|---|
| 1 | 📁 project path teal 43, bold; 🎯 feature gold 214, or `none` in red 131; 👑 Agent Lead `true` yellow 220, bold, or `false` silver 250; 🖥️ tmux lavender 183, only inside tmux; 👤 user silver 250, `@` yellow 220, computer sky 117; 🕐 start silver 250 |
| 2 | 🤖 model peach 216, bold; 🧠 effort by its level; 💭 ctx a bar of 20 blocks; 💰 cost; 🔄 turns; ⏱️ elapsed; ⚡ avg_api |
| 3 | 🌿 branch mint 121; 📡 remote and 🐙 github as in [DSGN-D](claude-status-bar-design-branch-state.md#dsgn-d) and [DSGN-E](claude-status-bar-design-branch-state.md#dsgn-e); 🔀 PR, the PR mode: green 71 for `ask` and yellow 220 for `auto`, what set it gray 243, only where the mode is checked; ✏️ claude_change and 📝 local_change green 71 for added and red 131 for removed lines, or `clean` in gray 243; before them the number of changed files silver 250; 💬 last_commit coral 209, its time gray 243 |
| 4 | 🪪 session name and session ID silver 250, with six spaces between; 📂 folder orange 172, only when the session works in a folder below the project path; 🧰 walter-worker gold 214, its day gray 243 |

| Value | Calm | Yellow 220 | Red 131 |
|---|---|---|---|
| ctx | green 71, below 50% | from 50% | from 80% |
| cost | soft green 108, up to $1 | over $1 | over $3 |
| elapsed | soft green 108, up to 30 minutes | over 30 minutes | over 1 hour |
| avg_api | soft green 108, up to 3 s | over 3 s | over 8 s |
| turns | soft green 108, up to 100 | over 100 | never |
| effort | low: soft green 108 | medium | high; max is rose 211 |

`draw` also keeps the figures for the dashboards (PRD-G; web dashboard DSGN-CX). A user with a status line of their own can go on handing the same document to `ww statusline`, which prints nothing. `ww purge` asks for `ww statusline off` first, because it deletes the command the setting runs.

<a id="dsgn-b"></a>

### DSGN-B — Switched on by `ww setup`

`ww setup` ([install-and-uninstall DSGN-S](../../../../install-and-uninstall/design/install-and-uninstall-design-setup.md#dsgn-s)) looks at the setting `statusLine`:

| What is set | What setup does |
|---|---|
| nothing | switches the bar on |
| this bar | nothing |
| another command | says which, and asks whether to replace it; with `--yes` alone it is kept |

Setup keeps the replaced setting, and `ww setup --remove` puts that one value back. `ww restore statusline-on` is the other way; it brings back the whole `settings.json` of that moment and so undoes every other change made since. This meets PRD-F.

<a id="dsgn-c"></a>

### DSGN-C — Compared with the owner's script

Both were given the same input on 2026-12-26, in a temporary home folder. The four rows held the same items with the same values. Two labels differ: the script says `github_change` and `last_commited`, the program says `local_change` and `last_commit`, because the lines counted are not on GitHub yet and "commited" is a misspelling. The script also ran `ccusage` every two minutes and made no use of its answer; the program does not.

### Sub-problem ownership (子问题归属)

| Sub-problem | Owner | Evidence |
|---|---|---|
| Which items the bar shows | 人决定 | the owner's script, ARD-A |
| Whether an install may switch it on | AI 查完人决定 | ARD-B |
| Whether nothing of the script is lost | AI 查 | DSGN-C |
| With which branch a branch is compared | AI 查完人决定 | ARD-F |
| What the lines of local_change count against | AI 查完人决定 | ARD-G |

## Testing Decisions

The drawing, the counting and the switching are tested with prepared input and a temporary home folder. The comparison with the owner's script is by hand, because the script is not in the repository.

## Out of Scope

As in the [PRD](../prd/claude-status-bar-prd.md#out-of-scope).

## Further Notes

The file `~/.claude/turn-counter-<session>.json` belonged to the script; the program counts in `~/.ww/analytics/status/<session>.turns`.

## Alternatives Considered

Shipping the shell script as it was: rejected, because of the commands a Mac lacks and its three hard-wired paths.

## Drawbacks

The prices of routed models are a table that someone has to maintain.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Claude Code changes the document it hands over | A missing figure is shown as `?` or left out; the bar never fails |
| `gh` hangs, asks something or is not logged in | The bar does not wait for it; the process beside it ends after 20 seconds, and the item says how old it is |

## Open Questions

None. What to improve is ui QUES-A.

## Reversibility

`ww statusline off`, or `ww setup --remove` for the setting from before.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | How the setting from before comes back |
| 0.3 | 2026-12-26 | DSGN-A: the colors, the PR mode, the installed version, the path of the project, and the name and ID apart, as built on master |
| 0.4 | 2026-12-26 | DSGN-A: `on` writes `refreshInterval` (feature-system QUES-W) |
| 0.5 | 2026-12-26 | The setting runs `~/.coworker/bin/ww`; one with the older name still counts as ours (walter-worker PRD-X) |
| 0.5.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.2 | 2026-12-27 | DSGN-A: a routed reply is priced once; git is only read; no control characters |
| 0.5.3 | 2026-12-27 | DSGN-A: `on` looks for `~/.coworker/bin/ww`, the program the setting runs |
| 0.6.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.7.0 | 2026-12-28 | DSGN-A: Agent Lead (PRD-H) |
| 0.8.0 | 2026-12-28 | `ww statusline on` and `off` take `--dry-run` |
| 0.9.0 | 2026-12-28 | DSGN-D and DSGN-E, in a part of their own: the state of the branch |
