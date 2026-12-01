# -*- coding: utf-8 -*-
"""v034 (f62 V1): 꺾은선 · 그 아래 면을 '조각'으로 나눠 그리기 — 비주얼라이저 '레벨'(기본 모드) 그리기 시간 줄임

왜: 레벨 차트는 최근 10초(300칸) RMS 면 + 피크 선. 음악은 칸마다 값이 오르내려 선이 톱니 모양이 되는데,
  Qt 래스터 엔진은 안티앨리어싱 경로 하나가 복잡하면(톱니 300개) 내부 버퍼가 넘쳐 띠를 나눠 여러 번 다시 그림
  → 실제 음악 데이터로 재 보니 한 프레임 13~39 ms (200 % 배율), 30 fps 면 UI 스레드의 40~100 %.
  (f60 의 1.9 ms 는 부드러운 시험 데이터 기준이라 이 비용이 안 보였음)
어떻게: 같은 모양을 점 8개씩 조각 경로로 나눠 그림 (조각이 작으면 버퍼가 넘치지 않음)
  - 면: 조각 경계를 '장치 픽셀 경계'의 세로선으로 → 경계 픽셀은 한쪽 조각만 덮음 → 이음(seam) 없음.
        경계의 높이는 원래 선분 위의 값(보간) → 모양 같음 (색 차이 = 반올림 1단계)
  - 선: 점 8개씩 끊어 그림 (조각 안의 꺾임은 원래와 같고, 조각 경계 점에서만 꺾임 모서리가 아주 조금 다름)
  - 변환에 회전 · 기울임이 있거나 점이 적으면 원래처럼 한 경로로
계산 함수(area_polys · line_runs · aligner)는 Qt 그리기 없이 테스트 대상.

v048 (f79 P1): 웨이브 모드 곡선(3차 베지어) 선도 같은 이유로 느림 — 화면 폭 전체 곡선 하나를 굵은 펜으로 그리면
  선 하나 ≈ 2.2 ms (200 %), 웨이브 한 프레임 5.3 ms. → 베지어 CURVE_K 개씩 조각 (stroke_curve)
  - 조각 안의 곡선 = 원래 곡선 그대로 (같은 조절점)
  - 조각 경계: 불투명 + 둥근 꺾임 펜 = 둥근 끝(RoundCap — 두 조각을 합친 모양 = 둥근 꺾임 선과 같음)
               반투명 펜 = 평평한 끝(FlatCap — 겹쳐 칠하지 않음, 꼭대기 선에 진한 점 없음). 기울기가 이어지는 이음점에서만 끊음
    맨 앞 · 맨 끝 조각은 펜의 원래 끝 모양 (곡선 양 끝 그대로)
  - 다른 점: 경계 픽셀 몇 개의 안티앨리어싱 반올림 (test_v048_perf4 가 개수 · 위치 확인)
"""
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QPainterPath, QPen, QTransform

AREA_K = 8          # 면 조각 하나의 점 수
LINE_K = 8          # 선 조각 하나의 선분 수
CURVE_K = 2         # v048 (f79 P1): 곡선 조각 하나의 베지어 수 (2 = 가장 빠름: 선 하나 2.2 → 0.46 ms)


def aligner(t: QTransform | None):
    """논리 x → '장치 픽셀 경계에 오는' 논리 x 함수. 회전 · 기울임이면 None (조각 내지 않음)"""
    if t is None:
        return lambda x: x
    if t.type().value > QTransform.TransformationType.TxScale.value or t.m11() <= 0:
        return None
    sx, dx = t.m11(), t.dx()
    return lambda x: (round(x * sx + dx) - dx) / sx


def _y_at(pts, j, x):
    """선분 pts[j] → pts[j+1] 위의 x 에서의 y"""
    (xa, ya), (xb, yb) = pts[j], pts[j + 1]
    return ya if xb == xa else ya + (yb - ya) * (x - xa) / (xb - xa)


def area_polys(pts, bottom: float, x_end: float, align, k: int = AREA_K):
    """꺾은선 pts[(x, y)…] (x 증가) 아래 면 = [(x0, bottom)] + pts + [(x_end, bottom)] 을 조각 다각형 목록으로.
    align(x) → 경계 x. None 이거나 점이 적으면 [원래 다각형 하나]"""
    n = len(pts)
    whole = [(pts[0][0], bottom)] + list(pts) + [(x_end, bottom)]
    if align is None or n < 2 * k:
        return [whole]
    cuts = []                                       # (경계 x, 그 x 가 있는 선분 번호)
    for i in range(k, n - 1, k):
        b = align(pts[i][0])
        if pts[i - 1][0] < b < pts[i + 1][0] and (not cuts or b > cuts[-1][0]):
            cuts.append((b, i - 1 if b < pts[i][0] else i))
    if not cuts:
        return [whole]
    polys = []
    start_x, start_y, i0 = pts[0][0], pts[0][1], 1          # 조각 시작 (윗변 첫 점) · 다음에 넣을 점 번호
    for b, j in cuts:
        yb = _y_at(pts, j, b)
        top = [(start_x, start_y)] + [pts[m] for m in range(i0, j + 1) if start_x < pts[m][0] < b] + [(b, yb)]
        polys.append([(start_x, bottom)] + top + [(b, bottom)])
        start_x, start_y, i0 = b, yb, j + 1
    top = [(start_x, start_y)] + [pts[m] for m in range(i0, n) if pts[m][0] > start_x]
    polys.append([(start_x, bottom)] + top + [(x_end, bottom)])
    return polys


