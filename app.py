"""
ParkinSense 2.0 — Root Forwarder Launcher
Automatically runs DEMOOOO/app.py when invoked from the root directory.
"""
import os
import sys
import subprocess

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DEMO_DIR = os.path.join(ROOT_DIR, "DEMOOOO")
APP_PATH = os.path.join(DEMO_DIR, "app.py")

if __name__ == "__main__":
    if os.path.exists(APP_PATH):
        print(f"[*] Starting VocalAid AI Speech Platform from {DEMO_DIR}...")
        try:
            res = subprocess.run([sys.executable, "app.py"] + sys.argv[1:], cwd=DEMO_DIR)
            sys.exit(res.returncode)
        except KeyboardInterrupt:
            print("\nShutting down VocalAid AI...")
            sys.exit(0)
    else:
        print(f"[!] Error: {APP_PATH} not found.")
        sys.exit(1)
