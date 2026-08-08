"""MCP tool modules for ESP32-Auto-Pilot server.

Each module exports a register_tools(mcp) function that registers
its tools with a FastMCP server instance.
"""

from .flash_tool import register_tools as _flash
from .serial_tool import register_tools as _serial
from .reset_tool import register_tools as _reset
from .input_tool import register_tools as _input
from .diagnose_tool import register_tools as _diagnose
from .auto_pilot import register_tools as _auto_pilot
from .file_tool import register_tools as _file


def register_all_tools(mcp) -> None:
    """Register all tool modules with the given FastMCP instance."""
    _flash(mcp)
    _serial(mcp)
    _reset(mcp)
    _input(mcp)
    _diagnose(mcp)
    _auto_pilot(mcp)
    _file(mcp)
