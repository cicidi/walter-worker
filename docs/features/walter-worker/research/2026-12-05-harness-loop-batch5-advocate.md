# Advocate report: harness loop, batch 5 (memory pointer in the SessionStart hook)

Date: 2026-12-05. Reviews `2026-12-05-harness-loop-batch5.md`. Nothing was changed.
Overall: the gap is real, but the proposed sentence points at the wrong command and has no way to show it worked. Amend before building.

## 1. "Nothing reads the memory back" — amended

- No hook reads it. `on-user-prompt.sh`, `on-correction.py` and `templates/global_claude_md.py` contain no word of memory, mem0, recall or graph (grep, 0 hits).
- No ARD rejects or defines automatic recall. The decision history has ARD-A to ARD-H only; none mentions recall, refresh or session start. `memory-platform-design.md:93` states the gap as a fact: "Nothing runs `refresh` at session start". Line 139: the MCP server "is not specified here". PRD-C and PRD-E (`memory-platform-prd.md:44,46`) only require that the commands exist.
- Wrong: "no instruction anywhere". `autoworker/engine.py:356-357` tells auto-worker runs to run `coworker memory search` first. `memory/validate.py:132` does the same for its A/B test. The `memory` skill description and three `memory-graph` MCP tools are already loaded in sessions (they are in this review session's tool list).
- Wrong evidence: `graph_queries`. Nothing in `src` writes that table (`db.py:150` creates it, `repair.py:28` lists it). It has 0 rows now. It proves nothing.
- Wrong count: `analytics.db` `tool_calls` holds 55 recall calls in 9 of 264 sessions, 2026-07-26 to 2026-11-26 (39 Bash, 16 MCP), using the dashboard filter in `queries_memory_roi.py:29-30`. Low, not zero. Some are probably tests of the command itself; not separated.
- Change: correct the research doc. Say "about 3% of sessions", drop `graph_queries`, name the existing pointers.

## 2. The proposed sentence — amended

- A passive pointer already exists twice (skill description, MCP tools) and got 3% use. A third one needs a sharper trigger. "Before asking the user for background" rarely happens.
- `coworker memory query` is a poor target for an agent:
  - It has no project filter (`cli_memory.py:162-168`). "Background on this project" returns notes from every project, with no project column. That is the same cross-project fault the proposal uses to reject `refresh`.
  - It cuts each memory to 120 characters (`cli_memory.py:233`). Test output ended "then apply the fix — ra".
  - Default `--top-k 50`, budget 2000 tokens per side: up to about 4000 tokens per call. `--mode both` is already the default; `--top-k 10` is needed.
  - It fails silently. Tested with `DEEPSEEK_API_KEY` removed, and with `COWORKER_QDRANT_URL` on a dead port: exit 0 in 1.1 s, "Graph: 3 | Vector: 0", three unrelated code nodes (`TestShow`, `TestSync`). The agent will read that as "no memories". No hang.
  - The key is required only to build the client (`mem0_client.py:79-81`); search itself is local.
- `coworker memory search QUERY --project P --limit 10` (`cli_memory.py:382-395`) has the project filter and exits non-zero with "mem0 unavailable". The auto-worker already uses it. Prefer it. First check that `--project` values match what capture stores.
- Quoting: no single quote, and skip the double quotes too; the hook already writes `coworker feature start <name>` bare.
- Condition: `graph.json` only proves the graph half, which is code nodes. Lessons live in the vector store. Do not probe it in the hook. Use `graph.json` exists and `shutil.which("coworker")`, resolved from `HOME`.
- Change: point at `memory search --project`, tie the trigger to "before work in an area this session has not touched, or before repeating a fix", and add "hits may be stale; check against the code".
- Change: add a success measure. The dashboard recall filter already counts these calls. If recall stays near 3% after about 20 sessions, remove the sentence.

## 3. Does the query write? — confirmed, it does

- `query.py:59-61` calls `mem0_client.search` without `track_use`; the default is `True` (`mem0_client.py:188`). Every returned hit gets `use_count + 1` and a new `last_used` (`mem0_client.py:224-234`).
- With `--top-k 50` and `--min-score 0.3`, one loose query marks up to 50 memories as used. The curator marks memories stale after 30 unused days (`memory-platform-design.md:80`). Routine pointer-driven queries will keep weak memories alive.
- It does not write `graph_queries` or the audit log (no such code in `query.py`).
- Read-only or sandboxed session: it does not crash. Errors are swallowed (`cli_memory.py:193-194`, `query.py:62-63`, `mem0_client.py:239-241`) and it falls back to graph-only, exit 0. Not tested inside a real sandbox.
- Note: this review ran the requested test query once. It bumped the use count on 3 memories.
- Change: accept the write as intended (design line 72 says searching counts as use), but keep `--limit`/`--top-k` at 10 in the sentence.

## 4. The stale block in `~/CLAUDE.local.md` — refuted as a harm

- Lines 43-45 are HTML comments: `<!-- MEMORY:walter-worker START -->`, `<!-- No stored memories yet -->`, END.
- Claude Code does not pass them to the model. This review session's injected copy of the file shows the wrong-history rules and not that line.
- Do not "fix" it by running `coworker memory refresh`. From any folder but walter-worker it replaces the live wrong-history rules (lines 32-41) with "No wrong-history entries yet" (`memory-platform-design.md:93`, QUES-F line 175), without a backup (QUES-P).
- Change: none. Leaving it is right. It is a private file outside the repo.

## 5. Tests and install — amended

- No bats test pins the whole output. All ten cases in `tests/hooks/on-session-start.bats` use substring matches. None breaks: `setup()` points `HOME` at a temp folder, so `graph.json` is absent.
- That also means no coverage. Add two cases: `graph.json` present gives the sentence; absent gives none. If the condition checks `coworker` on PATH, the first case needs a stub on `PATH`.
- The new text must not contain "todo.md" or "Where the last session stopped" (`on-session-start.bats:70-75`).
- `tests/setup/test_install.bats:560-568` checks registration only. Not affected.
- Install: `setup/install.sh:623-629` copies `hooks/*.sh` and `*.py` to `~/.coworker/analytics/hooks/`; line 704 registers SessionStart. The installed copy equals the source today (diff clean, written 12:08). `pip install -e .` does not copy it. Re-run the installer, then pipe a payload into the installed copy to verify.

## 6. Simpler or better fixes the proposal missed

- Use `memory search --project` instead of `query` (see 2). One word changes; the failure becomes loud.
- Fix the reader's view first: drop the 120-character cut and show the project when stdout is not a terminal. Small, and it helps the skill and the MCP path too.
- `~/.coworker/memory/MEMORY.md` already exists: the curator's export, grouped by project and type (1147 lines, 302 KB, written 2026-11-30). Reading one project section needs no model, no key, no vector store and writes nothing. The hook could name the file and section. Risk: a mem0 failure overwrites it empty (QUES-M); it is a week old at worst.
- `coworker memory validate` exists to measure whether recall helps (`validate.py:120-132`). Use it before judging "relevance unproven".
- Fix the `memory` skill instead of adding hook text: its Step 1 says "ask the user what to search for", which blocks self-initiated recall.

## Not verified

- Whether `--project` values in the vector store match folder or initiative names.
- How many of the 55 recall calls were real recall and not command tests.
- The claim that the block was last written 2026-08-02.
- Whether the upgrade command re-runs `install.sh` (skill description says so; code not read).
- The walter-worker repo's own rules for doc changes.
