---
feature: terminal-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Terminal Dashboard — Decision History

This is a sub-feature of [ui](../../../design/ui-design.md). It was a part of the decision history of [web-dashboard](../../web-dashboard/decision-history/web-dashboard-decision-history.md) until 2026-12-26 (web-dashboard ARD-DV). It holds the owner's decisions of 2026-12-26 about a dashboard in the terminal. The behavior is in the [design part](../design/terminal-dashboard-design.md).

**Identifiers go on from those of the web dashboard, which ended at** ARD-DP.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-DU | 2026-12-26 | Diagrams in documents are drawn by the package termaid, which every install gets. |
| ARD-DT | 2026-12-26 | The specs are a tree, and the arrow keys lead between the list of pages and a page. |
| ARD-DS | 2026-12-26 | The lines to type in show the likely rest of the text, and the right arrow takes it. |
| ARD-DR | 2026-12-26 | The terminal version is drawn with the library Textual, and its command is `ww dashboard`. |
| ARD-DQ | 2026-12-26 | The dashboard gets a version for the terminal, whose look and functions come as close as they can to the web page. |

## Evidence Appendix

### ARD-DU

The owner asked whether the sequence diagrams in a document need an engine, and asked that walter-worker install it by default if so (session `fc763524`, 2026-12-26). They do. The choice of the engine is the AI's.

| Package | Why, or why not |
|---|---|
| [termaid](https://pypi.org/project/termaid/) 0.16.0 | Chosen: Python alone, 0.3 MB, MIT license, no other package needed, no call to the network or to other programs in its code |
| [mermaid-ascii](https://pypi.org/project/mermaid-ascii/) 1.2.0 | A program in Go, about 10 MB for each system, and no build for a Mac with an Intel chip |
| [mermaid-ascii-diagrams](https://pypi.org/project/mermaid-ascii-diagrams/) 0.1.1 | Two releases, the last in January 2026 |
| Mermaid's own command | Needs Node.js and a browser, and makes a picture that most terminals cannot show |

### ARD-DT

The owner asked for the specs as a tree, and found that the arrow keys did not lead back to the left column (session `fc763524`, 2026-12-26). Only `n` did.

### ARD-DS

The owner tried the terminal version and asked for hidden suggestions as in Claude Code, taken with the right arrow (session `fc763524`, 2026-12-26). Where they come from is the AI's choice: what Claude Code suggests, and what the user wrote before. Rejected: asking a model at each pause, which costs money and sends what is typed.

### ARD-DR

The AI had chosen both on 2026-12-26 and asked the owner about them as QUES-CU and QUES-CV. The owner answered "1 ok2 ok" the same day (session `fc763524`). The reasons are with the two questions in the [design](../design/terminal-dashboard-design.md#open-questions).

### ARD-DQ

The owner wrote: "另外 dashboard 還要做一個terminal 版本的 樣子,或者功能儘量接近網頁版" (session `fc763524`, 2026-12-26), and left the rest to the AI for the night. It fits what the owner said in ARD-DJ: the terminal and tmux are where the owner looks.

Rejected: a program that asks the running web server for its data. It would need the server, and its password where one is set, to show what lies in a file beside it. Rejected: a text browser on the web page, because the page is built by scripts that such browsers do not run.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with ARD-DQ |
| 0.2 | 2026-12-26 | ARD-DR answers QUES-CU and QUES-CV |
| 0.3 | 2026-12-26 | Moved here from the web dashboard's documents (web-dashboard ARD-DV) |
| 0.4 | 2026-12-26 | ARD-DS to ARD-DU |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
