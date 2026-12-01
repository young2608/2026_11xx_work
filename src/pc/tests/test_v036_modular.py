# -*- coding: utf-8 -*-
"""vr0.1.0.036 (f64) 기능별 모듈화 · 리팩토링 3차 — 구조 규칙 + 나눈 함수가 같은 결과"""
import ast
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
PKG = Path(__file__).resolve().parents[1] / "yamp"


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    os.environ["YAMP_HOME"] = str(tmp_path_factory.mktemp("home"))
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# ---------------------------------------------------------------- R4 메인 창 나눔
def test_mainwindow_split_into_events_and_theme():
    from yamp.app.mainwindow import MainWindow
    from yamp.app.win_events import EventsMixin
    from yamp.app.win_theme import ThemeMixin
    assert EventsMixin in MainWindow.__mro__ and ThemeMixin in MainWindow.__mro__
    ev = ("_on_track", "_on_pos", "_on_lyrics", "_on_lyrics_status", "_on_state", "_on_playlist", "_update_modes",
          "_move", "_on_sleep", "_on_ab", "_repeat_line", "_set_icon", "_on_liked", "_on_message", "_on_wave")
    th = ("_migrate_theme", "effective_theme", "set_follow_system_dark", "apply_skin")
    for n in ev:
        assert n in vars(EventsMixin) and n not in vars(MainWindow), n
    for n in th:
        assert n in vars(ThemeMixin) and n not in vars(MainWindow), n
    lines = len((PKG / "app" / "mainwindow.py").read_text(encoding="utf-8").splitlines())
    assert lines < 300, lines                                             # 전 440줄 (450줄 규칙 바로 아래)


def test_no_method_defined_twice_across_window_mixins():
    """메인 창 믹스인끼리 같은 이름 메서드가 없음 (어느 쪽이 쓰이는지 MRO 에 따라 달라지는 실수 방지)"""
    seen = {}
    for f in sorted((PKG / "app").glob("win_*.py")) + [PKG / "app" / "mainwindow.py"]:
        for c in [n for n in ast.parse(f.read_text(encoding="utf-8")).body if isinstance(n, ast.ClassDef)]:
            for m in c.body:
                if isinstance(m, ast.FunctionDef):
                    assert m.name not in seen, f"{m.name}: {seen.get(m.name)} · {f.name}"
                    seen[m.name] = f.name


# ---------------------------------------------------------------- R3 작업 줄 공통
def test_serial_pool_used_everywhere():
    from yamp.core.bg import serial_pool
    assert serial_pool().maxThreadCount() == 1
    bad = [p.relative_to(PKG).as_posix() for p in PKG.rglob("*.py")
           if "setMaxThreadCount(1)" in p.read_text(encoding="utf-8") and p.name != "bg.py"]
    assert not bad, bad


# ---------------------------------------------------------------- R1 나눈 함수
def test_split_functions_exist():
    from yamp.app.controller import Controller
    from yamp.app.win_classic import ClassicMixin
    from yamp.app.win_layout import LayoutMixin
    from yamp.app.win_now import NowMixin
    from yamp.data import tags
    from yamp.ui import vis_draw
    from yamp.ui.folder_view import FolderView
    for owner, names in ((Controller, ("_init_state", "_init_engine", "_init_jobs", "_init_timers")),
                         (LayoutMixin, ("_bar_left", "_bar_mid", "_bar_right")),
                         (NowMixin, ("_now_info_body", "_now_empty_row")),
                         (ClassicMixin, ("_classic_top", "_classic_buttons", "_classic_split")),
                         (FolderView, ("_build_bar", "_build_split")),
                         (tags, ("_fill_stream", "_fill_id3", "_fill_mp4", "_fill_vorbis")),
                         (vis_draw, ("_bars_reflex", "_bars_led", "_bars_round"))):
        for n in names:
            assert hasattr(owner, n), (owner, n)


