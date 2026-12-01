"""Hiệu ứng rê chuột cho giao diện Qt, theo bộ hiệu ứng trong file mẫu (hieu_ung.html).

- A. Chuột lại gần (trong RADIUS px) thì nút/thẻ to dần, nhấc lên, bóng đậm dần; chuột nằm trên thì to nhất.
     Thẻ bên cạnh chỉ phồng nhẹ khi chuột đang nằm trên một thẻ/nút khác.
- B. Mọi nút và thẻ (khung) trong cửa sổ chính đều có hiệu ứng này (nút trong ô bảng và hộp thoại thì không).
- C. Thẻ chọn khách (nút "cust") nghiêng 3D nhẹ theo vị trí chuột.
- F. Dòng bảng đang rê chuột được tô sáng; hiệu ứng tự tắt khi Windows bật "giảm chuyển động" hoặc người dùng bấm tắt.

Cách làm: mỗi phần tử gần chuột được gắn tạm một QGraphicsEffect tự vẽ (LiftEffect) vẽ lại chính nó
to lên + bóng; hết gần thì gỡ hẳn để không tốn công vẽ. Vị trí/kích thước thật trong bố cục không đổi.
"""

import os
import sys

from PySide6.QtCore import QModelIndex, QObject, QPoint, QPointF, QRectF, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QTransform
from PySide6.QtWidgets import QAbstractItemView, QApplication, QFrame, QGraphicsEffect, QPushButton, QWidget
from shiboken6 import isValid

from . import theme

RADIUS = 130          # px: bắt đầu phóng to khi chuột cách mép bấy nhiêu
OUTSIDE_MAX = 0.8     # mức tối đa khi chuột còn ở ngoài phần tử (vào trong = 1)
NEIGHBOR = 0.35       # chuột đang nằm trên phần tử khác: phần tử bên cạnh chỉ giữ ngần này
MARGIN = 30           # chỗ chừa quanh phần tử cho bóng và phần phóng ra
MAX_CARD_AREA = 350_000  # thẻ lớn hơn (~600x580px) không phóng, tránh vẽ lại cả mảng lớn mỗi lần chuột nhúc nhích
SETTINGS = ("HongThien", "HaiQuan")
KEY = "hieu_ung"


def animations_allowed():
    """False khi người dùng tắt hoạt ảnh ở Windows ("giảm chuyển động") hoặc đặt HONGTHIEN_NO_FX=1."""
    if os.environ.get("HONGTHIEN_NO_FX"):
        return False
    if sys.platform.startswith("win"):
        try:
            import ctypes

            on = ctypes.c_int(1)
            SPI_GETCLIENTAREAANIMATION = 0x1042
            if ctypes.windll.user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(on), 0):
                return bool(on.value)
        except Exception:
            pass
    return True


def saved_on():
    try:
        return str(QSettings(*SETTINGS).value(KEY, "bat")) != "tat"
    except Exception:
        return True


def save_on(on):
    try:
        QSettings(*SETTINGS).setValue(KEY, "bat" if on else "tat")
    except Exception:
        pass


def _smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


