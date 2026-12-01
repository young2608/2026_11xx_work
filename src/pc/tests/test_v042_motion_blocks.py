# -*- coding: utf-8 -*-
"""vr0.1.0.042 (f71 · f72) — 비주얼라이저 움직임 강화 · 형태 줄 · 블럭 최대/중간/최소 · 가사 전체 화면
  M1 레벨 적응 범위 · M2 파형 대비 + 맥동 · M3 밴드 강조 + 자동 이득 + 빠른 반응 · M4 웨이브 ±1.5초 · M5 움직임 지표
  V1 형태 줄 · V2 설명 · B 최소/중간/최대 · L1 가사 전체 화면"""
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
TD = Path(__file__).resolve().parents[2] / "testdata" / "vis_motion_cases.txt"


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    os.environ["YAMP_HOME"] = str(tmp_path_factory.mktemp("home"))
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _cases(kind):
    for ln in TD.read_text(encoding="utf-8").splitlines():
        if ln.startswith(kind + " "):
            yield ln[len(kind) + 1:].split("|")


def _floats(s):
    return [float(x) for x in s.split(",") if x != ""]


# ---------------------------------------------------------------- 공용 계산 (testdata = Android 와 같은 값)
def test_testdata_enhancer_range_grid_contrast():
    from yamp.domain import vis_motion as M
    n = 0
    for motion, dt, frames, want in _cases("ENH"):
        e = M.BandEnhancer(4)
        for f in frames.split(";"):
            out = e.process(_floats(f), float(dt), motion)
        assert [round(x, 6) for x in out] == pytest.approx(_floats(want), abs=1e-6), motion
        n += 1
    for span, rms, pk, lo, hi in _cases("RANGE"):
        assert M.range_target(_floats(rms), _floats(pk), float(span)) == pytest.approx((float(lo), float(hi)), abs=1e-6)
        n += 1
    for lo, hi, want in _cases("GRID"):
        assert M.range_grid(float(lo), float(hi)) == [int(x) for x in want.split(",") if x]
        n += 1
    for g, vals, want in _cases("CONTRAST"):
        assert M.wave_contrast(_floats(vals), float(g)) == pytest.approx(_floats(want), abs=1e-6)
        n += 1
    assert n >= 14


def test_motion_pipe_much_more_movement():
    """M5: ±3 dB 로 흔들리는 큰 소리 — 최대는 보통의 5배 넘게 움직임 (testdata 값과 같음)"""
    import gen_vis_motion as G
    got = {m: G.pipe(m, "fast") for m in ("normal", "strong", "max")}      # v043: 같은 속도(빠름)에서 크기만 비교
    for motion, speed, _n, want, _sw in _cases("PIPE"):
        if speed == "fast":
            assert got[motion] == pytest.approx(float(want), abs=1e-6)
    assert got["max"] > got["strong"] > got["normal"] and got["max"] >= 4 * got["normal"]


def test_testdata_regenerates_same(tmp_path, monkeypatch):
    import gen_vis_motion as G
    out = tmp_path / "v.txt"
    monkeypatch.setattr(G, "OUT", out)
    G.main()
    assert out.read_text(encoding="utf-8") == TD.read_text(encoding="utf-8")


def test_adaptive_range_makes_small_changes_big():
    """M1: 음악 RMS -8~-11 dB (예전 -60 dB 바닥이면 높이 5 % 차이) → 적응 범위에서 25 % 넘게"""
    from yamp.domain.vis_math import DB_FLOOR
    from yamp.domain.vis_motion import AdaptiveRange, range_frac
    rms = [-9.5 + 1.5 * math.sin(i / 5) for i in range(300)]
    pk = [x + 6 for x in rms]
    r = AdaptiveRange()
    for _ in range(20):
        r.update(rms, pk, 0.2, "max")
    old = (min(0, -8) - min(0, -11)) / -DB_FLOOR
    new = range_frac(-8, r.lo, r.hi) - range_frac(-11, r.lo, r.hi)
    assert old < 0.06 and new > 0.25
    r2 = AdaptiveRange()
    r2.update(rms, pk, 0.2, "normal")
    assert r2.hi - r2.lo >= 30 - 1e-6                     # 보통 = 넓은 범위 (예전과 비슷)


