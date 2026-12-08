"""Chữ ký + mộc công ty cuối Invoice: chọn ảnh ở Cài đặt (chép vào _HE_THONG/chu_ky_moc), chèn khi xuất; ô {{chu_ky_moc}} ở mẫu riêng;
nút xuất Invoice PDF. Ảnh giả vẽ bằng Pillow."""

import io
import os

import openpyxl
import pytest
from PIL import Image, ImageDraw

import hongthien_desktop_app as app


@pytest.fixture(autouse=True)
def reset_sig():
    yield
    app.apply_signature_cfg(None, "")


def _img(path, color, size=(300, 300)):
    im = Image.new("RGB", (size[0] + 80, size[1] + 80), "white")  # lề trắng: phải tự cắt và thành trong suốt
    ImageDraw.Draw(im).ellipse([40, 40, 40 + size[0], 40 + size[1]], outline=color, width=12)
    im.save(path)
    return str(path)


def _rec(seed):
    return seed["tesa"]


def test_pick_images_copied_trimmed_transparent(store, tmp_path):
    info = store.set_signature_image("moc", _img(tmp_path / "moc.jpg", "red"))
    assert info["on"] and info["moc"].startswith(store.sig_folder())
    with Image.open(info["moc"]) as im:
        assert im.mode == "RGBA" and im.size[0] < 380 and im.getpixel((0, 0))[3] == 0
    old = info["moc"]
    info = store.set_signature_image("moc", _img(tmp_path / "moc2.png", "red"))
    assert not os.path.exists(old) or old == info["moc"]
    with pytest.raises(ValueError):
        store.set_signature_image("ky", str(tmp_path))  # không phải ảnh
    assert store.clear_signature_image("moc")["moc"] == ""


def _images(path):
    wb = openpyxl.load_workbook(path)
    return {ws.title: ws._images for ws in wb.worksheets}


def test_invoice_gets_stamp_below_company_name(store, seed, tmp_path):
    rec = _rec(seed)
    res = app.lot_export(store, rec, "PKL")
    assert not any(_images(res["path"]).values())  # chưa chọn ảnh: không chèn
    store.set_signature_image("moc", _img(tmp_path / "m.png", "red"))
    store.set_signature_image("ky", _img(tmp_path / "k.png", "blue", (400, 150)))
    res = app.lot_export(store, rec, "PKL")
    wb = openpyxl.load_workbook(res["path"])
    ws = wb.worksheets[0]
    imgs = ws._images
    assert len(imgs) == 2
    name_row = max(c.row for row in ws.iter_rows() for c in row if c.value == app.HT_NAME)
    rows = [im.anchor._from.row + 1 for im in imgs]
    assert all(r > name_row for r in rows)
    last = int(str(ws.print_area).split("$")[-1])
    assert last >= max(rows) + 2  # vùng in đủ chỗ ảnh
    store.set_signature_opts(on=False)
    assert not any(_images(app.lot_export(store, rec, "PKL")["path"]).values())


def test_all_bundle_only_invoice_has_stamp(store, seed, tmp_path):
    store.set_signature_image("moc", _img(tmp_path / "m.png", "red"))
    res = app.lot_export_each(store, _rec(seed))
    for f in res["files"]:
        if f["path"].endswith(".xlsx"):
            n = sum(len(v) for v in _images(f["path"]).values())
            assert n == (1 if f["mode"] == "PKL" else 0), f["mode"]


