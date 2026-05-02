# BOBPROMPTER Agent Context

## What This File Does

IBM Bob uses `AGENTS.md` as persistent project onboarding context. The official `/init` flow creates this file so Bob does not need to rediscover the whole project at the start of each conversation.

## Project Purpose

`BOBPROMPTER` is the IBM Bob + DWSIM workspace for a Bob-native process simulation MCP server. The primary runtime claim is that Bob IDE or Bob Shell can call the local `dwsim` MCP server directly to validate, create, solve, save, and report real DWSIM flowsheets. The local frontend is an optional visual workbench/debug harness, not the core product.

## Directory Structure

- `.bob/`: Bob project configuration, rules, custom modes, commands, MCP setup, and skills.
- `phase_plans/`: All phase planning documents, summaries, and implementation status files.
- `dwsim_bridge.py`: Core DWSIM automation wrapper with Phase 2.5 enhancements (pressure, mass flow, param sweep).
- `dwsim_flowsheet_builder.py`: Phase 3.5 Stage A - Python module to create DWSIM flowsheets from FlowsheetSpec JSON.
- `flowsheet_spec_schema.json`: JSON Schema for FlowsheetSpec v0.1 (MaterialStream, EnergyStream, Cooler, Mixer, ConversionReactor, ShortcutColumn).
- `dwsim_mcp_server.py`: stdio MCP server exposing DWSIM as tools for Bob (18 tools including schema lookup, validation, param sweep, from-spec flowsheet creation, and from-spec optimization sweep/report tools).
- `dwsim_mcp_http_server.py`: HTTP MCP server for cloud watsonx Orchestrate access via ngrok, including from-spec flowsheet creation tools.
- `test_bridge.py`: Test script to verify bridge functionality including Phase 2.5 features.
- `test_create_cooler_flowsheet.py`: Phase 3.5 Stage A test - creates propane cooler flowsheet from scratch.
- `test_flowsheet_spec_sweep.py`: Phase 4 smoke test for the from-spec sweep and optimization report MCP tools.
- `test_mcp_http_endpoint.py`: HTTP MCP endpoint test script.
- `requirements.txt`: Python dependencies for DWSIM MCP server.
- `README_PHASE_2.md`: Complete setup and usage instructions for Phase 2.
- `mcp_config_example.json`: Example Bob MCP configuration for DWSIM server.
- `bob_sessions`: Custom project session log for concise records of Bob interactions.
- `generated/`: Output directory for created DWSIM flowsheets.
- `README.md`: Human-readable overview of the Bob scaffold and the research sources used.

## Current Product Framing

- Primary demo path: Bob IDE / Bob Shell -> `dwsim` MCP server -> DWSIM -> generated `.dwxmz` + real returned values.
- Verified direct Bob IDE examples: `generated/bob_ide_propane_cooler_smoke_test.dwxmz` and `generated/methane_ethane_mixer_cooler.dwxmz`.
- Optional visual path: web frontend -> Python backend -> Bob CLI roles + `dwsim` MCP calls -> DWSIM timeline/report.
- Intended next layer: 3-4 Bob IDE/Bob Shell agents sharing the same MCP server for design, validation, building, optimization, and reporting.
- Phase 4 plan/prompt: `phase_plans/PHASE_4_BOB_IDE_CREW_AND_OPTIMIZATION_PLAN.md` and `phase_plans/BOB_IDE_CREW_DEMO_PROMPT.md`.

## Bob Working Conventions

- Treat `AGENTS.md` as the project source of truth for persistent context.
- Treat `.bob/rules/` as the source of cross-mode instructions.
- Treat `.bob/rules-{mode}/` directories as mode-specific guidance.
- Keep secrets, credentials, private keys, and large generated outputs out of Bob context by updating `.bobignore`.
- When asked to remember or save a Bob session, update `bob_sessions` with a concise dated entry.
- **For DWSIM MCP usage:** Follow the mandatory crew workflow in `.bob/rules/10-dwsim-mcp-crew.md` (Designer → Validator → Builder → Optimizer → Reporter).
- For Phase 2 DWSIM MCP background, read `phase_plans/PHASE_2_BOB_PLAN.md`.
- For the current next step, read `phase_plans/PHASE_2_5_PLAN.md` before making implementation decisions.
- For watsonx Orchestrate work, read `phase_plans/PHASE_3_WATSONX_ORCHESTRATE_PLAN.md` before creating agents, toolkits, or running ADK commands.
- For the current Phase 3 blocker, read `phase_plans/PHASE_3_REMOTE_MCP_ENDPOINT_PLAN.md` before changing MCP transport or cloud toolkit files.

## Maintenance

Update this file after major project changes, new technologies, new directories, or new team conventions. If you use Bob IDE, you can also run `/init` again after the project grows so Bob can regenerate context from the real codebase.
