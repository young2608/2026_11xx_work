# -*- coding: utf-8 -*-
"""vr0.1.0.055 (f83) 추천 모아서 — f82 N1 남은 낮은 커버리지
  E1 mpv 엔진 (mpv_engine 40 %): libmpv 대신 가짜 라이브러리 — 옵션 · 이벤트 스레드(위치 · 길이 · 일시정지 · 파일 열림 · 끝 · 오류) ·
     명령 문자열 · 볼륨 곡선 · af 필터 · 종료
  E2 Windows 연동 묶음 (win_native 48 %): 진행률 · 상태 · 곡 정보 전달 · 전역 단축키 동작 · 멈출 때 정리
  E3 메뉴 동작 나머지 (win_actions 66 %): 알람 시각 검사 · 마지막 폴더 · 곡 파형 끄기/켜기 · 화면 배치 · 빠른 찾기 명령 ·
     미니 가사창 · 미니 플레이어 열고 닫기 · 맨 위 고정"""
import ctypes
import os
import sys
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


# ---------------------------------------------------------------- E1 mpv 엔진 (가짜 libmpv)
class FakeMpv:
    """libmpv 함수 흉내 — 명령 · 속성 기록, 이벤트는 queue 에 넣은 순서대로 mpv_wait_event 가 돌려줌"""

    def __init__(self, init_rc=0):
        import queue
        from yamp.audio import mpv_engine as M
        self.M = M
        self.q = queue.Queue()
        self.opts, self.props, self.cmds, self.observed = {}, [], [], []
        self.init_rc, self.destroyed, self.woken = init_rc, 0, 0
        self._keep = []
        self._none = M._Event(0, 0, 0, None)

    def mpv_create(self):
        return 1234

    def mpv_set_option_string(self, h, k, v):
        self.opts[k.decode()] = v.decode()

    def mpv_initialize(self, h):
        return self.init_rc

    def mpv_observe_property(self, h, i, name, fmt):
        self.observed.append((name.decode(), fmt))

    def mpv_set_property_string(self, h, name, val):
        self.props.append((name.decode(), val.decode()))
        return -1 if val.decode() == "bad-af" else 0

    def mpv_command(self, h, arr):
        out, i = [], 0
        while arr[i] is not None:
            out.append(arr[i].decode())
            i += 1
        self.cmds.append(out)
        if out == ["quit"]:
            self.q.put(self.M._Event(self.M.EV_SHUTDOWN, 0, 0, None))
        return 0

    def mpv_wakeup(self, h):
        self.woken += 1

    def mpv_terminate_destroy(self, h):
        self.destroyed += 1

    def mpv_wait_event(self, h, timeout):
        import queue
        try:
            ev = self.q.get(timeout=min(timeout, 0.05))
        except queue.Empty:
            ev = self._none
        self._keep.append(ev)
        return ctypes.pointer(ev)

    # ---- 이벤트 만들기
    def prop(self, name, fmt, value):
        M = self.M
        if fmt == M.FMT_DOUBLE:
            v = ctypes.c_double(value)
        else:
            v = ctypes.c_int(int(value))
        p = M._EventProperty(name.encode(), fmt, ctypes.cast(ctypes.pointer(v), ctypes.c_void_p))
        self._keep += [v, p]
        self.q.put(M._Event(M.EV_PROPERTY_CHANGE, 0, 0, ctypes.cast(ctypes.pointer(p), ctypes.c_void_p)))

    def end(self, reason, err=0):
        M = self.M
        e = M._EventEndFile(reason, err)
        self._keep.append(e)
        self.q.put(M._Event(M.EV_END_FILE, 0, 0, ctypes.cast(ctypes.pointer(e), ctypes.c_void_p)))

    def loaded(self):
        self.q.put(self.M._Event(self.M.EV_FILE_LOADED, 0, 0, None))


def _wait(cond, s=2.0):
    from PyQt6.QtWidgets import QApplication
    t = time.monotonic() + s
    while time.monotonic() < t:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def mpv(app):
    from yamp.audio.mpv_engine import MpvEngine
    lib = FakeMpv()
    e = MpvEngine(lib)
    ev = {"state": [], "dur": [], "ended": 0, "err": []}
    e.stateChanged.connect(ev["state"].append)
    e.durationChanged.connect(ev["dur"].append)
    e.ended.connect(lambda: ev.__setitem__("ended", ev["ended"] + 1))
    e.error.connect(ev["err"].append)
    yield e, lib, ev
    e.shutdown()


