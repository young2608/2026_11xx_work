# -*- coding: utf-8 -*-
"""접기/펼치기 블럭 Section (vr0.1.0.019 R5 — ui/neon.py 에서 나눔)
제목 줄(▸/▾) 클릭으로 본문 숨김 · 상태는 cfg["folds"] 에 저장 · 제목 줄 오른쪽에 버튼 붙이기
v042 (f71 B): 크기 3단계 — 최소(제목 줄만 = 접기) · 중간(기본) · 최대(같은 줄의 다른 블럭을 잠시 숨기고 화면 가득)
  제목 줄 클릭 = 최소 ⇄ 중간 (예전과 같음) · 오른쪽 ⤢ = 최대 ⇄ 이전 · 제목 줄 오른쪽 클릭 = 최소 / 중간 / 최대 메뉴 · Esc = 최대에서 돌아가기
  최대인 블럭 키는 cfg["block_max"] (다음 실행에도)"""
from PyQt6 import sip
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QMenu, QSplitter, QToolButton, QVBoxLayout, QWidget

def _get(cfg, k: str) -> str:
    try:
        return str(cfg[k] or "")
    except (KeyError, TypeError):
        return ""


SIZE_NAMES = {"min": "최소 (제목만)", "mid": "중간 (기본)", "max": "최대 (화면 가득)"}

from . import icons, metrics


