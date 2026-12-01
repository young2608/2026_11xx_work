# -*- coding: utf-8 -*-
"""vr0.1.0.035 (f63) 화면 최대 해상도 2차 — 버튼 · 글꼴 · GUI 틀
  F1 시작 글꼴 전파 · F2 LCD/흐르는 제목 · F3 알림 위치 · F4 콤보 ▾ · 메뉴 ✓▸ · 확인란 · F5 트리 ▸ · 들여쓰기
  F6 알약 줄바꿈 · F7 남은 고정 px (폴더 열 · 파형 최소 높이 · 앨범 칸 · 미니 가사)"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform.startswith("linux"):
    os.environ.setdefault("QT_AUDIO_BACKEND", "alsa")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    os.environ["YAMP_HOME"] = str(tmp_path_factory.mktemp("home"))
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def font10():
    """테스트가 글자 크기를 바꿔도 끝나면 10pt 로 (다른 테스트 영향 없게)"""
    from PyQt6.QtWidgets import QApplication
    from yamp.ui import skin
    yield
    skin.set_font_size(10)
    skin.apply_app_font(QApplication.instance(), 10)


def _win(app, tmp_path, pt, layout="simple"):
    from conftest import settle_qt        # v041 (f70 W1): 앞 창이 다 지워진 뒤에 새 창
    settle_qt()
    from yamp.core.config import Config
    from yamp.app.mainwindow import MainWindow
    cfg = Config(tmp_path)
    cfg["font_auto"] = False
    cfg["font_size"] = pt
    cfg["help_overlay_shown"] = True
    cfg["resume_on_start"] = False
    cfg["layout"] = layout
    w = MainWindow(cfg)
    w.resize(1500, 950)
    w.show()
    app.processEvents()
    return w


def _close(w):
    from conftest import settle_qt
    w.ctrl.shutdown()
    w.close()
    w.deleteLater()
    settle_qt()


# ---------------------------------------------------------------- F1
_F1_SCRIPT = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QMenu, QWidget
app = QApplication([])
from yamp.core.config import Config
from yamp.app.mainwindow import MainWindow
from yamp.ui import skin
cfg = Config(sys.argv[2])
cfg["font_auto"] = False
cfg["font_size"] = int(sys.argv[3])
cfg["help_overlay_shown"] = True
cfg["resume_on_start"] = False
cfg["layout"] = "simple"
w = MainWindow(cfg)
w.resize(1500, 950)
w.show()
app.processEvents()
tray_like = QMenu(w)
tray_like.setFont(QFont("Segoe UI", 9))
tray_like.ensurePolished()
cap = skin.font_pt("cap")
small = [f"{type(x).__name__}#{x.objectName()}" for x in w.findChildren(QWidget) if x.font().pointSizeF() < cap - 0.01]
print(json.dumps({"small": small, "toast": w.toast.font().pointSizeF(), "body": skin.font_pt("body"),
                  "st": w.st_count.font().pointSizeF(), "cap": cap}))
sys.stdout.flush()
os._exit(0)
"""


