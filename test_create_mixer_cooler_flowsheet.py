"""
Test DWSIM from-scratch creation with two feeds, a mixer, and a cooler.

This proves the next real unit-operation expansion after Cooler:

H2_FEED + CO2_FEED -> MIXER -> MIXED -> COOLER -> OUTLET
                                      COOLER -> QCOOLER

The extra Methanol/Water compounds are intentionally present at zero feed
composition. This catches DWSIM's default equal-fraction fallback and proves the
mixer is using calculated source streams.
"""

import math
import os
import sys

from dwsim_flowsheet_builder import FlowsheetBuilder, _get_member, _invoke, _safe_float


def _read_stream_composition(stream):
    """Return overall-phase mole fractions keyed by DWSIM compound name."""
    overall = _invoke(stream, "GetPhase", ["Overall"])
    compounds = _get_member(overall, "Compounds")
    composition = {}

    for key in list(compounds.Keys):
        compound = compounds[key]
        value = None
        for member_name in ["MoleFraction", "MolarFraction"]:
            try:
                value = _get_member(compound, member_name)
                break
            except Exception:
                pass
        composition[str(key)] = _safe_float(value)

    return composition


def main():
    print("=" * 70)
    print("Phase 3.5 Stage D-lite - Mixer + Cooler Creation Test")
    print("=" * 70)

    spec = {
        "name": "h2_co2_mixer_cooler_demo",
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
            {
                "id": "COOLER",
                "type": "Cooler",
                "params": {
                    "outlet_temperature_K": 300,
                },
            },
            {"id": "OUTLET", "type": "MaterialStream", "params": {}},
            {"id": "QCOOLER", "type": "EnergyStream", "params": {}},
        ],
        "connections": [
            {"from": "H2_FEED", "from_port": "out", "to": "MIXER", "to_port": "in1"},
            {"from": "CO2_FEED", "from_port": "out", "to": "MIXER", "to_port": "in2"},
            {"from": "MIXER", "from_port": "out", "to": "MIXED", "to_port": "in"},
            {"from": "MIXED", "from_port": "out", "to": "COOLER", "to_port": "in"},
            {"from": "COOLER", "from_port": "out", "to": "OUTLET", "to_port": "in"},
            {"from": "COOLER", "from_port": "energy", "to": "QCOOLER", "to_port": "in"},
        ],
        "solve": {
            "method": "gui_style_request_calculation",
        },
        "outputs": {
            "streams": ["H2_FEED", "CO2_FEED", "MIXED", "OUTLET"],
            "units": ["MIXER", "COOLER", "QCOOLER"],
        },
    }

    builder = FlowsheetBuilder()
    output_path = r"generated\h2_co2_mixer_cooler_demo.dwxmz"
    result = builder.create_flowsheet_from_spec(spec, output_path)

    if not result["success"]:
        print("\n[FAIL] Mixer/cooler flowsheet creation failed")
        for error in result.get("errors", []):
            print(f"  - {error}")
        if result.get("warnings"):
            print("Warnings:")
            for warning in result["warnings"]:
                print(f"  - {warning}")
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

    outlet = data["streams"].get("OUTLET", {})
    outlet_temp = outlet.get("temperature_K")
    outlet_mass = outlet.get("massflow_kg_s")
    cooler_duty = data["units"].get("COOLER", {}).get("duty_W")

    if outlet_temp is None or abs(outlet_temp - 300.0) > 0.5:
        print(f"\n[FAIL] OUTLET.temperature_K expected 300 K, got {outlet_temp}")
        return 1

    if outlet_mass is None or abs(outlet_mass - 1.0) > 1e-6:
        print(f"\n[FAIL] OUTLET.massflow_kg_s expected 1.0, got {outlet_mass}")
        return 1

    if cooler_duty is None or not isinstance(cooler_duty, (int, float)) or not math.isfinite(cooler_duty):
        print(f"\n[FAIL] COOLER duty is not finite: {cooler_duty}")
        return 1

    mixed_comp = _read_stream_composition(builder.created_objects["MIXED"])
    outlet_comp = _read_stream_composition(builder.created_objects["OUTLET"])

    print("\nMIXED composition:")
    for compound, value in mixed_comp.items():
        print(f"  {compound}: {value}")

    print("\nOUTLET composition:")
    for compound, value in outlet_comp.items():
        print(f"  {compound}: {value}")

    h2_molar = data["streams"]["H2_FEED"].get("molarflow_mol_s")
    co2_molar = data["streams"]["CO2_FEED"].get("molarflow_mol_s")
    if h2_molar is None or co2_molar is None:
        print("\n[FAIL] Source stream molar flows were not calculated")
        return 1

    expected_h2 = h2_molar / (h2_molar + co2_molar)
    expected_co2 = co2_molar / (h2_molar + co2_molar)
    expected = {
        "Hydrogen": expected_h2,
        "Carbon dioxide": expected_co2,
        "Methanol": 0.0,
        "Water": 0.0,
    }

    for stream_name, composition in [("MIXED", mixed_comp), ("OUTLET", outlet_comp)]:
        for compound, expected_value in expected.items():
            value = composition.get(compound)
            if value is None:
                print(f"\n[FAIL] {stream_name} missing {compound} mole fraction")
                return 1
            if abs(value - expected_value) > 1e-6:
                print(
                    f"\n[FAIL] {stream_name}.{compound} expected {expected_value}, "
                    f"got {value}"
                )
                return 1

    print("\n[PASS] Mixer + cooler flowsheet created, solved, and saved")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"\n[FAIL] Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
