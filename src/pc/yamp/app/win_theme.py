# -*- coding: utf-8 -*-
"""메인 창 — 테마 (v036 f64 R4: mainwindow.py 에서 나눔)

  옛 테마 이름 옮기기 · 지금 테마(시스템 다크 따라가기 포함) · 테마 바로 바꾸기(다시 시작 없음)"""
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QWidget

from ..ui import icons, skin as skinmod, tips


class ThemeMixin:

    def _migrate_theme(self):
        """D2: 이 버전 첫 실행에 한 번 — 이전 기본 neon → sunny (+알림) / light → clean_blue"""
        new, notice = skinmod.migrate_theme(self.cfg["theme"], bool(self.cfg["theme_migrated"]))
        if new != self.cfg["theme"]:
            self.cfg["theme"] = new
        self.cfg["theme_migrated"] = True
        return notice

    def effective_theme(self) -> str:
        """설정 테마 + 어두운 모드 따라가기 → 실제로 그릴 테마 키"""
        return skinmod.follow_dark(self.cfg["theme"], bool(self.cfg["follow_system_dark"]), self._sys_light)

    def set_follow_system_dark(self, on: bool):
        """보기 → 테마 → Windows 어두운 모드 따라가기"""
        self.cfg["follow_system_dark"] = bool(on)
        if on:
            self.ensure_theme_watcher()
        elif self._theme_watcher is not None and not self.cfg["follow_system_accent"]:
            self._theme_watcher.stop()                # 감시 필요 없음 → 폴링 0
            self._theme_watcher = None
        self.apply_skin()

    def apply_skin(self, name=None):
        """name 을 주면 설정 테마로 저장. 모든 위젯 바로 다시 칠함 (다시 시작 없음)"""
        if name is not None:
            self.cfg["theme"] = name
        self.skin = skinmod.get(self.effective_theme())
        skinmod.set_current(self.skin)
        app = QApplication.instance()
        app.setPalette(skinmod.palette(self.skin))
        app.setStyleSheet(skinmod.stylesheet(self.skin))
        icons.refresh_bound()
        acc = self.native_accent()
        self.seek.accent_override = QColor(acc) if acc else None
        roots = [self] + [w for w in (self.mini, self.mini_player) if w is not None]
        for r in roots:
            for w in [r] + r.findChildren(QWidget):
                fn = getattr(w, "set_skin", None)
                if callable(fn) and w is not self:
                    fn(self.skin)
            tips.refresh_all(r)
            r.update()
        if hasattr(self, "a_shuf"):
            self._update_modes()
        self.model.cur_color = QColor(self.skin.accent_text)
        self.model.refresh_rows()
        self.render_covers()                          # v024: 표지 없는 칸(♪ · 첫 글자)도 새 테마 색으로 (시작 때 ♪ 도 여기서)
        for key, a in getattr(self, "theme_actions", {}).items():
            a.setChecked(key == skinmod.resolve(self.cfg["theme"]))
            t = skinmod.SKINS[key]
            a.setIcon(icons.swatch((t.bg, t.fill1, t.fill2)))      # 테두리·체크 색 = 지금 테마
        cur = skinmod.resolve(self.cfg["theme"])
        for key, m in getattr(self, "theme_family_menus", {}).items():   # v038 (f66): 가족 하위 메뉴 견본 다시 칠함 + 지금 가족 표시
            t = skinmod.SKINS[m.objectName()]
            m.setIcon(icons.swatch((t.bg, t.fill1, t.fill2)))
            m.setTitle(t.label + " 5단계" + ("  ●" if cur in skinmod.FAMILY_NAMES[key] else ""))
        if getattr(self, "a_follow_dark", None) is not None:
            self.a_follow_dark.setIcon(icons.toggle())
