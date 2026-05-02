# Advanced Mode Context

## What This File Does

IBM Bob's `/init` flow creates `.bob/rules-advanced/AGENTS-advanced.md` for Advanced mode. Advanced mode has broader tool access, including MCP and browser capabilities when configured.

## Advanced Mode Rules

- Use the least risky tool that can complete the task.
- Check `.bobignore` before reading or editing sensitive paths.
- Do not connect MCP servers unless `.bob/mcp.json` is intentionally configured and trusted.
- Use project skills from `.bob/skills/` only when their descriptions match the task.
- Record durable session outcomes in `bob_sessions` when the user asks to preserve context.

