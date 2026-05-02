---
name: dwsim-demo-ui-designer
description: Design and build the local DWSIM agent demo frontend as a serious process-engineering workbench, not a generic AI chatbot or SaaS landing page.
---

# DWSIM Demo UI Designer

Use this skill when building or revising the Phase 3.9 local DWSIM agent frontend.

## Core Product Intent

Build a local browser interface where Bob appears as a multi-role process-simulation agent system:

```text
Prompt -> Bob Orchestrator -> Designer -> Validator -> Builder -> Reporter -> DWSIM case/results
```

The interface is a demo workbench for local DWSIM automation. It is not a Watson page, not a cloud-agent console, and not a marketing site.

## Visual Standard

The UI must feel like a process-engineering workbench:

- Technical, calm, precise, and credible.
- Dense but readable.
- Grounded in real simulation data.
- Built for a desktop demo video, while still responsive.
- More like an Aspen/DWSIM control surface than a generic AI app.

Avoid:

- Generic chat UI as the main experience.
- Purple-blue gradient SaaS styling.
- Decorative gradient orbs, blobs, glassmorphism, or bokeh.
- Oversized hero sections.
- Fake AI-magic copy.
- Emoji-heavy labels.
- Marketing landing page structure.
- Decorative cards inside cards.

Use:

- Thin borders.
- Compact panels.
- Clear status badges.
- Tables for engineering values.
- Monospace for case paths, ids, and numeric values.
- Diagram and timeline views that make the backend workflow visible.

## Required Layout

Build a single-page workbench with three main areas:

- Left: workflow selector, prompt editor, run/reset controls, backend status.
- Center: workflow diagram and Bob agent timeline.
- Right: case file, stream results, unit duties, warnings/errors, raw JSON/spec drawer.

Header:

- Title: `DWSIM Local Agent Workbench`
- Show backend status.
- Show run status and elapsed time during execution.

## Backend Contract

Use the local backend:

```text
GET http://127.0.0.1:8899/health
POST http://127.0.0.1:8899/api/run-demo
```

POST body:

```json
{
  "prompt": "natural language process request"
}
```

Render response fields generically when present:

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

Do not hardcode the UI to only H2/CO2 chemistry. The first demo prompt may be H2/CO2 methanol synthesis, but result rendering should work for arbitrary stream and unit ids returned by the backend.

## Agent Timeline

Show these agent roles:

- Bob Orchestrator
- Designer
- Validator
- Builder
- Reporter

Because `/api/run-demo` is blocking rather than streaming, show staged pending events while the request is running. Replace them with real response events when the backend returns.

## Workflow Diagram

Label the diagram:

```text
Workflow Diagram
```

Do not label it as a DWSIM PFD unless it is an actual exported DWSIM PFD.

For the first supported workflow, make the topology readable:

```text
H2_FEED  \
          -> MIXER -> MIXED -> COOLER -> COOLED -> REACTOR -> OUTLET_VAPOR
CO2_FEED /                         |                    \
                                   QCOOLER               -> OUTLET_LIQUID
```

Prefer rendering from returned `spec.objects` and `spec.connections` when practical.

## Results Rendering

Streams table:

- stream id
- temperature_K
- pressure_Pa
- massflow_kg_s
- molarflow_mol_s
- composition_mole_frac

Unit table:

- unit id
- type if available
- duty_W if available

Highlight important values when present:

- `COOLED.temperature_K`
- `OUTLET_VAPOR.composition_mole_frac.Methanol`
- `OUTLET_VAPOR.composition_mole_frac.Water`
- `COOLER.duty_W`
- `QCOOLER.duty_W`
- `REACTOR.duty_W`

Unsupported workflows and validation failures should look like intentional product states, not crashes.

## Implementation Scope

For Phase 3.9B, create or update only frontend files unless a backend bug blocks verification:

```text
web_demo/index.html
web_demo/styles.css
web_demo/app.js
```

Do not modify these backend files unless frontend testing proves a real backend response problem:

```text
dwsim_flowsheet_builder.py
local_demo_server.py
local_intent_adapter.py
test_local_demo_server.py
```

## Verification

Before frontend testing:

```powershell
.\.venv\Scripts\python.exe .\test_local_demo_server.py
```

Start backend:

```powershell
.\.venv\Scripts\python.exe .\local_demo_server.py
```

Open the frontend directly:

```text
web_demo/index.html
```

If browser restrictions interfere, serve it:

```powershell
.\.venv\Scripts\python.exe -m http.server 8080 -d web_demo
```

Manual checks:

- Backend status shows online.
- Demo prompt succeeds.
- Case file path appears.
- `COOLED` temperature is about 300 K for the H2/CO2 demo.
- Methanol and water appear as nonzero outlet components when returned.
- Unsupported prompts show a clear error state.
- No text overlaps at mobile width.
- The page looks like an engineering workbench, not an AI chatbot template.
