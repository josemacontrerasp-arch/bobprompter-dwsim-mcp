# DWSIM MCP Server

This directory contains the local DWSIM MCP implementation: Python DWSIM automation exposed as MCP tools for IBM Bob IDE, Bob Shell, the optional local web demo, and remote watsonx Orchestrate experiments.

## What This Is

The current stack wraps the proven DWSIM automation into:

1. `dwsim_bridge.py` - clean Python API for template/load/set/run/read operations.
2. `dwsim_flowsheet_builder.py` - creates new DWSIM flowsheets from strict `FlowsheetSpec` JSON.
3. `dwsim_mcp_server.py` - stdio MCP server for Bob Shell and the local demo backend.
4. `dwsim_mcp_http_server.py` - HTTP MCP server for remote/cloud access.
5. `local_dwsim_mcp_client.py` - local backend MCP client; the web backend uses this instead of importing the builder directly.

The primary runtime path is Bob-native:

```text
Bob IDE / Bob Shell -> dwsim stdio MCP server -> DWSIM -> generated .dwxmz + returned results
```

The web demo is a visual/debug harness built on top of the same MCP boundary. It is useful for videos and regression checks, but Bob IDE can call the MCP server directly.

Current from-scratch object types:

- `MaterialStream`
- `EnergyStream`
- `Cooler`
- `Mixer`
- `ConversionReactor`
- `ShortcutColumn`

`ShortcutColumn` creation and port wiring work, but solved separation is still blocked until safe light/heavy key, recovery, and pressure setter support is implemented.

## Prerequisites

- Windows OS (DWSIM is Windows-only)
- Python 3.12 (same as Phase 1)
- DWSIM installed at: `C:\Users\Josem\AppData\Local\DWSIM`
- Test simulation file: `C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz`

## Installation

### 1. Create Virtual Environment

From this directory (BOBPROMPTER):

```powershell
# Use py launcher to ensure Python 3.12
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
```

**Important:** The `python` command may not work on this machine as it resolves to the Microsoft Store alias. Always use `py -3.12` or the venv Python directly.

### 2. Install Dependencies

```powershell
pip install -r requirements.txt
```

This installs:
- `pythonnet` - Python.NET for DWSIM automation
- `pywin32` - Windows COM support
- `mcp` - MCP Python SDK

### 3. Verify Installation

Check that pythonnet is installed:

```powershell
.venv\Scripts\python.exe -c "import pythonnet; print(pythonnet.__version__)"
```

## Testing the Bridge (Without MCP)

Before running the MCP server, test that the bridge works:

```powershell
.venv\Scripts\python.exe test_bridge.py
```

Or if venv is activated:

```powershell
.venv\Scripts\python.exe test_bridge.py
```

Or without venv:
```powershell
py -3.12 test_bridge.py
```

Expected output:
- ✓ DWSIM initialized successfully
- ✓ Flowsheet loaded
- ✓ FEED temperature set to 350 K
- ✓ OUTLET temperature calculated to 300 K
- ✓ Results exported to JSON

If this fails, the MCP server won't work either. Check:
1. DWSIM is installed at the correct path
2. The simulation file exists
3. pythonnet and pywin32 are installed

## Running the MCP Server

### Start the Server

```powershell
.venv\Scripts\python.exe dwsim_mcp_server.py
```

The server runs in stdio mode and waits for MCP protocol messages.

### Add to Bob MCP Config

