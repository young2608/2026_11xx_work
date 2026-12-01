# -*- coding: utf-8 -*-
"""v035 (f63 F4 · F5): 큰 글자(배율 > 1)에서 스타일이 그리는 작은 화살표를 벡터로 크게 — TipStyle.drawPrimitive 가 부름

  전: 콤보 상자 ▾ · 목록 트리 펼치기 ▸ 가 플랫폼 스타일 크기(약 7~9px) 고정 → 16pt(4K)에서 글자 옆에 점처럼 작게 보임
  지금: 글자 배율 k > 1 이면 삼각형 크기 = 기준 크기 × k, 장치 픽셀에 맞춰 벡터로 (배율 125~300 % 에서도 또렷)
        k ≤ 1 (10pt 이하) = 플랫폼 스타일 그대로 (전과 같은 그림)
  색 = 위젯 팔레트 (테마 토큰에서 옴) · 꺼진 위젯은 꺼짐 색
"""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPalette, QPolygonF
from PyQt6.QtWidgets import QStyle

ARROW_BASE = 7.0          # 10pt 기준 삼각형 폭(px)
BRANCH_BASE = 7.0


def triangle(cx: float, cy: float, size: float, direction: str) -> list[tuple[float, float]]:
    """가운데 (cx, cy), 폭 size 인 삼각형 꼭짓점 3개 — direction: down · right · left · up. Qt 비의존 — 테스트 대상"""
    h = size / 2.0
    q = size / 4.0                                   # 높이 = 폭 / 2 (납작한 ▾ · ▸)
    if direction == "down":
        return [(cx - h, cy - q), (cx + h, cy - q), (cx, cy + q)]
    if direction == "up":
        return [(cx - h, cy + q), (cx + h, cy + q), (cx, cy - q)]
    if direction == "right":
        return [(cx - q, cy - h), (cx - q, cy + h), (cx + q, cy)]
    return [(cx + q, cy - h), (cx + q, cy + h), (cx - q, cy)]


def _color(opt, role=QPalette.ColorRole.ButtonText) -> QColor:
    grp = QPalette.ColorGroup.Normal if opt.state & QStyle.StateFlag.State_Enabled else QPalette.ColorGroup.Disabled
    return opt.palette.color(grp, role)


def _fill(p, pts, color):
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
    p.restore()


def draw(pe, opt, p, k: float) -> bool:
    """그렸으면 True (스타일 기본 그리기 건너뜀). k ≤ 1 이면 항상 False"""
    if k <= 1.0 + 1e-6 or opt is None or p is None:
        return False
    r = QRectF(opt.rect)
    if r.width() <= 0 or r.height() <= 0:
        return False
    PE = QStyle.PrimitiveElement
    if pe in (PE.PE_IndicatorArrowDown, PE.PE_IndicatorArrowUp, PE.PE_IndicatorArrowLeft, PE.PE_IndicatorArrowRight):
        d = {PE.PE_IndicatorArrowDown: "down", PE.PE_IndicatorArrowUp: "up",
             PE.PE_IndicatorArrowLeft: "left", PE.PE_IndicatorArrowRight: "right"}[pe]
        size = min(ARROW_BASE * k, r.width(), r.height() * 2)
        _fill(p, triangle(r.center().x(), r.center().y(), size, d), _color(opt))
        return True
    if pe == PE.PE_IndicatorBranch:
        if not opt.state & QStyle.StateFlag.State_Children:
            return True                                # 펼칠 것 없는 줄: 아무것도 안 그림 (Fusion 과 같음 — 선 없음)
        d = "down" if opt.state & QStyle.StateFlag.State_Open else "right"
        size = min(BRANCH_BASE * k, r.width(), r.height())
        _fill(p, triangle(r.center().x(), r.center().y(), size, d), _color(opt, QPalette.ColorRole.Text))
        return True
    return False


# ---- v035 (f63 F4): 콤보 상자 ▾ 그림 파일 — 스타일시트로 ▾ 칸(drop-down)의 입체 테두리를 없애면 Qt 는 ▾ 를 그림 파일로만 그림
COMBO_ARROW_PX = 9           # 10pt 기준 ▾ 칸 크기 (스타일시트 px → scale_css 가 글자 배율만큼)


def _cache_dir():
    import tempfile
    from pathlib import Path
    return Path(tempfile.gettempdir()) / "yMp3Player_ui"


def screen_scale() -> int:
    """모든 화면 중 가장 큰 배율(올림, 1~4) — 그림을 그 배율 픽셀로 만들어 두면 어느 화면에서도 또렷"""
    import math
    try:
        from PyQt6.QtGui import QGuiApplication
        scr = QGuiApplication.screens() if QGuiApplication.instance() is not None else []
        r = max([s.devicePixelRatio() for s in scr] or [1.0])
    except Exception:  # noqa
        r = 1.0
    return max(1, min(4, int(math.ceil(r - 1e-6))))


