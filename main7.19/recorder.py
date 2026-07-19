"""
recorder.py — 旋律录制与回放模块

录制原理：记录 (时间戳, GPIO, 按下/释放) 事件序列
  时间戳 = 距录制开始的毫秒数 (ticks_diff)
  GPIO = 钢琴键引脚号，特例 OCTAVE_EVENT(-1) 表示八度切换

回放原理：记录虚拟起始时间 + 累计暂停时长
  已流逝 = 当前系统时间 - 虚拟起始 - 累计暂停
  用游标逐个消费到期事件，每个事件只处理一次
"""
import time

OCTAVE_EVENT = -1   # 八度切换事件的 GPIO 标记（不在 0~39 范围内）


# ═══════════════════════════════════════════════
#  Recorder — 录制 + 回放引擎
# ═══════════════════════════════════════════════
class Recorder:
    def __init__(self):
        self._events = []           # 事件列表：[(tick_ms, gpio, is_press), ...]
        self._recording = False     # 是否正在录制
        self._playing = False       # 是否正在回放
        self._paused = False        # 回放是否暂停
        self._done = False          # 回放是否已结束（本帧刚结束）
        self._start_tick = 0        # 回放起始的绝对时间 (ticks_ms)
        self._total_paused = 0      # 累计暂停时长 (ms)
        self._pause_tick = 0        # 本次暂停开始的绝对时间
        self._octave_cb = None      # 八度事件回调函数
        self._cursor = 0            # 回放游标：已消费到第几个事件
        self._active_note = None    # 回放中当前活跃的音符 GPIO

    # ═══════════════ 录制 ═══════════════
    @property
    def is_recording(self):
        """是否正在录制"""
        return self._recording

    def start_record(self):
        """开始录制：清空旧数据，记录起始时间"""
        self._events.clear()
        self._rec_start = time.ticks_ms()
        self._recording = True

    def stop_record(self):
        """停止录制"""
        self._recording = False

    def record(self, gpio, pressed):
        """
        记录一个按键事件。
        gpio: 按下/释放的 GPIO 引脚号
        pressed: True=按下, False=释放
        """
        if self._recording:
            # 事件时间戳 = 距录制开始的毫秒数
            t = time.ticks_diff(time.ticks_ms(), self._rec_start)
            self._events.append((t, gpio, pressed))

    def record_octave(self):
        """录制八度切换事件（内部调用 record，gpio=OCTAVE_EVENT）"""
        self.record(OCTAVE_EVENT, True)

    @property
    def has_data(self):
        """是否有录制数据"""
        return len(self._events) > 0

    @property
    def event_count(self):
        """录制的事件总数"""
        return len(self._events)

    # ═══════════════ 回放 ═══════════════
    @property
    def is_playing(self):
        """是否正在回放（含暂停）"""
        return self._playing

    @property
    def is_paused(self):
        """回放是否处于暂停状态"""
        return self._paused

    @property
    def done(self):
        """回放是否刚结束（本帧结束，用于触发清理）"""
        return self._done

    def set_octave_callback(self, cb):
        """
        设置八度事件回调：回放中遇到 OCTAVE_EVENT 时调用。
        cb 应为无参数可调用对象（如 piano.toggle_octave）。
        """
        self._octave_cb = cb

    def start_playback(self):
        """从头开始回放录制内容"""
        if not self._events:
            return
        self._playing = True
        self._paused = False
        self._done = False
        self._cursor = 0
        self._active_note = None
        self._start_tick = time.ticks_ms()
        self._total_paused = 0

    def pause_playback(self):
        """暂停回放：记录暂停时刻"""
        if self._playing and not self._paused:
            self._paused = True
            self._pause_tick = time.ticks_ms()

    def resume_playback(self):
        """
        继续回放：将本次暂停的时长累加到 _total_paused，
        这样 "已流逝时间" 会自动跳过暂停区间。
        """
        if self._paused:
            # 本次暂停时长 = 当前时间 - 暂停开始时间
            self._total_paused += time.ticks_diff(time.ticks_ms(), self._pause_tick)
            self._paused = False

    def update(self):
        """
        每帧调用一次。
        处理当前时间点之前到期的所有事件（每个事件仅处理一次）。
        返回当前应发声的 GPIO，或 None 表示静音。
        回放结束时设置 _done=True，主循环据此清理蜂鸣器。
        """
        # 已结束 / 未在播放 / 已暂停 → 静音
        if self._done or not self._playing or self._paused:
            return None

        # 计算回放已流逝时间 = 系统已过时间 - 累计暂停
        elapsed = time.ticks_diff(time.ticks_ms(), self._start_tick) - self._total_paused
        if elapsed < 0:
            elapsed = 0

        # 消费所有到期的事件（游标保证每个事件只处理一次）
        while self._cursor < len(self._events):
            t, gpio, pressed = self._events[self._cursor]
            if t <= elapsed:
                self._cursor += 1                   # 事件已消费，游标推进
                if gpio == OCTAVE_EVENT and self._octave_cb:
                    self._octave_cb()               # 触发八度切换回调
                elif pressed:
                    self._active_note = gpio         # 按下 → 记录活跃音符
                elif self._active_note == gpio:
                    self._active_note = None         # 释放匹配的活跃音符 → 静音
            else:
                break                               # 后续事件尚未到期

        # 全部事件已消费完毕 → 回放结束
        if self._cursor >= len(self._events):
            self._playing = False
            self._done = True                       # 标记"刚结束"，供主循环清理
            return None

        return self._active_note
