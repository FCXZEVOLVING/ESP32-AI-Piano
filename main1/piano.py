"""
piano.py — 数字钢琴核心逻辑
8 键直映音阶 + 八度管理
"""

# C4 八度基准频率 (A4=440Hz 十二平均律)
FREQS_C4 = [262, 294, 330, 349, 392, 440, 494]

NOTE_NAMES = ["Do", "Re", "Mi", "Fa", "Sol", "La", "Si"]

# GPIO → 音阶映射（index 0~6=Do~Si, 7=高八度Do）
GPIO_NOTE_MAP = {
    5:  0,   # Do
    12: 1,   # Re
    14: 2,   # Mi
    18: 3,   # Fa
    19: 4,   # Sol
    21: 5,   # La
    22: 6,   # Si
    23: 7,   # Do (高八度)
}


class Piano:
    """数字钢琴：8 键直映 + 全局八度切换"""

    def __init__(self):
        self._octave = 4  # 默认 C4

    def get_freq(self, note_index):
        """获取指定音阶在当前八度下的频率"""
        # note_index 0~6 → C4 八度内, 7 → 高一个八度的 Do
        base_idx = note_index if note_index < 7 else 0
        base_freq = FREQS_C4[base_idx]
        octave_offset = 0 if note_index < 7 else 1
        return base_freq * (2 ** (self._octave - 4 + octave_offset))

    def get_name(self, note_index):
        if note_index < 7:
            return NOTE_NAMES[note_index]
        return "Do'"  # 高八度 Do

    def toggle_octave(self):
        """切换八度 C4↔C5，返回 'up' / 'down'"""
        if self._octave == 4:
            self._octave = 5
            return 'up'
        else:
            self._octave = 4
            return 'down'

    @property
    def octave(self):
        return self._octave
