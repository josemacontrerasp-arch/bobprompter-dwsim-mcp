"""
DWSIM Bridge - Python wrapper for DWSIM automation.

This module provides a clean Python API for DWSIM flowsheet operations,
built on the proven automation path from Phase 1.

Key principles preserved from Phase 1:
- Use load("netfx") not load("coreclr")
- Use reflection helpers for .NET object access
- Use GUI-style calculation (RequestCalculation) not CalculateFlowsheet3
- Return JSON-safe outputs
"""

import os
import sys
import json
import time
import pythoncom
from typing import Optional, Dict, Any, List

from pythonnet import load
load("netfx")

import clr

# Default paths - can be overridden
DEFAULT_DWSIM_DIR = r"C:\Users\Josem\AppData\Local\DWSIM"
DEFAULT_SIM_FILE = r"C:\Users\Josem\OneDrive\Documentos\cooler_test.dwxmz"


# ============================================================================
# Reflection Helpers (from Phase 1 proven code)
# ============================================================================

def _invoke(obj, method_name, args=None):
    """Call a .NET method using reflection."""
    if args is None:
        args = []
    
    last_error = None
    for m in obj.GetType().GetMethods():
        if m.Name != method_name:
            continue
        
        params = m.GetParameters()
        if len(params) != len(args):
            continue
        
        try:
            return m.Invoke(obj, args)
        except Exception as e:
            last_error = e
    
    raise RuntimeError(
        f"Could not invoke {method_name} on {obj.GetType().FullName}. Last error: {last_error}"
    )


def _get_member(obj, name):
    """Get a .NET property or field by name."""
    t = obj.GetType()
    
    prop = t.GetProperty(name)
    if prop is not None:
        return prop.GetValue(obj, None)
    
    field = t.GetField(name)
    if field is not None:
        return field.GetValue(obj)
    
    raise RuntimeError(f"Could not find {name} on {t.FullName}")


def _set_member(obj, name, value):
    """Set a .NET property or field by name."""
    t = obj.GetType()
    
    prop = t.GetProperty(name)
    if prop is not None:
        prop.SetValue(obj, value, None)
        return
    
    field = t.GetField(name)
    if field is not None:
        field.SetValue(obj, value)
        return
    
    raise RuntimeError(f"Could not set {name} on {t.FullName}")


def _safe_float(value):
    """Convert value to float safely, handling None and arrays."""
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        try:
            return float(value[0])
        except Exception:
            return str(value)


# ============================================================================
# DWSIMBridge Class
# ============================================================================

