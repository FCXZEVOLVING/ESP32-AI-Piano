"""
Error diagnosis tool — analyzes ESP32 serial logs for known failure patterns.

This is the "brain" that reads crash logs and tells the AI what went wrong
and how to fix it. Supports both ESP-IDF and MicroPython error formats.
"""

import json
import re
from typing import Optional

from utils.log_utils import get_logger

logger = get_logger(__name__)

# ── Error pattern definitions ──────────────────────────────────────
# Each pattern has: regex, problem_type, severity, description, fix_suggestion

ERROR_PATTERNS = [
    {
        "id": "panic",
        "regex": r"Guru Meditation Error|Core\s+\d+\s+panic|Panic\b",
        "problem_type": "Kernel Panic / Guru Meditation",
        "severity": "critical",
        "description": (
            "The ESP32 has encountered a fatal error and crashed. "
            "This is the most serious type of error — the CPU has halted."
        ),
        "fix_suggestion": (
            "1. Check the stack trace for the offending function.\n"
            "2. Common causes: null pointer dereference, divide by zero, "
            "stack overflow, illegal instruction.\n"
            "3. Look for the 'PC:' (Program Counter) address in the log "
            "to identify the crash location.\n"
            "4. Use 'addr2line' or ESP-IDF's exception decoder to map "
            "the PC address to source code.\n"
            "5. If in MicroPython: check for C module bugs or memory corruption."
        ),
    },
    {
        "id": "assert",
        "regex": r"assert(?:ion)?\s*(?:failed)?:?\s*",
        "problem_type": "Assertion Failure",
        "severity": "critical",
        "description": (
            "An assertion in the firmware has failed, indicating a condition "
            "that the programmer assumed impossible."
        ),
        "fix_suggestion": (
            "1. The assert message/file/line tells you the exact condition.\n"
            "2. Trace back through the code to understand why the assumption was violated.\n"
            "3. Fix the root cause rather than removing the assert."
        ),
    },
    {
        "id": "gpio_error",
        "regex": r"GPIO\s*(?:number\s*)?(?:is\s*)?invalid|gpio_num\s*error|GPIO\s*\d+\s*(?:is\s*)?invalid",
        "problem_type": "Invalid GPIO Configuration",
        "severity": "error",
        "description": (
            "The code attempted to use a GPIO pin that is invalid or "
            "unavailable on this ESP32 variant."
        ),
        "fix_suggestion": (
            "1. ESP32-D0WD has GPIO0-GPIO39 (some reserved).\n"
            "2. GPIO6-11 are reserved for internal SPI Flash — they are NOT usable.\n"
            "3. GPIO34-39 are input-only (no output, no pull-up/down).\n"
            "4. GPIO20 is not exposed on ESP32-D0WD.\n"
            "5. Check the hardware manual §3.1 for the full GPIO mapping."
        ),
    },
    {
        "id": "out_of_memory",
        "regex": r"out\s*of\s*memory|MemoryError|memory\s*allocation\s*failed|heap\s*exhausted|malloc.*failed",
        "problem_type": "Out of Memory",
        "severity": "error",
        "description": (
            "The ESP32 has run out of available heap memory. "
            "ESP32 has ~520KB SRAM, shared between code, data, and heap."
        ),
        "fix_suggestion": (
            "1. Check for memory leaks — objects not being freed.\n"
            "2. Reduce buffer sizes or use streaming instead of in-memory buffers.\n"
            "3. Use gc.collect() (MicroPython) to force garbage collection.\n"
            "4. Monitor free heap: esp32.heap_caps_get_free_size() or gc.mem_free().\n"
            "5. Consider using PSRAM (if available) for large buffers.\n"
            "6. Check for circular references preventing GC."
        ),
    },
    {
        "id": "wifi_error",
        "regex": r"WiFi.*(?:fail|error|disconnect|timeout|not\s*connected)|wifi:.*(?:error|fail)|WIFI_REASON",
        "problem_type": "WiFi Connection Failure",
        "severity": "error",
        "description": (
            "The ESP32 failed to connect to a WiFi network or lost its connection."
        ),
        "fix_suggestion": (
            "1. Verify the SSID and password are correct.\n"
            "2. Check signal strength — ESP32 may be out of range.\n"
            "3. WiFi uses ADC2 — do NOT use ADC2 pins when WiFi is active.\n"
            "4. Ensure the WiFi router is 2.4GHz (ESP32 does NOT support 5GHz).\n"
            "5. Check for IP address conflicts.\n"
            "6. Add reconnection logic with exponential backoff."
        ),
    },
    {
        "id": "i2c_error",
        "regex": r"I2C.*(?:timeout|error|fail|NACK|bus\s*error)|i2c:.*(?:timeout|error)",
        "problem_type": "I²C Communication Error",
        "severity": "error",
        "description": (
            "I²C bus communication has failed — device not responding or bus stuck."
        ),
        "fix_suggestion": (
            "1. Check wiring: SDA (GPIO16) and SCL (GPIO17) connections.\n"
            "2. Verify the device address with i2c.scan().\n"
            "3. MPU6050 address is 0x68 (AD0=GND) or 0x69 (AD0=VCC).\n"
            "4. Check pull-up resistors (R7, R8 = 10kΩ on this board).\n"
            "5. Reduce I²C frequency (100kHz instead of 400kHz).\n"
            "6. Ensure the device is powered (3.3V, not 5V)."
        ),
    },
    {
        "id": "spi_error",
        "regex": r"SPI.*(?:timeout|error|fail|bus\s*error)|spi:.*(?:timeout|error)",
        "problem_type": "SPI Communication Error",
        "severity": "error",
        "description": (
            "SPI bus communication has failed."
        ),
        "fix_suggestion": (
            "1. Verify MOSI, MISO, SCLK, and CS pin assignments.\n"
            "2. Check that the SPI mode (CPOL/CPHA) matches the device.\n"
            "3. Reduce SPI clock speed — start low and increase gradually.\n"
            "4. Ensure CS pin is properly managed (active low).\n"
            "5. Check for pin conflicts with Strapping pins (GPIO12, GPIO15)."
        ),
    },
    {
        "id": "watchdog",
        "regex": r"Task\s*watchdog|TWDT|task_wdt|watchdog\s*timeout|WDT\s*reset",
        "problem_type": "Task Watchdog Timeout",
        "severity": "critical",
        "description": (
            "A task has been blocked or stuck for too long, triggering the "
            "hardware watchdog timer. The ESP32 will reset."
        ),
        "fix_suggestion": (
            "1. Identify the stuck task from the log message.\n"
            "2. Avoid long-running operations in main loop without yielding.\n"
            "3. Use time.sleep_ms(10) or yield in long loops to feed the watchdog.\n"
            "4. Move blocking operations (long I²C reads, WiFi scans) to a separate task.\n"
            "5. Increase task stack size if the crash is a stack overflow.\n"
            "6. Check for infinite loops or deadlocks."
        ),
    },
    {
        "id": "boot_loop",
        "regex": r"rst:(?:0x[0-9a-fA-F]+)\s*\(.*boot|ets\s+\w+\s+\d+|repeating\s*reset|boot\s*loop",
        "problem_type": "Boot Loop / Repeated Reset",
        "severity": "critical",
        "description": (
            "The ESP32 is repeatedly resetting — boot loop detected. "
            "The chip never reaches user code execution."
        ),
        "fix_suggestion": (
            "1. Check Strapping pin states at boot:\n"
            "   - GPIO12 (MTDI): MUST be LOW (selects 3.3V Flash voltage)\n"
            "   - GPIO15 (MTDO): MUST be HIGH (enables normal boot log)\n"
            "   - GPIO0: MUST be HIGH (LOW = download mode)\n"
            "2. Check power supply stability (3.3V must be clean).\n"
            "3. Flash may be corrupted — reflash the firmware.\n"
            "4. Check for short circuits on GPIO pins.\n"
            "5. Verify the firmware is built for ESP32 (not ESP32-S2/S3/C3)."
        ),
    },
    {
        "id": "stack_overflow",
        "regex": r"stack\s*overflow|Stack\s*overflow|overflow.*stack",
        "problem_type": "Stack Overflow",
        "severity": "critical",
        "description": (
            "A task's stack has overflowed, corrupting adjacent memory. "
            "This often causes bizarre, hard-to-debug crashes."
        ),
        "fix_suggestion": (
            "1. Increase the task stack size (xTaskCreate parameter).\n"
            "2. Reduce local variable sizes (move large arrays to heap).\n"
            "3. Avoid deep recursion.\n"
            "4. Use FreeRTOS uxTaskGetStackHighWaterMark() to monitor usage.\n"
            "5. Check for recursive function calls without exit condition."
        ),
    },
    {
        "id": "brownout",
        "regex": r"brown\s*out|BOD\s*reset|brownout|under.?voltage",
        "problem_type": "Brownout / Power Failure",
        "severity": "error",
        "description": (
            "The ESP32 detected a voltage drop below the brownout threshold "
            "and reset to prevent unreliable operation."
        ),
        "fix_suggestion": (
            "1. Check power supply — ESP32 needs stable 3.3V, ≥500mA.\n"
            "2. USB ports may not supply enough current — use a powered hub.\n"
            "3. Check for high-current peripherals (motors, servos) on same supply.\n"
            "4. Add bulk capacitance (100µF+) on the power rail.\n"
            "5. The MX620B motor driver draws from BAT — motor stall can sag the supply."
        ),
    },
    {
        "id": "invalid_pin_mode",
        "regex": r"pin.*(?:cannot|can't|invalid|not\s*allowed).*(?:output|input|mode)",
        "problem_type": "Invalid Pin Mode",
        "severity": "error",
        "description": (
            "A GPIO pin was configured in an unsupported mode. "
            "Most commonly: setting GPIO34-39 as output."
        ),
        "fix_suggestion": (
            "1. GPIO34-39 are INPUT ONLY — they cannot be set as output or PWM.\n"
            "2. GPIO34/35 on this board are KEY1/KEY2 (only use Pin.IN).\n"
            "3. GPIO6-11 are reserved — do not use them at all.\n"
            "4. Check the hardware manual §3.1 for the full GPIO capability table."
        ),
    },
]


