# Advocate report: memory written into CLAUDE.local.md on feature activation

Date: 2026-12-05. Reviews `2026-12-05-memory-on-feature.md`. Read-only review: nothing was stored or changed. Two searches were run with `track_use=False`, so no use counter moved. No memory text was read. Not checked: the Project Catalog file format, and whether Claude Code accepts `@file` imports inside `CLAUDE.local.md`.

## 1. Step 1 relabel — amended (the lookup is wrong for about 400 memories)

Verdict: `update` is safe, a payload-only write exists, exact duplicates are zero. But `source_session` → `sessions.cwd` is refuted as a general rule.

Evidence:
- mem0 2.0.14 `update` with metadata only (`mem0/memory/main.py:1988-2039`): no LLM call. It merges the new keys into a copy of the whole payload, so `use_count`, `score`, `source_session` stay. It re-embeds the text locally, upserts the whole point, sets `updated_at` to now, and adds a row to `~/.mem0/history.db` (15.7 MB today).
- Payload-only path: `memory.vector_store.update(vector_id=id, payload={"project": x})` calls Qdrant `set_payload` (`mem0/vector_stores/qdrant.py:521-531`). It keeps the vector and every other field and works in embedded and server mode. mem0 keeps nothing else about `project`: the only collection is `mem0`, and the history database stores text changes only.
- Other places that read or write the label: `curator.py:230` (groups the `MEMORY.md` export; an empty label gives an empty heading), `cli_memory.py:399`, `inject.py:39`, `train.py:114` and `engine.py:33` (both have their own `"walter-worker"` fallback), `on-session-start.sh` (tells the agent to search with the basename of `git --show-toplevel`, which in a worktree is the worktree folder), and `analytics/normalize.py:48` `project_from_cwd` (fills `sessions.project`; home becomes `"home"`). Decay and scoring do not read `project`.
- The store has 2622 memories from only 70 session ids. Six sessions hold 1735 of them (554, 412, 318, 187, 149, 115). `sessions.cwd` is one folder for a whole long session. The label was taken from the transcript tail at capture, so it can be more exact than `sessions.cwd`.
- Simulated on all 2622: the proposal's lookup changes about 706 labels, not 240. Beyond the proposal's table: 269 `walter-worker` → `.claude` (three sessions whose cwd is `~/.claude`, 5 to 21 messages each), 74 `private-c-old` → `private-c`, 7 `private-b` → no project, 20 `Downloads` → no project. 39 memories (labels `the-super-lab` 17, `private-a` 11, `private-c` 9) have a session id that is not in `sessions`.
- Three samples (labels only): `spec` → cwd `~/project/the-super-lab`; empty → `~/project/deterministic-ai-agent`; `raw` → `~/project/private-c`. These three are right.
- Duplicates: no two memories share a `hash`, before or after relabelling. Near-duplicates exist: of 1260 active the-super-lab memories, 80 have a neighbour at cosine 0.90 or more, 335 at 0.85 or more.

What to change:
- Relabel only labels on an explicit bad list (`spec`, `docs`, `tests`, `site`, `html`, `runs`, `style-samples`, `spec-driven-development`, `raw`, empty, `unknown`, the slug). Never change a label when the session is missing, when `sessions.cwd` is the home folder, or when the new label is only a folder name.
- Put the 269 `walter-worker` memories from `~/.claude` sessions in front of the owner as "origin unknown". They may be the fallback label. Step 2 would search them for any feature that lists walter-worker.
- Write with the payload-only path. It leaves `updated_at` alone and needs no model load. Keep the (id, old label) backup file.
- Remove the fallback in `train.py:114` and `engine.py:33` too, and fix the search hint in `on-session-start.sh`.

## 2. The resolver — amended

Verdict: the git common dir is right for worktrees and subfolders. The order and the reuse are wrong.

