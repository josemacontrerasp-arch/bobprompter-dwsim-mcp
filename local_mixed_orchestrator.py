"""
Mixed-role Orchestrator - per-agent Bob/deterministic/skip selection.

Drives the existing LocalBobOrchestrator (Bob) and IntentAdapter +
DwsimMcpClient (deterministic) so the web UI can choose, per agent role,
whether each step uses Bob, deterministic Python, or is skipped.

Roles:
    orchestrator   : interpret prompt -> intent + workflow label  (bob | deterministic | skip)
    designer       : produce FlowsheetSpec                        (bob | deterministic)
    validator      : check spec semantically + structurally       (bob | deterministic | skip)
    builder_planner: optional Bob commentary on the build plan    (bob | skip)
    builder        : ALWAYS deterministic MCP create_flowsheet_from_spec
    reporter       : produce markdown report                      (bob | deterministic | skip)

Designer is required (can't skip - everything downstream needs a spec).
Builder is always deterministic (it must call MCP to actually build).
"""

import os
import json
import traceback
from datetime import datetime
from typing import Dict, Any, List, Optional

from local_bob_orchestrator import LocalBobOrchestrator
from local_intent_adapter import IntentAdapter
from local_dwsim_mcp_client import DwsimMcpClient


VALID_MODES = {"bob", "deterministic", "skip"}

DEFAULT_ROLES: Dict[str, str] = {
    "orchestrator":    "bob",
    "designer":        "bob",
    "validator":       "bob",
    "builder_planner": "bob",
    "reporter":        "bob",
}

# Roles that are allowed to be skipped entirely.
SKIPPABLE_ROLES = {"orchestrator", "validator", "builder_planner", "reporter"}

# Roles that have a meaningful Bob path.
BOBBABLE_ROLES = {"orchestrator", "designer", "validator", "builder_planner", "reporter"}

# Roles that have a meaningful deterministic path.
DETERMINISTIC_ROLES = {"orchestrator", "designer", "validator", "reporter"}


def normalize_role_mode(role: str, mode: Any) -> str:
    """Coerce a single role's mode string into a valid value."""
    if mode is None:
        return DEFAULT_ROLES.get(role, "skip")
    value = str(mode).strip().lower()
    if value not in VALID_MODES:
        return DEFAULT_ROLES.get(role, "skip")
    if value == "skip" and role not in SKIPPABLE_ROLES:
        return DEFAULT_ROLES.get(role, "deterministic")
    if value == "bob" and role not in BOBBABLE_ROLES:
        return "deterministic"
    if value == "deterministic" and role not in DETERMINISTIC_ROLES:
        return "skip"
    return value


