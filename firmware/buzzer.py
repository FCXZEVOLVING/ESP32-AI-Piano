"""
buzzer.py — 蜂鸣器 PWM 驱动模块
MLT-5020 压电蜂鸣器 @ GPIO25，经 NPN 晶体管 Q3 驱动
高电平 → Q3 导通 → 发声
"""

from machine import Pin, PWM
import time


class Buzzer:
    """蜂鸣器驱动类，封装 PWM 音调控制"""

    def __init__(self, pin=25):
        self._pwm = PWM(Pin(pin), freq=440, duty=0)
        self._playing = False

    def play(self, freq, duration_ms=None):
        """播放指定频率的音符"""
        self._pwm.freq(freq)
        self._pwm.duty(512)  # 50% 占空比 @ 10-bit
        self._playing = True

    def stop(self):
        """立即停止发声"""
        self._pwm.duty(0)
        self._playing = False

    @property
    def is_playing(self):
        return self._playing

    def deinit(self):
        """释放 PWM 资源"""
        self._pwm.duty(0)
        self._pwm.deinit()
