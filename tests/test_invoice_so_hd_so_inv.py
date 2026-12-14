"""Invoice (form chuẩn) của khách có công thức số Invoice `invNoGen` (VD Deli HD/BN: '{ddmmyyyy}-HD') ghi thêm
'HĐ:<số hóa đơn VAT>' cạnh số PXKKVCNB và dòng 'Số INV:<số invoice>' + ngày, như file mẫu invoice_deli_hd_00000383_14.12.xlsx.
Khách không đặt công thức thì Invoice giữ như cũ. Dữ liệu giả."""

import openpyxl
import pytest

import hongthien_desktop_app as app
import mau_rieng

FAKE = {"name": "CÔNG TY TNHH HAI NHÀ THỬ", "label": "HaiNha", "mst": "0100000088", "addr": "Lô Z, KCN Thử, Hải Phòng", "unit": "Chiếc",
        "tare": 1.0, "payDays": 30, "linePo": False, "poInDocs": False, "nameStyle": "ma_ten"}
ITEMS = [{"code": "340000001", "name": "340000001 Ống giấy thử 1250*76*3mm", "ten_hq": "Ống giấy thử 1250*76*3mm", "unit": "Chiếc",
          "price": 13944, "div": 5, "kg": 0.78, "hs": "48229090"}]


@pytest.fixture(autouse=True)
def restore_profiles():
    before = dict(app.PROFILES)
    yield
    app.PROFILES.clear()
    app.PROFILES.update(before)


def make_rec(store, key, prof, hd="00004442"):
    store.save_learned_customer(key, dict(prof), [dict(x) for x in ITEMS])
    it = ITEMS[0]
    items = [{"stt": 1, "po": "", "ma_sp": it["code"], "ten_sp": it["name"], "ten_hq": it["ten_hq"], "unit": "Chiếc", "qty": 4505, "price": 13944,
              "amount": 4505 * 13944, "div": 5, "kg": 0.78, "hs": "48229090", "tare": 1.0}]
    app.lot_recalc(items, key, "1")
    return app.lot_build_record(store, {"customer": key, "doc_date": "2026-12-14", "po": "HT20261201-HD", "po_date": "01/12/2026",
                                        "pxk": "00000383", "hd": hd, "tk": ""}, items)


def test_inv_no_gen_is_editable_customer_field():
    assert "invNoGen" in dict(app.CUSTOMER_FIELDS)


def test_invoice_no_from_formula():
    import datetime
    d = datetime.date(2026, 12, 14)
    assert app.invoice_no_text({"invNoGen": "{ddmmyyyy}-HD"}, d) == "14122026-HD"
    assert app.invoice_no_text({"invNoGen": "{ddmmyyyy}-BN"}, d) == "14122026-BN"
    assert app.invoice_no_text({"invNoGen": "INV{yyyymmdd}"}, d) == "INV20261214"
    assert app.invoice_no_text({}, d) == ""


@pytest.mark.parametrize("suffix", ["HD", "BN"])
def test_standard_invoice_has_hd_and_inv_like_sample(store, suffix):
    rec = make_rec(store, f"hainha_{suffix.lower()}", dict(FAKE, invNoGen="{ddmmyyyy}-" + suffix))
    ws = app.build_pkl_standard_sheet(openpyxl.Workbook(), rec)
    assert ws["E2"].value == "PXKKVCNB :00000383    HĐ:00004442"
    assert ws["I2"].value == "Ngày:14/12/2026"
    assert ws["E3"].value == f"Số INV:14122026-{suffix}"
    assert ws["I3"].value == "Ngày:14/12/2026"
    assert "E3:H3" in {str(r) for r in ws.merged_cells.ranges} and "I3:K3" in {str(r) for r in ws.merged_cells.ranges}


def test_hd_label_kept_when_vat_number_not_yet_known(store):
    rec = make_rec(store, "hainha_hd", dict(FAKE, invNoGen="{ddmmyyyy}-HD"), hd="")
    ws = app.build_pkl_standard_sheet(openpyxl.Workbook(), rec)
    assert ws["E2"].value == "PXKKVCNB :00000383    HĐ:"  # như mẫu: chưa có số hóa đơn thì để trống sau 'HĐ:'


def test_customer_without_formula_unchanged(store):
    rec = make_rec(store, "hainha_x", dict(FAKE))
    ws = app.build_pkl_standard_sheet(openpyxl.Workbook(), rec)
    assert ws["E2"].value == "PXKKVCNB :00000383"
    assert ws["E3"].value is None and ws["I3"].value is None


def test_custom_template_token_so_inv(store):
    rec = make_rec(store, "hainha_hd", dict(FAKE, invNoGen="{ddmmyyyy}-HD"))
    prof = app.PROFILES["hainha_hd"]
    consts = {"name": app.HT_NAME, "addr": app.ADDR_HT, "mst": app.MST_HT, "date": app._iso_to_date, "words": app.num_to_vn_words}
    vals = mau_rieng.batch_values(rec, prof, consts)
    assert vals["so_inv"] == "14122026-HD" and vals["so_hd"] == "00004442"
    assert "so_inv" in dict(mau_rieng.TOKENS)
