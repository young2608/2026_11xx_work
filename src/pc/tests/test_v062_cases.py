# -*- coding: utf-8 -*-
"""vr0.1.0.062 (f88) 추천 모아서 개선 — f87 No.9
  N1 라디오 · 스마트 목록 계산을 작업 줄로 (UI 스레드 0): 결과 반영 · 늦은/옛 결과 버림 · 종료 뒤 버림 · 메뉴는 결과 뒤
  N2 Windows ctypes 모듈 (가짜 DLL · 가짜 COM 표 — 실제 Windows API 를 부르지 않음, Windows 빌드에서도 안전):
     win_gdi (GUID · QImage → HICON) · taskbar_com (ITaskbarList3 만들기) · win_hotkeys (전역 단축키) · win_theme (레지스트리 DWORD)
  N3 exe 자체 검사의 라이브러리 시간 (selftest lib_ms)      N4 build.sh clean old (다른 버전 산출물 정리)"""
import ctypes
import os
import re
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PC))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import write_wav  # noqa: E402

try:
    from ctypes import wintypes  # noqa: F401
    HAVE_WINTYPES = True
except Exception:  # noqa: BLE001
    HAVE_WINTYPES = False
needs_wintypes = pytest.mark.skipif(not HAVE_WINTYPES, reason="ctypes.wintypes 없음")


@pytest.fixture(scope="module")
def app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class FakeEngine:
    def __init__(self):
        self.pos, self.dur, self.playing, self.vol = 0, 200_000, True, 70

    def position(self):
        return self.pos

    def duration(self):
        return self.dur

    def is_playing(self):
        return self.playing

    def volume(self):
        return self.vol

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a: None


@pytest.fixture
def ctrl(app, tmp_path):
    os.environ["YAMP_HOME"] = str(tmp_path)
    from yamp.app.controller import Controller
    from yamp.core.config import Config
    c = Controller(Config(tmp_path))
    files = []
    for i in range(4):
        p = tmp_path / f"{i:02d}. 가수 - 노래{i}.wav"
        write_wav(p, sec=0.2)
        files.append(str(p))
    c.add_paths(files)
    c._pool.waitForDone(3000)
    real = c.engine
    c.engine = FakeEngine()
    c.msgs = []
    c.message.connect(c.msgs.append)
    c.files = files
    yield c
    c.engine = real
    c.shutdown()


def _settle(app, ctrl):
    ctrl._jobs.waitForDone(5000)
    app.processEvents()


# ---------------------------------------------------------------- N1 라디오 · 스마트 목록 (작업 줄)
def test_radio_runs_in_job_and_drops_stale(app, ctrl, monkeypatch):
    import threading
    for t in ctrl.pl.items:
        ctrl._lib_upsert(t)
    ctrl.play_index(0)
    main = threading.get_ident()
    seen = []
    from yamp.app import ctl_queue
    real = ctl_queue.R.similar
    monkeypatch.setattr(ctl_queue.R, "similar", lambda *a, **k: (seen.append(threading.get_ident()), real(*a, **k))[1])
    n = len(ctrl.msgs)
    ctrl.radio()
    assert len(ctrl.msgs) == n                                           # 바로는 아무것도 안 바뀜 (계산은 작업 줄)
    _settle(app, ctrl)
    assert seen and seen[0] != main                                      # 유사도 계산 = UI 스레드 아님
    assert ctrl.msgs[-1].startswith("라디오: 비슷한 곡") and len(ctrl.queue) == 3
    ctrl.queue.clear()
    ctrl.radio()                                                         # 첫 요청
    ctrl.radio(1)                                                        # 바로 두 번째 → 첫 결과는 버림
    _settle(app, ctrl)
    assert sum(m.startswith("라디오") for m in ctrl.msgs[n + 1:]) == 1 and ctrl.msgs[-1].startswith("라디오 재생")
    k = len(ctrl.msgs)
    ctrl._radio_done((ctrl._radio_gen - 1, "x", ["x", "y"]))             # 옛 세대 결과 = 무시
    ctrl._closed = True
    ctrl._radio_done((ctrl._radio_gen, "x", ["x", "y"]))                 # 종료 뒤 = 무시
    ctrl._closed = False
    assert len(ctrl.msgs) == k


