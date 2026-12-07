# Community Claude Code practices vs walter-worker — gap research

Date: 2026-12-07. Trigger: the user asked what influencers, well-known engineers
(Karpathy and others) and popular GitHub repos do with Claude Code that
walter-worker does not do yet, and which good habits the user lacks.

## 1. Sources

- People: Boris Cherny (Claude Code thread, threadreaderapp 2007179832300581177),
  Anthropic best-practices docs (code.claude.com/docs/en/best-practices),
  Karpathy (Software 3.0 talk; context engineering, partly secondhand),
  Dex Horthy / HumanLayer (advanced context engineering), Geoffrey Huntley (Ralph),
  Kent Beck (augmented coding), Harper Reed, Simon Willison, Armin Ronacher,
  Mitchell Hashimoto, Peter Steinberger, Thorsten Ball, Jesse Vincent.
- Repos (stars from `gh api`, 2026-12-07): obra/superpowers, affaan-m/ECC,
  multica-ai/andrej-karpathy-skills, anthropics/skills, anthropics/claude-plugins-official,
  github/spec-kit, garrytan/gstack, thedotmack/claude-mem, humanlayer, snarktank/ralph,
  ccusage, ccstatusline, claude-squad, disler/claude-code-hooks-mastery,
  parcadei/Continuous-Claude-v3, carlrannaberg/claudekit, cobusgreyling/loop-engineering.
- "cockpock": no match found. Closest handle is @cocktailpeanut (Pinokio), with no
  Claude Code workflow posts. Needs the user's link.
- Local: walter-worker inventory (hooks, memory, dashboard, features, rules, sync, cron)
  and 30 days of the user's transcripts (84 sessions).

## 2. What walter-worker already covers

| Community practice | walter-worker |
|---|---|
| Persistent memory + injection (claude-mem, ECC) | mem0 + Qdrant capture, search, feature-notes injection |
| Spec pipeline (spec-kit, BMAD, RPI) | wayfinder + spec-write/review/ticket + implement |
| Adversarial plan review (gstack, grill-me) | spec-review, grilling, advocate step in CLAUDE.md §0.5 |
| Worktree per task (claude-squad, Anthropic docs) | `coworker feature start` |
| Status line with context % and cost (ccstatusline) | custom status line, CCR cost fix |
| Cost / usage analytics (ccusage) | dashboard cost pages |
| Learn from corrections (Cherny, Hashimoto) | correction detector, wrong-history rules, rules.yaml |
| Scheduled checks (loop-engineering) | `coworker check` cron |
| Multi-model second opinion | DeepSeek judge, CCR, multi-model-team |

## 3. Gaps in walter-worker

| # | Gap | Who does it | Value for this user | Cost |
|---|---|---|---|---|
| G1 | **Desktop notification when Claude waits** (Notification hook) | Cherny (system notifications on 5 tabs), disler hooks-mastery | High: 2+ sessions in parallel in 46% of active windows, peak 10; no notification hook today | Small |
| G2 | Destructive-command / secret guard hook (PreToolUse, exit 2) | gstack `/careful`, claudekit, Anthropic docs (deny rules over CLAUDE.md) | Medium: `defaultMode: auto` with a broad allow list | Medium; false positives block work |
| G3 | Handoff doc before compaction (PreCompact hook) | Continuous-Claude, Horthy "intentional compaction" | Medium: 17% of sessions compact; long sessions run for days | Medium |
| G4 | "Verify before done" Stop gate | superpowers, humanlayer stop-checks | Low-medium: rule exists in CLAUDE.md §10 as text only | Risk of blocking loops |
| G5 | Auto-format PostToolUse hook | Cherny | Low: per project, not global | Per project |
| G6 | 5-hour block / limit prediction | ccusage, Usage-Monitor | Low | Small |

## 4. Habits the user lacks (from 30-day transcripts)

| # | Habit | Evidence | Source |
|---|---|---|---|
| H1 | **Plan mode for ad-hoc multi-file work** | EnterPlanMode 0 in 84 sessions | Cherny, Anthropic docs, Hashimoto |
| H2 | **Short sessions; `/clear` between tasks and after two failed corrections** | p90 session span 99 h, max 312 h; 17% compacted; corrections cluster in 13 sessions | Anthropic docs, Ball, Horthy |
| H3 | Focused `/compact <what to keep>` | `/compact` used 2 times | Anthropic docs |
| H4 | `/rewind` (Esc Esc) instead of correcting forward | no use found | Anthropic docs |
| H5 | **Screenshots for UI and bugs** | 0 images pasted, yet heavy dashboard work | Steinberger, Ball, Cherny |
| H6 | Shared project CLAUDE.md with build/test commands | the-super-lab, stock, franklin, photo-fix have only CLAUDE.local.md | Cherny, Anthropic docs |
| H7 | Headless `claude -p` for scripted jobs | 0 uses | Anthropic docs, Huntley |

Good habits already present: heavy subagent delegation (3.3/session), worktrees,
AskUserQuestion at decision points, spec-first for big work, multi-model use.

## 5. Recommendation

Act now on **G1** only: small, additive, silent on failure, easy to turn off.
G2 and G3 change agent behavior and need a design round. Habits H1–H7 go to the
user as a report; H6 could later become a `coworker project` helper.

## 5a. After the advocate review

See `2026-12-07-community-practices-gap-advocate.md`. Applied to G1:

- Matcher limited to `idle_prompt|permission_prompt|elicitation_dialog|elicitation_url_dialog|agent_needs_input`
  (an empty matcher also fired on `auth_success` and quota notices).
- Title names the folder and, inside tmux, the tmux session.
- Skipped in Ghostty, kitty and iTerm2, which alert on their own.
- One alert per session per 30 s; hook timeout 10 s.
- Live sessions run with permissions skipped, so `idle_prompt` is the trigger
  that matters, not `permission_prompt`.

Re-ranked: G2 (guard hook) moves ahead of G3, because a PreToolUse guard is the
only check left when permissions are skipped. Habit claims H1, H4 and H5 are
weaker than stated (plan mode via Shift+Tab, Esc Esc and pasted images may not
show in the counts used).

## 6. Risks for G1

- Notifications from 10 sessions can become noise → message names the folder;
  a kill switch file turns them off.
- No display (SSH, headless) → `notify-send` fails; hook must exit 0 silently.
- macOS support required by the project → use `osascript` there.
- Claude Code also sends phone push (`agentPushNotifEnabled`); desktop
  notification is for the machine the user is sitting at, not a replacement.
