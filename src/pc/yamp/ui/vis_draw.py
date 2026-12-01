# -*- coding: utf-8 -*-
"""비주얼라이저 그리기 조각 (vr0.1.0.027, f53) — ui/vis_block.py 의 VisView 가 부름 (450줄 규칙 때문에 나눔)

  다른 앱 표현 방식 반영:
    막대 모양  round(둥근 · 기본) · led(LED 칸: Winamp · foobar2000 LED Bars · audioMotion LEDS)
               mirror(가운데 = 낮은 소리 대칭: audioMotion mirror) · reflex(바닥 반사: audioMotion Reflex)
    원형       foobar2000 Radial Bars · audioMotion radial · Avee Player 원형 스펙트럼 — 가운데 원 둘레로 막대, 위 = 낮은 소리 · 좌우 대칭
    스펙트로그램 foobar2000 Spectrogram — 오른쪽에서 들어와 왼쪽으로 흐르는 색 지도 (아래 = 낮은 소리, 밝을수록 큼)
  색은 모두 테마 토큰 (spectrum_lo · spectrum_hi · peak · graph_bg · fill1_soft …)
"""
import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainterPath, QPen

from ..domain.vis_math import LED_CELL, heat_rgb, led_cells, mirror_order, smooth_curve
from . import metrics, vis_paths


def _grad(r, s, top=None, bottom=None):
    g = QLinearGradient(0, r.bottom() if bottom is None else bottom, 0, r.top() if top is None else top)
    g.setColorAt(0, QColor(s.spectrum_lo))
    g.setColorAt(1, QColor(s.spectrum_hi))
    return g


def draw_bars(p, r, s, v, pk, style="round"):
    """스펙트럼 막대 (style: round · led · mirror · reflex)
    v036 (f64 R1): 68줄 → 막대 칸 계산 + 모양별 그리기 3개 (같은 그림 — test_v032 · test_v036 이 픽셀 비교)"""
    if style == "mirror":
        order = mirror_order(len(v))
        v = [v[i] for i in order]
        pk = [pk[i] for i in order]
    n = len(v)
    if not n:
        return
    slot = r.width() / n
    gap = max(1.5 if style == "mirror" else 2.0, slot * 0.28)
    geo = (n, slot, gap, slot - gap)
    peak = QColor(s.peak)
    if style == "reflex":
        _bars_reflex(p, r, s, v, pk, geo, peak)
    elif style == "led":
        _bars_led(p, r, s, v, pk, geo, peak)
    else:
        _bars_round(p, r, s, v, pk, geo, peak)                # round · mirror


def _bars_reflex(p, r, s, v, pk, geo, peak):
    """바닥선 = 높이 70 %, 아래 30 % 는 옅은 반사"""
    n, slot, gap, w = geo
    base = r.top() + r.height() * 0.70
    hmax = base - r.top() - 4
    g = _grad(r, s, top=r.top(), bottom=base)
    refl = QColor(s.spectrum_lo)
    refl.setAlpha(60)
    for i in range(n):
        x = r.left() + i * slot + gap / 2
        h = max(2.0, v[i] * hmax)
        p.fillRect(QRectF(x, base - h, w, h), g)
        rh = min(r.bottom() - base - 1, h * 0.45)
        if rh > 0:
            p.fillRect(QRectF(x, base + 1, w, rh), refl)
        y = base - max(v[i], pk[i]) * hmax - 3
        p.fillRect(QRectF(x, y, w, 2), peak)
    p.setPen(QPen(QColor(s.graph_grid), 1))
    p.drawLine(QPointF(r.left(), round(base) + 0.5), QPointF(r.right(), round(base) + 0.5))


