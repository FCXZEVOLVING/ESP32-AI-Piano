# ESP32-Tools MCP Server — 数字钢琴开发工具链

## 快速启动

```bash
cd firmware/mcp
pip install -r requirements.txt          # 首次
claude mcp add esp32-tools -- python D:/Github/ESP32-AI-Piano/mcp/server.py   # 注册到 Claude Code
```

## 环境配置

复制 `.env.example` 为 `.env`，修改串口：

```
ESP_PORT=COM3          # Windows
ESP_PORT=/dev/ttyUSB0  # Linux
ESP_BAUD=115200
PROJECT_PATH=..        # 项目根目录（mcp 的父目录）
```

## 工具列表（8个）

| 工具 | 用途 |
|------|------|
| `send_and_receive` | 发送 Python 代码到 ESP32 REPL，读取返回 |
| `send_and_expect` | 发送代码 + 验证预期输出（主动测试） |
| `profile` | 性能分析：内存、Flash、CPU 频率、代码基准测试 |
| `upload_file` | 上传本地文件到 ESP32（mpremote） |
| `reset_esp32` | 硬件复位（RTS → EN 引脚，无需按物理键） |
| `read_serial` | 读取 ESP32 串口输出 |
| `monitor_serial` | 持续监控串口，关键词告警 + 正则触发停止 + 无限时模式 |
| `diagnose_errors` | 12 种 ESP32 常见错误模式自动诊断 |

## 典型工作流

**日常开发：**
> "上传 firmware/main.py 到 ESP32，然后复位并监控"

**看门狗模式：**
> "启动不间断监控，发现错误逐一修复，直到我说停"

**主动验证：**
> "用 send_and_expect 检查 8 个琴键频率是否准确"

**性能分析：**
> "用 profile 查看 ESP32 内存和 Flash 余量"

## 硬件环境

- **开发板**：ESP32-D0WD-V3（90mm×40mm，2层板）
- **USB 转串口**：CH9102（COM3）
- **固件**：MicroPython v1.28.0（ESP32_GENERIC-20260406-v1.28.0.bin）
- **源码目录**：`firmware/`（6 个模块，~20KB）

## 依赖

```
mcp>=1.0.0      # MCP SDK
pyserial>=3.5   # 串口通信
esptool>=4.0    # 固件烧录
mpremote        # 文件上传
python-dotenv   # 环境变量
```

## 项目结构

```
ESP32-AI-Piano/
├── mcp/                # MCP 服务器
│   ├── server.py       # 单文件 600 行
│   ├── .env            # 串口配置
│   └── README.md       # 本文档
├── firmware/           # 数字钢琴源码
│   ├── main.py         # 主程序
│   ├── buzzer.py       # 蜂鸣器
│   ├── buttons.py      # 按键
│   ├── leds.py         # LED
│   ├── piano.py        # 音阶
│   └── recorder.py     # 录制回放
├── hardware/           # 硬件文档
│   └── 修正ESP32_D0WD_硬件开发手册.md
└── ESP32_GENERIC-20260406-v1.28.0.bin  # MicroPython 固件
```
