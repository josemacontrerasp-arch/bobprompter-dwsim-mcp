# Phase 4 - Bob IDE Crew and Optimization MCP Tools

## Purpose

This phase restores the original project idea in a Bob-native way:

```text
User prompt in Bob IDE
  -> Bob Designer creates a FlowsheetSpec
  -> Bob Validator checks it through MCP
  -> Bob Builder creates the DWSIM case through MCP
  -> Bob Optimizer runs a sweep through MCP
  -> Bob Reporter summarizes only tool-returned DWSIM values
```

The frontend remains useful as a visual workbench, but the primary runtime story is now direct Bob IDE or Bob Shell tool use.

## Why This Phase Exists

The project proved that Bob IDE can directly call the `dwsim` MCP server and create real DWSIM files. That means the next valuable layer is not more frontend UI. It is a small Bob crew pattern where several specialist Bob prompts or shell calls share the same MCP server.

The key design rule is:

```text
Bob may reason, choose, and report.
DWSIM MCP tools must validate, create, solve, sweep, and return the numbers.
```

## New MCP Tools

### `dwsim_run_flowsheet_spec_sweep`

Creates and solves one DWSIM case per sweep value from a base `FlowsheetSpec`.

Inputs:

- `spec`: base FlowsheetSpec.
- `object_id`: object to modify, such as `COOLER`.
- `param`: parameter to change, such as `outlet_temperature_K`.
- `values`: numeric sweep values.
- `objective`: optional ranking objective.
- `output_dir`: optional output directory.
- `output_name_prefix`: optional generated filename prefix.

Objective shape:

```json
{
  "mode": "minimize",
  "metric_path": "units.COOLER.duty_W",
  "use_absolute": true
}
```

Supported modes:

- `minimize`
- `maximize`
- `target`

For `target`, include `target_value`.

Example metric paths:

- `streams.PRODUCT.temperature_K`
- `streams.PRODUCT.massflow_kg_s`
- `units.COOLER.duty_W`
- `units.QCOOLER.duty_W`

### `dwsim_format_optimization_report`

Formats the sweep output into Markdown without inventing values. This gives a Reporter agent a safe tool-returned report to cite.

## Bob Crew Roles

### 1. Orchestrator

Runs in Bob IDE. It receives the user process request and decides whether the process is supported by the MCP object types.

### 2. Designer

Creates strict `FlowsheetSpec` JSON. It must use only supported objects:

- `MaterialStream`
- `EnergyStream`
- `Cooler`
- `Mixer`
- `ConversionReactor`
- `ShortcutColumn`

### 3. Validator

Calls `dwsim_validate_flowsheet_spec`. It does not trust its own reasoning as proof.

### 4. Builder

Calls `dwsim_create_flowsheet_from_spec`. It returns the generated `.dwxmz` path and real stream/unit data.

### 5. Optimizer

Calls `dwsim_run_flowsheet_spec_sweep` when the process contains a tunable supported parameter. The first stable target is cooler outlet temperature.

### 6. Reporter

Calls `dwsim_format_flowsheet_report` or `dwsim_format_optimization_report`, then writes a final concise engineering answer using only returned values.

## Recommended Live Demo

Use a methane/ethane mixer-cooler because it is richer than a single cooler but still reliable:

```text
Build two hydrocarbon feeds, mix them, cool the mixed product, save the DWSIM case, then sweep cooler outlet temperature at 275.15 K, 280.15 K, and 285.15 K. Rank by minimum absolute COOLER duty.
```

Expected tools:

1. `dwsim_validate_flowsheet_spec`
2. `dwsim_create_flowsheet_from_spec`
3. `dwsim_run_flowsheet_spec_sweep`
4. `dwsim_format_optimization_report`

## Current Limitations

- The optimizer can sweep parameters represented in `FlowsheetSpec` object params.
- Existing-case sweeps still use `dwsim_run_param_sweep`.
- ShortcutColumn creation works, but solved separation remains limited until safe setter support is implemented.
- Arbitrary unit operations are still out of scope until added to `FlowsheetSpec` and the builder.

## Success Criteria

- Bob IDE shows MCP tool cards for validation, creation, sweep, and optimization report.
- At least one base `.dwxmz` case is created.
- Sweep cases are saved under `generated/`.
- Final report names only values returned by MCP tools.
- No frontend is required for the live Bob IDE path.

