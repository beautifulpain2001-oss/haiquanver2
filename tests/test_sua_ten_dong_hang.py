"""Sửa TÊN một dòng hàng có mã ở máy A → danh mục khách đổi tên theo mã, máy B (cùng thư mục chung) tra mặt hàng thấy tên mới.
Trước đây chỉ dòng của lô đó đổi tên; kg/SL kiện thì đã đồng bộ. Dữ liệu giả."""
import pytest

import hongthien_desktop_app as app

FAKE = {"name": "CÔNG TY TNHH THỬ ĐỔI TÊN", "label": "DoiTen", "mst": "0100000088", "addr": "KCN Thử", "unit": "Chiếc"}
CODE, OLD, NEW = "2V01PRK000014", "Ống lõi giấy 77 x 2.3 x 1265mm", "Ống giấy trắng 77 x 2.3 x 1265mm"


@pytest.fixture(autouse=True)
def restore_profiles():
    before = dict(app.PROFILES)
    yield
    app.PROFILES.clear()
    app.PROFILES.update(before)


def _make(data_dir, tmp_path, name):
    s = app.DedicatedDataStore(base_dir=str(data_dir))
    s.config_file = str(tmp_path / f"config_{name}.json")
    return s


def _edit(store, name, base_name=OLD):
    base = {"ma_sp": CODE, "ten_sp": base_name, "qty": 2500, "div": 300, "kg": 0.607}
    vals = {"po": "20261117004", "ma_sp": CODE, "ten_sp": name, "unit": "Chiếc", "qty": "2500", "price": "10900", "div": "300", "kg": "0.607"}
    return app.lot_item_from_values(store, "doiten", vals, "1.0", base)


def test_edit_name_renames_catalog_and_other_machine_sees_it(data_dir, tmp_path):
    a = _make(data_dir, tmp_path, "a")
    a.chuyen_doi_thuc_hien()
    a.save_learned_customer("doiten", dict(FAKE), [{"code": CODE, "name": OLD, "unit": "Chiếc", "price": 12800, "div": 300, "kg": 0.696}])
    b = _make(data_dir, tmp_path, "b")
    assert [h["ten_sp"] for h in app.lot_search_items(b, "doiten", CODE)] == [OLD]
    _edit(a, NEW)
    assert [h["ten_sp"] for h in app.lot_search_items(a, "doiten", CODE)] == [NEW]
    assert b.sync()
    hits = app.lot_search_items(b, "doiten", CODE)
    assert [(h["ten_sp"], float(h["kg"])) for h in hits] == [(NEW, 0.607)]


def test_edit_without_name_change_or_without_code_keeps_catalog(store):
    store.save_learned_customer("doiten", dict(FAKE), [{"code": CODE, "name": OLD, "unit": "Chiếc", "price": 12800, "div": 300, "kg": 0.696}])
    _edit(store, OLD)
    assert store.custom_items["doiten"][0]["name"] == OLD
    vals = {"ma_sp": "", "ten_sp": NEW, "unit": "Chiếc", "qty": "1", "price": "0", "div": "300", "kg": "0.6"}
    app.lot_item_from_values(store, "doiten", vals, "1.0", {"ma_sp": "", "ten_sp": OLD})
    assert store.custom_items["doiten"][0]["name"] == OLD


def test_new_line_does_not_rename(store):
    store.save_learned_customer("doiten", dict(FAKE), [{"code": CODE, "name": OLD, "unit": "Chiếc", "price": 12800, "div": 300, "kg": 0.696}])
    vals = {"ma_sp": CODE, "ten_sp": NEW, "unit": "Chiếc", "qty": "1", "price": "0", "div": "300", "kg": "0.6"}
    app.lot_item_from_values(store, "doiten", vals, "1.0")
    assert store.custom_items["doiten"][0]["name"] == OLD
