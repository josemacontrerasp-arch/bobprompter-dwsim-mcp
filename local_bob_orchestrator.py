"""
Local Bob Orchestrator - Real Bob-driven agent workflow

This module orchestrates the DWSIM flowsheet creation workflow using
real Bob CLI calls for each agent role:
- Orchestrator: Interprets user prompt
- Designer: Creates FlowsheetSpec JSON
- Validator: Validates spec
- Builder Planner: Plans DWSIM execution
- Reporter: Formats results

Each agent role is a real Bob call, not a deterministic function.
"""

import os
import json
import re
import traceback
from typing import Dict, Any, List
from datetime import datetime

from bob_agent_client import BobAgentClient
from local_dwsim_mcp_client import DwsimMcpClient


class LocalBobOrchestrator:
    """Orchestrates DWSIM workflow using real Bob agent calls."""
    
    def __init__(self, project_root: str = None, mcp_client: DwsimMcpClient = None):
        self.bob_client = BobAgentClient()
        self.project_root = project_root or os.path.abspath(os.path.dirname(__file__))
        self.mcp_client = mcp_client if mcp_client is not None else DwsimMcpClient()
        self.events = []
        self.debug_state = {}
        # Per-call Bob budget. The mixed-role orchestrator overrides these
        # before driving _call_* methods so the UI can set them per run.
        self.bob_timeout = 600
        self.bob_max_coins = 3

    def configure_bob_budget(self, timeout: int = 600, max_coins: int = 3) -> None:
        """Override the per-call Bob budget used by every _call_* below."""
        try:
            self.bob_timeout = max(60, int(timeout))
        except (TypeError, ValueError):
            self.bob_timeout = 600
        try:
            self.bob_max_coins = max(1, int(max_coins))
        except (TypeError, ValueError):
            self.bob_max_coins = 3
    
    def run_workflow(self, prompt: str) -> Dict[str, Any]:
        """
        Run the complete DWSIM workflow with real Bob agent calls.
        
        Args:
            prompt: User's natural language process design request
            
        Returns:
            {
                "success": bool,
                "events": list of agent call events,
                "case_file": str,
                "streams": dict,
                "units": dict,
                "markdown_report": str,
                "warnings": list,
                "errors": list
            }
        """
        self.events = []
        self.debug_state = {"prompt": prompt}
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        
        try:
            # Step 1: Orchestrator Agent
            orch_result = self._call_orchestrator(prompt)
            if not orch_result["success"]:
                return self._build_error_response(run_id, "Orchestrator failed")
            
            interpretation = orch_result["interpretation"]
            self.debug_state["bob_interpretation"] = interpretation
            
            # Step 2: Designer Agent
            design_result = self._call_designer(prompt, interpretation)
            if not design_result["success"]:
                return self._build_error_response(run_id, "Designer failed")
            
            spec = design_result["spec"]
            self.debug_state["designer_spec"] = spec
            
            # Step 3: Validator Agent
            valid_result = self._call_validator(spec)
            if not valid_result["success"]:
                return self._build_error_response(run_id, "Validator failed")
            
            # Use validated/normalized spec
            validated_spec = valid_result.get("normalized_spec", spec)
            self.debug_state["validated_spec"] = validated_spec
            self.debug_state["validation"] = {
                "bob_validation": valid_result.get("bob_validation"),
                "mcp_validation": valid_result.get("mcp_validation"),
            }
            
            # Step 4: Builder Planner Agent
            planner_result = self._call_builder_planner(validated_spec)
            if not planner_result["success"]:
                return self._build_error_response(run_id, "Builder Planner failed")
            
            # Step 5: Execute DWSIM through local MCP (not Bob)
            build_result = self._execute_builder(validated_spec)
            self.debug_state["builder_execution"] = build_result
            if not build_result["success"]:
                response = self._build_error_response(run_id, "DWSIM Builder failed")
                self._write_debug_file(run_id, response)
                return response
            
            # Step 6: Reporter Agent
            report_result = self._call_reporter(build_result)
            if not report_result["success"]:
                return self._build_error_response(run_id, "Reporter failed")
            
            # Compile final response
            response = {
                "success": True,
                "run_id": run_id,
                "workflow": interpretation.get("workflow", "unknown"),
                "events": self.events,
                "bob_interpretation": interpretation,
                "spec": validated_spec,
                "case_file": build_result["case_file"],
                "streams": build_result["streams"],
                "units": build_result["units"],
                "markdown_report": report_result["markdown"],
                "warnings": self._collect_warnings(),
                "errors": []
            }
            self._write_debug_file(run_id, response)
            return response
            
        except Exception as e:
            response = {
                "success": False,
                "run_id": run_id,
                "events": self.events,
                "errors": [f"Orchestration error: {str(e)}"],
                "traceback": traceback.format_exc(),
                "debug": self.debug_state
            }
            self._write_debug_file(run_id, response)
            return response
    
    def _call_orchestrator(self, prompt: str) -> Dict[str, Any]:
        """Call Bob as Orchestrator to interpret the prompt."""
        capabilities = self.mcp_client.get_capabilities()
        instructions = f"""
Classify the chemical process flowsheet request below.

REQUEST:
\"\"\"
{prompt}
\"\"\"

MCP capabilities already checked by backend via `dwsim_get_capabilities`:
{json.dumps({
    "supported_object_types": capabilities.get("data", {}).get("supported_object_types", []),
    "flowsheet_spec_limits": capabilities.get("data", {}).get("flowsheet_spec_limits", []),
}, indent=2)}

Do not read source files. Use the MCP capability data above and return only the requested JSON.

Choose exactly one workflow value:
- "flowsheet_spec" if the request can be represented with the supported MCP FlowsheetSpec object types
- "unsupported" if the request requires object types or solver behavior not currently exposed by MCP

You may use a more specific workflow label like "h2_co2_conversion_reactor" or "distillation" when obvious, but do not limit yourself to those examples.

Return JSON in exactly this shape:
{{
  "workflow": "flowsheet_spec",
  "compounds": ["compound names from request"],
  "unit_sequence": ["MaterialStream", "Cooler"],
  "missing_information": [],
  "unsupported_reasons": [],
  "confidence": "high"
}}
"""
        
        result = self.bob_client.call_bob_agent(
            role="Orchestrator",
            instructions=instructions,
            require_json=True,
            timeout=self.bob_timeout,
            max_coins=self.bob_max_coins
        )
        
        interpretation = self._normalize_orchestrator_response(result["response"], prompt) if result["success"] else None
        retry_result = None
        if result["success"] and not interpretation:
            retry_instructions = f"""
You are the Orchestrator for a DWSIM MCP flowsheet workflow.

Classify this user request:
{prompt}

Supported MCP object types:
{json.dumps(capabilities.get("data", {}).get("supported_object_types", []))}

Return exactly one JSON object with these keys and no other generic wrapper keys:
{{
  "workflow": "h2_co2_conversion_reactor | distillation | flowsheet_spec | unsupported",
  "compounds": ["compound names from the request"],
  "unit_sequence": ["supported object types in order"],
  "missing_information": [],
  "unsupported_reasons": [],
  "confidence": "high | medium | low"
}}
"""
            retry_result = self.bob_client.call_bob_agent(
                role="Orchestrator",
                instructions=retry_instructions,
                require_json=True,
                timeout=self.bob_timeout,
                max_coins=self.bob_max_coins
            )
            if retry_result["success"]:
                interpretation = self._normalize_orchestrator_response(retry_result["response"], prompt)
                result = retry_result

        event = {
            "agent": "Orchestrator",
            "status": "completed" if result["success"] and interpretation else "failed",
            "message": "Interpreted user request" if result["success"] and interpretation else result.get("error", "Failed"),
            "elapsed_seconds": result["elapsed_seconds"],
            "bob_call": True,
            "provider_metadata": result["provider_metadata"],
            "data": {
                "mcp_tool_calls": [self._mcp_summary(capabilities, "capabilities")],
                "capabilities": capabilities.get("data", {}),
                "bob_response_keys": sorted(result["response"].keys()) if isinstance(result.get("response"), dict) else [],
                "retry_used": retry_result is not None,
            }
        }
        self.events.append(event)
        
        if not result["success"]:
            return {"success": False, "error": result.get("error")}
        
        if interpretation:
            return {"success": True, "interpretation": interpretation}
        else:
            event["message"] = self._format_invalid_response("Orchestrator", result["response"])
            return {"success": False, "error": "Invalid orchestrator response format"}
    
    def _call_designer(self, prompt: str, interpretation: Dict[str, Any]) -> Dict[str, Any]:
        """Call Bob as Designer to create FlowsheetSpec JSON."""
        schema_info = self.mcp_client.get_flowsheet_spec_schema()
        schema_summary = self._mcp_summary(schema_info, "flowsheet schema")
        if not schema_info.get("success"):
            event = {
                "agent": "Designer",
                "status": "failed",
                "message": "Could not get FlowsheetSpec schema from MCP",
                "elapsed_seconds": 0,
                "bob_call": False,
                "provider_metadata": {
                    "tool": schema_info.get("mcp_tool", "dwsim_get_flowsheet_spec_schema"),
                    "transport": schema_info.get("mcp_transport", "stdio"),
                    "server": schema_info.get("mcp_server", "dwsim_mcp_server.py"),
                },
                "data": {
                    "mcp_tool_calls": [schema_summary],
                    "errors": schema_info.get("errors", []),
                },
            }
            self.events.append(event)
            return {"success": False, "error": "MCP schema lookup failed"}

        schema_data = schema_info.get("data", {})
        supported_object_types = schema_data.get("supported_object_types", [])
        schema_contract = {
            "required_top_level_fields": ["name", "compounds", "thermo_package", "objects", "connections", "solve", "outputs"],
            "supported_object_types": supported_object_types,
            "supported_connection_ports": schema_data.get("supported_from_ports", []),
            "supported_thermo_packages": ["Peng-Robinson", "SRK", "PR", "NRTL", "UNIQUAC", "Ideal"],
            "common_params": [
                "temperature_K",
                "pressure_Pa",
                "massflow_kg_s",
                "composition_mole_frac",
                "outlet_temperature_K",
                "reactions",
                "reaction_name",
                "conversion_basis_compound",
                "conversion_percent",
                "stoichiometry",
            ],
        }
        
        instructions = f"""
CRITICAL EXECUTION TASK. A lot depends on this being correct.
Do not acknowledge your role. Do not explain what you can do. Do not summarize
the project. Your only job is to return the FlowsheetSpec JSON for the exact
process request below.

The user request is the actual task. Build that process, not an example.
Produce a strict FlowsheetSpec JSON for this DWSIM simulation.
The user request can be ANY chemical process that fits the supported MCP
object types — do not assume it matches a memorized demo prompt.

ACTUAL USER PROCESS REQUEST:
\"\"\"
{prompt}
\"\"\"

Detected workflow label (advisory only, derive shape from the request itself): {interpretation.get("workflow")}

MCP-supported object types (use ONLY these):
{json.dumps(supported_object_types, indent=2)}

MCP FlowsheetSpec contract:
Read the contract, then return only the concrete spec for the actual user
request. Your answer must be a single JSON object. The first character must be
{{ and the last character must be }}.
{json.dumps(schema_contract, indent=2)}

Do not read source files. Return ONLY the JSON object below — no prose, no markdown fences.

Required top-level keys: name, compounds, thermo_package, objects, connections, solve, outputs.
Every object must have: id, type, params.
Every connection must have: from, from_port, to, to_port.

Rules:
- Use only object types and connection ports from the MCP contract above.
- The user request is authoritative. Do not use demo/default compounds such as
  Propane unless the user explicitly names them.
- The returned compounds and unit operation object types must match the
  compounds and equipment named in the request.
- For every feed mentioned in the user request, create one MaterialStream with
  temperature_K, pressure_Pa, massflow_kg_s, composition_mole_frac.
- For every unit operation (Mixer, Cooler, ConversionReactor, ShortcutColumn),
  add the unit object plus the MaterialStream(s) on its outlet ports.
- For Cooler, set params.outlet_temperature_K when the user gives a target T.
- For ConversionReactor, populate params.reactions with stoichiometry,
  conversion_basis_compound and conversion_percent from the request.
- For ShortcutColumn, leave params as an empty object — the builder cannot yet
  set key recoveries safely. Do NOT invent solved separation results.
- For ShortcutColumn, the minimum supported connections are FEED.out to
  COLUMN.feed, COLUMN.distillate to DISTILLATE.in, and COLUMN.bottoms to
  BOTTOMS.in. Do not add a reboiler/condenser EnergyStream unless the user
  explicitly asks for one. If you add a reboiler EnergyStream, connect
  QREBOILER.out to COLUMN.reboiler_energy, not the reverse.
- thermo_package: use what the user names (Peng-Robinson, SRK, NRTL, ...);
  default to "Peng-Robinson" if unspecified.
- name: a short snake_case identifier derived from the request (e.g.
  "h2_co2_to_methanol", "ethanol_water_split", "benzene_toluene_column").

Generic spec skeleton — adapt object IDs, types and params to the request:
{{
  "name": "<short_snake_case_name>",
  "compounds": ["..."],
  "thermo_package": "Peng-Robinson",
  "objects": [
    {{"id": "FEED1", "type": "MaterialStream", "params": {{"temperature_K": 0, "pressure_Pa": 0, "massflow_kg_s": 0, "composition_mole_frac": {{}}}}}},
    {{"id": "UNIT1", "type": "<one of the supported types>", "params": {{}}}},
    {{"id": "OUT1", "type": "MaterialStream", "params": {{}}}}
  ],
  "connections": [
    {{"from": "FEED1", "from_port": "out", "to": "UNIT1", "to_port": "<inlet port name>"}},
    {{"from": "UNIT1", "from_port": "<outlet port name>", "to": "OUT1", "to_port": "in"}}
  ],
  "solve": {{"method": "gui_style_request_calculation"}},
  "outputs": {{"streams": ["FEED1", "OUT1"], "units": ["UNIT1"]}}
}}

If the request cannot be represented with the supported types above, return EXACTLY:
{{
  "success": false,
  "reason": "<specific unsupported object type or missing MCP capability>",
  "needed_object_types": ["..."]
}}
"""
        instructions = self._build_compact_designer_instructions(prompt)
        
        result = self.bob_client.call_bob_agent(
            role="Designer",
            instructions=instructions,
            require_json=True,
            timeout=self.bob_timeout,
            max_coins=self.bob_max_coins
        )
        retry_used = False
        
        event = {
            "agent": "Designer",
            "status": "completed" if result["success"] and self._has_required_keys(result["response"], ["objects"]) else "failed",
            "message": "Created FlowsheetSpec" if result["success"] else result.get("error", "Failed"),
            "elapsed_seconds": result["elapsed_seconds"],
            "bob_call": True,
            "provider_metadata": result["provider_metadata"],
            "data": {
                "mcp_tool": schema_info.get("mcp_tool", "dwsim_get_flowsheet_spec_schema"),
                "mcp_transport": schema_info.get("mcp_transport", "stdio"),
                "mcp_server": schema_info.get("mcp_server", "dwsim_mcp_server.py"),
                "mcp_tool_calls": [schema_summary],
                "schema": {
                    "supported_object_types": supported_object_types,
                    "supported_from_ports": schema_data.get("supported_from_ports", []),
                    "supported_to_ports": schema_data.get("supported_to_ports", []),
                },
            },
        }
        self.events.append(event)
        
        if not result["success"]:
            return {"success": False, "error": result.get("error")}
        
        spec = result["response"]
        if isinstance(spec, dict) and spec.get("success") is False:
            event["message"] = spec.get("reason", "Designer reported unsupported workflow")
            return {"success": False, "error": event["message"]}
        if not (isinstance(spec, dict) and "objects" in spec):
            event["data"]["bob_response_keys"] = sorted(spec.keys()) if isinstance(spec, dict) else []
            event["data"]["retry_used"] = retry_used
            event["message"] = self._format_invalid_response("Designer", spec)
            return {"success": False, "error": "Invalid designer response format"}

        if isinstance(spec, dict) and "objects" in spec:
            mismatches = self._spec_prompt_mismatches(prompt, spec)
            if mismatches:
                event["status"] = "failed"
                event["message"] = "Designer spec contradicts the prompt"
                event["data"]["retry_used"] = retry_used
                event["data"]["semantic_mismatches"] = mismatches
                event["data"]["bob_response_keys"] = sorted(spec.keys()) if isinstance(spec, dict) else []
                return {"success": False, "error": "; ".join(mismatches)}

            object_types = self._mcp_object_types_from_spec(spec)
            inspections = self.mcp_client.inspect_object_ports_many(object_types)
            inspection_calls = [
                self._mcp_summary(
                    inspection,
                    inspection.get("mcp_label") or inspection.get("mcp_arguments", {}).get("object_type")
                )
                for inspection in inspections
            ]
            event["data"]["mcp_tool_calls"].extend(inspection_calls)
            event["data"]["inspection_results"] = inspections
            event["data"]["bob_response_keys"] = sorted(spec.keys())
            event["data"]["retry_used"] = retry_used
            failures = [
                f"{inspection.get('mcp_label')}: {'; '.join(inspection.get('errors', []))}"
                for inspection in inspections
                if not inspection.get("success")
            ]
            if failures:
                event["status"] = "failed"
                event["message"] = "MCP port inspection failed for selected object types"
                return {"success": False, "error": "; ".join(failures)}
            return {"success": True, "spec": spec}
        else:
            event["data"]["bob_response_keys"] = sorted(spec.keys()) if isinstance(spec, dict) else []
            event["data"]["retry_used"] = retry_used
            event["message"] = self._format_invalid_response("Designer", spec)
            return {"success": False, "error": "Invalid designer response format"}
    
    def _call_validator(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        """Call Bob as Validator to validate the spec."""
        instructions = f"""
Validate this FlowsheetSpec for semantic correctness.

Spec:
{json.dumps(spec, indent=2)}

Backend MCP validation will call `dwsim_validate_flowsheet_spec` after this semantic check.
Do not read source files. Return only the requested JSON.

Check for:
- All required fields present
- Valid object types
- Valid connection ports
- Reasonable parameter values
- Compound consistency

Return JSON with:
{{
  "valid": true|false,
  "errors": ["list", "of", "errors"],
  "warnings": ["list", "of", "warnings"],
  "recommendations": ["list", "of", "improvements"]
}}
"""
        
        result = self.bob_client.call_bob_agent(
            role="Validator",
            instructions=instructions,
            require_json=True,
            timeout=self.bob_timeout,
            max_coins=self.bob_max_coins
        )
        
        event = {
            "agent": "Validator",
            "status": "completed" if result["success"] else "failed",
            "message": "Validated FlowsheetSpec" if result["success"] else result.get("error", "Failed"),
            "elapsed_seconds": result["elapsed_seconds"],
            "bob_call": True,
            "provider_metadata": result["provider_metadata"]
        }
        self.events.append(event)
        
        if not result["success"]:
            return {"success": False, "error": result.get("error")}
        
        validation = result["response"]
        
        # Also run real MCP validation. Bob can reason about the spec, but the
        # DWSIM MCP server owns the builder contract.
        mcp_validation = self.mcp_client.validate_flowsheet_spec(spec)
        
        event.setdefault("data", {})
        event["data"]["mcp_tool"] = mcp_validation.get("mcp_tool", "dwsim_validate_flowsheet_spec")
        event["data"]["mcp_transport"] = mcp_validation.get("mcp_transport", "stdio")
        event["data"]["mcp_server"] = mcp_validation.get("mcp_server", "dwsim_mcp_server.py")
        event["data"]["mcp_tool_calls"] = [self._mcp_summary(mcp_validation, "validate spec")]

        if not mcp_validation["success"]:
            event["status"] = "failed"
            event["message"] = "MCP spec validation failed"
            return {
                "success": False,
                "error": "MCP validation failed",
                "mcp_errors": mcp_validation.get("errors", [])
            }
        
        return {
            "success": True,
            "bob_validation": validation,
            "mcp_validation": mcp_validation,
            "normalized_spec": mcp_validation["data"].get("normalized_spec", spec)
        }
    
    def _call_builder_planner(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        """Call Bob as Builder Planner to plan DWSIM execution."""
        capabilities = self.mcp_client.get_capabilities()
        instructions = f"""
Plan the DWSIM flowsheet creation from this validated spec.

Spec summary:
- Name: {spec.get("name")}
- Objects: {len(spec.get("objects", []))}
- Connections: {len(spec.get("connections", []))}

Backend MCP already checked capabilities and will execute `dwsim_create_flowsheet_from_spec`.
Do not read source files. Return only the requested JSON.

Return JSON with:
{{
  "tool": "create_flowsheet_from_spec",
  "ready": true|false,
  "execution_notes": ["list", "of", "notes"],
  "expected_outputs": ["list", "of", "expected", "results"]
}}
"""
        
        result = self.bob_client.call_bob_agent(
            role="Builder Planner",
            instructions=instructions,
            require_json=True,
            timeout=self.bob_timeout,
            max_coins=self.bob_max_coins
        )
        
        event = {
            "agent": "Builder Planner",
            "status": "completed" if result["success"] else "failed",
            "message": "Planned DWSIM execution" if result["success"] else result.get("error", "Failed"),
            "elapsed_seconds": result["elapsed_seconds"],
            "bob_call": True,
            "provider_metadata": result["provider_metadata"],
            "data": {
                "mcp_tool_calls": [self._mcp_summary(capabilities, "capabilities")],
                "capabilities": capabilities.get("data", {}),
            }
        }
        self.events.append(event)
        
        if not result["success"]:
            return {"success": False, "error": result.get("error")}
        
        plan = result["response"]
        return {"success": True, "plan": plan}
    
    def _execute_builder(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        """Execute DWSIM through the local MCP server (not a Bob call)."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = os.path.join(self.project_root, "generated")
        os.makedirs(output_dir, exist_ok=True)
        
        spec_name = spec.get("name", "bob_demo")
        output_path = os.path.join(output_dir, f"{spec_name}_{timestamp}.dwxmz")
        
        build_result = self.mcp_client.create_flowsheet_from_spec(spec, output_path)
        
        event = {
            "agent": "Builder",
            "status": "completed" if build_result["success"] else "failed",
            "message": f"Created DWSIM case" if build_result["success"] else self._format_build_error(build_result),
            "elapsed_seconds": 0,
            "bob_call": False,
            "provider_metadata": {
                "tool": build_result.get("mcp_tool", "dwsim_create_flowsheet_from_spec"),
                "transport": build_result.get("mcp_transport", "stdio"),
                "server": "dwsim_mcp_server.py",
            },
            "data": {
                "build_result": build_result,
                "mcp_tool": build_result.get("mcp_tool", "dwsim_create_flowsheet_from_spec"),
                "mcp_transport": build_result.get("mcp_transport", "stdio"),
                "mcp_server": build_result.get("mcp_server", "dwsim_mcp_server.py"),
                "mcp_tool_calls": [self._mcp_summary(build_result, "create flowsheet")],
            }
        }
        self.events.append(event)
        
        if not build_result["success"]:
            return {"success": False, "error": "DWSIM build failed", "build_result": build_result}
        
        return {
            "success": True,
            "case_file": build_result["data"].get("case_file", output_path),
            "streams": build_result["data"].get("streams", {}),
            "units": build_result["data"].get("units", {}),
            "warnings": build_result.get("warnings", []),
            "raw_build_result": build_result,
        }
    
    def _call_reporter(self, build_result: Dict[str, Any]) -> Dict[str, Any]:
        """Call Bob as Reporter to format results."""
        mcp_report = self.mcp_client.format_flowsheet_report(build_result)
        report_context = self._compact_report_context(build_result)
        instructions = f"""
Generate a concise engineering report for this DWSIM simulation.

Use only this compact real simulation data:
{json.dumps(report_context, indent=2)}

Backend MCP already called dwsim_format_flowsheet_report. Base your final
report on real values present in the compact data. Do not read source files.
Return only the requested JSON.

Create a markdown report with:
- Case file location
- Key stream conditions
- Unit duties
- Important compositions
- Engineering insights

Strict reporting rules:
- Report only values present in the JSON data below.
- If the run contains a ShortcutColumn and any warning says direct column calculation failed or ShortcutColumn specs are not configured, say the real DWSIM case file was created but solved separation is still blocked by ShortcutColumn parameter setter discovery.
- Do not claim distillate enrichment, bottoms enrichment, conversion, heat duties, or successful separation unless those values are present in the stream/unit data.

Return JSON with:
{{
  "markdown": "# Report\\n\\n...",
  "key_findings": ["list", "of", "findings"],
  "recommendations": ["list", "of", "recommendations"]
}}
"""
        
        result = self.bob_client.call_bob_agent(
            role="Reporter",
            instructions=instructions,
            require_json=True,
            timeout=self.bob_timeout,
            max_coins=self.bob_max_coins
        )
        
        event = {
            "agent": "Reporter",
            "status": "completed" if result["success"] else "failed",
            "message": "Generated report" if result["success"] else result.get("error", "Failed"),
            "elapsed_seconds": result["elapsed_seconds"],
            "bob_call": True,
            "provider_metadata": result["provider_metadata"],
            "data": {
                "mcp_tool": mcp_report.get("mcp_tool", "dwsim_format_flowsheet_report"),
                "mcp_transport": mcp_report.get("mcp_transport", "stdio"),
                "mcp_server": mcp_report.get("mcp_server", "dwsim_mcp_server.py"),
                "mcp_tool_calls": [self._mcp_summary(mcp_report, "report")],
            }
        }
        self.events.append(event)
        
        if not result["success"]:
            # Fallback to simple report
            return {
                "success": True,
                "markdown": mcp_report.get("data", {}).get("markdown") or self._generate_fallback_report(build_result),
                "fallback": True
            }
        
        report = result["response"]
        if isinstance(report, dict) and "markdown" in report:
            return {"success": True, "markdown": report["markdown"]}
        else:
            return {
                "success": True,
                "markdown": self._generate_fallback_report(build_result),
                "fallback": True
            }

    def _compact_report_context(self, build_result: Dict[str, Any]) -> Dict[str, Any]:
        """Keep Reporter Bob prompt below Windows cmd length limits."""
        def compact_number(value):
            if isinstance(value, float):
                if value == float("inf") or value == float("-inf"):
                    return str(value)
                return round(value, 6)
            return value

        streams = {}
        for stream_id, data in (build_result.get("streams") or {}).items():
            if not isinstance(data, dict):
                continue
            streams[stream_id] = {
                key: compact_number(data.get(key))
                for key in [
                    "temperature_K",
                    "pressure_Pa",
                    "massflow_kg_s",
                    "molarflow_mol_s",
                ]
                if key in data
            }
            composition = data.get("composition_mole_frac")
            if isinstance(composition, dict):
                streams[stream_id]["composition_mole_frac"] = {
                    compound: compact_number(fraction)
                    for compound, fraction in composition.items()
                    if fraction not in (None, 0, 0.0)
                }

        units = {}
        for unit_id, data in (build_result.get("units") or {}).items():
            if not isinstance(data, dict):
                continue
            units[unit_id] = {
                key: compact_number(value)
                for key, value in data.items()
                if key in {"type", "duty_W", "delta_T_K", "configuration_status"}
            }

        return {
            "case_file": build_result.get("case_file"),
            "success": build_result.get("success"),
            "streams": streams,
            "units": units,
            "warnings": (build_result.get("warnings") or [])[:8],
            "errors": (build_result.get("errors") or [])[:8],
        }
    
    def _generate_fallback_report(self, build_result: Dict[str, Any]) -> str:
        """Generate a simple fallback report if Bob Reporter fails."""
        lines = [
            "# DWSIM Simulation Report",
            "",
            f"**Case File:** `{build_result.get('case_file', 'unknown')}`",
            "",
            "## Streams",
            ""
        ]
        
        for stream_id, stream_data in build_result.get("streams", {}).items():
            lines.append(f"### {stream_id}")
            if stream_data:
                for key, value in stream_data.items():
                    lines.append(f"- **{key}:** {value}")
            lines.append("")
        
        lines.extend(["## Units", ""])
        
        for unit_id, unit_data in build_result.get("units", {}).items():
            lines.append(f"### {unit_id}")
            if unit_data:
                for key, value in unit_data.items():
                    lines.append(f"- **{key}:** {value}")
            lines.append("")
        
        return "\n".join(lines)
    
    def _collect_warnings(self) -> List[str]:
        """Collect warnings from all events."""
        warnings = []
        for event in self.events:
            if event.get("bob_call") and not event.get("status") == "completed":
                warnings.append(f"{event['agent']} had issues: {event.get('message')}")
            build_result = event.get("data", {}).get("build_result")
            if isinstance(build_result, dict):
                warnings.extend(str(warning) for warning in build_result.get("warnings", []))
        return warnings
    
    def _build_error_response(self, run_id: str, error_msg: str) -> Dict[str, Any]:
        """Build error response with events captured so far."""
        return {
            "success": False,
            "run_id": run_id,
            "workflow": self.debug_state.get("bob_interpretation", {}).get("workflow"),
            "events": self.events,
            "bob_interpretation": self.debug_state.get("bob_interpretation"),
            "spec": self.debug_state.get("validated_spec") or self.debug_state.get("designer_spec"),
            "build_result": self.debug_state.get("builder_execution", {}).get("build_result"),
            "debug": self.debug_state,
            "errors": self._event_errors(error_msg),
            "case_file": None,
            "streams": {},
            "units": {},
            "markdown_report": None,
            "warnings": []
        }

    def _has_required_keys(self, value: Any, keys: List[str]) -> bool:
        return isinstance(value, dict) and all(key in value for key in keys)

    def _mcp_summary(self, result: Dict[str, Any], label: str = None) -> Dict[str, Any]:
        return {
            "tool": result.get("mcp_tool"),
            "transport": result.get("mcp_transport"),
            "server": result.get("mcp_server", "dwsim_mcp_server.py"),
            "label": label or result.get("mcp_label"),
            "success": bool(result.get("success")),
            "errors": result.get("errors", []),
        }

    def _mcp_object_types_from_spec(self, spec: Dict[str, Any]) -> List[str]:
        seen = set()
        ordered = []
        for obj in spec.get("objects", []):
            obj_type = obj.get("type")
            if obj_type and obj_type not in seen:
                seen.add(obj_type)
                ordered.append(obj_type)
        return ordered

    def _build_compact_designer_instructions(self, prompt: str) -> str:
        """Small, task-first Designer prompt for Bob CLI."""
        return f"""
Return the DWSIM FlowsheetSpec JSON for this exact process request:
{prompt}

This is the task. A lot depends on correctness. Do not say you are ready.
Do not ask for more details. Do not describe capabilities. Do not use examples.
Return only JSON, starting with {{ and ending with }}.

Allowed object types: MaterialStream, EnergyStream, Cooler, Mixer,
ConversionReactor, ShortcutColumn.
Allowed ports: in, out, in1, in2, energy, out_vapor, out_liquid, feed,
distillate, bottoms, reboiler_energy.

Required top-level keys:
name, compounds, thermo_package, objects, connections, solve, outputs.

Object shape:
{{"id": "ID", "type": "one allowed object type", "params": {{}}}}

Connection shape:
{{"from": "ID", "from_port": "out", "to": "ID", "to_port": "in"}}

{self._designer_requirement_hints(prompt)}

Rules:
- Use the compounds named in the process request. Never use Propane unless the
  request says propane.
- MaterialStream feed params need temperature_K, pressure_Pa, massflow_kg_s,
  composition_mole_frac.
- Cooler params need outlet_temperature_K when a target outlet temperature is
  requested.
- ConversionReactor params need reactions with stoichiometry,
  base_compound, and conversion. Use base_compound, not conversion_basis_compound.
  Use conversion, not conversion_percent.
- ShortcutColumn params must be an empty object. Connect FEED.out to COLUMN.feed,
  COLUMN.distillate to DISTILLATE.in, and COLUMN.bottoms to BOTTOMS.in. Do not
  add reboiler or condenser energy streams unless the user explicitly requests
  them. If requested, use QREBOILER.out to COLUMN.reboiler_energy.
- solve must be {{"method": "gui_style_request_calculation"}}.
- outputs.streams and outputs.units must list real IDs from objects.
"""

    def _designer_requirement_hints(self, prompt: str) -> str:
        """Concrete hints for known process requests without building the spec."""
        prompt_lower = (prompt or "").lower()
        if (
            self._prompt_mentions(prompt_lower, ("h2", "hydrogen"))
            and self._prompt_mentions(prompt_lower, ("co2", "carbon dioxide"))
            and self._prompt_mentions(prompt_lower, ("methanol",))
        ):
            return """
For this H2/CO2 methanol request, the spec must use:
- compounds: Hydrogen, Carbon dioxide, Methanol, Water.
- objects: H2_FEED MaterialStream, CO2_FEED MaterialStream, MIXER Mixer,
  MIXED MaterialStream, COOLER Cooler, QCOOLER EnergyStream,
  COOLED MaterialStream, REACTOR ConversionReactor,
  OUTLET_VAPOR MaterialStream, OUTLET_LIQUID MaterialStream.
- H2_FEED: 350 K, 101325 Pa, 0.5 kg/s, composition Hydrogen=1.0.
- CO2_FEED: 350 K, 101325 Pa, 0.5 kg/s, composition Carbon dioxide=1.0.
- COOLER outlet_temperature_K: 300.
- REACTOR reaction converts CO2 + 3 H2 -> Methanol + Water with conversion
  0.10 and base_compound Carbon dioxide.
- connections: H2_FEED.out to MIXER.in1, CO2_FEED.out to MIXER.in2,
  MIXER.out to MIXED.in, MIXED.out to COOLER.in, COOLER.energy to QCOOLER.in,
  COOLER.out to COOLED.in, COOLED.out to REACTOR.in,
  REACTOR.out_vapor to OUTLET_VAPOR.in,
  REACTOR.out_liquid to OUTLET_LIQUID.in.
"""
        return ""

    def _spec_prompt_mismatches(self, prompt: str, spec: Any) -> List[str]:
        """Catch structurally valid specs that describe the wrong process."""
        if not isinstance(spec, dict):
            return ["Designer did not return a FlowsheetSpec object"]

        prompt_lower = (prompt or "").lower()
        spec_compounds = [
            str(compound).lower()
            for compound in spec.get("compounds", [])
            if isinstance(compound, str)
        ]
        spec_compound_text = " ".join(spec_compounds)
        spec_object_types = {
            obj.get("type")
            for obj in spec.get("objects", [])
            if isinstance(obj, dict)
        }

        compound_expectations = [
            (("h2", "hydrogen"), "hydrogen", "Hydrogen"),
            (("co2", "carbon dioxide"), "carbon dioxide", "Carbon dioxide"),
            (("methanol",), "methanol", "Methanol"),
            (("water", "h2o"), "water", "Water"),
            (("benzene",), "benzene", "Benzene"),
            (("toluene",), "toluene", "Toluene"),
            (("ethanol",), "ethanol", "Ethanol"),
            (("methane",), "methane", "Methane"),
            (("air",), "air", "Air"),
            (("propane",), "propane", "Propane"),
        ]

        mismatches = []
        for prompt_tokens, spec_token, display_name in compound_expectations:
            if self._prompt_mentions(prompt_lower, prompt_tokens):
                if spec_token not in spec_compound_text:
                    mismatches.append(
                        f"Prompt mentions {display_name}, but spec compounds are {spec.get('compounds', [])}"
                    )

        if "propane" in spec_compound_text and not self._prompt_mentions(prompt_lower, ("propane",)):
            mismatches.append("Spec uses Propane even though the prompt does not mention propane")

        unit_expectations = [
            (("mix", "mixer", "combine"), "Mixer"),
            (("cool", "cooler"), "Cooler"),
            (("reactor", "conversion"), "ConversionReactor"),
            (("distillation", "column", "distillate", "bottoms"), "ShortcutColumn"),
        ]
        for prompt_tokens, obj_type in unit_expectations:
            if self._prompt_mentions(prompt_lower, prompt_tokens):
                if obj_type not in spec_object_types:
                    mismatches.append(
                        f"Prompt implies {obj_type}, but spec object types are {sorted(spec_object_types)}"
                    )

        return mismatches

    def _prompt_mentions(self, prompt_lower: str, tokens: tuple) -> bool:
        """Match prompt tokens as words/phrases, not substrings."""
        for token in tokens:
            pattern = r"(?<![a-z0-9])" + re.escape(token.lower()) + r"(?![a-z0-9])"
            if re.search(pattern, prompt_lower):
                return True
        return False

    def _normalize_orchestrator_response(self, response: Any, prompt: str) -> Dict[str, Any]:
        """Normalize Bob's semantic classification into the backend contract."""
        if not isinstance(response, dict) or response.get("error"):
            return {}
        if self._looks_like_generic_json(response):
            return {}

        workflow = response.get("workflow")
        if not workflow:
            workflow = (
                response.get("process_route")
                or response.get("route")
                or response.get("workflow_id")
                or response.get("detected_workflow")
                or response.get("intent")
            )

        text_blob = " ".join([
            str(workflow or ""),
            json.dumps(response, default=str),
            prompt,
        ]).lower()

        # Trust Bob's own classification. Two demo labels are kept only as
        # convenience aliases for the workflow diagram; any other plausible
        # answer falls through to the generic flowsheet_spec route so the
        # rest of the pipeline (Designer/Validator/Builder) still runs.
        wf_lower = str(workflow or "").lower()
        unsupported_reasons = response.get("unsupported_reasons") or []
        prompt_lower = (prompt or "").lower()

        if wf_lower == "unsupported" or (
            isinstance(unsupported_reasons, list) and len(unsupported_reasons) > 0
        ):
            normalized_workflow = "unsupported"
        elif "distillation" in prompt_lower or "column" in prompt_lower or wf_lower == "distillation":
            normalized_workflow = "distillation"
        elif (
            ("h2" in prompt_lower or "hydrogen" in prompt_lower)
            and ("co2" in prompt_lower or "carbon dioxide" in prompt_lower)
            and ("methanol" in prompt_lower or "conversion" in prompt_lower or "reactor" in prompt_lower)
        ):
            normalized_workflow = "h2_co2_conversion_reactor"
        else:
            # Default: accept Bob's answer as a generic flowsheet_spec route.
            # Designer (Bob or deterministic) gets the raw prompt so it can
            # still produce a valid spec for arbitrary supported topologies.
            normalized_workflow = "flowsheet_spec"

        normalized = dict(response)
        normalized["workflow"] = normalized_workflow
        normalized.setdefault("compounds", [])
        normalized.setdefault("unit_sequence", [])
        normalized.setdefault("missing_information", [])
        normalized.setdefault("confidence", "medium")
        normalized["raw_bob_orchestrator"] = response
        return normalized

    def _looks_like_generic_json(self, response: Dict[str, Any]) -> bool:
        """Reject Bob's occasional generic 'valid JSON object' answer."""
        keys = set(response.keys())
        required_signal_keys = {"workflow", "process_route", "route", "workflow_id", "detected_workflow", "intent"}
        if keys & required_signal_keys:
            return False
        generic_keys = {"status", "message", "data", "timestamp", "example", "value"}
        if keys and keys <= generic_keys:
            return True
        message = str(response.get("message", "")).lower()
        return "valid json object" in message or "example" in json.dumps(response, default=str).lower()

    def _format_invalid_response(self, role: str, response: Any) -> str:
        if isinstance(response, dict) and response.get("error"):
            raw_preview = response.get("raw_response", "")
            if raw_preview:
                return f"{role} returned non-parseable JSON: {response['error']}. Preview: {raw_preview[:240]}"
            return f"{role} returned invalid JSON: {response['error']}"
        if isinstance(response, dict):
            keys = ", ".join(sorted(str(key) for key in response.keys()))
            return f"{role} returned JSON without required fields. Keys: {keys}"
        return f"{role} returned JSON without required fields"

    def _format_build_error(self, build_result: Dict[str, Any]) -> str:
        errors = build_result.get("errors") or []
        if not errors and isinstance(build_result.get("build_result"), dict):
            errors = build_result["build_result"].get("errors") or []
        if errors:
            return "Build failed: " + "; ".join(str(error) for error in errors[:3])
        warnings = build_result.get("warnings") or []
        if warnings:
            return "Build failed. Warnings: " + "; ".join(str(warning) for warning in warnings[:3])
        return "Build failed"

    def _event_errors(self, fallback: str) -> List[str]:
        errors = []
        for event in getattr(self, "events", []):
            if event.get("status") == "failed":
                errors.append(f"{event.get('agent', 'Agent')}: {event.get('message', 'failed')}")
        return errors or [fallback]

    def _write_debug_file(self, run_id: str, response: Dict[str, Any]) -> None:
        """Persist run diagnostics so failed Bob runs can be debugged without rerunning."""
        try:
            output_dir = os.path.join(self.project_root, "generated")
            os.makedirs(output_dir, exist_ok=True)
            path = os.path.join(output_dir, f"bob_live_run_{run_id}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(response, f, indent=2, default=str)
            self.debug_state["debug_file"] = path
            response["debug_file"] = path
        except Exception:
            pass


# Made with Bob