def test_tags_split_reads_every_kind(tmp_path):
    """ID3(USLT · SYLT · TXXX 리플레이게인 · 표지) · MP4(자유 태그 리플레이게인 · 가사) · Vorbis(FLAC 그림) 를 나눈 함수로"""
    pytest.importorskip("mutagen")
    from types import SimpleNamespace
    from yamp.data.tags import TagInfo, _fill_id3, _fill_mp4, _fill_stream, _fill_vorbis

    class T(dict):
        pass
    i = TagInfo()
    id3 = T({"TIT2": SimpleNamespace(text=["제목"]), "TPE1": SimpleNamespace(text=["가수"]), "TDRC": SimpleNamespace(text=["2021-05"]),
             "TXXX:REPLAYGAIN_TRACK_GAIN": SimpleNamespace(text=["-6 dB"]), "USLT::kor": SimpleNamespace(text="가사"),
             "APIC:": SimpleNamespace(data=b"jpg")})
    _fill_id3(i, id3, set(id3), True)
    assert (i.title, i.artist, i.year, i.rg, i.lyrics, i.cover) == ("제목", "가수", "2021", {"replaygain_track_gain": "-6 dB"}, "가사", b"jpg")
    i = TagInfo()
    mp4 = T({"\xa9nam": ["m"], "\xa9lyr": ["l"], "----:com.apple.iTunes:replaygain_album_gain": [b"-3 dB"], "covr": [b"png"]})
    _fill_mp4(i, mp4, set(mp4), True)
    assert (i.title, i.lyrics, i.rg, i.cover) == ("m", "l", {"replaygain_album_gain": "-3 dB"}, b"png")
    i = TagInfo()
    vb = T({"TITLE": ["v"], "Date": ["1999-01-01"], "REPLAYGAIN_TRACK_PEAK": ["0.9"]})
    _fill_vorbis(i, SimpleNamespace(pictures=[SimpleNamespace(data=b"pic")]), vb, set(vb), True)
    assert (i.title, i.year, i.rg, i.cover) == ("v", "1999", {"replaygain_track_peak": "0.9"}, b"pic")
    i = TagInfo()
    _fill_stream(i, SimpleNamespace(bits_per_sample=24, length=2.5, bitrate=320000, sample_rate=96000, channels=2), "FLAC")
    assert (i.bits, i.duration, i.bitrate, i.samplerate, i.channels) == (24, 2.5, 320, 96000, 2)
    _fill_stream(i, SimpleNamespace(bits_per_sample=16, length=1, bitrate=128, sample_rate=44100, channels=1), "MP3")
    assert i.bits == 0 and i.bitrate == 128


@pytest.mark.parametrize("style", ["round", "led", "mirror", "reflex"])
def test_draw_bars_each_style_paints(app, style):
    from PyQt6.QtCore import QRectF
    from PyQt6.QtGui import QImage, QPainter
    from yamp.ui import skin, vis_draw
    im = QImage(300, 120, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(0)
    p = QPainter(im)
    vis_draw.draw_bars(p, QRectF(0, 0, 300, 120), skin.current(), [0.2, 0.8, 0.5] * 8, [0.9] * 24, style)
    vis_draw.draw_bars(p, QRectF(0, 0, 300, 120), skin.current(), [], [], style)        # 빈 값 = 아무것도 안 그림
    p.end()
    assert any(im.pixel(x, y) for x in range(0, 300, 7) for y in range(0, 120, 5))


def test_window_builds_both_layouts(app, tmp_path):
    """나눈 화면 만들기 함수로 두 배치 모두 만들어짐 (위젯 이름 · 구분선 수 그대로)"""
    from PyQt6.QtWidgets import QFrame
    from yamp.core.config import Config
    from yamp.app.mainwindow import MainWindow
    for layout in ("simple", "classic"):
        cfg = Config(tmp_path / layout)
        cfg["layout"] = layout
        cfg["help_overlay_shown"] = True
        w = MainWindow(cfg)
        if layout == "simple":
            assert w.findChild(QFrame, "playerBar") is not None and len(w.findChildren(QFrame, "barSep")) == 3
            assert w.bar_title is not None and w.b_panel_queue is not None and w.empty_row is not None
        else:
            assert w.tabs.count() == 6 and w.bar_title is None and w.pages is None
        w.ctrl.shutdown()
        w.deleteLater()
