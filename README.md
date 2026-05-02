# BOBPROMPTER

`BOBPROMPTER` is the IBM Bob + DWSIM process-simulation workspace. The core deliverable is a Bob-native DWSIM MCP server: Bob IDE or Bob Shell can call DWSIM tools directly to validate, create, solve, save, and report real process-simulation flowsheets.

The project goal is to prove agent-assisted process simulation without faking DWSIM results. The primary verified path is:

```text
Bob IDE / Bob Shell prompt -> dwsim MCP server -> DWSIM -> generated .dwxmz + returned results
```

The local frontend is still useful, but it is now framed as the visual workbench used to develop, debug, record, and inspect the same MCP workflow:

```text
Local web workbench -> Python backend -> Bob CLI roles + dwsim MCP tools -> DWSIM -> visual timeline/report
```

The intended multi-agent expansion is:

```text
Bob IDE prompt -> Bob Designer creates FlowsheetSpec -> Bob/Shell Validator, Builder, Optimizer, Reporter agents share the same dwsim MCP server -> DWSIM cases and optimization reports
Cloud Orchestrate agents -> remote HTTP MCP endpoint -> local DWSIM -> report
```

## Current Scope

Working capabilities:

- Verified direct Bob IDE use of the `dwsim` MCP server for real flowsheet creation.
- Bob Shell project setup with `.bob/`, `AGENTS.md`, rules, skills, MCP config, and `bob_sessions`.
- Local stdio MCP server: `dwsim_mcp_server.py`.
- Local HTTP MCP server for cloud/toolkit access: `dwsim_mcp_http_server.py`.
- Flask backend and static UI for the optional local visual workbench: `local_demo_server.py` and `web_demo/`.
- Bob subprocess integration through `bob_agent_client.py`.
- Live local Bob role pipeline through `local_bob_orchestrator.py`.
- Mixed role pipeline through `local_mixed_orchestrator.py`, where selected roles can be Bob or deterministic.
- DWSIM bridge for template-based operations: `dwsim_bridge.py`.
- DWSIM from-scratch builder from `FlowsheetSpec` JSON: `dwsim_flowsheet_builder.py`.
- watsonx Orchestrate toolkit and agents under `orchestrate/`.

The MCP surface currently exposes 18 tools:

- `dwsim_get_capabilities`
- `dwsim_get_flowsheet_spec_schema`
- `dwsim_inspect_object_ports`
- `dwsim_initialize`
- `dwsim_load_flowsheet`
- `dwsim_list_objects`
- `dwsim_set_param`
- `dwsim_run_simulation`
- `dwsim_get_stream_results`
- `dwsim_get_unit_duty`
- `dwsim_export_results`
- `dwsim_run_param_sweep`
- `dwsim_standard_cooler_demo`
- `dwsim_validate_flowsheet_spec`
- `dwsim_create_flowsheet_from_spec`
- `dwsim_run_flowsheet_spec_sweep`
- `dwsim_format_flowsheet_report`
- `dwsim_format_optimization_report`

## Demonstrated Workflows

## Demo Video Set

The final submission footage is organized around the working Bob-native path plus the Orchestrate expansion path. Recommended story order:

1. **Basic flowsheet in Bob IDE**: proves direct Bob IDE -> `dwsim` MCP -> DWSIM creation.
2. **Crew mode in Bob IDE**: shows Designer, Validator, Builder, Optimizer, Reporter behavior over MCP.
3. **Reactor from frontend**: shows the visual workbench timeline for a richer mixer-cooler-reactor workflow.
4. **Distillation from frontend**: shows ShortcutColumn creation plus honest limitation/warning reporting.
5. **Orchestrate agents**: shows the cloud/multi-agent expansion path using the same MCP surface.

Direct Bob IDE MCP smoke tests:

- Bob IDE directly called `dwsim_validate_flowsheet_spec` and `dwsim_create_flowsheet_from_spec`.
- Created `generated/bob_ide_propane_cooler_smoke_test.dwxmz`.
- Created `generated/methane_ethane_mixer_cooler.dwxmz`.
- These tests prove the core route is `Bob IDE -> dwsim MCP server -> DWSIM`, without the frontend.

