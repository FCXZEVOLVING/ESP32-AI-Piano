"""
piano.py — 数字钢琴核心逻辑

音阶频率表 (十二平均律, A4=440Hz)：
  Do=262  Re=294  Mi=330  Fa=349  Sol=392  La=440  Si=494

八度切换：全局八度 C4 ↔ C5，所有音符频率翻倍/减半
"""
# C4 八度基准频率（Hz）
FREQS_C4 = [262, 294, 330, 349, 392, 440, 494]

# GPIO 引脚 → 音阶索引映射（0~6=Do~Si, 7=高八度 Do）
GPIO_NOTE_MAP = {
    5:  0,   # Do
    12: 1,   # Re
    14: 2,   # Mi
    18: 3,   # Fa
    19: 4,   # Sol
    21: 5,   # La
    22: 6,   # Si
    23: 7,   # Do'（比当前八度高一个八度）
}


# ═══════════════════════════════════════════════
#  Piano — 音阶计算 + 八度管理
# ═══════════════════════════════════════════════
class Piano:
    """根据八度和音符索引计算实际输出频率"""

    def __init__(self):
        self._octave = 4   # 默认中音 C4

    def get_freq(self, note_index):
        """
        计算指定音符在当前八度下的实际频率。
        note_index: 0~6 对应 Do~Si（当前八度）
                    7 对应 Do（当前八度 +1）
        """
        base_idx = 0 if note_index == 7 else note_index  # 高音 Do 复用 Do 的基准
        extra = 1 if note_index == 7 else 0               # 高音 Do 额外升一个八度
        multiplier = 2 ** (self._octave - 4 + extra)       # 八度偏移倍率
        return FREQS_C4[base_idx] * multiplier

    def toggle_octave(self):
        """切换八度：C4 → C5 或 C5 → C4"""
        self._octave = 5 if self._octave == 4 else 4

    @property
    def octave(self):
        """当前八度编号（4=C4, 5=C5）"""
        return self._octave
