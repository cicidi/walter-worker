---
feature: analytics-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Analytics Dashboard — Decision History, part 09 (the dashboard in the terminal)

This is a part of the [decision history](analytics-dashboard-decision-history.md). It holds the owner's decision of 2026-12-26 about a dashboard in the terminal. The behavior is in the [design part](../design/analytics-dashboard-design-terminal.md). The number 09 is that of the implementation plan's part; there is no part 08 here.

**Identifiers go on from part 06,** which ends at ARD-DP.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-DQ | 2026-12-26 | The dashboard gets a version for the terminal, whose look and functions come as close as they can to the web page. |

## Evidence Appendix

### ARD-DQ

The owner wrote: "另外 dashboard 還要做一個terminal 版本的 樣子,或者功能儘量接近網頁版" (session `fc763524`, 2026-12-26), and left the rest to the AI for the night. It fits what the owner said in ARD-DJ: the terminal and tmux are the place the owner looks.

The AI made two choices the owner has not confirmed. They stand as QUES-CU, the library, and QUES-CV, the command's name, in the [entry design](../design/analytics-dashboard-design.md#open-questions).

Rejected: a program that asks the running web server for its data. It would need the server, and its password where one is set, to show what lies in a file beside it. Rejected: a text browser on the web page, because the page is built by scripts that such browsers do not run.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with ARD-DQ |