Bob IDE crew/optimization workflow:

- Uses Bob IDE as the orchestrator and specialist role prompt.
- Designer creates a `FlowsheetSpec`.
- Validator calls `dwsim_validate_flowsheet_spec`.
- Builder calls `dwsim_create_flowsheet_from_spec`.
- Optimizer calls `dwsim_run_flowsheet_spec_sweep`.
- Reporter calls `dwsim_format_optimization_report`.
- Paste-ready prompt: `phase_plans/BOB_IDE_CREW_DEMO_PROMPT.md`.

Template cooler workflow:

- Loads the known DWSIM file `C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz`.
- Changes stream/unit parameters.
- Runs the simulation.
- Runs a 3-temperature cooler sweep with `COOLER.outlet_temperature_K = [290, 300, 310]`.
- Reports real `OUTLET` temperature and `COOLER` duty from DWSIM tool output.

From-scratch propane cooler workflow:

- Builds a new DWSIM case from `FlowsheetSpec` JSON.
- Supports `MaterialStream`, `EnergyStream`, and `Cooler`.
- Saves generated `.dwxmz` files under `generated/`.

From-scratch H2/CO2 mixer-cooler-reactor workflow:

- Builds H2 and CO2 feeds.
- Mixes them, cools the mixed stream, and sends it to a conversion reactor.
- Supports `Mixer` and `ConversionReactor`.
- Reports real stream values, unit duties, warnings, and generated case file path.

ShortcutColumn distillation workflow:

- Creates and connects a real DWSIM `ShortcutColumn` object from scratch.
- Supports feed, distillate, bottoms, and reboiler energy port normalization.
- Saves a real `.dwxmz` case file.
- Solved separation is not complete yet: light/heavy key, recovery, pressure, and duty setter support still needs safe DWSIM API discovery. Do not claim benzene/toluene enrichment unless DWSIM returns it.

## Quick Bob IDE Direct Test

Use this when you want to prove the MCP server works without the frontend:

```text
Use the configured MCP server named dwsim. Do not use the frontend. Do not write Python. Validate this FlowsheetSpec, then create the flowsheet from it using the dwsim MCP tools.

{
  "name": "bob_ide_propane_cooler_smoke_test",
  "compounds": ["Propane"],
  "thermo_package": "Peng-Robinson",
  "objects": [
    {
      "id": "FEED",
      "type": "MaterialStream",
      "params": {
        "temperature_K": 320.0,
        "pressure_Pa": 101325.0,
        "massflow_kg_s": 1.0,
        "composition_mole_frac": {"Propane": 1.0}
      }
    },
    {"id": "COOLER", "type": "Cooler", "params": {"outlet_temperature_K": 280.0}},
    {"id": "PRODUCT", "type": "MaterialStream", "params": {}}
  ],
  "connections": [
    {"from": "FEED", "from_port": "out", "to": "COOLER", "to_port": "in"},
    {"from": "COOLER", "from_port": "out", "to": "PRODUCT", "to_port": "in"}
  ],
  "solve": {"method": "gui_style_request_calculation"},
  "outputs": {"streams": ["FEED", "PRODUCT"], "units": ["COOLER"]}
}

In your final answer, list the MCP tools actually called, whether each succeeded, the generated .dwxmz path, warnings/errors, and only real values returned by DWSIM.
```

Expected proof in Bob IDE is visible tool-card execution for `dwsim_validate_flowsheet_spec` and `dwsim_create_flowsheet_from_spec`, plus a generated case under `generated/`.

## Quick Local Workbench

The local web workbench is the visual/debugging demo. It is useful for the recorded video, showing the agent timeline, comparing Bob vs deterministic roles, and inspecting MCP activity. It is not required for Bob IDE to use the DWSIM MCP server directly.

Start the backend from the project root:

```powershell
.\.venv\Scripts\python.exe .\local_demo_server.py
```

Open the frontend:

```powershell
start web_demo\index.html
```

Local backend endpoints:

- `GET /health`
- `GET /api/bob-provider`
- `POST /api/run-demo`
- `POST /api/run-bob-demo`
- `POST /api/run-mixed-demo`
- `POST /api/open-dwsim-file`

