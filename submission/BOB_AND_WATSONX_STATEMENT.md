# Written Statement on Technology

## How We Used IBM Bob

IBM Bob is the primary runtime interface for this project. The user works in Bob IDE or Bob Shell and asks for a process simulation in natural language. Bob then uses the project MCP server named `dwsim` to call real DWSIM automation tools.

The confirmed runtime path is:

```text
Bob IDE -> dwsim MCP server -> DWSIM -> generated .dwxmz file + returned results
```

Bob was used in three concrete ways:

1. **Direct MCP tool use from Bob IDE.** Bob IDE successfully called DWSIM MCP tools such as `dwsim_validate_flowsheet_spec` and `dwsim_create_flowsheet_from_spec` to validate and create real flowsheets. Confirmed generated files include `generated/bob_ide_propane_cooler_smoke_test.dwxmz` and `generated/methane_ethane_mixer_cooler.dwxmz`.

2. **Agent crew behavior.** Project Bob rules make Bob act as a small process-simulation crew whenever the user asks to use the DWSIM MCP server. Bob acts as Designer, Validator, Builder, Optimizer, and Reporter. Designer creates strict `FlowsheetSpec` JSON, Validator calls MCP validation, Builder creates the DWSIM case, Optimizer runs supported sweeps, and Reporter summarizes only values returned by DWSIM.

3. **Development support.** Bob helped draft project structure, phase plans, MCP scaffolding, role prompts, and the `FlowsheetSpec` contract. Human work focused on DWSIM Automation API debugging, Python/.NET integration, port mapping, and validating that the created `.dwxmz` files were real DWSIM artifacts.

The local frontend also uses Bob through `bob_agent_client.py` and related orchestrator code, but that frontend is a visual workbench for debugging and demos. The main proof is Bob IDE directly using the MCP server without the frontend.

## How We Used watsonx Orchestrate

The project includes a watsonx Orchestrate expansion path in the `orchestrate/` directory. We created toolkit YAML files and agent definitions for the same workflow roles: designer, validator, builder, optimizer, reporter, orchestrator, demo, and probe.

The Orchestrate path is designed to call the DWSIM MCP server through the HTTP MCP endpoint in `dwsim_mcp_http_server.py`. Because DWSIM runs on a local Windows desktop, cloud Orchestrate agents need a tunnel back to the local MCP endpoint. For the final live demo, Bob IDE direct MCP was more reliable; the Orchestrate assets show how the same tool surface can become a cloud-routed multi-agent workflow.

In short: Bob is the working runtime interface, and watsonx Orchestrate is the documented cloud/multi-agent extension path.
