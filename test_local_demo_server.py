"""
Test script for local_demo_server.py - Phase 3.9A.

Usage:
    .venv\\Scripts\\python.exe test_local_demo_server.py

The server must already be running:
    .venv\\Scripts\\python.exe local_demo_server.py
"""

import os
import sys

import requests


BASE_URL = "http://127.0.0.1:8899"


def test_health_endpoint():
    """Test the health check endpoint."""
    print("Testing health endpoint...")
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        if response.status_code != 200:
            print(f"[FAIL] Health check failed with status {response.status_code}")
            return False

        data = response.json()
        print(f"[OK] Health check passed: {data}")
        return True
    except Exception as e:
        print(f"[FAIL] Health check error: {e}")
        return False


def test_run_demo_h2_co2():
    """Test the run-demo endpoint with H2/CO2 conversion reactor prompt."""
    print("\nTesting /api/run-demo with H2/CO2 conversion reactor prompt...")

    prompt = (
        "Build H2 and CO2 feeds, mix them, cool the mixed stream to 300 K, "
        "then send it to a conversion reactor that converts CO2 and H2 to "
        "methanol and water. Use Peng-Robinson, 0.5 kg/s H2, 0.5 kg/s CO2, "
        "350 K, 1 atm, and 10% CO2 conversion. Report the created case file, "
        "outlet conditions, and duties."
    )

    try:
        response = requests.post(
            f"{BASE_URL}/api/run-demo",
            json={"prompt": prompt},
            timeout=180,
        )

        print(f"Response status: {response.status_code}")
        if response.status_code != 200:
            print(f"[FAIL] Request failed: {response.text}")
            return False

        result = response.json()
        if not result.get("success"):
            print("[FAIL] Demo returned success=false")
            print(f"Errors: {result.get('errors', [])}")
            return False

        print("[OK] Demo succeeded")

        for required_key in [
            "run_id",
            "workflow",
            "events",
            "bob_interpretation",
            "spec",
            "case_file",
            "streams",
            "units",
            "markdown_report",
            "warnings",
            "errors",
        ]:
            if required_key not in result:
                print(f"[FAIL] Response missing required key: {required_key}")
                return False

        case_file = result["case_file"]
        print(f"Case file: {case_file}")
        if not os.path.exists(case_file) or os.path.getsize(case_file) == 0:
            print("[FAIL] Case file missing or empty")
            return False
        print("[OK] Case file exists")

        events = result.get("events", [])
        expected_agents = ["Orchestrator", "Designer", "Validator", "Builder", "Reporter"]
        actual_agents = [event.get("agent") for event in events]
        for agent in expected_agents:
            if agent not in actual_agents:
                print(f"[FAIL] Missing event for agent: {agent}")
                return False
        print(f"[OK] Agent events present: {actual_agents}")

        streams = result.get("streams", {})
        cooled = streams.get("COOLED")
        if not cooled:
            print("[FAIL] COOLED stream missing")
            return False

        cooled_temp = cooled.get("temperature_K")
        print(f"COOLED temperature_K: {cooled_temp}")
        if cooled_temp is None or abs(float(cooled_temp) - 300.0) > 0.5:
            print("[FAIL] COOLED stream is not at target 300 K")
            return False
        print("[OK] COOLED stream is at 300 K")

        outlet_vapor = streams.get("OUTLET_VAPOR")
        if not outlet_vapor:
            print("[FAIL] OUTLET_VAPOR stream missing")
            return False

        composition = outlet_vapor.get("composition_mole_frac", {})
        methanol = composition.get("Methanol", 0.0)
        water = composition.get("Water", 0.0)
        print(f"OUTLET_VAPOR Methanol mole fraction: {methanol}")
        print(f"OUTLET_VAPOR Water mole fraction: {water}")

        if not methanol or float(methanol) <= 0:
            print("[FAIL] Methanol is missing or zero")
            return False
        if not water or float(water) <= 0:
            print("[FAIL] Water is missing or zero")
            return False
        print("[OK] OUTLET_VAPOR contains nonzero Methanol and Water")

        units = result.get("units", {})
        for unit_id in ["COOLER", "QCOOLER", "REACTOR"]:
            if unit_id not in units:
                print(f"[FAIL] Missing unit result: {unit_id}")
                return False
        print("[OK] Unit results include COOLER, QCOOLER, and REACTOR")

        return True
    except requests.exceptions.Timeout:
        print("[FAIL] Request timed out")
        return False
    except Exception as e:
        print(f"[FAIL] Test error: {e}")
        import traceback

        traceback.print_exc()
        return False


