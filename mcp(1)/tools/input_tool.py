"""
Input simulation tools — send commands/data to ESP32 via serial.

Replaces the need to physically press buttons or type into a serial console.
"""

import time
import json

from config.settings import DEFAULT_PORT, DEFAULT_BAUD
from utils.serial_utils import open_serial, send_serial_data, read_serial_lines, describe_ports
from utils.log_utils import get_logger

logger = get_logger(__name__)


def send_serial_input(
    port: str = "",
    input_text: str = "",
    send_enter: bool = True,
) -> str:
    """
    Send text input to the ESP32 via serial, simulating user keyboard input.

    This is equivalent to typing into a serial console connected to the ESP32.
    Use it to:
    - Enter WiFi credentials
    - Send configuration commands
    - Provide runtime input to a MicroPython REPL
    - Simulate any text-based interaction

    Args:
        port: Serial port device name. Uses ESP_PORT env var if empty.
        input_text: The text to send to the ESP32.
        send_enter: If True, append a newline (like pressing Enter). Default True.

    Returns:
        JSON with send status, bytes written, and a preview of what was sent.
    """
    _port = port or DEFAULT_PORT

    if not input_text:
        return json.dumps({
            "status": "error",
            "port": _port,
            "error": "No input_text provided. Specify the text to send.",
        }, indent=2)

    logger.info("Sending serial input to %s (%d chars)", _port, len(input_text))

    try:
        with open_serial(_port, baud=DEFAULT_BAUD, timeout=1.0) as ser:
            written = send_serial_data(ser, input_text, append_newline=send_enter)

        preview = input_text[:200] + ("..." if len(input_text) > 200 else "")
        return json.dumps({
            "status": "ok",
            "port": _port,
            "bytes_written": written,
            "send_enter": send_enter,
            "input_preview": preview,
            "message": (
                f"Sent {written} bytes to ESP32 on {_port}."
                f"{' (with newline)' if send_enter else ' (no newline)'}"
            ),
        }, indent=2, ensure_ascii=False)

    except Exception as e:
        logger.error("Failed to send input: %s", e)
        return json.dumps({
            "status": "error",
            "port": _port,
            "error": str(e),
            "available_ports": describe_ports(),
        }, indent=2)


def send_multiline_input(
    port: str = "",
    commands: str = "",
    delay_between: float = 0.5,
) -> str:
    """
    Send multiple lines/commands to the ESP32 sequentially.

    Each line in `commands` is sent separately with a configurable delay.
    This simulates typing multiple commands one after another into the
    serial console. Lines starting with '#' are treated as comments and skipped.

    Use this to:
    - Send a sequence of MicroPython statements
    - Configure multiple settings in sequence
    - Run a batch of test commands

    Args:
        port: Serial port device name. Uses ESP_PORT env var if empty.
        commands: Multi-line string, one command per line.
        delay_between: Delay in seconds between each command (default 0.5).

    Returns:
        JSON with results for each command sent.
    """
    _port = port or DEFAULT_PORT

    if not commands:
        return json.dumps({
            "status": "error",
            "port": _port,
            "error": "No commands provided. Send as multi-line string, one command per line.",
        }, indent=2)

    # Parse commands
    cmd_lines = [
        line.strip() for line in commands.split("\n")
        if line.strip() and not line.strip().startswith("#")
    ]

    if not cmd_lines:
        return json.dumps({
            "status": "error",
            "port": _port,
            "error": "No valid commands found (all lines empty or comments).",
        }, indent=2)

    logger.info("Sending %d commands to %s", len(cmd_lines), _port)

    results = []
    total_sent = 0

    try:
        with open_serial(_port, baud=DEFAULT_BAUD, timeout=1.0) as ser:
            for i, cmd in enumerate(cmd_lines, 1):
                try:
                    written = send_serial_data(ser, cmd, append_newline=True)
                    total_sent += written
                    results.append({
                        "index": i,
                        "command": cmd[:100],
                        "bytes_written": written,
                        "status": "sent",
                    })
                except Exception as e:
                    results.append({
                        "index": i,
                        "command": cmd[:100],
                        "status": "failed",
                        "error": str(e),
                    })

                if i < len(cmd_lines):
                    time.sleep(delay_between)

    except Exception as e:
        logger.error("Failed to open serial for multiline input: %s", e)
        return json.dumps({
            "status": "error",
            "port": _port,
            "error": f"Cannot open port: {e}",
            "available_ports": describe_ports(),
        }, indent=2)

    success_count = sum(1 for r in results if r["status"] == "sent")
    fail_count = len(results) - success_count

    return json.dumps({
        "status": "ok",
        "port": _port,
        "total_commands": len(cmd_lines),
        "successful": success_count,
        "failed": fail_count,
        "total_bytes_sent": total_sent,
        "results": results,
    }, indent=2, ensure_ascii=False)


def send_and_receive(
    port: str = "",
    input_text: str = "",
    wait_ms: int = 500,
    read_lines: int = 50,
    read_timeout: int = 3,
) -> str:
    """
    Send a command to the ESP32 and capture its response in one serial session.

    Unlike send_serial_input() + read_serial_log() which use separate
    connections (and may miss the response), this tool keeps the serial
    port open across the send→wait→read cycle, guaranteeing the ESP32's
    reply is captured.

    This is the recommended tool for REPL interactions.

    Args:
        port: Serial port device name. Uses ESP_PORT env var if empty.
        input_text: The command or text to send to the ESP32.
        wait_ms: Milliseconds to wait after sending before reading
                 (allow ESP32 time to process). Default 500ms.
        read_lines: Maximum lines to read in the response. Default 50.
        read_timeout: Maximum seconds to wait for response. Default 3.

    Returns:
        The ESP32's response text, with metadata header.
    """
    import time
    from config.settings import DEFAULT_PORT, DEFAULT_BAUD

    _port = port or DEFAULT_PORT

    if not input_text:
        return json.dumps({
            "status": "error",
            "port": _port,
            "error": "No input_text provided.",
        }, indent=2)

    logger.info("send_and_receive: '%s' -> %s", input_text[:60], _port)

    try:
        with open_serial(_port, baud=DEFAULT_BAUD, timeout=0.3) as ser:
            # Step 1: Send
            written = send_serial_data(ser, input_text, append_newline=True)
            logger.debug("Sent %d bytes, waiting %dms...", written, wait_ms)

            # Step 2: Wait for ESP32 to process and respond
            time.sleep(wait_ms / 1000.0)

            # Step 3: Read response
            response = read_serial_lines(ser, max_lines=read_lines, timeout=read_timeout)

        return (
            f"── Send & Receive ({_port}) ──\n"
            f">>> {input_text[:200]}\n"
            f"── Response ({len(response.splitlines())} lines, {len(response)} chars) ──\n"
            f"{response if response else '(no response received — ESP32 may be busy or not in REPL)'}\n"
            f"── End ──"
        )

    except Exception as e:
        logger.error("send_and_receive failed: %s", e)
        return json.dumps({
            "status": "error",
            "port": _port,
            "error": str(e),
            "available_ports": describe_ports(),
        }, indent=2)


def register_tools(mcp) -> None:
    """Register input tools with the FastMCP server instance."""
    mcp.tool()(send_serial_input)
    mcp.tool()(send_multiline_input)
    mcp.tool()(send_and_receive)
    logger.info("Registered tools: send_serial_input, send_multiline_input")
