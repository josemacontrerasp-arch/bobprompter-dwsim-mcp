# DWSIM Local Agent Workbench - Frontend

Phase 3.9C implementation of the optional local DWSIM visual workbench.

## Overview

This is a serious process-engineering workbench interface for developing, debugging, and recording the local DWSIM agent system. It is **not** the core product claim. The core integration is the `dwsim` MCP server, which Bob IDE can call directly without this frontend.

The UI demonstrates two workbench execution modes:

1. `Bob Live Orchestrator`: the Python backend calls Bob Shell for selected reasoning roles and calls the project `dwsim` MCP server for DWSIM execution.
2. `Fixed Regression Harness`: no Bob thinking; the two proven demo prompts run through DWSIM MCP for fast regression testing.

In both modes, DWSIM creation/validation/reporting crosses the MCP boundary. The backend does not import the DWSIM builder directly for web-demo execution. However, this UI should not be used as the proof that Bob IDE itself initiated MCP calls; that proof comes from Bob IDE tool cards for `dwsim_validate_flowsheet_spec` and `dwsim_create_flowsheet_from_spec`.

## Architecture

- **Backend**: Flask server at `http://127.0.0.1:8899` (see `local_demo_server.py`)
- **Frontend**: Static HTML/CSS/JS (no framework dependencies)
- **Communication**: REST API with JSON responses
- **DWSIM Tool Boundary**: `local_dwsim_mcp_client.py` calls `dwsim_mcp_server.py` over stdio MCP.
- **Bob Live Boundary**: `bob_agent_client.py` calls Bob Shell with `--approval-mode yolo`, `--allowed-mcp-server-names dwsim`, and `--max-coins 5`. It assumes the project was already trusted from your normal PowerShell and does not pass `--trust`.
- **Direct Bob IDE Boundary**: Bob IDE can also call the same `dwsim` MCP server without this frontend. That is the primary runtime path for the hackathon story.

## Files

- `index.html` - Main workbench layout with three-panel design
- `styles.css` - Engineering-focused styling (technical, not SaaS)
- `app.js` - Backend integration and result rendering

## Where This Fits

Use this frontend for:

- Recorded demos that need a visible agent timeline.
- Debugging Bob/deterministic role combinations.
- Inspecting MCP activity and raw JSON responses.
- Regression testing supported flowsheets before asking Bob IDE to call the MCP server directly.

Do not frame it as the only way to use the project. The clean production story is `Bob IDE -> dwsim MCP server -> DWSIM`.

For the final five-video submission, the frontend appears in two supporting clips:

- Reactor from frontend: visual workbench proof for a mixer-cooler-reactor workflow.
- Distillation from frontend: visual workbench proof for ShortcutColumn creation and honest warning reporting.

The Bob IDE clips are the primary proof of the direct MCP integration.

## Prerequisites

1. Backend server must be running:
   ```powershell
   .\.venv\Scripts\python.exe .\local_demo_server.py
   ```

2. Verify backend health:
   ```powershell
   Invoke-RestMethod -Uri http://127.0.0.1:8899/health
   ```

3. For Bob Live mode, Bob Shell must be trusted and connected to the project MCP server:

   ```powershell
   cd "C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER"
   Remove-Item Env:HTTP_PROXY,Env:HTTPS_PROXY,Env:ALL_PROXY,Env:GIT_HTTP_PROXY,Env:GIT_HTTPS_PROXY,Env:http_proxy,Env:https_proxy,Env:all_proxy,Env:git_http_proxy,Env:git_https_proxy -ErrorAction SilentlyContinue
   bob --trust --accept-license mcp list
   ```

   Expected:

   ```text
   dwsim ... (stdio) - Connected
   ```

4. Bob Live MCP smoke test:

   ```powershell
   bob --trust --accept-license --chat-mode ask --approval-mode yolo --max-coins 1 --allowed-mcp-server-names dwsim "Use the dwsim MCP server and call dwsim_get_capabilities. Return only the supported object types."
   ```

## How to Open the Frontend

### Option 1: Direct File Open (Recommended for Local Testing)

Simply open `web_demo/index.html` in your browser:

```powershell
# From project root
start web_demo\index.html
```

Or double-click `index.html` in Windows Explorer.

**Note**: Modern browsers may restrict `fetch()` calls from `file://` URLs. If you see CORS errors, use Option 2.