def test_token_in_excel_form(tmp_path):
    folder = tmp_path / "ck"
    folder.mkdir()
    Image.new("RGBA", (100, 100), (255, 0, 0, 255)).save(folder / "moc_1.png")
    app.apply_signature_cfg({"on": True, "moc": "moc_1.png"}, str(folder))
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["B20"] = "{{chu_ky_moc}}"
    ws.merge_cells("B20:F20")
    buf = io.BytesIO()
    wb.save(buf)
    out = openpyxl.load_workbook(io.BytesIO(app._xlsx_print_ready_bytes(buf.getvalue())))
    assert out.active["B20"].value is None and len(out.active._images) == 1
    app.apply_signature_cfg({"on": False, "moc": "moc_1.png"}, str(folder))
    out = openpyxl.load_workbook(io.BytesIO(app._xlsx_print_ready_bytes(buf.getvalue())))
    assert out.active["B20"].value is None and not out.active._images  # tắt: ô giữ chỗ vẫn được xóa


def test_pdf_button_reports_missing_converter(store, seed, monkeypatch):
    monkeypatch.setattr(app.shutil, "which", lambda *_: None)
    monkeypatch.setattr(app.os, "name", "posix", raising=False)
    with pytest.raises(ValueError, match="PDF"):
        app.lot_export(store, _rec(seed), "PKLPDF")


def test_pdf_export_uses_converter(store, seed, monkeypatch):
    made = []

    def fake(src, dst):
        made.append(src)
        open(dst, "wb").write(b"%PDF-1.4 fake")
        return dst
    monkeypatch.setattr(app, "xlsx_to_pdf", fake)
    res = app.lot_export(store, _rec(seed), "PKLPDF")
    assert res["path"].endswith(".pdf") and os.path.isfile(res["path"]) and made[0].endswith(".xlsx")
    assert app.lot_mode_label("PKLPDF").startswith("Invoice PDF")


def test_replace_company_name_line_when_image_has_name(store, seed, tmp_path):
    store.set_signature_image("moc", _img(tmp_path / "m.png", "red"))
    store.set_signature_opts(thay_ten=True)
    ws = openpyxl.load_workbook(app.lot_export(store, seed["tesa"], "PKL")["path"]).worksheets[0]
    bottom = [c for row in ws.iter_rows() for c in row if c.value == app.HT_NAME]
    assert [c.row for c in bottom] == [4] or all(c.row < 10 for c in bottom)  # chỉ còn tên ở phần đầu (người xuất khẩu)
    assert len(ws._images) == 1


def test_single_combined_image_only_one_picture_centered_under_name(store, seed, tmp_path):
    """Huy chỉ có 1 ảnh gộp chữ ký + mộc (đã kèm tên công ty): chọn vào ô mộc, để trống ô chữ ký -> đúng 1 ảnh."""
    store.set_signature_image("moc", _img(tmp_path / "gop.png", "red", (600, 300)))
    assert store.signature_info()["ky"] == ""
    ws = openpyxl.load_workbook(app.lot_export(store, seed["tesa"], "PKL")["path"]).worksheets[0]
    assert len(ws._images) == 1
    name_row = max(c.row for row in ws.iter_rows() for c in row if c.value == app.HT_NAME)
    assert ws._images[0].anchor._from.row + 1 > name_row  # mặc định: nằm dưới dòng tên


def test_thay_ten_puts_image_on_name_row_and_clears_name(store, seed, tmp_path):
    store.set_signature_image("moc", _img(tmp_path / "gop.png", "red", (600, 300)))
    before = openpyxl.load_workbook(app.lot_export(store, seed["tesa"], "PKL")["path"]).worksheets[0]
    name_row = max(c.row for row in before.iter_rows() for c in row if c.value == app.HT_NAME)
    store.set_signature_opts(thay_ten=True)
    ws = openpyxl.load_workbook(app.lot_export(store, seed["tesa"], "PKL")["path"]).worksheets[0]
    assert ws.cell(row=name_row, column=1).value is None
    assert not [c for row in ws.iter_rows(min_row=name_row) for c in row if c.value == app.HT_NAME]  # không còn tên in sẵn ở cuối
    assert ws._images[0].anchor._from.row + 1 == name_row  # ảnh bắt đầu đúng dòng tên
    assert store.signature_info()["thay_ten"] is True
