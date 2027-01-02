---
feature: core-cli
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Core CLI — Design: secrets in the settings

This is a part of the [core CLI design](core-cli-design.md). It meets PRD-AU and PRD-AV of the [PRD part on one settings file and its page](../prd/core-cli-prd-settings-page.md). The file and the page themselves are in [another part](core-cli-design-settings-page.md). Of it, IMPL-AH built the text and path forms of `llm.auth`; the rest is not built. Today's rule is in [DSGN-K](core-cli-design-settings.md): a secret is the name of a variable or a command; only `llm.auth` may also be text or a path.

A *secret* here is one of the two settings that hold one: `llm.auth`, the key of the stand-in model in the cloud, and `dashboard.password`. A *session* is a conversation in Claude Code, Codex or OpenCode whose model can run commands.

**Tried** means tried on 2026-12-28 on Linux with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5, in home folders made for it, with an invented word as the secret and a stand-in for the model. The record is `../raw/research/2026-12-28-settings-secrets-trial.md`. A review of the first draft and the answers to it are in `../raw/review/2026-12-28-opus-302/`.

## Design

### DSGN-Z

**How a secret is kept.** This implements PRD-AU.

**What can be promised.** The owner asked to "make sure the LLM cannot read the values". For the dashboard's password this is possible: it is only compared, so the file keeps a hash, from which the password cannot be calculated back. For a key that walter-worker has to send, nothing that was tried achieves it: what the program can read, a session can read, because both run as the same user. A path or a key store does not change that. A file of its own still helps: a rule can name it, and the settings file can be opened, copied and shown without harm.

**The forms.** A secret stands in `ww-config.json` in one of five forms:

| Form | Where the value is | Allowed for |
|---|---|---|
| `{"path": "secrets/llm.auth"}` | in a file of its own that only the user can read (mode 600); by default in `~/.ww/secrets/` (mode 700). What the user is offered first for a key | both |
| `{"hash": "scrypt:<n>:<r>:<p>:<salt>:<hash>"}` | nowhere | `dashboard.password` |
| `{"env": "NAME"}` | in a variable, as today | both |
| `{"command": "..."}` | where the command gets it, for example a key store, as today | both |
| `{"text": "<value>"}` | in the user's settings file itself | `llm.auth` ([ARD-AC](../decision-history/core-cli-decision-history-02-settings-page.md#ard-ac)) |

The owner's order allows the last form ("or config in the json") and in the same breath wants that no model can read the value. These two exclude each other, more than a path does: every session may open the settings file, and no rule can forbid it without also ending the help that a model gives with the settings. So the question is the owner's, and the design holds for both answers. Which forms a secret may have is one line in its declaration in `settings.py`. A yes adds `text` to the line of `llm.auth`. Everything else in this document, what is shown, copied, cleaned and entered, is written for all five forms. A bare text without an object stays refused, as today.

The owner said yes on 2027-01-01. A key as text is used only while the user's file is mode 600 and in no git checkout; else the reason says why.

A key as text or in a file is one word of at least 16 characters; spaces around it are left out. `ww config set` refuses both forms.

A copy of the file before a change holds `[secret removed]` in place of such a key, and going back to it keeps the key there now (DSGN-AB).

A relative path counts from the folder of `ww-config.json`. The file holds the value alone. A file that others can read, or one in a git checkout, is refused, with the command that corrects it or the checkout it is in.

The git check looks only at the folders above the file's real path. A copy or hard link in a checkout, or a work tree that git keeps elsewhere, is not seen.

The key file is a plain file of at most 4096 bytes; a folder or a pipe is refused. Its path is named only once a file is there.

**A secret that is set and leads to no value** is not replaced by another one. For the password, `settings.secret_or_why` gives the reason and the dashboard answers 503 (IMPL-U, [web-dashboard DSGN-A](../../ui/features/web-dashboard/design/web-dashboard-design.md)). For `llm.auth` the stand-in is not asked, also when the value has a form that is not used. The variable of the shell does not stand in (`memory/llm.py`, `cloud_key`): it may be meant for another address than `llm.base_url`.

