# -*- coding: utf-8 -*-
"""vr0.1.0.056 (f84) 테스트 케이스 보완 · 추가 — f83 N1 남은 낮은 커버리지
  F1 SMTC (win_smtc 37 %): 가짜 winrt 로 — 초기화 · 버튼 → 명령(Qt 스레드) · 곡 정보 · 상태 · 타임라인 1초 제한 · 앨범아트 임시 파일 ·
     호출 실패 = 끄기 · 초기화 실패 · winrt 없음 안내 한 번
  F2 미디어 키 (mediakeys 29 %): 가짜 user32 로 — 일부 키만 등록 · WM_HOTKEY → 동작 · 다른 메시지 무시 · 해제
  F3 트레이 (win_tray 31 %): 메뉴 · 툴팁(곡 바뀜) · 더블클릭 = 창 보이기 · 종료 표시"""
import ctypes
import os
import sys
import time
import types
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


def _wait(cond, s=2.0):
    from PyQt6.QtWidgets import QApplication
    t = time.monotonic() + s
    while time.monotonic() < t:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


# ---------------------------------------------------------------- F1 SMTC (가짜 winrt)
class _Enum:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class _NS(types.SimpleNamespace):
    pass


def _fake_winrt(fail_on=None, init_fail=False):
    media = types.ModuleType("fake_media")
    media.MediaPlaybackStatus = _Enum(STOPPED="stopped", PLAYING="playing", PAUSED="paused")
    media.MediaPlaybackType = _Enum(MUSIC="music")
    media.SystemMediaTransportControlsButton = _Enum(PLAY=0, PAUSE=1, STOP=2, NEXT=6, PREVIOUS=7)
    log = []

    class Timeline(_NS):
        pass
    media.SystemMediaTransportControlsTimelineProperties = Timeline

    class Updater(_NS):
        def clear_all(self):
            self.music_properties = _NS()
            log.append("clear")

        def update(self):
            if fail_on == "update":
                raise OSError("RPC 끊김")
            log.append(("update", self.music_properties.title, self.music_properties.artist,
                        self.music_properties.album_title, getattr(self, "thumbnail", None)))

    class Smtc(_NS):
        def __init__(self):
            super().__init__(display_updater=Updater(music_properties=_NS()), handlers=[], removed=[])

        def add_button_pressed(self, fn):
            self.handlers.append(fn)
            return 42

        def remove_button_pressed(self, tok):
            self.removed.append(tok)

        def update_timeline_properties(self, tl):
            log.append(("timeline", tl.position, tl.end_time))

    class Player:
        closed = 0

        def __init__(self):
            if init_fail:
                raise RuntimeError("MediaPlayer 실패")
            self.command_manager = _NS(is_enabled=True)
            self.system_media_transport_controls = Smtc()

        def close(self):
            Player.closed += 1
    playback = types.ModuleType("fake_playback")
    playback.MediaPlayer = Player
    return media, playback, log, Player


def _fake_cover_modules(monkeypatch, made):
    found = types.ModuleType("winrt.windows.foundation")
    found.Uri = lambda s: ("uri", s)
    streams = types.ModuleType("winrt.windows.storage.streams")
    streams.RandomAccessStreamReference = _NS(create_from_uri=lambda u: made.append(u) or ("ref", u))
    for name, mod in (("winrt", types.ModuleType("winrt")), ("winrt.windows", types.ModuleType("winrt.windows")),
                      ("winrt.windows.foundation", found), ("winrt.windows.storage", types.ModuleType("winrt.windows.storage")),
                      ("winrt.windows.storage.streams", streams)):
        monkeypatch.setitem(sys.modules, name, mod)


