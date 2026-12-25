---
feature: memory-platform
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Where Data Is Stored and Where It Is Sent (Design)

This page is a part of the [memory-platform design](memory-platform-design.md). It states, from the code at commit `aee499f`, where each kind of memory data is stored (DSGN-P), how the vector store runs as local files or as a server (DSGN-Q), what is sent to which outside service and when (DSGN-R), and which reads count as a use of a lesson (DSGN-S). Requirements are in the [data-flows PRD part](../prd/memory-platform-prd-data-flows.md). Decisions are ARD-J and ARD-K in the [December 2026 decision history](../decision-history/memory-platform-decision-history-02-2026-12.md). Open questions QUES-Q onward are in the [open questions part](memory-platform-design-open-questions.md).

The parent walter-worker PRD-H says session content leaves the machine only where a sub-feature documents it. DSGN-R is that document for the memory code. It replaces the table in DSGN-H of the entry design where the two differ, because PR #28 and PR #37 changed two of its rows.

## Terms used on this page

| Term | Meaning |
|---|---|
| Embedded mode | Qdrant running inside the process that uses it, with its data in a folder. Only one process can open the folder at a time. |
| Server mode | Qdrant running as its own program that many processes reach over a network address |
| mem0's inference | A model call mem0 makes when it stores a text: it sends the text to a language model and stores what the model writes back |
| Session's model provider | The service that runs the language model of an AI coding session. For Claude Code in its default setup this is Anthropic. Which provider a given session uses is set outside this code. |
| Use count | The `use_count` field of a stored lesson, with its `last_used` time. The curator reads both to decide which lessons go stale (entry design, DSGN-D). |

## DSGN-P — What is stored where

Every path below is on the user's machine. The one exception is the vector store in server mode, when the server address names another machine (DSGN-Q).

| Data | Place | Written by |
|---|---|---|
| Lessons: the text, its embedding, and the fields type, project label, topic, problem, source session, state, use count, last used | The vector store, a Qdrant collection named `mem0`. In embedded mode it is the folder `~/.coworker/memory/vector`. In server mode it is the Qdrant server named by `COWORKER_QDRANT_URL`. | Capture and `memory train` add lessons. The curator changes state and score. Searches that count as a use change the use count (DSGN-S). |
| mem0's history of changes to lesson text | `~/.mem0/history.db`, a database file the mem0 library keeps by default. The folder follows the `MEM0_DIR` environment variable when it is set (mem0 2.0.14, `configs/base.py`). | The mem0 library, on each add and update |
| The knowledge graph | `~/.coworker/memory/graph.json` | `memory close`, `memory init`, `memory sync` |
| Pending dumps: one session's graph facts waiting to be merged | `~/.coworker/memory/pending/<session id>.json` | Capture writes one. `memory close` deletes it after merging. |
| The audit log: one line per capture run | `~/.coworker/memory/audit.log` | Capture |
| The curator's export and its last-run stamp | `~/.coworker/memory/MEMORY.md` and `~/.coworker/memory/.curator_last_run` | `memory curate` |
| The notes file of each feature, and the off switch | `~/.coworker/memory/feature-notes/<feature>.md` and `~/.coworker/memory/feature-notes/off` | `memory feature-notes --write`. The user creates the `off` file by hand. |
| The log of background note refreshes | `~/.coworker/logs/feature-notes.log` | `feature activate` and `feature start` |
| Staged skills and the staging counter | `~/.coworker/pending/skills/<name>.json` and `~/.coworker/safety/circuit_state.json` | Capture and `memory train` |
| The training report | `~/.coworker/memory/training-report-<date>.md` | `memory train` |
| The metrics file | `~/.coworker/memory/metrics.json` | No command writes it (QUES-Y) |
| The memory snapshot and the wrong-history rules | Marked blocks in `~/CLAUDE.local.md` | `memory refresh` |
| Wrong-history entries | `docs/features/self-evolving-agent/wrong-history/` under the current folder | `memory wrong-history record` |
| The SessionEnd hook's payload, and for OpenCode the exported transcript | A temporary file or folder named `coworker-session-end.*` in the system's temporary folder | The hook, which deletes it when the run ends |
| A copy of the old graph before `memory init --force` | `~/.coworker/backups/<timestamp>-memory-init/` | `memory init --force` |
| The Qdrant server's own data, when the setup guide is followed | `~/.coworker/memory/qdrant-server/` | The Qdrant server |

The embedding model's files are downloaded and kept by the fastembed library. Where it keeps them was not read in this pass and is UNKNOWN.

