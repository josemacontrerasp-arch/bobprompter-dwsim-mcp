# Phase 3 Plan - watsonx Orchestrate Multi-Agent DWSIM System

## What This File Does

This is the Phase 3 handoff plan for moving from a working local DWSIM MCP server to a watsonx Orchestrate multi-agent system.

Phase 2.5 proved the local simulation tool layer:

```text
Bob -> MCP server -> Python bridge -> DWSIM -> simulation -> results
```

Phase 3 adds a multi-agent layer:

```text
User -> Orchestrator -> Validator / Designer / Optimizer / Reporter -> DWSIM MCP tools
```

The first Phase 3 demo should be template-based. Use existing `.dwxmz` files before attempting from-scratch flowsheet creation.

## Current Proven Assets

Workspace:

```text
C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER
```

DWSIM case:

```text
C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz
```

Working local MCP implementation:

- `dwsim_bridge.py`
- `dwsim_mcp_server.py`
- `test_bridge.py`
- `test_bridge_results.json`
- `mcp_config_example.json`

Working MCP tools:

- `dwsim_initialize`
- `dwsim_load_flowsheet`
- `dwsim_list_objects`
- `dwsim_set_param`
- `dwsim_run_simulation`
- `dwsim_get_stream_results`
- `dwsim_get_unit_duty`
- `dwsim_export_results`
- `dwsim_run_param_sweep`

Phase 2.5 test status:

- Bridge syntax checks passed.
- Core DWSIM run passed.
- Pressure and mass-flow setters passed.
- Parameter sweep passed for `COOLER.outlet_temperature_K = [290, 300, 310]`.
- Reporter-ready JSON export writes to the BOBPROMPTER workspace.

## Phase 3 Goal

Build a watsonx Orchestrate agent system that can:

1. Accept a user process-simulation request.
2. Validate whether the selected DWSIM template can support it.
3. Suggest reasonable design choices or parameter ranges.
4. Run optimization sweeps through the DWSIM MCP server.
5. Produce a Markdown report with stream results, unit duty, sweep table, and recommended settings.

## Critical Deployment Reality Check

The current DWSIM MCP server depends on:

- Windows
- local DWSIM installation
- Python.NET
- DWSIM .NET DLLs
- `cooler_test.dwxmz`

That means the cloud watsonx Orchestrate runtime probably cannot run the current local stdio server directly unless DWSIM and the required Windows/.NET stack are available in that runtime.

For Phase 3, do not assume the cloud can run:

```text
C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER\.venv\Scripts\python.exe dwsim_mcp_server.py
```

The first Phase 3 task is an MCP connectivity spike.

## MCP Connectivity Options

### Option A - Local Developer Edition / Local Toolkit Spike

Use this only if watsonx Orchestrate Developer Edition or the active ADK environment can execute the MCP server on the same Windows machine where DWSIM is installed.

Possible command shape:

```powershell
orchestrate toolkits add --kind mcp `
  --name dwsim `
  --description "DWSIM process simulation tools" `
  --package-root C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER `
  --command "C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER\.venv\Scripts\python.exe dwsim_mcp_server.py" `
  --tools "*"
```

Risk:

- ADK local MCP toolkit import may package and run the server in an Orchestrate-managed runtime where DWSIM is not installed.
- If that happens, this option is not viable for DWSIM.

### Option B - Remote MCP Endpoint From Windows Host

This is the recommended Phase 3 architecture if using cloud Orchestrate.

Run the DWSIM automation on the Windows machine and expose the MCP server through a remote transport that watsonx Orchestrate can reach.

Required work:

1. Add or wrap the current stdio MCP server with `streamable_http` or SSE transport.
2. Bind it to a local port.
3. Secure it for demo use.
4. Import it into watsonx Orchestrate as a remote MCP toolkit.

Candidate import command shape:

```powershell
orchestrate toolkits add --kind mcp `
  --name dwsim `
  --description "DWSIM process simulation tools hosted on the Windows simulation workstation" `
  --url "https://<public-or-tunnel-url>/mcp" `
  --transport "streamable_http" `
  --tools "*"
```

