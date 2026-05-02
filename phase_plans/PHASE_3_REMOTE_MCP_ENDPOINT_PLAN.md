# Phase 3 Remote MCP Endpoint Plan

## What This File Does

This plan explains the pivot from local watsonx Orchestrate Developer Edition to a remote MCP endpoint for the existing Windows-local DWSIM server.

Local Developer Edition is blocked because the trial account does not have the IBM entitlement key needed to pull Developer Edition images:

```text
WO_ENTITLEMENT_KEY is missing
Docker registry login to registry.ca-tor.watson-orchestrate.cloud.ibm.com returns 401 Unauthorized
```

The cloud environment works:

```text
dwsim-cloud-real -> https://api.ca-tor.watson-orchestrate.cloud.ibm.com/instances/YOUR-INSTANCE-ID
```

So Phase 3 should use:

```text
watsonx Orchestrate cloud -> remote MCP URL -> Windows DWSIM machine -> DWSIM
```

## Current Problem

The existing MCP server is a stdio server:

```text
dwsim_mcp_server.py
```

It works when a local client starts it as a subprocess:

```text
Bob -> .venv\Scripts\python.exe dwsim_mcp_server.py -> DWSIM
```

Cloud watsonx Orchestrate cannot directly run this local command:

```text
C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER\.venv\Scripts\python.exe dwsim_mcp_server.py
```

The cloud runtime also cannot see:

- local DWSIM DLLs
- local DWSIM installation
- local `.dwxmz` files
- Windows-only Python.NET runtime

Therefore cloud Orchestrate needs a URL it can call.

## Target Architecture

```text
watsonx Orchestrate Cloud
        |
        | HTTPS MCP request
        v
Public/tunnel URL
        |
        v
Windows local HTTP MCP server
        |
        v
dwsim_bridge.py
        |
        v
DWSIM installed at C:\Users\Josem\AppData\Local\DWSIM
```

## Important Safety Rule

Do not expose the DWSIM endpoint publicly for long-term use without authentication.

For a short hackathon demo, a temporary tunnel is acceptable if:

- the tunnel URL is not committed to the repo
- the server is started only during the demo
- the server is stopped immediately after testing
- no API keys or IBM credentials are stored in code

Long-term, use a secure gateway with authentication, access control, TLS, and logging.

## Recommended Implementation Strategy

Create a new file:

```text
dwsim_mcp_http_server.py
```

Do not modify the proven stdio server unless absolutely required.

Why:

- `dwsim_mcp_server.py` is known-good for Bob/local stdio.
- A separate HTTP server reduces risk.
- The two servers can share the same `DWSIMBridge` behavior.

The HTTP version should expose the same 9 tools:

- `dwsim_initialize`
- `dwsim_load_flowsheet`
- `dwsim_list_objects`
- `dwsim_set_param`
- `dwsim_run_simulation`
- `dwsim_get_stream_results`
- `dwsim_get_unit_duty`
- `dwsim_export_results`
- `dwsim_run_param_sweep`

## Transport Choice

Use MCP `streamable_http` if the installed Python MCP SDK supports it.

Bob should inspect the installed MCP package inside:

```text
C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER\.venv
```

Useful checks:

```powershell
.\.venv\Scripts\python.exe -c "import mcp; import pkgutil; print([m.name for m in pkgutil.walk_packages(mcp.__path__, mcp.__name__ + '.') if 'stream' in m.name or 'http' in m.name or 'sse' in m.name])"
```

If streamable HTTP helpers exist, use them.

If streamable HTTP is not obvious, use SSE as fallback only if IBM remote MCP toolkit accepts SSE in this ADK version.

Do not invent a non-MCP REST API unless the MCP SDK route is blocked.

## Local-First Build Plan

### Step 1 - Inspect The MCP SDK

Bob should inspect the installed package before writing server code.

Commands:

```powershell
.\.venv\Scripts\python.exe -c "import mcp, inspect; print(mcp.__file__)"
.\.venv\Scripts\python.exe -c "import pkgutil, mcp; [print(m.name) for m in pkgutil.walk_packages(mcp.__path__, mcp.__name__ + '.') if 'server' in m.name]"
```

Look specifically for:

- `streamable_http`
- `sse`
- `uvicorn`
- `starlette`
- `FastMCP`

### Step 2 - Factor Tool Registration If Useful

Current `dwsim_mcp_server.py` contains:

- bridge instance
- tool schema definitions
- tool call dispatcher
- stdio runtime

If code duplication becomes ugly, create:

```text
dwsim_mcp_tools.py
```

Suggested contents:

- `create_bridge()`
- `get_dwsim_tools()`
- `call_dwsim_tool(name, arguments)`

Then:

- `dwsim_mcp_server.py` remains stdio runtime.
- `dwsim_mcp_http_server.py` becomes HTTP runtime.

Keep this refactor small. Do not change `dwsim_bridge.py` unless tests require it.

### Step 3 - Create HTTP MCP Server

Preferred file:

```text
dwsim_mcp_http_server.py
```

Requirements:

- host defaults to `127.0.0.1`
- port defaults to `8765`
- transport endpoint should be `/mcp` if using streamable HTTP
- no secrets in code
- same tools and response shapes as stdio server

Expected local URL:

```text
http://127.0.0.1:8765/mcp
```

### Step 4 - Add Local Test Script

Create:

```text
test_mcp_http_endpoint.py
```

It should verify:

- endpoint starts
- tool list is visible
- `dwsim_initialize` can be called
- `dwsim_load_flowsheet` can load:

```text
C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz
```

- `dwsim_run_param_sweep` works for:

```text
COOLER.outlet_temperature_K = [290, 300, 310]
```