def _bars_led(p, r, s, v, pk, geo, peak):
    """칸 높이 LED_CELL(×글자 배율) · 칸 사이 2px · 꼭대기 = 켜진 칸 하나
    v032 (f60 P2): 칸마다 fillRect(24막대 × 30칸 ≈ 740번/프레임 — 파이썬 호출이 프레임 시간의 대부분) →
      색 묶음(꺼진 칸 · 켜진 칸 · 꼭대기)별로 사각형 목록을 모아 drawRects 3번. 칸끼리 2px 떨어져 겹치는 픽셀이 없고
      drawRects(펜 없음) 는 fillRect 와 같은 래스터 경로 → 픽셀까지 같은 그림 (test_v032_perf 가 비교)"""
    n, slot, gap, w = geo
    hmax = r.height() - 4
    g = _grad(r, s)
    cell = max(3.0, LED_CELL * metrics.k())
    total = max(1, int((hmax + 2) // (cell + 2)))
    dim = QColor(s.graph_grid)
    lit, top, off = [], [], []
    bottom = r.bottom()
    ys = [bottom - (c + 1) * (cell + 2) + 2 for c in range(total)]
    for i in range(n):
        x = r.left() + i * slot + gap / 2
        on = led_cells(v[i], hmax, cell)
        top_on = led_cells(max(v[i], pk[i]), hmax, cell)
        lit.extend(QRectF(x, ys[c], w, cell) for c in range(on))
        if top_on > on:
            top.append(QRectF(x, ys[top_on - 1], w, cell))
        off.extend(QRectF(x, ys[c], w, cell) for c in range(on, total) if not (c == top_on - 1 and top_on > on))
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    for rects, brush in ((off, dim), (lit, g), (top, peak)):
        if rects:
            p.setBrush(QBrush(brush))
            p.drawRects(rects)
    p.restore()


def _bars_round(p, r, s, v, pk, geo, peak):
    """둥근 막대 + 떨어지는 꼭대기 (round · mirror)"""
    n, slot, gap, w = geo
    hmax = r.height() - 4
    g = _grad(r, s)
    rad = min(3.0, w / 2)
    for i in range(n):
        x = r.left() + i * slot + gap / 2
        h = max(2.0, v[i] * hmax)
        path = QPainterPath()
        path.addRoundedRect(QRectF(x, r.bottom() - h, w, h), rad, rad)
        p.fillPath(path, g)
        y = r.bottom() - max(v[i], pk[i]) * hmax - 3
        p.fillRect(QRectF(x, y, w, 2), peak)


def _radial_line(p, cx, cy, r0, span, v, s):
    """v042 (f72 V1): 원형 '선' — 둘레 점을 이은 닫힌 모양 (면 옅게 + 굵은 선)"""
    n = len(v)
    m = 2 * n
    path = QPainterPath()
    for j in range(m + 1):
        jj = j % m
        i = jj if jj < n else m - 1 - jj
        a = -math.pi / 2 + 2 * math.pi * (jj + 0.5) / m
        d = r0 + max(0.02, v[i]) * span
        pt = QPointF(cx + math.cos(a) * d, cy + math.sin(a) * d)
        if j == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    fillc = QColor(s.spectrum_hi)
    fillc.setAlpha(80)
    p.fillPath(path, fillc)
    pen = QPen(QColor(s.spectrum_lo), 2.4)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPath(path)


def draw_radial(p, r, s, v, pk, style="bars"):
    """원형 스펙트럼: 가운데 원(반지름 = 짧은 변 16 %) 둘레 2n 개 막대(최대 길이 = 짧은 변 32 %), 12시 = 낮은 소리, 좌우 대칭 · 꼭대기 = 점
    v042 (f72): style = bars(막대) · line(선) · v058 (f85 R1): 가운데 원 (_radial_disc) · 막대 (_radial_bars) 로 나눔 (그림 같음)"""
    if not len(v):
        return
    cx, cy, r0, span = _radial_disc(p, r, s)
    if style == "line":
        _radial_line(p, cx, cy, r0, span, v, s)
        return
    _radial_bars(p, cx, cy, r0, span, v, pk, s)
    p.setPen(QPen(QColor(s.line), 1))
    p.drawEllipse(QPointF(cx, cy), r0 - 2, r0 - 2)


def _radial_disc(p, r, s):
    """가운데 채운 원 → (cx, cy, 원 반지름, 막대 최대 길이)"""
    cx, cy = r.center().x(), r.center().y()
    side = min(r.width(), r.height())
    r0 = side * 0.16
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(s.fill1_soft))
    p.drawEllipse(QPointF(cx, cy), r0 - 2, r0 - 2)
    p.setBrush(Qt.BrushStyle.NoBrush)
    return cx, cy, r0, side * 0.32 - 4


def _radial_bars(p, cx, cy, r0, span, v, pk, s):
    n = len(v)
    lo, hi, pkc = QColor(s.spectrum_lo), QColor(s.spectrum_hi), QColor(s.peak)
    m = 2 * n
    bw = max(2.0, 2 * math.pi * r0 / m * 0.55)
    for j in range(m):
        i = j if j < n else m - 1 - j                         # 오른쪽 반: 낮은 → 높은, 왼쪽 반: 높은 → 낮은
        a = -math.pi / 2 + 2 * math.pi * (j + 0.5) / m
        ca, sa = math.cos(a), math.sin(a)
        ln = max(2.0, v[i] * span)
        c = QColor(lo)
        t = v[i]
        c.setRgb(int(lo.red() + (hi.red() - lo.red()) * t), int(lo.green() + (hi.green() - lo.green()) * t),
                 int(lo.blue() + (hi.blue() - lo.blue()) * t))
        pen = QPen(c, bw)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(cx + ca * r0, cy + sa * r0), QPointF(cx + ca * (r0 + ln), cy + sa * (r0 + ln)))
        d = r0 + max(v[i], pk[i]) * span + bw
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(pkc)
        p.drawEllipse(QPointF(cx + ca * d, cy + sa * d), bw * 0.45, bw * 0.45)
        p.setBrush(Qt.BrushStyle.NoBrush)


