"""Windows GDI · OLE ctypes 도우미 (vr0.1.0.058, f85 M1 — win_taskbar.py 에서 나눔)

  _win_api()          user32 · gdi32 · ole32 함수 원형 (별도 WinDLL — 다른 모듈의 windll.* argtypes 와 섞이지 않게)
  _guid(text)         "{...}" → GUID
  _qimage_to_hicon()  QImage → HICON (QImage.toHICON 있으면 그것, 없으면 32bpp DIB + CreateIconIndirect)
"""
import ctypes
import logging

log = logging.getLogger("yamp.win")


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16),
                ("Data4", ctypes.c_ubyte * 8)]


class _ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", ctypes.c_int), ("xHotspot", ctypes.c_uint32), ("yHotspot", ctypes.c_uint32),
                ("hbmMask", ctypes.c_void_p), ("hbmColor", ctypes.c_void_p)]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 1)]


_api = None


def _win_api():
    """user32/gdi32/ole32 함수 원형 (별도 WinDLL 인스턴스 — 다른 모듈의 windll.* argtypes 와 섞이지 않게)"""
    global _api
    if _api is not None:
        return _api
    from ctypes import wintypes as w
    VP = ctypes.c_void_p
    u = ctypes.WinDLL("user32", use_last_error=True)
    g = ctypes.WinDLL("gdi32")
    o = ctypes.WinDLL("ole32")
    for fn, args, res in (
            (u.RegisterWindowMessageW, [w.LPCWSTR], w.UINT),
            (u.CreateIconIndirect, [ctypes.POINTER(_ICONINFO)], VP),
            (u.DestroyIcon, [VP], w.BOOL),
            (u.GetSystemMetrics, [ctypes.c_int], ctypes.c_int),
            (g.CreateDIBSection, [VP, ctypes.POINTER(_BITMAPINFO), w.UINT, ctypes.POINTER(VP), VP, w.DWORD], VP),
            (g.CreateBitmap, [ctypes.c_int, ctypes.c_int, w.UINT, w.UINT, VP], VP),
            (g.DeleteObject, [VP], w.BOOL),
            (o.CoInitializeEx, [VP, w.DWORD], ctypes.c_long),
            (o.CoUninitialize, [], None),
            (o.CLSIDFromString, [w.LPCWSTR, ctypes.POINTER(_GUID)], ctypes.c_long),
            (o.CoCreateInstance, [ctypes.POINTER(_GUID), VP, w.DWORD, ctypes.POINTER(_GUID), ctypes.POINTER(VP)],
             ctypes.c_long)):
        fn.argtypes = args
        fn.restype = res
    _api = {"user32": u, "gdi32": g, "ole32": o}
    return _api


def _guid(text: str) -> _GUID:
    g = _GUID()
    hr = _win_api()["ole32"].CLSIDFromString(text, ctypes.byref(g))
    if hr < 0:
        raise OSError("CLSIDFromString 0x%08x" % (hr & 0xFFFFFFFF))
    return g


def _argb_bytes(img):
    """QImage → (너비, 높이, 줄 바이트, 원본 BGRA 바이트) — 메모리상 BGRA (비곱셈 알파) = 32bpp 아이콘 형식"""
    from PyQt6.QtGui import QImage
    im = img.convertToFormat(QImage.Format.Format_ARGB32)
    ptr = im.constBits()
    ptr.setsize(im.sizeInBytes())
    return im.width(), im.height(), im.bytesPerLine(), bytes(ptr)


def _dib_info(w_: int, h_: int) -> "_BITMAPINFO":
    bi = _BITMAPINFO()
    bi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
    bi.bmiHeader.biWidth = w_
    bi.bmiHeader.biHeight = -h_                                   # top-down
    bi.bmiHeader.biPlanes = 1
    bi.bmiHeader.biBitCount = 32
    bi.bmiHeader.biCompression = 0                                # BI_RGB
    return bi


def _icon_from_dib(a, hbm_color, bits: int, w_: int, h_: int, bpl: int, raw: bytes) -> int:
    hbm_mask = None
    try:
        for y in range(h_):                                       # DIB 줄 폭 = w*4 (32bpp 는 패딩 없음)
            ctypes.memmove(bits + y * w_ * 4, raw[y * bpl: y * bpl + w_ * 4], w_ * 4)
        mask_bytes = ((w_ + 15) // 16) * 2 * h_                    # 1bpp, WORD 정렬 — 전부 0 (알파 채널 사용)
        mask_buf = ctypes.create_string_buffer(mask_bytes)
        hbm_mask = a["gdi32"].CreateBitmap(w_, h_, 1, 1, mask_buf)
        ii = _ICONINFO(1, 0, 0, hbm_mask, hbm_color)
        hicon = a["user32"].CreateIconIndirect(ctypes.byref(ii))
        if not hicon:
            raise OSError("CreateIconIndirect 실패 (err %s)" % ctypes.get_last_error())
        return int(hicon)
    finally:
        a["gdi32"].DeleteObject(hbm_color)
        if hbm_mask:
            a["gdi32"].DeleteObject(hbm_mask)


def _qimage_to_hicon(img) -> int:
    """QImage → HICON. PyQt6 에 QImage.toHICON 이 있으면 사용 (Windows 빌드에만 존재), 없으면 32bpp DIB + CreateIconIndirect"""
    fn = getattr(img, "toHICON", None)
    if callable(fn):
        try:
            h = int(fn())
            if h:
                return h
        except Exception as e:                  # noqa: BLE001
            log.debug("QImage.toHICON 실패 → ctypes 대체: %s", e)
    a = _win_api()
    w_, h_, bpl, raw = _argb_bytes(img)
    bits = ctypes.c_void_p()
    hbm_color = a["gdi32"].CreateDIBSection(None, ctypes.byref(_dib_info(w_, h_)), 0, ctypes.byref(bits), None, 0)
    if not hbm_color or not bits.value:
        raise OSError("CreateDIBSection 실패")
    return _icon_from_dib(a, hbm_color, bits.value, w_, h_, bpl, raw)
