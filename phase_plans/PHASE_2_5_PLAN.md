# Phase 2.5 Plan - Harden DWSIM MCP For Phase 3

## What This File Does

This is the handoff plan for IBM Bob before moving into Phase 3 with watsonx Orchestrate. Phase 2 proved the core path works end to end:

```text
Bob -> MCP server -> Python bridge -> DWSIM -> simulation -> results back to Bob
```

Phase 2.5 is about making that working MCP server stable and useful enough for the future Validator, Designer, Optimizer, and Reporter agents.

## Start Here Prompt For Bob

Bob, read this file first. We already proved the DWSIM MCP server works end to end with `cooler_test.dwxmz`.

Your job in Phase 2.5 is not to reinvent the bridge. Keep the proven DWSIM automation path intact:

- `load("netfx")`
- reflection helpers for DWSIM objects
- `COOLER.CalcMode = Cooler.CalculationMode.OutletTemperature`
- GUI-style calculation using `RequestCalculation`
- JSON-safe MCP outputs

Work carefully from the existing files in:

```text
C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER
```

Use the Phase 1 proof script only as reference:

```text
C:\dwsim-poc\03_gui_style_solve.py
```

## Current Proven State

The bridge test passed with:

```powershell
.\.venv\Scripts\python.exe test_bridge.py
```

The successful path did all of this:

- Initialized DWSIM.
- Loaded 10 DWSIM DLLs.
- Loaded:

```text
C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz
```

- Found flowsheet objects:

```text
FEED    -> DWSIM.Thermodynamics.Streams.MaterialStream
COOLER  -> DWSIM.UnitOperations.UnitOperations.Cooler
OUTLET  -> DWSIM.Thermodynamics.Streams.MaterialStream
QCOOLER -> DWSIM.UnitOperations.Streams.EnergyStream
```

- Set:

```text
FEED.temperature_K = 350.0
COOLER.outlet_temperature_K = 300.0
```

- Ran simulation with:

```text
flowsheet.RequestCalculation(<COOLER object>, True)
```

- Returned:

```text
FEED.temperature_K = 350.0
OUTLET.temperature_K = 300.0
COOLER duty ~= -3.00 W
```

The same flow also worked through Bob via the MCP server.

## Current Working MCP Tools

The current starter MCP server supports:

- `dwsim_initialize`
- `dwsim_load_flowsheet`
- `dwsim_list_objects`
- `dwsim_set_param`
- `dwsim_run_simulation`
- `dwsim_get_stream_results`
- `dwsim_get_unit_duty`
- `dwsim_export_results`

These are enough to support a template-based Phase 3 demo.

## Original Phase 2 Target Still Missing

The original target listed these missing tools:

- `create_flowsheet(compounds, thermo_package)`
- `add_unit_op(type, name, params)`
- `connect_streams(from, to)`
- `export_pfd_image()`

Do not treat all four as equally urgent.

## Phase 2.5 Strategy

Use a template-first strategy.

For the hackathon path, Phase 3 can start with existing `.dwxmz` templates instead of creating flowsheets from scratch. This means:

- The Validator can validate the loaded template's objects and required parameters.
- The Designer can recommend changes and template choices.
- The Optimizer can sweep parameters through `set_param` and `run_simulation`.
- The Reporter can consume JSON results, mass balance data, and later a PFD image if export becomes available.

Full from-scratch flowsheet creation is valuable, but it is not the next blocker.

## Essential Before Phase 3

These are required before starting the watsonx Orchestrate multi-agent layer:

1. Expand `set_param` beyond the two current parameters.
2. Add clear schemas and validation for MCP tool inputs.
3. Add a batch/sweep tool for the future Optimizer agent.
4. Make exported JSON reporter-friendly.
5. Add a robust smoke test for the MCP tool sequence.
6. Keep docs aligned with the actual tested commands.

## Optional Before Phase 3

These are useful, but not required for the first Phase 3 demo:

1. `export_pfd_image()`
2. `create_flowsheet(compounds, thermo_package)`
3. `add_unit_op(type, name, params)`
4. `connect_streams(from, to)`

For now, document these as planned capabilities unless a small, verified DWSIM API path is found.

## Implementation Tasks

### Task 1 - Add More `set_param` Support

Update `dwsim_bridge.py` and `dwsim_mcp_server.py` so `dwsim_set_param` supports at least:

```text
FEED.temperature_K
FEED.pressure_Pa
FEED.massflow_kg_s
COOLER.outlet_temperature_K
```

Recommended bridge behavior:

- Keep friendly parameter names.
- Convert numeric inputs to `float`.
- Return warnings if a DWSIM property cannot be set cleanly.
- Preserve `CalcMode` when setting `COOLER.outlet_temperature_K`.
- Do not silently ignore failed parameter updates.

Expected response shape:

```json
{
  "success": true,
  "data": {
    "unit": "FEED",
    "param": "pressure_Pa",
    "value": 101325.0
  },
  "warnings": [],
  "errors": []
}
```

### Task 2 - Standardize MCP Response Shape

Every MCP tool should return a JSON string with this top-level shape:

```json
{
  "success": true,
  "data": {},
  "warnings": [],
  "errors": []
}
```

Do not expose raw .NET objects in outputs.

If a tool fails, use:

```json
{
  "success": false,
  "data": {},
  "warnings": [],
  "errors": ["Useful error message"]
}
```

This matters because watsonx Orchestrate agents should not need to guess which field contains errors.

### Task 3 - Add JSON Schemas For Tool Inputs

Improve the MCP tool schemas in `dwsim_mcp_server.py`.

Minimum schema expectations:

- Required fields are marked required.
- Unit/stream/tool descriptions include examples.
- `dwsim_set_param` documents supported param names.
- Numeric values are typed as `number`.
- Paths are typed as `string`.

Do not overcomplicate schemas with fragile enum lists until object discovery is stronger.

### Task 4 - Add Batch Parameter Sweep

Add a tool for the future Optimizer agent:

```text
dwsim_run_param_sweep
```

Suggested input:

```json
{
  "file_path": "C:\\Users\\Josem\\OneDrive\\Documentos\\cooler_test.dwxmz",
  "sweep": {
    "unit": "COOLER",
    "param": "outlet_temperature_K",
    "values": [290, 300, 310]
  },
  "result_streams": ["FEED", "OUTLET"],
  "result_units": ["COOLER", "QCOOLER"]
}
```

Suggested output:

```json
{
  "success": true,
  "data": {
    "runs": [
      {
        "case_index": 0,
        "set_param": {
          "unit": "COOLER",
          "param": "outlet_temperature_K",
          "value": 290
        },
        "streams": {},
        "units": {}
      }
    ]
  },
  "warnings": [],
  "errors": []
}
```

Implementation notes:

- Start from the currently loaded flowsheet if one is loaded.
- If `file_path` is provided, load it before the sweep.
- For each value:
  - call `set_param`
  - call `run_simulation`
  - read requested streams
  - read requested unit duties
- Continue or stop on failure intentionally. Recommended first pass: stop on first simulation failure and return partial data plus errors.
- Keep the first version simple. One parameter sweep is enough.

### Task 5 - Improve Reporter-Ready JSON Export

Update `dwsim_export_results` / bridge export so the output can feed the Phase 3 Reporter agent.

Include:

- case metadata
- timestamp
- DWSIM file path
- objects list
- stream result table
- unit duty table
- parameter changes from the current run if tracked
- solve method used
- warnings and errors

Preferred shape:

```json
{
  "metadata": {
    "case_file": "...",
    "generated_at": "...",
    "solve_method": "flowsheet.RequestCalculation(..., True)"
  },
  "objects": {},
  "streams": {},
  "units": {},
  "warnings": [],
  "errors": []
}
```

### Task 6 - Investigate PFD Image Export

