"""Đã bỏ chức năng ghép chữ ký + mộc vào cuối Invoice (Huy, 14/12). Invoice xuất ra như trước PR 76 (không có ảnh), cấu hình
cũ còn trên máy (khóa "chu_ky_moc", ảnh trong _HE_THONG/chu_ky_moc) không làm app lỗi, mẫu riêng còn ô {{chu_ky_moc}} thì để
trống, không báo ô lạ. Nút Invoice PDF vẫn giữ."""

import io
import json
import os

import openpyxl
import pytest
from PIL import Image

import hongthien_desktop_app as app
import mau_rieng


def _images(path):
    wb = openpyxl.load_workbook(path)
    return sum(len(ws._images) for ws in wb.worksheets)


def _old_config_store(store, data_dir, tmp_path):
    """Máy Huy đã chọn ảnh mộc + chữ ký bằng bản cũ: khóa chu_ky_moc trong dữ liệu và ảnh còn trong thư mục."""
    store.save_catalog()
    folder = os.path.join(store.customs_root(), "_HE_THONG", "chu_ky_moc")
    os.makedirs(folder, exist_ok=True)
    for name in ("moc_1.png", "ky_1.png"):
        Image.new("RGBA", (120, 120), (255, 0, 0, 255)).save(os.path.join(folder, name))
    cat_path = os.path.join(str(data_dir), "master_catalog.json")
    with open(cat_path, encoding="utf-8") as f:
        cat = json.load(f)
    cat["chu_ky_moc"] = {"on": True, "moc": "moc_1.png", "ky": "ky_1.png", "cao_cm": 3.5, "thay_ten": True}
    with open(cat_path, "w", encoding="utf-8") as f:
        json.dump(cat, f, ensure_ascii=False)
    s = app.DedicatedDataStore(base_dir=str(data_dir))
    s.config_file = str(tmp_path / "config_desktop.json")
    return s


def test_feature_removed_from_code():
    for name in ("apply_signature_cfg", "signature_files", "stamp_signature", "stamp_invoice_signature",
                 "stamp_signature_tokens", "stamp_workbook_invoices"):
        assert not hasattr(app, name), name
    for name in ("set_signature_image", "clear_signature_image", "set_signature_opts", "signature_info"):
        assert not hasattr(app.DedicatedDataStore, name), name
    assert "chu_ky_moc" not in dict(mau_rieng.TOKENS)  # không còn trong danh sách ô để chèn


def test_old_config_does_not_break_and_invoice_has_no_image(store, data_dir, tmp_path):
    s = _old_config_store(store, data_dir, tmp_path)
    rec = {r["customer"]: r for r in s.records}["tesa"]
    path = app.lot_export(s, rec, "PKL")["path"]
    assert _images(path) == 0
    ws = openpyxl.load_workbook(path).worksheets[0]
    bottom = [c.row for row in ws.iter_rows() for c in row if c.value == app.HT_NAME]
    assert max(bottom) > 10  # dòng tên công ty cuối Invoice vẫn còn (tùy chọn cũ 'thay_ten' không xóa nữa)
    s.save_catalog()  # lưu lại không lỗi


def test_all_bundle_has_no_image(store, seed):
    res = app.lot_export_each(store, seed["tesa"])
    for f in res["files"]:
        if f["path"].endswith(".xlsx"):
            assert _images(f["path"]) == 0, f["mode"]


def test_old_token_in_excel_form_left_blank():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["B20"] = "{{chu_ky_moc}}"
    buf = io.BytesIO()
    wb.save(buf)
    known, unknown = mau_rieng.template_tokens("xlsx", buf.getvalue())
    assert "chu_ky_moc" not in unknown  # mẫu cũ không bị báo ô lạ
    out, unk = mau_rieng.fill("xlsx", buf.getvalue(), {"chu_ky_moc": ""}, [])
    assert not unk
    res = openpyxl.load_workbook(io.BytesIO(app._xlsx_print_ready_bytes(out))).active
    assert not res["B20"].value and not res._images


def test_form_fill_batch_blanks_old_token(store, seed, tmp_path):
    wb = openpyxl.Workbook()
    wb.active["A1"] = "Ký: {{chu_ky_moc}}"
    wb.active["A2"] = "{{so_po}}"
    p = tmp_path / "mau.xlsx"
    wb.save(p)
    res = app.lot_export_form_file(seed["tesa"], str(p), "out", str(tmp_path))
    assert not res["problems"]
    ws = openpyxl.load_workbook(res["path"]).active
    assert "chu_ky_moc" not in str(ws["A1"].value or "") and not ws._images


def test_pdf_button_kept_and_reports_missing_converter(store, seed, monkeypatch):
    monkeypatch.setattr(app.shutil, "which", lambda *_: None)
    monkeypatch.setattr(app.os, "name", "posix", raising=False)
    with pytest.raises(ValueError, match="PDF"):
        app.lot_export(store, seed["tesa"], "PKLPDF")


def test_pdf_export_uses_converter(store, seed, monkeypatch):
    made = []

    def fake(src, dst):
        made.append(src)
        open(dst, "wb").write(b"%PDF-1.4 fake")
        return dst
    monkeypatch.setattr(app, "xlsx_to_pdf", fake)
    res = app.lot_export(store, seed["tesa"], "PKLPDF")
    assert res["path"].endswith(".pdf") and os.path.isfile(res["path"]) and made[0].endswith(".xlsx")
    assert app.lot_mode_label("PKLPDF") == "Invoice PDF"
