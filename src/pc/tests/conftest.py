# -*- coding: utf-8 -*-
"""공용 테스트 도우미 (vr0.1.0.010, P2)
Windows MSYS2 에는 soundfile(libsndfile) 패키지가 없어 v006~v009 GUI·컨트롤러 테스트 일부가 건너뛰어졌음.
→ 소리 파일 만들기를 표준 라이브러리 wave 로 바꿈. soundfile 이 있으면 그대로 사용(FLAC·AIFF 등 실제 형식).
  soundfile 이 없고 확장자가 wav 가 아니면 내용은 WAV 로 씀 — FFmpeg 는 내용으로 형식을 알아내므로
  목록·재생 테스트에는 충분 (실제 FLAC 헤더가 필요한 태그 테스트만 따로 importorskip)."""
import math
import os
import struct
import sys
import wave
from pathlib import Path

# 모든 테스트 공통: 화면 없이 · 오디오 데몬 없는 리눅스 CI 에서 pipewire 크래시 회피 (test_gui 와 같음)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform.startswith("linux"):
    os.environ.setdefault("QT_AUDIO_BACKEND", "alsa")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# vr0.1.0.011b: 테스트 중 인터넷 차단 — 화면·컨트롤러 테스트가 곡을 틀면 가사 서비스가 알송·LRCLIB 에 실제로 접속해
#   Windows(인터넷 연결됨)에서는 요청마다 제한 시간(6초)을 기다려 테스트가 수 분 ~ 수십 분 걸렸음.
#   (Linux 빌드 환경은 인터넷이 막혀 바로 실패 → 빠름, 그래서 차이를 못 봤음)
#   네트워크가 필요한 테스트는 각자 _post / _get 을 가짜로 바꿔 씀.
import urllib.error  # noqa: E402
import urllib.request  # noqa: E402


def _no_network(*a, **k):
    raise urllib.error.URLError("테스트 중 인터넷 사용 안 함 (tests/conftest.py)")


urllib.request.urlopen = _no_network


# v041 (f70 W1): 2026-11-26 13:31 Windows 빌드에서 test_v035 가 'Windows fatal exception: access violation' 으로 pytest 전체가 죽음
#   (위젯 목록을 도는 중). 앞 테스트가 닫은 창(deleteLater · 파이썬이 가진 창)이 '언제' 지워지는지가 GC 시점에 달려 있어
#   다음 테스트 도중에 C++ 객체가 사라질 수 있음 → 테스트마다 끝에서 지울 것을 바로 지움 (테스트 사이 경계를 확정)
import gc  # noqa: E402
import shutil  # noqa: E402

import pytest  # noqa: E402


def settle_qt():
    """미뤄 둔 삭제(DeferredDelete) 처리 + 순환 참조 정리 + 한 번 더 — QApplication 이 없으면 아무것도 안 함"""
    core = sys.modules.get("PyQt6.QtCore")
    if core is None or core.QCoreApplication.instance() is None:
        return
    app, dd = core.QCoreApplication, core.QEvent.Type.DeferredDelete.value
    app.sendPostedEvents(None, dd)
    gc.collect()
    app.sendPostedEvents(None, dd)


@pytest.fixture(autouse=True)
def _qt_settle_between_tests():
    yield
    settle_qt()


def bash_exe():
    """v061 (f87 R1): build.sh 문법 검사(bash -n)에 쓸 bash — Windows 는 MSYS2 bash 를 전체 경로로.
    전에는 subprocess.run(["bash", …]) 이었는데 Windows CreateProcess 는 PATH 보다 System32 를 먼저 찾아
    WSL 이 설치된 PC 에서 C:\\Windows\\System32\\bash.exe(WSL) 가 실행됨 → 'D:/…/build.sh: No such file' rc=127
    (2026-12-01 팀 수행 1회차 · test_v044 · test_v051 실패). 못 찾으면 None (호출한 테스트가 건너뜀)"""
    if sys.platform != "win32":
        return shutil.which("bash")
    cands = [Path(sys.executable).resolve().parents[2] / "usr" / "bin" / "bash.exe", shutil.which("bash")]
    for c in cands:
        if c and Path(c).is_file() and "system32" not in str(c).lower():
            return str(c)
    return None


def bash_syntax_ok(path) -> bool:
    """bash -n (문법만 검사) — bash 가 없으면 pytest.skip"""
    import subprocess
    b = bash_exe()
    if b is None:
        pytest.skip("MSYS2 bash 없음 (bash -n 검사 건너뜀)")
    return subprocess.run([b, "-n", str(path)]).returncode == 0


def write_wav(path, sec=0.3, sr=22050, freq=440.0, amp=0.3):
    n = int(sec * sr)
    frames = b"".join(struct.pack("<h", int(amp * 32767 * math.sin(2 * math.pi * freq * i / sr))) for i in range(n))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(frames)


def write_flac_header(path, sec=0.5, sr=96000, bits=24, ch=2):
    """v040 (f69 R2): soundfile 없이 FLAC 머리(fLaC + STREAMINFO 34바이트)만 씀 → 태그/형식 읽기 테스트용.
    소리 프레임은 없음 (mutagen 은 STREAMINFO 로 표본율 · 비트 · 길이를 읽음)"""
    total = int(sec * sr)
    v = (sr << 44) | ((ch - 1) << 41) | ((bits - 1) << 36) | total     # 20 + 3 + 5 + 36 = 64비트
    info = struct.pack(">HH", 4096, 4096) + b"\0" * 6 + v.to_bytes(8, "big") + b"\0" * 16
    with open(path, "wb") as f:
        f.write(b"fLaC" + bytes([0x80]) + len(info).to_bytes(3, "big") + info)


def write_audio(path, sec=1.0, sr=44100, fmt=None, subtype=None):
    try:
        import soundfile as sf
        import numpy as np
    except ImportError:
        write_wav(path, sec, sr)
        return
    x = (0.3 * np.sin(2 * np.pi * 440 * np.arange(int(sec * sr)) / sr)).astype("float32")
    sf.write(str(path), x, sr, format=fmt, subtype=subtype)
