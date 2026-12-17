"""PO scan dạng bảng có kẻ ô và dòng tiêu đề cột (kiểu Korg, cờ hồ sơ `poGrid: "tieu_de"`):
- tìm cột theo chữ ở dòng tiêu đề (Code / Q'ty / Unit Price / Amount...), OCR từng ô, nhận mặt hàng theo mã của khách;
- số PO giữ nguyên dấu cách như trên PO ('KVN-123456-HT01 RE'), ngày PO lấy sau nhãn 'Date' (không lấy ngày ban hành biểu mẫu);
- ô tên hàng Invoice có thể tách 2 dòng: model của khách ở dòng trên, tên tiếng Việt ở dòng dưới ({{ten_xuong_dong}}).

Toàn bộ dữ liệu ở đây là DỮ LIỆU GIẢ (tên công ty, MST, mã hàng, giá, số PO đều bịa).
"""

import openpyxl
import pytest

import hongthien_desktop_app as app
import mau_rieng
import po_scan

FAKE = {
    "name": "CÔNG TY TNHH BẢNG KẺ MẪU THỬ", "label": "BangKe", "mst": "0200000099", "addr": "Lô Q, KCN Mẫu, Phường Thử, Thành phố Hải Phòng, Việt Nam",
    "unit": "Chiếc", "tare": 1.0, "docSet": "chuan", "linePo": False, "poInDocs": False, "pxkPo": False, "pickItems": True,
    "poGrid": "tieu_de", "po_pattern": r"(?<![A-Za-z0-9])KVN\-\d{6}\-HT\d{2}(?:\s?RE)?(?![A-Za-z0-9])", "veViec": "Bán hàng",
}
ITEMS = [
    {"code": "800000002", "name": "16707 DUCT T42183-2 Ống lõi giấy phi 61x65x75mm", "unit": "Chiếc", "price": 2800, "div": 300, "kg": 0.024, "hs": "48229090", "tare": 1.0},
    {"code": "800000001", "name": "16706 DUCT T42183-1 Ống lõi giấy phi 72 x 2 x 150mm", "unit": "Chiếc", "price": 6600, "div": 150, "kg": 0.055, "hs": "48229090", "tare": 1.0},
]


@pytest.fixture(autouse=True)
def restore_profiles():
    before = dict(app.PROFILES)
    yield
    app.PROFILES.clear()
    app.PROFILES.update(before)


@pytest.fixture
def cust(store):
    return store.save_learned_customer("bangke", dict(FAKE), [dict(x) for x in ITEMS])


def make_grid_po(path):
    """PO scan giả: phần đầu có ngày ban hành biểu mẫu (BH) trước ngày PO, bảng kẻ ô 10 cột có dòng tiêu đề, 2 dòng hàng, dòng Total."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
    img = Image.new("RGB", (1654, 2339), "white")
    d = ImageDraw.Draw(img)
    for i, line in enumerate(["PL:03/QT.PU.01  BH:12/03/2024", "Purchase Order", "PO No: KVN-123456-HT01 RE", "Date: 04/2/2026",
                              "Delivery Date: 10/02/2026"]):
        d.text((150, 150 + i * 50), line, fill="black", font=font)
    xs = [120, 180, 330, 440, 600, 1000, 1110, 1190, 1350, 1530, 1600]
    ys = [500, 580, 660, 740, 800]
    for y in ys:
        d.line((xs[0], y, xs[-1], y), fill="black", width=3)
    for x in xs:
        d.line((x, ys[0], x, ys[-1]), fill="black", width=3)
    rows = [["No.", "Code", "KM", "PO/No", "Description", "Q'ty", "Unit", "Unit Price", "Amount", ""],
            ["1", "800000002", "KM-81", "2600000122", "16707 DUCT T42183-2", "6,000", "PCS", "2,800.00", "16,800,000", ""],
            ["2", "800000001", "KM-81", "2600000123", "16706 DUCT T42183-1", "3,000", "PCS", "6,600.00", "19,800,000", ""],
            ["", "", "", "Total", "", "9,000", "", "", "36,600,000", ""]]
    small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 22)
    for r, cells in enumerate(rows):
        for c, t in enumerate(cells):
            d.text((xs[c] + 8, ys[r] + 25), t, fill="black", font=small)
    img.save(path, "PDF", resolution=200)


def test_amount_parse_keeps_thousand_separators_and_drops_decimals():
    assert po_scan.parse_amount("2,800.00") == 2800
    assert po_scan.parse_amount("16,800,000") == 16800000
    assert po_scan.parse_amount("6,000") == 6000
    assert po_scan.parse_amount("3.000,00") == 3000
    assert po_scan.parse_amount("") == 0


def test_po_date_after_date_label_not_form_issue_date():
    txt = "PL:03/QT.PU.01 BH:12/03/2024\nPO No: KVN-123456-HT01 RE\nDate: 04/2/2026\nDelivery Date: 10/02/2026"
    assert po_scan.labelled_po_date(txt) == "04/02/2026"
    assert po_scan.labelled_po_date("không có ngày") == ""


def test_ten_xuong_dong_token():
    vals = mau_rieng.item_values({"items": [{"ma_sp": "800000002", "ten_sp": ITEMS[0]["name"], "qty": 1, "price": 1},
                                            {"ma_sp": "X", "ten_sp": "Ống giấy phi 76 x 7 x 270mm", "qty": 1, "price": 1}]})
    assert vals[0]["ten_xuong_dong"] == "16707 DUCT T42183-2\nỐng lõi giấy phi 61x65x75mm"
    assert vals[1]["ten_xuong_dong"] == "Ống giấy phi 76 x 7 x 270mm"  # không có model đứng trước: giữ nguyên


@pytest.mark.skipif(not app.ocr_available(), reason="cần Tesseract OCR")
def test_load_grid_po_scan(store, cust, tmp_path):
    f = tmp_path / "po.pdf"
    make_grid_po(str(f))
    res = app.lot_load_po(store, str(f), cust, "1.0")
    assert res["ok"], res["msg"]
    assert res["po"] == "KVN-123456-HT01 RE" and res["po_date"] == "04/02/2026"
    got = [(it["ma_sp"], it["qty"], it["price"], it["kien"], it["net"], it["gross"], it["read"]) for it in res["items"]]
    assert got == [("800000002", 6000, 2800, 20, 144.0, 145.0, "ok"), ("800000001", 3000, 6600, 20, 165.0, 166.0, "ok")]
    assert "khớp" in res["msg"]


def test_bkav_name_and_ve_viec(store, cust):
    items = app.lot_pick_items(store, cust, [("800000002", "6000", "2800"), ("800000001", "3000", "6600")], "KVN-123456-HT01 RE")
    rec = app.lot_build_record(store, {"customer": cust, "doc_date": "2026-02-11", "po": "KVN-123456-HT01 RE", "pxk": "00000048", "ldd": "01",
                                       "xe": "99C-000.00", "driver": "Lái Xe Thử"}, items)
    wb = openpyxl.Workbook()
    vat = app.build_vat_bkav_sheet(wb, rec)
    pxk = app.build_pxk_bkav_sheet(wb, rec)
    assert (vat["C6"].value, vat["D6"].value, vat["F6"].value, vat["H6"].value) == (ITEMS[0]["name"], "", 6000, 16800000)
    assert (pxk["E3"].value, pxk["D3"].value, pxk["P3"].value) == (ITEMS[0]["name"], "", "Bán hàng " + FAKE["name"])
