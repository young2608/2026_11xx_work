# -*- coding: utf-8 -*-
"""vr0.1.0.048 (f79) 성능 4차 — 전 그림 · 값과 비교
  P1 웨이브 곡선 선 조각 그리기 (vis_paths.curve_runs · stroke_runs · inner_cap, vis_draw._curve runs)
  P2 레벨 차트 y 계산 인라인 (range_frac 와 같은 값) · P3 레벨 차트 글꼴 칸 폭 캐시"""
import math
import os
import random
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(scope="module")
def app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _elements(path):
    return [(path.elementAt(i).x, path.elementAt(i).y) for i in range(path.elementCount())]


def _join(runs):
    """조각 경로들 → 한 경로 (전 그리기와 같은 요소: moveTo + cubicTo …)"""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QPainterPath
    e0 = runs[0].elementAt(0)
    out = QPainterPath(QPointF(e0.x, e0.y))
    for r in runs:
        for i in range(1, r.elementCount(), 3):
            a, b, c = r.elementAt(i), r.elementAt(i + 1), r.elementAt(i + 2)
            out.cubicTo(QPointF(a.x, a.y), QPointF(b.x, b.y), QPointF(c.x, c.y))
    return out


# ---------------------------------------------------------------- P1 계산
def test_curve_runs_same_curve(app):
    from PyQt6.QtCore import QRectF
    from yamp.ui import vis_draw, vis_paths
    for seed in range(40):
        rnd = random.Random(seed)
        vals = [rnd.random() * rnd.choice([0.2, 1.0]) for _ in range(rnd.choice([3, 8, 24, 32]))]
        r = QRectF(10, 8, rnd.choice([300, 900]), 200)
        runs = []
        path = vis_draw._curve(vals, r, 108.5, 98, rnd.choice([-1, 1]), runs)
        assert _elements(_join(runs)) == _elements(path)                     # 조각을 이으면 원래 곡선 그대로
        for a, b in zip(runs, runs[1:]):                                       # 이웃 조각 끝점 공유
            assert _elements(a)[-1] == _elements(b)[0]
        gen = vis_paths.curve_runs(path)                                       # 일반 함수도 같은 곡선
        assert _elements(_join(gen)) == _elements(path)
        if len(vals) + 1 >= 2 * vis_paths.CURVE_K:
            assert len(runs) > 1 and len(gen) > 1


def test_curve_runs_fallback(app):
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QPainterPath
    from yamp.ui import vis_paths
    p = QPainterPath(QPointF(0, 0))
    p.lineTo(10, 10)
    p.lineTo(20, 0)
    assert vis_paths.curve_runs(p) == [p]                                     # 직선 = 그대로
    q = QPainterPath(QPointF(0, 0))
    q.cubicTo(QPointF(1, 1), QPointF(2, 1), QPointF(3, 0))
    assert vis_paths.curve_runs(q) == [q]                                     # 베지어가 적음 = 그대로
    assert vis_paths.curve_runs(QPainterPath()) == [QPainterPath()]


def test_inner_cap_rules(app):
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QPen
    from yamp.ui.vis_paths import inner_cap
    pen = QPen(QColor(10, 20, 30), 1.6)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    assert inner_cap(pen) == Qt.PenCapStyle.RoundCap                        # 불투명 + 둥근 꺾임
    c = QColor(10, 20, 30, 110)
    pen.setColor(c)
    assert inner_cap(pen) == Qt.PenCapStyle.FlatCap                         # 반투명 → 겹쳐 칠하지 않음
    assert inner_cap(QPen(QColor(1, 2, 3), 1.0)) == Qt.PenCapStyle.FlatCap   # 기본 꺾임(Bevel)


def test_smooth_joint(app):
    from PyQt6.QtCore import QPointF
    from yamp.ui.vis_draw import _smooth_joint
    assert _smooth_joint(QPointF(0, 0), QPointF(1, 1), QPointF(3, 3))
    assert not _smooth_joint(QPointF(0, 0), QPointF(1, 1), QPointF(2, 1))   # 꺾임
    assert not _smooth_joint(QPointF(0, 0), QPointF(1, 1), QPointF(0, 0))   # 되돌아감
    assert not _smooth_joint(QPointF(1, 1), QPointF(1, 1), QPointF(2, 2))   # 길이 0