## DSGN-Q — The vector store: local files or a server

**The default.** With no setting, mem0 runs Qdrant in embedded mode on the folder `~/.coworker/memory/vector`. Embedded Qdrant locks that folder to one process. The dashboard, the session-end capture, the curator and each memory MCP server all open it, so the second one to arrive fails to set up. The callers turn that failure into an empty result or a silent exit: PR #28 reports that the dashboard showed 0 experiences and that memories could go unsaved (`setup/qdrant/README.md` at `aee499f`).

**The setting.** When the environment variable `COWORKER_QDRANT_URL` is set, the memory code connects to the Qdrant server at that address and does not create or open the folder. When it is unset or empty, nothing changes from the default. A caller that names a folder explicitly, as tests do, always gets that folder. The variable is read in one place, when the mem0 client is built (`mem0_client.py:83` at `aee499f`). This implements PRD-Q.

**Each process decides for itself.** The choice follows the environment of the process that runs. A hook inherits the environment of the AI tool that started it. The dashboard's service file sets the variable to `http://localhost:6333` on its own (`setup/dashboard/coworker-dashboard.service:36` at `aee499f`). The folder and the server are two separate stores, and nothing copies between them while the system runs. A machine where some processes have the variable and others do not therefore reads and writes two stores that drift apart (QUES-U).

**Setting up the server.** The installer does not set up a Qdrant server. The steps are manual and are written for Linux with systemd in `setup/qdrant/README.md`; other systems are not described. The service file `setup/qdrant/coworker-qdrant.service` runs the server for the current user. It listens only on the machine's own address 127.0.0.1, on port 6333 for HTTP and 6334 for gRPC, keeps its data under `~/.coworker/memory/qdrant-server/`, and turns Qdrant's own telemetry off.

**Copying the existing lessons.** `python3 scripts/migrate_mem0_to_qdrant_server.py [--src DIR] [--url URL]` copies the embedded store to a server. The defaults are `~/.coworker/memory/vector` and `http://localhost:6333`.

| Property | Behaviour |
|---|---|
| What is copied | Every collection, each point with its stored vectors and fields. Nothing is embedded again. |
| Running it twice | Points are written by their id, so a second run adds what the folder gained since the first. Points that exist only on the server are kept. |
| Output | One line per collection: the count in the folder, the count on the server afterwards, and `ok` or `MISMATCH` |
| Exit status | 1 when the source folder does not exist, or when the server holds fewer points than the folder after the copy. Otherwise 0. |
| Precondition | No other process may have the folder open, because of the embedded lock. The guide says to close AI tool sessions and the dashboard first, and to back the folder up. The script itself takes no backup. |

**Going back.** Removing the variable and restarting the sessions returns every process to the folder. Lessons saved only on the server stay on the server. No script copies from the server to the folder.

**What the code does not check.** The address is used as given. The code does not check that it names this machine, and it passes no API key to the server. A server on another machine therefore receives every lesson's text, embedding and fields (DSGN-R, QUES-T). When the variable is set and the server is not running, setting up the vector store fails. Inference from the code, with no test: capture then returns quietly with exit status 0 and saves nothing, as for every other setup failure (entry design DSGN-A, QUES-K, QUES-U). In the installed mem0 2.0.14 the client contacts the server during setup, because it creates the collection then (`mem0/vector_stores/qdrant.py`).

## DSGN-R — What leaves the machine

The table lists every place where the memory code, or a session it feeds, sends content to an outside service. Rows marked "unchanged" were re-read at `aee499f` and match DSGN-H of the entry design. This implements PRD-R.

