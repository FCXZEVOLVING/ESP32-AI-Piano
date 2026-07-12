"""
ESP32-D0WD 开发板 — 红绿 LED 交替闪烁
LED2 (绿色) @ GPIO32  |  LED3 (红色) @ GPIO33
共阳接法：低电平 (0) = 亮，高电平 (1) = 灭
各闪 5 次，每次间隔 0.5s，共 10 次
"""

from machine import Pin
import time

green = Pin(32, Pin.OUT, value=1)
red   = Pin(33, Pin.OUT, value=1)

ON  = 0
OFF = 1

print("红绿 LED 交替闪烁开始...")

for i in range(5):
    # 绿灯亮，红灯灭
    green.value(ON)
    red.value(OFF)
    time.sleep(0.5)

    # 绿灯灭，红灯亮
    green.value(OFF)
    red.value(ON)
    time.sleep(0.5)

    print(f"  第{i + 1}轮")

# 全部熄灭
green.value(OFF)
red.value(OFF)
print("完成！")