**After creating the venv and installing dependencies**, add this to your Bob MCP configuration file (usually in `.bob/mcp.json` or Bob's settings):

```json
{
  "mcpServers": {
    "dwsim": {
      "command": "C:\\Users\\Josem\\OneDrive\\Escritorio\\BOBPROMPTER\\.venv\\Scripts\\python.exe",
      "args": [
        "C:\\Users\\Josem\\OneDrive\\Escritorio\\BOBPROMPTER\\dwsim_mcp_server.py"
      ],
      "cwd": "C:\\Users\\Josem\\OneDrive\\Escritorio\\BOBPROMPTER",
      "env": {
        "PYTHONPATH": "C:\\Users\\Josem\\OneDrive\\Escritorio\\BOBPROMPTER"
      }
    }
  }
}
```

**Alternative if no venv:** Use the py launcher:

```json
{
  "mcpServers": {
    "dwsim": {
      "command": "py",
      "args": [
        "-3.12",
        "C:\\Users\\Josem\\OneDrive\\Escritorio\\BOBPROMPTER\\dwsim_mcp_server.py"
      ],
      "cwd": "C:\\Users\\Josem\\OneDrive\\Escritorio\\BOBPROMPTER",
      "env": {
        "PYTHONPATH": "C:\\Users\\Josem\\OneDrive\\Escritorio\\BOBPROMPTER"
      }
    }
  }
}
```

**Important:**
- Do NOT use `python` as the command - it resolves to Microsoft Store on this machine
- Use the venv Python path (preferred) or `py -3.12` launcher
- Update paths to match your actual BOBPROMPTER location if different

### Trust Project and Verify Bob MCP

Run Bob Shell from the project root. Running from `C:\Users\Josem` will not load this project's `.bob/mcp.json`.

```powershell
cd "C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER"
```

If Bob Shell fails with `127.0.0.1:9`, clear stale proxy variables:

```powershell
Remove-Item Env:HTTP_PROXY,Env:HTTPS_PROXY,Env:ALL_PROXY,Env:GIT_HTTP_PROXY,Env:GIT_HTTPS_PROXY,Env:http_proxy,Env:https_proxy,Env:all_proxy,Env:git_http_proxy,Env:git_https_proxy -ErrorAction SilentlyContinue
```

Trust the project and check the server:

```powershell
bob --trust --accept-license mcp list
```

Expected:

```text
dwsim ... (stdio) - Connected
```

Non-interactive MCP tool execution needs auto approval. Use a coin cap and restrict tool access to `dwsim`:

```powershell
bob --trust --accept-license --chat-mode ask --approval-mode yolo --max-coins 1 --allowed-mcp-server-names dwsim "Use the dwsim MCP server and call dwsim_get_capabilities. Return only the supported object types."
```

### Direct Bob IDE Create-From-Spec Test

The strongest smoke test is not a capability listing; it is a tiny real flowsheet. In Bob IDE, ask Bob to use the configured `dwsim` MCP server, validate a propane-cooler `FlowsheetSpec`, then call `dwsim_create_flowsheet_from_spec`. A passing test shows Bob IDE tool cards for:

- `dwsim_validate_flowsheet_spec`
- `dwsim_create_flowsheet_from_spec`

Expected generated examples currently include:

- `generated/bob_ide_propane_cooler_smoke_test.dwxmz`
- `generated/methane_ethane_mixer_cooler.dwxmz`

This proves the core route works without the frontend.

## Available MCP Tools

Once configured, Bob can use these tools:

- `dwsim_get_capabilities` - returns server metadata, supported object types, tool names, and known limits.
- `dwsim_get_flowsheet_spec_schema` - returns the FlowsheetSpec JSON Schema owned by the MCP server.
- `dwsim_inspect_object_ports` - safely inspects connector/port metadata for supported DWSIM object types.
- `dwsim_validate_flowsheet_spec` - validates strict FlowsheetSpec JSON before creation.
- `dwsim_create_flowsheet_from_spec` - creates, attempts calculation, saves, and reports a new `.dwxmz` case.
- `dwsim_run_flowsheet_spec_sweep` - creates one generated `.dwxmz` case per swept FlowsheetSpec parameter value and optionally ranks cases by an explicit objective metric.
- `dwsim_format_flowsheet_report` - formats a markdown report from real MCP build output only.
- `dwsim_format_optimization_report` - formats a markdown report from `dwsim_run_flowsheet_spec_sweep` output only.
- `dwsim_initialize` - initializes DWSIM automation.
- `dwsim_load_flowsheet` - loads an existing `.dwxmz` file.
- `dwsim_list_objects` - lists objects in the active flowsheet.
- `dwsim_set_param` - sets supported stream/unit parameters.
- `dwsim_run_simulation` - runs the GUI-style calculation.
- `dwsim_get_stream_results` - reads material stream results.
- `dwsim_get_unit_duty` - reads unit or energy stream duty.
- `dwsim_export_results` - exports results to JSON.
- `dwsim_run_param_sweep` - runs a parameter sweep on an existing template case.
- `dwsim_standard_cooler_demo` - stable canned cooler demo.

## Example Bob Workflow

```
Bob, use the DWSIM MCP server directly. Create a supported FlowsheetSpec for my process request, validate it with dwsim_validate_flowsheet_spec, then create the DWSIM case with dwsim_create_flowsheet_from_spec. Report only returned DWSIM values and the generated .dwxmz path.
```

The intended multi-agent expansion is to split this into Bob IDE or Bob Shell roles that share the same MCP server:

- Designer: convert the user prompt into strict `FlowsheetSpec`.
- Validator: call schema/MCP validation and flag unsupported assumptions.
- Builder: call the DWSIM creation tool and save the case.
- Optimizer/Reporter: run sweeps when available and summarize only tool-returned values.

## Troubleshooting

### "Import pythonnet could not be resolved"
- Make sure you activated the virtual environment
- Run `pip install -r requirements.txt`

### "DWSIM DLLs not found"
- Check that DWSIM is installed at `C:\Users\Josem\AppData\Local\DWSIM`
- Verify the path in `dwsim_bridge.py` DEFAULT_DWSIM_DIR

### "Simulation file not found"
- Check that `cooler_test.dwxmz` exists at the specified path
- Update DEFAULT_SIM_FILE in `dwsim_bridge.py` if needed

### "MCP server not responding"
- Check that the server is running: `.venv\Scripts\python.exe dwsim_mcp_server.py`
- Verify the paths in Bob's MCP config are correct
- Check Bob's logs for MCP connection errors
- Run Bob from the project root, not `C:\Users\Josem`
- Use `bob --trust --accept-license mcp list`

### "Tool is not allowed in non-interactive mode"
- Add `--approval-mode yolo` for CLI smoke tests or backend non-interactive runs
- Keep `--allowed-mcp-server-names dwsim` and `--max-coins` to limit blast radius

### "BFF authentication failed" or "127.0.0.1:9"
- Clear stale proxy environment variables in the terminal before running Bob
- Confirm `bob --trust --accept-license --chat-mode ask "Return only OK"` works

### "Calculation timeout"
- The bridge uses the proven GUI-style calculation from Phase 1
- If it still times out, check the DWSIM simulation file is valid
- Try running `test_bridge.py` to isolate the issue

## Evolution

**Phase 1** (in `C:\dwsim-poc`):
- Proved that Python can automate DWSIM
- Found the working calculation method
- Created test scripts

**Phase 2** (this directory):
- Wraps Phase 1 code into reusable bridge
- Exposes bridge as MCP tools
- Integrates with IBM Bob

**Phase 3.9C** (current):
- Adds from-scratch flowsheet creation from FlowsheetSpec.
- Adds Mixer, ConversionReactor, ShortcutColumn, MCP schema/capability/report tools.
- Verifies direct Bob IDE MCP use for propane cooler and methane/ethane mixer-cooler flowsheets.
- Adds Bob IDE crew planning and from-spec optimization sweep/report tools.
- Adds the local web demo with Bob Live and Fixed Regression Harness modes as a visual/debug harness.
- Keeps DWSIM execution behind MCP.

**Phase 4** (next/current planning):
- See `PHASE_4_BOB_IDE_CREW_AND_OPTIMIZATION_PLAN.md`.
- Paste-ready Bob IDE prompt: `BOB_IDE_CREW_DEMO_PROMPT.md`.
- Primary demo path is Bob IDE calling validation, creation, sweep, and optimization report MCP tools directly.

## Remaining Work

1. Add safe `ShortcutColumn` parameter setters for light/heavy keys, recoveries, and pressures.
2. Add more unit operations beyond the supported object types.
3. Add PFD image export.
4. Expand arbitrary prompt support by exposing more DWSIM operations through MCP.

## Files

- `dwsim_bridge.py` - Core DWSIM automation wrapper
- `dwsim_mcp_server.py` - MCP server implementation
- `dwsim_mcp_http_server.py` - HTTP MCP server implementation
- `dwsim_flowsheet_builder.py` - from-spec flowsheet creation
- `local_dwsim_mcp_client.py` - local stdio MCP client for the backend
- `test_bridge.py` - Bridge test script
- `test_flowsheet_spec_sweep.py` - Phase 4 from-spec sweep/report MCP smoke test
- `requirements.txt` - Python dependencies
- `README_PHASE_2.md` - This file
- `mcp_config_example.json` - Example Bob MCP config

## References

- Phase 1 working script: `C:\dwsim-poc\03_gui_style_solve.py`
- Phase 1 results: `C:\dwsim-poc\results_gui_style.json`
- DWSIM installation: `C:\Users\Josem\AppData\Local\DWSIM`
- MCP Protocol: https://modelcontextprotocol.io/
