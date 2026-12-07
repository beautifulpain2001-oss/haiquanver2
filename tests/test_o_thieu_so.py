"""Bước ④: ô số nào (PXK, hóa đơn, tờ khai...) được chứng từ nào của khách in ra, để tô màu ô còn trống."""

import hongthien_desktop_app as app
from test_lot_service import form_of


def _docs(store, seed, customer):
    src = seed[customer]
    return app.lot_field_docs(store, app.lot_build_record(store, form_of(src), src["items"]))


def test_field_docs_follow_each_customers_documents(store, seed):
    kodi = _docs(store, seed, "kodi")
    assert "Invoice / Packing List" in kodi["pxk"]
    assert "Đề nghị thanh toán" in kodi["hd"]
    assert "Phiếu xuất kho" in kodi["xe"] and "Phiếu xuất kho" in kodi["driver"]
    tesa = _docs(store, seed, "tesa")
    assert "Phụ lục X" in tesa["hd"]  # Phụ lục X của Tesa ghi số hóa đơn
    assert tesa["tk_nhap"] == []  # chỉ Mẫu số 22 của Arizon dùng


def test_field_docs_does_not_write_files(store, seed, data_dir):
    before = sorted(p for p in data_dir.rglob("*"))
    _docs(store, seed, "kodi")
    assert sorted(p for p in data_dir.rglob("*")) == before


def test_lot_missing_fields_names_affected_documents(store, seed):
    from ui_qt.state import Lot
    lot = Lot(app, store)
    lot.reset("kodi")
    lot.items = [dict(x) for x in seed["kodi"]["items"]]
    lot.form.update(hd="", pxk="0000123")
    miss = lot.missing_fields()
    assert "Đề nghị thanh toán" in miss["hd"][1] and "pxk" not in miss
    _err, warns = lot.validate()
    assert any("số hóa đơn VAT" in w and "Đề nghị thanh toán" in w for w in warns)
    lot.form["hd"] = "0000456"
    assert "hd" not in lot.missing_fields()
