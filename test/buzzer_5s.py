"""
ESP32-D0WD 开发板 — 蜂鸣器响 5 秒后关闭
蜂鸣器 (MLT-5020) @ GPIO25，经 NPN 晶体管 (Q3) 驱动
高电平 → Q3 导通 → 发声；PWM 控制频率，占空比 50%
J11 跳线帽需保持连接状态
"""

from machine import Pin, PWM
import time

# 初始化 PWM 输出，频率 440Hz (A4 音)，初始占空比 0（静音）
buzzer = PWM(Pin(25), freq=440, duty=0)

# 发声：占空比 512（50%，10-bit 分辨率 0~1023）
buzzer.duty(512)
print("蜂鸣器已发声 (440Hz)，持续 5 秒...")

# 等待 5 秒
time.sleep(5)

# 关闭蜂鸣器
buzzer.duty(0)
buzzer.deinit()
print("蜂鸣器已关闭")
