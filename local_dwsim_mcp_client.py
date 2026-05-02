"""
Local DWSIM MCP Client.

The web demo uses this as the DWSIM execution boundary. It speaks MCP over
stdio to `dwsim_mcp_server.py` with plain JSON-RPC messages, so the Flask
backend does not call the DWSIM builder directly.
"""

import json
import os
import queue
import subprocess
import threading
import time
from typing import Any, Dict, Optional


PROJECT_ROOT = os.path.abspath(os.path.dirname(__file__))
DEFAULT_PYTHON = os.path.join(PROJECT_ROOT, ".venv", "Scripts", "python.exe")
DEFAULT_SERVER = os.path.join(PROJECT_ROOT, "dwsim_mcp_server.py")
MCP_PROTOCOL_VERSION = "2024-11-05"

PROXY_ENV_VARS = [
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "GIT_HTTP_PROXY",
    "GIT_HTTPS_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "git_http_proxy",
    "git_https_proxy",
]


class DwsimMcpClient:
    """Small synchronous MCP stdio client for the local DWSIM server."""

    def __init__(
        self,
        python_exe: str = DEFAULT_PYTHON,
        server_script: str = DEFAULT_SERVER,
        cwd: str = PROJECT_ROOT,
    ):
        self.python_exe = python_exe
        self.server_script = server_script
        self.cwd = cwd

    def validate_flowsheet_spec(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        return self.call_tool("dwsim_validate_flowsheet_spec", {"spec": spec})

    def get_capabilities(self) -> Dict[str, Any]:
        return self.call_tool("dwsim_get_capabilities", {})

    def get_flowsheet_spec_schema(self) -> Dict[str, Any]:
        return self.call_tool("dwsim_get_flowsheet_spec_schema", {})

    def inspect_object_ports(self, object_type: str) -> Dict[str, Any]:
        return self.call_tool("dwsim_inspect_object_ports", {"object_type": object_type})

    def inspect_object_ports_many(self, object_types: list[str]) -> list[Dict[str, Any]]:
        calls = [
            {
                "tool": "dwsim_inspect_object_ports",
                "arguments": {"object_type": object_type},
                "label": object_type,
            }
            for object_type in object_types
        ]
        return self.call_tools(calls)

    def create_flowsheet_from_spec(
        self,
        spec: Dict[str, Any],
        output_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        arguments: Dict[str, Any] = {"spec": spec}
        if output_path:
            arguments["output_path"] = output_path
        return self.call_tool("dwsim_create_flowsheet_from_spec", arguments)

    def format_flowsheet_report(self, build_result: Dict[str, Any]) -> Dict[str, Any]:
        return self.call_tool("dwsim_format_flowsheet_report", {"build_result": build_result})

    def run_flowsheet_spec_sweep(
        self,
        spec: Dict[str, Any],
        object_id: str,
        param: str,
        values: list[float],
        objective: Optional[Dict[str, Any]] = None,
        output_dir: Optional[str] = None,
        output_name_prefix: Optional[str] = None,
    ) -> Dict[str, Any]:
        arguments: Dict[str, Any] = {
            "spec": spec,
            "object_id": object_id,
            "param": param,
            "values": values,
        }
        if objective:
            arguments["objective"] = objective
        if output_dir:
            arguments["output_dir"] = output_dir
        if output_name_prefix:
            arguments["output_name_prefix"] = output_name_prefix
        return self.call_tool("dwsim_run_flowsheet_spec_sweep", arguments)

    def format_optimization_report(self, sweep_result: Dict[str, Any]) -> Dict[str, Any]:
        return self.call_tool("dwsim_format_optimization_report", {"sweep_result": sweep_result})

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        return self.call_tools([{"tool": tool_name, "arguments": arguments}])[0]

    def call_tools(self, calls: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
        """Call several MCP tools in one stdio server session."""
        if not calls:
            return []

        proc = subprocess.Popen(
            [self.python_exe, self.server_script],
            cwd=self.cwd,
            env=self._mcp_env(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )

        stdout_queue: queue.Queue[str] = queue.Queue()
        stderr_lines: list[str] = []

        stdout_thread = threading.Thread(
            target=self._read_stdout,
            args=(proc, stdout_queue),
            daemon=True,
        )
        stderr_thread = threading.Thread(
            target=self._read_stderr,
            args=(proc, stderr_lines),
            daemon=True,
        )
        stdout_thread.start()
        stderr_thread.start()

        try:
            self._send(proc, {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {
                        "name": "bobprompter-local-demo",
                        "version": "3.9C",
                    },
                },
            })
            self._read_response(stdout_queue, 1, stderr_lines, timeout=30)

            self._send(proc, {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {},
            })

            results = []
            for offset, call in enumerate(calls, start=2):
                tool_name = call["tool"]
                arguments = call.get("arguments", {})
                self._send(proc, {
                    "jsonrpc": "2.0",
                    "id": offset,
                    "method": "tools/call",
                    "params": {
                        "name": tool_name,
                        "arguments": arguments,
                    },
                })
                response = self._read_response(stdout_queue, offset, stderr_lines, timeout=300)
                parsed = self._parse_tool_response(tool_name, response)
                if "label" in call:
                    parsed["mcp_label"] = call["label"]
                parsed["mcp_arguments"] = arguments
                results.append(parsed)
            return results

        except Exception as e:
            failed_tool = calls[0]["tool"] if calls else "unknown"
            return [{
                "success": False,
                "data": {
                    "tool": failed_tool,
                    "server": self.server_script,
                    "stderr": "\n".join(stderr_lines)[-2000:],
                },
                "warnings": [],
                "errors": [f"MCP stdio call failed: {str(e)}"],
                "mcp_tool": failed_tool,
                "mcp_transport": "stdio",
                "mcp_server": "dwsim_mcp_server.py",
            }]
        finally:
            self._stop_process(proc)

    def _mcp_env(self) -> Dict[str, str]:
        env = os.environ.copy()
        env["PYTHONPATH"] = PROJECT_ROOT
        for name in PROXY_ENV_VARS:
            env.pop(name, None)
        return env

    def _send(self, proc: subprocess.Popen, message: Dict[str, Any]) -> None:
        if proc.stdin is None:
            raise RuntimeError("MCP server stdin is closed")
        proc.stdin.write(json.dumps(message, separators=(",", ":")) + "\n")
        proc.stdin.flush()

    def _read_response(
        self,
        stdout_queue: queue.Queue[str],
        expected_id: int,
        stderr_lines: list[str],
        timeout: int,
    ) -> Dict[str, Any]:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                line = stdout_queue.get(timeout=0.2)
            except queue.Empty:
                continue

            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                stderr_lines.append(f"Non-JSON stdout from MCP server: {line[:500]}")
                continue
            if message.get("id") == expected_id:
                if "error" in message:
                    raise RuntimeError(json.dumps(message["error"], default=str))
                return message

        raise TimeoutError(
            f"Timed out waiting for MCP response id {expected_id}. "
            f"stderr: {' '.join(stderr_lines)[-1000:]}"
        )

    def _parse_tool_response(self, tool_name: str, response: Dict[str, Any]) -> Dict[str, Any]:
        result = response.get("result", {})
        text_parts = []
        for content in result.get("content", []) or []:
            if content.get("type") == "text" and content.get("text"):
                text_parts.append(content["text"])

        raw_text = "\n".join(text_parts).strip()
        if not raw_text:
            parsed = {
                "success": False,
                "data": {"tool": tool_name},
                "warnings": [],
                "errors": ["MCP tool returned no text content"],
            }
        else:
            try:
                parsed = json.loads(raw_text)
            except json.JSONDecodeError as e:
                parsed = {
                    "success": False,
                    "data": {"tool": tool_name, "raw_text": raw_text[:2000]},
                    "warnings": [],
                    "errors": [f"MCP tool returned non-JSON text: {str(e)}"],
                }

        if not isinstance(parsed, dict):
            parsed = {
                "success": False,
                "data": {"tool": tool_name, "raw_value": parsed},
                "warnings": [],
                "errors": ["MCP tool returned JSON that was not an object"],
            }

        parsed.setdefault("data", {})
        parsed.setdefault("warnings", [])
        parsed.setdefault("errors", [])
        parsed["mcp_tool"] = tool_name
        parsed["mcp_transport"] = "stdio"
        parsed["mcp_server"] = "dwsim_mcp_server.py"
        parsed["mcp_is_error"] = bool(result.get("isError"))
        return parsed

    def _read_stdout(self, proc: subprocess.Popen, stdout_queue: queue.Queue[str]) -> None:
        if proc.stdout is None:
            return
        for line in proc.stdout:
            stdout_queue.put(line)

    def _read_stderr(self, proc: subprocess.Popen, stderr_lines: list[str]) -> None:
        if proc.stderr is None:
            return
        for line in proc.stderr:
            stderr_lines.append(line.rstrip())

    def _stop_process(self, proc: subprocess.Popen) -> None:
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
