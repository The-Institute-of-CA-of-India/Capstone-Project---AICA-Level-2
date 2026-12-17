"""Entry point for an optional Windows single-file build."""
import os
import sys
from pathlib import Path

if getattr(sys, 'frozen', False):
    # Do not store evidence in PyInstaller's temporary extraction directory.
    os.environ.setdefault('AUDIT_AGENT_DATA', str(Path(sys.executable).resolve().parent / 'local_data'))
from app import main

if __name__ == '__main__':
    main()
