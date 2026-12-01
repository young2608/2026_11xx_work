# -*- coding: utf-8 -*-
"""비주얼라이저 그림 (VisView) — vr0.1.0.058 (f85 M2) 에서 ui/vis_block.py 를 나눔: 그림 = 여기, 블럭(버튼 줄 · 타이머 · 설정) = vis_block.py

  모드: bars · wave · radial · gram · chart (그리기 조각은 vis_draw · vis_paths)
  자세한 설명은 vis_block.py 머리말
"""
import time
from collections import deque

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from . import skin as skinmod
from ..domain.vis_math import DB_FLOOR, VIS_BANDS, VIS_MODES, BandSmoother, GramHistory, peaks_window, to_db
from ..domain.vis_motion import (AdaptiveRange, BandEnhancer, LevelSmoother, motion_params, parse_motion, parse_speed,
                                 parse_sub_styles, range_frac, range_grid, speed_params, wave_contrast)
from . import metrics, vis_draw, vis_paths

MODES = VIS_MODES                  # v027: bars · wave · radial · gram · chart
HIST_S = 10.0
FPS = 30
WAVE_SPAN_S = 3.0          # v042 (f71 M4): 파일 파형 기준 웨이브 = 지금 ±1.5초 (전 ±3초)
HINT_S = 1.5               # v042 (f72 V2): 형태를 바꾸면 설명 한 줄