Risk:

- You need a reachable HTTPS endpoint or approved tunnel.
- You need to keep the Windows DWSIM machine awake during the demo.
- Remote MCP import validates schemas, but it does not prove each DWSIM tool executes correctly. Run execution tests after import.

### Option C - Cloud-Friendly Thin Wrapper

If remote MCP is blocked, keep the Orchestrate agents in cloud but make DWSIM execution a separate job service:

```text
Orchestrate tool -> HTTP API -> Windows DWSIM worker -> JSON result
```

This is no longer pure MCP, but it preserves the demo.

## Recommended Phase 3 Path

Use this order:

1. Keep the DWSIM MCP server unchanged as the trusted local tool layer.
2. Create `PHASE_3_WATSONX_ORCHESTRATE_PLAN.md` as the plan artifact.
3. Run a connectivity spike:
   - Try local MCP toolkit import if using local Developer Edition.
   - If cloud Orchestrate is the target, create a remote MCP wrapper or gateway.
4. Import the DWSIM MCP tools into watsonx Orchestrate as toolkit `dwsim`.
5. Confirm tool names after import with:

```powershell
orchestrate tools list
```

Expected naming convention after toolkit import:

```text
dwsim:dwsim_initialize
dwsim:dwsim_load_flowsheet
dwsim:dwsim_list_objects
dwsim:dwsim_set_param
dwsim:dwsim_run_simulation
dwsim:dwsim_get_stream_results
dwsim:dwsim_get_unit_duty
dwsim:dwsim_export_results
dwsim:dwsim_run_param_sweep
```

6. Create and import four specialist agents.
7. Create and import one orchestrator agent with the specialists as collaborators.
8. Test the minimal cooler optimization workflow.

## Agent System

### 1. Orchestrator

Purpose:

Coordinate the full workflow and decide which specialist acts next.

Inputs:

- User goal.
- Selected template file or default case.
- Constraints such as target outlet temperature, energy minimization, pressure limits, or mass-flow range.

Outputs:

- Final user-facing answer.
- Delegated tasks to specialists.
- Workflow state.

Collaborators:

- `dwsim_validator`
- `dwsim_designer`
- `dwsim_optimizer`
- `dwsim_reporter`

Tools:

- None directly for first pass, or read-only DWSIM tools if needed.
- Prefer delegating simulation calls to specialists.

Decision rules:

- Always validate the case before optimization.
- Ask clarifying questions if Validator returns missing information.
- Use Designer before Optimizer if the user asks for design recommendations.
- Use Optimizer when numeric sweeps or tradeoffs are needed.
- Use Reporter at the end.

### 2. Validator

Purpose:

Check whether the selected template and requested simulation are ready to run.

Inputs:

- Case file path.
- User target.
- Required objects or expected template type.

Tools:

- `dwsim:dwsim_initialize`
- `dwsim:dwsim_load_flowsheet`
- `dwsim:dwsim_list_objects`
- `dwsim:dwsim_get_stream_results`
- `dwsim:dwsim_get_unit_duty`

Outputs:

```json
{
  "status": "ready_to_simulate",
  "case_file": "...",
  "objects_found": {},
  "missing_items": [],
  "clarifying_questions": [],
  "warnings": []
}
```

Checklist:

- DWSIM initializes.
- Case file loads.
- Required objects exist.
- For the cooler template, required objects are `FEED`, `COOLER`, `OUTLET`, `QCOOLER`.
- Stream values can be read.
- Unit duty can be read or is explicitly unavailable.
- User target maps to supported parameters.

Template-first limitations:

- Validator should not demand from-scratch flowsheet support.
- Validator should return clarifying questions if the user asks for a flowsheet that no current template can represent.

### 3. Designer

Purpose:

Translate the user's chemical/process goal into a sensible template choice, parameter range, and simulation strategy.

Inputs:

- User goal.
- Validator output.
- Available templates.
- Current stream and unit results.

Tools:

- Optional read-only tools:
  - `dwsim:dwsim_get_stream_results`
  - `dwsim:dwsim_get_unit_duty`

Outputs:

```json
{
  "recommended_template": "cooler_test.dwxmz",
  "design_rationale": "...",
  "parameters_to_sweep": [
    {
      "unit": "COOLER",
      "param": "outlet_temperature_K",
      "values": [290, 295, 300, 305, 310]
    }
  ],
  "constraints": [],
  "warnings": []
}
```

Reasoning-heavy tasks:

- Choose between template options.
- Suggest thermo package or unit-operation changes when supported later.
- Explain when a user's sketch is incompatible with the available template.
- Suggest a sweep range that is physically meaningful.

Model note:

- Start with `watsonx/ibm/granite-3-8b-instruct` for cost control.
- Consider a larger model only for Designer if design recommendations become weak.

### 4. Optimizer

Purpose:

Run numeric sweeps through the DWSIM MCP server and identify a recommended operating point.

Inputs:

- Validated case file.
- Designer sweep proposal.
- Objective and constraints.

Tools:

- `dwsim:dwsim_initialize`
- `dwsim:dwsim_load_flowsheet`
- `dwsim:dwsim_set_param`
- `dwsim:dwsim_run_simulation`
- `dwsim:dwsim_get_stream_results`
- `dwsim:dwsim_get_unit_duty`
- `dwsim:dwsim_run_param_sweep`

Primary tool:

```text
dwsim:dwsim_run_param_sweep
```

Outputs:

```json
{
  "objective": "minimize_energy_subject_to_target",
  "sweep": {},
  "runs": [],
  "recommended_case": {},
  "pareto_notes": [],
  "warnings": [],
  "errors": []
}
```

First demo objective:

For the cooler template, keep it simple:

- Sweep outlet target temperature.
- Report duty and outlet temperature.
- Pick the case closest to the user's requested target.
- If target is fixed, minimize absolute deviation from the target first, then report duty.

Important:

- Do not claim global optimum from a tiny sweep.
- Call it a parameter sweep or screening study.

### 5. Reporter

Purpose:

Turn validated results, design rationale, and optimization output into a user-facing deliverable.

Inputs:

- Validator output.
- Designer output.
- Optimizer output.
- Exported JSON from DWSIM.

Tools:

- `dwsim:dwsim_export_results`
- Optional:
  - `dwsim:dwsim_get_stream_results`
  - `dwsim:dwsim_get_unit_duty`

Outputs:

- Markdown report by default.
- Optional later LaTeX report.

Report sections:

1. Executive summary.
2. Template/case used.
3. User target.
4. Validation status.
5. Parameter changes.
6. Stream results table.
7. Unit duty table.
8. Sweep results table.
9. Recommended operating point.
10. Limitations and next steps.

Do not claim a PFD image exists until `export_pfd_image` is implemented.

## Minimal Demo Workflow

User prompt:

```text
Use the cooler template to find outlet temperature settings around 300 K and report cooler duty. Keep the feed at 350 K and 1 kg/s.
```

Workflow:

1. Orchestrator receives the request.
2. Orchestrator asks Validator to validate:

```text
C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz
```

3. Validator loads the case and checks objects.
4. Validator returns `ready_to_simulate`.
5. Orchestrator asks Designer for sweep values.
6. Designer returns:

```json
{
  "unit": "COOLER",
  "param": "outlet_temperature_K",
  "values": [290, 295, 300, 305, 310]
}
```

7. Orchestrator asks Optimizer to run the sweep.
8. Optimizer calls `dwsim:dwsim_run_param_sweep`.
9. Optimizer recommends the case closest to 300 K and reports duty.
10. Orchestrator asks Reporter to write Markdown.
11. Reporter calls `dwsim:dwsim_export_results`.
12. Reporter returns final report.

Expected demo result:

- The system validates the existing cooler template.
- It runs a real DWSIM-backed parameter sweep.
- It produces a clear Markdown report with stream and duty results.

## YAML Agent Skeletons

These are starting skeletons, not final imports. After importing the DWSIM toolkit, run `orchestrate tools list` and adjust tool names if ADK reports different names.

