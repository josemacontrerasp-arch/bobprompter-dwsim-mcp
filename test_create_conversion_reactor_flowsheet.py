"""
Test DWSIM from-scratch creation with feeds, mixer, cooler, and conversion reactor.

H2_FEED + CO2_FEED -> MIXER -> MIXED -> COOLER -> COOLED -> REACTOR
                                                     REACTOR -> OUTLET_VAPOR
                                                     REACTOR -> OUTLET_LIQUID
"""

import math
import os
import sys

from dwsim_flowsheet_builder import FlowsheetBuilder, _get_member, _invoke, _safe_float


def _read_stream_composition(stream):
    overall = _invoke(stream, "GetPhase", ["Overall"])
    compounds = _get_member(overall, "Compounds")
    return {
        str(key): _safe_float(_get_member(compounds[key], "MoleFraction"))
        for key in list(compounds.Keys)
    }


def main():
    print("=" * 70)
    print("Phase 3.5 Stage D-lite - Conversion Reactor Creation Test")
    print("=" * 70)

    spec = {
        "name": "h2_co2_conversion_reactor_demo",
        "compounds": ["Hydrogen", "Carbon dioxide", "Methanol", "Water"],
        "thermo_package": "Peng-Robinson",
        "objects": [
            {
                "id": "H2_FEED",
                "type": "MaterialStream",
                "params": {
                    "temperature_K": 350,
                    "pressure_Pa": 101325,
                    "massflow_kg_s": 0.5,
                    "composition_mole_frac": {
                        "Hydrogen": 1.0,
                        "Carbon dioxide": 0.0,
                        "Methanol": 0.0,
                        "Water": 0.0,
                    },
                },
            },
            {
                "id": "CO2_FEED",
                "type": "MaterialStream",
                "params": {
                    "temperature_K": 350,
                    "pressure_Pa": 101325,
                    "massflow_kg_s": 0.5,
                    "composition_mole_frac": {
                        "Hydrogen": 0.0,
                        "Carbon dioxide": 1.0,
                        "Methanol": 0.0,
                        "Water": 0.0,
                    },
                },
            },
            {"id": "MIXER", "type": "Mixer", "params": {}},
            {"id": "MIXED", "type": "MaterialStream", "params": {}},
            {"id": "COOLER", "type": "Cooler", "params": {"outlet_temperature_K": 300}},
            {"id": "COOLED", "type": "MaterialStream", "params": {}},
            {"id": "QCOOLER", "type": "EnergyStream", "params": {}},
            {
                "id": "REACTOR",
                "type": "ConversionReactor",
                "params": {
                    "reaction_set": "MainReactionSet",
                    "reactions": [
                        {
                            "name": "CO2_to_MeOH_10pct",
                            "description": "CO2 hydrogenation to methanol",
                            "stoichiometry": {
                                "Carbon dioxide": -1.0,
                                "Hydrogen": -3.0,
                                "Methanol": 1.0,
                                "Water": 1.0,
                            },
                            "base_compound": "Carbon dioxide",
                            "phase": "Vapor",
                            "conversion": 0.10,
                        }
                    ],
                },
            },
            {"id": "OUTLET_VAPOR", "type": "MaterialStream", "params": {}},
            {"id": "OUTLET_LIQUID", "type": "MaterialStream", "params": {}},
        ],
        "connections": [
            {"from": "H2_FEED", "from_port": "out", "to": "MIXER", "to_port": "in1"},
            {"from": "CO2_FEED", "from_port": "out", "to": "MIXER", "to_port": "in2"},
            {"from": "MIXER", "from_port": "out", "to": "MIXED", "to_port": "in"},
            {"from": "MIXED", "from_port": "out", "to": "COOLER", "to_port": "in"},
            {"from": "COOLER", "from_port": "out", "to": "COOLED", "to_port": "in"},
            {"from": "COOLER", "from_port": "energy", "to": "QCOOLER", "to_port": "in"},
            {"from": "COOLED", "from_port": "out", "to": "REACTOR", "to_port": "in"},
            {"from": "REACTOR", "from_port": "vapor_out", "to": "OUTLET_VAPOR", "to_port": "in"},
            {"from": "REACTOR", "from_port": "liquid_out", "to": "OUTLET_LIQUID", "to_port": "in"},
        ],
        "solve": {"method": "gui_style_request_calculation"},
        "outputs": {
            "streams": ["COOLED", "OUTLET_VAPOR", "OUTLET_LIQUID"],
            "units": ["MIXER", "COOLER", "QCOOLER", "REACTOR"],
        },
    }

    builder = FlowsheetBuilder()
    output_path = r"generated\h2_co2_conversion_reactor_demo.dwxmz"
    result = builder.create_flowsheet_from_spec(spec, output_path)

    if not result["success"]:
        print("\n[FAIL] Conversion reactor flowsheet creation failed")
        for error in result.get("errors", []):
            print(f"  - {error}")
        return 1

    data = result["data"]
    case_file = data["case_file"]
    print(f"\n[OK] Created case: {case_file}")

    print("\nStreams:")
    for stream_id, props in data["streams"].items():
        print(f"  {stream_id}: {props}")

    print("\nUnits:")
    for unit_id, props in data["units"].items():
        print(f"  {unit_id}: {props}")

    if not os.path.exists(case_file) or os.path.getsize(case_file) == 0:
        print(f"\n[FAIL] Output file missing or empty: {case_file}")
        return 1

    cooled = data["streams"].get("COOLED", {})
    if abs(cooled.get("temperature_K", math.nan) - 300.0) > 0.5:
        print(f"\n[FAIL] COOLED.temperature_K expected 300 K, got {cooled}")
        return 1

    reactor_duty = data["units"].get("REACTOR", {}).get("duty_W")
    if reactor_duty is None or not math.isfinite(reactor_duty):
        print(f"\n[FAIL] REACTOR duty is not finite: {reactor_duty}")
        return 1

    cooled_comp = _read_stream_composition(builder.created_objects["COOLED"])
    vapor_comp = _read_stream_composition(builder.created_objects["OUTLET_VAPOR"])

    print("\nCOOLED composition:")
    for compound, value in cooled_comp.items():
        print(f"  {compound}: {value}")

    print("\nOUTLET_VAPOR composition:")
    for compound, value in vapor_comp.items():
        print(f"  {compound}: {value}")

    if vapor_comp.get("Methanol", 0.0) <= 0.001 or vapor_comp.get("Water", 0.0) <= 0.001:
        print("\n[FAIL] Reactor products were not generated in OUTLET_VAPOR")
        return 1

    if vapor_comp.get("Carbon dioxide", 1.0) >= cooled_comp.get("Carbon dioxide", 0.0):
        print("\n[FAIL] Carbon dioxide did not decrease across the reactor")
        return 1

    print("\n[PASS] Conversion reactor flowsheet created, solved, and saved")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"\n[FAIL] Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