_LUT_CACHE: dict = {}


def gram_stops(s, style: str = "theme") -> tuple:
    """스펙트로그램 색 4개 — 바탕에서 멀어질수록 진하게(밝은 테마) / 밝게(어두운 테마) 되도록 순서 (Android 와 같음)
    v042 (f72 V1): style = fire → 바탕 → 오름(빨강) → 스펙트럼 아래색 → 꼭대기색 (테마 토큰만 — 색 표는 themes.py)"""
    if style == "fire":
        return (s.graph_bg, s.rise, s.spectrum_lo, s.peak)
    return (s.graph_bg, s.spectrum_lo, s.spectrum_hi, s.peak) if s.dark else (s.graph_bg, s.spectrum_hi, s.spectrum_lo, s.peak)


def _lut(s, style="theme"):
    key = gram_stops(s, style)
    lut = _LUT_CACHE.get(key)
    if lut is None:
        import numpy as np
        lut = np.zeros(256, dtype=np.uint32)
        for i in range(256):
            rr, gg, bb = heat_rgb(i / 255, key)
            lut[i] = 0xFF000000 | (rr << 16) | (gg << 8) | bb
        _LUT_CACHE.clear()
        _LUT_CACHE[key] = lut
    return lut


def gram_image(gram, s, style="theme") -> QImage:
    """GramHistory → QImage (가로 = 칸(오래된 → 최근), 세로 = 밴드: 위 = 높은 소리)"""
    import numpy as np
    cols, n = gram.cols, gram.n
    arr = np.zeros((n, cols), dtype=np.float32)
    off = cols - gram.size                                    # 기록이 덜 찼으면 오른쪽에 붙임
    for i in range(gram.size):
        arr[:, off + i] = gram.col(i)[::-1]
    idx = np.clip(arr * 255 + 0.5, 0, 255).astype(np.uint8)
    pix = np.ascontiguousarray(_lut(s, style)[idx])
    img = QImage(pix.data, cols, n, cols * 4, QImage.Format.Format_RGB32)
    return img.copy()                                         # numpy 버퍼와 분리


def draw_gram(p, r, s, gram, style="theme"):
    p.save()
    clip = QPainterPath()
    clip.addRoundedRect(r, 6, 6)
    p.setClipPath(clip)
    p.setRenderHint(p.RenderHint.SmoothPixmapTransform, True)
    p.drawImage(r, gram_image(gram, s, style))
    p.restore()


# ---------------------------------------------------------------- v043: 웨이브 (ui/vis_block.py 에서 옮김 — 그림 같음)
def _curve(vals, r, mid, amp, sign, runs=None):
    """부드러운 곡선 (위 sign=-1 / 아래 +1) — 양 끝 0
    v048 (f79 P1): runs 목록을 주면 같은 베지어를 CURVE_K 개씩 조각 경로로도 담음 (선 그리기용 — vis_paths.stroke_runs)"""
    segs = smooth_curve(vals, r.left(), r.right())
    start = QPointF(r.left(), mid)
    path = QPainterPath(start)
    k = vis_paths.CURVE_K
    if runs is not None and len(segs) < 2 * k:
        runs.append(path)
        runs = None
    piece, cnt, prev = None, k, None
    for c1x, c1y, c2x, c2y, x, y in segs:
        c1, c2, end = QPointF(c1x, mid + sign * c1y * amp), QPointF(c2x, mid + sign * c2y * amp), QPointF(x, mid + sign * y * amp)
        path.cubicTo(c1, c2, end)
        if runs is not None:
            # 조각은 이음점의 기울기가 이어질 때만 끊음 (조절점이 0 으로 잘린 곳 = 꺾임 → 평평한 끝 사이 틈이 생기므로 끊지 않음)
            if piece is None or (cnt >= k and _smooth_joint(prev, start, c1)):
                piece, cnt = QPainterPath(start), 0
                runs.append(piece)
            piece.cubicTo(c1, c2, end)
            cnt += 1
            prev, start = c2, end
    return path