### Option 2: Local HTTP Server (If CORS Issues Occur)

Serve the frontend through Python's built-in HTTP server:

```powershell
# From project root
.\.venv\Scripts\python.exe -m http.server 8080 -d web_demo
```

Then open in browser:
```
http://127.0.0.1:8080
```

## Usage

1. **Check Backend Status**: The header shows backend status (should be "Online")

2. **Choose Agent Mode**:
   - Bob Live Orchestrator for backend-mediated Bob reasoning and untested prompts within the MCP-supported object types.
   - Fixed Regression Harness for the two sample flowsheets without spending Bob coins.

3. **Enter Prompt**: Use a sample prompt or write your own supported process request.

4. **Run Simulation**: Click "Run Simulation" button

5. **Watch Progress**:
   - Agent timeline shows workflow progress
   - MCP tool names appear per agent
   - Elapsed time updates during execution
   - Process diagram appears when complete

6. **View Results**:
   - Case file path
   - "Open in DWSIM" button for the generated `.dwxmz`
   - Stream properties (temperature, pressure, flow rates, composition)
   - Unit duties (COOLER, REACTOR, etc.)
   - MCP activity table
   - Markdown report
   - Raw JSON response (collapsible)

7. **Reset**: Click "Reset" to clear results and start over

## Supported Workflows

MCP-supported object types:

- `MaterialStream`
- `EnergyStream`
- `Cooler`
- `Mixer`
- `ConversionReactor`
- `ShortcutColumn`

Current sample workflows:

- **H2/CO2 mixer-cooler-reactor**: H2 and CO2 feeds -> mixer -> cooler -> conversion reactor -> methanol/water products.
- **ShortcutColumn distillation**: benzene/toluene feed -> ShortcutColumn -> distillate and bottoms streams. Creates and connects a real DWSIM ShortcutColumn case file. Solved separation still needs safe light/heavy key, recovery, and pressure setter support.

Bob Live can attempt other prompts only when they can be represented with the supported object types and schema. Unsupported requests should return a clear reason instead of inventing results.

Unsupported workflows will show a clear error message.

## Design Principles

### What This UI Is

- A **process-engineering workbench** for DWSIM automation
- A **technical demo/debug harness** for local agent orchestration
- A **desktop-first** interface (responsive but optimized for desktop)
- **Data-driven** - all results come from real DWSIM execution

### What This UI Is NOT

- Not a generic AI chatbot interface
- Not a SaaS marketing landing page
- Not a cloud-based service
- Not using fake/estimated simulation data

### Visual Standards

- **Technical**: Calm, precise, credible engineering tool aesthetic
- **Dense but readable**: Compact panels with clear hierarchy
- **Monospace values**: Case paths, IDs, and numeric values use monospace font
- **Thin borders**: Subtle panel separation, not heavy cards
- **Status badges**: Small, uppercase, color-coded states
- **Tables for data**: Engineering values in structured tables
- **No decorative elements**: No gradient orbs, glassmorphism, or marketing fluff

## Key Features

### Three-Panel Layout

1. **Left Panel**: Prompt input, agent mode selector, run controls
2. **Center Panel**: Workflow diagram and agent timeline
3. **Right Panel**: Simulation results (streams, units, reports)

### Agent Timeline

Shows the main workflow roles:
- Orchestrator
- Designer
- Validator
- Builder Planner (Bob Live mode)
- Builder
- Reporter

Timeline updates from pending -> running -> completed states and shows the MCP tool names, for example:

- `dwsim_get_capabilities`
- `dwsim_get_flowsheet_spec_schema`
- `dwsim_inspect_object_ports`
- `dwsim_validate_flowsheet_spec`
- `dwsim_create_flowsheet_from_spec`
- `dwsim_run_flowsheet_spec_sweep`
- `dwsim_format_flowsheet_report`
- `dwsim_format_optimization_report`

### Workflow Diagram

ASCII-art process diagram showing:
- Feed streams (H2_FEED, CO2_FEED)
- Unit operations (MIXER, COOLER, REACTOR)
- Product streams (OUTLET_VAPOR, OUTLET_LIQUID)
- Energy streams (QCOOLER)
- Distillation streams (FEED, DISTILLATE, BOTTOMS)
- ShortcutColumn unit (COLUMN)

