# -*- coding: utf-8 -*-
"""공용 테스트 벡터: 00__build/src/testdata/vis_motion_cases.txt (vr0.1.0.042, f71 · f72 — PC · Android 같은 값)
    python tests/gen_vis_motion.py
줄 형식 ('|' 구분, 숫자 6자리):
  ENH motion|dt|f1;f2;…(각 'a,b,c')|마지막 출력
  RANGE min_span|rms_dbs|peak_dbs|lo|hi
  GRID lo|hi|눈금들
  CONTRAST gamma|입력|출력
  PIPE motion|speed|프레임 수|움직임 지표|출렁임 폭   (±3 dB 로 흔들리는 큰 소리 → 강조 → BandSmoother 30fps) — v043: 속도 칸
  SPEED speed|오름|내림|머묾|중력|레벨 τ|맥동 τ|이득 τ   (v043 f75)
  LSM tau|dt|입력들|출력들   (v043 LevelSmoother)
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from yamp.domain.vis_math import BandSmoother  # noqa: E402
from yamp.domain import vis_motion as M  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "testdata" / "vis_motion_cases.txt"


def f6(x):
    return f"{x:.6f}"


def loud_frames(n_frames, bands=8):
    """큰 소리(0.78 ~ 0.88)가 박자(2 Hz)마다 흔들리는 밴드 레벨 — 압축 음원 흉내
    v043 (f75): + 11 Hz 잔떨림(±0.03) — '너무 빠름' 은 이 잔떨림이 그대로 보이는 것 (속도 설정이 다듬는 대상)"""
    out = []
    for k in range(n_frames):
        t = k / 30.0
        out.append([0.83 + 0.05 * math.sin(2 * math.pi * 2.0 * t + b * 0.7) + 0.03 * math.sin(2 * math.pi * 11.0 * t + b * 1.3)
                    for b in range(bands)])
    return out


def pipe_frames(motion, speed, n=120):
    e = M.BandEnhancer(8)
    sm = BandSmoother(8)
    sm.set_speed(speed)
    frames = []
    for lv in loud_frames(n):
        sm.set_target(e.process(lv, 1 / 30, motion, speed))
        sm.step(1 / 30)
        frames.append(list(sm.v))
    return frames[30:]


def pipe(motion, speed="fast", n=120):
    return M.motion_score(pipe_frames(motion, speed, n))


def swing(motion, speed, n=120):
    """출렁임 폭: 첫 밴드의 최대 - 최소"""
    v = [f[0] for f in pipe_frames(motion, speed, n)]
    return max(v) - min(v)


def main():
    L = ["# vr0.1.0.042 (f71 · f72) 비주얼라이저 움직임 강화 — tests/gen_vis_motion.py 가 만듦 (PC · Android 공용)"]
    for motion in M.VIS_MOTIONS:
        e = M.BandEnhancer(4)
        fr = [[0.8, 0.5, 0.3, 0.1], [0.82, 0.48, 0.35, 0.12], [0.6, 0.55, 0.3, 0.05], [0.9, 0.4, 0.2, 0.2]]
        last = None
        for f in fr:
            last = e.process(f, 0.05, motion)
        L.append("ENH " + "|".join([motion, "0.05", ";".join(",".join(str(x) for x in f) for f in fr), ",".join(f6(x) for x in last)]))
    for span, rms, pk in ((8.0, [-10, -9, -8, -12, -11, -9.5], [-3, -2, -4]), (12.0, [-30, -28, -25, -40], [-20, -18]),
                          (30.0, [-6, -6.5, -7], [-0.5, -1]), (8.0, [-70, -65], [-60])):
        lo, hi = M.range_target(rms, pk, span)
        L.append("RANGE " + "|".join([str(span), ",".join(str(x) for x in rms), ",".join(str(x) for x in pk), f6(lo), f6(hi)]))
    for lo, hi in ((-14.0, -1.0), (-30.0, -2.0), (-60.0, 0.0), (-9.0, -1.0)):
        L.append("GRID " + "|".join([f6(lo), f6(hi), ",".join(str(x) for x in M.range_grid(lo, hi))]))
    for g, vals in ((1.6, [0.9, 0.92, 0.95, 1.0, 0.0, 0.85]), (2.0, [0.2, 0.5, 0.7, 0.71, 0.99]), (1.6, [0.5, 0.5, 0.5])):
        L.append("CONTRAST " + "|".join([str(g), ",".join(str(x) for x in vals), ",".join(f6(x) for x in M.wave_contrast(vals, g))]))
    for motion in M.VIS_MOTIONS:
        for speed in M.VIS_SPEEDS:
            L.append("PIPE " + "|".join([motion, speed, "120", f6(pipe(motion, speed)), f6(swing(motion, speed))]))
    for sp in M.VIS_SPEEDS:
        L.append("SPEED " + "|".join([sp] + [f"{x:g}" for x in M.speed_params(sp)]))
    for tau, dt, xs in ((0.08, 1 / 30, [0.0, 1.0, 1.0, 1.0, 0.2]), (0.0, 1 / 30, [0.3, 0.9, 0.1]), (0.25, 0.05, [1.0, 0.0, 0.0, 0.0])):
        sm = M.LevelSmoother()
        out = [sm.step(x, dt, tau) for x in xs]
        L.append("LSM " + "|".join([str(tau), repr(dt), ",".join(str(x) for x in xs), ",".join(f6(x) for x in out)]))
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    print(OUT, len(L))


if __name__ == "__main__":
    main()