Useful local prompts:

```text
Build a simple propane cooler. Feed is 1 kg/s propane at 350 K and 1 atm. Cool it to 300 K using Peng-Robinson. Report the created case file, outlet conditions, and cooler duty.
```

```text
Build H2 and CO2 feeds, mix them, cool the mixed stream to 300 K, then send it to a conversion reactor that converts CO2 and H2 to methanol and water. Use Peng-Robinson, 0.5 kg/s H2, 0.5 kg/s CO2, 350 K, 1 atm, and 10% CO2 conversion. Report the created case file, outlet conditions, and duties.
```

```text
Create a binary benzene and toluene shortcut distillation column in DWSIM. Use a 1 kg/s feed at 360 K and 1 atm with 50 mol% benzene and 50 mol% toluene. Connect the feed to the column, create distillate and bottoms streams, save the generated DWSIM case file, and report only real available stream and column data.
```

## Cloud Orchestrate Demo

Cloud Orchestrate assets live in `orchestrate/`.

Important agents:

- `dwsim_demo`: safest single-tool standard cooler report.
- `dwsim_optimizer`: best agent for the 3-temperature cooler sweep demo.
- `dwsim_orchestrator`: routes between template sweeps and from-scratch build workflows.
- `dwsim_designer`: produces strict `FlowsheetSpec` JSON.
- `dwsim_validator`: validates templates or specs.
- `dwsim_builder`: creates DWSIM cases from specs.
- `dwsim_reporter`: formats reports from returned tool data only.
- `dwsim_probe`: diagnostic raw tool-output agent.

For the short cloud-agent video, use `dwsim_optimizer` and this prompt:

```text
Run the standard cooler sweep using this exact existing flowsheet file:
C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz

Initialize DWSIM, load that file, then call dwsim_run_param_sweep with unit_name="COOLER", param="outlet_temperature_K", values=[290, 300, 310], result_streams=["OUTLET"], and result_units=["COOLER"]. First show RAW_TOOL_RESULT, then make a table with case, target outlet temperature, OUTLET temperature, and COOLER duty. Use only raw tool values.
```

Start the HTTP MCP endpoint for cloud access:

```powershell
.\.venv\Scripts\python.exe .\dwsim_mcp_http_server.py --host 127.0.0.1 --port 8765
```

Expose it through the current tunnel flow, then update only the URL in:

```text
orchestrate/toolkits/dwsim_remote_mcp.yaml
```

See `orchestrate/README.md` for import, deploy, and cloud test commands.

## Bob Shell Notes

Run Bob Shell from the project root so `.bob/mcp.json` is discovered:

```powershell
cd C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER
```

List MCP servers:

```powershell
bob --trust --accept-license mcp list
```

If Bob Shell fails with `127.0.0.1:9`, clear stale proxy variables in that terminal:

```powershell
Remove-Item Env:HTTP_PROXY,Env:HTTPS_PROXY,Env:ALL_PROXY,Env:GIT_HTTP_PROXY,Env:GIT_HTTPS_PROXY,Env:http_proxy,Env:https_proxy,Env:all_proxy,Env:git_http_proxy,Env:git_https_proxy -ErrorAction SilentlyContinue
```

Non-interactive Bob MCP calls require auto approval. Example:

```powershell
bob --trust --accept-license --chat-mode ask --approval-mode yolo --max-coins 1 --allowed-mcp-server-names dwsim "Use the dwsim MCP server and call dwsim_get_capabilities. Return only the supported object types."
```

If Bob IDE's visible tool list does not show the capability/report helper tools, the core create-from-spec path can still be valid. The decisive smoke test is whether Bob IDE can call `dwsim_validate_flowsheet_spec` and `dwsim_create_flowsheet_from_spec` and produce a `.dwxmz` under `generated/`.

The local web backend can detect that the Bob CLI is installed, but real Bob agent calls may still require the Bob IDE/BFF authentication service. If the UI says browser login is required, run Bob once in a normal PowerShell window, complete the IBM browser login, then restart `local_demo_server.py`.

## Verification

Run the main local checks:

