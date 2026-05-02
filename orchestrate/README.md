# Phase 3 - watsonx Orchestrate DWSIM Agents

This directory contains watsonx Orchestrate toolkit and agent definitions for the DWSIM proof of concept. The current confirmed runtime path is Bob IDE/Bob Shell calling the local `dwsim` MCP server directly. These Orchestrate assets are the cloud and multi-agent expansion path.

## Current Status

The local MCP endpoint now exposes 18 DWSIM tools:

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

Current workflows:

1. Template workflow: load `cooler_test.dwxmz`, run sweeps, and report results.
2. From-scratch workflow: generate a strict `FlowsheetSpec`, validate it, create a new DWSIM case, attempt calculation, save it, and report returned DWSIM values.
3. ShortcutColumn workflow: create and connect a real DWSIM `ShortcutColumn` case for binary distillation. Solved separation is still blocked until safe column parameter setters are implemented.

Direct Bob IDE MCP tests have already created real local files without the frontend:

- `generated/bob_ide_propane_cooler_smoke_test.dwxmz`
- `generated/methane_ethane_mixer_cooler.dwxmz`

The intended multi-agent story is to split the Bob-native workflow into cooperating roles: Designer creates `FlowsheetSpec`, Validator checks it, Builder calls DWSIM, Optimizer runs sweeps when supported, and Reporter summarizes only tool-returned values. Orchestrate mirrors that role layout for future cloud/tunnel demos.

Supported from-scratch object types are `MaterialStream`, `EnergyStream`, `Cooler`, `Mixer`, `ConversionReactor`, and `ShortcutColumn`.

The reliable fallback demo remains `dwsim_demo`, which calls `dwsim_standard_cooler_demo`.

## Files

```text
orchestrate/
  agents/
    dwsim_validator.agent.yaml
    dwsim_designer.agent.yaml
    dwsim_builder.agent.yaml
    dwsim_optimizer.agent.yaml
    dwsim_reporter.agent.yaml
    dwsim_orchestrator.agent.yaml
    dwsim_probe.agent.yaml
    dwsim_demo.agent.yaml
  toolkits/
    dwsim_remote_mcp.yaml
    dwsim_remote_mcp.localhost.yaml
    dwsim_local_mcp.yaml
  README.md
```

## Agent Roles

- `dwsim_validator`: validates either an existing template case or a proposed `FlowsheetSpec`.
- `dwsim_designer`: creates template study plans or strict `FlowsheetSpec` JSON for supported object types.
- `dwsim_builder`: calls `dwsim_validate_flowsheet_spec` and `dwsim_create_flowsheet_from_spec`.
- `dwsim_optimizer`: runs parameter sweeps for template studies.
- `dwsim_reporter`: writes Markdown reports from tool-returned values only.
- `dwsim_orchestrator`: routes between template and from-scratch workflows.
- `dwsim_probe`: diagnostic raw-tool-output agent for template sweeps.
- `dwsim_demo`: stable live demo agent for the standard cooler report.

For the hackathon demo, Bob IDE direct MCP is the reliable path to show live. These Orchestrate agents document how the same MCP server can support a 3-4 agent validation/optimization/reporting loop after the local endpoint is exposed through a stable HTTPS tunnel.

In the final five-video submission, the Orchestrate clip should be framed as the expansion path:

```text
Bob IDE proves the local direct MCP integration.
Orchestrate shows how the same DWSIM MCP surface can be routed to cloud agents later.
```

## Local Verification

Before importing or updating cloud assets, run:

```powershell
.\.venv\Scripts\python.exe .\test_create_cooler_flowsheet.py
.\.venv\Scripts\python.exe .\test_create_mixer_cooler_flowsheet.py
.\.venv\Scripts\python.exe .\test_create_conversion_reactor_flowsheet.py
.\.venv\Scripts\python.exe .\test_create_shortcut_column_flowsheet.py
.\.venv\Scripts\python.exe .\test_flowsheet_spec_sweep.py
.\.venv\Scripts\python.exe .\test_bridge.py
```

Then start the local HTTP MCP server:

```powershell
.\.venv\Scripts\python.exe .\dwsim_mcp_http_server.py --host 127.0.0.1 --port 8765
```

In another terminal:

```powershell
.\.venv\Scripts\python.exe .\test_mcp_http_endpoint.py
```

## Remote MCP Toolkit