def test_smart_menu_async(app, ctrl, monkeypatch):
    from PyQt6.QtWidgets import QPushButton
    from yamp.ui import track_menu as TM
    from yamp.domain.smart import RULES
    shown = []
    monkeypatch.setattr(TM, "exec_menu", lambda m, pos: shown.append([a.text() for a in m.actions()]))
    keys = [ctrl._lib_upsert(t) for t in ctrl.pl.items]
    ctrl.library.set_liked(keys[0], True)
    btn = QPushButton()
    TM.show_smart_menu(btn, ctrl, btn)
    assert shown == []                                                   # 계산이 끝나야 메뉴
    _settle(app, ctrl)
    assert len(shown) == 1 and f"{RULES['liked'][0]}  (1)" in shown[0]
    btn2 = QPushButton()
    TM.show_smart_menu(btn2, ctrl, btn2)
    from PyQt6 import sip
    sip.delete(btn2)                                                     # 결과 전에 창이 닫힘 → 띄우지 않음
    _settle(app, ctrl)
    assert len(shown) == 1
    got = []
    ctrl.request_smart_lists(["liked", "없음"], got.append)
    _settle(app, ctrl)
    assert got == [{"liked": [keys[0]], "없음": []}]
    ctrl._closed = True
    ctrl._on_job_done(("smart", (got.append, {})))                       # 종료 뒤 콜백 안 부름
    ctrl._closed = False
    assert len(got) == 1


# ---------------------------------------------------------------- N2 가짜 DLL 도우미
class _Fn:
    """argtypes · restype 를 받을 수 있는 가짜 함수"""

    def __init__(self, impl):
        self.impl, self.argtypes, self.restype = impl, None, None

    def __call__(self, *a):
        return self.impl(*a)


class _Dll:
    def __init__(self, **fns):
        for k, v in fns.items():
            setattr(self, k, _Fn(v))

    def __getattr__(self, name):                     # 정의 안 한 함수 = 0 돌려줌 (원형 설정만 하는 곳)
        if name.startswith("_"):
            raise AttributeError(name)
        f = _Fn(lambda *a: 0)
        setattr(self, name, f)
        return f


def _out(byref_arg):
    """ctypes.byref(x) 로 넘어온 인자의 원래 객체"""
    return getattr(byref_arg, "_obj", byref_arg)


# ---------------------------------------------------------------- N2 win_gdi
def test_win_gdi_guid_and_api_cache(monkeypatch):
    from yamp.winplat import win_gdi as W

    def clsid(text, g):
        if "bad" in text:
            return -2147221005                       # CO_E_CLASSSTRING
        _out(g).Data1 = 0x12345678
        return 0
    monkeypatch.setattr(W, "_api", {"ole32": _Dll(CLSIDFromString=clsid)})
    assert W._guid("{good}").Data1 == 0x12345678
    with pytest.raises(OSError, match="0x800401f3"):
        W._guid("{bad}")
    assert W._win_api() is W._api                    # 한 번 만든 표 그대로


@needs_wintypes
def test_win_gdi_win_api_builds_prototypes(monkeypatch):
    from yamp.winplat import win_gdi as W
    made = {}
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, **k: made.setdefault(name, _Dll()), raising=False)
    monkeypatch.setattr(W, "_api", None)
    a = W._win_api()
    assert set(a) == {"user32", "gdi32", "ole32"} and set(made) == {"user32", "gdi32", "ole32"}
    assert a["ole32"].CoCreateInstance.restype is ctypes.c_long and len(a["gdi32"].CreateDIBSection.argtypes) == 6
    assert a["user32"].DestroyIcon.argtypes == [ctypes.c_void_p]


