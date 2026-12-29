---
feature: install-and-uninstall
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Install and Uninstall — Design: the data of an older install

This is a part of the [install and uninstall design](install-and-uninstall-design.md). It meets the [PRD part on the data of an older install](../prd/install-and-uninstall-prd-old-data.md). The catalog is the list of projects in `~/.ww/project.yaml`. A feature's record is the file that holds its fields: today `features/<name>.yaml`, in the older install `features/<name>/feature.yaml`. `~/.ww` stands for the folder in use, which can still be `~/.coworker`.

## Design

### DSGN-W What the old files look like, and how that is known

This implements PRD-BF. Everything known about the old layout comes from [cicidi/walter-worker#300](https://github.com/cicidi/walter-worker/issues/300), whose author saw it on one machine:

| Old file | What the issue says |
|---|---|
| `project-registry.yaml` | the projects; `ww project add` and `ww project edit` were enough to enter them again by hand |
| `features/<name>/feature.yaml` | the fields of one feature; a small script could write today's record from it |
| `features/<name>/context.md`, `sources.json` | belong to the feature; their content is not described |
| entries under `projects:` | objects such as `{name: ...}`, not plain strings |

The program that wrote these files is not in this repository. On 2026-12-28 the text `project-registry` and the text `sources.json` were searched with `git log --all -S` in every branch, and neither was ever in a commit. The oldest catalog in the history is already `project.yaml`, and the oldest records are already flat files (`2a9e69ea`). `src/ww/backup.py` names another edition of the program, "the intuit port". That the old layout comes from it is an inference.

So the names of the fields are UNKNOWN (QUES-P), and the conversion takes today's names and is careful with the rest:

- A field with today's name is taken over. A field without a value counts as not given, and a date becomes the text it was typed as.
- A project's `path` is taken as `local_path` when there is no `local_path`, and the output says so. A plain string in a list of projects is taken as a name.
- Any other field of a project has no place in the catalog. It is named in the output, and its value stays in the backup. A feature's record keeps fields it does not know (feature-system design), so nothing is dropped there except inside a list entry, and that is named too.
- `context.md` and `sources.json` are linked and never read, so their form does not matter.

### DSGN-X What `ww migrate` does

This implements PRD-BF, PRD-BG and PRD-BH (`src/ww/old_layout.py`; the command is in `src/ww/cli_migrate.py`). `ww migrate` without a subcommand converts, and `ww migrate --dry-run` prints the same lines and writes nothing, not even a lock file.

1. It reads the old and the new files and decides about each entry on its own (table below).
2. It copies the old files it will change, and `project.yaml`, into one new folder `~/.ww/backups/<time>-old-layout/`. When that fails, nothing is changed.
3. It writes `project.yaml` in one step, through a temporary file that is renamed, and then takes the finished entries out of the registry. A registry with nothing left in it is removed.
4. For each feature it creates `features/<name>.yaml`, and only then removes the old `feature.yaml`. The creation fails when a file of that name has appeared meanwhile. `context.md`, `sources.json` and everything else stay in the folder, and the record links to them there. A folder that is empty afterwards is removed.

| The old entry | What happens |
|---|---|
| is not in today's files | it is added |
| is in today's files, and they hold everything it says | it counts as done |
| is in today's files with other content (a field that the old file does not give is no difference; `false`, `0` and an empty text are something it gives) | today's entry stays as it is; the fields that differ are named; the old entry is in the backup |
| has the name of an entry of today that cannot be read | it stays, because today's file has to be corrected first |
| stands twice in the registry with different content | both stay, because nothing says which one is right; two equal ones count as one |
| cannot be read, has no name, or misses a field that today's form needs | it stays, with the reason |
| has a name that today's program does not take | it stays. For a feature that is a folder name with anything but small letters, digits and single dashes, so `Shop` stays beside `shop`. For a project it is a name with a slash, `.`, `..`, `~`, a leading dash or an invisible character. Projects that differ only in case are two projects |
| is a link in place of the registry, the feature's folder or its `feature.yaml` | it stays, because removing the old file would change something outside `~/.ww` |

"Stays" means: in its old place, named in the output with the reason, and the exit status is 1. The user corrects it and runs the command again. In the registry only the entries that stay are left. Its comments are then only in the backup, and the same holds for the comments of `project.yaml`, as after every `ww project add`.

**Names.** The folder's name is the feature's name. When `feature.yaml` gives another one, the output says so; the text in it never becomes part of a path.

**Damaged files.** A registry that is no YAML, or has no list under `projects:`, stays as a whole, and the features are converted all the same. A key that stands twice in one place is an error, because YAML would drop the first one in silence. An empty registry holds nothing and goes to the backup. An empty `feature.yaml` stays, because the feature had content once. A message about a damaged file gives the line and the kind of error, never the text of the file, which can hold a password.

**Paths.** `~` at the start of a project's path is written out. A reference document that lies in the feature's folder gets its full path, because the record moves out of that folder. A path that leads nowhere is carried over as it is and named.

**Interrupted.** The old entry goes last, so at any moment it is in the old place, in the new one, or in both. The next run finds it in both, sees that today's file holds all of it, and takes the old one away. An old file that changed after it was read is not removed. What a killed run left half written is cleared away by the next one.

**Who may read the new files.** They get the mode that other commands give their files, but less where the old file allowed less.

**Another `ww` at the same time.** `ww project add`, `edit` and `remove` and this command hold one lock (`~/.ww/.project.yaml.lock`) from reading the catalog to writing it. Without it, a command that had read the catalog before the conversion would write it back without the new entries. How long they wait is in [core-cli DSGN-E](../../core-cli/design/core-cli-design.md). A program from before this change does not know the lock.

**The way back.** `ww restore <folder of the backup>` puts back the old files and `project.yaml`. It deletes nothing, so the records that were written new stay; the output names them. Each run that changes something has a backup folder of its own, and no copy is written over an older one ([core-cli DSGN-H](../../core-cli/design/core-cli-design.md)). These backups are never cleared away, because a value that differs from today's is only there.

### DSGN-Y What `ww check` says

This implements PRD-BE. The quick check `old data` fails while an old layout is there, because the user then misses projects or features. It names each of the two and `ww migrate`, and it is skipped when there is neither. It looks only for names of files and reads none. A folder below `features/` without a `feature.yaml` is no old layout, because that is how a converted feature looks.

### DSGN-Z Ownership of sub-problems

| 子问题 | 归属 | 依据 |
|---|---|---|
| The fields of the old files | AI 查完人决定 | UNKNOWN: QUES-P |
| Which side counts when both have an entry | AI 查 | Today's, because it is what the user has worked with since the update. Decided by the agent that built this, not by the owner (cicidi/walter-worker#300) |
| Whether an update converts without being asked | AI 查 | No. The folder is moved only on request too ([walter-worker DSGN-L](../../walter-worker/design/walter-worker-design.md)) |

## Alternatives Considered

- **Leave the old files in place and compare on each run.** A project that the user removes from the catalog would come back at the next run, and `ww check` could not tell a converted machine from one that is not.
- **Add missing fields of an old entry to today's entry.** Nothing tells an empty field from one that the user emptied on purpose.
- **Convert through a link.** The old file behind the link would have to go, or every run would find it again.

## Open Questions

The feature has one table of open questions, in the [entry file](install-and-uninstall-design.md#open-questions). QUES-P there is about this part.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: DSGN-W to DSGN-Z (cicidi/walter-worker#300) |
| 0.2.0 | 2026-12-28 | DSGN-X after a review: values such as `false`, backups that stay, the wait for the lock, the mode of new files, what a killed run leaves |
