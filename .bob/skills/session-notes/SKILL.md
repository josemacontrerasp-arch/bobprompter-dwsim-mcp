---
name: session-notes
description: Save concise IBM Bob session summaries into the root bob_sessions file when the user asks to remember, log, summarize, or preserve work.
---

# Session Notes Skill

## What This Skill Does

This project skill teaches IBM Bob how to update the custom `bob_sessions` file consistently. Skills are available in Advanced mode and can include reusable workflow instructions.

## Workflow

1. Read `bob_sessions`.
2. Identify the current session's goal, decisions, changed files, verification, and next steps.
3. Add one dated entry under `## Sessions`.
4. Keep the note short enough to be useful as future context.
5. Do not record secrets, tokens, passwords, private keys, or sensitive personal data.

## Entry Shape

Use this structure:

```markdown
### YYYY-MM-DD - Short Title

- Goal:
- Important context:
- Files changed:
- Decisions:
- Verification:
- Next steps:
```