| What is sent | To which service | When |
|---|---|---|
| The last 50,000 characters of the session's transcript, with the extraction instructions | DeepSeek at `api.deepseek.com`, model `deepseek-v4-flash`. When every try at DeepSeek fails and `GEMINI_API_KEY` is set, the same request goes to Gemini at `generativelanguage.googleapis.com`, model `gemini-flash-latest`. | Once per SessionEnd event, by capture. Unchanged. |
| For each past session with at least 500 characters of recorded messages: the last 50,000 characters of its recorded transcript. When the reply cannot be parsed, the first 30,000 characters of that same text are sent a second time. | DeepSeek, or Gemini as above | When the user runs `memory train` (DSGN-V in the [other-commands part](memory-platform-design-other-commands.md)) |
| Each lesson's text, when `memory train` stores it, together with the stored lessons mem0 retrieves and adds to its own request (read in mem0 2.0.14) | DeepSeek only, through mem0's inference | Once per lesson stored by `memory train`. Capture stopped sending this in PR #37 (DSGN-M in the [lesson-quality part](memory-platform-design-lesson-quality.md)). |
| Session excerpts of up to 12,000 characters | DeepSeek, or Gemini as above | `knowledge summarize` and `knowledge analyze`. Unchanged. |
| The title, type and summary of up to five existing knowledge cards and of the new card | DeepSeek only, model `deepseek-chat` | The duplicate check in the `knowledge` commands. Unchanged. |
| The search hint, and up to five notes of at most 260 characters each, picked for the session's feature | The session's model provider | At each SessionStart event, as part of the session's context (DSGN-L in the [feature-notes part](memory-platform-design-feature-notes.md)) |
| The memory snapshot of up to ten lessons and the wrong-history rules in `~/CLAUDE.local.md` | The session's model provider | In every session whose AI tool loads that file, after `memory refresh` wrote the blocks |
| Whatever `coworker memory search`, `coworker memory query` or a memory MCP tool returns to an agent that called it | The session's model provider | When an agent runs the command or the tool inside a session |
| The task text given to `memory validate`, twice. The second run is told to search stored lessons, so what it finds is sent too. | The model provider of the `claude` command-line tool | When the user runs `memory validate` (DSGN-W) |
| Every lesson's text, embedding and fields | The Qdrant server at the address in `COWORKER_QDRANT_URL` | On every read and write of the vector store, when the variable is set. With the address from the setup guide the server is on this machine and nothing leaves it. |

**What makes no outside call.** Embeddings are computed on the machine by fastembed. Storing a lesson from capture, the duplicate check, every search, the feature-notes command, the curator, `memory close`, `memory init`, `memory sync`, `memory stats`, `memory metrics` and the SessionStart hook send no content to an outside service. This was checked in the walter-worker code at `aee499f` and, for the mem0 calls, in the installed mem0 2.0.14, where the language model is called only by inference and by two paths this code does not use (procedural memories and image messages). The graph, the pending dumps, the audit log, the staged skills, `MEMORY.md` and the notes files are never sent anywhere by this code.

**Two network uses that carry no session content.** The first is the embedding model: fastembed downloads its model files the first time they are needed. This is inferred from how the library works and was not read in this pass; the host it downloads from is UNKNOWN. The second is mem0's telemetry. The memory code turns it off before mem0 is loaded, unless the user has set `MEM0_TELEMETRY=true`. With telemetry on, mem0 2.0.14 sends usage events to PostHog at `us.i.posthog.com`. The `mem0.add` and `mem0.search` events were read: they carry facts about the machine, such as the operating system and the Python version, and the names of the filter keys, but not lesson text. The other events were not read and are UNKNOWN.

**Paths that exist in the code and are not used.** Capture after every tool call (`process_turn` in `capture.py`) has no caller in `src/` at `aee499f`, so it sends nothing today. `coworker run --loop` builds a mem0 client and a model client and then calls neither (autoworker design, DSGN-A).

**Keys.** `DEEPSEEK_API_KEY` and `GEMINI_API_KEY` are read from the process environment only (entry design, QUES-D). `COWORKER_LLM_MODELS` can replace the DeepSeek model name; it does not change the address.

**Not covered here.** What the dashboard sends when it shows memory pages belongs to the dashboard's own design and was not read in this pass.

## DSGN-S — Which reads count as a use

A search that counts as a use adds one to each returned lesson's use count and sets its last-used time to now. A lesson that is used stays active longer (entry design, DSGN-D). Since PR #29, PR #41 and PR #53, a read that is not a recall by a person or an agent does not count (ARD-K). This implements PRD-S.

| Reader | Counts as a use |
|---|---|
| `coworker memory search`, and the vector side of `coworker memory query` | Yes |
| The `search_memory` tool of the memory MCP server | Yes |
| The snapshot built by `coworker memory refresh` | Yes |
| The lookup in `coworker memory train` that checks whether a session already has lessons | Yes (QUES-Q) |
| The duplicate check in capture (DSGN-N) | No |
| The search of `coworker memory feature-notes` (DSGN-J) | No |
| The curator's listing of lessons | No |
| The dashboard's Evolution page, which lists lessons instead of searching since PR #29 (`125bc0f`) | No |

The reason given in PR #29 is that counting with a search rewrote up to 1,000 lessons on every page load and refreshed the last-used time of lessons the curator was about to expire. The reason given in the feature-notes code is that a block rebuilt on every activation would otherwise keep its own notes from ever going stale.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-P to DSGN-S for PRs #28, #29, #37, #41, #53 and #55 |
