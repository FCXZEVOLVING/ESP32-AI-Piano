"""
Logging utilities for ESP32-Auto-Pilot MCP server.

Configures Python logging to write to stderr (for console visibility)
and to a rotating log file (for persistent records).
"""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config.settings import LOG_FILE, LOG_LEVEL

_log_configured: bool = False


def setup_logging(
    name: str = "esp32_auto_pilot",
    log_file: str | None = None,
    level: str | None = None,
) -> logging.Logger:
    """
    Set up and configure the application logger.

    Args:
        name: Logger name (used as prefix in log messages).
        log_file: Path to log file. Defaults to config LOG_FILE.
        level: Log level string. Defaults to config LOG_LEVEL.

    Returns:
        Configured logging.Logger instance.
    """
    global _log_configured

    logger = logging.getLogger(name)

    if _log_configured:
        return logger

    # Resolve defaults from config
    if log_file is None:
        log_file = LOG_FILE
    if level is None:
        level = LOG_LEVEL

    log_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(log_level)

    # Formatter
    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)-7s] %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # ── Stderr handler (visible in Claude Code debug output) ──────
    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(log_level)
    stderr_handler.setFormatter(formatter)
    logger.addHandler(stderr_handler)

    # ── File handler (persistent log) ─────────────────────────────
    try:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=10 * 1024 * 1024,  # 10 MB
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setLevel(log_level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError as e:
        # Log file not writable — warn to stderr but continue
        fallback = logging.getLogger(f"{name}.fallback")
        fallback.warning("Cannot write to log file %s: %s", log_file, e)

    # Prevent propagation to root logger (avoids duplicate output)
    logger.propagate = False
    _log_configured = True

    return logger


def get_logger(name: str = "esp32_auto_pilot") -> logging.Logger:
    """
    Get (or create) a logger instance.

    If logging hasn't been configured yet, sets up defaults automatically.

    Args:
        name: Logger name.

    Returns:
        logging.Logger instance.
    """
    return setup_logging(name)
