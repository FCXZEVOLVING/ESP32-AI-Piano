#!/usr/bin/env python3
"""
ESP32 MCP Server — Minimal AI-to-ESP32 bridge.
Single file, 6 tools, no complex module hierarchy.

Tools:
  send_and_receive  — Send code to ESP32 REPL, read response
  upload_file       — Upload a local file to ESP32 filesystem
  reset_esp32       — Hard-reset via RTS (no physical button)
  read_serial       — Read recent serial output
  monitor_serial    — Monitor serial with keyword alerting
  diagnose_errors   — Analyze log text for common ESP32 failures
"""

import sys, os, time, json, re, base64, asyncio
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"), override=False)
load_dotenv(".env", override=False)

# ── Config ──────────────────────────────────────────────────────────
PORT   = os.getenv("ESP_PORT", "COM3")
BAUD   = int(os.getenv("ESP_BAUD", "115200"))
PROJECT = Path(os.getenv("PROJECT_PATH", Path(__file__).resolve().parent.parent))

# ── Fix: local mcp/ dir must not shadow the installed mcp SDK ───────
_script_dir = os.path.dirname(os.path.abspath(__file__))
_parent_dir = os.path.dirname(_script_dir)
_saved_path = list(sys.path)
sys.path = [p for p in sys.path if os.path.abspath(p) not in
            (os.path.abspath(_script_dir), os.path.abspath(_parent_dir))]
from mcp.server.mcpserver import MCPServer
sys.path = _saved_path
sys.path.insert(0, _script_dir)

import serial
import serial.tools.list_ports

mcp = MCPServer("ESP32-Tools")

# ══════════════════════════════════════════════════════════════════════
#  Serial helpers
# ══════════════════════════════════════════════════════════════════════

def _open_ser(timeout=1.0):
    ser = serial.Serial(port=PORT, baudrate=BAUD, timeout=timeout, write_timeout=1.0)
    ser.reset_output_buffer()
    return ser

def _read_lines(ser, max_lines=100, timeout=5.0):
    lines = []
    start = time.monotonic()
    ser.timeout = 0.15
    while len(lines) < max_lines and (time.monotonic() - start) < timeout:
        try:
            raw = ser.readline()
            if raw:
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if line:
                    lines.append(line)
        except (serial.SerialException, UnicodeDecodeError):
            continue
    return "\n".join(lines)

def _rts_reset():
    """Hard-reset ESP32 to normal boot (GPIO0=HIGH, boots from flash).

    Sequence verified on CP2102N auto-download circuit:
    - DTR controls GPIO0: DTR=False → GPIO0=HIGH (normal boot)
    - RTS controls EN:    RTS=True → EN=LOW (reset), RTS=False → released
    """
    try:
        s = serial.Serial(port=PORT, baudrate=BAUD, timeout=1.0)
        s.dtr = False   # GPIO0 = HIGH → boot from flash
        s.rts = True    # EN = LOW → chip enters reset
        time.sleep(0.12)
        s.rts = False   # EN = HIGH → chip boots from flash!
        time.sleep(0.10)
        s.close()
        return True
    except Exception:
        return False

def _find_port():
    ports = [p.device for p in serial.tools.list_ports.comports()]
    return ", ".join(ports) if ports else "(none detected)"

# ══════════════════════════════════════════════════════════════════════
#  Tools
# ══════════════════════════════════════════════════════════════════════

@mcp.tool()
def send_and_receive(code: str, wait_ms: int = 500) -> str:
    """
    Send Python code to ESP32 MicroPython REPL and return the response.

    Opens the serial port, sends `code` to the ESP32, waits `wait_ms`
    milliseconds, then reads and returns whatever the ESP32 printed back.
    Use this as the primary tool for interacting with the ESP32.

    Args:
        code: Python code to execute on the ESP32. Can be multi-line
              (use \\n or triple-quotes for multiple statements).
        wait_ms: Milliseconds to wait before reading (default 500).

    Returns:
        The ESP32's serial response (print output, errors, REPL prompt).
    """
    if not code:
        return "ERROR: code parameter is required."

    try:
        ser = _open_ser(timeout=0.3)
        try:
            # Step 0: Send Ctrl-C to interrupt any running program,
            # then Enter to wake up REPL and get a fresh >>> prompt
            ser.write(b"\r\x03\r\n")
            ser.flush()
            time.sleep(0.3)

            # Step 1: Send the actual code
            payload = code.rstrip() + "\r\n"
            ser.write(payload.encode("utf-8", errors="replace"))
            ser.flush()
            # Step 2: Wait for ESP32 to process
            time.sleep(wait_ms / 1000.0)
            # Step 3: Read response
            resp = _read_lines(ser, max_lines=80, timeout=4.0)
        finally:
            ser.close()
    except Exception as e:
        return json.dumps({"error": str(e), "available_ports": _find_port()})

    return f">>> {code[:200]}\n{resp if resp else '(no response)'}"


