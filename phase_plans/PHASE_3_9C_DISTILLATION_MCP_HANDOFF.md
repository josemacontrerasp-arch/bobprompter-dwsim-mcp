# Phase 3.9C Bob Handoff - Real Distillation MCP Support

## Goal

Add real local DWSIM distillation support to the existing FlowsheetSpec/MCP path.

This is not a Watson/watsonx task. Keep it fully local:

- Bob Live frontend calls the local backend.
- Backend calls Bob for agent roles.
- Backend/builder calls local DWSIM through Python/.NET.
- MCP tools expose the same validated builder capability.

Do not fake results. Do not use a saved `.dwxmz` template as the primary implementation path. The output must be a newly created DWSIM case file from a JSON spec.

## Current Working Baseline

The H2/CO2 Bob Live route now works end to end:

- Frontend: `web_demo/`
- Backend: `local_demo_server.py`
- Bob orchestration: `local_bob_orchestrator.py`
- Builder: `dwsim_flowsheet_builder.py`
- Schema: `flowsheet_spec_schema.json`
- MCP servers: `dwsim_mcp_server.py`, `dwsim_mcp_http_server.py`

Important existing behavior:

- `local_demo_server.py` initializes one global `FlowsheetBuilder`.
- `LocalBobOrchestrator(builder=builder)` reuses that initialized builder.
- Do not create a second `Automation2()` inside the same long-running process.
- The MCP servers already use `_attach_builder_to_bridge()` to reuse the bridge `Automation2`.

## Discovery Already Proven

The broad first-pass reflection script exists:

- `inspect_dwsim_column_api.py`
- `dwsim_column_api_inspection.json`

It proved these DWSIM classes exist:

- `DWSIM.UnitOperations.UnitOperations.ShortcutColumn`
- `DWSIM.UnitOperations.UnitOperations.DistillationColumn`
- `DWSIM.UnitOperations.UnitOperations.AbsorptionColumn`

Focused live `AddObject(...)` probes proved the DWSIM display type names and connectors below.

### Valid AddObject Type Names

Use these exact strings in `FlowsheetBuilder._add_object()`:

```python
"ShortcutColumn": "Shortcut Column"
"DistillationColumn": "Distillation Column"
"AbsorptionColumn": "Absorption Column"
```

These compact names did not work and returned `None`:

```text
ShortcutColumn
Shortcut Distillation Column
DistillationColumn
AbsorptionColumn
```

## Proven Shortcut Column Ports

`AddObject("Shortcut Column", ...)` creates:

```text
Class: DWSIM.UnitOperations.UnitOperations.ShortcutColumn
Graphic: DWSIM.Drawing.SkiaSharp.GraphicObjects.Shapes.ShortcutColumnGraphic
```

Graphic connectors:

```text
InputConnectors:
  0 - Inlet - ConIn
  1 - Reboiler Duty - ConEn

OutputConnectors:
  0 - Distillate - ConOut
  1 - Bottoms - ConOut

SpecialConnectors:
  count = 0
```

`GetConnectionPortsInfo()` after AddObject returned:

```text
0 - Inlet - Index 0
1 - Reboiler Duty - Index 1
2 - Distillate - Index 0
3 - Bottoms - Index 1
4 - Condenser Duty - Index 0
```

Recommended initial `PORT_MAP` aliases:

```python
"ShortcutColumn": {
    "in": 0,
    "feed": 0,
    "reboiler_energy": 1,
    "reboiler_duty": 1,
    "distillate": 0,
    "top": 0,
    "bottoms": 1,
    "bottom": 1,
}
```

Do not require a condenser energy stream in the first MVP. Report condenser/reboiler duty from unit properties if available.

## Proven Rigorous Distillation Column Ports

`AddObject("Distillation Column", ...)` creates:

```text
Class: DWSIM.UnitOperations.UnitOperations.DistillationColumn
Graphic: DWSIM.Drawing.SkiaSharp.GraphicObjects.Shapes.RigorousColumnGraphic
```

Graphic connectors:

```text
InputConnectors:
  0 - Column Feed Port #1 - ConIn
  1 - Column Feed Port #2 - ConIn
  2 - Column Feed Port #3 - ConIn
  3 - Column Feed Port #4 - ConIn
  4 - Column Feed Port #5 - ConIn
  5 - Column Feed Port #6 - ConIn
  6 - Column Feed Port #7 - ConIn
  7 - Column Feed Port #8 - ConIn
  8 - Column Feed Port #9 - ConIn
  9 - Column Feed Port #10 - ConIn
  10 - Reboiler Duty - ConEn

OutputConnectors:
  0 - Distillate - ConOut
  1 - Bottoms - ConOut
  2 - Side Draw #1 - ConOut
  3 - Side Draw #2 - ConOut
  4 - Side Draw #3 - ConOut
  5 - Side Draw #4 - ConOut
  6 - Side Draw #5 - ConOut
  7 - Side Draw #6 - ConOut
  8 - Side Draw #7 - ConOut
  9 - Overhead Vapor - ConOut
  10 - Condenser Duty - ConEn

SpecialConnectors:
  count = 0
```