```powershell
.\.venv\Scripts\python.exe -m py_compile dwsim_bridge.py dwsim_flowsheet_builder.py dwsim_mcp_server.py dwsim_mcp_http_server.py local_demo_server.py local_bob_orchestrator.py local_mixed_orchestrator.py
.\.venv\Scripts\python.exe .\test_bridge.py
.\.venv\Scripts\python.exe .\test_create_cooler_flowsheet.py
.\.venv\Scripts\python.exe .\test_create_mixer_cooler_flowsheet.py
.\.venv\Scripts\python.exe .\test_create_conversion_reactor_flowsheet.py
.\.venv\Scripts\python.exe .\test_create_shortcut_column_flowsheet.py
.\.venv\Scripts\python.exe .\test_flowsheet_spec_sweep.py
```

With the local backend already running:

```powershell
.\.venv\Scripts\python.exe .\test_local_demo_server.py
```

With the HTTP MCP server already running:

```powershell
.\.venv\Scripts\python.exe .\test_mcp_http_endpoint.py
```

## File Map

- `AGENTS.md`: persistent Bob project context and working conventions.
- `.bob/`: Bob project rules, settings, MCP config, commands, and skills.
- `phase_plans/`: phase plans, summaries, handoffs, and next-step notes.
- `bob_sessions/`: session extracts and saved Bob run notes.
- `generated/`: generated DWSIM `.dwxmz` cases.
- `submission/`: short project and technology submission statements.
- `web_demo/`: optional static UI for the visual DWSIM workbench/debug harness.
- `orchestrate/`: watsonx Orchestrate agents and MCP toolkit YAML files.
- `dwsim_bridge.py`: template-oriented DWSIM automation wrapper.
- `dwsim_flowsheet_builder.py`: from-scratch DWSIM builder from `FlowsheetSpec`.
- `dwsim_mcp_server.py`: stdio MCP server.
- `dwsim_mcp_http_server.py`: HTTP MCP server.
- `local_dwsim_mcp_client.py`: backend-side stdio MCP client.
- `local_demo_server.py`: Flask backend for the optional visual workbench.
- `local_bob_orchestrator.py`: live Bob role pipeline.
- `local_mixed_orchestrator.py`: configurable Bob/deterministic role pipeline.
- `local_intent_adapter.py`: deterministic prompt-to-spec adapter and regression path.
- `bob_agent_client.py`: Bob CLI subprocess wrapper.
- `flowsheet_spec_schema.json`: supported `FlowsheetSpec` contract.
- `inspect_dwsim_column_api.py`: safe DWSIM column API discovery helper.
- `test_flowsheet_spec_sweep.py`: Phase 4 sweep/report MCP smoke test.

## Known Limitations

- ShortcutColumn creation works, but solved separation still needs safe setter support for keys, recoveries, pressures, and related specs.
- Rigorous `DistillationColumn` is discovered but not yet implemented for solved create-from-spec flowsheets.
- Supported from-scratch object types are currently `MaterialStream`, `EnergyStream`, `Cooler`, `Mixer`, `ConversionReactor`, and `ShortcutColumn`.
- No arbitrary unit-operation creation workflow yet.
- No arbitrary PFD image export yet.
- Cloud Orchestrate requires the local HTTP MCP server and tunnel to remain reachable.
- Do not commit secrets, tunnel tokens, private credentials, or large generated outputs.

## Reference Docs

- `phase_plans/BOB_NEXT_STEPS.md`
- `phase_plans/BOB_PROVIDER_STATUS.md`
- `phase_plans/PHASE_2_5_SUMMARY.md`
- `phase_plans/PHASE_3_5_FLOWSHEET_CREATION_PLAN.md`
- `phase_plans/PHASE_3_9_LOCAL_DEMO_PLAN.md`
- `phase_plans/PHASE_3_9B_REAL_BOB_ORCHESTRATION_PLAN.md`
- `phase_plans/PHASE_3_9C_DISTILLATION_MCP_HANDOFF.md`
- `phase_plans/PHASE_4_BOB_IDE_CREW_AND_OPTIMIZATION_PLAN.md`
- `phase_plans/BOB_IDE_CREW_DEMO_PROMPT.md`
- `orchestrate/README.md`
