# Deletion List — 2026-09-25

> **Historical.** Kept for its reasons and its history. What holds today is specified in [walter-worker](../prd/walter-worker-prd.md).

> `[DelList]` — over-engineered subsystems, rarely-used features, and code with
> no path from any entry point. Nothing here is deleted yet; this is the list to
> rule on.

**Goal:** a small, sharp, publishable coworker. Every entry below was found by
tracing callers, not by reading and guessing.

**Decision rule** (the one already set for this cleanup):

- Dead **and** unrelated to the self-evolving-agent vision → **delete**
- Dead **but** vision-relevant → **fix**, do not delete
- Duplicate / superseded → **merge**, keep the live one

"Dead" here means: no import, no CLI registration, no hook, no config entry.
Each entry names the evidence that established it.

---

## A. Delete — dead and not on the loop

### A1. `src/coworker/memory/errors.py` — 61 lines — **DONE** (`0172480`)

Error-code registry ("spec §9"). Referenced by nothing: no import, no config, no
hook. The only file naming it was the generated `SOURCES.txt`. `tests/python/
test_errors.py` covered the registry and nothing else, and went with it.

*Confidence: high.* Vision relevance: none — it is scaffolding for a spec, not a
stage of the loop.

**One thing found after this entry was written, worth recording rather than
burying:** spec §9 does call for an error-code registry ("reuse the QA `E0xx`
style registry, namespaced `MEM_E0xx`… Exact table → impl"). So the module was
not invented — it implemented that line. It was deleted anyway, on the grounds
that a vocabulary nobody raises is not error handling, and that the spec's own
"Exact table → impl" leaves the table to the implementation. That does leave
§9's sentence unmatched. The spec was not edited: it is the authoritative
statement of intent, and per the doc standard a human rules on code/spec
conflicts. Reverse with `git revert` if the registry was meant to be adopted
rather than dropped.

### A2. `build/` and `src/walter_worker.egg-info/` — **DONE**

Both were local build artifacts, already gitignored — working-copy cleanup
rather than a repo change. 768 KB removed. Verified afterwards that
`import coworker` and `coworker --help` still work: the editable install keeps
its metadata in site-packages (`walter_worker-0.1.0.dist-info`), so the
`egg-info` in the source tree was a leftover, not what the install reads.

One caveat on the diagnosis, because the obvious reading is wrong: running
`python -m build` inside the checkout fails with `No module named
build.__main__; 'build' is a package`, which looks like `build/` shadowing the
PyPI tool. It is not. `build/` has no `__init__.py`, so it resolves only as a
namespace package, and `import build` in that interpreter reports
`__file__ = None` — the `build` tool is simply not installed in that venv
(CI installs it explicitly before its wheel step). The local directory only
makes the error message point somewhere misleading.

So: delete it for tidiness, not because it breaks anything.

*Confidence: high — corrected after checking; the first reading of this was wrong.*

---

## B. Fix — dead but vision-central

These are the ones the standing rule says to repair rather than remove. They are
listed first in priority because they are the difference between a memory that
evolves and a memory that only accumulates.

### B1. `coworker/autoworker/` + `cli_autoworker.py` — the loop's driver — **DONE**

~35 KB: `engine.py` (spawns Claude SDK agents that "autonomously investigate and
fix"), `rules.py`, `state.py`, plus a complete CLI registering `find-issues run`
and `run --loop`.

**It is commented out.** `cli.py:37` and `cli.py:1265` both carry
`# ... TODO: not yet implemented`, which is stale — it *is* implemented.

The known blocker was a 120 s pytest timeout inside `find-issues`, which the
wrong-history entry of 2026-07-28 records as fixed. The fix is present
(`cli_autoworker.py:96`, `timeout=600`), and the command is still disabled — so
whatever held it back has since been resolved, or was something else that was
never written down.

This is the highest-value entry on the list: it is the self-evolving loop's
actual executor. Re-enabling it is a **runtime behaviour change that spends
money** (it spawns agents in a loop for up to `--max-hours`).

**The agent spawn could not work as written — now fixed.** Checked against the
installed CLI rather than assumed:

    engine.py:38   claude agent --prompt P --work-dir D --timeout N \
                                --output-format json

- There is no `agent` subcommand. `claude --help` lists agents, attach, auth,
  auto-mode, doctor, gateway, import, install, logs, mcp, plugin, project,
  respawn, rm — no `agent`. `--agent` is an *option*, not a command.
- `--work-dir` and `--timeout` do not exist as flags at all.
- `--output-format json` is documented as working "only with `--print`".

So the call failed and was swallowed (`except Exception: pass`), and it fell
through to a plain `LLMClient.chat` with **no tools** returning
**`success: True`**. A live run of the old code came back with "Hi! Did you
mean to type something else? What can I help you with?" as a successful agent
session. The loop would run, report rounds, and be structurally incapable of
investigating or fixing anything, while looking like it worked — in the one
component whose whole value is taking real action.

**Both are fixed** (`17ca51c`… `engine.py`): the argv is now `claude -p
"<prompt>" --output-format json` with the directory and timeout on
`subprocess.run`, and the toolless fallback is gone — a failed spawn now
returns `success: False` and names the reason. `tests/python/test_autoworker_engine.py`
covers both; there was no test for this module before.

**Registered — `run` and `find-issues` are reachable again.** Nothing about
that makes them run on their own; both are only entered when typed. `run
--loop` spawns agent sessions that modify the repository for up to
`--max-hours`, defaulting to 12, and the loop around the spawn is not
unit-tested and cannot be verified without running autonomous agents against a
real repository — so the first invocation is worth watching. The spawn itself
is covered by `tests/python/test_autoworker_engine.py`.

Packaging checked, because CI's wheel step runs `coworker --help` and this
adds an import to it: `coworker/cli_autoworker.py` and the three
`coworker/autoworker/*.py` modules are all in the built wheel, and `coworker
--help` plus `coworker run --help` both exit 0 from a clean venv with only the
wheel installed.

Also verified, so the entry is accurate: the CLI registers cleanly and both
commands show correct help, and the earlier 120 s pytest timeout really was
fixed (`cli_autoworker.py:96` now uses 600).

*Confidence: high — the CLI was inspected directly and the fix is tested.*

### B2. `memory/capture.py` — the loop's first stage — **DONE**

`process_session_end` is callable as `coworker memory capture`, reading the same
flat stdin payload the hooks get, and **setup/install.sh registers it on the
Stop hook**. Verified end to end: a transcript in, a lesson stored in mem0 out,
and `coworker sync` preserves the hook entry rather than dropping it.

Two guards came out of running it under a hook that fires every session:

- Without an API key it exits 0 silently. An unconfigured machine is a state,
  not an error, and repeating that at the user after every session is noise.
  A genuine failure still exits non-zero and says why.
- `process_turn`, the per-PostToolUse half, stays unwired. It costs an LLM call
  per *tool call*, which is a different order of magnitude; it should wait until
  session-end capture has been watched working.

Cost, now accepted rather than assumed: one LLM call per session.

The rest of this entry stands as the reason it was unreachable:

`process_turn` (per PostToolUse) and `process_session_end` (per Stop) are
complete and tested. **Zero production callers.** Neither hook calls them.

The design doc is explicit about the intended wiring
(`design/memory-platform-design.md:89`):

> `coworker memory sync` | PostToolUse / SubagentStop → LLM extraction → `mem0.add`

…and line 320 puts reconciliation on Stop. But `coworker memory sync` already
exists and means something else entirely — "re-sync Graphify skeleton into the
memory graph". The name the design reserved was taken by an unrelated command,
which is the likeliest reason the wiring never happened.

*Confidence: high.* Note the cost: PostToolUse fires on **every tool call**, so
wiring `process_turn` there means an LLM call per tool call. That is a design
decision about spend, not a bug fix.

### B3. `engine.reconcile()` — a stub standing where the real code should be — **DONE**

`engine.py:164` returns `0` unconditionally, with the comment *"For now, just
note the gap — full re-extraction needs LLM"*. Meanwhile
`capture.process_session_end` **is** the full re-extraction, implemented and
unused. So the stub and the real thing coexist, neither called.

Per the merge rule: keep `capture.process_session_end`, and either delete the
stub or have it delegate.

*Confidence: high.*

### B4. `memory/metrics.py` — 118 lines, the "is it actually improving?" gauge — **DONE**

"Collects effectiveness and safety metrics to track whether the agent is
actually getting 'smarter over time.'" Exposes `record_session_metrics`,
`compute_evolution_score`, `get_metrics_report`. Nothing calls any of them; the
single mention in `cli_memory.py` is a comment explaining a removed command.

An evolution loop with no instrument cannot tell whether it is evolving. But it
is also the piece most likely to be premature — measuring before the loop runs
produces numbers nobody acts on.

*Confidence: high on deadness; the sequencing call is a judgement.*

---

## C. Over-engineered or rarely used — candidates, not conclusions

### C1. `_sync_mcp` is union-only — **DONE**

`adapters/claude.py:97` merges by name and never removes. The comment makes the
intent explicit: refusing to delete entries the user may have added is the safe
direction. That is correct as a default and wrong as a permanent limit — a
server that has been retired from `coworker.yaml` lives in `~/.claude.json`
forever, which is the `[MCPPrune]` gap.

**Resolved by a managed-vs-user distinction**, without a flag. Each adapter
records what it wrote, keyed by the file it wrote it into, and prunes only
entries that are still byte-for-byte what it wrote and are no longer produced.
Anything the user added, or has since edited, is never touched. Implemented for
all three adapters at once, because opencode was not union-only at all — it
assigned the map outright and deleted every server the user had added, on every
sync. Its test asserted that replacement, and is inverted with the reasoning.

### C2. Two evolution scores, disagreeing — **DONE**

`evolution_score` and `skill_reuse_rate` are each computed twice, differently,
from different sources. Both surfaces are live, so the dashboard and
`coworker memory metrics` report different numbers under the same names.

| | Dashboard (`dashboard/queries_evolution.py:56`) | `memory/metrics.py:65` |
|---|---|---|
| Inputs | analytics.db: distinct sessions that called the `Skill` tool ÷ all sessions; count of `active` skills | mean of the last 10 recorded `skill_reuse_rate` values |
| Formula | `reuse*40 + active_skills*5 + 30` | `reuse*30 + first_pass*25 + memory_hit*25 + (1-correction)*15 + no_trips*5` |
| Floor | **30** — an agent that has done nothing scores 30/100 | 0 |

Three consequences worth separating:

1. `skill_reuse_rate` means *any* `Skill` tool call in the dashboard, but the
   spec (§7, line 365) defines it as the fraction of sessions invoking an
   **auto-created** skill. The dashboard overstates it, and cannot compute the
   spec's version from `tool_calls` alone — that needs the provenance the
   skills table already carries.
2. `+ active_skills * 5` rewards *how many* skills exist, not whether the agent
   got better; ten unused skills raise the score by 50.
3. The +30 base means the dashboard can never show 0, so a fresh install reads
   as 30% evolved.

**Fixed the part that was not a judgement call**: neither score can now be
non-zero without data. The dashboard's unconditional `+30` is gone, so an empty
database reads 0 rather than 30, and its skill term is capped at the session
count so ten unused skills no longer add 50 points. `metrics.py` returns 0 when
nothing has been recorded, instead of paying out for the *absence* of
corrections and circuit trips — which is how an untouched machine scored 20
while a struggling agent scored 18.

**Merged, on the spec's own words.** The spec settles which source is
canonical — §7: "Collection: logged to analytics.db per session ... Exact
formulas + dashboard -> impl detail, not spec." analytics.db is therefore the
source, which is what the dashboard reads and what `metrics.py`'s separate JSON
store was not.

`evolution_inputs()` is now the one place that reads the score's inputs, and
`compute_evolution_score()` delegates to the dashboard's computation. Verified
on a database with one session and one agent skill: both surfaces report 25 and
agree. This also fixed `coworker memory metrics` reporting 0 for ever — its
store had no writer at all.

`skills` are read from ~/.coworker/skills/*/usage.json rather than the DB
table, because that is where an auto-created skill's provenance and state live.
The cap added above means that directory can no longer inflate the score on its
own: six agent skills with an empty database scored 60 before and scores 0 now.

**Still dressing, not scored**: `record_session_metrics` and the seven-series
table in `metrics.py` have no writer and no longer affect the score. Removing
them is a cleanup, not a fix, and they are the only record of the per-metric
shape the spec's table describes.

### C3. Documented-but-absent commands — **DONE**

`coworker knowledge` was the last one and is now implemented (see D). The scan
that found it — fenced code blocks only, comments skipped — now runs as
`test_all_skill_code_refs_resolve_in_cli` and reports nothing else across every
shipped skill.

*Confidence: high; this class is now guarded.*

---

## D. Fixed during this cleanup (for the record)

| Commit | What |
|---|---|
| `99c6442` | `docs/features/*/raw/` untracked — 166 files, 4.2 MB, incl. a vendored third-party toolkit with no licence |
| `663d189` | mem0 tests skip on a missing `[memory]` extra instead of erroring (3 failures + 47 errors) |
| `3fed5ef` | `on-correction.py` registered on install — the correction detector ran on one machine only |
| `640d173` | `/home/cicidi` removed from three shipped files |
| `056a912` | install works without `md5sum` — it exited 127 on macOS, which it claims to support |
| `170f530` | the two skills the global template invokes are shipped again |
| `072b4a4` | install no longer registers a gitignored OpenCode plugin path; template no longer ships the author's project names |
| `9ad28ac` | `coworker knowledge summarize`/`analyze` implemented (+ 3 defects in the module behind them) |
| `6da17ab` | guard: skill code blocks can no longer reference a nonexistent command |
| `f90a35b` | this list |
| `be50f63` | `state-update` wrote state files into the cwd, not the project root |
| `172bde3` | `record_session_metrics` docstring named keys that do not exist; `engine.reconcile` stub now delegates to the real implementation; `coworker memory metrics` added |
| `0172480` | A1 + A2 of this list |

---

## Suggested order

1. ~~**A2** — delete the build artifacts~~ — **done**
2. ~~**B3** — the stub delegates to the real implementation~~ — **done**
3. ~~**B4** — expose the evolution metrics~~ — **done** (`coworker memory metrics`)
4. ~~**A1** — delete the unused error registry~~ — **done**
5. ~~**B2** — capture, then the agent loop~~ — **done**, wired to Stop with the
   spend explicitly accepted.
6. **B1** — re-enable the autoworker CLI.
7. **C1** — decide `[MCPPrune]`'s shape.
8. **C2** — rule on which evolution score is authoritative.

B1 spawns agents in a loop for up to `--max-hours`, so it is the one remaining
entry that spends real money per invocation. C1 and C2 are product decisions —
neither is a defect to fix, and both need a ruling rather than a patch.