class VisView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode = "chart"
        self.wave: list[float] = [0.0] * 256           # 파일 파형 포락선 (웨이브 · 파일 기준)
        self.sm = BandSmoother(VIS_BANDS)              # v026: 막대 · 웨이브 움직임
        self.bar_style = "round"                       # v027: round · led · mirror · reflex
        self.gram = GramHistory(VIS_BANDS)             # v027: 스펙트로그램 기록 (이 모드일 때만 쌓음)
        self.hist: deque = deque(maxlen=int(HIST_S * FPS))      # (rms, peak)
        self._hist_db: deque = deque(maxlen=self.hist.maxlen)   # v032 (f60 P1): 같은 칸의 (rms dB, 피크 dB) — 넣을 때 한 번만 계산
        self.cur_db = DB_FLOOR
        self.fallback = False
        self.gain = 1.0                                   # (v017 파동 자동 키움 — 오실로스코프와 함께 쓰지 않음, 호환용)
        self._t = None
        # v042 (f71 M1 · M3 · f72 V1): 움직임 강화 · 세부 모양 · 설명
        self.motion = "max"
        self.enh = BandEnhancer(VIS_BANDS)
        self.rng = AdaptiveRange()
        self.sub = parse_sub_styles("")
        self.hint, self._hint_until = "", 0.0
        self._tb = None
        self._rng_dt = 0.0
        self._contrast_key, self._contrast = None, []
        self.speed = "normal"                                  # v043 (f75): 속도 = 시간 (움직임 = 크기)
        self._lv_r, self._lv_p = LevelSmoother(), LevelSmoother()
        self._tf = None
        self.sm.set_speed(self.speed)
        metrics.fix(self, min_h=150)  # v033 (f61 H5): 글자 배율 · v042: 형태 줄(약 30px)이 생겨 180 → 150 (블럭 전체 높이는 같음)

    # 예전 이름 (v025 까지): 지금 보이는 막대 높이 · 꼭대기
    bands = property(lambda self: self.sm.v)
    peak_hold = property(lambda self: self.sm.peaks)

    # ---- 데이터
    def push_frame(self, wave, rms, peak):
        self.fallback = False
        self._hist_add(rms, peak)
        self.cur_db = to_db(peak)

    def _hist_add(self, rms, peak):
        """레벨 기록 한 칸 + 그 dB (v032 f60 P1: 전에는 그릴 때마다 300칸 × 2 번 log10 — 기본 모드 '레벨' 프레임 시간의 약 40 %)
        v043 (f75): 속도 설정의 다듬기 τ 로 RMS · 피크를 부드럽게 (빠름 = 원값)"""
        now = time.monotonic()
        dt = 1.0 / FPS if self._tf is None else min(0.5, max(0.0, now - self._tf))
        self._tf = now
        tau = speed_params(self.speed)[4]
        rms, peak = self._lv_r.step(rms, dt, tau), self._lv_p.step(peak, dt, tau)
        self.hist.append((rms, peak))
        self._hist_db.append((to_db(rms), to_db(peak)))

    def _hist_dbs(self):
        """(rms dB, 피크 dB) 목록 — hist 를 밖에서 직접 바꿨으면(예전 코드 · 테스트) 다시 계산해 맞춤"""
        if len(self._hist_db) != len(self.hist):
            self._hist_db = deque(((to_db(r), to_db(p)) for r, p in self.hist), maxlen=self.hist.maxlen)
        return self._hist_db

    def set_motion(self, m):
        self.motion = parse_motion(m)
        self.update()

    def set_speed(self, s):
        """v043 (f75): 조금 느림 · 보통 · 빠름 — 막대 오름 · 내림 · 꼭대기, 레벨 다듬기"""
        self.speed = parse_speed(s)
        self.sm.set_speed(self.speed)
        self.update()

    def show_hint(self, text: str):
        self.hint, self._hint_until = text, time.monotonic() + HINT_S
        self.update()

    def _band_dt(self) -> float:
        now = time.monotonic()
        dt = 0.05 if self._tb is None else min(0.5, max(0.0, now - self._tb))
        self._tb = now
        return dt

    def push_bands(self, lv):
        """v042 (f71 M3): 밴드 → 강조(장기 평균 일부 빼기) + 자동 이득 → 움직임 목표"""
        self.sm.set_target(self.enh.process(lv, self._band_dt(), self.motion, self.speed))

    def _contrasted(self, peaks):
        """곡 파형 대비 (M2 와 같은 규칙) — 곡 · 강도가 같으면 다시 계산하지 않음"""
        key = (id(peaks), len(peaks), self.motion)
        if key != self._contrast_key:
            g = motion_params(self.motion)[6]
            self._contrast_key, self._contrast = key, (wave_contrast(peaks, g) if g > 1.0 else list(peaks))
        return self._contrast

    def push_fallback(self, peaks, pos_ms, dur_ms):
        """파일 파형 기준 (mpv · 스펙트럼 끔) — v042: 대비 + ±1.5초 + 밴드 강조"""
        self.fallback = True
        win = peaks_window(self._contrasted(peaks), pos_ms, dur_ms, 256, WAVE_SPAN_S)
        self.wave = win
        lvl = win[len(win) // 2] if win else 0.0
        self._hist_add(lvl * 0.7, lvl)
        self.cur_db = to_db(lvl)
        n = self.sm.n
        self.sm.set_target(self.enh.process([win[int(i * (len(win) - 1) / (n - 1))] if win else 0.0 for i in range(n)],
                                            self._band_dt(), self.motion, self.speed))

    def tick(self, dt: float | None = None):
        """프레임마다 (VisBlock 타이머): 움직임 한 단계. dt = None → 실제 지난 시간"""
        now = time.monotonic()
        if dt is None:
            dt = 1.0 / FPS if self._t is None else now - self._t
        self._t = now
        self.sm.step(dt)
        if self.mode == "gram":
            self.gram.push(self.sm.v)
        self._rng_dt += dt
        if self._rng_dt >= 0.2 and self.hist:                   # v042 (f71 M1): 레벨 차트 범위는 0.2초마다
            dbs = self._hist_dbs()
            self.rng.update([d[0] for d in dbs], [d[1] for d in dbs], self._rng_dt, self.motion)
            self._rng_dt = 0.0

    def clear(self):
        self.hist.clear()
        self._hist_db.clear()
        self.wave = [0.0] * 256
        self.sm.reset()
        self.enh.reset()
        self.rng.reset()
        self._lv_r.reset()
        self._lv_p.reset()
        self.gram.clear()
        self.cur_db = DB_FLOOR
        self.update()

    # ---- 그리기
    def paintEvent(self, _e):
        s = skinmod.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        rad = metrics.dp(10)                              # v033 (f61 H6): 모서리 · 안쪽 여백도 글자 배율 (10pt = 그대로)
        path.addRoundedRect(r, rad, rad)
        p.fillPath(path, QColor(s.graph_bg))
        p.setPen(QPen(QColor(s.line), 1))
        p.drawPath(path)
        mx, my = metrics.dp(10), metrics.dp(8)
        inner = r.adjusted(mx, my, -mx, -my)
        getattr(self, "_draw_" + self.mode, self._draw_chart)(p, inner, s)
        p.setFont(skinmod.role_font(self.font(), "tiny"))
        if self.fallback:
            p.setPen(QColor(s.dim))
            p.drawText(inner, int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom), "파일 파형 기준")
        if self.hint and time.monotonic() < self._hint_until:     # v042 (f72 V2)
            p.setPen(QColor(s.text))
            p.drawText(inner, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom), self.hint)
        p.end()

    def _chart_cols(self):
        """v033 (f61 H6): 눈금 글자 칸 · 지금 dB 칸 폭을 글꼴로 잼 — 전에는 28 · 44px 고정이라 큰 글자(13~16pt)에서
        '-12 dB' 가 '2 dB' 처럼 잘렸음. 10pt 는 글자가 칸보다 작아 예전 값 그대로 (그림 같음)"""
        f_t = skinmod.role_font(self.font(), "tiny")
        f_b = skinmod.role_font(self.font(), "body", bold=True)
        key = (f_t.key(), f_b.key())                   # v048 (f79 P3): 글꼴이 같으면 잰 값 그대로 (전: 프레임마다 QFontMetrics 2개 × 2번)
        c = getattr(self, "_cols_cache", None)
        if c is not None and c[0] == key:
            return c[1]
        ft, fb = QFontMetrics(f_t), QFontMetrics(f_b)
        val = (max(28, ft.horizontalAdvance("-48")), max(44, fb.horizontalAdvance("-60 dB")), max(18, fb.height()))
        self._cols_cache = (key, val)
        return val

    def _grid(self, p, r, s, labels=True):
        f = skinmod.role_font(self.font(), "tiny")
        p.setFont(f)
        th = QFontMetrics(f).height()
        lab_w = self._chart_cols()[0]
        last = -1e9
        lo, hi = self.rng.lo, self.rng.hi
        for db in range_grid(lo, hi):                    # v042 (f71 M1): 적응 범위 안 눈금 (3 · 6 · 12 dB 간격)
            y = round(r.top() + r.height() * (1.0 - range_frac(db, lo, hi))) + 0.5
            p.setPen(QPen(QColor(s.graph_grid), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(r.left() + lab_w + 2, y), QPointF(r.right(), y))
            if labels and y - last >= th:                # v016: 눈금 글자끼리 겹치면 건너뜀 (큰 글자 · 낮은 블럭)
                last = y
                p.setPen(QColor(s.dim))
                p.drawText(QRectF(r.left(), y - th / 2, lab_w, th), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), f"{db}")

    def _draw_chart(self, p, r, s):
        self._grid(p, r, s)
        lab_w, db_w, db_h = self._chart_cols()
        plot = r.adjusted(lab_w + 4, 0, -(db_w + 2), 0)
        n = self.hist.maxlen or 1
        if self.hist:
            step = plot.width() / max(1, n - 1)
            x0 = plot.right() - (len(self.hist) - 1) * step
            top, ph = plot.top(), plot.height()
            area, line = [], []
            lo, hi = self.rng.lo, self.rng.hi
            span = max(1e-6, hi - lo)                         # v048 (f79 P2): range_frac 와 같은 식을 반복문 안에 (점 600개 = 함수 호출 600번 → 0)
            for i, (rd, pd) in enumerate(self._hist_dbs()):   # v032 (f60 P1): dB 는 넣을 때 계산해 둔 값
                x = x0 + i * step                             # v042 (f71 M1): y = 적응 범위 (전: -60 dB 고정)
                area.append((x, top + ph * (1.0 - min(1.0, max(0.0, (rd - lo) / span)))))
                line.append((x, top + ph * (1.0 - min(1.0, max(0.0, (pd - lo) / span)))))
            g = QLinearGradient(0, plot.top(), 0, plot.bottom())
            c1, c2 = QColor(s.spectrum_hi), QColor(s.spectrum_lo)
            c1.setAlpha(200)
            c2.setAlpha(90)
            g.setColorAt(0, c1)
            g.setColorAt(1, c2)
            # v034 (f62 V1): 톱니 모양 면 · 선을 경로 하나로 그리면 Qt 래스터가 띠를 나눠 여러 번 다시 그림 (음악 13~39 ms/프레임)
            #   → 점 8개씩 조각 (면 = 장치 픽셀 경계에서 잘라 이음 없음) — vis_paths
            if self.sub.get("chart") == "line":                   # v042 (f72 V1): 선 — 평균도 굵은 선
                p.setPen(QPen(QColor(s.spectrum_lo), 2.4))
                vis_paths.stroke_line(p, area)
            else:
                vis_paths.fill_area(p, area, plot.bottom(), plot.right(), QBrush(g))
            p.setPen(QPen(QColor(s.peak), 1.4))
            vis_paths.stroke_line(p, line)
        # 지금 dB · 0 dB(클리핑) 표시
        p.setFont(skinmod.role_font(self.font(), "body", bold=True))
        clip = self.cur_db > -0.5
        p.setPen(QColor(s.rise if clip else s.accent_text))
        txt = "—" if self.cur_db <= DB_FLOOR else f"{self.cur_db:.0f} dB"
        p.drawText(QRectF(r.right() - db_w, r.top(), db_w, db_h), int(Qt.AlignmentFlag.AlignRight), txt)

    def _draw_wave(self, p, r, s):
        """v026 웨이브 — 그리기는 vis_draw.draw_wave (v043: 450줄 규칙 때문에 옮김, 그림 같음)"""
        vis_draw.draw_wave(p, r, s, self.sm.v, self.sm.peaks, self.wave, self.fallback, self.sub.get("wave") == "curve")

    def _draw_bars(self, p, r, s):
        """v026 스펙트럼 · v027 막대 모양 4가지 (vis_draw.draw_bars)"""
        vis_draw.draw_bars(p, r, s, self.sm.v, self.sm.peaks, self.bar_style)

    def _draw_radial(self, p, r, s):
        vis_draw.draw_radial(p, r, s, self.sm.v, self.sm.peaks, self.sub.get("radial", "bars"))

    def _draw_gram(self, p, r, s):
        vis_draw.draw_gram(p, r, s, self.gram, self.sub.get("gram", "theme"))
