"""Bảng Kg & kiện: danh mục khách có 2 dòng cùng mã (Able 38*5*315*150g ở dòng 1 và dòng 19, kg khác nhau) — báo rõ, cho gộp. Dữ liệu giả."""

import pytest

import hongthien_desktop_app as app

ABLE = {"name": "CÔNG TY TNHH ABLE GIẢ", "label": "Able", "mst": "0100000000", "addr": "Hà Nội", "unit": "Chiếc"}
N150 = "Ống giấy phi 38 x 5 x 315mm x150g in"
N170 = "Ống giấy phi 38 x 5 x 315mm x170g in"


@pytest.fixture(autouse=True)
def restore_profiles():
    before = dict(app.PROFILES)
    yield
    app.PROFILES.clear()
    app.PROFILES.update(before)


def seed_able_trung(store, kg2=0.2, name2="Ống giấy phi 38 x 5 x 315mm x150g không in"):
    """Danh mục Able như máy Huy: dòng đầu 38*5*315*150g kg 0.15, dòng cuối (thứ 3) cùng mã nhưng kg khác."""
    store.save_learned_customer("able", dict(ABLE), [{"name": N150, "code": "38*5*315*150g", "price": 2807, "div": 84, "kg": 0.15},
                                                     {"name": N170, "code": "38*5*315*170g", "price": 2900, "div": 84, "kg": 0.17}])
    store.custom_items["able"].append({"name": name2, "code": "38*5*315*150g", "price": 2807, "div": 84, "kg": kg2, "unit": "Chiếc"})
    store.save_catalog()


def rows_of(store):
    return [dict(r, _orig={"code": r["code"], "name": r["name"]}) for r in store.dinh_muc_rows("able")]


def test_bang_bao_dong_trung_ma_khi_mo(store):
    seed_able_trung(store)
    rows = store.dinh_muc_rows("able")
    assert [r.get("trung") for r in rows] == [[1, 3], None, [1, 3]]
    assert app.dinh_muc_trung_ma(rows) == [("38*5*315*150g", [1, 3])]


def test_loi_luu_noi_ro_dong_nao_va_kg_khac(store):
    seed_able_trung(store)
    with pytest.raises(app.DinhMucTrungMa) as e:
        store.set_dinh_muc("able", rows_of(store))
    msg = str(e.value)
    assert "38*5*315*150g" in msg and "dòng 1" in msg and "dòng 3" in msg
    assert "0.15" in msg and "0.2" in msg
    assert e.value.code == "38*5*315*150g" and e.value.lines == [1, 3] and e.value.keep == 1


def test_giu_dong_da_khoa_khi_goi_y_gop(store):
    seed_able_trung(store)
    rows = rows_of(store)
    rows[2]["khoa"] = True  # dòng 3 sửa tay (khóa) -> giữ dòng 3
    with pytest.raises(app.DinhMucTrungMa) as e:
        store.set_dinh_muc("able", rows)
    assert e.value.keep == 3


def test_gop_dong_trung_roi_luu(store):
    seed_able_trung(store)
    rows = rows_of(store)
    with pytest.raises(app.DinhMucTrungMa) as e:
        store.set_dinh_muc("able", rows)
    rows = app.dinh_muc_gop_trung(rows, e.value)
    assert [(r["code"], r["kg"]) for r in rows] == [("38*5*315*150g", 0.15), ("38*5*315*170g", 0.17)]
    res = store.set_dinh_muc("able", rows)
    assert res["xoa"] == 1
    assert [(it["code"], it["kg"]) for it in store.custom_items["able"]] == [("38*5*315*150g", 0.15), ("38*5*315*170g", 0.17)]
    s2 = app.DedicatedDataStore(base_dir=store.base_dir)
    assert [it["code"] for it in s2.custom_items["able"]] == ["38*5*315*150g", "38*5*315*170g"]


def test_dong_trung_giong_het_tu_gop_khong_hoi(store):
    """Hai dòng cùng mã, cùng tên, cùng số: chỉ là bản lặp, lưu được ngay (bỏ bản lặp)."""
    seed_able_trung(store, kg2=0.15, name2=N150)
    res = store.set_dinh_muc("able", rows_of(store))
    assert res["xoa"] == 1
    assert [it["code"] for it in store.custom_items["able"]] == ["38*5*315*150g", "38*5*315*170g"]


def test_bien_the_ko_in_khong_tinh_la_trung(store):
    seed_able_trung(store)
    store.custom_items["able"].pop()
    store.custom_items["able"].append({"name": "Ống giấy phi 38 x 5 x 315mm x150g", "code": "38*5*315*150g-ko-in", "div": 84, "kg": 0.15})
    rows = rows_of(store)
    assert not app.dinh_muc_trung_ma(rows)
    store.set_dinh_muc("able", rows)
    assert len(store.custom_items["able"]) == 3


def test_nap_invoice_khong_them_dong_trung_ma(store):
    seed_able_trung(store)
    store.custom_items["able"].pop()
    rows = rows_of(store)
    inv = {"38*5*315*150g": {"code": "38*5*315*150g", "name": N150, "unit": "", "div": 84, "kg": 0.15},
           "ten:" + app.clean_str(N150): {"code": "", "name": N150, "unit": "", "div": 84, "kg": 0.15}}
    res = app.dinh_muc_ap_invoice(rows, inv)
    assert len(rows) == 2 and not res["them"]


def test_hop_thoai_hoi_gop_roi_luu(qapp, store, monkeypatch):
    from ui_qt import widgets
    from ui_qt.dinh_muc import DinhMucDialog
    hoi = []
    monkeypatch.setattr(widgets, "ask", lambda _p, _t, text: hoi.append(text) or True)
    monkeypatch.setattr(widgets, "warn", lambda *a, **k: pytest.fail("không được chỉ báo lỗi"))
    seed_able_trung(store)
    dlg = DinhMucDialog(app, store, "able")
    assert "38*5*315*150g" in dlg.msg.text() and "dòng 1" in dlg.msg.text() and "dòng 3" in dlg.msg.text()
    dlg.save()
    assert hoi and "dòng 1" in hoi[0] and "dòng 3" in hoi[0]
    assert [(it["code"], it["kg"]) for it in store.custom_items["able"]] == [("38*5*315*150g", 0.15), ("38*5*315*170g", 0.17)]
    assert not dlg.dirty and dlg.table.rowCount() == 2
    dlg.close()


def test_ra_soat_tat_ca_khach(store):
    seed_able_trung(store)
    store.custom_items["able"].append({"name": "x", "code": "38*5*315*170g-ko-in", "div": 1, "kg": 1})
    store.custom_items["able"].append({"name": "y", "code": "38*5*315*150G", "div": 1, "kg": 1})  # hoa/thường = trùng
    kq = app.dinh_muc_ra_soat(store)
    assert any(k == "able" and len(l) >= 2 for k, _m, l, _d, _b in kq)
    assert any(b and any("ko" in c for c in b) for *_x, b in kq)
