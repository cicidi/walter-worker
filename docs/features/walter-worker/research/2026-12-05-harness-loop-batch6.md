# Research: harness loop, batch 6 (uninstall leaves MCP servers; the record is written in place; lint on tests)

Date: 2026-12-05. Written before any change, for an adversarial review (global CLAUDE.md section 0.5).

## 1. Uninstall leaves the MCP servers coworker added

- `coworker sync` writes MCP servers into four files on this machine and records what it
  wrote in `~/.coworker/mcp-managed.json` (keys: `~/.claude.json`, `~/.gemini/settings.json`,
  `~/.config/opencode/config.json`, one project `.mcp.json`; five servers each).
- `setup/uninstall.sh` removes files from the manifest, hook entries and emptied folders.
  `grep -n -i mcp setup/uninstall.sh` finds nothing. After an uninstall the five servers
  stay in every file, and one of them (`memory-graph`) starts a `coworker` command that is
  then gone. The record file stays too.
- Found by the batch-4 review; not fixed there.

**Proposed.** A new pass in `uninstall.sh`, after the hook pass, in the same inline-Python
style as the other passes (the script does not import the `coworker` package):

- Read `~/.coworker/mcp-managed.json`. For each recorded file that exists and holds a JSON
  object with a `mcpServers` object: remove each server whose entry still equals what was
  recorded (same rule as `_sync_mcp` in `adapters/claude.py`: an entry the user edited is theirs).
- A file that does not parse is left untouched and named in the output
  (`~/.claude.json` is rewritten by Claude Code about once a minute).
- Before writing, copy the file into the uninstall backup folder (mode 600).
  Write through a temp file and `os.replace`, keep the permission bits, write through a symlink.
- Remove the record file when every target was handled.
- OpenCode stores servers under the key `mcp`, not `mcpServers`: check `adapters/opencode.py`
  for the shape it records, and apply the same rule to that key.

## 2. The record file is written in place

`_save_managed_mcp` ends with `path.write_text(...)`. A crash in the middle leaves an empty or
half-written record; `_load_managed_mcp` then returns `{}` and the next sync can no longer
tell which servers are ours, so a retired server stays for ever. Proposed: temp file in the
same folder and `os.replace`, as `_write_json_atomic` does, without its backup step (the
record is not user configuration).

## 3. Lint on tests

- `ruff check src` passes. `ruff check tests`: 73 findings — 53 unused imports, 6 unused
  variables, 4 + 3 + 2 style findings, 3 redefinitions, 2 f-strings without placeholders.
- CI (`.github/workflows/ci.yml`) has four jobs: test, bats, shellcheck, wheel-smoke. None
  runs ruff, so the count only grows. There is no `[tool.ruff]` section; the defaults apply.

**Proposed.** `ruff check tests --fix` (safe fixes only), fix the rest by hand, and add one
CI step `ruff check src tests` so it stays at zero. Run the whole suite before and after.

## Risks to check

- Uninstall writes `~/.claude.json`. Is the rule above enough? What if the record lists a
  file inside a project that is checked in?
- Is the uninstall backup folder always created (today only when `settings.json` exists)?
- `--restore-pristine`: does the order of passes matter?
- An unused import in a test can be a pytest fixture imported for its side effect; removing
  it breaks the test without a lint error. The three `F811` findings in
  `tests/analytics/test_e2e_setup.py` look like exactly that.
- Does adding ruff to CI need a pinned version, so a new ruff release does not break master?
- Not in this batch: which config file OpenCode reads in a project (needs the OpenCode docs).

## Outcome (after the adversarial review)

The review is in `2026-12-05-harness-loop-batch6-advocate.md`. What changed:

- **Part 1 is not built.** Two things in the proposal were wrong. `memory-graph` runs
  `python3 -m coworker.memory.mcp_server` and uninstall never removes the package, so the
  server keeps working. And the record lists every server in `coworker.yaml`, including the
  ones the owner configured there (`discord`, `github`, `slack`, `telegram`): removing "what
  coworker wrote" removes the owner's own servers from four files. Whether uninstall should
  do that is the owner's decision. The review's rules for building it (backup folder that
  may not exist, backup names that collide, tracked project files, parse failures) are in
  the advocate report for when it is built.
- **Part 2 built, with two neighbours.** `_save_managed_mcp` writes through a temp file and
  a rename, mode 0600 (an entry can carry `env` values). The Gemini adapter saved the record
  before the file write; it now saves it after, as the Claude and OpenCode adapters do.
  `uninstall.sh` rewrote `settings.json` in place in its hook pass; it now writes a temp file
  and renames it, keeping the permission bits.
- **Part 3 built.** 60 findings fixed by `ruff --fix`, 11 by hand, `import anthropic` kept
  with a `noqa` (it probes for the SDK). New CI job `lint`: `ruff==0.15.21`, `ruff check src tests`.
- **Found on the way.** The review asked for `assert r.returncode == 0` in
  `tests/python/test_correction_detector.py`. It failed: the test pointed at a script path
  one folder too high (`parents[3]`), so the hook never ran. Three tests passed because
  "no trace file" is also what a missing script produces, and the fourth was marked
  `xfail` with the reason "test harness issue". The payload was also wrapped in `data`,
  which the hook does not read. With the path and the payload fixed, all four pass and the
  `xfail` mark is gone.

Checked: each of the four new tests fails on a copy of the branch without the fix.
