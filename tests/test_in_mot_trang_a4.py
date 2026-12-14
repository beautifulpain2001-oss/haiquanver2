"""Invoice và Báo giá của khách in MỘT trang A4 khổ dọc (kiểu Anyone, cờ `motTrangA4` hoặc MST Anyone):
- File Excel điền từ form (Invoice thay thế, mẫu riêng Báo giá): A4, portrait, fitToPage 1 x 1 trang, dù số dòng hàng thay đổi.
- Vùng in kết thúc ở dòng cuối có chữ (không kéo theo hàng chục dòng trống), lề không bằng 0, căn giữa ngang.
- Mẫu cũ bị ẩn nhầm dòng có chữ (Báo giá Anyone ẩn dòng Tổng cộng / VAT / Tổng thanh toán / ghi chú): hiện lại.
- Khách khác giữ nguyên cách đặt trang in cũ.

Toàn bộ dữ liệu ở đây là DỮ LIỆU GIẢ (tên công ty, MST, mã hàng, giá đều bịa).
"""

import io

import openpyxl
import pytest

import hongthien_desktop_app as app

FAKE = {
    "name": "CÔNG TY TNHH MỘT TRANG GIẢ", "label": "MotTrang", "mst": "0100000088", "addr": "Lô Z, KCN Mẫu, Tỉnh Bắc Ninh, Việt Nam",
    "unit": "Chiếc", "tare": 1.0, "payDays": 30, "fixedItem": "100x10x900", "poGen": "MT-{yyyymmdd}-{nnn}", "linePo": True, "poInDocs": True,
    "noErp": True, "motTrangA4": True,
}
ITEM = {"code": "100x10x900", "name": "Ống lõi giấy phi 100 x 10 x 900mm", "unit": "Chiếc", "price": 200000, "div": 10, "kg": 5.55, "hs": "48229090", "tare": 1.0}


@pytest.fixture(autouse=True)
def restore_profiles():
    before = dict(app.PROFILES)
    yield
    app.PROFILES.clear()
    app.PROFILES.update(before)


def bao_gia_form():
    """Giống mẫu Báo giá Anyone: bảng rộng (> 100 ký tự cột, trước đây bị in ngang), dòng 11-17 có chữ nhưng bị ẩn, vùng in tới dòng 28,
    lề phải 0."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BaoGia"
    for col, w in zip("ABCDEFGH", (4.78, 32.33, 10.22, 8.11, 10.66, 16.33, 8.78, 12.11)):
        ws.column_dimensions[col].width = w
    ws["A3"] = "BÁO GIÁ KHÁCH HÀNG"
    ws["H8"].font = openpyxl.styles.Font(bold=True)  # ô trống có định dạng ở cột H (như mẫu thật): bảng rộng > 100
    ws["A4"] = "Số: {{mm}}{{yy}}AVI"
    ws["A5"] = "Kính gửi: {{khach_ten}}"
    for c, v in zip("ABCDEF", ("STT", "Tên Hàng", "ĐVT", "Số Lượng", "Đơn Giá", "Thành Tiền")):
        ws[f"{c}9"] = v
    for c, v in zip("ABCDEF", ("{{stt}}", "{{ten}}", "ống", "{{sl}}", "{{gia}}", "=E10*D10")):
        ws[f"{c}10"] = v
    ws["B11"], ws["F11"] = "Tổng cộng", "=SUM(F10:F10)"
    ws["B12"], ws["F12"] = "VAT  0 %", 0
    ws["B13"], ws["F13"] = "Tổng Thanh Toán", "=+F11+F12"
    ws["A14"] = "- Đơn giá trên chưa bao gồm VAT"
    ws["A15"] = "- Vận chuyển : thỏa thuận"
    ws["A16"] = "- Thời hạn thanh toán 30 ngày"
    ws["A17"] = "Thời gian giao hàng 6-7 ngày"
    ws["A18"] = "Báo giá có hiệu lực kể từ ngày giao hàng"
    ws["D20"] = "Bắc Ninh, Ngày {{dd}} Tháng {{mm}} Năm {{yyyy}}"
    ws["B21"], ws["D21"] = "Xác nhận của Quý Công Ty", "Người báo giá"
    for r in range(11, 18):
        ws.row_dimensions[r].hidden = True  # lỗi mẫu cũ: dòng có chữ bị ẩn
        ws.row_dimensions[r].height = 30
    for r in range(22, 32):
        ws.row_dimensions[r].height = 24.95
    ws.print_area = "A1:F28"
    ws.page_setup.orientation, ws.page_setup.paperSize, ws.page_setup.scale = "portrait", 9, 85
    ws.page_margins.left, ws.page_margins.right = 0.73, 0
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def invoice_form():
    """Invoice rộng 13 cột, vùng in A1:M42 dù chữ chỉ tới dòng 20 (giống form PK_IV của Anyone)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Invoice"
    for i in range(1, 14):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 12
    ws["A1"] = "HÓA ĐƠN THƯƠNG MẠI - BẢNG KÊ CHI TIẾT"
    ws["A3"] = "{{khach_ten}}"
    for c, v in zip("ABCDEF", ("{{stt}}", "{{ten}}", "{{dvt}}", "{{sl}}", "{{gia}}", "=D14*E14")):
        ws[f"{c}14"] = v
    ws["B15"], ws["D15"], ws["F15"] = "Tổng", "=SUM(D14:D14)", "=SUM(F14:F14)"
    ws["A20"] = app.HT_NAME
    ws.print_area = "A1:M42"
    ws.page_setup.orientation, ws.page_setup.scale = "portrait", 80
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export(store, tmp_path, cust, form_bytes, n_items, invoice):
    items = app.lot_fixed_order_items(store, cust, "MT-20260811-001", 100, 200000, "1.0")
    items = [dict(items[0], qty=100 * (k + 1)) for k in range(n_items)]
    rec = app.lot_build_record(store, {"customer": cust, "doc_date": "2026-08-11", "po": "MT-20260811-001", "po_date": "05/08/2026",
                                       "pxk": "00000182", "ldd": "02", "xe": "99H.000.00", "driver": "Lái Xe Thử"}, items)
    form = tmp_path / ("PKL.xlsx" if invoice else "BaoGia.xlsx")
    form.write_bytes(form_bytes)
    out_dir = tmp_path / "out"
    out_dir.mkdir(exist_ok=True)
    res = app.lot_export_form_file(rec, str(form), f"ra_{n_items}", str(out_dir), invoice=invoice)
    return openpyxl.load_workbook(res["path"]).active


