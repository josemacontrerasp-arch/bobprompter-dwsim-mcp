"""
Bob Provider Probe - Discovers how to call IBM Bob from Python

This script attempts to discover and test the real callable Bob interface
available on this Windows machine.

Acceptable providers:
1. Bob Shell / Bob CLI (non-interactive invocation)
2. Official Bob API (if credentials configured)
3. Documented local Bob bridge

Hard requirement: Do not fake Bob calls. This probe must find a real
mechanism or report that Bob cannot be invoked from Python yet.
"""

import os
import sys
import json
import subprocess
import traceback
from typing import Dict, Any, Optional

# Fix Windows console encoding issues
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        # Python < 3.7 doesn't have reconfigure
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')


class BobProviderProbe:
    """Discovers and tests available Bob providers."""
    
    def __init__(self):
        self.results = {
            "providers_tested": [],
            "working_provider": None,
            "provider_metadata": {},
            "test_call_proof": None,
            "errors": []
        }
    
    def probe_all(self) -> Dict[str, Any]:
        """Test all possible Bob provider mechanisms."""
        print("=" * 70)
        print("Bob Provider Probe - Discovering callable Bob interface")
        print("=" * 70)
        print()
        
        # Test 1: Bob CLI / Shell
        self._test_bob_cli()
        
        # Test 2: Bob API (if configured)
        self._test_bob_api()
        
        # Test 3: VSCode Extension API (if available)
        self._test_vscode_extension()
        
        # Test 4: Check for documented bridges
        self._check_documented_bridges()
        
        # Summary
        self._print_summary()
        
        return self.results
    
    def _test_bob_cli(self):
        """Test if Bob can be invoked via CLI."""
        print("[1] Testing Bob CLI / Shell...")
        provider_name = "bob_cli"
        self.results["providers_tested"].append(provider_name)
        
        # Try common Bob CLI commands
        commands_to_try = [
            ["bob", "--version"],
            ["bob", "--help"],
            ["bob.exe", "--version"],
            ["bob.exe", "--help"],
            ["roo", "--version"],  # Some IBM Bob variants use 'roo'
            ["roo", "--help"],
        ]
        
        for cmd in commands_to_try:
            try:
                print(f"  Trying: {' '.join(cmd)}")
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    shell=True  # Windows may need shell=True
                )
                
                if result.returncode == 0:
                    print(f"  [OK] Command succeeded!")
                    print(f"  Output: {result.stdout[:200]}")
                    
                    # Try a minimal prompt
                    test_result = self._test_bob_cli_prompt(cmd[0])
                    if test_result:
                        self.results["working_provider"] = provider_name
                        self.results["provider_metadata"][provider_name] = {
                            "command": cmd[0],
                            "version_output": result.stdout[:500],
                            "test_call_proof": test_result
                        }
                        print(f"  [OK] Bob CLI is callable!")
                        return
                else:
                    print(f"  [FAIL] Command failed: {result.stderr[:200]}")
                    
            except FileNotFoundError:
                print(f"  [FAIL] Command not found: {cmd[0]}")
            except subprocess.TimeoutExpired:
                print(f"  [FAIL] Command timed out")
            except Exception as e:
                print(f"  [FAIL] Error: {str(e)}")
        
        print("  [FAIL] Bob CLI not found or not callable")
        self.results["errors"].append("Bob CLI not found or not callable from Python")
        print()
    
    def _test_bob_cli_prompt(self, bob_cmd: str) -> Optional[Dict[str, Any]]:
        """Test if Bob CLI can handle a minimal prompt."""
        print(f"  Testing minimal prompt with {bob_cmd}...")
        
        # Try non-interactive prompt
        test_prompts = [
            [bob_cmd, "prompt", "What is 2+2?"],
            [bob_cmd, "ask", "What is 2+2?"],
            [bob_cmd, "--prompt", "What is 2+2?"],
            [bob_cmd, "-p", "What is 2+2?"],
        ]
        
        for cmd in test_prompts:
            try:
                print(f"    Trying: {' '.join(cmd)}")
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    shell=True
                )
                
                if result.returncode == 0 and result.stdout:
                    return {
                        "command": cmd,
                        "response_preview": result.stdout[:500],
                        "success": True
                    }
                    
            except Exception as e:
                print(f"    [FAIL] Error: {str(e)}")
        
        return None
    
    def _test_bob_api(self):
        """Test if Bob API is available and configured."""
        print("[2] Testing Bob API...")
        provider_name = "bob_api"
        self.results["providers_tested"].append(provider_name)
        
        # Check for API credentials
        api_key_vars = [
            "BOB_API_KEY",
            "IBM_BOB_API_KEY",
            "WATSONX_API_KEY",
            "IBM_CLOUD_API_KEY"
        ]
        
        found_key = None
        for var in api_key_vars:
            if os.getenv(var):
                found_key = var
                print(f"  [OK] Found API key in {var}")
                break
        
        if not found_key:
            print("  [FAIL] No API key environment variables found")
            self.results["errors"].append("No Bob API credentials found in environment")
            print()
            return
        
        # Check for API endpoint configuration
        endpoint_vars = [
            "BOB_API_ENDPOINT",
            "IBM_BOB_ENDPOINT",
            "WATSONX_ENDPOINT"
        ]
        
        endpoint = None
        for var in endpoint_vars:
            if os.getenv(var):
                endpoint = os.getenv(var)
                print(f"  [OK] Found API endpoint: {endpoint}")
                break
        
        if not endpoint:
            print("  [FAIL] No API endpoint configured")
            self.results["errors"].append("No Bob API endpoint configured")
            print()
            return
        
        # Try to make a test API call
        try:
            import requests
            print(f"  Testing API call to {endpoint}...")
            
            # This is a placeholder - actual API structure unknown
            # Would need real Bob API documentation
            print("  [FAIL] Bob API structure unknown - cannot test without documentation")
            self.results["errors"].append("Bob API found but structure/endpoints unknown")
            
        except ImportError:
            print("  [FAIL] requests library not available")
            self.results["errors"].append("requests library required for API calls")
        except Exception as e:
            print(f"  [FAIL] API test failed: {str(e)}")
            self.results["errors"].append(f"Bob API test failed: {str(e)}")
        
        print()
    
    def _test_vscode_extension(self):
        """Check if Bob VSCode extension provides a callable interface."""
        print("[3] Testing VSCode Extension API...")
        provider_name = "vscode_extension"
        self.results["providers_tested"].append(provider_name)
        
        # Check if running in VSCode
        if not os.getenv("VSCODE_PID"):
            print("  [FAIL] Not running in VSCode environment")
            print()
            return
        
        print("  [OK] Running in VSCode")
        print("  [FAIL] VSCode extension does not expose Python-callable API")
        print("     (Extension is for interactive IDE use only)")
        self.results["errors"].append("VSCode extension not callable from Python")
        print()
    
    def _check_documented_bridges(self):
        """Check for any documented Bob bridges in the project."""
        print("[4] Checking for documented Bob bridges...")
        
        # Check project files for Bob bridge documentation
        bridge_files = [
            ".bob/bridge.py",
            "bob_bridge.py",
            "bob_client.py",
            ".bob/README.md"
        ]
        
        found_bridge = False
        for filepath in bridge_files:
            if os.path.exists(filepath):
                print(f"  [OK] Found: {filepath}")
                found_bridge = True
                # Would need to inspect the file to see if it's callable
        
        if not found_bridge:
            print("  [FAIL] No documented Bob bridges found in project")
            self.results["errors"].append("No documented Bob bridges found")
        
        print()
    
    def _print_summary(self):
        """Print summary of probe results."""
        print("=" * 70)
        print("PROBE SUMMARY")
        print("=" * 70)
        print()
        
        print(f"Providers tested: {len(self.results['providers_tested'])}")
        for provider in self.results["providers_tested"]:
            print(f"  - {provider}")
        print()
        
        if self.results["working_provider"]:
            print(f"[SUCCESS] WORKING PROVIDER FOUND: {self.results['working_provider']}")
            print()
            metadata = self.results["provider_metadata"].get(self.results["working_provider"], {})
            print("Provider details:")
            for key, value in metadata.items():
                if isinstance(value, str):
                    print(f"  {key}: {value[:200]}")
                else:
                    print(f"  {key}: {value}")
            print()
        else:
            print("[BLOCKED] NO WORKING PROVIDER FOUND")
            print()
            print("Errors encountered:")
            for error in self.results["errors"]:
                print(f"  - {error}")
            print()
            print("CONCLUSION:")
            print("  Bob IDE chat can use Bob interactively, but the local Flask")
            print("  backend cannot call Bob programmatically yet.")
            print()
            print("  To proceed with Phase 3.9B, one of the following is needed:")
            print("  1. Bob CLI with non-interactive prompt support")
            print("  2. Bob API with credentials and endpoint documentation")
            print("  3. A documented Bob bridge/SDK for Python")
            print()
            print("  Without a real callable provider, the backend cannot make")
            print("  actual Bob agent calls as required by the plan.")
        
        print("=" * 70)


def main():
    """Run the Bob provider probe."""
    probe = BobProviderProbe()
    results = probe.probe_all()
    
    # Save results to file
    output_file = "bob_provider_probe_results.json"
    with open(output_file, "w") as f:
        json.dump(results, f, indent=2)
    
    print()
    print(f"Results saved to: {output_file}")
    
    # Exit with appropriate code
    if results["working_provider"]:
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()

# Made with Bob