# ---------------------------------------------------------------- P1 그림 비교 (전: 곡선 하나 drawPath)
def _render_wave(monkey_old, seed):
    import numpy as np
    from PyQt6.QtCore import QRectF
    from PyQt6.QtGui import QColor, QImage, QPainter
    from yamp.ui import skin as sk
    from yamp.ui import vis_draw, vis_paths
    rnd = random.Random(seed)
    dpr = rnd.choice([1.0, 1.25, 1.5, 2.0, 3.0])
    s = sk.get(rnd.choice(sorted(sk.SKINS)))
    w, h = rnd.choice([(900, 230), (400, 150), (1300, 300)])
    v = [rnd.random() * rnd.choice([0.3, 1]) for _ in range(rnd.choice([24, 32]))]
    pk = [min(1.0, x + rnd.random() * 0.2) for x in v]
    wave = [rnd.random() for _ in range(256)]
    fb, curve = rnd.random() < 0.3, rnd.random() < 0.5
    orig = vis_paths.stroke_runs
    if monkey_old:
        vis_paths.stroke_runs = lambda p, runs: p.drawPath(_join(runs))
    try:
        im = QImage(int(w * dpr), int(h * dpr), QImage.Format.Format_ARGB32_Premultiplied)
        im.setDevicePixelRatio(dpr)
        im.fill(QColor(s.graph_bg))
        p = QPainter(im)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        vis_draw.draw_wave(p, QRectF(10, 8, w - 20, h - 16), s, v, pk, wave, fb, curve)
        p.end()
    finally:
        vis_paths.stroke_runs = orig
    b = im.constBits()
    b.setsize(im.sizeInBytes())
    return np.frombuffer(b, np.uint8).reshape(im.height(), im.width(), 4).astype(int), len(v), dpr


def test_wave_same_picture(app):
    """24장: 다른 픽셀 = 조각 이음점의 안티앨리어싱 반올림뿐 (이음점 하나에 평균 8 + 4 × 배율² 픽셀 이하 · 전체 0.1 % 미만)"""
    np = pytest.importorskip("numpy")
    tot = n_all = 0
    for seed in range(24):
        (a, nb, dpr), (b, _, _) = _render_wave(True, seed), _render_wave(False, seed)
        d = np.abs(a - b).max(axis=2)
        k = int((d > 0).sum())
        joints = 4 * ((nb + 1) // 2)                       # 곡선 4개 × 조각 경계 수 (베지어 = 밴드 + 1, 2개씩)
        assert k <= (8 + 4 * dpr * dpr) * joints, (seed, k, joints, dpr)      # 장치 픽셀 수 ∝ 배율²
        tot += k
        n_all += d.size
    assert tot < n_all * 0.001, tot


# ---------------------------------------------------------------- P2 · P3 레벨 차트
def test_chart_inline_same_as_range_frac():
    from yamp.domain.vis_motion import range_frac
    rnd = random.Random(7)
    for _ in range(3000):
        lo = rnd.uniform(-70, -10)
        hi = lo + rnd.choice([0.0, 1e-9, rnd.uniform(0, 60)])
        db = rnd.choice([-60.0, rnd.uniform(-80, 5)])
        span = max(1e-6, hi - lo)
        assert min(1.0, max(0.0, (db - lo) / span)) == range_frac(db, lo, hi)


def test_chart_cols_cache(app, monkeypatch):
    from yamp.ui import skin as sk
    from yamp.ui.vis_block import VisView
    v = VisView()
    a = v._chart_cols()
    assert v._chart_cols() == a
    real = sk.font_pt
    monkeypatch.setattr(sk, "font_pt", lambda role="body": real(role) + 14)   # 글자 단계가 커지면 다시 잼
    b = v._chart_cols()
    assert b[1] > a[1] and b[2] > a[2]
    del v._cols_cache
    assert v._chart_cols() == b                                              # 캐시 없이 잰 값과 같음


def test_chart_draws(app):
    """레벨 차트 · 선 · 웨이브 그리기가 예외 없이 (짧은 기록 · 0 범위 포함)"""
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QImage, QPainter
    from yamp.ui.vis_block import VisView
    v = VisView()
    v.resize(600, 200)
    img = QImage(600, 200, QImage.Format.Format_ARGB32_Premultiplied)
    for mode, sub in (("chart", None), ("chart", "line"), ("wave", None), ("wave", "curve")):
        v.mode = mode
        v.sub = {mode: sub} if sub else {}
        for n in (0, 1, 2, 50, 300):
            v.clear()
            for i in range(n):
                v.push_frame(None, 0.1 + 0.3 * math.sin(i), 0.6)
                v.push_bands([0.5] * 24)
                v.tick(1 / 30)
            p = QPainter(img)
            v.render(p, QPoint())
            p.end()
