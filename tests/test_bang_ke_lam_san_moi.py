"""Bảng kê lâm sản Tesa theo mẫu mới (Mẫu số 01, 14/12/2026): chỉ thay số liệu trên đúng mẫu Huy gửi. Dữ liệu giả."""

import re

import hongthien_desktop_app as app
import mau_rieng
import mau_word_forms


def _rec(store, items, **form):
    f = {"customer": "tesa", "doc_date": "2026-12-09", "po": "8600229849", "pxk": "00000321", "hd": "00005200"}
    f.update(form)
    return app.lot_build_record(store, f, items)


def _pallet(qty, kg, price, code="39776-90000-00"):
    return {"stt": 1, "po": "8600229849", "ma_sp": code, "ten_sp": "Pallet bằng gỗ", "unit": "cái", "qty": qty, "price": price,
            "amount": qty * price, "div": 0, "kg": kg, "kien": 0, "net": qty * kg, "gross": qty * kg, "hs": "44152000"}


def _text(path):
    return re.sub(r"[ \xa0]+", " ", mau_rieng.preview("docx", open(path, "rb").read())["text"])


def test_bang_ke_lam_san_dung_mau_moi_va_dien_so_cua_lo(store):
    rec = _rec(store, [_pallet(600, 21, 350000), _pallet(400, 21, 350000, code="39776-90001-00")])
    text = _text(app.lot_export(store, rec, "BKLS")["path"])
    # mẫu mới: Mẫu số 01 – BẢNG KÊ LÂM SẢN (không còn "BẢNG KÊ SẢN PHẨM GỖ XUẤT KHẨU" của mẫu 06)
    assert "Mẫu số 01" in text and "BẢNG KÊ LÂM SẢN" in text and "SẢN PHẨM GỖ XUẤT KHẨU" not in text
    # số bảng kê và ngày theo ngày chứng từ (09/12/2026)
    assert "2026.12.09/BKLS" in text and "ngày 09 tháng 12 năm 2026" in text
    assert "Kèm theo Bảng kê lâm sản số: 2026.12.09/BKLS ngày 09/12/2026" in text
    # mục 3: giá trị, khối lượng, số lượng (bằng số và chữ) = tổng các dòng pallet
    assert "Giá trị (nếu có): 350.000.000 VND" in text
    assert "21.000 kg (hai mươi mốt nghìn cân)" in text
    assert "1.000 cái" in text and "(Một nghìn cái)" in text
    # thông tin khác: số hóa đơn GTGT và ngày của lô
    assert "HĐ GTGT số 00005200 ngày 09/12/2026" in text
    # bảng chi tiết sản phẩm gỗ: mỗi mặt hàng một dòng + dòng tổng
    assert "| 39776-90000-00 |" in text and "| 39776-90001-00 |" in text
    assert "| 600 | 12.600 |" in text and "| 400 | 8.400 |" in text
    assert re.search(r"Tổng: \|.*\| 1\.000 \| 21\.000 \|", text)
    # không còn số liệu của file mẫu
    for old in ("441.000.000", "26.460", "1.260", "00005163", "01/12/2016", "2026.12.01", "sáu mươi cân"):
        assert old not in text, old


def test_bang_ke_lam_san_so_le_va_chua_co_so_hoa_don(store):
    data = mau_word_forms.bkls_tesa(__import__("datetime").date(2026, 12, 1), [{"code": "P1", "qty": 3, "weight": 62.5, "amount": 1050000}], hd_no="")
    text = re.sub(r"[ \xa0]+", " ", mau_rieng.preview("docx", data)["text"])
    assert "62,5 kg (sáu mươi hai phẩy năm cân)" in text and "3 cái" in text and "(Ba cái)" in text
    assert "1.050.000 VND" in text and "00005163" not in text and "2026.12.01/BKLS" in text


def test_kho_mau_xem_bang_ke_lam_san_mau_moi(store):
    ext, data, _w = app.form_from_builtin(store, "tesa", "BKLS", tokenize=False)
    assert ext == "docx" and "BẢNG KÊ LÂM SẢN" in mau_rieng.preview("docx", data)["text"]
