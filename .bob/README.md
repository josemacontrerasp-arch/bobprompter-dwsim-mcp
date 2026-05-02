# IBM Bob Project Files

## What This Directory Does

`.bob/` is the project-level configuration area for IBM Bob and Bob Shell. The files here are intended to be committed with the project so Bob behaves consistently for everyone using this workspace.

The main runtime integration is the project MCP server named `dwsim`. Bob IDE or Bob Shell can call this server directly to validate and create DWSIM flowsheets. The frontend is optional visual infrastructure; it is not required for the Bob IDE direct-MCP workflow.

## Active Files In This Scaffold

- `settings.json`: Project Bob Shell settings. JSON files cannot safely contain comments, so this README explains it instead. The current file only disables debug logging by default.
- `mcp.json`: Project-level MCP server list for Bob Shell. It currently registers the local `dwsim` stdio MCP server:
  - command: `C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER\.venv\Scripts\python.exe`
  - script: `C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER\dwsim_mcp_server.py`
  - cwd/PYTHONPATH: `C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER`
- `custom_modes.yaml`: Project custom modes. It currently defines `session-scribe`, a restricted mode for editing only `bob_sessions`.
- `rules/`: General rules loaded for all modes.
- `rules-code/AGENTS-code.md`: Code mode instructions.
- `rules-plan/AGENTS-plan.md`: Plan mode instructions.
- `rules-ask/AGENTS-ask.md`: Ask mode instructions.
- `rules-advanced/AGENTS-advanced.md`: Advanced mode instructions.
- `rules-orchestrator/AGENTS-orchestrator.md`: Optional Orchestrator mode instructions.
- `commands/save-session.md`: A custom `/save-session` command.
- `skills/session-notes/SKILL.md`: A project skill for keeping session notes.

## Bob Shell MCP Requirements

Run Bob Shell from the project root so this `.bob/mcp.json` is discovered:

```powershell
cd "C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER"
```

If Bob Shell reports a `127.0.0.1:9` authentication/fetch failure, clear stale proxy variables in that terminal:

```powershell
Remove-Item Env:HTTP_PROXY,Env:HTTPS_PROXY,Env:ALL_PROXY,Env:GIT_HTTP_PROXY,Env:GIT_HTTPS_PROXY,Env:http_proxy,Env:https_proxy,Env:all_proxy,Env:git_http_proxy,Env:git_https_proxy -ErrorAction SilentlyContinue
```

Trust the project and verify the MCP server:

```powershell
bob --trust --accept-license mcp list
```

Expected result:

```text
dwsim ... (stdio) - Connected
```

Non-interactive Bob runs block MCP tool execution unless approval is loosened. For CLI smoke tests, use:

```powershell
bob --trust --accept-license --chat-mode ask --approval-mode yolo --max-coins 1 --allowed-mcp-server-names dwsim "Use the dwsim MCP server and call dwsim_get_capabilities. Return only the supported object types."
```

For a stronger direct Bob IDE test, ask Bob IDE to call `dwsim_validate_flowsheet_spec` and then `dwsim_create_flowsheet_from_spec` for a tiny propane cooler or methane/ethane mixer-cooler. A successful test creates a `.dwxmz` file under `generated/` without using the web frontend.

The backend `bob_agent_client.py` uses the same non-interactive pattern with `--approval-mode yolo`, `--allowed-mcp-server-names dwsim`, and `--max-coins 5`, but it does not pass `--trust`. Trust must be written once from your normal user PowerShell first; otherwise a sandbox-launched backend can hit `EPERM` while Bob tries to write `C:\Users\Josem\.bob\trustedFolders.json`.

## Related Project Files Outside `.bob/`

- `AGENTS.md`: Main persistent project context.
- `.bobignore`: Bob file-access ignore rules.
- `.gitignore`: Git ignore rules that Bob checkpoints also respect.
- `.gitattributes`: Git attributes and future Git LFS pattern home.
- `bob_sessions`: Custom session log requested for this workspace.

## Official But User-Global Files

These are documented by IBM Bob, but they are user-specific and were not created inside this project:

- `~/.bob/settings.json`: User Bob Shell settings.
- `~/.bob/mcp_settings.json`: User/global MCP server configuration.
- `~/.bob/trustedFolders.json`: Bob Shell trusted-folder decisions.
- `~/.bob/rules/`: User/global Bob rules.
- `~/.bob/skills/`: User/global Bob skills.
- `~/.bob/commands/`: User/global custom commands.
- `~/.bob/logs/`: Bob Shell logs.

## Alternative Rule Files

IBM Bob also supports root-level single-file rules such as `.bobrules` and `.bobrules-{modeSlug}`. This scaffold uses the preferred directory structure under `.bob/rules/` and `.bob/rules-{modeSlug}/` to avoid duplicate or conflicting instructions.
