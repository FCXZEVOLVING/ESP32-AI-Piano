"""
Unit tests for ESP32-Auto-Pilot MCP server tools.

Run with: pytest tests/ -v
Or:      python -m pytest tests/ -v
"""

import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch, mock_open

import pytest

# Ensure the mcp package is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("ESP_PORT", "/dev/ttyUSB0")
os.environ.setdefault("PROJECT_PATH", str(Path(__file__).resolve().parent.parent.parent))


# ═══════════════════════════════════════════════════════════════════
# Config Tests
# ═══════════════════════════════════════════════════════════════════

class TestConfig:
    """Test configuration loading."""

    def test_default_port_from_env(self):
        """Default port should be read from ESP_PORT env var."""
        from config.settings import DEFAULT_PORT
        assert DEFAULT_PORT == "/dev/ttyUSB0"

    def test_default_baud(self):
        """Default baud should be integer 115200."""
        from config.settings import DEFAULT_BAUD
        assert DEFAULT_BAUD == 115200
        assert isinstance(DEFAULT_BAUD, int)

    def test_max_iterations(self):
        """MAX_ITERATIONS should be a positive integer."""
        from config.settings import MAX_ITERATIONS
        assert MAX_ITERATIONS > 0
        assert isinstance(MAX_ITERATIONS, int)

    def test_project_path_exists(self):
        """PROJECT_PATH should resolve to a valid absolute path."""
        from config.settings import PROJECT_PATH
        assert os.path.isabs(PROJECT_PATH)

    def test_custom_env_override(self, monkeypatch):
        """Environment variables should override defaults."""
        monkeypatch.setenv("ESP_PORT", "COM99")
        monkeypatch.setenv("ESP_BAUD", "9600")
        monkeypatch.setenv("MAX_ITERATIONS", "10")
        # Re-import to pick up new env values
        import importlib
        import config.settings
        importlib.reload(config.settings)
        from config.settings import DEFAULT_PORT, DEFAULT_BAUD, MAX_ITERATIONS
        assert DEFAULT_PORT == "COM99"
        assert DEFAULT_BAUD == 9600
        assert MAX_ITERATIONS == 10


# ═══════════════════════════════════════════════════════════════════
# Diagnose Tool Tests
# ═══════════════════════════════════════════════════════════════════