If writing a full MCP client test is too much, create a clear manual test with MCP Inspector or curl-compatible health endpoint. However, do not claim the endpoint works until it has been tested as MCP, not only as raw HTTP.

### Step 5 - Add Requirements If Needed

Update `requirements.txt` only if the HTTP transport needs extra packages not already installed.

Likely packages may already be present from MCP:

- `uvicorn`
- `starlette`
- `anyio`

If adding a dependency, keep it minimal.

### Step 6 - Update Toolkit Config For Localhost

Add a local placeholder version:

```text
orchestrate/toolkits/dwsim_remote_mcp.localhost.yaml
```

Example:

```yaml
spec_version: v1
kind: mcp
name: dwsim
transport: streamable_http
server_url: http://127.0.0.1:8765/mcp
tools:
  - "*"
connections: []
```

This file is for local testing only. Cloud Orchestrate cannot call `127.0.0.1` on your machine.

### Step 7 - Tunnel For Cloud Demo

After local HTTP MCP works, expose it temporarily through a tunnel.

Acceptable demo options:

- Cloudflare Tunnel
- ngrok
- VS Code port forwarding
- another approved HTTPS tunnel

The public URL should look like:

```text
https://<temporary-host>/mcp
```

Update:

```text
orchestrate/toolkits/dwsim_remote_mcp.yaml
```

Replace:

```text
https://REPLACE_WITH_DWSIM_MCP_HOST/mcp
```

with the temporary HTTPS MCP URL.

Do not commit real tunnel URLs if they are sensitive or long-lived.

## Security Warnings

For demo only:

- run the HTTP MCP server only when needed
- use a random/temporary tunnel URL
- close the tunnel after tests
- keep `.env.local` ignored
- never put IBM API keys in YAML, Python, Markdown, or chat

For production:

- add authentication
- terminate TLS at a controlled gateway
- restrict allowed source IPs if possible
- log tool calls
- rate limit requests
- validate every input path
- do not allow arbitrary file paths outside an approved case directory

## Proposed Commands For Bob To Implement

### Inspect MCP SDK

```powershell
cd C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER
.\.venv\Scripts\python.exe -c "import mcp, pkgutil; print(mcp.__file__); [print(m.name) for m in pkgutil.walk_packages(mcp.__path__, mcp.__name__ + '.') if 'server' in m.name or 'http' in m.name or 'sse' in m.name]"
```

### Run Local HTTP MCP Server

Expected after implementation:

```powershell
.\.venv\Scripts\python.exe dwsim_mcp_http_server.py --host 127.0.0.1 --port 8765
```

### Test Bridge Still Works

```powershell
.\.venv\Scripts\python.exe -m py_compile dwsim_bridge.py dwsim_mcp_server.py dwsim_mcp_http_server.py test_bridge.py
.\.venv\Scripts\python.exe test_bridge.py
```

### Test HTTP Endpoint

Expected after implementation:

```powershell
.\.venv\Scripts\python.exe test_mcp_http_endpoint.py
```

## Import Into Cloud Orchestrate

Only after the public HTTPS tunnel works:

```powershell
.\.venv_wxo\Scripts\orchestrate.exe env activate dwsim-cloud-real
.\.venv_wxo\Scripts\orchestrate.exe toolkits import -f orchestrate\toolkits\dwsim_remote_mcp.yaml
.\.venv_wxo\Scripts\orchestrate.exe tools list
```

Expected tools:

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

Do not import agents until the DWSIM tools are visible and callable.

## Validation Checklist

Phase 3 remote MCP endpoint is ready when:

- stdio Bob MCP still works
- `test_bridge.py` passes
- HTTP MCP server starts on localhost
- MCP tool list is visible over HTTP transport
- at least one tool call works locally over HTTP
- `dwsim_run_param_sweep` works locally over HTTP
- temporary HTTPS tunnel reaches the MCP endpoint
- cloud Orchestrate imports the remote MCP toolkit
- `orchestrate tools list` shows all 9 DWSIM tools
- a basic DWSIM tool call works from cloud Orchestrate

## Not In Scope

Do not implement these in this step:

- from-scratch flowsheet creation
- `add_unit_op`
- `connect_streams`
- PFD image export
- production authentication system
- permanent deployment
- cloud-hosted DWSIM

## Bob Execution Prompt

Paste this into Bob in Advanced mode:

```text
Read AGENTS.md, PHASE_3_REMOTE_MCP_ENDPOINT_PLAN.md, dwsim_mcp_server.py, dwsim_bridge.py, requirements.txt, and orchestrate/toolkits/dwsim_remote_mcp.yaml.

Implement the remote MCP endpoint plan conservatively.

First inspect the installed MCP SDK in .venv to find the supported HTTP/SSE server transport. Then create a Windows-local HTTP MCP server for the existing DWSIM tools, preferably in a new file `dwsim_mcp_http_server.py`, without breaking the existing stdio `dwsim_mcp_server.py`.

Keep the same 9 tools and standardized response shape. Reuse the existing DWSIMBridge. Do not change DWSIM bridge logic unless a test proves it is necessary.

Add a local endpoint test if practical, such as `test_mcp_http_endpoint.py`. Update requirements only if required by the MCP HTTP transport. Add a localhost toolkit YAML if useful.

Validation:
1. `.\.venv\Scripts\python.exe -m py_compile dwsim_bridge.py dwsim_mcp_server.py dwsim_mcp_http_server.py test_bridge.py`
2. `.\.venv\Scripts\python.exe test_bridge.py`
3. Start the HTTP MCP server locally.
4. Prove the endpoint exposes tools and can run at least `dwsim_initialize` locally.

Do not create a public tunnel yet and do not import into cloud Orchestrate yet. Stop after local HTTP MCP validation and summarize exactly what changed and how to run it.
```

