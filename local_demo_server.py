"""
Local Demo Server - Phase 3.9A Backend

Exposes POST /api/run-demo endpoint that accepts natural language prompts
and orchestrates the local DWSIM flowsheet creation workflow.

Architecture:
    Frontend -> Backend -> Agents -> DWSIM MCP tools -> Reporter

Agent Roles (local Python functions):
    - Orchestrator: Checks MCP capabilities, then routes workflow
    - Designer: Gets MCP schema/port metadata, then produces/normalizes FlowsheetSpec
    - Validator: Calls dwsim_validate_flowsheet_spec through MCP
    - Builder: Calls dwsim_create_flowsheet_from_spec through MCP
    - Reporter: Calls dwsim_format_flowsheet_report through MCP
"""

import os
import json
import math
import subprocess
import traceback
from datetime import datetime
from typing import Dict, Any, List
from flask import Flask, request, jsonify
from flask_cors import CORS

from local_intent_adapter import IntentAdapter
from local_dwsim_mcp_client import DwsimMcpClient
from local_bob_orchestrator import LocalBobOrchestrator
from local_mixed_orchestrator import MixedRoleOrchestrator, normalize_roles_config, DEFAULT_ROLES
from bob_agent_client import BobAgentClient


app = Flask(__name__)
CORS(app)  # Enable CORS for frontend access

PROJECT_ROOT = os.path.abspath(os.path.dirname(__file__))
GENERATED_DIR = os.path.join(PROJECT_ROOT, "generated")
DEFAULT_DWSIM_DIR = r"C:\Users\Josem\AppData\Local\DWSIM"
DWSIM_EXE = os.path.join(DEFAULT_DWSIM_DIR, "DWSIM.exe")

# Global instances
intent_adapter = IntentAdapter()
mcp_client = DwsimMcpClient()
bob_orchestrator = None  # Lazy init
mixed_orchestrator = None  # Lazy init
bob_client = None  # Lazy init


def json_safe(value):
    """Recursively convert DWSIM/Python values into strict JSON-safe values."""
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return value
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def mcp_summary(result: Dict[str, Any], label: str = None) -> Dict[str, Any]:
    """Compact MCP result metadata for timeline display."""
    return {
        "tool": result.get("mcp_tool"),
        "transport": result.get("mcp_transport"),
        "server": result.get("mcp_server", "dwsim_mcp_server.py"),
        "label": label or result.get("mcp_label"),
        "success": bool(result.get("success")),
        "errors": result.get("errors", []),
    }


def resolve_generated_case_file(file_path: str) -> str:
    """Allow opening only real generated DWSIM case files from this project."""
    if not file_path or not isinstance(file_path, str):
        raise ValueError("Missing case file path")

    candidate = os.path.abspath(os.path.normpath(file_path))
    generated_root = os.path.abspath(os.path.normpath(GENERATED_DIR))

    if os.path.normcase(os.path.commonpath([candidate, generated_root])) != os.path.normcase(generated_root):
        raise ValueError("Only files in the project generated/ directory can be opened")
    if not candidate.lower().endswith(".dwxmz"):
        raise ValueError("Only .dwxmz DWSIM case files can be opened")
    if not os.path.exists(candidate):
        raise FileNotFoundError(f"Case file does not exist: {candidate}")

    return candidate


# ============================================================================
# Agent Functions
# ============================================================================

