# Phase 2 Bob Plan - DWSIM MCP Server

## What This File Does

This is the handoff prompt for IBM Bob to start Phase 2. The goal is to turn the working DWSIM Python automation from Phase 1 into a clean MCP server that exposes DWSIM flowsheet operations as tools.

Bob should read this file first, then inspect the working Python script and build from the proven automation path instead of starting from scratch.

## Start Here Prompt For Bob

Bob, lock in on Phase 2.

You are building an MCP server for DWSIM automation. Phase 1 already proved that Python can load DWSIM, open the `.dwxmz` simulation, modify objects, recalculate using the GUI-style calculation path, read results, and export JSON. Your job is to wrap that working path into clean, reusable functions and expose them as MCP tools.

Do not redesign the DWSIM automation from scratch. Start by reading the Phase 1 proven script:

```text
C:\dwsim-poc\03_gui_style_solve.py
```

Use that script as the source of truth for DWSIM loading, .NET setup, reflection helpers, calculation flow, and result extraction.

## Known Paths

```text
Project folder:
C:\dwsim-poc

Phase 1 proven script:
C:\dwsim-poc\03_gui_style_solve.py

Known JSON output:
C:\dwsim-poc\results_gui_style.json

DWSIM installation folder:
C:\Users\Josem\AppData\Local\DWSIM

DWSIM simulation file:
C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz
```

## Phase 1 Facts You Must Preserve

- Python project folder already exists at `C:\dwsim-poc`.
- Virtual environment was created with Python 3.12.
- Required automation packages were installed:

```powershell
pip install pythonnet pywin32
```

- DWSIM is installed at:

```text
C:\Users\Josem\AppData\Local\DWSIM
```

- The real DWSIM executable path is:

```text
C:\Users\Josem\AppData\Local\DWSIM\DWSIM.UI.Desktop.exe
```

- Python.NET must use:

```python
load("netfx")
```

- Do not use:

```python
load("coreclr")
```

The `coreclr` path caused `PresentationFramework` / reference assembly errors. `netfx` made `Automation2()` work.

- Python successfully loaded DWSIM DLLs including:

```text
DWSIM.Automation.dll
DWSIM.Interfaces.dll
DWSIM.Thermodynamics.dll
DWSIM.UnitOperations.dll
```

- Python successfully opened this simulation file:

```text
C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz
```

- Python confirmed these objects in the simulation:

```text
FEED    -> DWSIM.Thermodynamics.Streams.MaterialStream
COOLER  -> DWSIM.UnitOperations.UnitOperations.Cooler
OUTLET  -> DWSIM.Thermodynamics.Streams.MaterialStream
QCOOLER -> DWSIM.UnitOperations.Streams.EnergyStream
```

- Normal Python calls failed on some objects because Python.NET wrapped them as generic `ISimulationObject` objects.
- The working script fixed object access by using .NET reflection for method calls and property access.
- Preserve the reflection helper approach unless you find a strictly better approach and verify it.

## Calculation Rule

The direct solver path timed out:

```python
automation.CalculateFlowsheet3(flowsheet, 60)
```

Use the working GUI-style calculation path instead:

```python
SetDirtyStatus(True)
cooler.Calculate(None)
flowsheet.RequestCalculation(cooler, True)
```

The Phase 1 working result proved this pipeline:

```text
Python -> DWSIM .dwxmz -> modify unit operation/stream -> recalculate -> read results -> export JSON
```

## Target Phase 2 Outcome

Create a local MCP server that exposes DWSIM as a small, reliable tool surface. The minimum useful tool set is:

1. `create_flowsheet(compounds, thermo_package)`
2. `add_unit_op(type, name, params)`
3. `connect_streams(from, to)`
4. `set_param(unit, param, value)`
5. `run_simulation()`
6. `get_stream_results(stream_id)`
7. `get_unit_duty(unit_id)`
8. `export_pfd_image()`

Eight tools is the right ballpark for the hackathon demo: small enough to keep stable, big enough to build a simple flowsheet.

## Recommended Implementation Shape

Work inside:

```text
C:\dwsim-poc
```

Recommended files:

```text
C:\dwsim-poc\dwsim_bridge.py
C:\dwsim-poc\dwsim_mcp_server.py
C:\dwsim-poc\requirements.txt
C:\dwsim-poc\README_PHASE_2.md
C:\dwsim-poc\mcp_config_example.json
```

Responsibilities:

- `dwsim_bridge.py`: Pure Python wrapper around the proven DWSIM automation.
- `dwsim_mcp_server.py`: MCP tool definitions only. Keep this thin.
- `requirements.txt`: MCP/Python dependencies needed to run the server.
- `README_PHASE_2.md`: How to run and test the server.
- `mcp_config_example.json`: Example Bob MCP config entry for this server.

If the existing project already has a better structure, use it, but keep the bridge/server separation.

## Build Plan

### Step 1 - Inspect Phase 1 Proven Script

Read:

```text
C:\dwsim-poc\03_gui_style_solve.py
```

Identify and preserve:

- DWSIM DLL loading.
- `load("netfx")`.
- DWSIM installation path handling.
- Simulation loading.
- Reflection helpers.
- Dirty-status marking.
- GUI-style calculation.
- JSON result extraction.

### Step 2 - Extract Stable Bridge Functions

Create a `dwsim_bridge.py` module with functions/classes around the working code.

Minimum bridge API:

```python
load_dwsim(dwsim_dir: str) -> None
open_case(file_path: str)
list_objects() -> dict
set_param(unit: str, param: str, value)
run_simulation() -> dict
get_stream_results(stream_id: str) -> dict
get_unit_duty(unit_id: str) -> dict
export_results_json(path: str) -> dict
```

Then extend toward:

```python
create_flowsheet(compounds: list[str], thermo_package: str) -> dict
add_unit_op(type: str, name: str, params: dict) -> dict
connect_streams(from_id: str, to_id: str) -> dict
export_pfd_image(path: str | None = None) -> dict
```

If a full create-from-empty flowsheet is too risky at first, implement the tools against the existing `cooler_test.dwxmz` case first, then leave a clear TODO for true new-flowsheet creation.

### Step 3 - Prove The Bridge Without MCP

Create a smoke test or simple script that does this:

```python
run_dwsim_case(
    file_path=r"C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz",
    changes={
        "FEED.temperature_K": 350,
        "COOLER.outlet_temperature_K": 300
    }
)
```

Expected proof:

- `success` is `true`.
- `FEED.temperature_K` is `350.0`.
- `OUTLET.temperature_K` is `300.0`.
- Results can be written to:

```text
C:\dwsim-poc\results_gui_style.json
```

### Step 4 - Add MCP Server

Use a Python MCP server package if available in the environment. If not installed, add it to `requirements.txt` and document the install command.

Expose tools with plain JSON-safe inputs and outputs. Every tool response should include:

```json
{
  "success": true,
  "data": {},
  "warnings": [],
  "errors": []
}
```

For failures, return `success: false` with a useful error message. Do not crash the server for normal DWSIM errors.

### Step 5 - Tool Behavior Requirements

#### `set_param(unit, param, value)`

Map friendly params to DWSIM reflection calls.

Start with:

```text
FEED.temperature_K
FEED.pressure_Pa
FEED.massflow_kg_s
COOLER.outlet_temperature_K
```

Add more params only after these work.

#### `run_simulation()`

Use only the verified GUI-style path:

```python
SetDirtyStatus(True)
cooler.Calculate(None)
flowsheet.RequestCalculation(cooler, True)
```

Do not switch back to `CalculateFlowsheet3` unless you find and verify a timeout-safe fix.

#### `get_stream_results(stream_id)`

Return at least:

```json
{
  "temperature_K": 300.0,
  "pressure_Pa": 101325.0,
  "massflow_kg_s": 1.0,
  "molarflow_mol_s": null
}
```

Use the same result fields as Phase 1 JSON where possible.

#### `get_unit_duty(unit_id)`

Start with `COOLER` and/or `QCOOLER`.

Return duty in a clear unit and include the raw value source if available.

#### `export_pfd_image()`

Implement last. If image export from DWSIM is not obvious, return a documented `success: false` with a clear message and keep the rest of the MCP server working.

## Safety Rules

- Do not store credentials in any config.
- Do not hardcode user-private paths unless they are in a constants/config section with clear names.
- Prefer defaulting to the known Phase 1 paths for this demo, but allow function arguments to override them.
- Keep the DWSIM GUI-style calculation path intact.
- Keep MCP responses small and JSON-safe.
- Build one working tool at a time and test it before adding the next.

## Done When

Phase 2 is done when:

- Bob can start the MCP server from `C:\dwsim-poc`.
- Bob can call `set_param` to change at least FEED temperature and COOLER outlet target temperature.
- Bob can call `run_simulation` without the previous timeout.
- Bob can call `get_stream_results("FEED")` and `get_stream_results("OUTLET")`.
- Bob can call `get_unit_duty("COOLER")` or explain exactly why duty is only available through `QCOOLER`.
- Bob can produce JSON matching the Phase 1 successful output shape.
- A README explains how to install dependencies, run the server, and add it to Bob MCP config.

## First Message To Send Bob

Paste this into Bob after opening the project:

```text
Read PHASE_2_BOB_PLAN.md and AGENTS.md. Then inspect C:\dwsim-poc\03_gui_style_solve.py. Build Phase 2 exactly from the proven working DWSIM automation path: load("netfx"), reflection helpers, GUI-style calculation, and JSON-safe outputs. Start by extracting dwsim_bridge.py, prove it with the existing cooler_test.dwxmz case, then expose the stable functions through a local Python MCP server. Keep the first pass focused on set_param, run_simulation, get_stream_results, and get_unit_duty before attempting full create_flowsheet or export_pfd_image.
```

