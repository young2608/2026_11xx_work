# -*- coding: utf-8 -*-
"""vr0.1.0.034 (f62) 성능 3차 — 전 구현과 결과 비교
  V1 레벨 차트 조각 그리기 (vis_paths) · W1 곡 파형 버퍼 모아 변환 · T2 경로 stem (Python 3.14 규칙)"""
import math
import os
import random
import sys
from pathlib import Path, PurePosixPath

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(scope="module")
def app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _zigzag(n, seed, x0=3.3, x1=900.0, lo=20.0, hi=280.0):
    rnd = random.Random(seed)
    step = (x1 - x0) / max(1, n - 1)
    return [(x0 + i * step, rnd.uniform(lo, hi)) for i in range(n)]


# ---------------------------------------------------------------- V1 조각 계산
def test_area_polys_same_outline():
    from yamp.ui.vis_paths import area_polys, aligner
    from PyQt6.QtGui import QTransform
    for seed in range(40):
        n = random.Random(seed).choice([1, 2, 7, 15, 16, 17, 100, 300])
        pts = _zigzag(n, seed)
        dpr = random.Random(seed).choice([1.0, 1.25, 1.5, 2.0, 3.0])
        al = aligner(QTransform.fromScale(dpr, dpr))
        polys = area_polys(pts, 300.0, pts[-1][0], al)
        if n < 16:
            assert polys == [[(pts[0][0], 300.0)] + pts + [(pts[-1][0], 300.0)]]
            continue
        # 조각 경계: 장치 픽셀 경계 · 이어짐 · 바닥
        for a, b in zip(polys, polys[1:]):
            bx = a[-1][0]
            assert a[-1] == (bx, 300.0) and b[0] == (bx, 300.0) and a[-2] == b[1]
            assert abs(bx * dpr - round(bx * dpr)) < 1e-9
        # 윗변을 이으면 원래 꺾은선 (원래 점 모두 + 경계 점은 원래 선분 위)
        top = [polys[0][1]]
        for pg in polys:
            top += pg[2:-1]
        orig = [q for q in top if q in pts]
        assert orig == pts
        for q in top:
            if q not in pts:
                j = max(k for k in range(n - 1) if pts[k][0] <= q[0])
                (xa, ya), (xb, yb) = pts[j], pts[j + 1]
                assert abs(q[1] - (ya + (yb - ya) * (q[0] - xa) / (xb - xa))) < 1e-9
    assert aligner(QTransform().rotate(30)) is None


def test_line_runs_cover_line():
    from yamp.ui.vis_paths import line_runs
    for seed in range(30):
        pts = _zigzag(random.Random(seed).choice([2, 5, 16, 17, 64, 300]), seed)
        for half in (0.0, 0.7):
            runs = line_runs(pts, 8, half)
            flat = [q for r in runs for q in r]
            seen = []
            for q in flat:
                if q in pts and (not seen or seen[-1] != q):
                    seen.append(q)
            assert seen == pts
            for a, b in zip(runs, runs[1:]):                 # 이웃 조각은 끝점을 공유
                assert a[-1] == b[0]
                if half and b[0] not in pts:                 # 끊은 점 Q = 다음 선분 위 half 거리
                    p0 = a[-2]
                    assert abs(math.dist(p0, b[0]) - half) < 1e-9


def _old_chart(p, area, line, bottom, right, brush, pen):
    """v033 그리기 (경로 하나)"""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QPainterPath
    a = QPainterPath(QPointF(area[0][0], bottom))
    ln = QPainterPath()
    for i, ((x, y), (_x, y2)) in enumerate(zip(area, line)):
        a.lineTo(x, y)
        ln.moveTo(x, y2) if i == 0 else ln.lineTo(x, y2)
    a.lineTo(right, bottom)
    a.closeSubpath()
    p.fillPath(a, brush)
    p.setPen(pen)
    p.drawPath(ln)


def _img(w, h, dpr):
    from PyQt6.QtGui import QImage
    im = QImage(int(w * dpr), int(h * dpr), QImage.Format.Format_ARGB32_Premultiplied)
    im.setDevicePixelRatio(dpr)
    im.fill(0xFF202830)
    return im


def _diff(a, b):
    import numpy as np
    A = np.frombuffer(a.constBits().asstring(a.sizeInBytes()), np.uint8).astype(int)
    B = np.frombuffer(b.constBits().asstring(b.sizeInBytes()), np.uint8).astype(int)
    d = np.abs(A - B).reshape(-1, 4).max(axis=1)
    return int((d > 1).sum()), int(d.max())