def orchestrator_agent(prompt: str) -> Dict[str, Any]:
    """
    Orchestrator Agent - Receives user prompt and coordinates workflow.
    
    Returns:
        {
            "agent": "Orchestrator",
            "status": "completed" | "failed",
            "message": str,
            "data": {...}
        }
    """
    try:
        capabilities = mcp_client.get_capabilities()

        # Call intent adapter
        interpretation = intent_adapter.interpret_prompt(prompt)
        
        if not interpretation["success"]:
            return {
                "agent": "Orchestrator",
                "status": "failed",
                "message": "Could not interpret prompt",
                "data": {
                    "interpretation": interpretation,
                    "errors": interpretation.get("errors", []),
                    "mcp_tool": capabilities.get("mcp_tool", "dwsim_get_capabilities"),
                    "mcp_transport": capabilities.get("mcp_transport", "stdio"),
                    "mcp_server": capabilities.get("mcp_server", "dwsim_mcp_server.py"),
                    "mcp_tool_calls": [mcp_summary(capabilities, "capabilities")],
                    "capabilities": capabilities.get("data", {}),
                }
            }
        
        return {
            "agent": "Orchestrator",
            "status": "completed",
            "message": f"Selected workflow: {interpretation['workflow']}",
            "data": {
                "workflow": interpretation["workflow"],
                "interpretation": interpretation,
                "mcp_tool": capabilities.get("mcp_tool", "dwsim_get_capabilities"),
                "mcp_transport": capabilities.get("mcp_transport", "stdio"),
                "mcp_server": capabilities.get("mcp_server", "dwsim_mcp_server.py"),
                "mcp_tool_calls": [mcp_summary(capabilities, "capabilities")],
                "capabilities": capabilities.get("data", {}),
            }
        }
        
    except Exception as e:
        return {
            "agent": "Orchestrator",
            "status": "failed",
            "message": f"Orchestrator error: {str(e)}",
            "data": {"error": str(e), "traceback": traceback.format_exc()}
        }


def designer_agent(interpretation: Dict[str, Any]) -> Dict[str, Any]:
    """
    Designer Agent - Produces strict FlowsheetSpec from interpretation.
    
    Returns:
        {
            "agent": "Designer",
            "status": "completed" | "failed",
            "message": str,
            "data": {"spec": {...}}
        }
    """
    try:
        schema_contract = mcp_client.get_flowsheet_spec_schema()
        tool_calls = [mcp_summary(schema_contract, "flowsheet schema")]
        if not schema_contract.get("success"):
            return {
                "agent": "Designer",
                "status": "failed",
                "message": "Could not get FlowsheetSpec schema from MCP",
                "data": {
                    "mcp_tool": schema_contract.get("mcp_tool", "dwsim_get_flowsheet_spec_schema"),
                    "mcp_transport": schema_contract.get("mcp_transport", "stdio"),
                    "mcp_server": schema_contract.get("mcp_server", "dwsim_mcp_server.py"),
                    "mcp_tool_calls": tool_calls,
                    "errors": schema_contract.get("errors", []),
                }
            }

        spec = interpretation.get("spec")
        if not spec:
            return {
                "agent": "Designer",
                "status": "failed",
                "message": "No spec in interpretation",
                "data": {
                    "mcp_tool": schema_contract.get("mcp_tool", "dwsim_get_flowsheet_spec_schema"),
                    "mcp_transport": schema_contract.get("mcp_transport", "stdio"),
                    "mcp_server": schema_contract.get("mcp_server", "dwsim_mcp_server.py"),
                    "mcp_tool_calls": tool_calls,
                    "schema": schema_contract.get("data", {}),
                }
            }
        
        # Count objects and connections
        obj_count = len(spec.get("objects", []))
        conn_count = len(spec.get("connections", []))
        object_types = mcp_object_types_from_spec(spec)
        inspections = mcp_client.inspect_object_ports_many(object_types)
        tool_calls.extend([
            mcp_summary(result, result.get("mcp_label") or result.get("mcp_arguments", {}).get("object_type"))
            for result in inspections
        ])
        failures = [
            f"{result.get('mcp_label')}: {'; '.join(result.get('errors', []))}"
            for result in inspections
            if not result.get("success")
        ]

        if failures:
            return {
                "agent": "Designer",
                "status": "failed",
                "message": "MCP port inspection failed for selected object types",
                "data": {
                    "spec": spec,
                    "object_count": obj_count,
                    "connection_count": conn_count,
                    "mcp_tool_calls": tool_calls,
                    "schema": schema_contract.get("data", {}),
                    "inspection_results": inspections,
                    "errors": failures,
                }
            }
        
        return {
            "agent": "Designer",
            "status": "completed",
            "message": f"Created FlowsheetSpec with {obj_count} objects and {conn_count} connections",
            "data": {
                "spec": spec,
                "object_count": obj_count,
                "connection_count": conn_count,
                "mcp_tool_calls": tool_calls,
                "schema": schema_contract.get("data", {}),
                "inspection_results": inspections,
            }
        }
        
    except Exception as e:
        return {
            "agent": "Designer",
            "status": "failed",
            "message": f"Designer error: {str(e)}",
            "data": {"error": str(e), "traceback": traceback.format_exc()}
        }


