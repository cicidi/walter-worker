---
feature: analytics-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-13
---

# Analytics Dashboard — Decision History, part 03 (live sessions)

This is a part of the [decision history](analytics-dashboard-decision-history.md). It holds the owner's decisions since 2026-12-12 about the site and the board of running sessions. Choices the AI made and the owner has not confirmed are not here; they are open questions in the [entry design](../design/analytics-dashboard-design.md#open-questions).

**Identifiers in this part start at `CA`.** The entry file uses one-letter identifiers, and the parts written for tracker ticket 30 use the block that starts at `BA`. An identifier with one letter, such as ARD-J, refers to the entry file.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-CS | 2026-12-14 | What a sub-agent did counts in the session that started it. |
| ARD-CR | 2026-12-14 | Refreshing the memory snapshot and resetting the circuit breaker get no control on the page. |
| ARD-CQ | 2026-12-14 | Of the rule files only the `CLAUDE.local.md` of the checkout is counted and shown. |
| ARD-CP | 2026-12-14 | The summary is written automatically when a session ends, by DeepSeek's newest Flash model, in the language of the prompts. An accepted method goes to the proposed skills that wait for approval. |
| ARD-CN | 2026-12-14 | The dashboard shows the figures of the status line in real time. Where its cost and the database's differ, the status line's is shown. |
| ARD-CL | 2026-12-14 | The left column is drawn as a tree, as in a file manager: groups are folders, and their pages hang below them. |
| ARD-CK | 2026-12-14 | The tiles on a session's row open the local Markdown files, the rule files included, and not the HTML pages. |
| ARD-CJ | 2026-12-14 | A session's row shows its files as tiles with a color and a sign for each kind: the rule files first, then the spec documents with their lines, and the progress of tasks and tests last. The tmux place is said as "screen 1", "screen 2". |
| ARD-CI | 2026-12-13 | The fixes of the review of 2026-12-13 are applied to the spec in one pass, larger than the limit for a single edit. |
| ARD-CH | 2026-12-13 | Every function of every page has an automated test in a real browser. A change of the code or a decision changes the design, the implementation plan, and the test plan in the same delivery. |
| ARD-CG | 2026-12-13 | The site keeps the colors of Benjamin Blue and takes the layout of CodeBurn: a grouped left column and panels. Running sessions and past sessions are two pages. |
| ARD-CE | 2026-12-13 | Each session shows its feature, with a link to the feature's spec pages, and the progress of that feature's spec, read from the documents as they are now. The SDD skills keep the marks that make progress countable. |
| ARD-CD | 2026-12-13 | Each session shows how full its context is and how long its `CLAUDE.md` and `CLAUDE.local.md` are. |
| ARD-CC | 2026-12-13 | A session is idle (grey), working (blue), waiting (yellow), or ready (green). The board can be read by project or in four columns by state. |
| ~~ARD-CB~~ | ~~2026-12-13~~ | ~~The page shows a question and its answers and offers no way to answer.~~ Superseded by ARD-DB in part 05. |
| ARD-CA | 2026-12-12 | A session open in a tmux window is on the board; one that has exited leaves it; one without activity for 48 hours counts as exited. |
| ARD-CF | 2026-12-12 | The site has a home page with two entries, the specs and the dashboard, and every page leads back up. |
| ARD-CM | 2026-07-27 | The knowledge graph is drawn as a picture that can be turned, with all its points, not as a table or a sample. |

## Evidence Appendix

### ARD-CS

The tool calls and tokens of sub-agents were counted nowhere. The proposal was built first and shown with its effect on the totals, and the owner agreed.

Rejected: leaving them out. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; analytics listener, DSGN-C.

### ARD-CR

The owner did not know what the two were for until it was explained. The page has had neither since it was rebuilt, the snapshot can be refreshed from the command line, and the breaker counts anew after 24 hours (`memory/safety.py`).

Rejected: two buttons on the Memory page. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; the entry design, DSGN-D.

### ARD-CQ

The owner looks after the `CLAUDE.local.md` of a worktree and does not care how long `CLAUDE.md` is.

Rejected: counting `CLAUDE.md` too, and the files of the folders above. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; DSGN-CI.

### ARD-CP

A summary that has to be asked for is missing when it is needed. The owner allows the prompts to be sent to DeepSeek for it and named the model as 4.1 Flash Pro. DeepSeek's list has a V4.1 Flash and a V4 Pro; the Flash model was taken and the owner told so. A skill changes how every later session works, so an accepted method is approved once more.

Rejected: a summary only on request; a skill that is active as soon as the offer is accepted. Evidence: the owner's instructions of 2026-12-14 in session `7e0f5b0a`, and on the language in the session that reviewed the dashboard; DSGN-CY, DSGN-G, DSGN-L.

### ARD-CN

The figures stood in each terminal only. The database follows after each reply, so its figure is the older one.

Rejected: showing them in the history instead of on the Live page; showing the database's cost. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; DSGN-CX.

### ARD-CM

The page first gave the graph as two tables. The owner asked for a picture, then for one that turns, and then why it held less than before. It was reported as done, but the picture was flat and could not be turned; the review of 2026-12-14 found that, and wrote the decision down here.

Rejected: the 2.5 MB page that Graphify makes, and a picture of 400 of the points. Evidence: the owner's three instructions of 2026-07-27 in session `7711aae7`; DSGN-CV.

