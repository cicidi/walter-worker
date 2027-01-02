---
feature: walter-worker
type: design
state: draft
health: active
owner: cicidi
last_verified: 2027-01-02
---

# walter-worker — Design: the project's two files

This is a part of the [parent design](walter-worker-design.md). It meets the [PRD part on the project's two files](../prd/walter-worker-prd-project-files.md). The open questions QUES-K to QUES-O are in the [parent design](walter-worker-design.md#open-questions). Nothing of it is built yet; until the tasks of the [plan](../impl-plan/walter-worker-impl-plan-03-project-files.md) are done, [DSGN-M](walter-worker-design-other-agents.md) says what holds.

Line numbers of the program are those of commit `02bca9b0`. A review found 23 points in the first version. The lead decided those that change the design. The owner confirmed the three that change the words of the issue (QUES-N). The rule for personal and company projects is the owner's (QUES-K, QUES-O), and so is the rule of 2027-01-01 that `AGENTS.md` is the user's file for every project ([ARD-AL](../decision-history/walter-worker-decision-history-02-project-files.md#ard-al)).

## Problem Statement

walter-worker writes a person's private context to `CLAUDE.local.md` and finds the feature of a checkout there. Only Claude Code reads that name by itself. The new name `AGENTS.local.md` is read by no agent by itself, so everything that is read and handed over today by the agent has to be done by walter-worker.

The old names also get in the way of the new ones. Claude Code reads `AGENTS.md` by itself only when it finds no `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the working folder or a folder above it ([documentation](https://code.claude.com/docs/en/memory.md#agents-md)). One forgotten private file in a parent folder is enough to lose the shared rules, and Claude Code does not say so.

## Goals and Non-goals

The goals are those of the PRD part. This design does not try to bring two different texts together, and it does not change the user's files for all projects.

## Design

These words come back in every clause. The *private file* is `AGENTS.local.md`, or `CLAUDE.local.md` where the old name is meant. The *shared file* is `AGENTS.md`, or `CLAUDE.md`. The *hand-over* is a hook giving an agent the text of the private files. `AGENTS.md` is *hidden* when Claude Code does not read it because of another file or a setting.

<a id="dsgn-p"></a>

### DSGN-P — Who reads what

This implements PRD-AE and PRD-AJ, and replaces the table of DSGN-M when it is built.

| File | Holds | Claude Code | Codex | OpenCode | Cursor |
|---|---|---|---|---|---|
| `AGENTS.md` that git tracks | the shared rules, in the repository | by itself, when no old file is in the way; in a company project by the third text (DSGN-U) | by itself | by itself | by itself |
| the user's own `AGENTS.md`, which git does not track (ARD-AL) | where git has no `AGENTS.md`: the private context, and in a company project the sentence that leads to `CLAUDE.md`. Git ignores it | by itself, when nothing hides it; otherwise by hand-over, once: the third text in a company project, the first or second text elsewhere | by itself at the top of the checkout and below it; from a folder above, by hand-over | as Codex | by itself |
| `AGENTS.local.md` | the private context where git has an `AGENTS.md`, never in the repository | hand-over | hand-over | hand-over, through its plugin | when the sentence in `AGENTS.md` says to read it |
| `CLAUDE.md`, only in a company project (DSGN-U) | the company's rules; walter-worker does not change it (ARD-AL) | by itself | hand-over, when an `AGENTS.md` is beside it; otherwise the start message says to read it | its plugin puts it on OpenCode's own list of files | when the sentence in `AGENTS.md` says to read it |

That Codex and OpenCode read an `AGENTS.md` below the top of the checkout, down to the folder of the session, is from [Codex's documentation](https://learn.chatgpt.com/docs/agent-configuration/agents-md) and an inference for OpenCode; the trials had it at the top only. What Claude Code, Codex and OpenCode read by themselves was tried, and so was the hand-over in Claude Code and Codex (DSGN-Q). Cursor was not tried. Its column is from [its page on rules](https://cursor.com/docs/context/rules), which names `AGENTS.md`, calls the product Grok Build and covers its Agents Window. [Its page on hooks](https://cursor.com/docs/agent/hooks) has a `sessionStart` hook that can add text, so a hand-over there may be possible. Giving Cursor only the sentence is a choice for now, not a limit of the product.

**The sentence.** A tracked `AGENTS.md` says that `AGENTS.local.md` holds the user's own rules for the project and is to be read and followed. For an agent without the hand-over it is the only way: for Cursor, for Codex without its hooks, and for Claude Code without the plugin. Today's sentence, in the template (`templates/project_claude_md.py:32,39`) and in this repository's `AGENTS.md:9,32,38`, names the old file and stands in a protected block. DSGN-U changes it in the commit that the owner looks at, and DSGN-W finds an `AGENTS.md` without it.

`AGENTS.override.md` is no home for the private context: Codex read it in place of the `AGENTS.md` beside it, and the other two did not read it.

<a id="dsgn-q"></a>

### DSGN-Q — How Claude Code gets both files without a Claude file

"No Claude file stays", which the owner wants for personal projects (DSGN-U), and "Claude Code must have both files" pull against each other. This clause shows what was tried and which way was taken; the decision is [ARD-W](../decision-history/walter-worker-decision-history-02-project-files.md#ard-w).

**The trials.** They ran on Linux on 2026-12-28 with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5, each with an empty home folder, invented projects and no login. A small server stood in for the model and kept every request. A file counts as read when a word that stands only in it is in the request. "Subagent" is one of the type `general-purpose`.

| What lies in the project | Shared rules | Private context | Subagent has the private context |
|---|---|---|---|
| `AGENTS.md` alone | yes | none there | none there |
| `AGENTS.md`, `AGENTS.local.md` | yes | **no** | no |
| `AGENTS.md`, `CLAUDE.local.md` with the text or with the line `@AGENTS.local.md` | **no** | yes | yes |
| the same, and `CLAUDE.local.md` takes in both files | yes | yes | yes |
| `CLAUDE.md`, `AGENTS.md`, `AGENTS.local.md` | only `CLAUDE.md` | no | no |
| `AGENTS.md` in the project, `CLAUDE.local.md` one folder above | **no** | only the one above | only the one above |
| `AGENTS.md` with the line `@AGENTS.local.md` | yes | yes; **no** when the session starts in a subfolder | yes |
| `.claude/rules/private.md`, a link to `AGENTS.local.md` | yes | yes; **no** when the session starts in a subfolder | yes |
| a hook at the start of a session hands the text over | yes | yes | no |
| that hook, and one at the start of a subagent | yes | yes | yes |

The hand-over also held after the conversation was shortened, both in print mode (`claude -p`) and on the screen. In a conversation that was resumed twice the text was in the request once, not three times. The user's setting "Project instructions" does not bring the private file: none of its values reads `AGENTS.local.md`. Its value `claude-md-and-agents-md` does help the shared one: a `CLAUDE.local.md` in the project or above it then no longer hides `AGENTS.md`.

**Two entries, helpers and teammates.** With two hook entries of about 9,400 characters each, one for the checkout's file and one for the files above, both texts arrived whole and once:

| Who | Which hook ran |
|---|---|
| a session of Claude Code, also after `/compact` | `SessionStart` |
| a subagent | `SubagentStart` |
| a teammate inside the lead's process, with three more messages | `SubagentStart`, at the start and again for each message |
| a teammate in a tmux pane of its own, with three more messages | `SessionStart`, once, because it is a session of its own |
| Codex, also after it shortened its conversation by itself | `SessionStart`, the second time with the source `compact` |
| a helper that Codex started | `SubagentStart` |

Which of the two texts came first changed from run to run. In Codex the hooks came from a file in its home folder and ran without the user's approval, by a switch meant for automation; the plugin was not used.

**The options.**

| Option | For | Against |
|---|---|---|
| Hand-over by a hook (taken) | no Claude file; works from a subfolder; the way Codex and OpenCode get it | needs the plugin; 10,000 characters; a second hook for subagents |
| The line `@AGENTS.local.md` in `AGENTS.md` | works without the plugin; no limit was met | silent failure from a subfolder; changes a file the whole team shares |
| A link in `.claude/rules/` | works without the plugin; private | silent failure from a subfolder; one more file made for Claude Code in each checkout |
| `CLAUDE.local.md` that points to both files | the agent does everything itself | it is the Claude file the owner does not want, and one that forgets the first line hides the shared rules |

A subfolder fails because Claude Code takes a file outside the working folder for a foreign one and does not load it without an earlier yes ([documentation](https://code.claude.com/docs/en/memory.md#where-agents-md-differs-from-claude-md)).

So both wishes can be met.

**What it costs.** Claude Code puts its own files, `AGENTS.md` among them, under the words "These instructions OVERRIDE any default behavior and you MUST follow them exactly as written". A hook's text has no such words. It came as a message of the role `system` that begins with "SessionStart hook additional context:". Whether a model follows a rule there as strictly is UNKNOWN; without a login no real model could be asked. Two things stand against the risk:

- The hand-over says in its own first sentence what the text is and that the user expects it to be followed (DSGN-R). Any sentence can be sent. Claude Code's documentation advises facts, not commands, so it does not copy the words above.
- The sentence in `AGENTS.md` (DSGN-P) says the same, and `AGENTS.md` does stand under those words.

IMPL-AF asks a real model before any version is released that gives a private file the new name or moves one: a rule that is followed from `CLAUDE.local.md` has to be followed from `AGENTS.local.md` too. If it is not, the work stops and the owner decides.

<a id="dsgn-r"></a>

### DSGN-R — The hand-over

This implements PRD-AG, PRD-AH, PRD-AI and PRD-AJ.

**Two texts.** One script, `on-private-context.sh`, makes them. The first is the private file at the top of the session's checkout. The second is every other private file on the way from the working folder up to the home folder: in a folder above, such as the one that holds the worktrees, in the main checkout when the session runs in a worktree inside it, or in a subfolder where the session started. All of these reach Claude Code today, so all are handed over ([ARD-AD](../decision-history/walter-worker-decision-history-02-project-files.md#ard-ad)). Only a file that belongs to the user and that git does not track is taken, because another one may have been written by somebody else.

A company project has a third text, the one of the two shared files that the agent does not read by itself (DSGN-U). Since [ARD-AL](../decision-history/walter-worker-decision-history-02-project-files.md#ard-al) the user's own `AGENTS.md` is a private file too: it comes in the first or the second text where the agent does not read it itself, and where the third text brings it, it is not in the other two.

**Files below.** A session can start above a checkout, and a subfolder can have a private file of its own. Claude Code loads a `CLAUDE.local.md` there with the first file that is read or changed in or below its folder. In trials with 2.1.349 that also happened in a helper of the type `Explore`, and not for a folder outside the one where the session started. The new name gets the same, and so does the user's own `AGENTS.md` when something hides `AGENTS.md` in that session; whether Claude Code loads one below by itself when nothing hides it is UNKNOWN (ARD-AL). The hook before a tool (`on-pre-tool.sh`) sees the path, and when there is such a file on the way, its text comes with that call, once for each agent. After the conversation was shortened it comes again. A program is started only for a file that this agent has not been asked about. When the edit gate has something to say about the same call, the text waits for the next one, because a hook gives one reply of at most 10,000 characters. A file that is only read by a shell command is not seen; Claude Code itself did load the old name after `cat`. Codex and OpenCode never got these files and do not now.

**Never twice.** What Claude Code loads by itself is not handed over: a private file that a Claude file or `AGENTS.md` takes in, one that is the same file under another name, and one with the same text. The user's own `AGENTS.md` follows the same rule: Claude Code reads it by itself where nothing hides it, at the top and in the folders above as `hidden_by` says, and then it is not handed over; where `CLAUDE.md` hides it or the session starts in a subfolder of a company project, the third text brings it and the first two leave it out. Codex and OpenCode read every `AGENTS.md` from the top of the checkout down, so only one in a folder above the top is handed over to them, in the second text.

**Its own entries.** For Claude Code, `hooks/hooks.json` gets two entries under `SessionStart` and two under `SubagentStart`, one for each text. They are apart from the message of `on-session-start.sh`, because Claude Code measures each hook by itself and allows 10,000 characters. A longer text is replaced by a preview of 2,000 characters and the path of a file that the model is not asked to read ([documentation](https://code.claude.com/docs/en/hooks.md); seen in the trials with 12,000 characters, also with `additionalContextLimit` set). That message may already use 3,100 characters for the facts of a feature and 5,500 for its handoff (`on-session-start.sh:288,289`).

**For whom.**

| Session | At the start | For a helper |
|---|---|---|
| Claude Code, also a teammate in a pane | the two entries, for every source: `startup`, `resume`, `clear`, `compact`, `fork` | the two entries. For the types `Explore`, `Plan` and `web-fetch` the script prints nothing, because Claude Code starts them without project rules too ([documentation](https://code.claude.com/docs/en/sub-agents.md)) |
| Codex | both texts in the message of `on-session-start.sh`, which today holds the first alone; the two entries say nothing | the two entries, with `additionalContextLimit` set as in DSGN-M |
| OpenCode | both texts in the message of `on-session-start.sh`, which today holds the first alone | none, as DSGN-N says |

Codex keeps its present way because it skips a new or changed hook until the user has approved it with `/hooks` ([documentation](https://learn.chatgpt.com/docs/hooks)). Moving its text into a new entry would take the private context away until then. Its helpers get the text once the user has approved the new entries, and `ww upgrade` says so.

**What is said.** Each text begins with one sentence: whose rules these are, that the user expects them to be followed in this project as they would be from the agent's own private file, and the path. The first text adds that it counts where another private file says something else. The second says that a feature named there belongs to other work, as the start message does today (`on-session-start.sh:204`). For a file in a subfolder where the session started it says instead that it counts for that subfolder. Each has to say its rank itself, because the order of the two is not fixed. A line at the end marks where the text stops. Nothing in it changes from call to call, such as a time or an identifier. The documentation says that a teammate is given the text again only when it no longer holds the copy; equal texts keep that true however Claude Code compares them.

**Too long.** Each of the two ends after 9,500 characters, counted as Claude Code does, two for an emoji. In the second the nearest file is taken first, and the ones above it share what is left. One for which less than 300 are left is only named. The next line says how many characters are missing and in which files. When a text has a line that takes in another file (`@path`), one sentence says that this file is not included and can be read.

In Codex the checkout's own text keeps the 12,000 characters it had there before. The whole message of `on-session-start.sh` has one limit, 48,000 bytes (tried in DSGN-U), and a Chinese character takes three. What does not fit is cut from the texts in this order: a company's `CLAUDE.md`, the files above, the checkout's own file. Otherwise Codex drops the middle of the message without telling which file it was. When no room is left for `CLAUDE.md` at all, one sentence names it and says to read it.

**Old and new names.** Claude Code reads an old private file by itself, so the entries leave it out there; Codex and OpenCode get its text. When a folder has both names with different texts, both reach the agent, and the start says so in one line, with both paths and which of the two was changed last.

**Outside the catalog.** Otherwise walter-worker tells a model nothing outside catalog projects ([install-and-uninstall ARD-V](../../install-and-uninstall/decision-history/install-and-uninstall-decision-history.md)). The hand-over is the exception: the files are the user's own, and Claude Code read the old ones everywhere.

**When it does not take place.** Who hands the text over leaves a mark in the session's own folder under `~/.ww/analytics/sessions/`, also when there was nothing to hand over. The mark names the files. In Claude Code that is the new script. In Codex it is `on-session-start.sh`, because Codex does not run the new entries before the user has approved them. There a missing mark means that the text was not handed over. A session of OpenCode has no such folder (DSGN-N): it is never refused for a missing mark. That its plugin is loaded is seen by the plugin's own mark, which `ww check` reads. Somebody is told in each case:

| What went wrong | Who is told, and by what |
|---|---|
| the text was not handed over, the other hooks run, and there is a private file to read | the model, by the edit gate: the first edit is refused once, with the paths to read. The next try goes through, so nobody is locked out. The user, by one line of the script when it can still say it. How often is in DSGN-W |
| git gives no answer about a private file, as in a repository of another user (`safe.directory`), so nobody knows whose text it is | the model, by the edit gate, which refuses the first edit once and names the command that shows what git says; the user, by the status line |
| the text was not handed over, or the plugin is off or was not built | the user, by the status line of walter-worker: "private context not loaded". The settings run it and not the plugin, on a machine where `ww setup` put it in |
| all hooks are switched off (`disableAllHooks`) | the user, by `ww check` (DSGN-W). Claude Code switches off the status line with the hooks ([documentation](https://code.claude.com/docs/en/statusline.md)), so nothing can speak in the session; only the sentence in `AGENTS.md` is left |

The status line speaks only when a private file with the new name is there, and the mark is missing or says that git gave no answer. A session from before the change has no mark either, but its file has the old name, and Claude Code read that one itself.

<a id="dsgn-s"></a>

### DSGN-S — One place for the names

This implements PRD-AE, PRD-AF and PRD-AQ. The names stand today in 40 files under `src/`. All of them, with the hooks, the plugins, the skills, the tests and the documents, are in the list [every place that names the project files](walter-worker-design-project-files-places.md), with file, line and task.

One module, `src/ww/project_files.py`, holds the names and is the only one that writes them. Like `places.py` it uses the standard library only and runs on Python 3.9, so the hooks can load it by its path. It has four functions that others call:

| Function | Takes | Gives |
|---|---|---|
| `private_texts` | a folder | the texts of its private files with their paths, in the order they count: `AGENTS.local.md`, the user's own `AGENTS.md`, `CLAUDE.local.md` (ARD-AL); none when there is no file. An `AGENTS.md` that git tracks, or about which git says nothing, is never among them |
| `private_file_for_writing` | a folder | the path to write to, by the rule below ("Writing"). An error that says why when git tracks the file, or the one a link leads to, or cannot be made to ignore it; and when the file or its folder is read-only, the file is not UTF-8, or a folder has its name |
| `hidden_by` | a folder | the files in it and above it that hide `AGENTS.md`. When a Claude file takes `AGENTS.md` in, nothing is hidden (see "Imports"). It also reads the user's setting "Project instructions": with `claude-md-and-agents-md` it names no file, because none hides anything then; with `claude-md` or `managed-only` it names the setting. Claude Code takes the value from the user's and the company's settings only, and its plugin for `AGENTS.md` has two names there, `agents-md@builtin` and `cc-plugin-agents-md@builtin` (both in the debug log of 2.1.349) |
| `move_private` | a file | what was done with it, as the table of DSGN-T says. Only `ww upgrade` calls it |

The web page, the plugin in OpenCode and the shell scripts cannot load the module. They get the path from the program where they can, and one constant each where they cannot. A guard test finds any other place that writes an old name; its list of exceptions holds the module, the move, those constants and the comments that DSGN-S keeps.

**Imports.** A line such as `@AGENTS.md` counts where Claude Code 2.1.349 follows it. About 100 forms were tried with the stand-in server of DSGN-Q; those that say something are in the test (`test_the_imports_are_read_as_claude_code_reads_them`):

- It is followed after a space, in a list, a quotation, a heading, a table or bold text, and with a full stop, comma or bracket behind it.
- It is not followed in code, whether a block, an indented one or a word; in a comment after other text; in an HTML block; in the head of the file; or after an opening bracket or quotation mark.
- A path counts from the folder of the file it stands in, and from where a link leads. Files are followed four deep.
- A file outside the folder where the session started is taken in only after the user said yes to Claude Code's question, which it keeps for the main checkout in `~/.claude.json`. Print mode does not ask. The user's own `~/.claude/CLAUDE.md` needs no yes. So a `CLAUDE.md` with `@AGENTS.md` does hide `AGENTS.md` from a session that starts in a subfolder.
- A Claude file that is empty or holds only a comment hides nothing.

Files in `.claude/rules/` are not looked at. So what is said at the start is what the names and settings make likely. What a session did load Claude Code writes into its transcript, before the first tool runs. The edit gate looks there once (DSGN-W).

**Reading.** Each thing is looked for by itself: the feature, the `tracker:` line, the tracker issue. The new file counts, then the user's own `AGENTS.md`, and the old one counts for what the others do not say. So every reader finds a feature in the user's `AGENTS.md` and never one in an `AGENTS.md` that git tracks: the edit gate, the tracker, the status line, the dashboards, the lead, the import. The edit gate lets an edit of the user's own `AGENTS.md` through as it does one of `AGENTS.local.md`. OpenCode's plugin asks the start script again when either changed. The tracker issue goes with its feature: the old file's counts only when it names the same feature. The skills of the-super-lab follow the same rule (its `CONVENTIONS.md`, "Project Files"), so `ww tracker resolve` and the skills give one answer.

**Git in a folder of somebody else.** A private file can lie in a repository that was cloned into the checkout, and a hook asks git about it at a Read there. Such a repository's config can name programs, and git 2.45.2 starts `core.fsmonitor` for `ls-files` and `check-ignore`. So the module and `ww check` call git with `--no-optional-locks -c core.fsmonitor=false -c core.hooksPath=/dev/null -c safe.bareRepository=explicit -c protocol.allow=never -c protocol.ext.allow=never -c protocol.file.allow=never` and `GIT_NO_LAZY_FETCH=1`, and no program of the repository runs. `protocol.allow` alone is only the default: a `protocol.ext.allow` in the repository's config came before it (review of `3a513dc8`). The review of `c9656583` showed why these are needed: a folder of the clone that looks like a git folder, with a sparse index and a promisor remote `ext::`, ran a command on a Read. git does not use such a folder now, and then it gives no answer.

**Whose file it is** (`is_ours`). A private file is handed over as the user's own only when it belongs to the user and git does not track it, and also not when it is a link that leads to a file under another name than a private one, as a link to `/proc/self/environ` that was handed over (a link to the other name beside it or to the file in the folder above stays the user's, TST-DD), or when it lies in a folder below the top of its repository that git ignores by a rule for that folder, such as `node_modules/` or `vendor/`, where a package brought it. The top itself never counts, and neither does a folder that a rule for everything ignores, as `*` in the `.gitignore` of a home folder that holds dotfiles: git is asked about a folder name that no folder has, and when that is ignored too, the rule says nothing about whose the file is (review of `3a513dc8`). A file left out for this reason is named in the text of the session, with the command that shows the rule ([QUES-Q](walter-worker-design.md#open-questions) asks about folders that git does not ignore). A `.git` that git takes for no repository, such as an empty folder of that name above the checkout, does not count: there git's answer "not a git repository" means that nothing tracks the file, and Codex and OpenCode get it as before.

The reading of old names has no end date: `ww upgrade` moves catalog projects only, and a project outside the catalog keeps its `CLAUDE.local.md` until somebody renames it.

**Writing.** A writer never moves a file. Before the move of the machine it writes to the file under the old name, the name that every open session reads, also when a file under the new name is there, and makes it when it is missing, after git was told to ignore it (DSGN-T). So for now ([ARD-AK](../decision-history/walter-worker-decision-history-02-project-files.md#ard-ak)): the edit gate of a session that was opened before the update knows no other name, would find no feature in a new worktree and would refuse every edit there. When this machine has been moved (DSGN-V), it writes to the new private file when there is one, otherwise to the old one when there is one, and new files get the new name: `AGENTS.local.md` when that file is there, or when git has an `AGENTS.md` for the folder; otherwise the user's own `AGENTS.md`, after git was told to ignore it at that place only (`/AGENTS.md` in `info/exclude`), and never one that git tracks ([ARD-AL](../decision-history/walter-worker-decision-history-02-project-files.md#ard-al)). "Git has an `AGENTS.md`" means that a checkout of the repository tracks one at that place, or that one stands there in `HEAD` or on any branch under `refs/heads` or `refs/remotes`, `chore/agents-md` of DSGN-U among them ([ARD-AM](../decision-history/walter-worker-decision-history-02-project-files.md#ard-am)); a git that gives no answer counts as having one. A branch that a remote has and that was never fetched is not seen. A `CLAUDE.local.md` that the move left is written to when the folder has no user's own `AGENTS.md`. The blocks of walter-worker go into the user's `AGENTS.md` as into any private file, and its other text is not touched. A new worktree gets the notes of the checkout it is made from under the name they have there. So before `ww upgrade` a checkout goes on as it was, and no text ends up in a second file. When two private files are there, each block that walter-worker writes (the feature, the rules, the catalog, the memory, past mistakes) stands once: the writer takes the same kind of block out of the others, and the rules are renewed only in the file the writer picks (`written_to`). They leave the other file only when the one that is written has a block of walter-worker; otherwise a rule that was switched took the rules away from both (review of `3a513dc8`). Before, the new file took the block, so the gate of a session from before the update found no feature and refused each edit (review of `c9656583`), and Claude Code got the rules twice. A feature that ends is taken out of all.

Every write goes to a temporary file first and then takes the place of the old text in one step (`config.write_whole`). Before, the file was emptied first, so a full disk lost the user's notes. A write that is killed can leave the temporary file, so git is told to ignore its name too, `.AGENTS.local.md.*.tmp`. That is also done for an old file that git does not track. When there is a file under the new name, git is told to ignore the old name as well: an older walter-worker does not see the new file and makes one under the old name, and `git status` showed that one in a trial.

<a id="dsgn-t"></a>

### DSGN-T — `ww upgrade` moves the private files

This implements PRD-AK, PRD-AM, PRD-AO and PRD-AP.

**When and where.** `ww upgrade` is the only one that moves a file ([ARD-AA](../decision-history/walter-worker-decision-history-02-project-files.md#ard-aa)). An update of the plugin, the start of a session and a command that writes never do. It looks at every checkout of every catalog project, worktrees and subfolders included, and then at each folder above them up to the home folder. For a project outside the home folder it stops below the root of the disk. It touches only files that belong to the user. It moves nothing when the folder of walter-worker that the program read its settings from is not the one of the home it runs in, as when a test changed `HOME` after the program was loaded: then the catalog and the copies would be of another machine's files (review of part 2).

**Where the text goes** ([ARD-AL](../decision-history/walter-worker-decision-history-02-project-files.md#ard-al)). For the folder of each old private file the program asks whether git has an `AGENTS.md` there: any checkout of the repository tracks one at that place, also one added and not committed, or one stands there in `HEAD` or on any branch, of this machine or of a remote as last fetched ([ARD-AM](../decision-history/walter-worker-decision-history-02-project-files.md#ard-am)), or the commit of a personal project will make one, which is so at the top of a repository whose kind is `personal` and whose `CLAUDE.md` is in the commit that the branch of DSGN-U starts from. That commit decides, not the checkout: a worktree's branch can be older than the `CLAUDE.md` (review of part 2, probe P-c). Then the text goes to `AGENTS.local.md`, as the first table says. Otherwise, with no `AGENTS.md`, one that git does not track, or no repository at all, it is appended to the user's own `AGENTS.md`, as the second table says. At the top of a repository whose `CLAUDE.md` git tracks, or whose commit of DSGN-U has one, and whose kind is not answered, nobody can say which, and the file keeps its name; the report names the project with `ww project edit <name> --kind personal`, or `--kind company`. In a subfolder the kind changes nothing, because the commit of DSGN-U changes only the top.

**No question.** The private files are moved without one: each has a copy, and both names are read. `--dry-run` lists everything and changes nothing.

**A machine that only gets updates of the plugin** never runs the command by itself. There the old files stay and go on working. As long as one is left, the start of a session tells the user how many there are and to run `ww upgrade`.

```mermaid
flowchart TD
    V{Can every agent on this machine read the new name?} -- "no: an older session, plugin or checkout" --> W[Move nothing, and name what is old]
    V -- yes --> A[Each old private file]
    A --> K{Does git have an AGENTS.md for its folder?}
    K -- "it depends on a kind that is not answered" --> N
    K -- "yes: the text goes to AGENTS.local.md" --> B{A link, or tracked by git under the old or the new name?}
    K -- "no, or no repository: the text goes to AGENTS.md" --> S{A link under either name, tracked, another user's, or not UTF-8?}
    S -- yes --> N
    S -- no --> T[Tell the repository around it to ignore AGENTS.md at that place]
    T --> U{Does git ignore it now?}
    U -- no --> N
    U -- "yes, or no repository around it" --> X{Are the bytes of the old file in AGENTS.md already?}
    X -- yes --> R
    X -- no --> Z[Copy both to the backup, append the bytes to AGENTS.md, made when missing, and remove the old file]
    B -- yes --> N[Leave it and name it in the report]
    B -- no --> D{Is there a new private file beside it?}
    D -- "yes, with another text" --> N
    D -- "yes, with the same text" --> R[Copy the old file to the backup and remove it]
    D -- no --> E[Tell the repository around it to ignore the new name]
    E --> F{Does git ignore it now?}
    F -- no --> N
    F -- "yes, or no repository around it" --> G[Copy to the backup]
    G --> H[Give the file its new name, never over another one]
```

| Found | What happens |
|---|---|
| an old file, no new one | it gets the new name; the text stays byte for byte. An empty file too |
| both, with the same bytes | the old one is removed after a copy. This also finishes a run that was stopped |
| both, with different texts | nothing is changed. Both are read (DSGN-S), and the report gives the command that shows the difference |
| a link under either name | nothing is changed; the report names it and where it leads |
| the old one is tracked by git | nothing is changed: it is not private. The report says so |
| the old one lies in a folder that git ignores, as `node_modules/pkg/` | nothing is changed: it is the package's file (DSGN-S, whose file it is). The report says so |
| the new name is tracked by git | an error of its own. Nothing is written to that file, and the old one stays |
| the file or its folder cannot be read or written | nothing is changed; the report gives the reason |

When the text goes to `AGENTS.md`:

| Found | What happens |
|---|---|
| an old file, no `AGENTS.md` | git is told to ignore `AGENTS.md` at that place, and it is made with the bytes of the old file; the old file goes. An empty file too |
| an old file and the user's own `AGENTS.md` | after the entry for git and a copy of both, the bytes of the old file are appended, behind a line end when the last line has none; the user's text stays in front byte for byte. Before the write `AGENTS.md` gets the narrower of the two modes, the owner's reading and writing always kept: who could not read the old file cannot read the text afterwards. The old file goes |
| an `AGENTS.md` that ends with the bytes of the old file already, from the start of a line | the old one is removed after a copy. This finishes a run that was stopped after the append, so nothing is appended twice. The same text somewhere in the middle, or at the end of a longer line ("never use tabs" and "use tabs"), is no such sign, and the text is appended (reviews of part 2) |
| git does not ignore `AGENTS.md` after the entry, because a rule takes it out again | nothing is changed; the report gives the command that shows the rule |
| a link under either name, a file of another user, or a text that is not UTF-8 | nothing is changed; the report says why |
| the kind decides and is not answered | nothing is changed; the report names the project and the command that sets the kind |

**Ignoring.** The rule is the same for each file, also for one in a folder above, which can lie in another repository than the checkout: the program finds the repository around the file and asks that one. Unless it ignores the new name already, the name goes into its own list of ignored files, `info/exclude` in the git folder. That list is not committed, and it holds for all worktrees of the repository. The shared `.gitignore` is not changed. In a trial with a repository whose `.gitignore` had only the old name, the moved file showed up in `git status`, so it could have been committed; with the entry it did not, in the original and in a new worktree. Then the program asks git again (`git check-ignore -q`; with `-v` the command also succeeds when a rule takes the name *out*). Such a rule in a `.gitignore` counts more than the list, and then nothing is moved. For the user's own `AGENTS.md` the entry counts at its place only (`/AGENTS.md`, or `/docs/AGENTS.md` in a subfolder), so that an `AGENTS.md` that the team puts elsewhere still shows in `git status`. `ww init` uses the same list and no longer writes the name into `.gitignore`: a project's kind may not be known yet, and the file can be a company's (DSGN-U).

**The report** has four parts: what was moved, each as old path and new path; what was left and why; what the user should look at; and what is still to be done, such as a branch to merge (DSGN-U) or the approval in Codex. To look at are each `@path` line of a moved private file, each line of a shared file that still names an old one, and the lines of `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` that name an old one. Those two are the user's own and are only read. The exit code is 1 when an error is in the report, otherwise 0.

<a id="dsgn-u"></a>

### DSGN-U — The shared file: a personal project and a company project

This implements PRD-AL, PRD-AO, PRD-AP, PRD-AS and PRD-AT. The owner decided on 2026-12-28 that the two kinds of project are treated differently ([ARD-AF](../decision-history/walter-worker-decision-history-02-project-files.md#ard-af)), and on 2027-01-01 that a company's `CLAUDE.md` is not changed at all ([ARD-AL](../decision-history/walter-worker-decision-history-02-project-files.md#ard-al)):

| Kind | What becomes of `CLAUDE.md` |
|---|---|
| `personal`: a project of the user | its text moves to `AGENTS.md`, and it is gone |
| `company`: a project of the user's company | it stays as it is, and no commit changes it. The user's own `AGENTS.md` leads to it and holds the private text (ARD-AL) |
| not answered yet | nothing happens. The project goes on as today |

**How the kind is known.** The catalog, `~/.ww/project.yaml`, has no such field today: an entry has a name, a path, a repository, a team, owners and facts about running it (`models.py:93-106`). It gets the field `kind`. The user answers once: `ww upgrade` asks at a terminal for each project that has no kind and either a committed `CLAUDE.md` or an `AGENTS.md` that names the old private file, and `ww project edit <name> --kind personal` or `company` sets or changes it. `--yes` is no answer, and neither is a run without a terminal or a dry run, which changes nothing and so asks nothing; then the report names the project and the command. A project whose shared file would be the same in both kinds is not asked and not named. walter-worker never guesses, and a team, an address or an owner in the catalog is shown beside the question but decides nothing. The skill research of the-super-lab takes a topic for work unless the user says it is personal (`skills/research/SOURCES.md` there). This rule is stricter: without an answer not even the harmless change is made. A value that is neither of the two counts as no answer. An older `ww` drops fields it does not know when it writes the catalog (core-cli QUES-T), and then the question comes again.

**One commit on a branch of its own.** Both changes are made in the same way, and the working folder of the user is not touched ([ARD-AB](../decision-history/walter-worker-decision-history-02-project-files.md#ard-ab)). The program makes the local branch `chore/agents-md` from the remote's default branch as it was last fetched, or from the branch that is checked out when there is no remote. It works in a temporary worktree outside the project, into which it takes only the files that change (`git worktree add --no-checkout`), makes one commit there and removes the worktree. The worktree lies in `~/.ww/shared-file/` and starts without a branch (`--detach`); the branch is made only after the commit, so a hook that refuses leaves nothing to clean up. Only the commit runs the repository's hooks; the other git commands start no program of its config (DSGN-S). The branch follows no remote branch, so a bare `git push` cannot send it to the default branch. Nothing is pushed. A project that is not in git has no branch to look at; there the program makes a copy and changes the file.

**When the default branch cannot be told,** there is no commit, and the report names the project with what to do. The program never falls back to the checked-out branch when there is a remote, because that branch can hold unfinished work of a feature.

| Why it cannot be told | What the report says to do |
|---|---|
| git has no record of it, as in a repository made with `git init` and `git remote add` | `git remote set-head origin -a`, which asks the remote |
| the record names a branch that is gone, because the remote renamed its default branch | the same |
| there are several remotes, and git's setting `checkout.defaultRemote` names none | set it to the remote that counts |

In a trial the first two cases were seen as described, and the command named the new branch in the second.


The report gives, under what is still to be done, the name of the branch, the commit it starts from with its date, because the last fetch can be old, `git show <branch>` to look at it, and `git branch -D <branch>` to throw it away. From there it goes the way of every change, a pull request where the project has them. The repository's own commit hooks run. When one refuses, the branch and the worktree are removed again. The report shows what the hook said and how to make the change by hand, because a hook that asks for a ticket number would refuse every time. A branch of that name that is already there is left alone and named.

In trials the user's checkout, on another branch with unfinished work, was unchanged afterwards and `git stash` worked. Merging the branch into one that had changed `CLAUDE.md` put that change into `AGENTS.md`.

**A personal project.**

| In the commit it starts from | What the commit does |
|---|---|
| `CLAUDE.md` with text, no `AGENTS.md` | renames it |
| `CLAUDE.md` that holds only `@AGENTS.md` | removes it |
| both with text of their own | there is no commit; the report names the project |
| no `CLAUDE.md`, and an `AGENTS.md` that names the old private file | only changes those lines, as below |
| a link under either name | there is no commit; the report names it |
| `CLAUDE.md` is not tracked | there is no commit: it is somebody's private file |

Outside git there is no commit and no team: both files are the user's own. A `CLAUDE.md` with text becomes `AGENTS.md` by a rename after a copy. When an `AGENTS.md` is there too, which the move of the private text can have made just before, the text of `CLAUDE.md` is put at its top and `CLAUDE.md` goes; an `AGENTS.md` that starts with that text already finishes a stopped run, so a second run changes nothing (review of part 2, probe S17).

Where the branch makes an `AGENTS.md` at the top and the user's own `AGENTS.md` lies there in a checkout of the project, as the move put the private text there before `CLAUDE.md` was committed, its text goes to `AGENTS.local.md` first, after a copy, and the commit then adds the sentence that names `AGENTS.local.md`. Git ignores the user's file, so a merge of the branch would put the new one in its place without a word (ARD-AM, probe s62 B). The report names each such file under "Moved".

The new `AGENTS.md` is added to the commit with `git add -f`. The list of files to ignore of the repository (`info/exclude`) is shared by all its worktrees, and it can name `/AGENTS.md` for the user's own file of another checkout; without `-f` git refused the add, and there was no branch (probe P-c). What is added is the text of the plan in a temporary worktree, never the user's file. The risk that is left: in that one commit the list does not guard the name, so a mistake in the plan would not be stopped by git ([ARD-AM](../decision-history/walter-worker-decision-history-02-project-files.md#ard-am)).

The same commit gives the private file its new name in the lines of `AGENTS.md` that name the old one (DSGN-P). When a checkout of the project has an `AGENTS.local.md`, or gets one in the same run, and `AGENTS.md` does not name it, the commit adds at its end the sentence "Read AGENTS.local.md in this folder too, when it is there." (ARD-AL). Other lines stay as they are.

A commit that takes `CLAUDE.md` away is made only when no session of the user would lose the rules by it. All of this has to hold; otherwise there is none, and the report names each obstacle:

- No checkout of the repository, no subfolder in one and no folder above one still has an old private file. The other checkouts get the change through git, and there an old private file would hide `AGENTS.md`. The folder that holds the worktrees is above them and not above the main checkout, so looking at one checkout is not enough.
- Git tracks no `CLAUDE.md` in a subfolder and no `.claude/CLAUDE.md`, neither in the commit the branch starts from nor in any checkout. One that git does not track, such as in a folder of installed packages, does not count. A session that starts in such a subfolder reads the shared rules and the subfolder's today. In a trial with the top file moved alone it got only those of the subfolder. The user moves these files.
- Claude Code is not installed, or is version 2.1.281 or later. Version 2.1.277 brought the reading of `AGENTS.md`; before 2.1.281 some sessions still did not, for example with telemetry off ([documentation](https://code.claude.com/docs/en/memory.md#when-agents-md-support-is-unavailable)). When several are installed, the oldest one that is found counts.
- The user's setting "Project instructions" is not `claude-md` or `managed-only`, and the plugin of Claude Code that reads the file is not switched off.

A personal project can have other contributors. The report therefore says what they will notice: a Claude Code older than 2.1.277 finds no shared rules any more, and neither does somebody who keeps a `CLAUDE.local.md` of their own, because that file hides `AGENTS.md` (DSGN-Q). They can rename it, or set "Project instructions" to `claude-md-and-agents-md`. Whether a service that reviews pull requests with Claude reads `AGENTS.md` is UNKNOWN; a project that uses one asks first.

**A company project.** The team's `CLAUDE.md` is not changed: no commit adds a line to it, and the project gets no branch for it ([ARD-AL](../decision-history/walter-worker-decision-history-02-project-files.md#ard-al)). Until 2027-01-01 the commit added a sentence and the line `@AGENTS.md` at its end ([ARD-AF](../decision-history/walter-worker-decision-history-02-project-files.md#ard-af)); the trials of that form are in the history of this document (version 0.9.0). Claude Code now reads `CLAUDE.md` alone by itself, because that file hides `AGENTS.md`, and gets `AGENTS.md` by the third text below. The only commit in a company project is one for an `AGENTS.md` that the team tracks.

**`AGENTS.md` in a company project.** The team works with `CLAUDE.md`. The user's own file there is `AGENTS.md`, it says that `CLAUDE.md` is to be read too, and every agent is to have both ([ARD-AJ](../decision-history/walter-worker-decision-history-02-project-files.md#ard-aj)). It holds one sentence: read `CLAUDE.md` and `AGENTS.local.md` in this folder too, when they are there. Since [ARD-AL](../decision-history/walter-worker-decision-history-02-project-files.md#ard-al) it also holds the private text: the move appends the text of `CLAUDE.local.md` to it (DSGN-T), and writers write there after the move (DSGN-S). When the move makes the file, the moved text comes first and the sentence after it, because `ww upgrade` moves the private files before it looks at the shared ones. Nothing is copied from `CLAUDE.md`. The user can write more into it.

| Found in a checkout | What `ww upgrade` does |
|---|---|
| no `AGENTS.md`, also none in the commit the branch starts from | makes one with the sentence, after git was told to ignore it (`info/exclude`, as in DSGN-T). It is in no commit |
| an `AGENTS.md` that git does not track | it is the user's own: it gets the sentence at its end when it does not name `CLAUDE.md`, after a copy, and git is told to ignore it |
| an `AGENTS.md` that git tracks | it is the company's: the commit on the local branch adds the sentence when the file does not name `CLAUDE.md`, or does not name `AGENTS.local.md` while a checkout has that file. The private text goes to `AGENTS.local.md`, which the hand-over brings until the branch is merged |
| one of the two is a link to the other | nothing: every agent reads the one text already, which a trial showed |
| no `CLAUDE.md` | nothing |

A new worktree gets the user's own `AGENTS.md` from the checkout it is made from, as it gets the private notes (DSGN-S), because git does not bring an ignored file along.

The entry in `info/exclude` names the file at the top only (`/AGENTS.md`), so that an `AGENTS.md` that the team puts into a subfolder still shows in `git status`. Outside git every `AGENTS.md` is the user's own: there is no commit, so it gets the sentence after a copy, and a folder without one gets one.

**Both files in every agent.** The sentence alone is not enough: Codex and OpenCode read `AGENTS.md` and then no longer the `CLAUDE.md` beside it. With the sentence they had the sentence and not the text. So each agent gets the missing file in a way that does not depend on the model, and the sentence is the second means. All of this was tried on 2026-12-28 with a word in each file; "once" is how often the word was in the request. "The lines" are the two that a company's `CLAUDE.md` got before ARD-AL; the rows without them are the state now:

| Agent | Tried | `CLAUDE.md` | `AGENTS.md` |
|---|---|---|---|
| Claude Code 2.1.349 | `CLAUDE.md` with the two lines, `AGENTS.md` with the sentence | once | once |
| | the same, and `@CLAUDE.md` in `AGENTS.md` in place of the sentence | once | once |
| | the same as the first, from a subfolder | once | **not at all** |
| | from a subfolder, and a hook hands `AGENTS.md` over | once | once |
| | `CLAUDE.md` without the lines | once | **not at all** |
| | without the lines, and a hook hands `AGENTS.md` over | once | once |
| | with the lines and the setting `claude-md-and-agents-md`, at the top and from a subfolder | once | once |
| Codex 0.180.0 | both files | **not at all** | once |
| | both files, and `project_doc_fallback_filenames = ["CLAUDE.md"]` in the user's settings | **not at all** | once |
| | both files, and a hook hands `CLAUDE.md` over | once | once |
| OpenCode 1.19.5 | both files | **not at all** | once |
| | both files, and the plugin adds `CLAUDE.md` to the setting `instructions` when it is loaded; also from a subfolder | once | once |
| | the same without an `AGENTS.md` | once | - |

- **Claude Code** gets a third text by the hand-over, with hook entries of its own like the other two (DSGN-R): `AGENTS.md`, when `hidden_by` names something for it, which the company's `CLAUDE.md` always does now, or when the session starts in a subfolder. With the setting `claude-md-and-agents-md` it says nothing, because Claude Code then reads the file itself. When that `AGENTS.md` is the user's own, the text says so and that the user expects it to be followed, because it holds the private text.
- **Codex** gets `CLAUDE.md` when an `AGENTS.md` is beside it: at the start as the last part of the message of `on-session-start.sh`, and in a helper by the third entry. Its fallback names do not help, because Codex uses them only in a folder without an `AGENTS.md`.
- **OpenCode** gets it from the plugin, which adds the path of the file to `instructions` in memory. No settings file is written. OpenCode then reads the whole file itself, and once also where it would have read it anyway. That its helpers get it too is an inference: the setting is one for all sessions. IMPL-AG tries it.

There is no circle. Claude Code took each file once even when each had an `@` line to the other, and Codex and OpenCode fill in no `@` lines. `AGENTS.md` still gets a sentence, because an `@` line tells those two nothing.

The third text has the limit of the other two in Claude Code, 9,500 characters. Codex keeps 48,000 bytes of what a hook says with today's `additionalContextLimit` of 12,000: in a trial 47,000 letters arrived whole and 49,000 did not, and 15,500 Chinese characters did and 16,500 did not. `CLAUDE.md` comes last there and gets what the rest of the message leaves (DSGN-R). The entry itself is not changed for this, because Codex would skip it until the user approves it again. A text that is cut says where the rest is, as in DSGN-R, and a third text that did not arrive is treated like a missing private one.

**The user's own `AGENTS.md` can be overwritten by git.** This holds in every checkout in git, of any kind: after the move a project of no kind or a personal one without a shared file keeps the private text there too ([ARD-AM](../decision-history/walter-worker-decision-history-02-project-files.md#ard-am)). Git takes an ignored file for one that nobody needs. When the team commits an `AGENTS.md` of its own, `git pull` puts it in the place of the user's without a word, which two trials showed. Without the entry in `info/exclude` git refused the pull and nothing was lost, but then the file is one `git add .` away from the team's repository. So the entry stays, and the start of each session copies the user's own `AGENTS.md` to `~/.ww/backups/` when it changed: the one at the top and each in a subfolder that an entry of `info/exclude` names, as walter-worker writes them, in `~/.ww/backups/own-agents-md/<path of its folder>/AGENTS.md`, which only the user can read and which only a newer text of the user's own replaces. When git tracks an `AGENTS.md` where the user's own was, the user is told once, with the path of the copy. What was written after the last start of a session is not in the copy. Rules that must not be lost are safer in `AGENTS.local.md`, a name that a team has less reason to commit; the report of `ww upgrade` says so for each project whose own `AGENTS.md` in git it wrote.

`ww check` names a company project whose `AGENTS.md` does not name `CLAUDE.md`. `ww uninstall` names the user's own `AGENTS.md` files of every project with the private ones (DSGN-V), because git still ignores them, and where a `CLAUDE.md` is beside one, without walter-worker Codex and OpenCode have only the sentence there.

The private file is ignored through `info/exclude`, as everywhere, and the company's `.gitignore` stays as it is. The private files themselves are moved as everywhere (DSGN-T): into the user's own `AGENTS.md`, or into `AGENTS.local.md` where the team tracks an `AGENTS.md`. The obstacles above do not matter here, because `CLAUDE.md` is read in any case.

<a id="dsgn-v"></a>

### DSGN-V — Older sessions and programs, a stopped run, and the way back

This implements PRD-AN, PRD-AO and PRD-AR.

**What an older one does.** A session keeps the hooks it was started with. One from before this change knows only the old name. When its file is gone, its edit gate refuses every edit, because it finds no feature: `feature_gate.py` of `5d5f66bd` did so in a trial with only the new file. After its conversation is shortened, the private context is missing from it, which a trial showed too. The gate looks at the repository of the edited file and not at the one the session was started in (`feature_gate.py:204`), so by inference an older session in one project can be stopped in another.

**So the whole machine waits** ([ARD-AC](../decision-history/walter-worker-decision-history-02-project-files.md#ard-ac)). `ww upgrade` moves nothing as long as one of these is old, and names each with what to do:

| What | How it is known | What the user does |
|---|---|---|
| a running session of Claude Code | it has no mark of the hand-over (DSGN-R). Which sessions run is the list of the Live page | end it, or resume it |
| a running session of Codex | it has a folder and no mark in it. Without a folder none of walter-worker's hooks ran in it, for example because the user has not approved them: then no gate can stop it, and it never got the private text | end it, or resume it |
| the plugin of Claude Code or of Codex | the installed copy has no `on-private-context.sh` | update the plugin |
| the hand-over in Claude Code | the plugin is off or `disableAllHooks` is set, so that nobody would get the text under the new name | switch it on |
| the checkout whose plugin OpenCode loads | the same, in the folder that OpenCode's settings name. `ww check` knows that folder, and by the plugin's mark whether it is loaded (`cli_check.py:316,332`) | pull that checkout |

**The running sessions and the yes** ([ARD-AK](../decision-history/walter-worker-decision-history-02-project-files.md#ard-ak)). A plugin, a checkout of OpenCode or a hand-over that is off always stops the run. Running sessions without the mark stop it too, unless `ww upgrade` runs at a terminal and is no dry run: then it names each of them with the command that resumes it, and asks whether to move the files although they run. On a yes it moves them, and the report lists those sessions under "To start again", because every edit is refused in them until then. Without a terminal, or on a no, nothing is moved. The step that moves the first file also switches the name for new private files on this machine (`~/.ww/status/`, `project_files.switched`), so that a new file gets the new name from then on (DSGN-S). A run in which every file is left as it is, for example because git tracks each of them, does not switch (review of part 2).

A session of OpenCode itself never counts as old: it has no folder, and it runs the scripts of that checkout, which are new as soon as the checkout is.

A plugin counts although no session of it runs, because one could start tomorrow. When the list of sessions cannot be read, nothing is moved and the report says what could not be read. Where Codex keeps an installed plugin is UNKNOWN here; IMPL-Z finds it out. Until the program can read it, it takes a Codex that has walter-worker's hooks for old and says so.

What this does not see is a `ww` that somebody starts from another old checkout, and an editor with the old file open. Either can write a new `CLAUDE.local.md` after the move. Then both names are there with different texts: both are read, nothing is lost, and the next start of a session says so (DSGN-R). A process that ran on, such as an open `ww dashboard`, shows no feature for a moved checkout until it is started again; the service of the web dashboard is restarted after each build (`installer.py:390`).

**A stopped run.** Each step can be repeated. The entry for git comes first, so the text is never open to a commit. The copy comes before the file is touched. The new name is a second name for the same file (a hard link), so there is never half a file under it, and it is never given over another file. The old name goes after that. A run stopped in between leaves two names with the same bytes, and the next run removes the old one. On a disk without hard links the text is written to a temporary file first, and that gets the name. When the text goes into the user's own `AGENTS.md` (DSGN-T), the copy holds both files, the new text of `AGENTS.md` is written in one step (`config.write_whole`), and the old name goes after that. A run stopped in between leaves the bytes of the old file in `AGENTS.md` and the old file beside it; the next run sees the bytes there, appends nothing and removes the old file. The work on a shared file leaves at most a branch or a temporary worktree; the next run names them.

**The way back.** There is no command for it, because the newer program would go on with the new names. The copies are in `~/.ww/backups/<time>-project-files/`, which only the user can read.

- *The old state as it was:* `ww restore project-files` puts the old files of the last run back in their places. One run makes one folder of copies, however long it takes: a commit hook of seconds made two (probe s41). A file that one run changes twice, as the user's own `AGENTS.md` by the append and by the sentence, is copied once, before the first change: a second copy went to a folder of its own, `<time>.001-project-files`, which the command took as the newest, and it put back the file as it was between the two changes (probe p9). Then the new ones are deleted by hand; the report of the run lists them, and the folder of the copies shows the same paths.
- *The old name with today's text,* for an older walter-worker: rename each file by hand, from the same list. Until then the older program finds no feature, and its gate refuses edits.
- *A shared file:* `git branch -D` before the merge, `git revert` after it.

The entries in `info/exclude` stay; they do no harm.

**When walter-worker is removed,** nothing hands over `AGENTS.local.md` any more, and only the sentence in the shared file leads to it. The uninstaller lists the private files it knows. It says that Claude Code reads such notes by itself under the name `CLAUDE.local.md`, and that a file of this name hides `AGENTS.md`. It renames nothing.

<a id="dsgn-w"></a>

### DSGN-W — Nothing is hidden in silence

This implements PRD-AJ.

A file that hides `AGENTS.md` can come back after the move in several ways. Claude Code's `/init` tells the model to create a `CLAUDE.md`. A colleague commits one, or a branch brings one: in the reviewer's trial such a merge ended without a message and with both files. So three places look for it ([ARD-AE](../decision-history/walter-worker-decision-history-02-project-files.md#ard-ae)).

**A `CLAUDE.md` with the line `@AGENTS.md` hides nothing,** and none of the three says anything there. **A company's `CLAUDE.md` does hide `AGENTS.md`,** since walter-worker no longer adds that line (ARD-AL). There the third text hands `AGENTS.md` over (DSGN-U), so the start and the gate say nothing about it, unless the hand-over failed.

**The start of a session.** In a catalog project the start script of a Claude Code session asks `hidden_by` for the working folder; Codex and OpenCode read `AGENTS.md` whatever lies beside it. When an `AGENTS.md` there or above is hidden, the user gets one line with the reason and the way out, which is the setting `claude-md-and-agents-md`. The model gets one sentence: which `AGENTS.md` was not loaded, and that it should be read before anything is changed. Codex is told today in the same way about a `CLAUDE.md` without an `AGENTS.md`.

**The edit gate.** It does two things, and only in catalog projects, as with its other checks:

- When `AGENTS.md` was not loaded at the start of a Claude Code session, its first edit is refused once with the same sentence, like a missing hand-over (DSGN-R). The next try goes through. Here the transcript counts and not the guess of the start (DSGN-S, "Imports"): a wrong notice refuses nothing, and a hidden file that the start did not see is told now. When the transcript says nothing, the guess stands.
- An edit that would make a `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md`, at the top or in a subfolder, is refused when the project has an `AGENTS.md` and none of the three at its top. With the setting `claude-md-and-agents-md` it is not. The refusal names the right file. A `CLAUDE.md` with the line `@AGENTS.md` is let through. So is a `CLAUDE.local.md`, as long as new private files get that name (DSGN-S). The user can make any of them by hand.

**Once for each change.** Some of these states last, and rightly: two files in a personal project that both have text of their own, or a setting that the user wants as it is. So the user's line and the refused edit come once for each change, not in every session ([ARD-AH](../decision-history/walter-worker-decision-history-02-project-files.md#ard-ah)). The program keeps, for each checkout, what it has told: which `AGENTS.md`, hidden by which files or setting, or which private files were not handed over. The record is a file in `~/.ww/status/`, where the start script already keeps when it last spoke about `ww setup` (`on-session-start.sh:144`). When that list changes, it speaks again; an edit of the text in the files is no change. When the state is gone, the record goes too. After that `ww check` goes on naming the state, and so does the status line where it has something to say. The one sentence for the model stays in every session, because each new session needs it to find the rules, and it stops nobody.

The gate sees the edits that an agent makes with its own tools. A file that a command makes in another way is found at the next start.

**`ww check`** gets a check named `project files`. It changes nothing. It fails only when a private file under the new name is there and cannot be handed over. Everything else is listed and the check passes, because a failed check is told at the start of every session, and some of these states last. For each catalog project it reports, with the path and what to do:

- what hides `AGENTS.md`: a file that `hidden_by` finds in any checkout or above it, a `CLAUDE.md` in a subfolder that is not in an ignored folder such as `node_modules`, a Claude Code older than 2.1.281, or the setting "Project instructions" on `claude-md` or `managed-only`, which also stopped `AGENTS.md` in a trial. `~/.claude/CLAUDE.md` does not count;
- a private file that git tracks or does not ignore, and two private files with different texts;
- an `AGENTS.md` that does not name `AGENTS.local.md` when that file is beside it, and a company project with an `AGENTS.md` that does not name `CLAUDE.md`. A company's `CLAUDE.md` without lines is no finding any more (ARD-AL). The user's own `AGENTS.md` is a private file here too: git has to ignore it;
- a project whose kind is not answered, when its shared file depends on it (DSGN-U);
- a hand-over that cannot take place: the plugin is off, `disableAllHooks` is set, or the installed version has no entry for it.

It recommends the setting `claude-md-and-agents-md`, with which a forgotten private file hides nothing, and does not set it: the setting is the user's.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Which names, and whether a Claude file stays | 人决定 | ARD-V |
| How Claude Code gets the private file | 人决定 | ARD-W, tried in DSGN-Q |
| When the files are moved | AI 查完人决定 | R8 of the issue; ARD-AA |
| Older sessions and programs | AI 查 | ARD-AC, tried in DSGN-V |
| Personal and company projects | 人决定 | ARD-AF, ARD-AL |
| Private text in the folders above | AI 查完人决定 | ARD-AD, tried in DSGN-Q |
| Codex: hand-over to a helper and after shortening | AI 查 | tried in DSGN-Q: QUES-M |
| Teammates | AI 查 | tried in DSGN-Q |
| Whether a model follows a handed-over rule as strictly | AI 查完人决定 | UNKNOWN: IMPL-AF |
| Whose `AGENTS.md` it is in a company project, and that both files are read | 人决定 | QUES-O, ARD-AJ |
| `AGENTS.md` as the user's file for every project, with the private text where git has none | 人决定 | ARD-AL; the readings of the lead and the agent there are not confirmed yet |
| How each agent gets both files there | AI 查 | tried in DSGN-U |
| One command, a commit on a branch, the folders above | 人决定 | the owner said yes: QUES-N |
| Whether Cursor reads any of the old names | AI 查 | UNKNOWN: its page on rules does not say |

## Test Strategy

The cases are in the [test plan](../test-plan/walter-worker-test-plan-project-files.md), written before the code; each task of the plan is done when its cases pass. The trials of DSGN-Q can be repeated without an account: a server on the own machine that keeps the requests is enough. Real sessions of Claude Code and of Codex are needed for IMPL-AF, before any private file gets the new name.

## Alternatives Considered

The ways to give Claude Code both files are in DSGN-Q. The other rejected options are in the [decision history](../decision-history/walter-worker-decision-history-02-project-files.md).

## Drawbacks

- Claude Code's own lists of loaded files, `/memory` and `/context`, do not show the private files.
- The private text no longer stands under Claude Code's words that such instructions override its defaults (DSGN-Q).
- A checkout's private text over 9,500 characters is no longer read whole by Claude Code, and the files above share as much again.
- `@path` lines in a private file are no longer filled in for Claude Code.
- The user's private text and, in a company project, the sentence to `CLAUDE.md` share one file, `AGENTS.md`. In any checkout in git a team that commits an `AGENTS.md` later puts it in that file's place with `git pull`; the copy of DSGN-U keeps the last text.
- A company project keeps two shared files. A long `CLAUDE.md` reaches Codex only up to the limit of its hook, and a long `AGENTS.md` that is handed over to Claude Code only up to 9,500 characters.
- Each checkout of a company project has its own copy of the user's `AGENTS.md`. Copies that are changed later differ.
- In a company project a `CLAUDE.md` in a subfolder reaches Codex no more than today.
- A helper that did not get the text is not noticed: the mark is one for the session.
- One session that nobody ends keeps the whole machine waiting. Everything goes on working under the old names meanwhile.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A model follows a handed-over rule less strictly | The two sentences of DSGN-Q; IMPL-AF asks a real model before a version with the new name is released |
| `git pull` overwrites the user's own `AGENTS.md` in a checkout in git | A copy at the start of each session, and a notice with its path (DSGN-U, ARD-AM) |
| All hooks are off, and nothing in the session can say so | `ww check`, and the sentence in the shared file. The owner accepted in the issue that the hook is the only way |
| A company's file is changed as if it were the user's own | The kind is answered by the user and never guessed; the change waits on a local branch; nothing is pushed |
| Claude Code changes the limit, or what hides `AGENTS.md` | The start of a session and `ww check` name what they know, and the trials can be repeated for a new version |
| A colleague or another machine still has old private files when a shared file has moved | The report before the merge; there, the line at the start of a session |

## Reversibility

DSGN-V, "The way back".

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | DSGN-P to DSGN-W (cicidi/walter-worker#286) |
| 0.2.0 | 2026-12-28 | After a review with 23 points: one mover, the shared file on a local branch, the folders above are handed over, the machine waits for older programs, nothing is hidden in silence (ARD-AA to ARD-AE); `--undo` is gone. Personal and company projects (ARD-AF) |
| 0.3.0 | 2026-12-28 | After a second look with nine points: a default branch that cannot be told, who leaves the mark, `hidden_by` and the setting, once for each change (ARD-AH), a company's `AGENTS.md` (ARD-AI, QUES-O), a real model before the release (IMPL-AF); `ww init` leaves `.gitignore` alone |
| 0.4.0 | 2026-12-28 | The owner's answers to QUES-N and QUES-O: in a company project `AGENTS.md` is the user's own file, and every agent gets both files without relying on the model (ARD-AJ) |
| 0.5.0 | 2026-12-28 | What the building of IMPL-W, IMPL-X, IMPL-AA and IMPL-Y showed: where Claude Code reads the setting, writes in one step, both files when a rule or a feature ends, when `ww check` fails, both names ignored |
| 0.6.0 | 2026-12-28 | After the review of the first part (`c09731f0`): new private files keep the old name until the machine is moved (ARD-AK), files below the start folder, no text twice, imports as Claude Code reads them and the transcript, git that gives no answer, the limit with emoji and many folders, files that cannot be written |
| 0.6.1 | 2027-01-01 | After the second review of the first part: git in a cloned folder starts no program of that folder's config |
| 0.7.0 | 2027-01-01 | DSGN-V: what IMPL-Z built, the yes at a terminal for running sessions and the switch of the name for new files (ARD-AK) |
| 0.8.0 | 2027-01-01 | DSGN-U and DSGN-W: what IMPL-AB built. A dry run asks no kind; a project whose shared file does not depend on it is neither asked nor named; the temporary worktree in `~/.ww/shared-file/` gets the branch only after the commit; only the commit runs hooks |
| 0.9.0 | 2027-01-01 | DSGN-U and DSGN-R: what IMPL-AG built. The entry in `info/exclude` for the user's own `AGENTS.md` counts at the top only; outside git every `AGENTS.md` is the user's own; where the copies against `git pull` are; a `CLAUDE.md` without room in the message of Codex is named |
| 0.10.0 | 2027-01-01 | ARD-AL: `AGENTS.md` is the user's file for every project. DSGN-P gets the user's own `AGENTS.md`; DSGN-R hands it over once; DSGN-S reads it as a private file and writes to it after the move; DSGN-T decides where the text goes, with a flowchart and a table for `AGENTS.md`; DSGN-U no longer changes a company's `CLAUDE.md`; DSGN-V finishes a stopped append; DSGN-W loses the finding about the two lines |
| 0.10.1 | 2027-01-01 | After the review of `c9656583`: git uses no git folder of a clone and fetches nothing; whose file it is; a `.git` that is no repository; each block once, in the file the writer picks; before the move that is the old name (part 1, merged) |
| 0.10.2 | 2027-01-02 | After the review of `3a513dc8`: the rules stay where the written file has no block; the top of a repository and a rule for everything make no package's folder, and a file left out is named; `protocol.ext.allow` and `protocol.file.allow` (part 1, merged) |
| 0.11.0 | 2027-01-02 | After the review of part 2 (`ee467d53`), ARD-AM: the copy, the notice, the line of the report and the note of `ww uninstall` for the user's own `AGENTS.md` in every checkout in git; "git has an `AGENTS.md`" counts every branch and checkout; the kind of the top decides from the commit of DSGN-U, which adds with `git add -f`; a package's file stays; a personal project outside git gets one `AGENTS.md`; a file is copied once in a run, so restore gets the state before it; "the same text" is the end of `AGENTS.md`; the append keeps the narrower mode; no switch when every file was left; no move when the home changed after the start; git is asked about ignored folders with names between NUL and without quoting, so that a folder name that is not ASCII is found (note G of the review of `9095c5d8`) |
| 0.11.1 | 2027-01-02 | After the re-review of `ce77b600`, ARD-AM points 3 to 5: the user's own `AGENTS.md` in the way of the branch goes to `AGENTS.local.md` first; every own `AGENTS.md` of a checkout is copied at the start of a session; one run is one folder of copies; "the same text" starts at a line start |