def line_runs(pts, k: int = LINE_K, half: float = 0.0):
    """꺾은선을 선분 k 개씩.
    half(펜 두께 / 2) > 0 이면 경계 점 P 에서 끊지 않고 다음 선분 위 Q = P + half 에서 끊음:
      앞 조각 = … → P → Q (P 의 꺾임 모서리를 원래처럼 포함), 뒤 조각 = Q → …
      네모 끝(SquareCap)이 Q 앞뒤로 half 만큼 나가도 다음 선분 획 안 (뒤로는 정확히 P 까지) → 원래 모양 밖으로 나가는 픽셀 없음"""
    n = len(pts)
    if n < 2 * k:
        return [list(pts)]
    runs, cur = [], [pts[0]]
    for s in range(0, n - 1, k):
        e = min(n - 1, s + k)
        cur += list(pts[s + 1:e + 1])
        if e >= n - 1:
            break
        (px, py), (bx, by) = pts[e], pts[e + 1]
        dx, dy = bx - px, by - py
        L = (dx * dx + dy * dy) ** 0.5
        if half > 0 and L > 2 * half + 1e-6:
            q = (px + dx * half / L, py + dy * half / L)
            runs.append(cur + [q])
            cur = [q]
        else:
            runs.append(cur)
            cur = [pts[e]]
    runs.append(cur)
    return runs


def _path(poly, close: bool):
    path = QPainterPath(QPointF(*poly[0]))
    for x, y in poly[1:]:
        path.lineTo(x, y)
    if close:
        path.closeSubpath()
    return path


def fill_area(p, pts, bottom: float, x_end: float, brush, k: int = AREA_K):
    """p.fillPath(면, brush) 와 같은 그림 — 조각으로"""
    if not pts:
        return
    for poly in area_polys(pts, bottom, x_end, aligner(p.deviceTransform()), k):
        p.fillPath(_path(poly, True), brush)


def stroke_line(p, pts, k: int = LINE_K):
    """p.drawPath(꺾은선) 과 같은 그림 (지금 펜) — 조각으로"""
    if len(pts) < 2:
        return
    pen = p.pen()
    half = pen.widthF() / 2 if pen.capStyle() == Qt.PenCapStyle.SquareCap else 0.0   # 둥근 · 평평한 끝은 P 에서 끊어도 밖으로 안 나감
    for run in line_runs(pts, k, half):
        p.drawPath(_path(run, False))


def curve_runs(path: QPainterPath, k: int = CURVE_K) -> list[QPainterPath]:
    """v048 (f79 P1): moveTo + cubicTo 만으로 된 경로 → 베지어 k 개씩 조각 경로 목록 (이웃 조각은 끝점 공유).
    다른 요소(직선 · 두 번째 moveTo)가 있거나 베지어가 2k 개보다 적으면 [원래 경로]"""
    n = path.elementCount()
    if n < 4 or not path.elementAt(0).isMoveTo() or (n - 1) % 3:
        return [path]
    segs = []
    at = path.elementAt
    for i in range(1, n, 3):
        a = at(i)
        if not a.isCurveTo():                  # Qt: CurveTo 뒤 두 요소는 늘 CurveToData (조절점 2 · 끝점)
            return [path]
        b, c = at(i + 1), at(i + 2)
        segs.append((QPointF(a.x, a.y), QPointF(b.x, b.y), QPointF(c.x, c.y)))
    if len(segs) < 2 * k:
        return [path]
    e0 = path.elementAt(0)
    start = QPointF(e0.x, e0.y)
    runs = []
    for s in range(0, len(segs), k):
        q = QPainterPath(start)
        for c1, c2, end in segs[s:s + k]:
            q.cubicTo(c1, c2, end)
            start = end
        runs.append(q)
    return runs


def stroke_curve(p, path: QPainterPath, k: int = CURVE_K):
    """p.drawPath(곡선) 과 같은 그림 (지금 펜) — 조각으로 (stroke_runs)"""
    stroke_runs(p, curve_runs(path, k))


def inner_cap(pen: QPen):
    """조각 사이 끝 모양 — 불투명 + 둥근 꺾임 펜이면 둥근 끝 (두 조각의 합 = 둥근 꺾임 선 그대로, 겹침은 가장자리 번짐 픽셀뿐),
    반투명 펜은 평평한 끝 (겹쳐 칠하면 진한 점이 보이므로)"""
    if pen.color().alpha() == 255 and pen.joinStyle() == Qt.PenJoinStyle.RoundJoin:
        return Qt.PenCapStyle.RoundCap
    return Qt.PenCapStyle.FlatCap


def stroke_runs(p, runs: list[QPainterPath]):
    """조각 경로들을 지금 펜으로 (조각 1개면 그냥 drawPath)
    맨 앞 · 맨 끝 조각 = 펜 끝 모양 (곡선 양 끝이 원래와 같게 — 그 조각의 안쪽 끝도 같은 모양이라 다음 조각과 펜 두께 × 반 정도 겹침),
    가운데 조각 = inner_cap"""
    if len(runs) == 1:
        p.drawPath(runs[0])
        return
    pen = p.pen()
    inner = QPen(pen)
    inner.setCapStyle(inner_cap(pen))
    last = len(runs) - 1
    for i, run in enumerate(runs):
        p.setPen(pen if i in (0, last) else inner)
        p.drawPath(run)
    p.setPen(pen)
