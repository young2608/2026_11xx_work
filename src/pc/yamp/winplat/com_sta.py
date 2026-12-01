# -*- coding: utf-8 -*-
"""COM 아파트 확인 · 전용 STA 스레드 (vr0.1.0.049, f80 R1)

왜: 2026-11-29 원격 PC 로그 `작업 표시줄 기능 사용 불가: CoCreateInstance(TaskbarList) 0x80004002` (E_NOINTERFACE)
  — 메인 스레드가 이미 MTA 로 초기화돼 있으면(다른 라이브러리가 먼저 CoInitializeEx(MULTITHREADED)) 아파트 스레드 객체인
    TaskbarList 는 다른 STA 에 만들어지고, ITaskbarList3 는 등록된 프록시가 없어 E_NOINTERFACE
어떻게: StaWorker = COM 을 STA 로 초기화한 전용 스레드 — 객체를 그 스레드에서 만들고 모든 호출도 그 스레드에서
  (호출한 쪽은 결과를 기다림: 버튼 추가 · 진행률 바뀔 때뿐이라 가벼움). 시작 로그에 아파트 종류도 남김 (main.py)
StaWorker 는 Windows · Qt 비의존 (factory · init · uninit 를 받음) → 리눅스에서도 가짜 함수로 테스트
"""
import ctypes
import queue
import sys
import threading

IS_WIN = sys.platform == "win32"
_ole = None


def _ole32():
    global _ole
    if _ole is None:
        from ctypes import wintypes as w
        o = ctypes.WinDLL("ole32")
        o.CoInitializeEx.argtypes, o.CoInitializeEx.restype = [ctypes.c_void_p, w.DWORD], ctypes.c_long
        o.CoUninitialize.argtypes, o.CoUninitialize.restype = [], None
        o.CoGetApartmentType.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
        o.CoGetApartmentType.restype = ctypes.c_long
        _ole = o
    return _ole


APT_NAMES = {0: "STA", 1: "MTA", 2: "NA", 3: "MAINSTA"}


def apartment_name() -> str:
    """이 스레드의 COM 아파트 — STA · MTA · NA · MAINSTA · 없음 (COM 초기화 전) · '-' (비Windows / 알 수 없음)
    MAINSTA = 프로세스에서 처음 STA 로 초기화된 스레드 (보통 메인 스레드, 그 전에 다른 스레드가 먼저면 그 스레드 — f81 Windows 확인)"""
    if not IS_WIN:
        return "-"
    try:
        t, q = ctypes.c_int(), ctypes.c_int()
        hr = _ole32().CoGetApartmentType(ctypes.byref(t), ctypes.byref(q))
    except Exception:                   # noqa: BLE001
        return "-"
    if hr < 0:
        return "없음" if (hr & 0xFFFFFFFF) == 0x800401F0 else f"? 0x{hr & 0xFFFFFFFF:08x}"   # CO_E_NOTINITIALIZED
    return APT_NAMES.get(t.value, str(t.value))


def pump_messages():
    """STA 스레드 메시지 처리 — 객체가 이 스레드에 숨은 창을 만들었으면 그 창 메시지가 쌓이거나 보낸 쪽이 기다리지 않게"""
    from ctypes import wintypes as w
    u = _user32()
    msg = w.MSG()
    while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):          # PM_REMOVE
        u.TranslateMessage(ctypes.byref(msg))
        u.DispatchMessageW(ctypes.byref(msg))


_u32 = None


def _user32():
    global _u32
    if _u32 is None:
        from ctypes import wintypes as w
        u = ctypes.WinDLL("user32")
        u.PeekMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]
        u.PeekMessageW.restype = w.BOOL
        u.TranslateMessage.argtypes = [ctypes.POINTER(w.MSG)]
        u.DispatchMessageW.argtypes = [ctypes.POINTER(w.MSG)]
        _u32 = u
    return _u32


def sta_init() -> bool:
    return _ole32().CoInitializeEx(None, 0x2) >= 0


def sta_uninit():
    _ole32().CoUninitialize()


class StaWorker(threading.Thread):
    """COM 객체를 '이 스레드'(STA)에서 만들고, 모든 호출도 이 스레드에서 (호출한 쪽은 결과를 기다림 — 버튼 · 진행률 몇 번뿐)
    factory() → (ptr, fns) · init() → 짝 맞출 CoUninitialize 여부 · uninit(). Qt · Windows 비의존 (테스트는 가짜 함수로)"""

    IDLE_S = 0.05                       # 일이 없을 때 메시지 처리 간격

    def __init__(self, factory, init, uninit, pump=None):
        super().__init__(name="yamp-taskbar-sta", daemon=True)
        self._factory, self._init, self._uninit, self._pump = factory, init, uninit, pump
        self._q: queue.Queue = queue.Queue()
        self._ready = threading.Event()
        self.ptr, self.fns, self.error = None, {}, ""

    def start_and_wait(self, timeout: float) -> str:
        """시작하고 만들기가 끝날 때까지 기다림 → '' = 성공, 아니면 오류 글"""
        self.start()
        if not self._ready.wait(timeout):
            return "시간 초과"
        return self.error

    def run(self):
        inited = False
        try:
            inited = bool(self._init())
            self.ptr, self.fns = self._factory()
        except Exception as e:          # noqa: BLE001
            self.error = str(e) or type(e).__name__
        self._ready.set()
        while not self.error:
            try:
                item = self._q.get(timeout=self.IDLE_S)
            except queue.Empty:
                self._pump_once()
                continue
            if item is None:
                break
            name, args, done, box = item
            try:
                box.append(self.fns[name](self.ptr, *args))
            except Exception as e:      # noqa: BLE001
                box.append(e)
            done.set()
            self._pump_once()
        if self.ptr and "Release" in self.fns:
            try:
                self.fns["Release"](self.ptr)
            except Exception:           # noqa: BLE001
                pass
        self.ptr = None
        if inited:
            try:
                self._uninit()
            except Exception:           # noqa: BLE001
                pass

    def _pump_once(self):
        if self._pump is not None:
            try:
                self._pump()
            except Exception:           # noqa: BLE001
                self._pump = None       # 한 번 실패하면 끔 (호출 처리는 계속)

    def call(self, name: str, *args, timeout: float = 2.0):
        """그 스레드에서 fns[name](ptr, *args) → 결과(HRESULT). 시간 초과 · 멈춤 = None, 예외는 다시 던짐"""
        if not self.is_alive() or self.error:
            return None
        done, box = threading.Event(), []
        self._q.put((name, args, done, box))
        if not done.wait(timeout):
            return None
        if isinstance(box[0], Exception):
            raise box[0]
        return box[0]

    def stop(self, timeout: float = 1.0):
        if self.is_alive():
            self._q.put(None)
            self.join(timeout)
