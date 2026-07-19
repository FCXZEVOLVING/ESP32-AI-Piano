"""
ESP32-D0WD 开发板 — 绿色 LED 常亮 5 秒后熄灭
LED2 (绿色) @ GPIO32，共阳接法：低电平点亮，高电平熄灭
"""

from machine import Pin
import time

# 初始化 GPIO32 为输出，初始状态：高电平（LED 灭）
led_green = Pin(32, Pin.OUT, value=1)

# 点亮 LED（拉低 GPIO32）
led_green.value(0)
print("绿色 LED 已点亮，持续 5 秒...")

# 等待 5 秒
time.sleep(5)

# 熄灭 LED（拉高 GPIO32）
led_green.value(1)
print("绿色 LED 已熄灭")