def test_fill_area_pixels_same(app):
    """면만: 조각 그림 = 경로 하나 그림 (반올림 차이 2단계 이하 · 몇 픽셀)"""
    from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter
    from yamp.ui.vis_paths import fill_area
    for seed, dpr in ((1, 1.0), (2, 1.25), (3, 1.5), (4, 2.0), (5, 3.0)):
        pts = _zigzag(300, seed)
        g = QLinearGradient(0, 0, 0, 300)
        g.setColorAt(0, QColor(255, 120, 0, 200))
        g.setColorAt(1, QColor(30, 90, 255, 90))
        imgs = []
        for new in (False, True):
            im = _img(904, 300, dpr)
            p = QPainter(im)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if new:
                fill_area(p, pts, 300.0, pts[-1][0], QBrush(g))
            else:
                from PyQt6.QtCore import QPointF
                from PyQt6.QtGui import QPainterPath
                a = QPainterPath(QPointF(pts[0][0], 300.0))
                for x, y in pts:
                    a.lineTo(x, y)
                a.lineTo(pts[-1][0], 300.0)
                a.closeSubpath()
                p.fillPath(a, QBrush(g))
            p.end()
            imgs.append(im)
        n, mx = _diff(*imgs)
        assert mx <= 2 and n <= 40, (dpr, n, mx)


def test_chart_line_close_and_faster(app):
    """면 + 선: 차이는 선 조각 경계 가장자리 픽셀만 (개수 · 크기 제한) · 톱니 데이터에서 빨라짐"""
    import time
    from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
    from yamp.ui.vis_paths import fill_area, stroke_line
    pts_a = _zigzag(300, 11, lo=120, hi=280)
    pts_l = _zigzag(300, 12, lo=20, hi=200)
    g = QLinearGradient(0, 0, 0, 300)
    g.setColorAt(0, QColor(255, 120, 0, 200))
    g.setColorAt(1, QColor(30, 90, 255, 90))
    pen = QPen(QColor(255, 230, 0), 1.4)
    out, ts = [], {}
    for new in (False, True):
        best = 1e9
        for _ in range(3):
            im = _img(904, 300, 2.0)
            p = QPainter(im)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            t = time.perf_counter()
            if new:
                fill_area(p, pts_a, 300.0, pts_a[-1][0], QBrush(g))
                p.setPen(pen)
                stroke_line(p, pts_l)
            else:
                _old_chart(p, pts_a, pts_l, 300.0, pts_a[-1][0], QBrush(g), pen)
            best = min(best, time.perf_counter() - t)
            p.end()
        out.append(im)
        ts[new] = best
    n, mx = _diff(*out)
    assert n < 37 * 40, n                     # 조각 경계 37곳 × 가장자리 몇 픽셀
    assert ts[True] < ts[False], ts


def test_visview_chart_draws(app):
    """VisView '레벨' 모드가 새 그리기로 오류 없이 · 빈 기록 · 1칸 · 꽉 참"""
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QPainter
    from yamp.ui.vis_block import VisView
    v = VisView()
    v.resize(700, 220)
    v.mode = "chart"
    rnd = random.Random(3)
    for n in (0, 1, 2, 40, 330):
        v.clear()
        for _ in range(n):
            v.push_frame([0.0] * 256, rnd.random() * 0.3, rnd.random() * 0.8)
        im = _img(700, 220, 1.5)
        p = QPainter(im)
        v.render(p, QPoint())
        p.end()


# ---------------------------------------------------------------- W1 곡 파형: 모아 변환 = 버퍼마다
def _buffers(fmt_name, ch, sr, seed):
    import numpy as np
    from PyQt6.QtCore import QByteArray
    from PyQt6.QtMultimedia import QAudioBuffer, QAudioFormat
    F = QAudioFormat.SampleFormat
    f = QAudioFormat()
    f.setSampleRate(sr)
    f.setChannelCount(ch)
    f.setSampleFormat({"Int16": F.Int16, "Int32": F.Int32, "Float": F.Float, "UInt8": F.UInt8}[fmt_name])
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(int(rng.integers(30, 90))):
        frames = int(rng.choice([64, 576, 1152, 4096, 1000, 7]))
        x = rng.uniform(-1, 1, frames * ch) * rng.uniform(0.05, 1.0)
        if fmt_name == "Int16":
            b = (x * 32767).astype(np.int16).tobytes()
        elif fmt_name == "Int32":
            b = (x * 2147483000).astype(np.int32).tobytes()
        elif fmt_name == "Float":
            b = x.astype(np.float32).tobytes()
        else:
            b = ((x * 127) + 128).astype(np.uint8).tobytes()
        out.append(QAudioBuffer(QByteArray(b), f))
    return out