def last_content_row(ws):
    return max(c.row for row in ws.iter_rows() for c in row if c.value not in (None, ""))


def assert_one_a4_portrait(ws):
    ps = ws.page_setup
    assert ps.orientation == "portrait"
    assert int(ps.paperSize) == 9  # A4
    assert ws.sheet_properties.pageSetUpPr.fitToPage is True
    assert (int(ps.fitToWidth), int(ps.fitToHeight)) == (1, 1)
    assert ws.print_options.horizontalCentered
    assert min(ws.page_margins.left, ws.page_margins.right) >= 0.25


@pytest.mark.parametrize("n_items", [1, 3, 15])
def test_bao_gia_mot_trang_a4_doc(store, tmp_path, n_items):
    cust = store.save_learned_customer("mottrang", dict(FAKE), [dict(ITEM)])
    ws = export(store, tmp_path, cust, bao_gia_form(), n_items, invoice=False)
    assert_one_a4_portrait(ws)
    hidden_text = [r for r, d in ws.row_dimensions.items() if d.hidden and any(c.value not in (None, "") for c in ws[r])]
    assert hidden_text == []  # Tổng cộng / VAT / Tổng thanh toán / ghi chú phải hiện
    tong = 10 + n_items
    assert ws[f"B{tong}"].value == "Tổng cộng" and ws[f"F{tong}"].value == f"=SUM(F10:F{9 + n_items})"
    end = last_content_row(ws)
    assert end == 20 + n_items
    assert str(ws.print_area).endswith(f"$F${end}")  # vùng in tới dòng chữ cuối, không kéo dòng trống


@pytest.mark.parametrize("n_items", [1, 20])
def test_invoice_mot_trang_a4_doc(store, tmp_path, n_items):
    cust = store.save_learned_customer("mottrang", dict(FAKE), [dict(ITEM)])
    ws = export(store, tmp_path, cust, invoice_form(), n_items, invoice=True)
    assert_one_a4_portrait(ws)
    assert str(ws.print_area).startswith("'Invoice'!$A$1:$M$")
    assert int(str(ws.print_area).rsplit("$", 1)[1]) == last_content_row(ws)


def test_anyone_theo_mst_khong_can_co(store, tmp_path):
    """Máy đã nạp file học Anyone cũ (chưa có cờ motTrangA4) vẫn in 1 trang: nhận Anyone theo MST."""
    prof = dict(FAKE, mst=app.ANYONE_MST)
    prof.pop("motTrangA4")
    cust = store.save_learned_customer("anyonegia", prof, [dict(ITEM)])
    assert app.is_mot_trang_a4(app.PROFILES[cust])
    assert_one_a4_portrait(export(store, tmp_path, cust, bao_gia_form(), 2, invoice=False))


def test_khach_khac_giu_nguyen(store, tmp_path):
    prof = dict(FAKE)
    prof.pop("motTrangA4")
    cust = store.save_learned_customer("khackhac", prof, [dict(ITEM)])
    assert not app.is_mot_trang_a4(app.PROFILES[cust])
    ws = export(store, tmp_path, cust, bao_gia_form(), 1, invoice=False)
    assert ws.page_setup.orientation == "landscape"  # như trước: bảng rộng thì in ngang, vừa bề ngang
    assert ws.row_dimensions[11].hidden  # không tự đổi mẫu của khách khác