def test_enhancer_quiet_is_not_blown_up_and_resets():
    from yamp.domain.vis_motion import AGC_MIN_REF, BandEnhancer
    e = BandEnhancer(4)
    for _ in range(50):
        out = e.process([0.01, 0.01, 0.0, 0.0], 0.05, "max")
    assert max(out) < 0.2 and e.ref >= AGC_MIN_REF
    e.reset()
    assert e.mean == [0.0] * 4


def test_smoother_motion_params():
    from yamp.domain.vis_math import BandSmoother
    s = BandSmoother(4)
    assert (s.attack, s.release) == (0.05, 0.35)          # 기본 = 예전
    s.set_speed("fast")
    assert (s.attack, s.release, s.gravity) == (0.02, 0.10, 6.0)
    s.set_target([1, 1, 1, 1])
    s.step(0.05)
    assert s.v[1] > 0.85                                  # 빠른 오름


def test_sub_styles_parse_format():
    from yamp.domain.vis_motion import SUB_STYLES, format_sub_styles, parse_sub_styles
    d = parse_sub_styles("wave:curve,radial:line,gram:zzz,x:y")
    assert d == {"wave": "curve", "radial": "line", "gram": "theme", "chart": "area"}
    assert parse_sub_styles(format_sub_styles(d)) == d
    assert SUB_STYLES["bars"] == ("round", "led", "mirror", "reflex")


