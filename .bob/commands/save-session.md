---
description: Summarize the current Bob conversation into the root bob_sessions file
argument-hint: <session-title>
---

What this command does:

Use this command as `/save-session <session-title>` when you want IBM Bob to preserve the current conversation in `bob_sessions`.

Task:

1. Read the root `bob_sessions` file.
2. Use `$1` as the session title if provided. If no title is provided, infer a short practical title.
3. Add a new dated entry with:
   - Goal
   - Important context
   - Files changed
   - Decisions
   - Verification
   - Next steps
4. Keep the entry concise.
5. Do not include secrets, private credentials, or sensitive personal data.

