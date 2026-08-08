#!/usr/bin/env python3
"""
ESP32 MCP Server — Minimal AI-to-ESP32 bridge.
Single file, 6 tools, no complex module hierarchy.

Tools:
  send_and_receive  — Send code to ESP32 REPL, read response
  send_and_expect   — Send code + verify expected output (active testing)
  profile           — ESP32 runtime performance (memory, flash, CPU, benchmark)
  upload_file       — Upload a local file to ESP32 filesystem (mpremote)
  reset_esp32       — Hard-reset via RTS (no physical button)
  read_serial       — Read recent serial output
  monitor_serial    — Monitor serial with keyword alerting + stop_pattern
  diagnose_errors   — Analyze log text for common ESP32 failures
"""

import sys, os, time, json, re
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
        ser = _open_ser(timeout=0.05)
        try:
            # Step 0: Flush any stale data in the input buffer first
            ser.reset_input_buffer()

            # Step 1: Ctrl-C to interrupt running program
            ser.write(b"\r\x03")
            ser.flush()
            time.sleep(0.2)

            # Step 2: Enter to wake REPL, then drain until we see >>>
            ser.write(b"\r\n")
            ser.flush()
            # Drain all output until REPL prompt appears (or timeout)
            drain_start = time.monotonic()
            drained = b""
            while (time.monotonic() - drain_start) < 2.0:
                chunk = ser.read(ser.in_waiting or 1)
                if chunk:
                    drained += chunk
                    if b">>>" in drained:
                        break
                time.sleep(0.02)

            # Step 3: Send the actual code
            payload = code.rstrip() + "\r\n"
            ser.write(payload.encode("utf-8", errors="replace"))
            ser.flush()
            # Step 4: Wait for ESP32 to process
            time.sleep(wait_ms / 1000.0)
            # Step 5: Read response (skip the echoed command + >>>)
            resp = _read_lines(ser, max_lines=80, timeout=4.0)
        finally:
            ser.close()
    except Exception as e:
        return json.dumps({"error": str(e), "available_ports": _find_port()})

    return f">>> {code[:200]}\n{resp if resp else '(no response)'}"


@mcp.tool()
def send_and_expect(code: str, expected_pattern: str, wait_ms: int = 500) -> str:
    """
    Send code to ESP32 and verify the response contains expected text.

    Like send_and_receive, but with built-in pass/fail validation.
    If `expected_pattern` (regex) is found in the response, returns OK.
    If NOT found, returns FAIL — which triggers AI to diagnose and fix.

    Use this for active verification. Examples:

      # Verify a frequency calculation is correct
      send_and_expect("print(piano.get_freq(1))", "294")

      # Verify LED state after command
      send_and_expect("print(leds.green.is_on)", "True")

      # Check that a button reads correctly
      send_and_expect("import machine; print(machine.Pin(34).value())", "1")

    Args:
        code: Python code to send to ESP32 REPL.
        expected_pattern: Regex pattern that should appear in response.
        wait_ms: Milliseconds to wait before reading (default 500).

    Returns:
        "OK: ..." if pattern found, "FAIL: ..." if not.
    """
    if not code:
        return "ERROR: code parameter is required."
    if not expected_pattern:
        return "ERROR: expected_pattern parameter is required."

    # Reuse the same REPL interaction logic as send_and_receive
    try:
        ser = _open_ser(timeout=0.05)
        try:
            ser.reset_input_buffer()
            ser.write(b"\r\x03"); ser.flush(); time.sleep(0.2)
            ser.write(b"\r\n"); ser.flush()
            # Drain to >>>
            drain_start = time.monotonic()
            drained = b""
            while (time.monotonic() - drain_start) < 2.0:
                chunk = ser.read(ser.in_waiting or 1)
                if chunk:
                    drained += chunk
                    if b">>>" in drained:
                        break
                time.sleep(0.02)
            # Send
            payload = code.rstrip() + "\r\n"
            ser.write(payload.encode("utf-8", errors="replace")); ser.flush()
            time.sleep(wait_ms / 1000.0)
            resp = _read_lines(ser, max_lines=80, timeout=4.0)
        finally:
            ser.close()
    except Exception as e:
        return json.dumps({"error": str(e), "available_ports": _find_port()})

    # Validate
    try:
        found = bool(re.search(expected_pattern, resp, re.IGNORECASE))
    except re.error:
        found = expected_pattern.lower() in resp.lower()

    if found:
        return f"OK: found '{expected_pattern}'\nResponse:\n{resp}"
    else:
        return (
            f"FAIL: expected '{expected_pattern}' but not found\n"
            f"Sent: {code[:200]}\n"
            f"Response:\n{resp if resp else '(no response)'}"
        )


