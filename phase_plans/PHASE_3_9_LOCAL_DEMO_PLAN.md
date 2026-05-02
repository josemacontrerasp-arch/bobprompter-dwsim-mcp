# Phase 3.9 Plan - Fully Local DWSIM Agent Demo

Date: 2026-05-02

## Decision

Stop spending demo energy on watsonx Orchestrate for this milestone.

The local DWSIM builder is already the valuable part:

- Local MCP server works.
- From-scratch cooler creation works.
- Mixer creation works.
- Conversion reactor creation works.
- The H2/CO2 to methanol case creates a real `.dwxmz` file and produces methanol/water in the vapor outlet.

The next demo should be fully local:

```text
Browser frontend -> local backend/orchestrator -> local DWSIM builder/MCP -> generated .dwxmz + results
```

Watson agents can remain an optional future integration, not the critical demo path.

## Goal

Build a local webpage demo where the user enters a natural-language process request, Bob acts as the local AI process-design agent, the backend validates Bob's structured output, and the user sees the final DWSIM result.

The product goal is general:

```text
Natural-language prompt -> Bob intent/spec adapter -> validated FlowsheetSpec -> DWSIM builder -> report
```

The H2/CO2 reactor case is only the first proven demo/regression workflow. It should not be hardcoded into the route as the whole product.

Target demo request:

```text
Build H2 and CO2 feeds, mix them, cool the mixed stream to 300 K, then send it to a conversion reactor that converts CO2 and H2 to methanol and water. Use Peng-Robinson, 0.5 kg/s H2, 0.5 kg/s CO2, 350 K, 1 atm, and 10% CO2 conversion. Report the created case file, outlet conditions, and duties.
```

Expected result:

- Created `.dwxmz` case file in `generated/`.
- `COOLED` stream at about `300 K`.
- `OUTLET_VAPOR` contains nonzero `Methanol` and `Water`.
- `COOLER` duty is reported.
- `QCOOLER` duty is reported.
- `REACTOR` duty is reported.

## Important Constraint

Do not fake the simulation.

The frontend may show animated agent progress, but the final case file and result values must come from the real local DWSIM builder.

## Recommended Architecture

### 1. Frontend

Build a local web UI, not a Watson page.

Recommended route:

```text
web_demo/
  index.html
  app.js
  styles.css
```

The first screen should be the working demo UI:

- Agent/workflow selector.
- Prompt input.
- Run button.
- Agent timeline.
- Live status log.
- Result panel.
- Case file path.
- Stream result table.
- Duty result table.

Suggested visible agents:

- Bob Orchestrator
- Designer
- Validator
- Builder
- Reporter

These are local demo roles. They do not need to be watsonx agents.

### 2. Local Backend

Build a small local HTTP backend:

```text
local_demo_server.py
```

It should expose:

```text
GET  /health
POST /api/run-demo
GET  /api/runs/{run_id}
GET  /api/runs/{run_id}/events
```

Simpler first version:

```text
POST /api/run-demo
```

returns the whole run result after completion.

Better demo version:

```text
POST /api/run-demo
```

starts the run, and:

```text
GET /api/runs/{run_id}/events
```

streams agent status events with Server-Sent Events.

### 3. Bob Intent/Spec Adapter

Bob is the intended AI brain of the local demo, but the browser should not call Bob directly.

The backend should own the adapter boundary:

```text
interpret_prompt(prompt) -> {
  "success": true,
  "workflow": "...",
  "spec": {...},
  "questions": [],
  "warnings": []
}
```

If Bob can be called non-interactively and can return structured output, the adapter can call Bob.

If Bob cannot be called reliably from code yet, use a deterministic placeholder adapter with the same interface:

- Detect currently supported workflow intents.
- Return a strict `FlowsheetSpec`.
- Return clear unsupported-workflow errors when the prompt is outside local builder support.
- Keep the adapter replaceable so Bob can be plugged in later without rewriting the backend or frontend.

Do not let Bob's raw text go directly to DWSIM.

Always run:

```text
Bob/fallback spec -> FlowsheetBuilder.validate_spec -> FlowsheetBuilder.create_flowsheet_from_spec
```

### 4. Local Agent Runtime

Implement the local roles as Python functions around the adapter and builder.

Recommended first implementation:

```text
local_agents/
  orchestrator.py
  designer.py
  validator.py
  builder.py
  reporter.py
```

Role responsibilities:

#### Orchestrator

- Receives the user prompt.
- Calls the Bob intent/spec adapter.
- Selects a supported workflow or returns clear questions/errors.
- Emits timeline events.
- Calls Designer, Validator, Builder, Reporter in order.

#### Designer

- Produces or normalizes a strict `FlowsheetSpec` from the adapter result.
- For the first supported regression workflow, H2/CO2 reactor can use a deterministic template.
- Do not let an LLM invent DWSIM ports or object shapes at runtime.

#### Validator

- Calls `FlowsheetBuilder.validate_spec`.
- Returns normalized spec, warnings, and errors.
- Stops the run if validation fails.

#### Builder

- Calls `FlowsheetBuilder.create_flowsheet_from_spec`.
- Creates the real DWSIM case.
- Returns case file path, stream results, unit duties, warnings, and errors.

#### Reporter

