# -*- coding: utf-8 -*-
"""vr0.1.0.051 (f81 팀 수행 1회차 추천)
  R1 Windows 실제 COM 테스트 — f80 의 com_sta · taskbar_com 은 가짜 함수로만 확인됐음 (Windows 빌드에서만 실행, 그 밖 = 건너뜀)
     · 작업 표시줄 객체를 이 PC 에서 만들 수 있는지는 '결과'로 남김 (경고 요약 — 빌드 로그에 보임, 실패로 치지 않음)
  R2 build.sh Android 단위 테스트 요약 (test-results XML → 통과 · 실패 · 건너뜀)"""
import subprocess
import sys
import threading
import warnings
from pathlib import Path

import pytest

PC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PC))
sys.path.insert(0, str(Path(__file__).resolve().parent))

win = pytest.mark.skipif(sys.platform != "win32", reason="Windows 전용 (실제 COM)")


def _in_thread(fn):
    box = []
    t = threading.Thread(target=lambda: box.append(fn()))
    t.start()
    t.join(10)
    assert box, "스레드가 끝나지 않음"
    return box[0]


# ---------------------------------------------------------------- R1 Windows 실제 COM
@win
def test_win_apartment_in_fresh_thread():
    from yamp.winplat import com_sta

    def run():
        before = com_sta.apartment_name()
        ok = com_sta.sta_init()
        after = com_sta.apartment_name()
        if ok:
            com_sta.sta_uninit()
        return before, ok, after
    before, ok, after = _in_thread(run)
    # MTA = 다른 스레드가 MTA 면 '암묵 MTA' · MAINSTA = 이 프로세스의 첫 STA 스레드 (메인 스레드가 아니어도) — 2회차 Windows 에서 확인
    assert before in ("없음", "MTA") and ok is True and after in ("STA", "MAINSTA")


@win
def test_win_sta_worker_real_init_and_pump():
    from yamp.winplat import com_sta
    seen = {}

    def factory():
        seen["apt"] = com_sta.apartment_name()
        seen["tid"] = threading.get_ident()
        return 1, {"Echo": lambda ptr, *a: len(a), "Release": lambda ptr: seen.setdefault("released", True)}
    w = com_sta.StaWorker(factory, com_sta.sta_init, com_sta.sta_uninit, com_sta.pump_messages)
    assert w.start_and_wait(5.0) == ""
    assert seen["apt"] in ("STA", "MAINSTA") and seen["tid"] != threading.get_ident()
    assert w.call("Echo", 1, 2, 3) == 3
    import time
    time.sleep(w.IDLE_S * 3)                                                    # 실제 메시지 처리(PeekMessageW) 몇 번
    assert w._pump is not None                                                  # 메시지 처리가 실패해 꺼지지 않음
    w.stop()
    assert not w.is_alive() and seen.get("released")


@win
def test_win_taskbar_list_result_recorded():
    """이 PC 에서 ITaskbarList3 를 만들 수 있는지 — 만들 수 있으면 Release, 못 만들면 OSError(HRESULT). 어느 쪽이든 경고 요약에 남김"""
    from yamp.winplat import com_sta
    from yamp.winplat.taskbar_com import create_taskbar_list

    def run():
        com_sta.sta_init()
        try:
            ptr, fns = create_taskbar_list()
            fns["Release"](ptr)
            return "OK"
        except OSError as e:
            return str(e)
        finally:
            com_sta.sta_uninit()
    r = _in_thread(run)
    assert r == "OK" or "0x" in r
    warnings.warn(f"작업 표시줄 COM (이 PC): {r}", UserWarning)


@win
def test_win_taskbar_control_never_raises():
    """실제 창 핸들로 TaskbarControl — 성공이든 실패든 예외 없이 · close 두 번도 안전"""
    from PyQt6.QtWidgets import QApplication, QWidget
    from yamp.winplat.win_taskbar import TaskbarControl
    app = QApplication.instance() or QApplication([])  # noqa: F841
    w = QWidget()
    w.show()
    tb = TaskbarControl(int(w.winId()), lambda: None, lambda: None, lambda: None)
    tb.set_progress(10_000, 60_000, "playing")
    tb.set_playing(True)
    tb.close()
    tb.close()
    assert not tb.available
    w.close()


# ---------------------------------------------------------------- R2 Android 단위 테스트 요약
def _suite(name, tests, fail=0, skip=0, failing=()):
    cases = "".join(f'  <testcase name="t{i}" classname="com.ascen.yamp.{name}" time="0.01"/>\n' for i in range(tests - len(failing)))
    cases += "".join(f'  <testcase name="{n}" classname="com.ascen.yamp.{name}" time="0.01">\n    <failure message="x">boom</failure>\n  </testcase>\n'
                     for n in failing)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="com.ascen.yamp.{name}" tests="{tests}" skipped="{skip}" '
            f'failures="{fail}" errors="0" timestamp="2026-11-29T11:40:15" hostname="X" time="0.1">\n  <properties/>\n{cases}</testsuite>\n')


def _summary(d):
    from test_v044_selftest import _heredoc
    return subprocess.run([sys.executable, "-c", _heredoc("android_test_summary"), str(d)], capture_output=True, text=True)


def test_build_sh_android_summary(tmp_path):
    (tmp_path / "TEST-a.xml").write_text(_suite("CoreTest", 4), encoding="utf-8")
    (tmp_path / "TEST-b.xml").write_text(_suite("VisMathTest", 10, skip=1), encoding="utf-8")
    r = _summary(tmp_path)
    assert r.returncode == 0 and "Android 단위 테스트: 13 통과 · 0 실패 · 1 건너뜀 (파일 2개)" in r.stdout
    (tmp_path / "TEST-c.xml").write_text(_suite("DspTest", 3, fail=1, failing=("eqFlat",)), encoding="utf-8")
    r = _summary(tmp_path)
    assert "15 통과 · 1 실패 · 1 건너뜀 (파일 3개) — 실패: DspTest.eqFlat" in r.stdout


def test_build_sh_android_summary_empty_and_calls(tmp_path):
    from conftest import bash_syntax_ok
    r = _summary(tmp_path / "없음")
    assert r.returncode == 0 and "결과 파일 없음" in r.stdout
    sh = (PC.parents[1] / "build.sh").read_text(encoding="utf-8")
    assert sh.count("android_test_summary") >= 4                               # apk 성공 · 실패 · android_test · 정의
    assert bash_syntax_ok(PC.parents[1] / "build.sh")                          # v061 (f87 R1)