class TestDiagnoseErrors:
    """Test error diagnosis from log text."""

    def test_empty_log(self):
        """Empty log should return zero issues."""
        from tools.diagnose_tool import diagnose_errors
        result = json.loads(diagnose_errors(""))
        assert result["issues_found"] == 0

    def test_none_log(self):
        """None/empty string should be handled."""
        from tools.diagnose_tool import diagnose_errors
        result = json.loads(diagnose_errors("   "))
        assert result["issues_found"] == 0

    def test_guru_meditation_detection(self):
        """Should detect Guru Meditation panic."""
        from tools.diagnose_tool import diagnose_errors
        log = """
        Guru Meditation Error: Core  0 panic'ed (LoadProhibited)
        PC: 0x40012345  EXCVADDR: 0x00000000
        """
        result = json.loads(diagnose_errors(log))
        assert result["issues_found"] >= 1
        panic_issues = [i for i in result["issues"] if i["issue_id"] == "panic"]
        assert len(panic_issues) >= 1
        assert panic_issues[0]["severity"] == "critical"

    def test_gpio_error_detection(self):
        """Should detect invalid GPIO usage."""
        from tools.diagnose_tool import diagnose_errors
        log = "Error: GPIO number is invalid for pin 36"
        result = json.loads(diagnose_errors(log))
        gpio_issues = [i for i in result["issues"] if i["issue_id"] == "gpio_error"]
        assert len(gpio_issues) >= 1

    def test_memory_error_detection(self):
        """Should detect out-of-memory errors."""
        from tools.diagnose_tool import diagnose_errors
        log = "MemoryError: memory allocation failed, allocating 4096 bytes"
        result = json.loads(diagnose_errors(log))
        mem_issues = [i for i in result["issues"] if i["issue_id"] == "out_of_memory"]
        assert len(mem_issues) >= 1

    def test_wifi_error_detection(self):
        """Should detect WiFi connection failures."""
        from tools.diagnose_tool import diagnose_errors
        log = "WiFi connection failed: WIFI_REASON_AUTH_FAIL"
        result = json.loads(diagnose_errors(log))
        wifi_issues = [i for i in result["issues"] if i["issue_id"] == "wifi_error"]
        assert len(wifi_issues) >= 1

    def test_i2c_error_detection(self):
        """Should detect I2C timeout errors."""
        from tools.diagnose_tool import diagnose_errors
        log = "I2C timeout error on bus 0"
        result = json.loads(diagnose_errors(log))
        i2c_issues = [i for i in result["issues"] if i["issue_id"] == "i2c_error"]
        assert len(i2c_issues) >= 1

    def test_watchdog_detection(self):
        """Should detect task watchdog timeouts."""
        from tools.diagnose_tool import diagnose_errors
        log = "Task watchdog got triggered. The following tasks did not reset:"
        result = json.loads(diagnose_errors(log))
        wdt_issues = [i for i in result["issues"] if i["issue_id"] == "watchdog"]
        assert len(wdt_issues) >= 1

    def test_assert_detection(self):
        """Should detect assertion failures."""
        from tools.diagnose_tool import diagnose_errors
        log = "assert failed: xQueueGenericSend queue.c:832 (pxQueue->pcHead != ((void *)0))"
        result = json.loads(diagnose_errors(log))
        assert_issues = [i for i in result["issues"] if i["issue_id"] == "assert"]
        assert len(assert_issues) >= 1

    def test_boot_loop_detection(self):
        """Should detect boot loops."""
        from tools.diagnose_tool import diagnose_errors
        log = "rst:0x1 (POWERON_RESET),boot:0x13 (SPI_FAST_FLASH_BOOT)"
        result = json.loads(diagnose_errors(log))
        boot_issues = [i for i in result["issues"] if i["issue_id"] == "boot_loop"]
        assert len(boot_issues) >= 1

    def test_stack_overflow_detection(self):
        """Should detect stack overflow."""
        from tools.diagnose_tool import diagnose_errors
        log = "***ERROR*** A stack overflow in task main has been detected."
        result = json.loads(diagnose_errors(log))
        stack_issues = [i for i in result["issues"] if i["issue_id"] == "stack_overflow"]
        assert len(stack_issues) >= 1

    def test_brownout_detection(self):
        """Should detect brownout conditions."""
        from tools.diagnose_tool import diagnose_errors
        log = "Brownout detector was triggered"
        result = json.loads(diagnose_errors(log))
        bo_issues = [i for i in result["issues"] if i["issue_id"] == "brownout"]
        assert len(bo_issues) >= 1

    def test_multiple_errors(self):
        """Should detect multiple error types in one log."""
        from tools.diagnose_tool import diagnose_errors
        log = """
        Guru Meditation Error: Core 0 panic
        Also: I2C timeout error on bus 0
        And: memory allocation failed
        """
        result = json.loads(diagnose_errors(log))
        assert result["issues_found"] >= 3

    def test_severity_sorting(self):
        """Critical issues should appear before errors."""
        from tools.diagnose_tool import diagnose_errors
        log = "WiFi error occurred\nGuru Meditation Error: panic"
        result = json.loads(diagnose_errors(log))
        severities = [i["severity"] for i in result["issues"]]
        if "critical" in severities and "error" in severities:
            first_critical = severities.index("critical")
            first_error = severities.index("error")
            assert first_critical < first_error, "Critical issues should come first"

    def test_fix_suggestions_included(self):
        """Each issue should have a fix_suggestion."""
        from tools.diagnose_tool import diagnose_errors
        log = "Guru Meditation Error: panic"
        result = json.loads(diagnose_errors(log))
        for issue in result["issues"]:
            assert "fix_suggestion" in issue
            assert len(issue["fix_suggestion"]) > 10

    def test_normal_log_no_issues(self):
        """Normal log output should not produce false positives."""
        from tools.diagnose_tool import diagnose_errors
        log = """
        Starting application...
        Initializing sensors...
        LED blinking started
        Loop running: iteration 42
        Temperature: 25.3 C
        """
        result = json.loads(diagnose_errors(log))
        assert result["issues_found"] == 0


# ═══════════════════════════════════════════════════════════════════
# File Tool Tests
# ═══════════════════════════════════════════════════════════════════

class TestFileTools:
    """Test project file management tools."""

    def test_read_nonexistent_file(self):
        """Reading a nonexistent file should return error."""
        from tools.file_tool import read_project_file
        result = read_project_file("nonexistent_file_xyz.abc")
        assert "ERROR" in result

    def test_read_directory_as_file(self):
        """Reading a directory should return error."""
        from tools.file_tool import read_project_file
        result = read_project_file(".")
        assert "ERROR" in result or "directory" in result.lower()

    def test_list_project_root(self):
        """Listing project root should return entries."""
        from tools.file_tool import list_project_files
        result = list_project_files(".")
        assert "ERROR" not in result

    def test_get_project_structure(self):
        """Should return a tree structure string."""
        from tools.file_tool import get_project_structure
        result = get_project_structure()
        assert "Project Tree" in result
        assert len(result) > 0


# ═══════════════════════════════════════════════════════════════════
# Serial Utils Tests (mock-based)
# ═══════════════════════════════════════════════════════════════════