def _smooth_joint(c2, p, c1) -> bool:
    """이음점 p 에서 앞 베지어의 c2 → p 와 뒤 베지어의 p → c1 이 같은 방향인지 (평평한 끝 두 개가 틈 없이 맞닿는지)"""
    ax, ay, bx, by = p.x() - c2.x(), p.y() - c2.y(), c1.x() - p.x(), c1.y() - p.y()
    la, lb = math.hypot(ax, ay), math.hypot(bx, by)
    return la > 1e-9 and lb > 1e-9 and abs(ax * by - ay * bx) <= 1e-6 * la * lb and ax * bx + ay * by > 0


def draw_wave(p, r, s, v, pk, wave, fallback, curve):
    """v026 웨이브: 스펙트럼(낮은 소리 → 높은 소리)을 가운데 선 위아래 대칭 곡선으로 · 옅은 꼭대기 곡선
    파일 파형 기준이면 지금 위치 앞뒤 1.5초 포락선 (가운데 세로선 = 지금)
    v058 (f85 R1): 몸통 면 (_wave_body) · 꼭대기 선 (_wave_peaks) 로 나눔 (그림 같음)"""
    mid = round(r.center().y()) + 0.5
    amp = r.height() / 2 - 2
    if fallback:
        vals = [max(0.0, float(x)) for x in wave[::4]]
    else:
        vals = list(v)
    top_runs, bot_runs = [], []
    top = _curve(vals, r, mid, amp, -1, top_runs)
    bot = _curve(vals, r, mid, amp, 1, bot_runs)
    _wave_body(p, r, s, top, bot, curve)
    pen = QPen(QColor(s.wave_played), 2.6 if curve else 1.6)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    # v048 (f79 P1): 곡선 선은 조각으로 (vis_paths.stroke_runs — 선 하나 2.2 → 0.46 ms, 웨이브 한 프레임 약 −35~45 %)
    vis_paths.stroke_runs(p, top_runs)
    vis_paths.stroke_runs(p, bot_runs)
    if not fallback:                                  # 꼭대기(최근 최고) = 옅은 선
        _wave_peaks(p, r, s, pk, mid, amp)
    else:
        x = round(r.center().x()) + 0.5
        p.setPen(QPen(QColor(s.accent_text), 1.5))
        p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
    p.setPen(QPen(QColor(s.graph_grid), 1))
    p.drawLine(QPointF(r.left(), mid), QPointF(r.right(), mid))


def _wave_body(p, r, s, top, bot, curve):
    """위 · 아래 곡선 사이 면 (가운데 진하고 위아래 옅은 세로 그라데이션)"""
    body = QPainterPath(top)
    body.connectPath(bot.toReversed())
    body.closeSubpath()
    g = QLinearGradient(0, r.top(), 0, r.bottom())
    hi, lo = QColor(s.spectrum_hi), QColor(s.spectrum_lo)
    # v042 (f72 V1): curve = 곡선 (옅은 면 + 굵은 선)
    hi.setAlpha(40 if curve else 150)
    lo.setAlpha(40 if curve else 150)
    core = QColor(s.spectrum_lo)
    core.setAlpha(70 if curve else 230)
    g.setColorAt(0, hi)
    g.setColorAt(0.5, core)
    g.setColorAt(1, hi)
    p.fillPath(body, g)


def _wave_peaks(p, r, s, pk, mid, amp):
    pkc = QColor(s.peak)
    pkc.setAlpha(110)
    p.setPen(QPen(pkc, 1.0))
    for sign in (-1, 1):
        runs = []
        _curve(pk, r, mid, amp, sign, runs)
        vis_paths.stroke_runs(p, runs)
