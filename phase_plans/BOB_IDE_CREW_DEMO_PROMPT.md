# Bob IDE Crew Demo Prompt

Paste this into Bob IDE from the `BOBPROMPTER` project root after the `dwsim` MCP server is connected.

```text
You are the Bob IDE orchestrator for a DWSIM process-simulation crew.

Use only the configured MCP server named dwsim.
Do not use the frontend.
Do not write Python.
Do not read project source files.
Do not invent simulation results.

Your job is to act as a small specialist crew:

1. Designer: create the FlowsheetSpec JSON.
2. Validator: call dwsim_validate_flowsheet_spec.
3. Builder: call dwsim_create_flowsheet_from_spec.
4. Optimizer: call dwsim_run_flowsheet_spec_sweep.
5. Reporter: call dwsim_format_optimization_report and then summarize only returned values.

Process request:

Create a methane/ethane mixer-cooler flowsheet in DWSIM.

Feed 1:
- Stream id: FEED1
- 1.0 kg/s
- 298.15 K
- 101325 Pa
- 90 mol% Methane
- 10 mol% Ethane

Feed 2:
- Stream id: FEED2
- 0.5 kg/s
- 303.15 K
- 101325 Pa
- 30 mol% Methane
- 70 mol% Ethane

Unit operations:
- Mixer id: MIXER
- Cooler id: COOLER
- Mixed stream id: MIXED
- Final product stream id: PRODUCT

Thermodynamic package:
- Peng-Robinson

Base cooler target:
- COOLER outlet_temperature_K = 280.15

Connections:
- FEED1 out -> MIXER in1
- FEED2 out -> MIXER in2
- MIXER out -> MIXED in
- MIXED out -> COOLER in
- COOLER out -> PRODUCT in

Outputs:
- Streams: FEED1, FEED2, MIXED, PRODUCT
- Units: MIXER, COOLER

After creating the base case, optimize the cooler target by sweeping:
- COOLER outlet_temperature_K = [275.15, 280.15, 285.15]

Use dwsim_run_flowsheet_spec_sweep with:
- object_id: COOLER
- param: outlet_temperature_K
- values: [275.15, 280.15, 285.15]
- objective:
  {
    "mode": "minimize",
    "metric_path": "units.COOLER.duty_W",
    "use_absolute": true
  }

Required MCP calls:
1. dwsim_validate_flowsheet_spec
2. dwsim_create_flowsheet_from_spec
3. dwsim_run_flowsheet_spec_sweep
4. dwsim_format_optimization_report

Final answer format:

## Bob Crew Result

- List each MCP tool actually called and whether it succeeded.
- Give the base generated .dwxmz path.
- Give every generated sweep .dwxmz path.
- Identify the selected best sweep case and why, using only returned metric values.
- Include warnings/errors exactly if any.
- Include the optimization report returned by dwsim_format_optimization_report.

If any required tool is unavailable, say which one is missing and continue with the strongest available proof.
```

