"""
buzzer.py — 蜂鸣器 PWM 驱动模块

硬件：MLT-5020 压电蜂鸣器 @ GPIO25
电路：GPIO25 → J11 跳线 → R13 限流 → Q3(NPN) 基极
      Q3 集电极 ← B1 负极，B1 正极 ← VCC
逻辑：GPIO25 输出 PWM 高电平 → Q3 导通 → 蜂鸣器发声
      占空比设为 50%(512/1024)，频率决定音高
"""
from machine import Pin, PWM


class Buzzer:
    """蜂鸣器驱动：封装 PWM 的频率设置与启停"""

    def __init__(self, pin=25):
        # 初始化 PWM：默认 440Hz，占空比 0 = 静音
        self._pwm = PWM(Pin(pin), freq=440, duty=0)

    def play(self, freq):
        """播放指定频率（Hz）的音符"""
        self._pwm.freq(freq)       # 设置 PWM 频率 = 音符频率
        self._pwm.duty(512)        # 50% 占空比 (10-bit: 0~1023)

    def stop(self):
        """立即停止发声"""
        self._pwm.duty(0)          # 占空比归零 = 停止输出
