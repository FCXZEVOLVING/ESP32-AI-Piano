"""
main.py — 数字钢琴主程序入口 (v3.2 精简版)
基于 ESP32-D0WD 开发板，MicroPython 固件

════════════ 按键映射 ════════════
  钢琴键 (8 键直映):
    GPIO5=Do  12=Re  14=Mi  18=Fa  19=Sol  21=La  22=Si  23=Do'
  功能键:
    KEY2 @ GPIO34 — 八度切换 C4↔C5（录制中亦可使用）
    KEY1 @ GPIO35 — 录制 / 停止录制（红灯常亮 = 录制中）
    BOOT @ GPIO0  — 播放 / 暂停 / 继续

════════════ 架构 ════════════
  所有模式（录制/回放/正常弹奏）只设置 sound_gpio 变量，
  蜂鸣器和 LED 在循环末尾统一根据 sound_gpio 控制。
  这保证了蜂鸣器不会漏关。
"""

from buzzer import Buzzer
from buttons import Buttons
from leds import LEDController
from piano import Piano, GPIO_NOTE_MAP
from recorder import Recorder, OCTAVE_EVENT

# ═══════════ 模块初始化 ═══════════
buzzer = Buzzer(25)         # 蜂鸣器 @ GPIO25
buttons = Buttons()         # 全部按键（功能键 + 8 钢琴键）
leds = LEDController()      # 绿灯（音符）+ 红灯（录制 / 启动动画）
piano = Piano()             # 音阶计算 + 八度管理
recorder = Recorder()       # 录制 / 回放引擎

# ═══════════ 回放八度回调 ═══════════
# 回放中遇到 OCTAVE_EVENT 时，recorder 会调用此函数切换八度
recorder.set_octave_callback(piano.toggle_octave)

# ═══════════ 启动动画 ═══════════
leds.startup_animation()    # 红绿交替闪 3 次
print("=== 数字钢琴 v3.2 ===")
print("KEY2=八度 | KEY1=录制 | BOOT=播放")

# ═══════════════════════════════════════════════
#  主循环
#  每个迭代 = 1 帧，顺序执行以下阶段：
#    1. 读取按键   2. 八度切换   3. 录制控制
#    4. 录制模式   5. 回放控制   6. 回放模式
#    7. 正常弹奏   8. 统一输出蜂鸣器 + LED
# ═══════════════════════════════════════════════
last_note = None   # 正常弹奏模式下上一次的活跃音符 GPIO

while True:
    # ── 第 1 步：刷新所有按键状态（消抖 + 边沿检测）──
    buttons.update()
    sound_gpio = None   # 本轮应发声的 GPIO，None=静音。所有阶段只修改此变量

    # ── 第 2 步：KEY2 八度切换 ──
    if buttons.key2.pressed:
        piano.toggle_octave()
        if recorder.is_recording:
            recorder.record_octave()    # 录制中也记录八度切换事件
        print(f"八度 → C{piano.octave}")

    # ── 第 3 步：KEY1 录制开关 ──
    if buttons.key1.pressed and not recorder.is_playing:
        if recorder.is_recording:
            # 停止录制
            recorder.stop_record()
            leds.red.off()              # 红灯灭
            sound_gpio = None            # 强制静音（避免残留）
            last_note = None
            print(f"录制停止 — {recorder.event_count} 事件")
        else:
            # 开始录制：重置八度到 C4，清空旧数据
            while piano.octave > 4:
                piano.toggle_octave()
            recorder.start_record()
            leds.red.on()               # 红灯常亮 = 录制中
            print("开始录制...")

    # ── 第 4 步：录制模式（录制按键事件 + 实时发声）──
    if recorder.is_recording:
        # 记录每个钢琴键的按下 / 释放事件
        for gpio in buttons.PIANO_GPIO:
            if buttons.just_pressed(gpio):
                recorder.record(gpio, True)
            elif buttons.just_released(gpio):
                recorder.record(gpio, False)
        # 实时发声（后按的键优先）
        sound_gpio = buttons.latest_key()

    # ── 第 5 步 + 第 6 步：回放控制 + 回放模式（仅在非录制时）──
    elif not recorder.is_recording:
        # 第 5 步：BOOT 键控制播放 / 暂停 / 继续
        if buttons.boot.pressed and recorder.has_data:
            if recorder.is_playing and not recorder.is_paused:
                recorder.pause_playback()
                print("暂停")
            elif recorder.is_paused:
                recorder.resume_playback()
                print("继续")
            else:
                # 开始播放：重置八度到 C4（让录制时的 OCTAVE_EVENT 从头驱动）
                while piano.octave > 4:
                    piano.toggle_octave()
                recorder.start_playback()
                last_note = None
                print("播放")

        # 第 6 步：回放中 → 从 recorder 获取当前应发声的 GPIO
        if recorder.is_playing:
            gpio = recorder.update()
            if recorder.done:
                # 回放刚结束：强制静音
                sound_gpio = None
                last_note = None
                print("回放结束")
            else:
                sound_gpio = gpio    # 可能是 GPIO 数字或 None（静音）

    # ── 第 7 步：正常弹奏模式（非录制、非回放时）──
    if sound_gpio is None and not recorder.is_playing and not recorder.is_recording:
        # 检测刚按下的新键（边沿触发）
        new_key = None
        for gpio in buttons.PIANO_GPIO:
            if buttons.just_pressed(gpio):
                new_key = gpio
                break

        if new_key is not None:
            # 新键按下 → 立即切换
            sound_gpio = new_key
            last_note = new_key
        elif last_note is not None and buttons.is_pressed(last_note):
            # 上一轮的键仍被按住 → 保持
            sound_gpio = last_note
        else:
            # 检查是否有别的键被按住
            sound_gpio = buttons.latest_key()
            if sound_gpio is not None:
                last_note = sound_gpio
            else:
                last_note = None

    # ── 第 8 步：统一输出 — 根据 sound_gpio 控制蜂鸣器 + 绿灯 ──
    if sound_gpio is not None:
        freq = piano.get_freq(GPIO_NOTE_MAP[sound_gpio])
        buzzer.play(freq)
        leds.note_on()
    else:
        buzzer.stop()
        leds.note_off()