def test_mpv_init_options_and_observe(mpv):
    e, lib, _ev = mpv
    assert lib.opts["vo"] == "null" and lib.opts["idle"] == "yes" and lib.opts["gapless-audio"] == "weak"
    assert [n for n, _f in lib.observed] == ["time-pos", "duration", "pause"]
    assert lib.props[-1] == ("volume", f"{(0.7 ** 3) * 100:.2f}")             # 기본 볼륨 70 = 세제곱 곡선
    assert not e.is_playing() and e.position() == 0


def test_mpv_init_failure_raises(app):
    from yamp.audio.mpv_engine import MpvEngine
    with pytest.raises(RuntimeError):
        MpvEngine(FakeMpv(init_rc=-1))


def test_mpv_events_thread_to_signals(mpv):
    e, lib, ev = mpv
    M = lib.M
    e.load("/music/a.flac", autoplay=True, start_ms=12_000)
    assert lib.props[-1] == ("pause", "no") and lib.cmds[-1] == ["loadfile", "/music/a.flac", "replace"]
    lib.prop("duration", M.FMT_DOUBLE, 183.5)
    lib.prop("pause", M.FMT_FLAG, 0)
    lib.loaded()                                                                 # 열림 → 미뤄 둔 이어 재생 위치로
    lib.prop("time-pos", M.FMT_DOUBLE, 12.25)                                    # 위치 = 신호 없이 값만
    assert _wait(lambda: ev["state"] and e.position() == 12_250)
    assert ev["dur"] == [183_500] and e.duration() == 183_500 and e.is_playing()
    assert ["seek", "12.000", "absolute"] in lib.cmds
    lib.prop("pause", M.FMT_FLAG, 1)
    assert _wait(lambda: ev["state"][-1] == "paused") and not e.is_playing()
    lib.end(M.END_ERROR, -13)
    assert _wait(lambda: ev["err"]) and "mpv -13" in ev["err"][0]
    lib.end(M.END_EOF)
    assert _wait(lambda: ev["ended"] == 1) and ev["state"][-1] == "stopped"


def test_mpv_commands_volume_and_af(mpv):
    e, lib, _ev = mpv
    e.toggle()                                                                   # 처음 = 멈춤 → 재생
    assert lib.props[-1] == ("pause", "no")
    e.pause()
    e.play()
    assert [p for p in lib.props if p[0] == "pause"][-2:] == [("pause", "yes"), ("pause", "no")]
    e.seek(-500)
    assert lib.cmds[-1] == ["seek", "0.000", "absolute"]
    e.set_rate(9)
    assert lib.props[-1] == ("speed", "4.000")
    e.set_volume(150)
    assert e.volume() == 100 and lib.props[-1] == ("volume", "100.00")
    e.set_gain(0.5)
    e.set_fade(0.5)
    assert abs(e.effective_volume() - 0.25) < 1e-9
    n = len(lib.props)
    e.set_fade(0.5004)                                                           # 0.001 미만 변화 = 다시 안 보냄
    assert len(lib.props) == n
    e.set_muted(True)
    assert e.effective_volume() == 0.0 and lib.props[-1] == ("volume", "0.00")
    e.set_eq(True, [3, 0, 0, 0, 0, 0, 0, 0, 0, -2])
    af = lib.props[-1]
    assert af[0] == "af" and "f=31" in af[1] and "f=16000" in af[1] and "f=62" not in af[1]
    e.set_pitch(12)
    assert "rubberband=pitch-scale=2.000000" in lib.props[-1][1]
    e.set_skip_silence(True)
    assert lib.props[-1][1].startswith("silenceremove") or "silence" in lib.props[-1][1]
    e.stop()
    assert lib.cmds[-1] == ["stop"] and e.position() == 0


def test_mpv_shutdown_once(app):
    from yamp.audio.mpv_engine import MpvEngine
    lib = FakeMpv()
    e = MpvEngine(lib)
    e.shutdown()
    e.shutdown()                                                                 # 두 번째 = 아무것도 안 함
    assert lib.destroyed == 1 and lib.woken == 1 and ["quit"] in lib.cmds
    assert not e._thread.is_alive()


def test_mpv_af_failure_logged(mpv, caplog, monkeypatch):
    e, lib, _ev = mpv
    from yamp.audio import mpv_engine as M
    monkeypatch.setattr(M, "build_af", lambda *a: "bad-af")
    caplog.set_level("WARNING", logger="yamp.mpv")
    e.set_eq(True, [1] * 10)
    assert "mpv af 적용 실패: bad-af" in caplog.text