- Turns raw builder output into a concise Markdown/JSON report.
- Uses only returned values.
- Does not estimate missing values.

## Bob's Role

Use Bob as the local AI process-design agent only behind a backend adapter.

Recommended:

```text
User/browser -> local backend -> Bob intent/spec adapter -> validator -> DWSIM builder
```

Bob can also help write and modify the local backend/frontend files during development, but that is separate from the demo runtime.

Optional later:

```text
User/browser -> local backend -> Bob CLI/API adapter -> validator -> DWSIM builder
```

Only call Bob from the backend if there is a stable local way to call Bob non-interactively and capture structured output. Do not block the demo on this; use the placeholder adapter first if needed.

## Why Not Call Bob Directly From The Browser

Do not call Bob directly from frontend JavaScript.

Reasons:

- Browser code should not hold credentials or local execution permissions.
- Bob/CLI execution may be slow or interactive.
- The frontend needs stable structured events.
- The backend should own filesystem and DWSIM access.

Use the browser only as the visual control surface.

## Data Contracts

### Run Request

```json
{
  "agent": "orchestrator",
  "prompt": "Build H2 and CO2 feeds...",
  "workflow": "h2_co2_conversion_reactor"
}
```

### Agent Event

```json
{
  "run_id": "20260502-001",
  "agent": "Designer",
  "status": "completed",
  "message": "Created FlowsheetSpec with 10 objects and 9 connections.",
  "data": {}
}
```

### Final Result

```json
{
  "success": true,
  "case_file": "C:\\Users\\Josem\\OneDrive\\Escritorio\\BOBPROMPTER\\generated\\h2_co2_conversion_reactor_demo.dwxmz",
  "streams": {
    "COOLED": {},
    "OUTLET_VAPOR": {},
    "OUTLET_LIQUID": {}
  },
  "units": {
    "COOLER": {},
    "QCOOLER": {},
    "REACTOR": {}
  },
  "warnings": [],
  "errors": []
}
```

## Demo UX

The page should show:

1. User selects `Orchestrator`.
2. User enters the H2/CO2 reactor prompt.
3. Timeline starts:
   - Orchestrator: selected supported H2/CO2 reactor workflow.
   - Designer: generated strict FlowsheetSpec.
   - Validator: validated spec.
   - Builder: created and solved DWSIM case.
   - Reporter: summarized results.
4. Final panel shows:
   - Created case file.
   - COOLED stream table.
   - OUTLET_VAPOR stream table.
   - OUTLET_LIQUID stream table.
   - Duty table.
   - Warnings.

## Implementation Phases

### Phase 3.9A - Local Runtime Skeleton

- Create `local_demo_server.py`.
- Create the Bob intent/spec adapter interface.
- Create deterministic local agent functions around the adapter.
- Support the H2/CO2 reactor workflow as the first proven workflow.
- Keep the route generic: it accepts natural-language prompts and routes through `interpret_prompt(prompt)`.
- Return JSON only.
- Verify the backend can create the real `.dwxmz` case.

Done when:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8899/api/run-demo -Body ...
```

returns a successful case file and nonzero methanol/water in `OUTLET_VAPOR`.

### Phase 3.9B - Frontend

- Create a local webpage.
- Add agent selector.
- Add prompt box.
- Add run button.
- Render agent timeline.
- Render final results.

Done when:

- User can run the H2/CO2 demo from the browser.
- The browser displays the real DWSIM output.

### Phase 3.9C - Video Demo Polish

- Add seeded sample prompts.
- Add clean loading states.
- Add copyable case file path.
- Add compact tables.
- Add a "raw JSON" drawer.
- Record the demo video locally.

### Phase 3.9D - Optional Bob Runtime Adapter

Only after the deterministic local demo works:

- Investigate whether Bob can be called non-interactively.
- Add a backend adapter if stable.
- Keep deterministic spec templates as fallback.

## First Bob Prompt For Phase 3.9

```text
Read AGENTS.md and PHASE_3_9_LOCAL_DEMO_PLAN.md.

Do not use watsonx Orchestrate.
Do not change the DWSIM builder unless a local test fails.

Implement Phase 3.9A only:
- Create a local backend that exposes POST /api/run-demo.
- Implement local Bob Orchestrator, Designer, Validator, Builder, and Reporter roles as Python functions.
- Add a generic intent/spec adapter function: interpret_prompt(prompt).
- If Bob cannot be called non-interactively yet, implement a placeholder adapter with the same interface.
- The first supported workflow should be the proven H2/CO2 mixer-cooler-conversion-reactor workflow.
- Do not make the server route H2/CO2-specific; keep workflow-specific logic inside the adapter/template layer.
- Call the existing local DWSIM builder to create the real case.
- Return JSON with agent events, bob_interpretation, spec, case_file, streams, units, warnings, and errors.

After implementation, run a local command-line or HTTP test proving:
- success is true
- a .dwxmz file is created
- OUTLET_VAPOR has nonzero Methanol and Water
- unsupported prompts return a clear unsupported-workflow response instead of fake simulation values

Do not build the frontend yet.
```

## Stop Conditions

Stop and ask before:

- Adding a new frontend framework.
- Adding a database.
- Calling external cloud services.
- Adding arbitrary unit operations beyond the currently supported local builder types.
- Reintroducing watsonx Orchestrate into the critical demo path.