def test_smtc_init_buttons_metadata_state(app, monkeypatch):
    from yamp.winplat import win_smtc as W
    media, playback, log, _P = _fake_winrt()
    monkeypatch.setattr(W, "_load_winrt", lambda: (media, playback))
    s = W.Smtc()
    assert s.available and s._player.command_manager.is_enabled is False
    sm = s._smtc
    assert sm.is_enabled and sm.is_next_enabled and sm.playback_status == "stopped"
    got = []
    s.command.connect(got.append)
    for b in (0, 1, 6, 7, 2, 99):                                       # 99 = 모르는 버튼
        sm.handlers[0](None, _NS(button=b))
    sm.handlers[0](None, object())                                     # 잘못된 인자 = 조용히 무시
    assert _wait(lambda: len(got) == 5) and got == ["toggle", "toggle", "next", "prev", "stop"]
    s.set_metadata("제목", "가수", None)
    assert log[-1] == ("update", "제목", "가수", "", None) and sm.display_updater.type == "music"
    for st, want in (("playing", "playing"), ("paused", "paused"), ("stopped", "stopped"), ("?", "stopped")):
        s.set_state(st)
        assert sm.playback_status == want
    s.close()
    assert sm.removed == [42] and not s.available


def test_smtc_timeline_throttle_and_clamp(app, monkeypatch):
    from datetime import timedelta
    from yamp.winplat import win_smtc as W
    media, playback, log, _P = _fake_winrt()
    monkeypatch.setattr(W, "_load_winrt", lambda: (media, playback))
    s = W.Smtc()
    s.set_timeline(5_000, 60_000)
    s.set_timeline(6_000, 60_000)                                       # 1초 안 · 같은 길이 = 건너뜀
    tl = [x for x in log if x[0] == "timeline"]
    assert tl == [("timeline", timedelta(seconds=5), timedelta(seconds=60))]
    s.set_timeline(99_000, 30_000)                                      # 길이 바뀜 = 바로 · 위치는 길이로 자름
    assert log[-1] == ("timeline", timedelta(seconds=30), timedelta(seconds=30))
    s._tl_last -= 2
    s.set_timeline(-5, 30_000)                                          # 1초 지남 · 음수 = 0
    assert log[-1] == ("timeline", timedelta(0), timedelta(seconds=30))
    s.set_metadata("다음 곡", "", "")                                    # 곡이 바뀌면 다음 타임라인 바로
    s.set_timeline(1000, 30_000)
    assert log[-1][1] == timedelta(seconds=1)
    s.close()


def test_smtc_failure_disables_and_cover_file(app, monkeypatch, caplog):
    from yamp.winplat import win_smtc as W
    media, playback, log, P = _fake_winrt(fail_on="update")
    monkeypatch.setattr(W, "_load_winrt", lambda: (media, playback))
    made = []
    _fake_cover_modules(monkeypatch, made)
    s = W.Smtc()
    caplog.set_level("WARNING", logger="yamp.win")
    before = P.closed
    s.set_metadata("t", "a", "b", b"\x89PNG...")                       # 앨범아트 = 임시 파일 → Uri
    cover = s._cover_path
    assert cover and Path(cover).read_bytes() == b"\x89PNG..." and made and made[0][1].startswith("file:///")
    assert not s.available and "SMTC 메타데이터 실패" in caplog.text and P.closed == before + 1   # 실패 = 끄고 정리
    s.set_state("playing")                                              # 꺼진 뒤 = 아무것도 안 함
    s.set_timeline(1, 2)
    s.close()
    assert not Path(cover).exists() and s._cover_path is None           # 닫으면 임시 파일 지움


def test_smtc_init_failure_and_missing_winrt(app, monkeypatch, caplog):
    from yamp.winplat import win_smtc as W
    media, playback, _log, _P = _fake_winrt(init_fail=True)
    monkeypatch.setattr(W, "_load_winrt", lambda: (media, playback))
    caplog.set_level("INFO", logger="yamp.win")
    s = W.Smtc()
    assert not s.available and "SMTC 초기화 실패" in caplog.text
    s.set_metadata("x", "y", "z")
    monkeypatch.setattr(W, "_load_winrt", lambda: None)
    monkeypatch.setattr(W, "_logged_missing", False)
    caplog.clear()
    W.Smtc()
    W.Smtc()
    assert caplog.text.count("SMTC 미사용") == 1                        # 안내는 한 번만