class _FakeDec:
    def __init__(self, bufs):
        self.bufs = list(bufs)

    def read(self):
        return self.bufs.pop(0)


def test_waveform_batch_same_as_per_buffer(app, tmp_path):
    import numpy as np
    from yamp.audio import waveform as W
    from yamp.audio.visualizer import buffer_to_mono
    for k, (fmt, ch, sr) in enumerate((("Int16", 2, 44100), ("Float", 2, 48000), ("Int32", 2, 96000),
                                       ("UInt8", 1, 8000), ("Int16", 1, 22050), ("Float", 6, 48000))):
        bufs = _buffers(fmt, ch, sr, k)
        # 전 구현 (버퍼마다)
        acc, acc_n, old = 0.0, 0, []
        for b in bufs:
            mono, s = buffer_to_mono(b)
            acc, acc_n, done = W.chunk_peaks(np.abs(mono), max(1, s * W.CHUNK_MS // 1000), acc, acc_n)
            old += done
        if acc_n:
            old.append(acc)
        # 새 구현
        ld = W.WaveformLoader(tmp_path / f"wf{k}")
        ld.dec = _FakeDec(bufs)
        for _ in range(len(bufs)):
            ld._on_buffer()
        ld._flush()
        new = list(ld._chunks) + ([ld._acc] if ld._acc_n else [])
        ld.dec = None
        assert new == old, (fmt, ch, sr)
        assert len(old) > 10


def test_waveform_batch_format_change_flushes(app, tmp_path):
    """중간에 형식(표본율)이 바뀌면 그 전까지 먼저 변환 — 버퍼마다 한 결과와 같음"""
    import numpy as np
    from yamp.audio import waveform as W
    from yamp.audio.visualizer import buffer_to_mono
    bufs = _buffers("Int16", 2, 44100, 7)[:20] + _buffers("Float", 1, 22050, 8)[:20]
    acc, acc_n, old = 0.0, 0, []
    for b in bufs:
        mono, s = buffer_to_mono(b)
        acc, acc_n, done = W.chunk_peaks(np.abs(mono), max(1, s * W.CHUNK_MS // 1000), acc, acc_n)
        old += done
    ld = W.WaveformLoader(tmp_path / "wf")
    ld.dec = _FakeDec(bufs)
    for _ in range(len(bufs)):
        ld._on_buffer()
    ld._flush()
    assert ld._chunks == old and (ld._acc, ld._acc_n) == (acc, acc_n)
    ld.dec = None


def test_buffer_raw_all_formats(app):
    from yamp.audio.visualizer import buffer_raw, raw_to_mono
    for fmt, ch, sr in (("Int16", 2, 44100), ("Int32", 1, 96000), ("Float", 2, 48000), ("UInt8", 1, 8000)):
        b = _buffers(fmt, ch, sr, 1)[0]
        key, raw = buffer_raw(b)
        assert key == (fmt, ch, sr) and len(raw) == b.byteCount()
        assert raw_to_mono(raw, fmt, ch).size == b.byteCount() // ch // {"Int16": 2, "Int32": 4, "Float": 4, "UInt8": 1}[fmt]


# ---------------------------------------------------------------- T2 stem = 이 파이썬의 pathlib
def test_stem_follows_running_pathlib():
    from yamp.data.track import _stem_of, path_stem
    names = ["a.mp3", "a.", "a..", "..", ".h", "..a", "a.b.", "...", "a. ", "a .", "x.y.z", "트랙.", "noext", ".a.b"]
    rnd = random.Random(1)
    for _ in range(400):
        names.append("".join(rnd.choice("a.b. ") for _ in range(rnd.randint(1, 6))))
    for n in names:
        if n.strip("."):                                  # '.' · '..' 만인 이름은 경로 규칙이 따로 (목록에 안 나옴)
            assert _stem_of(n) == PurePosixPath("/m/" + n).stem, n
            assert path_stem("/m/" + n) == PurePosixPath("/m/" + n).stem, n
