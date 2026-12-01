"""아래 재생 막대 (vr0.1.0.058, f85 M3 — win_layout.py 에서 나눔, 만드는 순서 · 배치 같음)

│ 표지 제목 ♡ │ ⤨ ⏮ (▶) ⏭ ⟳  ─ 파형 ─ │ 가사 대기열 ┃ AB 속도 슬립 ┃ 🔊━ ┃ 미니 ⋯ │
   _bar_left        _bar_mid                       _bar_right
"""
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..ui import metrics
from ..ui.iconbutton import IconButton
from ..ui.widgets import ElideLabel


class PlayBarMixin:
    def _player_bar(self):
        """아래 재생 막대 — v036 (f64 R1): 75줄 → 왼쪽 · 가운데 · 오른쪽 3개 (만드는 순서 · 배치 같음)"""
        bar = QFrame(objectName="playerBar")
        metrics.fix(bar, height=84)
        h = QHBoxLayout(bar)
        metrics.margins(h, 12, 6, 12, 6)
        metrics.spacing(h, 10)
        h.addWidget(self._bar_left())
        h.addLayout(self._bar_mid(), 1)
        h.addWidget(self._bar_right())
        return bar

    def _bar_left(self):
        """왼쪽: 표지 · 제목 · 가수/형식 · 좋아요"""
        left = QHBoxLayout()
        self.bar_cover = QLabel()
        metrics.fix(self.bar_cover, 52, 52)
        self.bar_cover.setScaledContents(True)
        left.addWidget(self.bar_cover)
        tv = QVBoxLayout()
        tv.setSpacing(0)
        self.bar_title = ElideLabel("yMp3Player", objectName="barTitle")      # v016: 길면 … (잘림 없음)
        self.bar_sub = ElideLabel("", objectName="barSub")
        for lb in (self.bar_title, self.bar_sub):
            metrics.fix(lb, max_w=220)
            metrics.fix(lb, min_w=40)
        tv.addStretch(1)
        tv.addWidget(self.bar_title)
        tv.addWidget(self.bar_sub)
        tv.addStretch(1)
        left.addLayout(tv)
        left.addWidget(self.b_like)
        lw = QWidget()
        lw.setLayout(left)
        metrics.fix(lw, min_w=190, max_w=320)
        return lw

    def _bar_mid(self):
        """가운데: 조작 + 파형 시크바"""
        mid = QVBoxLayout()
        metrics.spacing(mid, 2)
        row = QHBoxLayout()
        row.addStretch(1)
        self.b_play.setObjectName("playBig")
        self.b_play.set_colors("on_fill", "on_fill")        # 노랑→주황 채움 위 아이콘
        for b in (self.b_shuf, self.b_prev, self.b_play, self.b_next, self.b_rep):
            row.addWidget(b)
        row.addStretch(1)
        mid.addLayout(row)
        srow = QHBoxLayout()
        self.bar_pos = QLabel("0:00", objectName="barTime")
        self.bar_dur = QLabel("0:00", objectName="barTime")
        metrics.fix(self.seek, height=max(24, min(80, int(self.cfg["wave_height"]))))   # v017: 곡 파형 높이 (config wave_height)
        srow.addWidget(self.bar_pos)
        srow.addWidget(self.seek, 1)
        srow.addWidget(self.bar_dur)
        mid.addLayout(srow)
        return mid

    def _bar_right(self):
        """오른쪽: 패널 · A-B · 속도 · 슬립 · 볼륨 · 미니 · 더보기 (그룹 사이 구분선)"""
        self.b_panel_lyrics = IconButton("lyrics", "panel_lyrics", lambda: self.toggle_panel("lyrics"), checkable=True)
        self.b_panel_queue = IconButton("queue", "panel_queue", lambda: self.toggle_panel("queue"), checkable=True)
        right = QHBoxLayout()
        metrics.spacing(right, 2)

        def bsep():                                          # v014: 그룹 구분선 [패널] ┃ [재생 도구] ┃ [볼륨] ┃ [창]
            f = QFrame(objectName="barSep")
            metrics.fix(f, 1, 22)
            right.addSpacing(4)
            right.addWidget(f)
            right.addSpacing(4)
        for b in (self.b_panel_lyrics, self.b_panel_queue):
            right.addWidget(b)
        bsep()
        for b in (self.b_ab, self.b_speed, self.b_sleep):
            right.addWidget(b)
        bsep()
        right.addWidget(self.b_mute)
        right.addWidget(self.vol)
        bsep()
        right.addWidget(self.b_miniplayer)
        right.addWidget(self.b_more)
        rw = QWidget()
        rw.setLayout(right)
        return rw
