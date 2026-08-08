"""
Serial port communication utilities for ESP32-Auto-Pilot.

Provides safe, timeout-aware serial I/O with context-manager support.
Handles DTR/RTS toggling for ESP32 hardware reset / bootloader entry.
"""

import time
import re
from contextlib import contextmanager
from typing import Optional, Generator

import serial
import serial.tools.list_ports

from .log_utils import get_logger

logger = get_logger(__name__)


def list_available_ports() -> list[str]:
    """
    List all available serial port device names.

    Returns:
        List of port device names (e.g., ['COM3', '/dev/ttyUSB0']).
    """
    ports = serial.tools.list_ports.comports()
    return [p.device for p in ports]


def describe_ports() -> str:
    """
    Return a human-readable description of all available serial ports.

    Returns:
        Multi-line string listing each port with its description and HWID.
    """
    ports = serial.tools.list_ports.comports()
    if not ports:
        return "No serial ports detected."
    lines = []
    for p in ports:
        vid_part = f"{p.vid:04X}" if p.vid else "????"
        pid_part = f"{p.pid:04X}" if p.pid else "????"
        sn_part = p.serial_number or "N/A"
        lines.append(
            f"  {p.device} — {p.description} "
            f"(VID:PID={vid_part}:{pid_part}, SN={sn_part})"
        )
    return "\n".join(lines)


@contextmanager
def open_serial(
    port: str,
    baud: int = 115200,
    timeout: float = 1.0,
    write_timeout: float = 1.0,
    clear_input: bool = False,
) -> Generator[serial.Serial, None, None]:
    """
    Context manager for safe serial port open/close.

    Usage:
        with open_serial('/dev/ttyUSB0', 115200) as ser:
            data = ser.read(100)

    Args:
        port: Serial port device name (e.g., 'COM3', '/dev/ttyUSB0').
        baud: Baud rate (default 115200).
        timeout: Read timeout in seconds.
        write_timeout: Write timeout in seconds.
        clear_input: If True, discard any buffered input before yielding.
                     Default False — preserves ESP32 responses from prior commands.

    Yields:
        An open pyserial Serial instance.

    Raises:
        serial.SerialException: If the port cannot be opened.
    """
    ser = None
    try:
        logger.debug("Opening serial port %s @ %d baud", port, baud)
        ser = serial.Serial(
            port=port,
            baudrate=baud,
            timeout=timeout,
            write_timeout=write_timeout,
        )
        # Always clear the output buffer (safety — stale outgoing data)
        ser.reset_output_buffer()
        # Only clear input buffer when explicitly requested, so that
        # ESP32 responses from prior send_serial_input calls are preserved.
        if clear_input:
            ser.reset_input_buffer()
        yield ser
    except serial.SerialException:
        logger.exception("Failed to open serial port: %s", port)
        raise
    finally:
        if ser is not None and ser.is_open:
            try:
                ser.close()
                logger.debug("Closed serial port %s", port)
            except Exception:
                logger.warning("Error closing serial port %s", port, exc_info=True)


class SerialContext:
    """
    Reusable serial port context with explicit open/close.

    Use when you need to keep a port open across multiple operations
    without nesting context managers.
    """

    def __init__(self, port: str, baud: int = 115200, timeout: float = 1.0):
        self.port = port
        self.baud = baud
        self.timeout = timeout
        self._serial: Optional[serial.Serial] = None

    def open(self) -> serial.Serial:
        """Open the serial port and return the Serial instance."""
        if self._serial is not None and self._serial.is_open:
            return self._serial
        self._serial = serial.Serial(
            port=self.port,
            baudrate=self.baud,
            timeout=self.timeout,
        )
        self._serial.reset_output_buffer()
        # NOTE: Do NOT reset input buffer — preserve data from prior sends
        logger.debug("SerialContext opened %s", self.port)
        return self._serial

    def close(self) -> None:
        """Close the serial port if open."""
        if self._serial is not None and self._serial.is_open:
            self._serial.close()
            logger.debug("SerialContext closed %s", self.port)
        self._serial = None

    @property
    def is_open(self) -> bool:
        return self._serial is not None and self._serial.is_open

    def __enter__(self):
        self.open()
        return self._serial

    def __exit__(self, *args):
        self.close()


