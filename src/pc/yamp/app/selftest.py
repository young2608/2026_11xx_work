# -*- coding: utf-8 -*-
"""exe 자체 검사 (vr0.1.0.044, f76 R1) — build.sh 가 PyInstaller 직후 `exe --selftest 결과.json` 으로 부름
  창을 띄우지 않고: yamp 모든 모듈 · PyQt6(QtMultimedia 포함) · numpy · mutagen · sqlite3 import + 버전 · 빌드 시각을 json 으로 씀
  (전: 빌드는 exe 파일이 생겼는지만 봐서, 묶을 때 빠진 모듈이 있어도 '성공' → 사용자가 실행해야 알 수 있었음)
  windowed exe 는 표준 출력이 없어 결과는 파일로. 반환: 0 = 모두 OK"""
import importlib
import json
import pkgutil
import sys
import time

EXTRA = ("PyQt6.QtCore", "PyQt6.QtGui", "PyQt6.QtWidgets", "PyQt6.QtMultimedia", "numpy", "mutagen", "sqlite3",
         "yamp.app.mainwindow")


def collect() -> dict:
    import yamp
    from yamp import version as V
    failed, n = {}, 0
    names = [m.name for m in pkgutil.walk_packages(yamp.__path__, "yamp.", onerror=lambda _n: None)]
    for name in names + list(EXTRA):
        try:
            importlib.import_module(name)
            n += 1
        except Exception as e:  # noqa — 무엇이든 실패로 기록
            failed[name] = f"{type(e).__name__}: {e}"[:200]
    return {"ok": not failed, "version": V.VERSION, "build_time": V.build_time(), "frozen": bool(getattr(sys, "frozen", False)),
            "python": sys.version.split()[0], "modules": n, "failed": failed, "time": time.strftime("%Y-%m-%d %H:%M:%S")}


