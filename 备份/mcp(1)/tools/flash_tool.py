"""
Flash tool — burn firmware to ESP32 using esptool.py.

Supports ESP32-D0WD-V3 and other ESP32 variants.
"""

import os
from pathlib import Path
from typing import Optional

from config.settings import (
    DEFAULT_PORT,
    DEFAULT_BAUD,
    FLASH_MODE,
    FLASH_SIZE,
    FLASH_FREQ,
    PROJECT_PATH,
)
from utils.command_utils import run_command, find_esptool, CommandResult
from utils.log_utils import get_logger

logger = get_logger(__name__)


def flash_firmware(
    port: str = "",
    baud: int = 0,
    firmware_path: str = "",
    flash_addr: str = "0x1000",
) -> str:
    """
    Flash firmware to ESP32 using esptool.py.

    This tool erases and writes the firmware binary to the ESP32's SPI flash.
    It auto-detects esptool.py on the system PATH or as a Python module.
    After flashing, the ESP32 should be hard-reset to run the new firmware.

    Args:
        port: Serial port (e.g., 'COM3', '/dev/ttyUSB0'). Uses ESP_PORT env var if empty.
        baud: Baud rate for flashing (default 115200 from ESP_BAUD env).
        firmware_path: Path to the firmware .bin file. Uses FIRMWARE_PATH env if empty.
        flash_addr: Flash address offset (default '0x1000' for most ESP32 firmwares).

    Returns:
        Detailed flash result: success message with timing, or error description.
    """
    # Resolve defaults
    _port = port or DEFAULT_PORT
    _baud = baud if baud > 0 else DEFAULT_BAUD
    _firmware = firmware_path or os.getenv("FIRMWARE_PATH", "")

    if not _firmware:
        return (
            "ERROR: No firmware path specified. "
            "Set FIRMWARE_PATH env var or pass firmware_path parameter."
        )

    fw_path = Path(_firmware)
    if not fw_path.is_absolute():
        fw_path = Path(PROJECT_PATH) / _firmware
    fw_path = fw_path.resolve()

    if not fw_path.exists():
        available = _list_bin_files()
        return (
            f"ERROR: Firmware file not found: {fw_path}\n"
            f"Looking for .bin files in project...\n"
            f"{available or 'No .bin files found in project directory.'}"
        )

    # Locate esptool
    esptool_cmd = find_esptool()
    if esptool_cmd is None:
        return (
            "ERROR: esptool.py not found.\n"
            "Install it with: pip install esptool\n"
            "Or ensure it is on your system PATH."
        )

    # Build flash command
    # esptool.py --chip esp32 --port COM3 --baud 115200 --before default_reset
    #            --after hard_reset write_flash -z --flash_mode dio
    #            --flash_size 4MB --flash_freq 40m 0x1000 firmware.bin
    flash_cmd_parts = [
        *esptool_cmd.split(),
        "--chip", "esp32",
        "--port", _port,
        "--baud", str(_baud),
        "--before", "default_reset",
        "--after", "hard_reset",
        "write_flash",
        "-z",
        "--flash_mode", FLASH_MODE,
        "--flash_size", FLASH_SIZE,
        "--flash_freq", FLASH_FREQ,
        flash_addr,
        str(fw_path),
    ]

    logger.info("Flashing firmware: %s", fw_path.name)
    logger.debug("Flash command: %s", " ".join(flash_cmd_parts))

    result: CommandResult = run_command(flash_cmd_parts, timeout=120)

    if result.success:
        flash_size_mb = fw_path.stat().st_size / (1024 * 1024)
        return (
            f"✅ FLASH SUCCESS\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"  Port:     {_port}\n"
            f"  Firmware: {fw_path.name} ({flash_size_mb:.2f} MB)\n"
            f"  Address:  {flash_addr}\n"
            f"  Time:     {result.elapsed_ms / 1000:.1f}s\n"
            f"  Chip:     ESP32 (auto-detected)\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"Board has been hard-reset and should now boot.\n"
            f"\n[esptool output]\n{result.output}"
        )
    elif result.timed_out:
        return (
            f"❌ FLASH TIMEOUT\n"
            f"Command timed out after 120 seconds.\n"
            f"Port: {_port} | Firmware: {fw_path.name}\n"
            f"Check:\n"
            f"  1. Is the ESP32 connected and powered?\n"
            f"  2. Is the correct port selected? (current: {_port})\n"
            f"  3. Try reducing baud rate (current: {_baud})\n"
            f"  4. Press and hold BOOT, then press RESET, then release BOOT\n"
            f"\n[partial output]\n{result.output}"
        )
    else:
        return (
            f"❌ FLASH FAILED (exit code {result.returncode})\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"  Port:     {_port}\n"
            f"  Firmware: {fw_path.name}\n"
            f"  Command:  {' '.join(flash_cmd_parts)}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"\n[esptool output]\n{result.output}\n"
            f"\nCommon fixes:\n"
            f"  1. Check port permissions (Linux: sudo usermod -a -G dialout $USER)\n"
            f"  2. Close other serial monitors (Putty, Arduino IDE, screen, etc.)\n"
            f"  3. Put ESP32 in download mode: hold BOOT → press RST → release BOOT\n"
            f"  4. Try a different USB cable (some are charge-only)\n"
        )


def _list_bin_files() -> str:
    """List .bin files in the project directory tree (max 20)."""
    project = Path(PROJECT_PATH)
    if not project.exists():
        return "  (project path does not exist)"

    bin_files = list(project.rglob("*.bin"))[:20]
    if not bin_files:
        return "  No .bin files found."

    lines = []
    for bf in bin_files:
        try:
            size_mb = bf.stat().st_size / (1024 * 1024)
            rel = bf.relative_to(project)
            lines.append(f"  {rel} ({size_mb:.2f} MB)")
        except OSError:
            lines.append(f"  {bf}")
    return "\n".join(lines)


def register_tools(mcp) -> None:
    """Register flash tool with the FastMCP server instance."""
    mcp.tool()(flash_firmware)
    logger.info("Registered tool: flash_firmware")
