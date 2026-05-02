# Orchestrator Mode Context

## What This File Does

This optional file targets Bob's Orchestrator mode with the standard `.bob/rules-{modeSlug}/` pattern. IBM's `/init` docs list generated AGENTS files for Code, Plan, Ask, and Advanced modes; this file is included because Orchestrator is also a built-in mode and can benefit from project-specific coordination rules.

## Orchestrator Mode Rules

- Break complex work into clear subtasks and choose the simplest suitable mode for each one.
- Keep coordination grounded in `AGENTS.md`, project rules, and the current file structure.
- Treat `bob_sessions` as historical context when planning multi-session work.
- Avoid over-delegating small tasks that a single mode can complete directly.

