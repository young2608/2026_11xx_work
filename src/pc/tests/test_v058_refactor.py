# -*- coding: utf-8 -*-
"""vr0.1.0.058 (f85) 기능별 모듈화 · 리팩토링 4차 — 화면 · 동작 그대로
  M1 winplat/win_taskbar.py 432 → 324줄 + win_gdi.py (GDI · OLE ctypes · QImage → HICON)
  M2 ui/vis_block.py 415 → 167줄 + vis_view.py (그림 = VisView)
  M3 app/win_layout.py 423 → 336줄 + win_playbar.py (아래 재생 막대)
  A1 Android ui/PlayerParts.kt 424 → 215줄 + Spectrum.kt (스펙트럼 그림)
  R1 45줄 넘던 함수 11개를 단계별로 → 함수 길이 규칙 60 → 45줄 · 모듈 450 → 400줄
  B1 (나누다 찾은 옛 실수) CUE 데이터 트랙(AUDIO 아님)의 TITLE · PERFORMER 가 앨범 이름 · 가수를 덮어쓰던 것
  나눈 함수가 전과 같은 결과인지 = 고정 사례 (CUE · LRC · version CLI) — 무작위 비교는 f85 문서 No.3"""
import io
import os
import contextlib
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PC))
AND = PC.parent / "android/app/src/main/java/com/ascen/yamp"


# ---------------------------------------------------------------- 나눈 모듈 · 옛 경로
def test_split_modules_and_old_paths():
    from yamp.winplat import taskbar_com, win_gdi, win_taskbar
    for n in ("_win_api", "_guid", "_qimage_to_hicon", "_GUID"):
        assert getattr(win_taskbar, n) is getattr(win_gdi, n), n          # 옛 경로 = 같은 객체
    assert taskbar_com._win_api is win_gdi._win_api
    for n in ("_argb_bytes", "_dib_info", "_icon_from_dib"):
        assert callable(getattr(win_gdi, n)), n
    from yamp.ui import vis_block, vis_view
    for n in ("VisView", "MODES", "FPS", "HIST_S", "WAVE_SPAN_S", "HINT_S"):
        assert getattr(vis_block, n) is getattr(vis_view, n), n
    from yamp.app.win_layout import LayoutMixin
    from yamp.app.win_playbar import PlayBarMixin
    assert PlayBarMixin in LayoutMixin.__mro__
    for n in ("_player_bar", "_bar_left", "_bar_mid", "_bar_right"):
        assert n in vars(PlayBarMixin) and n not in vars(LayoutMixin), n


def test_android_spectrum_split():
    pp = (AND / "ui/PlayerParts.kt").read_text(encoding="utf-8")
    sp = (AND / "ui/Spectrum.kt").read_text(encoding="utf-8")
    for n in ("fun VmSpectrum(", "fun NeonSpectrum(", "drawRadial(", "fun bandCurve(", "LEVEL_EPS = 0.01f"):
        assert n in sp and n not in pp, n
    for n in ("fun PosText(", "fun LcdClock(", "fun WaveSeekBar(", "fun MiniPlayer(", "PULSE = 7"):
        assert n in pp, n
    assert sp.startswith("package com.ascen.yamp.ui")


def test_android_files_stay_small():
    """Android 도 PC 처럼 한 파일 450줄 미만 (ThemeTable.kt = 테마 표 생성 파일 · 예외)"""
    big = [(p.name, n) for p in AND.rglob("*.kt")
           if p.name != "ThemeTable.kt" and (n := len(p.read_text(encoding="utf-8").splitlines())) >= 450]
    assert not big, big


def test_split_helpers_exist():
    from yamp.app.mainwindow import MainWindow
    from yamp.data import cue
    from yamp.lyrics import diag, lrc, resolve
    from yamp.ui import vis_draw
    from yamp.ui.dialogs import EqDialog
    from yamp.ui.library_views import LibraryView
    from yamp.ui.lyrics_dialogs import LyricsEditorDialog
    from yamp import version
    for owner, names in ((cue, ("_parse_line", "_new_track", "_rem", "_build")),
                         (lrc, ("_stamps", "_timed_blocks", "_plain_blocks")),
                         (resolve, ("_choose",)), (diag, ("_head", "_tail", "_save")),
                         (version, ("_bump", "_option")),
                         (vis_draw, ("_radial_disc", "_radial_bars", "_wave_body", "_wave_peaks")),
                         (MainWindow, ("_init_state", "_init_look", "_schedule_startup", "_make_controls", "_make_views")),
                         (LibraryView, ("_build_top", "_build_views")), (EqDialog, ("_band_grid",)),
                         (LyricsEditorDialog, ("_build_tools", "_connect"))):
        for n in names:
            assert hasattr(owner, n), (owner, n)


