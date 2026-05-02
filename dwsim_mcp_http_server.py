r"""
DWSIM MCP HTTP Server - Exposes DWSIM automation as MCP tools over HTTP.

This server wraps the dwsim_bridge.py module and exposes its functionality
as MCP tools over HTTP/SSE transport for remote access from watsonx Orchestrate.

Usage:
    .venv\Scripts\python.exe dwsim_mcp_http_server.py --host 127.0.0.1 --port 8765

The server will expose an MCP endpoint at:
    http://127.0.0.1:8765/mcp

For cloud access, use a tunnel service (ngrok, Cloudflare Tunnel, etc.) to expose
the local endpoint as HTTPS.

Security Warning:
    This server has no authentication. Only use for demos with temporary tunnels.
    Do not expose publicly without proper authentication and access control.
"""

import asyncio
import json
import argparse
import os
import re
from typing import Any, Dict, Optional
from contextlib import asynccontextmanager

from mcp.server import Server
from mcp.server.streamable_http import StreamableHTTPServerTransport
from mcp.types import Tool, TextContent

from dwsim_bridge import DWSIMBridge
from dwsim_flowsheet_builder import FlowsheetBuilder

# Global bridge instance
bridge = DWSIMBridge()
flowsheet_builder = FlowsheetBuilder()
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
tool_lock = asyncio.Lock()

# Create MCP server
app = Server("dwsim-automation")


def _capabilities() -> Dict[str, Any]:
    return {
        "success": True,
        "data": {
            "server": "dwsim_mcp_http_server.py",
            "transport": "http",
            "supported_object_types": [
                "MaterialStream",
                "EnergyStream",
                "Cooler",
                "Mixer",
                "ConversionReactor",
                "ShortcutColumn",
            ],
            "tools": [
                "dwsim_initialize",
                "dwsim_load_flowsheet",
                "dwsim_list_objects",
                "dwsim_set_param",
                "dwsim_run_simulation",
                "dwsim_get_stream_results",
                "dwsim_get_unit_duty",
                "dwsim_export_results",
                "dwsim_run_param_sweep",
                "dwsim_standard_cooler_demo",
                "dwsim_inspect_object_ports",
                "dwsim_validate_flowsheet_spec",
                "dwsim_create_flowsheet_from_spec",
                "dwsim_run_flowsheet_spec_sweep",
                "dwsim_format_flowsheet_report",
                "dwsim_format_optimization_report",
                "dwsim_get_flowsheet_spec_schema",
                "dwsim_get_capabilities",
            ],
            "flowsheet_spec_limits": [
                "Random prompts are supported only when they can be represented with the supported object types.",
                "ShortcutColumn creation/ports are supported; solved separation still needs safe key/recovery setter support.",
                "Rigorous DistillationColumn and arbitrary unit operations are not yet create-from-spec supported.",
            ],
        },
        "warnings": [],
        "errors": [],
    }


def _flowsheet_spec_schema() -> Dict[str, Any]:
    schema_path = os.path.join(PROJECT_ROOT, "flowsheet_spec_schema.json")
    try:
        with open(schema_path, "r", encoding="utf-8") as f:
            schema = json.load(f)
        return {
            "success": True,
            "data": {
                "schema": schema,
                "schema_path": schema_path,
                "supported_object_types": (
                    schema.get("properties", {})
                    .get("objects", {})
                    .get("items", {})
                    .get("properties", {})
                    .get("type", {})
                    .get("enum", [])
                ),
                "supported_from_ports": (
                    schema.get("properties", {})
                    .get("connections", {})
                    .get("items", {})
                    .get("properties", {})
                    .get("from_port", {})
                    .get("enum", [])
                ),
                "supported_to_ports": (
                    schema.get("properties", {})
                    .get("connections", {})
                    .get("items", {})
                    .get("properties", {})
                    .get("to_port", {})
                    .get("enum", [])
                ),
            },
            "warnings": [],
            "errors": [],
        }
    except Exception as e:
        return {
            "success": False,
            "data": {"schema_path": schema_path},
            "warnings": [],
            "errors": [f"Failed to read FlowsheetSpec schema: {str(e)}"],
        }


