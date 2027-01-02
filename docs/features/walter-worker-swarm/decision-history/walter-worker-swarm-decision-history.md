---
feature: walter-worker-swarm
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — Decision History

Decisions about the lead of a feature and its team. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. "The owner" is the person who owns this repository; the dates are the days the owner said it in the working session.

On 2026-12-25 the owner went through the whole spec again in an interview, one question at a time; the answers are kept on the feature's map in the tracker, cicidi/agent-job-tracker#102, one issue per question. The tracker is the private GitHub repository where the owner's tickets and progress notes are kept. Midway the owner said: "answer yourself what you are sure of, do not ask me". A decision that says **answered for the owner** was made that way by the interviewing session. The owner was shown those of ARD-M to ARD-Z on that day, accepted those of ARD-AB, ARD-AC and ARD-AD on 2026-12-26 and those of ARD-AF and ARD-AG on 2026-12-27, and may overturn any (design QUES-J). The owner speaks Chinese; words given in quotation marks are translations.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-BI | 2027-01-02 | A session of its own, the review lead, reviews the pull requests of a repository. Each review is made by a new agent of the other provider, in the pull request's checkout, with a model and an effort that fit its size. Labels carry the state, and after three rounds on one point a person decides. What is approved is merged, and its branch and checkout are deleted. The owner. It changes points 1 and 2 of ARD-BD. |
| ARD-BD | 2027-01-01 | Every pull request of a lead that watches a source is reviewed by another agent before it is merged. The lead also watches its pull requests that are not merged for new reviews, and what a review asks for is fixed or argued against with evidence. The fix goes to the session that did the issue, resumed if need be, else to a new one in the same checkout, else in a new checkout with the earlier context. The owner. It changes one point of ARD-AW. |
| ARD-BH | 2026-12-28 | The lead session, after the test plan: a run needs a `main`, the provider counts, a session whose model wrote an answer does not judge, and key files are never sent. With these, all that the test plan had left open is settled in the appendix. It changes points 6, 9, 11 and 12 of ARD-BF and adds to ARD-BG. |
| ARD-BG | 2026-12-28 | The lead session, after the second look: the session's model is read from the tool's own file at each comparison, and an unknown model stops the command until the session names it. Four smaller points are in the appendix. It changes points 1, 2, 6 and 10 of ARD-BF. |
| ARD-BF | 2026-12-28 | After the review by Fable: twelve details of a team of models, listed in the appendix. The lead session's rule decided them, not the owner. It changes points 2, 4, 6, 7 and 8 of ARD-BE. |
| ARD-BE | 2026-12-28 | Decided for the lead session: ten details of a team of models, listed in the appendix (design QUES-AH to QUES-AL). It answers what ARD-BB, point 9, left to cicidi/walter-worker#279. |
| ARD-BJ | 2026-12-28 | Decided for the lead session: of `model-team` only four commands are built, `ww team start`, `ask`, `blind` and `reveal`. No program carries out rounds. |
| ARD-BC | 2026-12-28 | After the second look by Fable and its test plan: ten small points of the record, listed in the appendix. The lead session decided them, not the owner. |
| ARD-BB | 2026-12-28 | After the review by Fable: ten details of the record, listed in the appendix. The lead session decided them, not the owner. It changes points 6 and 7 of ARD-BA and adds to point 1. |
| ARD-BA | 2026-12-28 | Answered for the owner: eight details of the record of asked models, listed in the appendix (design QUES-AD to QUES-AG). |
| ARD-AZ | 2026-12-28 | The models that a session asked are lines on its card and get no card of their own. Only facts about a call are kept; no page compares models yet. The owner. |
| ARD-AY | 2026-12-28 | A spec that is missing or not complete does not stop a lead from starting. The start command names the missing documents and advises to talk the spec through first; the owner may go on. The owner. It changes one condition of ARD-AA. |
| ARD-AX | 2026-12-28 | `ww ask` runs outside Codex's sandbox for good, by a rule that `ww setup` writes. With `llm.provider: off` Claude may still be asked, a project's own file may choose the team, and Codex's own `AGENTS.md` does not stop a seat. The owner. |
| ARD-AW | 2026-12-28 | A lead that watches a source hands out every piece of work, also the smallest, and repairs nothing itself. The owner. It changes one point of ARD-AH. |
| ARD-AU | 2026-12-28 | Answered for the owner: five details that followed from the second review. A reviewed text must arrive as it was written, so the rules for keys are gentler for `ww ask` than for summaries, and every replaced place is named. A tool gets only the variables it needs. The real programs are led to a test service only by a script. |
| ARD-AT | 2026-12-28 | This feature is built with the team `claude`: Fable, not Astra, reviews the documents and writes the test plan. Fable reviewed all three, the PRD part a second time after Astra. Codex with the API key is used only for tests with the real program, in few and short calls. The owner. It replaces the model in ARD-AP. |
| ARD-AS | 2026-12-28 | The code and the settings of `model-team` belong in walter-worker. the-super-lab holds only the text of the skill. The owner. |
| ARD-AR | 2026-12-28 | Answered for the owner: eleven details of asking models, listed in the appendix. Among them: a seat that fails the check is named and the others are asked, with `llm.provider: off` only Claude is asked, and the seats that come with walter-worker ask at the level `high`. |
| ARD-AQ | 2026-12-28 | The agent: the list of models is refreshed after seven days, the commands are `ww ask`, `ww team show` and `ww models`, and no seat is ever changed by itself. |
| ARD-AP | 2026-12-28 | For asking models, the documents are written first, Astra reviews each of them, and Astra writes the test plan from the PRD and the decision history alone. Only then it is built. The owner. |
| ARD-AO | 2026-12-28 | Teams of roles with a default. Such a team is a set of seats and no agent team (ARD-F). All providers are allowed unless the owner switches one off, and then the call ends with an error and never goes to another model. The owner. |
| ARD-AN | 2026-12-28 | OpenAI is used with an API key first, and perhaps with a subscription later. Both are a login of Codex, so the seat stays the same. The owner. |
| ARD-AM | 2026-12-28 | Astra is the model of OpenAI that is used by default, at the second highest price and not the highest. The owner. The agent read this as `gpt-6.3-astra`. |
| ARD-AL | 2026-12-28 | walter-worker keeps a list of models that is refreshed from time to time. The owner. |
| ARD-AK | 2026-12-28 | No bet on one tool: the main session can be one of Claude Code, of Codex or of OpenCode, and the models it asks return only text. The owner. Leading a team of sessions stays with Claude Code (ARD-AI). |
| ARD-AJ | 2026-12-28 | Models are asked through Claude Code, Codex and OpenCode, and models and tools can be switched freely. DeepSeek and GLM go through OpenCode, OpenAI's models through Codex. The owner. |
| ARD-AI | 2026-12-28 | Claude Code and Codex share the tasks of the tracker: a task is an issue, and the free agent claims it. The lead can also start the other agent for one task. Two running agents do not talk to each other. The owner. |
| ARD-AH | 2026-12-27 | A lead can be told to watch a source, such as the issues of a GitHub repository or a Slack channel, and handles what arrives by itself. It asks only when it does not understand, first the owner and after five minutes the source. The owner. It adds an exception to ARD-Q, ARD-AD and ARD-AF. |
| ARD-AG | 2026-12-26 | The panes of the teammates stand in a tmux session of their own, and the lead stays where the owner started it. A hook that the start command gives the lead moves them. The owner. |
| ARD-AF | 2026-12-26 | One lead manages one feature and reads only that feature's `CLAUDE.local.md` and tracker issue, with what they point to. No session leads the several features of a project any more. The owner. It replaces ARD-M and ARD-N. |
| ARD-AE | 2026-12-25 | This feature is a sub-feature of walter-worker, in one set of documents. A document that grows too long is split into parts; the feature is not split further. |
| ARD-AD | 2026-12-25 | A hook of Claude Code enforces the two rules of a worktree lead: a task is checked at the moment it is created, and is refused unless it is labelled as an open task of the implementation plan while no question blocks, or as the lead's own step. The owner, against the recommendation to wait. |
| ARD-AC | 2026-12-25 | Before the window answers permission prompts, the code that reads a prompt from the screen is made stronger, for the Live page and the window alike: the command of the prompt is shown, and the mark covers it. The owner. |
| ARD-AB | 2026-12-25 | Answered for the owner after the spec review, and accepted on 2026-12-26: eight details of the design, listed in the appendix. Among them: in a folder of checkouts the tech lead comes before a feature named there; a reading fills the diary from the tracker; a lead reaches an old teammate only through a command that checks the pane first. |
| ARD-AA | 2026-12-25 | A worktree lead starts only in a checkout that is ready: it names one feature, the feature has a record, and its spec has the four documents a lead works from. Recorded afterwards from pull request 155. |
| ARD-Z | 2026-12-25 | Answered for the owner: the three kinds of test stay. Automated tests cover what needs no Claude, a field-test script covers what real sessions do, and the owner looks at what only a real terminal shows. |
| ARD-Y | 2026-12-25 | Answered for the owner: how the Live page behaves is written in the analytics-dashboard documents. This feature's documents state only what it adds to the page, and no longer say that the page never runs a command. |
| ARD-X | 2026-12-25 | Answered for the owner: a session is told about the other sessions in its checkout when it starts, and again when that set changes. It is information only. |
| ARD-W | 2026-12-25 | Answered for the owner: after a lead ended, a new lead finds the old teammates in the roster, has each one that still runs write its handoff, shuts it down, and starts a new teammate for each unfinished task. Reopening an old session stays possible by hand. |
| ARD-V | 2026-12-25 | Answered for the owner: the window is 10 days, then 30 days, then everything, and it widens only when nothing at all was found. It applies inside one project. |
| ~~ARD-U~~ | 2026-12-25 | ~~This feature stays at the top level, in one set of documents. A document that grows too long is split into parts; the feature is not split into sub-features.~~ Replaced by [ARD-AE](#ard-ae). |
| ARD-T | 2026-12-25 | This round builds seven things, listed in the appendix. Reopening an ended session from the Live page, starting a session from the page, and the small additions to the page wait. It replaces ARD-K. |
| ARD-S | 2026-12-25 | Each checkout has a tmux session of its own, named after the checkout's folder. Nothing enforces it: the start command that the tech lead prints makes or enters that session. |
| ARD-R | 2026-12-25 | "Talk it through first, and be able to trace it afterwards" becomes rules: a task can be followed from its requirement to the session that did it, and a lead hands out no work while the design has a blocking open question. |
| ARD-Q | 2026-12-25 | A lead takes its tasks from the implementation plan only, never from its own judgment. One task gets one new teammate, and the lead shuts that teammate down when its task is done. |
| ARD-P | 2026-12-25 | A question that a session waits on is shown by the terminal, not passed through the tech lead's conversation. A small pop-up window lists the waiting sessions, one tab each, and types the owner's answer straight into the session's pane, for questions and for permission prompts, as the Live page does. |
| ARD-O | 2026-12-25 | A tech lead may be replaced at any time. Each feature keeps a handoff diary in its checkout and the same handoff on the tracker; a reader takes both and uses the newer one. A priority among features is a decision like any other and goes through the decision history. |
| ~~ARD-N~~ | 2026-12-25 | ~~A tech lead knows where things stand, passes messages on, and prints the command that starts a worktree lead. It starts no session itself.~~ Replaced by [ARD-AF](#ard-af--one-lead-per-feature). |
| ~~ARD-M~~ | 2026-12-25 | ~~There is one tech lead per project, not one for all projects. It is a session started in the project's folder of checkouts, and there is no tech-lead folder. It replaces ARD-H.~~ Replaced by [ARD-AF](#ard-af--one-lead-per-feature). |
| ARD-L | 2026-12-25 | The owner authorized rewriting the five documents of this feature in one go, in edits larger than the usual limit. |
| ~~ARD-K~~ | 2026-12-25 | ~~Proposed by the author, not yet confirmed by the owner (design QUES-I): the first version builds the tasks IMPL-A to IMPL-I of the implementation plan. Reopening sessions from the page waits; whether a terminal version is built is design QUES-H.~~ Replaced by [ARD-T](#ard-t--what-this-round-builds). |
| ARD-J | 2026-12-25 | Recent sessions come first and are listed newest first. The brief shows a window of the last days; a search looks at that window and widens only when it finds nothing. The length of the window and the steps of widening are design QUES-B; 10 days is used until it is answered. |
| ARD-I | 2026-12-25 | A worktree lead is started inside tmux, in teammate mode `auto`, with the task tools switched on through `--settings`. The owner's tmux restore script skips every tmux server but the everyday one. |
| ~~ARD-H~~ | 2026-12-25 | ~~There are two layers. A tech lead, above, is a plain session with a skill, started in a tech-lead folder of its own; it reaches other sessions with Claude Code's messages between sessions and keeps no state of its own. Below it, each checkout has its own team.~~ Replaced by [ARD-M](#ard-m--one-tech-lead-per-project-no-folder), which keeps the two layers. |
| ARD-G | 2026-12-25 | One lead manages one checkout of one project, never several. |
| ARD-F | 2026-12-16 | Parallel work inside a checkout uses Claude Code's agent teams. Confirmed again on 2026-12-25. |
| ARD-E | 2026-12-16 | No three-dimensional hive view. Listing the workers in one session is enough. |
| ARD-D | 2026-12-16 | No account per worker of time, tokens and quality. |
| ARD-C | 2026-12-16 | No automation of terminal windows and tabs. The owner opens them by hand. |
| ARD-B | 2026-12-16 | All sessions of a checkout share its folder and branch. No checkout per worker. |
| ARD-A | 2026-12-16 | Whatever Claude Code does itself is used as it is. walter-worker adds only a thin layer on top. |

## Evidence Appendix

<a id="ard-bi"></a>

### ARD-BI — A review lead, labels for the state, three rounds

**Status.** The owner, 2027-01-02, in a session and by two answers there. The details marked as the session's were proposed by it.

**Depends on:** ARD-BD, ARD-AW

**Reason.** The owner wants every review made by a new agent with Opus 5.6, or Codex with Astra, that goes to the pull request's checkout and can read its spec; at most three rounds when a point is argued against, then a label that asks for a person; labels for the state and for the model; and a simple model for a small task, a strong one with more effort for a complex one. The details:

1. The reviewer is sent by a session of its own, not by the lead that fixed the issue (the owner's choice). So whoever writes does not choose who judges, and pull requests of every agent are covered.
2. The timer `ww-pr-review` on the owner's machine is turned off once this is in use (the owner's choice), because two reviewers would repeat each other. It also merged, so the review lead merges what is approved (the session's).
3. The reviewer comes from the other provider than the author (the session's): models of one family tend to miss the same things. This is an inference. In one trial on 2027-01-02, with cicidi/walter-worker#444 at `5257a226`, `gpt-6.2-sol` reported a blocking point that `claude-sonnet-5-6` did not.
4. Exactly one state label at a time. `review complete` says that a review was posted, not that it approves: the verdict stays bound to a commit in the comment, which a label cannot do (the session's).
5. Rounds are counted for each point, from the numbered comments (the session's). A count for the whole pull request would end a discussion because of other points.
6. The reviewer has no tool that writes, and the review lead posts for it (the session's). In the trial, a Claude reviewer with Bash ran the tests although only `git show` and `git log` were allowed in the call, because the owner's settings allow every command.
7. An approved pull request is merged without a question in the PR mode `auto`, and then its branch, here and on GitHub, and its checkout are deleted (the owner). The command refuses where work would be lost or a session still runs (the session's).
8. After a merge the main checkout is pulled, each new checkout starts from the newest default branch, and a merge in walter-worker or the-super-lab also updates the plugins on this machine (the owner). On 2027-01-02 the two main checkouts here were 370 and 48 commits behind `origin/master`.
9. After the first day of use, with more than 20 merges (the session's): an approved pull request gets no more pushes, an approval can be taken back, a checkout that is only behind may go, its ignored notes are kept, and one of another lead's teammate is left to that lead.

**Rejected:** each lead sends reviewers for its own pull requests only (the owner: pull requests of other agents would have none); two rounds, as in ARD-BD (the owner); a part of `ww lead watch` for pull requests, because one `gh` command does it (the session).

<a id="ard-bd"></a>

### ARD-BD — A review before every merge, and the same session fixes

**Status.** The owner, 2027-01-01, three rules given to the issue lead of the-super-lab. The details below were decided by that lead session, not by the owner. Points 1, 3 and 4 were changed by it on the same day, after it found that the owner already runs an agent that reviews pull requests.

**Depends on:** ARD-AH, ARD-AW

**Reason.** The owner's three rules, in translation:

1. "Every PR needs a review by another agent before it is merged. Where a review point is unreasonable, the lead may argue against it, giving evidence."
2. "Do not only scan the GitHub issues: also look at every PR that is not merged yet for new reviews. When a review asks for changes, they must be fixed."
3. "The fix is assigned to the session that did that issue before, which does it again. If that session cannot be opened, start a new session but in the same worktree. If the worktree is gone too, make a new worktree and prepare all the earlier context and feed it in: the feature spec, handoff, etc."

The details:

1. When the owner has an agent that reviews the repository's pull requests, its review is the one needed and the lead starts no second reviewer. The lead knows of it when the owner says so, or when earlier pull requests carry such reviews. walter-worker names no such agent of the owner: it is a general tool. Only where there is none is the reviewer a fresh agent, `review-<number>`, neither the teammate nor the lead. It posts a comment whose first line is `review: approve <head sha>` or `review: changes <head sha>`, then numbered points, and ends with `<!-- ww-review:<folder> -->`.
2. The lead answers point by point, `fixed in <sha>` or `disagree:` with evidence; no disagreement without evidence. It resolves a line thread only when its point is fixed or withdrawn. After each push the reviewer gives a new verdict. A point that still stands after two rounds goes to the owner, whose word counts.
3. The owner's reviewer may merge by itself; the lead then does not merge, a pull request found merged counts as merged, and the lead cleans up. When it does not merge, the lead asks the owner. The lead merges only where it started the reviewer, with the merge command, which in both PR modes merges only when the latest `ww-review` verdict approves the head commit. Change requests from a person or a bot are handled the same way.
4. `ww lead watch` also names a change request without words, a bot's review or line remark, and the review agent's verdict. A review of the owner's account without a mark is named `review … from the owner's account`, apart from a plain comment: it cannot be told from the owner, so the lead checks its points and argues where they are wrong, and never takes it for an order or a yes of the owner.
5. Who fixes: first the checkout; when it is gone, it is made again from the branch on origin, and whoever gets the work is told so. Then the running teammate by a message; else its ended session, resumed with `ww lead reopen --run` in the teammates' tmux session; else a new teammate `issue-<n>-2` in the same checkout, with the handoff and the spec documents in the brief. A teammate's session resumes in the lead's folder, where it was started, so each message names the absolute path of the checkout, and `--run` prints the teammate name, under which Claude Code lists the session (tried 2027-01-02). When a resumed session gives no answer, the lead looks at the list of sessions and its window, names the window to the owner, and goes on with a new teammate in the same checkout once the old session does not work on.
6. After the owner's reviewer read cicidi/walter-worker#435: `ww lead watch` reads every pull request that is not merged, open or closed, page by page, and all line threads of one that has more than it reads; only the 10 merged ones that changed last are a limit. The merge command reads the verdict again right before the merge, and stops too when a person's last approving, change-requesting or dismissed review on GitHub asks for changes.
7. After the fifth review of #435: each list of a pull request or an issue that has more than was read is read whole; a review counts from when it was sent; a mark counts only as the whole last line, any reviewer's as a review, and in the merge only that of the reviewer filled in; `--run` starts a session by a name only in its own checkout.

**Rejected:** a merge after the lead's own look at the diff (the owner, rule 1); a new teammate for every fix after the first one ended, as ARD-AW had it (the owner, rule 3).

**Later changed.** Since 2027-01-02 a review lead is the usual reviewer, three rounds count instead of two, and labels carry the state ([ARD-BI](#ard-bi)).
<a id="ard-bh"></a>

### ARD-BH — What the test plan of a team of models had left open

**Status.** Points 1 to 8 and 15 were decided by the lead session of cicidi/walter-worker#279 on 2026-12-28, the others by the session that wrote the documents, under the lead's rule to take the simpler way. The owner has not seen the points and can overturn each (design QUES-AI, QUES-AJ, QUES-AL).

**Depends on:** ARD-BG, ARD-BF, ARD-BE

1. **A seat whose provider changed since the start stops the step.** Reason: the text would go to a service that nobody named.
2. **`ww team blind` and `ww team reveal` compare the session as a step does, and refuse a session whose model wrote one of the answers.** Reason: nobody judges their own work. So a team with the author's model among its writers cannot use blind copies, and the start says so. **Rejected:** letting such a session make the copies for another judge, because the program cannot see who judges.
3. **`--session-model` takes the name of a seat or a full name that the list of models or a seat has, and a team without `main` is refused.** Reason: a writing that the rule does not know, or a team with nothing to compare with, would let every model pass. It is refused in a plain terminal, where there is nothing to name. **Rejected:** comparing with the critics alone.
4. **In `replaced` a material has its number before its name, and `sent.txt` is byte for byte what each program got.** Reason: a material can be called `text`; and the file is there to show what was sent.
5. **In the copies the fixed list is replaced, and every name, provider and model of the seats of the table and of the settings. Chance gives out the numbers.** "Catalog" in the lead's sentence is read as the seats of `ask.seats`. Reason: a seat's name can stand in a plan, and an order that can be worked out names the writer. **Rejected:** every id of the list of models, which holds words such as `auto` and `free`; names of one ordinary word only when the fixed list has them, because then a provider's name could stay; numbers by the first place in the copies. "Meta" is left out of the list, because it is an ordinary word too.
6. **The key of a set, `secrets` in walter-worker's folder, and `.env` files are never sent**, neither as material nor as `--input`, also over a link. Reason: the rules for keys find only the usual forms, and the key would tell the judge the names. A copy under another name is not seen.
7. **A link counts only in the part of a path that lies in the project.** The beginning, that is the run, the current folder or the first folder behind `/`, is resolved on both sides. Reason: `/tmp` is a link on macOS. A step prints its real path. **Rejected:** no link anywhere.
8. **A file that is written last says that a run, a step or a set is complete**: `team.json`, `sent.txt` and the key. Without it nothing counts, and it is made again. A start uses a folder again only when it is closed to others and holds nothing else; a set takes the next number. **Rejected:** an existing empty folder that others can open; deleting what is half done.
9. **The table counts for author and critics**, also when the settings have changed since. Reason: a run is one table.
10. **Of two session files of one id the one written last counts.** Reason: after the wait it is the one with the running answer. **Rejected:** "unknown" when two files name two models, as the test plan proposed: a session that was gone on with in another folder would have to name its model each time.
11. **A step that sent nothing costs nothing; `--seat` goes past every step with the same text; that step can be of any role; and texts are compared as they were sent.** Reason: what counts is what a service got.
12. **When a choice cannot be kept, no name is printed and the code is 1. A letter counts only as it is printed.**
13. **When a call has no record, the step says so in place of the command for its note.**
14. **Refused are:** a missing folder above RUN, a role with one seat twice or with a name that a team could not have, and steps of two runs in one set. `--input -` works as in `ww ask`, and a reader that closes the output does not end a step. The folder's name in a material's name is not cut. With `--json` the sentences for a person are left out, and the help says so.
15. **No seat judges a set that its own model wrote in.** Reason: point 2 keeps only the session from it, and in `big-group` `astra` is critic and writer. The lead decided that a copy which the seat's model wrote is refused, without the letter in the message. That every copy of such a set is refused was added when it was written down, because a refusal of one copy alone would name its writer. **Rejected:** a remark.

<a id="ard-bg"></a>

### ARD-BG — The model of the running answer

**Status.** Points 1 and 2 were decided by the lead session of cicidi/walter-worker#279 on 2026-12-28, after a second look at the documents by Claude Opus 5.6. The rest follows its rule to take what is simplest and safest. The owner has not seen the points and can overturn each (design QUES-AI, QUES-AL).

**Depends on:** ARD-BF, ARD-BE

1. **The session's model is read from the tool's own file at the start and at each step.** Reason: walter-worker stores an answer when it has ended. A new session of Fable that is told to go on with a run would be compared by its tool alone, and be criticized by Fable. **Rejected:** the stored model; the whole import before each comparison, which reads every subagent and needs the database.
2. **An unknown model stops the command, and `--session-model` names it.** It is kept that the model was named and not found. Reason: a remark is read by nobody (ARD-BE, point 2). **Rejected:** going on with the tool alone; believing the named model against one that was found.
3. **`--role main=` changes the table and nothing in the comparison.** Reason: the model is now that of the running answer, so there is no old one to argue with. **Rejected:** a session with another model than its author, as ARD-BF, point 2, still allowed.
4. **In Claude Code the command waits one second, and up to ten for an answer.** Reason: its running answer stood in the file a tenth of a second after the command began, and before that the model of the answer before (DSGN-AK). **Rejected:** reading at once.
5. **The same text is refused also while a step with it still runs.** A step that ended without an answer does not count, so the text is then paid for again. Reason: a session that sees no answer repeats the command. **Rejected:** a promise that a repeated command never costs.
6. **The rule for links holds for `--input` too, `replaced` names the part, and a digit may stand behind a name of the fixed list.** Reason: the text of `--input` goes to the same services, a line without its file says nothing, and `GPT5` names a maker.

**后来的修改。** [ARD-BH](#ard-bh) says what `--session-model` takes (point 2), and that a run needs a `main`.

<a id="ard-bf"></a>

### ARD-BF — What the review changed in a team of models

**Status.** Decided for the lead session of cicidi/walter-worker#279 on 2026-12-28, after the review by Fable, by its rule to take what is simplest and safest. The owner has not seen the points and can overturn each (design QUES-AI, QUES-AJ, QUES-AL).

**Depends on:** ARD-BE, ARD-BJ, ARD-BB

1. **Each step compares the session with the author again.** Reason: another session can go on with a run, and would be criticized by its own model. **Rejected:** the comparison at the start alone.
2. **`--role main=` does not switch off the comparison with the critics.** Reason: otherwise a session of Fable that calls itself Opus gets Fable as its critic. **Rejected:** believing the caller in everything.
3. **A subagent is not told apart from its session.** Reason: no documented variable marks it; `CLAUDE_CODE_CHILD_SESSION` is set for every command of Claude Code (DSGN-AK). **Rejected:** a rule on that variable, which would switch the comparison of models off for every session.
4. **Keys are taken out of each part alone, before the parts are joined.** Reason: a material that ends with `password:` took the line after it along (DSGN-AM). **Rejected:** cleaning the whole and refusing when a line is gone, which refuses harmless documents.
5. **A role takes only names of seats.** Reason: a model named directly has no setting to be compared with, so a foreign table could name any. **Rejected:** trusting a table like a command line.
6. **A material behind a link is refused, with its real path.** Reason: a link in a repository can lead to any file under a harmless name. **Rejected:** following it and printing where it leads, at a moment when nobody can stop the sending.
7. **The line about the service that a material came from is not built.** Reason: the start has said it for the whole run. **Rejected:** following each material back to its step or set.
8. **The same answers have one set of blind copies, and an answer in a set with a choice goes into no other.** Reason: a second choice would be made with the names known. **Rejected:** a new set for each call.
9. **A step that was killed can be copied with the answers it has**, when the record or its age says that its call is over. Reason: they are complete and paid for. **Rejected:** asking three seats again; an option with which a person says it.
10. **A text that a seat has answered is not sent to it again without `--seat`.** Reason: a session whose tool ended the command repeats it. **Rejected:** a remark that comes when the text is already on its way.
11. **Names in blind copies come from a fixed list and from the full names of the seats' models.** Reason: 362 of 941 words in the names of models are ordinary words (DSGN-AN). **Rejected:** a rule for each word, with or without an option that leaves one out.
12. **A run must be a new folder, and the text that was sent is called `sent.txt`.** Reason: an existing folder can be open to others, and an answer can be called `sent.md`. **Rejected:** changing the mode of a folder that the command did not make.

**后来的修改。** [ARD-BG](#ard-bg) changes point 1 (the model is that of the running answer, and must be known), 2 (`--role main=` allows no other model), 6 (also for `--input`) and 10 (also while a step runs). [ARD-BH](#ard-bh) changes point 6 (links outside the project), 9 (a set is complete with its key), 11 (also the names of the seats, and single words) and 12 (a folder that a killed start left).

<a id="ard-be"></a>

### ARD-BE — Ten details of a team of models

**Status.** Decided for the lead session of cicidi/walter-worker#279 on 2026-12-28 by the session that wrote the documents. The owner has not seen the points and can overturn each (design QUES-AH to QUES-AL).

**Depends on:** ARD-BJ, ARD-AO, ARD-AR, ARD-AX, ARD-BB

1. **A run has a limit of texts, twelve by default.** Reason: a session that asks on and on must come to an end, and the owner sees the number before the first text. **Rejected:** a limit in money (one of three tools has it, and the length of an answer is not known before); no limit.
2. **The start is refused when the session's model is not the team's main one, not only when its tool differs.** Reason: with the team `claude`, a session opened with Fable would be criticized by Fable. **Rejected:** the tool alone, as cicidi/walter-worker#279 has it; a remark instead of a refusal, which nobody has to read.
3. **One bad seat stops the start, but not a later step.** Reason: cicidi/the-super-lab#133, R8, stops a run before it starts, and cicidi/walter-worker#279 wants two answers of three seats. **Rejected:** one rule for both.
4. **The table must fit the settings at each step.** Reason: a run keeps its seats, and a file in a repository brings in no model of its own (ARD-AR, point 7). **Rejected:** the table alone; the settings alone, which can change in the middle of a run.
5. **A one-time change in the middle of a run is a new run.** Reason: the check of author and critic and the list of services hold for the whole run. **Rejected:** a seat of any kind at a step.
6. **The text as it was sent is kept in the run.** Reason: only so can it be shown that the writer of a test plan got no design (cicidi/the-super-lab#133, R11). It stays in the caller's folder and never goes into the record (ARD-BA, point 2). **Rejected:** the names of the files alone.
7. **An answer that is handed on stands between lines with a mark that its writer cannot know.** Reason: otherwise a text could end its own material and go on as the session. **Rejected:** fixed lines; a mark by chance, with which two equal steps would differ; cutting a long material.
8. **In blind copies each name becomes a number.** Reason: 28 of the 30 test plans in this repository name these programs (DSGN-AN), so one mark for all would make them unreadable. **Rejected:** one mark; leaving the names that the sent text has.
9. **The names come back only with a choice.** Reason: a choice that is made afterwards is not blind. **Rejected:** a command that only prints the names.
10. **The rule for Codex gets no form for `ww team`.** Reason: the owner agreed to one narrow form of `ww ask`, and `ww team ask` writes into a folder that the caller names, which that form forbids (ARD-AX). **Rejected:** a second form now.

**后来的修改。** [ARD-BF](#ard-bf) changes point 2 (compared at each step), 4 (no model named directly), 6 (the name of the file), 7 (keys are taken out before the parts are joined) and 8 (which names).

<a id="ard-bj"></a>

### ARD-BJ — Four commands, and no rounds in the program

**Status.** Decided for the lead session of cicidi/walter-worker#279 on 2026-12-28 by the session that wrote the documents, under the lead's rule that nothing is built twice. The owner has not seen it and can overturn it (design QUES-AL).

**Depends on:** ARD-AS, ARD-AQ, ARD-AZ

**Reason.** The draft in cicidi/walter-worker#279 names six commands. `ww team show` exists. `ww team check` would be `ww ask --check` with two comparisons, and belongs to the start of a run. `ww team note` would be `ww session asked-note`. So the start, the sending to a role, the copies without names and the way back remain. The rounds stay with the skill, because after each document the owner decides (cicidi/the-super-lab#133, R10), and because a program without a loop cannot spend money on its own.

**Rejected.** The six commands as they were drafted. One command that carries out a whole run. Only the blind copies, with everything else put together by the skill: the smallest form, but it leaves the mistakes that cicidi/walter-worker#279 is about.

<a id="ard-bc"></a>

### ARD-BC — What the test plan had left open

**Status.** Decided for the lead session of cicidi/walter-worker#277 on 2026-12-28, by its rule to take what is simplest and safest. The owner has not seen the points and can overturn each (design QUES-AG).

**Depends on:** ARD-BA, ARD-BB

1. **On a folded card a seat that failed more than an hour ago is not counted.** Reason: the same hour as for done seats. **Rejected:** counting it for 48 hours, which would keep the line on the card for two days.
2. **In the last line `more` stands with a state that has lines of its own.** Times are written as elsewhere on a card. **Rejected:** a form of its own for these lines.
3. **A lock that is given twice counts as no lock.** The call is then not recorded. Reason: otherwise a living call is stored as broken off for good. **Rejected:** accepting this for folders on a network.
4. **Before a running row without a file is closed, the import asks for that file again.** Reason: a call can begin after the import made its list. **Rejected:** the list alone.
5. **A signal in the last second ends only the waiting.** Reason: the answers are saved by then. **Rejected:** the exit code of a stopped call.
6. **The marks of an OpenCode whose process has ended do not count.** For Codex this cannot be told, and it is accepted. **Rejected:** the order of the tools alone.
7. **The size does not count the empty line that `ww ask` puts before a text with `/`.** Reason: it is not a part of the text.
8. **A line on the error output follows only when a label was cut.** Reason: a space for a line end loses nothing.
9. **Without an option `ww session asked-note` is refused; of `--chosen` and `--not-chosen` the last counts.** A session id that is too short or fits several sessions is refused with 2.
10. **The name of the model that answered is taken as cicidi/walter-worker#272 cuts it for `facts.json`, at 100 characters.** Reason: one rule in place of two. **Rejected:** 120 characters, as version 0.2.0 of the PRD part said.

<a id="ard-bb"></a>

### ARD-BB — What the review changed in the record

**Status.** Decided by the lead session of cicidi/walter-worker#277 on 2026-12-28, after Fable had reviewed the documents. The owner has not seen the points and can overturn each (design QUES-AG).

**Depends on:** ARD-AZ, ARD-BA, ARD-AX

**Changes.** ARD-BA, point 6: a seat that is done no longer has a line on a folded card. Point 7: the 48 hours count from the beginning of the call.

1. **Nothing of the record can end or delay a call, whatever the error is.** Reason: an error that is none of the operating system would have stopped the seats that still ran. **Rejected:** catching only errors of the operating system; refusing a call because of a wrong label.
2. **A lock that the call holds while it lives tells whether it still runs.** Reason: the system frees it at the end of the process, also after KILL, and the started tools do not have it. **Rejected:** the number of the process, with or without its start: a corrected clock or a new process with the old number misleads the reader.
3. **Only the import writes `broken off`; the page, the terminal and the command show it.** The time is given as the one at which it was found. **Rejected:** each reader writes, with that moment as the end.
4. **The tool that called is found by a fixed order: Codex, OpenCode, Claude Code.** Reason: no requirement asks for a tool inside a tool, and the order fits the usual case. **Rejected:** the chain of parent processes, which needs `ps` and was not tried on macOS.
5. **Names and token numbers from a service are cleaned and cut before they are kept.** Reason: a router can put any text there. **Rejected:** taking them as they come.
6. **The record has the size of the text and no name of a file.** Reason: the size says how much was sent; a name can be private, and a session's history has the command. **Rejected:** the name of the input file.
7. **On a folded card, seats that are done are a number in the last line.** The state is never cut. Reason: the owner looks for what runs and what failed. **Rejected:** a line for each for an hour.
8. **A call is named by its whole id, and the command has no `--days`.** Reason: a program has the id from `facts.json`, and no requirement asks for either. **Rejected:** the last six characters.
9. **The rule for Codex gets no second form now.** So a session of Codex adds and reads facts only after the user agrees. cicidi/walter-worker#279 decides it for `ww team note`. **Rejected:** a form for the two commands.
10. **The phrase for each refusal and failure is written in the first task of this part, not in cicidi/walter-worker#272.** Reason: the lead did not want that pull request to grow. **Rejected:** writing them there, as the review advised.

**后来的修改。** What point 9 left to cicidi/walter-worker#279 is decided in [ARD-BE](#ard-be), point 10.

<a id="ard-ba"></a>

### ARD-BA — Eight details of the record

**Status.** Answered for the owner by the session that wrote the documents, 2026-12-28. The owner has not seen them yet and can overturn each (design QUES-AG).

**Depends on:** ARD-AZ, ARD-AO, ARD-AR

1. **`ww ask` writes the record itself, into a file and never into the database.** Reason: only it knows when a seat ends, and opening the database can wait for a lock. **Rejected:** the hooks (they see the command, not the seats); the folder of the session, as the issue proposed (OpenCode and a plain terminal have none).
2. **The text of the question and of the answer is not kept.** Reason: it can be private, the caller has it, and no requirement reads it. **Rejected:** keeping it for a later comparison.
3. **The reason of a failure is one of eleven fixed phrases.** Reason: a service can repeat the text in its message. **Rejected:** the full sentence, which stays in `facts.json`.
4. **The label `--about` is kept, at most 200 characters.** Reason: without it nobody knows later what a critic was asked about. **Rejected:** only role and team (QUES-AE).
5. **A call without a session is recorded too.** Reason: the comparison of models needs it as much as the others. **Rejected:** recording only what a card can show (QUES-AF).
6. **A finished line stays one hour on a folded card, in at most four lines; a card that waits shows one line.** Reason: the question and its answers must stay in sight. **Rejected:** until the owner's next message (the live record does not tell that from the end of a background job); all lines always (QUES-AD).
7. **The file goes 48 hours after its last end, the row in the database stays.** Reason: the Live page looks back 48 hours. **Rejected:** 30 days, as for the folders of sessions.
8. **What came of an answer is stored with the asked seat, in the database only.** Reason: it can come days later, when the file is gone. **Rejected:** a file for each remark.

**后来的修改。** Points 6 and 7 are changed by [ARD-BB](#ard-bb), and point 1 is made stricter there.

<a id="ard-az"></a>

### ARD-AZ — Lines on the card, and only facts

**Status.** The owner, 2026-12-28, as written in cicidi/walter-worker#277.

**Depends on:** ARD-AS, ARD-Y

**Reason.** The issue gives none. As the agent understands it: the owner looks at the session that asked, and an asked model takes no input, so a card of its own would offer nothing.

**Rejected.** A card for each asked model. A page or a score that compares models now; the facts are kept so that it can be built later.

<a id="ard-ay"></a>

### ARD-AY — A missing spec is a hint

**Changes.** ARD-AA, this part: "and its spec has the four documents a lead works from". The other two conditions, one feature and its record, stay.

**Reason.** The owner, 2026-12-28: the check becomes a hint and does not force; it says which files are missing and advises to talk the spec through before the start, but sometimes there simply is no spec.

Answered for the owner, because a lead that starts without a spec could otherwise hand out nothing:

1. Without any design file there is no Open Questions table, so no question blocks. A design whose table cannot be read still stops the lead (ARD-AB, point 5).
2. Without any plan file the hook has no ids to check and lets every title pass. The lead then agrees the tasks with the owner. This is an exception to ARD-Q and ARD-AD; with a plan, both hold as before.
3. In a terminal the command asks once before it starts, because Claude Code covers the hint at once. Enter goes on.

**Rejected.** Refusing to start, as before (the owner).

**Depends on:** ARD-AA, ARD-AD, ARD-Q

### ARD-AW — The lead hands out every issue

**Status.** The owner, 2026-12-28. The details below were answered for the owner.

**Depends on:** ARD-AH

**Reason.** The owner: "Every issue is handed out, and the lead repairs nothing itself, because I do not want its context to grow too large. It only takes work in and divides it. However small a piece is, it is handed out."

The details:

1. A small context also needs small reports. A teammate reports in a few lines, the lead looks at the last lines of the checks and not at logs, and a fresh agent reads the diff and reports only what it found.
2. Claiming, answering at the source, and opening and merging pull requests stay with the lead. Still at most three pieces are worked on at once; the others wait in line.
3. This also holds for questions from Slack or another source: a teammate finds the answer, and the lead writes it into the thread.
4. Where agent teams are off, an ordinary background subagent takes the teammate's place. A piece from a source needs no task list and no talk between teammates, so nothing is lost. The skill `worktree-lead` still asks the owner before it does this for the tasks of a plan.
5. A merge is made only with one command that tests the result of every check itself, on the very commit that is merged. On 2026-12-28 a lead merged a pull request although a check had failed, because `set -e` did not stop its shell command. A failed check is looked into before the merge, also when it is known to fail now and then.

**Rejected:** the lead does one small piece itself, as the skill said before (the owner).

**Later changed.** Since 2027-01-01 the agent that reads the diff posts its verdict on the pull request, and the merge waits for its approval of the head commit (point 1); a fix goes to the same session again, not to a new teammate ([ARD-BD](#ard-bd--a-review-before-every-merge-and-the-same-session-fixes)).

<a id="ard-ax"></a>

### ARD-AX — The owner's four answers

**Status.** The owner, 2026-12-28, in the lead session of cicidi/walter-worker#272, asked as the design's QUES-Q, QUES-V, QUES-W and QUES-X. The details of the rule were answered for the owner.

**Depends on:** ARD-AO, ARD-AR, ARD-AU

1. **With `llm.provider: off`, Claude may still be asked** and only Codex and OpenCode are refused (QUES-Q). **Rejected:** `off` stops every model; a setting of its own.
2. **A project's own file may choose the team**, for a project in the catalog and among the seats that are not switched off (QUES-W). **Rejected:** only the user's file, with a team for each project.
3. **A personal `AGENTS.md` of Codex does not stop its seats**; the check and the facts say that it is sent along (QUES-X). **Rejected:** no seat of Codex while the file is there.
4. **`ww ask` runs outside Codex's sandbox for good, without a question each time** (QUES-V). The owner chose this against the recommendation of the agent, and knew that any session of Codex can then send what it can read to the seats. **Rejected:** a question at each call; with it, a run of Codex without a person could not use `ww ask`.

The details of the fourth, tried with Codex 0.180.0 on 2026-12-28:

- **The rule names the full path of walter-worker's program.** Reason: a rule for the short name `ww` also allows another program of that name earlier on the PATH. Codex's `host_executable`, which ties a name to paths, does not help: it only looks at commands that are given with a path. **Rejected:** the short name.
- **It allows only a form of its own, `ask --from-codex`, not every `ww ask`.** Reason: a rule of Codex can only fix how a command begins, so the limits need an option that stands there. An option of its own also keeps them away from a person who calls `ww ask`. `--out` is not allowed with it, because outside the sandbox it can write a file into any folder of the user's, for example one from which another program takes instructions. **Rejected:** `--out` with a check of the folder, because the session chooses the folder it calls from; an option `--new-folder` for persons and for the rule alike, as the first version had it.
- **The allowed form is limited to what the owner was told.** Reason: the owner agreed that a session can send what it has read to the seats. The first version let it send every file of the user's to every model with a login, and an updated walter-worker would have widened it without a question (review by Fable, points 43 to 48). So it takes seats only, a closed list of options, a text up to a fixed length, and a file of a project in the catalog or of the temporary folder. **Rejected:** only files of the calling folder, because the session chooses that folder; a list of places where keys lie, because it is never complete; only the seats of the team in force, because a project's file can choose the team.
- **No rule where a session can change what stands behind it.** That is an editable build, or a settings file, a folder of walter-worker or a settings folder of Codex inside a project. Reason: the rule allows a path, and the code and the settings behind the path decide what happens.
- **The programs of the tools are started from the paths that the user saw in the question.** Reason: a session can put a program into a folder on the PATH that `ww` cannot recognize as one of a session. Without the rule `ww ask` goes by the PATH and refuses the places where sessions write (PRD-AP). **Rejected:** fixed paths for every call of `ww ask`, because then nobody could use it before `ww setup` had run.
- **It is built last, with a pull request of its own.** Reason: `ww ask`, `ww models` and `ww team show` do not need it, and its protections make it a large task for what it saves, which is one question of Codex at each call. Until it is there Codex asks. The smallest alternative is to leave it at that; the owner can choose it at any time before the task begins.
- **`ww setup` writes it, with a question of its own.** Reason: it widens what other sessions may do, so nobody should get it by an update or by `--yes`. **Rejected:** the plugin's hook writes it at the start of a session.
- **A file of its own.** Reason: Codex writes the user's own permissions into `default.rules`; a separate file can be taken out whole.
- **The file is proved with Codex before it is put in place.** Reason: Codex did not start with a file that held one wrong word (tried).

<a id="ard-au"></a>

### ARD-AU — What followed from the second review

**Status.** Answered for the owner by the session that wrote the documents, 2026-12-28, after the review by Fable. The owner can overturn each one (design QUES-R).

**Depends on:** ARD-AR, ARD-AT

1. **The rules for keys are gentler for `ww ask` than for summaries.** Reason: they changed plain sentences. "The token is refreshed every hour" lost a word, and a line `BEGIN PRIVATE KEY` without an end took the rest of the document with it. A summary bears that, a review does not. The gentler rules left all eight sentences of the review as they were and still took out all 43 secrets of the tests of `redact` (tried). A password that is one plain word in a sentence now passes. **Rejected:** the full rules (the critic reviews another text than the author wrote); no rules (R6 of the issue); stopping the call whenever something is found (one place in 93 documents of this repository is still replaced, wrongly, and would stop its review).
2. **Every replaced place is named, before the text is sent and in the facts.** Reason: only then does the caller know that the critic saw something else.
3. **A tool gets only the variables it needs.** Reason: a list of variables to take out is never complete; the review found four for Claude Code that were missing. All three tools answered with the short list (tried). `ANTHROPIC_API_KEY` is left out, as for summaries, because each call with it would be paid by use. **Rejected:** taking out what is known to be harmful.
4. **Only a script leads the real programs to a test service.** Reason: what PRD-AO promises can only be seen in what the real program sends, and a door for that in the command would be a door for everybody's texts. **Rejected:** a setting or a variable for the address; a note in `facts.json` that the door was used, because the command has none.
5. **`ww ask` keeps no record of its own.** Reason: cicidi/walter-worker#277 will keep one for all calls. **Rejected:** a second record until then.

<a id="ard-at"></a>

### ARD-AT — The team `claude` builds this feature

**Status.** The owner, 2026-12-28, in cicidi/walter-worker#272, whose order of work was changed.

**Depends on:** ARD-AO, ARD-AP

**Reason.** The owner wants to spare the OpenAI key: every call with it is paid by use. The order of ARD-AP stays, and so does the rule that the author and the critic are different models. Astra had reviewed the PRD part and the decisions before this. cicidi/walter-worker#272 asks that Fable reviews each document, so it reviewed those two as well, without knowing Astra's review, and then the design and the implementation plan. **Rejected:** the team `claude-codex` for this feature, for now.

**Once not followed.** The decision stands. The test plan for cicidi/walter-worker#279 was written by Claude Opus 5.6 on 2026-12-28, because Fable cannot be reached until 2027-01-01. The owner was told.

<a id="ard-as"></a>

### ARD-AS — `model-team` is a part of walter-worker

**Status.** The owner, 2026-12-28, in the lead session of cicidi/walter-worker#272.

**Depends on:** ARD-AK, ARD-AO

**Reason.** the-super-lab only looks after skills. So the program part of cicidi/the-super-lab#133 is walter-worker's: building the table of roles, checking the seats, sending and collecting, taking the writers' names off for a judge, and recording. The skill in the-super-lab is text that tells a session when to call it. It is built with cicidi/walter-worker#279 and not with cicidi/walter-worker#272. **Rejected:** a script inside the skill, as cicidi/the-super-lab#133 could be read until then.

<a id="ard-ar"></a>

### ARD-AR — Details of asking models

**Status.** Answered for the owner by the session that wrote the documents, 2026-12-28. The owner confirmed points 2, 7 and 11 on the same day (ARD-AX), and can overturn each of the others (design QUES-R).

**Depends on:** ARD-AJ, ARD-AK, ARD-AL, ARD-AM, ARD-AO

1. **A seat that fails the check gets no text, and the others are asked.** Reason: cicidi/walter-worker#272 asks both that every seat is checked before the first text is sent (R5) and that, of three seats of which one is broken, two answers and one reason come back (R3). Both hold this way. The run of `model-team` that stops when a seat does not work (cicidi/the-super-lab#133, R8) is its own matter: it runs `ww ask --check` first. **Rejected:** stopping the whole call, as these documents said until the second review; R3 would then fail for the plainest kind of a broken seat.
2. **With `llm.provider: off`, the seats of Codex and OpenCode are refused and those of Claude Code are asked.** Reason: the owner decided on 2026-12-25 that this setting is about models asked through an API and that `claude -p` stays in use (memory-platform QUES-S). A seat of Claude Code is `claude -p`. A machine that sends nothing at all, as R6 of cicidi/walter-worker#272 has it, sets `anthropic` in `ask.off` besides. **Rejected:** reading `off` as "offline" and refusing Claude too, as these documents said until the second review; an agent's choice cannot stand against the owner's. A setting of its own for it, because the two that exist can say it. The owner confirmed it (ARD-AX).
3. **A seat names an exact model, never a word such as `opus` that the tool resolves.** Reason: the tool decides what such a word means. Claude Code 2.1.349 took `opus` for `claude-opus-5-5`, while `claude-opus-5-6` was out. The switch of ARD-AO, the check of the level and the comparison with the model that answered need one name. The name with a date after it counts as the same model, because providers name a fixed version that way; that this holds for every provider was not checked. "The newest Opus" of the issue is therefore the newest one on 2026-12-28, and a newer one is named after a refresh. **Rejected:** the word, which would follow new models by itself.
4. **The seats that come with walter-worker ask at the level `high`.** Reason: the default of a tool can be low (Codex 0.180.0 has `low` for `gpt-6.3-astra`), and cicidi/the-super-lab#133 puts finding a mistake before money and time. Each of the five models has this level in its tool, and each answered one real call on 2026-12-28, at the level `low`. **Rejected:** no level (the facts could then only say "unknown").
5. **The level `ultra` of Codex is refused.** Reason: it works with several agents. With those switched off, Codex sent `xhigh` instead, without a word. **Rejected:** letting Codex choose the nearest level.
6. **An answer that comes from another model than the one asked is a failure, and is not handed over.** Reason: ARD-AO. When the tool does not say which model answered, the answer is handed over and the facts say "unknown"; otherwise no seat of OpenCode could be used. **Rejected:** handing over another model's answer with a remark (a reader of the answer file does not see the remark).
7. **Seats and switches stand only in the user's file. A project can set teams, and a team names seats, never a model.** Reason: a repository must not bring in a service that the user does not know. A project that the user put into the catalog may choose among the seats that the user has not switched off, and so also where its texts go; cicidi/walter-worker#272 asks for teams for one project. `ww team show` names the file that made the choice. **Rejected:** seats in a project's file; asking the user before a project's team is used (putting the project into the catalog is that step). The owner confirmed it (ARD-AX).
8. **`big-group` has no role `judge`.** Reason: the table of cicidi/the-super-lab#133 names three roles. The same issue says that its main model judges the test plans, and that a team that names a judge lets it decide on points the author refused. The author would then judge its own refusals. **Rejected:** `judge` = `opus`.
9. **The time limit is 20 minutes for a seat, and a call does not write over an earlier answer.** Reason: a review of a long document takes minutes, and an old answer in the folder must not be taken for a new one. How long a review takes was not measured.
10. **walter-worker fetches the list from models.dev itself.** Reason: OpenCode, which the issue's draft names for it, said "Models cache refreshed" and ended with 0 when there was no network, and the file it writes is described nowhere. The list is the same one, and a machine without OpenCode gets it too. **Rejected:** `opencode models --refresh` as the only source.
11. **Codex's own `AGENTS.md` may be sent along.** Reason: Codex sends that file of its settings folder, and no setting against it was found. The check says so, and the seat stays usable. On 2026-12-28 the owner's machine had no such file. The only other exception to "the model sees only the text" is what an organization sets for Claude Code on a machine it manages. The owner confirmed it (ARD-AX). **Rejected:** refusing every seat of Codex while the file is there; a settings folder of our own (the login is in the real one, and Codex renews it there).

Points 1, 2, 4 and 11 were changed on 2026-12-28 after the review by Fable and the first real calls. What the tools do, as named above, was tried on 2026-12-28: `../raw/research/2026-12-28-ask-tools-trial.md`.

<a id="ard-aq"></a>

### ARD-AQ — Seven days, the commands, no automatic change

**Status.** The agent, in the table of decisions of cicidi/walter-worker#272. `ww team show` was added by the session that wrote the documents, because that issue asks for a command that prints a team and names none. It is `show` in a group `ww team`, because cicidi/walter-worker#279 plans further commands there.

**Depends on:** ARD-AL, ARD-AO

**Reason.** The issue gives none for the seven days and the names. That a refresh changes no seat follows from ARD-AO: a model is replaced only by the owner's word. **Rejected:** none is recorded.

<a id="ard-ap"></a>

### ARD-AP — The order of work

**Status.** The owner, 2026-12-28, in cicidi/walter-worker#272, for that issue.

**Depends on:** none

**What it says.** (1) The lead writes the PRD, the design and the decision history, then the implementation plan. (2) `gpt-6.3-astra`, this model and no other, reviews each of them. (3) It writes the test plan from the PRD and the decision history alone, without the design, the implementation plan or the code. (4) Then it is built. Until `ww ask` exists it is called by hand and gets text only, without access to the checkout; while Codex is not logged in, through OpenCode.

**Reason.** It is the way of working that `model-team` (ARD-AS) will automate, done by hand this time. Its aim is to find mistakes before code is written, by letting a model of another kind check each document. The test plan is written without the design and the code, so that the tests follow what was asked and not how it was built (cicidi/the-super-lab#133). The lead answers every point of the review, and what it refuses goes to the owner. When Astra cannot be reached, the work stops and the owner is told. **Rejected:** another model in Astra's place.

**后来的修改。** The model is now Fable (ARD-AT). The order stays. The real calls that show whether the design works at all were made before the test plan and not after the building, because their result can change the PRD.

<a id="ard-ao"></a>

### ARD-AO — Teams, and everything allowed unless switched off

**Status.** The owner, 2026-12-28, in cicidi/walter-worker#272. The three teams and their members are the owner's, in the table of decisions of cicidi/the-super-lab#133; Astra as the critic of `big-group` is the agent's there. The members, with "Opus" and "Fable" read as the newest ones:

| Team | Main | Critic | Test plan | Judge |
|---|---|---|---|---|
| `claude` | Opus | Fable | Fable | None: refused points go to the owner |
| `claude-codex` | Opus | Astra | Astra | None: refused points go to the owner |
| `big-group` | Opus | Astra | GLM, DeepSeek and Astra, one each | The main model, for the test plans only |

**Depends on:** ARD-AJ

**Reason.** The owner gave none for the default that allows everything. For the error: no other model takes a seat's place without the user's word. **Rejected:** a model that steps in for one that is switched off or does not work.

<a id="ard-an"></a>

### ARD-AN — OpenAI with an API key first

**Status.** The owner, 2026-12-28, in cicidi/walter-worker#272.

**Depends on:** ARD-AJ

**Reason.** The owner gave none. walter-worker sees no difference: it asks Codex whether it is logged in and does not ask how. **Rejected:** none is recorded.

<a id="ard-am"></a>

### ARD-AM — Astra by default

**Status.** The owner, 2026-12-28, in cicidi/walter-worker#272. The exact model is the agent's reading.

**Depends on:** ARD-AJ

**Reason.** The owner asked for the second highest price, not the highest. The agent compared the general models named Astra, not all of OpenAI's: older ones such as `gpt-5.5-pro` cost more ($30 and $180) and were not counted. A later change of a price does not change the seat. `gpt-6-astra` costs $10 for a million tokens read and $50 for a million written, `gpt-6.3-astra` $8 and $40 (<https://models.dev/api.json>, 2026-12-28). **Rejected:** `gpt-6-astra`, for its price. `gpt-6.2-astra` costs the same as `gpt-6.3-astra` and is older (2026-11-17 against 2026-12-11).

<a id="ard-al"></a>

### ARD-AL — A list of models that is refreshed

**Status.** The owner, 2026-12-28, in cicidi/walter-worker#272.

**Depends on:** ARD-AJ

**Reason.** The issue states the problem: nothing knows which models exist and which of them work on this machine, and a model that came out last week is unknown. **Rejected:** none is recorded.

<a id="ard-ak"></a>

### ARD-AK — Any of the three tools can be the main one

**Status.** The owner, 2026-12-28, in cicidi/walter-worker#272. It replaces an earlier text of the same issue, which made Claude Code the only main tool and was never part of these documents.

**Depends on:** ARD-AI

**Reason.** The owner does not want to depend on one vendor's model being the best (cicidi/the-super-lab#133). One session is the main one, and the others only return text.

ARD-AI stays as it is: only Claude Code leads a team of sessions, and a session of Codex starts no other agent for a task. A model that is asked here is not such an agent. It has no tools, sees no checkout, changes nothing and ends with its answer. **Rejected:** a lead in Codex or OpenCode that directs several sessions; the issue puts it out of scope.

<a id="ard-aj"></a>

### ARD-AJ — Three tools, switched freely

**Status.** The owner, 2026-12-28, in cicidi/walter-worker#272.

**Depends on:** none

**Reason.** The owner wants to give roles to different models in one sentence. The issue names that DeepSeek and GLM are used through OpenCode; for OpenAI's models through Codex the owner gave no reason. **Rejected:** none is recorded. OpenCode can reach OpenAI's models too, so a seat can be set that way when Codex cannot be used; that is a choice in the settings and not the default.

### ARD-AI — Tasks for more than one kind of agent

**Status.** The owner, 2026-12-28, in cicidi/walter-worker#252, from three ways that were put to them.

**Depends on:** ARD-Q, ARD-R

**Reason.** A session of Codex cannot be a member of a Claude Code agent team. Both agents can read and write an issue, and the issue is where the state of a task is already kept. For the second way the lead needs no connection either: `codex exec` and `claude -p` do one task and end.

Answered for the owner, who can change it:

1. The words of a claim are those the skill spec-ticket had, with the agent added, so old claims are still understood.
2. A task that is a step of the implementation plan is closed only after the plan says that it is done.
3. A started agent gets the owner's own settings and no option that widens what it may do.
4. It is started only for an issue the owner wrote (as ARD-AH holds for a watched source).
5. A session of Codex starts no other agent, because only Claude Code leads (cicidi/walter-worker#251).

**Rejected:** two agents that talk while both run. The interface of Codex for that was experimental on 2026-12-28.

**后来的修改。** Point 5 is about an agent that does a task in a checkout. Any session may ask a model for text (ARD-AK).

### ARD-AH — A lead watches a source

**Status.** The owner, 2026-12-27. The six details below were answered for the owner, who went through points 3, 5 and 6 on the same day and changed 3 and 6.

**Depends on:** ARD-Q, ARD-AD, ARD-AF

**Reason.** The owner: "I give this lead a skill, or a prompt, and it goes and does the work. I tell it to watch the GitHub issues; those are all bugs, so read the code and fix it. There is nothing to ask me. Only when you do not understand the issue, ask me first, and when I have not answered for five minutes, ask on GitHub and wait there. Slack is the same: that is on call, I give you a research or issue-investigate skill, and you reply in the channel."

So the tasks of such work do not come from the implementation plan (ARD-Q), the hook lets them through (ARD-AD), and the lead reads issues of other features when the watched source holds them (ARD-AF). All three stay as they are for other work.

The details:

1. GitHub is read by a command, `ww lead watch`, under Claude Code's Monitor tool, and not through the GitHub MCP server. Monitor runs a shell command, so waiting costs no model turn but one each half hour, when Monitor ends and is started again (<https://code.claude.com/docs/en/tools-reference.md#monitor-tool>). Any other source is read through its MCP tools by a recurring job, one model turn each time. **Rejected:** Claude Code's channels, which push events into a session: they are a research preview, and no channel for GitHub or Slack is listed (<https://code.claude.com/docs/en/channels.md>, read 2026-12-27).
2. What waits is read from the issues and not kept in a file, so a lead that starts later misses nothing.
3. An issue the owner wrote is worked on at once; one by anybody else waits for the owner's yes. walter-worker is a public repository: anybody can write an issue there, and the lead runs code. The owner is the account that `gh` is signed in with. **Rejected:** counting the repository's members as the owner, as the first version did (the owner).
4. A bug that is not part of the lead's own feature gets a checkout and a pull request of its own. **Rejected:** all fixes on the lead's branch (a fix would wait for the whole feature).
5. The five minutes do not count for what cannot be undone.
6. The mode of `/pr-mode` decides about pull requests, the merge included: in `auto` the lead opens and merges by itself, in `ask` it does neither without the owner's yes. **Rejected:** a lead that never merges, as the first version said (the owner).

The owner also said that the skill or prompt given to the lead decides how a bug is worked on. No research and adversarial review comes before a fix unless that skill or prompt asks for it.

**Rejected:** a separate lead for issues that starts a lead and a team per issue (the owner: the lead that exists does the work). A label that the owner sets on each issue before it is worked on (the owner does not want to be in the way of each issue).

**Later changed.** Since 2026-12-28 the lead hands out every piece, also a single small one ([ARD-AW](#ard-aw--the-lead-hands-out-every-issue)).

### ARD-AG — Teammates in a tmux session of their own

**Status.** The owner, 2026-12-26, who first asked for it on 2026-12-25 (cicidi/agent-job-tracker#143). The owner also decided on the name `<project>-<folder>-swarm`, that a project's name is not repeated in it, and that an existing session of that name is reused. The four details below are answered for the owner.

**Reason.** Claude Code splits every teammate off the lead's window, which the owner found too crowded; the owner wants the swarm in a tmux session of its own and the lead in the current one. It amends ARD-I, which still holds for where the lead starts.

Answered for the owner:

1. The session ends when its last teammate is gone, and the next team makes it again under the same name. **Rejected:** keeping an empty session (it would hold a pane that has no use).
2. It always happens; there is no option to keep the panes beside the lead. `--no-panes` is as before.
3. A hook of Claude Code does it. **Rejected:** a rule in the skill for the lead to follow (a lead can forget it, and it costs tokens); a tmux hook on every split (it is set for the whole tmux server and would act on the owner's own splits).
4. The hint for a wider pane of the lead, which the start command printed, is taken out: the lead has the whole window.

**后来的修改。** The owner accepted these four details on 2026-12-27. The owner also decided that the teammates' panes share the window evenly, near the shape of the screen, and never all flat or all narrow (design DSGN-H). For this a tmux hook is set on the team's window alone; the one rejected in point 3 would have acted on the whole server.

### ARD-AF — One lead per feature

**Status.** The owner, 2026-12-26. The five details below are answered for the owner and marked so.

**Reason.** The owner: "before, one lead managed the whole project; now I think one lead can manage one feature, because a feature often needs several Claude sessions, each doing different work", and "it only looks at the local MD and the tracker of its current feature; it does not manage the several features of a project". The lower layer, the worktree lead with its team, already worked that way: a checkout holds one feature (ARD-G, ARD-AA). So the upper layer, the tech lead of a project, is taken out, and the lead now does for its feature what the tech lead could do for a project. This replaces ARD-M and ARD-N. Of ARD-H nothing is left but the messages between sessions. ARD-O holds for a lead of a feature as it did for a tech lead.

Answered for the owner:

1. The skill `tech-lead` is removed, and the skill `worktree-lead` with the command `coworker lead start` keep their names. **Rejected:** a third name for the same session (every record of the last days uses this one).
2. "Only the local MD and the tracker" is where the lead starts reading. It still reads what the two point to: the feature's spec, its handoffs and `docs/state/todo.md`. Without the implementation plan it would have no task to hand out (ARD-Q).
3. `coworker lead brief` covers the checkout it is run in. Its option `--project` is taken out.
4. A session in a folder of checkouts is told that the folder holds checkouts, as for any folder of that kind. A feature named in that folder's own `CLAUDE.local.md` is still not taken as the session's own (point 1 of ARD-AB, whose first half no longer applies).
5. The terminal window, the count in the status bar and the Live page stay as wide as they were. They are for the owner, and no session uses them to lead. **Rejected:** a window per feature (the owner would have to open one in each checkout to see who waits).

The owner said on the same day to do all of it in one go, the spec, the code and the merge, so the documents were changed in edits larger than the usual limit.

**Rejected:** keeping the tech lead beside the leads of the features (the owner does not want a session that manages several features).

**后来的修改。** The program is called `ww` since 2026-12-26 (walter-worker ARD-P): the commands are now `ww lead start` and `ww lead brief`. The owner accepted the five details on 2026-12-27.

### ARD-AE

**Place in the repository.** This replaces ARD-U on one point, the place; there is still one set of documents. **Reason.** Earlier on 2026-12-25 the owner chose the top level, and the first reason was that install-and-uninstall and memory-platform were there too. Later the same day the owner approved a regrouping of walter-worker's specifications that names this feature and moves all of them (walter-worker [ARD-C](../../walter-worker/decision-history/walter-worker-decision-history.md#ard-c)), so that reason is gone. The feature's name, its tracker label and its checkout stay the same. **Rejected:** leaving this one feature at the top level, where the parent PRD did not list it.

**后来的修改。** On 2026-12-26 the owner moved all areas of walter-worker back to the top level, this one too ([ARD-M](../../walter-worker/decision-history/walter-worker-decision-history.md#ard-m)). One set of documents stays.

### ARD-AD — A hook enforces the gate and the plan

**后来的修改。** The owner accepted the details marked as answered for the owner on 2026-12-26.

**Status.** The owner, 2026-12-25, in answer to design QUES-L. Five details below are answered for the owner and are marked so; the fifth came from a review of this entry (`../raw/review/2026-12-25-spec-review-walter-worker-swarm-owner-answers.md`).

**Reason.** The review of the rewritten documents found that the gate (ARD-R) and the rule that tasks come from the plan (ARD-Q) were rules only: text in a skill and one check when the lead starts. A lead is a model, and nothing stopped one that did not follow them. The session recommended to build the rules first and to add a lock only if the field case TST-Q showed that a lead breaks them, because the lock had not been tried. The owner was shown both ways and said "do both", for this question and for QUES-M. So the lock is built in this round.

What it rests on: Claude Code runs a hook named `TaskCreated` when a task is being created, and the hook can refuse the task: "Exit with code 2 to prevent creation and send feedback" (<https://code.claude.com/docs/en/agent-teams.md>, read 2026-12-25). It was not tried here; what is still unknown is design QUES-N, and the trial IMPL-U answers it before the hook is built. **后来的修改。** Tried on 2026-12-25 with real sessions: the hook works for the lead and for teammates, and needs `"onFailure": "block"` so that a failing hook refuses too (design QUES-N).

Answered for the owner:

1. The hook is given to a lead in the settings that the start command already passes for its switches, so only a session started with `coworker lead start` has it. **Rejected:** installing it for every session, as walter-worker's other hooks are. Every Claude session makes tasks for its own to-do list, and those have nothing to do with a plan.
2. When the plan or the Open Questions table cannot be read, the task is refused, as the gate does at the start (ARD-AB, point 5).
3. A second teammate of a task (`impl-k-2`) passes, because it is the same task of the plan.
4. The owner can start a lead without the hook, with `--no-task-hook`, in case the hook itself is at fault. A lead cannot take the hook off itself, because it is given when the lead starts.
5. The hook checks how a task is labelled, because the team's task list is also where each session notes its own steps. A step of a task begins with the task's id (`impl-k: write the tests`), and a step of the lead's own begins with `lead:`. So the hook does not stop a lead that puts other work under such a label; it stops a lead that drifts, and the task names on the Live page show the rest. A task of the plan is open unless its status says done or dropped. **Rejected:** refusing every title that is not exactly a plan id (every session's own checklist would be refused, and the lead would pass each refusal on to the owner).

**Rejected:** waiting for TST-Q, which the session recommended (the owner chose not to wait). A hook that also keeps a lead from editing the plan or the table: it would stop the owner's own edits made through that session, and git shows such an edit.

**后来的修改。** The program is called `ww` since 2026-12-26 (walter-worker ARD-P): the command is now `ww lead start`.

**后来的修改。** [ARD-AY](#ard-ay): a feature without any plan file is an exception; there the hook lets every title pass.

### ARD-AC — The reader of a permission prompt is made stronger first

**后来的修改。** The owner accepted the details marked as answered for the owner on 2026-12-26.

**Status.** The owner, 2026-12-25, in answer to design QUES-M. Five details below are answered for the owner and are marked so; the last two, and the wider third, came from a review of this entry (`../raw/review/2026-12-25-spec-review-walter-worker-swarm-owner-answers.md`).

**Reason.** The owner had decided that permission prompts are answered in the window as on the Live page (ARD-P). The review found two weaknesses that the page has too. The owner sees the tool and its purpose line, which Claude writes itself, but not the command. And the mark that is compared before a key is sent is made from those words alone, so two prompts in a row for the same tool with the same purpose line have the same mark; an answer meant for the first can land on the second. In a team this is likelier, because a teammate's permission prompts appear in the lead's session one after the other (<https://code.claude.com/docs/en/agent-teams.md>). An approved command cannot be taken back. The owner was shown both ways and said "do both". So the reader is changed first, and the window answers permission prompts only with the changed reader.

The reader belongs to the Live page, and its documents said until now that the command is left out because it can hold a secret. That rule is changed there, as ARD-DM of the feature analytics-dashboard (ARD-Y: the page's behavior is written in its own documents).

Answered for the owner:

1. The command is given only to this machine: to the window, and to a browser on the machine the sessions run on. Another machine that opens the page sees the tool and the purpose line, as today. This keeps the purpose of the old rule. **Rejected:** showing the command to every reader of the page.
2. The command is read from the pane's screen each time and is kept nowhere: not in the database and not in a log.
3. A prompt is answered in its pane, not from the window or the page, whenever the reader cannot be sure that it shows the whole command: the command is longer than what was read, the prompt has no box the reader knows, or a line that looks like one of Claude Code's borders stands where none should be. The last case is a command made to draw a second, harmless-looking prompt inside its own box; the review showed on a prepared screen that today's reader is fooled by it. **Rejected:** showing the part that fits, which is again approving what was not seen.
4. On the page, a new permission prompt under an open box takes no click for a moment, so that a click meant for the first does not land on the second.
5. Another machine gets no mark for a permission prompt, because a mark made from the command would let it test a guess of the command.

**Rejected:** leaving the reader as it is and answering permission prompts in the window at once (what the documents said before the owner's answer). A counter of prompts instead of the command in the mark: it tells two prompts apart but still does not show what is approved.

**后来的修改。** IMPL-S changed the reader on 2026-12-26 (7f66fcb5). Where this entry says "today's reader", it means the one before.

### ARD-AB — Details settled after the spec review

**后来的修改。** The owner accepted these points on 2026-12-26.

**Status.** Answered for the owner by the session that rewrote the documents, on 2026-12-25, after the review `../raw/review/2026-12-25-spec-review-walter-worker-swarm-rework.md`. The owner had said to commit once the review was done, so none of these was shown first; each can be overturned (design QUES-J).

**Reason.** Two reviewers read the rewritten documents against the code and the official pages. These eight points had to be settled for the documents to agree with the code and with each other:

1. In a project's folder of checkouts the session is the tech lead, even when the folder's own `CLAUDE.local.md` names a feature (design DSGN-D). Such a file exists on this machine, and the hook would otherwise give a tech lead one feature's facts. **Rejected:** deleting or changing that file (it is the owner's).
2. Reading the handoffs adds to the diary those of the tracker that it lacks, and a handoff about one task carries the plan's id (DSGN-M). Sessions write to the tracker today, as a skill of another project tells them to, and with one teammate per task the newest handoff would otherwise be about one task. **Rejected:** changing that other project's skill in this plan.
3. A lead reaches an old teammate with `coworker lead tell`, which sends only to an empty prompt line, and addresses panes by their id (DSGN-K). **Rejected:** letting the lead type with tmux itself (a line typed into a pane that shows a question answers the question).
4. The start command stops when a lead already runs in the checkout (DSGN-H). **Rejected:** leaving it to the owner to notice.
5. The gate stops when the Open Questions table cannot be read, and only the owner changes its Blocking column (DSGN-H).
6. Work that fails the acceptance run is the same task again and goes to a second teammate of that task, `impl-k-2`, without asking the owner (DSGN-I). **Rejected:** treating it as a new task, which the plan does not have.
7. In the window, text is typed after `i`, tabs keep their place, an answer that allows something from now on needs its key twice, and nothing is sent to a pane in copy mode or in a window with synchronized panes (DSGN-N). The seventh point goes beyond "as on the page" in one place, the second key.
8. The window is given the current pane's folder, because a pop-up and the status bar do not know it (DSGN-N).

Two things the review found are left to the owner as open questions and are not settled here: whether a hook enforces the gate (design QUES-L), and whether permission prompts are made safer before the window answers them (design QUES-M).

**后来的修改。** The owner answered both on the same day, with yes: ARD-AD for the hook and ARD-AC for the permission prompts.

**后来的修改。** The program is called `ww` since 2026-12-26 (walter-worker ARD-P): the command of point 3 is now `ww lead tell`.

### ARD-AA — A lead starts only in a ready checkout

**Status.** Recorded afterwards, on 2026-12-25, by the session that rewrote the documents. The requirement (PRD-R) and its code came with pull request 155 of walter-worker, whose change-log line in the PRD names the owner and that day. The owner's own words were not found by this session: UNKNOWN; ask the owner or the session that made pull request 155.

**Reason.** As the design states it (DSGN-H): a lead has one checkout, and a teammate cannot be placed in another folder (ARD-G), so a lead started in the wrong folder cannot be moved later. A lead cuts its tasks from the implementation plan and checks them against the test plan, so a checkout without them has nothing to hand out. **Rejected:** UNKNOWN; none is recorded.

**后来的修改。** [ARD-AY](#ard-ay): the four documents are no longer a condition; the command only names those that are missing.

### ARD-Z — Three kinds of test

**Status.** Answered for the owner (tracker issue 109, design QUES-G).

**Reason.** The three test runs of 2026-12-25 and the key test of the same day were done this way: what needs no Claude is tested with prepared data, and what Claude Code itself does is tested with real sessions in a tmux server of their own. The part of the terminal window that reads a question and sends an answer can be tested with a prepared screen text, so it is automated. **Rejected:** putting the field cases into the ordinary test run (they cost tokens and need a terminal).

### ARD-Y — Where the Live page's requirements are written

**Status.** Answered for the owner (tracker issue 108, design QUES-F).

**Reason.** The page belongs to the analytics-dashboard feature, and its design already holds how the page answers a waiting session: `docs/features/analytics-dashboard/features/live-sessions/design/live-sessions-design-answers.md`, clauses DSGN-DE to DSGN-DL, built on 2026-12-16 in `src/coworker/dashboard/answers.py`. Earlier versions of this feature's design said that the page offers commands and never runs them, and named analytics-dashboard PRD-K for it. That requirement covers only the command that resumes a session. The sentence was wrong and is taken out. **Rejected:** moving PRD-O, PRD-P and PRD-Q into the analytics-dashboard PRD now (they state what this feature adds, and the owner chose one set of documents, ARD-U).

### ARD-X — Peers are told again when they change

**Status.** Answered for the owner (tracker issue 115).

**Reason.** The owner's requirement of 2026-12-25 is that the sessions of one checkout know of each other. If a session is told only at its start, one that came first never learns of one that came later. Telling it again only when the set changed costs a few lines. **Rejected:** telling it at every prompt (the same lines again and again); making a session ask before it changes a file (inside a team the lead already gives each task its files, PRD-J).

### ARD-W — After a lead ended

**Status.** Answered for the owner (tracker issue 107, design QUES-E), after the owner asked on 2026-12-25 whether a lead can find its old sessions again and talk to them.

**Reason.** The roster still names every member. A resumed lead cannot take the old teammates back into its team: it does not list them, and a message to one is refused (test run 1). They can still be reached in two other ways. A teammate that survived keeps working when text is typed into its pane (test run 1), and a sentence sent from outside with tmux is taken as the user's message (key test, `../raw/research/2026-12-25-terminal-window-and-send-keys.md`). A lead that crashed gave its teammates no time to write a handoff, so the new lead asks each survivor for one first. **Rejected:** starting replacements at once (the handoff would be missing); keeping the old sessions as the default (they are outside any team and have no task list). Three points are not tested yet and are design QUES-K.

### ARD-V — The window is 10, 30, all

**Status.** Answered for the owner (tracker issue 104, design QUES-B). The owner said "do it your way" on 2026-12-25 when shown this answer.

**Reason.** It is what was built and tested (TST-C, TST-D), and it is one number that can be changed in one place. Since ARD-M the brief covers one project, so the window applies inside that project. **Rejected:** 7 days (the owner named both; there is no reason to change what is built); widening when fewer than some number were found (a second number to tune).

### ARD-U — Top level, one set of documents

**Reason.** The owner, 2026-12-25 (tracker issue 103): the feature stays where it is, and one set of documents is written to the end. Other features of this repository's code are at the top level too (`docs/features/install-and-uninstall/`, `docs/features/memory-platform/`), and the standard allows both places. The five documents had 673 lines together on that day, far below the limits. The parts of the feature depend on each other, are built in one checkout and end in one pull request. **Rejected:** moving it under `docs/features/walter-worker/features/` (every path and link changes and no behavior does); one sub-feature per part (about thirty documents of some twenty lines each).

### ARD-T — What this round builds

**Reason.** The owner agreed to this list on 2026-12-25 (tracker issue 118). Items that rest on answers made for the owner are marked so in their own entries. This round builds:

1. One tech lead per project (ARD-M): the brief covers the project, a session started in the folder of checkouts is told it is the tech lead, and the tech-lead folder with what was built around it is taken out.
2. The tech lead prints the command that starts a worktree lead (ARD-N, ARD-S).
3. The rules of the worktree lead (ARD-Q, ARD-R, ARD-W).
4. The handoff diary (ARD-O).
5. The terminal window and the count in the tmux status bar (ARD-P).
6. Telling peers again when they change (ARD-X).
7. What was left: the field-test script and the field cases, with the three untested points of ARD-W.

Waiting: reopening an ended session from the Live page with one click, starting a session in a checkout from the page, and the small additions to the page listed in `../raw/research/2026-12-25-ade-ui-comparison.md`. **Rejected:** building those now (the owner's standing preference is to build little and keep by hand what can be done by hand, and the terminal window covers half of them).

**后来的修改。** Two things were added to the round on the same day: the stronger reader of a permission prompt (ARD-AC) and the hook that enforces the gate and the plan (ARD-AD).

### ARD-S — One tmux session per checkout

**Status.** The first sentence is the owner's, 2026-12-25: "one worktree, one tmux, several panes". The rest was answered for the owner (tracker issue 114).

**Reason.** It is how the owner already works: on 2026-12-25 `tmux list-sessions` showed a session `walter-worker` for the project and a session `walter-worker-swarm` for this checkout. The reopen command already makes a session named after the checkout's folder when none exists (design DSGN-F), and a team's panes are made in the lead's own window (test run 2). **Rejected:** checking the session's name in the start command (it would refuse a lead for a habit, not for a fault); one tmux session per project with a window per checkout.

### ARD-R — Talk first, trace afterwards

**Reason.** The owner, 2026-12-25 (tracker issue 116), chose the fullest of three options. The product's first rule is that requirement, design and verification are talked through and written down before code. Until now only one requirement carried this rule, the document stage on the Live page (PRD-Q). Two rules are added. A task carries its id from the implementation plan, its teammate carries the task's name, its ticket is marked when it is accepted, and the handoff names the session, so a requirement can be followed to the session that built it. And a lead hands out nothing while the design has a blocking open question. **Rejected:** showing the document stage only (nothing then keeps a lead from starting on an unfinished design); the trace without the gate.

**后来的修改。** ARD-AD adds a hook that applies the gate each time a task is created; this entry had the gate as a rule of the start command and the skill.

### ARD-Q — Tasks from the plan, one teammate per task

**Reason.** The owner, 2026-12-25 (tracker issue 106). Claude Code's task list starts empty and knows nothing of the implementation plan; a lead without a rule cuts the work by its own judgment. This session did so: of the three tasks it proposed, one was a task of the plan cut in two and one came from the test plan. The owner asked for a rule in the skill `worktree-lead` that the work is cut by the implementation plan. The owner also asked that the end of a teammate be explicit: a teammate does not end by itself, it goes idle and could take other work, so the lead shuts it down by name. Answered for the owner: teammates take work from the team's task list while they work, and the lead marks the task's ticket on the tracker when the task is accepted (design QUES-D). **Rejected:** letting an idle teammate take the next task (its name would no longer say what it did); teammates claiming tickets on the tracker directly (two lists that can disagree).

**后来的修改。** [ARD-AY](#ard-ay): a feature without any plan file is an exception; there the lead agrees the tasks with the owner.

### ARD-P — Questions in a terminal window, answered by keys

**Reason.** The owner, 2026-12-25 (tracker issue 113). The owner first asked that a session's question be passed to the tech lead's session and answered there, and asked what it costs. Passing every message through a model costs a turn for each and fills the tech lead's context with other sessions' text. The states and last questions of all sessions are already recorded by hooks, without a model. The owner chose to have the terminal show the question, in a small window that pops up or folds out, with a tab per session and something to choose from, and to have the window type the answer into the session's pane. The key test of that day showed that it works (`../raw/research/2026-12-25-terminal-window-and-send-keys.md`), and the Live page already does the same with a check before every key (analytics-dashboard design, DSGN-DH). Asked about permission prompts, the owner said: the same as the page, both can be answered. Answered for the owner (tracker issue 117, design QUES-H): the window is a tmux pop-up and the count stands in the tmux status bar. **Rejected:** passing every action of every session into the tech lead's conversation; a panel inside Claude Code (it lives in one session, needs a wide terminal, and nobody has used that interface on this machine); jumping to the pane as the only way to answer.

**后来的修改。** ARD-AC changes one sentence: permission prompts are answered in the window only once the reader shows the prompt's command and the mark covers it, and the page changes with it.

### ARD-O — Handoff diary and tracker, the newer one wins

**Reason.** The owner, 2026-12-25 (tracker issue 113). A tech lead that is replaced loses what the owner told it. The owner asked that a handoff be written before a session ends, per feature, in the feature's checkout, "like a diary", and that the tracker keep following every feature as well; a reader takes both, compares them, and uses the newer, "because neither is certain to be complete". Asked where an instruction about priorities would go, the owner said that such a thing is a decision: it goes into the decision history, and from there it changes the order or the content of the implementation plan. Answered for the owner (tracker issue 123): the diary is `docs/state/handoff.md`, it holds the same text as the handoff on the tracker, and the newest entry of each place is compared by its time. **Rejected:** a place of the tech lead's own for what it was told; one long-lived tech lead that remembers (its context fills).

### ARD-N — What a tech lead does

**Status.** Replaced by ARD-AF on 2026-12-26.

**Reason.** The owner, 2026-12-25 (tracker issue 113), chose the middle of three options. When asked to start work on a feature, a tech lead that only knows where things stand and passes messages on can say no more than "run the start command yourself in that checkout". Printing the command, with the tmux step of ARD-S, lets the owner copy and run it. **Rejected:** a tech lead that starts the lead itself (the lead's permission prompts would appear in a pane nobody is looking at, and the owner opens terminals by hand, ARD-C).

### ARD-M — One tech lead per project, no folder

**Status.** Replaced by ARD-AF on 2026-12-26.

**Reason.** The owner, 2026-12-25 (tracker issue 113): there is one tech lead for each project; it manages the project's folder of checkouts, `<project>-worktrees`, and through it the features of that project; and no tech-lead folder is wanted, that one kind of folder is enough. What still holds of ARD-H: there are two layers; the tech lead is a plain session with a skill; it reaches other sessions with Claude Code's messages between sessions, because a team cannot cross folders (ARD-G); below it each checkout has its own team. No session sees all projects any more: the Live page does. Answered for the owner (tracker issue 124): the hook that runs at the start of a session recognizes a session started in a folder of checkouts and tells it that it is the tech lead, and no instruction file is placed there, because Claude Code loads the instruction files of parent folders into every session below them. The folder `~/project/tech-lead` was moved to the trash on 2026-12-25 at the owner's word. **Rejected:** one tech lead for all projects (ARD-H); an instruction file in the folder of checkouts.

### ARD-L — The five documents may be rewritten in one go

**Reason.** The owner, 2026-12-25: after the interview the owner agreed to the summary and said to make a new branch and start changing the five documents. The decisions above change most sections, which cannot be done in edits of ten lines. **Rejected:** many small edits (the documents would contradict each other between them).

### ARD-K — First version is the read side

**Status.** The author's proposal, never confirmed. Replaced by ARD-T on 2026-12-25.

**Reason.** The owner asked on 2026-12-25 for the specs to be finished and the work merged, and stated the goal as: the tech lead can manage all sessions, and the dashboard shows what every working session is doing. Reading comes before writing in every plan of this project, and the read side already meets that goal. **Rejected:** building the terminal version first (only a mock was asked for); letting the page run commands that reopen sessions (the dashboard's own rule is that it offers the command and never runs it, analytics-dashboard PRD-K).

### ARD-J — Recent first

**Reason.** The owner said on 2026-12-25 that the tech lead should put the sessions of the last days first and widen the search only when they hold nothing, with results by session from newest to oldest. The owner named both "a week" and "10 days"; 10 is used until QUES-B is answered. **Rejected:** searching everything every time (658 sessions were in the analytics database on 2026-12-25, counted with a query of `~/.coworker/analytics/analytics.db`, and old ones drown the current work).

**后来的修改。** ARD-V settles the length of the window and the steps of widening, which this entry left open.

### ARD-I — Lead inside tmux, mode auto, task tools on

**Reason.** Test run 2 showed that a lead started inside tmux splits its own window and starts no second tmux server, and that the shared task list works once `CLAUDE_CODE_ENABLE_TODO_TOOLS` is passed in `--settings`. Test run 1 showed that a lead outside tmux in mode `tmux` starts a second server, in which the owner's restore script reopened 15 saved sessions. Mode `auto` never starts a second server: outside tmux it runs teammates inside the lead's process. The guard line was added to `~/.tmux/scripts/restore_on_start.sh` on 2026-12-25 and tested. Source: `../raw/research/2026-12-25-agent-teams-field-test.md`; [task tool availability](https://code.claude.com/docs/en/tools-reference.md#task-tool-availability). **Rejected:** mode `tmux` outside tmux (the second server); exporting the variable in the shell (the official page says split-pane teammates do not inherit it).

**后来的修改。** ARD-AG moves the panes of the teammates out of the lead's window, into a tmux session of their own.

### ARD-H — Two layers, disposable tech lead

**Status.** Replaced by ARD-M on 2026-12-25. The two layers and the messages between sessions still hold; the tech-lead folder and the one tech lead for all projects do not.

**Reason.** The owner wants one place that manages several projects, each with several features, each with several sessions, and wants to be able to start a new tech lead at any time (2026-12-25). An agent team cannot be that place: it lives in one folder, ends with its lead, and cannot be found again after the lead is resumed (test run 1). Messages between sessions work across folders: in test run 3 a tech lead in one folder instructed a lead in another, which asked its two teammates and answered. **Rejected:** one large team under the tech lead (teammates cannot work in another folder); a tech lead that remembers (its context fills, and a second tech lead would know nothing).

### ARD-G — One lead, one checkout

**Reason.** In test run 3 the lead reported that the tool that starts a teammate has no working-folder parameter, and the team's record showed the same folder for every member. A session has one team, and teammates cannot start teams of their own ([official page](https://code.claude.com/docs/en/agent-teams.md), Limitations). The owner accepted this on 2026-12-25. **Rejected:** telling a teammate to change folder by itself (it would not load that folder's `CLAUDE.md` at start).

### ARD-F — Agent teams inside a checkout

**Reason.** The owner chose the official feature over the open-source orchestrators surveyed in `../raw/research/2026-12-16-swarm-landscape-and-value.md`, and confirmed it on 2026-12-25 after seeing its limits. Teammates load the checkout's `CLAUDE.md` and `CLAUDE.local.md` (test run 3), which is what the owner asked for. **Rejected:** plain subagents (they report only to the session that started them and the owner cannot talk to one directly); a third-party orchestrator.

### ARD-E — No hive view

**Reason.** The owner, 2026-12-16: not needed, a list in one session is enough. **Rejected:** the three-dimensional beehive of the first request.

### ARD-D — No account per worker

**Reason.** The owner, 2026-12-16: if the sessions share the work out among themselves and finish it, there is nothing to track per worker. **Rejected:** the ledger of the first request (worker, session, tmux name, time, tokens, quality).

### ARD-C — No terminal automation

**Reason.** The owner, 2026-12-16: opening a tab by hand is fine, and nothing more than needed should be built now. **Rejected:** scripts that open WezTerm or iTerm2 tabs.

### ARD-B — One folder and branch per checkout

**Reason.** The owner, 2026-12-16: all workers share the lead's folder; it is enough that the lead shares the work out clearly. Agent teams give teammates no checkout of their own either. **Rejected:** a checkout per worker with a merge step (the first request).

### ARD-A — Native first

**Reason.** The owner, 2026-12-16: what Claude Code does itself is used. The survey found that general orchestration is being taken over by the vendor's own features, so a thin layer has less to lose. **Rejected:** building an orchestrator.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | ARD-A to ARD-K |
| 0.2 | 2026-12-25 | After the owner's interview: ARD-L to ARD-Z; ARD-H replaced by ARD-M and ARD-K by ARD-T; ARD-J amended by ARD-V |
| 0.3 | 2026-12-25 | After the spec review: ARD-AA (the ready checkout of PRD-R, recorded afterwards) and ARD-AB (eight details answered for the owner) |
| 0.4 | 2026-12-25 | The owner answered the two questions the review left open: ARD-AC (the reader of a permission prompt is made stronger first) and ARD-AD (a hook enforces the gate and the plan); ARD-P, ARD-R, ARD-T and ARD-AB carry a line on it |
| 0.5 | 2026-12-25 | After a review of ARD-AC and ARD-AD: what the hook checks and cannot see (ARD-AD, point 5); when a permission prompt is not answered from here, the moment's wait on the page, and no mark for another machine (ARD-AC, points 3 to 5) |
| 0.6 | 2026-12-25 | ARD-AE: the feature moves under walter-worker; ARD-U struck |
| 0.7 | 2026-12-26 | ARD-AE: the place changed again, by walter-worker ARD-M |
| 0.8 | 2026-12-26 | ARD-AF: one lead per feature; ARD-M and ARD-N struck |
| 0.9 | 2026-12-26 | The owner accepted the details of ARD-AB, ARD-AC and ARD-AD |
| 0.10 | 2026-12-26 | ARD-AG: teammates in a tmux session of their own |
| 0.10.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.10.2 | 2026-12-27 | The introduction says which answered decisions the owner was shown and which the owner accepted. ARD-AB, ARD-AD and ARD-AF: a line on the command's name `ww`. ARD-AC: a line on the changed reader |
| 0.11.0 | 2026-12-27 | The owner accepted the details of ARD-AF and ARD-AG, and decided on an even layout of the panes |
| 0.12.0 | 2026-12-27 | ARD-AH: a lead watches a source |
| 0.13.0 | 2026-12-28 | ARD-AI: tasks for Claude Code and Codex |
| 0.14.0 | 2026-12-28 | ARD-AJ to ARD-AR: asking other models (cicidi/walter-worker#272); a line in ARD-AI |
| 0.15.0 | 2026-12-28 | ARD-AW: the lead hands out every issue; a line in ARD-AH |
| 0.16.0 | 2026-12-28 | ARD-AS: `model-team` is a part of walter-worker |
| 0.17.0 | 2026-12-28 | After the review by Astra: ARD-AR points 3, 6 and 7 clearer and point 11 new; ARD-AM, ARD-AO and ARD-AP say more exactly what was decided |
| 0.18.0 | 2026-12-28 | ARD-AT: the team `claude` builds this feature; a line in ARD-AP |
| 0.19.0 | 2026-12-28 | After the review by Fable: ARD-AU; ARD-AR points 1 and 2 turned round, 4 and 11 brought up to date; lines in ARD-AO, ARD-AP and ARD-AT |
| 0.20.0 | 2026-12-28 | ARD-AX: the owner's four answers, and how the rule for Codex looks; ARD-AR says which points are confirmed |
| 0.21.0 | 2026-12-28 | ARD-AX: the details of the rule for Codex after Fable's look: a form of its own, its limits, where there is no rule, fixed programs, built last |
| 0.22.0 | 2026-12-28 | ARD-AY: a missing spec is a hint; a line in ARD-AA, ARD-AD and ARD-Q |
| 0.23.0 | 2026-12-28 | ARD-AZ and ARD-BA: the record of asked models (cicidi/walter-worker#277) |
| 0.24.0 | 2026-12-28 | ARD-BB: what the review by Fable changed in the record; a line in ARD-BA |
| 0.25.0 | 2026-12-28 | ARD-BC: small points of the record that the test plan had left open |
| 0.26.0 | 2027-01-01 | ARD-BD: a review before every merge, and the same session fixes |
| 0.27.0 | 2027-01-02 | ARD-BD point 7: whole lists, sent times, whole marks, names in one checkout |
| 0.28.0 | 2027-01-02 | ARD-BI: a review lead, labels for the state, three rounds, clean-up after the merge; a line in ARD-BD (one edit over the limit, agreed by the user: SDD ARD-ED) |
| 0.29.0 | 2026-12-28 | ARD-BJ and ARD-BE: a team of models (cicidi/walter-worker#279) |
| 0.30.0 | 2026-12-28 | ARD-BF: what the review by Fable changed in a team of models; a line in ARD-BE |
| 0.31.0 | 2026-12-28 | ARD-BG: the model of the running answer, after the second look; a line in ARD-BF |
| 0.32.0 | 2026-12-28 | ARD-BH: what the test plan of a team of models had left open; a line in ARD-AT, ARD-BF and ARD-BG |
| 0.32.1 | 2026-12-28 | ARD-BH, point 15: no seat judges a set that its own model wrote in |
| 0.32.2 | 2027-01-02 | The decision on the four commands of a team of models is called ARD-BJ: master has an ARD-BD of its own since 2027-01-01 (cicidi/walter-worker#279) |
