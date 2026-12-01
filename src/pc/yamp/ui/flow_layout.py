# -*- coding: utf-8 -*-
"""v035 (f63 F6): 줄바꿈 배치 — 칸이 모자라면 다음 줄로 (사운드 → 이퀄라이저 프리셋 알약)

전: 가로 한 줄(QHBoxLayout) → 큰 글자(13~16pt)나 좁은 창에서 알약이 줄어 '베…조' '고…조' '…' 로 글자가 잘림.
지금: 알약은 늘 제 크기(글자 전체), 한 줄에 다 안 들어가면 다음 줄. 다 들어가면 전과 같은 자리 (왼쪽부터 · 간격 같음).
Qt 예제 FlowLayout 과 같은 방식 (heightForWidth 로 부모가 줄 수만큼 높이를 줌).
"""
from PyQt6.QtCore import QPoint, QRect, QSize, Qt
from PyQt6.QtWidgets import QLayout


def flow_rows(sizes, width: int, spacing: int) -> list[list[int]]:
    """칸 크기 목록 [(w, h)…] → 줄마다 칸 번호. 한 칸이 폭보다 넓어도 그 줄에 혼자. Qt 비의존 — 테스트 대상"""
    rows, cur, x = [], [], 0
    for i, (w, _h) in enumerate(sizes):
        need = w if not cur else x + spacing + w
        if cur and need > width:
            rows.append(cur)
            cur, x = [i], w
        else:
            cur.append(i)
            x = need
    if cur:
        rows.append(cur)
    return rows


class FlowLayout(QLayout):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []

    # ---- QLayout 필수
    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, apply=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return s + QSize(m.left() + m.right(), m.top() + m.bottom())

    # ---- 배치
    def _space(self) -> int:
        sp = self.spacing()
        return sp if sp >= 0 else 4

    def _do(self, rect, apply: bool) -> int:
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        vis = [it for it in self._items if not (it.widget() is not None and it.widget().isHidden())]
        sizes = [(it.sizeHint().width(), it.sizeHint().height()) for it in vis]
        sp = self._space()
        y = r.y()
        for row in flow_rows(sizes, r.width(), sp):
            h = max(sizes[i][1] for i in row)
            x = r.x()
            for i in row:
                w, ih = sizes[i]
                if apply:                                   # 줄 안 세로 가운데 (가로 한 줄 배치와 같게)
                    vis[i].setGeometry(QRect(QPoint(x, y + (h - ih) // 2), QSize(w, ih)))
                x += w + sp
            y += h + sp
        return (y - sp if vis else y) - rect.y() + m.bottom()
