"""Học khách từ file mẫu nhiều sheet: sheet BBGH ghi nhầm MST công ty khác (Sunlu: 2300245910) thì không lấy bừa, báo cho người dùng."""
import hongthien_desktop_app as app
from openpyxl import Workbook


def _book(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "BBGH"
    ws["A1"] = "BÊN A (Bên nhận hàng)        : CÔNG TY TNHH THỬ MST"
    ws["A2"] = " Địa chỉ  :Lô 1, KCN Thử, Việt Nam"
    ws["A3"] = " Mã số thuế :    2300245910    "  # số nhầm của mẫu
    ws2 = wb.create_sheet("bdc")
    ws2["A1"] = "Bên mua: CÔNG TY TNHH THỬ MST"
    ws2["A2"] = "MST: 0801419071 "
    ws2["A3"] = "MST 税号：2300723980"  # MST Hồng Thiên: bỏ qua
    ws3 = wb.create_sheet("hd")
    ws3["A1"] = "Mã số thuế: 0801419071"
    wb.save(path)


def test_conflicting_mst_warns_and_prefers_majority(tmp_path):
    p = tmp_path / "mau.xlsx"
    _book(p)
    res = app.learn_from_invoice_excel(str(p))
    assert res["profile"]["mst"] == "0801419071"
    d = app.learn_customer_from_documents([str(p)])
    assert any("2300245910" in e and "0801419071" in e for e in d["errors"])
