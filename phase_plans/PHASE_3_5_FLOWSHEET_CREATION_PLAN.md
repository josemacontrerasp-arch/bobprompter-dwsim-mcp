# Phase 3.5 Plan - Natural Language to DWSIM Flowsheet Creation

Date: 2026-05-01

## Goal

Move from template-only DWSIM operation to agent-assisted flowsheet creation.

Target user experience:

```text
User: Build a simple propane cooler. Feed is 1 kg/s propane at 350 K and 1 atm.
Cool it to 300 K using Peng-Robinson. Show duty and outlet conditions.

Agent system:
1. Converts the request into a structured FlowsheetSpec.
2. Validates the spec.
3. Creates the DWSIM flowsheet.
4. Runs the simulation.
5. Reports results.
```

## Current State

The current reliable path is:

```text

### Attempt 2: AddObject Method (2026-05-01)

**Method Tried:** `flowsheet.AddObject(type, x, y, name)` with reflection-based invoke

**Exception:**
```
Could not invoke AddObject on DWSIM.UI.Desktop.Shared.Flowsheet. Last error: None
```

**Analysis:**
The flowsheet created by `automation.CreateFlowsheet()` is of type `DWSIM.UI.Desktop.Shared.Flowsheet`, which appears to be a GUI flowsheet. The `AddObject` method either doesn't exist on this type or requires different parameters than we're providing.

**Next API Candidate:**
Use `Flowsheet2` from `DWSIM.Automation` instead of the GUI flowsheet:
- `automation2 = Automation2()`
- `flowsheet2 = Flowsheet2()` 
- Use `flowsheet2.AddObject()` methods documented in Flowsheet2 API

**Why It Might Work:**
The DWSIM API documentation specifically shows `Flowsheet2` class with `AddObject` methods. The Automation2 class may be creating a GUI flowsheet when we need the automation-specific Flowsheet2 class.


### Attempt 3: Flowsheet2 Constructor (2026-05-01)

**Method Tried:** `Flowsheet2()` - direct instantiation

**Exception:**
```
No method matches given arguments for Flowsheet2..ctor: ()
```

**Analysis:**
The `Flowsheet2` class requires constructor arguments that we don't know. The parameterless constructor doesn't exist.

**Current Blocker:**
We've tried three approaches to create a new DWSIM flowsheet:
1. `automation.CreateFlowsheet()` - creates GUI flowsheet without working `AddObject`
2. `flowsheet.AddObject(...)` - method signature doesn't match any available overload
3. `Flowsheet2()` - requires unknown constructor parameters

**Recommendation:**
This is a good stopping point for Stage A. The core issue is that DWSIM's from-scratch flowsheet creation API is not well-documented for Python/pythonnet usage. The proven path (loading existing .dwxmz files) works reliably, but creating new flowsheets requires either:
- Access to DWSIM source code examples
- Trial of additional API patterns
- Inspection of how the DWSIM GUI creates flowsheets internally

**Next Steps (requires Pepe confirmation):**
1. Try `automation2.LoadFlowsheet()` on an empty template, then clear and rebuild it
2. Investigate DWSIM's `FlowsheetSolver` or other creation helpers
3. Use .NET reflection to enumerate Flowsheet2 constructors and their parameters
4. Create a minimal .dwxmz template programmatically and use it as a base

dwsim_demo
  -> dwsim_standard_cooler_demo
  -> local HTTP MCP server
  -> dwsim_bridge.py
  -> DWSIM Automation2
  -> existing cooler_test.dwxmz
```

This is strong enough for a demo, but it is still template-based.

The missing capability is:

```text
Natural language -> new DWSIM flowsheet
```

## Feasibility From DWSIM API

DWSIM exposes the core operations needed for creation.

Official API docs show `IFlowsheet` includes methods such as:

- `AddCompound`
- `AddObject`
- `AddFlowsheetObject`
- `AddSimulationObject`
- `CreateAndAddPropertyPackage`
- `ConnectObjects`
- `SavePFDScreenshotToPNG`
- `RequestCalculation`

The docs also show `Flowsheet2` has creation helpers such as:

- `AddObject(ObjectType, Int32, Int32, String)`
- `AddObject(String, Int32, Int32, String, String, Boolean)`
- `AddConnectedObjects`

So the next phase should not start with agent prompting. It should start by proving a Python builder can create one simple flowsheet from scratch.

References:

