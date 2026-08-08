#!/usr/bin/env python3
"""
ESP32-Auto-Pilot MCP Server — AI-driven ESP32 development automation.

This server exposes a suite of MCP (Model Context Protocol) tools that
enable AI assistants (Claude Code, etc.) to interact with an ESP32-D0WD
development board with ZERO manual intervention.

Features:
  - Flash firmware via esptool
  - Read/monitor serial output
  - Soft & hard reset (DTR/RTS — no physical button press)
  - Send simulated keyboard input over serial
  - Diagnose common ESP32 errors in logs
  - Auto-pilot: full autonomous build→flash→reset→monitor→diagnose→repeat loop
  - Project file browsing

Usage:
  python server.py                          # Run with stdio transport
  claude mcp add esp32-auto-pilot -- python mcp/server.py  # Register in Claude Code
"""

import sys
import os
import time

# ── Fix namespace conflict: local mcp/ dir vs installed mcp SDK ─────
# The local directory is named "mcp/" which would shadow the installed
# "mcp" Python package. We temporarily remove paths that expose the
# local dir, import the SDK, then restore for internal imports.

_script_dir = os.path.dirname(os.path.abspath(__file__))
_parent_dir = os.path.dirname(_script_dir)

_saved_path = list(sys.path)
# Strip any path entry that would expose our local mcp/ directory
sys.path = [
    p for p in sys.path
    if os.path.abspath(p) not in (
        os.path.abspath(_script_dir),
        os.path.abspath(_parent_dir),
    )
]

# Now import the *installed* mcp SDK (not the local directory)
from mcp.server.mcpserver import MCPServer  # noqa: E402

# Restore sys.path and ensure our internal packages are importable
sys.path = _saved_path
if _script_dir not in sys.path:
    sys.path.insert(0, _script_dir)

from config.settings import (
    DEFAULT_PORT,
    DEFAULT_BAUD,
    PROJECT_PATH,
    LOG_LEVEL,
    LOG_FILE,
    BUILD_COMMAND,
)
from utils.log_utils import setup_logging
from utils.serial_utils import describe_ports

# ── Initialize logging ─────────────────────────────────────────────
logger = setup_logging("esp32_auto_pilot")

# ── Create MCP server ──────────────────────────────────────────────
mcp = MCPServer("ESP32-Auto-Pilot")


# ── Register all tools ─────────────────────────────────────────────
logger.info("Loading tool modules...")

from tools import register_all_tools

register_all_tools(mcp)

# ── Convenience: list registered tools ────────────────────────────
# MCPServer stores tools internally; we track them via the registration logs.
TOOL_NAMES = [
    "flash_firmware",
    "read_serial_log",
    "monitor_serial",
    "wait_for_pattern",
    "soft_reset_esp32",
    "hard_reset_esp32",
    "full_reset_and_wait",
    "send_serial_input",
    "send_multiline_input",
    "send_and_receive",
    "diagnose_errors",
    "auto_pilot_mode",
    "read_project_file",
    "list_project_files",
    "get_project_structure",
]


# ── Server info banner (printed to stderr, not stdout — MCP uses stdio) ──
def _print_banner() -> None:
    """Print server startup information to stderr."""
    banner = f"""
╔══════════════════════════════════════════════════════════════╗
║           ESP32-Auto-Pilot MCP Server v1.0.0                 ║
║           AI-Driven ESP32 Development Automation             ║
╠══════════════════════════════════════════════════════════════╣
║  Port:     {DEFAULT_PORT:<48}║
║  Baud:     {DEFAULT_BAUD:<48}║
║  Project:  {PROJECT_PATH:<48}║
║  Log:      {LOG_LEVEL} → {LOG_FILE:<41}║
║  Build:    {'(none)' if not BUILD_COMMAND else BUILD_COMMAND[:42]:<48}║
╠══════════════════════════════════════════════════════════════╣
║  Tools:    {len(TOOL_NAMES)} registered                         ║
║  Transport: stdio (Claude Code MCP interface)               ║
╚══════════════════════════════════════════════════════════════╝
"""
    logger.info(banner)

    # List tools at debug level
    for name in TOOL_NAMES:
        logger.debug("  🔧 %s", name)

    # List available serial ports
    try:
        ports_info = describe_ports()
        if "No serial ports" not in ports_info:
            logger.info("Available serial ports:\n%s", ports_info)
        else:
            logger.warning("No serial ports detected — is the ESP32 connected?")
    except Exception:
        pass


# ── Entry point ────────────────────────────────────────────────────
def main() -> None:
    """Start the MCP server with stdio transport."""
    _print_banner()
    logger.info("Starting MCP server (stdio transport)...")
    try:
        mcp.run(transport="stdio")
    except KeyboardInterrupt:
        logger.info("Server stopped by user.")
    except Exception:
        logger.exception("Server crashed")
        raise


if __name__ == "__main__":
    main()