# ---------------------------------------------------------------- 같은 결과 (고정 사례)
CUE = '''REM GENRE "Rock"
REM DATE 1999
REM REPLAYGAIN_ALBUM_GAIN -6.5 dB
PERFORMER "앨범 가수"
TITLE "앨범"
FILE "a.flac" WAVE
  TRACK 01 AUDIO
    TITLE "하나"
    REM REPLAYGAIN_TRACK_GAIN -3 dB
    INDEX 00 00:00:00
    INDEX 01 00:01:10
  TRACK 02 MODE1/2352
    TITLE "데이터"
    INDEX 01 01:00:00
  TRACK 03 AUDIO
    PERFORMER "다른 가수"
    INDEX 01 03:02:74
  TRACK 04 AUDIO
    TITLE "시각 없음"
FILE "/abs/b.wav" WAVE
  TRACK 05 AUDIO
    INDEX 01 00:00:00
'''


def test_cue_parse_same_as_before():
    from yamp.data import cue
    t = cue.parse(CUE.replace("\n", "\r\n"), "/m")
    assert [(x.number, Path(x.file).as_posix(), x.title, x.performer, x.start_ms, x.end_ms) for x in t] == [
        (1, "/m/a.flac", "하나", "앨범 가수", 1133, 182986),
        (3, "/m/a.flac", "Track 03", "다른 가수", 182986, -1),
        (5, "/abs/b.wav", "Track 05", "앨범 가수", 0, -1)]
    assert {(x.album, x.genre, x.date) for x in t} == {("앨범", "Rock", "1999")}   # B1: 전에는 앨범 = "데이터"
    assert t[0].rg == {"replaygain_album_gain": "-6.5 dB", "replaygain_track_gain": "-3 dB"}
    assert t[1].rg == {"replaygain_album_gain": "-6.5 dB"}


def test_lrc_parse_same_time_keeps_input_order():
    """같은 시각 줄은 입력 순서 — f85 무작위 비교가 잡은 실수 (같은 줄의 두 시각 순서) 를 고정"""
    from yamp.lyrics import lrc
    ly = lrc.parse("﻿[ti:곡]\n[00:01.20]첫\n[00:03.00][00:01.20]반복\n[00:01.2]가\n\n[offset:+200]\n[00:05]<00:05.10>단어 끝")
    assert ly.synced and ly.meta == {"ti": "곡", "offset": "+200"}
    assert [(b.t_ms, b.lines) for b in ly.blocks] == [(1000, ["첫", "반복", "가"]), (2800, ["반복"]), (4800, ["단어 끝"])]
    p = lrc.parse("\n\n일반 가사\n\n둘째 줄\n\n")
    assert not p.synced and [(b.t_ms, b.lines) for b in p.blocks] == [(-1, ["일반 가사"]), (-1, [""]), (-1, ["둘째 줄"])]
    assert lrc.parse("[offset:x]\n[00:00.50]a").blocks[0].t_ms == 500
    three = lrc.parse("[00:03][00:02][00:01]세 시각\n[00:01]다음 줄")                       # 한 줄 시각 3개 뒤 같은 시각
    assert [(b.t_ms, b.lines) for b in three.blocks] == [(1000, ["세 시각", "다음 줄"]), (2000, ["세 시각"]), (3000, ["세 시각"])]


@pytest.mark.parametrize("argv, rc, out", [
    ([], 0, "VERSION"), (["--code"], 0, "CODE"), (["--exe"], 0, "EXE"),
    (["--bump", "build"], 0, ("r", 0, 1, 1, 1, "")), (["--bump"], 0, ("r", 0, 1, 1, 1, "")),
    (["--bump", "minor", "--type", "t"], 0, ("t", 0, 2, 0, 1, "")), (["--bump", "major"], 0, ("r", 1, 0, 0, 1, "")),
    (["--upgrade", "++"], 0, ("r", 0, 1, 0, 999, "++")), (["--upgrade", "none"], 0, ("r", 0, 1, 0, 999, "")),
    (["--set", "vd2.3.4.005+"], 0, ("d", 2, 3, 4, 5, "+")),
    (["--bump", "x"], 2, None), (["--type", "q"], 2, None), (["--upgrade", "+++"], 2, None), (["--set", "bad"], 2, None),
    (["--nope"], 2, None), (["--type", "t", "--code"], 0, "CODE")])
def test_version_cli_same_as_before(monkeypatch, argv, rc, out):
    from yamp import version as V
    monkeypatch.setattr(V, "VER_BUILD", 999)
    monkeypatch.setattr(V, "VER_PATCH", 0)
    monkeypatch.setattr(V, "_rewrite", lambda *a: "RW" + repr(a))
    o, e = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
        assert V._cli(argv) == rc
    want = {"VERSION": V.VERSION, "CODE": str(V.VERSION_CODE), "EXE": V.EXE_BASENAME}.get(out) if isinstance(out, str) else out
    if isinstance(want, tuple):
        assert o.getvalue().strip() == "RW" + repr(want)
    elif want is not None:
        assert o.getvalue().strip() == want
    else:
        assert (e.getvalue() or o.getvalue()).strip()                     # 안내 (오류 = stderr · 모르는 옵션 = 도움말)
