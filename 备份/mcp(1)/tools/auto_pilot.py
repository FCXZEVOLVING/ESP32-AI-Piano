"""
Auto-Pilot mode — the core autonomous development closed loop.

Orchestrates the full AI→Hardware feedback loop:
  BUILD → FLASH → RESET → MONITOR → DIAGNOSE → FIX → REPEAT

This is the heart of the zero-human-intervention workflow.
"""

import json
import time
import re
from pathlib import Path
from typing import Any, Optional

from config.settings import (
    DEFAULT_PORT,
    DEFAULT_BAUD,
    MAX_ITERATIONS,
    PROJECT_PATH,
    BUILD_COMMAND,
    POST_RESET_WAIT,
)
from utils.command_utils import run_command, find_esptool, CommandResult
from utils.serial_utils import (
    open_serial,
    read_serial_lines,
    toggle_dtr_rts,
    search_pattern_in_buffer,
    describe_ports,
)
from utils.log_utils import get_logger

# Import core logic from sibling tools
from .diagnose_tool import diagnose_errors
from .flash_tool import flash_firmware
from .reset_tool import hard_reset_esp32

logger = get_logger(__name__)


def auto_pilot_mode(
    target_function: str = "",
    expected_pattern: str = "",
    max_iterations: int = 0,
) -> str:
    """
    🚀 AUTONOMOUS DEVELOPMENT MODE — Full closed-loop AI-to-ESP32 workflow.

    This tool implements the complete autonomous development cycle:

    ITERATION LOOP (up to max_iterations times):
      1. BUILD — Run the configured build command (e.g., 'idf.py build')
      2. FLASH — Burn firmware to ESP32 via esptool
      3. RESET — Hard-reset the ESP32 (DTR toggle, no physical button press)
      4. WAIT  — Allow boot to complete (3-5 seconds)
      5. MONITOR — Read serial output and check for expected_pattern
      6. CHECK  — Is expected_pattern found?
         → YES: ✅ SUCCESS — return the full iteration history
         → NO:  Continue to step 7
      7. DIAGNOSE — Analyze any errors in the serial log
      8. REPORT — Return diagnostic info so AI can fix the code
      9. REPEAT — Go back to step 1 with the fixed code

    This eliminates ALL manual steps: no button pressing, no serial
    monitor watching, no manual reset. The AI sees the results and
    can modify code between iterations.

    Args:
        target_function: Human-readable description of what the firmware
                        should do (e.g., 'Blink the green LED on GPIO32').
        expected_pattern: Regex pattern to look for in serial output that
                         indicates success (e.g., 'LED blinking started',
                         'WiFi connected', 'Server running').
        max_iterations: Maximum number of build-flash-test cycles.
                       Uses MAX_ITERATIONS env var (default 5) if 0.

    Returns:
        Complete JSON iteration history with:
        - Each iteration's build/flash/monitor results
        - Whether expected_pattern was found
        - Any errors detected and their diagnosis
        - Final status (success or exhausted iterations)
    """
    _max_iterations = max_iterations if max_iterations > 0 else MAX_ITERATIONS

    if not target_function:
        return json.dumps({
            "status": "error",
            "error": "target_function is required. Describe what the firmware should do.",
        }, indent=2)

    if not expected_pattern:
        return json.dumps({
            "status": "error",
            "error": (
                "expected_pattern is required. Provide a regex pattern that "
                "indicates success in the serial output.\n"
                "Examples:\n"
                "  - 'LED blinking' — for LED blink programs\n"
                "  - 'Connected to WiFi' — for WiFi connection\n"
                "  - 'Server started on' — for web servers\n"
                "  - 'Temperature: [0-9]+' — for sensor readings"
            ),
        }, indent=2)

    logger.info(
        "🚀 Auto-Pilot Mode started\n"
        "   Target: %s\n"
        "   Expected: %s\n"
        "   Max iterations: %d",
        target_function, expected_pattern, _max_iterations,
    )

    port = DEFAULT_PORT
    iterations: list[dict] = []
    final_status = "unknown"

    # ── Check prerequisites ────────────────────────────────────────
    esptool_cmd = find_esptool()
    if esptool_cmd is None:
        return json.dumps({
            "status": "error",
            "phase": "prerequisites",
            "error": (
                "esptool.py not found. Install with: pip install esptool\n"
                "Auto-pilot cannot flash firmware without esptool."
            ),
        }, indent=2)

    # ── Main iteration loop ────────────────────────────────────────
    for iteration in range(1, _max_iterations + 1):
        iter_record: dict[str, Any] = {
            "iteration": iteration,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "phases": {},
        }

        logger.info("━━━ Iteration %d/%d ━━━", iteration, _max_iterations)

        # ── Phase 1: Build ─────────────────────────────────────────
        build_ok = True
        build_output = ""
        if BUILD_COMMAND:
            logger.info("  Phase 1/4: Building...")
            build_result: CommandResult = run_command(
                BUILD_COMMAND,
                timeout=120,
                cwd=PROJECT_PATH,
                shell=True,
            )
            build_output = build_result.output
            build_ok = build_result.success
            iter_record["phases"]["build"] = {
                "command": BUILD_COMMAND,
                "success": build_ok,
                "output": build_output[-2000:],
                "elapsed_ms": build_result.elapsed_ms,
            }

            if not build_ok:
                logger.warning("  ❌ Build failed (rc=%d)", build_result.returncode)
                iter_record["phases"]["status"] = "build_failed"
                iter_record["error"] = f"Build failed with exit code {build_result.returncode}"
                iterations.append(iter_record)
                # Return build error for AI to fix
                break
            logger.info("  ✅ Build passed (%.1fs)", build_result.elapsed_ms / 1000)
        else:
            logger.info("  Phase 1/4: Build skipped (no BUILD_COMMAND configured)")
            iter_record["phases"]["build"] = {
                "command": None,
                "success": True,
                "output": "(skipped — no build command configured)",
            }

        # ── Phase 2: Flash ─────────────────────────────────────────
        logger.info("  Phase 2/4: Flashing firmware...")

        # Find the firmware binary
        fw_path = _find_firmware()
        if fw_path is None:
            iter_record["phases"]["flash"] = {
                "success": False,
                "output": "No firmware .bin file found in project.",
            }
            iter_record["phases"]["status"] = "flash_failed"
            iter_record["error"] = "No firmware binary found."
            iterations.append(iter_record)
            break

        flash_result = flash_firmware(
            port=port,
            baud=DEFAULT_BAUD,
            firmware_path=str(fw_path),
        )
        flash_ok = "FLASH SUCCESS" in flash_result
        iter_record["phases"]["flash"] = {
            "firmware": str(fw_path),
            "success": flash_ok,
            "output": flash_result[-2000:],
        }

        if not flash_ok:
            logger.warning("  ❌ Flash failed")
            iter_record["phases"]["status"] = "flash_failed"
            iter_record["error"] = "Flash failed — see flash output for details."
            iterations.append(iter_record)
            break
        logger.info("  ✅ Flash passed")

        # ── Phase 3: Reset + Wait ──────────────────────────────────
        logger.info("  Phase 3/4: Hard reset + boot wait...")

        # Hard reset via DTR (no physical button!)
        reset_ok = toggle_dtr_rts(port, dtr_state=False, rts_state=True, toggle_duration=0.15)
        iter_record["phases"]["reset"] = {
            "method": "hard_reset (DTR toggle)",
            "success": reset_ok,
        }

        if not reset_ok:
            logger.warning("  ⚠️ DTR reset failed — port may be busy, trying soft method")
            iter_record["phases"]["reset"]["warning"] = (
                "DTR toggle failed. The port may be in use. "
                "Trying alternative: close any serial monitors and retry."
            )

        # Wait for boot
        wait_s = POST_RESET_WAIT
        logger.debug("  Waiting %ds for boot...", wait_s)
        time.sleep(wait_s)

        # ── Phase 4: Monitor & Check ────────────────────────────────
        logger.info("  Phase 4/4: Monitoring serial output...")
        monitor_output = ""
        try:
            with open_serial(port, baud=DEFAULT_BAUD, timeout=0.3) as ser:
                # Read for up to 8 seconds to capture boot + early output
                monitor_output = read_serial_lines(ser, max_lines=300, timeout=8.0)
        except Exception as e:
            logger.warning("  ⚠️ Serial read error: %s", e)
            monitor_output = f"[Serial read error: {e}]"

        iter_record["phases"]["monitor"] = {
            "output": monitor_output[-3000:],
            "lines_received": len(monitor_output.splitlines()) if monitor_output else 0,
        }

        # Check for expected pattern
        found, context = search_pattern_in_buffer(monitor_output, expected_pattern)
        iter_record["phases"]["check"] = {
            "expected_pattern": expected_pattern,
            "found": found,
            "context": context,
        }

        if found:
            logger.info("  🎉 EXPECTED PATTERN FOUND! Success!")
            iter_record["phases"]["status"] = "success"
            iterations.append(iter_record)
            final_status = "success"
            break

        # ── Phase 5: Diagnose ──────────────────────────────────────
        logger.info("  🔍 Diagnosing errors...")
        diagnosis_json = diagnose_errors(monitor_output)
        try:
            diagnosis = json.loads(diagnosis_json)
        except json.JSONDecodeError:
            diagnosis = {"issues_found": 0, "issues": [], "raw": diagnosis_json}

        iter_record["phases"]["diagnosis"] = diagnosis
        iter_record["phases"]["status"] = "needs_fix"

        if diagnosis.get("issues_found", 0) > 0:
            issue_summary = ", ".join(
                i.get("problem_type", "unknown")
                for i in diagnosis.get("issues", [])[:3]
            )
            logger.warning("  Issues found: %s", issue_summary)
        else:
            logger.info("  No known error patterns detected — check serial output manually")

        iterations.append(iter_record)

    else:
        # Loop exhausted without success
        final_status = "exhausted"
        logger.warning(
            "Auto-pilot: %d iterations completed without finding expected pattern.",
            _max_iterations,
        )

    # ── Build final report ─────────────────────────────────────────
    last_iteration = iterations[-1] if iterations else {}
    last_diagnosis = (
        last_iteration.get("phases", {}).get("diagnosis", {})
    )

    report = {
        "status": final_status,
        "target_function": target_function,
        "expected_pattern": expected_pattern,
        "max_iterations": _max_iterations,
        "completed_iterations": len(iterations),
        "port": port,
        "final_iteration_summary": {
            "status": last_iteration.get("phases", {}).get("status", "unknown"),
            "issues_found": last_diagnosis.get("issues_found", 0),
            "critical_count": last_diagnosis.get("critical_count", 0),
            "error_count": last_diagnosis.get("error_count", 0),
        },
        "iterations": iterations,
    }

    # Add a human-readable summary
    if final_status == "success":
        report["message"] = (
            f"✅ AUTO-PILOT SUCCESS after {len(iterations)} iteration(s)!\n"
            f"Expected pattern '{expected_pattern}' was detected in ESP32 serial output.\n"
            f"The target function '{target_function}' is working correctly."
        )
    elif final_status == "exhausted":
        report["message"] = (
            f"⚠️ AUTO-PILOT: {_max_iterations} iterations completed but "
            f"expected pattern '{expected_pattern}' was NOT detected.\n"
            f"Review the iteration history and the last diagnosis report. "
            f"The AI should analyze the serial output and modify code, "
            f"then restart auto_pilot_mode."
        )
    else:
        report["message"] = (
            f"❌ AUTO-PILOT STOPPED at iteration {len(iterations)} due to "
            f"{last_iteration.get('error', 'an error')}.\n"
            f"Fix the issue and restart auto_pilot_mode."
        )

    return json.dumps(report, indent=2, ensure_ascii=False)


