r"""
Test script for DWSIM MCP HTTP endpoint.

This script tests the HTTP MCP server locally to verify:
1. Server starts and responds
2. MCP protocol handshake works
3. Tools are listed correctly
4. dwsim_initialize can be called
5. Basic DWSIM operations work

Usage:
    1. Start the HTTP server in one terminal:
       .venv\Scripts\python.exe dwsim_mcp_http_server.py
    
    2. Run this test in another terminal:
       .venv\Scripts\python.exe test_mcp_http_endpoint.py
"""

import asyncio
import json
import os
import sys
from typing import Any, Dict

import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client


def sample_flowsheet_spec() -> Dict[str, Any]:
    """Return the Stage A propane cooler FlowsheetSpec."""
    return {
        "name": "mcp_propane_cooler_demo",
        "compounds": ["Propane"],
        "thermo_package": "Peng-Robinson",
        "objects": [
            {
                "id": "FEED",
                "type": "MaterialStream",
                "params": {
                    "temperature_K": 350,
                    "pressure_Pa": 101325,
                    "massflow_kg_s": 1.0,
                    "composition_mole_frac": {
                        "Propane": 1.0
                    }
                }
            },
            {
                "id": "COOLER",
                "type": "Cooler",
                "params": {
                    "outlet_temperature_K": 300
                }
            },
            {
                "id": "OUTLET",
                "type": "MaterialStream",
                "params": {}
            },
            {
                "id": "QCOOLER",
                "type": "EnergyStream",
                "params": {}
            }
        ],
        "connections": [
            {
                "from": "FEED",
                "from_port": "out",
                "to": "COOLER",
                "to_port": "in"
            },
            {
                "from": "COOLER",
                "from_port": "out",
                "to": "OUTLET",
                "to_port": "in"
            },
            {
                "from": "COOLER",
                "from_port": "energy",
                "to": "QCOOLER",
                "to_port": "in"
            }
        ],
        "solve": {
            "method": "gui_style_request_calculation"
        },
        "outputs": {
            "streams": ["FEED", "OUTLET"],
            "units": ["COOLER", "QCOOLER"]
        }
    }


