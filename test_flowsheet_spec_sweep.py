"""
Smoke test for the Bob crew optimizer MCP tools.

This calls the stdio MCP server through local_dwsim_mcp_client.py, creates one
DWSIM case per cooler target, ranks by absolute COOLER duty, and formats the
optimization report.
"""

import json
import os

from local_dwsim_mcp_client import DwsimMcpClient


def main() -> int:
    spec = {
        "name": "phase4_propane_cooler_sweep",
        "compounds": ["Propane"],
        "thermo_package": "Peng-Robinson",
        "objects": [
            {
                "id": "FEED",
                "type": "MaterialStream",
                "params": {
                    "temperature_K": 320.0,
                    "pressure_Pa": 101325.0,
                    "massflow_kg_s": 1.0,
                    "composition_mole_frac": {"Propane": 1.0},
                },
            },
            {
                "id": "COOLER",
                "type": "Cooler",
                "params": {"outlet_temperature_K": 280.0},
            },
            {"id": "PRODUCT", "type": "MaterialStream", "params": {}},
        ],
        "connections": [
            {"from": "FEED", "from_port": "out", "to": "COOLER", "to_port": "in"},
            {"from": "COOLER", "from_port": "out", "to": "PRODUCT", "to_port": "in"},
        ],
        "solve": {"method": "gui_style_request_calculation"},
        "outputs": {"streams": ["FEED", "PRODUCT"], "units": ["COOLER"]},
    }

    client = DwsimMcpClient()
    sweep_result = client.run_flowsheet_spec_sweep(
        spec=spec,
        object_id="COOLER",
        param="outlet_temperature_K",
        values=[279.0, 280.0],
        objective={
            "mode": "minimize",
            "metric_path": "units.COOLER.duty_W",
            "use_absolute": True,
        },
        output_name_prefix="phase4_propane_cooler_sweep",
    )
    report_result = client.format_optimization_report(sweep_result)

    output = {
        "sweep_success": sweep_result.get("success"),
        "case_count": len(sweep_result.get("data", {}).get("cases", [])),
        "best_case_file": (
            sweep_result.get("data", {})
            .get("best_case", {})
            .get("case_file")
            if sweep_result.get("data", {}).get("best_case")
            else None
        ),
        "report_success": report_result.get("success"),
        "errors": sweep_result.get("errors", []) + report_result.get("errors", []),
        "warnings": sweep_result.get("warnings", []) + report_result.get("warnings", []),
    }

    results_path = os.path.join(os.path.dirname(__file__), "test_flowsheet_spec_sweep_results.json")
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)

    print(json.dumps(output, indent=2))
    return 0 if output["sweep_success"] and output["report_success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
