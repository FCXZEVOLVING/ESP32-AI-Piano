"""
leds.py — LED 控制模块

LED2 (绿) @ GPIO32 — 共阳接法：VCC → LED → R10 → GPIO32
                      低电平 (0) = 点亮，高电平 (1) = 熄灭
LED3 (红) @ GPIO33 — 共阳接法：VCC → LED → R11 → GPIO33
                      低电平 (0) = 点亮，高电平 (1) = 熄灭
"""
from machine import Pin
import time


# ═══════════════════════════════════════════════
#  LED — 单个 LED 封装
# ═══════════════════════════════════════════════
class LED:
    """单个 LED 控制（共阳接法：低电平亮）"""

    def __init__(self, pin):
        # 初始化为高电平（熄灭状态）
        self._pin = Pin(pin, Pin.OUT, value=1)

    def on(self):
        """点亮 LED（拉低 GPIO）"""
        self._pin.value(0)

    def off(self):
        """熄灭 LED（拉高 GPIO）"""
        self._pin.value(1)


# ═══════════════════════════════════════════════
#  LEDController — 板上 LED 综合控制
# ═══════════════════════════════════════════════
class LEDController:
    """管理绿灯（音符反馈）和红灯（录制指示 / 启动动画）"""

    def __init__(self):
        self.green = LED(32)   # 绿色：音符播放时亮
        self.red = LED(33)     # 红色：录制时常亮 / 启动动画

    def note_on(self):
        """音符响起 → 绿灯亮"""
        self.green.on()

    def note_off(self):
        """音符停止 → 绿灯灭"""
        self.green.off()

    def startup_animation(self):
        """
        上电启动动画：红绿交替闪烁 3 次（每次 150ms），
        最后全部熄灭。
        """
        for _ in range(3):
            self.green.on()
            self.red.off()
            time.sleep(0.15)
            self.green.off()
            self.red.on()
            time.sleep(0.15)
        self.green.off()
        self.red.off()
