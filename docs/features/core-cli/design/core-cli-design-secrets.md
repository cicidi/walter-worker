---
feature: core-cli
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Core CLI — Design: secrets in the settings

This is a part of the [core CLI design](core-cli-design.md). It meets PRD-AU and PRD-AV of the [PRD part on one settings file and its page](../prd/core-cli-prd-settings-page.md). The file and the page themselves are in [another part](core-cli-design-settings-page.md). Nothing of it is built. Today's rule is in [DSGN-K](core-cli-design-settings.md): a secret is the name of a variable or a command, and text is refused.

A *secret* here is one of the two settings that hold one: `llm.auth`, the key of the stand-in model in the cloud, and `dashboard.password`. A *session* is a conversation in Claude Code, Codex or OpenCode whose model can run commands.

**Tried** means tried on 2026-12-28 on Linux with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5, in home folders made for it, with an invented word as the secret and a stand-in for the model. The record is `../raw/research/2026-12-28-settings-secrets-trial.md`.

## Design

### DSGN-Z

**How a secret is kept.** This implements PRD-AU.

**What can be promised.** The owner asked to "make sure the LLM cannot read the values". For the dashboard's password this is possible: it is only compared, so the file keeps a hash, from which the password cannot be calculated back. For a key that walter-worker has to send, nothing that was tried achieves it: what the program can read, a session can read, because both run as the same user. A path or a key store does not change that. A file of its own still helps: a rule can name it, and the settings file can be opened, copied and shown without harm.

| Secret | In `ww-config.json` | Where the value is |
|---|---|---|
| `dashboard.password` | `{"hash": "scrypt:<n>:<salt>:<hash>"}` | nowhere |
| `llm.auth` | `{"path": "secrets/llm.auth"}` | a file that only the user can read (mode 600) in `~/.ww/secrets/` (mode 700) |
| either | `{"path": "<any path>"}` | a file that the user keeps, for example one that another program writes |
| either | `{"env": "NAME"}`, `{"command": "..."}` | as today; the command can ask a key store |

