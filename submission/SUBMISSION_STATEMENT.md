# Bob-Native DWSIM MCP Server

DWSIM is a powerful open-source process simulator, but building a useful flowsheet still requires a lot of manual setup: creating streams, adding unit operations, selecting thermodynamics, configuring parameters, wiring ports, running calculations, and checking results. For chemical engineering students, junior engineers, and rapid-prototyping teams, that setup friction can block the real engineering question they wanted to answer.

Our solution makes DWSIM callable by IBM Bob through MCP. A user can describe a process in Bob IDE, such as a methane/ethane mixer-cooler or a reactor train, and Bob uses the local `dwsim` MCP server to validate a strict `FlowsheetSpec`, create a real DWSIM flowsheet, save a `.dwxmz` case file, and report only values returned by DWSIM. The primary path is:

```text
Bob IDE prompt -> dwsim MCP server -> DWSIM -> .dwxmz file + real stream/unit results
```

Users interact with the system through Bob IDE or Bob Shell. Bob acts as a small process-simulation crew: Designer converts the prompt into `FlowsheetSpec` JSON, Validator calls MCP validation, Builder creates the DWSIM case, Optimizer runs supported sweeps, and Reporter summarizes real returned values and warnings. The generated case can then be opened and edited directly in DWSIM.

The project also includes a local frontend, but it is a visual workbench rather than the core product. It helped us debug and demonstrate the workflow by showing the prompt, role timeline, MCP tool calls, generated case path, stream results, and reports. watsonx Orchestrate assets show how the same MCP surface can later be routed to cloud agents.

What makes this creative is that Bob is not merely explaining a simulation or generating code for a user to run later. Bob directly uses MCP tools that validate, create, solve, optimize, and report real simulator artifacts. The system is also honest about limits: for example, it can create a ShortcutColumn case but does not claim solved separation unless DWSIM returns those values.

This addresses the problem efficiently by replacing repetitive flowsheet setup with a Bob-guided, tool-validated workflow, while keeping DWSIM as the source of truth for engineering results.