Cloud Orchestrate needs a public HTTPS MCP URL. Start a tunnel to local port `8765`, then update:

```text
orchestrate/toolkits/dwsim_remote_mcp.yaml
```

The file currently uses:

```yaml
url: https://YOUR-TUNNEL-URL.example/mcp/
```

If ngrok gives a new URL, replace only the `url` value. Do not commit long-lived secrets.

Import or update the toolkit:

```powershell
.\.venv_wxo\Scripts\orchestrate.exe env activate dwsim-cloud-real
.\.venv_wxo\Scripts\orchestrate.exe toolkits import -f orchestrate\toolkits\dwsim_remote_mcp.yaml
.\.venv_wxo\Scripts\orchestrate.exe tools list
```

Expected tool names include:

```text
dwsim:dwsim_get_capabilities
dwsim:dwsim_get_flowsheet_spec_schema
dwsim:dwsim_inspect_object_ports
dwsim:dwsim_validate_flowsheet_spec
dwsim:dwsim_create_flowsheet_from_spec
dwsim:dwsim_run_flowsheet_spec_sweep
dwsim:dwsim_format_flowsheet_report
dwsim:dwsim_format_optimization_report
```

## Agent Import Order

Import agents after the toolkit shows the expected tools:

```powershell
.\.venv_wxo\Scripts\orchestrate.exe agents import -f orchestrate\agents\dwsim_validator.agent.yaml
.\.venv_wxo\Scripts\orchestrate.exe agents import -f orchestrate\agents\dwsim_designer.agent.yaml
.\.venv_wxo\Scripts\orchestrate.exe agents import -f orchestrate\agents\dwsim_builder.agent.yaml
.\.venv_wxo\Scripts\orchestrate.exe agents import -f orchestrate\agents\dwsim_optimizer.agent.yaml
.\.venv_wxo\Scripts\orchestrate.exe agents import -f orchestrate\agents\dwsim_reporter.agent.yaml
.\.venv_wxo\Scripts\orchestrate.exe agents import -f orchestrate\agents\dwsim_orchestrator.agent.yaml
.\.venv_wxo\Scripts\orchestrate.exe agents import -f orchestrate\agents\dwsim_demo.agent.yaml
```

Deploy only after import succeeds:

```powershell
.\.venv_wxo\Scripts\orchestrate.exe agents deploy -n dwsim_builder
.\.venv_wxo\Scripts\orchestrate.exe agents deploy -n dwsim_orchestrator
.\.venv_wxo\Scripts\orchestrate.exe agents deploy -n dwsim_demo
```

## Test Prompts

Stable template demo:

```text
Run the standard cooler demo.
```

From-scratch builder demo:

```text
Build a simple propane cooler. Feed is 1 kg/s propane at 350 K and 1 atm. Cool it to 300 K using Peng-Robinson. Report the created case file, outlet conditions, and cooler duty.
```

Expected from-scratch behavior:

1. Designer produces strict `FlowsheetSpec` JSON.
2. Validator calls `dwsim_validate_flowsheet_spec`.
3. Builder calls `dwsim_create_flowsheet_from_spec`.
4. Reporter summarizes only returned DWSIM values.

From-scratch H2/CO2 reactor demo:

```text
Build H2 and CO2 feeds, mix them, cool the mixed stream to 300 K, then send it to a conversion reactor that converts CO2 and H2 to methanol and water. Use Peng-Robinson, 0.5 kg/s H2, 0.5 kg/s CO2, 350 K, 1 atm, and 10% CO2 conversion. Report the created case file, outlet conditions, and duties.
```

ShortcutColumn distillation demo:

```text
Create a binary benzene and toluene shortcut distillation column in DWSIM. Use a 1 kg/s feed at 360 K and 1 atm with 50 mol% benzene and 50 mol% toluene. Connect the feed to the column, create distillate and bottoms streams, save the generated DWSIM case file, and report only real available stream and column data.
```

## Current Limitations

- From-scratch creation supports only `MaterialStream`, `EnergyStream`, `Cooler`, `Mixer`, `ConversionReactor`, and `ShortcutColumn`.
- `ShortcutColumn` creation/ports work, but solved separation still needs safe light/heavy key, recovery, and pressure setter support.
- No arbitrary unit-op creation beyond the supported object types yet.
- No arbitrary stream connection workflow yet.
- No PFD image export yet.
- Keep the template demo available as the fallback.
