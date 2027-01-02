---
feature: walter-worker
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker — Decision History, part 02 (the project's two files)

This is a part of the [decision history](walter-worker-decision-history.md). It holds the decisions about `AGENTS.md` and `AGENTS.local.md` (cicidi/walter-worker#286). The behavior is in the [design part](../design/walter-worker-design-project-files.md). The identifiers begin at ARD-V, because the branch `feat/275-answer-codex` holds an ARD-U that is not merged yet.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-AK | 2026-12-28 | A new private file keeps the old name until this machine has been moved. The step that moves the files switches the name, and it names every open session that has to be started again before it asks for the yes. The lead; confirmed as decided in the lead's brief of 2027-01-01 for cicidi/walter-worker#286. |
| ARD-AJ | 2026-12-28 | In a company project the team's file is `CLAUDE.md` and the user's own is `AGENTS.md`. Each leads to the other, and every agent gets both. The owner. That `AGENTS.md` stays out of git unless the team has committed one, and how each agent gets both, is the lead's reading; the owner has not confirmed it yet. |
| ~~ARD-AI~~ | 2026-12-28 | ~~walter-worker makes no `AGENTS.md` in a company project. Where one stands, Codex and OpenCode are told to read `CLAUDE.md` too, and the user is told. The lead.~~ Replaced by [ARD-AJ](#ard-aj). |
| ARD-AH | 2026-12-28 | A state that the user knows and leaves is told, and an edit refused for it, once for each change. After that only `ww check` names it. The lead; the owner has not confirmed it yet. |
| ARD-AF | 2026-12-28 | In a personal project `CLAUDE.md` becomes `AGENTS.md`. In a company project it stays and gets lines that lead to `AGENTS.md` and `AGENTS.local.md`. The owner. The user says which kind a project is, and it is never guessed. |
| ARD-AE | 2026-12-28 | Whenever `AGENTS.md` is hidden or the private context cannot be handed over, somebody is told. The lead; the owner has not confirmed it yet. |
| ARD-AD | 2026-12-28 | The private files in the folders above are handed over too, as a second text. The lead; the owner confirmed it on 2026-12-28. |
| ARD-AC | 2026-12-28 | Nothing private is moved on a machine as long as an older session runs or an agent's installed walter-worker is older. The lead; the owner has not confirmed it yet. |
| ARD-AB | 2026-12-28 | The change of a shared file is one commit on a new local branch, made in a temporary worktree and not pushed. The lead; the owner confirmed it on 2026-12-28. |
| ARD-AA | 2026-12-28 | Only `ww upgrade` moves files, and it does not ask before it moves private ones. A command that writes never moves anything. The lead; the owner confirmed it on 2026-12-28. |
| ARD-Z | 2026-12-28 | The private text is handed over by hook entries of its own, also outside the catalog. The agent. Its last part, only the file of the session's own checkout, is changed by [ARD-AD](#ard-ad). |
| ~~ARD-Y~~ | 2026-12-28 | ~~A repository in which a session from before this change runs waits with the move, and is written to under the old name until then. The agent.~~ Replaced by [ARD-AC](#ard-ac). |
| ~~ARD-X~~ | 2026-12-28 | ~~`ww upgrade` moves the files. It ignores the new name through the repository's own list, merges no texts, and leaves the change of a shared file uncommitted and announced to git. The agent.~~ Replaced by [ARD-AA](#ard-aa) and [ARD-AB](#ard-ab). |
| ARD-W | 2026-12-28 | Claude Code gets the private file from a hook, as Codex does, and not from a file of its own that points there. The owner. |
| ARD-V | 2026-12-28 | A project's shared rules are in `AGENTS.md` and its private context in `AGENTS.local.md`. No `CLAUDE.md` and no `CLAUDE.local.md` stays, and both are migrated automatically. The owner. It replaces ARD-S. |

## Evidence Appendix

The identifier ARD-AG is not used here, because the branch `fix/299-bats-macos` holds one that is not merged yet.

<a id="ard-ak"></a>

### ARD-AK

**Depends on:** ARD-V, ARD-AA, ARD-AC

IMPL-Y gave each new private file the new name, and named the older sessions of the same checkout. The review of `c09731f0` showed what that misses: a session that was opened before the update makes a new worktree with the new `ww`, which writes only `AGENTS.local.md` there. The old gate finds no feature in it and refuses each edit, and no warning reaches the session, because it runs in another checkout. That is the state ARD-AC wanted to rule out for the move, and it holds for new files just as well. So there is one switch for the whole machine.

Rejected: writing both names, because the old one hides `AGENTS.md` and two copies drift apart. Rejected: warning every session at each new file, because the warning comes to the terminal of the command and not into the session.

<a id="ard-aj"></a>

### ARD-AJ

**Depends on:** ARD-AF, ARD-AB, ARD-W

The owner, in a session on 2026-12-28, in answer to QUES-O: 「我用公司电脑,team 用claude.md 所以我的文件改成AGENTS.md 然后告诉还要看claude.md 两个都要看」. In English: I use a company computer, the team uses CLAUDE.md, so my file becomes AGENTS.md, and it says to look at CLAUDE.md too; both have to be read. This replaces ARD-AI.

*The lead's reading, for the owner to see.* An `AGENTS.md` that walter-worker makes there is the owner's own. It is kept out of git and out of every commit, so the team gets no file it did not ask for. One that the team has committed gets the sentence on the local branch. The private notes, today `CLAUDE.local.md`, become `AGENTS.local.md` as everywhere. The words "my file becomes AGENTS.md" could also mean that the notes go into `AGENTS.md`. They do not have to, because the owner's answer to QUES-K names both `AGENTS.md` and `AGENTS.local.md` for company projects, and walter-worker writes a feature's entries into the private file of every project.

*How both are read.* "Both have to be read" cannot rest on a sentence that a model may or may not follow. The trials in design DSGN-U found a sure way in each agent. Rejected for Codex: its fallback names, which it does not use beside an `AGENTS.md`. Rejected for OpenCode: a change of the user's settings file, because the plugin can do the same in memory. Rejected for all: the text of `CLAUDE.md` copied into `AGENTS.md`, because the copy gets old.

*What it costs.* Git overwrites an ignored file without a word when the team commits one of that name. That is why a copy is kept.

<a id="ard-ai"></a>

### ARD-AI

**Depends on:** ARD-AF

The lines of ARD-AF invite an `AGENTS.md` beside a company's `CLAUDE.md`. In trials Codex 0.180.0 and OpenCode 1.19.5 then read only the `AGENTS.md`, so the company's rules were gone for both and nobody was told. The start message reaches both agents and changes no file of the company.

**后来的修改。** The owner wants an `AGENTS.md` of their own there. Replaced by [ARD-AJ](#ard-aj).

<a id="ard-ah"></a>

### ARD-AH

**Depends on:** ARD-AE

This changes how often ARD-AE speaks. Two files with text of their own can stay so for ever, and rightly. A refused edit in every session would then be a price without a use. What counts as a change is which files or which setting are the cause, not the text in them.

The sentence for the model stays in each session. It stops nobody, and without it a new session does not know that there are rules it was not given. Rejected: an answer "I know this one" that the user gives, because the record does the same without a question.

<a id="ard-af"></a>

### ARD-AF

**Depends on:** ARD-V, ARD-AB

The owner, in a session on 2026-12-28, in answer to QUES-K: 「对于我的个人项目的, claude 改名AGENT.md 2 另一个是公司项目的要在claude md 里面加上 还要看AGENTS.md 和AGENTS.local.md」. In English: for my personal projects, rename the Claude file to AGENT.md (read as `AGENTS.md`, the name of ARD-V); in a company project, add to the CLAUDE.md that AGENTS.md and AGENTS.local.md are to be read too. For company projects this changes the "no `CLAUDE.md` stays" of ARD-V.

*How the kind is known.* The agent worked this out. The catalog holds nothing that says it: `team` and `owners` are free texts, and a repository's address says who hosts it. So the user is asked once, and the answer stands in the catalog. A wrong guess in one direction changes a company's file; no guess costs one question. Rejected: taking an unanswered project for a company one, as the skill research of the-super-lab does for a topic, because that too would make a change nobody asked for.

*The form of the lines.* A sentence for both files and an `@` line for `AGENTS.md`, by the trials in design DSGN-U. Rejected: an `@` line for `AGENTS.local.md`, because the text then arrives twice beside the hand-over. Rejected: a sentence alone, because `AGENTS.md` then does not arrive by itself. Rejected: `@` lines alone, because in a session that starts in a subfolder they do nothing, without a word.

*Automatic.* For a personal project the commit is made without a further question. It changes nothing the user works with until the branch is merged.

<a id="ard-ae"></a>

### ARD-AE

**Depends on:** ARD-V, ARD-W

The review of 2026-12-28 showed that a session loses the shared rules without a word when a Claude file comes back, when an old private file is left in another worktree or in the folder of the worktrees, and when a session starts in a subfolder with a `CLAUDE.md` of its own. The first version of the design told it only to somebody who ran `ww check`. The issue itself asks that a failed hand-over is seen.

The edit gate refuses once and not for good: the refusal reaches the model whatever else failed, and a second refusal would lock out a session that can do nothing about the cause. Rejected: refusing every edit until the file is gone. Rejected: a card on the Live page beside the status line, because one place that works without the plugin is enough.

**后来的修改。** It speaks once for each change and not in every session ([ARD-AH](#ard-ah)).

<a id="ard-ad"></a>

### ARD-AD

**Depends on:** ARD-W, ARD-Z

R5 of the issue, marked there as the agent's decision, hands over only the checkout's own file. The review showed what that takes away: the file in the folder that holds the worktrees, the notes that `ww memory refresh` and the autoworker write into the home folder's file, and the main checkout's file for a worktree inside it. All three reach Claude Code today. A second hook entry has 10,000 characters of its own, and both arrived whole and once in every kind of session that was tried (design DSGN-Q). So nothing has to be taken away.

Rejected: one entry for all files, because a long file above could push out the checkout's own.

<a id="ard-ac"></a>

### ARD-AC

**Depends on:** ARD-V

A session keeps the hooks it was started with. With only the new file in the checkout, the edit gate of `5d5f66bd` refused an edit, and a running session had lost the private text after its conversation was shortened. ARD-Y let each repository wait for its own sessions. The review found two gaps in that. An agent whose installed walter-worker is old can start such a session the day after the move. And the gate looks at the repository of the edited file, so a session elsewhere can be stopped too. One rule for the whole machine closes both. It also needs no writing under the old name, which ARD-Y had as an exception to R1.

Rejected: moving at once and telling the user to restart every session, because a refused edit in the middle of a task looks like a fault. Rejected: a link under the old name, because in a trial it hid `AGENTS.md` as the file itself does.

<a id="ard-ab"></a>

### ARD-AB

**Depends on:** ARD-V

ARD-X left the change in the working folder and announced the new file to git (`git add --intent-to-add`). The review tried that state, and the author repeated the two worst cases: `git restore .` leaves an empty `AGENTS.md` beside the old `CLAUDE.md`, and a merge of an unrelated change refuses to run. A plain rename lets `git commit -a` commit the removal alone. A staged one stopped every real merge in the reviewer's trial. None of the three is safe to leave in a folder where somebody works.

A commit on a branch of its own changes nothing there, and it can be looked at, merged, or deleted. It is a commit, though, and R10 of the issue says "commits nothing"; that is why the owner was asked, and said yes (QUES-N).

Rejected: pushing the branch or opening a pull request, because that shows the change to others before the owner has seen it.

<a id="ard-aa"></a>

### ARD-AA

**Depends on:** ARD-V

R8 to R10 of the issue name `ww upgrade`. It is one command for all projects and shows with `--dry-run` what it will do. In the first version a command that writes, such as `ww feature activate`, moved the file on its way. The review showed that a change of the standing rules would then have moved the file of every checkout before there was a list or a report. With one mover there is one set of rules.

It does not ask before it moves the private files, because each has a copy and both names are read. A machine that gets only updates of the plugin is told at the start of a session.

Two parts of ARD-X stay. *The repository's own list:* an entry in `info/exclude` holds for every worktree and changes no committed file, while a line in `.gitignore` would be one more change in each repository and is missing in a worktree on another branch. *No merging:* two different texts can hold two features, and only a person knows which is right.

Rejected: moving at the start of a session. It works, since Claude Code read the files after the hook had moved them in each of 7 trials. But it would change folders while other sessions work there and nobody looks. The folder of walter-worker itself was moved only by a command too (DSGN-L). Rejected: `ww upgrade --undo`, because the newer program would go on with the new names; the way back is in design DSGN-V.

<a id="ard-z"></a>

### ARD-Z

**Depends on:** ARD-W

Claude Code allows 10,000 characters for each hook and replaces a longer text by a preview. The message at the start of a session is already allowed 8,600 for two of its parts, so the private text would push the whole message out. Two entries arrived whole in a trial with 9,900 characters each (design DSGN-Q, DSGN-R).

Outside the catalog nothing was told to a model until now (install-and-uninstall ARD-V). Claude Code read the old private file in every folder, though, so without this exception a project outside the catalog would lose its notes with the new name.

That only the checkout's own file is handed over is R5 of the issue, marked there as the agent's decision. ARD-AD changes it.

Rejected: one entry for everything, for the reason above. Rejected: raising the limit with `additionalContextLimit`, because Claude Code 2.1.349 ignored it in the trials.

**后来的修改。** The files in the folders above are handed over too ([ARD-AD](#ard-ad)).

<a id="ard-y"></a>

### ARD-Y

**Depends on:** ARD-V

A session keeps the hooks it was started with. With only the new file in the checkout, the edit gate of `5d5f66bd` refused an edit, and a running session had lost the private text after its conversation was shortened. Leads and teammates of the owner run for a long time, so this would hit work under way.

This is an exception to R1 and R3 of the issue, which say that walter-worker never writes a `CLAUDE.local.md`. It ends by itself with the last older session.

Rejected: moving at once and telling the user to restart every session, because a refused edit in the middle of a task looks like a fault. Rejected: a link under the old name until the sessions are gone. In a trial such a link hid `AGENTS.md` from Claude Code as the file itself does. Rejected: keeping both files up to date, because two copies that are both written to drift apart.

<a id="ard-x"></a>

### ARD-X

**Depends on:** ARD-V

*The command.* R8 to R10 of the issue name `ww upgrade`. It is one command for all projects and shows what it will do. Rejected: moving at the start of a session. It works, since Claude Code read the files after the hook had moved them in each of 7 trials, 6 in print mode and 1 on the screen. But it would change folders while other sessions work there and nobody looks, and a shared file would be changed without anybody having asked for it. The folder of walter-worker itself was moved only by a command too (DSGN-L).

*The repository's own list.* R12 asks that the new name is ignored before it is written. An entry in `info/exclude` holds for every worktree and changes no committed file. Rejected: adding the name to `.gitignore`, because that leaves one more uncommitted change in each repository, and a worktree on another branch does not have it.

*No merging.* Two different texts can hold two features, and the edit gate accepts exactly one. Which text is right only a person knows. Rejected: appending one to the other; taking the newer one.

*Announced, not staged.* R10 says that nothing is staged. In a trial `git commit -a` then committed the removal of `CLAUDE.md` without the new file. `git add --intent-to-add` prevents that and stages no text. Rejected: a plain rename, for that reason. Rejected: a commit on a branch of its own, because the owner wants to see the change before a commit.

<a id="ard-w"></a>

### ARD-W

**Depends on:** ARD-V

The issue puts it to the owner's account: "No Claude file stays, not even one line that points to the new file; the hook hands the private context to Claude Code as it does to Codex". cicidi/walter-worker#284 had proposed a `CLAUDE.local.md` with the line `@AGENTS.local.md`; the owner chose #286 over it. The issue says that the hook is then the only way, and that the owner chose this knowingly.

The trials of 2026-12-28 agree with the choice (design DSGN-Q). The pointer of #284 would have hidden the shared rules from Claude Code: with `AGENTS.md` beside it, only the private text arrived.

Rejected: a pointer file. Rejected by the agent, on the evidence of the trials: the line `@AGENTS.local.md` in `AGENTS.md`, and a link in `.claude/rules/`. Neither is a Claude file by name, and both work without the plugin, but both fail without a word when a session starts in a subfolder. The first also changes a file that a team shares.

<a id="ard-v"></a>

### ARD-V

**Depends on:** none

The owner decided it in cicidi/walter-worker#286 on 2026-12-28: any of the three agents can be the main one, so the names shall belong to none. cicidi/the-super-lab#138, whose skills read the new names first, was released before.

From ARD-S one part stays: `AGENTS.md` holds the rules of a project for every agent.

Rejected: `AGENTS.override.md` for the private text, because Codex reads it in place of `AGENTS.md`.

**后来的修改。** In a company project the `CLAUDE.md` stays ([ARD-AF](#ard-af)).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | ARD-V to ARD-Z (cicidi/walter-worker#286) |
| 0.2.0 | 2026-12-28 | After a review: ARD-AA to ARD-AE of the lead, ARD-X and ARD-Y replaced, ARD-Z changed in part; ARD-AF of the owner |
| 0.3.0 | 2026-12-28 | ARD-AH and ARD-AI of the lead; ARD-AE changed in part |
| 0.4.0 | 2026-12-28 | ARD-AJ of the owner, with the lead's reading, replaces ARD-AI; the owner confirmed ARD-AA, ARD-AB and ARD-AD (QUES-N) |
| 0.5.0 | 2026-12-28 | ARD-AK of the lead |
