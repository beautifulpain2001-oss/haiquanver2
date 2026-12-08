"""Hiệu ứng rê chuột (ui_qt/hover_fx.py): phóng to khi chuột lại gần, nghiêng thẻ khách, sáng dòng bảng, tắt được."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)  # thiếu libEGL... thì bỏ qua, không dừng cả bộ test

import hongthien_desktop_app as core  # noqa: E402
import ui_shots  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from ui_qt import hover_fx  # noqa: E402

pytestmark = pytest.mark.gui


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.delenv("HONGTHIEN_NO_FX", raising=False)
    monkeypatch.setattr(hover_fx, "saved_on", lambda: True)
    app = QApplication.instance() or QApplication([])
    store = core.DedicatedDataStore(base_dir=str(tmp_path / "DATA"))
    store.config_file = str(tmp_path / "cfg.json")
    w = ui_shots.make_window(core, store, app, (1366, 768))
    w.fx.timer.stop()  # tự điều khiển từng khung hình trong test
    w.fx.scan_timer.stop()
    w._pos = QPoint(-5000, -5000)
    w.fx.pos_fn = lambda: w._pos
    yield w, app
    w.close()


def _settle(w, app, n=30):
    for _ in range(n):
        w.fx.tick()
        app.processEvents()


def _cust(w):
    w.fx.scan()
    return next(x for x, st in w.fx.targets.items() if st["kind"] == "cust" and x.isVisible())


def test_cursor_far_means_no_effect(win):
    w, app = win
    c = _cust(w)
    _settle(w, app)
    assert w.fx.targets[c]["p"] == 0 and c.graphicsEffect() is None


def test_closer_cursor_zooms_more_and_inside_is_max(win):
    w, app = win
    c = _cust(w)
    below = lambda d: c.mapToGlobal(QPoint(c.width() // 2, c.height() + d))  # noqa: E731
    w._pos = below(110)
    _settle(w, app)
    far_p = w.fx.targets[c]["p"]
    w._pos = below(25)
    _settle(w, app)
    near_p = w.fx.targets[c]["p"]
    w._pos = c.mapToGlobal(QPoint(c.width() // 2, c.height() // 2))
    _settle(w, app)
    assert 0 < far_p < near_p < 1 and w.fx.targets[c]["p"] == pytest.approx(1.0, abs=0.02)
    assert c.graphicsEffect() is not None
    # Rời chuột: gỡ hẳn hiệu ứng
    w._pos = QPoint(-5000, -5000)
    _settle(w, app, 60)
    assert c.graphicsEffect() is None and w.fx.targets[c]["p"] == 0


def test_cust_tilts_with_cursor_position(win):
    w, app = win
    c = _cust(w)
    w._pos = c.mapToGlobal(QPoint(int(c.width() * 0.9), int(c.height() * 0.1)))
    _settle(w, app)
    rx, ry = c.graphicsEffect().tilt
    assert rx > 0 and ry > 0  # chuột ở góc trên-phải: nghiêng lên và sang phải


def test_buttons_do_not_change_layout_geometry(win):
    w, app = win
    c = _cust(w)
    before = c.geometry()
    w._pos = c.mapToGlobal(QPoint(c.width() // 2, c.height() // 2))
    _settle(w, app)
    assert c.geometry() == before  # chỉ vẽ to lên, không đẩy các ô khác


def test_off_switch_and_reduced_motion(win, monkeypatch):
    w, app = win
    c = _cust(w)
    w._pos = c.mapToGlobal(QPoint(10, 10))
    _settle(w, app)
    assert c.graphicsEffect() is not None
    w.fx.set_enabled(False)
    assert c.graphicsEffect() is None and not w.fx.targets
    monkeypatch.setenv("HONGTHIEN_NO_FX", "1")
    w.fx.set_enabled(True)
    assert w.fx.enabled is False  # máy bật giảm chuyển động / đặt HONGTHIEN_NO_FX thì không bật được


def test_table_row_highlight_follows_cursor(win):
    from PySide6.QtWidgets import QTableWidget, QTableWidgetItem

    w, app = win
    v = QTableWidget(4, 3, w.centralWidget())
    for r in range(4):
        for c in range(3):
            v.setItem(r, c, QTableWidgetItem(f"{r}-{c}"))
    v.setGeometry(300, 300, 500, 200)
    v.show()
    ui_shots.pump(app, 0.2)
    w.fx.scan()
    assert v in w.fx.tables
    rect = v.visualRect(v.model().index(1, 0))
    w._pos = v.viewport().mapToGlobal(rect.center())
    _settle(w, app)
    st = w.fx.tables[v]
    assert st["row"] == 1 and st["band"].isVisible() and st["alpha"] > 0.8
    assert st["band"].geometry().height() == rect.height()
    w._pos = QPoint(-5000, -5000)
    _settle(w, app, 40)
    assert not st["band"].isVisible()


def test_list_view_row_highlight_does_not_crash(win):
    """QListView + QAbstractListModel: columnCount() bắt buộc truyền parent.
    Trước đây gọi m.columnCount() không tham số -> hộp 'Phần mềm gặp lỗi' khi rê chuột lên danh sách."""
    from PySide6.QtCore import QStringListModel
    from PySide6.QtWidgets import QListView

    w, app = win
    v = QListView(w.centralWidget())
    v.setModel(QStringListModel(["a", "b", "c"], v))
    v.setGeometry(300, 300, 300, 200)
    v.show()
    ui_shots.pump(app, 0.2)
    w.fx.scan()
    assert v in w.fx.tables
    rect = v.visualRect(v.model().index(1, 0))
    w._pos = v.viewport().mapToGlobal(rect.center())
    _settle(w, app)
    st = w.fx.tables[v]
    assert st["row"] == 1 and st["band"].isVisible()
