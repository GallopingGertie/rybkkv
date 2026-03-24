#!/usr/bin/env python3

import sys
import subprocess

REQUIRED_PACKAGES = [
    "fastapi",
    "uvicorn",
    "httpx",
    "pydantic",
    "orjson",
    "msgpack",
    "xxhash",
    "sortedcontainers",
    "prometheus_client",
    "typer",
    "yaml",
    "numpy",
    "pandas",
    "matplotlib",
]

def check_package(package_name):
    try:
        __import__(package_name)
        return True
    except ImportError:
        return False

def main():
    print("Checking dependencies...")
    print("=" * 60)
    
    missing = []
    for pkg in REQUIRED_PACKAGES:
        import_name = pkg.replace("-", "_")
        if pkg == "yaml":
            import_name = "yaml"
        elif pkg == "prometheus_client":
            import_name = "prometheus_client"
        
        if check_package(import_name):
            print(f"✓ {pkg}")
        else:
            print(f"✗ {pkg} (MISSING)")
            missing.append(pkg)
    
    print("=" * 60)
    
    if missing:
        print(f"\n{len(missing)} package(s) missing.")
        print("\nInstall with:")
        print(f"pip3 install --user {' '.join(missing)}")
        return 1
    else:
        print("\n✓ All dependencies installed!")
        print("\nRun: python3 verify_system.py")
        return 0

if __name__ == "__main__":
    sys.exit(main())
