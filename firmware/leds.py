"""
leds.py — LED 控制模块
LED2 (绿) @ GPIO32 — 共阳接法，低电平点亮
LED3 (红) @ GPIO33 — 共阳接法，低电平点亮
"""

from machine import Pin
import time


class LED:
    """单个 LED 封装"""

    def __init__(self, pin, name=""):
        self._pin = Pin(pin, Pin.OUT, value=1)  # 默认灭
        self._name = name

    def on(self):
        """点亮"""
        self._pin.value(0)

    def off(self):
        """熄灭"""
        self._pin.value(1)

    def toggle(self):
        self._pin.value(1 - self._pin.value())

    @property
    def is_on(self):
        return self._pin.value() == 0


class LEDController:
    """板上 LED 控制器"""

    def __init__(self):
        self.green = LED(32, "Green")
        self.red = LED(33, "Red")

    def note_on(self):
        """音符响起时：绿灯亮"""
        self.green.on()

    def note_off(self):
        """音符结束时：绿灯灭"""
        self.green.off()

    def set_octave_indicator(self, octave):
        """八度指示：C5=红灯亮, C4=红灯灭"""
        if octave >= 5:
            self.red.on()
        else:
            self.red.off()

    def startup_animation(self):
        """启动动画：红绿交替闪烁"""
        for _ in range(3):
            self.green.on()
            self.red.off()
            time.sleep(0.15)
            self.green.off()
            self.red.on()
            time.sleep(0.15)
        self.green.off()
        self.red.off()

    def all_off(self):
        self.green.off()
        self.red.off()
