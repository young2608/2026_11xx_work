# -*- coding: utf-8 -*-
"""비주얼라이저 블럭 (vr0.1.0.014, f26 §3.3 → v026 f51 재구성) — 지금 재생 화면

  모드 (config 값은 그대로): bars = 스펙트럼 (막대 + 떨어지는 꼭대기) · wave = 웨이브 (스펙트럼을 위아래 대칭 부드러운 곡선)
        chart = 레벨 (최근 10초 소리 크기: RMS 면 + 피크 선 + dB 눈금)
  v026: 막대 · 웨이브는 BandSmoother (오를 때 50 ms · 내릴 때 350 ms 곡선, 꼭대기 0.5초 머문 뒤 중력 낙하) — 전에는
        들어온 값을 그대로 그려 너무 빨리 흔들렸음 · 오실로스코프(사인파 모양) 없앰
        파일 파형 기준(mpv · 스펙트럼 끔): 웨이브 = 지금 위치 앞뒤 3초 파형 포락선(가운데 = 지금) · 막대 = 그 포락선을 밴드로
  데이터: Qt 엔진 = 재생 중 오디오 버퍼 (SpectrumAnalyzer.frame / levels)
          mpv 엔진 · 스펙트럼 끔 = 곡 파형(peaks) + 재생 위치로 대신 ("파일 파형 기준")
  그리기: 30fps, 멈춤 · 창/페이지 안 보임이면 멈춤 (장시간 운용) · 색 = 테마 토큰 · 1px 선은 반 픽셀 정렬
"""
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .iconbutton import IconButton
from . import metrics
from ..domain.vis_math import (BAR_STYLES, DB_FLOOR, DB_GRID, VIS_BANDS, VIS_MODES, BandSmoother,  # noqa: F401  옛 경로
                               GramHistory, db_y, next_bar_style, peaks_window, smooth_curve, to_db)
from ..domain.vis_motion import MODE_HINTS, format_sub_styles, parse_speed, parse_sub_styles, speed_hint
from .vis_view import FPS, HINT_S, HIST_S, MODES, WAVE_SPAN_S, VisView  # noqa: F401  (f85 M2: 그림은 vis_view.py)


