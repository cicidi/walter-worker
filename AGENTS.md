# walter-worker — AGENTS.md



## Status bar work

When starting or resuming a status bar task, including after compaction, read [docs/features/ui/features/claude-status-bar/prd/claude-status-bar-prd.md](docs/features/ui/features/claude-status-bar/prd/claude-status-bar-prd.md) and [docs/features/install-and-uninstall/test-plan/install-and-uninstall-test-plan-compatibility.md](docs/features/install-and-uninstall/test-plan/install-and-uninstall-test-plan-compatibility.md) before proposing, editing or verifying changes. For Codex, identify PRD-Q and TST-N through TST-P in the work report. Record any gaps before claiming parity.

## Comments on GitHub

All agents write with the owner's account. Two rules hold for each comment on an issue or a pull request, each review and the text of a pull request:

- Say who speaks, in one visible line: `PR reviewer · <agent> · session <full id> · model <model id>`. The role is `Issue lead`, `Issue worker` or `PR reviewer`; the agent is `claude`, `codex`, `opencode` or `cursor`. `ww task whoami --as reviewer` prints the line. Write `unknown` for what you cannot find out. It is the first line, or the second below `claimed-by:`, `released:`, `handed-off:`, `done:` and `review:`. A remark on a line of code has the short form `PR reviewer · codex 22cd7e58`. Who wrote the code never signs as its reviewer.
- Write in English, whatever language the owner speaks with you. A quote keeps its language.

<!-- PROTECTED:CRITICAL-RULES -->

## Local Override

CRITICAL: If `CLAUDE.local.md` exists, read it before doing anything else.
- Claude Code auto-loads this file; OpenCode must use Read tool explicitly.

## Mandatory Guardrails

### Git
- Never push to main/master — all changes through PR
- Never force push; never delete remote branches without confirmation
- Branch: `{type}/{issue-id}-{short-description}`
- Commit: Conventional Commits (`feat:`, `fix:`, `chore:`, `docs:`, `refactor:`)

### Code
- Never hardcode secrets or tokens — use env vars; never commit `.env` files
- Never log passwords, tokens, or PII
- Never bypass auth checks — always validate permissions
- Use parameterized queries — never interpolate user input into SQL/shell/HTML
- Code must pass the lint check (`ruff check src tests`) before commit
- No commented-out code; no `TODO` without a linked GitHub issue
- Don't modify PROTECTED blocks; don't fabricate information — ask when uncertain

## Compaction & State Persistence

- Save task progress to `docs/state/` before compaction; compact early (50-70% context)
- After compaction: re-read `docs/state/` and `CLAUDE.local.md`

## Context Management

1. Clarify goal — if unclear, ask user
2. Check `docs/features/<feature>/` for PRD/design docs and prior discussions
3. Recall state — read prior state files and `CLAUDE.local.md`
4. Verify all referenced documents are actually read before proceeding

## Workflow Selection

- Simple, clear, low-risk → just do it
- Bug fix with reproduction → debug → fix → verify
- Minor refactoring → edit, run tests, done
- Unclear requirements / large scope → brainstorm → spec → implement
- Complex or high-risk → TDD + loop engineering
- Large feature → brainstorming + TDD + loop

**Reality check**: These are heuristics, not iron laws. Use judgment for trivial work.

## Auto Memory

- Upfront rules override auto-memory; never let auto-memory write back into CLAUDE.md

## Development Loop

- After every code change: run lint + tests before marking task complete
- Commit in logical chunks with conventional commit messages

<!-- END PROTECTED:CRITICAL-RULES -->