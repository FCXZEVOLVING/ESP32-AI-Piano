"""
File management tools — read, list, and explore the ESP32 project files.

Provides AI with visibility into the project's source code structure.
All paths are resolved relative to PROJECT_PATH for security.
"""

import json
import os
from pathlib import Path
from typing import Optional

from config.settings import PROJECT_PATH
from utils.log_utils import get_logger

logger = get_logger(__name__)

# Maximum file size to read (1 MB)
MAX_READ_SIZE = 1_000_000

# Directories to skip in tree view
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pio", "build", ".idea", ".vscode"}


def _resolve_safe_path(file_path: str) -> tuple[Optional[Path], Optional[str]]:
    """
    Resolve a user-provided path safely within PROJECT_PATH.

    Args:
        file_path: User-specified path (relative or absolute).

    Returns:
        Tuple of (resolved Path, error_message). One will be None.
    """
    try:
        p = Path(file_path)
        if not p.is_absolute():
            p = Path(PROJECT_PATH) / file_path
        resolved = p.resolve()

        # Security check: ensure path is within project
        project_root = Path(PROJECT_PATH).resolve()
        try:
            resolved.relative_to(project_root)
        except ValueError:
            return None, (
                f"Security: Path '{file_path}' is outside the project directory. "
                f"All file access must be within: {project_root}"
            )

        return resolved, None
    except Exception as e:
        return None, f"Invalid path '{file_path}': {e}"


def read_project_file(file_path: str) -> str:
    """
    Read the contents of a file in the ESP32 project.

    Returns the full text of the specified file. Paths are relative to
    the project root (PROJECT_PATH). Only files within the project
    directory can be accessed for security.

    Args:
        file_path: Path to the file, relative to project root or absolute.
                   Examples: 'main.py', 'src/main.cpp', 'include/config.h'

    Returns:
        The file contents as text, or an error message if the file
        cannot be read.
    """
    resolved, error = _resolve_safe_path(file_path)
    if error:
        return f"ERROR: {error}"

    assert resolved is not None

    if not resolved.exists():
        # Try to suggest similar files
        parent = resolved.parent
        if parent.exists():
            similar = list(parent.glob(resolved.name[:3] + "*"))[:5]
            hint = ""
            if similar:
                hint = "\nDid you mean one of these?\n" + "\n".join(
                    f"  - {s.relative_to(Path(PROJECT_PATH).resolve())}" for s in similar
                )
        else:
            hint = ""
        return f"ERROR: File not found: {resolved.relative_to(Path(PROJECT_PATH).resolve())}{hint}"

    if resolved.is_dir():
        return f"ERROR: '{file_path}' is a directory, not a file. Use list_project_files() to list its contents."

    if resolved.stat().st_size > MAX_READ_SIZE:
        size_mb = resolved.stat().st_size / (1024 * 1024)
        return f"ERROR: File too large ({size_mb:.1f} MB). Maximum read size is {MAX_READ_SIZE / 1e6:.0f} MB."

    try:
        content = resolved.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"ERROR: Cannot read file: {e}"

    rel_path = resolved.relative_to(Path(PROJECT_PATH).resolve())
    lines = content.count("\n") + 1
    size_kb = len(content.encode("utf-8")) / 1024

    header = (
        f"── File: {rel_path} ──\n"
        f"   Lines: {lines} | Size: {size_kb:.1f} KB\n"
        f"── Content ──\n"
    )
    return header + content


def list_project_files(path: str = ".") -> str:
    """
    List files and directories within a project subdirectory.

    Returns a formatted list of all files and subdirectories in the
    given path. Files are shown with their sizes, directories with a
    trailing '/'.

    Args:
        path: Subdirectory path relative to project root. Default '.' for root.

    Returns:
        Formatted file listing with sizes and types.
    """
    resolved, error = _resolve_safe_path(path)
    if error:
        return f"ERROR: {error}"

    assert resolved is not None

    if not resolved.exists():
        return f"ERROR: Directory not found: {path}"

    if not resolved.is_dir():
        return f"ERROR: '{path}' is not a directory. Use read_project_file() to read it."

    entries = []
    try:
        for item in sorted(resolved.iterdir()):
            rel = item.relative_to(Path(PROJECT_PATH).resolve())
            if item.is_dir():
                entries.append(f"  📁 {rel}/")
            else:
                try:
                    size = item.stat().st_size
                    if size < 1024:
                        size_str = f"{size}B"
                    elif size < 1024 * 1024:
                        size_str = f"{size / 1024:.1f}KB"
                    else:
                        size_str = f"{size / (1024 * 1024):.1f}MB"
                except OSError:
                    size_str = "?"
                entries.append(f"  📄 {rel}  ({size_str})")
    except PermissionError:
        return f"ERROR: Permission denied reading directory: {path}"

    if not entries:
        return f"── Directory: {path} ──\n  (empty)"

    rel_path = resolved.relative_to(Path(PROJECT_PATH).resolve())
    return (
        f"── Directory: {rel_path} ({len(entries)} items) ──\n"
        + "\n".join(entries)
    )


def get_project_structure() -> str:
    """
    Get a visual tree of the entire ESP32 project directory structure.

    Displays the full directory tree of the project, excluding common
    non-source directories (.git, __pycache__, build, .venv, etc.).

    Returns:
        Multi-line string showing the project tree structure.
    """
    project_root = Path(PROJECT_PATH).resolve()

    if not project_root.exists():
        return f"ERROR: Project path does not exist: {project_root}"

    lines = [f"── Project Tree: {project_root.name} ──"]

    def _walk(dir_path: Path, prefix: str = "", depth: int = 0) -> None:
        if depth > 6:  # Limit depth
            lines.append(f"{prefix}└── ... (max depth reached)")
            return

        try:
            items = sorted(dir_path.iterdir())
        except PermissionError:
            lines.append(f"{prefix}└── [permission denied]")
            return

        # Split into dirs and files
        dirs = [i for i in items if i.is_dir() and i.name not in SKIP_DIRS and not i.name.startswith(".")]
        files = [i for i in items if i.is_file()]
        display_items = dirs + files

        for idx, item in enumerate(display_items):
            is_last = idx == len(display_items) - 1
            connector = "└── " if is_last else "├── "
            next_prefix = prefix + ("    " if is_last else "│   ")

            if item.is_dir():
                lines.append(f"{prefix}{connector}📁 {item.name}/")
                _walk(item, next_prefix, depth + 1)
            else:
                try:
                    size = item.stat().st_size
                    if size < 1024:
                        size_str = f"{size}B"
                    elif size < 1024 * 1024:
                        size_str = f"{size / 1024:.0f}KB"
                    else:
                        size_str = f"{size / (1024 * 1024):.1f}MB"
                except OSError:
                    size_str = "?"
                lines.append(f"{prefix}{connector}{item.name} ({size_str})")

    _walk(project_root)
    return "\n".join(lines)


def register_tools(mcp) -> None:
    """Register file tools with the FastMCP server instance."""
    mcp.tool()(read_project_file)
    mcp.tool()(list_project_files)
    mcp.tool()(get_project_structure)
    logger.info(
        "Registered tools: read_project_file, list_project_files, get_project_structure"
    )
