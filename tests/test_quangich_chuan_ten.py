"""Quang Ích: so tên khách bỏ dấu (Ngọc Hà không lẫn Quang Ích) và file chuẩn ghi_de_ten sửa tên, SL/kiện, kg, mở khóa. Dữ liệu giả."""

import pytest

import hongthien_desktop_app as app

QI = {"name": "CÔNG TY TNHH CÔNG NGHIỆP BAO BÌ QUANG ÍCH VIỆT NAM", "label": "Quang Ích", "mst": "0202266122", "addr": "Hải Phòng", "unit": "Chiếc"}


@pytest.fixture(autouse=True)
def restore_profiles():
    before = dict(app.PROFILES)
    yield
    app.PROFILES.clear()
    app.PROFILES.update(before)


def test_khach_match_ignores_accents_not_substring_of_other_customer():
    assert not app.DedicatedDataStore._khach_match(QI, "Ngọc Hà")
    assert not app.DedicatedDataStore._khach_match(QI, "CÔNG TY CỔ PHẦN THƯƠNG MẠI VÀ DỊCH VỤ NGỌC HÀ")
    for n in ("Quang Ích", "QUANG ÍCH", "quang ich", QI["name"]):
        assert app.DedicatedDataStore._khach_match(QI, n)


def test_ghi_de_ten_fixes_name_div_kg_and_unlocks(store):
    items = [{"name": "Ống lõi giấy 77 x 2.3 x 1265mm", "code": "A1", "price": 0, "div": 10, "kg": 0.607, "unit": "Chiếc", "khoa": True},
             {"name": "Ống giữ nguyên", "code": "A2", "price": 0, "div": 300, "kg": 0.5, "unit": "Chiếc"}]
    store.save_learned_customer("qi9", dict(QI), items)
    store.remember_item_norm("Ống lõi giấy 77 x 2.3 x 1265mm", 10, 0.607, "", code="A1", customer="qi9")
    cm = {"khach": "Quang Ích", "ghi_de_ten": True, "ma": {"A1": {"name": "Ống giấy trắng 77 x 2.3 x 1265mm", "unit": "Chiếc", "div": 300, "kg": 0.696, "price": 12800}}}
    res = store.import_learned({"version": "hongthien-hoc-v1", "cap_nhat_ma": cm})
    assert res["ma_doi_ten"] == 1
    a1 = next(x for x in store.custom_items["qi9"] if x["code"] == "A1")
    assert (a1["name"], a1["div"], a1["kg"], a1["price"]) == ("Ống giấy trắng 77 x 2.3 x 1265mm", 300, 0.696, 12800) and not a1.get("khoa")
    assert a1["ten_hq"] == a1["name"]
    assert "Ống lõi giấy 77 x 2.3 x 1265mm" not in store.item_mem
    assert store.dinh_muc_rows("qi9")[0]["div"] == 300
    assert next(x for x in store.custom_items["qi9"] if x["code"] == "A2")["name"] == "Ống giữ nguyên"


def test_without_ghi_de_ten_keeps_name(store):
    store.save_learned_customer("qi8", dict(QI), [{"name": "Tên cũ", "code": "B1", "price": 0, "div": 10, "kg": 1, "unit": "Chiếc"}])
    store.import_learned({"version": "hongthien-hoc-v1", "cap_nhat_ma": {"khach": "Quang Ích", "ma": {"B1": {"name": "Tên mới", "div": 300, "kg": 1}}}})
    it = store.custom_items["qi8"][0]
    assert it["name"] == "Tên cũ" and it["div"] == 300