def test_win_gdi_qimage_to_hicon(app, monkeypatch):
    from PyQt6.QtGui import QColor, QImage
    from yamp.winplat import win_gdi as W
    img = QImage(3, 2, QImage.Format.Format_ARGB32)
    img.fill(QColor(10, 20, 30, 200))

    class NoHicon:                                   # toHICON 없는 QImage (리눅스 · 옛 PyQt6)
        def __init__(self, im):
            self.im = im

        def convertToFormat(self, f):
            return self.im.convertToFormat(f)
    buf = ctypes.create_string_buffer(3 * 2 * 4)
    log = []

    def dib(_dc, bi, _u, pbits, _s, _o):
        h = _out(bi).bmiHeader
        log.append(("dib", h.biWidth, h.biHeight, h.biBitCount))
        _out(pbits).value = ctypes.addressof(buf)
        return 0xD1B
    icon = [0x1C0]
    gdi = _Dll(CreateDIBSection=dib, CreateBitmap=lambda w, h, p, b, m: (log.append(("mask", w, h)), 0x3A5)[1],
               DeleteObject=lambda h: log.append(("del", h)) or 1)
    usr = _Dll(CreateIconIndirect=lambda ii: (log.append(("icon", _out(ii).hbmMask, _out(ii).hbmColor)), icon[0])[1])
    monkeypatch.setattr(W, "_api", {"gdi32": gdi, "user32": usr, "ole32": _Dll()})
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 8, raising=False)
    assert W._qimage_to_hicon(NoHicon(img)) == 0x1C0
    assert log[0] == ("dib", 3, -2, 32) and ("mask", 3, 2) in log and ("icon", 0x3A5, 0xD1B) in log   # top-down 32bpp
    assert ("del", 0xD1B) in log and ("del", 0x3A5) in log               # 비트맵은 아이콘을 만든 뒤 지움
    w_, h_, bpl, raw = W._argb_bytes(img)
    assert buf.raw == raw[:w_ * 4] + raw[bpl:bpl + w_ * 4]               # 픽셀 그대로 복사 (BGRA)
    icon[0] = 0
    log.clear()
    with pytest.raises(OSError, match="CreateIconIndirect"):
        W._qimage_to_hicon(NoHicon(img))
    assert ("del", 0xD1B) in log                                          # 실패해도 비트맵 정리
    monkeypatch.setattr(gdi.CreateDIBSection, "impl", lambda *a: 0)
    with pytest.raises(OSError, match="CreateDIBSection"):
        W._qimage_to_hicon(NoHicon(img))

    class HasHicon(NoHicon):
        def __init__(self, im, ret):
            super().__init__(im)
            self.ret = ret

        def toHICON(self):
            if isinstance(self.ret, Exception):
                raise self.ret
            return self.ret
    assert W._qimage_to_hicon(HasHicon(img, 4242)) == 4242               # Qt 함수가 있으면 그것
    monkeypatch.setattr(gdi.CreateDIBSection, "impl", dib)
    icon[0] = 0x2C0
    assert W._qimage_to_hicon(HasHicon(img, RuntimeError("x"))) == 0x2C0  # Qt 함수 실패 → ctypes 대체


# ---------------------------------------------------------------- N2 taskbar_com (가짜 COM 함수 표)
@needs_wintypes
def test_create_taskbar_list_fake_vtable(monkeypatch):
    from yamp.winplat import taskbar_com as T
    from yamp.winplat.win_taskbar import VT, VTBL
    FT = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
    monkeypatch.setattr(ctypes, "WINFUNCTYPE", FT, raising=False)
    calls, hr_init = [], [0]
    cb_init = FT(ctypes.c_long, ctypes.c_void_p)(lambda p: (calls.append("HrInit"), hr_init[0])[1])
    cb_rel = FT(ctypes.c_ulong, ctypes.c_void_p)(lambda p: (calls.append("Release"), 0)[1])
    cb_none = FT(ctypes.c_long, ctypes.c_void_p)(lambda p: 0)
    table = (ctypes.c_void_p * len(VTBL))()
    for i in range(len(VTBL)):
        table[i] = ctypes.cast(cb_none, ctypes.c_void_p)
    table[VT["HrInit"]] = ctypes.cast(cb_init, ctypes.c_void_p)
    table[VT["Release"]] = ctypes.cast(cb_rel, ctypes.c_void_p)
    obj = ctypes.c_void_p(ctypes.addressof(table))                       # COM 객체 = 함수 표 주소를 가진 메모리
    hr_create = [0]

    def create(clsid, outer, ctx, iid, pp):
        calls.append(("create", ctx))
        if hr_create[0] == 0:
            _out(pp).value = ctypes.addressof(obj)
        return hr_create[0]
    monkeypatch.setattr(T, "_win_api", lambda: {"ole32": _Dll(CoCreateInstance=create)})
    monkeypatch.setattr(T, "_guid", lambda s: ctypes.c_int(0))
    ptr, fns = T.create_taskbar_list()
    assert ptr == ctypes.addressof(obj) and calls == [("create", 0x1), "HrInit"]   # CLSCTX_INPROC_SERVER
    assert set(fns) == {"Release", "HrInit", "SetProgressValue", "SetProgressState", "ThumbBarAddButtons",
                        "ThumbBarUpdateButtons"}
    hr_init[0] = -2147467259                                             # E_FAIL → Release 후 OSError
    calls.clear()
    with pytest.raises(OSError, match="HrInit 0x80004005"):
        T.create_taskbar_list()
    assert calls[-1] == "Release"
    hr_create[0] = -2147221164                                           # REGDB_E_CLASSNOTREG
    with pytest.raises(OSError, match="CoCreateInstance"):
        T.create_taskbar_list()