def _format_flowsheet_report(payload: Dict[str, Any]) -> Dict[str, Any]:
    case_file = payload.get("case_file") or payload.get("data", {}).get("case_file", "")
    streams = payload.get("streams") or payload.get("data", {}).get("streams", {})
    units = payload.get("units") or payload.get("data", {}).get("units", {})
    warnings = payload.get("warnings", [])

    lines = [
        "# DWSIM MCP Flowsheet Report",
        "",
        f"**Case File:** `{case_file}`",
        "",
        "## MCP Tool Results",
        "",
        "- Source: `dwsim_format_flowsheet_report`",
        "- Server: `dwsim_mcp_http_server.py`",
        "",
        "## Streams",
        "",
    ]

    for stream_id, values in streams.items():
        lines.append(f"### {stream_id}")
        if isinstance(values, dict):
            for key, value in values.items():
                lines.append(f"- **{key}:** {value}")
        else:
            lines.append(f"- {values}")
        lines.append("")

    lines.extend(["## Units", ""])
    for unit_id, values in units.items():
        lines.append(f"### {unit_id}")
        if isinstance(values, dict):
            for key, value in values.items():
                lines.append(f"- **{key}:** {value}")
        else:
            lines.append(f"- {values}")
        lines.append("")

    if warnings:
        lines.extend(["## Warnings", ""])
        for warning in warnings:
            lines.append(f"- {warning}")
        lines.append("")

    return {
        "success": True,
        "data": {
            "markdown": "\n".join(lines),
            "stream_count": len(streams),
            "unit_count": len(units),
        },
        "warnings": [],
        "errors": [],
    }


def _safe_filename_part(value: Any) -> str:
    text = str(value)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("._")
    return safe or "value"


def _copy_jsonable(value: Any) -> Any:
    """Deep-copy MCP JSON payloads without preserving Python object state."""
    return json.loads(json.dumps(value))


def _patch_spec_object_param(
    spec: Dict[str, Any],
    object_id: str,
    param: str,
    value: Any,
) -> Dict[str, Any]:
    for obj in spec.get("objects", []):
        if obj.get("id") == object_id:
            obj.setdefault("params", {})[param] = value
            return {"success": True, "data": {"object": obj}, "warnings": [], "errors": []}

    return {
        "success": False,
        "data": {"object_id": object_id},
        "warnings": [],
        "errors": [f"Object '{object_id}' not found in FlowsheetSpec objects."],
    }


def _resolve_output_dir(output_dir: Optional[str]) -> str:
    if output_dir:
        if os.path.isabs(output_dir):
            return os.path.normpath(output_dir)
        return os.path.normpath(os.path.join(PROJECT_ROOT, output_dir))
    return os.path.join(PROJECT_ROOT, "generated")


