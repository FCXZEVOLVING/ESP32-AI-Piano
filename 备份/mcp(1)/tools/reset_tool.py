"""
Reset tools — software and hardware reset for ESP32.

Replaces the need to physically press the RST and BOOT buttons.
Uses esptool for soft reset and DTR/RTS toggling for hard reset.
"""

import time
import json

from config.settings import DEFAULT_PORT, DEFAULT_BAUD, POST_RESET_WAIT
from utils.command_utils import run_command, find_esptool, CommandResult
from utils.serial_utils import toggle_dtr_rts, open_serial, read_serial_lines, describe_ports
from utils.log_utils import get_logger

logger = get_logger(__name__)


def soft_reset_esp32(port: str = "") -> str:
    """
    Soft-reset the ESP32 via esptool's 'chip_id' command.

    This sends a reset sequence over the serial port without toggling
    hardware lines. The ESP32 will reboot and run the current firmware.
    Does NOT enter bootloader mode.

    Args:
        port: Serial port device name. Uses ESP_PORT env var if empty.

    Returns:
        JSON with reset status, port, and method.
    """
    _port = port or DEFAULT_PORT

    esptool_cmd = find_esptool()
    if esptool_cmd is None:
        return json.dumps({
            "status": "error",
            "method": "soft_reset",
            "port": _port,
            "error": "esptool.py not found. Install with: pip install esptool",
        }, indent=2)

    cmd_parts = [
        *esptool_cmd.split(),
        "--chip", "esp32",
        "--port", _port,
        "--baud", str(DEFAULT_BAUD),
        "chip_id",  # Lightweight command that resets connection
    ]

    logger.info("Soft-resetting ESP32 on %s", _port)
    result: CommandResult = run_command(cmd_parts, timeout=15)

    if result.success:
        return json.dumps({
            "status": "ok",
            "method": "soft_reset",
            "port": _port,
            "message": "ESP32 soft-reset successful. The chip should now reboot.",
            "chip_info": result.stdout.split("\n")[0] if result.stdout else "",
        }, indent=2)
    else:
        return json.dumps({
            "status": "error",
            "method": "soft_reset",
            "port": _port,
            "error": result.error_message or f"Exit code {result.returncode}",
            "output": result.output[-500:],
        }, indent=2)


def hard_reset_esp32(port: str = "") -> str:
    """
    Hard-reset the ESP32 by toggling the DTR line.

    The DTR line is connected to the ESP32's EN (CHIP_PU) pin via the
    CP2102N auto-download circuit. Toggling DTR low briefly pulls EN low,
    which resets the chip — exactly like pressing the physical RST button.

    IMPORTANT: Make sure no other program (serial monitor, esptool, etc.)
    has the port open before calling this.

    Args:
        port: Serial port device name. Uses ESP_PORT env var if empty.

    Returns:
        JSON with reset status, port, and method.
    """
    _port = port or DEFAULT_PORT

    logger.info("Hard-resetting ESP32 on %s (DTR toggle)", _port)
    success = toggle_dtr_rts(_port, dtr_state=False, rts_state=True, toggle_duration=0.15)

    if success:
        return json.dumps({
            "status": "ok",
            "method": "hard_reset",
            "port": _port,
            "mechanism": "DTR line toggled (EN pin pulled low → chip reset)",
            "message": (
                "ESP32 hard-reset via DTR signal. "
                "This is equivalent to pressing the physical RST button."
            ),
        }, indent=2)
    else:
        return json.dumps({
            "status": "error",
            "method": "hard_reset",
            "port": _port,
            "error": (
                f"Failed to toggle DTR on {_port}. "
                f"Ensure the port is not in use by another program.\n"
                f"Available ports:\n{describe_ports()}"
            ),
        }, indent=2)


def full_reset_and_wait(
    port: str = "",
    wait_time: int = 0,
) -> str:
    """
    Perform a full hardware reset and wait for the ESP32 to boot.

    This tool:
    1. Hard-resets the ESP32 via DTR toggling (equivalent to pressing RST)
    2. Waits for `wait_time` seconds for the boot process to complete
    3. Reads and returns the boot log from the serial port

    This is the recommended method after flashing new firmware.

    Args:
        port: Serial port device name. Uses ESP_PORT env var if empty.
        wait_time: Seconds to wait before reading boot log.
                   Uses POST_RESET_WAIT env var (default 3) if 0.

    Returns:
        Reset status + boot log showing the ESP32 startup messages.
    """
    _port = port or DEFAULT_PORT
    _wait = wait_time if wait_time > 0 else POST_RESET_WAIT

    logger.info("Full reset + wait on %s (wait=%ds)", _port, _wait)

    # Step 1: Hard reset
    reset_ok = toggle_dtr_rts(_port, dtr_state=False, rts_state=True, toggle_duration=0.15)

    if not reset_ok:
        return json.dumps({
            "status": "error",
            "port": _port,
            "phase": "reset",
            "error": f"Failed to hard-reset. Is port {_port} available?",
            "available_ports": describe_ports(),
        }, indent=2)

    # Step 2: Wait for boot
    logger.debug("Waiting %ds for ESP32 boot...", _wait)
    time.sleep(_wait)

    # Step 3: Read boot log
    boot_log = ""
    try:
        with open_serial(_port, baud=DEFAULT_BAUD, timeout=0.5) as ser:
            # Read aggressively for a short window to capture boot messages
            boot_log = read_serial_lines(ser, max_lines=200, timeout=max(_wait, 3.0))
    except Exception as e:
        logger.warning("Could not read boot log after reset: %s", e)
        boot_log = f"[Boot log unavailable: {e}]"

    # Analyze boot log
    boot_ok = bool(boot_log) and not any(
        kw in boot_log.lower()
        for kw in ["panic", "guru meditation", "assert failed"]
    )

    return json.dumps({
        "status": "ok",
        "method": "full_reset_and_wait",
        "port": _port,
        "hard_reset_ok": True,
        "wait_time_s": _wait,
        "boot_detected": bool(boot_log),
        "boot_appears_normal": boot_ok,
        "boot_log": boot_log[-2000:],  # Truncate very long logs
    }, indent=2, ensure_ascii=False)


def register_tools(mcp) -> None:
    """Register reset tools with the FastMCP server instance."""
    mcp.tool()(soft_reset_esp32)
    mcp.tool()(hard_reset_esp32)
    mcp.tool()(full_reset_and_wait)
    logger.info(
        "Registered tools: soft_reset_esp32, hard_reset_esp32, full_reset_and_wait"
    )
