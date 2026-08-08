"""
Serial monitoring tools — read, monitor, and pattern-match ESP32 serial output.
"""

import time
import json
from typing import Optional

from config.settings import DEFAULT_PORT, DEFAULT_BAUD, DEFAULT_TIMEOUT
from utils.serial_utils import (
    open_serial,
    read_serial_lines,
    search_pattern_in_buffer,
    describe_ports,
)
from utils.log_utils import get_logger

logger = get_logger(__name__)


def read_serial_log(
    port: str = "",
    lines: int = 100,
    timeout: int = 0,
) -> str:
    """
    Read recent output from the ESP32 serial port.

    Opens the serial port, reads available data (up to `lines` lines or
    `timeout` seconds), and returns it as plain text. Use this to check
    what the ESP32 is currently outputting.

    Args:
        port: Serial port device name. Uses ESP_PORT env var if empty.
        lines: Maximum number of lines to read (default 100).
        timeout: Maximum seconds to wait for data. Uses ESP_TIMEOUT env if 0.

    Returns:
        The serial output text, or an error message if the port is unavailable.
    """
    _port = port or DEFAULT_PORT
    _timeout = timeout if timeout > 0 else DEFAULT_TIMEOUT

    logger.info("Reading serial log from %s (max %d lines, %ds)", _port, lines, _timeout)

    try:
        with open_serial(_port, baud=DEFAULT_BAUD, timeout=0.2) as ser:
            text = read_serial_lines(ser, max_lines=lines, timeout=_timeout)
    except Exception as e:
        logger.error("Failed to read serial: %s", e)
        return (
            f"ERROR: Cannot read from serial port {_port}\n"
            f"  Reason: {e}\n"
            f"  Available ports:\n{describe_ports()}\n"
            f"  Check:\n"
            f"  - Is the device connected and powered?\n"
            f"  - Is another program using the port?\n"
            f"  - Do you have permission? (Linux: dialout group)"
        )

    if not text:
        return (
            f"[Serial read from {_port}] No data received within {_timeout}s.\n"
            f"The ESP32 may not be outputting anything, or the baud rate may be wrong.\n"
            f"Current baud: {DEFAULT_BAUD}"
        )

    return (
        f"── Serial Log ({_port}, {_timeout}s timeout) ──\n"
        f"{text}\n"
        f"── End of log ({len(text.splitlines())} lines) ──"
    )


def monitor_serial(
    port: str = "",
    duration: int = 30,
    keywords: str = "",
) -> str:
    """
    Continuously monitor ESP32 serial output for a specified duration.

    Opens the serial port and reads all output for `duration` seconds.
    If `keywords` is provided (comma-separated), lines containing those
    keywords are flagged as potential issues.

    Use this to observe the ESP32's behavior over time, especially after
    a reset or during operation.

    Args:
        port: Serial port device name. Uses ESP_PORT env var if empty.
        duration: How long to monitor in seconds (default 30).
        keywords: Comma-separated error keywords to flag (e.g. 'panic,error,exception').

    Returns:
        Complete monitoring record with flagged anomalies.
    """
    _port = port or DEFAULT_PORT
    _duration = max(1, min(duration, 300))  # Clamp 1-300 seconds

    # Parse keywords
    kw_list = [k.strip().lower() for k in keywords.split(",") if k.strip()] if keywords else []
    if not kw_list:
        kw_list = ["panic", "error", "exception", "assert", "watchdog", "stack overflow"]

    logger.info(
        "Monitoring serial %s for %ds (keywords: %s)",
        _port, _duration, ", ".join(kw_list),
    )

    try:
        with open_serial(_port, baud=DEFAULT_BAUD, timeout=0.2) as ser:
            all_lines: list[str] = []
            flagged: list[dict] = []
            start = time.monotonic()

            while (time.monotonic() - start) < _duration:
                try:
                    raw = ser.readline()
                    if raw:
                        decoded = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        if decoded:
                            all_lines.append(decoded)
                            # Check against keywords
                            lower = decoded.lower()
                            for kw in kw_list:
                                if kw in lower:
                                    flagged.append({
                                        "line": len(all_lines),
                                        "keyword": kw,
                                        "content": decoded[:200],
                                    })
                                    break
                except (serial.SerialException, UnicodeDecodeError):
                    continue

    except Exception as e:
        logger.error("Monitor serial failed: %s", e)
        return f"ERROR: Serial monitoring failed on {_port}: {e}"

    # Build report
    report_parts = [
        f"══ Serial Monitor Report ══",
        f"Port:      {_port}",
        f"Duration:  {_duration}s",
        f"Lines:     {len(all_lines)}",
        f"Keywords:  {', '.join(kw_list)}",
        f"Alerts:    {len(flagged)}",
        f"",
    ]

    if flagged:
        report_parts.append("── ⚠️ Flagged Events ──")
        for f_item in flagged:
            report_parts.append(
                f"  Line {f_item['line']:4d} | [{f_item['keyword'].upper():12s}] {f_item['content']}"
            )
        report_parts.append("")

    report_parts.append("── Full Output ──")
    report_parts.append("\n".join(all_lines))
    report_parts.append("── End Monitor ──")

    return "\n".join(report_parts)


