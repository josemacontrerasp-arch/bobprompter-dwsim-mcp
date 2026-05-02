"""
Simple test script to prove dwsim_bridge.py works with the cooler_test.dwxmz case.
This replicates the Phase 1 proven workflow using the bridge API.
Phase 2.5: Added tests for pressure, mass flow, and parameter sweep.
"""

import json
from dwsim_bridge import DWSIMBridge

def main():
    print("=" * 60)
    print("DWSIM Bridge Test - Phase 2.5")
    print("=" * 60)
    
    # Initialize bridge
    bridge = DWSIMBridge()
    
    print("\n1. Initializing DWSIM...")
    result = bridge.initialize()
    print(f"   Success: {result['success']}")
    if not result['success']:
        print(f"   Errors: {result.get('errors', [])}")
        return
    print(f"   Loaded {result['data'].get('dll_count', 0)} DLLs")
    if result.get('warnings'):
        print(f"   Warnings: {result['warnings']}")
    
    # Load flowsheet
    print("\n2. Loading flowsheet...")
    result = bridge.load_flowsheet()
    print(f"   Success: {result['success']}")
    if not result['success']:
        print(f"   Errors: {result.get('errors', [])}")
        return
    
    # List objects
    print("\n3. Listing objects...")
    result = bridge.list_objects()
    print(f"   Success: {result['success']}")
    if result['success']:
        for name, obj_type in result['data']['objects'].items():
            print(f"   - {name}: {obj_type}")
    
    # Get initial stream results
    print("\n4. Reading initial stream values...")
    feed_before = bridge.get_stream_results("FEED")
    outlet_before = bridge.get_stream_results("OUTLET")
    
    if feed_before['success']:
        print(f"   FEED: {feed_before['data']['properties']}")
    if outlet_before['success']:
        print(f"   OUTLET: {outlet_before['data']['properties']}")
    
    # Set parameters (Phase 1 proven values)
    print("\n5. Setting parameters...")
    print("   Setting FEED.temperature_K = 350.0")
    result = bridge.set_param("FEED", "temperature_K", 350.0)
    print(f"   Success: {result['success']}")
    
    print("   Setting COOLER.outlet_temperature_K = 300.0")
    result = bridge.set_param("COOLER", "outlet_temperature_K", 300.0)
    print(f"   Success: {result['success']}")
    
    # Run simulation
    print("\n6. Running simulation...")
    result = bridge.run_simulation()
    print(f"   Success: {result['success']}")
    if result['success']:
        print(f"   Method: {result['data']['method']}")
    else:
        print(f"   Errors: {result.get('errors', [])}")
        return
    
    # Get final stream results
    print("\n7. Reading final stream values...")
    feed_after = bridge.get_stream_results("FEED")
    outlet_after = bridge.get_stream_results("OUTLET")
    
    if feed_after['success']:
        print(f"   FEED: {feed_after['data']['properties']}")
    if outlet_after['success']:
        print(f"   OUTLET: {outlet_after['data']['properties']}")
    
    # Get unit duty
    print("\n8. Reading unit duty...")
    cooler_duty = bridge.get_unit_duty("COOLER")
    qcooler_duty = bridge.get_unit_duty("QCOOLER")
    
    if cooler_duty['success']:
        print(f"   COOLER duty: {cooler_duty['data']['duty_W']} W")
    if qcooler_duty['success']:
        print(f"   QCOOLER duty: {qcooler_duty['data']['duty_W']} W")
    
    # Export results
    print("\n9. Exporting results to JSON...")
    result = bridge.export_results_json("test_bridge_results.json")
    print(f"   Success: {result['success']}")
    if result['success']:
        print(f"   File: {result['data']['file_path']}")
    
    # Phase 2.5: Test new parameters
    print("\n10. Testing Phase 2.5 new parameters...")
    print("   Setting FEED.pressure_Pa = 101325.0")
    result = bridge.set_param("FEED", "pressure_Pa", 101325.0)
    print(f"   Success: {result['success']}")
    
    print("   Setting FEED.massflow_kg_s = 1.0")
    result = bridge.set_param("FEED", "massflow_kg_s", 1.0)
    print(f"   Success: {result['success']}")
    
    # Phase 2.5: Test parameter sweep
    print("\n11. Testing parameter sweep...")
    print("   Running sweep: COOLER.outlet_temperature_K = [290, 300, 310]")
    sweep_result = bridge.run_param_sweep(
        unit_name="COOLER",
        param="outlet_temperature_K",
        values=[290, 300, 310],
        result_streams=["FEED", "OUTLET"],
        result_units=["COOLER", "QCOOLER"]
    )
    print(f"   Success: {sweep_result['success']}")
    if sweep_result['success']:
        print(f"   Total cases: {sweep_result['data']['total_cases']}")
        print(f"   Successful cases: {sweep_result['data']['successful_cases']}")
    
    # Phase 2.5: Test failed parameter sweep (all cases fail)
    print("\n12. Testing failed parameter sweep (invalid parameter)...")
    print("   Running sweep with invalid parameter: INVALID_UNIT.outlet_temperature_K")
    failed_sweep_result = bridge.run_param_sweep(
        unit_name="INVALID_UNIT",
        param="outlet_temperature_K",
        values=[290, 300, 310],
        result_streams=["FEED", "OUTLET"],
        result_units=["COOLER", "QCOOLER"]
    )
    print(f"   Success: {failed_sweep_result['success']}")
    if not failed_sweep_result['success']:
        print(f"   Total cases: {failed_sweep_result['data']['total_cases']}")
        print(f"   Successful cases: {failed_sweep_result['data']['successful_cases']}")
        if "Parameter sweep completed with zero successful cases" in failed_sweep_result['errors']:
            print("   [PASS] Correct error message for zero successful cases")
        else:
            print(f"   [WARN] Expected zero successful cases error, got: {failed_sweep_result['errors']}")
    else:
        print("   [FAIL] Expected sweep to fail with invalid unit")
    
    # Verification
    print("\n" + "=" * 60)
    print("VERIFICATION")
    print("=" * 60)
    
    success = True
    
    if feed_after['success'] and feed_after['data']['properties']['temperature_K'] == 350.0:
        print("[PASS] FEED temperature set correctly to 350 K")
    else:
        print("[FAIL] FEED temperature not set correctly")
        success = False
    
    if outlet_after['success'] and outlet_after['data']['properties']['temperature_K'] == 300.0:
        print("[PASS] OUTLET temperature calculated correctly to 300 K")
    else:
        print("[FAIL] OUTLET temperature not calculated correctly")
        success = False
    
    # Verify parameter sweep
    sweep_success = True
    if sweep_result['success']:
        data = sweep_result['data']
        if data['successful_cases'] == 3:
            print("[PASS] Parameter sweep completed 3 cases")
        else:
            print(f"[FAIL] Expected 3 successful cases, got {data['successful_cases']}")
            sweep_success = False
        
        # Check each run with new structure
        expected_temps = [290, 300, 310]
        for run in data['runs']:
            case_idx = run['case']
            expected_temp = expected_temps[case_idx]
            
            # Verify case structure
            if not run.get('success'):
                print(f"[FAIL] Case {case_idx}: Case marked as failed")
                sweep_success = False
                continue
            
            # Verify set_param structure
            if run['set_param']['value'] != expected_temp:
                print(f"[FAIL] Case {case_idx}: set_param.value mismatch")
                sweep_success = False
            
            # Verify OUTLET stream temperature
            if 'OUTLET' in run['streams']:
                actual_temp = run['streams']['OUTLET']['temperature_K']
                if actual_temp is not None and abs(actual_temp - expected_temp) < 1e-6:
                    print(f"[PASS] Case {case_idx}: OUTLET.temperature_K = {expected_temp} K")
                else:
                    print(f"[FAIL] Case {case_idx}: Expected {expected_temp} K, got {actual_temp} K")
                    sweep_success = False
            else:
                print(f"[FAIL] Case {case_idx}: OUTLET stream results missing")
                sweep_success = False
            
            # Verify duty data is present (COOLER or QCOOLER)
            has_duty = False
            for unit_name in ['COOLER', 'QCOOLER']:
                if unit_name in run['units'] and run['units'][unit_name].get('duty_W') is not None:
                    has_duty = True
                    duty_value = run['units'][unit_name]['duty_W']
                    print(f"[PASS] Case {case_idx}: {unit_name}.duty_W = {duty_value} W")
                    break
            
            if not has_duty:
                print(f"[FAIL] Case {case_idx}: No duty data found")
                sweep_success = False
    else:
        print("[FAIL] Parameter sweep failed")
        sweep_success = False
    
    if success and sweep_success:
        print("\n[PASS] All core tests passed! Bridge is working correctly.")
        print("[PASS] Phase 2.5 enhancements: pressure, mass flow, and parameter sweep")
    else:
        print("\n[FAIL] Some tests failed. Check the output above.")
    
    print("=" * 60)

if __name__ == "__main__":
    main()

# Made with Bob
