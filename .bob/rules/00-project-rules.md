# Project-Wide Bob Rules

## What This File Does

Files in `.bob/rules/` are workspace rules for IBM Bob. They apply across modes and are version-controlled with the project.

## Rules

- Use `AGENTS.md` and `README.md` as the first project context sources.
- Keep answers and generated files concise, practical, and easy to maintain.
- Prefer updating existing Bob rules over creating duplicate rule files.
- Do not request, store, or expose secrets in prompts, code, rules, sessions, or examples.
- If a task changes the project structure, update `AGENTS.md` and this scaffold's documentation.
- If asked to save session context, update `bob_sessions` with a dated summary.
- **For DWSIM MCP server usage:** Follow the mandatory crew workflow defined in [`10-dwsim-mcp-crew.md`](10-dwsim-mcp-crew.md).