# ---------------------------------------------------------------- N2 win_hotkeys (가짜 user32)
@needs_wintypes
def test_global_hotkeys_register_fail_rebind_dispatch(app, monkeypatch):
    from ctypes import wintypes
    from yamp.winplat import win_hotkeys as H
    taken = {"Ctrl+Alt+Left"}
    reg, unreg = [], []

    def register(hwnd, hid, mod, vk):
        reg.append((hwnd, hid, mod, vk))
        return 0 if any(H.parse_hotkey(t) == (mod, vk) for t in taken) else 1
    u = _Dll(RegisterHotKey=register, UnregisterHotKey=lambda hwnd, hid: unreg.append(hid) or 1)
    monkeypatch.setattr(H.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, **k: u, raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: H.ERROR_HOTKEY_ALREADY_REGISTERED, raising=False)
    got = []
    hk = H.GlobalHotkeys(77, {"toggle": "Ctrl+Alt+Space", "prev": "Ctrl+Alt+Left", "next": "",
                              "show": "Ctrl+Alt+없는키"}, got.append)
    assert hk.registered == {"toggle": "Ctrl+Alt+Space"} and hk.failed == ["prev"] and hk.invalid == ["show"]
    assert reg[0][:2] == (77, H.ID_BASE) and reg[0][2] & H.MOD_NOREPEAT
    msg = wintypes.MSG()
    msg.message, msg.wParam = H.WM_HOTKEY, H.ID_BASE
    assert hk.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (True, 0)
    msg.wParam = 999
    assert hk.nativeEventFilter("windows_generic_MSG", ctypes.addressof(msg)) == (False, 0)   # 모르는 id
    msg.message = 0x0100
    assert hk.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (False, 0)  # 다른 메시지
    assert hk.nativeEventFilter(b"other", 0) == (False, 0) and got == ["toggle"]
    hk.cb = lambda a: (_ for _ in ()).throw(RuntimeError("cb"))
    msg.message, msg.wParam = H.WM_HOTKEY, H.ID_BASE
    assert hk.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (True, 0)   # 콜백 오류도 밖으로 안 나감
    taken.clear()
    hk.cb = got.append
    hk.rebind({"prev": "Ctrl+Alt+Left", "next": "Ctrl+Alt+Right"})
    assert unreg == [H.ID_BASE] and hk.registered == {"prev": "Ctrl+Alt+Left", "next": "Ctrl+Alt+Right"} and hk.failed == []
    assert hk._ids == {H.ID_BASE: "prev", H.ID_BASE + 1: "next"}          # 키마다 다른 id
    msg.wParam = H.ID_BASE + 1
    hk.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg))
    assert got[-1] == "next"
    monkeypatch.setattr(u.RegisterHotKey, "impl", lambda *a: (_ for _ in ()).throw(OSError("x")))
    hk.rebind({"stop": "Ctrl+Alt+Down"})
    assert hk.failed == ["stop"]
    hk.unregister()
    assert hk.registered == {} and hk._ids == {}
    monkeypatch.setattr(ctypes, "WinDLL", lambda *a, **k: (_ for _ in ()).throw(OSError("no user32")), raising=False)
    off = H.GlobalHotkeys(1, {"toggle": "Ctrl+Alt+Space"}, got.append)
    assert off._user32 is None and off.registered == {}                  # DLL 없음 = 조용히 끔


# ---------------------------------------------------------------- N2 win_theme (레지스트리)
@needs_wintypes
def test_win_theme_ctypes_reader_and_system_theme(monkeypatch):
    from yamp.winplat import win_theme as WT
    store = {("P", "AppsUseLightTheme"): 0, ("D", "AccentColor"): 0xFF0078D4}

    def reg_get(hkey, sub, name, flags, typ, pval, psize):
        assert flags == 0x10 and hkey.value == 0x80000001                # REG_DWORD · HKCU
        if (sub, name) not in store:
            return 2                                                       # ERROR_FILE_NOT_FOUND
        _out(pval).value = store[(sub, name)]
        return 0
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, **k: _Dll(RegGetValueW=reg_get), raising=False)
    monkeypatch.setattr(WT, "_RegGetValueW", None)
    assert WT._read_dword_ctypes("P", "AppsUseLightTheme") == 0
    assert WT._read_dword_ctypes("P", "없음") is None
    monkeypatch.setattr(WT, "_has_winreg", lambda: False)
    assert WT._read_dword("D", "AccentColor") == 0xFF0078D4               # winreg 없으면 ctypes
    monkeypatch.setattr(WT, "KEY_PERSONALIZE", "P")
    monkeypatch.setattr(WT, "KEY_DWM", "D")
    monkeypatch.setattr(WT.sys, "platform", "win32")
    assert WT.system_theme() == {"light": False, "accent": WT.abgr_to_hex(0xFF0078D4)}
    del store[("D", "AccentColor")]
    store[("D", "ColorizationColor")] = 0xC4112233
    assert WT.system_theme() == {"light": False, "accent": "#112233"}    # AccentColor 없으면 ColorizationColor (ARGB)
    store.clear()
    assert WT.system_theme() == {"light": None, "accent": None}
    monkeypatch.setattr(WT, "_read_dword", lambda *a: (_ for _ in ()).throw(RuntimeError("reg")))
    assert WT.system_theme() == WT.EMPTY                                   # 오류 = 빈 값 (예외 안 나감)