def check_points(n: float) -> list[tuple[float, float]]:
    """n×n 칸 안의 ✓ 꺾은선 (3점). Qt 비의존 — 테스트 대상"""
    return [(n * 0.20, n * 0.52), (n * 0.42, n * 0.74), (n * 0.80, n * 0.28)]


def arrow_png(color: str, logical: int, scale: int, direction: str = "down") -> str | None:
    """테마 색 ▾ · ▸ · ✓(direction="check") PNG (logical×logical, 픽셀 = × scale) 경로 (/ 구분).
    같은 이름이 있으면 그대로 (테마 · 크기 · 배율마다 한 번만 만듦). 못 쓰면 None"""
    from PyQt6.QtGui import QImage, QPen
    logical, scale = max(4, int(logical)), max(1, int(scale))
    f = _cache_dir() / f"arrow_{direction}_{color.lstrip('#').lower()}_{logical}x{scale}.png"
    if f.exists():
        return f.as_posix()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        n = logical * scale
        img = QImage(n, n, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        if direction == "check":
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pen = QPen(QColor(color), max(1.5, n * 0.14))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in check_points(n)]))
        else:
            _fill(p, triangle(n / 2.0, n / 2.0, n * (0.9 if direction in ("down", "up") else 0.75), direction), QColor(color))
        p.end()
        tmp = f.with_suffix(".tmp.png")
        if not img.save(str(tmp), "PNG"):
            return None
        tmp.replace(f)                                   # 다른 창이 반쯤 쓴 파일을 읽지 않게
        return f.as_posix()
    except OSError:
        return None


def combo_arrow_css(color: str, k: float) -> str:
    """콤보 ▾ 칸: 입체 테두리 없이 · 테마 색 ▾ (글자 배율만큼). 그림 파일을 못 만들면 "" (전처럼 플랫폼 ▾ 칸)"""
    path = arrow_png(color, int(round(COMBO_ARROW_PX * max(1.0, k))), screen_scale())
    if not path:
        return ""
    return (f"QComboBox::drop-down {{ subcontrol-origin:padding; subcontrol-position:center right; width:20px;"
            f" border:none; background:transparent; }}\n"
            f"QComboBox::down-arrow {{ image:url(\"{path}\"); width:{COMBO_ARROW_PX}px; height:{COMBO_ARROW_PX}px; }}\n"
            f"QComboBox::down-arrow:disabled {{ image:none; }}\n")


MENU_MARK_PX = 12             # 10pt 기준 메뉴 ✓ · ▸ 칸
CHECK_PX = 14                 # 10pt 기준 확인란 칸


def marks_css(s, k: float) -> str:
    """v035 (f63 F4): 메뉴 ✓ · 하위 메뉴 ▸ · 확인란(☐/☑) 을 테마 색 그림으로, 크기는 글자 배율만큼
    전: 메뉴의 ✓ · ▸ 가 플랫폼 크기(약 7px) 고정 → 16pt 에서 점처럼 작음 · 확인란은 꺼져 있을 때 칸 테두리가 안 보였음(이퀄라이저 '사용')
    그림 파일을 못 만들면 "" (전과 같은 플랫폼 그림)"""
    sc = screen_scale()
    kk = max(1.0, k)
    mk = arrow_png(s.text, int(round(MENU_MARK_PX * kk)), sc, "check")
    mr = arrow_png(s.dim, int(round(MENU_MARK_PX * kk)), sc, "right")
    ck = arrow_png(s.on_fill, int(round(CHECK_PX * kk)), sc, "check")
    if not (mk and mr and ck):
        return ""
    m = MENU_MARK_PX
    return (f"QMenu::indicator {{ width:{m}px; height:{m}px; padding-left:6px; }}\n"
            f"QMenu::indicator:checked {{ image:url(\"{mk}\"); }}\n"
            f"QMenu::right-arrow {{ image:url(\"{mr}\"); width:{m}px; height:{m}px; }}\n"
            f"QCheckBox::indicator {{ width:{CHECK_PX}px; height:{CHECK_PX}px; border:1px solid {s.dim}; border-radius:4px;"
            f" background:{s.surface}; }}\n"
            f"QCheckBox::indicator:hover {{ border-color:{s.fill1}; }}\n"
            f"QCheckBox::indicator:checked {{ background:{s.fill1}; border-color:{s.fill1}; image:url(\"{ck}\"); }}\n"
            f"QCheckBox::indicator:disabled {{ border-color:{s.line}; background:{s.surface2}; }}\n")