Useful reflected members on `DistillationColumn`:

```text
NumberOfStages: Int32, writable
Stages: List[Stage], read-only
RefluxRatio: Double, writable
CondenserDuty: Double, writable/readable
ReboilerDuty: Double, writable/readable
CondenserDeltaP: Double, writable
ColumnPressureDrop: Double, writable
TraySpacing: Double, writable
CondenserType: Column.condtype, writable
ColumnType: Column.ColType, writable
SolverScheme: Column.SolvingScheme, writable

SetNumberOfStages(Int32 n)
AddStages()
SetStreamFeedStage(stream/name, stage index or stage ID)
ConnectFeed(ISimulationObject feed, Int32 stagenumber)
ConnectVaporProduct(ISimulationObject stream)
SetCondenserSpec(String spectype, Double value, String units, String compound)
SetReboilerSpec(String spectype, Double value, String units, String compound)
```

Rigorous `DistillationColumn` is probably Phase 3.9D after `ShortcutColumn` works.

## What Not To Probe Again

Do not run broad property calls on live column objects:

```text
GetDefaultProperties
GetProperties with guessed signatures
large open-ended property reflection after AddObject
```

One probe hung for 27 minutes after calling broad property metadata on a live column. Avoid that path.

Safe reflection calls already used:

```text
obj.GetType().GetProperties()
obj.GetType().GetMethods()
obj.GraphicObject.InputConnectors
obj.GraphicObject.OutputConnectors
obj.GraphicObject.SpecialConnectors
obj.GetConnectionPortsInfo()
```

Also note:

- Direct `ShortcutColumn()` instances have no `GraphicObject`.
- Direct instances make `GetConnectionPortsList()` throw `NullReferenceException`.
- Add the object to a flowsheet first with `Automation2.CreateFlowsheet().AddObject(...)`.

## Implementation Scope For Bob

Implement in this order.

### 1. Safe MCP/Builder Inspection Tool

Add a local tool/helper that safely inspects DWSIM object ports after `AddObject(...)`.

Suggested MCP tool name:

```text
dwsim_inspect_object_ports
```

Input:

```json
{
  "object_type": "ShortcutColumn"
}
```

Supported values:

```text
MaterialStream
EnergyStream
Cooler
Mixer
ConversionReactor
ShortcutColumn
DistillationColumn
AbsorptionColumn
```

Output:

```json
{
  "success": true,
  "data": {
    "object_type": "ShortcutColumn",
    "dwsim_addobject_type": "Shortcut Column",
    "class_name": "...",
    "graphic_class_name": "...",
    "input_connectors": [{"index": 0, "name": "Inlet", "type": "ConIn"}],
    "output_connectors": [{"index": 0, "name": "Distillate", "type": "ConOut"}],
    "special_connectors": [],
    "connection_ports_info": [{"index": 0, "name": "Inlet"}]
  },
  "warnings": [],
  "errors": []
}
```

Rules:

- Use the existing initialized builder/bridge where applicable.
- Do not create duplicate `Automation2()` inside an already initialized long-running server process.
- Do not call `GetDefaultProperties`.
- Do not solve or save in this inspection tool.

### 2. Add `ShortcutColumn` To FlowsheetSpec

Update:

- `flowsheet_spec_schema.json`
- `dwsim_flowsheet_builder.py`
- `dwsim_mcp_server.py`
- `dwsim_mcp_http_server.py`
- `local_bob_orchestrator.py` designer instructions if needed
- `local_intent_adapter.py` only if adding deterministic distillation regression

Add object enum:

```text
ShortcutColumn
```

Add connection port enums:

```text
feed
distillate
top
bottoms
bottom
reboiler_energy
reboiler_duty
```

Add builder type map:

```python
"ShortcutColumn": "Shortcut Column"
```

Add `PORT_MAP` from the proven connector list above.

### 3. Add Minimal Shortcut Column Params

Use a conservative schema. Do not overclaim what has not been proven.

Suggested params:

```json
{
  "light_key": "Benzene",
  "heavy_key": "Toluene",
  "light_key_recovery": 0.95,
  "heavy_key_recovery": 0.95,
  "condenser_pressure_Pa": 101325,
  "reboiler_pressure_Pa": 101325
}
```

Bob must inspect the real setter API before finalizing these. Preferred safe strategies:

- Direct reflected writable properties if present.
- `SetPropertyValue2(propname, arg1, units, value)` only with known property IDs.
- Avoid broad `GetDefaultProperties`.

