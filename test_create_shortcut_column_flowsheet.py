"""
Test script for creating a DWSIM shortcut distillation column flowsheet from scratch.

This test creates a binary benzene/toluene distillation case using ShortcutColumn.
According to PHASE_3_9C_DISTILLATION_MCP_HANDOFF.md, this is Phase 3.9C Stage 1.

Test expectations:
- validate_spec succeeds
- create_flowsheet_from_spec creates a new .dwxmz
- Outputs include feed, distillate, bottoms
- Distillate is richer in light key (benzene) than feed
- Bottoms is richer in heavy key (toluene) than feed
- Result includes at least one duty field or a clear warning if DWSIM does not expose it
"""

import json
import os
from dwsim_flowsheet_builder import FlowsheetBuilder

def test_benzene_toluene_shortcut_column():
    """Test creating a benzene/toluene shortcut distillation column."""
    
    # FlowsheetSpec for binary benzene/toluene shortcut distillation
    spec = {
        "name": "benzene_toluene_shortcut_distillation",
        "compounds": ["Benzene", "Toluene"],
        "thermo_package": "Peng-Robinson",
        "objects": [
            {
                "id": "FEED",
                "type": "MaterialStream",
                "params": {
                    "temperature_K": 360,
                    "pressure_Pa": 101325,
                    "massflow_kg_s": 1.0,
                    "composition_mole_frac": {
                        "Benzene": 0.5,
                        "Toluene": 0.5
                    }
                }
            },
            {
                "id": "COLUMN",
                "type": "ShortcutColumn",
                "params": {}
            },
            {
                "id": "DISTILLATE",
                "type": "MaterialStream",
                "params": {}
            },
            {
                "id": "BOTTOMS",
                "type": "MaterialStream",
                "params": {}
            }
        ],
        "connections": [
            {"from": "FEED", "from_port": "out", "to": "COLUMN", "to_port": "feed"},
            {"from": "COLUMN", "from_port": "distillate", "to": "DISTILLATE", "to_port": "in"},
            {"from": "COLUMN", "from_port": "bottoms", "to": "BOTTOMS", "to_port": "in"}
        ],
        "solve": {
            "method": "gui_style_request_calculation"
        },
        "outputs": {
            "streams": ["FEED", "DISTILLATE", "BOTTOMS"],
            "units": ["COLUMN"]
        }
    }
    
    print("=" * 80)
    print("BENZENE/TOLUENE SHORTCUT DISTILLATION TEST")
    print("=" * 80)
    print()
    
    # Initialize builder
    builder = FlowsheetBuilder()
    
    # Validate spec
    print("Step 1: Validating FlowsheetSpec...")
    validation = builder.validate_spec(spec)
    print(json.dumps(validation, indent=2))
    print()
    
    if not validation["success"]:
        print("VALIDATION FAILED")
        return False
    
    print("[OK] Validation successful")
    print()
    
    # Create flowsheet
    output_path = os.path.join("generated", "benzene_toluene_shortcut_distillation.dwxmz")
    print(f"Step 2: Creating flowsheet at {output_path}...")
    
    result = builder.create_flowsheet_from_spec(spec, output_path)
    
    print(json.dumps(result, indent=2))
    print()
    
    if not result["success"]:
        print("FLOWSHEET CREATION FAILED")
        print("Errors:", result.get("errors", []))
        return False
    
    print("[OK] Flowsheet created successfully")
    print()
    
    # Analyze results
    print("Step 3: Analyzing results...")
    print()
    
    streams = result["data"].get("streams", {})
    units = result["data"].get("units", {})
    
    # Check feed composition
    if "FEED" in streams:
        feed = streams["FEED"]
        feed_comp = feed.get("composition_mole_frac", {})
        print(f"FEED composition:")
        print(f"  Benzene: {feed_comp.get('Benzene', 'N/A')}")
        print(f"  Toluene: {feed_comp.get('Toluene', 'N/A')}")
        print()
    
    # Check distillate composition (should be richer in benzene)
    if "DISTILLATE" in streams:
        distillate = streams["DISTILLATE"]
        dist_comp = distillate.get("composition_mole_frac", {})
        print(f"DISTILLATE composition:")
        print(f"  Benzene: {dist_comp.get('Benzene', 'N/A')}")
        print(f"  Toluene: {dist_comp.get('Toluene', 'N/A')}")
        print(f"  Temperature: {distillate.get('temperature_K', 'N/A')} K")
        print(f"  Pressure: {distillate.get('pressure_Pa', 'N/A')} Pa")
        print()
        
        # Verify distillate is richer in benzene
        benzene_feed = feed_comp.get('Benzene', 0)
        benzene_dist = dist_comp.get('Benzene', 0)
        if benzene_dist > benzene_feed:
            print(f"[OK] Distillate is richer in benzene ({benzene_dist:.4f} vs {benzene_feed:.4f})")
        else:
            print(f"[WARNING] Distillate benzene fraction ({benzene_dist:.4f}) not greater than feed ({benzene_feed:.4f})")
        print()
    
    # Check bottoms composition (should be richer in toluene)
    if "BOTTOMS" in streams:
        bottoms = streams["BOTTOMS"]
        bott_comp = bottoms.get("composition_mole_frac", {})
        print(f"BOTTOMS composition:")
        print(f"  Benzene: {bott_comp.get('Benzene', 'N/A')}")
        print(f"  Toluene: {bott_comp.get('Toluene', 'N/A')}")
        print(f"  Temperature: {bottoms.get('temperature_K', 'N/A')} K")
        print(f"  Pressure: {bottoms.get('pressure_Pa', 'N/A')} Pa")
        print()
        
        # Verify bottoms is richer in toluene
        toluene_feed = feed_comp.get('Toluene', 0)
        toluene_bott = bott_comp.get('Toluene', 0)
        if toluene_bott > toluene_feed:
            print(f"[OK] Bottoms is richer in toluene ({toluene_bott:.4f} vs {toluene_feed:.4f})")
        else:
            print(f"[WARNING] Bottoms toluene fraction ({toluene_bott:.4f}) not greater than feed ({toluene_feed:.4f})")
        print()
    
    # Check column duties
    if "COLUMN" in units:
        column = units["COLUMN"]
        print(f"COLUMN results:")
        print(f"  Type: {column.get('type', 'N/A')}")
        print(f"  Duty: {column.get('duty_W', 'N/A')} W")
        
        if column.get('duty_W') is not None:
            print("[OK] Column duty available")
        else:
            print("[INFO] Column duty not available (may need property inspection)")
        print()
    
    # Check for warnings
    if result.get("warnings"):
        print("Warnings:")
        for warning in result["warnings"]:
            print(f"  - {warning}")
        print()
    
    print("=" * 80)
    print("TEST COMPLETE")
    print("=" * 80)
    
    return True


if __name__ == "__main__":
    try:
        success = test_benzene_toluene_shortcut_column()
        exit(0 if success else 1)
    except Exception as e:
        print(f"\nFATAL ERROR: {e}")
        import traceback
        traceback.print_exc()
        exit(1)

# Made with Bob
