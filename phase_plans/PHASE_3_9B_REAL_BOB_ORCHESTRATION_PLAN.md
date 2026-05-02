# Phase 3.9B Real Bob Orchestration Plan

Date: 2026-05-02

## Goal

Replace the current placeholder local intent adapter with real Bob-driven agent calls.

The demo should show that Bob is actually doing the agent reasoning:

```text
Web Demo
  -> Local Flask Backend
  -> Bob Orchestrator call
  -> Bob Designer call
  -> Bob Validator call
  -> Bob Builder call
  -> Local DWSIM execution
  -> Bob Reporter call
  -> Web Demo results
```

The current frontend can stay, but it must stop implying Bob was called unless a real Bob provider call happened.

## Current Truth

The current Phase 3.9A/3.9B demo is reliable but not live-Bob-driven.

Today:

```text
web_demo -> local_demo_server.py -> local_intent_adapter.py -> dwsim_flowsheet_builder.py
```

`local_intent_adapter.py` uses deterministic route detection and a proven H2/CO2 conversion reactor spec.

This was useful for proving:

- local browser demo works
- local backend works
- DWSIM case creation works
- agent timeline UX works
- H2/CO2 mixer/cooler/reactor case solves

But it does not spend Bob coins because Bob is not called.

## Non-Negotiables

- Do not fake Bob calls.
- Do not label deterministic Python functions as live Bob agents.
- Do not report "Bob called" unless the backend actually invokes Bob through a real supported mechanism.
- Do not fake distillation results.
- Do not use a prebuilt distillation `.dwxmz` as the main success path.
- Real column support means the builder can create/configure/connect a DWSIM column object through the DWSIM API.
- If real DWSIM column support is not implemented yet, return a clear unsupported capability error.
- Keep the deterministic H2/CO2 route as a fallback/regression test.

## Discovery Step: How To Call Bob

Before implementation, discover the real callable Bob interface available on this machine.

Acceptable providers:

1. Bob Shell / Bob CLI if it can be invoked non-interactively from PowerShell.
2. Official Bob API if available and credentials are configured.
3. A documented local Bob bridge if IBM Bob exposes one.

Do not invent a fake `bob.exe` command or fake API endpoint.

Create a small provider probe that reports:

- provider name
- command/API endpoint used
- whether credentials are present
- whether a minimal prompt succeeds
- raw response shape
- whether usage/coin metadata is available

If no real callable provider exists, stop and report that the IDE chat can use Bob but the local Flask backend cannot call Bob yet.

## Backend Design

Add a provider layer:

```text
bob_agent_client.py
```

Responsibilities:

- `probe_provider()`
- `call_bob_agent(role, instructions, input_payload)`
- enforce JSON-only response when needed
- capture elapsed time
- capture provider metadata
- capture raw response preview for debugging
- redact secrets

Add an orchestration layer:

```text
local_bob_orchestrator.py
```

Responsibilities:

- call Bob as Orchestrator
- call Bob as Designer
- call Bob as Validator
- call Bob as Builder planner
- execute local DWSIM builder only after validation passes
- call Bob as Reporter with real DWSIM output
- return agent events with proof that each Bob role was invoked

Keep `local_demo_server.py` as the HTTP server, but add a live-Bob route:

```text
GET  /api/bob-provider
POST /api/run-bob-demo
```

Do not break existing:

```text
GET  /health
POST /api/run-demo
```

## Bob Agent Roles

### Bob Orchestrator

Input:

- raw user prompt
- current DWSIM builder capabilities
- available workflows

Output JSON:

```json
{
  "intent": "process_simulation",
  "process_route": "distillation" ,
  "compounds": [],
  "unit_sequence": [],
  "required_capabilities": [],
  "missing_information": [],
  "next_agent": "Designer"
}
```

The Orchestrator must not produce a final simulation answer.

### Bob Designer

Input:

- Orchestrator output
- user prompt
- FlowsheetSpec schema
- supported DWSIM object types

Output:

- strict FlowsheetSpec JSON
- no Markdown
- no explanation outside JSON

If the requested object type is unsupported, Designer must return:

```json
{
  "success": false,
  "reason": "Unsupported DWSIM object type",
  "needed_object_types": ["DistillationColumn"]
}
```

### Bob Validator

Input:

- Designer spec
- schema
- supported object types
- DWSIM connection/port map

Output:

- semantic validation notes
- missing fields
- unsupported object types
- recommended corrections

The backend still runs deterministic schema validation after Bob Validator. Bob Validator is not the final authority.

### Bob Builder Planner

Input:

- validated spec
- available DWSIM tools

Output:

```json
{
  "tool": "create_flowsheet_from_spec",
  "arguments": {
    "spec": {},
    "output_path": "generated/..."
  }
}
```

