"""PO Quang Ích: dòng hàng ghi đơn vị khác PCS (支, KG, M, cuộn...) vẫn phải đọc đủ (PO 20261204001)."""
import os

import hongthien_desktop_app as app

PO_PDF = os.path.join(os.path.dirname(__file__), "fixtures", "po_quangich_20261204001.pdf")


def test_po_quangich_doc_du_5_dong_ke_ca_don_vi_chu_han():
    rows = app.parse_pcs_note_rows(app.read_document_text(PO_PDF))
    assert [(r["code"], r["qty"], r["price"], r["ship"]) for r in rows] == [
        ("2V01PRB000002", 2500.0, 12800.0, "14/12/2026"),
        ("2V01PRB000012", 2500.0, 12300.0, "21/12/2026"),  # đơn vị 支, giá dính liền thành tiền
        ("2V01PRB000012", 2100.0, 12300.0, "08/12/2026"),
        ("2V01PRJ000002", 1320.0, 12800.0, "16/12/2026"),
        ("2V01PRK000014", 2500.0, 10900.0, "16/12/2026"),
    ]
    assert sum(r["qty"] for r in rows) == 10920  # khớp dòng TOTAL của PO
    assert round(sum(r["qty"] * r["price"] for r in rows)) == 132726000


def test_don_vi_bat_ky_kg_m_cuon():
    text = ("1  2V01PRK000020   Ống giấy 空白管125.5 KG   3,137,500.00  10/12/202625,000.0000\n"
            "2  2V01PRK000021   Ống giấy 空白管300 M   900,000.00  11/12/20263,000.0000\n"
            "3  2V01PRK000022   Ống giấy 空白管40cuộn50,000.00002,000,000.00  12/12/2026\n"
            "4  2V01PRK000023   Ống giấy 空白管60 根 600,000.00 13/12/202610,000.0000\n")
    rows = app.parse_pcs_note_rows(text)
    assert [(r["code"], r["qty"], r["price"], r["ship"], r["unit"]) for r in rows] == [
        ("2V01PRK000020", 125.5, 25000.0, "10/12/2026", "KG"),
        ("2V01PRK000021", 300.0, 3000.0, "11/12/2026", "M"),
        ("2V01PRK000022", 40.0, 50000.0, "12/12/2026", "cuộn"),
        ("2V01PRK000023", 60.0, 10000.0, "13/12/2026", "根"),
    ]