class LiftEffect(QGraphicsEffect):
    """Vẽ lại phần tử to lên theo `p` (0..1), nhấc lên, kèm bóng; `tilt` = (rx, ry) độ nghiêng 3D."""

    def __init__(self, parent, kind):
        super().__init__(parent)
        self.kind = kind          # "btn" | "card" | "cust"
        self.p = 0.0
        self.tilt = (0.0, 0.0)
        self.radius = 12.0 if kind == "btn" else 18.0
        self.frac, self.cap, self.lift = (0.06, 10.0, 3.0) if kind == "btn" else (0.05, 12.0, 5.0)

    def boundingRectFor(self, rect):
        return rect.adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN)

    def set_state(self, p, tilt=(0.0, 0.0)):
        if abs(p - self.p) > 0.002 or tilt != self.tilt:
            self.p, self.tilt = p, tilt
            self.update()

    def draw(self, painter):
        off = QPoint()
        pix = self.sourcePixmap(Qt.LogicalCoordinates, off, QGraphicsEffect.NoPad)
        if pix.isNull():
            return
        size = pix.deviceIndependentSize()
        w, h = size.width(), size.height()
        p = self.p
        sx = 1 + min(self.frac * w, self.cap) * p / max(w, 1)
        sy = 1 + min(self.frac * h, self.cap) * p / max(h, 1)
        c = QPointF(off.x() + w / 2, off.y() + h / 2)
        lift = self.lift * p
        flat = QTransform()  # chỉ nhấc + phóng to: dùng cho bóng (bóng không nghiêng, cắt nền cũng chính xác hơn)
        flat.translate(c.x(), c.y() - lift)
        flat.scale(sx, sy)
        flat.translate(-c.x(), -c.y())
        t = QTransform()
        t.translate(c.x(), c.y() - lift)
        rx, ry = self.tilt
        if rx or ry:
            t.rotate(rx, Qt.XAxis)
            t.rotate(ry, Qt.YAxis)
        t.scale(sx, sy)
        t.translate(-c.x(), -c.y())

        painter.save()
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        if p > 0.01:
            painter.save()
            painter.setTransform(flat, True)
            self._shadow(painter, QRectF(off.x(), off.y(), w, h), p)
            painter.restore()
        painter.setTransform(t, True)
        painter.drawPixmap(off, pix)
        painter.restore()

    def _shadow(self, painter, r, p):
        tactile = theme.CURRENT == "tactile"
        layers = 14
        spread = (3 + 9 * p) / layers * (1.0 if self.kind == "btn" else 1.6)
        dy = 3 + 9 * p if self.kind != "btn" else 2 + 6 * p
        base = (0.10 + 0.20 * p) if not tactile else (0.16 + 0.26 * p)
        col = QColor(163, 177, 198) if tactile else QColor(0, 0, 0)
        painter.setPen(Qt.NoPen)
        painter.save()
        hole = QPainterPath()  # bóng chỉ vẽ ở NGOÀI thẻ, vì nền thẻ trong mờ sẽ để lộ bóng làm thẻ xám đi
        hole.addRect(r.adjusted(-200, -200, 200, 200))
        inner = QPainterPath()
        inner.addRoundedRect(r, self.radius, self.radius)
        painter.setClipPath(hole.subtracted(inner))
        for i in range(layers, 0, -1):
            a = base * (1 - i / (layers + 1)) ** 2 * (0.20 if tactile else 0.13)
            col.setAlphaF(max(0.0, min(1.0, a)))
            painter.setBrush(col)
            rr = r.adjusted(-i * spread, -i * spread + dy, i * spread, i * spread + dy)
            path = QPainterPath()
            path.addRoundedRect(rr, self.radius + i * spread * 0.6, self.radius + i * spread * 0.6)
            painter.drawPath(path)
        if tactile:  # kiểu Tactile: thêm vầng sáng ở góc trên-trái cho cảm giác nổi
            hi = QColor(255, 255, 255)
            for i in range(layers, 0, -1):
                hi.setAlphaF(max(0.0, min(1.0, 0.5 * (1 - i / (layers + 1)) ** 2 * 0.40 * p)))
                painter.setBrush(hi)
                rr = r.adjusted(-i * spread - 2 * p * 3, -i * spread - 2 * p * 3, i * spread - 2 * p * 3, i * spread - 2 * p * 3)
                path = QPainterPath()
                path.addRoundedRect(rr, self.radius + i * spread * 0.6, self.radius + i * spread * 0.6)
                painter.drawPath(path)
        painter.restore()


class _RowBand(QWidget):
    """Dải sáng đè lên dòng bảng đang rê chuột (trong suốt với chuột)."""

    def __init__(self, view):
        super().__init__(view.viewport())
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.alpha = 0.0
        self.hide()

    def paintEvent(self, _e):
        if self.alpha <= 0.01:
            return
        t = theme.tokens()
        col = QColor(t["accent"])
        col.setAlphaF(0.22 * self.alpha)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
        edge = QColor(t["accent"])
        edge.setAlphaF(0.35 * self.alpha)
        p.setBrush(edge)
        p.drawRoundedRect(QRectF(1, 5, 3, max(0, self.height() - 10)), 1.5, 1.5)