def _find_firmware() -> Optional[Path]:
    """
    Search for firmware .bin files in the project directory.

    Priority:
    1. FIRMWARE_PATH env var / config
    2. build/ directory (ESP-IDF convention)
    3. Any .bin file in project root
    4. Recursive search (limited depth)

    Returns:
        Path to the firmware binary, or None if not found.
    """
    import os
    from config.settings import FIRMWARE_PATH

    project = Path(PROJECT_PATH)

    # 1. Check configured path
    fw = Path(FIRMWARE_PATH)
    if not fw.is_absolute():
        fw = project / FIRMWARE_PATH
    if fw.exists():
        return fw.resolve()

    # 2. Check build/ directory
    build_dir = project / "build"
    if build_dir.exists():
        bin_files = list(build_dir.glob("*.bin"))
        if bin_files:
            # Prefer the largest .bin (usually the combined firmware)
            bin_files.sort(key=lambda x: x.stat().st_size, reverse=True)
            return bin_files[0]

    # 3. Check project root
    root_bins = list(project.glob("*.bin"))
    if root_bins:
        root_bins.sort(key=lambda x: x.stat().st_size, reverse=True)
        return root_bins[0]

    # 4. Recursive search (shallow)
    all_bins = list(project.rglob("*.bin"))
    all_bins = [b for b in all_bins if ".git" not in str(b) and "build" not in str(b)]
    if all_bins:
        all_bins.sort(key=lambda x: x.stat().st_size, reverse=True)
        return all_bins[0]

    return None


def register_tools(mcp) -> None:
    """Register auto_pilot tool with the FastMCP server instance."""
    mcp.tool()(auto_pilot_mode)
    logger.info("Registered tool: auto_pilot_mode")
