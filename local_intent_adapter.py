"""
Local Intent Adapter - Converts natural language prompts to FlowsheetSpec.

This is a placeholder adapter with a generic interface that can be replaced
by Bob or another LLM later. Currently supports deterministic workflows
for proven DWSIM builder cases.

Interface:
    interpret_prompt(prompt) -> {
        "success": true,
        "workflow": "...",
        "spec": {...},
        "questions": [],
        "warnings": []
    }
"""

import re
from typing import Dict, Any, List


class IntentAdapter:
    """
    Adapter that interprets natural language prompts and returns FlowsheetSpec.
    
    Current implementation uses pattern matching for supported workflows.
    Can be replaced with Bob/LLM integration later without changing the interface.
    """
    
    def __init__(self):
        self.supported_workflows = {
            "h2_co2_conversion_reactor": {
                "description": "H2 and CO2 feeds, mixer, cooler, conversion reactor to methanol/water",
                "patterns": [
                    r"h2.*co2.*conversion",
                    r"hydrogen.*carbon dioxide.*reactor",
                    r"methanol.*synthesis",
                    r"h2.*co2.*methanol",
                ]
            },
            "distillation": {
                "description": "Binary shortcut distillation column case",
                "patterns": [
                    r"distillation",
                    r"shortcut.*column",
                    r"benzene.*toluene",
                    r"column.*distillate.*bottoms",
                ]
            }
        }
    
    def interpret_prompt(self, prompt: str) -> Dict[str, Any]:
        """
        Interpret a natural language prompt and return structured response.
        
        Args:
            prompt: Natural language process design request
            
        Returns:
            {
                "success": bool,
                "workflow": str or None,
                "spec": FlowsheetSpec dict or None,
                "questions": list of clarification questions,
                "warnings": list of warnings,
                "errors": list of errors
            }
        """
        prompt_lower = prompt.lower()
        
        # Detect workflow
        detected_workflow = None
        for workflow_id, workflow_info in self.supported_workflows.items():
            for pattern in workflow_info["patterns"]:
                if re.search(pattern, prompt_lower):
                    detected_workflow = workflow_id
                    break
            if detected_workflow:
                break
        
        if not detected_workflow:
            return {
                "success": False,
                "workflow": None,
                "spec": None,
                "questions": [],
                "warnings": [],
                "errors": [
                    "Unsupported workflow. Currently supported workflows:",
                    "- H2/CO2 conversion reactor to methanol/water (mixer, cooler, reactor)",
                    "- Binary ShortcutColumn distillation case (benzene/toluene)",
                    "",
                    "Your prompt should mention either H2/CO2 conversion reactor or binary distillation."
                ]
            }
        
        # Generate spec for detected workflow
        if detected_workflow == "h2_co2_conversion_reactor":
            spec = self._generate_h2_co2_spec(prompt)
            return {
                "success": True,
                "workflow": detected_workflow,
                "spec": spec,
                "questions": [],
                "warnings": [],
                "errors": []
            }

        if detected_workflow == "distillation":
            spec = self._generate_distillation_spec(prompt)
            return {
                "success": True,
                "workflow": detected_workflow,
                "spec": spec,
                "questions": [],
                "warnings": [
                    "ShortcutColumn is created and connected as a real DWSIM object. Solved separation still needs safe parameter setter support, so no fake distillation results are generated."
                ],
                "errors": []
            }
        
        return {
            "success": False,
            "workflow": None,
            "spec": None,
            "questions": [],
            "warnings": [],
            "errors": [f"Workflow '{detected_workflow}' detected but not implemented"]
        }

    def _generate_distillation_spec(self, prompt: str) -> Dict[str, Any]:
        """Generate a conservative binary ShortcutColumn demo spec."""
        return {
            "name": "benzene_toluene_shortcut_distillation",
            "compounds": ["Benzene", "Toluene"],
            "thermo_package": "Peng-Robinson",
            "objects": [
                {
                    "id": "FEED",
                    "type": "MaterialStream",
                    "params": {
                        "temperature_K": 360.0,
                        "pressure_Pa": 101325.0,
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
    
    def _generate_h2_co2_spec(self, prompt: str) -> Dict[str, Any]:
        """
        Generate FlowsheetSpec for H2/CO2 conversion reactor workflow.
        
        This is a deterministic template based on the proven test case.
        Future versions should extract parameters from the prompt.
        """
        # Extract parameters from prompt (basic extraction)
        h2_flow = self._extract_flow(prompt, "h2", default=0.5)
        co2_flow = self._extract_flow(prompt, "co2", default=0.5)
        cooler_temp_k = self._extract_cooler_temp(prompt, default=300.0)
        temp_k = self._extract_feed_temperature(prompt, cooler_temp_k, default=350.0)
        pressure_pa = self._extract_pressure(prompt, default=101325.0)
        conversion = self._extract_conversion(prompt, default=0.10)
        
        return {
            "name": "h2_co2_conversion_reactor_demo",
            "compounds": ["Hydrogen", "Carbon dioxide", "Methanol", "Water"],
            "thermo_package": "Peng-Robinson",
            "objects": [
                {
                    "id": "H2_FEED",
                    "type": "MaterialStream",
                    "params": {
                        "temperature_K": temp_k,
                        "pressure_Pa": pressure_pa,
                        "massflow_kg_s": h2_flow,
                        "composition_mole_frac": {
                            "Hydrogen": 1.0,
                            "Carbon dioxide": 0.0,
                            "Methanol": 0.0,
                            "Water": 0.0
                        }
                    }
                },
                {
                    "id": "CO2_FEED",
                    "type": "MaterialStream",
                    "params": {
                        "temperature_K": temp_k,
                        "pressure_Pa": pressure_pa,
                        "massflow_kg_s": co2_flow,
                        "composition_mole_frac": {
                            "Hydrogen": 0.0,
                            "Carbon dioxide": 1.0,
                            "Methanol": 0.0,
                            "Water": 0.0
                        }
                    }
                },
                {
                    "id": "MIXER",
                    "type": "Mixer",
                    "params": {}
                },
                {
                    "id": "MIXED",
                    "type": "MaterialStream",
                    "params": {}
                },
                {
                    "id": "COOLER",
                    "type": "Cooler",
                    "params": {
                        "outlet_temperature_K": cooler_temp_k
                    }
                },
                {
                    "id": "QCOOLER",
                    "type": "EnergyStream",
                    "params": {}
                },
                {
                    "id": "COOLED",
                    "type": "MaterialStream",
                    "params": {}
                },
                {
                    "id": "REACTOR",
                    "type": "ConversionReactor",
                    "params": {
                        "reaction_set": "MainReactionSet",
                        "reactions": [
                            {
                                "name": "CO2_H2_to_Methanol_Water",
                                "description": "CO2 + 3H2 -> CH3OH + H2O",
                                "stoichiometry": {
                                    "Carbon dioxide": -1.0,
                                    "Hydrogen": -3.0,
                                    "Methanol": 1.0,
                                    "Water": 1.0
                                },
                                "base_compound": "Carbon dioxide",
                                "phase": "Vapor",
                                "conversion": conversion,
                                "enabled": True,
                                "rank": 0
                            }
                        ]
                    }
                },
                {
                    "id": "OUTLET_VAPOR",
                    "type": "MaterialStream",
                    "params": {}
                },
                {
                    "id": "OUTLET_LIQUID",
                    "type": "MaterialStream",
                    "params": {}
                }
            ],
            "connections": [
                {"from": "H2_FEED", "from_port": "out", "to": "MIXER", "to_port": "in1"},
                {"from": "CO2_FEED", "from_port": "out", "to": "MIXER", "to_port": "in2"},
                {"from": "MIXER", "from_port": "out", "to": "MIXED", "to_port": "in"},
                {"from": "MIXED", "from_port": "out", "to": "COOLER", "to_port": "in"},
                {"from": "COOLER", "from_port": "energy", "to": "QCOOLER", "to_port": "in"},
                {"from": "COOLER", "from_port": "out", "to": "COOLED", "to_port": "in"},
                {"from": "COOLED", "from_port": "out", "to": "REACTOR", "to_port": "in"},
                {"from": "REACTOR", "from_port": "out_vapor", "to": "OUTLET_VAPOR", "to_port": "in"},
                {"from": "REACTOR", "from_port": "out_liquid", "to": "OUTLET_LIQUID", "to_port": "in"}
            ],
            "solve": {
                "method": "gui_style_request_calculation"
            },
            "outputs": {
                "streams": ["COOLED", "OUTLET_VAPOR", "OUTLET_LIQUID"],
                "units": ["COOLER", "QCOOLER", "REACTOR"]
            }
        }
    
    def _extract_flow(self, prompt: str, compound: str, default: float) -> float:
        """Extract mass flow rate from prompt."""
        prompt_lower = prompt.lower()
        patterns = [
            rf"{compound}[^\d]*(\d+\.?\d*)\s*kg/s",
            rf"(\d+\.?\d*)\s*kg/s\s*{compound}",
        ]
        for pattern in patterns:
            match = re.search(pattern, prompt_lower)
            if match:
                return float(match.group(1))
        return default
    
    def _extract_feed_temperature(self, prompt: str, cooler_temp_k: float, default: float) -> float:
        """Extract feed temperature from prompt.

        The demo prompt usually mentions the cooler target before the feed
        temperature, so a naive first-temperature match picks 300 K instead of
        the requested 350 K feed condition.
        """
        pattern = r"(\d+\.?\d*)\s*k(?:\s|,|$)"
        values = [float(match) for match in re.findall(pattern, prompt.lower())]

        for value in reversed(values):
            if abs(value - cooler_temp_k) > 1e-9:
                return value

        return default
    
    def _extract_pressure(self, prompt: str, default: float) -> float:
        """Extract pressure from prompt."""
        # Look for atm and convert to Pa
        pattern = r"(\d+\.?\d*)\s*atm"
        match = re.search(pattern, prompt.lower())
        if match:
            atm = float(match.group(1))
            return atm * 101325.0
        return default
    
    def _extract_cooler_temp(self, prompt: str, default: float) -> float:
        """Extract cooler outlet temperature from prompt."""
        pattern = r"cool.*?(?:to|at)\s*(\d+\.?\d*)\s*k"
        match = re.search(pattern, prompt.lower())
        if match:
            return float(match.group(1))
        return default
    
    def _extract_conversion(self, prompt: str, default: float) -> float:
        """Extract conversion from prompt."""
        pattern = r"(\d+\.?\d*)\s*%.*?conversion"
        match = re.search(pattern, prompt.lower())
        if match:
            percent = float(match.group(1))
            return percent / 100.0
        return default

# Made with Bob
