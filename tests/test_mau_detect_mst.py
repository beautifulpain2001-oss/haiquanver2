"""MST ở ô riêng (nhãn 'Mã số thuế:' ô bên trái) và 'MST 税号：' phải được nhận để mẫu mượn không giữ MST của khách gốc."""
import io

from openpyxl import Workbook, load_workbook

import mau_detect

CTX = {"seller": {"mst": "2300723980"}, "customer": {"name": "CÔNG TY TNHH SUNLU", "mst": "0801419071"}}


def _wb():
    wb = Workbook()
    ws = wb.active
    ws["A2"], ws["B2"] = "Mã số thuế:", "0202090415"  # MST khách gốc ở ô riêng
    ws["A3"] = "MST 税号：2300723980"
    ws["A4"] = "MST: 0202090415"
    ws["A5"], ws["B5"] = "Số tờ khai", "1234567890"  # không phải MST
    ws["A6"], ws["C6"] = "MST:", 3600816236  # MST dạng số
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def test_detect_mst_in_separate_cell():
    got = {d["where"]: d["token"] for d in mau_detect.detect("xlsx", _wb(), CTX)}
    assert got["B2"] == "khach_mst"
    assert got["A3"] == "ben_ban_mst"
    assert got["A4"] == "khach_mst"
    assert got["C6"] == "khach_mst"
    assert "B5" not in got


def test_apply_replaces_old_customer_mst():
    data = _wb()
    choices = {d["id"]: d["token"] for d in mau_detect.detect("xlsx", data, CTX) if d["token"]}
    ws = load_workbook(io.BytesIO(mau_detect.apply("xlsx", data, choices, ctx=CTX))).active
    assert ws["B2"].value == "{{khach_mst}}" and ws["C6"].value == "{{khach_mst}}"
