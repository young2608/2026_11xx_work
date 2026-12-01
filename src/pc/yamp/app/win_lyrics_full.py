# -*- coding: utf-8 -*-
"""가사 전체 화면 (vr0.1.0.042, f71 L1) — MainWindow 믹스인

  단순 배치: 오른쪽 가사 패널만 남기고(왼쪽 레일 · 페이지 숨김) 가사 글자 × 1.6 · 아래 재생 막대는 그대로
  클래식 배치: 가사 블럭(Section)을 최대로 (f71 B 와 같은 구조)
  켜기: 가사 패널 ⤢ · Ctrl+Alt+L (창 안) · F11 (화면 전체) · 끄기: 같은 키 · Esc
  글자 크기: cfg["lyrics_full_pt"] (0 = lyrics_font_pt × 1.6) — 가사 위 Ctrl+휠로 바꾸면 그 값 저장
"""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut

FULL_SCALE = 1.6


def full_pt(base_pt: int, saved: int) -> int:
    """전체 화면 글자 pt — 저장값이 있으면 그것, 없으면 기본 × 1.6 (8~40). Qt 비의존"""
    pt = int(saved) if saved and int(saved) > 0 else int(round(int(base_pt) * FULL_SCALE))
    return max(8, min(40, pt))


class LyricsFullMixin:
    def _build_lyrics_full_keys(self):
        self._lyr_full = False
        self._lyr_screen = False
        for k, fn in (("Ctrl+Alt+L", lambda: self.toggle_lyrics_full()), ("F11", lambda: self.toggle_lyrics_full(screen=True))):
            sc = QShortcut(QKeySequence(k), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(fn)
        self._lyr_esc = QShortcut(QKeySequence("Escape"), self)
        self._lyr_esc.setContext(Qt.ShortcutContext.WindowShortcut)
        self._lyr_esc.setEnabled(False)
        self._lyr_esc.activated.connect(lambda: self.set_lyrics_full(False))

    def is_lyrics_full(self) -> bool:
        return bool(getattr(self, "_lyr_full", False))

    def toggle_lyrics_full(self, screen: bool = False):
        self.set_lyrics_full(not self.is_lyrics_full(), screen)

    def set_lyrics_full(self, on: bool, screen: bool = False):
        on = bool(on)
        if on == self.is_lyrics_full():
            return
        if not self.is_simple():
            sec = getattr(self, "sec_lyrics", None)
            if sec is not None:
                sec.set_max(on)
        else:
            self._lyrics_full_simple(on)
        self._lyr_full = on
        self._lyr_esc.setEnabled(on)
        base = int(self.cfg["lyrics_font_pt"])
        self.lyv.set_font_pt(full_pt(base, int(self.cfg["lyrics_full_pt"] or 0)) if on else base)
        if on and screen and not self.isFullScreen():
            self._lyr_screen = True
            self.showFullScreen()
        elif not on and getattr(self, "_lyr_screen", False):
            self._lyr_screen = False
            self.showNormal()
        b = getattr(self, "b_lyr_full", None)
        if b is not None:
            b.icon_name = "restore" if on else "maximize"
            b._paint()

    def _lyrics_full_simple(self, on: bool):
        if on:
            self.toggle_panel("lyrics", force=True)
            self._lyr_hidden = [w for w in (getattr(self, "rail", None), self.pages) if w is not None and w.isVisible()]
            for w in self._lyr_hidden:
                w.hide()
            self._lyr_maxw = self.side.maximumWidth()
            self.side.setMaximumWidth(16777215)
        else:
            for w in getattr(self, "_lyr_hidden", []):
                w.show()
            self._lyr_hidden = []
            self.side.setMaximumWidth(getattr(self, "_lyr_maxw", 16777215))

    def _lyrics_zoom(self, d: int):
        """Ctrl+휠: 전체 화면이면 그 글자 크기 · 아니면 가사 글자 크기 (둘 다 저장)"""
        if self.is_lyrics_full():
            pt = max(8, min(40, full_pt(int(self.cfg["lyrics_font_pt"]), int(self.cfg["lyrics_full_pt"] or 0)) + d))
            self.cfg["lyrics_full_pt"] = pt
        else:
            pt = max(8, min(40, int(self.cfg["lyrics_font_pt"]) + d))
            self.cfg["lyrics_font_pt"] = pt
        self.lyv.set_font_pt(pt)
