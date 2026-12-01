# -*- coding: utf-8 -*-
"""ITaskbarList3 만들기 (vr0.1.0.049, f80 R1 — win_taskbar.py 450줄 규칙 때문에 나눔)
부른 스레드의 COM 아파트에 만들어짐 → TaskbarControl 이 먼저 이 스레드에서, 안 되면 com_sta.StaWorker 스레드에서 부름"""
import ctypes

from .win_taskbar import CLSID_TaskbarList, IID_ITaskbarList3, THUMBBUTTON, VT, _guid, _win_api


def create_taskbar_list():
    """ITaskbarList3 만들기 + HrInit → (포인터, 함수 표). 실패하면 OSError (부른 스레드의 아파트에 만들어짐)"""
    a = _win_api()
    clsid, iid = _guid(CLSID_TaskbarList), _guid(IID_ITaskbarList3)
    p = ctypes.c_void_p()
    hr = a["ole32"].CoCreateInstance(ctypes.byref(clsid), None, 0x1, ctypes.byref(iid), ctypes.byref(p))  # CLSCTX_INPROC_SERVER
    if hr < 0 or not p.value:
        raise OSError("CoCreateInstance(TaskbarList) 0x%08x" % (hr & 0xFFFFFFFF))
    from ctypes import wintypes as w
    L, VP = ctypes.c_long, ctypes.c_void_p
    protos = {
        "Release": ctypes.WINFUNCTYPE(ctypes.c_ulong, VP),
        "HrInit": ctypes.WINFUNCTYPE(L, VP),
        "SetProgressValue": ctypes.WINFUNCTYPE(L, VP, w.HWND, ctypes.c_ulonglong, ctypes.c_ulonglong),
        "SetProgressState": ctypes.WINFUNCTYPE(L, VP, w.HWND, ctypes.c_int),
        "ThumbBarAddButtons": ctypes.WINFUNCTYPE(L, VP, w.HWND, w.UINT, ctypes.POINTER(THUMBBUTTON)),
        "ThumbBarUpdateButtons": ctypes.WINFUNCTYPE(L, VP, w.HWND, w.UINT, ctypes.POINTER(THUMBBUTTON)),
    }
    ptr = p.value
    vtbl = ctypes.cast(ctypes.c_void_p(ptr), ctypes.POINTER(ctypes.c_void_p))[0]
    slots = ctypes.cast(ctypes.c_void_p(vtbl), ctypes.POINTER(ctypes.c_void_p))
    fns = {n: proto(slots[VT[n]]) for n, proto in protos.items()}
    hr = fns["HrInit"](ptr)
    if hr < 0:
        try:
            fns["Release"](ptr)
        except Exception:               # noqa: BLE001
            pass
        raise OSError("ITaskbarList3.HrInit 0x%08x" % (hr & 0xFFFFFFFF))
    return ptr, fns
