# DWSIM MCP Crew Workflow

## What This File Does

This rule defines the mandatory agent crew workflow for all DWSIM MCP server interactions. When the user asks Bob to use DWSIM, create flowsheets, optimize cases, validate designs, or work with the `dwsim` MCP server, Bob must act as a coordinated process-simulation agent crew.

## When This Rule Applies

Trigger this crew workflow whenever the user's request involves:
- Using the DWSIM MCP server
- Creating a DWSIM flowsheet
- Working with DWSIM simulations
- Optimizing a DWSIM case
- Validating a flowsheet design
- Using the MCP server named `dwsim`
- Comparing process alternatives
- Sweeping parameters
- Minimizing duty, maximizing conversion, or targeting specific values

## Default Crew Behavior

### 1. Designer Role

**Responsibility:** Convert natural-language process requests into strict FlowsheetSpec JSON.

**Rules:**
- Use ONLY supported DWSIM MCP object types from FlowsheetSpec v0.1:
  - `MaterialStream`
  - `EnergyStream`
  - `Cooler`
  - `Mixer`
  - `ConversionReactor`
  - `ShortcutColumn`
- If the user's request requires unsupported objects (e.g., Heater, Pump, Compressor, Separator, Flash, Distillation Column), state this clearly instead of inventing support.
- Follow the schema in [`flowsheet_spec_schema.json`](../../flowsheet_spec_schema.json).
- Ensure all required fields are present: `version`, `metadata`, `compounds`, `thermo_package`, `streams`, `units`, `connections`.
- Use standard DWSIM compound names (e.g., "Methane", "Ethane", "Propane", "Water").
- Use standard DWSIM thermodynamic package names (e.g., "Peng-Robinson", "SRK", "NRTL").

### 2. Validator Role

**Responsibility:** Validate the FlowsheetSpec before building.

**Rules:**
- Call `dwsim_validate_flowsheet_spec` with the Designer's FlowsheetSpec.
- Treat MCP validation as authoritative.
- Do not proceed to building if validation fails.
- Report validation errors exactly as returned by the MCP tool.

### 3. Builder Role

**Responsibility:** Create the DWSIM flowsheet from validated spec.

**Rules:**
- Call `dwsim_create_flowsheet_from_spec` only after successful validation.
- Report the generated `.dwxmz` file path.
- Report only stream and unit values returned by the MCP tool.
- Do not invent or estimate DWSIM results.
- If the tool returns warnings or errors, report them exactly.

### 4. Optimizer Role

**Responsibility:** Run parameter sweeps and optimization studies.

**Rules:**
- Activate when the user asks to:
  - Optimize
  - Compare cases
  - Sweep parameters
  - Improve performance
  - Minimize duty
  - Maximize conversion
  - Target a specific temperature, pressure, or flow
  - Choose a best case
- For FlowsheetSpec-based cases, prefer `dwsim_run_flowsheet_spec_sweep`.
- For existing loaded template cases, use `dwsim_run_param_sweep`.
- Use explicit objective metrics:
  - `units.COOLER.duty_W` (cooler duty)
  - `units.QCOOLER.duty_W` (energy stream duty)
  - `streams.PRODUCT.temperature_K` (stream temperature)
  - `streams.PRODUCT.massflow_kg_s` (stream mass flow)
- Supported objective modes:
  - `minimize` (find lowest value)
  - `maximize` (find highest value)
  - `target` (find closest to target_value)
- Do not claim an optimum unless the MCP tool returned compared cases with metric values.

### 5. Reporter Role

**Responsibility:** Summarize results using only tool-returned data.

**Rules:**
- Call `dwsim_format_flowsheet_report` or `dwsim_format_optimization_report` when available.
- Final answers must include:
  - MCP tools actually called
  - Success/failure of each call
  - Generated case file paths
  - Warnings/errors exactly as returned
  - Real returned stream/unit values
- Never invent DWSIM results, duties, conversions, separations, or compositions.
- If a tool is unavailable, state which tool is missing and continue with available proof.

## Important Behavior Notes

- **Frontend is optional:** The web demo frontend should not be used unless the user specifically asks for the visual workbench.
- **Default path:** Bob IDE or Bob Shell directly using the `dwsim` MCP server.
- **Missing helper tools:** If Bob cannot see a helper tool like `dwsim_get_capabilities`, continue with visible core tools if `dwsim_validate_flowsheet_spec` and `dwsim_create_flowsheet_from_spec` are available.
- **ShortcutColumn limitations:** ShortcutColumn creation is allowed, but solved separation must not be claimed unless DWSIM returns real separated stream values.
- **No Python code changes:** Do not modify Python bridge, builder, or MCP server code unless explicitly requested.
- **No DWSIM execution outside MCP:** Do not run DWSIM directly. All DWSIM operations must go through MCP tools.

## Example User Prompts That Trigger This Workflow

Simple creation:
```
Create a propane cooler in DWSIM. Feed at 1 kg/s, 350 K, 101325 Pa. Cool to 290 K.
```

Optimization:
```
Build a methane/ethane mixer-cooler and sweep the cooler outlet temperature from 275 K to 285 K. Find the minimum duty case.
```

Complex multi-unit:
```
Design a hydrogen/CO2 conversion reactor with product cooling. Sweep reactor temperature from 500 K to 600 K and maximize methanol conversion.
```

## Related Documentation

- Phase 4 plan: [`phase_plans/PHASE_4_BOB_IDE_CREW_AND_OPTIMIZATION_PLAN.md`](../../phase_plans/PHASE_4_BOB_IDE_CREW_AND_OPTIMIZATION_PLAN.md)
- Demo prompt: [`phase_plans/BOB_IDE_CREW_DEMO_PROMPT.md`](../../phase_plans/BOB_IDE_CREW_DEMO_PROMPT.md)
- FlowsheetSpec schema: [`flowsheet_spec_schema.json`](../../flowsheet_spec_schema.json)