### `orchestrate/agents/dwsim_validator.agent.yaml`

```yaml
spec_version: v1
kind: native
name: dwsim_validator
llm: watsonx/ibm/granite-3-8b-instruct
style: react
hide_reasoning: true
memory_enabled: false
description: |
  Validates whether a DWSIM template case is ready for simulation.
instructions: |
  You validate DWSIM template-based simulations before any optimization is attempted.
  Use DWSIM tools to initialize the environment, load the case, list objects, and read basic stream/unit results.
  Return either ready_to_simulate or a concise list of missing items and clarifying questions.
  For the cooler template, require FEED, COOLER, OUTLET, and QCOOLER.
  Do not invent tools or assume from-scratch flowsheet creation exists.
tools:
  - dwsim:dwsim_initialize
  - dwsim:dwsim_load_flowsheet
  - dwsim:dwsim_list_objects
  - dwsim:dwsim_get_stream_results
  - dwsim:dwsim_get_unit_duty
collaborators: []
restrictions: editable
```

### `orchestrate/agents/dwsim_designer.agent.yaml`

```yaml
spec_version: v1
kind: native
name: dwsim_designer
llm: watsonx/ibm/granite-3-8b-instruct
style: default
hide_reasoning: true
memory_enabled: false
description: |
  Suggests template choices, parameter ranges, and process-design changes for DWSIM studies.
instructions: |
  You translate user process goals into practical template-based simulation plans.
  Recommend a template, parameters to vary, ranges to sweep, and constraints to respect.
  Be explicit when the requested process cannot be represented by the available template.
  For the first demo, prefer the cooler template and sweep COOLER.outlet_temperature_K.
  Do not claim create_flowsheet, add_unit_op, connect_streams, or export_pfd_image are available.
tools:
  - dwsim:dwsim_get_stream_results
  - dwsim:dwsim_get_unit_duty
collaborators: []
restrictions: editable
```

### `orchestrate/agents/dwsim_optimizer.agent.yaml`

```yaml
spec_version: v1
kind: native
name: dwsim_optimizer
llm: watsonx/ibm/granite-3-8b-instruct
style: react
hide_reasoning: true
memory_enabled: false
description: |
  Runs DWSIM-backed parameter sweeps and recommends operating points.
instructions: |
  You run numeric studies through the DWSIM MCP tools.
  Prefer dwsim_run_param_sweep for one-parameter studies.
  Return all sweep cases, objective values, recommended case, and warnings.
  Do not call a screening sweep a global optimum.
  Stop and report errors if the DWSIM tool returns success false.
tools:
  - dwsim:dwsim_initialize
  - dwsim:dwsim_load_flowsheet
  - dwsim:dwsim_set_param
  - dwsim:dwsim_run_simulation
  - dwsim:dwsim_get_stream_results
  - dwsim:dwsim_get_unit_duty
  - dwsim:dwsim_run_param_sweep
collaborators: []
restrictions: editable
```

### `orchestrate/agents/dwsim_reporter.agent.yaml`

```yaml
spec_version: v1
kind: native
name: dwsim_reporter
llm: watsonx/ibm/granite-3-8b-instruct
style: default
hide_reasoning: true
memory_enabled: false
description: |
  Writes Markdown reports from DWSIM validation, design, optimization, and export data.
instructions: |
  You produce concise engineering reports in Markdown.
  Include case file, parameter changes, stream table, unit duty table, sweep table, recommended setting, and limitations.
  Use dwsim_export_results when an updated JSON snapshot is needed.
  Do not mention a PFD image unless a real image export is available.
tools:
  - dwsim:dwsim_export_results
  - dwsim:dwsim_get_stream_results
  - dwsim:dwsim_get_unit_duty
collaborators: []
restrictions: editable
```

### `orchestrate/agents/dwsim_orchestrator.agent.yaml`