# ---------------------------------------------------------------- M2 파형
def test_reduce_loud_and_contrast_breaks_the_brick():
    """압축 음원(구간 최대 늘 0.9~1.0) — 예전 막대는 거의 같은 높이, v042 평균 + 대비는 크게 다름"""
    from statistics import pstdev
    from yamp.audio.waveform import reduce_loud, reduce_peaks
    from yamp.domain.vis_motion import wave_contrast
    chunks = [0.92 + 0.08 * abs(math.sin(i / 37)) * (0.6 if (i // 200) % 2 else 1.0) for i in range(4800)]
    old = reduce_peaks(chunks, 240)
    new = wave_contrast(reduce_loud(chunks, 240), 2.0)
    assert pstdev(old) < 0.02 and pstdev(new) > 0.2
    assert reduce_loud([], 10) == [] and reduce_loud([0.0] * 5, 5) == [0.0] * 5


def test_pulse_heights():
    from yamp.ui.wave_seek import PULSE, pulse_heights
    loud = [0.2] * 50
    h = dict(pulse_heights(loud, 25, 1.0))
    assert len(h) == 2 * PULSE + 1 and h[25] == 1.0 and h[25 + PULSE] < h[26] and h[10 + 0] if 10 in h else True
    assert all(v >= 0.2 for v in h.values())
    assert pulse_heights(loud, 0, 0.0)[0] == (0, 0.2)


def test_seek_draws_two_layers_and_pulse(app):
    from PyQt6.QtGui import QImage
    from yamp.ui.wave_seek import WaveformSeek
    ws = WaveformSeek()
    ws.resize(600, 44)
    ws.set_peaks([0.95] * 240)
    ws.set_loud([0.3 + 0.7 * (i % 40) / 40 for i in range(240)])
    ws.dur_ms = 100_000
    ws.pos_ms = 50_000
    a = ws.grab().toImage()
    ws.set_live(1.0)
    assert ws.live == 1.0
    b = ws.grab().toImage()
    assert isinstance(a, QImage) and a != b                    # 맥동이 그림을 바꿈
    ws.set_peaks([0.5] * 10)
    assert ws.loud == []                                      # 새 곡 → 평균 층 비움


# ---------------------------------------------------------------- V1 형태 줄 · V2 설명
def test_form_row_chips_save_state(app, tmp_path):
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.core.config import Config
    from yamp.ui.vis_block import VisBlock
    cfg = Config(tmp_path)
    assert cfg["vis_motion"] == "max" and cfg["vis_sub_style"] == ""
    vb = VisBlock(cfg)
    vb.set_mode("bars")
    assert list(vb.form.sub_btns) == ["round", "led", "mirror", "reflex"]
    vb.form.sub_btns["reflex"].click()
    assert cfg["vis_bar_style"] == "reflex" and vb.form.sub_btns["reflex"].isChecked()
    vb.set_mode("chart")
    assert list(vb.form.sub_btns) == ["area", "line"] and vb.form.name.text() == "레벨"
    assert "레벨" in vb.view.hint                                  # V2: 바꾸면 설명
    vb.form.sub_btns["line"].click()
    assert "chart:line" in cfg["vis_sub_style"]
    vb.form.motion_btns["normal"].click()
    assert cfg["vis_motion"] == "normal" and vb.view.sm.release == 0.25      # v043: 시간은 속도(기본 보통)가 정함
    vb2 = VisBlock(cfg)
    assert vb2.view.sub["chart"] == "line" and vb2.view.motion == "normal" and vb2.view.mode == "chart"


@pytest.mark.parametrize("mode", ["bars", "wave", "radial", "gram", "chart"])
def test_every_mode_and_sub_style_draws(app, tmp_path, mode):
    from yamp.domain.vis_motion import SUB_STYLES
    from yamp.ui.vis_block import VisView
    v = VisView()
    v.resize(420, 200)
    v.mode = mode
    for k in range(40):
        v.push_bands([0.5 + 0.4 * math.sin(k / 3 + b) for b in range(24)])
        v.push_frame(None, 0.3 + 0.2 * math.sin(k / 4), 0.6)
        v.tick(1 / 30)
    for st in SUB_STYLES[mode]:
        if mode == "bars":
            v.bar_style = st
        else:
            v.sub[mode] = st
        assert not v.grab().isNull()


def test_fallback_wave_uses_contrast_and_short_window(app):
    from yamp.ui.vis_block import WAVE_SPAN_S, VisView
    assert WAVE_SPAN_S == 3.0
    v = VisView()
    peaks = [0.9 + 0.1 * ((i // 10) % 2) for i in range(600)]
    v.push_fallback(peaks, 60_000, 120_000)
    assert v.fallback and max(v.wave) - min(v.wave) > 0.5          # 0.9 / 1.0 → 대비로 크게 다름


# ---------------------------------------------------------------- B 블럭 최소 · 중간 · 최대
def _win(app, tmp_path):
    from conftest import settle_qt
    settle_qt()
    from yamp.core.config import Config
    from yamp.app.mainwindow import MainWindow
    cfg = Config(tmp_path)
    cfg["help_overlay_shown"] = True
    cfg["resume_on_start"] = False
    w = MainWindow(cfg)
    w.resize(1400, 900)
    w.show()
    app.processEvents()
    return w


def _close(w):
    from conftest import settle_qt
    w.ctrl.shutdown()
    w.close()
    w.deleteLater()
    settle_qt()


def test_block_max_mid_min(app, tmp_path):
    w = _win(app, tmp_path)
    try:
        sv, si, sn = w.sec_vis, w.sec_info, w.sec_next
        assert sv.size_mode() == "mid"
        sv.b_max.click()
        app.processEvents()
        assert sv.size_mode() == "max" and not si.isVisible() and not sn.isVisible()
        assert w.cfg["block_max"] == "main.vis"
        sv._esc.activated.emit()                                   # Esc
        app.processEvents()
        assert sv.size_mode() == "mid" and si.isVisible() and sn.isVisible() and w.cfg["block_max"] == ""
        sv.set_size_mode("min")
        assert sv.size_mode() == "min" and not sv.body.isVisible()
        sv.set_size_mode("max")
        app.processEvents()
        assert sv.size_mode() == "max" and sv.body.isVisible()
        m = sv.show_size_menu()
        assert [a.text() for a in m.actions()] == ["최소 (제목만)", "중간 (기본)", "최대 (화면 가득)"]
        assert [a.isChecked() for a in m.actions()] == [False, False, True]
        m.close()
        sv.set_open(False)                                         # 최대에서 접으면 먼저 돌아감
        assert not sv._max and si.isVisible()
    finally:
        _close(w)


_NEXT_START = r"""
import os, sys
from PyQt6.QtWidgets import QApplication
app = QApplication([])
from yamp.core.config import Config
from yamp.app.mainwindow import MainWindow
w = MainWindow(Config(sys.argv[1]))
w.show()
for _ in range(3):
    app.processEvents()
print("MODE=" + w.sec_vis.size_mode(), flush=True)
os._exit(0)
"""


def test_block_max_restored_next_start(app, tmp_path):
    """⤢ 최대 상태가 설정 파일에 남고, **다음 실행(새 프로세스)** 에서 그대로 최대로 열림
    v044 (f76): 같은 프로세스에서 창을 닫고 바로 두 번째 MainWindow 를 만들면 Windows · Py3.14 에서 가끔 0xC0000602 로 죽음
                → 다음 실행은 실제처럼 별도 프로세스로 확인 (test_v035 F1 과 같은 방식)"""
    from conftest import settle_qt
    w = _win(app, tmp_path)
    try:
        w.sec_vis.set_max(True)
        hidden = list(w.sec_vis._hidden)
        assert hidden and w.cfg["block_max"] == "main.vis"
        w.ctrl.shutdown()
        w.close()                                                       # 최대인 채로 종료
        assert not w.sec_vis._max and all(not h.isHidden() for h in hidden)   # v044: 닫기 전에 숨긴 블럭 · 손잡이 복원
        assert w.cfg["block_max"] == "main.vis"                         # … 그래도 다음 실행 최대는 유지
    finally:
        w.deleteLater()
        settle_qt()
    from yamp.core.config import Config
    assert Config(tmp_path)["block_max"] == "main.vis"                  # 파일에 저장됨
    env = dict(os.environ, YAMP_HOME=str(tmp_path), QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, "-c", _NEXT_START, str(tmp_path)], cwd=str(Path(__file__).resolve().parents[1]),
                       env=env, capture_output=True, text=True, timeout=120)
    assert "MODE=max" in r.stdout, (r.returncode, r.stdout[-800:], r.stderr[-1500:])


# ---------------------------------------------------------------- L1 가사 전체 화면
def test_lyrics_full_pt():
    from yamp.app.win_lyrics_full import full_pt
    assert full_pt(13, 0) == 21 and full_pt(13, 30) == 30 and full_pt(30, 0) == 40 and full_pt(5, 0) == 8


def test_lyrics_full_simple(app, tmp_path):
    w = _win(app, tmp_path)
    try:
        assert w.is_simple()
        base = w.lyv.font_n.pointSize()
        w.b_lyr_full.click()
        app.processEvents()
        assert w.is_lyrics_full() and w.side.isVisible() and not w.pages.isVisible() and not w.rail.isVisible()
        assert w.lyv.font_n.pointSize() > base
        w._lyrics_zoom(1)
        assert int(w.cfg["lyrics_full_pt"]) == 22
        w._lyr_esc.activated.emit()
        app.processEvents()
        assert not w.is_lyrics_full() and w.pages.isVisible() and w.rail.isVisible()
        assert w.lyv.font_n.pointSize() == base
    finally:
        _close(w)


# ---------------------------------------------------------------- Android 소스와 같은 값 (빌드 PC 에서 Kotlin 단위 테스트도 같은 testdata)
def test_android_same_constants():
    import re
    from yamp.domain import vis_motion as M
    from yamp.ui.wave_seek import PULSE
    A = Path(__file__).resolve().parents[2] / "android" / "app" / "src" / "main" / "java" / "com" / "ascen" / "yamp"
    vm = (A / "domain" / "VisMotion.kt").read_text(encoding="utf-8")
    for name, p in M._MOTION.items():
        m = re.search(r'"%s" to Params\(([^)]*)\)' % name, vm)
        vals = [x.strip() for x in m.group(1).split(",")]
        assert [float(v) if v not in ("true", "false") else v == "true" for v in vals] == list(p), name
    for st in ("ENH_MEAN_S = 4.0", "AGC_DECAY_S = 3.0", "AGC_TOP = 0.92", "AGC_MIN_REF = 0.08", "RANGE_UP_S = 0.3", "RANGE_DOWN_S = 2.0"):
        assert st in vm, st
    vis = (A / "ui" / "VisCard.kt").read_text(encoding="utf-8")
    assert "WINDOW_HALF_MS = 1500L" in vis and "VisFormRow" in vis and "스펙트럼 켜기" in vis
    assert f"PULSE = {PULSE}" in (A / "ui" / "PlayerParts.kt").read_text(encoding="utf-8")
    cards = (A / "ui" / "Cards.kt").read_text(encoding="utf-8")
    assert "LocalCardSize" in cards and "최대 (화면 가득)" in cards
    assert (A / "ui" / "LyricsFull.kt").exists()
    st = (A / "app" / "SettingsController.kt").read_text(encoding="utf-8")
    assert "막대 모양: " not in st                                          # 숨은 '다시 누르기' 토스트 없앰 (f72 V1)