class HoverFx(QObject):
    """Gắn vào cửa sổ chính; tự tìm các nút/thẻ/bảng và cập nhật theo vị trí chuột."""

    def __init__(self, win, pos_fn=None):
        super().__init__(win)
        self.win = win
        self.pos_fn = pos_fn or QCursor.pos
        self.enabled = False
        self.targets = {}   # widget -> {"kind","p","fx"}
        self.tables = {}    # view -> {"band","row","alpha"}
        self._last = None
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.scan_timer = QTimer(self)
        self.scan_timer.setInterval(500)
        self.scan_timer.timeout.connect(self.scan)
        self.set_enabled(saved_on() and animations_allowed())

    # --- bật / tắt ---
    def set_enabled(self, on):
        on = bool(on) and animations_allowed()
        self.enabled = on
        if on:
            self.scan()
            self.timer.start()
            self.scan_timer.start()
        else:
            self.timer.stop()
            self.scan_timer.stop()
            self.reset()

    def reset(self):
        for w, st in list(self.targets.items()):
            self._drop_effect(w, st)
        self.targets.clear()
        for v, st in list(self.tables.items()):
            if isValid(st["band"]):
                st["band"].hide()
        self._last = None

    # --- tìm phần tử ---
    def scan(self):
        if not self.enabled or not isValid(self.win):
            return
        found = {}
        win = self.win
        for b in win.findChildren(QPushButton):
            if self._ok(b) and not isinstance(b.parent(), QAbstractItemView) and not self._in_view(b):
                found[b] = "cust" if b.objectName() == "cust" else "btn"
        for f in win.findChildren(QFrame):
            if f.objectName() in ("card", "textcard") and self._ok(f):
                found[f] = "card"
        for w in list(self.targets):
            if w not in found or not isValid(w):
                self._drop_effect(w, self.targets.pop(w))
        for w, kind in found.items():
            if w not in self.targets:
                self.targets[w] = {"kind": kind, "p": 0.0, "fx": None}
        for v in win.findChildren(QAbstractItemView):
            if v.objectName() == "nav" or v in self.tables:
                continue
            self.tables[v] = {"band": _RowBand(v), "row": -1, "alpha": 0.0}
        for v in list(self.tables):
            if not isValid(v):
                self.tables.pop(v)

    def _ok(self, w):
        return isValid(w) and w.window() is self.win and w.isVisible()

    @staticmethod
    def _in_view(w):
        p = w.parentWidget()
        while p is not None:
            if isinstance(p, QAbstractItemView):
                return True
            p = p.parentWidget()
        return False

    def _drop_effect(self, w, st):
        if isValid(w) and st.get("fx") is not None:
            w.setGraphicsEffect(None)
        st["fx"] = None
        st["p"] = 0.0

    # --- mỗi khung hình ---
    def tick(self):
        if not self.enabled or not isValid(self.win) or not self.win.isVisible():
            return
        pos = self.pos_fn()
        busy = any(st["p"] > 0.004 for st in self.targets.values()) or any(st["alpha"] > 0.01 for st in self.tables.values())
        if pos == self._last and not busy:
            return
        self._last = pos
        self.update(pos)

    def update(self, pos):
        """Tính p cho từng phần tử theo khoảng cách từ `pos` (toạ độ màn hình tới mép phần tử)."""
        measured = {}
        inside_any = False
        for w, st in list(self.targets.items()):
            if not isValid(w):
                self.targets.pop(w, None)
                continue
            if not w.isVisible():
                measured[w] = None
                continue
            r = QRectF(w.mapToGlobal(w.rect().topLeft()), w.size())
            fx = st["fx"]
            if fx is not None and st["p"] > 0:  # đo theo kích thước gốc, tránh rung do chính hiệu ứng
                pass
            dx = max(r.left() - pos.x(), 0, pos.x() - r.right())
            dy = max(r.top() - pos.y(), 0, pos.y() - r.bottom())
            d = (dx * dx + dy * dy) ** 0.5
            inside = d == 0
            if inside and st["kind"] != "card":
                inside_any = True
            elif inside and not inside_any and not self._child_button_under(w, pos):
                inside_any = True
            measured[w] = (d, inside, r)
        for w, st in list(self.targets.items()):
            m = measured.get(w)
            goal = 0.0
            tilt = (0.0, 0.0)
            if m:
                d, inside, r = m
                if st["kind"] == "card" and self._big(w):
                    goal = 0.0
                elif inside:
                    goal = 1.0
                    if st["kind"] == "cust" and r.width() > 0 and r.height() > 0:
                        nx = (pos.x() - r.left()) / r.width() - 0.5
                        ny = (pos.y() - r.top()) / r.height() - 0.5
                        tilt = (-ny * 2 * 5.0, nx * 2 * 6.0)
                elif d < RADIUS:
                    goal = _smooth(1 - d / RADIUS) * OUTSIDE_MAX
                    if inside_any:
                        goal *= NEIGHBOR
            st["p"] += (goal - st["p"]) * 0.3
            if abs(goal - st["p"]) < 0.01:
                st["p"] = goal
            if st["p"] > 0.004 and st["fx"] is None:
                st["fx"] = LiftEffect(w, st["kind"])
                w.setGraphicsEffect(st["fx"])
            if st["fx"] is not None:
                if st["p"] <= 0.004 and goal == 0:
                    self._drop_effect(w, st)
                else:
                    st["fx"].set_state(st["p"], tilt if st["kind"] == "cust" else (0.0, 0.0))
        self._tables(pos)

    def _big(self, w):
        return w.width() * w.height() > MAX_CARD_AREA

    @staticmethod
    def _child_button_under(card, pos):
        for b in card.findChildren(QPushButton):
            if b.isVisible() and QRectF(b.mapToGlobal(b.rect().topLeft()), b.size()).contains(QPointF(pos)):
                return True
        return False

    def _tables(self, pos):
        for v, st in list(self.tables.items()):
            if not isValid(v):
                self.tables.pop(v)
                continue
            band = st["band"]
            row = -1
            if v.isVisible():
                vp = v.viewport()
                lp = vp.mapFromGlobal(pos)
                if vp.rect().contains(lp):
                    idx = v.indexAt(lp)
                    row = idx.row() if idx.isValid() else -1
            rect = self._row_rect(v, idx, row) if row >= 0 else None
            if rect is None:
                row = -1
            if row >= 0:
                rect.setLeft(0)
                rect.setRight(v.viewport().width())
                if row != st["row"] and st["alpha"] < 0.3:
                    st["alpha"] = 0.0
                st["row"] = row
                band.setGeometry(rect)
                band.raise_()
                band.show()
                st["alpha"] += (1 - st["alpha"]) * 0.35
            else:
                st["alpha"] *= 0.7
                if st["alpha"] < 0.02:
                    st["alpha"] = 0.0
                    st["row"] = -1
                    band.hide()
            band.alpha = st["alpha"]
            if band.isVisible():
                band.update()

    @staticmethod
    def _row_rect(v, idx, row):
        """Khung cả dòng `row` của view. Với QListView (QAbstractListModel,
        QStringListModel...) PySide không cho gọi columnCount(): không tham số thì
        báo 'takes exactly one argument', có tham số thì 'private method' -> coi là 1 cột."""
        try:
            m = v.model()
            if m is None:
                return None
            parent = idx.parent() if idx is not None and idx.isValid() else QModelIndex()
            try:
                cols = m.columnCount(parent)
            except Exception:
                cols = 1
            first = v.visualRect(m.index(row, 0, parent))
            last = v.visualRect(m.index(row, max(0, cols - 1), parent))
            return first.united(last)
        except Exception:  # hiệu ứng không bao giờ được làm hỏng app
            return None

    def on_theme(self, _name=None):
        for st in self.tables.values():
            if isValid(st["band"]):
                st["band"].update()