def sample_conversion_reactor_spec() -> Dict[str, Any]:
    """Return the Stage D-lite H2/CO2 mixer-cooler-reactor FlowsheetSpec."""
    return {
        "name": "mcp_h2_co2_conversion_reactor_demo",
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


async def test_mcp_endpoint(base_url: str = "http://127.0.0.1:8765/mcp"):
    """Test the MCP HTTP endpoint."""
    
    print(f"Testing MCP endpoint at: {base_url}")
    print("=" * 60)
    
    try:
        # Create MCP client
        async with streamable_http_client(base_url) as (read, write, get_session_id):
            async with ClientSession(read, write) as session:
                # Initialize session
                print("\n1. Initializing MCP session...")
                await session.initialize()
                session_id = get_session_id()
                print(f"   [PASS] Session initialized (ID: {session_id})")
                
                # List tools
                print("\n2. Listing available tools...")
                tools_result = await session.list_tools()
                tools = tools_result.tools
                print(f"   [PASS] Found {len(tools)} tools:")
                for tool in tools:
                    print(f"     - {tool.name}")
                
                # Verify expected tools
                expected_tools = [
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
                    "dwsim_validate_flowsheet_spec",
                    "dwsim_create_flowsheet_from_spec",
                ]
                
                tool_names = [t.name for t in tools]
                missing = [t for t in expected_tools if t not in tool_names]
                if missing:
                    print(f"   [FAIL] Missing tools: {missing}")
                    return False
                print("   [PASS] All expected tools present")
                
                # Test dwsim_initialize
                print("\n3. Testing dwsim_initialize...")
                init_result = await session.call_tool(
                    "dwsim_initialize",
                    {"dwsim_dir": r"C:\Users\Josem\AppData\Local\DWSIM"},
                )
                init_content = init_result.content[0].text
                init_data = json.loads(init_content)
                
                if init_data.get("success"):
                    print("   [PASS] DWSIM initialized successfully")
                    print(f"     Loaded {init_data['data'].get('dll_count', 0)} DLLs")
                else:
                    print(f"   [FAIL] Initialization failed: {init_data.get('errors')}")
                    return False
                
                # Test dwsim_load_flowsheet
                print("\n4. Testing dwsim_load_flowsheet...")
                test_file = r"C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz"
                load_result = await session.call_tool(
                    "dwsim_load_flowsheet",
                    {"file_path": test_file}
                )
                load_content = load_result.content[0].text
                load_data = json.loads(load_content)
                
                if load_data.get("success"):
                    print(f"   [PASS] Flowsheet loaded: {test_file}")
                else:
                    print(f"   [FAIL] Load failed: {load_data.get('errors')}")
                    return False
                
                # Test dwsim_list_objects
                print("\n5. Testing dwsim_list_objects...")
                list_result = await session.call_tool("dwsim_list_objects", {})
                list_content = list_result.content[0].text
                list_data = json.loads(list_content)
                
                if list_data.get("success"):
                    objects = list_data["data"].get("objects", {})
                    print(f"   [PASS] Found {len(objects)} objects:")
                    for name, obj_type in objects.items():
                        print(f"     - {name}: {obj_type}")
                else:
                    print(f"   [FAIL] List failed: {list_data.get('errors')}")
                    return False
                
                # Test dwsim_run_simulation
                print("\n6. Testing dwsim_run_simulation...")
                sim_result = await session.call_tool("dwsim_run_simulation", {})
                sim_content = sim_result.content[0].text
                sim_data = json.loads(sim_content)
                
                if sim_data.get("success"):
                    print("   [PASS] Simulation completed")
                    print(f"     Method: {sim_data['data'].get('method')}")
                else:
                    print(f"   [FAIL] Simulation failed: {sim_data.get('errors')}")
                    return False
                
                # Test dwsim_get_stream_results
                print("\n7. Testing dwsim_get_stream_results...")
                stream_result = await session.call_tool(
                    "dwsim_get_stream_results",
                    {"stream_name": "OUTLET"}
                )
                stream_content = stream_result.content[0].text
                stream_data = json.loads(stream_content)
                
                if stream_data.get("success"):
                    props = stream_data["data"]["properties"]
                    print("   [PASS] Stream results retrieved:")
                    print(f"     Temperature: {props.get('temperature_K')} K")
                    print(f"     Pressure: {props.get('pressure_Pa')} Pa")
                    print(f"     Mass flow: {props.get('massflow_kg_s')} kg/s")
                else:
                    print(f"   [FAIL] Get stream failed: {stream_data.get('errors')}")
                    return False
                
                # Test dwsim_run_param_sweep
                print("\n8. Testing dwsim_run_param_sweep...")
                sweep_result = await session.call_tool(
                    "dwsim_run_param_sweep",
                    {
                        "unit_name": "COOLER",
                        "param": "outlet_temperature_K",
                        "values": [290, 300, 310]
                    }
                )
                sweep_content = sweep_result.content[0].text
                sweep_data = json.loads(sweep_content)
                
                if sweep_data.get("success"):
                    runs = sweep_data["data"]["runs"]
                    successful = sweep_data["data"]["successful_cases"]
                    print(f"   [PASS] Parameter sweep completed: {successful}/{len(runs)} successful cases")
                    
                    # Verify each case has the new structure
                    expected_temps = [290, 300, 310]
                    for run in runs:
                        case_idx = run["case"]
                        expected_temp = expected_temps[case_idx]
                        
                        # Check set_param.value
                        if run["set_param"]["value"] != expected_temp:
                            print(f"   [FAIL] Case {case_idx}: set_param.value mismatch")
                            return False
                        
                        # Check OUTLET.temperature_K
                        if "OUTLET" in run["streams"]:
                            outlet_temp = run["streams"]["OUTLET"]["temperature_K"]
                            if abs(outlet_temp - expected_temp) < 1e-6:
                                print(f"     [PASS] Case {case_idx}: Set {expected_temp}K -> OUTLET {outlet_temp}K")
                            else:
                                print(f"   [FAIL] Case {case_idx}: Expected {expected_temp}K, got {outlet_temp}K")
                                return False
                        else:
                            print(f"   [FAIL] Case {case_idx}: OUTLET stream missing")
                            return False
                        
                        # Check duty data (COOLER or QCOOLER)
                        has_duty = False
                        for unit_name in ["COOLER", "QCOOLER"]:
                            if unit_name in run["units"] and run["units"][unit_name].get("duty_W") is not None:
                                duty = run["units"][unit_name]["duty_W"]
                                print(f"     [PASS] Case {case_idx}: {unit_name}.duty_W = {duty} W")
                                has_duty = True
                                break
                        
                        if not has_duty:
                            print(f"   [FAIL] Case {case_idx}: No duty data found")
                            return False
                else:
                    print(f"   [FAIL] Param sweep failed: {sweep_data.get('errors')}")
                    return False

                # Test dwsim_standard_cooler_demo
                print("\n9. Testing dwsim_standard_cooler_demo...")
                demo_result = await session.call_tool(
                    "dwsim_standard_cooler_demo",
                    {"file_path": r"C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz"}
                )
                demo_content = demo_result.content[0].text
                demo_data = json.loads(demo_content)

                if demo_data.get("success"):
                    report = demo_data["data"].get("markdown_report", "")
                    raw_runs = demo_data["data"]["raw_tool_result"]["data"]["runs"]
                    if "19.327076238414588" in report and len(raw_runs) == 3:
                        print("   [PASS] Standard cooler demo report returned backend values")
                    else:
                        print("   [FAIL] Standard cooler demo report missing expected values")
                        return False
                else:
                    print(f"   [FAIL] Standard cooler demo failed: {demo_data.get('errors')}")
                    return False

                # Test dwsim_validate_flowsheet_spec
                print("\n10. Testing dwsim_validate_flowsheet_spec...")
                spec = sample_flowsheet_spec()
                validate_result = await session.call_tool(
                    "dwsim_validate_flowsheet_spec",
                    {"spec": spec}
                )
                validate_content = validate_result.content[0].text
                validate_data = json.loads(validate_content)

                if validate_data.get("success"):
                    print("   [PASS] FlowsheetSpec validated")
                else:
                    print(f"   [FAIL] Spec validation failed: {validate_data.get('errors')}")
                    return False

                # Test dwsim_create_flowsheet_from_spec
                print("\n11. Testing dwsim_create_flowsheet_from_spec...")
                create_result = await session.call_tool(
                    "dwsim_create_flowsheet_from_spec",
                    {
                        "spec": spec,
                        "output_path": r"generated\mcp_propane_cooler_demo.dwxmz"
                    }
                )
                create_content = create_result.content[0].text
                create_data = json.loads(create_content)

                if not create_data.get("success"):
                    print(f"   [FAIL] Flowsheet creation failed: {create_data.get('errors')}")
                    return False

                case_file = create_data["data"]["case_file"]
                outlet_temp = create_data["data"]["streams"]["OUTLET"]["temperature_K"]
                cooler_duty = create_data["data"]["units"]["COOLER"]["duty_W"]

                if not os.path.exists(case_file) or os.path.getsize(case_file) == 0:
                    print(f"   [FAIL] Created case file missing or empty: {case_file}")
                    return False

                if abs(outlet_temp - 300.0) > 0.5:
                    print(f"   [FAIL] OUTLET temperature expected 300 K, got {outlet_temp}")
                    return False

                if cooler_duty is None:
                    print("   [FAIL] COOLER duty missing from created flowsheet")
                    return False

                print(f"   [PASS] Created flowsheet: {case_file}")
                print(f"   [PASS] OUTLET.temperature_K = {outlet_temp}")
                print(f"   [PASS] COOLER.duty_W = {cooler_duty}")

                # Test mixer + conversion reactor support through MCP
                print("\n12. Testing ConversionReactor flowsheet creation...")
                reactor_spec = sample_conversion_reactor_spec()
                reactor_result = await session.call_tool(
                    "dwsim_create_flowsheet_from_spec",
                    {
                        "spec": reactor_spec,
                        "output_path": r"generated\mcp_h2_co2_conversion_reactor_demo.dwxmz"
                    }
                )
                reactor_content = reactor_result.content[0].text
                reactor_data = json.loads(reactor_content)

                if not reactor_data.get("success"):
                    print(f"   [FAIL] Reactor flowsheet creation failed: {reactor_data.get('errors')}")
                    return False

                reactor_case_file = reactor_data["data"]["case_file"]
                vapor = reactor_data["data"]["streams"]["OUTLET_VAPOR"]
                vapor_comp = vapor.get("composition_mole_frac", {})
                methanol = vapor_comp.get("Methanol", 0.0)
                water = vapor_comp.get("Water", 0.0)

                if not os.path.exists(reactor_case_file) or os.path.getsize(reactor_case_file) == 0:
                    print(f"   [FAIL] Reactor case file missing or empty: {reactor_case_file}")
                    return False

                if methanol <= 0.001 or water <= 0.001:
                    print(f"   [FAIL] Reactor products missing from OUTLET_VAPOR: {vapor_comp}")
                    return False

                print(f"   [PASS] Created reactor flowsheet: {reactor_case_file}")
                print(f"   [PASS] OUTLET_VAPOR Methanol = {methanol}")
                print(f"   [PASS] OUTLET_VAPOR Water = {water}")
                
                print("\n" + "=" * 60)
                print("[PASS] All tests passed!")
                print("=" * 60)
                return True
                
    except Exception as e:
        print(f"\n[FAIL] Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        return False


async def check_server_running(base_url: str = "http://127.0.0.1:8765/mcp"):
    """Check if the server is running."""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(base_url, timeout=2.0)
            return True
    except Exception:
        return False


async def main():
    """Main test runner."""
    base_url = "http://127.0.0.1:8765/mcp"
    
    print("DWSIM MCP HTTP Endpoint Test")
    print("=" * 60)
    
    # Check if server is running
    print(f"\nChecking if server is running at {base_url}...")
    if not await check_server_running(base_url):
        print("\n[FAIL] Server is not running!")
        print("\nPlease start the server first:")
        print("  .venv\\Scripts\\python.exe dwsim_mcp_http_server.py")
        sys.exit(1)
    
    print("[PASS] Server is running")
    
    # Run tests
    success = await test_mcp_endpoint(base_url)
    
    if success:
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

# Made with Bob