@mcp.tool()
def profile(code: str = "") -> str:
    """
    Collect ESP32 runtime performance metrics.

    Reports: free heap memory, flash storage usage, CPU frequency,
    and optional code execution time. Use this to check if the
    ESP32 is running low on memory, to benchmark a snippet, or
    to verify system health after code changes.

    Args:
        code: Optional Python snippet to benchmark. If provided,
              the tool measures execution time in milliseconds.
              Leave empty for memory/storage snapshot only.

    Returns:
        Performance report with memory, storage, CPU, and timings.
    """
    try:
        ser = _open_ser(timeout=0.05)
        try:
            ser.reset_input_buffer()
            ser.write(b"\r\x03"); ser.flush(); time.sleep(0.2)
            ser.write(b"\r\n"); ser.flush()
            drain_start = time.monotonic()
            drained = b""
            while (time.monotonic() - drain_start) < 2.0:
                chunk = ser.read(ser.in_waiting or 1)
                if chunk:
                    drained += chunk
                    if b">>>" in drained:
                        break
                time.sleep(0.02)

            # Collect system stats
            stats_cmd = (
                "import gc, os, micropython, esp32\r\n"
                "gc.collect()\r\n"
                "free = gc.mem_free()\r\n"
                "alloc = gc.mem_alloc()\r\n"
                "total = free + alloc\r\n"
                "print(f'MEM:{free},{alloc},{total}')\r\n"
                "try:\r\n"
                "    s = os.statvfs('/')\r\n"
                "    bs,bf,bt = s[0],s[1]*s[0],s[2]*s[0]\r\n"
                "    print(f'FLASH:{bt},{bf},{bt-bf}')\r\n"
                "except:\r\n"
                "    print('FLASH:N/A')\r\n"
                "try:\r\n"
                "    f = esp32.raw_temperature()\r\n"
                "    print(f'TEMP:{f}F')\r\n"
                "except:\r\n"
                "    print('TEMP:N/A')\r\n"
                "try:\r\n"
                "    print(f'FREQ:{machine.freq()//1000000}MHz')\r\n"
                "except:\r\n"
                "    print('FREQ:N/A')\r\n"
                "try:\r\n"
                "    print(f'FLASH_SIZE:{esp32.flash_size()//1024//1024}MB')\r\n"
                "except:\r\n"
                "    print('FLASH_SIZE:N/A')\r\n"
            )
            ser.write(stats_cmd.encode()); ser.flush()
            time.sleep(2.0)
            stats_resp = _read_lines(ser, max_lines=30, timeout=4.0)

            bench_result = ""
            if code:
                ser.write(b"\r\n"); ser.flush(); time.sleep(0.2)
                bench_cmd = (
                    "import time\r\n"
                    "t0 = time.ticks_us()\r\n"
                    + code.rstrip() + "\r\n"
                    "t1 = time.ticks_us()\r\n"
                    "print(f'BENCH:{time.ticks_diff(t1,t0)}us')\r\n"
                )
                ser.write(bench_cmd.encode()); ser.flush()
                time.sleep(1.5)
                bench_result = _read_lines(ser, max_lines=30, timeout=4.0)
        finally:
            ser.close()
    except Exception as e:
        return json.dumps({"error": str(e), "available_ports": _find_port()})

    # Parse results
    report = []
    for line in stats_resp.split("\n"):
        line = line.strip()
        if line.startswith("MEM:"):
            parts = line[4:].split(",")
            if len(parts) == 3:
                free_kb = int(parts[0]) / 1024
                total_kb = int(parts[2]) / 1024
                pct = free_kb / total_kb * 100 if total_kb > 0 else 0
                report.append(f"  Heap: {free_kb:.0f}KB free / {total_kb:.0f}KB total ({pct:.0f}% available)")
        elif line.startswith("FLASH:"):
            parts = line[6:].split(",")
            if len(parts) == 3:
                total_kb = int(parts[0]) / 1024 if parts[0] != 'N/A' else 0
                free_kb = int(parts[2]) / 1024 if len(parts) > 2 and parts[2] != 'N/A' else 0
                report.append(f"  Flash: {free_kb:.0f}KB free / {total_kb:.0f}KB total")
        elif line.startswith("FREQ:"):
            report.append(f"  CPU: {line[5:]}")
        elif line.startswith("FLASH_SIZE:"):
            report.append(f"  Chip Flash: {line[11:]}")
        elif line.startswith("TEMP:"):
            report.append(f"  Temperature: {line[5:]}")

    for line in bench_result.split("\n"):
        line = line.strip()
        if line.startswith("BENCH:"):
            us = int(line[6:].replace("us", ""))
            if us >= 1000000:
                report.append(f"  Benchmark: {us/1000000:.2f}s")
            elif us >= 1000:
                report.append(f"  Benchmark: {us/1000:.1f}ms")
            else:
                report.append(f"  Benchmark: {us}µs")

    if not report:
        return f"Profile failed:\n{stats_resp}\n{bench_result}"

    header = "══ ESP32 Performance Profile ══"
    if code:
        header += f"\n  Code: {code[:80]}"
    return header + "\n" + "\n".join(report) + "\n"