# ---------------------------------------------------------------- F2 미디어 키 (가짜 user32)
class _User32:
    def __init__(self, refuse=()):
        self.reg, self.unreg, self.refuse = [], [], set(refuse)

    def RegisterHotKey(self, hwnd, hid, mod, vk):
        if vk in self.refuse:
            return 0
        self.reg.append((hwnd, hid, mod, vk))
        return 1

    def UnregisterHotKey(self, hwnd, hid):
        self.unreg.append((hwnd, hid))
        return 1


def test_media_keys_register_dispatch_unregister(app, monkeypatch):
    import ctypes.wintypes as wt
    from yamp.app import mediakeys as MK
    u = _User32(refuse={0xB1})                                          # '이전' 키는 다른 앱이 사용 중
    monkeypatch.setattr(MK.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", _NS(user32=u), raising=False)
    got = []
    k = MK.WinMediaKeys(777, got.append)
    assert k.ok == [1, 2, 4] and all(r[2] == 0x4000 for r in u.reg)     # MOD_NOREPEAT
    msg = wt.MSG()
    for wparam, msgid in ((1, MK.WM_HOTKEY), (2, MK.WM_HOTKEY), (4, MK.WM_HOTKEY), (9, MK.WM_HOTKEY), (1, 0x0100)):
        msg.message, msg.wParam = msgid, wparam
        r = k.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg))
        assert r[0] is (msgid == MK.WM_HOTKEY and wparam in MK.NAMES)
    assert got == ["toggle", "next", "stop"]
    assert k.nativeEventFilter(b"xcb_generic_event_t", ctypes.addressof(msg)) == (False, 0)
    k.unregister()
    assert u.unreg == [(777, 1), (777, 2), (777, 4)] and k.ok == []
    k.unregister()                                                      # 두 번 = 아무것도 안 함
    assert len(u.unreg) == 3


def test_media_keys_non_windows_noop(app, monkeypatch):
    from yamp.app import mediakeys as MK
    monkeypatch.setattr(MK.sys, "platform", "linux")
    k = MK.WinMediaKeys(1, lambda a: None)
    assert k.ok == [] and k.nativeEventFilter(b"windows_generic_MSG", 0) == (False, 0)
    k.unregister()


# ---------------------------------------------------------------- F3 트레이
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
    yield w
    w.topbar.shutdown()
    w.ctrl.shutdown()
    w.hide()
    w.deleteLater()


def test_tray_menu_tooltip_and_activation(win, monkeypatch):
    from PyQt6.QtWidgets import QSystemTrayIcon
    from yamp.app import win_tray
    from yamp.core.version import title_label
    monkeypatch.setattr(win_tray.QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    win._build_tray()
    t = win.tray
    names = [a.text() for a in t.contextMenu().actions() if not a.isSeparator()]
    assert names == ["보이기", "재생 / 일시정지", "다음 곡", "이전 곡", "좋아요 ♥", "미니 가사창", "미니 가사 잠금 해제", "종료"]
    assert t.toolTip() == title_label()
    from yamp.data.track import Track
    from yamp.data.tags import TagInfo
    tr = Track("/m/노래.mp3", "노래", "가수")
    win.ctrl.trackChanged.emit(tr, TagInfo())
    assert t.toolTip() == f"{tr.display}\n{title_label()}" and "노래" in tr.display
    shown = []
    monkeypatch.setattr(win, "_show_from_tray", lambda: shown.append(1))
    t.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)          # 한 번 클릭 = 아무것도 안 함
    t.activated.emit(QSystemTrayIcon.ActivationReason.DoubleClick)
    assert shown == [1]
    unlock = [a for a in t.contextMenu().actions() if a.text() == "미니 가사 잠금 해제"][0]
    win.mini = None
    unlock.trigger()                                                    # 미니 가사창 없음 = 예외 없이 무시
    t.hide()


def test_tray_unavailable_and_quit_flag(win, monkeypatch):
    from yamp.app import win_tray
    monkeypatch.setattr(win_tray.QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: False))
    win.tray = None
    win._build_tray()
    assert win.tray is None                                             # 트레이 없는 환경 = 만들지 않음
    win.show()
    win.showMinimized()
    win._show_from_tray()
    assert not win.isMinimized()
    win._quitting = False
    win.quit_app()
    assert win._quitting is True