class TestSerialUtils:
    """Test serial utility functions with mocked hardware."""

    def test_search_pattern_found(self):
        """Pattern should be found in buffer."""
        from utils.serial_utils import search_pattern_in_buffer
        buffer = "line 1\nWiFi connected to MyNetwork\nline 3"
        found, context = search_pattern_in_buffer(buffer, r"WiFi connected")
        assert found is True
        assert "MyNetwork" in context

    def test_search_pattern_not_found(self):
        """Pattern not in buffer should return False."""
        from utils.serial_utils import search_pattern_in_buffer
        buffer = "line 1\nline 2\nline 3"
        found, context = search_pattern_in_buffer(buffer, r"SUCCESS")
        assert found is False

    def test_search_pattern_invalid_regex(self):
        """Invalid regex should be handled gracefully."""
        from utils.serial_utils import search_pattern_in_buffer
        found, context = search_pattern_in_buffer("some text", r"[invalid")
        assert found is False
        assert "Invalid regex" in context

    def test_describe_ports_no_hardware(self):
        """describe_ports should not crash when no hardware."""
        from utils.serial_utils import describe_ports
        result = describe_ports()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_list_available_ports(self):
        """list_available_ports should return a list."""
        from utils.serial_utils import list_available_ports
        ports = list_available_ports()
        assert isinstance(ports, list)


# ═══════════════════════════════════════════════════════════════════
# Command Utils Tests
# ═══════════════════════════════════════════════════════════════════

class TestCommandUtils:
    """Test command execution utilities."""

    def test_run_successful_command(self):
        """Running a successful command should return success."""
        from utils.command_utils import run_command
        result = run_command(["python", "-c", "print('hello')"], timeout=10)
        assert result.success
        assert "hello" in result.stdout

    def test_run_failed_command(self):
        """Running a failing command should capture error."""
        from utils.command_utils import run_command
        result = run_command(["python", "-c", "import sys; sys.exit(1)"], timeout=10)
        assert not result.success
        assert result.returncode == 1

    def test_run_nonexistent_command(self):
        """Running nonexistent command should return error."""
        from utils.command_utils import run_command
        result = run_command(["nonexistent_command_xyz_123"], timeout=5)
        assert not result.success
        assert result.returncode == -2

    def test_command_result_output_property(self):
        """CommandResult.output should combine stdout and stderr."""
        from utils.command_utils import CommandResult
        cr = CommandResult(
            command="test",
            returncode=0,
            stdout="hello",
            stderr="world",
        )
        assert "hello" in cr.output
        assert "world" in cr.output


# ═══════════════════════════════════════════════════════════════════
# Input Tool Tests
# ═══════════════════════════════════════════════════════════════════

class TestInputTools:
    """Test input simulation tools."""

    def test_send_empty_input(self):
        """Sending empty input should return error."""
        from tools.input_tool import send_serial_input
        result = json.loads(send_serial_input(input_text=""))
        assert result["status"] == "error"
        assert "No input_text" in result["error"]

    def test_send_multiline_empty(self):
        """Sending empty multiline input should return error."""
        from tools.input_tool import send_multiline_input
        result = json.loads(send_multiline_input(commands=""))
        assert result["status"] == "error"

    def test_send_multiline_with_comments(self):
        """Comment-only input should be detected."""
        from tools.input_tool import send_multiline_input
        result = json.loads(send_multiline_input(commands="# this is a comment\n     \n# another"))
        assert result["status"] == "error"


# ═══════════════════════════════════════════════════════════════════
# Error Handling Tests
# ═══════════════════════════════════════════════════════════════════

class TestErrorHandling:
    """Test graceful error handling across tools."""

    def test_flash_without_firmware(self):
        """flash_firmware without firmware path should error gracefully."""
        from tools.flash_tool import flash_firmware
        # Temporarily clear FIRMWARE_PATH
        old = os.environ.pop("FIRMWARE_PATH", None)
        try:
            result = flash_firmware(firmware_path="")
            assert "ERROR" in result.upper() or "No firmware" in result
        finally:
            if old:
                os.environ["FIRMWARE_PATH"] = old

    def test_wait_for_pattern_no_pattern(self):
        """wait_for_pattern without pattern should return error."""
        from tools.serial_tool import wait_for_pattern
        result = json.loads(wait_for_pattern(pattern=""))
        assert result["found"] is False
        assert "error" in result or "No pattern" in result.get("error", "")

    def test_auto_pilot_no_target(self):
        """auto_pilot_mode without target should error."""
        from tools.auto_pilot import auto_pilot_mode
        result = json.loads(auto_pilot_mode(target_function="", expected_pattern=""))
        assert result["status"] == "error"
        assert "target_function" in result["error"].lower()

    def test_auto_pilot_no_pattern(self):
        """auto_pilot_mode without expected_pattern should error."""
        from tools.auto_pilot import auto_pilot_mode
        result = json.loads(auto_pilot_mode(
            target_function="test",
            expected_pattern="",
        ))
        assert result["status"] == "error"
        assert "expected_pattern" in result["error"].lower()


# ═══════════════════════════════════════════════════════════════════
# Run with: pytest tests/ -v
# ═══════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
