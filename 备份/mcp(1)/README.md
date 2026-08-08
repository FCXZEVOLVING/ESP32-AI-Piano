# 🚀 ESP32-Auto-Pilot MCP Server

**AI-Driven ESP32 Development Automation — Zero Human Intervention**

An MCP (Model Context Protocol) server that enables AI assistants (Claude Code, etc.) to interact directly with an ESP32-D0WD development board. 

**Build → Flash → Reset → Monitor → Diagnose → Fix → Repeat** — all automated, no button pressing required.

---

## 📋 Table of Contents

- [Features](#features)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Claude Code Registration](#claude-code-registration)
- [Tools Reference](#tools-reference)
- [Complete Workflow Example](#complete-workflow-example)
- [Project Structure](#project-structure)
- [Troubleshooting](#troubleshooting)

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🔥 **Flash Firmware** | Burn .bin files to ESP32 via esptool.py |
| 📡 **Serial Monitor** | Read and monitor serial output in real-time |
| 🔄 **Auto Reset** | Soft/hard reset via esptool and DTR/RTS toggling — **no physical RST button press needed** |
| ⌨️ **Input Simulation** | Send text/commands to ESP32 over serial |
| 🔍 **Error Diagnosis** | Auto-detect 12+ common ESP32 failure patterns with fix suggestions |
| 🤖 **Auto-Pilot Mode** | Full autonomous closed loop: build→flash→reset→monitor→diagnose→repeat |
| 📁 **File Browser** | Read/list/explore project files for AI context |

---

## 📦 Prerequisites

- **Python 3.10+**
- **ESP32-D0WD development board** (connected via USB)
- **CP2102N USB-to-UART driver** (Windows: [download](https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers); Linux/macOS: built-in)

### Hardware Notes

- The CP2102N's DTR/RTS lines are used for automatic reset — no physical button pressing needed
- On Linux, add your user to the `dialout` group: `sudo usermod -a -G dialout $USER`
- On macOS, no special permissions needed for `/dev/cu.*` ports

---

## 🔧 Installation

### 1. Clone & Enter Directory

```bash
cd ESP32-AI-Piano/mcp
```

### 2. Create Virtual Environment

```bash
# Linux / macOS
python3 -m venv venv
source venv/bin/activate

# Windows
python -m venv venv
venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment

```bash
# Copy the example config
cp .env.example .env

# Edit .env for your setup
#   Windows: set ESP_PORT=COM3
#   Linux:   set ESP_PORT=/dev/ttyUSB0
#   macOS:   set ESP_PORT=/dev/cu.usbserial-0001
```

### 5. Verify Installation

```bash
# Check that all imports work
python -c "from tools import register_all_tools; print('✅ All modules loaded')"

# Run unit tests
python -m pytest tests/ -v
```

---

## ⚙️ Configuration

All settings are configured via environment variables (in `.env` file or exported directly):

| Variable | Default | Description |
|----------|---------|-------------|
| `ESP_PORT` | `/dev/ttyUSB0` | Serial port for ESP32 |
| `ESP_BAUD` | `115200` | Baud rate |
| `ESP_TIMEOUT` | `5` | Serial timeout (seconds) |
| `BUILD_COMMAND` | `""` | Build command (e.g., `idf.py build`) |
| `FIRMWARE_PATH` | `build/firmware.bin` | Firmware binary location |
| `MAX_ITERATIONS` | `5` | Max iterations for auto-pilot |
| `POST_RESET_WAIT` | `3` | Wait time after reset (seconds) |
| `PROJECT_PATH` | `..` | Project root (relative to mcp/) |
| `LOG_FILE` | `esp32_auto_pilot.log` | Log file path |
| `LOG_LEVEL` | `INFO` | Logging level |

### Platform-Specific Port Names

```bash
# Windows
ESP_PORT=COM3

# Linux
ESP_PORT=/dev/ttyUSB0

# macOS
ESP_PORT=/dev/cu.usbserial-0001
```

### Build Command Examples

```bash
# ESP-IDF
BUILD_COMMAND=idf.py build

# PlatformIO
BUILD_COMMAND=pio run

# Arduino CLI
BUILD_COMMAND=arduino-cli compile --fqbn esp32:esp32:esp32 .

# MicroPython (no build needed — leave empty)
BUILD_COMMAND=
```

---

## 🔌 Claude Code Registration

Register the MCP server with Claude Code:

```bash
claude mcp add esp32-auto-pilot -- python /absolute/path/to/ESP32-AI-Piano/mcp/server.py
```

Or if you're in the project directory:

```bash
claude mcp add esp32-auto-pilot -- python mcp/server.py
```

### Verify Registration

```bash
claude mcp list
```

You should see `esp32-auto-pilot` in the list.

### Remove Registration

```bash
claude mcp remove esp32-auto-pilot
```

---

## 🛠️ Tools Reference

### 1. `flash_firmware` — Flash Firmware to ESP32

Burns a firmware `.bin` file to the ESP32's SPI flash using esptool.py.

```
Parameters:
  port          - Serial port (default: ESP_PORT env)
  baud          - Baud rate (default: 115200)
  firmware_path - Path to .bin file
  flash_addr    - Flash address offset (default: 0x1000)

Returns: Success/error with full esptool output
```

**Example (AI usage):**
> "Flash the firmware at build/firmware.bin to the ESP32 on COM3"

---

### 2. `read_serial_log` — Read Serial Output

Reads recent output from the ESP32 serial port.

```
Parameters:
  port    - Serial port
  lines   - Max lines to read (default: 100)
  timeout - Max wait time in seconds

Returns: Serial output text
```

---

### 3. `monitor_serial` — Monitor Serial Output

Continuously monitors serial output for a specified duration, flagging error keywords.

```
Parameters:
  port     - Serial port
  duration - Monitoring duration in seconds (default: 30)
  keywords - Comma-separated error keywords (default: panic,error,exception,assert,watchdog)

Returns: Full monitoring report with flagged events
```

---

### 4. `wait_for_pattern` — Wait for Serial Pattern

Waits for a specific regex pattern to appear in serial output.

```
Parameters:
  port    - Serial port
  pattern - Regex pattern to search for
  timeout - Max wait time in seconds

Returns: JSON {found, context, elapsed_s}
```

**Example patterns:**
- `WiFi connected` — WiFi connection success
- `Server started on` — HTTP server ready
- `LED blinking` — LED program running
- `Temperature: [0-9]+` — Sensor reading

---

### 5. `soft_reset_esp32` — Software Reset

Resets ESP32 via esptool chip_id command (no hardware line toggling).

```
Returns: JSON with reset status
```

---

### 6. `hard_reset_esp32` — Hardware Reset 🎯

**Replaces physical RST button.** Toggles the DTR line to pull EN (CHIP_PU) low, which resets the chip — exactly like pressing the RST button.

```
Returns: JSON with reset status
```

> ⚠️ This opens and closes the serial port. Make sure no other program is using it.

---

### 7. `full_reset_and_wait` — Reset + Boot Log

Hard-resets the ESP32, waits for boot, and returns the boot log.

```
Parameters:
  port      - Serial port
  wait_time - Seconds to wait after reset (default: 3)

Returns: JSON {status, boot_log, boot_appears_normal}
```

This is the **recommended tool after flashing** to verify the new firmware boots correctly.

---

### 8. `send_serial_input` — Send Input to ESP32 ⌨️

Sends text to the ESP32 over serial — simulates typing into a serial console.

```
Parameters:
  port       - Serial port
  input_text - Text to send
  send_enter - Append newline (default: true)

Returns: JSON with bytes sent
```

**Use for:** Entering WiFi passwords, configuration, REPL commands.

---

### 9. `send_multiline_input` — Send Multiple Commands

Sends a sequence of commands to the ESP32 with configurable delays.

```
Parameters:
  port          - Serial port
  commands      - Multi-line string, one command per line
  delay_between - Delay between commands in seconds (default: 0.5)

Returns: JSON with per-command results
```

Lines starting with `#` are treated as comments and skipped.

---

### 10. `diagnose_errors` — Error Diagnosis 🔍

Analyzes serial log text for 12+ common ESP32 failure patterns.

**Detected error types:**

| Error Pattern | Severity | Example |
|---------------|----------|---------|
| Kernel Panic / Guru Meditation | 🔴 Critical | Null pointer, illegal instruction |
| Assertion Failure | 🔴 Critical | `assert failed: ...` |
| Invalid GPIO | 🟠 Error | GPIO number invalid |
| Out of Memory | 🟠 Error | `MemoryError`, heap exhausted |
| WiFi Failure | 🟠 Error | Connection timeout, auth failure |
| I²C Timeout | 🟠 Error | Bus timeout, NACK |
| SPI Timeout | 🟠 Error | Bus timeout |
| Task Watchdog | 🔴 Critical | Task blocked, WDT reset |
| Boot Loop | 🔴 Critical | Repeated resets |
| Stack Overflow | 🔴 Critical | Task stack corruption |
| Brownout | 🟠 Error | Voltage drop detected |
| Invalid Pin Mode | 🟠 Error | GPIO34 set as output |

Each issue includes: **description**, **severity**, **line number**, **context**, and **fix suggestions**.

---

### 11. `auto_pilot_mode` — Autonomous Development 🤖

**The core closed loop.** Full autonomous workflow:

```
BUILD → FLASH → RESET → WAIT → MONITOR → CHECK → DIAGNOSE → REPEAT
```

```
Parameters:
  target_function  - What the firmware should do
  expected_pattern - Regex pattern indicating success
  max_iterations   - Max cycles (default: 5)

Returns: JSON with full iteration history
```

**What happens in each iteration:**
1. **Build** — Runs BUILD_COMMAND (if configured)
2. **Flash** — Burns firmware to ESP32
3. **Reset** — Hardware reset via DTR (no button press)
4. **Wait** — Allows boot to complete (3-5s)
5. **Monitor** — Reads serial output
6. **Check** — Looks for `expected_pattern`
7. **Diagnose** — If pattern not found, analyzes errors
8. **Report** — Returns diagnostic info so AI can fix code
9. **Repeat** — Until success or max iterations reached

---

### 12. `read_project_file` — Read Project File

Reads contents of a file in the project directory.

```
Parameters:
  file_path - Path relative to project root

Returns: File contents with metadata header
```

### 13. `list_project_files` — List Directory

Lists files and subdirectories in a project subdirectory.

### 14. `get_project_structure` — Project Tree

Displays a visual directory tree of the entire project.

---

## 🎬 Complete Workflow Example

Here's how a typical AI-driven development session works:

### Step 1: AI Generates Code

> **User:** "Make the ESP32 blink the green LED on GPIO32 at 1Hz"

The AI generates `main.py` with the LED blink code.

### Step 2: AI Builds the Project

```python
# AI calls:
flash_firmware(
    port="COM3",
    firmware_path="firmware.bin"
)
```

### Step 3: AI Resets and Monitors

```python
# AI calls:
full_reset_and_wait(port="COM3", wait_time=3)

# Then monitors:
monitor_serial(port="COM3", duration=10, keywords="panic,error")
```

### Step 4: If Error, AI Diagnoses

```python
# AI calls:
diagnose_errors(log_text="<serial output with error>")

# Receives:
# {
#   "issues_found": 1,
#   "issues": [{
#     "problem_type": "Invalid Pin Mode",
#     "description": "GPIO34 set as output...",
#     "fix_suggestion": "GPIO34-39 are INPUT ONLY..."
#   }]
# }
```

### Step 5: AI Fixes and Retries

The AI modifies the code based on the diagnosis and repeats Step 2-4.

### Step 6: Success! 🎉

When `expected_pattern` is found, the loop stops and reports success.

### Or Use Auto-Pilot for Full Automation:

> **User:** "Start auto-pilot mode: make GPIO32 LED blink at 1Hz, expect 'LED blinking' in output"

The AI calls:

```python
auto_pilot_mode(
    target_function="Blink green LED on GPIO32 at 1Hz",
    expected_pattern="LED blinking started",
    max_iterations=5
)
```

The entire build→flash→reset→monitor→diagnose→fix→repeat cycle runs automatically.

---

## 📂 Project Structure

```
mcp/
├── server.py                  # FastMCP server entry point
├── __init__.py
├── requirements.txt           # Python dependencies
├── pyproject.toml             # Project metadata & build config
├── .env.example               # Configuration template
├── README.md                  # This file
├── run_server.sh              # Linux/macOS launcher
├── run_server.bat             # Windows launcher
│
├── config/
│   ├── __init__.py
│   └── settings.py            # Unified configuration (env vars)
│
├── tools/
│   ├── __init__.py             # Tool registration orchestration
│   ├── flash_tool.py           # Firmware flashing
│   ├── serial_tool.py          # Serial read/monitor/pattern-wait
│   ├── reset_tool.py           # Soft/hard reset + wait
│   ├── input_tool.py           # Serial input simulation
│   ├── diagnose_tool.py        # Error pattern detection
│   ├── auto_pilot.py           # Autonomous closed loop
│   └── file_tool.py            # Project file management
│
├── utils/
│   ├── __init__.py
│   ├── serial_utils.py         # Serial port operations
│   ├── command_utils.py        # Subprocess execution
│   └── log_utils.py            # Logging configuration
│
└── tests/
    ├── __init__.py
    └── test_tools.py           # Unit tests (30+ test cases)
```

---

## 🔧 Troubleshooting

### "No serial ports detected"

- Check USB cable connection (some cables are charge-only!)
- Windows: Install [CP2102N drivers](https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers)
- Linux: Check `ls /dev/ttyUSB*` and `sudo dmesg | grep tty`
- macOS: Check `ls /dev/cu.*`

### "Permission denied" on Linux

```bash
sudo usermod -a -G dialout $USER
# Log out and back in for changes to take effect
```

### "Port is busy"

Another program is using the serial port. Close:
- Arduino IDE Serial Monitor
- PuTTY / screen / minicom
- VS Code Serial Monitor
- `esptool.py` instances

### "esptool.py not found"

```bash
pip install esptool
# Or
python -m pip install esptool
```

### Flash fails with "Invalid head of packet"

1. Reduce baud rate: `ESP_BAUD=460800` or `ESP_BAUD=115200`
2. Manually enter download mode: Hold BOOT → Press RST → Release BOOT
3. Try a different USB port (some ports may not supply enough power)

### ESP32 boot loop

Check Strapping pin states (see hardware manual §3.1):
- **GPIO12 must be LOW** at boot (3.3V Flash voltage selection)
- **GPIO15 must be HIGH** at boot (normal boot log output)
- **GPIO0 must be HIGH** at boot (LOW = download mode)

---

## 📖 Reference

- [ESP32-D0WD Hardware Manual](../修正ESP32_D0WD_硬件开发手册.md) — Complete board pinout and constraints
- [MCP Specification](https://modelcontextprotocol.io) — Model Context Protocol docs
- [Claude Code MCP Integration](https://docs.anthropic.com/en/docs/claude-code/mcp) — Registering MCP servers
- [ESP32 Technical Reference](https://www.espressif.com/sites/default/files/documentation/esp32_technical_reference_manual_cn.pdf)

---

## 📄 License

MIT License — See project root for details.

---

> **Document Version**: v1.0  
> **Generated**: 2026-07-31  
> **Compatible Boards**: ESP32-D0WD-V3 (verified on ESP32-AI-Piano dev board)
