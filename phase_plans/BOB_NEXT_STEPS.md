# BOB_NEXT_STEPS.md

This file tells the next coding agent what to do next on the BOBPROMPTER / DWSIM project.

Read first:

1. `AGENTS.md`
2. `PHASE_3_5_FLOWSHEET_CREATION_PLAN.md`
3. `PHASE_3_DEPLOYMENT_AND_AGENT_SUMMARY.md`
4. `PHASE_3_REMOTE_MCP_ENDPOINT_PLAN.md` before changing ngrok, HTTP transport, cloud toolkit URLs, or Orchestrate deployment

## Current Status

Phases 1, 2, 2.5, 3, Phase 3.5 Stage A/B/C, and Stage D-lite for Mixer/ConversionReactor are complete locally.

Confirmed on 2026-05-01:

- `.\.venv\Scripts\python.exe .\test_create_cooler_flowsheet.py` passes.
- `.\.venv\Scripts\python.exe .\test_create_mixer_cooler_flowsheet.py` passes.
- `.\.venv\Scripts\python.exe .\test_create_conversion_reactor_flowsheet.py` passes.
- `.\.venv\Scripts\python.exe .\test_bridge.py` passes.
- `.\.venv\Scripts\python.exe .\test_mcp_http_endpoint.py` passes against a local HTTP MCP server.
- Direct stdio server handler check for `dwsim_create_flowsheet_from_spec` passes.
- The MCP tool surface now has 12 tools.

## Working Capabilities

Template-based workflow:

- Load `cooler_test.dwxmz`.
- Modify stream/unit parameters.
- Run simulation.
- Run parameter sweeps.
- Return the standard cooler demo report.

From-scratch workflow:

- Validate a strict `FlowsheetSpec`.
- Create a new DWSIM flowsheet from that spec.
- Add compounds and a property package.
- Add material streams, energy streams, coolers, mixers, and conversion reactors.
- Connect, solve, save, and report real DWSIM values.

New Stage B MCP tools:

- `dwsim_validate_flowsheet_spec`
- `dwsim_create_flowsheet_from_spec`

## Important DWSIM Details

- Use `Automation2.CreateFlowsheet()` for blank flowsheets.
- `Flowsheet2()` is not parameterless.
- Add objects through reflection with boxed .NET values:
  - `System.String`
  - `System.Int32`
  - `System.Boolean`
- DWSIM object display names:
  - `MaterialStream` -> `"Material Stream"`
  - `EnergyStream` -> `"Energy Stream"`
  - `Cooler` -> `"Cooler"`
  - `Mixer` -> `"Stream Mixer"`
  - `ConversionReactor` -> `"Conversion Reactor"`
- DWSIM property package key:
  - `"Peng-Robinson"` -> `"Peng-Robinson (PR)"`
- `ConnectObjects` expects `GraphicObject` values, not simulation objects.
- Cooler material ports use index `0`; cooler energy connection uses source index `-1`.
- Mixer input ports map to `in1` through `in6`; output maps to `out`.
- Conversion reactor ports: `in`, `vapor_out`, `liquid_out`, plus optional `energy_in`/`energy_out`.
- Newly-created source streams must be calculated and their DWSIM graphic/connector status must be synced before downstream unit calculations. Otherwise mixers/reactors can see default or NaN compositions.
- Compound names are DWSIM-key-sensitive:
  - Use `"N-butane"`, not `"n-Butane"`.

## What To Do Next

Refresh cloud/runtime assets for the new Stage D-lite support.

Goal: make the already-proven local Mixer and ConversionReactor support visible to the running HTTP MCP server and cloud Orchestrate agents.

Do this in order:

1. Stop and restart the local HTTP MCP server so it imports the updated `dwsim_flowsheet_builder.py`.
2. Re-run `test_mcp_http_endpoint.py`.
3. Re-expose the server through ngrok or the current tunnel flow if the public URL changed.
4. Import/update the Orchestrate agents that now mention Mixer and ConversionReactor.
5. Deploy the updated agents.
6. Run two cloud end-to-end tests:
   - "Build a simple propane cooler. Feed is 1 kg/s propane at 350 K and 1 atm. Cool it to 300 K using Peng-Robinson."
   - "Build H2 and CO2 feeds, mix them, cool the mixed stream to 300 K, then send it to a conversion reactor that converts CO2 and H2 to methanol and water. Use Peng-Robinson, 0.5 kg/s H2, 0.5 kg/s CO2, 350 K, 1 atm, and 10% CO2 conversion."

## Do Not Do Yet

- Do not implement PFD image export.
- Do not add Heater, Pump, Splitter, Flash, columns, or arbitrary reactors yet.
- Do not remove the template-based demo flow; it remains the stable fallback.

## Verification Before Calling Stage C Done

Run locally:

```powershell
.\.venv\Scripts\python.exe .\test_create_cooler_flowsheet.py
.\.venv\Scripts\python.exe .\test_create_mixer_cooler_flowsheet.py
.\.venv\Scripts\python.exe .\test_create_conversion_reactor_flowsheet.py
.\.venv\Scripts\python.exe .\test_bridge.py
.\.venv\Scripts\python.exe .\test_mcp_http_endpoint.py
```

Then run the cloud Orchestrate test through the updated toolkit.

## Quick Reference

Project root: `C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER`

DWSIM install: `C:\Users\Josem\AppData\Local\DWSIM`

Existing template: `C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz`

Python venv: `.\.venv\Scripts\python.exe`

Orchestrate venv: `.\.venv_wxo\Scripts\orchestrate.exe`

Local HTTP MCP endpoint: `http://127.0.0.1:8765/mcp`