def vis_ms(frames: int = 40, dpr: float = 2.0) -> dict:
    """v049 (f80 R2): 비주얼라이저 1프레임(움직임 + 그리기) 중앙값 ms — 레벨(기본) · 웨이브, 900×260 · 200 %, 음악 같은 무작위 값.
    창을 띄우지 않고 QImage 에 그림 (Windows 실제 래스터 값을 빌드 로그에 남겨 성능이 나빠지면 바로 보이게)"""
    import random
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QImage, QPainter
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(["selftest"])  # noqa: F841 — 그리기에 필요
    from yamp.domain.vis_math import VIS_BANDS
    from yamp.ui.vis_block import VisView
    out = {}
    for mode in ("chart", "wave"):
        rnd = random.Random(1)
        v = VisView()
        v.resize(900, 260)
        v.mode = mode
        img = QImage(int(900 * dpr), int(260 * dpr), QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        ts = []
        for i in range(300 + frames):                           # 앞 300 = 레벨 기록 10초 채우기 (그리지 않음)
            r = 0.2 + 0.15 * rnd.random()
            t0 = time.perf_counter()
            v.push_frame(None, r, min(1.0, r * 1.8))
            v.push_bands([rnd.random() * 0.9 for _ in range(VIS_BANDS)])
            v.tick(1 / 30)
            if i >= 300:
                p = QPainter(img)
                v.render(p, QPoint())
                p.end()
                ts.append(time.perf_counter() - t0)
        ts.sort()
        out[mode] = round(ts[len(ts) // 2] * 1000, 2)
        v.deleteLater()
    return out


def _fill_library(lib, n: int, plays: int):
    """가짜 라이브러리 n 곡 + 재생 기록 (가수 300 · 앨범 1200 · 장르 6) — 앞 1/5 곡만 들은 기록"""
    import random
    rnd = random.Random(3)
    now = int(time.time())
    genres = ("Pop", "Rock", "Jazz", "Ballad", "Hip Hop", "K-Pop")
    with lib.batch():
        for i in range(n):
            lib.upsert(f"C:/Music/A{i % 300}/Al{i % 1200}/{i:05d}.mp3", f"Song {i}", f"Artist{i % 300}",
                       f"Album{i % 1200}", genres[i % 6], "2020", 200.0, now=now - rnd.randint(0, 86400 * 300))
    keys = [r[0] for r in lib.db.execute("SELECT key FROM tracks")]
    with lib.batch():
        for j in range(plays):
            lib.record_play(rnd.choice(keys[: max(1, n // 5)]), now - rnd.randint(0, 86400 * 200), 60000, 200000,
                            int(rnd.random() < 0.6), int(rnd.random() < 0.2), j // 15)
    return keys, now


def _tag_timing(root, lib, files: int = 200) -> tuple:
    """재생 목록 태그 작업 (f86 T1): 처음(파일 읽기) · 다시(캐시) ms — 작은 WAV 파일"""
    import wave
    from yamp.app.jobs import TagJob
    from yamp.data.track import Track
    paths = []
    for i in range(files):
        p = root / f"{i:03d}. 가수 - 노래 {i}.wav"
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\0\0" * 800)
        paths.append(str(p))

    class _Em:
        class progress:  # noqa: N801
            emit = staticmethod(lambda: None)
    out = []
    for _ in range(2):
        t0 = time.perf_counter()
        TagJob([Track(p) for p in paths], _Em, [1], 1, lib).run()
        out.append(round((time.perf_counter() - t0) * 1000, 1))
    return out[0], out[1]


def lib_tracks(default: int = 20000) -> int:
    """v064 (f89 R1): 라이브러리 시간 곡 수 — 환경 변수 YAMP_SELFTEST_LIB_N (테스트는 작게 · exe 는 기본 2만). 100 ~ 200000"""
    import os
    try:
        n = int(os.environ.get("YAMP_SELFTEST_LIB_N", "") or default)
    except ValueError:
        n = default
    return max(100, min(200_000, n))


def library_timing(n: int = 20000, plays: int | None = None) -> dict:
    """v062 (f88 N3): 큰 라이브러리 시간 (Windows 실제 값을 빌드 로그에) — 통계 · 추천 홈 · 라디오 계산 · 태그 200곡 처음/캐시"""
    import random
    import tempfile
    from pathlib import Path
    from yamp.data.library import Library
    from yamp.domain import recommend as R
    with tempfile.TemporaryDirectory() as td:
        lib = Library(Path(td) / "library.db")
        try:
            keys, now = _fill_library(lib, n, n * 3 if plays is None else plays)     # 기록 = 곡 수 × 3 (2만 곡 = 6만)

            def ms(fn):
                t0 = time.perf_counter()
                fn()
                return round((time.perf_counter() - t0) * 1000, 1)
            st = []
            r = {"tracks": n, "stats_ms": ms(lambda: st.append(lib.stats(now)))}
            r["home_ms"] = ms(lambda: R.build_home(lib.stats(now), now, lib.co_pairs(), lib.last_played_key(),
                                                   lib.recent_keys(now), rng=random.Random(1)))
            r["radio_ms"] = ms(lambda: R.similar(lib.stats(now), keys[0], lib.co_pairs(), lib.recent_keys(now),
                                                 rng=random.Random(2)))
            r["tag_read_ms"], r["tag_cache_ms"] = _tag_timing(Path(td), lib)
        finally:
            lib.close()
    return r


def run(out_path: str) -> int:
    d = collect()
    if d["ok"]:
        try:
            d["vis_ms"] = vis_ms()
        except Exception as e:  # noqa — 참고 값이라 검사 결과(ok)에는 넣지 않음
            d["vis_error"] = f"{type(e).__name__}: {e}"[:200]
        try:
            d["lib_ms"] = library_timing(lib_tracks())   # v062 (f88 N3): 참고 값 (판정에 안 씀)
        except Exception as e:  # noqa
            d["lib_error"] = f"{type(e).__name__}: {e}"[:200]
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    return 0 if d["ok"] else 1
