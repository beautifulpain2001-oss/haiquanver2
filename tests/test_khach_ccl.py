"""Khách chỉ có PO scan, đơn giá cố định (kiểu CCL): ô SL trên PO scan đọc hỏng thì SL = thành tiền / đơn giá đã học.

Toàn bộ dữ liệu ở đây là DỮ LIỆU GIẢ (tên công ty, MST, mã hàng, giá, số PO đều bịa).
"""

import pytest

import hongthien_desktop_app as app

ITEMS = [
    {"code": "A001", "name": "Ống lõi giấy 76 x 3 x 1000mm", "unit": "chiếc", "price": 12474, "div": 10, "kg": 0.625, "hs": "48229090"},
    {"code": "A002", "name": "Ống lõi giấy 76 x 5 x 1000mm", "unit": "chiếc", "price": 19425, "div": 10, "kg": 0.9, "hs": "48229090"},
]

# OCR thật của PO kiểu này: cột SL của dòng 2 bị đọc '10' thay vì '100', ĐVT 'Pcs' đọc 'Pes'
PO_TEXT = """PURCHASE ORDER
PO No VN2699001
Description
| _ 1000 Pes 1,000 Pcs 12,474 12,474,000
[_ 10 Pes | l0} Pes 19,425 1,942,500
1,100
Sub Total 14,416,500
Total 14,416,500
"""


def test_qty_from_amount_when_qty_cell_misread():
    rows = app.parse_few_items_po(PO_TEXT, ITEMS, "VN2699001")
    assert [(r["code"], r["qty"], r["price"]) for r in rows] == [("A001", 1000, 12474), ("A002", 100, 19425)]
    assert rows[0]["read"] == "ok" and rows[1]["read"] == "suy_ra"
    assert "thành tiền" in rows[1]["read_note"]


def test_pes_counts_as_unit_word():
    rows = app.parse_few_items_po("1,000 Pes 12,474 12,474,000", ITEMS, "")
    assert [(r["code"], r["qty"]) for r in rows] == [("A001", 1000)]


def test_clean_po_not_changed():
    text = "1,000 Pcs 12,474 12,474,000\n100 Pcs 19,425 1,942,500"
    rows = app.parse_few_items_po(text, ITEMS, "")
    assert [(r["qty"], r["read"]) for r in rows] == [(1000, "ok"), (100, "ok")]


# ---- dòng 'Số ĐĐH' của form: mỗi PO của lô một dòng ({{so_po_dong}} / {{ngay_po_dong}})
def _po_form():
    import io

    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"], ws["I2"], ws["L2"] = "CÔNG TY BÁN", "Số ĐĐH: {{so_po_dong}}", "Ngày :{{ngay_po_dong}}"
    ws["A3"] = "Địa chỉ bên bán"
    ws["B5"], ws["I5"] = "{{ten}}", "{{sl}}"
    ws["I6"] = "=SUM(I5:I5)"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _fill(rec):
    import io

    import openpyxl

    import mau_rieng
    consts = {"name": "HT", "addr": "Đ/c", "mst": "1", "date": app._iso_to_date, "words": lambda n: str(n)}
    out, unknown = mau_rieng.fill_xlsx(_po_form(), mau_rieng.batch_values(rec, {}, consts), mau_rieng.item_values(rec))
    assert unknown == []
    return openpyxl.load_workbook(io.BytesIO(out)).active


def _it(po, name):
    return {"ma_sp": name, "ten_sp": name, "qty": 10, "price": 1, "kg": 1, "net": 10.0, "gross": 11.0, "div": 10, "kien": 1, "po": po}


def test_one_po_one_dau_dong():
    ws = _fill({"docDate": "2026-12-03", "poNumber": "VN2611149", "poDate": "26/11/2026", "items": [_it("VN2611149", "A")]})
    assert (ws["I2"].value, ws["L2"].value) == ("Số ĐĐH: VN2611149", "Ngày :26/11/2026")
    assert ws["A3"].value == "Địa chỉ bên bán" and ws["B5"].value == "A"  # không thêm dòng


def test_two_po_two_dau_dong_each_with_own_date():
    ws = _fill({"docDate": "2026-12-03", "poNumber": "VN2611149 + VN2609159", "items": [_it("VN2611149", "A"), _it("VN2609159", "B")],
                "poDates": {"VN2611149": "26/11/2026", "VN2609159": "25/09/2026"}})
    assert [(ws[f"I{r}"].value, ws[f"L{r}"].value) for r in (2, 3)] == [("Số ĐĐH: VN2611149", "Ngày :26/11/2026"), ("Số ĐĐH: VN2609159", "Ngày :25/09/2026")]
    assert ws["A1"].value == "CÔNG TY BÁN" and ws["A3"].value is None and ws["A4"].value == "Địa chỉ bên bán"  # chữ cố định không lặp lại
    assert ws["B6"].value == "A" and ws["B7"].value == "B" and ws["I8"].value == "=SUM(I6:I7)"  # dòng hàng và công thức tổng dời theo