```yaml
spec_version: v1
kind: native
name: dwsim_orchestrator
llm: watsonx/ibm/granite-3-8b-instruct
style: planner
hide_reasoning: true
memory_enabled: true
description: |
  Coordinates DWSIM validation, design, optimization, and reporting agents.
instructions: |
  You coordinate the DWSIM multi-agent workflow.
  First ask Validator to check the selected template.
  If validation fails, ask the user concise clarifying questions.
  If validation passes, ask Designer for parameter ranges.
  Ask Optimizer to run the selected sweep.
  Ask Reporter to produce the final Markdown report.
  Keep the workflow template-based until from-scratch flowsheet tools are implemented.
  Do not directly promise unsupported tools such as create_flowsheet, add_unit_op, connect_streams, or export_pfd_image.
tools: []
collaborators:
  - dwsim_validator
  - dwsim_designer
  - dwsim_optimizer
  - dwsim_reporter
restrictions: editable
starter_prompts:
  prompts:
    - id: cooler_sweep_demo
      title: Cooler Sweep
      subtitle: Optimize the cooler template around 300 K.
      prompt: "Use the cooler template to sweep outlet temperature around 300 K, report duty, and recommend the best setting."
```

## Toolkit Import Drafts

### Remote MCP Toolkit Draft

Use this if you expose the Windows DWSIM MCP server over HTTP.

`orchestrate/toolkits/dwsim_remote_mcp.yaml`:

```yaml
spec_version: v1
kind: mcp
name: dwsim
transport: streamable_http
server_url: https://REPLACE_WITH_DWSIM_MCP_HOST/mcp
tools:
  - "*"
connections: []
```

Import:

```powershell
orchestrate toolkits import -f orchestrate\toolkits\dwsim_remote_mcp.yaml
```

### Local MCP Toolkit Draft

Use this only for a local environment that can run DWSIM on the same Windows machine.

`orchestrate/toolkits/dwsim_local_mcp.yaml`:

```yaml
spec_version: v1
kind: mcp
name: dwsim
command: "C:\\Users\\Josem\\OneDrive\\Escritorio\\BOBPROMPTER\\.venv\\Scripts\\python.exe dwsim_mcp_server.py"
env: []
tools:
  - "*"
connections: []
package_root: .
```

Import:

```powershell
orchestrate toolkits import -f orchestrate\toolkits\dwsim_local_mcp.yaml
```

If this fails because DWSIM is unavailable in the execution runtime, switch to the remote MCP endpoint path.

## ADK Setup Checklist

Install ADK in a separate environment from the DWSIM runtime if possible:

```powershell
py -3.12 -m venv .venv_wxo
.\.venv_wxo\Scripts\python.exe -m pip install --upgrade pip
.\.venv_wxo\Scripts\python.exe -m pip install --upgrade ibm-watsonx-orchestrate
```

Connect to the watsonx Orchestrate environment:

```powershell
orchestrate env add <environment-name> -u <service-instance-url> --type ibm_iam --activate
orchestrate env activate <environment-name>
```

Then import toolkits and agents:

```powershell
orchestrate toolkits import -f orchestrate\toolkits\dwsim_remote_mcp.yaml
orchestrate tools list

orchestrate agents import -f orchestrate\agents\dwsim_validator.agent.yaml
orchestrate agents import -f orchestrate\agents\dwsim_designer.agent.yaml
orchestrate agents import -f orchestrate\agents\dwsim_optimizer.agent.yaml
orchestrate agents import -f orchestrate\agents\dwsim_reporter.agent.yaml
orchestrate agents import -f orchestrate\agents\dwsim_orchestrator.agent.yaml
```

Deploy only after local/draft tests pass:

```powershell
orchestrate agents deploy --name dwsim_orchestrator
```

## Phase 3 Validation Checklist Before Spending Cloud Credit

Do these locally first:

1. Confirm DWSIM bridge still passes:

```powershell
.\.venv\Scripts\python.exe test_bridge.py
```

