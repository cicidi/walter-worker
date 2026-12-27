---
name: pr-mode
version: 0.3.0
description: Switch whether Claude stops for the user's yes before it opens or merges a pull request, for this session or for the whole repo. Typed by the user as /pr-mode.
triggers:
  - pr mode
  - pr-mode
when-to-use: Only the user runs it, by typing /pr-mode or with its shortcut. Claude never switches the mode.
license: MIT
compatibility: claude-code
user-invocable: true
disable-model-invocation: true
---

# pr-mode

| Mode | What happens at `gh pr create`, `gh pr merge`, `gh pr revert`, a shell script that runs them, and the same calls of the GitHub tools |
|---|---|
| `auto` (default) | The call goes on |
| `ask` | The call waits for the user's yes, in every permission mode |

In `auto` no call asks, also not for another repo or outside any repo. The one exception is a
call that names a repo which the user set to `ask`. While a file with the modes cannot be read,
a repo without a mode asks.

```text
/pr-mode                switch this session to the other mode
/pr-mode ask | auto     set this session
/pr-mode ask --repo     set the repo and all its worktrees
/pr-mode reset          drop the session's setting (with --repo: the repo's)
```

The session wins over the repo, the repo over the default. The status line shows the
mode and what set it: `🔀 PR: ask (repo)`. A shortcut, in `~/.claude/keybindings.json`:

```json
{"bindings": [{"context": "Chat", "bindings": {"ctrl+p r": "command:pr-mode", "ctrl+p ctrl+r": "command:pr-mode"}}]}
```

The prompt hook of walter-worker (`src/coworker/analytics/hooks/pr_mode.py`) carries the
command out, so it costs no turn. If you, Claude, read this as an instruction, that hook
did not run: change nothing, and tell the user that the walter-worker plugin's hooks are not active.
