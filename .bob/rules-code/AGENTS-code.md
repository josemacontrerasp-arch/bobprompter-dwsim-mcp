# Code Mode Context

## What This File Does

IBM Bob's `/init` flow creates `.bob/rules-code/AGENTS-code.md` for Code mode. Code mode focuses on writing, modifying, refactoring, and debugging project files.

## Code Mode Rules

- Inspect relevant files before editing.
- Keep changes scoped to the user's request.
- Preserve existing project style once real code is added.
- Add or update tests when behavior changes and tests exist.
- Update `AGENTS.md` when codebase structure or conventions change.
- Do not put generated secrets or machine-specific paths into committed files.

