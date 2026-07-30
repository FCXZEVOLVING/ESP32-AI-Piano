"""
Unified configuration management for ESP32-Auto-Pilot MCP server.

All settings can be overridden via environment variables (loaded from .env file).
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file from project root if it exists
_env_path = Path(__file__).resolve().parent.parent / ".env"
if _env_path.exists():
    load_dotenv(_env_path)

# Load .env from current working directory as fallback
load_dotenv(".env", override=False)

# ── Serial / Hardware ──────────────────────────────────────────────

DEFAULT_PORT: str = os.getenv("ESP_PORT", "/dev/ttyUSB0")
"""Default serial port for ESP32 communication."""

DEFAULT_BAUD: int = int(os.getenv("ESP_BAUD", "115200"))
"""Default baud rate for serial communication."""

DEFAULT_TIMEOUT: int = int(os.getenv("ESP_TIMEOUT", "5"))
"""Default timeout (seconds) for serial operations."""

# ── Build & Flash ──────────────────────────────────────────────────

BUILD_COMMAND: str = os.getenv("BUILD_COMMAND", "")
"""Optional build command to run before flashing (e.g., 'idf.py build')."""

FLASH_MODE: str = os.getenv("FLASH_MODE", "dio")
"""ESP32 flash mode: qio, qout, dio, dout."""

FLASH_SIZE: str = os.getenv("FLASH_SIZE", "4MB")
"""ESP32 flash size (e.g., 4MB, 8MB, 16MB)."""

FLASH_FREQ: str = os.getenv("FLASH_FREQ", "40m")
"""ESP32 flash frequency."""

# ── Auto-Pilot ─────────────────────────────────────────────────────

MAX_ITERATIONS: int = int(os.getenv("MAX_ITERATIONS", "5"))
"""Maximum number of iterations for auto_pilot_mode."""

POST_RESET_WAIT: int = int(os.getenv("POST_RESET_WAIT", "3"))
"""Seconds to wait after reset before reading serial output."""

# ── Paths ──────────────────────────────────────────────────────────

PROJECT_PATH: str = os.getenv("PROJECT_PATH", ".")
"""Root path of the ESP32 project (relative to server.py or absolute)."""

FIRMWARE_PATH: str = os.getenv("FIRMWARE_PATH", "build/firmware.bin")
"""Default firmware binary path relative to PROJECT_PATH."""

# ── Logging ────────────────────────────────────────────────────────

LOG_FILE: str = os.getenv("LOG_FILE", "esp32_auto_pilot.log")
"""Log file path."""

LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
"""Logging level: DEBUG, INFO, WARNING, ERROR."""

# ── Resolve PROJECT_PATH ───────────────────────────────────────────

_project = Path(PROJECT_PATH)
if not _project.is_absolute():
    _project = Path(__file__).resolve().parent.parent / PROJECT_PATH
PROJECT_PATH = str(_project.resolve())