- DWSIM `IFlowsheet` methods: https://dwsim.org/api_help/html/Methods_T_DWSIM_Interfaces_IFlowsheet.htm
- DWSIM `IFlowsheet.ConnectObjects`: https://dwsim.org/api_help/html/M_DWSIM_Interfaces_IFlowsheet_ConnectObjects.htm
- DWSIM `Flowsheet2` methods: https://dwsim.org/api_help/html/Methods_T_DWSIM_Automation_Flowsheet2.htm

## Core Design

Agents should not directly invent DWSIM method calls.

Agents should produce a strict intermediate JSON document called `FlowsheetSpec`.

Then Python should build the DWSIM case from that spec.

Pipeline:

```text
Natural language
  -> Designer agent
  -> FlowsheetSpec JSON
  -> Validator agent
  -> Builder MCP tool
  -> DWSIM .dwxmz
  -> Optimizer agent
  -> Reporter agent
```

## FlowsheetSpec v0.1

Minimum useful schema:

```json
{
  "name": "propane_cooler_demo",
  "compounds": ["Propane"],
  "thermo_package": "Peng-Robinson",
  "objects": [
    {
      "id": "FEED",
      "type": "MaterialStream",
      "params": {
        "temperature_K": 350,
        "pressure_Pa": 101325,
        "massflow_kg_s": 1.0,
        "composition_mole_frac": {
          "Propane": 1.0
        }
      }
    },
    {
      "id": "COOLER",
      "type": "Cooler",
      "params": {
        "outlet_temperature_K": 300
      }
    },
    {
      "id": "OUTLET",
      "type": "MaterialStream",
      "params": {}
    },
    {
      "id": "QCOOLER",
      "type": "EnergyStream",
      "params": {}
    }
  ],
  "connections": [
    {
      "from": "FEED",
      "from_port": "out",
      "to": "COOLER",
      "to_port": "in"
    },
    {
      "from": "COOLER",
      "from_port": "out",
      "to": "OUTLET",
      "to_port": "in"
    },
    {
      "from": "COOLER",
      "from_port": "energy",
      "to": "QCOOLER",
      "to_port": "in"
    }
  ],
  "solve": {
    "method": "gui_style_request_calculation"
  },
  "outputs": {
    "streams": ["FEED", "OUTLET"],
    "units": ["COOLER", "QCOOLER"]
  }
}
```

## New MCP Tools

The next build should add these tools in this order.

### 1. `dwsim_validate_flowsheet_spec(spec)`

Checks the JSON before touching DWSIM.

Validation rules:

- Every object has unique `id`.
- Every connection references existing objects.
- Every port name exists in the local port map.
- A thermo package is set.
- Required compounds are present.
- Feed streams have enough state to solve.
- Unit ops have required parameters.
- Unsupported unit types fail clearly.

### 2. `dwsim_create_flowsheet_from_spec(spec, output_path)`

Creates a new flowsheet from a validated spec.

For v0.1, support only:

- `MaterialStream`
- `EnergyStream`
- `Cooler`
- `Heater`

This tool should:

1. Initialize DWSIM.
2. Create a blank flowsheet or new `Flowsheet2`.
3. Add compounds.
4. Add property package.
5. Add objects.
6. Connect objects.
7. Set stream/unit parameters.
8. Run the same proven GUI-style calculation.
9. Save the `.dwxmz`.
10. Return structured results.

### 3. `dwsim_add_object(type, id, x, y, params)`

Lower-level tool for debugging builder internals.

Do not expose this as the main user-facing flow until stable.

### 4. `dwsim_connect_objects(from, from_port, to, to_port)`

Uses logical port names and maps them to DWSIM connector indices.

Example local map:

```json
{
  "Cooler": {
    "in": 0,
    "out": 0,
    "energy": 0
  },
  "MaterialStream": {
    "in": 0,
    "out": 0
  }
}
```

The exact connector indices must be proven by inspection and tests, not guessed.

### 5. `dwsim_export_pfd_image(output_path)`

Uses DWSIM screenshot/export APIs once object placement is stable.

## Agent Roles After Phase 3.5

### Designer

Input:

```text
I want to cool propane from 350 K to 300 K at 1 atm.
```

Output:

```text
FlowsheetSpec JSON
```

Designer should not call DWSIM directly.

### Validator

Checks `FlowsheetSpec`.

Returns either:

```text
ready_to_build
```

or:

```text
clarifying_questions
```

### Builder

New agent or tool-focused role.

Calls:

```text
dwsim_validate_flowsheet_spec
dwsim_create_flowsheet_from_spec
```

Builder should not make design choices.

### Optimizer

Works after creation.

Uses:

```text
dwsim_run_param_sweep
```

### Reporter

Consumes raw JSON and backend reports.