def validator_agent(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validator Agent - Validates FlowsheetSpec through the DWSIM MCP server.
    
    Returns:
        {
            "agent": "Validator",
            "status": "completed" | "failed",
            "message": str,
            "data": {"validation": {...}}
        }
    """
    try:
        validation = mcp_client.validate_flowsheet_spec(spec)
        
        if not validation["success"]:
            return {
                "agent": "Validator",
                "status": "failed",
                "message": "MCP spec validation failed",
                "data": {
                    "validation": validation,
                    "errors": validation.get("errors", [])
                }
            }
        
        warnings = validation.get("warnings", [])
        warning_msg = f" ({len(warnings)} warnings)" if warnings else ""
        
        return {
            "agent": "Validator",
            "status": "completed",
            "message": f"Spec validated through MCP{warning_msg}",
            "data": {
                "validation": validation,
                "normalized_spec": validation["data"].get("normalized_spec"),
                "mcp_tool": validation.get("mcp_tool", "dwsim_validate_flowsheet_spec"),
                "mcp_transport": validation.get("mcp_transport", "stdio"),
                "mcp_server": validation.get("mcp_server", "dwsim_mcp_server.py"),
                "mcp_tool_calls": [mcp_summary(validation, "validate spec")],
            }
        }
        
    except Exception as e:
        return {
            "agent": "Validator",
            "status": "failed",
            "message": f"Validator error: {str(e)}",
            "data": {"error": str(e), "traceback": traceback.format_exc()}
        }


def mcp_object_types_from_spec(spec: Dict[str, Any]) -> List[str]:
    """Return unique DWSIM object types worth inspecting through MCP."""
    seen = set()
    ordered = []
    for obj in spec.get("objects", []):
        obj_type = obj.get("type")
        if obj_type and obj_type not in seen:
            seen.add(obj_type)
            ordered.append(obj_type)
    return ordered


def mcp_inspector_agent(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    MCP Inspector Agent - uses DWSIM MCP discovery tools before validation/build.
    """
    try:
        object_types = mcp_object_types_from_spec(spec)
        results = mcp_client.inspect_object_ports_many(object_types)

        tool_calls = []
        failures = []
        for result in results:
            object_type = result.get("mcp_label") or result.get("mcp_arguments", {}).get("object_type")
            call = {
                "tool": result.get("mcp_tool", "dwsim_inspect_object_ports"),
                "transport": result.get("mcp_transport", "stdio"),
                "server": result.get("mcp_server", "dwsim_mcp_server.py"),
                "object_type": object_type,
                "success": bool(result.get("success")),
                "errors": result.get("errors", []),
            }
            tool_calls.append(call)
            if not result.get("success"):
                failures.append(f"{object_type}: {'; '.join(result.get('errors', []))}")

        status = "completed" if not failures else "failed"
        message = (
            f"Inspected {len(tool_calls)} object type port maps through MCP"
            if not failures
            else f"MCP port inspection had {len(failures)} issue(s)"
        )

        return {
            "agent": "MCP Inspector",
            "status": status,
            "message": message,
            "data": {
                "mcp_tool_calls": tool_calls,
                "inspection_results": results,
            }
        }
    except Exception as e:
        return {
            "agent": "MCP Inspector",
            "status": "failed",
            "message": f"MCP inspection error: {str(e)}",
            "data": {"error": str(e), "traceback": traceback.format_exc()}
        }


def builder_agent(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Builder Agent - Creates DWSIM flowsheet through the DWSIM MCP server.
    
    Returns:
        {
            "agent": "Builder",
            "status": "completed" | "failed",
            "message": str,
            "data": {"build_result": {...}}
        }
    """
    try:
        # Generate output path
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = os.path.join(PROJECT_ROOT, "generated")
        os.makedirs(output_dir, exist_ok=True)
        
        spec_name = spec.get("name", "demo")
        output_path = os.path.join(output_dir, f"{spec_name}_{timestamp}.dwxmz")
        
        # Create flowsheet through the local DWSIM MCP tool, not by calling the
        # builder directly from the web server process.
        build_result = mcp_client.create_flowsheet_from_spec(spec, output_path)
        
        if not build_result["success"]:
            return {
                "agent": "Builder",
                "status": "failed",
                "message": "Flowsheet creation failed",
                "data": {
                    "build_result": build_result,
                    "errors": build_result.get("errors", [])
                }
            }
        
        case_file = build_result["data"].get("case_file", output_path)
        
        return {
            "agent": "Builder",
            "status": "completed",
            "message": f"Created DWSIM case: {os.path.basename(case_file)}",
            "data": {
                "build_result": build_result,
                "case_file": case_file,
                "mcp_tool": build_result.get("mcp_tool", "dwsim_create_flowsheet_from_spec"),
                "mcp_transport": build_result.get("mcp_transport", "stdio"),
                "mcp_server": build_result.get("mcp_server", "dwsim_mcp_server.py"),
                "mcp_tool_calls": [mcp_summary(build_result, "create flowsheet")],
            }
        }
        
    except Exception as e:
        return {
            "agent": "Builder",
            "status": "failed",
            "message": f"Builder error: {str(e)}",
            "data": {"error": str(e), "traceback": traceback.format_exc()}
        }


def reporter_agent(build_result: Dict[str, Any]) -> Dict[str, Any]:
    """
    Reporter Agent - Formats build results as JSON/Markdown summary.
    
    Returns:
        {
            "agent": "Reporter",
            "status": "completed" | "failed",
            "message": str,
            "data": {"report": {...}}
        }
    """
    try:
        data = build_result.get("data", {})
        mcp_report = mcp_client.format_flowsheet_report(build_result)
        
        # Extract key results
        case_file = data.get("case_file", "")
        streams = data.get("streams", {})
        units = data.get("units", {})
        warnings = build_result.get("warnings", [])
        
        # Generate markdown report
        markdown_lines = [
            "# DWSIM Flowsheet Creation Report",
            "",
            f"**Case File:** `{case_file}`",
            "",
            "## Streams",
            ""
        ]
        
        for stream_id, stream_data in streams.items():
            markdown_lines.append(f"### {stream_id}")
            if stream_data:
                for key, value in stream_data.items():
                    markdown_lines.append(f"- **{key}:** {value}")
            else:
                markdown_lines.append("- No data available")
            markdown_lines.append("")
        
        markdown_lines.extend([
            "## Units",
            ""
        ])
        
        for unit_id, unit_data in units.items():
            markdown_lines.append(f"### {unit_id}")
            if unit_data:
                for key, value in unit_data.items():
                    markdown_lines.append(f"- **{key}:** {value}")
            else:
                markdown_lines.append("- No data available")
            markdown_lines.append("")
        
        if warnings:
            markdown_lines.extend([
                "## Warnings",
                ""
            ])
            for warning in warnings:
                markdown_lines.append(f"- {warning}")
            markdown_lines.append("")
        
        markdown_report = mcp_report.get("data", {}).get("markdown") or "\n".join(markdown_lines)
        
        return {
            "agent": "Reporter",
            "status": "completed",
            "message": "Generated report",
            "data": {
                "report": {
                    "case_file": case_file,
                    "streams": streams,
                    "units": units,
                    "warnings": warnings,
                    "markdown": markdown_report
                },
                "mcp_tool": mcp_report.get("mcp_tool", "dwsim_format_flowsheet_report"),
                "mcp_transport": mcp_report.get("mcp_transport", "stdio"),
                "mcp_server": mcp_report.get("mcp_server", "dwsim_mcp_server.py"),
                "mcp_tool_calls": [mcp_summary(mcp_report, "report")]
            }
        }
        
    except Exception as e:
        return {
            "agent": "Reporter",
            "status": "failed",
            "message": f"Reporter error: {str(e)}",
            "data": {"error": str(e), "traceback": traceback.format_exc()}
        }


# ============================================================================
# API Routes
# ============================================================================

@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint."""
    return jsonify({
        "status": "healthy",
        "service": "local_demo_server",
        "version": "3.9C"
    })


@app.route("/api/bob-provider", methods=["GET"])
def bob_provider():
    """
    Get Bob provider status.
    
    Response:
        {
            "available": bool,
            "provider": str,
            "version": str,
            "command": str,
            "error": str or null
        }
    """
    global bob_client
    
    try:
        if bob_client is None:
            bob_client = BobAgentClient()
        
        info = bob_client.get_provider_info()
        return jsonify(json_safe(info))
        
    except Exception as e:
        return jsonify(json_safe({
            "available": False,
            "provider": "unknown",
            "version": "unknown",
            "command": "unknown",
            "error": str(e)
        }))


@app.route("/api/open-dwsim-file", methods=["POST"])
def open_dwsim_file():
    """
    Open a generated .dwxmz case file in the local DWSIM desktop app.

    Request:
        {"file_path": "C:\\...\\generated\\case.dwxmz"}
    """
    try:
        data = request.get_json(silent=True)
        file_path = resolve_generated_case_file(data.get("file_path") if data else None)

        if not os.path.exists(DWSIM_EXE):
            return jsonify(json_safe({
                "success": False,
                "errors": [f"DWSIM executable not found: {DWSIM_EXE}"]
            })), 500

        subprocess.Popen(
            [DWSIM_EXE, file_path],
            cwd=os.path.dirname(DWSIM_EXE),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            shell=False,
        )

        return jsonify(json_safe({
            "success": True,
            "file_path": file_path,
            "message": "Opening case file in DWSIM"
        }))

    except (ValueError, FileNotFoundError) as e:
        return jsonify(json_safe({
            "success": False,
            "errors": [str(e)]
        })), 400

    except Exception as e:
        return jsonify(json_safe({
            "success": False,
            "errors": [f"Failed to open DWSIM file: {str(e)}"],
            "traceback": traceback.format_exc()
        })), 500


@app.route("/api/run-demo", methods=["POST"])
def run_demo():
    """
    Main demo endpoint - accepts natural language prompt and orchestrates workflow.
    
    Request:
        {
            "prompt": "Build H2 and CO2 feeds, mix them, cool to 300 K, ...",
            "bob_timeout": 600,
            "max_coins": 3
        }
    
    Response:
        {
            "success": true,
            "workflow": "h2_co2_conversion_reactor",
            "events": [...],
            "case_file": "...",
            "streams": {...},
            "units": {...},
            "markdown_report": "...",
            "warnings": [],
            "errors": []
        }
    """
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    try:
        # Parse request
        data = request.get_json()
        if not data or "prompt" not in data:
            return jsonify(json_safe({
                "success": False,
                "run_id": run_id,
                "errors": ["Missing 'prompt' in request body"]
            })), 400

        prompt = data["prompt"]
        bob_timeout = int(data.get("bob_timeout") or 600)
        max_coins = int(data.get("max_coins") or 3)
        
        # Track events
        events = []
        
        # Step 1: Orchestrator
        orch_result = orchestrator_agent(prompt)
        events.append(orch_result)
        
        if orch_result["status"] == "failed":
            return jsonify(json_safe({
                "success": False,
                "run_id": run_id,
                "events": events,
                "errors": orch_result["data"].get("errors", [orch_result["message"]])
            })), 400
        
        interpretation = orch_result["data"]["interpretation"]
        workflow = orch_result["data"]["workflow"]
        
        # Step 2: Designer
        design_result = designer_agent(interpretation)
        events.append(design_result)
        
        if design_result["status"] == "failed":
            return jsonify(json_safe({
                "success": False,
                "run_id": run_id,
                "workflow": workflow,
                "events": events,
                "errors": [design_result["message"]]
            })), 400
        
        spec = design_result["data"]["spec"]
        
        # Step 3: Validator
        valid_result = validator_agent(spec)
        events.append(valid_result)
        
        if valid_result["status"] == "failed":
            return jsonify(json_safe({
                "success": False,
                "run_id": run_id,
                "workflow": workflow,
                "events": events,
                "errors": valid_result["data"].get("errors", [valid_result["message"]])
            })), 400
        
        # Use normalized spec from validator
        normalized_spec = valid_result["data"].get("normalized_spec", spec)
        
        # Step 4: Builder
        build_result = builder_agent(normalized_spec)
        events.append(build_result)
        
        if build_result["status"] == "failed":
            return jsonify(json_safe({
                "success": False,
                "run_id": run_id,
                "workflow": workflow,
                "events": events,
                "errors": build_result["data"].get("errors", [build_result["message"]])
            })), 500
        
        # Step 5: Reporter
        report_result = reporter_agent(build_result["data"]["build_result"])
        events.append(report_result)
        
        if report_result["status"] == "failed":
            return jsonify(json_safe({
                "success": False,
                "run_id": run_id,
                "workflow": workflow,
                "events": events,
                "errors": [report_result["message"]]
            })), 500
        
        # Compile final response
        report = report_result["data"]["report"]
        all_warnings = []
        all_warnings.extend(interpretation.get("warnings", []))
        all_warnings.extend(valid_result["data"]["validation"].get("warnings", []))
        all_warnings.extend(build_result["data"]["build_result"].get("warnings", []))
        
        return jsonify(json_safe({
            "success": True,
            "run_id": run_id,
            "workflow": workflow,
            "events": events,
            "bob_interpretation": interpretation,
            "spec": normalized_spec,
            "case_file": report["case_file"],
            "streams": report["streams"],
            "units": report["units"],
            "markdown_report": report["markdown"],
            "warnings": all_warnings,
            "errors": []
        }))
        
    except Exception as e:
        return jsonify(json_safe({
            "success": False,
            "run_id": run_id,
            "errors": [f"Server error: {str(e)}"],
            "traceback": traceback.format_exc()
        })), 500


@app.route("/api/run-bob-demo", methods=["POST"])
def run_bob_demo():
    """
    Run demo with real Bob orchestration.
    
    Request:
        {
            "prompt": "Build H2 and CO2 feeds, mix them, cool to 300 K, ..."
        }
    
    Response:
        {
            "success": true,
            "workflow": "h2_co2_conversion_reactor",
            "events": [...],  # Each event has bob_call: true/false
            "case_file": "...",
            "streams": {...},
            "units": {...},
            "markdown_report": "...",
            "warnings": [],
            "errors": []
        }
    """
    global bob_orchestrator
    
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    
    try:
        # Parse request
        data = request.get_json()
        if not data or "prompt" not in data:
            return jsonify(json_safe({
                "success": False,
                "run_id": run_id,
                "errors": ["Missing 'prompt' in request body"]
            })), 400
        
        prompt = data["prompt"]
        
        # Initialize Bob orchestrator if needed
        if bob_orchestrator is None:
            try:
                bob_orchestrator = LocalBobOrchestrator(project_root=PROJECT_ROOT, mcp_client=mcp_client)
            except Exception as e:
                return jsonify(json_safe({
                    "success": False,
                    "run_id": run_id,
                    "errors": [f"Bob orchestrator initialization failed: {str(e)}"],
                    "bob_available": False
                })), 500
        
        bob_orchestrator.configure_bob_budget(timeout=bob_timeout, max_coins=max_coins)

        # Run Bob orchestration
        result = bob_orchestrator.run_workflow(prompt)
        
        # Add run_id if not present
        if "run_id" not in result:
            result["run_id"] = run_id
        
        status_code = 200 if result["success"] else 500
        return jsonify(json_safe(result)), status_code
        
    except Exception as e:
        return jsonify(json_safe({
            "success": False,
            "run_id": run_id,
            "errors": [f"Server error: {str(e)}"],
            "traceback": traceback.format_exc()
        })), 500


@app.route("/api/run-mixed-demo", methods=["POST"])
def run_mixed_demo():
    """
    Mixed-role demo - per-agent Bob/deterministic/skip selection.

    Request:
        {
            "prompt": "...",
            "roles": {
                "orchestrator":    "bob" | "deterministic" | "skip",
                "designer":        "bob" | "deterministic",
                "validator":       "bob" | "deterministic" | "skip",
                "builder_planner": "bob" | "skip",
                "reporter":        "bob" | "deterministic" | "skip"
            },
            "bob_timeout": 600,
            "max_coins": 3
        }
    """
    global mixed_orchestrator
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    try:
        data = request.get_json() or {}
        prompt = data.get("prompt")
        if not prompt:
            return jsonify(json_safe({
                "success": False,
                "run_id": run_id,
                "errors": ["Missing 'prompt' in request body"]
            })), 400

        roles = data.get("roles") or DEFAULT_ROLES
        bob_timeout = int(data.get("bob_timeout") or 600)
        max_coins = int(data.get("max_coins") or 3)

        if mixed_orchestrator is None:
            mixed_orchestrator = MixedRoleOrchestrator(
                project_root=PROJECT_ROOT, mcp_client=mcp_client)

        result = mixed_orchestrator.run(
            prompt=prompt,
            roles=normalize_roles_config(roles),
            bob_timeout=bob_timeout,
            max_coins=max_coins,
        )
        if "run_id" not in result:
            result["run_id"] = run_id

        status_code = 200 if result.get("success") else 500
        return jsonify(json_safe(result)), status_code

    except Exception as e:
        return jsonify(json_safe({
            "success": False,
            "run_id": run_id,
            "errors": [f"Server error: {str(e)}"],
            "traceback": traceback.format_exc()
        })), 500


# ============================================================================
# Main
# ============================================================================

if __name__ == "__main__":
    print("Starting DWSIM demo backend...")
    print("[OK] Backend validation uses FlowsheetSpec schema helpers.")
    print("[OK] DWSIM execution uses the local MCP tool dwsim_create_flowsheet_from_spec.")

    print("\nStarting local demo server on http://127.0.0.1:8899")
    print("Endpoints:")
    print("  GET  /health")
    print("  POST /api/run-demo")
    print("  POST /api/run-bob-demo")
    print("  POST /api/run-mixed-demo")
    print("  POST /api/open-dwsim-file")
    print("\nPress Ctrl+C to stop\n")

    # DWSIM/Eto UI automation requires the request handling thread to stay
    # STA. Flask's default threaded mode moves requests to worker threads and
    # breaks Automation2.CreateFlowsheet(), so keep this local demo server
    # single-threaded.
    app.run(host="127.0.0.1", port=8899, debug=False, threaded=False)

# Made with Bob
