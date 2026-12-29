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
| ARD-Z | 2026-12-28 | The private text is handed over by hook entries of its own, also outside the catalog, and only the file of the session's own checkout. The agent. |
| ARD-Y | 2026-12-28 | A repository in which a session from before this change runs waits with the move, and is written to under the old name until then. The agent. |
| ARD-X | 2026-12-28 | `ww upgrade` moves the files. It ignores the new name through the repository's own list, merges no texts, and leaves the change of a shared file uncommitted and announced to git. The agent. |
| ARD-W | 2026-12-28 | Claude Code gets the private file from a hook, as Codex does, and not from a file of its own that points there. The owner. |
| ARD-V | 2026-12-28 | A project's shared rules are in `AGENTS.md` and its private context in `AGENTS.local.md`. No `CLAUDE.md` and no `CLAUDE.local.md` stays, and both are migrated automatically. The owner. It replaces ARD-S. |

## Evidence Appendix

<a id="ard-z"></a>

### ARD-Z

**Depends on:** ARD-W

Claude Code allows 10,000 characters for each hook and replaces a longer text by a preview. The message at the start of a session is already allowed 8,600 for two of its parts, so the private text would push the whole message out. Two entries arrived whole in a trial with 9,900 characters each (design DSGN-Q, DSGN-R).

Outside the catalog nothing was told to a model until now (install-and-uninstall ARD-V). Claude Code read the old private file in every folder, though, so without this exception a project outside the catalog would lose its notes with the new name.

That only the checkout's own file is handed over is R5 of the issue, marked there as the agent's decision. What it takes away is put before the owner in QUES-L.

Rejected: one entry for everything, for the reason above. Rejected: raising the limit with `additionalContextLimit`, because Claude Code 2.1.349 ignored it in the trials.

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

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | ARD-V to ARD-Z (cicidi/walter-worker#286) |
