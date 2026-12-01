# -*- coding: utf-8 -*-
"""비주얼라이저 블럭 '형태 줄' (vr0.1.0.042, f72 V1) — 그래프 형태를 비주얼라이저 블럭 안에서 바로 보고 고름
  [지금 형태 이름]  세부 모양 칩 …  |  움직임 보통 · 강하게 · 최대
  (전: 스펙트럼 막대 모양은 스펙트럼 버튼을 '한 번 더' 눌러야 바뀌고 이름은 잠깐만 보였음 · 움직임 강도 없음)
  모양 · 강도는 VisBlock 이 cfg 에 저장 (vis_bar_style · vis_sub_style · vis_motion)"""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QWidget

from ..domain.vis_motion import (MODE_NAMES, SUB_NAMES, SUB_STYLES, VIS_MOTION_NAMES, VIS_MOTIONS, VIS_SPEED_NAMES,
                                 VIS_SPEEDS)
from . import metrics


class VisForm(QWidget):
    subChosen = pyqtSignal(str)          # 세부 모양 (지금 모드의)
    motionChosen = pyqtSignal(str)
    speedChosen = pyqtSignal(str)        # v043 (f75): 조금 느림 · 보통 · 빠름

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("visForm")
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        metrics.spacing(h, 4)
        self.name = QLabel(objectName="visFormName")
        h.addWidget(self.name)
        self.sub_row = QHBoxLayout()
        metrics.spacing(self.sub_row, 2)
        h.addLayout(self.sub_row)
        h.addStretch(1)
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setObjectName("visFormSep")
        h.addWidget(sep)
        h.addWidget(QLabel("움직임", objectName="visFormName"))
        self.motion_btns = {}
        for m in VIS_MOTIONS:
            b = self._chip(VIS_MOTION_NAMES[m], lambda _=False, m=m: self.motionChosen.emit(m))
            b.setToolTip({"normal": "예전처럼 차분하게", "strong": "강조 + 자동 키움",
                          "max": "가장 많이 움직임 (기본) — 박자마다 크게 출렁"}[m])
            self.motion_btns[m] = b
            h.addWidget(b)
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.VLine)
        sep2.setObjectName("visFormSep")
        h.addWidget(sep2)
        h.addWidget(QLabel("속도", objectName="visFormName"))
        self.speed_btns = {}
        for sp in VIS_SPEEDS:
            b = self._chip(VIS_SPEED_NAMES[sp], lambda _=False, sp=sp: self.speedChosen.emit(sp))
            b.setToolTip({"slow": "부드럽게 — 내려올 때 0.5초", "normal": "기본 — 내려올 때 0.25초",
                          "fast": "가장 빠르게 — 내려올 때 0.1초 (v042 값)"}[sp])
            self.speed_btns[sp] = b
            h.addWidget(b)
        self.sub_btns = {}

    def _chip(self, text, slot):
        b = QToolButton(objectName="chip")
        b.setText(text)
        b.setCheckable(True)
        b.setAutoRaise(True)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(slot)
        return b

    def refresh(self, mode: str, sub: str, motion: str, speed: str = "normal"):
        """모드가 바뀌면 세부 칩을 다시 만듦 · 고른 칩만 눌린 상태"""
        self.name.setText(MODE_NAMES.get(mode, mode))
        styles = SUB_STYLES.get(mode, ())
        if tuple(self.sub_btns) != tuple(styles):
            for b in self.sub_btns.values():
                self.sub_row.removeWidget(b)
                b.deleteLater()
            self.sub_btns = {}
            for st in styles:
                b = self._chip(SUB_NAMES.get(st, st), lambda _=False, st=st: self.subChosen.emit(st))
                self.sub_btns[st] = b
                self.sub_row.addWidget(b)
        for st, b in self.sub_btns.items():
            b.setChecked(st == sub)
        for m, b in self.motion_btns.items():
            b.setChecked(m == motion)
        for sp, b in self.speed_btns.items():
            b.setChecked(sp == speed)
