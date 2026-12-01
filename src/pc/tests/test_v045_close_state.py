# -*- coding: utf-8 -*-
"""vr0.1.0.045 (f77 R5) — 가사 전체 화면인 채로 창 닫기
  전: 클래식 배치에서 가사 전체 화면(Ctrl+Alt+L / F11)인 채 닫으면 다음 실행에 '가사 블럭 최대'만 남고 큰 글자 · 전체 화면은 풀림
      (어중간한 상태) · 전체 화면 크기로 창 위치 저장
  후: 닫기 전에 가사 전체 화면을 끄고(글자 · 창 크기 원래대로) 저장 → 다음 실행은 평소 배치"""
import os

import pytest

from conftest import settle_qt


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    os.environ["YAMP_HOME"] = str(tmp_path_factory.mktemp("home"))
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _win(app, tmp_path, layout="classic"):
    settle_qt()
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.core.config import Config
    from yamp.app.mainwindow import MainWindow
    cfg = Config(tmp_path)
    cfg["help_overlay_shown"] = True
    cfg["resume_on_start"] = False
    cfg["layout"] = layout
    w = MainWindow(cfg)
    w.resize(1200, 800)
    w.show()
    app.processEvents()
    return w


def _shut(w):
    w.ctrl.shutdown()
    w.close()


def test_close_in_lyrics_full_classic(app, tmp_path):
    w = _win(app, tmp_path)
    try:
        assert not w.is_simple()
        base = w.lyv.font_n.pointSize()
        w.set_lyrics_full(True)
        app.processEvents()
        assert w.is_lyrics_full() and w.cfg["block_max"] == "main.lyrics"
        _shut(w)
        assert not w.is_lyrics_full()
        assert w.cfg["block_max"] == ""                                  # 다음 실행에 가사 블럭만 최대로 남지 않음
        assert w.lyv.font_n.pointSize() == base
    finally:
        w.deleteLater()
        settle_qt()
    from yamp.core.config import Config
    assert Config(tmp_path)["block_max"] == ""


def test_close_keeps_normal_block_max_classic(app, tmp_path):
    """가사 전체 화면이 아닌 보통 ⤢ 최대는 그대로 다음 실행에 남음 (f76 R4)"""
    w = _win(app, tmp_path)
    try:
        from yamp.ui.section import Section
        sec = next(s for s in w.findChildren(Section) if s.key == "main.lists")
        sec.set_max(True)
        _shut(w)
        assert not sec._max and w.cfg["block_max"] == "main.lists"
    finally:
        w.deleteLater()
        settle_qt()


def test_close_in_lyrics_full_simple(app, tmp_path):
    w = _win(app, tmp_path, layout="simple")
    try:
        assert w.is_simple()
        w.set_lyrics_full(True)
        app.processEvents()
        assert w.is_lyrics_full()
        _shut(w)
        assert not w.is_lyrics_full() and w.cfg["block_max"] == ""
    finally:
        w.deleteLater()
        settle_qt()
