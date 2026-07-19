"""
ESP32-D0WD 开发板 — 按键控制 LED + 蜂鸣器
KEY2 (K4) @ GPIO34：按下 → 绿灯亮，松开 → 绿灯灭
KEY1 (K3) @ GPIO35：按住 → 蜂鸣器循环发出 Do-Re-Mi-Fa-Sol-La-Si
LED2 (绿色) @ GPIO32：共阳接法，低电平 (0) 点亮
蜂鸣器 @ GPIO25：PWM 驱动（需 J11 跳线帽）
"""

from machine import Pin, PWM
import time

# 按键（外部上拉，未按时=1，按下=0）
key2 = Pin(34, Pin.IN)  # KEY2 按键 → 控制绿灯
key1 = Pin(35, Pin.IN)  # KEY1 按键 → 控制蜂鸣器

# 绿色 LED（共阳：0=亮，1=灭）
led_green = Pin(32, Pin.OUT, value=1)

# 蜂鸣器 PWM
buzzer = PWM(Pin(25), freq=440, duty=0)

# 音阶（十二平均律，A4=440Hz）
NOTES = [
    (262, "Do"),   # C4
    (294, "Re"),   # D4
    (330, "Mi"),   # E4
    (349, "Fa"),   # F4
    (392, "Sol"),  # G4
    (440, "La"),   # A4
    (494, "Si"),   # B4
]

NOTE_DURATION = 1.0       # 每个音符持续 1 秒
TICK = 0.05               # 50ms 检测一次按键变化

print("Ready: KEY2=GreenLED | KEY1=DoReMiFaSolLaSi")

note_index = 0
elapsed = 0.0
was_pressed = False

while True:
    # KEY2 → 绿灯（实时响应）
    led_green.value(0 if key2.value() == 0 else 1)

    # KEY1 → 循环播放音阶
    if key1.value() == 0:
        if not was_pressed:
            # 刚按下，从头开始
            note_index = 0
            elapsed = 0.0
            was_pressed = True
            freq, name = NOTES[note_index]
            buzzer.freq(freq)
            buzzer.duty(512)

        if elapsed >= NOTE_DURATION:
            # 切换到下一个音
            elapsed = 0.0
            note_index = (note_index + 1) % len(NOTES)
            freq, name = NOTES[note_index]
            buzzer.freq(freq)
            buzzer.duty(512)

        elapsed += TICK
        time.sleep(TICK)
    else:
        buzzer.duty(0)
        note_index = 0
        elapsed = 0.0
        was_pressed = False
        time.sleep(TICK)
