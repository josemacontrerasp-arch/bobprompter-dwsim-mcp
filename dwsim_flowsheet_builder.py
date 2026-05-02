"""
DWSIM Flowsheet Builder - Create DWSIM flowsheets from FlowsheetSpec JSON.

This module creates brand new DWSIM flowsheets from scratch using the proven
Phase 1 automation patterns. It does NOT modify dwsim_bridge.py.

Key principles preserved from Phase 1:
- Use load("netfx") not load("coreclr")
- Load DWSIM DLLs from C:\\Users\\Josem\\AppData\\Local\\DWSIM
- Use reflection helpers for .NET object access
- Use GUI-style calculation (RequestCalculation)
- Return standardized {success, data, warnings, errors} responses
"""

import os
import sys
import json
import time
import copy
import pythoncom
from typing import Dict, Any, List, Optional

from pythonnet import load
load("netfx")

import clr

# Default paths
DEFAULT_DWSIM_DIR = r"C:\Users\Josem\AppData\Local\DWSIM"

# Connector port mapping - logical port names to DWSIM connector indices.
# These values match what produced a working propane_cooler_demo.dwxmz on
# this machine. Energy connectors from unit operations use index -1 in
# DWSIM.Automation Flowsheet2.ConnectObjects; material connectors use 0
# for the canonical single in/out port. If you add new unit types, prove
# the indices by inspecting the saved flowsheet, not by guessing.
PORT_MAP = {
    "MaterialStream": {"in": 0, "out": 0},
    "EnergyStream":   {"in": 0, "out": 0, "energy": 0},
    "Cooler":         {"in": 0, "out": 0, "energy": -1, "energy_out": -1},
    "Mixer":          {"in": 0, "in1": 0, "in2": 1, "in3": 2, "in4": 3, "in5": 4, "in6": 5, "out": 0},
    "ConversionReactor": {
        "in": 0,
        "energy_in": 1,
        "out": 0,
        "vapor_out": 0,
        "out_vapor": 0,
        "liquid_out": 1,
        "out_liquid": 1,
        "energy_out": 2,
    },
    "ShortcutColumn": {
        "in": 0,
        "feed": 0,
        "reboiler_energy": 1,
        "reboiler_duty": 1,
        "distillate": 0,
        "top": 0,
        "bottoms": 1,
        "bottom": 1,
    },
}


COMPOUND_ALIASES = {
    "carbon dioxide": "Carbon dioxide",
    "co2": "Carbon dioxide",
    "hydrogen": "Hydrogen",
    "h2": "Hydrogen",
    "methanol": "Methanol",
    "water": "Water",
    "h2o": "Water",
    "benzene": "Benzene",
    "toluene": "Toluene",
}


def _canonical_compound_name(name: str) -> str:
    """Map common agent/user spelling variants to DWSIM compound names."""
    if not isinstance(name, str):
        return name
    return COMPOUND_ALIASES.get(name.strip().lower(), name)


def _resolve_port_index(obj_type: str, port: str) -> int:
    """Look up a DWSIM connector index from a logical port name."""
    type_map = PORT_MAP.get(obj_type)
    if type_map is None:
        raise KeyError(f"PORT_MAP has no entry for object type '{obj_type}'")
    if port not in type_map:
        raise KeyError(f"PORT_MAP['{obj_type}'] has no entry for port '{port}'")
    return type_map[port]


# ============================================================================
# Reflection Helpers (from dwsim_bridge.py proven code)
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
# FlowsheetBuilder Class
# ============================================================================

