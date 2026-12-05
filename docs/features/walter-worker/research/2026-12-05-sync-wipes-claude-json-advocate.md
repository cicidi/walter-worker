# Advocate report: `coworker sync` wipes `~/.claude.json`

2026-12-05. Reviews `2026-12-05-sync-wipes-claude-json.md`. Key names and counts only; lines at `c2dad71`.

## 1. Root cause — confirmed

- `adapters/claude.py:161` keeps only `mcpServers`; `:187-188` writes `{"mcpServers": merged}`.
- Each snapshot is followed by a fresh start: `firstStartTime` reads 2026-10-09, then 11-24, 11-25,
  11-28. `userID` differs between the 12:08 snapshot, the 13:16 snapshot and the live file.
- No other writer found. `grep claude.json` over `src/ setup/ skills/` hits only `adapters/claude.py`;
  the hooks in `~/.coworker/analytics/hooks` and `~/.claude/settings.json` do not name the file.
- No test can reach the real file. Every global `claude.sync()` call in `tests/python` patches
  `CLAUDE_GLOBAL_MCP`; `test_cli.py` replaces `claude.sync`; `tests/conftest.py:47` runs `install.sh`
  in a subprocess with its own `HOME`.
- The CLI imports from `~/project/walter-worker/src` (master, bug still at line 187).

## 2. An unreadable file is still replaced — amended (changes the fix)

- The research keeps "invalid JSON is replaced". That is the same wipe, plus the user's MCP servers.
- It is reachable. The installed Claude Code carries the messages "torn read" and "re-read hit a parse
  error; auto-repairing from cached config" (`grep -a` on the binary), and it rewrites the file about
  once a minute here (five backups 13:23:52 to 13:29:06). Claude Code repairs such a file itself.
- Change: when the file exists and is not a JSON object (bad JSON, or a list), do not write it, do not
  record managed entries, return a `[warn]` action. Rewrite `test_sync_mcp_json_decode_error` to
  expect the bytes unchanged.
- `mcpServers` present but `null`: `existing_mcp.get` raises today. Treat as empty, as `gemini.py:35`.

## 3. "Skip the write when unchanged" — amended

- Compare against a copy taken before the prune loop. After the fix `existing_mcp` is the document's
  own dict, and `existing_mcp.pop(name)` at `:183` changes it in place; comparing afterwards reports
  "unchanged" right after a prune. `TestMcpPrune` (around `test_claude_adapter.py:1089`) catches this.
- Skip only `_write_json_atomic`. `_save_managed_mcp` (`:189`) and the action list must still run, or
  a machine whose store is empty never learns which entries are ours.
- File absent: write when `ours` is not empty. File absent or key absent and `merged` empty: do not
  write. No existing test expects an empty `{"mcpServers": {}}` file.
- Baseline: 74 tests pass in `test_claude_adapter.py` and `test_adapter_sync_safety.py`. Only the
  decode-error test needs to change. Add a test that other keys survive a real server-list change.

## 4. After a wipe, running sessions may stop saving — new, not in the research

- The binary holds "re-read config is missing auth that cache has; refusing to write" and "A config
  save that is not skip-safe was dropped". Inference, not verified: "auth" means `oauthAccount` and
  `hasCompletedOnboarding`.
- Observed: 13 minutes after the 13:16 wipe, with about 15 Claude processes running, the live file has
  16 keys and still no `projects`, `numStartups`, `oauthAccount` or `hasCompletedOnboarding`.
- Change: record it as a risk. After step 4, check that `projects` grows again when a session ends.
  If it does not, start one new session (it refetches the account); do not restore `oauthAccount`.

## 5. Step 4 restore — yes, with an allow-list, not "every missing key"

Safe with sessions open: confirmed by observation. `mcpServers`, written by coworker at 13:16:32,
survived every later Claude Code write, and keys grew 3, 8, 9, 16. Sessions merge into the file on
disk; a key added from outside stays. Risk 5 in the research can be marked observed.

At 13:29 the live file had 16 of the snapshot's 70 keys, so 54 were missing. Leave these 24 out:

| Keys | Why |
|---|---|
| `oauthAccount` | Account identity, plan and rate-tier data. Claude Code refetches it (it came back after the 11-24 and 11-27 wipes). A stale copy can mis-state org or plan. |
| `machineID`, `remoteControlMachineId` | Device identity. `userID` was already regenerated; let the app own these too. |
| `trainingConsentSettledAt` | A consent record tied to the account. Worst case when absent: one more prompt. |
| `penguinModeOrgEnabled`, `modelAccessCache`, `orgModelDefaultCache`, `passesEligibilityCache`, `apiCreditLinkStatusCache`, `cachedUsageUtilization`, `additionalModelOptionsCache`, `additionalModelCostsCache`, `additionalModelOptionsAnsweredAt`, `autoCompactWindowsCache` | What the account may use, as the server said 90 minutes ago. Stale values can show wrong models or limits. |
| `mcpNeedsAuthNoticed`, `claudeAiMcpEverConnected`, `githubWebConnectionStatusCache` | Connector sign-in state. |
| `cachedChromeExtensionInstalled`, `cachedArtifactRoster`, `privacyCheckupCache`, `replBridgePlaceholders`, `githubRepoPaths`, `changelogLastFetched`, `closedIssuesLastChecked` | Caches, bridge state and fetch stamps the app rebuilds. |