Evidence:
- No path → project function exists for the Catalog. `config.py:188` only loads it. `features/worktree.py:34-37` already runs `git rev-parse --git-common-dir`; reuse it.
- There are already three rules: `capture.resolve_project` (folder name), `normalize.project_from_cwd` (text after `/project/`, home → `"home"`), and the hook (`--show-toplevel` basename). A fourth function that the other three do not call makes it worse. `--project` in the hook must match what capture stores.
- Cost: 17 folders resolved in 0.01 s in total. Capture runs detached at SessionEnd, so cost does not matter. No session folder is gone today; the function still needs a path-text fallback and a timeout for that case.
- Home is not a git repository on this machine. If it ever becomes one, every folder under it resolves to the home repository.
- 138 memories come from 6 sessions started in the home folder. File activity does not name one project for any of them (0 of 7 home or Downloads sessions have 70% of file operations in one project).

What to change:
- Order: git main checkout (or the path itself) → Catalog entry whose `local_path` contains it → folder name. The Catalog name wins over the folder name; this also covers a renamed repository without an alias option.
- One function in one module, used by capture, `project_from_cwd`, the hook hint and `train`. Decide one value for "no project" (today `""`, `"home"` and `cicidi` all exist).
- Home-folder memories: clear `cicidi` to no project, keep a more specific label (`private-b`). Do not guess a project. Only 20 of them are preferences.

## 3. Step 2 selection — amended (a minimum score will not work; the query is too thin)

Evidence (two searches, project the-super-lab, active, top 30, 0.9 s start plus 0.1 s search):
- Score scale is 0 to 1: `(semantic + BM25 + entity) / max_possible`, and the divisor changes with the query (`mem0/utils/scoring.py:68-81`). Scores are not comparable between queries.
- Query from the feature (name + description + goal): top score 0.888, tenth 0.849, thirtieth 0.808. English paraphrase: 0.888, 0.862, 0.835. The whole top 30 sits in a band of 0.08. No fixed threshold separates useful from not.
- The two wordings share 5 of the top 10 and 14 of the top 30. Half the block depends on phrasing.
- The active feature has an empty `goal` and `approach`. The query is 117 characters, 17 of them Chinese. The embedder is `BAAI/bge-small-en-v1.5`, English only (`mem0_client.py:54`).
- Types: 1225 lesson, 1081 convention, 302 preference, 5 decision, plus stray spellings (`decision_point`, `decision-point`, `pitfall`, `workaround`). The top 10 held 6 to 8 lessons and no preference.
- `score` (curator) runs 0 to 437, is missing on 960 memories and is 0 on about 40% of the rest. `use_count` is above 20 on 1150 memories, because every search hit counts as a use. `provenance` is `agent` on all 2622. `updated_at` differs from `created_at` on 2225, for the same reason. None of these fields measures quality.
- `build_snapshot` searches with use tracking on (`inject.py:37-41`). A daily refresh would bump the ten injected memories every day, so they never go stale and their score climbs.
- Top-10 hits average 254 to 315 characters. Ten is 2.5 to 3.2 KB, more than the whole file today (2246 bytes), loaded in every session and every subagent.

What to change:
- Rank by search score, take the top N, drop a hit whose vector is within cosine 0.90 of one already chosen, then group by type for display only. Do not sort by type before the cut, or lessons never appear.
- No fixed minimum score in the first version. Show the score in the dry run and let the owner mark each line useful or not; pick a cut-off from that.
- Build the query from more than the feature text: the wayfinder `last_action` and open ticket titles that the SessionStart hook already reads. Run the dry run with two wordings and show both.
- Call search with `track_use=False`. Ignore `score`, `use_count` and `provenance`. Use `state` active and `created_at` for the date.
- Start with five lines, each cut to about 160 characters, under a heading that says these are notes from earlier sessions and may be out of date. Everything in `CLAUDE.local.md` is read as an instruction.

## 4. Step 3 — refuted as designed (unlocked writers, wrong file for the-super-lab)