def read_serial_lines(
    ser: serial.Serial,
    max_lines: int = 100,
    timeout: float = 5.0,
) -> str:
    """
    Read up to max_lines from the serial port within the given timeout.

    Args:
        ser: An open pyserial Serial instance.
        max_lines: Maximum number of lines to accumulate.
        timeout: Maximum time (seconds) to wait for data.

    Returns:
        The accumulated text read from the serial port.
    """
    lines: list[str] = []
    start = time.monotonic()
    original_timeout = ser.timeout
    ser.timeout = 0.1  # Short timeout for responsive reading

    try:
        while len(lines) < max_lines and (time.monotonic() - start) < timeout:
            try:
                raw = ser.readline()
                if raw:
                    decoded = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    if decoded:
                        lines.append(decoded)
                else:
                    # No data available in this short window; keep waiting
                    pass
            except serial.SerialException:
                logger.warning("Serial read error during read_serial_lines")
                break
            except UnicodeDecodeError:
                # Discard undecodable bytes
                continue
    finally:
        ser.timeout = original_timeout

    return "\n".join(lines)


def send_serial_data(
    ser: serial.Serial,
    data: str,
    append_newline: bool = True,
    encoding: str = "utf-8",
) -> int:
    """
    Send a string to the serial port.

    Args:
        ser: An open pyserial Serial instance.
        data: String data to send.
        append_newline: If True, append '\\r\\n' after the data (like pressing Enter).
        encoding: Character encoding for the bytes conversion.

    Returns:
        Number of bytes written.
    """
    payload = data
    if append_newline:
        payload += "\r\n"

    encoded = payload.encode(encoding, errors="replace")
    written = ser.write(encoded)
    ser.flush()
    logger.debug("Sent %d bytes to serial: %r", written, payload[:80])
    return written


def toggle_dtr_rts(
    port: str,
    dtr_state: bool = False,
    rts_state: bool = False,
    toggle_duration: float = 0.1,
) -> bool:
    """
    Toggle DTR and/or RTS lines on the serial port.

    This is used to:
    - Pull EN low (DTR) → hardware reset ESP32
    - Pull GPIO0 low (RTS) → enter bootloader mode

    IMPORTANT: Opens and closes the port — make sure no other process
    has the port open when calling this function.

    Args:
        port: Serial port device name.
        dtr_state: Target state for DTR line (False=assert/low, True=release/high).
        rts_state: Target state for RTS line.
        toggle_duration: Duration (seconds) to hold the asserted state.

    Returns:
        True if successful, False on error.
    """
    try:
        ser = serial.Serial(port=port, baudrate=115200, timeout=1.0)
        ser.dtr = dtr_state
        ser.rts = rts_state
        time.sleep(toggle_duration)
        ser.dtr = True   # Release DTR
        ser.rts = True   # Release RTS
        ser.close()
        logger.debug(
            "Toggled DTR=%s RTS=%s on %s (%.0fms)",
            dtr_state, rts_state, port, toggle_duration * 1000,
        )
        return True
    except serial.SerialException:
        logger.exception("Failed to toggle DTR/RTS on %s", port)
        return False
    except Exception:
        logger.exception("Unexpected error toggling DTR/RTS on %s", port)
        return False


def search_pattern_in_buffer(
    buffer_text: str,
    pattern: str,
) -> tuple[bool, str]:
    """
    Search for a regex pattern in a text buffer.

    Args:
        buffer_text: The text to search within.
        pattern: A regex pattern string.

    Returns:
        Tuple of (found: bool, context: str). Context is the matching line
        plus surrounding lines if found, otherwise the last few lines of buffer.
    """
    try:
        compiled = re.compile(pattern, re.IGNORECASE | re.MULTILINE)
    except re.error as e:
        logger.error("Invalid regex pattern '%s': %s", pattern, e)
        return False, f"Invalid regex pattern: {e}"

    match = compiled.search(buffer_text)
    if match:
        # Extract context: the matched line
        lines = buffer_text.split("\n")
        for i, line in enumerate(lines):
            if compiled.search(line):
                start_ctx = max(0, i - 2)
                end_ctx = min(len(lines), i + 3)
                context = "\n".join(lines[start_ctx:end_ctx])
                return True, context
        return True, match.group(0)  # Fallback

    # Not found — return tail of buffer as context
    tail_lines = buffer_text.split("\n")[-10:]
    return False, "\n".join(tail_lines)
