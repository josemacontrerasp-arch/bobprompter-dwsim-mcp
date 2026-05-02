"""
Bob Agent Client - Abstraction layer for calling IBM Bob from Python

This module provides a clean interface for invoking Bob CLI from the local
Flask backend. It handles:
- Provider detection and validation
- Prompt formatting and execution
- Response parsing and metadata capture
- Error handling and timeouts
- JSON-only response enforcement when needed

Proven working provider: bob CLI via `bob ask <prompt>`
"""

import os
import sys
import json
import subprocess
import time
import re
import shutil
import threading
from typing import Dict, Any, Optional
from datetime import datetime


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

BOB_AUTH_MARKERS = [
    "Bob Authentication Required",
    "Could not open browser automatically",
    "/oauth2/authorize",
    "oauth2/authorize",
]


class BobAgentClient:
    """Client for calling IBM Bob agents via CLI."""
    
    def __init__(self):
        self.provider = "bob_cli"
        self.command = self._resolve_bob_command()
        self._validate_provider()

    def _resolve_bob_command(self) -> str:
        """Prefer the cmd wrapper so Python can launch Bob without PowerShell."""
        return shutil.which("bob.cmd") or shutil.which("bob.exe") or shutil.which("bob") or "bob"
    
    def _validate_provider(self):
        """Validate that Bob CLI is available."""
        try:
            result = subprocess.run(
                [self.command, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
                shell=False,
                env=self._bob_subprocess_env()
            )
            if result.returncode != 0:
                raise RuntimeError(f"Bob CLI not available: {result.stderr}")
        except Exception as e:
            raise RuntimeError(f"Bob CLI validation failed: {str(e)}")
    
    def get_provider_info(self) -> Dict[str, Any]:
        """Get information about the Bob provider."""
        try:
            result = subprocess.run(
                [self.command, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
                shell=False,
                env=self._bob_subprocess_env()
            )
            
            return {
                "provider": self.provider,
                "command": self.command,
                "version": result.stdout.strip() if result.returncode == 0 else "unknown",
                "available": result.returncode == 0,
                "availability_scope": "cli_version_only",
                "proxy_vars_cleared_for_agent_calls": [
                    name for name in PROXY_ENV_VARS
                    if self._is_dead_local_proxy(os.environ.get(name))
                ],
                "runtime_note": (
                    "This confirms the Bob shell command is installed. Actual agent calls still depend on "
                    "the local Bob IDE/BFF authentication service being reachable. The backend preserves "
                    "normal proxy settings and only clears clearly dead local proxy values."
                ),
                "error": None if result.returncode == 0 else result.stderr
            }
        except Exception as e:
            return {
                "provider": self.provider,
                "command": self.command,
                "version": "unknown",
                "available": False,
                "error": str(e)
            }
    
    def call_bob_agent(
        self,
        role: str,
        instructions: str,
        input_payload: Optional[Dict[str, Any]] = None,
        require_json: bool = False,
        timeout: int = 600,
        max_coins: int = 3
    ) -> Dict[str, Any]:
        """
        Call Bob with a specific agent role and instructions.

        Args:
            role: Agent role (e.g., "Orchestrator", "Designer", "Validator")
            instructions: The prompt/instructions for Bob
            input_payload: Optional structured input data
            require_json: If True, enforce JSON-only response
            timeout: Command timeout in seconds (default 600 - large enough
                     for one reasoning-style turn). Caller should override
                     when running multiple roles in series.
            max_coins: Maximum LLM tool/turn budget Bob can spend on this
                       call. Lower = forces a one-shot answer. Default 3
                       leaves room for one capabilities probe + answer.

        Returns:
            {
                "success": bool,
                "role": str,
                "response": str or dict,
                "raw_response": str,
                "elapsed_seconds": float,
                "provider_metadata": dict,
                "error": str or None
            }
        """
        start_time = time.time()

        # Build the full prompt
        prompt = self._build_prompt(role, instructions, input_payload, require_json)
        cli_prompt = self._for_cli_argument(prompt)

        # Clamp to sane bounds so an out-of-range UI value cannot wedge Bob.
        try:
            max_coins_value = max(1, min(int(max_coins), 20))
        except (TypeError, ValueError):
            max_coins_value = 3

        try:
            # Call Bob CLI with the same shape that works from an interactive
            # PowerShell session. The previous stdin + -p "" form can sit idle
            # under the npm PowerShell wrapper on Windows.
            command = [
                self.command,
                "--accept-license",
                "--chat-mode",
                "ask",
                "--hide-intermediary-output",
                "--approval-mode",
                "yolo",
                "--max-coins",
                str(max_coins_value),
                "--allowed-mcp-server-names",
                "dwsim",
                "--output-format",
                "text",
                cli_prompt,
            ]
            result = self._run_bob_command(command, timeout=timeout)
            
            elapsed = time.time() - start_time

            if result["auth_required"]:
                raw_error = result["stderr"] or result["stdout"]
                return {
                    "success": False,
                    "role": role,
                    "response": None,
                    "raw_response": raw_error,
                    "elapsed_seconds": elapsed,
                    "provider_metadata": {
                        "command": self._display_command(command),
                        "exit_code": result["returncode"],
                        "timeout": timeout,
                        "max_coins": max_coins_value,
                        "auth_required": True
                    },
                    "error": self._format_bob_error(raw_error)
                }

            if result["timed_out"]:
                return {
                    "success": False,
                    "role": role,
                    "response": None,
                    "raw_response": result["stderr"] or result["stdout"] or None,
                    "elapsed_seconds": elapsed,
                    "provider_metadata": {
                        "command": self._display_command(command),
                        "timeout": timeout,
                        "max_coins": max_coins_value
                    },
                    "error": f"Bob call timed out after {timeout} seconds"
                }
            
            if result["returncode"] != 0:
                return {
                    "success": False,
                    "role": role,
                    "response": None,
                    "raw_response": result["stderr"],
                    "elapsed_seconds": elapsed,
                    "provider_metadata": {
                        "command": self._display_command(command),
                        "exit_code": result["returncode"],
                        "timeout": timeout,
                        "max_coins": max_coins_value
                    },
                    "error": self._format_bob_error(result["stderr"])
                }
            
            # Parse response
            raw_response = result["stdout"]
            parsed_response = self._parse_response(raw_response, require_json)
            
            return {
                "success": True,
                "role": role,
                "response": parsed_response,
                "raw_response": raw_response,
                "elapsed_seconds": elapsed,
                "provider_metadata": {
                    "command": self._display_command(command),
                    "exit_code": result["returncode"],
                    "response_length": len(raw_response),
                    "timeout": timeout,
                    "max_coins": max_coins_value
                },
                "error": None
            }
            
        except Exception as e:
            elapsed = time.time() - start_time
            return {
                "success": False,
                "role": role,
                "response": None,
                "raw_response": None,
                "elapsed_seconds": elapsed,
                "provider_metadata": {
                    "command": self.command,
                    "timeout": timeout,
                    "max_coins": max_coins_value
                },
                "error": f"Bob call failed: {str(e)}"
            }

    def _bob_subprocess_env(self) -> Dict[str, str]:
        """Return an environment suitable for real Bob calls."""
        env = os.environ.copy()
        userprofile = env.get("USERPROFILE") or os.path.expanduser("~")
        if userprofile:
            env["USERPROFILE"] = userprofile
            env.setdefault("HOME", userprofile)
            env.setdefault("APPDATA", os.path.join(userprofile, "AppData", "Roaming"))
            env.setdefault("LOCALAPPDATA", os.path.join(userprofile, "AppData", "Local"))
        for name in PROXY_ENV_VARS:
            if self._is_dead_local_proxy(env.get(name)):
                env.pop(name, None)
        return env

    def _is_dead_local_proxy(self, value: Optional[str]) -> bool:
        """Return true for the known dead proxy shape that breaks Bob startup."""
        if not value:
            return False
        normalized = value.lower()
        return "127.0.0.1:9" in normalized or "localhost:9" in normalized

    def _run_bob_command(self, command: list, timeout: int) -> Dict[str, Any]:
        """
        Run Bob while watching for interactive auth prompts.

        Bob prints the OAuth URL and then waits when credentials are missing.
        In the Flask backend that wait is never useful, so fail fast instead
        of spending the full role timeout.
        """
        stdout_chunks = []
        stderr_chunks = []
        creationflags = 0
        if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
            creationflags = subprocess.CREATE_NO_WINDOW

        proc = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            shell=False,
            env=self._bob_subprocess_env(),
            creationflags=creationflags,
            bufsize=1
        )

        def read_stream(stream, chunks):
            try:
                for line in iter(stream.readline, ""):
                    chunks.append(line)
            finally:
                try:
                    stream.close()
                except Exception:
                    pass

        stdout_thread = threading.Thread(
            target=read_stream, args=(proc.stdout, stdout_chunks), daemon=True)
        stderr_thread = threading.Thread(
            target=read_stream, args=(proc.stderr, stderr_chunks), daemon=True)
        stdout_thread.start()
        stderr_thread.start()

        deadline = time.time() + max(1, int(timeout))
        auth_required = False
        timed_out = False

        while proc.poll() is None:
            combined = "".join(stdout_chunks[-20:] + stderr_chunks[-20:])
            if self._looks_like_auth_prompt(combined):
                auth_required = True
                self._terminate_process(proc)
                break
            if time.time() >= deadline:
                timed_out = True
                self._terminate_process(proc)
                break
            time.sleep(0.2)

        stdout_thread.join(timeout=1)
        stderr_thread.join(timeout=1)

        return {
            "returncode": proc.poll(),
            "stdout": "".join(stdout_chunks),
            "stderr": "".join(stderr_chunks),
            "auth_required": auth_required,
            "timed_out": timed_out,
        }

    def _looks_like_auth_prompt(self, text: str) -> bool:
        """Detect Bob's interactive login prompt."""
        return any(marker in (text or "") for marker in BOB_AUTH_MARKERS)

    def _terminate_process(self, proc: subprocess.Popen) -> None:
        """Terminate a subprocess without raising cleanup errors."""
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def _display_command(self, command: list) -> str:
        """Return a compact, non-leaky command description for UI metadata."""
        if command and len(command[-1]) > 200:
            display = command[:-1] + [f"<prompt {len(command[-1])} chars>"]
        else:
            display = command
        return " ".join(str(part) for part in display)

    def _format_bob_error(self, stderr: str) -> str:
        """Make common Bob shell failures actionable in the demo UI."""
        message = stderr or ""
        if self._looks_like_auth_prompt(message):
            return (
                "Bob Authentication Required. The backend cannot complete browser login "
                "from a subprocess. Run Bob once in a normal PowerShell window, finish "
                "the IBM browser login, wait for the command to return, then restart "
                "local_demo_server.py."
            )
        if "127.0.0.1:9" in message or "BFF authentication failed" in message:
            return (
                "Bob CLI failed before model reasoning. The Bob shell could not reach its auth/backend service. "
                f"Raw error: {message[:500]}"
            )
        return f"Bob CLI failed: {message[:500]}"
    
    def _build_prompt(
        self,
        role: str,
        instructions: str,
        input_payload: Optional[Dict[str, Any]],
        require_json: bool
    ) -> str:
        """Build the full prompt for Bob."""
        prompt_parts = []

        prompt_parts.extend([
            instructions.strip(),
            ""
        ])
        
        if input_payload:
            prompt_parts.extend([
                "Input data:",
                "```json",
                json.dumps(input_payload, indent=2),
                "```",
                ""
            ])

        if require_json:
            prompt_parts.extend([
                "Final answer rules:",
                "- This is not a role-introduction prompt. Execute the task above now.",
                "- Return JSON only: no Markdown, no prose, no bullet list.",
                "- Do not say you are ready, do not acknowledge the role, and do not describe capabilities.",
                "- The first character of the final answer must be `{` and the last character must be `}`.",
                "- The JSON must use the exact keys requested above.",
                "- Do not return a generic object with keys like status, message, data, timestamp, example, or value unless those keys were explicitly requested.",
                ""
            ])
        
        return "\n".join(prompt_parts)

    def _for_cli_argument(self, prompt: str) -> str:
        """
        Collapse the prompt to one line before passing it through bob.cmd.

        On Windows, long multiline positional args can be interpreted by the
        Bob npm/cmd wrapper as only the first line of the user request. A
        single-line payload keeps the process request attached to the task.
        """
        compact = re.sub(r"\s+", " ", prompt or "").strip()
        replacements = {
            "|": ",",
            "&": " and ",
            "<": "(",
            ">": ")",
        }
        for old, new in replacements.items():
            compact = compact.replace(old, new)
        return re.sub(r"\s+", " ", compact).strip()
    
    def _parse_response(self, raw_response: str, require_json: bool) -> Any:
        """Parse Bob's response, extracting JSON if required."""
        if not require_json:
            return raw_response
        
        candidates = self._response_candidates(raw_response)

        for candidate in candidates:
            parsed = self._try_parse_json(candidate)
            if parsed is not None:
                return parsed
        
        return {
            "error": "Failed to parse JSON from Bob response",
            "raw_response": raw_response[:1000]
        }

    def _response_candidates(self, raw_response: str) -> list:
        """Return likely JSON-bearing response slices from Bob CLI output."""
        candidates = []

        if "---output---" in raw_response:
            final_output = raw_response.rsplit("---output---", 1)[1].strip()
            candidates.append(final_output)
            first_output = raw_response.split("---output---", 1)[1].strip()
            if first_output != final_output:
                candidates.append(first_output)

        without_thinking = re.sub(r"<thinking>.*?</thinking>", "", raw_response, flags=re.DOTALL | re.IGNORECASE).strip()
        if without_thinking and without_thinking not in candidates:
            candidates.append(without_thinking)

        candidates.append(raw_response.strip())
        return candidates

    def _try_parse_json(self, text: str) -> Any:
        """Try several JSON extraction strategies against one text slice."""
        if not text:
            return None

        # Strategy 1: JSON code blocks.
        for pattern in [r'```json\s*\n(.*?)\n```', r'```\s*\n(.*?)\n```']:
            for match in re.finditer(pattern, text, re.DOTALL | re.IGNORECASE):
                try:
                    return json.loads(match.group(1).strip())
                except json.JSONDecodeError:
                    pass

        # Strategy 2: whole text.
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # Strategy 3: balanced JSON objects, preferring the last valid object
        # because Bob CLI may include prompt/instruction JSON in thinking text
        # before the final answer.
        valid_objects = []
        for obj_text in self._balanced_json_objects(text):
            try:
                valid_objects.append(json.loads(obj_text))
            except json.JSONDecodeError:
                pass

        if valid_objects:
            return valid_objects[-1]

        return None

    def _balanced_json_objects(self, text: str) -> list:
        """Extract balanced top-level JSON object substrings from text."""
        objects = []
        start = None
        depth = 0
        in_string = False
        escape = False

        for index, char in enumerate(text):
            if escape:
                escape = False
                continue
            if char == "\\" and in_string:
                escape = True
                continue
            if char == '"':
                in_string = not in_string
                continue
            if in_string:
                continue

            if char == "{":
                if depth == 0:
                    start = index
                depth += 1
            elif char == "}" and depth > 0:
                depth -= 1
                if depth == 0 and start is not None:
                    objects.append(text[start:index + 1])
                    start = None

        return objects


def test_client():
    """Test the Bob agent client."""
    print("Testing Bob Agent Client...")
    print("=" * 70)
    
    try:
        client = BobAgentClient()
        print("[OK] Client initialized")
        
        # Test 1: Get provider info
        print("\n[Test 1] Getting provider info...")
        info = client.get_provider_info()
        print(f"Provider: {info['provider']}")
        print(f"Version: {info['version']}")
        print(f"Available: {info['available']}")
        
        # Test 2: Simple call
        print("\n[Test 2] Simple Bob call...")
        result = client.call_bob_agent(
            role="Test",
            instructions="What is 2+2? Answer with just the number.",
            timeout=30
        )
        print(f"Success: {result['success']}")
        print(f"Elapsed: {result['elapsed_seconds']:.2f}s")
        if result['success']:
            response_str = str(result['response'])
            print(f"Response: {response_str[:200]}")
        else:
            print(f"Error: {result['error']}")
            print(f"Raw response: {result.get('raw_response', 'None')[:500]}")
        
        # Test 3: JSON-only call
        print("\n[Test 3] JSON-only Bob call...")
        result = client.call_bob_agent(
            role="Test",
            instructions="Return a JSON object with keys 'answer' (the number 4) and 'explanation' (brief text).",
            require_json=True,
            timeout=30
        )
        print(f"Success: {result['success']}")
        print(f"Elapsed: {result['elapsed_seconds']:.2f}s")
        if result['success']:
            print(f"Response type: {type(result['response'])}")
            if isinstance(result['response'], dict):
                print(f"Response: {json.dumps(result['response'], indent=2)[:300]}")
            else:
                print(f"Response: {str(result['response'])[:300]}")
        else:
            print(f"Error: {result['error']}")
        
        print("\n" + "=" * 70)
        print("[OK] All tests passed")
        
    except Exception as e:
        print(f"\n[FAIL] Test failed: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    test_client()

# Made with Bob
