# -*- coding: utf-8 -*-
"""짧은 알림 (vr0.1.0.009) — 상태 막대 문구 대신 창 아래쪽 가운데에 잠깐 떴다가 사라짐 (2.5초)"""
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QLabel

SHOW_MS = 2500
BOTTOM_GAP = 100          # 아래 재생 막대 위 (재생 막대를 못 찾을 때 · 10pt 기준 px)


class Toast(QLabel):
    def __init__(self, host):
        super().__init__(host, objectName="toast")
        self.host = host
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        self._t = QTimer(self, singleShot=True, interval=SHOW_MS, timeout=self.hide)

    def show_msg(self, text: str, ms: int = SHOW_MS):
        if not text:
            return
        self.setText(text)
        self.adjustSize()
        w, h = self.width(), self.height()
        hw, hh = self.host.width(), self.host.height()
        self.move(max(8, (hw - w) // 2), max(8, self._bottom(hh) - h))
        self.raise_()
        self.show()
        self._t.start(ms)

    def _bottom(self, hh: int) -> int:
        """v035 (f63 F3): 알림 아래 끝 = 재생 막대 바로 위. 전: 창 아래에서 100px 고정 → 큰 글자(막대가 높아짐)에서
        재생 버튼을 가림. 막대가 없으면(클래식 배치) 전처럼 아래에서 100px × 글자 배율"""
        from PyQt6.QtCore import QPoint
        from PyQt6.QtWidgets import QWidget
        from . import metrics
        bar = self.host.findChild(QWidget, "playerBar")
        if bar is not None and bar.isVisible():
            return bar.mapTo(self.host, QPoint(0, 0)).y() - metrics.dp(10)
        return hh - metrics.dp(BOTTOM_GAP)