class FlowsheetBuilder:
    """
    Build DWSIM flowsheets from FlowsheetSpec JSON.
    Uses proven Phase 1 patterns without modifying dwsim_bridge.py.
    """
    
    def __init__(self, dwsim_dir: str = DEFAULT_DWSIM_DIR):
        """Initialize the builder."""
        self.dwsim_dir = dwsim_dir
        self.automation = None
        self.flowsheet = None
        self.Cooler = None
        self._initialized = False
        self.original_cwd = os.getcwd()
        self.created_objects = {}
        self.object_types: Dict[str, str] = {}  # obj_id -> spec type, used for PORT_MAP lookup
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
                "DWSIM.FlowsheetBase.dll",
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
            self.Cooler = Cooler
            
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
    
    def _split_endpoint(self, endpoint: str):
        """Split compact endpoint syntax like STREAM.out into id/port."""
        if not isinstance(endpoint, str) or "." not in endpoint:
            return endpoint, None
        return endpoint.rsplit(".", 1)

    def _normalize_spec(self, spec: Dict[str, Any]):
        """Accept strict FlowsheetSpec plus common agent compact variants."""
        normalized = copy.deepcopy(spec)
        warnings = []

        top_level_params = normalized.get("params", {})

        if isinstance(normalized.get("compounds"), list):
            canonical_compounds = []
            for compound in normalized["compounds"]:
                canonical = _canonical_compound_name(compound)
                if canonical not in canonical_compounds:
                    canonical_compounds.append(canonical)
            if canonical_compounds != normalized["compounds"]:
                normalized["compounds"] = canonical_compounds
                warnings.append("Normalized compound aliases to DWSIM compound names")

        if isinstance(normalized.get("objects"), dict):
            objects = []
            for obj_id, obj_type in normalized["objects"].items():
                objects.append({
                    "id": obj_id,
                    "type": obj_type,
                    "params": copy.deepcopy(top_level_params.get(obj_id, {})),
                })
            normalized["objects"] = objects
            warnings.append("Normalized compact object map to strict FlowsheetSpec objects array")
        elif isinstance(normalized.get("objects"), list):
            for obj in normalized["objects"]:
                if "params" not in obj:
                    obj["params"] = copy.deepcopy(top_level_params.get(obj.get("id"), {}))

        if "params" in normalized:
            normalized.pop("params", None)

        object_types = {
            obj.get("id"): obj.get("type")
            for obj in normalized.get("objects", [])
            if isinstance(obj, dict)
        }

        connections = []
        normalized_dotted_connections = False
        normalized_energy_connections = False
        for conn in normalized.get("connections", []):
            new_conn = copy.deepcopy(conn)
            if "from_port" not in new_conn or "to_port" not in new_conn:
                from_id, from_port = self._split_endpoint(new_conn.get("from"))
                to_id, to_port = self._split_endpoint(new_conn.get("to"))
                if from_port and to_port:
                    new_conn = {
                        "from": from_id,
                        "from_port": from_port,
                        "to": to_id,
                        "to_port": to_port,
                    }
                    normalized_dotted_connections = True

            from_type = object_types.get(new_conn.get("from"))
            to_type = object_types.get(new_conn.get("to"))
            from_port = new_conn.get("from_port")
            to_port = new_conn.get("to_port")

            if (
                from_type == "ShortcutColumn"
                and to_type == "EnergyStream"
                and from_port in {"reboiler_energy", "reboiler_duty"}
            ):
                new_conn = {
                    "from": new_conn["to"],
                    "from_port": "out",
                    "to": new_conn["from"],
                    "to_port": "reboiler_energy",
                }
                normalized_energy_connections = True
            elif (
                from_type == "EnergyStream"
                and to_type == "ShortcutColumn"
                and to_port in {"reboiler_energy", "reboiler_duty"}
                and from_port in {"in", "energy"}
            ):
                new_conn["from_port"] = "out"
                normalized_energy_connections = True

            connections.append(new_conn)
        normalized["connections"] = connections

        if normalized_dotted_connections:
            warnings.append("Normalized compact dotted connections to strict connection objects")
        if normalized_energy_connections:
            warnings.append("Normalized ShortcutColumn reboiler energy stream connection direction")

        for obj in normalized.get("objects", []):
            params = obj.setdefault("params", {})

            composition = params.get("composition_mole_frac")
            if isinstance(composition, dict):
                canonical_composition = {}
                for compound, fraction in composition.items():
                    canonical_composition[_canonical_compound_name(compound)] = fraction
                if canonical_composition != composition:
                    params["composition_mole_frac"] = canonical_composition
                    warnings.append(f"Normalized composition compound aliases for {obj.get('id')}")

            if obj.get("type") != "ConversionReactor":
                continue

            reaction_set = params.get("reaction_set")
            if isinstance(reaction_set, dict):
                params["reaction_set"] = reaction_set.get("name", "MainReactionSet")
                if "reactions" in reaction_set and "reactions" not in params:
                    params["reactions"] = reaction_set["reactions"]
                warnings.append("Normalized compact ConversionReactor reaction_set object")

            for idx, reaction in enumerate(params.get("reactions", [])):
                if "base_compound" not in reaction and "conversion_basis_compound" in reaction:
                    reaction["base_compound"] = reaction["conversion_basis_compound"]
                    warnings.append("Normalized ConversionReactor conversion_basis_compound alias")

                if "conversion" not in reaction and "conversion_percent" in reaction:
                    reaction["conversion"] = reaction["conversion_percent"]
                    warnings.append("Normalized ConversionReactor conversion_percent alias")

                if "base_compound" in reaction:
                    canonical_base = _canonical_compound_name(reaction["base_compound"])
                    if canonical_base != reaction["base_compound"]:
                        reaction["base_compound"] = canonical_base
                        warnings.append("Normalized ConversionReactor base compound alias")

                stoichiometry = reaction.get("stoichiometry")
                if isinstance(stoichiometry, dict):
                    canonical_stoichiometry = {}
                    for compound, coefficient in stoichiometry.items():
                        canonical_stoichiometry[_canonical_compound_name(compound)] = coefficient
                    if canonical_stoichiometry != stoichiometry:
                        reaction["stoichiometry"] = canonical_stoichiometry
                        warnings.append("Normalized ConversionReactor stoichiometry compound aliases")

                if "name" not in reaction:
                    reaction["name"] = f"conversion_reaction_{idx + 1}"
                    warnings.append("Added default name to unnamed ConversionReactor reaction")

        return normalized, warnings

    def validate_spec(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        """Validate FlowsheetSpec before building."""
        spec, warnings = self._normalize_spec(spec)
        errors = []
        
        # Check required fields
        required = ["name", "compounds", "thermo_package", "objects", "connections", "solve", "outputs"]
        for field in required:
            if field not in spec:
                errors.append(f"Missing required field: {field}")
        
        if errors:
            return {"success": False, "data": {}, "warnings": warnings, "errors": errors}
        
        if not isinstance(spec["objects"], list):
            errors.append("objects must be an array of {id, type, params} objects")
            return {"success": False, "data": {}, "warnings": warnings, "errors": errors}

        # Check object IDs are unique
        object_ids = []
        for obj in spec["objects"]:
            if "id" not in obj or "type" not in obj:
                errors.append("Each object must include id and type")
                continue
            object_ids.append(obj["id"])

        if errors:
            return {"success": False, "data": {}, "warnings": warnings, "errors": errors}

        if len(object_ids) != len(set(object_ids)):
            errors.append("Object IDs must be unique")
        
        # Check supported types
        supported_types = ["MaterialStream", "EnergyStream", "Cooler", "Mixer", "ConversionReactor", "ShortcutColumn"]
        for obj in spec["objects"]:
            if obj["type"] not in supported_types:
                errors.append(f"Unsupported object type: {obj['type']}. Supported types: {supported_types}")
        
        # Check connections reference existing objects
        for conn in spec["connections"]:
            missing_connection_fields = []
            for field in ["from", "from_port", "to", "to_port"]:
                if field not in conn:
                    missing_connection_fields.append(field)
            if missing_connection_fields:
                errors.append(
                    f"Connection is missing required fields: {', '.join(missing_connection_fields)}"
                )
                continue
            if conn["from"] not in object_ids:
                errors.append(f"Connection references unknown object: {conn['from']}")
            if conn["to"] not in object_ids:
                errors.append(f"Connection references unknown object: {conn['to']}")
        
        # Check solve method
        if not isinstance(spec["solve"], dict) or spec["solve"].get("method") != "gui_style_request_calculation":
            errors.append(f"Unsupported solve method: {spec.get('solve')}")
        
        if errors:
            return {"success": False, "data": {}, "warnings": warnings, "errors": errors}
        
        return {"success": True, "data": {"message": "Spec validated", "normalized_spec": spec}, "warnings": warnings, "errors": []}
    
    def create_flowsheet_from_spec(self, spec: Dict[str, Any], output_path: str) -> Dict[str, Any]:
        """
        Create a new DWSIM flowsheet from a FlowsheetSpec.
        
        Args:
            spec: FlowsheetSpec dictionary
            output_path: Path to save the .dwxmz file
        
        Returns:
            Standardized response with flowsheet results
        """
        spec, normalization_warnings = self._normalize_spec(spec)

        # Initialize if needed
        if not self._initialized:
            init_result = self.initialize()
            if not init_result["success"]:
                return init_result
        
        # Validate spec
        validation = self.validate_spec(spec)
        if not validation["success"]:
            return validation
        
        warnings = normalization_warnings + validation.get("warnings", [])
        errors = []
        
        try:
            # Reset per-build state so the same builder instance can safely
            # create more than one flowsheet in a single Python process.
            self.created_objects = {}
            self.object_types = {}
            self.parameter_changes = []

            # Create new flowsheet using Automation2.CreateFlowsheet()
            # This returns DWSIM.UI.Desktop.Shared.Flowsheet with AddObject methods
            self.flowsheet = self.automation.CreateFlowsheet()
            
            # Add compounds
            for compound in spec["compounds"]:
                try:
                    self.flowsheet.AddCompound(compound)
                except Exception as e:
                    errors.append(f"Failed to add compound {compound}: {str(e)}")
            
            if errors:
                return {"success": False, "data": {}, "warnings": warnings, "errors": errors}
            
            # Add property package using correct DWSIM key
            try:
                pkg_name = spec["thermo_package"]
                # Map user-friendly names to DWSIM internal keys
                pkg_map = {
                    "Peng-Robinson": "Peng-Robinson (PR)",
                    "PR": "Peng-Robinson (PR)",
                    "SRK": "SRK",
                    "NRTL": "NRTL",
                    "UNIQUAC": "UNIQUAC",
                    "Ideal": "Ideal"
                }
                
                dwsim_pkg_name = pkg_map.get(pkg_name, pkg_name)
                self.flowsheet.CreateAndAddPropertyPackage(dwsim_pkg_name)
                
                if dwsim_pkg_name != pkg_name:
                    warnings.append(f"Property package added as '{dwsim_pkg_name}' (mapped from '{pkg_name}')")
                    
            except Exception as e:
                errors.append(f"Failed to add property package {pkg_name}: {str(e)}")
                return {"success": False, "data": {}, "warnings": warnings, "errors": errors}
            
            # Add objects
            for obj_spec in spec["objects"]:
                result = self._add_object(obj_spec)
                if not result["success"]:
                    errors.extend(result["errors"])
                    return {"success": False, "data": {}, "warnings": warnings, "errors": errors}
                warnings.extend(result.get("warnings", []))
            
            # Connect objects
            for conn in spec["connections"]:
                result = self._connect_objects(conn)
                if not result["success"]:
                    errors.extend(result["errors"])
                    return {"success": False, "data": {}, "warnings": warnings, "errors": errors}
                warnings.extend(result.get("warnings", []))
            
            # Set parameters on objects
            for obj_spec in spec["objects"]:
                if obj_spec["params"]:
                    result = self._set_object_params(obj_spec["id"], obj_spec["type"], obj_spec["params"])
                    if not result["success"]:
                        errors.extend(result["errors"])
                        return {"success": False, "data": {}, "warnings": warnings, "errors": errors}
                    warnings.extend(result.get("warnings", []))
            
            # Solve using proven GUI-style method
            solve_result = self._solve_flowsheet()
            if not solve_result["success"]:
                errors.extend(solve_result["errors"])
                return {"success": False, "data": {}, "warnings": warnings, "errors": errors}
            warnings.extend(solve_result.get("warnings", []))
            
            # Save flowsheet
            save_result = self._save_flowsheet(output_path)
            if not save_result["success"]:
                errors.extend(save_result["errors"])
                return {"success": False, "data": {}, "warnings": warnings, "errors": errors}
            warnings.extend(save_result.get("warnings", []))
            
            # Get the resolved file path from save result
            saved_file_path = save_result["data"]["file_path"]
            
            # Collect results
            results = self._collect_results(spec["outputs"])
            
            return {
                "success": True,
                "data": {
                    "case_file": saved_file_path,
                    "parameter_changes": self.parameter_changes,
                    "streams": results["streams"],
                    "units": results["units"]
                },
                "warnings": warnings,
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": warnings,
                "errors": [f"Flowsheet creation failed: {str(e)}"]
            }
    
    def _add_object(self, obj_spec: Dict[str, Any]) -> Dict[str, Any]:
        """Add an object to the flowsheet."""
        obj_id = obj_spec["id"]
        obj_type = obj_spec["type"]
        
        try:
            # Map spec types to DWSIM display names
            type_map = {
                "MaterialStream": "Material Stream",
                "EnergyStream": "Energy Stream",
                "Cooler": "Cooler",
                "Mixer": "Stream Mixer",
                "ConversionReactor": "Conversion Reactor",
                "ShortcutColumn": "Shortcut Column",
            }
            
            dwsim_type = type_map.get(obj_type)
            if not dwsim_type:
                return {
                    "success": False,
                    "data": {},
                    "warnings": [],
                    "errors": [f"Unsupported object type: {obj_type}"]
                }
            
            # Position objects in a simple layout
            x = len(self.created_objects) * 100
            y = 100
            
            # Use AddObject with explicit .NET boxed types
            # Signature: AddObject(String typename, Int32 x, Int32 y, String tag, String id, Boolean CreateConnected)
            from System import String, Int32, Boolean
            
            obj = _invoke(self.flowsheet, "AddObject", [
                String(dwsim_type),
                Int32(x),
                Int32(y),
                String(obj_id),  # tag
                String(obj_id),  # id
                Boolean(False)   # CreateConnected
            ])
            
            self.created_objects[obj_id] = obj
            self.object_types[obj_id] = obj_type

            warnings = []
            if obj_type == "ShortcutColumn":
                warnings.append(
                    "ShortcutColumn object was created with proven feed/distillate/bottoms ports. "
                    "Light/heavy key and recovery setters are not safely implemented yet, so DWSIM may save the case without a solved separation."
                )

            return {
                "success": True,
                "data": {"object_id": obj_id, "type": obj_type},
                "warnings": warnings,
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Failed to add {obj_type} '{obj_id}': {str(e)}"]
            }
    
    def _connect_objects(self, conn: Dict[str, Any]) -> Dict[str, Any]:
        """Connect two objects using logical port names."""
        from_id = conn["from"]
        to_id = conn["to"]
        from_port = conn["from_port"]
        to_port = conn["to_port"]
        
        try:
            from_obj = self.created_objects[from_id]
            to_obj = self.created_objects[to_id]
            
            # ConnectObjects expects GraphicObject, not the simulation object itself
            from_graphic = _get_member(from_obj, "GraphicObject")
            to_graphic = _get_member(to_obj, "GraphicObject")

            # Resolve logical port names through PORT_MAP. The receiver is
            # always the destination's input port (to_port on to_id).
            from_type = self.object_types[from_id]
            to_type = self.object_types[to_id]
            from_idx_raw = _resolve_port_index(from_type, from_port)
            to_idx_raw = _resolve_port_index(to_type, to_port)

            from System import Int32
            from_idx = Int32(from_idx_raw)
            to_idx = Int32(to_idx_raw)

            # Connect using DWSIM API with GraphicObjects and boxed integers
            _invoke(self.flowsheet, "ConnectObjects", [from_graphic, to_graphic, from_idx, to_idx])
            
            return {
                "success": True,
                "data": {
                    "from": from_id,
                    "to": to_id,
                    "from_port": from_port,
                    "to_port": to_port
                },
                "warnings": [],
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Failed to connect {from_id}.{from_port} -> {to_id}.{to_port}: {str(e)}"]
            }
    
    def _set_object_params(self, obj_id: str, obj_type: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Set parameters on an object."""
        warnings = []
        
        try:
            obj = self.created_objects[obj_id]
            
            if obj_type == "MaterialStream":
                # Set stream properties
                if "temperature_K" in params:
                    self._set_stream_temperature(obj, params["temperature_K"])
                    self.parameter_changes.append({
                        "object": obj_id,
                        "param": "temperature_K",
                        "value": params["temperature_K"]
                    })
                
                if "pressure_Pa" in params:
                    self._set_stream_pressure(obj, params["pressure_Pa"])
                    self.parameter_changes.append({
                        "object": obj_id,
                        "param": "pressure_Pa",
                        "value": params["pressure_Pa"]
                    })
                
                if "massflow_kg_s" in params:
                    self._set_stream_massflow(obj, params["massflow_kg_s"])
                    self.parameter_changes.append({
                        "object": obj_id,
                        "param": "massflow_kg_s",
                        "value": params["massflow_kg_s"]
                    })
                
                if "composition_mole_frac" in params:
                    self._set_stream_composition(obj, params["composition_mole_frac"])
                    self.parameter_changes.append({
                        "object": obj_id,
                        "param": "composition_mole_frac",
                        "value": params["composition_mole_frac"]
                    })
            
            elif obj_type == "Cooler":
                if "outlet_temperature_K" in params:
                    _set_member(obj, "OutletTemperature", float(params["outlet_temperature_K"]))
                    # Set CalcMode as in Phase 1 proven code
                    try:
                        _set_member(obj, "CalcMode", self.Cooler.CalculationMode.OutletTemperature)
                    except Exception as e:
                        warnings.append(f"Could not set CalcMode: {str(e)}")
                    
                    self.parameter_changes.append({
                        "object": obj_id,
                        "param": "outlet_temperature_K",
                        "value": params["outlet_temperature_K"]
                    })

            elif obj_type == "ConversionReactor":
                result = self._set_conversion_reactor_params(obj_id, obj, params)
                warnings.extend(result.get("warnings", []))
                if not result["success"]:
                    return result

            elif obj_type == "ShortcutColumn":
                result = self._set_shortcut_column_params(obj_id, obj, params)
                warnings.extend(result.get("warnings", []))
                if not result["success"]:
                    return result
            
            return {
                "success": True,
                "data": {"object": obj_id},
                "warnings": warnings,
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": warnings,
                "errors": [f"Failed to set params on {obj_id}: {str(e)}"]
            }
    
    def _set_shortcut_column_params(self, obj_id: str, obj, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Record requested ShortcutColumn parameters without pretending they were applied.

        Phase 3.9C proved object creation and connector aliases. The next
        blocker is safe setter discovery for light/heavy keys, recoveries, and
        pressure specs. Broad property probes are intentionally avoided.
        """
        warnings = [
            f"ShortcutColumn {obj_id} parameters were requested but not applied; safe DWSIM setter support is still blocked on API discovery."
        ]

        for key, value in params.items():
            self.parameter_changes.append({
                "object": obj_id,
                "param": key,
                "value": value,
                "status": "requested_not_applied"
            })

        return {
            "success": True,
            "data": {"object": obj_id},
            "warnings": warnings,
            "errors": []
        }

    def _format_conversion_expression(self, conversion) -> str:
        """Return DWSIM's conversion expression, accepting fractions or percent."""
        try:
            value = float(conversion)
            if 0.0 <= value <= 1.0:
                value *= 100.0
            return f"{value:g}"
        except Exception:
            return str(conversion)

    def _set_conversion_reactor_params(self, obj_id: str, reactor, params: Dict[str, Any]) -> Dict[str, Any]:
        """Create and attach a DWSIM conversion reaction set."""
        warnings = []

        try:
            reactions = params.get("reactions", [])
            if not reactions:
                warnings.append(f"ConversionReactor {obj_id} has no reactions configured")
                return {
                    "success": True,
                    "data": {"object": obj_id},
                    "warnings": warnings,
                    "errors": []
                }

            from System import Boolean, Double, Int32, String
            from System.Collections.Generic import Dictionary

            reaction_set_name = params.get("reaction_set", f"{obj_id}_ReactionSet")
            reaction_set = self.flowsheet.CreateReactionSet(
                reaction_set_name,
                f"Reaction set for {obj_id}"
            )
            self.flowsheet.AddReactionSet(reaction_set)

            for rank, reaction_spec in enumerate(reactions):
                for field in ["name", "stoichiometry", "base_compound", "conversion"]:
                    if field not in reaction_spec:
                        raise ValueError(f"Reaction on {obj_id} is missing required field: {field}")

                stoich = Dictionary[String, Double]()
                for compound, coefficient in reaction_spec["stoichiometry"].items():
                    stoich[String(compound)] = Double(float(coefficient))

                reaction = self.flowsheet.CreateConversionReaction(
                    reaction_spec["name"],
                    reaction_spec.get("description", reaction_spec["name"]),
                    stoich,
                    reaction_spec["base_compound"],
                    reaction_spec.get("phase", "Vapor"),
                    self._format_conversion_expression(reaction_spec["conversion"]),
                )
                self.flowsheet.AddReaction(reaction)
                self.flowsheet.AddReactionToSet(
                    reaction.ID,
                    reaction_set.ID,
                    Boolean(reaction_spec.get("enabled", True)),
                    Int32(reaction_spec.get("rank", rank)),
                )

                self.parameter_changes.append({
                    "object": obj_id,
                    "param": f"reaction:{reaction_spec['name']}",
                    "value": {
                        "base_compound": reaction_spec["base_compound"],
                        "phase": reaction_spec.get("phase", "Vapor"),
                        "conversion": reaction_spec["conversion"],
                    }
                })

            _set_member(reactor, "ReactionSetID", reaction_set.ID)
            try:
                _set_member(reactor, "ReactionSetName", reaction_set.Name)
            except Exception:
                pass

            self.parameter_changes.append({
                "object": obj_id,
                "param": "reaction_set",
                "value": reaction_set_name
            })

            return {
                "success": True,
                "data": {"object": obj_id, "reaction_set_id": str(reaction_set.ID)},
                "warnings": warnings,
                "errors": []
            }
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": warnings,
                "errors": [f"Failed to configure ConversionReactor {obj_id}: {str(e)}"]
            }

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
    
    def _set_stream_composition(self, stream, composition: Dict[str, float]):
        """Set stream composition by per-compound mole fraction.

        Strategy, in order of preference:
          1. Iterate the Overall phase's Compounds dictionary by compound
             name and set MoleFraction on each ICompound. This is the
             documented DWSIM object model for material streams.
          2. Fallback to MaterialStream.SetOverallComposition(double[])
             with the array ordered by the flowsheet's selected-compound
             order.
          3. Raise so the caller surfaces the failure instead of
             silently producing wrong results.
        """
        if not composition:
            return

        normalised = {name: float(frac) for name, frac in composition.items()}
        total = sum(normalised.values())
        if total <= 0:
            raise ValueError("Composition must contain at least one non-zero mole fraction")

        # Strategy 1: per-compound MoleFraction on the Overall phase.
        first_error = None
        try:
            overall = _invoke(stream, "GetPhase", ["Overall"])
            compounds = _get_member(overall, "Compounds")  # IDictionary<string, ICompound>
            seen = set()
            for name, frac in normalised.items():
                if not compounds.ContainsKey(name):
                    raise KeyError(
                        f"Compound '{name}' not found on stream. Was it added to the flowsheet?"
                    )
                comp = compounds[name]
                _set_member(comp, "MoleFraction", frac / total)
                seen.add(name)
            # Zero out any compound the caller did not mention.
            keys = list(compounds.Keys)
            for key in keys:
                if key not in seen:
                    _set_member(compounds[key], "MoleFraction", 0.0)
            return
        except Exception as e:
            first_error = e

        # Strategy 2: SetOverallComposition with an ordered array.
        try:
            from System import Array, Double

            ordered_names = []
            try:
                selected = _get_member(self.flowsheet, "SelectedCompounds")
                ordered_names = [k for k in selected.Keys]
            except Exception:
                ordered_names = list(normalised.keys())

            arr = Array.CreateInstance(Double, len(ordered_names))
            for i, name in enumerate(ordered_names):
                arr[i] = float(normalised.get(name, 0.0)) / total
            _invoke(stream, "SetOverallComposition", [arr])
            return
        except Exception as e:
            raise RuntimeError(
                "Could not set stream composition. "
                f"Per-compound MoleFraction set failed with: {first_error}. "
                f"SetOverallComposition fallback failed with: {e}. "
                "Next API candidate: setting per-compound MolarFraction via "
                "Phases[0].Compounds[name].MolarFraction, or using "
                "MaterialStream.SetMassComposition with the equivalent mass "
                "fractions derived from molecular weights."
            )
    
    def _sync_graphic_calculated(self, obj):
        """Keep DWSIM's GUI graph state aligned with calculated objects."""
        from System import Boolean, Enum

        try:
            _set_member(obj, "Calculated", Boolean(True))
        except Exception:
            pass

        try:
            graphic = _get_member(obj, "GraphicObject")
        except Exception:
            return

        try:
            _set_member(graphic, "Calculated", Boolean(True))
        except Exception:
            pass

        try:
            status = _get_member(graphic, "Status")
            _set_member(graphic, "Status", Enum.Parse(status.GetType(), "Calculated"))
        except Exception:
            pass

        # Connectors are separate graphic objects. Mixers and downstream units
        # read their status when deciding whether inlet streams are usable.
        for collection_name in ["InputConnectors", "OutputConnectors", "SpecialConnectors"]:
            try:
                connectors = _get_member(graphic, collection_name)
            except Exception:
                continue

            for i in range(connectors.Count):
                try:
                    attached = _get_member(connectors[i], "AttachedConnector")
                except Exception:
                    attached = None

                if attached is None:
                    continue

                try:
                    _set_member(attached, "Calculated", Boolean(True))
                except Exception:
                    pass

                try:
                    status = _get_member(attached, "Status")
                    _set_member(attached, "Status", Enum.Parse(status.GetType(), "Calculated"))
                except Exception:
                    pass

    def _find_source_material_stream_ids(self) -> List[str]:
        """Find material streams with no upstream material connection."""
        source_ids = []

        for obj_id, obj in self.created_objects.items():
            if self.object_types.get(obj_id) != "MaterialStream":
                continue

            try:
                graphic = _get_member(obj, "GraphicObject")
                inputs = _get_member(graphic, "InputConnectors")
            except Exception:
                source_ids.append(obj_id)
                continue

            has_attached_input = False
            for i in range(inputs.Count):
                try:
                    if bool(_get_member(inputs[i], "IsAttached")):
                        has_attached_input = True
                        break
                except Exception:
                    pass

            if not has_attached_input:
                source_ids.append(obj_id)

        return source_ids

    def _solve_flowsheet(self) -> Dict[str, Any]:
        """Solve flowsheet using proven GUI-style method from Phase 1."""
        try:
            source_stream_ids = set(self._find_source_material_stream_ids())

            # Mark downstream objects as dirty. Source streams are calculated
            # explicitly below; dirtying them afterwards makes DWSIM mixers see
            # "input not calculated" even when the stream object is calculated.
            for obj_id, obj in self.created_objects.items():
                if obj_id in source_stream_ids:
                    continue
                try:
                    for method_name in ["SetDirtyStatus", "SetAsDirty"]:
                        try:
                            _invoke(obj, method_name, [True])
                            break
                        except Exception:
                            pass
                except Exception:
                    pass

            warnings = []

            # Newly-created source streams need an explicit flash plus matching
            # graphic/connector state before GUI-style unit calculations use
            # their real composition.
            for obj_id in source_stream_ids:
                obj = self.created_objects[obj_id]
                try:
                    _invoke(obj, "Calculate", [None])
                    self._sync_graphic_calculated(obj)
                    try:
                        _invoke(obj, "SetDirtyStatus", [False])
                    except Exception:
                        pass
                except Exception as e:
                    return {
                        "success": False,
                        "data": {},
                        "warnings": warnings,
                        "errors": [f"Failed to calculate source stream {obj_id}: {str(e)}"]
                    }

            # Calculate objects in spec order when possible. Intermediate
            # material streams must be flashed before later units consume them.
            for obj_id, obj in self.created_objects.items():
                if obj_id in source_stream_ids:
                    continue

                if self.object_types.get(obj_id) not in [
                    "MaterialStream",
                    "Mixer",
                    "Cooler",
                    "ConversionReactor",
                    "ShortcutColumn",
                ]:
                    continue

                try:
                    _invoke(obj, "Calculate", [None])
                    self._sync_graphic_calculated(obj)
                except Exception as e:
                    warnings.append(f"Direct calculation warning for {obj_id}: {str(e)}")

            # Use GUI-style calculation - try methods in Phase 1 proven order.
            cooler = None
            for obj_id, obj in self.created_objects.items():
                if "Cooler" in obj.GetType().Name:
                    cooler = obj
                    break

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
            
            return {
                "success": True,
                "data": {"method": method_used},
                "warnings": warnings,
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Solve failed: {str(e)}"]
            }
    
    def _save_flowsheet(self, output_path: str) -> Dict[str, Any]:
        """Save the flowsheet to a .dwxmz file."""
        try:
            # Resolve path relative to original cwd FIRST
            original_path = output_path
            if not os.path.isabs(output_path):
                output_path = os.path.join(self.original_cwd, output_path)
            
            # Normalize path separators
            output_path = os.path.normpath(output_path)
            
            # Ensure output directory exists
            output_dir = os.path.dirname(output_path)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir)
            
            # Save using DWSIM API
            self.automation.SaveFlowsheet(self.flowsheet, output_path, True)
            
            # Verify file was actually created
            if not os.path.exists(output_path):
                return {
                    "success": False,
                    "data": {},
                    "warnings": [],
                    "errors": [f"File was not created at {output_path}"]
                }
            
            return {
                "success": True,
                "data": {"file_path": output_path},
                "warnings": [],
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Failed to save flowsheet: {str(e)}"]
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

        composition = {}
        try:
            compounds = _get_member(overall, "Compounds")
            for compound_name in list(compounds.Keys):
                compound = compounds[compound_name]
                value = None
                for member_name in ["MoleFraction", "MolarFraction"]:
                    try:
                        value = _get_member(compound, member_name)
                        break
                    except Exception:
                        pass
                composition[str(compound_name)] = _safe_float(value)
        except Exception:
            pass

        data["composition_mole_frac"] = composition
        
        return data
    
    def _collect_results(self, outputs: Dict[str, Any]) -> Dict[str, Any]:
        """Collect results from specified streams and units."""
        results = {
            "streams": {},
            "units": {}
        }
        
        # Collect stream results
        for stream_id in outputs.get("streams", []):
            if stream_id in self.created_objects:
                try:
                    stream = self.created_objects[stream_id]
                    results["streams"][stream_id] = self._read_stream(stream)
                except Exception as e:
                    results["streams"][stream_id] = {"error": str(e)}
        
        # Collect unit duties
        for unit_id in outputs.get("units", []):
            if unit_id in self.created_objects:
                try:
                    obj = self.created_objects[unit_id]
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
                    
                    unit_result = {
                        "type": obj_type,
                        "duty_W": duty
                    }

                    if "ShortcutColumn" in obj_type or "DistillationColumn" in obj_type:
                        for field_name, result_key in [
                            ("CondenserDuty", "condenser_duty_W"),
                            ("ReboilerDuty", "reboiler_duty_W"),
                            ("RefluxRatio", "reflux_ratio"),
                            ("MinimumRefluxRatio", "minimum_reflux_ratio"),
                            ("MinimumNumberOfStages", "minimum_stages"),
                        ]:
                            try:
                                unit_result[result_key] = _safe_float(_get_member(obj, field_name))
                            except Exception:
                                pass

                        unit_result.setdefault(
                            "configuration_status",
                            "ShortcutColumn object/ports created. Solved separation requires safe key/recovery/pressure setter support."
                        )

                    results["units"][unit_id] = unit_result
                except Exception as e:
                    results["units"][unit_id] = {"error": str(e)}
        
        return results
    
    def inspect_object_ports(self, object_type: str) -> Dict[str, Any]:
        """
        Safely inspect DWSIM object ports after AddObject.
        
        Args:
            object_type: One of MaterialStream, EnergyStream, Cooler, Mixer, 
                        ConversionReactor, ShortcutColumn, DistillationColumn, AbsorptionColumn
        
        Returns:
            Standardized response with port information
        """
        # Initialize if needed
        if not self._initialized:
            init_result = self.initialize()
            if not init_result["success"]:
                return init_result
        
        # Map spec types to DWSIM display names
        type_map = {
            "MaterialStream": "Material Stream",
            "EnergyStream": "Energy Stream",
            "Cooler": "Cooler",
            "Mixer": "Stream Mixer",
            "ConversionReactor": "Conversion Reactor",
            "ShortcutColumn": "Shortcut Column",
            "DistillationColumn": "Distillation Column",
            "AbsorptionColumn": "Absorption Column",
        }
        
        dwsim_type = type_map.get(object_type)
        if not dwsim_type:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Unsupported object type: {object_type}. Supported: {list(type_map.keys())}"]
            }
        
        try:
            # Create a temporary flowsheet for inspection
            temp_flowsheet = self.automation.CreateFlowsheet()
            
            # Add a dummy compound (required for flowsheet operations)
            try:
                temp_flowsheet.AddCompound("Water")
            except Exception:
                pass
            
            # Add the object
            from System import String, Int32, Boolean
            
            obj = _invoke(temp_flowsheet, "AddObject", [
                String(dwsim_type),
                Int32(100),
                Int32(100),
                String("INSPECT"),
                String("INSPECT"),
                Boolean(False)
            ])
            
            if obj is None:
                return {
                    "success": False,
                    "data": {},
                    "warnings": [],
                    "errors": [f"AddObject returned None for type '{dwsim_type}'"]
                }
            
            # Get class information
            class_name = obj.GetType().FullName
            
            # Get graphic object
            graphic = None
            graphic_class_name = None
            try:
                graphic = _get_member(obj, "GraphicObject")
                if graphic:
                    graphic_class_name = graphic.GetType().FullName
            except Exception:
                pass
            
            # Collect connector information
            input_connectors = []
            output_connectors = []
            special_connectors = []
            
            if graphic:
                try:
                    inputs = _get_member(graphic, "InputConnectors")
                    for i in range(inputs.Count):
                        conn = inputs[i]
                        input_connectors.append({
                            "index": i,
                            "name": str(_get_member(conn, "Name")) if hasattr(conn, "Name") else f"Input{i}",
                            "type": str(_get_member(conn, "Type")) if hasattr(conn, "Type") else "Unknown"
                        })
                except Exception as e:
                    pass
                
                try:
                    outputs = _get_member(graphic, "OutputConnectors")
                    for i in range(outputs.Count):
                        conn = outputs[i]
                        output_connectors.append({
                            "index": i,
                            "name": str(_get_member(conn, "Name")) if hasattr(conn, "Name") else f"Output{i}",
                            "type": str(_get_member(conn, "Type")) if hasattr(conn, "Type") else "Unknown"
                        })
                except Exception as e:
                    pass
                
                try:
                    specials = _get_member(graphic, "SpecialConnectors")
                    for i in range(specials.Count):
                        conn = specials[i]
                        special_connectors.append({
                            "index": i,
                            "name": str(_get_member(conn, "Name")) if hasattr(conn, "Name") else f"Special{i}",
                            "type": str(_get_member(conn, "Type")) if hasattr(conn, "Type") else "Unknown"
                        })
                except Exception as e:
                    pass
            
            # Get connection ports info (safe method)
            connection_ports_info = []
            try:
                ports_info = _invoke(obj, "GetConnectionPortsInfo", [])
                if ports_info:
                    for i in range(len(ports_info)):
                        port_str = str(ports_info[i])
                        connection_ports_info.append(port_str)
            except Exception:
                pass
            
            return {
                "success": True,
                "data": {
                    "object_type": object_type,
                    "dwsim_addobject_type": dwsim_type,
                    "class_name": class_name,
                    "graphic_class_name": graphic_class_name,
                    "input_connectors": input_connectors,
                    "output_connectors": output_connectors,
                    "special_connectors": special_connectors,
                    "connection_ports_info": connection_ports_info
                },
                "warnings": [],
                "errors": []
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {},
                "warnings": [],
                "errors": [f"Failed to inspect {object_type}: {str(e)}"]
            }



# ============================================================================
# Convenience Function
# ============================================================================

def create_flowsheet_from_spec(spec: Dict[str, Any], output_path: str, dwsim_dir: str = DEFAULT_DWSIM_DIR) -> Dict[str, Any]:
    """
    Convenience function to create a flowsheet from a spec.
    
    Args:
        spec: FlowsheetSpec dictionary
        output_path: Path to save the .dwxmz file
        dwsim_dir: DWSIM installation directory
    
    Returns:
        Standardized response with flowsheet results
    """
    builder = FlowsheetBuilder(dwsim_dir)
    return builder.create_flowsheet_from_spec(spec, output_path)

# Made with Bob