def test_create_engine_falls_back_without_lib(app, monkeypatch):
    from yamp.audio import mpv_engine as M
    monkeypatch.setattr(M, "load_libmpv", lambda: None)
    eng, msg = M.create_engine("mpv")
    assert eng.name != "mpv" and "mpv-2.dll 없음" in msg
    monkeypatch.setattr(M, "load_libmpv", lambda: FakeMpv(init_rc=-5))
    eng2, msg2 = M.create_engine("mpv")
    assert eng2.name != "mpv" and "mpv 초기화 실패" in msg2
    monkeypatch.setattr(M, "load_libmpv", lambda: FakeMpv())
    eng3, msg3 = M.create_engine("mpv")
    assert eng3.name == "mpv" and msg3 == ""
    eng3.shutdown()


# ---------------------------------------------------------------- 공용: 메인 창
@pytest.fixture
def win(app, tmp_path, monkeypatch):
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.core.config import Config
    from yamp.data import upbit
    from yamp.app.mainwindow import MainWindow
    monkeypatch.setattr(upbit, "fetch", lambda markets, timeout=None: ([], int(time.time() * 1000)))
    c = Config(tmp_path)
    c["help_overlay_shown"] = True
    w = MainWindow(c)
    w.msgs = []
    monkeypatch.setattr(w, "_on_message", w.msgs.append)
    yield w
    w.topbar.shutdown()
    w.ctrl.shutdown()
    w.hide()
    w.deleteLater()


# ---------------------------------------------------------------- E2 Windows 연동 묶음
class _Rec:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a: self.calls.append((name, a))


def test_native_forwarding(win):
    tb, sm = _Rec(), _Rec()
    win._native = {"taskbar": tb, "smtc": sm}
    from yamp.data.tags import TagInfo
    from yamp.data.track import Track
    win.native_track(Track("/m/x.mp3", "", "가수", "앨범"), TagInfo(title="제목", artist="", album="", cover=b"img"))
    assert sm.calls[-1] == ("set_metadata", ("제목", "가수", "앨범", b"img"))      # 비면 Track 값
    win.ctrl.engine.is_playing = lambda: False
    win.native_pos(1000, 5000)
    assert tb.calls[-1] == ("set_progress", (1000, 5000, "paused")) and sm.calls[-1] == ("set_timeline", (1000, 5000))
    win.native_pos(0, 0)
    assert tb.calls[-1] == ("set_progress", (0, 0, "stopped"))
    win.native_state("playing")
    assert ("set_playing", (True,)) in tb.calls and sm.calls[-1] == ("set_state", ("playing",))
    win.native_state("stopped")
    assert tb.calls[-2:] == [("set_playing", (False,)), ("set_progress", (0, 0, "stopped"))]
    win._native = {}
    win.native_pos(1, 2)                                                         # 아무것도 없으면 그대로
    win.native_state("paused")


def test_native_hotkeys_actions(win, monkeypatch):
    called = []
    for a in ("toggle", "next", "prev", "stop"):
        monkeypatch.setattr(win.ctrl, a, lambda a=a: called.append(a))
    shown = []
    monkeypatch.setattr(win, "_show_from_tray", lambda: shown.append(1))
    win.vol.setValue(98)
    win._on_hotkey("vol_up")
    assert win.vol.value() == 100                                                # 100 에서 멈춤
    win.vol.setValue(3)
    win._on_hotkey("vol_down")
    assert win.vol.value() == 0
    for a in ("toggle", "next", "prev", "stop", "show", "모르는동작"):
        win._on_hotkey(a)
    assert called == ["toggle", "next", "prev", "stop"] and shown == [1]


def test_native_stop_closes_everything(win):
    from PyQt6.QtCore import QAbstractNativeEventFilter

    class _F(QAbstractNativeEventFilter):
        def __init__(self):
            super().__init__()
            self.closed = self.unreg = 0

        def nativeEventFilter(self, *_a):
            return False, 0

        def close(self):
            self.closed += 1

        def unregister(self):
            self.unreg += 1

    class _W:
        stopped = 0

        def stop(self):
            _W.stopped += 1
    tb, hk, sm = _F(), _F(), _Rec()
    win._native = {"taskbar": tb, "hotkeys": hk, "smtc": sm}
    win._theme_watcher = _W()
    win.native_stop()
    assert tb.closed == 1 and hk.unreg == 1 and sm.calls == [("close", ())] and _W.stopped == 1
    assert win._native == {} and win._theme_watcher is None
    win.native_stop()                                                            # 두 번 = 안전


def test_parse_bindings():
    from yamp.app.win_native import parse_bindings
    assert parse_bindings("toggle=Ctrl+Alt+Space; next = Ctrl+Alt+Right;;=x;bad") == \
        {"toggle": "Ctrl+Alt+Space", "next": "Ctrl+Alt+Right", "bad": ""}
    assert parse_bindings(None) == {} and parse_bindings("") == {}


