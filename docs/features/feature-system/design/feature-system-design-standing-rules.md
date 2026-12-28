---
feature: feature-system
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Feature System — Design: the standing rules

This is a part of the [feature system design](feature-system-design.md). It meets the [PRD part on the standing rules](../prd/feature-system-prd-standing-rules.md). Clauses continue from the entry file, which ends at DSGN-K. Behavior was read from the code at commit `07fe388`, and the cases marked "reproduced" were run with scratch files on 2026-12-25.

## Design

### DSGN-L The rules file

This implements PRD-U. The code is `src/ww/rules.py`.

The rules are in `~/.ww/rules.yaml`, or in the file that the setting `hooks.rules_file` names. That setting can come from the user's settings file or from the environment variable `WW_RULES_FILE`, never from a project's file (core CLI [DSGN-K](../../core-cli/design/core-cli-design-settings.md)). No command creates the file, adds a rule to it or writes a comment into it (QUES-R). A missing file, an empty file, and a file without the key `rules` all mean that there are no rules.

The key `rules` holds a list. Each item has these fields:

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | A short name, used by the switch |
| `text` | yes | The sentence the session is given |
| `category` | no, default `habit` | Free text; the Rules page knows `safety`, `requirement` and `habit` |
| `enabled` | no, default off | Whether the rule is written into project folders |
| `evidence` | no | A note on why the rule exists |
| `added` | no | The date the rule was added, as text in quotes |

Other keys are ignored when the file is read. The file is checked as a whole (`load_rules`). These faults make it unusable: text that is not UTF-8 or not valid YAML, no list under `rules`, an item without an id or a text, a field of the wrong kind such as a date without quotes, and two rules with one id. Then no rule is written anywhere. An activation, a start of a feature and the Rules page say in one line which file and which rule is wrong; for bad YAML they name the line (QUES-O).

### DSGN-M The rules block

This implements PRD-V and PRD-W. The code is `build_rules_block` in `src/ww/rules.py` and `_apply_rules_block` in `src/ww/adapters/claude.py`.

The block stands between the lines `<!-- COWORKER:RULES START -->` and `<!-- COWORKER:RULES END -->`. It has the heading `## Standing Rules`, a line that asks the session to follow each rule, and one list item for each enabled rule in the order of the file: the category in bold square brackets, then the text, as in `- **[safety]** Stage files by explicit path.` The line always names `~/.ww/rules.yaml`, even when the setting names another file.

Activation (DSGN-D) applies the rules block in the same write as the feature's block:

| State of `CLAUDE.local.md` | At least one rule enabled | No rule enabled |
|---|---|---|
| Holds a complete rules block | The block is replaced in place | The block and the blank lines after it are removed |
| Holds no rules marker | The block is added at the end of the file | Nothing changes |
| Holds the START marker without the END marker | The rules part of the file stays as it is, and the command names the file and the missing marker | The same |

With at least one rule enabled, the command prints `injected N standing rule(s) into CLAUDE.local.md`. Outside the block only white space changes: the blank lines after the block are reduced to one, and the end of the file is trimmed to a single line break. The text of a rule is inserted as it stands, including any backslash.

Deactivating a feature leaves the rules block in the file, because the rules hold in every session (QUES-Q). `ww purge` removes it, and only when it has its END marker (install-and-uninstall [design](../../install-and-uninstall/design/install-and-uninstall-design.md)). A new worktree starts with a copy of the original checkout's `CLAUDE.local.md`, and so with its rules block. The activation that follows writes that block again.

Activation reads the rules file before it changes anything, so with a wrong rules file the folder keeps the feature it had. `ww feature start` reads it before it makes a worktree, and `activate --create` before it registers the name.

### DSGN-N The Rules page and the switch

