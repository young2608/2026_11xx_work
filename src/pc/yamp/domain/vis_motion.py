# -*- coding: utf-8 -*-
"""비주얼라이저 움직임 강화 (vr0.1.0.042, f71 · f72) — Qt 비의존 · 테스트 대상 (vis_math.py 450줄 규칙 때문에 나눔)
Android domain/VisMotion.kt 와 같은 계산 — testdata/vis_motion_cases.txt 로 둘 다 확인"""
import math

from .vis_math import BAR_STYLES, DB_FLOOR, VIS_BANDS
# ================================================================ v042 (f71 · f72): 움직임 강화 — PC · Android 같은 규칙 (testdata/vis_motion_cases.txt)
#   원인: 레벨 차트 바닥 -60 dB 고정(음악은 높이 77~90 % 에 몰림) · 파형 = 구간 최대 피크 / 곡 최대(압축 음원 = 벽돌) ·
#         스펙트럼 고정 기준 · 느린 내림 → 비주얼라이저 블럭의 그래프가 거의 안 움직여 보였음
#   M1 레벨 차트 적응 범위: 화면 = 최근 10초 RMS 하위 5 % ~ 피크 최대 (최소 폭 = 움직임 강도별) — 천천히 따라감
#   M2 파형 대비: 칸마다 RMS · 피크 두 겹 → 곡 안 분위수(p10 → 바닥, p99 → 꼭대기) + 감마
#   M3 스펙트럼 강조: 밴드별 장기 평균 일부 빼기(늘 큰 저음 평평하게) + 자동 이득(최근 최대 → 높이 92 %) + 빠른 반응
#   움직임 강도: normal(예전과 비슷) · strong · max(기본 — "최대한 보이게")

VIS_MOTIONS = ("normal", "strong", "max")
VIS_MOTION_DEFAULT = "max"
VIS_MOTION_NAMES = {"normal": "보통", "strong": "강하게", "max": "최대"}
# (강조 비율, 자동 이득, 오름 τ s, 내림 τ s, 꼭대기 중력, 레벨 최소 폭 dB, 파형 감마)
_MOTION = {
    "normal": (0.0, False, 0.05, 0.35, 2.5, 30.0, 1.0),
    "strong": (0.60, True, 0.03, 0.15, 4.0, 12.0, 1.6),
    "max":    (0.85, True, 0.02, 0.10, 6.0, 8.0, 2.0),
}
# v043 (f74 · f75): '움직임' = 크기(위 표의 강조 · 자동 이득 · 레벨 최소 폭 · 감마)만, 시간은 '속도' 표가 정함
#   (f73 '최대' = 크게 + 가장 빠르게 → "너무 빨라" — 오름 · 내림 τ 는 아래 SPEEDS 를 씀, 위 표의 τ · 중력 칸은 쓰지 않음)
VIS_SPEEDS = ("slow", "normal", "fast")
VIS_SPEED_DEFAULT = "normal"
VIS_SPEED_NAMES = {"slow": "조금 느림", "normal": "보통", "fast": "빠름"}
# (오름 τ, 내림 τ, 꼭대기 머묾 s, 꼭대기 중력, 레벨 다듬기 τ, 시크바 맥동 다듬기 τ, 자동 이득 내려가는 τ)
_SPEED = {
    "slow":   (0.08, 0.50, 0.7, 1.8, 0.20, 0.25, 5.0),
    "normal": (0.04, 0.25, 0.5, 3.0, 0.08, 0.12, 3.0),
    "fast":   (0.02, 0.10, 0.4, 6.0, 0.0, 0.0, 2.0),
}


def parse_speed(s) -> str:
    return s if s in VIS_SPEEDS else VIS_SPEED_DEFAULT


def speed_params(s) -> tuple:
    return _SPEED[parse_speed(s)]


def speed_hint(s) -> str:
    p = speed_params(s)
    return f"속도 {VIS_SPEED_NAMES[parse_speed(s)]} — 오를 때 {p[0]:g}초 · 내려올 때 {p[1]:g}초"


class LevelSmoother:
    """v043 (f75): 값 다듬기 (지수 평균, τ = 0 이면 원값 그대로) — 레벨 차트 · 시크바 맥동"""

    def __init__(self):
        self.v = 0.0
        self._first = True

    def step(self, x: float, dt: float, tau: float) -> float:
        x = float(x)
        if self._first or tau <= 0:
            self.v, self._first = x, False
        else:
            self.v += (x - self.v) * _k(dt, tau)
        return self.v

    def reset(self):
        self.__init__()


