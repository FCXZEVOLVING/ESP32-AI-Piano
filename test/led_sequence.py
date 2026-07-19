"""
ESP32-D0WD 开发板 — LED 灯序列演示
LED2 (绿色) @ GPIO32 | LED3 (红色) @ GPIO33
共阳接法：低电平 (0) = 点亮，高电平 (1) = 熄灭

序列：
  1. 绿灯闪 3 下 (每 0.5 秒一闪)
  2. 间隔 0.5 秒
  3. 绿红交替闪各 3 下 (每 0.5 秒切换一次)
  4. 间隔 0.5 秒
  5. 红灯闪 3 下 (每 0.5 秒一闪)
"""

from machine import Pin
import time

# 初始化 LED（共阳接法：1=灭，0=亮）
green = Pin(32, Pin.OUT, value=1)
red   = Pin(33, Pin.OUT, value=1)

ON  = 0  # 低电平点亮
OFF = 1  # 高电平熄灭

# ── 阶段 1：绿灯闪 3 下 ──
print("阶段 1：绿灯闪 3 下")
for i in range(3):
    green.value(ON)
    time.sleep(0.25)
    green.value(OFF)
    time.sleep(0.25)
    print(f"  绿灯 第{i + 1} 闪")

# 阶段间隔 0.5 秒
time.sleep(0.5)

# ── 阶段 2：绿红交替闪，各 3 下 ──
print("阶段 2：绿红交替闪")
for i in range(3):
    # 绿灯亮、红灯灭
    green.value(ON)
    red.value(OFF)
    time.sleep(0.25)
    green.value(OFF)
    red.value(OFF)
    time.sleep(0.25)
    print(f"  绿灯第{i + 1}闪")

    # 红灯亮、绿灯灭
    red.value(ON)
    green.value(OFF)
    time.sleep(0.25)
    red.value(OFF)
    green.value(OFF)
    time.sleep(0.25)
    print(f"  红灯第{i + 1}闪")

# 阶段间隔 0.5 秒
time.sleep(0.5)

# ── 阶段 3：红灯闪 3 下 ──
print("阶段 3：红灯闪 3 下")
for i in range(3):
    red.value(ON)
    time.sleep(0.25)
    red.value(OFF)
    time.sleep(0.25)
    print(f"  红灯 第{i + 1} 闪")

print("序列完成！")
