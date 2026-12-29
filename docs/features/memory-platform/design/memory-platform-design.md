---
feature: memory-platform
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Memory Platform — Design

Requirements are in the [PRD](../prd/memory-platform-prd.md). Decisions are in the [decision history](../decision-history/memory-platform-decision-history.md). Behavior below was read from the code at commit `a0f4ce0`, and capture's trigger from `634adf1`, after walter-worker PR #22. Each `file:line` citation names its commit. Where it does not meet a requirement, the gap is an Open Question (ARD-D). This design is the authority for the memory code's current behavior (ARD-G).

This feature implements PRD-E of the [parent walter-worker PRD](../../walter-worker/prd/walter-worker-prd.md), the rule that lessons are kept across sessions and curated. It also follows the parent's PRD-G, which says no component blocks a session through its own failure, and PRD-H, which says session content leaves the machine only where a design documents it. The rules shared by every area are in the [parent design](../../walter-worker/design/walter-worker-design.md). Terms such as turn, Stop hook, mem0, Qdrant, and Graphify are defined in its [glossary](../../walter-worker/design/walter-worker-design.md#glossary).

## Problem Statement

Each Claude Code session starts from nothing. Corrections, conventions, and hard-won fixes from earlier sessions are lost unless someone writes them down, and a pile of notes nobody prunes becomes noise.

## Solution

The memory lives in two stores with different strengths. The vector store, mem0 over a local Qdrant database with local embeddings, holds short lessons and finds them by meaning. The knowledge graph, one JSON file, holds typed nodes (code, documents, sessions, decision points, concepts) and typed edges, which can answer "what is connected to this file". Capture writes to both stores. It runs once per session, after the session ends, from a SessionEnd hook that detaches it (ARD-H). The graph side goes through a pending dump that a separate merge step folds in, so a slow or failed merge never delays capture. A curator ages the vector store weekly. Graph edges added by capture fade with time, but edges imported from Graphify never fade (DSGN-C).

## User Stories

