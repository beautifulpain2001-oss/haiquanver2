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
