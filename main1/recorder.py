"""
recorder.py — 旋律录制与回放模块
事件: (tick_ms, gpio, True=按下/False=释放)
特殊: gpio=-1 表示八度切换（只触发一次，通过游标保证）
"""

import time

OCTAVE_EVENT = -1


class Recorder:
    def __init__(self):
        self._events = []
        self._recording = False
        self._playing = False
        self._paused = False
        self._done = False
        self._start_tick = 0
        self._total_paused = 0
        self._pause_tick = 0
        self._octave_cb = None
        self._cursor = 0
        self._active_note = None

    # ── 录制 ──
    @property
    def is_recording(self):
        return self._recording


    def start_record(self):
        self._events.clear()
        self._recording = True
        self._rec_start = time.ticks_ms()

    def stop_record(self):
        self._recording = False

    def record(self, gpio, pressed):
        if self._recording:
            t = time.ticks_diff(time.ticks_ms(), self._rec_start)
            self._events.append((t, gpio, pressed))

    def record_octave(self):
        self.record(OCTAVE_EVENT, True)

    @property
    def has_data(self):
        return len(self._events) > 0

    @property
    def event_count(self):
        return len(self._events)

    # ── 回放 ──
    @property
    def is_playing(self):
        return self._playing

    @property
    def is_paused(self):
        return self._paused

    @property
    def done(self):
        return self._done

    def set_octave_callback(self, cb):
        self._octave_cb = cb

    def start_playback(self):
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
        if self._playing and not self._paused:
            self._paused = True
            self._pause_tick = time.ticks_ms()

    def resume_playback(self):
        if self._paused:
            self._total_paused += time.ticks_diff(time.ticks_ms(), self._pause_tick)
            self._paused = False

    def stop_playback(self):
        self._playing = False
        self._paused = False
        self._done = False

    def update(self):
        if self._done or not self._playing or self._paused:
            return None

        elapsed = time.ticks_diff(time.ticks_ms(), self._start_tick) - self._total_paused
        if elapsed < 0:
            elapsed = 0

        # 处理新到期的事件（游标保证每个事件只处理一次）
        while self._cursor < len(self._events):
            t, gpio, pressed = self._events[self._cursor]
            if t <= elapsed:
                self._cursor += 1
                if gpio == OCTAVE_EVENT and self._octave_cb:
                    self._octave_cb()
                elif pressed:
                    self._active_note = gpio
                elif self._active_note == gpio:
                    self._active_note = None
            else:
                break

        # 全部播完
        if self._cursor >= len(self._events):
            self._playing = False
            self._done = True
            return None

        return self._active_note

    def reset(self):
        self.stop_playback()
        self._events.clear()
        self._recording = False