@pytest.mark.parametrize("pt", [10, 16])
def test_start_font_reaches_every_widget(tmp_path, pt):
    """시작 글자 크기가 모든 위젯에 (전: 16pt 로 시작하면 145개가 플랫폼 기본 9pt 로 남음)
    v037 (f65 B2): Windows 트레이 메뉴(QMenu) 9pt 흉내 — 스타일시트 QMenu 글자 크기(cap)가 덮어써야 함
    v042 (f73): 새 파이썬 프로세스에서 검사 — 같은 프로세스에서 앞 테스트들이 만들고 지운 창의 잔재 때문에 Windows · Py3.14 에서
      위젯 목록을 도는 중 'access violation' 으로 pytest 전체가 가끔 죽었음 (11-26 13:31 · 16:21 빌드, GC 멈춤으로는 안 막힘)"""
    import json
    import subprocess
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", YAMP_HOME=str(tmp_path))
    pc = str(Path(__file__).resolve().parents[1])
    r = subprocess.run([sys.executable, "-c", _F1_SCRIPT, pc, str(tmp_path), str(pt)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180, env=env)
    assert r.returncode == 0, (r.stdout[-1000:], r.stderr[-3000:])
    out = json.loads([ln for ln in r.stdout.splitlines() if ln.startswith("{")][-1])
    assert not out["small"], out["small"][:10]
    assert out["toast"] == out["body"]
    assert out["st"] == out["cap"]                                  # 상태 막대 글자 = 보조 크기 (10pt 에서 9pt 그대로)


# ---------------------------------------------------------------- F2 · F3
def test_lcd_and_title_fonts_follow_scale(app, tmp_path, font10):
    from yamp.ui import metrics
    from yamp.ui.widgets import LcdTime, ScrollTitle
    from yamp.ui import skin
    lcd, st = LcdTime(skin.current()), ScrollTitle(skin.current())
    assert (lcd._font.pointSize(), st._font.pointSize()) == (24, 11)          # 10pt = 전과 같음
    skin.set_font_size(16)
    metrics.reapply(lcd)
    metrics.reapply(st)
    assert lcd._font.pointSize() == round(24 * 1.6) and st._font.pointSize() == round(11 * 1.6)


def test_toast_sits_above_player_bar(app, tmp_path, font10):
    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QWidget
    w = _win(app, tmp_path, 16)
    w.toast.show_msg("8곡 추가")
    app.processEvents()
    bar = w.findChild(QWidget, "playerBar")
    assert w.toast.geometry().bottom() < bar.mapTo(w, QPoint(0, 0)).y()      # 전: 100px 고정 → 큰 글자에서 재생 버튼을 가림
    _close(w)


# ---------------------------------------------------------------- F4 · F5
def test_triangle_and_check_geometry():
    from yamp.ui.style_arrows import check_points, triangle
    t = triangle(10, 10, 8, "down")
    assert t == [(6.0, 8.0), (14.0, 8.0), (10.0, 12.0)]
    r = triangle(10, 10, 8, "right")
    assert max(x for x, _ in r) == 12.0 and {y for _, y in r} == {6.0, 14.0, 10.0}
    pts = check_points(12)
    assert len(pts) == 3 and all(0 < x < 12 and 0 < y < 12 for x, y in pts)


def test_arrow_png_and_css(app, tmp_path, monkeypatch, font10):
    from PyQt6.QtGui import QImage
    from yamp.ui import style_arrows as SA
    monkeypatch.setattr(SA, "_cache_dir", lambda: tmp_path / "ui")
    for d in ("down", "right", "check"):
        p = SA.arrow_png("#6F685D", 14, 2, d)
        im = QImage(p)
        assert (im.width(), im.height()) == (28, 28) and im.hasAlphaChannel()
        assert SA.arrow_png("#6F685D", 14, 2, d) == p                            # 이미 있으면 다시 만들지 않음
    css = SA.combo_arrow_css("#6F685D", 1.0)
    assert "QComboBox::down-arrow" in css and "image:url(" in css and "width:9px" in css
    from yamp.ui import skin
    m = SA.marks_css(skin.current(), 1.6)
    assert "QMenu::indicator:checked" in m and "QMenu::right-arrow" in m and "QCheckBox::indicator:checked" in m
    monkeypatch.setattr(SA, "arrow_png", lambda *a, **k: None)                  # 그림을 못 만들면 전처럼 (규칙 없음)
    assert SA.combo_arrow_css("#000000", 1.0) == "" and SA.marks_css(skin.current(), 1.0) == ""


def test_stylesheet_scales_combo_and_marks(app, font10):
    """스타일시트의 ▾ · ✓ 칸 크기도 글자 배율 (scale_css) · 색은 테마 토큰"""
    import re
    from yamp.ui import skin
    css10 = skin.stylesheet(skin.current())
    skin.set_font_size(16)
    css16 = skin.stylesheet(skin.current())
    assert re.search(r"QComboBox::down-arrow \{[^}]*width:9px", css10)
    assert re.search(r"QComboBox::down-arrow \{[^}]*width:14px", css16)
    assert re.search(r"QMenu::right-arrow \{[^}]*width:19px", css16)


def test_style_draws_big_arrows_only_when_scaled(app, font10):
    from PyQt6.QtGui import QImage, QPainter
    from PyQt6.QtWidgets import QStyle, QStyleOption
    from yamp.ui import style_arrows as SA
    from yamp.ui.iconbutton import TipStyle
    opt = QStyleOption()
    opt.rect.setRect(0, 0, 20, 20)
    opt.state = QStyle.StateFlag.State_Enabled | QStyle.StateFlag.State_Children
    img = QImage(20, 20, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    PE = QStyle.PrimitiveElement
    assert SA.draw(PE.PE_IndicatorBranch, opt, p, 1.0) is False                 # 10pt = 플랫폼 스타일 그대로
    assert SA.draw(PE.PE_IndicatorBranch, opt, p, 1.6) is True
    assert SA.draw(PE.PE_IndicatorArrowDown, opt, p, 1.6) is True
    assert SA.draw(PE.PE_PanelButtonCommand, opt, p, 1.6) is False
    p.end()
    from yamp.ui import skin
    st = TipStyle()
    ind10 = st.pixelMetric(QStyle.PixelMetric.PM_TreeViewIndentation)
    skin.set_font_size(16)
    assert st.pixelMetric(QStyle.PixelMetric.PM_TreeViewIndentation) == round(ind10 * 1.6)


# ---------------------------------------------------------------- F6
def test_flow_rows():
    from yamp.ui.flow_layout import flow_rows
    s = [(50, 20)] * 5
    assert flow_rows(s, 1000, 4) == [[0, 1, 2, 3, 4]]
    assert flow_rows(s, 108, 4) == [[0, 1], [2, 3], [4]]
    assert flow_rows([(300, 20), (10, 20)], 100, 4) == [[0], [1]]               # 혼자 넓은 칸도 한 줄에
    assert flow_rows([], 100, 4) == []


def test_eq_pills_never_elided(app, tmp_path, font10):
    """16pt · 좁은 창에서도 이퀄라이저 프리셋 알약 글자가 '베…조' 로 잘리지 않음 (줄바꿈)"""
    w = _win(app, tmp_path, 16)
    w.go_page(w.page_sound)
    app.processEvents()
    btns = list(w.soundv.preset_btns.values())
    assert all(b.width() >= b.sizeHint().width() for b in btns)
    assert len({b.y() for b in btns}) >= 2                                          # 1500px 창에서는 두 줄
    _close(w)


def test_eq_pills_one_row_when_wide(app, tmp_path, font10):
    """10pt · 넓으면 전처럼 한 줄 (왼쪽부터, 간격 4px)"""
    w = _win(app, tmp_path, 10)
    w.go_page(w.page_sound)
    app.processEvents()
    btns = list(w.soundv.preset_btns.values())
    assert len({b.y() for b in btns}) == 1
    xs = [b.x() for b in btns]
    assert all(b.x() + b.width() + 4 == n for b, n in zip(btns, xs[1:]))
    _close(w)


# ---------------------------------------------------------------- F7
def test_fixed_px_follow_scale(app, tmp_path, font10):
    from yamp.ui import metrics, skin
    from yamp.ui.album_grid import AlbumGrid
    from yamp.ui.mini_lyrics import MiniLyrics
    from yamp.ui.wave_seek import WaveformSeek
    g, m, s = AlbumGrid(), MiniLyrics(font_pt=18), WaveformSeek()
    assert (g._grid_size().width(), g._grid_size().height()) == (144, 166) and m.f1.pointSize() == 18
    assert s.minimumHeight() == 34 and (m.width(), m.height()) == (640, 97)
    skin.set_font_size(16)
    metrics.reapply(m)
    metrics.reapply(s)
    assert (g._grid_size().width(), g._grid_size().height()) == (120 + 38, 120 + 74)
    assert m.f1.pointSize() == round(18 * 1.6) and s.minimumHeight() == round(34 * 1.6)
    m.close()


def test_folder_column_scaled(app, tmp_path, font10):
    w = _win(app, tmp_path, 16)
    assert w.folderv.tree.columnWidth(0) == round(260 * 1.6)
    _close(w)
