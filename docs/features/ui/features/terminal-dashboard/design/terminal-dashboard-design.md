---
feature: terminal-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Terminal Dashboard — Design

This is a sub-feature of [ui](../../../design/ui-design.md). It was a part of the design of [web-dashboard](../../web-dashboard/design/web-dashboard-design.md) until 2026-12-26 (web-dashboard ARD-DV). It says how the dashboard is shown in a terminal. The requirements are in the [PRD part](../prd/terminal-dashboard-prd.md), and the decisions in the [decision history part](../decision-history/terminal-dashboard-decision-history.md). What a page shows is in the designs of the web pages and is not repeated here.

**Identifiers go on from those of the web dashboard, which ended at** DSGN-DY.

## Problem Statement

The owner works in tmux. The dashboard is a web page, so looking at it means leaving the terminal and keeping a server running.

## Solution

A program in the terminal that shows the pages of the web dashboard. It calls the same functions, so it needs no server and its figures cannot differ.

## User Stories

The stories are in the [PRD](../prd/terminal-dashboard-prd.md#user-stories).

## Implementation Decisions

ARD-DQ to ARD-DU in the [decision history](../decision-history/terminal-dashboard-decision-history.md).

## Design

### DSGN-EA — One program, no server

```
ww dashboard [PAGE] [--search WORDS] [--project NAME]
```

The program calls the functions behind the web page's routes itself, in its own process. It sends no request and opens no port, so it needs no password: who can run it can read the database already. A figure is worked out in one place for both versions, so the two cannot differ. Figures are also written the same way: `fmt.py` rounds halves up, as JavaScript does and Python does not. This implements PRD-EB and PRD-EC.

`PAGE` is the page to start on. With a name that is not a page, the command ends with exit code 2 and lists the names. When the input or the output is not a terminal, the command says so and ends with exit code 1. The web dashboard is still started with `ww analytics dashboard`.

| Layer | File in `src/ww/tui/` | Its work |
|---|---|---|
| Source | `source.py` | Calls the route functions with the filters, and cleans every text it hands on (DSGN-ED) |
| Pages | `pages.py` | One function for each page, which turns the data into blocks: a head, a table, a chart, a switch. It touches no widget |
| Blocks | `blocks.py`, `fmt.py` | The kinds of blocks, the charts drawn with characters, and the way figures are written |
| View | `view.py` | Turns blocks into widgets: the table that sorts and opens its rows, the parts that fold, the switches |
| Live board | `board.py` | The cards of the running sessions |
| Shell | `app.py`, `app.tcss` | The list of pages, the filters, the keys, the opened rows, and the colors |

Data is read outside the thread that draws, so the screen still responds while a page loads. A page that fails says why and offers to try again.

### DSGN-EB — The screen and the keys

The pages stand on the left in the groups of the web page, with one more group, Documents, for the specs. The filters stand above the page, on the same pages as on the web, with "Only mine" as a checkbox (web-dashboard DSGN-CS). Where not all of them apply, a line says so. Below 110 columns the left column is hidden until `n` opens it. This implements PRD-EC, PRD-ED, and PRD-EG.

| Key | What it does |
|---|---|
| `n`, `[`, `]` | Opens the list of pages; the page before; the next page |
| `f` | Goes to the filters |
| `/` | Goes to the search of the Session history |
| Enter | Opens the row, the button, or the card under the cursor |
| Escape, `←` | Goes back one step from an opened row |
| `←` | From a page to the list of pages. In a tree it first closes the branch or goes up; in a wide table it first moves back to the left edge; in a text it moves the cursor, and at the start of the text it leads to the list |
| `→` | From the list of pages into the page it points at; opens a branch of a tree; takes the rest of a typed text |
| `↑` `↓` `←` `→` on a card | To the nearest card on that side. From the leftmost card `←` leads to the list of pages, and `→` from there back to the card chosen last. `↑` from the top row leads to the views, `↓` back to the cards. `j` and `k` do the same as `↓` and `↑`. The chosen card has a thick border in the color of the key under the cursor |
| Tab | Takes the rest of a typed text; without one it goes to the next control |
| `s`, `S` | Sorts the table by the next column; reverses the order |
| `y` | Copies the resume command of the row |
| `r`, `?`, `q` | Loads the page again; lists the keys; quits |

Words typed right after `/`, while the Session history still loads, go into a line of their own and from there into the search bar. Without that line they would run as keys, and `q` quits.

An opened row covers the page, and what opens from it stands on top. The line above names the way back. In a table, unknown values come last in both sort orders. When the screen is too narrow, a table of sessions leaves out columns in a fixed order: failures, model, agent, prompts, and so on. Any other table can be moved sideways.

A copy goes three ways, because no single one works everywhere: to the terminal itself, to tmux's buffer when the program runs in tmux, and to the clipboard program of the desktop when there is one. The message says "Copied" when tmux or a clipboard program took the text. Otherwise it says that only the terminal was asked, which gives no answer. The command is copied, never run, and it is not copied while its session runs. The Session history follows the states of the running sessions every three seconds. When they cannot be read, the last states stay, and no command is copied. This implements PRD-EE.

The Overview loads again once a minute, as on the web, but only when a figure has changed, and not while a row, a button, or a filter is in use.

#### The rest of a typed text

`dashboard/completion.py` looks for a whole text that begins with what is typed, without regard to capitals. When there is none, it completes the last word, even in the middle of a sentence. The web page uses the same module ([DSGN-DG](../../web-dashboard/design/web-dashboard-design-live-answers.md#dsgn-dg)). `hints.py` hands the result to Textual, which shows the rest dim behind the cursor.

| Line | Where the rest comes from, in this order |
|---|---|
| Of a session on the Live page | What Claude Code itself suggests there; after `/` at the start, the commands and skills on this machine; the user's earlier prompts in the same project; those in other projects; then the last word, from the same places except the commands |
| Of the search | Earlier searches since the program started; for a word in Latin letters, the words the user's prompts use most; short prompts |

Chinese has no spaces, so a Chinese word ends where the next character is no longer the same in more than half of the earlier prompts, and after six characters at most. The commands are the user's own and those of the plugins that are switched on. When several plugins share one folder of skills, each has only the ones its marketplace lists for it. The ones built into Claude Code and those in a project's own `.claude` folder are not among them. In the line of a Codex session nothing is offered for a text that begins with `/` or `!`, because Codex would run it as a command of its own or of the shell.

An empty line of a session shows Claude Code's whole suggestion, and `→` or Tab takes that too, as in Claude Code. Any other empty line says how the dim rest is taken, and a text that was kept from before is named there first. When an answer could not be sent, the line gets the keyboard back, so that the text can be corrected. The prompts used are the 3,000 newest ones that have one line and 4 to 200 characters. They are read once, when the program starts. Nothing is stored and no model is asked. Enter sends only what stands in the line, not the dim rest. This implements PRD-EI.

#### The specs

The Spec page is a tree of the projects that have a `docs/features` folder. A project opens to its features, and a feature to its kinds of documents in the order in which they are written: PRD, design, implementation plan, test plan, decision history. Sub-features stand beside them, without the folder `features` in between. A kind with one document opens it at once. The documents of a running session are shown in the same way.

A block marked `mermaid` is drawn with characters by the package [termaid](https://github.com/fasouto/termaid). It draws flowcharts, sequence, state, class and other diagrams, needs no browser and no network, and is written entirely in Python. A drawing wider than 110 cells is drawn again with less space, and what is still wider than the screen is moved sideways. What it cannot draw is shown as its source, with a line that says so. This implements PRD-EJ.

### DSGN-EC — The Live page

Every three seconds the states come from the function the web page asks; the clocks move every second. The cards stand by project and checkout, or by state in four columns. A card shows what the web's card shows, in the same order ([ui DSGN-G](../../../design/ui-design.md#dsgn-g--the-order-on-a-card)): the terminal's tab, the project or its worktree, the session's name and agent in text alongside any team role, the last prompt and reply, what runs now, and the status line. Enter opens the card to show the spec's progress and the whole status line. `d` opens the documents of its feature and checkout, and `o` its prompts and timeline.

What was said last stands in two boxes, as on the web ([web-dashboard DSGN-DC](../../web-dashboard/design/web-dashboard-design-live-cards.md)), with the same colors, sides and italics. A terminal has no shadow, so the background, the bar and the line do that work. The bar is half a cell wide: `▌` at the left of Claude's box, `▐` at the right of the user's. A box is as wide as its longest row and leaves at least a tenth of the card free, never less than two cells. Widths are counted in cells, because a Chinese character takes two. The boxes have no empty rows, so a card is one row higher than without them, the line, apart from words that wrap anew. Where the terminal's font has no Chinese italics, the other signs still tell the two apart. This implements ui PRD-K.

A card whose session waits has the answers as buttons and a line to type in. An answer goes through the function of [live answers](../../web-dashboard/design/web-dashboard-design-live-answers.md), DSGN-DH, with the mark of the question that the card showed, so an answer to a question that has changed is refused. While an answer is typed or sent, or an opened card is in use, the board does not move the cards. What was typed and which cards are open is kept when the board is laid out anew, loaded again, or left for another page.

A permission prompt shows its whole command, as the web's card does. A prompt whose command cannot be read with certainty has no answers here, and the card says to answer it in its terminal (DSGN-N of walter-worker-swarm). A permission prompt that follows another question takes no answer for 1.5 seconds, so a key meant for the previous question does not allow a command. The card of a session that runs in the project's folder of checkouts stands first in its project.

The models that a session asked with `ww ask` have their lines between what runs now and the status line ([walter-worker-swarm DSGN-AG](../../../../walter-worker-swarm/design/walter-worker-swarm-design-call-record.md#dsgn-ag--the-lines-on-the-card)). They are a part of the card of their own, so the time of a running one moves each second and the rest of the card is not drawn again. In a narrow card the state is never cut: first the model gives way, then the role, then the tool.

A session of Codex is answered in the same way ([DSGN-EG](../../web-dashboard/design/web-dashboard-design-live-answers.md#dsgn-eg)); the empty line names the agent. A permission of OpenCode has the answers "Allow once" and "Reject" and no line to type on ([DSGN-EK](../../web-dashboard/design/web-dashboard-design-live-opencode.md#dsgn-ek)).

A pasted text of several lines becomes one line, joined with spaces. A suggestion that Claude Code makes while someone types changes only the hint in the line.

A question can change while someone types. The text then does not go into the line of the new question, where Enter would send it. A window says that the session has moved on, shows the text, and takes the keys, so that the letters typed next do not run as commands. In the next line of that session the up arrow takes the text back. The title of the terminal window says how many sessions wait. This implements PRD-EF.

### DSGN-ED — Text from a session cannot steer the terminal

A terminal obeys certain characters inside the text it shows: they can move the cursor, change the clipboard, or change the window's title. Recorded prompts and replies hold whatever was typed or printed. So control characters other than the new line are turned into spaces, twice: in `source.py`, when a page gets its data, and in `blocks.py`, when a text becomes something to draw. The second also covers error messages, file names, and characters that JSON had spelled in letters. Square brackets, which Textual can read as markup, are always shown as written. This implements PRD-EH.

### What is different from the web page

| On the web | In the terminal |
|---|---|
| The knowledge graph is a picture that can be moved | The 200 points with the most links stand in a table, and a point opens to its links and sessions |
| A spec opens as its HTML page | The Markdown document opens |
| Column widths can be dragged | Widths follow the screen |
| The prompts, tool calls, and cost of a running session move in the Session history, and its tmux place stands there | Its state moves; the other figures are those of the moment the page was loaded. The place stands on the Live page |
| A card glides to its new place (DSGN-DA) | It moves there row by row and column by column (ui DSGN-F) |
| The upstream and downstream graphs are drawn as boxes with arrows | They are drawn as lines of names with arrows |

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Is there a terminal version, and how close is it to the web? | 人决定 | ARD-DQ |
| Which library draws it? | AI 查完人决定 | QUES-CU |
| Which package draws the diagrams? | AI 查 | ARD-DU |
| What is the command called? | AI 查完人决定 | QUES-CV |
| Does it need the server? | AI 查 | DSGN-EA |

## Testing Decisions

The program runs without a terminal in Textual's test mode and is driven with keys over known data. What a real terminal adds is tried by hand in tmux (TST-GN).

## Out of Scope

As in the [PRD](../prd/terminal-dashboard-prd.md#out-of-scope).

## Further Notes

The figures and their rules are in the design of the [web dashboard](../../web-dashboard/design/web-dashboard-design.md).

## Alternatives Considered

A program that asks the running web server and a text browser on the web page were both rejected; the reasons are at ARD-DQ.

## Drawbacks

- The words and the order of a page now stand in two places, the web's scripts and `pages.py`. A test compares the list of pages (TST-GC). What stands inside a page is not compared, so a change to a web page has to be made in both.
- Textual is one more package to install, about 0.7 MB as a download ([PyPI](https://pypi.org/project/textual/8.2.8/#files)). It is loaded only by this command, so the other commands start as fast as before.
- termaid is one more package, about 0.3 MB ([PyPI](https://pypi.org/project/termaid/0.16.0/#files)). It calls itself alpha, so its version is held to 0.16. On 2026-12-26 it drew all 266 diagrams in the specs of the-super-lab, none in more than 0.03 s; half of them were wider than 109 cells.
- A terminal that ignores the copy sequence, without tmux and without a clipboard program, gets no copy. The opened session shows the command in full, so that it can be selected by hand.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Recorded text steers the terminal | It is cleaned twice (DSGN-ED) |
| An answer reaches the wrong question | It carries the mark of the question it was typed for (DSGN-EC) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-CU | Is Textual the right library for the dashboard in the terminal (DSGN-EA)? It is one more package that every install gets. | Answered by the owner on 2026-12-26: yes (ARD-DR). It has the tables, the input lines, the styles, and a test mode, and it is built on Rich, which the program uses already. | cicidi | no |
| QUES-CV | Is `ww dashboard` the right name for it, beside `ww analytics dashboard`, which starts the web server? | Answered by the owner on 2026-12-26: yes (ARD-DR). It follows `ww search`. | cicidi | no |

## Reversibility

Removing the folder `src/ww/tui`, `cli_tui.py`, its tests, and the package from `pyproject.toml` removes it. It stores nothing.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with DSGN-EA to DSGN-ED, from tracker ticket 131 |
| 0.2 | 2026-12-26 | After an independent review of the code: text and keys when a question changes, what the copy message says, the second cleaning |
| 0.3 | 2026-12-26 | After a second review of the code: rounding, the line that takes early words, states that cannot be read, pasted lines |
| 0.4 | 2026-12-26 | Moved here from the web dashboard's documents (web-dashboard ARD-DV); QUES-CU and QUES-CV came along |
| 0.5 | 2026-12-26 | DSGN-EB: the rest of a typed text, the tree of specs with drawn diagrams, and the arrow keys (ARD-DS to ARD-DU) |
| 0.6 | 2026-12-26 | DSGN-EC: permission prompts and the tech lead, as on the web page since walter-worker-swarm IMPL-S |
| 0.7 | 2026-12-26 | DSGN-EC: no tech lead any more (walter-worker-swarm ARD-AF) |
| 0.8 | 2026-12-26 | DSGN-EB: the filter "Only mine" |
| 0.9 | 2026-12-26 | DSGN-EB: Tab, and `←` at the start of a text (ui IMPL-E) |
| 0.10 | 2026-12-26 | DSGN-EB: words, Chinese words and commands are completed (ui IMPL-E) |
| 0.11 | 2026-12-26 | DSGN-EB, DSGN-EC: the arrow keys choose a card; the order on a card (ui IMPL-F) |
| 0.11.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.11.2 | 2026-12-27 | A card that changes its place moves there (ui DSGN-F); the decisions named are ARD-DQ to ARD-DU |
| 0.12.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.13.0 | 2026-12-27 | DSGN-EB: only the skills a plugin's marketplace lists |
| 0.14.0 | 2026-12-28 | DSGN-EC: the two boxes of what was said last (ui ARD-E) |
| 0.14.1 | 2026-12-28 | DSGN-EB: the rules stand in a module that the web page uses too (cicidi/walter-worker#271) |
| 0.14.2 | 2026-12-28 | DSGN-EB and DSGN-EC: the line of a Codex session (cicidi/walter-worker#275) |
| 0.15.0 | 2026-12-28 | DSGN-EC: the models that a session asked (cicidi/walter-worker#277) |
| 0.15.1 | 2026-12-28 | DSGN-EC: the answers of an OpenCode session (cicidi/walter-worker#273) |