If property IDs are not discoverable safely, stop and return a clear blocker rather than faking a solved column.

### 4. Collect Column Results

Extend `_collect_results()` for column units.

For `ShortcutColumn`, collect:

```text
class/type
EnergyFlow if available
CondenserDuty if available
ReboilerDuty if available
Estimated stages / min reflux if available
```

Do not require energy stream objects for first MVP. DWSIM may expose condenser/reboiler duties as properties.

### 5. Test Case

Create a focused test:

```text
test_create_shortcut_column_flowsheet.py
```

Suggested demo:

- Feed: binary benzene/toluene
- Feed flow: 1 kg/s
- Temperature: 360 K
- Pressure: 1 atm
- Composition: 0.5 benzene / 0.5 toluene mole fraction
- Thermo: Peng-Robinson or Ideal if PR fails
- Unit: ShortcutColumn
- Outputs: distillate and bottoms streams plus column duties

Test expectations:

- `validate_spec` succeeds.
- `create_flowsheet_from_spec` creates a new `.dwxmz`.
- Outputs include feed, distillate, bottoms.
- Distillate is richer in light key than feed.
- Bottoms is richer in heavy key than feed.
- Result includes at least one duty field or a clear warning if DWSIM does not expose it.

### 6. Frontend

After backend support works:

- Add a second sample prompt for binary distillation.
- Add a process diagram:

```text
FEED -> DISTILLATION_COLUMN -> DISTILLATE
                         \
                          -> BOTTOMS
```

- Show stream results in the existing full-screen Stream Results overlay.
- Label unsupported rigorous column separately if only shortcut column is implemented.

## Acceptance Criteria

Bob is done only when:

- H2/CO2 Bob Live path still works.
- Existing deterministic H2/CO2 regression still works.
- `dwsim_inspect_object_ports` returns proven ports for `ShortcutColumn`.
- `dwsim_validate_flowsheet_spec` accepts a `ShortcutColumn` spec.
- `dwsim_create_flowsheet_from_spec` creates a real `.dwxmz` for shortcut distillation, or stops with a precise API blocker from property setting.
- No fake distillation results are shown.
- No saved template is used as the primary path.

## Commands To Run

Do not run long broad reflection probes.

Recommended checks:

```powershell
.\.venv\Scripts\python.exe -m py_compile dwsim_flowsheet_builder.py dwsim_mcp_server.py dwsim_mcp_http_server.py local_demo_server.py local_bob_orchestrator.py
```

```powershell
.\.venv\Scripts\python.exe test_local_demo_server.py
```

After implementing shortcut column:

```powershell
.\.venv\Scripts\python.exe test_create_shortcut_column_flowsheet.py
```

If backend is running:

```powershell
.\.venv\Scripts\python.exe .\local_demo_server.py
```

## Copy-Paste Prompt For Bob

```text
Read AGENTS.md and PHASE_3_9C_DISTILLATION_MCP_HANDOFF.md first.

Implement Phase 3.9C real local DWSIM distillation support. Do not use watsonx. Do not fake results. Do not use saved .dwxmz templates as the implementation path.

Start with ShortcutColumn, not full rigorous DistillationColumn.

Hard requirements:
1. Add a safe object-port inspection tool/helper and expose it through both MCP servers as dwsim_inspect_object_ports.
2. Add ShortcutColumn support to flowsheet_spec_schema.json and dwsim_flowsheet_builder.py using the proven AddObject type string "Shortcut Column".
3. Add the proven ShortcutColumn connector aliases:
   - feed/in -> input index 0
   - reboiler_energy/reboiler_duty -> input index 1
   - distillate/top -> output index 0
   - bottoms/bottom -> output index 1
4. Do not call GetDefaultProperties or broad guessed GetProperties on live column objects. That path hung for 27 minutes.
5. Reuse existing initialized Automation2 objects. Do not create a second Automation2 inside an already initialized long-running process.
6. Add a focused test_create_shortcut_column_flowsheet.py for a binary benzene/toluene shortcut distillation case.
7. Keep H2/CO2 Bob Live and deterministic regression working.
8. If ShortcutColumn property setters cannot be discovered safely, stop with a precise blocker and include the successful port-inspection tool. Do not fake a solved column.

Implementation files likely involved:
- dwsim_flowsheet_builder.py
- flowsheet_spec_schema.json
- dwsim_mcp_server.py
- dwsim_mcp_http_server.py
- local_bob_orchestrator.py
- local_intent_adapter.py only if adding deterministic distillation routing
- web_demo/app.js only after backend support works
- test_create_shortcut_column_flowsheet.py

Run the py_compile check and the relevant tests. Report exactly which files changed, commands run, and whether a real .dwxmz shortcut distillation case was created.
```