The backend executes the builder locally. Bob plans the tool call; Python executes it.

### Bob Reporter

Input:

- created case file
- stream results
- unit duties
- warnings
- errors

Output:

- concise engineering report
- no invented values
- identify created case file
- identify purity/separation for distillation
- identify duties

## Frontend Changes

Update `web_demo` to support two modes:

```text
Deterministic Local Regression
Bob Live Orchestrator
```

When Bob Live Orchestrator is selected:

- call `/api/run-bob-demo`
- show provider status from `/api/bob-provider`
- show one timeline row per actual Bob call
- show role call IDs or provider metadata when available
- display "Bob unavailable" clearly if no provider is configured

The frontend should never say Bob was called when using `/api/run-demo`.

## Distillation Demo Target

Add a second demo prompt:

```text
Build a binary distillation demo. Feed is 1 kg/s of 50 mol% propane and 50 mol% n-butane at 320 K and 10 atm. Send the feed to a distillation column that purifies propane in the distillate and n-butane in the bottoms. Use Peng-Robinson. Report the created case file, distillate and bottoms compositions, condenser duty, and reboiler duty.
```

This prompt is chosen because propane/n-butane is a hydrocarbon split that fits Peng-Robinson better than polar ethanol/water.

## Required DWSIM Builder Work For Distillation

Current supported object types:

```text
MaterialStream
EnergyStream
Cooler
Mixer
ConversionReactor
```

Distillation is not supported yet.

Bob must first add one proven column path. Preferred order:

1. Try `ShortcutColumn` if DWSIM exposes a simpler shortcut distillation unit.
2. Try full `DistillationColumn` only if constructor, ports, and specs can be discovered.

No template fallback for the success demo.

Do not claim distillation works until a new `.dwxmz` case is created through the builder and solved with non-identical distillate/bottoms compositions.

### Column API Discovery

Before implementing column creation, add a discovery script:

```text
inspect_dwsim_column_api.py
```

The script should use .NET reflection against loaded DWSIM assemblies and report:

- available column-like classes
- constructors
- public properties
- enum values for specs/calculation modes
- connector counts/port names if discoverable
- object type names accepted by `AddObject`

Likely candidates to inspect:

```text
ShortcutColumn
DistillationColumn
AbsorptionColumn
ReboiledAbsorber
RefluxedAbsorber
```

The implementation should be based on this discovery output, not guessed API names.

### Distillation Spec Shape

Target object ids:

```text
FEED
COLUMN
DISTILLATE
BOTTOMS
QCOND
QREB
```

Target output values:

- created case file
- FEED composition
- DISTILLATE composition
- BOTTOMS composition
- condenser duty
- reboiler duty
- warnings/errors

## Validation Gates

The phase is complete only when all gates pass:

1. Provider probe proves backend can call real Bob.
2. `/api/run-bob-demo` returns agent events with real Bob call metadata.
3. Existing H2/CO2 deterministic test still passes.
4. H2/CO2 live-Bob route creates and solves a DWSIM case.
5. Distillation route either:
   - creates and solves a real DWSIM column case from the builder, or
   - returns a clear capability error saying real column support is not implemented yet.
6. Frontend clearly distinguishes deterministic mode from Bob Live Orchestrator mode.

## Files To Add

Expected:

```text
bob_agent_client.py
local_bob_orchestrator.py
test_bob_provider.py
test_live_bob_orchestrator.py
```

Likely if distillation is implemented:

```text
inspect_dwsim_column_api.py
test_create_distillation_flowsheet.py
```

Files likely modified:

```text
local_demo_server.py
local_intent_adapter.py
dwsim_flowsheet_builder.py
flowsheet_spec_schema.json
web_demo/index.html
web_demo/app.js
web_demo/styles.css
web_demo/README.md
requirements.txt
```

## Suggested Implementation Order

1. Add Bob provider probe.
2. Prove one minimal Bob call from Python.
3. Add `/api/bob-provider`.
4. Add live-Bob H2/CO2 orchestration while still using existing DWSIM builder.
5. Update frontend to expose Bob Live Orchestrator mode.
6. Add distillation object discovery tests.
7. Implement ShortcutColumn or DistillationColumn support.
8. Add distillation demo prompt and tests.
9. Run full verification.

## Demo Narrative

For the video:

1. Show local webpage.
2. Select `Bob Live Orchestrator`.
3. Show Bob provider online.
4. Run H2/CO2 or distillation prompt.
5. Timeline shows real Bob calls for Orchestrator, Designer, Validator, Builder, Reporter.
6. DWSIM creates the case.
7. Results show real case file and stream/unit data.

If distillation is not ready, do not record it as successful. Record H2/CO2 live-Bob first, then say distillation is the next capability being added.
