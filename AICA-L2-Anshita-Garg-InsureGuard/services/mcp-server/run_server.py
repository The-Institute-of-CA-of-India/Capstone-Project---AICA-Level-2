"""Launcher for MCP clients (Claude Desktop, Claude Code, MCP Inspector).

    <this folder>\\.venv\\Scripts\\python.exe <this folder>\\run_server.py

Works from any working directory: it puts this folder on the import path,
then starts the stdio server.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from insureguard_mcp.server import main  # noqa: E402

if __name__ == "__main__":
    main()