def test_win_theme_winreg_path(monkeypatch):
    import types
    from yamp.winplat import win_theme as WT
    vals = {"AppsUseLightTheme": (1, 4), "Text": ("x", 1)}

    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    fake = types.SimpleNamespace(HKEY_CURRENT_USER=1, REG_DWORD=4, OpenKey=lambda root, sub: Key(),
                                 QueryValueEx=lambda k, name: vals[name] if name in vals else (_ for _ in ()).throw(OSError()))
    monkeypatch.setitem(sys.modules, "winreg", fake)
    assert WT._read_dword_winreg("P", "AppsUseLightTheme") == 1
    assert WT._read_dword_winreg("P", "Text") is None                     # DWORD 아님
    assert WT._read_dword_winreg("P", "없음") is None
    monkeypatch.setattr(WT, "_has_winreg", lambda: True)
    assert WT._read_dword("P", "AppsUseLightTheme") == 1


# ---------------------------------------------------------------- N3 · N4 는 아래 (selftest · build.sh)
def test_selftest_library_timing(tmp_path):
    from yamp.app import selftest as S
    r = S.library_timing(n=600, plays=1500)
    assert set(r) == {"tracks", "stats_ms", "home_ms", "radio_ms", "tag_cache_ms", "tag_read_ms"}
    assert r["tracks"] == 600 and all(r[k] >= 0 for k in r)
    assert r["tag_cache_ms"] <= r["tag_read_ms"] * 3 + 5                  # 캐시 길이 파일 읽기보다 느리지 않음 (느슨)


def test_build_sh_clean_old_and_log_line():
    sh = (PC.parents[1] / "build.sh").read_text(encoding="utf-8")
    assert "clean_old" in sh and re.search(r'"\$\{1:-\}" = "old"', sh)
    assert "라이브러리 (" in sh and "lib_ms" in sh                       # exe 자체 검사 → 빌드 로그 한 줄
    from conftest import bash_syntax_ok
    assert bash_syntax_ok(PC.parents[1] / "build.sh")


def test_build_sh_clean_old_runs(tmp_path):
    """clean old: 현재 버전 산출물 · 로그는 두고 다른 버전 산출물만 지움 (가짜 dist 폴더로 실제 실행)"""
    import subprocess
    from conftest import bash_exe
    b = bash_exe()
    if b is None:
        pytest.skip("bash 없음")
    sh = (PC.parents[1] / "build.sh").read_text(encoding="utf-8")
    m = re.search(r"^clean_old\(\) \{.*?^\}", sh, re.S | re.M)
    assert m
    d = tmp_path / "dist"
    d.mkdir()
    for n in ("yMp3Player_vr0.1.0.060.apk", "yMp3Player_vr0.1.0.060_release.zip", "yMp3Player_vr0.1.0.061.apk",
              "build_all_20261201_170010.log", "메모.txt"):
        (d / n).write_text("x", encoding="utf-8")
    (d / "yMp3Player_vr0.1.0.060").mkdir()
    (d / "yMp3Player_vr0.1.0.060" / "a.exe").write_text("x", encoding="utf-8")
    (d / "yMp3Player_vr0.1.0.061").mkdir()
    script = (f'APP=yMp3Player; VER=vr0.1.0.061; DIST="{d.as_posix()}"\n'
              'c_info() { echo "== $*"; }; c_ok() { echo "OK $*"; }\n' + m.group(0) + "\nclean_old\n")
    r = subprocess.run([b, "-c", script], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert sorted(os.listdir(d)) == ["build_all_20261201_170010.log", "yMp3Player_vr0.1.0.061",
                                     "yMp3Player_vr0.1.0.061.apk", "메모.txt"]
    assert "3개" in r.stdout