def _get_path_value(payload: Dict[str, Any], metric_path: str) -> Any:
    current: Any = payload
    path = metric_path
    if path.startswith("data."):
        path = path[5:]

    for part in path.split("."):
        if not part:
            continue
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _rank_sweep_cases(
    cases: list[Dict[str, Any]],
    objective: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    if not objective:
        return {
            "best_case": None,
            "evaluations": [],
            "warnings": ["No objective supplied, so sweep cases were not ranked."],
        }

    mode = str(objective.get("mode") or "minimize").lower()
    metric_path = objective.get("metric_path")
    target_value = objective.get("target_value")
    use_absolute = bool(objective.get("use_absolute", False))

    if not metric_path:
        return {
            "best_case": None,
            "evaluations": [],
            "warnings": ["Objective did not include metric_path, so sweep cases were not ranked."],
        }

    evaluations = []
    for case in cases:
        raw_metric = _get_path_value(case, metric_path)
        try:
            metric = float(raw_metric)
        except (TypeError, ValueError):
            evaluations.append({
                "index": case.get("index"),
                "value": case.get("sweep", {}).get("value"),
                "metric": raw_metric,
                "score": None,
                "eligible": False,
                "reason": f"Metric path '{metric_path}' was not numeric.",
            })
            continue

        comparable = abs(metric) if use_absolute else metric
        if mode == "maximize":
            score = -comparable
        elif mode == "target":
            try:
                target = float(target_value)
            except (TypeError, ValueError):
                target = 0.0
            score = abs(comparable - target)
        else:
            score = comparable

        evaluations.append({
            "index": case.get("index"),
            "value": case.get("sweep", {}).get("value"),
            "metric": metric,
            "score": score,
            "eligible": bool(case.get("success")),
            "case_file": case.get("case_file"),
        })

    eligible = [item for item in evaluations if item.get("eligible") and item.get("score") is not None]
    if not eligible:
        return {
            "best_case": None,
            "evaluations": evaluations,
            "warnings": ["No successful sweep cases had a numeric objective metric."],
        }

    best_eval = min(eligible, key=lambda item: item["score"])
    best_case = next((case for case in cases if case.get("index") == best_eval.get("index")), None)
    return {
        "best_case": best_case,
        "evaluations": evaluations,
        "warnings": [],
    }


def _run_flowsheet_spec_sweep(arguments: Dict[str, Any]) -> Dict[str, Any]:
    spec = arguments["spec"]
    object_id = arguments["object_id"]
    param = arguments["param"]
    values = arguments["values"]
    output_dir = _resolve_output_dir(arguments.get("output_dir"))
    prefix = arguments.get("output_name_prefix") or f"{spec.get('name', 'flowsheet')}_sweep"
    objective = arguments.get("objective")

    if not isinstance(values, list) or not values:
        return {
            "success": False,
            "data": {},
            "warnings": [],
            "errors": ["values must be a non-empty array."],
        }

    base_validation = flowsheet_builder.validate_spec(spec)
    if not base_validation["success"]:
        return base_validation

    attach_result = _attach_builder_to_bridge()
    if not attach_result["success"]:
        return attach_result

    os.makedirs(output_dir, exist_ok=True)
    cases: list[Dict[str, Any]] = []
    warnings = attach_result.get("warnings", []) + base_validation.get("warnings", [])
    errors: list[str] = []

    for index, value in enumerate(values):
        case_spec = _copy_jsonable(spec)
        patch_result = _patch_spec_object_param(case_spec, object_id, param, value)
        if not patch_result["success"]:
            return patch_result

        safe_prefix = _safe_filename_part(prefix)
        safe_value = _safe_filename_part(value)
        output_path = os.path.join(
            output_dir,
            f"{safe_prefix}_{_safe_filename_part(object_id)}_{_safe_filename_part(param)}_{index}_{safe_value}.dwxmz",
        )

        validation = flowsheet_builder.validate_spec(case_spec)
        if not validation["success"]:
            case = {
                "index": index,
                "sweep": {"object_id": object_id, "param": param, "value": value},
                "success": False,
                "case_file": None,
                "streams": {},
                "units": {},
                "warnings": validation.get("warnings", []),
                "errors": validation.get("errors", []),
            }
            cases.append(case)
            errors.extend(validation.get("errors", []))
            continue

        result = flowsheet_builder.create_flowsheet_from_spec(case_spec, output_path)
        data = result.get("data", {})
        case = {
            "index": index,
            "sweep": {"object_id": object_id, "param": param, "value": value},
            "success": bool(result.get("success")),
            "case_file": data.get("case_file"),
            "streams": data.get("streams", {}),
            "units": data.get("units", {}),
            "parameter_changes": data.get("parameter_changes", []),
            "warnings": result.get("warnings", []),
            "errors": result.get("errors", []),
        }
        cases.append(case)
        warnings.extend(result.get("warnings", []))
        if not result.get("success"):
            errors.extend(result.get("errors", []))

    ranking = _rank_sweep_cases(cases, objective)
    warnings.extend(ranking.get("warnings", []))

    return {
        "success": any(case.get("success") for case in cases),
        "data": {
            "sweep": {
                "object_id": object_id,
                "param": param,
                "values": values,
                "output_dir": output_dir,
                "objective": objective,
            },
            "cases": cases,
            "best_case": ranking.get("best_case"),
            "objective_evaluations": ranking.get("evaluations", []),
        },
        "warnings": warnings,
        "errors": errors,
    }


def _format_optimization_report(payload: Dict[str, Any]) -> Dict[str, Any]:
    sweep_result = payload.get("sweep_result") or payload
    data = sweep_result.get("data", sweep_result)
    sweep = data.get("sweep", {})
    cases = data.get("cases", [])
    best_case = data.get("best_case")
    evaluations = data.get("objective_evaluations", [])
    warnings = sweep_result.get("warnings", [])

    lines = [
        "# DWSIM MCP Optimization Report",
        "",
        "## Sweep",
        "",
        f"- **Object:** `{sweep.get('object_id', '')}`",
        f"- **Parameter:** `{sweep.get('param', '')}`",
        f"- **Values:** `{sweep.get('values', [])}`",
        f"- **Objective:** `{sweep.get('objective', {})}`",
        "",
        "## Cases",
        "",
        "| Index | Value | Success | Metric | Case File |",
        "| --- | ---: | --- | ---: | --- |",
    ]

    eval_by_index = {item.get("index"): item for item in evaluations}
    for case in cases:
        evaluation = eval_by_index.get(case.get("index"), {})
        metric = evaluation.get("metric")
        metric_text = "" if metric is None else str(metric)
        case_file = case.get("case_file") or ""
        lines.append(
            f"| {case.get('index')} | {case.get('sweep', {}).get('value')} | "
            f"{case.get('success')} | {metric_text} | `{case_file}` |"
        )

    lines.extend(["", "## Best Case", ""])
    if best_case:
        lines.append(f"- **Sweep value:** `{best_case.get('sweep', {}).get('value')}`")
        lines.append(f"- **Case file:** `{best_case.get('case_file')}`")
        lines.append("")
        lines.append("### Streams")
        for stream_id, values in best_case.get("streams", {}).items():
            lines.append(f"- **{stream_id}:** `{values}`")
        lines.append("")
        lines.append("### Units")
        for unit_id, values in best_case.get("units", {}).items():
            lines.append(f"- **{unit_id}:** `{values}`")
    else:
        lines.append("- No best case was selected because no objective was supplied or no case had a numeric metric.")

    if warnings:
        lines.extend(["", "## Warnings", ""])
        for warning in warnings:
            lines.append(f"- {warning}")

    return {
        "success": True,
        "data": {
            "markdown": "\n".join(lines),
            "case_count": len(cases),
            "best_case": best_case,
        },
        "warnings": [],
        "errors": [],
    }


def _default_flowsheet_output_path(spec: Dict[str, Any], output_path: str | None) -> str:
    """Resolve Stage B created-case output paths relative to the project root."""
    if output_path:
        if os.path.isabs(output_path):
            return os.path.normpath(output_path)
        return os.path.normpath(os.path.join(PROJECT_ROOT, output_path))

    name = str(spec.get("name") or "flowsheet")
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._") or "flowsheet"
    return os.path.join(PROJECT_ROOT, "generated", f"{safe_name}.dwxmz")


def _attach_builder_to_bridge() -> Dict[str, Any]:
    """Initialize the bridge once and let the builder reuse its Automation2."""
    global flowsheet_builder

    init_result = bridge.initialize()
    if not init_result["success"]:
        return init_result

    flowsheet_builder.dwsim_dir = bridge.dwsim_dir
    flowsheet_builder.automation = bridge.automation
    flowsheet_builder.Cooler = bridge.Cooler
    flowsheet_builder._initialized = True

    return {"success": True, "data": {}, "warnings": init_result.get("warnings", []), "errors": []}


@app.list_tools()
async def list_tools() -> list[Tool]:
    """List available DWSIM tools."""
    return [
        Tool(
            name="dwsim_get_capabilities",
            description="Return DWSIM MCP server capabilities, supported FlowsheetSpec object types, and available tool names.",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
        Tool(
            name="dwsim_get_flowsheet_spec_schema",
            description="Return the FlowsheetSpec JSON Schema owned by the DWSIM MCP server, including supported object and port enums.",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
        Tool(
            name="dwsim_initialize",
            description="Initialize DWSIM environment and load DLLs. Must be called first.",
            inputSchema={
                "type": "object",
                "properties": {
                    "dwsim_dir": {
                        "type": "string",
                        "description": "Path to DWSIM installation directory (optional, uses default if not provided)",
                    }
                },
            },
        ),
        Tool(
            name="dwsim_load_flowsheet",
            description="Load a DWSIM flowsheet file (.dwxmz).",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path to .dwxmz file",
                    }
                },
                "required": ["file_path"],
            },
        ),
        Tool(
            name="dwsim_list_objects",
            description="List all objects in the current flowsheet.",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
        Tool(
            name="dwsim_set_param",
            description="Set a parameter on a unit operation or stream. Supported parameters: temperature_K (stream temperature in K), pressure_Pa (stream pressure in Pa), massflow_kg_s (stream mass flow in kg/s), outlet_temperature_K (cooler outlet temperature in K)",
            inputSchema={
                "type": "object",
                "properties": {
                    "unit_name": {
                        "type": "string",
                        "description": "Name of unit or stream (e.g., 'FEED', 'COOLER', 'OUTLET')",
                    },
                    "param": {
                        "type": "string",
                        "description": "Parameter name: 'temperature_K', 'pressure_Pa', 'massflow_kg_s', or 'outlet_temperature_K'",
                    },
                    "value": {
                        "type": "number",
                        "description": "New value for the parameter in the appropriate units",
                    },
                },
                "required": ["unit_name", "param", "value"],
            },
        ),
        Tool(
            name="dwsim_run_simulation",
            description="Run the flowsheet calculation using the proven GUI-style method.",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
        Tool(
            name="dwsim_get_stream_results",
            description="Get results from a material stream (temperature, pressure, flows).",
            inputSchema={
                "type": "object",
                "properties": {
                    "stream_name": {
                        "type": "string",
                        "description": "Name of stream (e.g., 'FEED', 'OUTLET')",
                    }
                },
                "required": ["stream_name"],
            },
        ),
        Tool(
            name="dwsim_get_unit_duty",
            description="Get duty from a unit operation or energy stream.",
            inputSchema={
                "type": "object",
                "properties": {
                    "unit_name": {
                        "type": "string",
                        "description": "Name of unit or energy stream (e.g., 'COOLER', 'QCOOLER')",
                    }
                },
                "required": ["unit_name"],
            },
        ),
        Tool(
            name="dwsim_export_results",
            description="Export current results to a JSON file.",
            inputSchema={
                "type": "object",
                "properties": {
                    "output_path": {
                        "type": "string",
                        "description": "Path to output JSON file",
                    }
                },
                "required": ["output_path"],
            },
        ),
        Tool(
            name="dwsim_run_param_sweep",
            description="Run a parameter sweep for optimization studies. Varies a single parameter across multiple values and collects stream results and unit duties for each case. Each case returns structured data with set_param.value, streams (e.g., OUTLET.temperature_K), and units (e.g., COOLER.duty_W, QCOOLER.duty_W).",
            inputSchema={
                "type": "object",
                "properties": {
                    "unit_name": {
                        "type": "string",
                        "description": "Name of unit or stream to vary (e.g., 'COOLER', 'FEED')",
                    },
                    "param": {
                        "type": "string",
                        "description": "Parameter to sweep: 'temperature_K', 'pressure_Pa', 'massflow_kg_s', or 'outlet_temperature_K'",
                    },
                    "values": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "List of values to test (e.g., [290, 300, 310])",
                    },
                    "result_streams": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional: Streams to read results from (default: ['FEED', 'OUTLET'])",
                    },
                    "result_units": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional: Units to read duties from (default: ['COOLER', 'QCOOLER'])",
                    },
                },
                "required": ["unit_name", "param", "values"],
            },
        ),
        Tool(
            name="dwsim_standard_cooler_demo",
            description="Run the fixed cooler demo and return both raw sweep JSON and a ready-made Markdown report from the backend. Use this for demos instead of manually assembling duty values.",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Optional path to cooler_test.dwxmz. Uses the default test case if omitted.",
                    }
                },
            },
        ),
        Tool(
            name="dwsim_inspect_object_ports",
            description="Safely inspect DWSIM object ports after AddObject. Returns connector information for MaterialStream, EnergyStream, Cooler, Mixer, ConversionReactor, ShortcutColumn, DistillationColumn, or AbsorptionColumn.",
            inputSchema={
                "type": "object",
                "properties": {
                    "object_type": {
                        "type": "string",
                        "description": "Object type to inspect: MaterialStream, EnergyStream, Cooler, Mixer, ConversionReactor, ShortcutColumn, DistillationColumn, or AbsorptionColumn",
                    }
                },
                "required": ["object_type"],
            },
        ),
        Tool(
            name="dwsim_validate_flowsheet_spec",
            description="Validate a FlowsheetSpec JSON document before creating a DWSIM case. Does not run DWSIM.",
            inputSchema={
                "type": "object",
                "properties": {
                    "spec": {
                        "type": "object",
                        "description": "FlowsheetSpec JSON object to validate.",
                    }
                },
                "required": ["spec"],
            },
        ),
        Tool(
            name="dwsim_create_flowsheet_from_spec",
            description="Create, solve, save, and report a new DWSIM flowsheet from a validated FlowsheetSpec JSON document.",
            inputSchema={
                "type": "object",
                "properties": {
                    "spec": {
                        "type": "object",
                        "description": "FlowsheetSpec JSON object using MCP-supported object types.",
                    },
                    "output_path": {
                        "type": "string",
                        "description": "Optional output .dwxmz path. Relative paths are resolved from the project root.",
                    },
                },
                "required": ["spec"],
            },
        ),
        Tool(
            name="dwsim_run_flowsheet_spec_sweep",
            description="Create and solve one DWSIM case per sweep value from a FlowsheetSpec. Patches one object parameter, saves each .dwxmz, returns stream/unit results, and optionally ranks cases by an explicit objective metric. Use this for Bob optimizer agents on generated flowsheets.",
            inputSchema={
                "type": "object",
                "properties": {
                    "spec": {
                        "type": "object",
                        "description": "Base FlowsheetSpec JSON object to copy for every sweep case.",
                    },
                    "object_id": {
                        "type": "string",
                        "description": "Object id inside spec.objects to patch, e.g. COOLER or FEED.",
                    },
                    "param": {
                        "type": "string",
                        "description": "Parameter name to patch in that object's params, e.g. outlet_temperature_K, temperature_K, pressure_Pa, massflow_kg_s.",
                    },
                    "values": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "Numeric values to test.",
                    },
                    "objective": {
                        "type": "object",
                        "description": "Optional ranking objective: {mode: minimize|maximize|target, metric_path: units.COOLER.duty_W or streams.PRODUCT.temperature_K, target_value?: number, use_absolute?: boolean}.",
                    },
                    "output_dir": {
                        "type": "string",
                        "description": "Optional directory for generated .dwxmz files. Relative paths resolve from the project root.",
                    },
                    "output_name_prefix": {
                        "type": "string",
                        "description": "Optional filename prefix for generated sweep cases.",
                    },
                },
                "required": ["spec", "object_id", "param", "values"],
            },
        ),
        Tool(
            name="dwsim_format_flowsheet_report",
            description="Format a generic markdown report from a dwsim_create_flowsheet_from_spec result. Does not invent simulation values.",
            inputSchema={
                "type": "object",
                "properties": {
                    "build_result": {
                        "type": "object",
                        "description": "Result object from dwsim_create_flowsheet_from_spec or equivalent data.",
                    }
                },
                "required": ["build_result"],
            },
        ),
        Tool(
            name="dwsim_format_optimization_report",
            description="Format a markdown optimization report from dwsim_run_flowsheet_spec_sweep output. Does not invent values.",
            inputSchema={
                "type": "object",
                "properties": {
                    "sweep_result": {
                        "type": "object",
                        "description": "Result object from dwsim_run_flowsheet_spec_sweep.",
                    }
                },
                "required": ["sweep_result"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: Any) -> list[TextContent]:
    """Handle tool calls."""
    async with tool_lock:
        return await _call_tool_locked(name, arguments or {})


async def _call_tool_locked(name: str, arguments: Any) -> list[TextContent]:
    """Handle one DWSIM tool call at a time.

    DWSIM's .NET automation/UI initialization is process-global, so concurrent
    calls or repeated bridge construction can crash the server.
    """
    try:
        print(f"[MCP] tool_call name={name} arguments={json.dumps(arguments, default=str)}", flush=True)

        if name == "dwsim_get_capabilities":
            result = _capabilities()

        elif name == "dwsim_get_flowsheet_spec_schema":
            result = _flowsheet_spec_schema()

        elif name == "dwsim_initialize":
            dwsim_dir = arguments.get("dwsim_dir")
            global bridge
            if dwsim_dir and not bridge._initialized:
                bridge = DWSIMBridge(dwsim_dir)
            elif dwsim_dir and bridge._initialized and bridge.dwsim_dir != dwsim_dir:
                result = {
                    "success": False,
                    "data": {"current_dwsim_dir": bridge.dwsim_dir, "requested_dwsim_dir": dwsim_dir},
                    "warnings": [],
                    "errors": ["DWSIM is already initialized; restart the MCP server to use a different dwsim_dir."],
                }
                return [TextContent(type="text", text=json.dumps(result, indent=2))]
            result = bridge.initialize()
            
        elif name == "dwsim_load_flowsheet":
            file_path = arguments["file_path"]
            result = bridge.load_flowsheet(file_path)
            
        elif name == "dwsim_list_objects":
            result = bridge.list_objects()
            
        elif name == "dwsim_set_param":
            unit_name = arguments["unit_name"]
            param = arguments["param"]
            value = float(arguments["value"])
            result = bridge.set_param(unit_name, param, value)
            
        elif name == "dwsim_run_simulation":
            result = bridge.run_simulation()
            
        elif name == "dwsim_get_stream_results":
            stream_name = arguments["stream_name"]
            result = bridge.get_stream_results(stream_name)
            
        elif name == "dwsim_get_unit_duty":
            unit_name = arguments["unit_name"]
            result = bridge.get_unit_duty(unit_name)
            
        elif name == "dwsim_export_results":
            output_path = arguments["output_path"]
            result = bridge.export_results_json(output_path)
        
        elif name == "dwsim_run_param_sweep":
            unit_name = arguments["unit_name"]
            param = arguments["param"]
            values = [float(v) for v in arguments["values"]]
            result_streams = arguments.get("result_streams")
            result_units = arguments.get("result_units")
            result = bridge.run_param_sweep(
                unit_name, param, values, result_streams, result_units
            )

        elif name == "dwsim_standard_cooler_demo":
            file_path = arguments.get("file_path") if arguments else None
            if file_path:
                result = bridge.run_standard_cooler_demo(file_path)
            else:
                result = bridge.run_standard_cooler_demo()

        elif name == "dwsim_inspect_object_ports":
            object_type = arguments["object_type"]
            attach_result = _attach_builder_to_bridge()
            if not attach_result["success"]:
                result = attach_result
            else:
                result = flowsheet_builder.inspect_object_ports(object_type)
        
        elif name == "dwsim_validate_flowsheet_spec":
            spec = arguments["spec"]
            result = flowsheet_builder.validate_spec(spec)

        elif name == "dwsim_create_flowsheet_from_spec":
            spec = arguments["spec"]
            output_path = _default_flowsheet_output_path(spec, arguments.get("output_path"))

            validation = flowsheet_builder.validate_spec(spec)
            if not validation["success"]:
                result = validation
            else:
                attach_result = _attach_builder_to_bridge()
                if not attach_result["success"]:
                    result = attach_result
                else:
                    result = flowsheet_builder.create_flowsheet_from_spec(spec, output_path)
                    result.setdefault("warnings", [])
                    result["warnings"] = attach_result.get("warnings", []) + result.get("warnings", [])

        elif name == "dwsim_run_flowsheet_spec_sweep":
            result = _run_flowsheet_spec_sweep(arguments)

        elif name == "dwsim_format_flowsheet_report":
            result = _format_flowsheet_report(arguments["build_result"])

        elif name == "dwsim_format_optimization_report":
            result = _format_optimization_report(arguments["sweep_result"])
            
        else:
            result = {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Unknown tool: {name}"]
            }
        
        if name == "dwsim_run_param_sweep":
            print("[MCP] dwsim_run_param_sweep result:", flush=True)
            print(json.dumps(result, indent=2, default=str), flush=True)

        # Format result as JSON string
        result_text = json.dumps(result, indent=2)
        
        return [TextContent(type="text", text=result_text)]
        
    except Exception as e:
        error_result = {
            "success": False,
            "data": {
                "tool": name
            },
            "warnings": [],
            "errors": [str(e)]
        }
        return [TextContent(type="text", text=json.dumps(error_result, indent=2))]


async def run_http_server(host: str = "127.0.0.1", port: int = 8765):
    """Run the MCP server over HTTP."""
    from starlette.applications import Starlette
    from starlette.routing import Route
    import uvicorn
    
    # Create transport with session ID
    transport = StreamableHTTPServerTransport(mcp_session_id=None)
    
    # Create Starlette app with raw ASGI mount
    from starlette.applications import Starlette
    from starlette.routing import Mount
    
    starlette_app = Starlette(
        routes=[
            Mount("/mcp", app=transport.handle_request),
        ]
    )
    
    print(f"DWSIM MCP HTTP Server running on http://{host}:{port}/mcp")
    print(f"Press Ctrl+C to stop")
    
    # Connect transport to MCP server and run both concurrently
    async with transport.connect() as (read_stream, write_stream):
        # Start MCP server in background
        async def run_mcp_server():
            await app.run(
                read_stream,
                write_stream,
                app.create_initialization_options()
            )
        
        # Run both MCP server and HTTP server concurrently
        import anyio
        async with anyio.create_task_group() as tg:
            tg.start_soon(run_mcp_server)
            
            # Run uvicorn server
            config = uvicorn.Config(
                starlette_app,
                host=host,
                port=port,
                log_level="info"
            )
            server = uvicorn.Server(config)
            await server.serve()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="DWSIM MCP HTTP Server")
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host to bind to (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Port to bind to (default: 8765)"
    )
    
    args = parser.parse_args()
    
    asyncio.run(run_http_server(args.host, args.port))


if __name__ == "__main__":
    main()

# Made with Bob
