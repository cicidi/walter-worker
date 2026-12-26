---
feature: walter-worker
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# walter-worker — Decision History

Decisions that span walter-worker's sub-features. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. Decisions about one area live in that area's own decision history.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-C | 2026-12-25 | Every area of walter-worker is a sub-feature of it: install-and-uninstall, memory-platform, autoworker and walter-worker-swarm move here from the top level. A requirement stands with the feature that owns its code, so the settings part of install-and-uninstall is divided. No new feature is made. Legacy documents stay in place and are marked as history. |
| **ARD-B** | 2026-11-24 | The specifications are backfilled from the code at `a0f4ce0`: each sub-feature states what the code does today, keeps its requirements, and records every gap as an Open Question for the owner. |
| **ARD-A** | 2026-11-24 | The parent keeps entry documents that link every sub-feature and every legacy document as a part; the legacy documents are not renamed or removed without the owner's decision. |

## Evidence Appendix

### ARD-C

The owner asked on 2026-12-25 whether new features were needed to give the recent pull requests a proper home, and approved this plan after seeing where each of pull requests 124 to 163 is specified. None was needed. Four areas stood at the top level although this feature's PRD already counted two of them as its own; the PRD still named setup-deploy, which install-and-uninstall had replaced on 2026-12-15; and it did not name walter-worker-swarm at all. Pull requests 144 and 154 had put the settings file, the model switch, the edit gate and the skill rules into the install specification.

The owner's approval covers the larger edits this takes (restructure). The moved text keeps its wording; only identifiers changed, and [install-and-uninstall](../features/install-and-uninstall/prd/install-and-uninstall-prd-settings.md#moved-requirements) lists each old id with its new one. Nothing was checked against the code again.

Rejected: new features for standing rules, the health check, skill commands, session knowledge and developer tooling, as pull request 141 proposes, because the owner wants no new feature; moving self-evolving-agent, because the code writes to its folder (`src/coworker/constants.py`); moving computer-config, which is outside this feature by the PRD.

### ARD-B

Seven areas had uncommitted 2026-11-04 drafts that claimed behavior the code does not have, and the independent reviews of the backfilled specifications reproduced data-loss bugs in the code. The spec standard's conflict rule is to report and ask, never to pick the spec side or the code side silently. Rejected: writing intended behavior as if it shipped, which is how the drafts went wrong. Evidence: each sub-feature's ARD on the same rule, and walter-worker PR #17, which fixes three of the reproduced bugs.

### ARD-A

The legacy documents predate the current standard. Renaming or folding them is a restructure, which needs the owner's authorization; linking them as parts satisfies the rule that an entry document links each part, without touching their content. Rejected: deleting them, which would lose history the sub-features have not yet absorbed. Evidence: parent design QUES-A.

### Legacy decision records

These per-day records predate this log and are parts of it. Their decisions remain in force unless a sub-feature's decision history says otherwise.

- [unknown-remove-budget-related-features-from-prd-budget-fl-decision.md](unknown-remove-budget-related-features-from-prd-budget-fl-decision.md)
- [2026-07-25-fixdashboard-restore-original-css-420442-line-decision.md](2026-07-25-fixdashboard-restore-original-css-420442-line-decision.md)
- [2026-07-25-featwrong-history-skill--auto-injection-into-c-decision.md](2026-07-25-featwrong-history-skill--auto-injection-into-c-decision.md)
- [2026-07-25-featdashboard-add-costtoken-modelide-effici-decision.md](2026-07-25-featdashboard-add-costtoken-modelide-effici-decision.md)
- [2026-07-24-docs-add-post-session-skill-creation-trigger-to-p-decision.md](2026-07-24-docs-add-post-session-skill-creation-trigger-to-p-decision.md)
- [2026-07-17-docs-add-doc-organize--indexmd-refs-to-claudem-decision.md](2026-07-17-docs-add-doc-organize--indexmd-refs-to-claudem-decision.md)
- [2026-07-13-feat-add-emoji-and-color-coded-fields-to-tmux-sta-decision.md](2026-07-13-feat-add-emoji-and-color-coded-fields-to-tmux-sta-decision.md)
- [2026-07-10-merge-pull-request-6-from-cicidiexperimentclaud-decision.md](2026-07-10-merge-pull-request-6-from-cicidiexperimentclaud-decision.md)
- [2026-07-08-fixanalytics-session-dedup--llm-semantic-knowl-decision.md](2026-07-08-fixanalytics-session-dedup--llm-semantic-knowl-decision.md)
- [2026-07-07-fix-add-catchexceptionsfalse-to-state-update-te-decision.md](2026-07-07-fix-add-catchexceptionsfalse-to-state-update-te-decision.md)
- [2026-07-02-fix-auto-timestamp-state-files-to-prevent-session-decision.md](2026-07-02-fix-auto-timestamp-state-files-to-prevent-session-decision.md)
- [2026-06-30-fix-deploy-ai-coworker-skills-to-opencode-skill-d-decision.md](2026-06-30-fix-deploy-ai-coworker-skills-to-opencode-skill-d-decision.md)
- [2026-06-24-chore-review-fixes--broken-refs-tests-docs-ch-decision.md](2026-06-24-chore-review-fixes--broken-refs-tests-docs-ch-decision.md)
- [2026-06-23-chore-remove-self-strain-decision.md](2026-06-23-chore-remove-self-strain-decision.md)
- [2026-06-16-feat-replace-8-stage-pipeline-with-5-stage-workfl-decision.md](2026-06-16-feat-replace-8-stage-pipeline-with-5-stage-workfl-decision.md)
- [2026-06-12-feat-add-opencode-context-injection-initiativema-decision.md](2026-06-12-feat-add-opencode-context-injection-initiativema-decision.md)
- [2026-06-11-docs-finalize-analytics-listener-design-with-db-s-decision.md](2026-06-11-docs-finalize-analytics-listener-design-with-db-s-decision.md)
- [2026-05-06-feat-add-skill-meta-import-skill--import-externa-decision.md](2026-05-06-feat-add-skill-meta-import-skill--import-externa-decision.md)
- [2026-05-01-refactor-add-skill-restructure-plan-for-coworker--decision.md](2026-05-01-refactor-add-skill-restructure-plan-for-coworker--decision.md)
- [2026-03-30-feat-initial-commit--unified-ai-coworker-dev-env-decision.md](2026-03-30-feat-initial-commit--unified-ai-coworker-dev-env-decision.md)
- [2025-04-10-integrate-loop-engineering-framework-by-running-lo-decision.md](2025-04-10-integrate-loop-engineering-framework-by-running-lo-decision.md)

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft by another agent (never committed) |
| 0.2 | 2026-11-24 | Written as the parent entry with ARD-A and ARD-B; the 21 legacy records linked as parts |
| 0.3 | 2026-12-25 | ARD-C: the areas are regrouped under this feature |
