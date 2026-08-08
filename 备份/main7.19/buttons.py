"""
buttons.py — 按键输入模块

板载功能键（带消抖 + 边沿检测）：
  KEY1 (K3) @ GPIO34 — 仅输入，外接 R9=1kΩ 上拉至 VCC，按下→GND=0
  KEY2 (K4) @ GPIO35 — 仅输入，外接 R12=1kΩ 上拉至 VCC，按下→GND=0
  BOOT (K1) @ GPIO0  — 外接 10kΩ 上拉，按下→GND=0

钢琴键（外接按键到 GND，启用 ESP32 内部上拉）：
  GPIO 5, 12, 14, 18, 19, 21, 22, 23 — 共 8 键
"""
from machine import Pin
import time


# ═══════════════════════════════════════════════
#  Button — 单个按键封装（用于板载 KEY1/KEY2/BOOT）
# ═══════════════════════════════════════════════
class Button:
    """带软件消抖 + 边沿检测的按键"""

    DEBOUNCE_MS = 30      # 消抖时间：30ms 内变化视为抖动

    def __init__(self, pin):
        # 配置为输入 + 内部上拉，未按时读到 1，按下读到 0
        self._pin = Pin(pin, Pin.IN, Pin.PULL_UP)
        self._last_state = 1         # 上次消抖后的稳定状态
        self._last_change = 0        # 上次电平变化的时间 (ticks_ms)
        self._just_pressed = False   # 本帧是否刚按下（下降沿）

    def update(self):
        """每帧调用一次，更新按键状态并检测边沿"""
        raw = self._pin.value()          # 读当前引脚电平
        now = time.ticks_ms()
        self._just_pressed = False       # 重置边沿标记

        # 检测电平变化
        if raw != self._last_state:
            # 只有超过消抖时间的变化才认为是有效按下/释放
            if time.ticks_diff(now, self._last_change) > self.DEBOUNCE_MS:
                self._last_state = raw
                self._last_change = now
                if raw == 0:             # 电平 高→低 = 按下
                    self._just_pressed = True

    @property
    def is_pressed(self):
        """当前是否被按住（消抖后状态）"""
        return self._last_state == 0

    @property
    def pressed(self):
        """本帧是否刚按下（仅在按下的那一帧为 True）"""
        return self._just_pressed


# ═══════════════════════════════════════════════
#  Buttons — 全部按键集合（功能键 + 8 钢琴键）
# ═══════════════════════════════════════════════
class Buttons:
    """统一管理所有按键的输入与状态"""

    # 8 个钢琴键的 GPIO 引脚列表
    PIANO_GPIO = [5, 12, 14, 18, 19, 21, 22, 23]
    DEBOUNCE_MS = 20  # 钢琴键消抖时间（比功能键更短，保证手感）

    def __init__(self):
        # ── 板载功能键 ──
        self.key1 = Button(34)   # KEY1 按键
        self.key2 = Button(35)   # KEY2 按键
        self.boot = Button(0)    # BOOT 按键

        # ── 8 个钢琴键：独立消抖状态机 ──
        self._pins = {}             # Pin 对象
        self._state = {}            # 消抖后的稳定状态（0=按下, 1=释放）
        self._last_raw = {}         # 上一次读取的原始电平
        self._last_t = {}           # 电平变化的时间戳
        self._just_pressed = {}     # 本帧刚按下标记
        self._just_released = {}    # 本帧刚释放标记
        for gpio in self.PIANO_GPIO:
            self._pins[gpio] = Pin(gpio, Pin.IN, Pin.PULL_UP)
            self._state[gpio] = 1
            self._last_raw[gpio] = 1
            self._last_t[gpio] = 0
            self._just_pressed[gpio] = False
            self._just_released[gpio] = False

    def update(self):
        """每帧调用：更新全部按键状态"""
        # 功能键状态更新
        self.key1.update()
        self.key2.update()
        self.boot.update()

        # 钢琴键状态更新（逐个消抖 + 边沿检测）
        now = time.ticks_ms()
        for gpio in self.PIANO_GPIO:
            self._just_pressed[gpio] = False
            self._just_released[gpio] = False
            raw = self._pins[gpio].value()

            if raw != self._last_raw[gpio]:
                # 电平变化，记录时间戳
                self._last_raw[gpio] = raw
                self._last_t[gpio] = now
            elif time.ticks_diff(now, self._last_t[gpio]) > self.DEBOUNCE_MS:
                # 消抖通过，更新稳定状态并检测边沿
                prev = self._state[gpio]
                if raw == 0 and prev == 1:
                    self._just_pressed[gpio] = True   # 下降沿 = 按下
                elif raw == 1 and prev == 0:
                    self._just_released[gpio] = True  # 上升沿 = 释放
                self._state[gpio] = raw

    # ── 钢琴键查询接口 ──
    def is_pressed(self, gpio):
        """指定 GPIO 的钢琴键当前是否被按住"""
        return self._state[gpio] == 0

    def just_pressed(self, gpio):
        """指定 GPIO 的钢琴键是否在本帧刚被按下"""
        return self._just_pressed[gpio]

    def just_released(self, gpio):
        """指定 GPIO 的钢琴键是否在本帧刚被释放"""
        return self._just_released[gpio]

    def latest_key(self):
        """
        返回当前应发声的钢琴键 GPIO。
        优先级：刚按下的 > 正在按住中的最后一个（从低 GPIO 往高扫）
        所有键都松开时返回 None。
        """
        for gpio in self.PIANO_GPIO:
            if self._just_pressed[gpio]:
                return gpio                  # 刚按下的键立即胜出
        best = None
        for gpio in self.PIANO_GPIO:
            if self._state[gpio] == 0:
                best = gpio                  # 最后一个被按住的键
        return best
