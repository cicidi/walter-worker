---
feature: web-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Decision History, part 07 (usage and graphs)

Decisions about the pages that count and draw what was used. The behavior is in the [design](../design/web-dashboard-design-usage-graphs.md).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](../design/web-dashboard-design.md#dsgn-dw).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-DG | 2026-12-16 | Each skill on the Tools and skills page has a wave of its weekly uses over the last 13 weeks, after Last used. |
| ARD-CS | 2026-12-14 | What a sub-agent did counts in the session that started it. |
| ARD-CM | 2026-07-27 | The knowledge graph is drawn as a picture that can be turned, with all its points, not as a table or a sample. |

## Evidence Appendix

### ARD-DG

The owner asked for a wave to the right of Last used that shows the trend of a skill's use over the last three months. It is 13 points, one for each 7 days counted back from now, drawn with the page's existing small line chart; the column sorts by the last four weeks. It counts what the page's filters let through.

Rejected: days as points, too ragged for skills used a few times a month; calendar weeks, whose last point would be a part week. Evidence: the owner's messages of 2026-12-16 in session 6aa508bf (the word "scale", dictated, read as "skill").

### ARD-CS

The tool calls and tokens of sub-agents were counted nowhere. The proposal was built first and shown with its effect on the totals, and the owner agreed.

Rejected: leaving them out. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; analytics listener, DSGN-C.

### ARD-CM

The page first gave the graph as two tables. The owner asked for a picture, then for one that turns, and then asked why it held less than before. The picture was reported as done, but it was flat and could not be turned; the review of 2026-12-14 found that and recorded the decision here.

Rejected: the 2.5 MB page that Graphify makes, and a picture of 400 of the points. Evidence: the owner's three instructions of 2026-07-27 in session `7711aae7`; DSGN-CV.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with ARD-CM, ARD-CS and ARD-DG, moved from the analytics-dashboard decision history (ARD-DO) |
| 0.2 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