def normalize_roles_config(roles: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """Return a fully-populated, normalized roles config."""
    out: Dict[str, str] = {}
    src = roles or {}
    for role, default in DEFAULT_ROLES.items():
        out[role] = normalize_role_mode(role, src.get(role, default))
    return out


class MixedRoleOrchestrator:
    """Pipeline that lets each role be Bob, deterministic, or skipped."""

    def __init__(self, project_root: str = None, mcp_client: DwsimMcpClient = None):
        self.project_root = project_root or os.path.abspath(os.path.dirname(__file__))
        self.mcp_client = mcp_client if mcp_client is not None else DwsimMcpClient()
        self.bob = LocalBobOrchestrator(project_root=self.project_root, mcp_client=self.mcp_client)
        self.intent_adapter = IntentAdapter()

    # ------------------------------------------------------------------
    # Public entrypoint
    # ------------------------------------------------------------------
    def run(self, prompt: str, roles: Optional[Dict[str, Any]] = None,
            bob_timeout: int = 600, max_coins: int = 3) -> Dict[str, Any]:
        roles_config = normalize_roles_config(roles)
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

        # Configure the underlying Bob orchestrator's per-call budget.
        self.bob.configure_bob_budget(timeout=bob_timeout, max_coins=max_coins)
        self.bob.events = []
        self.bob.debug_state = {
            "prompt": prompt,
            "roles_config": dict(roles_config),
            "bob_timeout": self.bob.bob_timeout,
            "max_coins": self.bob.bob_max_coins,
        }

        try:
            # ----- 1. Orchestrator -------------------------------------
            interpretation = self._step_orchestrator(prompt, roles_config["orchestrator"])
            if interpretation is None:
                return self._error_response(run_id, prompt, roles_config,
                                            "Orchestrator failed")
            self.bob.debug_state["bob_interpretation"] = interpretation

            # ----- 2. Designer -----------------------------------------
            spec = self._step_designer(prompt, interpretation, roles_config["designer"])
            if spec is None:
                return self._error_response(run_id, prompt, roles_config,
                                            "Designer failed")
            self.bob.debug_state["designer_spec"] = spec

            # ----- 3. Validator ----------------------------------------
            normalized_spec = self._step_validator(spec, roles_config["validator"])
            if normalized_spec is None:
                return self._error_response(run_id, prompt, roles_config,
                                            "Validator failed")
            self.bob.debug_state["validated_spec"] = normalized_spec

            # ----- 4. Builder Planner (optional) -----------------------
            self._step_builder_planner(normalized_spec, roles_config["builder_planner"])

            # ----- 5. Builder (always MCP) -----------------------------
            build_result = self._step_builder(normalized_spec)
            if not build_result.get("success"):
                return self._error_response(run_id, prompt, roles_config,
                                            "Builder failed",
                                            build_result=build_result)
            self.bob.debug_state["builder_execution"] = build_result

            # ----- 6. Reporter -----------------------------------------
            markdown = self._step_reporter(build_result, roles_config["reporter"])

            response = {
                "success": True,
                "run_id": run_id,
                "workflow": interpretation.get("workflow", "flowsheet_spec"),
                "events": self.bob.events,
                "bob_interpretation": interpretation,
                "spec": normalized_spec,
                "case_file": build_result.get("case_file"),
                "streams": build_result.get("streams", {}),
                "units": build_result.get("units", {}),
                "markdown_report": markdown,
                "warnings": self._collect_warnings(build_result),
                "errors": [],
                "roles_config": roles_config,
                "bob_timeout": self.bob.bob_timeout,
                "max_coins": self.bob.bob_max_coins,
            }
            self.bob._write_debug_file(run_id, response)
            return response

        except Exception as e:
            return {
                "success": False,
                "run_id": run_id,
                "events": self.bob.events,
                "errors": [f"Mixed orchestrator error: {str(e)}"],
                "traceback": traceback.format_exc(),
                "roles_config": roles_config,
            }

    # ------------------------------------------------------------------
    # Per-role steps
    # ------------------------------------------------------------------
    def _step_orchestrator(self, prompt: str, mode: str) -> Optional[Dict[str, Any]]:
        if mode == "skip":
            self._add_skip_event("Orchestrator",
                                 "Skipped — prompt sent straight to Designer.")
            return {
                "workflow": "flowsheet_spec",
                "compounds": [],
                "unit_sequence": [],
                "missing_information": [],
                "confidence": "skipped",
                "skipped": True,
            }
        if mode == "deterministic":
            interp = self.intent_adapter.interpret_prompt(prompt)
            self._add_event("Orchestrator", "completed" if interp.get("success") else "failed",
                            "Deterministic intent classifier",
                            data={"interpretation": interp},
                            bob_call=False)
            if interp.get("success"):
                return {
                    "workflow": interp.get("workflow") or "flowsheet_spec",
                    "compounds": [],
                    "unit_sequence": [],
                    "missing_information": [],
                    "confidence": "deterministic",
                    "raw_intent": interp,
                }
            # Fall back to a generic flowsheet_spec route so Bob Designer can
            # still take a shot at any prompt.
            return {
                "workflow": "flowsheet_spec",
                "compounds": [],
                "unit_sequence": [],
                "missing_information": [],
                "confidence": "deterministic_fallback",
                "raw_intent": interp,
            }
        # Bob mode
        result = self.bob._call_orchestrator(prompt)
        if not result.get("success"):
            return None
        return result.get("interpretation")

    def _step_designer(self, prompt: str, interpretation: Dict[str, Any],
                       mode: str) -> Optional[Dict[str, Any]]:
        if mode == "deterministic":
            interp = self.intent_adapter.interpret_prompt(prompt)
            if not interp.get("success"):
                self._add_event("Designer", "failed",
                                "Deterministic Designer cannot represent this prompt — pick Bob Designer.",
                                data={"errors": interp.get("errors", [])},
                                bob_call=False)
                return None
            spec = interp.get("spec")
            self._add_event("Designer", "completed",
                            f"Deterministic spec ({len(spec.get('objects', []))} objects)",
                            data={"spec": spec},
                            bob_call=False)
            return spec
        # Bob mode
        result = self.bob._call_designer(prompt, interpretation or {})
        if not result.get("success"):
            return None
        return result.get("spec")

    def _step_validator(self, spec: Dict[str, Any], mode: str) -> Optional[Dict[str, Any]]:
        if mode == "skip":
            self._add_skip_event("Validator",
                                 "Skipped — spec sent straight to Builder.")
            return spec
        if mode == "deterministic":
            mcp_validation = self.mcp_client.validate_flowsheet_spec(spec)
            ok = mcp_validation.get("success")
            self._add_event("Validator", "completed" if ok else "failed",
                            "Deterministic MCP validation"
                            if ok else "MCP spec validation failed",
                            data={
                                "mcp_tool_calls": [self.bob._mcp_summary(mcp_validation, "validate spec")],
                                "errors": mcp_validation.get("errors", []),
                            },
                            bob_call=False)
            if not ok:
                return None
            return mcp_validation.get("data", {}).get("normalized_spec", spec)
        # Bob mode (also runs MCP validation internally)
        result = self.bob._call_validator(spec)
        if not result.get("success"):
            return None
        return result.get("normalized_spec", spec)

    def _step_builder_planner(self, spec: Dict[str, Any], mode: str) -> None:
        if mode == "skip":
            self._add_skip_event("Builder Planner",
                                 "Skipped — Builder will execute directly.")
            return
        if mode == "deterministic":
            # Builder Planner has no real deterministic logic. Insert a
            # synthetic event so the timeline stays honest.
            self._add_event("Builder Planner", "completed",
                            "Skipped Bob — deterministic build plan: call dwsim_create_flowsheet_from_spec.",
                            data={"plan": {"tool": "create_flowsheet_from_spec", "ready": True}},
                            bob_call=False)
            return
        # Bob mode
        self.bob._call_builder_planner(spec)

    def _step_builder(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        return self.bob._execute_builder(spec)

    def _step_reporter(self, build_result: Dict[str, Any], mode: str) -> str:
        if mode == "skip":
            self._add_skip_event("Reporter",
                                 "Skipped — no markdown report generated.")
            return self.bob._generate_fallback_report(build_result)
        if mode == "deterministic":
            mcp_report = self.mcp_client.format_flowsheet_report(build_result)
            markdown = (mcp_report.get("data", {}).get("markdown")
                        or self.bob._generate_fallback_report(build_result))
            self._add_event("Reporter", "completed",
                            "Deterministic MCP report",
                            data={"mcp_tool_calls": [self.bob._mcp_summary(mcp_report, "report")]},
                            bob_call=False)
            return markdown
        # Bob mode
        result = self.bob._call_reporter(build_result)
        return result.get("markdown") or self.bob._generate_fallback_report(build_result)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _add_event(self, agent: str, status: str, message: str,
                   data: Optional[Dict[str, Any]] = None,
                   bob_call: bool = False) -> None:
        self.bob.events.append({
            "agent": agent,
            "status": status,
            "message": message,
            "elapsed_seconds": 0,
            "bob_call": bool(bob_call),
            "provider_metadata": {} if bob_call else {"transport": "stdio", "server": "dwsim_mcp_server.py"},
            "data": data or {},
        })

    def _add_skip_event(self, agent: str, message: str) -> None:
        self.bob.events.append({
            "agent": agent,
            "status": "skipped",
            "message": message,
            "elapsed_seconds": 0,
            "bob_call": False,
            "provider_metadata": {},
            "data": {"skipped": True},
        })

    def _collect_warnings(self, build_result: Dict[str, Any]) -> List[str]:
        warnings: List[str] = []
        for event in self.bob.events:
            if event.get("bob_call") and event.get("status") not in ("completed", "skipped"):
                warnings.append(f"{event['agent']} had issues: {event.get('message')}")
        warnings.extend(str(w) for w in build_result.get("warnings", []) or [])
        return warnings

    def _error_response(self, run_id: str, prompt: str,
                        roles_config: Dict[str, str], error_msg: str,
                        build_result: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return {
            "success": False,
            "run_id": run_id,
            "workflow": (self.bob.debug_state.get("bob_interpretation") or {}).get("workflow"),
            "events": self.bob.events,
            "bob_interpretation": self.bob.debug_state.get("bob_interpretation"),
            "spec": (self.bob.debug_state.get("validated_spec")
                     or self.bob.debug_state.get("designer_spec")),
            "build_result": (build_result or {}).get("build_result"),
            "case_file": None,
            "streams": {},
            "units": {},
            "markdown_report": None,
            "warnings": [],
            "errors": [
                f"{event.get('agent', 'Agent')}: {event.get('message', 'failed')}"
                for event in self.bob.events
                if event.get("status") == "failed"
            ] or [error_msg],
            "roles_config": roles_config,
            "debug": self.bob.debug_state,
        }


# Made with Bob