**A new form is written one release after the version that reads it.** A dashboard runs for weeks and reads the setting at each request. Tried: with the password as `hash` or `path`, the code of `9a14b2d1` and of `931e1dc2` lets a caller in the network in without a password when it names `localhost`. Since IMPL-U (`b9883133`) such a dashboard answers 503, but an older one may still run. So first a version comes out that reads the forms, and one release later `ww config secret` writes them. After it has written the password, it asks the dashboards that run on this machine for a page without a password. If one answers with anything but 401, it takes the change back and says that this dashboard has to be restarted (`ww service restart`).

**The password.** The hash is made with `scrypt` of Python's `hashlib`, with a new salt each time, n = 32768, r = 8, p = 1. The call has to name `maxmem`, because with Python's default these values fail (tried). Someone who reads the hash can still guess, and every guess costs 59 ms on the trial machine and 32 MB. So a password needs at least 12 characters. The browser sends the password with every request, so the server keeps the last one that was right, as a keyed hash in its memory, and compares with that. A wrong one costs the full time. The server computes one at a time, so many wrong ones at once cost no more memory, and the wait after ten wrong ones stays.

As long as `WW_DASHBOARD_PASSWORD` is set, it counts before the file, and every session can read it with `env`. `ww config secret` and the page say so, and that the hash protects nothing until the variable is gone.

**Entering one.** `ww config secret KEY` asks for the value without showing it, or reads it from standard input. There is no form with the value on the command line, because it would stand in the shell's history and in the list of processes. The terminal page asks in the same way. The web page takes no secret in any form ([DSGN-X](core-cli-design-settings-page.md#dsgn-x)). A key needs at least 16 characters: a shorter one can be a common word, and the cleaning of [DSGN-AA](#dsgn-aa) would then replace it in every file that a model reads.

**Never shown again.** The page, `ww config show`, `ww config get` and `ww check` say only how the secret is kept and whether it leads to a value: "a file, there since 2026-12-28". Beside a `command` it says that its value is not taken out of what a model sees. To see the value, the user opens the file.

### DSGN-AA

**What keeps a session away from a value.** This implements PRD-AV.

Eighteen ways to read the file were tried in each tool: its tool for reading, its tool for searching, and 16 commands, from `cat` to a script and an archive. Codex has only commands. The table says how many commands gave the word to the model.

| Way | Claude Code | Codex | OpenCode |
|---|---|---|---|
| nothing (file mode 600) | 16 of 16 | 16 of 16 | 16 of 16 |
| a rule of the tool that forbids the file | 8 of 16; reading and searching refused | a rule names one spelling of one command: `cat` refused, `head` not | 16 of 16 with a rule for its reading tool only; 8 of 16 with one for commands too. Reading refused, searching not |
| a hook that refuses calls that name the file | 6 of 16; searching the folder also got through | not tried | not tried |
| a hook that takes the value out of the result | 0 of 16 | 0 of 2 | 0 of 16 |

What gets past the last and best one, in Claude Code: the value in another form (base64, or written backwards), and the output of a command that ends with an error, which a hook cannot replace there. In Codex and OpenCode the output of a failed command was cleaned too. OpenCode still wrote the uncleaned output into its own database, where a later command could find it.