2. Confirm the MCP server exposes 9 tools to Bob.
3. Confirm `dwsim_run_param_sweep` works through Bob.
4. Decide local toolkit vs remote MCP endpoint.
5. If remote MCP, confirm the endpoint can list tools from another process.
6. Confirm no private secrets are hardcoded in YAML.
7. Confirm agent YAML imports in draft.
8. Confirm `orchestrate tools list` shows imported DWSIM tools.
9. Confirm Validator can load and validate `cooler_test.dwxmz`.
10. Confirm Optimizer can run a three-point sweep.
11. Confirm Reporter can produce Markdown from exported JSON.

Only then run the full Orchestrator demo.

## First Phase 3 Demo Script

User asks the orchestrator:

```text
Use the DWSIM cooler template. Feed is 350 K and 1 kg/s. Sweep cooler outlet target temperatures at 290, 295, 300, 305, and 310 K. Report the outlet stream, cooler duty, and recommend the setting closest to 300 K.
```

Expected final report:

- Uses `cooler_test.dwxmz`.
- Confirms required objects.
- Shows sweep table.
- Selects 300 K as closest target.
- Reports duty.
- States this is template-based and not a full flowsheet design yet.

## Future Work After Phase 3 Demo

From-scratch flowsheet tools:

- `create_flowsheet(compounds, thermo_package)`
- `add_unit_op(type, name, params)`
- `connect_streams(from, to)`

Reporter improvements:

- `export_pfd_image()`
- Markdown to LaTeX export.
- Better mass balance table formatting.
- Include sweep history in exported JSON when the Reporter needs optimizer provenance.

Optimizer improvements:

- Multi-parameter sweeps.
- Constraint handling.
- Pareto front generation.
- Surrogate optimization from your EURECHA workflow.

Designer improvements:

- Template library selection.
- Thermo package recommendations.
- Unit operation substitution recommendations.

## Done When

Phase 3 is done when:

- DWSIM tools are available in watsonx Orchestrate as a toolkit.
- Validator, Designer, Optimizer, Reporter, and Orchestrator agents import successfully.
- The Orchestrator can run the cooler-template workflow.
- The Optimizer performs a real DWSIM-backed sweep.
- The Reporter produces a useful Markdown report.
- Limitations are clearly stated: template-based only, no from-scratch flowsheet creation yet, no PFD image export yet.

## Prompt To Give Bob Next

```text
Read AGENTS.md, PHASE_3_WATSONX_ORCHESTRATE_PLAN.md, PHASE_2_5_SUMMARY.md, dwsim_mcp_server.py, and mcp_config_example.json.

Create the Phase 3 watsonx Orchestrate file scaffold only. Do not change DWSIM bridge code.

Create:
- orchestrate/agents/dwsim_validator.agent.yaml
- orchestrate/agents/dwsim_designer.agent.yaml
- orchestrate/agents/dwsim_optimizer.agent.yaml
- orchestrate/agents/dwsim_reporter.agent.yaml
- orchestrate/agents/dwsim_orchestrator.agent.yaml
- orchestrate/toolkits/dwsim_remote_mcp.yaml
- orchestrate/toolkits/dwsim_local_mcp.yaml
- orchestrate/README.md

Use the YAML skeletons and checklist in PHASE_3_WATSONX_ORCHESTRATE_PLAN.md.
Do not spend cloud credit or run orchestrate import commands yet.
After creating files, summarize what was created and what values still need to be replaced.
```

## Sources Checked

- IBM watsonx Orchestrate ADK native agents: https://developer.watson-orchestrate.ibm.com/agents/build_agent
- IBM watsonx Orchestrate ADK install and environment setup: https://developer.watson-orchestrate.ibm.com/getting_started/installing
- IBM watsonx Orchestrate importing agents: https://developer.watson-orchestrate.ibm.com/agents/import_agent
- IBM watsonx Orchestrate local MCP toolkits: https://developer.watson-orchestrate.ibm.com/tools/toolkits/local_mcp_toolkits
- IBM watsonx Orchestrate remote MCP toolkits: https://developer.watson-orchestrate.ibm.com/tools/toolkits/remote_mcp_toolkits
- IBM watsonx Orchestrate toolkit overview: https://developer.watson-orchestrate.ibm.com/tools/toolkits/overview