Should not calculate engineering numbers from memory.

## Implementation Stages

### Stage A - Builder Proof Outside Orchestrate

Use Python only.

Goal:

```text
create blank DWSIM case -> add FEED/COOLER/OUTLET/QCOOLER -> connect -> solve -> save
```

Files to create:

- `flowsheet_spec_schema.json`
- `dwsim_flowsheet_builder.py`
- `test_create_cooler_flowsheet.py`

Exit criteria:

- A new `.dwxmz` file is created.
- DWSIM can open it.
- Python can solve it.
- Results match the known cooler behavior.

### Stage B - Add MCP Tool

Expose:

```text
dwsim_create_flowsheet_from_spec
```

Exit criteria:

- Local MCP test passes.
- HTTP MCP test passes.
- Cloud Orchestrate can call the tool through ngrok.

### Stage C - Agent Spec Generation

Create or update:

- `dwsim_designer`
- `dwsim_validator`
- `dwsim_builder`

The Designer outputs only `FlowsheetSpec`.

The Builder executes only validated specs.

### Stage D - Expand Unit Library

Add one unit family at a time:

1. Cooler
2. Heater
3. Pump
4. Valve
5. Mixer
6. Splitter
7. Flash
8. Distillation column
9. Reactor

Each unit needs:

- DWSIM type name.
- Required streams.
- Connector port map.
- Required parameters.
- Result readers.
- A tiny test case.

### Stage D-lite Status - 2026-05-01

Implemented and locally verified:

- `Mixer` mapped to DWSIM `"Stream Mixer"`.
- `ConversionReactor` mapped to DWSIM `"Conversion Reactor"`.
- Mixer ports: `in1` through `in6`, `out`.
- Conversion reactor ports: `in`, `vapor_out`, `liquid_out`, `energy_in`, `energy_out`.
- Conversion reactor reactions are created through `CreateConversionReaction`, `CreateReactionSet`, `AddReactionSet`, and `AddReactionToSet`.
- The solver now calculates source streams and syncs DWSIM graphic/connector status before downstream unit calculations. This is required to avoid default equal-component compositions and reactor NaN flashes in freshly-created flowsheets.

Local verification:

```powershell
.\.venv\Scripts\python.exe .\test_create_cooler_flowsheet.py
.\.venv\Scripts\python.exe .\test_create_mixer_cooler_flowsheet.py
.\.venv\Scripts\python.exe .\test_create_conversion_reactor_flowsheet.py
```

The H2/CO2 conversion reactor test creates `generated\h2_co2_conversion_reactor_demo.dwxmz`, cools the mixed stream to 300 K, and produces methanol/water in `OUTLET_VAPOR`.

## Why This Must Be Spec-Driven

Letting the agent directly create objects from prose is risky.

Bad path:

```text
LLM guesses DWSIM type names and connector ports
```

Good path:

```text
LLM proposes FlowsheetSpec
Python validates and builds deterministically
```

The LLM is good at translating user intent into structured design.

Python should be responsible for:

- API calls
- Units
- DWSIM object creation
- Connections
- Solving
- Result extraction

## Prompt for Bob

```text
Read PHASE_3_5_FLOWSHEET_CREATION_PLAN.md and implement Stage A only.

Goal:
Prove that Python can create a DWSIM cooler flowsheet from a strict FlowsheetSpec JSON, without using the existing cooler_test.dwxmz template.

Create:
1. flowsheet_spec_schema.json
2. dwsim_flowsheet_builder.py
3. test_create_cooler_flowsheet.py

Requirements:
- Preserve all proven DWSIM startup behavior from dwsim_bridge.py: load("netfx"), DWSIM DLL loading, reflection helpers if needed, and GUI-style RequestCalculation solving.
- Do not change dwsim_bridge.py unless absolutely necessary.
- Support only v0.1 objects: MaterialStream, EnergyStream, Cooler.
- Use a hardcoded sample spec for FEED -> COOLER -> OUTLET plus QCOOLER.
- Add compounds and a Peng-Robinson property package if the DWSIM API allows it.
- Add objects, connect them, set FEED temperature/pressure/mass flow/composition, set COOLER outlet_temperature_K, solve, save the new .dwxmz, and print structured results.
- If from-scratch creation fails because of an unknown DWSIM API call, document the exact failing method, exception, and the next API candidate to try. Do not fake success.
- Add tests that prove a new file was created and the OUTLET temperature is 300 K.

Do not implement Orchestrate agents yet. This stage is Python-only proof.
```

## Success Definition

Phase 3.5 is successful when the user can say:

```text
Build a propane cooler from 350 K to 300 K.
```

and the system can:

1. Generate a `FlowsheetSpec`.
2. Create the DWSIM flowsheet.
3. Solve it.
4. Save the case.
5. Report real DWSIM values.

No fake tables. No template dependency. No hidden manual setup.


## Stage A Implementation Notes

### Attempt 1: Property Package Addition (2026-05-01)

**Method Tried:** `flowsheet.CreateAndAddPropertyPackage("Peng-Robinson")`

**Exception:**
```
The given key was not present in the dictionary.
   at System.ThrowHelper.ThrowKeyNotFoundException()
   at System.Collections.Generic.Dictionary`2.get_Item(TKey key)
   at DWSIM.FlowsheetBase.FlowsheetBase.CreateAndAddPropertyPackage(String name)
```

**Analysis:**
The string "Peng-Robinson" is not a valid key in DWSIM's internal property package dictionary. DWSIM likely uses different internal names or requires a specific format.

**Next API Candidate:**
Try enumerating available property packages using reflection or try alternative names:
- "PR" (short form)
- "Peng-Robinson (PR)"
- Use DWSIM's property package type enumeration
- Create property package object directly and add it

**Why It Might Work:**
DWSIM may expose an enumeration of property package types or require instantiating a specific property package class rather than using a string name. The existing cooler_test.dwxmz template must have a property package - we could inspect how it's stored.

---

## Stage A Resolution - Verified 2026-05-01

The earlier API blocker is resolved.

Working path:

1. Use `Automation2.CreateFlowsheet()`.
2. Add compounds before the property package.
3. Map `"Peng-Robinson"` to DWSIM's exact package key `"Peng-Robinson (PR)"`.
4. Add objects through reflection with the six-argument overload:
   `AddObject(String typename, Int32 x, Int32 y, String tag, String id, Boolean CreateConnected)`.
5. Use DWSIM display names:
   - `"Material Stream"`
   - `"Energy Stream"`
   - `"Cooler"`
6. Connect using each simulation object's `GraphicObject`.
7. Use connector indices:
   - FEED material out -> COOLER material in: `0 -> 0`
   - COOLER material out -> OUTLET material in: `0 -> 0`
   - COOLER energy -> QCOOLER energy stream: `-1 -> 0`

Verification completed:

```powershell
.\.venv\Scripts\python.exe .\test_create_cooler_flowsheet.py
.\.venv\Scripts\python.exe .\test_bridge.py
```

Results:

- From-scratch propane cooler case saved under `generated/`.
- OUTLET temperature reached 300 K.
- COOLER and QCOOLER duties were finite.
- Existing template-based `dwsim_bridge.py` workflow still passed.
- Multi-compound regression preserved `Propane` / `N-butane` 0.5 / 0.5 mole fractions through FEED and OUTLET.

Important naming note:

- DWSIM accepts `"N-butane"` for normal butane.
- DWSIM rejected `"n-Butane"` with `The given key was not present in the dictionary`.

Next phase:

- Stage B should expose `dwsim_validate_flowsheet_spec` and `dwsim_create_flowsheet_from_spec` through the local stdio and HTTP MCP servers.
- Do not update Orchestrate agents until local MCP and HTTP MCP tests pass.

## Stage B Resolution - Verified 2026-05-01

Stage B is complete locally.

Implemented MCP tools:

- `dwsim_validate_flowsheet_spec`
- `dwsim_create_flowsheet_from_spec`

Files updated:

- `dwsim_mcp_server.py`
- `dwsim_mcp_http_server.py`
- `test_mcp_http_endpoint.py`

Important implementation decision:

- The MCP builder reuses the existing `DWSIMBridge` `Automation2` instance instead of creating a second `Automation2` in the same server process. DWSIM's UI/runtime initialization is process-global, so this avoids the repeated-Eto-initialization crash seen during API discovery.

Verification completed:

```powershell
.\.venv\Scripts\python.exe .\test_create_cooler_flowsheet.py
.\.venv\Scripts\python.exe .\test_bridge.py
.\.venv\Scripts\python.exe .\test_mcp_http_endpoint.py
```

Additional stdio handler smoke test:

- Listed 12 MCP tools.
- Called `dwsim_validate_flowsheet_spec`.
- Called `dwsim_create_flowsheet_from_spec`.
- Confirmed generated case file exists and OUTLET temperature is 300 K.

Next phase:

- Stage C should update the watsonx Orchestrate toolkit and agent prompts to use the new MCP tools.
- Keep the template-based `dwsim_standard_cooler_demo` path as the reliable fallback.
