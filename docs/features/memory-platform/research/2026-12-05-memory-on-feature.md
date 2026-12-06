# Research: memory written into the project's CLAUDE.local.md when a feature is activated

Date: 2026-12-05. Written before any change, for an adversarial review (global CLAUDE.md section 0.5).

## What the owner asked for

2026-12-05, in their words: memory injection "和每次 feature create 有一点关系，可以不可以先
create feature 然后在后台搜索记忆，然后把有用信息放到 claude local md quietly". Asked with
options whether to build it, they chose: build it, and show the first result before it is
switched on.

Their earlier question: capturing is fine, but how do we judge that a memory has to do with
what is being worked on.

## What exists (measured on this machine today)

- The vector store holds 2622 memories: 1225 lessons, 1081 conventions, 302 preferences.
  2530 are `active`, 92 `stale`. Every one carries `project`, `type`, `topic`, `state`,
  `source_session`, `use_count`, `last_used`.
- `project` is `Path(cwd).name` of the session at capture (`memory/capture.py`,
  `resolve_project`), with the fallback `"walter-worker"`.
- **371 memories (14%) carry a label that is not a project.** Looked up through
  `source_session` in `analytics.db` (`sessions.cwd`; all 371 sessions are there):

  | Label now | Count | The session's folder belongs to |
  |---|---:|---|
  | `spec`, `docs`, `tests`, `site`, `spec-driven-development`, `html`, `style-samples`, `runs` | 123 | git repository the-super-lab (a subfolder) |
  | `raw` | 33 | 9 in git repository stock; 24 under `franklin`, which is not a git repository |
  | empty | 70 | deterministic-ai-agent 23, the old `ai-coworker` folder 18, omnigent 7, hackathon-video-gen 6, video-gen-initiative 5, mfangdai-video 3, mfangdai-ai-agent 1, home folder 7 |
  | `-home-cicidi-project-ai-coworker` | 7 | the old `ai-coworker` folder (the repository was renamed walter-worker) |
  | `unknown` | 6 | mfangdai-video 4, mfangdai-ai-agent 2 |
  | `cicidi`, `Downloads` | 132 | the home folder or Downloads: no project |

- One project alone has 1263 memories (the-super-lab). A project filter is a first sieve only.
- `coworker memory refresh` (design DSGN-E, `memory/inject.py`) builds a block of up to ten
  memories and writes it between `<!-- MEMORY:<project> START/END -->`. Its query is the
  fixed text "project context knowledge convention preference". Its target is the
  home-level `~/CLAUDE.local.md`. Nothing calls it.
- `coworker feature activate` already writes a block into the project's `CLAUDE.local.md`
  (`adapters/claude.py`, `inject_feature`). A feature has `name`, `description`, `goal`,
  `approach` and a list of `projects`.
- `sessions.feature` in `analytics.db` is filled for 85 of 451 sessions. Memories carry no
  feature.
- A project-filtered search takes about 1.3 seconds (model load).

## Proposed, in three steps (one pull request each)

