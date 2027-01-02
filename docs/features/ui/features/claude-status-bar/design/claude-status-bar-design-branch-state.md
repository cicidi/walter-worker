---
feature: claude-status-bar
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Claude Status Bar — Design: the state of the branch

This is a part of the [design](claude-status-bar-design.md). It says how row 3 of the bar shows where the work of a branch stands: not committed, committed and not pushed, pushed with or without a pull request, and whether the checks are green ([PRD-I to PRD-P](../prd/claude-status-bar-prd.md#functional-requirements)). It was asked for in cicidi/walter-worker#305.

## Design

<a id="dsgn-d"></a>

### DSGN-D — What git knows

**The calls.** One drawing asks git for the project's path, the last commit, the addresses of the remotes, the state of the branch and its files (`git status --porcelain=v2 --branch`), and the changed lines. It also asks which commit the branch's copies on the remotes are at. No call fetches, and no call takes the lock on the index: all run with `--no-optional-locks`. This meets PRD-O.

**The time limit.** The calls share the two seconds of DSGN-A. An item that git did not answer in time shows `-`. The state of the files is the slowest answer in a big repository, so it leaves half a second for the others: there the name of the branch still stands in the bar.

**📡 remote** compares the commit that is checked out with one branch on the remote (PRD-I). Which branch that is, is decided in this order ([ARD-F](../decision-history/claude-status-bar-decision-history.md#ard-f)):

1. when it follows a branch of the same name, the known copy on the configured push remote comes first. If the push remote is the upstream remote, use its copy, including an upstream mapped to a different local tracking ref. If the push destination is an address with no named remote, the count is unknown and shows `-`;
2. a branch of the same name that git knows on a remote: the one the branch is pushed to, then `origin`, then any other. A branch pushed without `-u` follows nothing or still follows `origin/master`, and is on the remote all the same;
3. the branch it follows under another name. That name then stands behind the value in brackets, because `↑2` against `origin/master` does not say that something was pushed.

When the status call times out, a branch without a same-name upstream can still show counts against a known remote copy. Resolve the local branch by the captured name and compare the two commits within the remaining Git time.

| Value | When | Color |
|---|---|---|
| `in sync` | both are at the same commit | green 71 |
| `↑2` | commits that are only here, to push | yellow 220 |
| `↓3` | commits that are only there, to pull, as of the last fetch | sky 117 |
| `not pushed` | there is no such branch; also when it follows a branch on this machine | yellow 220 |
| `gone` | the branch it follows was deleted on the remote, as after a merge | silver 250 |
| `-` | git did not answer in time, or keeps no copy of the branch it follows, as for the pull request of a stranger that `gh pr checkout` brought. Such a branch is never compared with one of ours that has the same name | gray 243 |

The item is left out where the folder is in no repository, where the repository has no remote, and where no branch is checked out (a detached HEAD).

**📝 local_change** shows the number of changed files, then the lines (PRD-M). Files and lines both count against the last commit, so a staged change is in both. One difference stays: git counts no lines for a file it does not track yet. With only such files the number stands alone, `2 files`, and never beside `clean`. A renamed file is one file. In a new folder each file counts. `clean` means that no file is changed, and `-` that git did not say, as outside a repository.

**💬 last_commit** ends with the time since the commit: minutes below an hour, hours below a day, then days (PRD-N). It is the time the commit was made here, which a rebase sets anew.

<a id="dsgn-e"></a>

### DSGN-E — What GitHub knows

**🐙 github** shows the pull request of the branch and its checks (PRD-J). It does not have the name `PR`, because `🔀 PR` is the PR mode.

| Value | When | Color |
|---|---|---|
| `#12 open`, `#12 draft` | the pull request is open | green 71, silver 250 |
| `#12 merged`, `#12 closed` | there is no open one; the newest counts | lavender 183, red 131 |
| `, checks passed`, `, checks running`, `, checks failed` | behind an open one or a draft that has checks. One failed check is enough for `failed`; a skipped or neutral one counts as passed | green 71, yellow 220, red 131 |
| `, checks outdated` | behind an open one or a draft: the branch on the remote has commits that the last answer did not know, as after a push. The next answer replaces it | gray 243 |
| `, newer commits` | behind a merged one: the branch has commits that were not merged with it. After the branch was deleted there, the commits here count | yellow 220 |
| `, at another commit` | behind a merged one whose last commit git does not have here, so what is missing cannot be said | silver 250 |
| `no PR` | the branch is on GitHub and has none | silver 250 |
| `-` | the answer was full, with 30 pull requests, and all were of strangers with a branch of this name | gray 243 |
| `asking` | nobody has asked for this branch yet | gray 243 |
| `no answer (40s ago)` | the first question failed, that long ago | gray 243 |

Of several runs of one check the newest counts, as for `gh pr checks`, and a cancelled one gives way to another. `gh` also keeps the runs of a push and of its pull request apart, by an event that it does not hand on. So a run gives way only to one that began after its end.

**An old value** is gray as a whole and ends with its age, `#12 open, checks passed (11m ago)`: when the answer is older than ten minutes, or when the last question failed. Of a fresh answer only `checks outdated` and `-` are gray (PRD-L).

**Whose pull request.** Asked is only for a branch that is on the remote under its own name (rules 1 and 2 of DSGN-D), on a remote at `github.com`. The repository asked is the one `gh` itself takes: the one chosen with `gh repo set-default`, otherwise the remote `upstream`, `github`, `origin`, then any other. A branch of the same name in the repository of somebody else does not count: the pull request must come from the owner the branch is pushed to.

**The file.** The bar reads `~/.ww/analytics/github/<key>.json`. After seven days without a drawing the files of a branch are removed, by the next question for any branch. The key is a hash of the repository, the owner of the branch and the branch, so no name of a branch becomes a part of a path, and every session and worktree on this branch reads the same file. The folder and its files can be read by the user alone, because the repository can be private. The file holds:

| Field | Meaning |
|---|---|
| `tried` | when GitHub was asked last, in seconds since 1970 |
| `failed` | whether that question failed |
| `answered` | when it last answered; missing until then |
| `number`, `state`, `checks` | the pull request: its number (`null` for none), `open`, `draft`, `merged` or `closed`, and `passed`, `running`, `failed` or an empty text |
| `commit` | the commit the pull request was at, to compare with the branch |
| `full` | with no pull request: whether the answer was full, so that there can be one |

Nothing else of the answer is kept, no title and no address, and a value outside this list is not shown.

**The question.** When the last one began a minute ago or more, the drawing starts a process of its own and does not wait for it (PRD-K). When it began stands in `<key>.lock`, which one drawing at a time may read and change, so many sessions together start one process. The process runs `gh pr list` for this branch, with nothing to type into and with the questions of `gh` switched off, writes the file and ends. After 20 seconds it stops `gh` and everything `gh` started, and writes that the question failed. When the process itself is killed, `gh` is stopped too. The same is written when `gh` is missing, is not logged in, or answers something that cannot be read. An address with a password in it is never handed on: only the owner and the name of the repository are.

**The switch** is the setting `statusline.github`, on by default (PRD-P). `ww config set statusline.github false`, or the page [Flags](../../web-dashboard/design/web-dashboard-design.md#dsgn-ee), takes the item away and no question is sent. What GitHub learns otherwise is the name of the branch and that the user looks at it. Only the user's own file can set it, so a cloned repository cannot switch it on. When that file or this setting cannot be read, nothing is sent: it may have been off.

## Limits

- An address with a name of the user's own for GitHub (`git@work:owner/repo`, from `~/.ssh/config`), or on a GitHub server of a company, does not count as GitHub.
- For a fork that was cloned without a remote for the original, the bar asks the fork and says `no PR`. `gh repo set-default owner/repo` names the original, for `gh` and for the bar.
- A branch that got the name of an older one shows the older one's merged pull request, with `newer commits` or `at another commit`, until it has its own.

## Open Questions

They are in the [entry file](claude-status-bar-design.md#open-questions).

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: DSGN-D and DSGN-E (cicidi/walter-worker#305) |
| 0.2.0 | 2026-12-28 | After a review: the answer is tied to a commit, the newest run of a check counts, a full answer, branches of strangers, a damaged setting, and what is cleared away |
