# Phase 3.9B Plan - Local DWSIM Agent Workbench Frontend

Date: 2026-05-02

## Goal

Build a local webpage for the Phase 3.9A backend.

This must not look like generic AI SaaS slop.

The UI should feel like an engineering workbench for process simulation:

```text
Prompt -> Bob Orchestrator -> Designer -> Validator -> Builder -> Reporter -> DWSIM case/results
```

The user should be able to:

- Enter a natural-language process request.
- Choose the local Bob Orchestrator workflow.
- Run the local backend.
- Watch the local agent workflow.
- See the generated process structure.
- See the real DWSIM case file path.
- See streams, compositions, and duties.
- See unsupported-workflow errors clearly.

## Current Backend

Backend already exists:

```text
local_demo_server.py
```

Endpoint:

```text
POST http://127.0.0.1:8899/api/run-demo
```

Expected request:

```json
{
  "prompt": "Build H2 and CO2 feeds..."
}
```

Expected response includes:

- `success`
- `run_id`
- `workflow`
- `events`
- `bob_interpretation`
- `spec`
- `case_file`
- `streams`
- `units`
- `markdown_report`
- `warnings`
- `errors`

## Frontend Scope

Implement Phase 3.9B only.

Create a static frontend in:

```text
web_demo/
  index.html
  styles.css
  app.js
```

No framework unless there is a strong reason. Vanilla HTML/CSS/JS is enough for this demo.

## Visual Direction

Design title:

```text
DWSIM Local Agent Workbench
```

Feel:

- Technical.
- Confident.
- Precise.
- Desktop engineering tool.
- Process-simulation focused.
- More like Aspen/DWSIM control surface than AI landing page.

Avoid:

- Generic chat UI.
- Purple-blue gradient SaaS hero.
- Floating orb backgrounds.
- Oversized marketing headlines.
- Fake "AI magic" copy.
- Random glassmorphism cards.
- Decorative blobs.
- Emoji-heavy UI.
- A landing page.

Use:

- Dense but readable workspace layout.
- Subtle panels.
- Thin borders.
- Small status badges.
- Tables for engineering values.
- Process diagram with real unit names.
- Monospace for case paths and numeric values.
- Clear error state.

## Layout

Single-page app.

Recommended desktop layout:

```text
┌────────────────────────────────────────────────────────────────────┐
│ Header: DWSIM Local Agent Workbench | Backend status | Run status  │
├───────────────┬──────────────────────────────────────┬─────────────┤
│ Prompt Panel  │ Process + Agent Timeline             │ Results     │
│               │                                      │             │
│ Workflow      │ Process diagram                      │ Case file   │
│ selector      │ H2 -> MIXER -> COOLER -> REACTOR     │ Streams     │
│ Prompt input  │ CO2 ↗                    ↘ outlets   │ Duties      │
│ Run button    │                                      │ Warnings    │
│ Sample prompt │ Agent event timeline                 │ Raw JSON    │
└───────────────┴──────────────────────────────────────┴─────────────┘
```

Mobile layout:

- Stack sections vertically.
- Keep run button sticky near prompt.
- Result tables should scroll horizontally if needed.

## Required UI States

### Idle

- Backend status checked from `/health`.
- Prompt textarea prefilled with the H2/CO2 demo prompt.
- Run button enabled.
- Empty timeline state.
- Empty result state.

### Running

Current backend is a blocking POST, not streaming.

While waiting:

- Show staged pending timeline:
  - Bob Orchestrator: interpreting request
  - Designer: preparing FlowsheetSpec
  - Validator: waiting
  - Builder: waiting
  - Reporter: waiting
- Disable run button.
- Show elapsed time.

When response returns:

- Replace pending events with actual response `events`.
- Render final results.

### Success

Show:

- `run_id`
- `workflow`
- `case_file`
- stream table
- composition table
- unit duty table
- warnings
- markdown report
- raw JSON drawer

### Error

Show:

- failed agent if available
- error list
- full raw response drawer
- "Unsupported workflow" should look like a valid product state, not a crash.

## Process Diagram

For the first supported workflow, render a process diagram:

```text
H2_FEED ─┐
         ├─ MIXER ─ MIXED ─ COOLER ─ COOLED ─ REACTOR ─ OUTLET_VAPOR
CO2_FEED ┘                         │                    └ OUTLET_LIQUID
                                   QCOOLER
```

This can be built with semantic HTML/CSS or inline SVG.

Do not use a fake PFD export. Label it as:

```text
Workflow Diagram
```

not:

```text
DWSIM PFD
```

## Data Rendering

### Streams

Render each stream in a compact table:

- temperature_K
- pressure_Pa
- massflow_kg_s
- molarflow_mol_s
- composition_mole_frac

Composition should be its own nested table or compact key/value list.

Highlight:

- `COOLED.temperature_K`
- `OUTLET_VAPOR.composition_mole_frac.Methanol`
- `OUTLET_VAPOR.composition_mole_frac.Water`

### Units

Render:

- unit id
- type
- duty_W

Highlight:

- COOLER duty
- QCOOLER duty
- REACTOR duty

## Files

Expected files:

```text
web_demo/index.html
web_demo/styles.css
web_demo/app.js
```

Optional:

```text
web_demo/README.md
```

Do not modify:

- `dwsim_flowsheet_builder.py`
- `local_demo_server.py`
- `local_intent_adapter.py`

unless frontend testing proves a backend response problem.

## Verification

Before testing the frontend:

```powershell
.\.venv\Scripts\python.exe .\test_local_demo_server.py
```

Start backend:

```powershell
.\.venv\Scripts\python.exe .\local_demo_server.py
```

Open frontend:

```text
web_demo/index.html
```

or serve it locally if browser CORS/file behavior is annoying:

```powershell
.\.venv\Scripts\python.exe -m http.server 8080 -d web_demo
```

Then open:

```text
http://127.0.0.1:8080
```

Manual checks:

- Health status shows backend online.
- H2/CO2 demo prompt succeeds.
- Case file path appears.
- COOLED stream is about 300 K.
- OUTLET_VAPOR Methanol is nonzero.
- OUTLET_VAPOR Water is nonzero.
- Unsupported prompt gives a clear error state.
- No text overlaps at mobile width.
- Page does not look like a generic AI chatbot.

## Optional Bob Skill

Create a project-specific Bob skill before frontend implementation:

```text
.bob/skills/dwsim-demo-ui-designer/SKILL.md
```

Purpose:

- Force Bob to design like a process-engineering workbench.
- Avoid generic AI SaaS styling.
- Keep UI grounded in real backend values.

The Bob prompt for Phase 3.9B should ask Bob to create this skill first, then use it while implementing the frontend.

