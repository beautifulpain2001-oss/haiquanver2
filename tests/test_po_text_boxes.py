"""PO PDF có lớp chữ (VD Quang Ích): tìm vị trí từng dòng theo mã hàng để tô vàng dòng đang chọn trong khung xem PO. Dữ liệu giả."""
import pytest

import hongthien_desktop_app as app
import po_scan

pytest.importorskip("pypdfium2")
canvas = pytest.importorskip("reportlab.pdfgen.canvas")

ROWS = [("2V01PRK000010", "1000"), ("2V01PRK000014", "2200"), ("2V01PRK000013", "100"), ("2V01PRK000013", "50")]


def make_po(path, rotate=0):
    from reportlab.lib.pagesizes import A4
    c = canvas.Canvas(str(path), pagesize=A4)
    W, H = A4
    c.drawString(40, H - 50, "PO 20261030001")
    y = H - 120
    for code, qty in ROWS:
        c.drawString(40, y, code)
        c.drawString(160, y, "Ong giay trang")
        c.drawString(300, y, qty + " PCS")
        c.drawString(380, y, "1,239,500.00")
        y -= 30
    c.save()
    if rotate:
        import pypdf
        w = pypdf.PdfWriter()
        w.add_page(pypdf.PdfReader(str(path)).pages[0])
        w.pages[0].rotate(rotate)
        w.write(str(path))
    return str(path)


def _center(box):
    return sum(x for x, _ in box) / 4, sum(y for _, y in box) / 4


def test_each_row_found_in_order_and_repeated_code_takes_next_occurrence(tmp_path):
    pdf = make_po(tmp_path / "po.pdf")
    items = [{"ma_sp": c} for c, _ in ROWS] + [{"ma_sp": ""}, {"ma_sp": "KHONGCO123"}]
    res = po_scan.text_item_boxes(app, pdf, items)
    assert [r[0] for r in res[:4]] == [0, 0, 0, 0] and res[4] is None and res[5] is None
    ys = [_center(r[1])[1] for r in res[:4]]
    assert ys == sorted(ys) and len(set(ys)) == 4  # từ trên xuống, hai dòng cùng mã 2V01PRK000013 ở hai chỗ khác nhau
    x0, x1 = min(x for x, _ in res[1][1]), max(x for x, _ in res[1][1])
    assert x0 < 0.1 and x1 > 0.75  # khung trải cả dòng: từ mã tới thành tiền


@pytest.mark.parametrize("rot", [90, 180, 270])
def test_box_follows_page_rotation(tmp_path, rot):
    flat = po_scan.text_item_boxes(app, make_po(tmp_path / "a.pdf"), [{"ma_sp": "2V01PRK000014"}])[0][1]
    turned = po_scan.text_item_boxes(app, make_po(tmp_path / "b.pdf", rot), [{"ma_sp": "2V01PRK000014"}])[0][1]
    fx, fy = _center(flat)
    expect = {90: (1 - fy, fx), 180: (1 - fx, 1 - fy), 270: (fy, 1 - fx)}[rot]
    tx, ty = _center(turned)
    assert abs(tx - expect[0]) < 0.01 and abs(ty - expect[1]) < 0.01


def test_scanned_or_non_pdf_gives_nothing(tmp_path):
    img = tmp_path / "po.png"
    img.write_bytes(b"x")
    assert po_scan.text_item_boxes(app, str(img), [{"ma_sp": "2V01PRK000010"}]) == [None]


def test_quang_ich_always_shows_po_others_only_when_asked():
    assert app.po_view_always({"name": "CÔNG TY TNHH CÔNG NGHIỆP BAO BÌ QUANG ÍCH VIỆT NAM"})
    assert not app.po_view_always({"name": "CÔNG TY KHÁC"}) and not app.po_view_always(None)
    assert app.po_view_always({"name": "CÔNG TY KHÁC", "showPo": True})
    assert not app.po_view_always({"name": "QUANG ICH", "showPo": False})