class DWSIMBridge:
    """
    Main bridge class for DWSIM automation.
    Wraps the proven Phase 1 automation path.
    """
    
    def __init__(self, dwsim_dir: str = DEFAULT_DWSIM_DIR):
        """Initialize DWSIM bridge."""
        self.dwsim_dir = dwsim_dir
        self.automation = None
        self.flowsheet = None
        self._initialized = False
        self.original_cwd = os.getcwd()
        self.current_file_path = None
        self.last_solve_method = None
        self.parameter_changes = []
        
    def initialize(self) -> Dict[str, Any]:
        """Initialize DWSIM environment and load DLLs."""
        if self._initialized:
            return {
                "success": True,
                "data": {"message": "Already initialized"},
                "warnings": [],
                "errors": []
            }
        
        try:
            pythoncom.CoInitialize()
            
            sys.path.append(self.dwsim_dir)
            os.environ["PATH"] = self.dwsim_dir + os.pathsep + os.environ["PATH"]
            
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(self.dwsim_dir)
            
            os.chdir(self.dwsim_dir)
            
            dlls = [
                "CapeOpen.dll",
                "DWSIM.Automation.dll",
                "DWSIM.Interfaces.dll",
                "DWSIM.GlobalSettings.dll",
                "DWSIM.SharedClasses.dll",
                "DWSIM.Thermodynamics.dll",
                "DWSIM.Thermodynamics.ThermoC.dll",
                "DWSIM.UnitOperations.dll",
                "DWSIM.Inspector.dll",
                "System.Buffers.dll",
            ]
            
            loaded = []
            missing = []
            
            for dll in dlls:
                path = os.path.join(self.dwsim_dir, dll)
                if os.path.exists(path):
                    clr.AddReference(path)
                    loaded.append(dll)
                else:
                    missing.append(dll)
            
            from DWSIM.Automation import Automation2
            from DWSIM.UnitOperations.UnitOperations import Cooler
            
            self.automation = Automation2()
            self.Cooler = Cooler  # Store for CalcMode enum
            
            self._initialized = True
            
            return {
                "success": True,
                "data": {
                    "message": "DWSIM initialized successfully",
                    "loaded_dlls": loaded,
                    "dll_count": len(loaded)
                },
                "warnings": [f"Missing DLL: {dll}" for dll in missing] if missing else [],
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Failed to initialize DWSIM: {str(e)}"]
            }
    
    def load_flowsheet(self, file_path: str = DEFAULT_SIM_FILE) -> Dict[str, Any]:
        """Load a DWSIM flowsheet file."""
        if not self._initialized:
            init_result = self.initialize()
            if not init_result["success"]:
                return init_result
        
        try:
            if not os.path.exists(file_path):
                return {
                    "success": False,
                    "data": {},
                    "warnings": [],
                    "errors": [f"File not found: {file_path}"]
                }
            
            self.flowsheet = self.automation.LoadFlowsheet(file_path)
            
            # Track loaded file and reset state
            self.current_file_path = file_path
            self.parameter_changes = []
            self.last_solve_method = None
            
            return {
                "success": True,
                "data": {
                    "message": "Flowsheet loaded successfully",
                    "file_path": file_path
                },
                "warnings": [],
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Failed to load flowsheet: {str(e)}"]
            }
    
    def list_objects(self) -> Dict[str, Any]:
        """List all objects in the current flowsheet."""
        if not self.flowsheet:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": ["No flowsheet loaded"]
            }
        
        try:
            known_names = ["FEED", "COOLER", "OUTLET", "QCOOLER"]
            objects = {}
            
            for name in known_names:
                try:
                    obj = self.flowsheet.GetObject(name)
                    objects[name] = obj.GetType().FullName
                except Exception:
                    pass
            
            return {
                "success": True,
                "data": {"objects": objects},
                "warnings": [],
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [str(e)]
            }
    
    def _read_stream(self, stream):
        """Read stream properties using Phase 1 proven method."""
        overall = _invoke(stream, "GetPhase", ["Overall"])
        props = _get_member(overall, "Properties")
        
        data = {}
        for key, names in {
            "temperature_K": ["temperature", "Temperature"],
            "pressure_Pa": ["pressure", "Pressure"],
            "massflow_kg_s": ["massflow", "massFlow", "MassFlow"],
            "molarflow_mol_s": ["molarflow", "molarFlow", "MolarFlow"],
        }.items():
            value = None
            for name in names:
                try:
                    value = _get_member(props, name)
                    break
                except Exception:
                    pass
            data[key] = _safe_float(value)
        
        return data
    
    def _set_stream_temperature(self, stream, temperature_K):
        """Set stream temperature using Phase 1 proven method."""
        overall = _invoke(stream, "GetPhase", ["Overall"])
        props = _get_member(overall, "Properties")
        _set_member(props, "temperature", float(temperature_K))
    
    def _set_stream_pressure(self, stream, pressure_Pa):
        """Set stream pressure using Phase 1 proven method."""
        overall = _invoke(stream, "GetPhase", ["Overall"])
        props = _get_member(overall, "Properties")
        _set_member(props, "pressure", float(pressure_Pa))
    
    def _set_stream_massflow(self, stream, massflow_kg_s):
        """Set stream mass flow using Phase 1 proven method."""
        overall = _invoke(stream, "GetPhase", ["Overall"])
        props = _get_member(overall, "Properties")
        _set_member(props, "massflow", float(massflow_kg_s))
    
    def set_param(self, unit_name: str, param: str, value: float) -> Dict[str, Any]:
        """Set a parameter on a unit operation or stream.
        
        Supported parameters:
        - temperature_K: Stream temperature in Kelvin
        - pressure_Pa: Stream pressure in Pascal
        - massflow_kg_s: Stream mass flow in kg/s
        - outlet_temperature_K: Cooler outlet temperature in Kelvin
        """
        if not self.flowsheet:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": ["No flowsheet loaded"]
            }
        
        try:
            obj = self.flowsheet.GetObject(unit_name)
            warnings = []
            
            if param == "temperature_K":
                self._set_stream_temperature(obj, value)
            elif param == "pressure_Pa":
                self._set_stream_pressure(obj, value)
            elif param == "massflow_kg_s":
                self._set_stream_massflow(obj, value)
            elif param == "outlet_temperature_K":
                _set_member(obj, "OutletTemperature", float(value))
                # Also set CalcMode as in Phase 1 proven code
                try:
                    _set_member(obj, "CalcMode", self.Cooler.CalculationMode.OutletTemperature)
                except Exception as e:
                    warnings.append(f"Could not set CalcMode: {str(e)}")
            else:
                return {
                    "success": False,
                    "data": {},
                    "warnings": [],
                    "errors": [f"Unsupported parameter: {param}. Supported: temperature_K, pressure_Pa, massflow_kg_s, outlet_temperature_K"]
                }
            
            # Track parameter change
            self.parameter_changes.append({
                "unit": unit_name,
                "param": param,
                "value": float(value)
            })
            
            return {
                "success": True,
                "data": {
                    "unit": unit_name,
                    "param": param,
                    "value": float(value)
                },
                "warnings": warnings,
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Failed to set {unit_name}.{param}: {str(e)}"]
            }
    
    def run_simulation(self) -> Dict[str, Any]:
        """Run flowsheet calculation using proven GUI-style method from Phase 1."""
        if not self.flowsheet:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": ["No flowsheet loaded"]
            }
        
        try:
            # Mark objects as dirty (Phase 1 proven step)
            for obj_name in ["FEED", "COOLER", "OUTLET"]:
                try:
                    obj = self.flowsheet.GetObject(obj_name)
                    for method_name in ["SetDirtyStatus", "SetAsDirty"]:
                        try:
                            _invoke(obj, method_name, [True])
                            break
                        except Exception:
                            pass
                except Exception:
                    pass
            
            # Try direct cooler calculation (Phase 1 proven step)
            cooler = None
            try:
                cooler = self.flowsheet.GetObject("COOLER")
                _invoke(cooler, "Calculate", [None])
            except Exception:
                pass
            
            # Use GUI-style calculation - try methods in Phase 1 proven order
            solve_error = None
            method_used = None
            
            for args in [[cooler, True], [None, True], [None, False]]:
                try:
                    _invoke(self.flowsheet, "RequestCalculation", args)
                    time.sleep(2)
                    method_used = f"flowsheet.RequestCalculation{tuple(args)}"
                    solve_error = None
                    break
                except Exception as e:
                    solve_error = str(e)
            
            if solve_error:
                return {
                    "success": False,
                    "data": {},
                    "warnings": [],
                    "errors": [f"All RequestCalculation methods failed: {solve_error}"]
                }
            
            # Track solve method used
            self.last_solve_method = method_used
            
            return {
                "success": True,
                "data": {
                    "message": "Simulation completed",
                    "method": method_used
                },
                "warnings": [],
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Simulation failed: {str(e)}"]
            }
    
    def get_stream_results(self, stream_name: str) -> Dict[str, Any]:
        """Get results from a material stream."""
        if not self.flowsheet:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": ["No flowsheet loaded"]
            }
        
        try:
            stream = self.flowsheet.GetObject(stream_name)
            stream_data = self._read_stream(stream)
            
            return {
                "success": True,
                "data": {
                    "stream": stream_name,
                    "properties": stream_data
                },
                "warnings": [],
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {"stream": stream_name},
                "warnings": [],
                "errors": [str(e)]
            }
    
    def get_unit_duty(self, unit_name: str) -> Dict[str, Any]:
        """Get duty from a unit operation or energy stream."""
        if not self.flowsheet:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": ["No flowsheet loaded"]
            }
        
        try:
            obj = self.flowsheet.GetObject(unit_name)
            obj_type = obj.GetType().FullName
            
            duty = None
            
            if "EnergyStream" in obj_type:
                try:
                    duty = _safe_float(_get_member(obj, "EnergyFlow"))
                except Exception:
                    try:
                        duty = _safe_float(_get_member(obj, "Energy"))
                    except Exception:
                        pass
            else:
                try:
                    duty = _safe_float(_get_member(obj, "DeltaQ"))
                except Exception:
                    try:
                        duty = _safe_float(_get_member(obj, "HeatLoad"))
                    except Exception:
                        pass
            
            warnings = []
            if duty is None:
                warnings.append("Duty not available for this unit")
            
            return {
                "success": True,
                "data": {
                    "unit": unit_name,
                    "type": obj_type,
                    "duty_W": duty
                },
                "warnings": warnings,
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {"unit": unit_name},
                "warnings": [],
                "errors": [str(e)]
            }
    
    def export_results_json(self, output_path: str) -> Dict[str, Any]:
        """Export current results to reporter-ready JSON file."""
        if not self.flowsheet:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": ["No flowsheet loaded"]
            }
        
        try:
            from datetime import datetime
            
            # Get objects list
            objects_result = self.list_objects()
            objects = objects_result.get("data", {}).get("objects", {}) if objects_result["success"] else {}
            
            # Get stream results
            streams = {}
            for stream_name in ["FEED", "OUTLET"]:
                stream_result = self.get_stream_results(stream_name)
                if stream_result["success"]:
                    streams[stream_name] = stream_result["data"]["properties"]
            
            # Get unit duties
            units = {}
            for unit_name in ["COOLER", "QCOOLER"]:
                duty_result = self.get_unit_duty(unit_name)
                if duty_result["success"]:
                    units[unit_name] = duty_result["data"]
            
            # Build reporter-ready structure with tracked metadata
            results = {
                "metadata": {
                    "case_file": self.current_file_path,
                    "generated_at": datetime.utcnow().isoformat() + "Z",
                    "solve_method": self.last_solve_method or "Unknown",
                    "parameter_changes": self.parameter_changes
                },
                "objects": objects,
                "streams": streams,
                "units": units,
                "warnings": [],
                "errors": []
            }
            
            # Resolve output path relative to original cwd, not DWSIM dir
            if not os.path.isabs(output_path):
                output_path = os.path.join(self.original_cwd, output_path)
            
            with open(output_path, "w") as f:
                json.dump(results, f, indent=2)
            
            return {
                "success": True,
                "data": {
                    "message": f"Results exported to {output_path}",
                    "file_path": output_path
                },
                "warnings": [],
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Export failed: {str(e)}"]
            }
    
    def run_param_sweep(
        self,
        unit_name: str,
        param: str,
        values: List[float],
        result_streams: Optional[List[str]] = None,
        result_units: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Run a parameter sweep for optimization studies.
        
        Args:
            unit_name: Name of unit or stream to vary
            param: Parameter to sweep
            values: List of values to test
            result_streams: Streams to read results from (default: ["FEED", "OUTLET"])
            result_units: Units to read duties from (default: ["COOLER", "QCOOLER"])
        
        Returns:
            Standardized response with sweep results
        """
        if not self.flowsheet:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": ["No flowsheet loaded"]
            }
        
        if result_streams is None:
            result_streams = ["FEED", "OUTLET"]
        if result_units is None:
            result_units = ["COOLER", "QCOOLER"]
        
        try:
            runs = []
            global_warnings = []
            global_errors = []
            
            for idx, value in enumerate(values):
                case_warnings = []
                case_errors = []
                
                # Set parameter
                set_result = self.set_param(unit_name, param, value)
                if not set_result["success"]:
                    case_errors.extend(set_result.get("errors", []))
                    # Add failed case to results
                    runs.append({
                        "case": idx,
                        "set_param": {
                            "unit_name": unit_name,
                            "param": param,
                            "value": float(value)
                        },
                        "success": False,
                        "streams": {},
                        "units": {},
                        "errors": case_errors,
                        "warnings": case_warnings
                    })
                    continue
                
                # Run simulation
                sim_result = self.run_simulation()
                if not sim_result["success"]:
                    case_errors.extend(sim_result.get("errors", []))
                    # Add failed case to results
                    runs.append({
                        "case": idx,
                        "set_param": {
                            "unit_name": unit_name,
                            "param": param,
                            "value": float(value)
                        },
                        "success": False,
                        "streams": {},
                        "units": {},
                        "errors": case_errors,
                        "warnings": case_warnings
                    })
                    continue
                
                # Collect results - structured per case
                case_streams = {}
                case_units = {}
                
                # Read stream results
                for stream_name in result_streams:
                    stream_result = self.get_stream_results(stream_name)
                    if stream_result["success"]:
                        case_streams[stream_name] = stream_result["data"]["properties"]
                    else:
                        case_warnings.append(f"Could not read stream {stream_name}")
                
                # Read unit duties
                for unit_name_result in result_units:
                    duty_result = self.get_unit_duty(unit_name_result)
                    if duty_result["success"]:
                        # Extract just the duty_W for cleaner output
                        case_units[unit_name_result] = {
                            "duty_W": duty_result["data"].get("duty_W")
                        }
                    else:
                        case_warnings.append(f"Could not read unit {unit_name_result}")
                
                # Build reporter-friendly case structure
                runs.append({
                    "case": idx,
                    "set_param": {
                        "unit_name": unit_name,
                        "param": param,
                        "value": float(value)
                    },
                    "success": True,
                    "streams": case_streams,
                    "units": case_units,
                    "errors": case_errors,
                    "warnings": case_warnings
                })
            
            if not runs:
                return {
                    "success": False,
                    "data": {},
                    "warnings": global_warnings,
                    "errors": global_errors + ["No successful runs completed"]
                }
            
            # Count successful cases
            successful_cases = sum(1 for run in runs if run["success"])
            
            # If all cases failed, return failure
            if successful_cases == 0:
                return {
                    "success": False,
                    "data": {
                        "sweep_param": {"unit": unit_name, "param": param},
                        "total_cases": len(values),
                        "successful_cases": 0,
                        "runs": runs
                    },
                    "warnings": global_warnings,
                    "errors": global_errors + ["Parameter sweep completed with zero successful cases"]
                }
            
            return {
                "success": True,
                "data": {
                    "sweep_param": {"unit": unit_name, "param": param},
                    "total_cases": len(values),
                    "successful_cases": successful_cases,
                    "runs": runs
                },
                "warnings": global_warnings,
                "errors": global_errors
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Parameter sweep failed: {str(e)}"]
            }

    def run_standard_cooler_demo(self, file_path: str = DEFAULT_SIM_FILE) -> Dict[str, Any]:
        """Run the fixed cooler demo and return a ready-to-display report."""
        warnings = []

        init_result = self.initialize()
        warnings.extend(init_result.get("warnings", []))
        if not init_result["success"]:
            return init_result

        load_result = self.load_flowsheet(file_path)
        warnings.extend(load_result.get("warnings", []))
        if not load_result["success"]:
            return load_result

        sweep_result = self.run_param_sweep(
            unit_name="COOLER",
            param="outlet_temperature_K",
            values=[290, 300, 310],
            result_streams=["OUTLET"],
            result_units=["COOLER"],
        )
        warnings.extend(sweep_result.get("warnings", []))
        if not sweep_result["success"]:
            return {
                "success": False,
                "data": {
                    "case_file": file_path,
                    "raw_tool_result": sweep_result,
                },
                "warnings": warnings,
                "errors": sweep_result.get("errors", []),
            }

        runs = sweep_result["data"]["runs"]
        lines = [
            "# DWSIM Cooler Demo",
            "",
            f"Case file: `{file_path}`",
            "",
            "| Case | Setpoint K | OUTLET Temperature K | COOLER Duty W |",
            "|---:|---:|---:|---:|",
        ]

        for run in runs:
            case = run["case"]
            setpoint = run["set_param"]["value"]
            outlet_temp = run["streams"].get("OUTLET", {}).get("temperature_K")
            duty = run["units"].get("COOLER", {}).get("duty_W")
            lines.append(f"| {case} | {setpoint} | {outlet_temp} | {duty} |")

        lines.extend([
            "",
            "This is a screening sweep. No optimum is proven unless an objective is supplied.",
        ])

        return {
            "success": True,
            "data": {
                "case_file": file_path,
                "raw_tool_result": sweep_result,
                "markdown_report": "\n".join(lines),
            },
            "warnings": warnings,
            "errors": [],
        }

# Made with Bob