# ---------------------------------------------------------------- E3 메뉴 동작 나머지
class _Dlg:
    text, folder, warned, infos = ("", False), "", [], []

    @classmethod
    def getText(cls, *a, **k):
        return cls.text

    @classmethod
    def getExistingDirectory(cls, *a):
        return cls.folder

    @classmethod
    def warning(cls, *a):
        cls.warned.append(a[-1])

    @classmethod
    def information(cls, *a):
        cls.infos.append(a[-1])


def _patch(monkeypatch):
    from yamp.app import win_actions
    _Dlg.text, _Dlg.folder, _Dlg.warned, _Dlg.infos = ("", False), "", [], []
    for n in ("QInputDialog", "QMessageBox", "QFileDialog"):
        monkeypatch.setattr(win_actions, n, _Dlg)
    return _Dlg


def test_alarm_time_validation(win, monkeypatch):
    D = _patch(monkeypatch)
    got = []
    monkeypatch.setattr(win.ctrl, "set_alarm", got.append)
    win.show_alarm_dialog()                                                      # 취소
    for txt in ("7:30", "24:00", "07:60", "아침"):
        D.text = (txt, True)
        win.show_alarm_dialog()
    assert got == [] and len(D.warned) == 4                                      # 형식이 틀리면 경고만
    for txt in (" 07:30 ", "23:59", ""):
        D.text = (txt, True)
        win.show_alarm_dialog()
    assert got == ["07:30", "23:59", ""]                                          # 빈 값 = 알람 끔


def test_last_folder_wave_layout(win, tmp_path, monkeypatch):
    D = _patch(monkeypatch)
    played = []
    monkeypatch.setattr(win.ctrl, "play_folder", lambda d, sub, shuf, sort: played.append((d, shuf)))
    win.cfg["last_folder"] = str(tmp_path / "없음")
    win.play_last_folder()
    assert win.msgs[-1] == "마지막 폴더가 없습니다" and played == []
    win.cfg["last_folder"] = str(tmp_path)
    win.play_last_folder()
    assert played == [(str(tmp_path), False)]                                     # 마지막 폴더 = 섞지 않음
    D.folder = str(tmp_path)
    win.cfg["shuffle"] = True
    win.play_folder_dialog()
    assert played[-1] == (str(tmp_path), True)
    win.seek.set_peaks([0.5] * 10)
    win._toggle_wave(False)
    assert win.cfg["waveform"] is False and win.seek.peaks == []
    req = []
    monkeypatch.setattr(win.wave, "request", lambda *a: req.append(a))
    win._toggle_wave(True)
    assert req == []                                                              # 곡 없음 = 요청 안 함
    cur = win.cfg["layout"]
    win._set_layout(cur)
    assert D.infos == []
    win._set_layout("classic" if cur != "classic" else "simple")
    assert len(D.infos) == 1 and win.cfg["layout"] != cur


def test_quick_commands_all_callable(win):
    cmds = win.quick_commands()
    assert {"play", "next", "open", "help", "nav_lib", "panel_queue", "voice_preset"} <= set(cmds)
    assert all(callable(f) for f in cmds.values())
    from yamp.ui import tips
    names = getattr(tips, "TIPS", None) or getattr(tips, "TIP", None)
    if isinstance(names, dict):
        missing = [k for k in cmds if k not in names]
        assert not missing, missing                                               # 빠른 찾기 이름 = 툴팁 표에 있음


def test_mini_lyrics_and_mini_player_toggle(win):
    from PyQt6.QtWidgets import QApplication
    win.show()
    win.toggle_mini()
    assert win.mini is not None and win.mini.isVisible() and win.cfg["mini_lyrics"] is True and win.a_mini.isChecked()
    win.toggle_mini()                                                             # 닫기 → 위치 · 투명도 저장
    QApplication.processEvents()
    assert win.cfg["mini_lyrics"] is False and win.cfg["mini_geometry"] and not win.a_mini.isChecked()
    win.toggle_mini_player()
    mp = win.mini_player
    assert mp is not None and mp.isVisible()
    win.toggle_mini_player()                                                      # 닫기 = 지움
    QApplication.processEvents()
    assert win.mini_player is None
    win.toggle_mini_player()
    win._mini_player_restore()
    QApplication.processEvents()
    assert win.mini_player is None and win.isVisible()


def test_always_on_top(win):
    win.a_top.setChecked(True)
    win.toggle_on_top()
    from PyQt6.QtCore import Qt
    assert win.cfg["always_on_top"] is True and bool(win.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    win.a_top.setChecked(False)
    win.toggle_on_top()
    assert win.cfg["always_on_top"] is False and not (win.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