| Other way | What it stops | What it does not | Tried |
|---|---|---|---|
| The sandbox of Claude Code or Codex, with the file closed to it | By their documentation, commands in it cannot read the file ([Claude Code](https://code.claude.com/docs/en/sandboxing), [Codex](https://learn.chatgpt.com/docs/permissions)) | In Claude Code, hooks and MCP servers run outside it | No. Neither starts on the owner's Linux machine, because the system forbids programs without administrator rights the separation that the sandbox needs. Changing that needs an administrator. |
| The system's key store | Somebody who copies the disk; the value is in no file as text | A session: while the store was open, a second program got the value without a question. GNOME says itself that it does not protect against programs of the same user ([its page](https://wiki.gnome.org/Projects/GnomeKeyring/SecurityPhilosophy)) | Yes on Linux. macOS: UNKNOWN; to find out: whether the Keychain asks when `security` is called from a session. |
| A variable | nothing here | Every program of the user reads it, also from outside (`/proc/<number>/environ`) | Yes |
| A file of another account, and a small service of that account that makes the calls | A session, as long as it cannot become administrator (inference from the system's file rights) | A session can still use the service, but not take the key away | No. It needs an administrator. |

**The rule on the folder.** The rule that will be built forbids a folder and not one file, and every machine has a second name for it, because `~/.coworker` is a link to `~/.ww`. So this was tried too, with 21 commands, both names among them:

| Rule | Reading | Searching | Commands that got the word |
|---|---|---|---|
| Claude Code, `Read(~/.ww/secrets/**)` | refused, by both names | nothing found, by both names | 10 of 21 |
| Claude Code, the same and one for `~/.coworker` | the same | the same | the same 10 |
| OpenCode, a `read` rule for both names | refused | got it | 21 of 21 |
| OpenCode, that and a `bash` rule for `.ww/secrets` | refused | got it | 11 of 21, among them `cat ~/.coworker/secrets/llm.auth` |
| OpenCode, `read` and `bash` rules for both names | refused | got it | 10 of 21 |

What got through were a search of the folder above, a redirected input, a change of folder, wildcards, a name put together, Python, a script and an archive; in Claude Code also a link, in OpenCode also `cat *` inside the folder.

**What is to be built.** Two things, in this order. The page says beside the key of the stand-in: "A session on this machine can read this if it tries. walter-worker keeps it from happening by accident."

1. *A rule that forbids the folder of the secrets*, by both names, in Claude Code (`Read`) and in OpenCode (`read` and `bash`). It costs nothing at run time and stops the plain attempt before it happens. `ww setup` offers it as a question of its own, which `--yes` does not answer. It shows the lines and takes a copy of the tool's file, and `ww setup --remove` takes out exactly these lines. Whether it may offer that is [QUES-AL](core-cli-design.md#open-questions). Codex gets none, since a rule there names one spelling only. If the owner allows a key as text, the rule names `ww-config.json` as well.

   The same rule goes on the command line of every Claude Code that `ww` starts as an agent: by `ww run`, by `ww memory validate` and by `ww task run`. That is walter-worker's own command and waits for no answer. An agent gets a text that somebody else may have written, such as a quoted issue, and Claude Code puts a file that this text names as `@path` into the request without a tool call. Tried with four spellings, the old folder name among them: without the rule the invented key was in the request each time, and with `--disallowedTools "Read(~/.ww/secrets/**)"` never. The attachments cannot simply be switched off as for the summaries, because an agent may need the other files that its task names. Whether `codex exec`, which `ww task run` can start too, reads such a path is UNKNOWN; the task has to try it.
2. *The value is taken out of results.* The hooks that walter-worker already runs after each tool call replace every value it knows by `[secret removed]`: in Claude Code through `updatedToolOutput`, in Codex through the reason of a blocked result, in OpenCode in `tool.execute.after`. The hook knows the values from the files that the settings name and from the variables that it sees itself. It does not run a `command`: that would ask the key store at every tool call. Codex runs a hook only after the user has approved it there. The setting is `secrets.clean_output`, on by default.

**What the second one does not cover.** Besides other forms of the value and failed commands in Claude Code, these were not tried, and the task has to try them: a file that the user puts into the prompt with `@`, which is no tool call; tools of MCP servers; subagents; long output that Claude Code writes into a file; the arguments of a call; and an edit of a file whose text was cleaned when it was read, which can fail or write `[secret removed]` into the file. A cleaned result also tells a session that guesses that its guess was right.

The owner decides whether this is enough. If it is not, two ways are left, the sandbox and the other account. Both need an administrator, and neither was tried. The recommendation is to build the two things above, and that the owner tries the sandbox once by hand: by its documentation it closes the file to commands, for one change to the system.

### DSGN-AB

**Where a value could get out by another way.** This implements PRD-AU.

| Place | Today | Then |
|---|---|---|
| The page, `ww config show`, `get` | the reference, never the value (tried) | the same |
| An error | a text in the file is refused without repeating it (tried) | `secret_or_why` names the setting and the exit code, never the command or what it wrote (IMPL-U) |
| Copies before a change | the file, which would hold a text that somebody wrote into it by hand | the folder `secrets` is not copied, so a replaced key is gone. A value in any form but a reference (`env` with a name, `command`), allowed or not, is `[secret removed]` in the copy, written so from the start, mode 600. Going back keeps the value that is there now, and a key that no copy holds |
| walter-worker's own record of each tool call, `~/.ww/analytics/sessions/<id>/tools.jsonl` | the first 10,000 characters of every result, uncleaned, in a file that others can read (mode 664, tried) | the same hook cleans the result first and then records it, so the uncleaned text is never written; the arguments are cleaned too; mode 600. Built for the key of `llm.auth` (IMPL-AH); the result the model sees is not cleaned |
| Logs of the dashboard and the services | no value found in the code that writes them | a test runs through all of it with an invented word |
| The analytics database, the memory, handoffs, search results | they are filled from the tools' session files. In a run without the hook these held the word, in all three tools. `redact.py` knows the forms of common keys and not this value | the import takes out the known values as well as the forms; `redact.py` gets them from one function |
| What is in the database already | UNKNOWN for the owner's database, which was not opened | nothing at first ([DSGN-AC](core-cli-design-settings-page.md#dsgn-ac)). A key that was in use before this is to be replaced by a new one |
| The environment of agents that `ww` starts (`ww run`, `ww task run`, the memory comparison) | they get every variable, among them the keys of the stand-in and the password, and they have tools | the variables that a secret names, and `DEEPSEEK_API_KEY`, `GEMINI_API_KEY` and `WW_DASHBOARD_PASSWORD`, are left out |
| The text that an agent of `ww` gets | a file that it names as `@path` is put into the request (tried) | the rule of [DSGN-AA](#dsgn-aa) on the command line |
| The seats of `ww ask` | a short list of variables, no tools, no files ([walter-worker-swarm DSGN-U to DSGN-W](../../walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md)) | the same |
| walter-worker's own questions to a model (`memory/llm.py`) | no tools, but `claude -p` read any file that the text of a session names as `@path` (tried at `931e1dc2`) | `CLAUDE_CODE_DISABLE_ATTACHMENTS=1`, repaired on `master` by itself |
| The service files | no secret is written there | the same; so a variable of the shell is not seen by the service, and a path works for both |

`ww analytics dashboard --host` looked only at the variable when it asked whether there is a password. Since IMPL-U it asks the settings, as the server does.

**Not covered:** keys that the user wrote into `mcp` in `coworker.yaml` for other programs. `ww sync` copies them as text into the files of the tools, which is where those programs read them. A key that was shown to a model once is to be replaced by a new one; no cleaning takes it back.

## 子问题归属

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether a value may stand in `ww-config.json` | 人决定 | QUES-AK, [DSGN-Z](#dsgn-z) |
| Whether protection against accidents is enough | 人决定 | QUES-AL |
| What holds in each tool | AI 查 | [DSGN-AA](#dsgn-aa), tried |
| Whether the sandboxes keep the file closed | AI 查 | UNKNOWN; to try on a machine where they start |
| How the Keychain of macOS behaves | AI 查 | UNKNOWN; to try on a Mac |
| Programs that `ww` starts (not asked by the owner in these words) | AI 查 | [DSGN-AB](#dsgn-ab), read in the code |

## Open Questions

The feature has one table, in the [entry file](core-cli-design.md#open-questions).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | First draft: DSGN-Z to DSGN-AB (cicidi/walter-worker#302) |
| 0.2.0 | 2026-12-28 | After a review with 22 points: five forms and one line that allows them, a new form only one release later, `maxmem` (DSGN-Z); the rule on the folder tried, and before the cleaning (DSGN-AA); `tools.jsonl` and `@path` (DSGN-AB) |
| 0.3.0 | 2027-01-01 | DSGN-Z: the key of the stand-in may be text (ARD-AC), only from a file of mode 600 outside git; copies remove it; IMPL-AH built text and path |
| 0.4.0 | 2027-01-01 | After a review of IMPL-AH: limits of a key and its file, no variable for an unused form, copies of any shape, the record of tool calls |
| 0.4.1 | 2027-01-02 | The git check is by path only; the rule of DSGN-K as it is now |