def diagnose_errors(log_text: str) -> str:
    """
    Analyze ESP32 serial log text and diagnose known error patterns.

    This tool scans log output for common ESP32 failure modes including
    kernel panics, assertion failures, GPIO errors, memory exhaustion,
    WiFi/I²C/SPI timeouts, watchdog resets, boot loops, and more.

    For each detected issue, it returns:
    - The problem type and severity
    - A description of what went wrong
    - Specific, actionable fix suggestions

    Args:
        log_text: The serial log output text to analyze. Can be multi-line.

    Returns:
        JSON diagnostic report with detected issues, severity levels,
        descriptions, and fix suggestions for each problem found.
    """
    if not log_text or not log_text.strip():
        return json.dumps({
            "analyzed": True,
            "total_lines": 0,
            "issues_found": 0,
            "message": "No log text provided for analysis.",
            "issues": [],
        }, indent=2, ensure_ascii=False)

    lines = log_text.strip().split("\n")
    issues_found: list[dict] = []

    for pattern_def in ERROR_PATTERNS:
        try:
            compiled = re.compile(pattern_def["regex"], re.IGNORECASE | re.MULTILINE)
            matches = list(compiled.finditer(log_text))
        except re.error as e:
            logger.warning("Invalid regex for pattern '%s': %s", pattern_def["id"], e)
            continue

        for match in matches:
            # Extract context around the match
            match_pos = match.start()
            before = log_text[:match_pos]
            line_num = before.count("\n") + 1

            # Get surrounding lines for context
            all_lines = log_text.split("\n")
            ctx_start = max(0, line_num - 3)
            ctx_end = min(len(all_lines), line_num + 2)
            context = "\n".join(all_lines[ctx_start:ctx_end])

            issues_found.append({
                "issue_id": pattern_def["id"],
                "problem_type": pattern_def["problem_type"],
                "severity": pattern_def["severity"],
                "line_number": line_num,
                "matched_text": match.group(0)[:200],
                "context": context[:500],
                "description": pattern_def["description"],
                "fix_suggestion": pattern_def["fix_suggestion"],
            })

    # Sort by severity: critical > error
    severity_order = {"critical": 0, "error": 1, "warning": 2}
    issues_found.sort(key=lambda x: severity_order.get(x["severity"], 99))

    # Deduplicate by line_number + issue_id
    seen = set()
    unique_issues = []
    for issue in issues_found:
        key = (issue["issue_id"], issue["line_number"])
        if key not in seen:
            seen.add(key)
            unique_issues.append(issue)

    # Build summary
    critical_count = sum(1 for i in unique_issues if i["severity"] == "critical")
    error_count = sum(1 for i in unique_issues if i["severity"] == "error")

    summary = (
        f"Analyzed {len(lines)} log lines. "
        f"Found {len(unique_issues)} issue(s): "
        f"{critical_count} critical, {error_count} error."
    )

    return json.dumps({
        "analyzed": True,
        "total_lines": len(lines),
        "issues_found": len(unique_issues),
        "critical_count": critical_count,
        "error_count": error_count,
        "summary": summary,
        "issues": unique_issues,
    }, indent=2, ensure_ascii=False)


def register_tools(mcp) -> None:
    """Register diagnose tool with the FastMCP server instance."""
    mcp.tool()(diagnose_errors)
    logger.info("Registered tool: diagnose_errors")
