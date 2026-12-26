---
feature: terminal-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Terminal Dashboard — Decision History

This is a sub-feature of [ui](../../../design/ui-design.md). It was a part of the decision history of [web-dashboard](../../web-dashboard/decision-history/web-dashboard-decision-history.md) until 2026-12-26 (web-dashboard ARD-DS). It holds the owner's decisions of 2026-12-26 about a dashboard in the terminal. The behavior is in the [design part](../design/terminal-dashboard-design.md).

**Identifiers go on from those of the web dashboard, which ended at** ARD-DP.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-DR | 2026-12-26 | The terminal version is drawn with the library Textual, and its command is `ww dashboard`. |
| ARD-DQ | 2026-12-26 | The dashboard gets a version for the terminal, whose look and functions come as close as they can to the web page. |

## Evidence Appendix

### ARD-DR

The AI had chosen both on 2026-12-26 and asked the owner about them as QUES-CU and QUES-CV. The owner answered "1 ok2 ok" the same day (session `fc763524`). The reasons are with the two questions in the [design](../design/terminal-dashboard-design.md#open-questions).

### ARD-DQ

The owner wrote: "另外 dashboard 還要做一個terminal 版本的 樣子,或者功能儘量接近網頁版" (session `fc763524`, 2026-12-26), and left the rest to the AI for the night. It fits what the owner said in ARD-DJ: the terminal and tmux are the place the owner looks.

Rejected: a program that asks the running web server for its data. It would need the server, and its password where one is set, to show what lies in a file beside it. Rejected: a text browser on the web page, because the page is built by scripts that such browsers do not run.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with ARD-DQ |
| 0.2 | 2026-12-26 | ARD-DR answers QUES-CU and QUES-CV |
| 0.3 | 2026-12-26 | Moved here from the web dashboard's documents (web-dashboard ARD-DS) |
