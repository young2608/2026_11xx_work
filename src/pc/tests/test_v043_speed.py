# -*- coding: utf-8 -*-
"""vr0.1.0.043 (f74 · f75) — 비주얼라이저 움직임 속도 (조금 느림 · 보통 · 빠름)
  '움직임' = 크기 (강조 · 자동 이득 · 범위 · 대비) / '속도' = 시간 (오름 · 내림 · 꼭대기 · 레벨 · 맥동 다듬기)"""
import os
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


def test_speed_table_testdata():
    from yamp.domain import vis_motion as M
    rows = list(_cases("SPEED"))
    assert [r[0] for r in rows] == list(M.VIS_SPEEDS)
    for r in rows:
        assert tuple(float(x) for x in r[1:]) == pytest.approx(M.speed_params(r[0]))
    assert M.parse_speed("zzz") == "normal" and M.VIS_SPEED_DEFAULT == "normal"
    assert M.speed_params("fast")[:4] == (0.02, 0.10, 0.4, 6.0)          # 빠름 = f73 '최대' 시간 값


def test_level_smoother_testdata():
    from yamp.domain.vis_motion import LevelSmoother
    n = 0
    for tau, dt, xs, want in _cases("LSM"):
        sm = LevelSmoother()
        out = [sm.step(float(x), float(dt), float(tau)) for x in xs.split(",")]
        assert out == pytest.approx([float(x) for x in want.split(",")], abs=1e-6)
        n += 1
    assert n == 3


def test_pipe_speed_slower_but_still_big():
    """같은 음악(박자 2 Hz + 잔떨림 11 Hz): 보통 = 빠름의 60 % 이하로 덜 떨리고, 출렁임 폭은 60 % 이상 유지 · 조금 느림은 더 부드럽게"""
    import gen_vis_motion as G
    rows = {(m, s): (float(sc), float(sw)) for m, s, _n, sc, sw in _cases("PIPE")}
    for m in ("strong", "max"):
        for s in ("slow", "normal", "fast"):
            assert G.pipe(m, s) == pytest.approx(rows[(m, s)][0], abs=1e-6)
        fast, norm, slow = rows[(m, "fast")], rows[(m, "normal")], rows[(m, "slow")]
        assert norm[0] <= 0.6 * fast[0] and norm[1] >= 0.6 * fast[1], m
        assert slow[0] < norm[0] and slow[1] < norm[1]
    assert rows[("max", "normal")][1] > 3 * rows[("normal", "fast")][1]     # 속도 '보통' 이어도 '최대' 크기가 예전보다 훨씬 큼


def test_smoother_hold_and_reset_keep_speed():
    from yamp.domain.vis_math import BandSmoother
    s = BandSmoother(2)
    s.set_speed("slow")
    assert (s.attack, s.release, s.hold, s.gravity) == (0.08, 0.50, 0.7, 1.8)
    s.reset()
    assert s.hold == 0.7 and s.release == 0.50


def test_form_speed_chips_save_and_hint(app, tmp_path):
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.core.config import Config
    from yamp.ui.vis_block import VisBlock
    cfg = Config(tmp_path)
    assert cfg["vis_speed"] == "normal"
    vb = VisBlock(cfg)
    assert list(vb.form.speed_btns) == ["slow", "normal", "fast"] and vb.form.speed_btns["normal"].isChecked()
    assert vb.view.sm.release == 0.25
    vb.form.speed_btns["slow"].click()
    assert cfg["vis_speed"] == "slow" and vb.view.sm.release == 0.50 and "조금 느림" in vb.view.hint
    vb.form.motion_btns["max"].click()
    assert vb.view.sm.release == 0.50                                      # 크기를 바꿔도 속도는 그대로
    assert VisBlock(cfg).view.speed == "slow"


def test_level_chart_history_smoothed(app):
    from yamp.ui.vis_block import VisView
    out = {}
    for sp in ("fast", "slow"):
        v = VisView()
        v.set_speed(sp)
        for k in range(60):
            x = 0.6 if k % 2 else 0.2                                     # 매 프레임 번갈아 (잔떨림)
            v.push_frame(None, x, x)
            v._tf -= 1 / 30                                               # 30fps 흉내 (다음 칸 dt = 1/30)
        out[sp] = [r for r, _p in list(v.hist)[20:]]
    span = lambda a: max(a) - min(a)                                       # noqa: E731
    assert span(out["fast"]) == pytest.approx(0.4) and span(out["slow"]) < 0.2


def test_seek_pulse_smoothed(app):
    from yamp.ui.wave_seek import WaveformSeek
    ws = WaveformSeek()
    ws.set_peaks([0.5] * 50)
    ws.dur_ms = 1000
    ws.set_speed("slow")
    ws.set_live(0.0)
    ws._live_t -= 1 / 30
    ws.set_live(1.0)
    assert 0.0 < ws.live < 0.3                                             # 한 번에 튀지 않음
    ws2 = WaveformSeek()
    ws2.set_peaks([0.5] * 50)
    ws2.dur_ms = 1000
    ws2.set_speed("fast")
    ws2.set_live(0.0)
    ws2.set_live(1.0)
    assert ws2.live == 1.0


def test_android_speed_same_values():
    import re
    from yamp.domain import vis_motion as M
    A = Path(__file__).resolve().parents[2] / "android" / "app" / "src" / "main" / "java" / "com" / "ascen" / "yamp"
    vm = (A / "domain" / "VisMotion.kt").read_text(encoding="utf-8")
    for name, p in M._SPEED.items():
        m = re.search(r'"%s" to SpeedParams\(([^)]*)\)' % name, vm)
        assert tuple(float(x) for x in m.group(1).split(",")) == p, name
    assert "속도" in (A / "ui" / "VisCard.kt").read_text(encoding="utf-8")
