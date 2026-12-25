---
feature: memory-platform
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Open Questions, Continued (Design)

This page is a part of the [memory-platform design](memory-platform-design.md). The feature has one tracker of open questions. QUES-A to QUES-P are in the entry design's [Open Questions](memory-platform-design.md#open-questions) section. This page continues the same tracker from QUES-Q, because the rows below were found when the December 2026 parts were written and are too long to add to the entry file under the edit-size rule for existing documents.

Each row was found by reading the code at commit `aee499f`. A row marked "inference" was reasoned from the code and not run. The clauses named are in the parts: [feature notes](memory-platform-design-feature-notes.md), [lesson quality](memory-platform-design-lesson-quality.md), [data flows](memory-platform-design-data-flows.md) and [other commands](memory-platform-design-other-commands.md).

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-Q | `memory train` stores lessons through mem0's inference, has no duplicate check, and its skip lookup counts as a use. So PRD-N and PRD-O hold for capture only, and each trained lesson's text still goes to DeepSeek. Give training the same rules as capture? | Found in `engine.py` and `train.py` at `aee499f`; PR #37 and PR #41 changed `capture.py` only (DSGN-M, DSGN-N, DSGN-V). | cicidi | no |
| QUES-R | The duplicate check searches every project and every state. A lesson stored under another project, or one that is stale or archived, makes capture skip the new copy. The lesson then never appears under the new project, and an archived lesson is not made active again. Limit the check to the session's project and to active lessons? | Inference from `capture.py` at `aee499f`: the check passes no filter. No test covers it (DSGN-N). | cicidi | no |
| QUES-S | When the model's reply is cut off, capture keeps the complete lessons but drops the candidate skills and graph facts, and the audit line still says `ok`. Only a warning on standard error, which is discarded, says the reply was cut off. Mark such a run in the audit log? | Found in `capture.py` at `aee499f` (DSGN-O). | cicidi | no |
| QUES-T | `COWORKER_QDRANT_URL` is used as given. The code does not check that the address is on this machine and passes no API key. A server on another machine receives every lesson. Accept only local addresses, or keep this as a documented choice of the user? | Found in `mem0_client.py` at `aee499f`. The setup guide binds the server to 127.0.0.1. Documented in DSGN-Q and DSGN-R, as the parent PRD-H requires. | cicidi | no |
| QUES-U | The folder store and the server store are separate, and each process chooses by its own environment. The dashboard's service file always sets the server address, while hooks follow the shell. A machine where only some processes have the variable writes lessons to one store and reads them from the other. A stopped server also makes capture skip quietly. Use one shared setting, and report a server that cannot be reached? | Found in `mem0_client.py`, `setup/dashboard/coworker-dashboard.service` and `setup/qdrant/README.md` at `aee499f`. The quiet skip is an inference and is the same path as QUES-K. | cicidi | no |
| QUES-V | Notes are matched to a feature by their project label, which is the name of the folder a session ran in. The research record counted 371 of 2,622 stored lessons with a label that is not a project. The search hint at session start names the git root folder, which in a worktree is the worktree's folder. So notes can be missed, and the hint can filter on a label that has no notes. Build the limited relabel the review proposed, and one rule for the label? | Not built. Evidence: `research/2026-12-05-memory-on-feature.md` and its advocate report, sections 1 and 2. | cicidi | no |
| QUES-W | A wrong or outdated note that is picked for a feature is given to every session on it. It can be removed only by deleting the notes file or by the off switch, and the next activation may pick it again. There is no command to delete one lesson or to exclude it (see QUES-D). Add a way to forget or exclude a note? | Raised in the advocate report, section 6. Not built. | cicidi | no |
| QUES-X | The notes file is refreshed only when a feature is activated or started, or by hand. A search that fails or finds nothing leaves the old file in place with no limit on its age. The research plan's periodic refresh and the feature name stored with each lesson at capture were not built. Build either? | Stated as not built in `research/2026-12-05-memory-on-feature.md`, "Step 3 as built". The hook shows the save date (DSGN-L). | cicidi | no |
| QUES-Y | `memory metrics` reads seven rates from `metrics.json`, and no command writes that file, so every rate prints `N/A`. The Trend column is a fixed dash. Record the rates, or remove the rows? | Found in `metrics.py` at `aee499f`: the function that records metrics has no caller in `src/` (DSGN-U). | cicidi | no |
| QUES-Z | `memory stats` prints counts of nodes by provenance under the "Total edges" row, where they read as a breakdown of edges. Move them under the nodes row? | Found in `cli_memory.py` at `aee499f` (DSGN-U). | cicidi | no |
| QUES-AA | `memory train` and `memory validate` exit 0 when they fail. `--target-experiences` and `--compare-baseline` are accepted and have no effect. The report line "Experiences stored" is always 0. The first run of `validate` is only told not to use memory and still receives it. The PRD calls both commands experimental. Finish them, or remove them? | Found in `cli_memory.py`, `train.py` and `validate.py` at `aee499f`. The last point is an inference (DSGN-V, DSGN-W). | cicidi | no |
| QUES-AB | An OpenCode session receives neither the search hint nor the notes picked for its feature, because the OpenCode plugin has no step at session start that gives them. Add one? | Found in `.opencode/coworker-analytics/index.ts` at `aee499f` (DSGN-L). | cicidi | no |
| QUES-AC | `memory feature-notes` and its background refresh fail without `DEEPSEEK_API_KEY`, although they search on the machine and call no model. On a machine without the key, activating a feature saves no notes and only the log says why. Let a local search run without the key? | Found in `mem0_client.py` and `inject.py` at `aee499f` (DSGN-K). Noted in the advocate report, section 4. | cicidi | no |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with QUES-Q to QUES-AC, found while writing the December 2026 parts from the code at `aee499f` |