A relative path counts from the folder of `ww-config.json`. The file holds the value alone; a line end after it is left out. A file that others can read is refused, with the command that corrects it. A text in place of the object stays refused, as today, until the owner has answered [QUES-AK](core-cli-design.md#open-questions).

**The password.** The hash is made with `scrypt` of Python's `hashlib`, with a new salt each time. Someone who reads the hash can still guess, and every guess costs time: 59 ms on the trial machine at n = 32768. So a password needs at least 12 characters. The browser sends the password with every request, so the server keeps the last one that was right, as a keyed hash in its memory, and compares with that; a wrong one costs the full time, and the wait after ten wrong ones stays. A password that is set and leads to no value, because its file is gone or its command fails, closes the dashboard with a message (503). Today the server then goes on as if no password were set: it answers every request that names `localhost` as its host, and a program in the network can write that name into a request itself.

**Entering one.** `ww config secret KEY` asks for the value without showing it, or reads it from standard input. There is no form with the value on the command line, because it would stand in the shell's history and in the list of processes. The terminal page asks in the same way. The web page takes the value of `llm.auth` only, on the machine itself; a path, a command and the password are entered in the terminal ([DSGN-X](core-cli-design-settings-page.md#dsgn-x)). A path is among them because a browser could otherwise make the server read any file and send its content as a key. A key shorter than 8 characters is refused: it could not be taken out of texts without damaging them.

**Never shown again.** The page, `ww config show`, `ww config get` and `ww check` say only how the secret is kept and whether it leads to a value: "a file, there since 2026-12-28". To see the value, the user opens the file.

### DSGN-AA

**What keeps a session away from a value.** This implements PRD-AV.

Eighteen ways to read the file were tried in each tool: its tool for reading, its tool for searching, and 16 commands, from `cat` to a script and an archive. Codex has only commands. The table says how many commands gave the word to the model.

| Way | Claude Code | Codex | OpenCode |
|---|---|---|---|
| nothing (file mode 600) | 16 of 16 | 16 of 16 | 16 of 16 |
| a rule of the tool that forbids the file | 8 of 16; reading and searching refused | a rule names one spelling of one command: `cat` refused, `head` not | 8 of 16; reading refused, searching not |
| a hook that refuses calls that name the file | 6 of 16; searching the folder also got through | not tried | not tried |
| a hook that takes the value out of the result | 0 of 16 | 0 of 2 | 0 of 16 |

What gets past the last and best one, in Claude Code: the value in another form (base64, or written backwards), and the output of a command that ends with an error, which a hook cannot replace there. In Codex and OpenCode the output of a failed command was cleaned too. OpenCode still wrote the uncleaned output into its own database, where a later command could find it.

| Other way | What it stops | What it does not | Tried |
|---|---|---|---|
| The sandbox of Claude Code or Codex, with the file closed to it | By their documentation, commands in it cannot read the file ([Claude Code](https://code.claude.com/docs/en/sandboxing), [Codex](https://learn.chatgpt.com/docs/permissions)) | In Claude Code, hooks and MCP servers run outside it | No. Neither starts on the owner's Linux machine, because the system forbids programs without administrator rights the separation that the sandbox needs. Changing that needs an administrator. |
| The system's key store | Somebody who copies the disk; the value is in no file as text | A session: while the store was open, a second program got the value without a question. GNOME says itself that it does not protect against programs of the same user ([its page](https://wiki.gnome.org/Projects/GnomeKeyring/SecurityPhilosophy)) | Yes on Linux. macOS: UNKNOWN; to find out: whether the Keychain asks when `security` is called from a session. |
| A variable | nothing here | Every program of the user reads it, also from outside (`/proc/<number>/environ`) | Yes |
| A file of another account, and a small service of that account that makes the calls | A session, as long as it cannot become administrator (inference from the system's file rights) | A session can still use the service, but not take the key away | No. It needs an administrator. |

**What is to be built.** Two things. The page says beside the key of the stand-in: "A session on this machine can read this if it tries. walter-worker keeps it from happening by accident."

1. *The value is taken out of results.* The hooks that walter-worker already runs after each tool call replace every value it knows by `[secret removed]`: in Claude Code through `updatedToolOutput`, in Codex through the reason of a blocked result, in OpenCode in `tool.execute.after`. The hook knows the values from the files that the settings name and from the variables that it sees itself. It does not run a `command`: that would ask the key store at every tool call. Codex runs a hook only after the user has approved it there. The setting is `secrets.clean_output`, on by default.
2. *A rule that forbids `~/.ww/secrets`* in Claude Code and OpenCode, which stops the plain attempt before it happens. `ww setup` offers it and shows the lines, takes a copy of the tool's file, and `ww setup --remove` takes out exactly these lines. Whether it may offer that is [QUES-AL](core-cli-design.md#open-questions). Codex gets none, since a rule there names one spelling only.

Both are for the file of the secret and not for `ww-config.json`, which sessions must be able to read: the hooks read it, and a model that helps the user with walter-worker reads it too.

The owner decides whether this is enough. If it is not, two ways are left, the sandbox and the other account. Both need an administrator, and neither was tried. The recommendation is to build the two things above, and that the owner tries the sandbox once by hand: by its documentation it closes the file to commands, for one change to the system.

### DSGN-AB

**Where a value could get out by another way.** This implements PRD-AU.

| Place | Today | Then |
|---|---|---|
| The page, `ww config show`, `get` | the reference, never the value (tried) | the same |
| An error | a text in the file is refused without repeating it (tried); a `command` that fails counts as no secret, without a word (`settings.secret`) | the message names the setting and the exit code, never what the command wrote |
| Copies before a change | the file, which would hold a text that somebody wrote into it by hand | the folder `secrets` is not copied, so a replaced key is gone. A text written by hand is named at once, and not copied: the copy gets `[secret removed]` in its place |
| Logs of the dashboard and the services | no value found in the code that writes them | a test runs through all of it with an invented word |
| The analytics database, the memory, handoffs, search results | they are filled from the tools' session files. In a run without the hook these held the word, in all three tools. `redact.py` knows the forms of common keys and not this value | the import takes out the known values as well as the forms; `redact.py` gets them from one function |
| What is in the database already | UNKNOWN for the owner's database, which was not opened | `ww check` counts records that hold a value it knows, without showing it, and `ww analytics clean-secrets` takes it out, after a copy |
| The environment of agents that `ww` starts (`ww run`, `ww task run`, the memory comparison) | they get every variable, among them the keys of the stand-in and the password, and they have tools | the variables that a secret names, and `DEEPSEEK_API_KEY`, `GEMINI_API_KEY` and `WW_DASHBOARD_PASSWORD`, are left out |
| The seats of `ww ask`, walter-worker's own questions to a model | a short list of variables, no tools ([walter-worker-swarm DSGN-U to DSGN-W](../../walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md)) | the same |
| The service files | no secret is written there | the same; so a variable of the shell is not seen by the service, and a path works for both |

`ww analytics dashboard --host` looks only at the variable when it asks whether there is a password, and refuses to start when the password stands in the settings file (tried). It then asks the settings, which the server itself does already.

**Not covered:** keys that the user wrote into `mcp` in `coworker.yaml` for other programs. `ww sync` copies them as text into the files of the tools, which is where those programs read them. A key that was shown to a model once is to be replaced by a new one; no cleaning takes it back.

## 子问题归属

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether a value may stand in `ww-config.json` | 人决定 | QUES-AK |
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
