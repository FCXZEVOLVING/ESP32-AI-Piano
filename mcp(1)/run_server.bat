@echo off
REM ───────────────────────────────────────────────────────────────────
REM ESP32-Auto-Pilot MCP Server Launcher (Windows)
REM
REM Usage:
REM   run_server.bat
REM   set ESP_PORT=COM4 && run_server.bat
REM ───────────────────────────────────────────────────────────────────

cd /d "%~dp0"

REM Activate virtual environment if it exists
if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
) else if exist ..\venv\Scripts\activate.bat (
    call ..\venv\Scripts\activate.bat
) else if exist .venv\Scripts\activate.bat (
    call .venv\Scripts\activate.bat
)

echo ================================================================
echo   ESP32-Auto-Pilot MCP Server
echo   Port:     %ESP_PORT% (default COM3 if not set)
echo   Project:  %PROJECT_PATH% (default ..\)
echo ================================================================
echo.

python server.py
pause
