"""Configuration module for ESP32-Auto-Pilot MCP server."""

from .settings import (
    DEFAULT_PORT,
    DEFAULT_BAUD,
    DEFAULT_TIMEOUT,
    MAX_ITERATIONS,
    PROJECT_PATH,
    BUILD_COMMAND,
    FLASH_MODE,
    FLASH_SIZE,
    LOG_FILE,
    LOG_LEVEL,
)

__all__ = [
    "DEFAULT_PORT",
    "DEFAULT_BAUD",
    "DEFAULT_TIMEOUT",
    "MAX_ITERATIONS",
    "PROJECT_PATH",
    "BUILD_COMMAND",
    "FLASH_MODE",
    "FLASH_SIZE",
    "LOG_FILE",
    "LOG_LEVEL",
]
