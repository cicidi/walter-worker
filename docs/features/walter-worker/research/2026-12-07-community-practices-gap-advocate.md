# Advocate report: community-practices gap research

Date: 2026-12-07. Reviews `2026-12-07-community-practices-gap.md`.
Evidence: `~/.claude/settings.json`, `~/.claude.json`, `setup/install.sh:640-705`, live `claude` processes,
tmux config, and the code.claude.com docs pages /hooks (Notification section) and /terminal-config.

## Confirmed

- **There is no Notification hook today.** settings.json has six other hook events, and `_merge_hook` never registers Notification.
- **The built-in alert misses most sessions.** Only Ghostty, Kitty and iTerm2 get a native notification; other terminals get nothing. 4 of the 5 live sessions sampled run in tmux, and the outer terminal is WezTerm. `preferredNotifChannel` is unset.
- **G1 is feasible here.** The tmux-hosted `claude` processes inherit `DISPLAY=:1` and `DBUS_SESSION_BUS_ADDRESS`, and `notify-send` is installed.

## Refuted

- **The Cherny evidence does not support a hook.** He uses iTerm2, which sends notifications natively. The community practice is the built-in alert.
- **"Notify when Claude needs permission" mostly does not apply.** Every live session runs `--dangerously-skip-permissions`, so `permission_prompt` rarely fires. The real value is `idle_prompt`: about 60 s after a reply with no typing, and not while a background subagent runs.
- **G2's stated risk, `defaultMode: auto`, is not what governs real sessions.** They bypass permissions entirely, so a PreToolUse guard is the only check left. G2 is underrated.

## Amended

- **Matcher.** `_merge_hook` hardcodes `matcher: ''`, which on Notification also matches `auth_success`, `elicitation_response`, `plugin_notification` and `quota_*`. Add a matcher argument: `idle_prompt|permission_prompt|elicitation_dialog|elicitation_url_dialog|agent_needs_input`.
- **Message.** The payload has `message`, optional `title`, `notification_type`, `cwd`, `session_id`, and `agent_id` in subagents. The message text is generic, so include the folder basename and the tmux session name (`tmux display -p '#S'`).
- **Duplicates.** The Ghostty session (pid 17473) already gets the native alert. Skip when TERM_PROGRAM is ghostty, kitty or iTerm.app. Hooks still fire even with `notifications_disabled`.
- **Delivery path.** `terminalSequence` (OSC 777) needs no D-Bus, but tmux drops it for panes you are not viewing, and many sessions here are detached. Keep notify-send as the main path. Use `async: true` or a short `timeout`, because the default is 600 s.
- **Missing environment.** If the tmux server starts from SSH, DISPLAY and DBUS will be missing. Exit 0 and log once.
- **Flood.** `idle_prompt` fires once per reply. Add a cooldown per `session_id` next to the kill switch. GNOME Do Not Disturb also works.
- **Phone push.** `agentPushNotifEnabled` is unset, though the push feature flags are on. Say the two coexist; don't try to dedupe.
- **Cron and loop.** `coworker check` launches no `claude`, and `-p` never produces `idle_prompt`. No action needed.

## Unsupported habit claims

- **H1:** counting `EnterPlanMode` calls misses plan mode entered with Shift+Tab. Count `permission_mode: plan` in transcripts instead.
- **H2:** "p90 span 99 h" is wall-clock time and includes idle days in resumed sessions. "Corrections in 13 sessions" does not show the "two failed corrections" pattern.
- **H4 and H5:** Esc Esc rewinds may leave no transcript trace. The method for counting images is not stated, and the agent takes Playwright screenshots itself.
- **H6:** stock, franklin and photo-fix do have only CLAUDE.local.md, which may be deliberate privacy. The-super-lab has neither file.
- **G1 value:** the method behind "46% of active windows" is not given.

## Missed

- **Existing tool not inventoried.** The tmux binding `C-c` opens `~/.cargo/bin/claude-tmux`, a session popup. Check whether it shows waiting sessions. For a tmux-heavy user, a tmux-native signal (window flag or count in the status bar) may beat pop-ups.
- **Built-in session status.** OSC 7501 session status, and `agent_needs_input` / `agent_completed` in agent view, could make G1 unnecessary if the user moves to agent view.
- **Ranking.** G2 should come before G3. Every session runs in bypass mode, and `on-pre-tool.sh` (8 lines) blocks nothing.

**Verdict:** G1 is still a sensible first step. Ship it only with these four changes: a type matcher, the tmux session name in the message, a skip for terminals that already notify, and a cooldown.
