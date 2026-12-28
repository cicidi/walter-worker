---
feature: memory-platform
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-16
---

# Memory Platform — Decision History

Decisions about memory capture, storage, and curation. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-Z | 2026-12-28 | Claude Code's own memory is read at each search, by words, and is not copied into walter-worker's store. |
| ARD-Y | 2026-12-27 | Text a model writes for the user is in the language of `output.language`; when that is empty, in the language of the user's messages. This replaces the fixed language of ARD-T; the short English name of a skill stays. |
| ARD-X | 2026-12-27 | Wrong-history entries are written to `~/.ww/memory/wrong-history/`, not into the project the command runs in. |
| ARD-T | 2026-12-25 | The sentence that describes a skill draft is written in Simplified Chinese. The capture prompt keeps asking for a short English name; the name of an offer stays as the summary model writes it. |
| ARD-J | 2026-12-16 | Language-model calls go to Haiku through `claude -p`; DeepSeek or Gemini is used only when the plugin option `cloud_llm` names it, and a job whose Haiku call fails is queued instead. This replaces the model chain of ARD-B; the local vector store and embeddings of ARD-B stay. |
| ARD-H | 2026-11-24 | The session summary (memory capture, then close) runs once per session from a detached SessionEnd hook; the Stop hook no longer runs capture or close. |
| ARD-G | 2026-11-24 | This feature's documents describe the memory code as it behaves at `a0f4ce0` and are the authority for current behavior; the older memory design and memory-graph-spec.md under docs/features/self-evolving-agent/ remain as design history and are not edited here. |
| ARD-F | 2026-11-24 | The review-fix pass for this backfill is applied as edits larger than the 10-line/200-character limit, authorized by the owner's 2026-11-24 instruction to decide the approach ("你自己看着弄"). |
| ARD-D | 2026-11-24 | Where the code does not meet a requirement, the PRD keeps the requirement, the design states what the code does today, and the gap is a design Open Question for the owner to decide. |
| ARD-A | 2026-11-24 | The uncommitted 2026-11-04 drafts are rewritten whole in their first commit. Their IDs were never published, so no old-to-new table is kept. |
| ARD-W | 2026-09-25 | The `knowledge` skill's two commands exist: `coworker knowledge summarize` and `coworker knowledge analyze`. The prompt holds the session's text, bounded per message and in total. A `--since` value that is not understood is an error. A model answer that is not JSON does not stop a batch. |
| ARD-I | 2026-07-28 | The code part of the graph is read again every week, and the facts of sessions are not linked to it: facts, lessons, and code are searched each on their own. |
| ARD-C | 2026-07-27 | Capture writes graph facts to a pending dump; a separate merge step folds dumps into `graph.json` with atomic writes. |
| ARD-E | 2026-07-25 | Skill staging is limited to three per 24 hours by a circuit breaker, and promotion needs human approval. |
| ARD-B | 2026-07-25 | Lessons are stored in mem0 over a local vector database with local embeddings; language-model calls go to DeepSeek, with Gemini as fallback. |
| ARD-V | 2026-07-08 | A knowledge card is compared with the cards already stored for its session in three stages: a key made of its words, then how alike the titles are, then a question to a language model. |
| ARD-U | 2026-06-12 | Recorded sessions are analyzed afterwards and on request, over the analytics database, which also gets the results. Nothing is analyzed while a session runs. |

## Evidence Appendix

### ARD-Z

**Depends on:** none

The issue list of 2026-12-27 (ww-m03) asked to import Claude's own memory. The owner said on 2026-12-28 that a search of the memory shall search it along (session `d3d1a316`). A copy would go out of date when Claude changes or deletes a note, and would show the same note twice.

Both ways to search were tried on 2026-12-28 on the 123 notes of the owner's machine, with 22 questions that sessions had asked before and 6 made up for the trial. By words, and for questions in English, a note that answers the question scored 0.27 or more, and a question about an apple pie scored 0. By meaning, with the local model BGE-small, notes that had nothing to do with the question scored 0.6 to 0.7 and so could not be told from an answer, and each search took about 3 seconds more to compute the vectors. A Chinese question about an English note was found badly both ways. The limit of 0.25 comes from this trial.

Rejected: importing the notes into mem0. Rejected: the search by meaning. Rejected: a `--mode` of its own, which nobody asked for.

### ARD-Y

**Depends on:** none

The prompts for the outcome summary, the handoff, the skill drafts and the description of a picture named Chinese, so every user got Chinese text, also one who works in English. The issue list of 2026-12-27 (ww-n06) asked for one setting that every prompt uses, and for a test that no prompt names a language. An empty setting follows the user's messages, so an installation needs no setup. The owner's own reason in ARD-T still holds: with `output.language` set to `Simplified Chinese`, the drafts are in Chinese as before. Rejected: the language of the system's locale, because it is English on many machines whose user writes Chinese. Evidence: `new-issues-2026-12-27.md`, issue ww-n06; `tests/python/test_language.py`.