### ARD-CL

The name of a group was smaller and paler than its pages, and both began at the same place, so the owner could not see the levels. The owner asked for size, ground, and indent that show a tree. This adds to ARD-CG.

Rejected: folding groups; eleven pages fit into the window, and folding would hide some. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; DSGN-CN.

### ARD-CK

Most changes are made in Markdown, and the HTML is built later or not at all, so a link to the HTML shows an old text or nothing. This changes ARD-CE only for the files; the feature's name still links to the spec pages.

Rejected: a `file://` link, which a browser does not open from a page that came over `http://`. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; DSGN-CR.

### ARD-CJ

The files stood in lines of text of one color, and the owner could not tell them apart. The owner asked for something like a game, where every item and skill looks different, and gave the order of the parts.

Rejected: tmux's own `0.0` and `0.1`, and "pane 0" and "pane 1", which the owner found hard to understand. Evidence: the owner's two instructions of 2026-12-14 in session `7e0f5b0a`; DSGN-CE, DSGN-CQ.

### ARD-CI

The owner asked for the review of this spec and for its commit in one instruction. The review found 21 points in ten files.

Rejected: edits of ten lines each, which would leave the files contradicting each other in between. Evidence: the owner's instruction of 2026-12-13 in session `7e0f5b0a`; `raw/review/2026-12-13-spec-review-live-sessions-gaps.md`.

### ARD-CH

The owner saw a figure that could not be right, "165 mo", which was the count 16 standing without a gap beside "5 mo ago". No test could have found it, because none opened a page. The owner asked that every function be tested, so that a change never again breaks the data a page shows, and that the test plan be part of what is delivered.

Rejected: tests that search the source text of the page, which pass when the page is broken; checks by hand only. Evidence: the owner's instruction of 2026-12-13 in session `7e0f5b0a`; DSGN-CP; TST-CT to TST-DL.

### ARD-CG

The owner liked CodeBurn's screenshots, asked for its black ground, looked at the result the same day, and went back to the colors of the Benjamin theme. The groups of the left column and the split into two pages stayed.

Rejected: CodeBurn's black ground and grey panels, tried on 2026-12-13 and not merged. Evidence: the owner's three instructions of 2026-12-13 in session `7e0f5b0a`; DSGN-CN; https://github.com/getagentseal/codeburn (screenshots read 2026-12-13).

### ARD-CE

The owner wants to see on the monitor what stage each session's feature has reached, while the spec is still being written. Published pages are always older than that work, so progress cannot be read from them.

Rejected: showing only a link to the published pages. Evidence: the owner's instruction of 2026-12-13 in session `7e0f5b0a`; DSGN-CH to DSGN-CL.

### ARD-CD

A long rule file and a full context both make a session slower and less exact, and neither can be seen without opening the session.

**后来的修改。** ARD-CQ leaves `CLAUDE.md` out; only `CLAUDE.local.md` is counted.

Rejected: nothing was weighed against it. Evidence: the owner's two instructions of 2026-12-13 in session `7e0f5b0a`; DSGN-CG and DSGN-CI.

### ARD-CC

The owner first asked for one column per state, then for labels on the sessions of each project, because columns alone pull the sessions of one project apart, and settled on having both views. "In review" got no state of its own: while an agent reviews, the session works, and when the owner has to review, the session is ready.

Rejected: a state for errors, which the owner has never met; the colors of the day before, with working green and idle blue. Evidence: the owner's instruction of 2026-12-13 in session `7e0f5b0a`; DSGN-CC to DSGN-CE.

### ARD-CB

A version with buttons was merged on 2026-12-13 in PR #80. A click pressed the key of the answer in the session's tmux pane, and only a browser on the same machine could do it. The owner then decided that showing the question and its answers is enough. Without the buttons no request of the dashboard can act on a session, which matters because the dashboard can be reached from other machines with a password over plain HTTP.

Rejected: the buttons of PR #80, removed in PR #81; fixed Yes and No buttons for questions asked in plain text. Evidence: the owner's instruction of 2026-12-13 in session `7e0f5b0a`; DSGN-CF.

### ARD-CA

A session can be forgotten in an open window. The owner set the limit after which it no longer counts.

Rejected: leaving a session on the board for as long as its process lives. Evidence: the owner's instruction of 2026-12-12 in session `7e0f5b0a`; DSGN-CB.

### ARD-CF

The owner does not remember the paths of the pages and wants to move between them by links.

Rejected: nothing was weighed against it. Evidence: the owner's instruction of 2026-12-12 in session `7e0f5b0a`; DSGN-CA.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-13 | Created with ARD-CA to ARD-CG |
| 0.2 | 2026-12-13 | Added ARD-CH and ARD-CI |
| 0.3 | 2026-12-14 | Added ARD-CJ |
| 0.4 | 2026-12-14 | Added ARD-CK |
| 0.5 | 2026-12-14 | Added ARD-CL |
| 0.6 | 2026-12-14 | Added ARD-CM, decided 2026-07-27 |
| 0.7 | 2026-12-14 | Added ARD-CN, ARD-CP, ARD-CQ, ARD-CR, and ARD-CS |
| 0.8 | 2026-12-16 | ARD-CB is superseded by ARD-DB |
