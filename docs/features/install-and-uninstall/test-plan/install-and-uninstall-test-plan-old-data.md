---
feature: install-and-uninstall
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Install and Uninstall — Test Plan: the data of an older install

This is a part of the [test plan](install-and-uninstall-test-plan.md). It tests the [PRD part](../prd/install-and-uninstall-prd-old-data.md) and the [design part](../design/install-and-uninstall-design-old-data.md) on the data of an older install. The automated cases are in `tests/python/test_old_layout.py`, each in a temporary home folder with invented old files. "Stays" means that an entry is in its old place and is named with the reason, as the design part says.

## Test Cases

| ID | Covers | Given | Expect | How it runs | Result |
|---|---|---|---|---|---|
| TST-FT | PRD-BF, PRD-BG | both old layouts, each alone, and neither | `ww project list` and `ww feature list` show every entry, each feature links its `context.md` and `sources.json`, paths that lead nowhere are carried over and named; with neither, nothing is written | `test_old_layout.py`, section "both layouts" | pass 2026-12-28 |
| TST-FU | PRD-BF | an entry that exists today with the same, with more and with other content; two old entries of one name, equal and different; names that are no file names or differ only in case; an entry of today that cannot be read | today's content is unchanged in every case, and the outcome is that of the table in DSGN-X | the same file, section "names and conflicts" | pass 2026-12-28 |
| TST-FV | PRD-BF | files that are damaged, empty, not UTF-8 or not readable; a key twice; one damaged entry among good ones; links in place of the files and folders; fields that today's form does not know | the good entries are converted, the others stay, every field that is not carried over is named, and no value is printed | the same file, section "damaged" | pass 2026-12-28 |
| TST-FW | PRD-BH | a run that is killed after each of its writes; a lock that is held, cannot be opened or is a link; a second run; a record or a catalog that another `ww` writes meanwhile; a full disk at the backup; `--dry-run` | the next run finishes with nothing lost or doubled; the second run changes no file; the other command's entry survives; one sentence and exit status 1, and nothing is emptied; nothing is changed; no file is written | the same file, section "interrupted and at the same time" | pass 2026-12-28 |
| TST-FX | PRD-BH | a converted folder, one converted twice, and 25 older backups | `ww restore` brings back the old files and `project.yaml` byte for byte; each run has its own backup; none is cleared away | the same file, section "the way back" | pass 2026-12-28 |
| TST-FY | PRD-BE | one old layout, the other, both, neither, and a converted folder | the check `old data` fails and names what is there and `ww migrate`; with neither, and after the conversion, it is skipped | the same file, section "ww check" | pass 2026-12-28 |

Not covered: real files of the older install, because none is at hand (QUES-P), and a power cut.

## Test Execution Order

Any order. The cases share no state.

## Expected Pass Threshold

Every case must pass on the system the work is done on, Linux or macOS (walter-worker ARD-N).

## Traceability

| Requirement | Cases |
|---|---|
| PRD-BE | TST-FY |
| PRD-BF | TST-FT, TST-FU, TST-FV |
| PRD-BG | TST-FT |
| PRD-BH | TST-FW, TST-FX |

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: TST-FT to TST-FY (cicidi/walter-worker#300) |
| 0.1.1 | 2026-12-28 | TST-FT to TST-FY pass; `ww migrate` also run once from the command line on an invented old folder |
| 0.2.0 | 2026-12-28 | TST-FU, TST-FW, TST-FX: the cases of a review; all pass |