**Step 1 — the project label is right.**
- One resolver, `project_for_path(path)`: the name of the git repository the path belongs to
  (through `git rev-parse --git-common-dir`, so a worktree and a subfolder give the main
  repository's name); else the Project Catalog entry (`~/.coworker/project.yaml`) whose
  `local_path` contains the path; else the folder name. The home folder and folders outside
  any project give `""` (no project), not the user's login name.
- `resolve_project` in capture uses it. The `"walter-worker"` fallback goes.
- `coworker memory relabel` (dry run unless `--apply`): for each memory, look up
  `source_session` → `sessions.cwd` → the resolver; print a table old label → new label;
  with `--apply`, first write every (id, old label) to a file under `~/.coworker/backups/`,
  then set the new label. A renamed repository is handled by one explicit alias table in
  the command's options (`--alias ai-coworker=walter-worker`), not guessed.
- On this machine: run the dry run, record the table, apply.

**Step 2 — pick the memories for a feature (shown to the owner first).**
- `coworker memory refresh --feature <name> [--project-dir DIR] [--dry-run]`.
- Query: the feature's name, description and goal. Scope: `project` in the feature's
  project list (or the project of DIR), plus memories of type `preference` with no project.
  `state` active only. A minimum score; at most ten; conventions, decisions and preferences
  before lessons.
- Output: a block `<!-- MEMORY:<feature> START -->` … `END` for the project's
  `CLAUDE.local.md`, each line with its type and date. `--dry-run` prints it and writes nothing.
- The owner sees the dry run for the active feature of the-super-lab and says yes or no.

**Step 3 — it runs by itself (only after the owner's yes).**
- `feature activate` / `start` starts the refresh detached, so the command does not wait.
- The SessionStart hook starts a detached refresh when the block is older than a day.
- Capture stores the active feature's name with each memory, so later the tie between a
  memory and a feature is recorded, not guessed.
- `coworker feature show` lists what is injected; each change is logged.
- DSGN-E in the design document is rewritten to say this; the home-level block is retired.

## Risks to check

- Changing `project` on 240 stored memories: is there another reader of the old labels
  (the curator, `~/.coworker/memory/MEMORY.md`, the dashboard, `memory validate`)? Does
  mem0's `update` keep the vector and the other fields? Is a payload-only write available?
- Duplicates: after relabelling, do two memories of the same content end up in one project?
- The resolver runs `git` in capture (a hook path): cost, and behaviour when the folder is gone.
- "No project" memories (132 from the home folder): leave the label, or clear it?
- Step 2 score threshold: what does the store return as score, and on what scale?
- A wrong memory written quietly into every session: how is it seen and removed?
- The project's `CLAUDE.local.md` is rewritten by `feature activate` and by the Rules page:
  do three writers of one file collide (the same question as memory-platform QUES-F)?
- the-super-lab limits AI edits under `docs/`; `CLAUDE.local.md` is not under `docs/`. Any
  other project rule that forbids a tool writing that file?

## Outcome (after the adversarial review)

The review is in `2026-12-05-memory-on-feature-advocate.md`. It changed the plan:

- **Order reversed.** The read-only preview is built first, so the owner can judge
  relevance before anything is stored or rewritten. the-super-lab already has 1263 correct
  labels; the relabel would add 123.
- **The relabel rule in this proposal is wrong as a general rule.** The 2622 memories come
  from 70 sessions, and a session has one folder. Applied to every memory, the lookup would
  change about 706 labels, among them 269 `walter-worker` → `.claude`. A later relabel
  touches an explicit list of bad labels only, through a payload-only write.
- **No minimum score.** The top 30 scores of one query sit in a band 0.08 wide. Notes are
  ranked and cut at a count; a note that mostly repeats one already picked is skipped.
- **Five notes, 160 characters each**, under a line that says they may be outdated.
- **The search does not count as a use**, or a block rebuilt daily would keep its own notes alive.
- **Step 3 as written is refuted**: every writer of `CLAUDE.local.md` reads, changes and
  writes the whole file without a lock, and `feature activate` would race its own detached
  refresh. When it is built, the block goes to its own file, replaced atomically. The daily
  refresh from the SessionStart hook is cut.

Built in this change (read-only): `feature_query`, `pick_for_feature`, `feature_block` in
`memory/inject.py`, and `coworker memory feature-notes FEATURE [--context TEXT] [--limit N]`,
which prints the block and writes nothing.

## First preview (2026-12-05, feature spec-driven-development, ten notes)

Run on the owner's machine and shown to the owner. What it showed, before the owner's verdict:

- All ten are about spec-driven development: the search finds the topic.
- Scores 0.896 to 0.861: no gap to cut at, as the review said.
- Notes 1 and 6 are one note stored twice, once in Chinese and once in English. Word
  overlap cannot see that.
- Seven of ten are labelled `walter-worker` although they describe the the-super-lab
  repository. The feature lists both projects, so they are found, but a feature that lists
  only the-super-lab would miss them.
- Several look out of date (scoring rules of the November harness). Nothing in the store
  says which.
- The search text is 117 characters, mostly Chinese, and the feature has no `goal`.

Open after the preview, for the owner: is this good enough to write into the project's
context, and what to do about notes that are stale.

## Second preview (2026-12-05, after the owner chose "raise the quality, then show again")

Measured first: `attributed_to` is `user` on 2392 of 2622 notes and `provenance` is the same
on all, so no stored field tells a rule of the owner's from a fact about a file. The `type`
field does not either: a `convention` can be a line about which session ran when. What does
differ is the opening of the note ("User's rule …", "User requires …", "用户要求…").

Changed (still read-only):

- Only notes of type `preference`, or notes that open by saying what the user said, are
  kept. `--all-kinds` shows the rest.
- A note is also a repeat when it shares most of its file names, commands and IDs with one
  already picked. This catches one note stored in Chinese and in English.
- The search asks for eight times the limit, so the filter has enough to choose from.

Result for spec-driven-development, ten notes: all ten are rules of the owner's; the
Chinese/English pair is gone; the three notes about the November scoring rules are gone;
nine of ten carry the label the-super-lab.

Limits that remain:

- **The opening is the note's own claim.** The capture rule "name the user only for what the
  user said in their own words" dates from 2026-12-05 (#37). Notes written before may name
  the user for something the assistant chose.
- Nothing says whether a rule still holds. Example: one note names skills that were renamed.
- Project labels are still unreliable for other features.

## Step 3 as built (2026-12-05, after the owner said the second preview is good enough)

Built the way the review amended it:

- The block is saved to its own file, `~/.coworker/memory/feature-notes/FEATURE.md`,
  replaced in one step. `CLAUDE.local.md` is not written.
- `coworker feature activate` and `start` start `coworker memory feature-notes FEATURE
  --write` detached. No refresh from the SessionStart hook.
- The SessionStart hook reads the file for the session's initiative and adds up to five
  notes to the context, with the save date and the warning that a note can be out of date.
- An empty search does not replace a saved file (a failed search also comes back empty).
- An empty file named `off` in the notes folder turns saving and reading off.
- A feature name is used as a file name only when it is a plain name.

Not built: the relabel, the feature tag at capture, a periodic refresh.

### Review of the step 3 code (2026-12-05, before merge)

An independent review of the diff found one thing that had to be fixed and four that should be:

- **Fixed (must):** the detached process was started with `-c` alone, which puts the folder
  it starts in first on the import path. A `types.py` in the user's project was imported,
  and run, in place of the standard module. Now started with `-P`; a test runs the real
  command line in a folder that holds such a file.
- **Fixed:** the hook added the harness-check sentence after the last note, so it read as
  part of the note. The notes now come last.
- **Fixed:** a failed refresh left an error in the log with no time and no feature. The
  log gets a dated line before the process starts.
- **Fixed:** the message for an empty search says "failed or found nothing", and the help
  says the saved file is cleared by deleting it.
- **Fixed:** the date of the notes file is read inside a guard; the name rule is the one in
  `config.FEATURE_NAME_RE`; `--write` checks the off switch before searching.
- **Accepted, not fixed:** a search that fails for one project of several still saves a
  thinner set; two activations at once in embedded Qdrant mode would make the second fail
  with a logged error.