Investigate but do not over-invest.

Create one of these outcomes:

1. Working `dwsim_export_pfd_image(output_path)` tool.
2. Clear documented limitation explaining why DWSIM PFD image export is not available yet.
3. A fallback plan for Reporter:
   - include object/connection table instead of live image
   - or use a generated Mermaid diagram from object/stream connectivity later

Only implement image export if it can be tested safely.

### Task 7 - Keep From-Scratch Flowsheet Creation As Future Work

Do not rush:

- `create_flowsheet`
- `add_unit_op`
- `connect_streams`

For Phase 2.5, create stubs only if useful, and make them return:

```json
{
  "success": false,
  "data": {},
  "warnings": ["Not implemented in template-first Phase 2.5"],
  "errors": []
}
```

Do not create fake implementations that pretend to work.

## Minimal Phase 3 Demo Path

The first watsonx Orchestrate demo can use a template-based flow:

1. User asks for a cooling simulation or optimization.
2. Orchestrator sends the task to Validator.
3. Validator loads `cooler_test.dwxmz`, lists objects, checks required objects exist.
4. Designer recommends parameter ranges or target outlet temperatures.
5. Optimizer calls `dwsim_run_param_sweep`.
6. Reporter calls `dwsim_export_results` and writes a Markdown summary.

This avoids full flowsheet creation while still proving real multi-agent process simulation.

## Validation Checklist

After any Phase 2.5 code changes, run:

```powershell
.\.venv\Scripts\python.exe -m py_compile dwsim_bridge.py dwsim_mcp_server.py test_bridge.py
.\.venv\Scripts\python.exe test_bridge.py
```

If Bob adds a sweep test, also run it with the known values:

```text
COOLER.outlet_temperature_K = [290, 300, 310]
```

Expected:

- All individual runs return `success: true`.
- OUTLET temperature follows the requested target.
- COOLER duty changes with the target temperature.

## Files Bob Should Update

Likely files:

- `dwsim_bridge.py`
- `dwsim_mcp_server.py`
- `test_bridge.py`
- `README_PHASE_2.md`
- `PHASE_2_SUMMARY.md`

Optional new files:

- `test_sweep.py`
- `PHASE_2_5_SUMMARY.md`

Do not edit:

- `.venv/`
- `__pycache__/`
- DWSIM installation files
- the original `.dwxmz` simulation file unless explicitly asked

## Done When

Phase 2.5 is done when:

- Existing bridge test still passes.
- Bob can still use the MCP server to run the original cooler case.
- `dwsim_set_param` supports FEED pressure and mass flow in addition to temperature.
- MCP responses are consistent enough for future agents.
- A simple parameter sweep works through either bridge or MCP.
- Reporter-ready JSON export exists.
- Missing from-scratch flowsheet tools are honestly documented as future work.

## First Message To Send Bob

Paste this into Bob in Advanced mode:

```text
Read AGENTS.md, PHASE_2_5_PLAN.md, dwsim_bridge.py, dwsim_mcp_server.py, test_bridge.py, README_PHASE_2.md, and PHASE_2_SUMMARY.md. Then implement Phase 2.5 from PHASE_2_5_PLAN.md.

Keep the proven DWSIM path intact: load("netfx"), reflection helpers, COOLER CalcMode, RequestCalculation, and JSON-safe outputs.

Start with the essential work only: add FEED pressure and mass-flow support to dwsim_set_param, standardize MCP response shapes, add a one-parameter sweep tool for the future Optimizer agent, and improve reporter-ready JSON export. Do not implement fake create_flowsheet/add_unit_op/connect_streams support; document those as future work unless you find and test a real DWSIM API path.

After changes, run:
.\.venv\Scripts\python.exe -m py_compile dwsim_bridge.py dwsim_mcp_server.py test_bridge.py
.\.venv\Scripts\python.exe test_bridge.py

Summarize exactly what changed, what passed, and what remains for Phase 3.
```