# ---------------------------------------------------------------- 접기/펼치기 블록
class Section(QFrame):
    """제목 줄 + 본문. cfg 를 주면 cfg["folds"][key] 에 접힘 상태 저장"""
    toggled = pyqtSignal(bool)
    maxChanged = pyqtSignal(bool)

    def __init__(self, title: str, key: str, cfg=None, body: QWidget | None = None, card: bool = True, parent=None):
        super().__init__(parent)
        if card:
            self.setObjectName("card")
        self.key, self.cfg = key, cfg
        v = QVBoxLayout(self)
        metrics.margins(v, 8, 4, 8, 6)
        metrics.spacing(v, 2)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        self.btn = QToolButton(objectName="secHeader")
        self.btn.setText(title)
        self.btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        metrics.fix(self.btn, icon=14)                           # v023: 글자 크기를 따라 (10pt = 14px 그대로)
        self.btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn.setToolTip("접기 / 펼치기")
        self.btn.clicked.connect(self.toggle)
        self.btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.btn.customContextMenuRequested.connect(lambda _p: self.show_size_menu())
        head.addWidget(self.btn)
        head.addStretch(1)
        self.b_max = QToolButton(objectName="secMax")              # v042 (f71 B): 최대 ⇄ 이전
        self.b_max.setAutoRaise(True)
        metrics.fix(self.b_max, icon=14)
        self.b_max.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_max.clicked.connect(lambda: self.set_max(not self._max))
        head.addWidget(self.b_max)
        self.head = head
        self._max = False
        self._hidden: list = []
        self._split_sizes = None
        self._esc = QShortcut(QKeySequence("Escape"), self, context=Qt.ShortcutContext.WindowShortcut)
        self._esc.setEnabled(False)
        self._esc.activated.connect(lambda: self.set_max(False))
        v.addLayout(head)
        self.body = body if body is not None else QWidget()      # (QListWidget 처럼 len()=0 이면 거짓 → or 쓰면 안 됨, v015)
        v.addWidget(self.body, 1)
        folds = (cfg["folds"] or {}) if cfg is not None else {}
        self._open = not folds.get(key, False)
        self._apply()
        if cfg is not None and key and _get(cfg, "block_max") == key:
            QTimer.singleShot(0, lambda: self.set_max(True))       # 지난번 최대 블럭 (배치가 끝난 뒤)

    def add_action(self, w: QWidget):
        """제목 줄 오른쪽 버튼 (⤢ 앞)"""
        self.head.insertWidget(self.head.count() - 1, w)

    def add_layout(self, lay):
        """제목 줄 오른쪽 버튼 줄 (⤢ 앞)"""
        self.head.insertLayout(self.head.count() - 1, lay)

    # ---- v042 (f71 B): 크기 3단계
    def size_mode(self) -> str:
        return "max" if self._max else ("mid" if self._open else "min")

    def set_size_mode(self, m: str):
        if m == "max":
            self.set_open(True)
            self.set_max(True)
        else:
            self.set_max(False)
            self.set_open(m != "min")

    def show_size_menu(self, pos=None):
        menu = QMenu(self)
        cur = self.size_mode()
        for m in ("min", "mid", "max"):
            a = menu.addAction(SIZE_NAMES[m], lambda m=m: self.set_size_mode(m))
            a.setCheckable(True)
            a.setChecked(m == cur)
        menu.popup(pos or self.btn.mapToGlobal(self.btn.rect().bottomLeft()))
        return menu

    def _siblings(self):
        par = self.parentWidget()
        if par is None:
            return []
        return [w for w in par.children() if isinstance(w, QWidget) and w is not self and not w.isWindow()]

    def set_max(self, on: bool, now: bool = False):
        """최대: 같은 부모의 다른 위젯(블럭 · 손잡이)을 숨김 → 이 블럭이 남는 공간 전체. 끄면 숨긴 것만 다시 보이고 크기 복원
        now=True: 분할 크기를 바로 복원 (창 닫기 직전 — 다음 이벤트 때는 창이 이미 없을 수 있음)"""
        on = bool(on)
        if on == self._max:
            return
        par = self.parentWidget()
        if on:
            if not self._open:
                self.set_open(True)
            if isinstance(par, QSplitter):
                self._split_sizes = par.sizes()
            self._hidden = [w for w in self._siblings() if w.isVisible()]
            for w in self._hidden:
                w.hide()
        else:
            for w in self._hidden:
                w.show()
            self._hidden = []
            if isinstance(par, QSplitter) and self._split_sizes:
                sz = self._split_sizes
                if now:
                    par.setSizes(sz)
                else:                                                   # v044 (f76): 그사이 창이 닫혀 지워졌으면 건너뜀
                    QTimer.singleShot(0, lambda: None if sip.isdeleted(par) else par.setSizes(sz))
            self._split_sizes = None
        self._max = on
        self._esc.setEnabled(on)
        if self.cfg is not None and self.key:
            cur = _get(self.cfg, "block_max")
            if on:
                self.cfg["block_max"] = self.key
            elif cur == self.key:
                self.cfg["block_max"] = ""
        self._apply()
        self.maxChanged.emit(on)

    def is_open(self) -> bool:
        return self._open

    def set_open(self, on: bool):
        if not on and self._max:
            self.set_max(False)                                     # 최대에서 접으면 먼저 돌아감
        if on != self._open:
            self._open = on
            self._apply()
            if self.cfg is not None:
                f = dict(self.cfg["folds"] or {})
                if on:
                    f.pop(self.key, None)
                else:
                    f[self.key] = True
                self.cfg["folds"] = f
            self.toggled.emit(on)

    def toggle(self):
        self.set_open(not self._open)

    def set_skin(self, _s=None):
        self._apply()

    def _apply(self):
        self.body.setVisible(self._open)
        self.btn.setIcon(icons.icon("chevronDown" if self._open else "chevronRight", "dim"))
        if hasattr(self, "b_max"):
            self.b_max.setIcon(icons.icon("restore" if self._max else "maximize", "accent_text" if self._max else "dim"))
            self.b_max.setToolTip("돌아가기 (Esc)" if self._max else "최대 — 이 블럭만 크게 (오른쪽 클릭 = 최소 · 중간 · 최대)")
        sp = self.sizePolicy()
        sp.setVerticalStretch(1 if self._open else 0)
        self.setSizePolicy(sp)


def unmax_for_close(root) -> None:
    """v044 (f76): 창 닫기 직전 — 최대인 블럭을 되돌려 숨겼던 블럭 · 분할 손잡이를 다시 보이게
    (숨긴 채 분할 상태를 저장하면 다음 실행에 다른 블럭 크기가 0 · 숨긴 위젯이 남은 채 창이 지워짐)
    cfg["block_max"] 는 그대로 둠 → 다음 실행에 다시 최대로 열림"""
    for sec in root.findChildren(Section):
        if sec._max:
            keep = _get(sec.cfg, "block_max") if sec.cfg is not None else ""
            sec.set_max(False, now=True)
            if keep and sec.cfg is not None:
                sec.cfg["block_max"] = keep
