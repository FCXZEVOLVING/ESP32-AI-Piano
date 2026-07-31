"""
main.py — 数字钢琴主程序 (8 键 + 录制回放 + 八度录制)
基于 ESP32-D0WD 开发板

钢琴键：GPIO5=Do 12=Re 14=Mi 18=Fa 19=Sol 21=La 22=Si 23=Do'
KEY2=八度切换 | KEY1=录制 | BOOT=播放
"""

import time
from machine import Pin

from buzzer import Buzzer
from buttons import Buttons
from leds import LEDController
from piano import Piano, GPIO_NOTE_MAP
from recorder import Recorder, OCTAVE_EVENT

# ── 初始化 ──
buzzer = Buzzer(25)
buttons = Buttons()
leds = LEDController()
piano = Piano()
recorder = Recorder()

# 回放八度回调
def on_octave():
    piano.toggle_octave()

recorder.set_octave_callback(on_octave)

# ── 启动动画 ──
leds.startup_animation()
print("=== 数字钢琴 v3.2 ===")
print(f"八度: C{piano.octave} | KEY2=切八度 | KEY1=录制 | BOOT=播放")

# ── 主循环 ──
last_note = None
last_logged_note = None

while True:
    buttons.update()
    sound_gpio = None

    # ━━━ KEY2：八度切换 ━━━
    if buttons.key2.pressed:
        piano.toggle_octave()
        # 录制中也要记录八度切换
        if recorder.is_recording:
            recorder.record_octave()
        print(f"八度 → C{piano.octave}")

    # ━━━ KEY1：录制开关 ━━━
    if buttons.key1.pressed and not recorder.is_playing:
        if recorder.is_recording:
            recorder.stop_record()
            leds.red.off()
            sound_gpio = None
            last_note = None
            print(f"录制停止 — {recorder.event_count} 事件")
        else:
            recorder.start_record()
            leds.red.on()
            # 录制开始时重置八度到 C4
            while piano.octave > 4:
                piano.toggle_octave()
            print("开始录制...")

    # ━━━ 录制模式 ━━━
    if recorder.is_recording:
        for gpio in buttons.PIANO_GPIO:
            if buttons.just_pressed(gpio):
                recorder.record(gpio, True)
            elif buttons.just_released(gpio):
                recorder.record(gpio, False)
        sound_gpio = buttons.latest_key()

    # ━━━ 回放控制 ━━━
    elif not recorder.is_recording:
        if buttons.boot.pressed and recorder.has_data:
            if recorder.is_playing and not recorder.is_paused:
                recorder.pause_playback()
                print("暂停")
            elif recorder.is_paused:
                recorder.resume_playback()
                print("继续")
            else:
                # 开始回放时重置八度
                while piano.octave > 4:
                    piano.toggle_octave()
                recorder.start_playback()
                last_note = None
                print("播放")

        if recorder.is_playing:
            gpio = recorder.update()
            if recorder.done:
                sound_gpio = None
                last_note = None
                print("回放结束")
            else:
                sound_gpio = gpio

    # ━━━ 正常弹奏模式 ━━━
    if sound_gpio is None and not recorder.is_playing and not recorder.is_recording:
        new_key = None
        for gpio in buttons.PIANO_GPIO:
            if buttons.just_pressed(gpio):
                new_key = gpio
                break
        if new_key is not None:
            sound_gpio = new_key
            last_note = new_key
        elif last_note is not None and buttons.is_pressed(last_note):
            sound_gpio = last_note
        else:
            sound_gpio = buttons.latest_key()
            if sound_gpio is not None:
                last_note = sound_gpio
            else:
                last_note = None

    # ━━━ 统一蜂鸣器 + LED + 日志 ━━━
    if sound_gpio is not None:
        note_idx = GPIO_NOTE_MAP[sound_gpio]
        freq = piano.get_freq(note_idx)
        buzzer.play(freq)
        leds.note_on()
        if sound_gpio != last_logged_note:
            print(f"♪ {piano.get_name(note_idx)} (GPIO{sound_gpio} {freq}Hz C{piano.octave})")
            last_logged_note = sound_gpio
    else:
        buzzer.stop()
        leds.note_off()
        last_logged_note = None