The user stories are in the [PRD](../prd/memory-platform-prd.md#user-stories).

## Implementation Decisions

Language-model calls go to Claude Haiku, and to a cloud model only when the user named one (ARD-J); embeddings are computed locally, so stored vectors never leave the machine (ARD-B). Graph writes are atomic (temporary file, then rename) (ARD-C). Capture and merge are two commands. One detached shell runs capture and then merge, so the merge folds in the dump that capture just wrote (DSGN-B, ARD-H).

## Design

<a id="dsgn-a-capture-after-every-turn"></a>

### DSGN-A — Capture once per session

The installer registers `on-session-end.sh` as a SessionEnd hook, and removes each Stop hook made only of the old capture and close steps; a mixed hook is kept (`setup/install.sh:687-700` at `634adf1`, setup-deploy QUES-K). The hook saves its payload to a temporary file, starts a detached run that imports the chat (analytics listener, DSGN-C) and then runs capture and close, and exits 0 at once (`on-session-end.sh:13-21` at `634adf1`). It uses `setsid`, or `nohup` where `setsid` is missing, so the run is meant to outlive the hook and `claude` (`on-session-end.sh:9-12`); no test checks this, and on the `nohup` path it is UNKNOWN. Capture therefore runs once per SessionEnd event, and Claude Code's time limit for hooks does not reach it (ARD-H); its own limit of ten minutes is described below. Its exit status and output go nowhere.

OpenCode has no SessionEnd event. The OpenCode plugin (`.opencode/coworker-analytics/`, which the installer registers) does the same work from its `dispose` hook. In OpenCode 1.19.5 that hook fires once when OpenCode quits: at the end of `opencode run`, on `/exit`, on ctrl+c, and when the terminal closes. On quit the plugin summarises each session that finished a turn (`session.idle`) in that process. It skips subagent sessions and deleted ones. For each session it writes a payload with `session_id`, `transcript_path` and `cwd`, then starts a detached shell. That shell writes the transcript with `opencode export <session id>`, then runs capture and close as above (`session-end.ts`). An exported transcript is one JSON document, and no line in it carries a working folder, so capture takes the project from the payload's `cwd` instead (`tests/hooks/opencode-session-end.bats`).

With the setting `memory.capture: false`, capture says so and does nothing, and a capture that is waiting in the queue of DSGN-J is dropped at its next turn.

Capture reads the hook payload from standard input. It needs a session id and a transcript path. Empty or malformed input, or a missing field, is an error with exit status 1. Capture then sets up the vector store. Before that, it returns quietly with status 0 when no model may be asked, that is, when there is no `claude` command and no cloud model is allowed with its key set. If mem0 is not installed, capture exits with status 1 and writes no audit line, because a machine without the `memory` extra is not broken (QUES-E). Every other failure to open the store exits with status 1 and leaves an audit line. One of them is a local Qdrant store that another process holds open. This happens when two sessions end at once, or when a curator run opens the store at the same time (QUES-K).

Capture takes a session that a script ran, or that ran in a temporary folder, like any other (PRD-Z, the owner, 2026-12-26). The summary on the session's page does the same.

**walter-worker's own calls stay out**, or each capture would be a session for the next one to capture. The model client starts `claude -p` with `--safe-mode`, so that no hook runs, and with `--no-session-persistence`, so that no transcript is kept. Either option is enough: without a transcript, capture stops with an error and the summary has nothing to do, and both do so before any model is asked. On 2026-12-26 none of the 729 sessions in the owner's database was such a call. The agents that `ww memory validate` and the auto-worker start are not kept out: they do work in a project, and a person starts them.

**The model for search.** Notes are found by meaning: `BAAI/bge-small-en-v1.5` turns a text into 384 numbers, on this machine. A chat model such as Claude Haiku or DeepSeek writes text and gives no such numbers here, so it cannot take this place.

The model is 66 MB in size and is stored in `~/.ww/models/` (`src/ww/memory/search_model.py`). A machine can hold it twice, 129 MB, because different versions of fastembed name its folder differently. Nothing but `ww memory fetch-model` downloads it. Certificates are checked against those the system trusts (`truststore`), so that a company's proxy with a certificate of its own does not stop the download. Every session start runs that command in a process of its own, which the hook does not wait for and which keeps running when the session is closed (PRD-AD):

- A lock lets one process download; a second one ends at once.
- When the whole model has been loaded, a small file beside it records the version of fastembed and the size of each model file. The model counts as there only while these still match, so a download that was interrupted, or a file that was lost, is fetched again at the next session start. What an interrupted download left behind is removed first, because fastembed takes it for the whole model.
- On a machine without the `memory` extra nothing is downloaded.

While the model is missing, whatever needs it is told so before mem0 is loaded. Capture puts its job in the queue of DSGN-J, where it stays, without a counted attempt, until the model is there. The curator does not run and stays due, so a later Stop does its work. A search by hand says how to fetch the model.

Capture reads the last 50,000 characters of the transcript. It makes one language-model call that asks for lessons, candidate skills, and graph facts as JSON. Each lesson is stored in the vector store, tagged with the project, which is the name of the repository and is the same for each of its checkouts. Each candidate skill reported with at least ten tool calls is staged for approval, subject to DSGN-F; `WW_SKILL_THRESHOLD` changes the number. The graph facts are written atomically to `~/.ww/memory/pending/<session id>.json`. One line goes to `~/.ww/memory/audit.log`. A failed lesson write, skill staging, or dump write is reported on standard error, which the detached run discards, and capture continues.

Before a lesson is stored, capture searches the store for it (PRD-AF). A stored lesson with a score of 0.97 or more counts as the same lesson: only the session's id is added to its `seen_sessions`. Copies score 0.97 or more, two lessons on one topic about 0.90 (`DUPLICATE_SCORE` in `src/ww/memory/capture.py`). If the search fails, the lesson is stored.

Capture runs once per SessionEnd event (ARD-H). Whether a resumed session fires SessionEnd again, and so sends its transcript again, is UNKNOWN. Each run stores its lessons and stages its skill candidates once. Every staging counts against the limit of three per day (DSGN-F). `close` then merges the session's pending dump once (DSGN-B). This answers QUES-I.

**What a failed run leaves.** The hook exits 0 whatever capture returns, so the parent design's first shared rule, that a hook ignores its own failures, holds. A failed run therefore shows only in the audit log. It leaves one line there, marked `error`, with the kind of failure. The line never holds the text of the error, because that text can quote the session.

| Failure | Reason in the audit log | What follows |
|---|---|---|
| The store does not open for another reason | `the store does not open (<type of the error>)` | exit status 1 |
| The transcript cannot be read | `the transcript cannot be read (<type>)` | exit status 1 |
| Claude Haiku was asked and did not answer, and no cloud model may stand in | `no model answered (<type>)` | exit status 0, and the job waits in the queue of DSGN-J |
| The reply is not valid JSON, including when DeepSeek returns only its reasoning text, which the client passes on with the prefix `[reasoning]` | `the answer is no JSON` | exit status 1 |
| The run takes longer than ten minutes | `the run took longer than its limit` | exit status 1 |
| Anything else | the type of the error | exit status 1 |

**A store in use.** The embedded store takes one process at a time. Every opening waits up to five seconds for the other process (`BUSY_WAIT_SECONDS` in `src/ww/memory/mem0_client.py`). If the store is still in use, a search says so and ends with exit status 1, unless Claude's own notes had a match (DSGN-C). A capture is not lost: it waits in the queue of DSGN-J, no attempt is counted and no line is written, because nothing was tried. Capture looks at the store before it asks the model, so a busy store costs no model call. `memory train` and capture have the store open only during each of their reads and writes, not while the model answers; training holds it for seconds instead of more than an hour.

When a cloud model is allowed and no model answers, capture leaves the same line and does not queue the job.

A reply that breaks off in the middle is not a failure when it holds a whole lesson: the whole lessons are kept and the rest is lost (PRD-AG).

**The limit.** One run may take ten minutes in all, from opening the store to the last write (`RUN_LIMIT_SECONDS` in `src/ww/memory/capture.py`). When `llm.timeout` is raised (DSGN-J), the limit grows by three times the seconds over 120, so that all three tries fit into it. A `claude` process that is still answering at that point is stopped. What was stored before that point stays. A capture from the queue has the same limit, and a run that hits it counts as one failed attempt (QUES-L).

The owner reported on 2026-11-24 that about 40% of the runs logged an error. Those lines name no cause, so the cause stays UNKNOWN. In December 2026, up to the 26th, 2 of 246 runs in the owner's log failed, both because the reply broke off (QUES-O).

The model client gives each request the seconds of `llm.timeout`, 120 by default (DSGN-J). It tries each provider up to three times and waits 1 and then 2 seconds between tries. If every try times out, one provider takes 363 seconds by default. When a cloud model is allowed and also times out, the call takes 726 seconds, which is over the limit. The OpenAI library that sends the requests to a cloud model adds its own retries to each try (two by default in the installed version 2.48.0), so the real worst case is longer. Each stored lesson adds a mem0 write with up to three tries; that write asks no model. Nothing outside capture limits its run time, so a slow provider now delays only the summary (QUES-L).

These rules implement PRD-A.

A Qdrant server has no lock of this kind. `memory.qdrant_url` names such a server (install-and-uninstall DSGN-I). It is a second store: `scripts/migrate_mem0_to_qdrant_server.py` copies the notes to it.

This clause covers PRD-Z, PRD-AD, PRD-AF, PRD-AG.

### DSGN-B — Merging into the graph

`ww memory close [SESSION_ID]` runs right after capture, in the same detached shell (DSGN-A). It runs with no id, so it merges every pending dump. That includes the dump capture just wrote, because the shell starts `close` after capture has returned (`on-session-end.sh:15` at `634adf1`). An unknown session id is an error with exit status 1.

For each dump, the merge takes these steps in order, holding a lock from reading the graph to saving it:

- It puts each new node under the real session: `<session id>::<name>`, and a node of the type session under the session's id itself. The model does not know the session's id. Until 2026-12-14 the prompt showed it an invented one, and the merge took the ids as the model wrote them: 2,486 nodes lay under 32 invented ids, and none led back to its session.
- It marks the new nodes and edges as captured now, and keeps the session in the node's `metadata.sessions`.
- It folds each new node into an existing node when both have the same type, the same related file (when both have one), and labels more than 70% alike. Folding means the new node is dropped, and the existing node's session count goes up by one and the new session is added to its list of sessions. Nodes of the type session are never folded.
- It gives each new edge a starting weight from its confidence: 0.9 for extracted, 0.7 for inferred, 0.5 for ambiguous, and 0.2 for weak.
- It redirects the edges of a folded node to the node that stays, and drops each edge that has an end that does not exist or whose two ends are the same.
- An edge that is there already, with the same ends and relation, is refreshed: its traversal time is set to now, and the higher weight is kept.
- It appends the rest, saves the graph atomically, and deletes the dump.

A dump that is not valid JSON, or holds a node type, relation, or confidence value outside the allowed lists, is moved to `pending/rejected/`, and the merge goes on with the next one. A dump set aside is counted in the output of `close`; for a session named by its id, it is an error with exit status 1. A damaged `graph.json` stops `close` and `sync` with exit status 1 and a line that names the file and the fault. The file is not changed and the dumps stay in `pending/`, so they are merged once the graph is readable again (QUES-C). These rules implement PRD-B.

No fact of a session is linked to the code: the model is asked to name a file in `related_file`, and nothing connects that name to the node Graphify made for the file. On 2026-12-14, 0 of 1,345 captured edges reached a Graphify node. This is intended (ARD-I).

This clause covers PRD-V.

### DSGN-C — Edge decay and queries

An edge's effective weight is its starting weight for the first 20 days after its traversal time, and then it shrinks by 1% per day. Weights of 0.5 and above are normal, 0.3 to 0.5 are stale, and below 0.3 are suppressed. The weight is computed when read and never stored. A merge sets an edge's traversal time to the moment of the merge, and queries never update it. So for an edge added by capture, decay counts from when the edge was merged. Edges imported from Graphify have no traversal time, so they never decay.

`memory query QUESTION [--top-k 50] [--budget 2000] [--min-score 0.3] [--mode graph|vector|both]` first picks up to five starting nodes among the facts of sessions, and up to five among the code and documents (ARD-I). Until 2026-12-14 both shared one list of five, and the code, which has more nodes, took most of it. Of the answers to the 96 questions asked so far, 65 held a fact then, and 92 do now. It uses Graphify's scorer when Graphify is installed, and otherwise matches label substrings. It then walks outgoing edges up to six steps, skipping suppressed ones. It ranks results by depth first and then by path weight, the product of the effective weights of the edges on the path. It also searches the vector store. Each side is cut to the budget at about three characters per token, and both are printed as tables. `memory search QUERY [--project] [--limit 10]` searches the vector store and Claude Code's own notes (below). When mem0 is unavailable and none of those notes match, it is an error with exit status 1. A project given as the folder of its checkouts, `app-worktrees`, is searched as `app`. When the project has no notes at all, the command says that, and names the projects that have some; "No matching memories found." used to be the answer to that too. Until 2026-12-14 the SessionStart hook gave the name of the folder, and all seven searches of that month under such a name came back empty. Searching updates each hit's use count, but looking does not (PRD-AI): the dashboard and the curator list the notes, and two searches ask not to be counted.

The commands tell a result apart from a failure. When the search of the notes fails, `memory search` ends with exit status 1 and the reason; `memory query` still shows the graph and says that the notes were not searched. When `graph.json` is damaged, `query` searches the notes alone and says so, and `--mode graph` and `stats` end with exit status 1. The memory MCP server answers a failure with `isError`. The dashboard's `/api/graph` and `/api/v2/memory/graph-answer` answer 409 with the same text, and the pages show it. An empty question, or a limit below 1, is a usage error. Notes and labels are printed as they were stored: square brackets are text, and `memory search` does not break a long line. A result that does not fit the budget is left out, and shorter ones after it are still shown. These rules implement PRD-C.

`memory stats` prints the size of the graph and the health of its edges, and `memory metrics` prints the evolution score that the dashboard shows, and nothing else: a figure that nothing measures is not printed (QUES-AC). Both change nothing.

Claude Code keeps notes of its own, one markdown file per note, in `projects/<project>/memory/` of its folder (`~/.claude`, or `CLAUDE_CONFIG_DIR`), or in the folder its setting `autoMemoryDirectory` names ([its documentation](https://code.claude.com/docs/en/memory)). `src/ww/memory/claude_memory.py` reads them at each search and writes nothing. A note is found when it holds at least a quarter of the words of the question; a word that few notes hold counts more, and a word in the text counts 0.7 of one in the name or the description. A word also matches its regular plural and its forms in -ed and -ing, also where these double a letter: `memory` and `memories`, `use` and `used`, `stop` and `stopped`. Rules of spelling decide this, with a short list of exceptions, not a dictionary. So these stay apart: irregular forms (`index` and `indices`, `run` and `ran`), words that double an l, s or z (`control` and `controlled`), and a few others such as `suit` and `suited`. `setting` does not match `set`. A few words that differ only by an e at the end match without being related, such as `human` and `humane`. Chinese is compared in pairs of characters. Each is shown with its project, type, date, description and full path. The date is that of the file's last change, in local time; `--days N` goes back N times 24 hours from now, which is the same in every time zone, and N is at most 36,500. `memory search` shows at most `--limit` notes, the MCP server at most `top_k`, and `memory query` at most five. `MEMORY.md` lists the other files, so only lines in it that are not such a link are searched.

The name of the project comes from the note's folder, whose name is the project's path with a dash for every character that is no letter or digit. Below `~/project/` it is the name of the repository (PRD-X). Elsewhere it is the last part of the path, and a home folder itself, also that of another user, is `home`. A dash in the folder's name does not tell whether the path had a slash there, so `old-site` and `old/site` look the same:

- The folder is still on this machine: its real name is shown. When both are there, both names are shown, `old-site or site`, and `--project` finds the notes by either.
- It is gone, and `--project` named it: that name is shown.
- It is gone otherwise: only what follows the last dash is shown, `site` for `old-site`. When nothing follows, it is `unknown`.

The disk is looked at only for the notes that are shown and for the folders that `--project` can mean, and no folder is listed twice in one search: Claude Code keeps a folder for every place it ever ran in, often many hundreds.

| Where | How Claude's own notes appear |
|---|---|
| `memory search` | Before the stored notes, of any age unless `--days` is given; `--project` limits them to those shown under that name |
| `memory query` | After the tables; not with `--mode graph` |
| `search_memory` of the MCP server | After the stored notes, with `source: claude` and `file` |
| The Memory page of the dashboard | In a list of their own, with the whole text ([web dashboard, DSGN-EM](../../ui/features/web-dashboard/design/web-dashboard-design-usage-pages.md#dsgn-em)) |

When the store does not open, `memory search` shows the matches among Claude's own notes, says that only these were searched, and ends with exit status 0, as `memory query` does. A store that opens and whose search fails is still a failure of `memory search`, and the MCP server answers `isError` in both cases; Claude's own notes are shown all the same. A file that cannot be read is named, and the search goes on without it. When the part with the name and the description is damaged, the note is searched as plain text under the name of its file. Of each file the first 50,000 characters are read. The search goes by words, so a question in one language does not find a note in another (ARD-Z).

A note can be a link to a file elsewhere, for example in a folder the user keeps under version control. The commands and the MCP server follow it: they run with the rights of the user, who can open the file anyway. The dashboard does not (web dashboard, [DSGN-EM](../../ui/features/web-dashboard/design/web-dashboard-design-usage-pages.md#dsgn-em)).

This clause covers PRD-W, PRD-X, PRD-Y, PRD-AI, PRD-AJ.

### DSGN-D — Curator

`on-stop.sh` runs `ww memory curate --if-due` at every stop, discarding its output. The curator is due when the stamp file `~/.ww/memory/.curator_last_run` is missing, unreadable, or at least seven days old. It does not run before the search model is there (DSGN-A). Each step catches its own errors:

| Step | Effect |
|---|---|
| Take back | Stale and archived memories used within the last 30 days become active again |
| Mark stale | Active memories unused for 30 days become stale |
| Archive | Stale memories unused for 90 days become archived; there is no command to undo this, but a search still finds them, and using one takes it back |
| Prune sessions | Raw folders under `~/.ww/analytics/sessions/` are deleted when the session is in the analytics database and neither the folder nor a file in it changed for 30 days |
| Export | Active memories, grouped by project and type, are written to `~/.ww/memory/MEMORY.md` |
| Expire pending | Staged skills older than 30 days are marked expired |
| Score | Each active memory gets a score from its use count and recency; one that did not change is not written again |
| Scan the code | The repository of the last `memory sync --scan` is scanned again (DSGN-I). A failure is logged and does not block the stamp |

Every step looks at all memories; until 2026-12-27 a listing stopped at 1,000, and the owner's store held 2,160 active ones. After a run, the stamp is written only when no step reported an error. A store that cannot be listed is an error, and the export then leaves `MEMORY.md` as it is (QUES-M). A single memory that cannot be written is only logged and waits for the next run.

With `--if-due` and mem0 unavailable, the curator prints a short note and exits 0 without stamping; run by hand, the same case exits 1. Its documentation mentions merging duplicates and a two-hour idle condition; neither is implemented. These rules implement PRD-D.

### DSGN-E — Snapshot and wrong-history in `CLAUDE.local.md`

`ww memory refresh` searches the vector store for the current project's active memories (up to ten) and writes them between `<!-- MEMORY:<project> START -->` and `<!-- MEMORY:<project> END -->` in `~/CLAUDE.local.md` in the home folder, creating the file or the block as needed. It also writes the critical and high-severity wrong-history rules between `<!-- WRONG-HISTORY START -->` and `<!-- WRONG-HISTORY END -->`. It always exits 0. Text outside the markers is unchanged. This implements PRD-E. The rules come from the entries of DSGN-I, the same in every folder. `refresh` rewrites `~/CLAUDE.local.md` in place without first copying it under `~/.ww/backups/`, which the parent design's second shared rule requires; the curator overwrites `MEMORY.md` the same way (QUES-P). Nothing runs `refresh` at session start; the dashboard and the auto-worker can also write these blocks.

**Notes for the active feature.** `ww memory feature-notes FEATURE` searches the feature's projects for stored notes close to the feature's name, description, goal and approach. It keeps only preferences and notes that open by saying what the user said, skips a note that repeats one already picked (most words shared, or most file names, commands and IDs shared, which catches a note stored in two languages), and takes the five best. The search does not count as a use. Without `--write` it only prints. With `--write` it saves the block to `~/.ww/memory/feature-notes/FEATURE.md`, replaced in one step; a search that fails or finds nothing leaves the saved file as it is, so the file is cleared only by deleting it. `ww feature activate` and `ww feature start` run that in a detached process (started with `-P`, so the folder it starts in is not on the import path) and log to `~/.ww/logs/feature-notes.log`. The SessionStart hook gives a session these notes without being asked, with the date the file was saved and the warning that a note can be out of date. The block has its own file because every writer of `CLAUDE.local.md` reads, changes and rewrites the whole file without a lock. The setting `memory.feature_notes` turns both the saving and the reading off; an empty file named `off` in the notes folder does the same when the setting is not given. This implements PRD-AH. Limits: the file is refreshed only on activation or by hand; nothing in the store says whether a note still holds; a note written before 2026-12-05 may name the user for something the assistant chose.

### DSGN-F — Skill staging limit

Staging a skill writes `~/.ww/pending/skills/<name>.json` with status `pending`, replacing an earlier file of the same name. A circuit breaker, a counter in `~/.ww/safety/circuit_state.json`, allows three stagings per fixed 24-hour window. The window is fixed, not sliding: it starts when the counter is created or reset, and the first check more than 24 hours later sets the count back to zero and starts a new window. When the breaker trips, staging fails and the caller logs it. A damaged counter file counts as allowed. Capture runs once per session, so a session stages each candidate once (ARD-H). No command or endpoint resets the counter early: the dashboard's endpoint for it was removed on 2026-12-25 (analytics-dashboard ARD-DL). Promotion happens only through `ww skill approve`. A staged candidate, which the dashboard's Evolution page calls a draft, has a name and a one-sentence description. Two model prompts write them: capture at session end, and the offer in the session summary ([analytics-dashboard DSGN-L](../../ui/features/web-dashboard/design/web-dashboard-design-session-page.md)). Both ask for the description in Simplified Chinese whatever the language of the session, because the owner reads it to approve; the capture prompt also asks for a short English name (ARD-T). The training run stages a fixed Chinese sentence. The model is asked, and the answer is not checked. This implements PRD-F.

This clause covers PRD-AC.

### DSGN-G — Knowledge commands

`ww knowledge summarize SESSION_ID` summarizes one recorded session with a language-model call and stores notes, and knowledge cards when the model returns them. `ww knowledge analyze` does it for every session in a time window. This implements PRD-G. DSGN-K to DSGN-O, in the part [the knowledge commands](memory-platform-design-session-knowledge.md), say what they read, send and store, and how they fail.

### DSGN-H — Privacy and keys

Every request below that names the model client goes through `LLMClient` in `src/ww/memory/llm.py`. The client asks Claude Haiku at Anthropic, through the `claude` command on the user's own login. Only when Haiku does not answer, or there is no `claude` command, does it ask the one cloud model that `llm.fallback` names, DeepSeek or Gemini, and only when that model's key is set. The default is `off`, and `llm.provider: off` stops it too (ARD-J, DSGN-J). `llm.model` can name another Claude model, and `llm.base_url` another address for the cloud model. Known forms of secrets are taken out first (DSGN-J).

| Content | Sent to |
|---|---|
| The last 50,000 characters of the transcript, sent at each SessionEnd event (capture, ARD-H), and again when a waiting job is retried | The model client |
| The last 50,000 characters of the messages of each past session (`memory train`); up to the first 30,000 of them once more when the answer is not JSON | The model client |
| Session excerpts of up to 12,000 characters (`knowledge`, DSGN-O) | The model client |
| The title, type, and summary of up to five existing knowledge cards and of the new card, for the duplicate check in `knowledge` (DSGN-O) | The model client |
| The user's prompts and the first sentence of each reply, for the summary on the session's page ([analytics-dashboard DSGN-G](../../ui/features/web-dashboard/design/web-dashboard-design-session-page.md)) | The model client |
| A digest of the conversation and the names of the changed files, for the handoff ([install-and-uninstall DSGN-D](../../install-and-uninstall/design/install-and-uninstall-design.md)) | The model client; the finished handoff goes to the tracker |
| Each lesson's text, when it is stored | No model: every caller stores the finished text without mem0's own extraction (`infer=False`) |
| Up to five stored notes picked for the session's feature, at each SessionStart event (DSGN-E) | Anthropic, as part of the session's context |
| The task text given to `memory validate`, sent twice through the Claude Code command line (`claude -p`); the second run is told to search stored memories, so what it finds goes too | Anthropic, without the redaction (QUES-S) |
| The task of an [auto-worker](../../autoworker/design/autoworker-design.md) round, through `claude -p`, and what that agent reads | Anthropic, without the redaction (QUES-S) |

Embeddings, the graph, dumps, staged skills, the audit log, `MEMORY.md`, and `CLAUDE.local.md` stay local, and so does the vector store unless `memory.qdrant_url` names a server on another machine. mem0 telemetry is off unless `memory.telemetry` turns it on. Keys come only from the process environment, as PRD-H says; no code reads `~/.ww/.env`. There is no command to delete a memory (QUES-D), so that part of PRD-H is not met.

### DSGN-I — Graph from Graphify, and wrong-history entries

`memory init [--graphify-dir] [--force]` builds the graph from Graphify's output. Without `--graphify-dir`, it reads `graphify-out/graph.json` under the current folder. It refuses, with exit status 0, when the graph already has nodes, unless `--force` is given. With `--force`, the old graph is first copied under `~/.ww/backups/<timestamp>-memory-init/`. A damaged graph is treated like a populated one: without `--force`, `init` names the fault and ends with exit status 1; with it, the damaged file is copied to the backups and a new graph is built (QUES-C). When no Graphify output is found, `init` changes nothing and ends with exit status 1 (QUES-N), with one exception: with `--force` on a damaged graph it keeps the backup and starts an empty graph, because without Graphify nothing else could repair the file. The dumps in `pending/` are merged into it by the next `close`. `init` holds the lock of the merge while it copies and saves.

`memory sync --scan REPO` exports what is committed in the repository to a temporary folder, runs `graphify update` there, and puts the result in place of the code part: nodes and edges the scan no longer holds are removed, facts of sessions stay, and an edge that is still there keeps its weight. Nothing is written into the repository, untracked files are not read, and Graphify gets no key, so no model is asked. The old graph is copied to the backups first; a failed scan changes nothing and exits 1. The graph keeps the path, the commit, and the time under `scan`, and the curator scans the same path every seven days. Before the first `--scan` the weekly step does nothing. The graph holds the code of one repository. The text of a docstring becomes a document node.

`memory sync` without `--scan` merges Graphify's nodes and edges into the existing graph and keeps existing edges as they are. Without Graphify output, it prints a note and exits 0. Edges imported by either command never decay (DSGN-C). These rules implement PRD-I.

`memory wrong-history record --summary --rule [...]` writes an entry and rebuilds `INDEX.md`, and `index` only rebuilds. A missing summary or rule is an error with exit code 2. The same summary with the same rule on one day stays one entry, and the command says "Already recorded"; two lessons whose summaries only begin alike get two files. Line breaks in a summary or rule become spaces. The date is that of this machine, and the full path is printed. Both commands use `~/.ww/memory/wrong-history/`, whatever folder they run in (ARD-X): an entry can hold private things, and no command puts it into a repository. Entries that a project has committed under `docs/features/self-evolving-agent/wrong-history/entries/`, where they were written before, are still read when the current folder is that project; nothing is written there, and of two entries with one file name the one in the home folder counts. These rules implement PRD-J.

### DSGN-J — The model switch and the redaction

This implements PRD-K and PRD-L. The switch is `llm.provider` in the settings file (core-cli DSGN-K); which cloud model may stand in for Haiku is install-and-uninstall DSGN-D.

The `claude` command is started without `ANTHROPIC_BASE_URL`, `ANTHROPIC_MODEL`, `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN`, so that a session behind another model still asks Claude on the user's login. Where Claude is reached only through a company gateway, `llm.keep_claude_env` keeps them. An answer may take the seconds that `llm.timeout` sets, from 1 to 3,600; the default is 120. The knowledge commands, the session summary, the handoff, training and the auto-worker wait as long.

`llm.provider: off` stops every call to a cloud model through an API: `llm.fallback` is then never asked. Claude through the `claude` command is still asked: Haiku by the model client, and the agents that the auto-worker and `ww memory validate` start (QUES-S). `ww ask` follows the same switch: with `off` it starts neither Codex nor OpenCode, and a seat of Claude Code can be asked ([walter-worker-swarm PRD-AQ](../../walter-worker-swarm/prd/walter-worker-swarm-prd-asking-models.md)). Every message except the system message, which holds the program's own instructions, is passed through `ww.redact` before any model is asked, in the model client (`src/ww/memory/llm.py` `LLMClient.chat`, `tests/python/test_llm_redaction.py`).

Claude Code itself opens each file that a text names as `@path`, below the redaction, and carries out a text that begins with `/`.
So the model client sets `CLAUDE_CODE_DISABLE_ATTACHMENTS=1` and puts an empty line before such a text, as `ww ask` does (`NO_FILES`, `as_text`).
The user's settings stay in force, unlike in `ww ask`, because their login or gateway can stand there.
The agents of the auto-worker, `ww memory validate` and `ww task run` do not get the variable: it also takes away their list of skills.

A text that is cut to a length is also redacted before the cut, each message or transcript line by itself. A private key is recognized by its first line. When the text was cut first, a key without that line was sent to the model, and a mere mention of that line took out everything after it, including the instruction to the model. This holds for capture and `memory train` (`end_of` in `src/ww/memory/capture.py`), the knowledge commands and the outcome summary (`tests/python/test_prompts_without_keys.py`, `test_knowledge.py`).

What waits when no model answers (PRD-AB) is designed in install-and-uninstall DSGN-D. A capture also waits there for the search model (DSGN-A).

**Training.** When Haiku gives no answer for a session of `ww memory train` and no cloud model may stand in, the session goes into the same queue as a capture, and the run goes on with the next one. The job names no transcript, because that of a past session can be gone: capture then reads the text from the analytics database. It names the project that training would store the lessons under. The run says how many sessions wait. A session that waits already, also from its own end, is passed over, so its lessons are not stored twice. After three failed attempts the queue drops the session, and only another `ww memory train` tries it again. With `memory.capture: false` the queue drops captures unread, so training queues nothing and says for each of the first five sessions that it was not trained, and why. The same holds when a cloud model is allowed and none answers.

After three sessions in a row without an answer (`AWAY_AFTER` in `src/ww/memory/train.py`) the run stops and says so. The sessions after them are neither tried nor queued; the next `ww memory train` takes them.

### DSGN-K to DSGN-O — The knowledge commands

In the part [the knowledge commands](memory-platform-design-session-knowledge.md): what is called a session summary, the two commands, what they store, and what they send.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether `capture` runs before `close` | AI 查 | Answered: one shell runs `capture`, then `close` (`on-session-end.sh:15` at `634adf1`) |
| What to do with a dump that cannot be merged | 人决定 | QUES-A: built on 2026-12-14 as PRD-B says, set aside; the owner has not confirmed it |
| Whether transcripts may be sent to an outside provider at all, and which | 人决定 | QUES-D; the current behavior is in DSGN-H |
| Whether mem0's metadata update replaces or merges fields | AI 查 | Answered for the installed mem0 2.0.14, which merges new fields into the old ones (`mem0/memory/main.py`, update path); `pyproject.toml` at `a0f4ce0` allows any `mem0ai>=0.1`, so other versions are UNKNOWN |
| Whether capture and merge should run once per session instead of every turn | 人决定 | Decided: once per session (ARD-H) |
| What should happen to the edges of a folded node | 人决定 | QUES-J: built on 2026-12-14, led to the node that stays; the owner has not confirmed it |

## Testing Decisions

The graph core is tested directly with temporary files; capture, the curator, and the CLI are tested with the language model and mem0 replaced. Some test files also hold tests that call a real model or the real mem0 store; they are skipped when no key is set. The cases are in the [test plan](../test-plan/memory-platform-test-plan.md).

## Out of Scope

Session recording, skill approval, `memory validate`, and `memory train` are outside this design, as listed in the [PRD](../prd/memory-platform-prd.md#out-of-scope). The memory MCP server (`python -m ww.memory.mcp_server`), which exposes graph query and vector search to AI tools, is not specified here.

## Further Notes

mem0 has a model setting of its own. When no cloud model is allowed, walter-worker points it at an address on this machine that nothing answers, so an accidental call cannot leave the machine (`NO_MODEL_URL` in `src/ww/memory/mem0_client.py`).

## Alternatives Considered

A single store was rejected: the vector store cannot answer "what touches this file", and the graph cannot match a lesson by meaning. Merging the graph inside the capture hook was rejected so that a slow merge never lengthens the session's end (ARD-C).

## Drawbacks

Capture costs one language-model call per session and sends the transcript tail off the machine once per session (ARD-H). A session's lessons arrive only after it ends. The facts of sessions only grow in number: a repeated one is not added again (DSGN-B), but none is removed except by rebuilding. The code part is replaced at each scan (DSGN-I).

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A bad dump blocks every later merge | The dump is moved to `pending/rejected/` (DSGN-B) |
| Concurrent merges lose updates | A lock from reading to saving, and atomic writes (DSGN-B) |
| Secrets in transcripts reach a model | Known forms are taken out before the model client sends anything (DSGN-J). Other forms are not found, and `memory validate` and the auto-worker are not covered (QUES-S) |
| A capture run lasts minutes after the session ends | It is detached, and it ends after ten minutes (DSGN-A) |
| Capture fails and no one sees it | Each failed run leaves its kind of failure in the audit log, and the Memory page counts them (DSGN-A) |
| A session ends without a SessionEnd event and gets no summary | Not mitigated; which endings fire SessionEnd is UNKNOWN |
| Two processes open the local Qdrant store at once | Not prevented: the second capture saves nothing, and the audit log says why (DSGN-A). `memory.qdrant_url` with a server avoids it |
| A folded node leaves edges dropped or pointing at no node | The edges go to the node that stays (DSGN-B) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| **QUES-A** | A pending dump with a value outside the allowed types makes `close` fail, is never deleted, and blocks every later merge. Move such dumps aside and continue? | Built 2026-12-14, for the owner to confirm: set aside in `pending/rejected/` (DSGN-B), covered by TST-B. Found in the code at `a0f4ce0`. | cicidi | yes |
| **QUES-B** | Graph read, change, and save have no lock, so two merges at once lose updates. Add a lock? | Closed 2026-12-14: a lock is held from reading to saving (DSGN-B). Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-C** | A damaged `graph.json` makes every graph command fail with a traceback. Report it, and keep a backup? | Found in the code at `a0f4ce0`. Answered 2026-12-27 by the AI: every graph command names the file and the fault, and `init --force` backs the damaged file up (DSGN-B). Before that, `init --force` failed too, so no command could repair it. | cicidi | no |
| **QUES-D** | Keys are read only from the environment, not from `~/.coworker/.env` as PRD-H and the old installer said, and there is no command to delete a memory. Add both? | Found in the code at `a0f4ce0`. Keys answered 2026-12-25: no reader is added; PRD-H now says the environment only, and the installer that named the file is gone. The delete command is still open. | cicidi | no |
| **QUES-E** | Capture exits 1 when mem0 is not installed, even with no key set. Check the key first? | Found in the code at `a0f4ce0`. Since PR #22 (`a91ebbd`) the SessionEnd hook discards that status, so no failing hook is reported. | cicidi | no |
| **QUES-F** | `memory refresh`, `memory wrong-history record`, and `memory wrong-history index` use a wrong-history path relative to the current folder. Run elsewhere, `refresh` erases the block, and `record` and `index` create the folder tree there. Resolve the path from the project? | Found in the code at `a0f4ce0`; widened from `refresh` to all three commands on 2026-11-24. **Answer (2026-12-27, the owner):** no; they are kept in `~/.ww/memory/wrong-history/` (ARD-X). | cicidi | no |
| **QUES-G** | The knowledge prompt never asks for cards, so cards appear only by chance. Ask for them? | Found in the code at `a0f4ce0`. **Answer (2026-12-27, the AI, after the owner listed it as a fault; owner to confirm):** yes, at most three. | cicidi | no |
| **QUES-H** | Repeated facts add duplicate edges, so the graph grows without bound. Fold duplicate edges? | Closed 2026-12-14: a repeated edge is refreshed, not added (DSGN-B). Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-I** | Capture and `close` ran as Stop hooks, so they ran after every turn, not once per session. Each turn repeated the model call with the transcript, stored lessons again, used up the daily staging limit, and merged the same facts again. Move them to the session-end event, or run them once per session? | Found in the code at `a0f4ce0` (`setup/install.sh` registers both on `Stop`). Fixed by walter-worker PR #22, merged as `a91ebbd`: one detached run per session from a SessionEnd hook, and install takes both off `Stop` (ARD-H). | cicidi | no |
| **QUES-J** | When the merge folds a new node into an existing one, it does not redirect the dump's edges. Edges into the folded node are dropped, and edges out of it point at a node that does not exist. Redirect them to the surviving node? | Built 2026-12-14, for the owner to confirm: the edges go to the surviving node (DSGN-B), covered by TST-B. Found in the code at `a0f4ce0` and reproduced with a temporary home folder on 2026-11-24. | cicidi | yes |
| **QUES-K** | Every mem0 setup failure, not only a missing key, makes capture exit 0 with nothing saved and no audit line. That includes a Qdrant store held open by another process. Report real failures, or retry? | Found in the code at `a0f4ce0`. **Answer (2026-12-26, the lead, on the owner's order to decide):** report a real failure in the audit log; only a missing key stays quiet. Built 2026-12-26 (IMPL-Z). | cicidi | no |
| **QUES-L** | Capture runs detached with no time limit, and one model call can take 93 seconds per provider. Set a time limit, or shorten the client's retries? | Found in the code at `a0f4ce0`. Since PR #22 (`a91ebbd`) Claude Code no longer stops capture; a slow run only delays the summary. **Answer (2026-12-26, the lead, on the owner's order to decide):** one limit of ten minutes for the whole run. Built 2026-12-26 (IMPL-Z). | cicidi | no |
| **QUES-M** | A mem0 failure during a curator run is caught inside the steps, so the stamp is written anyway and `MEMORY.md` is overwritten with no memories. Count these failures as errors? | Found in the code at `a0f4ce0`. Built 2026-12-27, for the owner to confirm: yes, a failed listing is an error and `MEMORY.md` stays (DSGN-D). | cicidi | no |
| **QUES-N** | `memory init` with no Graphify output saves an empty graph and prints success, and with `--force` it replaces a populated graph with an empty one. Refuse when no output is found? | Found in the code at `a0f4ce0`. Answered 2026-12-27 by the AI: yes, it changes nothing. | cicidi | no |
| **QUES-O** | Capture exits 1 when the transcript cannot be read, the provider fails, or the reply is not JSON. These failures show only in the audit log, with no cause, and an unreadable transcript writes no line. Log each failure's cause? | Found in the code at `a0f4ce0`. Since PR #22 (`a91ebbd`) the hook exits 0, so the parent rule that hooks ignore their own failures holds. The owner reported on 2026-11-24 that about 40% of runs log an error, cause UNKNOWN. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes, with the kind of failure and no session text. Built 2026-12-26 (IMPL-Z). | cicidi | no |
| **QUES-P** | `memory refresh` overwrites `~/CLAUDE.local.md`, and the curator overwrites `MEMORY.md`, without the backup the parent's second shared rule requires. Add the backup? | Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-R** | The facts of sessions and the code are two halves without a link. Link a fact to the Graphify node of its `related_file`? The graph holds the code of one repository and the facts of all projects, so a name such as `src/app.py` needs the project of the session to be told apart. | Answered 2026-07-28: no link (ARD-I). Counted in `graph.json` on 2026-12-14: 2,170 of 2,486 facts name a file. | cicidi | no |
| QUES-S | Should `llm.provider: off` and the redaction also reach the auto-worker and `ww memory validate`, which run `claude -p` themselves? | The switch: no. The owner decided on 2026-12-25 that `off` is for models asked through an API, such as DeepSeek, and that `claude -p` and Haiku stay in use. The redaction of those two commands was not decided and is as before. | cicidi | no |
| QUES-T | The knowledge commands ask for and store four fields, while PRD-O, the `knowledge` skill and the table expect more: five required text fields and four measurements are never written, and `efficiency_score` has no stated scale. Extend the prompt, or reduce the skill and the table? | Found in the code at `07fe388` (DSGN-N). No dashboard page shows any of these columns. **Answer (2026-12-26, the lead, on the owner's order to decide):** reduce the promise to the four fields that are written. Built 2026-12-26 (IMPL-Y). | cicidi | no |
| QUES-U | PRD-P and the `knowledge` skill say that a card stands for a pattern seen in two or more sessions. Nothing compares sessions. Build that step, or change the promise? | Found in the code at `07fe388`. That the prompt does not ask for cards at all is QUES-G. **Answer (2026-12-26, the lead, on the owner's order to decide):** change the promise: a card comes from one session. Built 2026-12-26 (IMPL-Y). | cicidi | no |
| QUES-V | Nothing writes the table `knowledge_sessions`, so `ww status` counts no cards for a feature. Write a link row when a card is stored? | Tried 2026-12-25: one card stored, no link row. A comment in `src/ww/analytics/db.py` says the table is filled outside this code; no such writer was found. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. Built 2026-12-26 (IMPL-Y). | cicidi | no |
| QUES-W | A model answer that is empty or not JSON is stored as empty notes over good ones, and is reported as a success. Keep the old notes and report the failure? | Yes, both (PRD-AE, built by IMPL-X on 2026-12-26). Tried 2026-12-25, before that: good notes became empty text, and the call returned as if it had succeeded. The outcome summary of the dashboard does keep the old one. Storing a row on such an answer was chosen so that a batch goes on (ARD-W); that this erases good notes is not mentioned there. | cicidi | no |
| QUES-X | The bound of 12,000 characters cuts the end of the knowledge prompt, where the instruction and the tool calls are, so a session with eight or more long messages is sent without its instruction. Reserve room for the instruction and cut the transcript instead? | Yes (PRD-AE, built by IMPL-X on 2026-12-26). Reproduced 2026-12-25, before that, with the model replaced: seven messages of 5,000 characters give a complete prompt of 10,798 characters, and eight give one of 12,000 without the instruction, the field names and the tool calls (DSGN-O). `knowledge summarize` sent it and reported success. What a real model answers is UNKNOWN. The one test of the bound checks only the length. | cicidi | no |
| QUES-Y | The `--since` bound is a local date compared as text with creation times in UTC, and `yesterday` selects today's sessions too. Compare real times, and decide what "yesterday" means? | Tried 2026-12-25 with a clock eight hours ahead of UTC: a session of 01:00 is not in the window of `today` (DSGN-M). **Answer (2026-12-26, the lead, on the owner's order to decide):** compare real times; `yesterday` is that day only. Built 2026-12-26 (IMPL-Y). | cicidi | no |
| QUES-Z | `knowledge analyze` sends every session in the window again, including those that have notes. Skip them unless a flag asks for them? | Found in the code at `07fe388`. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes, skip them; `--all` asks for them. Built 2026-12-26 (IMPL-Y). | cicidi | no |
| QUES-AA | `skills/knowledge/SKILL.md` describes a branch that writes Obsidian cards with a local Ollama model and never asks a remote one, a table named `message`, a skill `/bug heal`, and fields that are not written. Rewrite the skill to match the commands? | No code implements the Ollama branch, the table is `messages`, and this repository has no `bug` skill (`07fe388`). The skill's sentence on which model is asked is right since 2026-12-16. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. Built 2026-12-26 (IMPL-Y). | cicidi | no |
| QUES-AB | The card count that the knowledge commands print includes cards skipped as duplicates. Count only stored cards? | Tried 2026-12-25: the same card twice printed 1 each time, and one was stored. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. Built 2026-12-26 (IMPL-Y). | cicidi | no |
| QUES-AC | Below the score, `memory metrics` prints rates read from `metrics.json`, which no code writes, so each says N/A. Drop them? | Read from `src/ww/memory/metrics.py`, 2026-12-26. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes; the rates and the code that only served them are gone. | cicidi | no |

## Reversibility

`memory init --force` keeps a backup of the old graph, restorable with `ww restore memory-init`. No command takes a memory out of the archive, but one that is used again becomes active at the next curator run (DSGN-D). There is no command to delete a memory. The blocks in `~/CLAUDE.local.md` can be removed by hand or rewritten by `memory refresh`. Staged skills can be rejected with `ww skill reject`.

## Terms

Terms used across walter-worker are in the [parent glossary](../../walter-worker/design/walter-worker-design.md#glossary). They include turn, Stop hook, SessionEnd hook, vector store, embedding, mem0, Qdrant, fastembed, knowledge graph, Graphify, language-model provider, and wrong-history. The terms below are used only in this feature.

| Term | Meaning |
|---|---|
| Detached run | A process started apart from the hook (`setsid`, or `nohup` where `setsid` is missing) so that it can keep running after the hook exits |
| Pending dump | The graph facts from one session, waiting in `~/.ww/memory/pending/` to be merged; capture writes it once per session |
| Fold | To merge a new node into an existing, similar node: the new node is dropped and the existing node's session count rises |
| Starting weight | The weight an edge gets when it is merged, taken from its confidence |
| Traversal time | The time stored on an edge from which decay is counted; a merge sets it, and Graphify edges have none |
| Effective weight | An edge's starting weight after decay, computed each time it is read |
| Path weight | The product of the effective weights of the edges on a query path |
| Circuit breaker | The counter that limits skill staging to three per fixed 24-hour window |
| Fixed 24-hour window | A 24-hour period that starts when the counter is created or reset and does not slide with each staging |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten from the code at `a0f4ce0` with the 13 required sections; gaps recorded as QUES-A to QUES-H (ARD-A, ARD-D) |
| 0.3 | 2026-11-24 | Review fixes: capture and merge run every turn; fold, timeout, curator stamp, Graphify decay, init, exit-1, and privacy facts corrected; QUES-I to QUES-P added; QUES-F widened; parent links and glossary moved (ARD-D, ARD-F, ARD-G) |
| 0.4 | 2026-11-24 | QUES-I notes the fix in open PR #22; master behavior unchanged |
| 0.5 | 2026-11-24 | PR #22 merged: capture and close run once per session from SessionEnd (ARD-H); QUES-I answered; QUES-E, QUES-L, QUES-O re-read |
| 0.6 | 2026-11-24 | Review fixes: per-hook Stop removal, once per SessionEnd event, detached-run limits stated as UNKNOWN, stderr discarded, Detached run term |
| 0.7 | 2026-12-14 | DSGN-A: capture leaves out sessions of scripts and trials |
| 0.8 | 2026-12-14 | DSGN-B: facts lie under their real session, edges of folded nodes are kept; QUES-B and H closed; QUES-A and J built and waiting for the owner; QUES-R added |
| 0.9 | 2026-12-14 | DSGN-C: facts and code get their own starting points; DSGN-D and DSGN-I: the weekly scan; QUES-R answered by ARD-I |
| 0.10 | 2026-12-14 | DSGN-C: a search in a project without notes says so |
| 0.11 | 2026-12-25 | DSGN-H and QUES-D: keys are read from the environment only; no reader of `~/.coworker/.env` is added |
| 0.12 | 2026-12-25 | Staging: nothing resets the counter early (analytics-dashboard ARD-DL) |
| 0.13 | 2026-12-25 | DSGN-F: what a draft is, and its description is asked for in Chinese (ARD-T) |
| 0.14 | 2026-12-25 | DSGN-J, the model switch and the redaction, and QUES-S moved here from install-and-uninstall |
| 0.15 | 2026-12-25 | The knowledge commands are in a part of their own, DSGN-K to DSGN-O, and DSGN-G points to it; QUES-T to QUES-AB added. DSGN-H, DSGN-A and the risks say which model gets session content today: Claude Haiku, a cloud model only when named (ARD-J), known secrets taken out |
| 0.16 | 2026-12-26 | Links to deleted documents name their path and commit instead (walter-worker ARD-L) |
| 0.17 | 2026-12-26 | The clauses name the new requirements PRD-V to PRD-AC; the tag of a lesson is the name of the repository |
| 0.18 | 2026-12-26 | DSGN-C: a failed search is told apart from an empty one, a damaged graph is named, notes are printed as stored; QUES-C answered in part |
| 0.19 | 2026-12-26 | DSGN-A: sessions of scripts, and the model fetched in the background (PRD-Z, PRD-AD); QUES-X and QUES-W answered (PRD-AE) |
| 0.20 | 2026-12-26 | Answered: QUES-K, QUES-L, QUES-O, QUES-T, QUES-U, QUES-V, QUES-Y, QUES-Z, QUES-AA, QUES-AB |
| 0.21 | 2026-12-26 | DSGN-A: how the model is fetched, as built; its size is 66 MB, not 129; the curator stays due and does not go into the queue; why walter-worker's own calls are not captured. DSGN-D, DSGN-J, QUES-W and QUES-X follow (IMPL-X) |
| 0.22 | 2026-12-26 | DSGN-A: each failed run leaves one audit line with the kind of failure and none of its text, and a run ends after ten minutes; a store that does not open is reported (IMPL-Z). QUES-K, QUES-L, QUES-O, QUES-T to QUES-V and QUES-Y to QUES-AB are built (IMPL-Y, IMPL-Z) |
| 0.23 | 2026-12-26 | From the backfill of 2026-12-12: DSGN-A, DSGN-C and DSGN-E cover PRD-AF to PRD-AI; the Qdrant server is a second store; `stats` and `metrics`; QUES-AC added |
| 0.24 | 2026-12-26 | DSGN-A: the setting `memory.capture` |
| 0.25 | 2026-12-26 | DSGN-C: `memory metrics` prints the score alone; QUES-AC answered |
| 0.26 | 2026-12-26 | DSGN-H and DSGN-J: the scripts that asked a model are gone (walter-worker IMPL-I) |
| 0.27 | 2026-12-26 | DSGN-J: keys and passwords are taken out before a text is cut, message by message |
| 0.28 | 2026-12-27 | DSGN-D: all memories are looked at, one used again is active again, a failed listing is an error (QUES-M), a resumed session's folder stays |
| 0.28.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.28.2 | 2026-12-27 | Outdated statements corrected: DSGN-A names capture's own limit of ten minutes and meets PRD-A without exceptions; QUES-O is not "in progress"; QUES-A and QUES-J have a test (TST-B); Drawbacks and Reversibility agree with DSGN-B, DSGN-D and DSGN-I |
| 0.29.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.30.0 | 2026-12-27 | DSGN-I: `wrong-history record` keeps two lessons whose summaries begin alike, says "Already recorded", and fails when the summary or rule is missing |
| 0.31.0 | 2026-12-27 | DSGN-B and `memory init`: a damaged graph is named by every command and `init --force` replaces it after a backup; no Graphify output changes nothing; a dump set aside is reported (QUES-C, QUES-N answered) |
| 0.32.0 | 2026-12-27 | `llm.keep_claude_env`, 120 seconds for an answer, the system's certificates for the search model, no spaCy warning; QUES-G answered; wrong-history prints the full path |
| 0.33.0 | 2026-12-27 | DSGN-E, DSGN-I: wrong-history is kept in `~/.ww/memory/wrong-history/`; QUES-F answered (ARD-X) |
| 0.34.0 | 2026-12-27 | DSGN-A: a store in use is waited for and the capture queued; DSGN-B and DSGN-I: the dashboard names a damaged graph, `init --force` repairs it without Graphify; the language of drafts follows `output.language` (ARD-Y) |
| 0.35.0 | 2026-12-28 | DSGN-C: Claude Code's own memory is searched too (PRD-AJ, ARD-Z) |
| 0.35.1 | 2026-12-28 | DSGN-C: a word matches its plural (cicidi/walter-worker#293) |
| 0.35.2 | 2026-12-28 | DSGN-A, DSGN-C: `memory search` with a match in Claude's own notes ends with exit status 0 when the store does not open (cicidi/walter-worker#294) |
| 0.36.0 | 2026-12-28 | DSGN-C: the local date, the name of a project outside `~/project/`, and `--limit` and `top_k` count for Claude Code's own memory (cicidi/walter-worker#295) |
| 0.37.0 | 2026-12-28 | DSGN-C: the dashboard shows Claude Code's own memory too (cicidi/walter-worker#291) |
| 0.37.1 | 2026-12-28 | DSGN-C: which forms of a word match and which do not (cicidi/walter-worker#293) |
| 0.37.2 | 2026-12-28 | DSGN-C: a damaged note costs only itself (cicidi/walter-worker#294) |
| 0.37.3 | 2026-12-28 | DSGN-C: two folders with the same dashes, a home folder, how often the disk is listed, the most days (cicidi/walter-worker#295) |
| 0.37.4 | 2026-12-28 | DSGN-C: how much of a note is read, and links (cicidi/walter-worker#291) |
| 0.38.0 | 2026-12-28 | DSGN-J: the setting `llm.timeout`, and training queues a session the model gave no answer for; DSGN-A: the limit of a run and the times follow the setting |
| 0.39.0 | 2026-12-28 | DSGN-J: training stops when the model is away, the job names the project, and the run says why a session was not trained |
| 0.39.1 | 2026-12-28 | `llm.provider: off` holds for `ww ask` too (cicidi/walter-worker#272) |
| 0.40.0 | 2026-12-28 | DSGN-J: a file or a command that a text names stays text; what holds for agents |
