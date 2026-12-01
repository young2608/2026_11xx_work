# -*- coding: utf-8 -*-
"""vr0.1.0.049 (f80 팀 수행 1회차 추천)
  R1 작업 표시줄: 이 스레드에서 ITaskbarList3 를 못 만들면(0x80004002, 메인 스레드 MTA) 전용 STA 스레드에서 만들고 호출 (com_sta.StaWorker)
  R2 exe 자체 검사에 비주얼라이저 1프레임 시간 (레벨 · 웨이브) — 빌드 로그 참고 값"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PC))
sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture(scope="module")
def app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class _Fake:
    """가짜 COM 객체: 함수마다 부른 스레드 기록"""

    def __init__(self):
        self.calls, self.released, self.inits, self.uninits, self.pumps = [], 0, 0, 0, 0

    def factory(self):
        def fn(name):
            def f(ptr, *args):
                self.calls.append((name, threading.get_ident(), args))
                if name == "Boom":
                    raise ValueError("boom")
                return -1 if name == "Fail" else 0
            return f
        fns = {n: fn(n) for n in ("HrInit", "SetProgressState", "SetProgressValue", "ThumbBarAddButtons",
                                  "ThumbBarUpdateButtons", "Boom", "Fail")}
        fns["Release"] = lambda ptr: setattr(self, "released", self.released + 1)
        self.maker = threading.get_ident()
        return 1234, fns

    def init(self):
        self.inits += 1
        return True

    def uninit(self):
        self.uninits += 1

    def pump(self):
        self.pumps += 1


# ---------------------------------------------------------------- R1 StaWorker
def test_sta_worker_runs_everything_on_its_thread():
    from yamp.winplat.com_sta import StaWorker
    f = _Fake()
    w = StaWorker(f.factory, f.init, f.uninit, f.pump)
    assert w.start_and_wait(2.0) == "" and w.ptr == 1234
    assert w.call("SetProgressState", 77, 2) == 0
    assert w.call("ThumbBarAddButtons", 77, 3, "arr") == 0
    assert w.call("Fail", 77) == -1
    with pytest.raises(ValueError):
        w.call("Boom")
    me = threading.get_ident()
    tids = {t for _n, t, _a in f.calls}
    assert tids == {f.maker} and me not in tids                  # 만든 스레드 = 부른 스레드 (메인 스레드 아님)
    assert f.calls[0][2] == (77, 2)
    time.sleep(StaWorker.IDLE_S * 3)
    assert f.pumps >= 2                                           # 일이 없을 때 메시지 처리
    w.stop()
    assert not w.is_alive() and f.released == 1 and f.inits == 1 and f.uninits == 1
    assert w.call("SetProgressState", 1, 0) is None              # 멈춘 뒤 = None


def test_sta_worker_factory_failure():
    from yamp.winplat.com_sta import StaWorker
    f = _Fake()

    def bad():
        raise OSError("CoCreateInstance(TaskbarList) 0x80004002")
    w = StaWorker(bad, f.init, f.uninit)
    assert "0x80004002" in w.start_and_wait(2.0)
    w.join(1.0)
    assert not w.is_alive() and f.uninits == 1 and w.call("HrInit") is None


def test_apartment_name_non_windows():
    from yamp.winplat import com_sta
    if not com_sta.IS_WIN:
        assert com_sta.apartment_name() == "-"


def _fake_win(monkeypatch, direct_ok: bool, worker_ok: bool = True):
    """win_taskbar 의 Windows API 를 가짜로: 메인 스레드 만들기 실패(MTA) → STA 스레드 만들기 성공"""
    from yamp.winplat import taskbar_com
    from yamp.winplat import win_taskbar as T
    f = _Fake()
    main = threading.get_ident()

    class _Ole:
        @staticmethod
        def CoInitializeEx(*_a):
            return -2147417850                                    # RPC_E_CHANGED_MODE (이미 MTA)

        @staticmethod
        def CoUninitialize():
            pass

    class _User:
        @staticmethod
        def RegisterWindowMessageW(_s):
            return 49999

        @staticmethod
        def GetSystemMetrics(_i):
            return 16

        @staticmethod
        def DestroyIcon(_h):
            return 1

    def create():
        if threading.get_ident() == main and not direct_ok:
            raise OSError("CoCreateInstance(TaskbarList) 0x80004002")
        if threading.get_ident() != main and not worker_ok:
            raise OSError("CoCreateInstance(TaskbarList) 0x80004002")
        return f.factory()
    monkeypatch.setattr(T, "IS_WIN", True)
    monkeypatch.setattr(T, "_win_api", lambda: {"ole32": _Ole, "user32": _User, "gdi32": None})
    monkeypatch.setattr(taskbar_com, "create_taskbar_list", create)
    monkeypatch.setattr(T, "apartment_name", lambda: "MTA")
    monkeypatch.setattr(T, "sta_init", f.init)
    monkeypatch.setattr(T, "sta_uninit", f.uninit)
    monkeypatch.setattr(T, "pump_messages", f.pump)
    monkeypatch.setattr(T, "_make_hicon", lambda name, size: 1)
    return T, f, main


def test_taskbar_falls_back_to_sta_thread(app, monkeypatch, caplog):
    T, f, main = _fake_win(monkeypatch, direct_ok=False)
    caplog.set_level("INFO", logger="yamp.win")
    tb = T.TaskbarControl(77, lambda: None, lambda: None, lambda: None)
    try:
        assert tb.available and tb._worker is not None
        assert tb._buttons_added                                         # 버튼 추가가 STA 스레드에서 성공
        tb.set_progress(30_000, 60_000, "playing")
        tb.set_playing(True)
        names = [n for n, t, _a in f.calls]
        assert names[0] == "ThumbBarAddButtons" and "SetProgressValue" in names and "ThumbBarUpdateButtons" in names
        assert all(t != main for _n, t, _a in f.calls)
        assert all(a[0] == 77 for _n, _t, a in f.calls)                  # hwnd 그대로
        assert "전용 STA 스레드" in caplog.text and "0x80004002" in caplog.text and "MTA" in caplog.text
    finally:
        tb.close()
    assert not tb.available and f.released == 1 and f.uninits == 1


def test_taskbar_direct_path_unchanged(app, monkeypatch):
    T, f, main = _fake_win(monkeypatch, direct_ok=True)
    tb = T.TaskbarControl(77, lambda: None, lambda: None, lambda: None)
    try:
        assert tb.available and tb._worker is None and tb._buttons_added
        assert all(t == main for _n, t, _a in f.calls)                   # 전과 같이 이 스레드에서
    finally:
        tb.close()
    assert f.released == 1


def test_taskbar_both_fail_logs_reason(app, monkeypatch, caplog):
    T, f, _main = _fake_win(monkeypatch, direct_ok=False, worker_ok=False)
    caplog.set_level("INFO", logger="yamp.win")
    tb = T.TaskbarControl(77, lambda: None, lambda: None, lambda: None)
    assert not tb.available
    assert "STA 스레드도 실패" in caplog.text and "아파트 MTA" in caplog.text
    tb.set_progress(1, 2, "playing")                                     # 꺼진 상태 = 아무것도 안 함
    tb.close()


# ---------------------------------------------------------------- R2 비주얼라이저 시간
def test_selftest_vis_ms(app):
    from yamp.app import selftest
    d = selftest.vis_ms(frames=5)
    assert set(d) == {"chart", "wave"} and all(v > 0 for v in d.values())


def test_build_sh_prints_vis_ms(tmp_path):
    from test_v044_selftest import _heredoc
    good = {"ok": True, "version": "vr0.1.0.049", "build_time": "2026-11-29 09:00", "modules": 130, "failed": {}, "python": "3.14",
            "frozen": True, "vis_ms": {"chart": 2.1, "wave": 2.7}}
    p = tmp_path / "s.json"
    p.write_text(json.dumps(good), encoding="utf-8")
    r = subprocess.run([sys.executable, "-c", _heredoc("exe_selftest"), str(p), "vr0.1.0.049", "2026-11-29 09:00"],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "레벨 2.1 ms · 웨이브 2.7 ms" in r.stdout
    p.write_text(json.dumps(dict(good, vis_ms=None, vis_error="RuntimeError: x")), encoding="utf-8")
    r = subprocess.run([sys.executable, "-c", _heredoc("exe_selftest"), str(p), "vr0.1.0.049", "2026-11-29 09:00"],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "RuntimeError: x" in r.stdout                # 참고 값 실패는 판정에 안 씀


def test_main_logs_apartment():
    src = (PC / "main.py").read_text(encoding="utf-8")
    assert "apartment_name()" in src and "COM 아파트" in src
