"""
buttons.py — 按键输入模块
KEY1 (K3) @ GPIO34, KEY2 (K4) @ GPIO35  — 板载功能键
GPIO 5,12,14,18,19,21,22,23            — 8 个钢琴键（外接按键到 GND）
"""

from machine import Pin
import time


class Button:
    """单个按键封装，带消抖和长按检测"""

    DEBOUNCE_MS = 30
    LONG_PRESS_MS = 800

    def __init__(self, pin, name="", use_pull=True):
        mode = Pin.IN
        pull = Pin.PULL_UP if use_pull else None
        self._pin = Pin(pin, mode, pull) if pull is not None else Pin(pin, mode)
        self._name = name or f"Pin({pin})"
        self._last_state = 1
        self._last_change = 0
        self._pressed_time = 0
        self._long_held = False
        self._just_pressed = False
        self._just_released = False
        self._was_long = False

    def update(self):
        raw = self._pin.value()
        now = time.ticks_ms()
        self._just_pressed = False
        self._just_released = False
        self._was_long = False

        if raw != self._last_state:
            if time.ticks_diff(now, self._last_change) > self.DEBOUNCE_MS:
                self._last_state = raw
                self._last_change = now
                if raw == 0:
                    self._pressed_time = now
                    self._long_held = False
                    self._just_pressed = True
                else:
                    self._just_released = True
                    self._was_long = self._long_held

        if self._last_state == 0 and not self._long_held:
            if time.ticks_diff(now, self._pressed_time) > self.LONG_PRESS_MS:
                self._long_held = True
                self._was_long = True

    @property
    def is_pressed(self):
        return self._last_state == 0

    @property
    def pressed(self):
        return self._just_pressed

    @property
    def released(self):
        return self._just_released

    @property
    def long_press(self):
        return self._was_long


class Buttons:
    """全部按键集合"""

    PIANO_GPIO = [5, 12, 14, 18, 19, 21, 22, 23]
    DEBOUNCE_MS = 20

    def __init__(self):
        self.key1 = Button(34, "KEY1", use_pull=False)   # GPIO34 输入专用脚，板载外接上拉
        self.key2 = Button(35, "KEY2", use_pull=False)   # GPIO35 输入专用脚，板载外接上拉
        self.boot = Button(0, "BOOT")   # GPIO0，板上已有 10kΩ 上拉
        # 钢琴键状态
        self._pins = {}
        self._state = {}       # 消抖后稳定状态 (0=按下)
        self._last_raw = {}    # 上次原始值
        self._last_t = {}      # 上次变化时间
        self._just_pressed = {}   # 本轮刚按下
        self._just_released = {}  # 本轮刚释放
        for gpio in self.PIANO_GPIO:
            self._pins[gpio] = Pin(gpio, Pin.IN, Pin.PULL_UP)
            self._state[gpio] = 1
            self._last_raw[gpio] = 1
            self._last_t[gpio] = 0
            self._just_pressed[gpio] = False
            self._just_released[gpio] = False

    def update(self):
        self.key1.update()
        self.key2.update()
        self.boot.update()
        now = time.ticks_ms()
        for gpio in self.PIANO_GPIO:
            self._just_pressed[gpio] = False
            self._just_released[gpio] = False
            raw = self._pins[gpio].value()
            if raw != self._last_raw[gpio]:
                self._last_raw[gpio] = raw
                self._last_t[gpio] = now
            elif time.ticks_diff(now, self._last_t[gpio]) > self.DEBOUNCE_MS:
                prev = self._state[gpio]
                if raw == 0 and prev == 1:
                    self._just_pressed[gpio] = True
                elif raw == 1 and prev == 0:
                    self._just_released[gpio] = True
                self._state[gpio] = raw

    def is_pressed(self, gpio):
        """某钢琴键是否按下"""
        return self._state[gpio] == 0

    def just_pressed(self, gpio):
        return self._just_pressed[gpio]

    def just_released(self, gpio):
        return self._just_released[gpio]

    def latest_key(self):
        """返回最新按下的钢琴键 GPIO，后按的优先"""
        best = None
        for gpio in self.PIANO_GPIO:
            if self._just_pressed[gpio]:
                return gpio  # 刚按下的立即胜出
            if self._state[gpio] == 0:
                best = gpio  # 最后一个按下的（列表从低到高）
        return best