### ARD-X

**Depends on:** none

A user reported on 2026-12-23 that the lesson folder was made inside whatever project the command ran in. The path was relative to the current folder, so a lesson was seen only from the folder it was written in, `refresh` run elsewhere erased the block, and a private lesson could be committed by accident. The owner agreed on 2026-12-27 to the proposed place in the home folder. Entries already committed in a project are still read there, so nothing had to be moved. Rejected: finding the project's root and writing there, because the lesson would still sit in a repository that may be public. Evidence: the owner's answer of 2026-12-27 to QUES-F ("ok").

### ARD-T

The owner approves or rejects drafts on the Evolution page and asked for them in Chinese. The model was not told a language, and the 19 drafts that were waiting on 2026-12-25 were in English. Those 19 were rewritten by hand that day, outside the repository.

Capture names were English before and stay English, because a name is typed as a command and the new instruction could otherwise make the name Chinese too. The name of an accepted offer is not changed: it is in the language of the prompts, and a folder with such a name works. The owner asked for Chinese text and did not mention names.

The same sentence becomes the `description:` of the installed skill, which Claude reads to decide when to use it, so one sentence serves both readers. A trial on 2026-12-25 with an invented English session gave a Chinese description under an English name from the capture prompt, and a Chinese statement from the offer prompt (model `claude-haiku-5-5`, one run each).

Rejected: a language setting, since one person uses this program. Rejected: a second, English sentence kept for the installed skill, because two texts can drift and nobody asked for it. Evidence: the owner's message of 2026-12-25 in session `dcaf382f`; tracker cicidi/agent-job-tracker #101.

### ARD-J

An API key on the machine used to be enough to send session text to DeepSeek or Gemini. The install-and-uninstall feature made the cloud model an explicit, per-machine choice that is off by default ([install-and-uninstall ARD-E](../../install-and-uninstall/decision-history/install-and-uninstall-decision-history.md), its design DSGN-D). This entry records it here so that this feature's history no longer states the old chain as current (install-and-uninstall QUES-B). Rejected: editing ARD-B in place, because the log is append-only.

### ARD-W

The `knowledge` skill told users to run both commands, but no such command group existed; the module behind it was tested, but nothing called it. Making the commands work showed three faults, fixed in the same commit. The prompt held only counts, so the model was asked to summarize a session it had not been shown. A card without a title or a type stopped the rest of a batch. Any text given to `--since` was read as yesterday, so `--since 2026-07-01` quietly returned one day. An answer that is not JSON no longer stops a batch either: "the session still gets its summary row". Rejected: answering a `--since` value that is not understood with yesterday's sessions, "rather than answering a different question". Two effects of the choices are open: the total bound cuts the instruction off (QUES-X), and an unreadable answer replaces good notes (QUES-W). Evidence: walter-worker commit `9ad28ac`.

**后来的修改。** Both effects were settled on 2026-12-26 (QUES-W, QUES-X, PRD-AE; built by IMPL-X): the instruction is always sent whole, and an answer that cannot be read leaves the stored notes as they are and is reported as a failure.

### ARD-I

The owner asked who updates `graph.json` and how the two sources match. The owner accepted these answers ("ok"): Graphify is an input that is only read, on a weekly schedule, and never writes weights; and capture does not try to link to code nodes, because a model guesses their ids ("三条线各搜各的，不强制互联"). Rejected: matching a fact to the code by name. Evidence: session `0af535af`, 2026-07-28 01:08 to 01:25; the memory graph spec (`docs/features/self-evolving-agent/spec/memory-graph-spec.md` at `07fe388`) §5.3. Neither was complete on 2026-12-14. Nothing ran the weekly read, and 198 of the 329 files the code part named no longer existed under those paths. Facts and code shared one list of starting points in a search (DSGN-C, DSGN-I).

### ARD-H

The owner decided on 2026-11-24: "stop hook 只记录chat history 不做summary". The owner then chose to run the summary once per session ("run once"). The code states why: Stop fires after every reply, so capture made one 15-20 s model call per reply (`on-session-end.sh:4-7` at `a91ebbd`). The hook detaches the run because, as its comment says, Claude Code cancels a SessionEnd hook after 1.5 s (`on-session-end.sh:9-12`); newer Claude Code releases may differ. Rejected: keeping capture and close on Stop. Evidence: walter-worker PR #22, merged as `a91ebbd`; the owner's words of 2026-11-24.

### ARD-G

