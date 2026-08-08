# ESP32-AI-Piano — 数字钢琴

基于 ESP32-D0WD 开发板的 8 键数字钢琴，支持实时录制与回放。通过 MCP 服务器实现 AI 全自动开发闭环——编译、烧录、复位、监控、诊断、修复全程零人工干预。

---

## 硬件平台

| 参数 | 规格 |
|------|------|
| 主控 | ESP32-D0WD-V3（双核 240MHz） |
| 尺寸 | 90mm × 40mm，2 层板 |
| 存储 | 4MB SPI Flash（ZB25VQ32） |
| 串口 | CH9102 USB-UART |
| 固件 | MicroPython v1.28.0 |

**板载资源：**
- 8 个钢琴键（GPIO 5/12/14/18/19/21/22/23，外部上拉）
- 2 个功能键：KEY1@GPIO34（录制）、KEY2@GPIO35（八度切换）
- BOOT@GPIO0（回放）
- 蜂鸣器@GPIO25（NPN 晶体管驱动）
- LED2 绿色@GPIO32、LED3 红色@GPIO33（共阳接法，低电平点亮）
- MPU6050 六轴传感器@I²C（GPIO16/17，预留）

详细硬件资料见 `hardware/` 目录。

---

## 运行方法

### 1. 烧录固件

```bash
python -m esptool --port COM3 erase-flash
python -m esptool --port COM3 write-flash 0x1000 ESP32_GENERIC-20260406-v1.28.0.bin
```

### 2. 上传钢琴程序

```bash
cd firmware
for f in *.py; do python -m mpremote connect COM3 fs cp "$f" ":/$f"; done
python -m mpremote connect COM3 reset
```

### 3. 使用方式

**按键操作：**
- 弹奏 8 个钢琴键发出 Do~Do' 音阶
- KEY1：开始 / 停止录制（红灯亮 = 录制中）
- KEY2：切换八度 C4↔C5
- BOOT：播放 / 暂停 / 继续录制的内容

**AI 操控（MCP）：**

```bash
claude mcp add esp32-tools -- python D:/Github/ESP32-AI-Piano/mcp/server.py
```

注册后在 Claude Code 中直接对话即可操控 ESP32。详见 `mcp/README.md`。

---

## 项目结构

```
ESP32-AI-Piano/
├── mcp/            MCP 服务器（8个工具）
├── firmware/       数字钢琴源码（6个模块）
├── hardware/       硬件文档
├── ESP32_GENERIC-20260406-v1.28.0.bin
└── README.md
```
