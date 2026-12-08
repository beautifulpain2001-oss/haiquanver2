"""Bảng kg & kiện theo khách có cột "Tên Invoice & tờ khai HQ": hiện đúng tên đang dùng (Tesa theo bảng tên chuẩn), sửa được và lúc xuất tên sửa thắng."""

import pytest

import hongthien_desktop_app as app
import tesa_names

CODE = "39778-90019-00"


@pytest.fixture
def store(tmp_path):
    return app.DedicatedDataStore(base_dir=str(tmp_path / "d"))


def _row(store, key, code):
    return next(r for r in store.dinh_muc_rows(key) if r["code"] == code)


def test_tesa_hien_ten_hq_chuan_khac_ten_bkav(store):
    r = _row(store, "tesa", CODE)
    hq, hd = tesa_names.TESA_NAMES[CODE]
    assert r["ten_hq"] == hq and r["ten_hq"] != r["name"] and not r["ten_hq_rieng"]


def test_sua_ten_hq_luu_thang_khi_xuat_va_xoa_trong_thi_ve_mac_dinh(store, tmp_path):
    rows = store.dinh_muc_rows("tesa")
    moi = "Ống lõi giấy phi 33.2 x 2.65 x 19mm_Black (39778-90019-00), tên sửa tay"
    for r in rows:
        r["_orig"] = {"code": r["code"], "name": r["name"]}
        if r["code"] == CODE:
            r["ten_hq"] = moi
    res = store.set_dinh_muc("tesa", rows)
    assert res["sua"] == 1
    store2 = app.DedicatedDataStore(base_dir=str(tmp_path / "d"))  # lưu vào file, mở lại vẫn còn
    r = _row(store2, "tesa", CODE)
    assert r["ten_hq"] == moi and r["ten_hq_rieng"]
    items = [{"ma_sp": CODE, "ten_sp": "x", "ten_hq": ""}]
    app.lot_fix_code_names(store2, "tesa", items)  # đúng thứ tự lúc xuất: bảng tên chuẩn rồi tên riêng
    app.lot_apply_ten_khai_bao(store2, "tesa", items)
    assert items[0]["ten_hq"] == moi and items[0]["ten_sp"] == tesa_names.TESA_NAMES[CODE][1]
    rows = store2.dinh_muc_rows("tesa")
    for r in rows:
        r["_orig"] = {"code": r["code"], "name": r["name"]}
        if r["code"] == CODE:
            r["ten_hq"] = ""
    store2.set_dinh_muc("tesa", rows)
    r = _row(store2, "tesa", CODE)
    assert r["ten_hq"] == tesa_names.TESA_NAMES[CODE][0] and not r["ten_hq_rieng"]


def test_khong_sua_ten_hq_thi_khong_dung_ten_khai_bao_da_hoc(store):
    store.learn_ten_khai_bao("tesa", [({"ma_sp": CODE}, "Tên học từ tờ khai")])
    rows = store.dinh_muc_rows("tesa")
    assert _row(store, "tesa", CODE)["ten_hq"] == "Tên học từ tờ khai"
    for r in rows:
        r["_orig"] = {"code": r["code"], "name": r["name"]}
    assert store.set_dinh_muc("tesa", rows)["sua"] == 0
    assert store.ten_khai_bao_for("tesa", {"ma_sp": CODE}) == "Tên học từ tờ khai"


def test_bang_cu_khong_gui_ten_hq_van_luu_duoc(store):
    rows = [{k: v for k, v in r.items() if k not in ("ten_hq", "ten_hq_rieng")} for r in store.dinh_muc_rows("tesa")]
    for r in rows:
        r["_orig"] = {"code": r["code"], "name": r["name"]}
    assert store.set_dinh_muc("tesa", rows)["sua"] == 0


def test_hop_thoai_tesa_co_cot_ten_invoice_hq(qapp, store, monkeypatch):
    from ui_qt import widgets
    from ui_qt.dinh_muc import COLS, DinhMucDialog
    monkeypatch.setattr(widgets, "ask", lambda *a, **k: True)
    c = [f for f, _ in COLS].index("ten_hq")
    dlg = DinhMucDialog(app, store, "tesa")
    i = next(n for n, r in enumerate(dlg.rows) if r["code"] == CODE)
    assert dlg.table.item(i, c).text() == tesa_names.TESA_NAMES[CODE][0]
    dlg.table.item(i, c).setText("Tên Invoice mới")
    assert dlg.dirty and not dlg.rows[i]["khoa"]  # sửa tên không khóa số kg/kiện
    dlg.save()
    assert _row(store, "tesa", CODE)["ten_hq"] == "Tên Invoice mới"
    dlg.close()