The 2026-11-24 review found a second, older design for the same subsystem: the older memory design (`docs/features/self-evolving-agent/design/memory-platform-design.md` at `07fe388`) and the memory graph spec (`docs/features/self-evolving-agent/spec/memory-graph-spec.md` at `07fe388`). The code still cites the second one as its specification, in `src/coworker/memory/graph.py` line 3 at `a0f4ce0`. The two disagree with this feature on facts; for example, the older design's overview figure puts `coworker memory sync` in the capture layer on its per-turn path, while in the code `memory sync` imports Graphify output. One fact needs one home, so this feature's documents state current behavior and the older ones are kept only as history. Rejected: editing the older documents in this pass, because that is outside this pass's scope, and retiring them now, which would go through doc-organize and needs the owner. Evidence: `raw/review/2026-11-24-spec-review-memory-platform-gaps.md`, finding I3.

**后来的修改。** The older documents were deleted on 2026-12-26 (walter-worker [ARD-L](../../walter-worker/decision-history/walter-worker-decision-history.md#ard-l)); their last version is at `07fe388`.

### ARD-F

The review listed 16 findings rated 3 or more, and most of them change several paragraphs and tables at once. Applying them under the 10-line and 200-character limit would take many dozens of edits that cannot be reviewed apart from each other. The owner told the agent on 2026-11-24 to decide the approach ("你自己看着弄"). Rejected: splitting the pass into edits within the limit. Evidence: `raw/review/2026-11-24-spec-review-memory-platform-gaps.md`; the owner's instruction of 2026-11-24.

### ARD-D

The 2026-11-24 fact pass found eight gaps (QUES-A to QUES-H), two of which can block or lose graph updates. The spec standard's conflict rule is to report and ask, never to pick a side silently. Rejected: lowering the requirements to match the code. Evidence: the design's Open Questions, each citing the code at `a0f4ce0`.

### ARD-A

The drafts omitted the whole graph pipeline, claimed safety gates on every destructive write and an audit log of every memory change, and said keys could come from `~/.coworker/.env`; the code does none of these. Rejected: correcting them in many small edits. Evidence: the drafts in the shared checkout at `docs/features/memory-platform/`; `src/coworker/memory/` at `a0f4ce0`.

### ARD-C

Merging into the graph means loading, deduplicating, and saving the whole file; doing that inside the capture hook would lengthen every session's end, and a crash mid-write could damage the graph. A pending file per session decouples the two, and writing through a temporary file and a rename keeps the graph whole. Rejected: merging in the capture hook. Evidence: walter-worker commit `c6cacd5`.

### ARD-E

An unattended loop that writes skills could flood the user's skill list. A small daily cap and a human approval step keep that bounded. Rejected: automatic promotion. Evidence: walter-worker commit `bde0ac9`.

### ARD-B

Local embeddings keep stored vectors on the machine and cost nothing per call; the language model is needed only for extraction. DeepSeek was chosen as the primary provider for cost. Rejected: a hosted vector service. Evidence: walter-worker commits `fb7018b` and `3eab5b8`.

### ARD-V

The commit gives one reason: "preventing duplicate knowledge entries per session". The question went straight to DeepSeek at first; since 2026-12-14 it goes through the model client (commit `9e23370`), so ARD-J decides who is asked. Rejected: UNKNOWN; the commit names no other option. Evidence: walter-worker commit `8cf4204`.

### ARD-U

The product document written the day before lists among its non-goals "No real-time analysis — runs offline, not during active sessions". Rejected: analysis during the session. The same document planned to run the analysis through OpenCode, started by a program; the commands call a model through the model client instead, and when and why that changed is UNKNOWN. Evidence: walter-worker commit `5aa3871`; the knowledge skill PRD (`docs/features/walter-worker/prd/2026-06-11-knowledge-skill-prd.md` at `07fe388`) of 2026-06-11.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-24 | Created with ARD-A to ARD-E |
| 0.2 | 2026-11-24 | Review fixes: ARD-F (edit-size authorization for the review-fix pass) and ARD-G (this feature is the authority for current behavior) added |
| 0.3 | 2026-11-24 | ARD-H added: the summary runs once per session from a SessionEnd hook; the 1.5 s limit attributed to the hook's comment |
| 0.4 | 2026-12-14 | ARD-I added: two decisions of 2026-07-28 that stood only in the session and the older spec |
| 0.5 | 2026-12-16 | ARD-J added: Haiku first, a cloud model only when `cloud_llm` names it (install-and-uninstall QUES-B) |
| 0.6 | 2026-12-25 | ARD-T added: skill drafts are described in Chinese |
| 0.7 | 2026-12-25 | ARD-U to ARD-W added: three older decisions about the knowledge commands, from the backfill of 2026-12-12 |
| 0.8 | 2026-12-26 | Links to deleted documents name their path and commit instead (walter-worker ARD-L) |
| 0.8.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.8.2 | 2026-12-27 | ARD-W: a note that its two open effects were settled on 2026-12-26 |
| 0.9.0 | 2026-12-27 | ARD-X added: wrong-history is kept in the home folder |
| 0.10.0 | 2026-12-27 | ARD-Y added: the language of generated text is a setting |
