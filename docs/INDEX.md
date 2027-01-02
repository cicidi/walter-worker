# Docs Index

The specifications of walter-worker, in the order of a book: from installing to using, from the pages the user sees to what works behind them. There are two levels ([DSGN-K](features/walter-worker/design/walter-worker-design.md#dsgn-k)). Which feature a change belongs to is in [DSGN-D](features/walter-worker/design/walter-worker-design.md#dsgn-d). Older documents were deleted on 2026-12-26 and are in git at `07fe388`.

## 0. Overview: walter-worker

Covers the overview, the feature list, the shared rules, the glossary, developer tooling.

- [walter-worker — PRD](features/walter-worker/prd/walter-worker-prd.md)
- [walter-worker — PRD: developer tooling](features/walter-worker/prd/walter-worker-prd-dev-tooling.md)
- [walter-worker — PRD: feature list](features/walter-worker/prd/walter-worker-prd-feature-list.md)
- [walter-worker — PRD: agents beside Claude Code](features/walter-worker/prd/walter-worker-prd-other-agents.md)
- [walter-worker — PRD: the project's two files](features/walter-worker/prd/walter-worker-prd-project-files.md)
- [walter-worker — Design](features/walter-worker/design/walter-worker-design.md)
- [walter-worker — Design: developer tooling](features/walter-worker/design/walter-worker-design-dev-tooling.md)
- [walter-worker — Design: agents beside Claude Code](features/walter-worker/design/walter-worker-design-other-agents.md)
- [walter-worker — Design: the project's two files](features/walter-worker/design/walter-worker-design-project-files.md)
- [walter-worker — Design: every place that names the project files](features/walter-worker/design/walter-worker-design-project-files-places.md)
- [walter-worker Implementation Plan](features/walter-worker/impl-plan/walter-worker-impl-plan.md)
- [walter-worker — Implementation Plan, part 02 (developer tooling)](features/walter-worker/impl-plan/walter-worker-impl-plan-02-dev-tooling.md)
- [walter-worker — Implementation Plan, part 03 (the project's two files)](features/walter-worker/impl-plan/walter-worker-impl-plan-03-project-files.md)
- [walter-worker — Test Plan](features/walter-worker/test-plan/walter-worker-test-plan.md)
- [walter-worker — Test Plan: developer tooling](features/walter-worker/test-plan/walter-worker-test-plan-dev-tooling.md)
- [walter-worker — Test Plan: the project's two files](features/walter-worker/test-plan/walter-worker-test-plan-project-files.md)
- [walter-worker — Decision History](features/walter-worker/decision-history/walter-worker-decision-history.md)
- [walter-worker — Decision History, part 02 (the project's two files)](features/walter-worker/decision-history/walter-worker-decision-history-02-project-files.md)

## 1. Install: install-and-uninstall

Covers install, update, uninstall, setup of tmux and the status bar, services, health check.

- [Install and Uninstall — PRD](features/install-and-uninstall/prd/install-and-uninstall-prd.md)
- [Install and Uninstall — PRD: the health check](features/install-and-uninstall/prd/install-and-uninstall-prd-health-check.md)
- [Install and Uninstall — PRD: the data of an older install](features/install-and-uninstall/prd/install-and-uninstall-prd-old-data.md)
- [Install and Uninstall — PRD: settings and switches](features/install-and-uninstall/prd/install-and-uninstall-prd-settings.md)
- [Install and Uninstall — PRD: setup of the terminal](features/install-and-uninstall/prd/install-and-uninstall-prd-setup.md)
- [Install and Uninstall — Design](features/install-and-uninstall/design/install-and-uninstall-design.md)
- [Install and Uninstall — Design: the health check](features/install-and-uninstall/design/install-and-uninstall-design-health-check.md)
- [Install and Uninstall — Design: the data of an older install](features/install-and-uninstall/design/install-and-uninstall-design-old-data.md)
- [Install and Uninstall — Design: setup of the terminal](features/install-and-uninstall/design/install-and-uninstall-design-setup.md)
- [Install and Uninstall — Implementation Plan](features/install-and-uninstall/impl-plan/install-and-uninstall-impl-plan.md)
- [Install and Uninstall — Implementation Plan, part 02 (settings and switches)](features/install-and-uninstall/impl-plan/install-and-uninstall-impl-plan-02-settings.md)
- [Install and Uninstall — Implementation Plan, part 03 (the health check)](features/install-and-uninstall/impl-plan/install-and-uninstall-impl-plan-03-health-check.md)
- [Install and Uninstall — Implementation Plan, part 04 (setup of the terminal)](features/install-and-uninstall/impl-plan/install-and-uninstall-impl-plan-04-setup.md)
- [Install and Uninstall — Implementation Plan, part 05 (the data of an older install)](features/install-and-uninstall/impl-plan/install-and-uninstall-impl-plan-05-old-data.md)
- [Install and Uninstall — Test Plan](features/install-and-uninstall/test-plan/install-and-uninstall-test-plan.md)
- [Install and Uninstall — Test Plan: the health check](features/install-and-uninstall/test-plan/install-and-uninstall-test-plan-health-check.md)
- [Install and Uninstall — Test Plan: the data of an older install](features/install-and-uninstall/test-plan/install-and-uninstall-test-plan-old-data.md)
- [Install and Uninstall — Test Plan: settings and switches](features/install-and-uninstall/test-plan/install-and-uninstall-test-plan-settings.md)
- [Install and Uninstall — Test Plan: setup of the terminal](features/install-and-uninstall/test-plan/install-and-uninstall-test-plan-setup.md)
- [Install and Uninstall — Decision History](features/install-and-uninstall/decision-history/install-and-uninstall-decision-history.md)

## 2. The terminal: tmux

Covers session names, colors, save and restore, resuming Claude sessions.

- [tmux — PRD](features/tmux/prd/tmux-prd.md)
- [tmux — Design](features/tmux/design/tmux-design.md)
- [tmux — Implementation Plan](features/tmux/impl-plan/tmux-impl-plan.md)
- [tmux — Test Plan](features/tmux/test-plan/tmux-test-plan.md)
- [tmux — Decision History](features/tmux/decision-history/tmux-decision-history.md)

## 3. Configure: core-cli

Covers configuration commands, settings file, project catalog, skill import.

- [Core CLI — PRD](features/core-cli/prd/core-cli-prd.md)
- [Core CLI — PRD: the settings file](features/core-cli/prd/core-cli-prd-settings.md)
- [Core CLI — PRD: one settings file and its page](features/core-cli/prd/core-cli-prd-settings-page.md)
- [Core CLI — PRD: the shipped skills](features/core-cli/prd/core-cli-prd-skills.md)
- [Core CLI — Design](features/core-cli/design/core-cli-design.md)
- [Core CLI — Design: the settings file](features/core-cli/design/core-cli-design-settings.md)
- [Core CLI — Design: one settings file and its page](features/core-cli/design/core-cli-design-settings-page.md)
- [Core CLI — Design: secrets in the settings](features/core-cli/design/core-cli-design-secrets.md)
- [Core CLI — Design: the shipped skills](features/core-cli/design/core-cli-design-skills.md)
- [Core CLI — Implementation Plan](features/core-cli/impl-plan/core-cli-impl-plan.md)
- [Core CLI — Implementation Plan, part 02 (the settings file)](features/core-cli/impl-plan/core-cli-impl-plan-02-settings.md)
- [Core CLI — Implementation Plan, part 03 (the shipped skills)](features/core-cli/impl-plan/core-cli-impl-plan-03-skills.md)
- [Core CLI — Implementation Plan, part 04 (one settings file and its page)](features/core-cli/impl-plan/core-cli-impl-plan-04-settings-page.md)
- [Core CLI — Test Plan](features/core-cli/test-plan/core-cli-test-plan.md)
- [Core CLI — Test Plan: the settings file](features/core-cli/test-plan/core-cli-test-plan-settings.md)
- [Core CLI — Test Plan: the settings page](features/core-cli/test-plan/core-cli-test-plan-settings-page.md)
- [Core CLI — Test Plan: the shipped skills](features/core-cli/test-plan/core-cli-test-plan-skills.md)
- [Core CLI — Decision History](features/core-cli/decision-history/core-cli-decision-history.md)
- [Core CLI — Decision History, part 02 (one settings file and its page)](features/core-cli/decision-history/core-cli-decision-history-02-settings-page.md)

## 4. Daily work: feature-system

Covers features, edit gate, handoff, what a session is told, standing rules, PR mode.

- [Feature System — PRD](features/feature-system/prd/feature-system-prd.md)
- [Feature System — PRD: the standing rules](features/feature-system/prd/feature-system-prd-standing-rules.md)
- [Feature System — PRD: the PR mode](features/feature-system/prd/feature-system-prd-pr-mode.md)
- [Feature System — Design](features/feature-system/design/feature-system-design.md)
- [Feature System — Design: the standing rules](features/feature-system/design/feature-system-design-standing-rules.md)
- [Feature System — Design: the PR mode](features/feature-system/design/feature-system-design-pr-mode.md)
- [Feature System — Implementation Plan](features/feature-system/impl-plan/feature-system-impl-plan.md)
- [Feature System — Implementation Plan, part 02 (the standing rules)](features/feature-system/impl-plan/feature-system-impl-plan-02-standing-rules.md)
- [Feature System — Implementation Plan, part 03 (the PR mode)](features/feature-system/impl-plan/feature-system-impl-plan-03-pr-mode.md)
- [Feature System — Test Plan](features/feature-system/test-plan/feature-system-test-plan.md)
- [Feature System — Test Plan: the standing rules](features/feature-system/test-plan/feature-system-test-plan-standing-rules.md)
- [Feature System — Test Plan: the PR mode](features/feature-system/test-plan/feature-system-test-plan-pr-mode.md)
- [Feature System — Decision History](features/feature-system/decision-history/feature-system-decision-history.md)
- [Feature System — Decision History, part 02 (the PR mode)](features/feature-system/decision-history/feature-system-decision-history-02-pr-mode.md)

## 5. What the user sees: ui

Covers the three places where walter-worker shows something.

- [UI — PRD](features/ui/prd/ui-prd.md)
- [UI — Design](features/ui/design/ui-design.md)
- [UI — Implementation Plan](features/ui/impl-plan/ui-impl-plan.md)
- [UI — Test Plan](features/ui/test-plan/ui-test-plan.md)
- [UI — Decision History](features/ui/decision-history/ui-decision-history.md)

### 5.1 claude-status-bar

Covers the line under the prompt of Claude Code.

- [Claude Status Bar — PRD](features/ui/features/claude-status-bar/prd/claude-status-bar-prd.md)
- [Claude Status Bar — Design](features/ui/features/claude-status-bar/design/claude-status-bar-design.md)
- [Claude Status Bar — Design: the state of the branch](features/ui/features/claude-status-bar/design/claude-status-bar-design-branch-state.md)
- [Claude Status Bar — Implementation Plan](features/ui/features/claude-status-bar/impl-plan/claude-status-bar-impl-plan.md)
- [Install and Uninstall — Compatibility](features/install-and-uninstall/test-plan/install-and-uninstall-test-plan-compatibility.md)
- [Claude Status Bar — Test Plan](features/ui/features/claude-status-bar/test-plan/claude-status-bar-test-plan.md)
- [Claude Status Bar — Decision History](features/ui/features/claude-status-bar/decision-history/claude-status-bar-decision-history.md)

### 5.2 web-dashboard

Covers the site and its pages: live sessions, session history, usage and graphs.

- [Web Dashboard — PRD](features/ui/features/web-dashboard/prd/web-dashboard-prd.md)
- [Web Dashboard — PRD: answer a waiting session from the page](features/ui/features/web-dashboard/prd/web-dashboard-prd-live-answers.md)
- [Web Dashboard — PRD: sessions of OpenCode on the Live page](features/ui/features/web-dashboard/prd/web-dashboard-prd-live-opencode.md)
- [Web Dashboard — PRD: live sessions](features/ui/features/web-dashboard/prd/web-dashboard-prd-live-sessions.md)
- [Web Dashboard — PRD: session history](features/ui/features/web-dashboard/prd/web-dashboard-prd-session-history.md)
- [Web Dashboard — PRD: search the text of recorded sessions](features/ui/features/web-dashboard/prd/web-dashboard-prd-session-search.md)
- [Web Dashboard — PRD: usage and graphs](features/ui/features/web-dashboard/prd/web-dashboard-prd-usage-graphs.md)
- [Web Dashboard — Design](features/ui/features/web-dashboard/design/web-dashboard-design.md)
- [Web Dashboard — Design: answer a waiting session from the page](features/ui/features/web-dashboard/design/web-dashboard-design-live-answers.md)
- [Web Dashboard — Design: sessions of OpenCode on the Live page](features/ui/features/web-dashboard/design/web-dashboard-design-live-opencode.md)
- [Web Dashboard — Design: the live board and spec progress](features/ui/features/web-dashboard/design/web-dashboard-design-live-board.md)
- [Web Dashboard — Design: live cards](features/ui/features/web-dashboard/design/web-dashboard-design-live-cards.md)
- [Web Dashboard — Design: live sessions](features/ui/features/web-dashboard/design/web-dashboard-design-live-sessions.md)
- [Web Dashboard — Design: session history](features/ui/features/web-dashboard/design/web-dashboard-design-session-history.md)
- [Web Dashboard — Design: an opened session](features/ui/features/web-dashboard/design/web-dashboard-design-session-page.md)
- [Web Dashboard — Design: search the text of recorded sessions](features/ui/features/web-dashboard/design/web-dashboard-design-session-search.md)
- [Web Dashboard — Design: usage and graphs](features/ui/features/web-dashboard/design/web-dashboard-design-usage-graphs.md)
- [Web Dashboard — Design: tools, memory, evolution and knowledge](features/ui/features/web-dashboard/design/web-dashboard-design-usage-pages.md)
- [Web Dashboard — Design: usage by period, and two graphs](features/ui/features/web-dashboard/design/web-dashboard-design-usage-periods.md)
- [Web Dashboard — Implementation Plan](features/ui/features/web-dashboard/impl-plan/web-dashboard-impl-plan.md)
- [Web Dashboard — Implementation Plan, part 02 (live sessions)](features/ui/features/web-dashboard/impl-plan/web-dashboard-impl-plan-02-live-sessions.md)
- [Web Dashboard — Implementation Plan, part 03 (live cards)](features/ui/features/web-dashboard/impl-plan/web-dashboard-impl-plan-03-live-cards.md)
- [Web Dashboard — Implementation Plan, part 04 (answer a waiting session from the page)](features/ui/features/web-dashboard/impl-plan/web-dashboard-impl-plan-04-live-answers.md)
- [Web Dashboard — Implementation Plan, part 05 (session history)](features/ui/features/web-dashboard/impl-plan/web-dashboard-impl-plan-05-session-history.md)
- [Web Dashboard — Implementation Plan, part 06 (search the text of recorded sessions)](features/ui/features/web-dashboard/impl-plan/web-dashboard-impl-plan-06-session-search.md)
- [Web Dashboard — Implementation Plan, part 07 (usage and graphs)](features/ui/features/web-dashboard/impl-plan/web-dashboard-impl-plan-07-usage-graphs.md)
- [Web Dashboard — Implementation Plan, part 08 (sessions of OpenCode on the Live page)](features/ui/features/web-dashboard/impl-plan/web-dashboard-impl-plan-08-live-opencode.md)
- [Web Dashboard — Test Plan](features/ui/features/web-dashboard/test-plan/web-dashboard-test-plan.md)
- [Web Dashboard — Test Plan: answer a waiting session from the page](features/ui/features/web-dashboard/test-plan/web-dashboard-test-plan-live-answers.md)
- [Web Dashboard — Test Plan: live cards](features/ui/features/web-dashboard/test-plan/web-dashboard-test-plan-live-cards.md)
- [Web Dashboard — Test Plan: sessions of OpenCode on the Live page](features/ui/features/web-dashboard/test-plan/web-dashboard-test-plan-live-opencode.md)
- [Web Dashboard — Test Plan: live sessions](features/ui/features/web-dashboard/test-plan/web-dashboard-test-plan-live-sessions.md)
- [Web Dashboard — Test Plan: session history](features/ui/features/web-dashboard/test-plan/web-dashboard-test-plan-session-history.md)
- [Web Dashboard — Test Plan: search the text of recorded sessions](features/ui/features/web-dashboard/test-plan/web-dashboard-test-plan-session-search.md)
- [Web Dashboard — Test Plan: usage and graphs](features/ui/features/web-dashboard/test-plan/web-dashboard-test-plan-usage-graphs.md)
- [Web Dashboard — Decision History](features/ui/features/web-dashboard/decision-history/web-dashboard-decision-history.md)
- [Web Dashboard — Decision History, part 02 (live sessions)](features/ui/features/web-dashboard/decision-history/web-dashboard-decision-history-02-live-sessions.md)
- [Web Dashboard — Decision History, part 03 (live cards)](features/ui/features/web-dashboard/decision-history/web-dashboard-decision-history-03-live-cards.md)
- [Web Dashboard — Decision History, part 04 (answer a waiting session from the page)](features/ui/features/web-dashboard/decision-history/web-dashboard-decision-history-04-live-answers.md)
- [Web Dashboard — Decision History, part 05 (session history)](features/ui/features/web-dashboard/decision-history/web-dashboard-decision-history-05-session-history.md)
- [Web Dashboard — Decision History, part 06 (search the text of recorded sessions)](features/ui/features/web-dashboard/decision-history/web-dashboard-decision-history-06-session-search.md)
- [Web Dashboard — Decision History, part 07 (usage and graphs)](features/ui/features/web-dashboard/decision-history/web-dashboard-decision-history-07-usage-graphs.md)

### 5.3 terminal-dashboard

Covers `ww dashboard`.

- [Terminal Dashboard — PRD](features/ui/features/terminal-dashboard/prd/terminal-dashboard-prd.md)
- [Terminal Dashboard — Design](features/ui/features/terminal-dashboard/design/terminal-dashboard-design.md)
- [Terminal Dashboard — Implementation Plan](features/ui/features/terminal-dashboard/impl-plan/terminal-dashboard-impl-plan.md)
- [Terminal Dashboard — Test Plan](features/ui/features/terminal-dashboard/test-plan/terminal-dashboard-test-plan.md)
- [Terminal Dashboard — Decision History](features/ui/features/terminal-dashboard/decision-history/terminal-dashboard-decision-history.md)

## 6. Recording: analytics-listener

Covers recording and importing sessions.

- [Analytics Listener — PRD](features/analytics-listener/prd/analytics-listener-prd.md)
- [Analytics Listener — Design](features/analytics-listener/design/analytics-listener-design.md)
- [Analytics Listener — Implementation Plan](features/analytics-listener/impl-plan/analytics-listener-impl-plan.md)
- [Analytics Listener — Test Plan](features/analytics-listener/test-plan/analytics-listener-test-plan.md)
- [Analytics Listener — Decision History](features/analytics-listener/decision-history/analytics-listener-decision-history.md)

## 7. Memory: memory-platform

Covers lessons, knowledge graph, model calls.

- [Memory Platform — PRD](features/memory-platform/prd/memory-platform-prd.md)
- [Memory Platform — PRD: the knowledge commands](features/memory-platform/prd/memory-platform-prd-session-knowledge.md)
- [Memory Platform — Design](features/memory-platform/design/memory-platform-design.md)
- [Memory Platform — Design: the knowledge commands](features/memory-platform/design/memory-platform-design-session-knowledge.md)
- [Memory Platform — Implementation Plan](features/memory-platform/impl-plan/memory-platform-impl-plan.md)
- [Memory Platform — Implementation Plan, part 02 (the knowledge commands)](features/memory-platform/impl-plan/memory-platform-impl-plan-02-session-knowledge.md)
- [Memory Platform — Test Plan](features/memory-platform/test-plan/memory-platform-test-plan.md)
- [Memory Platform — Test Plan: the knowledge commands](features/memory-platform/test-plan/memory-platform-test-plan-session-knowledge.md)
- [Memory Platform — Decision History](features/memory-platform/decision-history/memory-platform-decision-history.md)

## 8. Several sessions: walter-worker-swarm

Covers the lead of a feature, teams of sessions.

- [walter-worker Swarm — PRD](features/walter-worker-swarm/prd/walter-worker-swarm-prd.md)
- [walter-worker Swarm — PRD: asking other models](features/walter-worker-swarm/prd/walter-worker-swarm-prd-asking-models.md)
- [walter-worker Swarm — PRD: the record of asked models](features/walter-worker-swarm/prd/walter-worker-swarm-prd-call-record.md)
- [walter-worker Swarm — PRD: a team of models works on one question](features/walter-worker-swarm/prd/walter-worker-swarm-prd-model-team.md)
- [walter-worker Swarm — Design](features/walter-worker-swarm/design/walter-worker-swarm-design.md)
- [walter-worker Swarm — Design: asking other models](features/walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md)
- [walter-worker Swarm — Design: the record of asked models](features/walter-worker-swarm/design/walter-worker-swarm-design-call-record.md)
- [walter-worker Swarm — Design: a team of models works on one question](features/walter-worker-swarm/design/walter-worker-swarm-design-model-team.md)
- [walter-worker Swarm — Implementation Plan](features/walter-worker-swarm/impl-plan/walter-worker-swarm-impl-plan.md)
- [walter-worker Swarm — Implementation Plan, part 02 (asking other models)](features/walter-worker-swarm/impl-plan/walter-worker-swarm-impl-plan-02-asking-models.md)
- [walter-worker Swarm — Implementation Plan, part 03 (the record of asked models)](features/walter-worker-swarm/impl-plan/walter-worker-swarm-impl-plan-03-call-record.md)
- [walter-worker Swarm — Implementation Plan, part 04 (a team of models)](features/walter-worker-swarm/impl-plan/walter-worker-swarm-impl-plan-04-model-team.md)
- [walter-worker Swarm — Test Plan](features/walter-worker-swarm/test-plan/walter-worker-swarm-test-plan.md)
- [walter-worker Swarm — Test Plan: asking other models](features/walter-worker-swarm/test-plan/walter-worker-swarm-test-plan-asking-models.md)
- [walter-worker Swarm — Test Plan: the record of asked models](features/walter-worker-swarm/test-plan/walter-worker-swarm-test-plan-call-record.md)
- [walter-worker Swarm — Test Plan: a team of models](features/walter-worker-swarm/test-plan/walter-worker-swarm-test-plan-model-team.md)
- [walter-worker Swarm — Decision History](features/walter-worker-swarm/decision-history/walter-worker-swarm-decision-history.md)

## 9. Unattended runs: autoworker

Covers the review loop.

- [Auto-worker — PRD](features/autoworker/prd/autoworker-prd.md)
- [Auto-worker — Design](features/autoworker/design/autoworker-design.md)
- [Auto-worker — Implementation Plan](features/autoworker/impl-plan/autoworker-impl-plan.md)
- [Auto-worker — Test Plan](features/autoworker/test-plan/autoworker-test-plan.md)
- [Auto-worker — Decision History](features/autoworker/decision-history/autoworker-decision-history.md)

## Wrong history

Past mistakes and the rules learned from them. The code reads and writes this folder.

- [Wrong History — Index](features/self-evolving-agent/wrong-history/INDEX.md)