Evidence:
- Every writer reads the whole file, edits in memory and calls `write_text`: `inject_feature` plus the rules block (`adapters/claude.py:392-402`, markers `COWORKER:RULES`), `inject.py:81-97`, `wrong_history`, `coworker init` (`cli.py:286`), the dashboard refresh (`dashboard/app.py:437-443`). No lock, no temporary file, no backup (QUES-P). `features/worktree.py:109-111` copies the file into each new worktree.
- `feature activate` writes the file and would start the detached refresh at the same moment. The refresh takes about 1 s. If it read the file before searching, it overwrites what `activate` wrote. `write_text` truncates in place, so a session starting then can load half a file.
- The memory marker is keyed by name (`MEMORY:{project}`). Old blocks stay: `~/CLAUDE.local.md` still has a `MEMORY:walter-worker` block that says "No stored memories yet".
- A refresh started from SessionStart lands after the session has loaded the file. It serves the next session. File age cannot be read from mtime, because other writers touch the file.
- The detached refresh needs `DEEPSEEK_API_KEY` only to build the client (`mem0_client.py:79-81`) and needs the Qdrant server URL. Without the URL it opens the embedded store and a capture running then saves nothing (QUES-K).
- the-super-lab's file is hand-written by the owner outside the markers and still carries the legacy `INITIATIVE:` marker.

What to change:
- Write the block to its own file (for example `.coworker/memory-context.md` in the project) with one writer, a temporary file and `os.replace`. Bring it into the session with one fixed line in `CLAUDE.local.md`, or through the `additionalContext` the SessionStart hook already returns. The second way writes no instruction file at all and takes effect in the same session. Confidence about 75%; check the import behaviour first.
- If the block must live in `CLAUDE.local.md`: one shared helper for all writers, with a lock file, a re-read under the lock, and atomic replace. One fixed marker `MEMORY START/END`, removed on deactivate.
- Cut the daily refresh from SessionStart. Refresh on activate and by hand. Add it later with a stamp inside the block if the owner misses it.
- Write only when `git check-ignore CLAUDE.local.md` passes (true today for the-super-lab and walter-worker).

## 5. Order and size — amended

- Step 2's dry run does not need the relabel. The-super-lab already has 1263 correct labels; the relabel adds 123. Build the dry run first as one small read-only pull request and show it. If the owner finds the lines useless, steps 1 and 3 change shape.
- Then the relabel, limited as in section 1. Then the writer, as in section 4.
- Cut: the general resolver-driven relabel of every memory, the `--alias` option (25 memories; the Catalog-first order covers it), the daily SessionStart refresh, the `feature show` listing and the change log (the block file is the listing).
- Keep but expect little: storing the feature name at capture. Only 50 of 2622 memories come from a session that had a feature, so there is nothing to backfill.

## 6. What the proposal missed

- A wrong line cannot be removed: there is no command to delete a memory or mark one stale by hand (QUES-D). Add `memory forget <id>` or an exclude list before anything runs by itself, and print each line's id in the dry run.
- Cross-project leak: the feature lists walter-worker and the-super-lab, so walter-worker notes go into the-super-lab's file. "Preferences with no project" pulls in notes captured in home sessions on unrelated subjects.
- Retiring the home block: `memory refresh` also writes the wrong-history block into `~/CLAUDE.local.md` (`cli_memory.py:436-440`). The dashboard counts the home block (`queries_memory_roi.py:116-124`) and has its own refresh endpoint. PRD-E names the home file, so the PRD changes too and the change needs a decision record.
- QUES-F and QUES-P stay open and get worse with a per-project target: the wrong-history path is relative to the current folder.
- Two channels already exist: the SessionStart hint to run `coworker memory search`, and Claude Code's own project memory file. State which one this block replaces.
- The store is shaped by per-turn capture before PR #22: 2220 of 2622 memories were created in November. Relevance is limited by that, more than by the label.
