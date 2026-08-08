"""
Command execution utilities for ESP32-Auto-Pilot.

Provides safe subprocess execution with timeout, output capture,
and structured result reporting.
"""

import subprocess
import shutil
import time
from dataclasses import dataclass, field
from typing import Optional

from .log_utils import get_logger

logger = get_logger(__name__)


@dataclass
class CommandResult:
    """Structured result from a subprocess command execution."""

    command: str
    """The full command string that was executed."""

    returncode: int
    """Exit code of the process (-1 if timed out, -2 if exception)."""

    stdout: str
    """Standard output captured from the process."""

    stderr: str
    """Standard error captured from the process."""

    elapsed_ms: float = 0.0
    """Wall-clock time the command took in milliseconds."""

    timed_out: bool = False
    """True if the command was killed due to timeout."""

    error_message: str = ""
    """Human-readable error description if something went wrong."""

    @property
    def success(self) -> bool:
        """Return True if the command completed with exit code 0."""
        return self.returncode == 0 and not self.timed_out

    @property
    def output(self) -> str:
        """Combined stdout + stderr for display."""
        parts = []
        if self.stdout:
            parts.append(self.stdout)
        if self.stderr:
            parts.append(f"[STDERR]\n{self.stderr}")
        return "\n".join(parts)


def run_command(
    cmd: str | list[str],
    timeout: int = 30,
    cwd: Optional[str] = None,
    env: Optional[dict] = None,
    shell: bool = False,
) -> CommandResult:
    """
    Execute a shell command safely with timeout and full output capture.

    Args:
        cmd: Command string (shell=True) or list of arguments (shell=False).
        timeout: Maximum execution time in seconds.
        cwd: Working directory for the command.
        env: Environment variables dict (extends os.environ).
        shell: If True, cmd is interpreted as a shell command string.

    Returns:
        CommandResult with exit code, stdout, stderr, and timing info.
    """
    if isinstance(cmd, list):
        display_cmd = " ".join(cmd)
    else:
        display_cmd = str(cmd)

    logger.debug("Running command: %s", display_cmd)
    start = time.monotonic()

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env=env,
            shell=shell,
        )
        elapsed = (time.monotonic() - start) * 1000.0

        result = CommandResult(
            command=display_cmd,
            returncode=proc.returncode,
            stdout=proc.stdout.strip() if proc.stdout else "",
            stderr=proc.stderr.strip() if proc.stderr else "",
            elapsed_ms=elapsed,
        )

        if proc.returncode == 0:
            logger.debug("Command succeeded in %.0fms", elapsed)
        else:
            logger.warning(
                "Command failed (rc=%d) in %.0fms: %s",
                proc.returncode,
                elapsed,
                proc.stderr[:200] if proc.stderr else "(no stderr)",
            )

        return result

    except subprocess.TimeoutExpired:
        elapsed = (time.monotonic() - start) * 1000.0
        logger.error("Command timed out after %ds: %s", timeout, display_cmd)
        return CommandResult(
            command=display_cmd,
            returncode=-1,
            stdout="",
            stderr="",
            elapsed_ms=elapsed,
            timed_out=True,
            error_message=f"Command timed out after {timeout} seconds",
        )

    except FileNotFoundError:
        elapsed = (time.monotonic() - start) * 1000.0
        logger.error("Command not found: %s", display_cmd)
        return CommandResult(
            command=display_cmd,
            returncode=-2,
            stdout="",
            stderr="",
            elapsed_ms=elapsed,
            error_message=f"Command not found: {display_cmd}",
        )

    except Exception as e:
        elapsed = (time.monotonic() - start) * 1000.0
        logger.exception("Unexpected error running command: %s", display_cmd)
        return CommandResult(
            command=display_cmd,
            returncode=-2,
            stdout="",
            stderr="",
            elapsed_ms=elapsed,
            error_message=f"Unexpected error: {e}",
        )


def find_esptool() -> Optional[str]:
    """
    Locate the esptool.py executable.

    Checks in order:
    1. 'esptool.py' on PATH
    2. 'python -m esptool' (verifies the module is importable)
    3. 'esptool' on PATH (some installations use this name)

    Returns:
        The working command string, or None if esptool is not found.
    """
    # Check for esptool.py command
    if shutil.which("esptool.py"):
        logger.debug("Found esptool.py on PATH")
        return "esptool.py"

    # Check if the Python module is available
    result = run_command(
        ["python", "-c", "import esptool; print('ok')"],
        timeout=5,
    )
    if result.success and "ok" in result.stdout:
        logger.debug("Found esptool Python module")
        return "python -m esptool"

    # Check for 'esptool' command
    if shutil.which("esptool"):
        logger.debug("Found esptool on PATH")
        return "esptool"

    logger.error("esptool not found — install with: pip install esptool")
    return None