def wait_for_pattern(
    port: str = "",
    pattern: str = "",
    timeout: int = 0,
) -> str:
    """
    Wait for a specific text pattern to appear in the ESP32 serial output.

    Continuously reads from the serial port until the given regex `pattern`
    is found or the `timeout` expires. Returns whether the pattern was found
    along with surrounding context lines.

    Use this to wait for known boot messages, success indicators, or
    specific responses from the ESP32.

    Args:
        port: Serial port device name. Uses ESP_PORT env var if empty.
        pattern: Regex pattern to search for (e.g., 'WiFi connected', 'ready').
        timeout: Maximum seconds to wait. Uses ESP_TIMEOUT env if 0.

    Returns:
        JSON with 'found' (bool), 'pattern', 'context' (text), and 'elapsed_s'.
    """
    _port = port or DEFAULT_PORT
    _timeout = timeout if timeout > 0 else DEFAULT_TIMEOUT

    if not pattern:
        return json.dumps({
            "found": False,
            "pattern": "",
            "error": "No pattern specified. Provide a regex pattern to search for.",
        }, indent=2)

    logger.info("Waiting for pattern '%s' on %s (timeout %ds)", pattern, _port, _timeout)

    buffer_lines: list[str] = []
    start = time.monotonic()

    try:
        with open_serial(_port, baud=DEFAULT_BAUD, timeout=0.2) as ser:
            while (time.monotonic() - start) < _timeout:
                try:
                    raw = ser.readline()
                    if raw:
                        decoded = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        if decoded:
                            buffer_lines.append(decoded)
                            full_buffer = "\n".join(buffer_lines)
                            found, context = search_pattern_in_buffer(full_buffer, pattern)
                            if found:
                                elapsed = time.monotonic() - start
                                logger.info("Pattern found after %.1fs", elapsed)
                                return json.dumps({
                                    "found": True,
                                    "pattern": pattern,
                                    "elapsed_s": round(elapsed, 2),
                                    "total_lines": len(buffer_lines),
                                    "context": context,
                                }, indent=2)
                except (serial.SerialException, UnicodeDecodeError):
                    continue

    except Exception as e:
        logger.error("wait_for_pattern failed: %s", e)
        return json.dumps({
            "found": False,
            "pattern": pattern,
            "error": f"Serial error: {e}",
        }, indent=2)

    # Timeout — not found
    elapsed = time.monotonic() - start
    tail = "\n".join(buffer_lines[-20:]) if buffer_lines else "(no output)"
    logger.warning("Pattern not found within %ds", _timeout)
    return json.dumps({
        "found": False,
        "pattern": pattern,
        "elapsed_s": round(elapsed, 2),
        "total_lines": len(buffer_lines),
        "last_output": tail[-500:],
    }, indent=2)


def register_tools(mcp) -> None:
    """Register serial tools with the FastMCP server instance."""
    mcp.tool()(read_serial_log)
    mcp.tool()(monitor_serial)
    mcp.tool()(wait_for_pattern)
    logger.info("Registered tools: read_serial_log, monitor_serial, wait_for_pattern")