### Result Highlighting

Automatically highlights important values:
- `COOLED.temperature_K` (should be ~300 K for demo)
- `OUTLET_VAPOR.composition_mole_frac.Methanol` (product)
- `OUTLET_VAPOR.composition_mole_frac.Water` (product)
- Unit duties (COOLER, QCOOLER, REACTOR)

## Testing Checklist

- [ ] Backend status shows "Online"
- [ ] Bob Provider shows CLI installed
- [ ] H2/CO2 sample prompt succeeds in Fixed Regression Harness mode
- [ ] ShortcutColumn sample prompt succeeds in Fixed Regression Harness mode
- [ ] Bob Live mode succeeds after `bob mcp list` shows `dwsim` connected
- [ ] Agent timeline shows MCP tool names
- [ ] MCP Activity table lists each tool call
- [ ] Open in DWSIM button launches the generated `.dwxmz`
- [ ] Case file path appears in results
- [ ] COOLED stream temperature is about 300 K
- [ ] OUTLET_VAPOR contains nonzero Methanol
- [ ] OUTLET_VAPOR contains nonzero Water
- [ ] Unit duties are displayed
- [ ] Unsupported prompt shows clear error
- [ ] No text overlaps at mobile width
- [ ] Page looks like engineering workbench, not AI chatbot

## Troubleshooting

### Backend Status Shows "Offline"

1. Check if backend server is running:
   ```powershell
   Get-Process -Name python | Where-Object { $_.CommandLine -like "*local_demo_server.py*" }
   ```

2. Start backend if not running:
   ```powershell
   .\.venv\Scripts\python.exe .\local_demo_server.py
   ```

3. Verify health endpoint:
   ```powershell
   Invoke-RestMethod -Uri http://127.0.0.1:8899/health
   ```

### CORS Errors in Browser Console

Use Option 2 (HTTP server) instead of opening `index.html` directly.

### Simulation Takes Long Time

DWSIM flowsheet creation can take 30-60 seconds. The elapsed timer shows progress. This is normal for real DWSIM execution.

### "Unsupported Workflow" Error

Fixed Regression Harness only supports the two sample routes. Use Bob Live for other prompts, and keep them within the MCP-supported object types.

### Bob Live MCP Tool Is Blocked

If terminal output says a tool is not allowed in non-interactive mode, include:

```powershell
--approval-mode yolo --allowed-mcp-server-names dwsim --max-coins 1
```

The backend already uses that pattern with a 5-coin cap.

### Bob Shell Shows No MCP Servers

Run Bob from the project root:

```powershell
cd "C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER"
bob --trust --accept-license mcp list
```

Running `bob mcp list` from `C:\Users\Josem` can show no project MCP servers.

### Bob Shell Fails With 127.0.0.1:9

Clear stale proxy variables:

```powershell
Remove-Item Env:HTTP_PROXY,Env:HTTPS_PROXY,Env:ALL_PROXY,Env:GIT_HTTP_PROXY,Env:GIT_HTTPS_PROXY,Env:http_proxy,Env:https_proxy,Env:all_proxy,Env:git_http_proxy,Env:git_https_proxy -ErrorAction SilentlyContinue
```

## Future Enhancements

Phase 3.9D (future):
- Server-Sent Events for real-time progress
- Async task execution
- Run history
- Case file download/export management
- Demo video recording

Phase 3.9E (future):
- Safe ShortcutColumn parameter setters
- Rigorous DistillationColumn support
- More MCP tools for broader random-prompt coverage
- Additional supported DWSIM unit operations

## Related Files

- `../local_demo_server.py` - Backend Flask server
- `../local_bob_orchestrator.py` - Bob Live multi-agent workflow
- `../bob_agent_client.py` - Bob Shell subprocess client
- `../local_dwsim_mcp_client.py` - Local stdio MCP client
- `../local_intent_adapter.py` - Fixed regression prompt adapter
- `../dwsim_flowsheet_builder.py` - DWSIM automation behind MCP tools
- `../dwsim_mcp_server.py` - Local stdio MCP server
- `../test_local_demo_server.py` - Backend test suite
- `../PHASE_3_9B_FRONTEND_PLAN.md` - Implementation plan
- `../.bob/skills/dwsim-demo-ui-designer/SKILL.md` - UI design guidelines