This implements PRD-X and PRD-Y. The addresses, the header that every write request must carry, and who may reach the dashboard are in the [dashboard's design](../../ui/features/web-dashboard/design/web-dashboard-design.md) (its DSGN-C and DSGN-D). This clause says what the two requests do and what the page shows. The code is in `src/ww/dashboard/app.py` and `src/ww/dashboard/static/app/pages-rules.js`.

`GET /api/v2/rules` answers with the file's path, the number of rules, the number enabled, and every rule with its six fields in the order of the file.

`POST /api/v2/rules/<id>?enabled=true` (or `false`) sets the flag, saves the rules file, writes the folders (DSGN-O), and answers with the rule, with `synced`, the list of files it wrote, and with `skipped`, the files it left alone. The answer is 404 for an unknown id, 422 without a value for `enabled`, and 409 with one line that says why when the text cannot be changed safely, or when the rules file, the project catalog or a folder's `CLAUDE.local.md` cannot be read. All of these change nothing. `GET` answers 409 too when the rules file is wrong, and the page shows the line.

Saving changes the value of `enabled` in the text of the file and nothing else (`_switched` in `src/ww/rules.py`). The parser that reads the file also says where each value stands, so no second YAML library is needed. A rule without the key gets it as a new line, or, when the rule is written on one line, as a new item in that line. The changed text is read again before it is saved: when anything but the one flag differs, for example because two rules share the value through a YAML alias, nothing is saved and the answer is 409 with the request to change the file by hand.

A switch first works out every text it will write. Then it copies all those files, the rules file and each folder's `CLAUDE.local.md`, into one folder in `~/.ww/backups/` with the label `rules`, so that `ww restore rules` undoes the whole switch. Each save goes through a temporary file and a rename, so a reader never sees half a file; access rights and a link are kept, and so are the line endings in the rules file. When a file cannot be written, the answer is 409 with its name and that command, and the files after it are not written. Switching a rule to the value it already has saves nothing and still writes the folders.

The page shows how many rules are on, as "N of M", the path of the file, and the rules in the groups Safety, Requirements, Habits, and Other for any other category. A group without rules is not shown. After a switch it says "Written to N folders" beside the switch when at least one file changed, or "Not saved:" with the error; in that case the switch keeps its old position. It also says which folders a switch reaches, that the rules stay in a folder when its feature ends, that an edit made by hand waits for the next switch or activation, and that a session that is already open keeps its old rules until it is restarted. With no rules it says to add them to the file.

**What is never lost (PRD-AX).** A switch changes only the line of its rule in `rules.yaml`, after a backup. A `CLAUDE.local.md` with a start marker that has no end marker of its own is skipped, because nobody can say where the user's text begins: the answer to a switch lists it under `skipped`, the page shows it beside the switch, and an activation prints it. The activation still writes the feature's block, so the folder has its active feature. A lone start marker above a complete block counts too. `ww project sync` follows the same rule for its own block (core CLI DSGN-E). The text of a rule is inserted as it stands.

### DSGN-O The folders that take the rules

This implements PRD-Z. The code is `rules_blocks` in `src/ww/adapters/claude.py` and `checkouts` in `src/ww/features/worktree.py`.

After a switch, the block is written again in every folder that takes the rules. The folders looked at come from the project catalog. For a git checkout they are all the folders that `git worktree list` names, for any other folder that folder alone, and for a missing path none.

A folder takes the rules when its `CLAUDE.local.md` has the rules START marker or the START marker of a feature block, `FEATURE` or `WW-FEATURE`. The block is applied as in DSGN-M, and a file is written only when its text changes. The files are written one after another, as DSGN-N says. There is no lock: a session that writes the same file in the moment between the reading and the writing loses its change, and the backup does not hold it (inference from the code).

Four limits follow from this:

- A project that is not in the catalog gets a switch only at its next activation.
- A deactivated folder keeps its rules block and still gets switches. When every rule is switched off the block goes, and a later switch no longer reaches that folder until its next activation.
- A file whose only feature block has the old word `INITIATIVE` does not count as having a feature (reproduced). `ww upgrade` rewrites that word (DSGN-F).
- An edit made by hand in the rules file reaches a folder only at the next activation there, or with the next switch of any rule (QUES-R).

### DSGN-P Test isolation

This implements PRD-AB. Two fixtures in `tests/python/conftest.py` apply to every pytest test there: one points `WW_RULES_FILE` and the other the project catalog at the test's own temporary folder. The browser tests start the dashboard with a temporary home folder (`tests/browser/conftest.py`).

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether the rules should also be written for Gemini CLI; activation writes only `CLAUDE.local.md` | 人决定 | UNKNOWN; no document discusses it |
| Whether different projects should get different rules | 人决定 | UNKNOWN; no document discusses it |

## Drawbacks

A session that is already open keeps the rules it started with. A switch writes files in many projects in one request, and runs one `git worktree list` per catalog project, so it takes longer the more projects there are (inference from the code). When a file cannot be written, the folders before it have the new rules and those after it the old ones; the next switch or `ww restore rules` puts them right.

## Open Questions

The feature has one table of open questions, in the [entry file](feature-system-design.md#open-questions). QUES-M to QUES-S there are about the standing rules; all are answered and built.

## Reversibility

Switching a rule back writes the same folders again. Switching every rule off takes the block out of every folder a switch reaches. `ww restore rules` brings back the rules file and the folders' files as they were before the last switch.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Written from the code at `07fe388`, starting from the draft in walter-worker PR #141 |
| 0.2 | 2026-12-26 | DSGN-N: nothing is lost when the rules are written (PRD-AX) |
| 0.3 | 2026-12-26 | DSGN-M, DSGN-N: how a switch changes one line, when it refuses, and what is said of a missing end marker (IMPL-S) |
| 0.4 | 2026-12-26 | DSGN-L to DSGN-O: the rules are checked before anything changes, one backup for a whole switch, what the page says (IMPL-U) |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