@mcp.tool()
def upload_file(local_path: str, esp_path: str = "") -> str:
    """
    Upload a local file to the ESP32's internal filesystem.

    Reads the file from the project, base64-encodes it to avoid
    quoting issues, and sends it to the ESP32 REPL to decode and write.
    Works with any file type (.py, .json, .html, etc.).

    Args:
        local_path: Path to the local file, relative to project root.
        esp_path: Target path on ESP32. Defaults to same filename (e.g. 'main.py').

    Returns:
        Upload result and any ESP32 output.
    """
    # Resolve local file
    f = Path(local_path)
    if not f.is_absolute():
        f = PROJECT / local_path
    if not f.exists():
        return f"ERROR: File not found: {f}"

    target = esp_path if esp_path else f"/{f.name}"

    try:
        content = f.read_bytes()
        b64 = base64.b64encode(content).decode("ascii")
        size_kb = len(content) / 1024

        # Build the write command using base64 to avoid all quoting issues
        cmd = (
            f"import ubinascii\r\n"
            f"with open('{target}', 'wb') as f:\r\n"
            f"    f.write(ubinascii.a2b_base64('{b64}'))\r\n"
            f"print('OK {len(content)} bytes -> {target}')\r\n"
        )
    except Exception as e:
        return f"ERROR reading file: {e}"

    try:
        ser = _open_ser(timeout=0.3)
        try:
            ser.write(cmd.encode("utf-8", errors="replace"))
            ser.flush()
            time.sleep(1.5)  # Wait for ESP32 to process the write
            resp = _read_lines(ser, max_lines=20, timeout=4.0)
        finally:
            ser.close()
    except Exception as e:
        return json.dumps({"error": str(e), "available_ports": _find_port()})

    return (
        f"Upload: {f.name} ({size_kb:.1f}KB) -> {target}\n"
        f"ESP32 response:\n{resp if resp else '(no response)'}"
    )


@mcp.tool()
def reset_esp32() -> str:
    """
    Hard-reset the ESP32 by toggling the RTS line.

    RTS=True → EN pin pulled LOW → chip enters reset.
    RTS=False → EN released → chip boots.
    This is equivalent to pressing the physical RST button.
    After reset, wait 3-5 seconds before reading serial output.

    Returns:
        JSON with reset status.
    """
    ok = _rts_reset()
    if ok:
        return json.dumps({
            "status": "ok",
            "method": "RTS toggle (esptool-compatible)",
            "port": PORT,
            "note": "ESP32 is rebooting. Wait 3-5 seconds before reading serial."
        })
    else:
        return json.dumps({
            "status": "error",
            "port": PORT,
            "error": f"Cannot access {PORT}. Is another program using it?",
            "available_ports": _find_port()
        })


@mcp.tool()
def read_serial(timeout: int = 5) -> str:
    """
    Read whatever the ESP32 is currently outputting on the serial port.

    Opens the port, reads available data for up to `timeout` seconds,
    and returns it as text. Use this after reset_esp32() to see boot
    messages, or anytime to check what the ESP32 is doing.

    Args:
        timeout: Max seconds to wait for data (default 5).

    Returns:
        The serial output text, or an error if the port is unavailable.
    """
    try:
        ser = _open_ser(timeout=0.2)
        try:
            text = _read_lines(ser, max_lines=200, timeout=timeout)
        finally:
            ser.close()
    except Exception as e:
        return json.dumps({
            "error": str(e),
            "port": PORT,
            "available_ports": _find_port()
        })

    if not text:
        return f"(No data from {PORT} in {timeout}s)"
    return text


@mcp.tool()
def monitor_serial(duration: int = 15, keywords: str = "") -> str:
    """
    Continuously monitor ESP32 serial output for a period of time.

    Reads all output for `duration` seconds. Lines containing
    `keywords` (comma-separated, e.g. 'panic,error,exception')
    are flagged in the report. If no keywords provided, defaults
    to detecting common error terms.

    Args:
        duration: How many seconds to monitor (default 15, max 120).
        keywords: Comma-separated error keywords to flag.

    Returns:
        Full output text with flagged lines at the top.
    """
    duration = max(1, min(duration, 120))
    kw = [k.strip().lower() for k in keywords.split(",") if k.strip()] if keywords else \
         ["panic", "error", "exception", "assert", "watchdog", "guru", "traceback"]

    try:
        ser = _open_ser(timeout=0.2)
        try:
            all_lines = []
            flagged = []
            start = time.monotonic()
            while (time.monotonic() - start) < duration:
                try:
                    raw = ser.readline()
                    if raw:
                        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        if line:
                            all_lines.append(line)
                            low = line.lower()
                            for k in kw:
                                if k in low:
                                    flagged.append(f"  [{k.upper()}] {line[:200]}")
                                    break
                except (serial.SerialException, UnicodeDecodeError):
                    continue
        finally:
            ser.close()
    except Exception as e:
        return json.dumps({"error": str(e)})

    out = [f"=== Monitor {PORT} ({duration}s, {len(all_lines)} lines) ==="]
    if flagged:
        out.append(f"--- {len(flagged)} ALERTS ---")
        out.extend(flagged[:30])
    out.append("--- Full Output ---")
    out.append("\n".join(all_lines))
    return "\n".join(out)