def test_unsupported_workflow():
    """Test that unsupported workflows return clear errors."""
    print("\nTesting unsupported workflow detection...")

    try:
        response = requests.post(
            f"{BASE_URL}/api/run-demo",
            json={"prompt": "Build a compressor train with an intercooler and recycle loop"},
            timeout=10,
        )
        result = response.json()

        if response.status_code == 200 or result.get("success"):
            print("[FAIL] Unsupported workflow should not succeed")
            return False

        errors = result.get("errors", [])
        if not errors:
            print("[FAIL] Unsupported workflow did not return errors")
            return False

        print("[OK] Correctly rejected unsupported workflow")
        print(f"Errors: {errors}")
        return True
    except Exception as e:
        print(f"[FAIL] Unsupported workflow test error: {e}")
        return False


def test_run_demo_distillation():
    """Test the deterministic ShortcutColumn demo route."""
    print("\nTesting /api/run-demo with ShortcutColumn distillation prompt...")

    prompt = (
        "Create a binary benzene and toluene shortcut distillation column in DWSIM. "
        "Use a 1 kg/s feed at 360 K and 1 atm with 50 mol% benzene and 50 mol% toluene. "
        "Create distillate and bottoms streams and save the generated DWSIM case file."
    )

    try:
        response = requests.post(
            f"{BASE_URL}/api/run-demo",
            json={"prompt": prompt},
            timeout=180,
        )

        print(f"Response status: {response.status_code}")
        if response.status_code != 200:
            print(f"[FAIL] Request failed: {response.text}")
            return False

        result = response.json()
        if not result.get("success"):
            print("[FAIL] Distillation demo returned success=false")
            print(f"Errors: {result.get('errors', [])}")
            return False

        if result.get("workflow") != "distillation":
            print(f"[FAIL] Expected distillation workflow, got {result.get('workflow')}")
            return False

        case_file = result["case_file"]
        print(f"Case file: {case_file}")
        if not os.path.exists(case_file) or os.path.getsize(case_file) == 0:
            print("[FAIL] Case file missing or empty")
            return False

        streams = result.get("streams", {})
        for stream_id in ["FEED", "DISTILLATE", "BOTTOMS"]:
            if stream_id not in streams:
                print(f"[FAIL] Missing stream result: {stream_id}")
                return False

        units = result.get("units", {})
        if "COLUMN" not in units:
            print("[FAIL] Missing COLUMN unit result")
            return False

        print("[OK] ShortcutColumn case file was created and reported")
        return True
    except requests.exceptions.Timeout:
        print("[FAIL] Request timed out")
        return False
    except Exception as e:
        print(f"[FAIL] Distillation test error: {e}")
        import traceback

        traceback.print_exc()
        return False


def main():
    """Run all tests."""
    print("=" * 70)
    print("Local Demo Server Test Suite - Phase 3.9A")
    print("=" * 70)

    if not test_health_endpoint():
        print("\n[FAIL] Server is not running. Start it with:")
        print("  .venv\\Scripts\\python.exe local_demo_server.py")
        sys.exit(1)

    tests = [
        ("H2/CO2 Conversion Reactor", test_run_demo_h2_co2),
        ("ShortcutColumn Distillation", test_run_demo_distillation),
        ("Unsupported Workflow Detection", test_unsupported_workflow),
    ]

    passed = 0
    failed = 0
    for test_name, test_func in tests:
        print(f"\n{'=' * 70}")
        print(f"Test: {test_name}")
        print(f"{'=' * 70}")
        if test_func():
            passed += 1
        else:
            failed += 1

    print(f"\n{'=' * 70}")
    print("Test Summary")
    print(f"{'=' * 70}")
    print(f"Passed: {passed}/{len(tests)}")
    print(f"Failed: {failed}/{len(tests)}")

    if failed:
        sys.exit(1)

    print("\n[OK] All tests passed!")


if __name__ == "__main__":
    main()
