---
feature: autoworker
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Auto-worker — Decision History, Part 2: The Polish-Loop Scripts

This page is a part of the [auto-worker decision history](autoworker-decision-history.md), which holds ARD-A to ARD-E. It records the decisions about the polish-loop scripts that the commit history shows and that are in effect at commit `aee499f`. Only one of them, ARD-F, was made after the entry documents were written; the other two are older and had not been recorded. Newest first. Each has an entry in the Evidence Appendix with its reason and the options it rejected.

Two facts about the scripts have no recorded reason and are therefore not listed as decisions: that the polish loop exists as a shell driver around OpenCode (commit `c26e4ab`, whose message says only "autonomous polish-loop automation"), and the per-cycle time limit of 1500 seconds (commit `02b8799`). Their reasons are UNKNOWN; ask the owner.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-F | 2026-11-24 | The polish-loop driver's default manager model is `zai-coding-plan/glm-5.4`. |
| ARD-G | 2026-09-25 | The polish-loop driver works on the checkout it is stored in, unless `POLISH_REPO` names another folder. |
| ARD-H | 2026-07-08 | The polish-loop test gate fails only when a line containing `PROTECTED:` is removed. An added line that contains it is allowed. |

## Evidence Appendix

### ARD-F

The default had been `zai-coding-plan/glm-5.2`. The commit message states that the provider no longer lists that model, and that `opencode run -m zai-coding-plan/glm-5.4` answered a test prompt on 2026-11-24. Rejected: keeping `glm-5.2`, which the provider no longer serves. Evidence: walter-worker PR #24, merged as `8a83dc3`; `scripts/polish-loop-driver.sh` at `aee499f`.

### ARD-G

The driver used to name the author's own checkout path as its default. On any other machine that folder does not exist, and the driver failed on its first step. The commit message says the new default was verified from two locations. Rejected: a fixed absolute path as the default. Evidence: walter-worker commit `640d173`; the comment above the default in `scripts/polish-loop-driver.sh` at `aee499f`.

### ARD-H

The first version of the check failed on any added or removed line containing `PROTECTED:`. In a new file every line is an added line, so a new document that only mentioned the word made the gate fail. The rule the gate enforces is that protected blocks are not modified, and a modified or deleted marker always shows as a removed line. The commit message says the narrower check still caught a removal made for the test. Rejected: flagging added lines as well. Evidence: walter-worker commit `abc3c5b`; the comment above the check in `scripts/polish-loop-qa.sh` at `aee499f`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-F, ARD-G and ARD-H from PR #24 and commits `640d173` and `abc3c5b` |
