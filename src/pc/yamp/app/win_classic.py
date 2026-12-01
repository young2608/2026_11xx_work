"""MainWindow 클래식(Winamp) 배치 — v008 까지의 모양 (보기 → 배치 → 클래식, 다시 시작하면 적용)"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QSplitter, QTabWidget, QVBoxLayout, QWidget

from ..ui import icons, metrics, tips
from ..ui.section import Section


class ClassicMixin:
    # ================================================= 클래식 배치 (v008 모양)
    def _arrange_classic(self, root):
        """클래식 배치 — v036 (f64 R1): 67줄 → 위 패널(지금 재생 · 버튼 줄) · 아래 나눔(목록 탭 | 가사) (만드는 순서 같음)"""
        v = QVBoxLayout(root)
        metrics.margins(v, 6, 6, 6, 6)
        metrics.spacing(v, 6)
        v.addWidget(self._classic_top())
        v.addWidget(self._classic_split(), 1)
        self.pages = None
        self.side = None
        self.bar_cover = self.bar_title = self.bar_sub = self.bar_pos = self.bar_dur = None
        self.b_panel_lyrics = self.b_panel_queue = None

    def _classic_top(self):
        """위 패널: 지금 재생(LCD · 표지 · 제목 · 파형) + 버튼 줄"""
        top = QFrame(objectName="topPanel")
        tv = QVBoxLayout(top)
        metrics.margins(tv, 8, 4, 8, 8)
        now = QWidget()
        nv = QVBoxLayout(now)
        nv.setContentsMargins(0, 0, 0, 0)
        row1 = QHBoxLayout()
        lcd = QFrame(objectName="lcd")
        lh = QHBoxLayout(lcd)
        metrics.margins(lh, 4, 2, 4, 2)
        lh.addWidget(self.lcd)
        lh.addWidget(self.spec, 1)
        row1.addWidget(lcd, 0)
        metrics.fix(self.cover, 52, 52)
        row1.addWidget(self.cover)
        right = QVBoxLayout()
        right.addWidget(self.title)
        right.addWidget(self.info)
        row1.addLayout(right, 1)
        nv.addLayout(row1)
        nv.addWidget(self.seek)
        self.sec_now = Section("지금 재생", "main.now", self.cfg, now, card=False)
        tv.addWidget(self.sec_now)
        tv.addLayout(self._classic_buttons())
        return top

    def _classic_buttons(self):
        """버튼 줄: 재생 조작 · 셔플/반복 · 볼륨 · 도구 · 검색"""
        row3 = QHBoxLayout()
        self.b_play.clicked.disconnect()
        self.b_play.clicked.connect(self.ctrl.play)
        tips.apply(self.b_play, "play")
        for b in (self.b_prev, self.b_play, self.b_pause, self.b_stop, self.b_next, self.b_open):
            row3.addWidget(b)
        row3.addSpacing(10)
        for b in (self.b_shuf, self.b_rep):
            row3.addWidget(b)
        row3.addSpacing(10)
        row3.addWidget(self.b_mute)
        row3.addWidget(self.vol)
        row3.addStretch(1)
        for b in (self.b_like, self.b_ab, self.b_speed, self.b_sleep, self.b_mini, self.b_miniplayer, self.b_help):
            row3.addWidget(b)
        row3.addWidget(self.search)
        return row3

    def _classic_split(self):
        """아래: 목록 탭(재생목록 · 추천 · 라이브러리 · 대기열 · 폴더 · 사운드) | 가사"""
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.listv, "재생목록")
        self.tabs.addTab(self.home, "추천")
        self.tabs.addTab(self.libv, "라이브러리")
        self.tabs.addTab(self.queuev, "대기열")
        self.tabs.addTab(self.folderv, "폴더")
        self.tabs.addTab(self.soundv, "사운드")
        for i, name in ((4, "folder"), (5, "eq")):           # 탭 아이콘: 테마가 바뀌면 다시 칠함
            icons.bind(self.tabs, lambda ic, i=i: self.tabs.setTabIcon(i, ic), name, "dim")
        self.sec_lists = Section("목록", "main.lists", self.cfg, self.tabs)
        self.sec_lyrics = Section("가사", "main.lyrics", self.cfg, self.lyv)
        self.sec_lyrics.toggled.connect(self._on_lyrics_fold)
        self.split.addWidget(self.sec_lists)
        self.split.addWidget(self.sec_lyrics)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 1)
        return self.split
