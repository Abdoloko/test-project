"""
run.py -- Main entry point for Smart Attendance System.
Equivalent to running scripts/start_system.py directly.

Usage:
    python run.py
    python run.py --no-camera
"""

import sys
import os

# Ensure project root is on path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

# Delegate to start_system
from scripts.start_system import main

if __name__ == "__main__":
    main()