ENH_MEAN_S = 4.0          # 밴드 장기 평균 τ
AGC_DECAY_S = 3.0         # 자동 이득 기준(최근 최대)이 내려가는 τ
AGC_TOP = 0.92            # 최근 최대 → 이 높이
AGC_MIN_REF = 0.08        # 이보다 작은 소리는 더 키우지 않음 (잡음 확대 방지, 최대 배율 11.5)
RANGE_UP_S = 0.3          # 적응 범위가 넓어질 때 τ (빠르게)
RANGE_DOWN_S = 2.0        # 좁아질 때 τ (천천히)


def parse_motion(m) -> str:
    return m if m in VIS_MOTIONS else VIS_MOTION_DEFAULT


def motion_params(m) -> tuple:
    return _MOTION[parse_motion(m)]


def _k(dt: float, tau: float) -> float:
    return 1.0 - math.exp(-max(0.0, dt) / tau) if tau > 0 else 1.0


def percentile(vals, q: float) -> float:
    """정렬 후 위치 round(q × (n-1)) 값 (Android 와 같은 단순 분위수)"""
    s = sorted(float(v) for v in vals)
    if not s:
        return 0.0
    return s[int(math.floor(q * (len(s) - 1) + 0.5))]


class BandEnhancer:
    """M3: 밴드 0..1 → 변화가 잘 보이게 (장기 평균 빼기 + 자동 이득). process 는 새 목록을 돌려줌"""

    def __init__(self, n: int = VIS_BANDS):
        self.n = n
        self.mean = [0.0] * n
        self.ref = AGC_MIN_REF
        self._first = True

    def process(self, lv, dt: float, motion: str = VIS_MOTION_DEFAULT, speed: str = VIS_SPEED_DEFAULT) -> list[float]:
        emph, agc = motion_params(motion)[:2]
        lv = [float(x) for x in list(lv)[: self.n]] + [0.0] * max(0, self.n - len(lv))
        km = 1.0 if self._first else _k(dt, ENH_MEAN_S)
        self._first = False
        out = []
        for i, v in enumerate(lv):
            self.mean[i] += (v - self.mean[i]) * km
            out.append(max(0.0, v - emph * self.mean[i]))
        if not agc:
            return [min(1.0, x) for x in out]
        top = max(out) if out else 0.0
        if top > self.ref:
            self.ref = top
        else:
            self.ref = max(AGC_MIN_REF, self.ref + (top - self.ref) * _k(dt, speed_params(speed)[6]))
        g = AGC_TOP / self.ref
        return [min(1.0, x * g) for x in out]

    def reset(self):
        self.__init__(self.n)


def range_target(rms_dbs, peak_dbs, min_span: float) -> tuple[float, float]:
    """M1: 레벨 차트 목표 범위 (lo, hi) dB — hi = 피크 최대 + 1 (≤ 0), lo = RMS 하위 5 % − 1, 폭 ≥ min_span, lo ≥ DB_FLOOR"""
    if not rms_dbs:
        return DB_FLOOR, 0.0
    hi = min(0.0, max(float(x) for x in peak_dbs) + 1.0) if peak_dbs else 0.0
    lo = percentile(rms_dbs, 0.05) - 1.0
    lo = min(lo, hi - min_span)
    lo = max(DB_FLOOR, lo)
    if hi - lo < min_span:
        hi = min(0.0, lo + min_span)
        lo = max(DB_FLOOR, hi - min_span)
    return lo, hi


class AdaptiveRange:
    """M1: 레벨 차트 화면 범위 — 넓어질 땐 빠르게(0.3 s), 좁아질 땐 천천히(2 s)"""

    def __init__(self):
        self.lo, self.hi = DB_FLOOR, 0.0
        self._first = True

    def update(self, rms_dbs, peak_dbs, dt: float, motion: str = VIS_MOTION_DEFAULT):
        span = motion_params(motion)[5]
        tlo, thi = range_target(rms_dbs, peak_dbs, span)
        if self._first:
            self.lo, self.hi, self._first = tlo, thi, False
            return self.lo, self.hi
        self.hi += (thi - self.hi) * _k(dt, RANGE_UP_S if thi > self.hi else RANGE_DOWN_S)
        self.lo += (tlo - self.lo) * _k(dt, RANGE_UP_S if tlo < self.lo else RANGE_DOWN_S)
        return self.lo, self.hi

    def frac(self, db: float) -> float:
        return range_frac(db, self.lo, self.hi)

    def reset(self):
        self.__init__()


