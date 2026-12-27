---
feature: web-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Decision History, part 05 (session history)

Decisions about the page of past sessions: the summary of a session, the methods it offers, and the command that resumes it. Decisions about the search are in [part 06](web-dashboard-decision-history-06-session-search.md). The behavior is in the [design](../design/web-dashboard-design-session-history.md).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](../design/web-dashboard-design.md#dsgn-dw).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-CP | 2026-12-14 | The summary is written automatically when a session ends, by DeepSeek's newest Flash model, in the language of the prompts. An accepted method goes to the proposed skills that wait for approval. |
| ARD-M | 2026-12-12 | A summary also offers any method in the session worth keeping as a skill, as a question the user can accept or ignore. |
| ARD-L | 2026-12-12 | The outcome summary is one paragraph of 100 to 200 characters. |
| ARD-K | 2026-12-12 | A summary is made from every user prompt and the first sentence of every assistant reply. The 12,000-character cut no longer applies. |
| ARD-I | 2026-12-12 | Resuming is offered as a command to copy, at first for Claude Code sessions only. The page does not run it. |
| ARD-H | 2026-12-12 | A session's summary says what was done and finished. A Regenerate button calls DeepSeek again and overwrites the stored summary. |

## Evidence Appendix

### ARD-CP

A summary that has to be asked for is missing when it is needed. The owner allows the prompts to be sent to DeepSeek for this and named the model as 4.1 Flash Pro. DeepSeek's list has a V4.1 Flash and a V4 Pro; the Flash model was taken and the owner was told so. A skill changes how every later session works, so an accepted method is approved once more.

Rejected: a summary only on request; a skill that is active as soon as the offer is accepted. Evidence: the owner's instructions of 2026-12-14 in session `7e0f5b0a`, and on the language in the session that reviewed the dashboard; DSGN-CY, DSGN-G, DSGN-L.

**后来的修改。** Since memory-platform ARD-J (2026-12-16) Claude Haiku writes the summary; DeepSeek is asked only when the user allowed it as a fallback (DSGN-G).

### ARD-M

A short overview leaves out reusable methods. The owner wants the summary to point them out and ask whether to keep each one, so that nothing of value is lost.

Rejected: turning every such method into a skill without asking. Evidence: the owner's instruction in session `b433a4a3`; DSGN-L.

**后来的修改。** ARD-CP says what accepting an offer does, which was still open then.

### ARD-L

The owner wants an overview short enough to read at a glance in a list of sessions, and gave the length as 100 to 200 Chinese characters.

Rejected: a summary in five separate parts with a headline, which the first draft of DSGN-G proposed. Evidence: the owner's instruction in session `b433a4a3`; DSGN-G.

### ARD-K

The cut was a guard against a provider rejecting long prompts (commit `9ad28ac`), and 194 of 472 recorded sessions exceed it. Prompts and first sentences span a whole session and stay small.

Rejected: the first 12,000 characters only; and the whole session, which the owner asked for first and withdrew as too slow. Evidence: the owner's instructions in session `b433a4a3`; DSGN-G.

### ARD-I

The owner wants to copy one command that changes folder and resumes a session. The dashboard can be reached from other machines, so the page must not run commands.

**后来的修改。** Since 2026-12-14 OpenCode sessions have a command too. They were left out only because their command was unknown (DSGN-I).

Rejected: a button that runs the command on the machine. Evidence: the owner's instruction in session `b433a4a3`; DSGN-I.

### ARD-H

The existing summary scores efficiency but does not say what a session achieved. The owner wants that, and wants to replace a summary that is missing or poor.

Rejected: keeping earlier summaries as versions; the owner chose to overwrite. Evidence: the owner's instruction in session `b433a4a3`; DSGN-G and DSGN-H.

**后来的修改。** Since memory-platform ARD-J (2026-12-16) the button asks Claude Haiku; DeepSeek is asked only when the user allowed it as a fallback (DSGN-H).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with ARD-H, ARD-I, ARD-K, ARD-L, ARD-M and ARD-CP, moved from the analytics-dashboard decision history (ARD-DO) |
| 0.2 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.2.2 | 2026-12-27 | The part number of the search is 06; ARD-CP and ARD-H say which model is asked since memory-platform ARD-J |