class VisBlock(QWidget):
    """제목은 Section(접기)이 그림 — 여기는 모드 버튼 줄 + 그림"""

    def __init__(self, cfg, parent=None, header=True):
        super().__init__(parent)
        self.cfg = cfg
        self.view = VisView(self)
        self.view.mode = cfg["vis_mode"] if cfg["vis_mode"] in MODES else "chart"
        bs = cfg["vis_bar_style"]
        self.view.bar_style = bs if bs in BAR_STYLES else "round"
        self.view.sub = parse_sub_styles(_get(cfg, "vis_sub_style", ""))        # v042 (f72 V1)
        self.view.set_motion(_get(cfg, "vis_motion", "max"))                    # v042 (f71): 기본 = 최대
        self.view.set_speed(_get(cfg, "vis_speed", "normal"))                   # v043 (f75): 기본 = 보통
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        metrics.spacing(v, 6)
        row = QHBoxLayout()
        metrics.spacing(row, 2)
        self.mode_row = row                 # Section 제목 줄로 옮겨 붙일 수 있음 (지금 재생 페이지)
        self.btns = {}
        for mode, icon, key in (("bars", "eq", "vis_bars"), ("wave", "wave", "vis_wave"), ("radial", "radial", "vis_radial"),
                                ("gram", "gram", "vis_gram"), ("chart", "chart", "vis_chart")):   # v026: 스펙트럼 먼저 · v027: 원형 · 스펙트로그램
            b = IconButton(icon, key, lambda _=False, m=mode: self.set_mode(m), checkable=True, size=18)
            self.btns[mode] = b
            row.addWidget(b)
        if header:
            row.insertStretch(0, 1)
            v.addLayout(row)
        from .vis_form import VisForm
        self.form = VisForm(self)                                               # v042 (f72 V1): 형태 줄 (블럭 안)
        self.form.subChosen.connect(self.set_sub_style)
        self.form.motionChosen.connect(self.set_motion)
        self.form.speedChosen.connect(self.set_speed)
        v.addWidget(self.form)
        v.addWidget(self.view, 1)
        self._sync_btns()
        self._timer = QTimer(self, interval=int(1000 / FPS), timeout=self._frame)
        self.active = False
        self.source = None            # 대신 그릴 때: () -> (peaks, pos_ms, dur_ms, playing)
        self._got_pcm = 0

    def _frame(self):
        self.tick_fallback()
        self.view.tick()                                    # v026: 막대 · 웨이브 움직임 (지난 시간 기준)
        self.view.update()

    BAR_STYLE_NAMES = {"round": "둥근 막대", "led": "LED", "mirror": "미러 (가운데 = 낮은 소리)", "reflex": "반사"}

    def set_mode(self, m):
        """모드 바꾸기 — v042 (f72 V1): '스펙트럼을 또 누르면 막대 모양' 숨은 동작 없앰 → 형태 줄 칩으로. 바꾸면 설명 한 줄"""
        if m not in MODES:
            return
        changed = m != self.view.mode
        self.view.mode = m
        self.cfg["vis_mode"] = m
        self._sync_btns()
        if changed:
            self.view.show_hint(MODE_HINTS.get(m, ""))
        self.view.update()

    def set_sub_style(self, st):
        """형태 줄 세부 모양 (지금 모드) — 스펙트럼은 vis_bar_style, 나머지는 vis_sub_style 에 저장"""
        m = self.view.mode
        if m == "bars":
            self.set_bar_style(st)
            return
        d = dict(self.view.sub)
        d[m] = st
        self.view.sub = parse_sub_styles(format_sub_styles(d))
        self.cfg["vis_sub_style"] = format_sub_styles(self.view.sub)
        self._sync_btns()
        self.view.update()

    def set_motion(self, mo):
        self.view.set_motion(mo)
        self.cfg["vis_motion"] = self.view.motion
        self._sync_btns()

    def set_speed(self, sp):
        changed = parse_speed(sp) != self.view.speed
        self.view.set_speed(sp)
        self.cfg["vis_speed"] = self.view.speed
        self._sync_btns()
        if changed:
            self.view.show_hint(speed_hint(self.view.speed))

    def set_bar_style(self, st):
        if st in BAR_STYLES:
            self.view.bar_style = st
            self.cfg["vis_bar_style"] = st
            self._sync_btns()
            self.view.update()

    def _sync_btns(self):
        for m, b in self.btns.items():
            b.setChecked(m == self.view.mode)
        b = self.btns.get("bars")
        if b is not None:
            b.set_state(f"막대 모양: {self.BAR_STYLE_NAMES.get(self.view.bar_style, '')}")
        f = getattr(self, "form", None)
        if f is not None:
            m = self.view.mode
            f.refresh(m, self.view.bar_style if m == "bars" else self.view.sub.get(m, ""), self.view.motion, self.view.speed)

    def on_frame(self, fr):
        self._got_pcm = 6                                   # 최근 0.2초 안에 PCM 이 왔음
        self.view.push_frame(*fr)

    def on_levels(self, lv):
        self.view.push_bands(lv)

    def tick_fallback(self):
        """PCM 이 안 오면(mpv · 스펙트럼 끔) 파일 파형으로"""
        if self._got_pcm > 0:
            self._got_pcm -= 1
            return
        if self.source is None:
            return
        peaks, pos, dur, playing = self.source()
        if playing and peaks:
            self.view.push_fallback(peaks, pos, dur)

    def set_active(self, on: bool):
        """보일 때 · 재생 중만 30fps"""
        on = bool(on)
        if on == self.active:
            return
        self.active = on
        if on:
            self._timer.start()
        else:
            self._timer.stop()
            self.view.update()

    def set_skin(self, _s=None):
        self.view.update()


def _get(cfg, k, default):
    try:
        v = cfg[k]
    except (KeyError, TypeError):
        return default
    return default if v in (None, "") else v