@mcp.tool()
def diagnose_errors(log_text: str) -> str:
    """
    Scan serial log text for common ESP32 error patterns.

    Detects: kernel panic, assertion failure, invalid GPIO, out of
    memory, WiFi failure, I2C/SPI timeout, watchdog reset, boot loop,
    stack overflow, and brownout.

    Each finding includes a description of the problem and actionable
    fix suggestions. Feed this any serial output that looks suspicious.

    Args:
        log_text: The log content to analyze (plain text, multi-line OK).

    Returns:
        JSON with issues found, severity, descriptions, and fix tips.
    """
    if not log_text or not log_text.strip():
        return json.dumps({"issues_found": 0, "message": "No log text provided."})

    PATTERNS = [
        ("panic",      r"Guru Meditation|Core\s+\d+\s+panic'ed|Panic\b", "critical",
         "Kernel panic — the CPU has crashed.",
         "Check the stack trace PC address. Common: null pointer, divide by zero, stack overflow."),
        ("assert",     r"assert(?:ion)?\s*(?:failed)?:", "critical",
         "Assertion failure — a condition the code assumed impossible was violated.",
         "The assert message tells you the exact file/line. Fix the root cause."),
        ("gpio_error", r"GPIO\s*(?:number\s*)?invalid|gpio_num\s*error", "error",
         "Invalid GPIO pin used.",
         "ESP32-D0WD: GPIO6-11 are reserved for Flash. GPIO34+ are input-only."),
        ("out_of_mem", r"out\s*of\s*memory|MemoryError|heap\s*exhausted|malloc.*failed", "error",
         "ESP32 ran out of heap memory.",
         "Reduce buffer sizes, check for memory leaks, use gc.collect()."),
        ("wifi_error", r"WiFi.*(?:fail|error|disconnect|timeout)|wifi:.*(?:error|fail)", "error",
         "WiFi connection failure.",
         "Check SSID/password, signal strength. ESP32 only supports 2.4GHz."),
        ("i2c_error",  r"I2C.*(?:timeout|error|fail|NACK)", "error",
         "I2C bus communication failed.",
         "Check SDA/SCL wiring, pull-up resistors, device address (i2c.scan())."),
        ("spi_error",  r"SPI.*(?:timeout|error|fail)", "error",
         "SPI bus communication failed.",
         "Verify MOSI/MISO/SCLK/CS pins and SPI mode settings."),
        ("watchdog",   r"Task\s*watchdog|TWDT|task_wdt|watchdog\s*timeout", "critical",
         "Task watchdog timeout — a task was blocked too long. ESP32 will reset.",
         "Add yields in long loops, move blocking ops to separate tasks."),
        ("boot_loop",  r"rst:(?:0x[0-9a-fA-F]+)\s*\(.*boot|boot\s*loop|repeating\s*reset", "critical",
         "Repeated resets / boot loop.",
         "Check strapping pins: GPIO12 must be LOW, GPIO15 HIGH, GPIO0 HIGH at boot."),
        ("stack_ovf",  r"stack\s*overflow", "critical",
         "Stack overflow — task stack corrupted adjacent memory.",
         "Increase task stack size, reduce local variables, avoid deep recursion."),
        ("brownout",   r"brown.?out|under.?voltage", "error",
         "Voltage drop detected — power supply unstable.",
         "Check USB cable and power supply. ESP32 needs stable 3.3V, >=500mA."),
    ]

    issues = []
    for pid, regex, sev, desc, fix in PATTERNS:
        for m in re.finditer(regex, log_text, re.IGNORECASE):
            line_num = log_text[:m.start()].count("\n") + 1
            issues.append({
                "type": pid, "severity": sev, "line": line_num,
                "matched": m.group(0)[:150],
                "description": desc, "fix": fix
            })

    issues.sort(key=lambda x: {"critical": 0, "error": 1}.get(x["severity"], 2))

    # Deduplicate
    seen, unique = set(), []
    for i in issues:
        key = (i["type"], i["line"])
        if key not in seen:
            seen.add(key)
            unique.append(i)

    return json.dumps({
        "analyzed": True,
        "lines_scanned": log_text.count("\n") + 1,
        "issues_found": len(unique),
        "critical": sum(1 for i in unique if i["severity"] == "critical"),
        "errors": sum(1 for i in unique if i["severity"] == "error"),
        "issues": unique
    }, indent=2, ensure_ascii=False)


# ══════════════════════════════════════════════════════════════════════
#  Entry point
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print(f"ESP32-Tools MCP Server starting...", file=sys.stderr)
    print(f"  Port: {PORT}  |  Baud: {BAUD}  |  Project: {PROJECT}", file=sys.stderr)
    print(f"  Tools: 6 (send_and_receive, upload_file, reset_esp32, "
          f"read_serial, monitor_serial, diagnose_errors)", file=sys.stderr)
    mcp.run(transport="stdio")
