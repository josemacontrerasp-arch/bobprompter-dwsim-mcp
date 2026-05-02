"""
DWSIM Column API Inspector

Uses .NET reflection to discover available distillation column classes,
constructors, properties, ports, and specifications in DWSIM.

This script discovers the real DWSIM API for columns rather than guessing,
enabling proper implementation of distillation support in the flowsheet builder.

Target classes to inspect:
- ShortcutColumn
- DistillationColumn
- AbsorptionColumn
- ReboiledAbsorber
- RefluxedAbsorber
"""

import sys
import os
import json
from typing import Dict, Any, List

# Add pythonnet path if needed
try:
    import clr
except ImportError:
    print("Error: pythonnet not installed. Install with: pip install pythonnet")
    sys.exit(1)


class DWSIMColumnInspector:
    """Inspects DWSIM column-related classes using .NET reflection."""
    
    def __init__(self):
        self.dwsim_path = r"C:\Users\Josem\AppData\Local\DWSIM"
        self.results = {
            "dwsim_path": self.dwsim_path,
            "assemblies_loaded": [],
            "column_classes": {},
            "errors": []
        }
    
    def load_dwsim_assemblies(self):
        """Load DWSIM assemblies."""
        print("Loading DWSIM assemblies...")
        
        try:
            # Add DWSIM directory to path
            sys.path.append(self.dwsim_path)
            
            # Load core assemblies
            assemblies_to_load = [
                "DWSIM.Thermodynamics.dll",
                "DWSIM.UnitOperations.dll",
                "DWSIM.SharedClasses.dll",
                "DWSIM.Interfaces.dll"
            ]
            
            for asm_name in assemblies_to_load:
                asm_path = os.path.join(self.dwsim_path, asm_name)
                if os.path.exists(asm_path):
                    try:
                        clr.AddReference(asm_path)
                        self.results["assemblies_loaded"].append(asm_name)
                        print(f"  [OK] Loaded {asm_name}")
                    except Exception as e:
                        print(f"  [FAIL] Could not load {asm_name}: {str(e)}")
                        self.results["errors"].append(f"Failed to load {asm_name}: {str(e)}")
                else:
                    print(f"  [FAIL] Not found: {asm_path}")
                    self.results["errors"].append(f"Assembly not found: {asm_path}")
            
            return len(self.results["assemblies_loaded"]) > 0
            
        except Exception as e:
            error_msg = f"Failed to load DWSIM assemblies: {str(e)}"
            print(f"  [FAIL] {error_msg}")
            self.results["errors"].append(error_msg)
            return False
    
    def inspect_column_classes(self):
        """Inspect column-related classes."""
        print("\nInspecting column classes...")
        
        # Import DWSIM namespaces
        try:
            import DWSIM.UnitOperations.UnitOperations as UnitOps
        except ImportError as e:
            error_msg = f"Could not import DWSIM.UnitOperations: {str(e)}"
            print(f"  [FAIL] {error_msg}")
            self.results["errors"].append(error_msg)
            return
        
        # Classes to inspect
        column_classes = [
            ("ShortcutColumn", "DWSIM.UnitOperations.UnitOperations.ShortcutColumn"),
            ("DistillationColumn", "DWSIM.UnitOperations.UnitOperations.DistillationColumn"),
            ("AbsorptionColumn", "DWSIM.UnitOperations.UnitOperations.AbsorptionColumn"),
            ("ReboiledAbsorber", "DWSIM.UnitOperations.UnitOperations.ReboiledAbsorber"),
            ("RefluxedAbsorber", "DWSIM.UnitOperations.UnitOperations.RefluxedAbsorber"),
        ]
        
        for class_name, full_name in column_classes:
            print(f"\n  Inspecting {class_name}...")
            try:
                # Try to get the class
                class_obj = getattr(UnitOps, class_name, None)
                
                if class_obj is None:
                    print(f"    [SKIP] {class_name} not found")
                    continue
                
                class_info = {
                    "full_name": full_name,
                    "exists": True,
                    "constructors": [],
                    "properties": [],
                    "methods": [],
                    "ports": [],
                    "specifications": []
                }
                
                # Get constructors
                try:
                    constructors = class_obj.__init__.__doc__
                    if constructors:
                        class_info["constructors"].append(str(constructors))
                except:
                    pass
                
                # Get properties using dir()
                for attr_name in dir(class_obj):
                    if attr_name.startswith('_'):
                        continue
                    
                    try:
                        attr = getattr(class_obj, attr_name)
                        attr_type = type(attr).__name__
                        
                        # Categorize
                        if 'port' in attr_name.lower() or 'inlet' in attr_name.lower() or 'outlet' in attr_name.lower():
                            class_info["ports"].append({
                                "name": attr_name,
                                "type": attr_type
                            })
                        elif 'spec' in attr_name.lower() or 'calculation' in attr_name.lower():
                            class_info["specifications"].append({
                                "name": attr_name,
                                "type": attr_type
                            })
                        elif callable(attr):
                            class_info["methods"].append({
                                "name": attr_name,
                                "type": attr_type
                            })
                        else:
                            class_info["properties"].append({
                                "name": attr_name,
                                "type": attr_type
                            })
                    except:
                        pass
                
                self.results["column_classes"][class_name] = class_info
                print(f"    [OK] Found {len(class_info['properties'])} properties, "
                      f"{len(class_info['ports'])} ports, "
                      f"{len(class_info['specifications'])} specs")
                
            except Exception as e:
                error_msg = f"Failed to inspect {class_name}: {str(e)}"
                print(f"    [FAIL] {error_msg}")
                self.results["errors"].append(error_msg)
    
    def inspect_unit_operation_base(self):
        """Inspect base UnitOperation class for common patterns."""
        print("\n  Inspecting UnitOperation base class...")
        
        try:
            import DWSIM.UnitOperations.UnitOperations as UnitOps
            
            # Look for common base class patterns
            base_info = {
                "common_properties": [],
                "common_methods": [],
                "port_patterns": []
            }
            
            # Try to find a simple unit operation to understand patterns
            try:
                mixer = getattr(UnitOps, 'Mixer', None)
                if mixer:
                    for attr_name in dir(mixer):
                        if not attr_name.startswith('_'):
                            if 'inlet' in attr_name.lower() or 'outlet' in attr_name.lower():
                                base_info["port_patterns"].append(attr_name)
                            elif attr_name in ['Name', 'Tag', 'Description', 'IsSpecAttached']:
                                base_info["common_properties"].append(attr_name)
            except:
                pass
            
            self.results["base_patterns"] = base_info
            
        except Exception as e:
            error_msg = f"Failed to inspect base patterns: {str(e)}"
            print(f"    [FAIL] {error_msg}")
            self.results["errors"].append(error_msg)
    
    def generate_recommendations(self):
        """Generate implementation recommendations based on findings."""
        print("\nGenerating recommendations...")
        
        recommendations = []
        
        # Check what column classes are available
        available_columns = [name for name, info in self.results["column_classes"].items() 
                           if info.get("exists", False)]
        
        if not available_columns:
            recommendations.append("No column classes found - distillation support blocked")
        else:
            recommendations.append(f"Available column classes: {', '.join(available_columns)}")
            
            # Recommend implementation order
            if "ShortcutColumn" in available_columns:
                recommendations.append("Recommend implementing ShortcutColumn first (simpler)")
            elif "DistillationColumn" in available_columns:
                recommendations.append("Implement DistillationColumn (more complex)")
            
            # Check for common port patterns
            for class_name, class_info in self.results["column_classes"].items():
                if class_info.get("exists") and class_info.get("ports"):
                    port_names = [p["name"] for p in class_info["ports"]]
                    recommendations.append(f"{class_name} ports: {', '.join(port_names[:5])}")
        
        self.results["recommendations"] = recommendations
        
        for rec in recommendations:
            print(f"  - {rec}")
    
    def run_inspection(self) -> Dict[str, Any]:
        """Run complete column API inspection."""
        print("=" * 70)
        print("DWSIM Column API Inspector")
        print("=" * 70)
        
        # Load assemblies
        if not self.load_dwsim_assemblies():
            print("\n[BLOCKED] Cannot proceed without DWSIM assemblies")
            return self.results
        
        # Inspect column classes
        self.inspect_column_classes()
        
        # Inspect base patterns
        self.inspect_unit_operation_base()
        
        # Generate recommendations
        self.generate_recommendations()
        
        print("\n" + "=" * 70)
        print("INSPECTION COMPLETE")
        print("=" * 70)
        
        return self.results


def main():
    """Run the DWSIM column API inspection."""
    inspector = DWSIMColumnInspector()
    results = inspector.run_inspection()
    
    # Save results
    output_file = "dwsim_column_api_inspection.json"
    with open(output_file, "w") as f:
        json.dump(results, f, indent=2)
    
    print(f"\nResults saved to: {output_file}")
    
    # Print summary
    print(f"\nSUMMARY:")
    print(f"  Assemblies loaded: {len(results['assemblies_loaded'])}")
    print(f"  Column classes found: {len(results['column_classes'])}")
    print(f"  Errors: {len(results['errors'])}")
    
    if results["errors"]:
        print(f"\nERRORS:")
        for error in results["errors"]:
            print(f"  - {error}")
    
    # Exit code
    if results["column_classes"]:
        print(f"\n[SUCCESS] Column API discovered - distillation support can be implemented")
        sys.exit(0)
    else:
        print(f"\n[BLOCKED] No column classes found - distillation support blocked")
        sys.exit(1)


if __name__ == "__main__":
    main()

# Made with Bob