def range_frac(db: float, lo: float, hi: float) -> float:
    return min(1.0, max(0.0, (float(db) - lo) / max(1e-6, hi - lo)))


def range_grid(lo: float, hi: float) -> list[int]:
    """적응 범위 안 눈금 dB (위 → 아래): 폭 ≤ 15 → 3 dB, ≤ 30 → 6, 그 밖 12 간격 (끝 0.5 dB 안쪽은 뺌)"""
    span = hi - lo
    step = 3 if span <= 15 else (6 if span <= 30 else 12)
    out = []
    d = int(math.floor(hi / step)) * step
    while d > lo + 0.5:
        if d < hi - 0.5:
            out.append(d)
        d -= step
    return out


def wave_contrast(vals, gamma: float, floor: float = 0.12) -> list[float]:
    """M2: 곡 파형(0..1) 대비 — p10 → floor, p99 → 1, 그 사이 감마 (조용한 곳 · 큰 곳 차이가 보이게). 0 은 0 그대로"""
    v = [max(0.0, float(x)) for x in vals]
    if not v:
        return []
    pos = [x for x in v if x > 0.0]                    # 무음(0) 칸은 분위수에서 뺌
    if not pos:
        return [0.0] * len(v)
    lo, hi = percentile(pos, 0.10), percentile(pos, 0.99)
    if hi - lo < 1e-4:
        return [0.0 if x <= 0 else min(1.0, 0.6) for x in v]
    out = []
    for x in v:
        if x <= 0.0:
            out.append(0.0)
            continue
        t = min(1.0, max(0.0, (x - lo) / (hi - lo)))
        out.append(floor + (1.0 - floor) * t ** gamma)
    return out


def motion_score(frames) -> float:
    """M5 움직임 지표: 연속 프레임(각 0..1 목록) 사이 평균 절대 변화 (높이 비율). 0 = 정지"""
    if len(frames) < 2:
        return 0.0
    tot, cnt = 0.0, 0
    for a, b in zip(frames, frames[1:]):
        for x, y in zip(a, b):
            tot += abs(float(y) - float(x))
            cnt += 1
    return tot / cnt if cnt else 0.0


# ---- V1 (f72): 비주얼라이저 블럭 '형태 줄' — 모드별 세부 모양 (첫 값 = 기본)
SUB_STYLES = {
    "bars": BAR_STYLES,                       # 둥근 · LED · 미러 · 반사 (vis_bar_style 로 따로 저장 — 예전 값 유지)
    "wave": ("fill", "curve"),
    "radial": ("bars", "line"),
    "gram": ("theme", "fire"),
    "chart": ("area", "line"),
}
SUB_NAMES = {"round": "둥근", "led": "LED", "mirror": "미러", "reflex": "반사", "curve": "곡선", "fill": "채움",
             "bars": "막대", "line": "선", "fire": "불꽃", "theme": "테마색", "area": "면"}
MODE_NAMES = {"bars": "스펙트럼", "wave": "웨이브", "radial": "원형", "gram": "스펙트로그램", "chart": "레벨"}
MODE_HINTS = {"bars": "스펙트럼 — 낮은 소리 ← → 높은 소리",
              "wave": "웨이브 — 스펙트럼을 위아래 대칭 곡선으로",
              "radial": "원형 — 12시 = 낮은 소리, 둘레를 따라 높은 소리",
              "gram": "스펙트로그램 — 오른쪽 = 지금, 위 = 높은 소리, 밝을수록 큼",
              "chart": "레벨 — 최근 10초 소리 크기 (화면 범위 자동)"}


def parse_sub_styles(s) -> dict:
    """config vis_sub_style 'wave:fill,radial:line' → {mode: style} (모르는 값은 빼고, 없는 모드 = 기본)"""
    out = {m: v[0] for m, v in SUB_STYLES.items() if m != "bars"}
    for part in str(s or "").split(","):
        if ":" in part:
            m, v = (x.strip() for x in part.split(":", 1))
            if m in out and v in SUB_STYLES[m]:
                out[m] = v
    return out


def format_sub_styles(d: dict) -> str:
    return ",".join(f"{m}:{d[m]}" for m in ("wave", "radial", "gram", "chart") if m in d)