The six feature-flag and experiment cache keys (140 KB of the 208 KB) were back in the live file 8
minutes after the wipe, which shows the app refills caches by itself. Rule of thumb for a key not
listed: skip `cached*`, `*Cache`, `*LastChecked`, `*LastFetched`.

Restore (30 keys): `projects`, `numStartups`, `firstStartTime`, `firstStartVersion`,
`hasCompletedOnboarding`, `lastOnboardingVersion`, `migrationVersion`, `opusProMigrationComplete`,
`hasResetAutoModeOptInForDefaultOffer`, both `officialMarketplaceAutoInstall*`, and the "seen" history
(`seenNotifications`, `announcementImpressions`, `lastReleaseNotesSeen`, `lastClawdEntranceVersion`,
`tipsHistoryByCommand`, `feedbackSurveyState`, `hasUsedRemoteControl`, `remoteDialogSeen`,
`remoteControlSurfacesSeen`, both `rcLongTurnNudgeSeen*`, both `remoteControlReadyPush*`, both
`lowerAutoWindow*`, `hasOpenedAgentsView`, `agentLastUsed`, `hasSeenAutoModeEntryWarning`,
`lastPlanModeUse`). The migration and reset markers matter: without them the app can run a one-time
reset of the user's settings again. Use this list as an allow-list in the restore script.

## 6. Step 4 as written does not repair what the user saw — amended

- `skillUsage` and `pluginUsage` exist in the live file (2 entries each), so "add only missing keys"
  skips them. The snapshot has 7 and 20. Add entries absent now, the same rule as for `projects`.
- The 12:08 snapshot holds one week, not months: `firstStartTime` 2026-11-28, `numStartups` 21. The
  months were lost in earlier wipes. All snapshots together name 32 skills; `20261123-225732` alone
  has 24. Say this in the report to the user. Optional: add skill names from the older snapshots too.
- "MCP approvals" are not in the evidence: in the snapshot no project has `enabledMcpjsonServers`,
  `allowedTools` or project `mcpServers` entries. What comes back is `hasTrustDialogAccepted` for 7 of
  9 projects. That re-grants folder trust without the dialog, so name it when asking for the go-ahead.
- Merge `projects` one level deeper. A session that ends writes a thin entry for its folder; "add only
  absent projects" then skips exactly the folders in use. Add missing sub-keys inside present entries.

## 7. Step 4 mechanics — amended

- Do not use `coworker restore 20261205-120812-json-sync` (the snapshot hint prints it).
  `backup.py:126-133` copies the whole file back and overwrites every key written since.
- Write with a check: note the file's mtime and size, read, merge, and just before `os.replace`
  confirm both are unchanged; retry if not. Keep mode 0600.
- First copy the snapshot out of `~/.coworker/backups/`. There are exactly 20 `json-sync` folders and
  `KEEP_PER_LABEL` is 20, so each further changed write deletes the oldest one.
- Before restoring, confirm line 187 is gone from `~/project/walter-worker/src`, and ask other
  sessions not to run `coworker sync`, the installer or the upgrade skill until then.
- The Claude Code backup of 13:15:52 cited in the research has rotated away (five are kept). Cite
  `~/.coworker/backups/pre-sync-20261205-131624/` instead; it holds the same 29-key state.

## 8. Other adapters — the same bug is not there (refuted)

- `gemini.py:23-54` and `opencode.py:30-67` load the whole document and write it all back. Both raise
  on invalid JSON, so they do not replace an unreadable file.
- Outside this fix: `opencode.py:66` and `:76` write in place with no temp file and no snapshot.

## 9. File mode, `.mcp.json`, managed store — confirmed, no change needed

- Mode: `mkstemp` creates 0600 and `~/.claude.json` is 0600. A project `.mcp.json` that was 0644
  becomes 0600 on a real write; Git does not record that.
- `.mcp.json` takes the same code path, so the fix covers it. The skip also stops rewrites of a
  tracked file whose formatting differs from `json.dumps(indent=2)`.
- Managed store: the skip must not skip it (finding 3). Tests isolate it (`conftest.py:168`).
