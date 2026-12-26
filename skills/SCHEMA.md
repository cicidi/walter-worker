# SKILL.md Frontmatter Schema

Every shipped skill, one in this folder, MUST have the following YAML frontmatter in its
`SKILL.md`. A skill that `coworker skill approve` makes from a proposal has only `name` and
`description`, and this schema does not apply to it. `tests/python/test_skill_frontmatter.py`
checks the rules.

```yaml
---
# REQUIRED
name: skill-name
version: 0.1.0
description: >
  One or two sentences describing what the skill does and when it should be
  invoked. Written as a YAML multiline string (> or |) when it exceeds one
  line.
triggers:
  - trigger phrase 1
  - trigger phrase 2
when-to-use: >
  Clear, direct guidance on when this skill applies. The AI reads this field
  to decide whether to invoke the skill. Answer: "In what situation should I
  use this skill?" Usually 1-3 sentences.

# OPTIONAL
aliases:
  - alias-1
license: MIT
compatibility: claude-code,opencode,gemini
user-invocable: true
disable-model-invocation: true
---
```

**Rules:**
- `name`: kebab-case, unique within the repo.
- `version`: semantic versioning. Must be bumped when the skill's text changes; every pull request is checked for it.
- `description`: plain text. The AI reads this to understand what the skill does.
- `triggers`: list of phrases (case-insensitive, lowercase). The AI ORs them — if any phrase appears in the user's request, the skill is relevant.
- `when-to-use`: plain text. Provides additional context beyond trigger matching. The AI uses this to rule out false positives.
- `aliases`: alternative trigger phrases (deprecated/subset of triggers; kept for backward compat). optional.
- `license`: SPDX identifier. optional.
- `compatibility`: the IDE/tool names this skill is designed for, as text with commas between them. optional.
- `user-invocable`: `true` or `false`, whether the user can type the skill as a command. optional.
- `disable-model-invocation`: `true` or `false`, whether only the user can start the skill. optional.
- No other keys are permitted in the frontmatter.
