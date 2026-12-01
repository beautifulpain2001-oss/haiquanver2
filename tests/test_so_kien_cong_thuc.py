"""Số kiện trong Invoice luôn là CÔNG THỨC (=ROUNDUP(SL/SL mỗi kiện,0)), ô tổng là SUM/SUBTOTAL; không ghi số tính sẵn. Dữ liệu giả."""

import io
import json
import re

import openpyxl
import pytest

import hongthien_desktop_app as app
import mau_rieng

BASE = {"name": "CÔNG TY KIEN", "label": "Kien", "mst": "0100000002", "addr": "BN", "unit": "ống"}
FORMULA = re.compile(r"^=ROUNDUP\(([A-Z]+)(\d+)/(\d+(?:\.\d+)?),0\)$")


@pytest.fixture(autouse=True)
def restore_profiles():
    before = dict(app.PROFILES)
    yield
    app.PROFILES.clear()
    app.PROFILES.update(before)


def _items():
    return [{"stt": i + 1, "po": "P", "ma_sp": f"A{i}", "ten_sp": f"Ống A{i} phi 38 x 5 x 315mm", "unit": "ống", "qty": q, "price": 10, "amount": q * 10, "div": d,
             "kg": 0.5, "kien": -(-q // d), "net": q * 0.5, "gross": q * 0.5 + 1, "tare": 1} for i, (q, d) in enumerate([(1000, 300), (700, 75)])]


def _kien_col(ws):
    for row in ws.iter_rows(min_row=1, max_row=40):
        for c in row:
            if isinstance(c.value, str) and re.fullmatch(r"S[ốo]\s*\n?\s*ki[ệe]n", c.value.strip(), re.I):
                return c.row, c.column
    raise AssertionError("không thấy cột Số kiện")


def _check_invoice(ws, qty_col):
    hr, col = _kien_col(ws)
    cells = [ws.cell(hr + 1 + i, col).value for i in range(2)]
    assert cells == [f"=ROUNDUP({qty_col}{hr + 1}/300,0)", f"=ROUNDUP({qty_col}{hr + 2}/75,0)"]
    tot = ws.cell(hr + 3, col).value
    assert re.match(r"=(SUM|SUBTOTAL\(9,)", str(tot))


def _export(store, key, prof):
    store.save_learned_customer(key, prof, [{"name": it["ten_sp"], "code": it["ma_sp"], "price": 10, "div": it["div"], "kg": 0.5} for it in _items()])
    rec = app.lot_build_record(store, {"customer": key, "doc_date": "2026-11-06", "po": "P", "pxk": "00000321", "hd": "1"}, _items())
    return openpyxl.load_workbook(app.lot_export(store, rec, "PKL")["path"]).active


@pytest.mark.parametrize("extra", [{}, {"docStyle": "sunlu", "name": "CÔNG TY SUNLU"}, {"name": "CÔNG TY ARIZON"}])
def test_invoice_chuan_so_kien_la_cong_thuc(store, extra):
    _check_invoice(_export(store, "kx", dict(BASE, **extra)), "E")


def test_invoice_kodi_tesa_so_kien_la_cong_thuc(store):
    for key in ("kodi", "tesa"):
        rec = [r for r in store.records if r["customer"] == key][0]
        ws = openpyxl.load_workbook(app.lot_export(store, rec, "PKL")["path"]).active
        hr, col = _kien_col(ws)
        n = len(rec["items"])
        vals = [ws.cell(hr + 1 + i, col).value for i in range(n)]
        assert all(FORMULA.match(v) for v in vals), (key, vals)
        assert re.match(r"=(SUM|SUBTOTAL\(9,)", str(ws.cell(hr + 1 + n, col).value))


def test_best_tong_kien_la_cong_thuc(store):
    ws = _export(store, "bx", dict(BASE, docSet="best", label="Best", name="CÔNG TY BEST"))
    vals = [c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=ROUNDUP(")]
    assert vals, "tổng kiện Best phải là công thức"


def _form(rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["STT", "Tên", "SL", "Số kiện"])
    ws.append(["{{stt}}", "{{ten}}", "{{sl}}", "{{kien}}"])
    ws.append(["", "Tổng", "{{tong_sl}}", "{{tong_kien}}"])
    buf = io.BytesIO()
    wb.save(buf)
    rec = {"docDate": "2026-11-06", "items": _items()[:rows]}
    batch = mau_rieng.batch_values(rec, BASE, {"name": "HT", "addr": "BN", "mst": "1", "date": app._iso_to_date, "words": app.num_to_vn_words})
    out, unknown = mau_rieng.fill_xlsx(buf.getvalue(), batch, mau_rieng.item_values(rec))
    assert not unknown
    return openpyxl.load_workbook(io.BytesIO(out)).active


def test_mau_rieng_so_kien_cong_thuc_va_tong_sum():
    ws = _form(2)
    assert ws["D2"].value == "=ROUNDUP(C2/300,0)" and ws["D3"].value == "=ROUNDUP(C3/75,0)"
    assert ws["D4"].value == "=SUM(D2:D3)"


def test_mau_rieng_thieu_dinh_muc_thi_giu_so_o_tong():
    items = _items()
    items[1]["div"] = 0
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["{{sl}}", "{{kien}}"])
    ws.append(["", "{{tong_kien}}"])
    buf = io.BytesIO()
    wb.save(buf)
    rec = {"docDate": "2026-11-06", "items": items}
    batch = mau_rieng.batch_values(rec, BASE, {"name": "HT", "addr": "BN", "mst": "1", "date": app._iso_to_date, "words": app.num_to_vn_words})
    out, _ = mau_rieng.fill_xlsx(buf.getvalue(), batch, mau_rieng.item_values(rec))
    w = openpyxl.load_workbook(io.BytesIO(out)).active
    assert w["B1"].value == "=ROUNDUP(A1/300,0)"  # dòng có định mức vẫn là công thức
    assert isinstance(w["B2"].value, (int, float))  # dòng mất định mức hoặc ô tổng không có công thức để dựa: giữ số