@mcp.tool()
def upload_file(local_path: str, esp_path: str = "") -> str:
    """
    Upload a local file to the ESP32's internal filesystem.

    Uses mpremote (MicroPython remote tool) for reliable transfer.
    Works with any file type (.py, .json, .html, etc.).

    Args:
        local_path: Path to the local file, relative to PROJECT_PATH
                    or absolute. E.g. 'firmware/main.py' or 'D:/.../main.py'.
        esp_path: Target filename on ESP32. Defaults to same filename.

    Returns:
        Upload result: success with file size, or error detail.
    """
    import subprocess

    # Resolve local file
    f = Path(local_path)
    if not f.is_absolute():
        f = PROJECT / local_path
    if not f.exists():
        # Try searching common source dirs
        for d in [PROJECT, PROJECT / "firmware", PROJECT / "src"]:
            cand = d / Path(local_path).name
            if cand.exists():
                f = cand
                break
        else:
            return f"ERROR: File not found: {f}\nLooked in: {PROJECT}, {PROJECT}/firmware/"

    target = esp_path if esp_path else f"/{f.name}"
    size_kb = f.stat().st_size / 1024

    # Use mpremote for reliable upload (handles raw REPL properly)
    for attempt in range(3):
        r = subprocess.run(
            ["python", "-m", "mpremote", "connect", PORT, "fs", "cp",
             str(f), f":{target}"],
            capture_output=True, text=True, timeout=15
        )
        if r.returncode == 0:
            return f"Upload OK: {f.name} ({size_kb:.1f}KB) -> {target}"
        if "failed to access" in r.stderr:
            time.sleep(2)  # Port busy, wait and retry
            continue
        return f"Upload FAILED:\n{r.stderr}\n{r.stdout}"

    return f"Upload FAILED after 3 attempts: port {PORT} busy. Retry later."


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
def monitor_serial(duration: int = 15, keywords: str = "",
                   stop_pattern: str = "") -> str:
    """
    Continuously monitor ESP32 serial output, with optional early-stop.

    Reads serial output until `duration` seconds elapses OR a line
    matches `stop_pattern` (regex), whichever comes first.
    Set `duration=0` to monitor indefinitely (until stop_pattern matches).

    Lines containing `keywords` are flagged in the report header.
    If `keywords` is empty, defaults to common error terms (panic,
    error, exception, traceback, etc.) — so crashes are auto-flagged.

    Typical use:
      monitor_serial(duration=0, stop_pattern="录制停止")
      → watches forever, returns immediately when "录制停止" appears.

      monitor_serial(duration=30)
      → watches 30s, flags any errors. AI checks flagged lines to
        decide if it should fix+reset+resume monitoring.

    Args:
        duration: Max seconds to monitor. 0 = indefinite (until stop_pattern).
                  Default 15, max 600 when > 0.
        keywords: Comma-separated keywords to flag in report header.
        stop_pattern: Regex pattern. When any line matches, monitoring
                      stops immediately. Required when duration=0.

    Returns:
        Full output with flagged alerts at top, and stop reason
        ("timeout" or "pattern:<stop_pattern>").
    """
    if duration < 0:
        duration = 0
    if duration > 0:
        duration = min(duration, 600)
    kw = [k.strip().lower() for k in keywords.split(",") if k.strip()] if keywords else \
         ["panic", "error", "exception", "assert", "watchdog", "guru", "traceback"]

    stop_re = None
    if stop_pattern:
        try:
            stop_re = re.compile(stop_pattern, re.IGNORECASE)
        except re.error as e:
            return json.dumps({"error": f"Invalid stop_pattern regex: {e}"})

    if duration == 0 and stop_re is None:
        return json.dumps({
            "error": "duration=0 requires a stop_pattern to avoid infinite loop."
        })

    all_lines = []
    flagged = []
    stop_reason = "timeout"
    start = time.monotonic()

    try:
        ser = _open_ser(timeout=0.2)
        try:
            while duration == 0 or (time.monotonic() - start) < duration:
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
                            # Check stop pattern
                            if stop_re and stop_re.search(line):
                                stop_reason = f"pattern:{stop_pattern}"
                                break
                except (serial.SerialException, UnicodeDecodeError):
                    continue
        finally:
            ser.close()
    except Exception as e:
        return json.dumps({"error": str(e)})

    elapsed = time.monotonic() - start
    out = [f"=== Monitor {PORT} (stopped after {elapsed:.1f}s, {len(all_lines)} lines, reason={stop_reason}) ==="]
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

    # ── ANSI 颜色 ──
    BLU = "\033[94m"
    CYN = "\033[96m"
    BLD = "\033[1m"
    RST = "\033[0m"

    # ── 工具表数据 ──
    tools_info = [
        ("send_and_receive",  "发送代码到 ESP32 REPL 并读取返回"),
        ("send_and_expect",   "发送代码并验证返回值（主动测试）"),
        ("profile",           "ESP32 性能分析（内存、存储、CPU、代码基准测试）"),
        ("upload_file",       "上传本地文件到 ESP32 文件系统（mpremote）"),
        ("reset_esp32",       "硬件复位 ESP32（RTS 触发 EN 引脚）"),
        ("read_serial",       "读取 ESP32 当前串口输出"),
        ("monitor_serial",    "持续监控串口，支持关键词告警 + 模式触发停止"),
        ("diagnose_errors",   "分析日志中的 12 种常见 ESP32 错误"),
    ]

    col1_w = 20
    col2_w = 56
    inner_w = col1_w + col2_w + 3  # 78

    # ── 标题框 ──
    title = f"{BLD}数字钢琴 v4.0{RST}"
    title_visible = len("数字钢琴 v4.0")  # 中文 6 字符 + v4.0 4 字符 = 10 可视宽度（中文每个占 2）→ 6*2+4=16
    pad_total = inner_w - 16
    pad_l = pad_total // 2
    pad_r = pad_total - pad_l

    print(f"\n{BLU}╔{'═' * inner_w}╗{RST}", file=sys.stderr)
    print(f"{BLU}║{' ' * pad_l}{BLD}数字钢琴 v4.0{RST}{BLU}{' ' * pad_r}║{RST}", file=sys.stderr)
    print(f"{BLU}╚{'═' * inner_w}╝{RST}", file=sys.stderr)

    # ── 工具表 ──
    header = f"{BLD}  {'工具':<{col1_w}}   {'功能说明':<{col2_w}}{RST}"
    print(f"\n{BLU}╔{'═' * inner_w}╗{RST}", file=sys.stderr)
    print(f"{BLU}║{header}{BLU}║{RST}", file=sys.stderr)
    print(f"{BLU}╠{'═' * inner_w}╣{RST}", file=sys.stderr)
    for name, desc in tools_info:
        row = f"  {CYN}{name:<{col1_w}}{RST} │ {desc:<{col2_w}}"
        print(f"{BLU}║{row}{BLU}║{RST}", file=sys.stderr)
    print(f"{BLU}╚{'═' * inner_w}╝{RST}", file=sys.stderr)

    print(f"\n  Port: {PORT}  |  Baud: {BAUD}  |  Project: {PROJECT}", file=sys.stderr)
    print(f"", file=sys.stderr)

    mcp.run(transport="stdio")
