"""Dựng file học khách CCL (khach_ccl_hoc.json) từ file Invoice mẫu của khách.

Chạy: python make_ccl.py "INV CCL tổng hợp mã 2026 - SL 1000.xlsx" khach_ccl_hoc.json
- Form Invoice (thay/PKL.xlsx) = chính file Invoice của khách, chỉ thay số liệu bằng ô {{...}}; giữ công thức của khách:
  cả bì =K+bì, tịnh =SL*kg, thành tiền =giá*SL, tổng kiện =tổng SL/10 (đọc từ công thức C22 '=I21/10').
- Danh mục 4 mã: kg/chiếc, bì, SL/kiện đọc từ CÔNG THỨC của file (=I17*0.625, =K17+1, =I21/10), không chia ngược.
"""
import base64, io, json, re, sys
import openpyxl

src, out = sys.argv[1], sys.argv[2]
wb = openpyxl.load_workbook(src)
ws = wb.active

# ---- đọc danh mục từ công thức
first, total_row = 17, None
for r in range(first, ws.max_row + 1):
    if str(ws.cell(r, 2).value or "").strip().lower().startswith("tổng"):
        total_row = r
        break
kien_f = str(ws.cell(total_row + 1, 3).value)  # '=I21/10'
div = int(re.fullmatch(r"=I\d+/(\d+)", kien_f).group(1))
CODES = {("76", "3", "1000"): "T023", ("76", "5", "1000"): "T482"}  # mã CCL ghi trên PO (Our Code)
items = []
for r in range(first, total_row):
    phi = str(ws.cell(r, 3).value).replace("Ø", "").strip()
    day, dai = ws.cell(r, 5).value, ws.cell(r, 7).value
    fmt = lambda v: f"{float(v):g}"
    kg = float(re.fullmatch(r"=I\d+\*([\d.]+)", ws.cell(r, 11).value).group(1))
    bi = float(re.fullmatch(r"=K\d+\+([\d.]+)", ws.cell(r, 10).value).group(1))
    spec = (fmt(phi), fmt(day), fmt(dai))
    items.append({"code": CODES.get(spec, "x".join(spec)), "name": f"Ống lõi giấy {spec[0]} x {spec[1]} x {spec[2]}mm",
                  "ten_hq": f"Ống lõi giấy {spec[0]} x {spec[1]} x {spec[2]}mm", "unit": "chiếc",
                  "price": ws.cell(r, 12).value, "div": div, "kg": kg, "hs": "48229090", "tare": bi})

# ---- form Invoice: một dòng hàng mẫu (dòng 17), bỏ các dòng hàng còn lại
n_del = total_row - first - 1
ws["I2"], ws["L2"] = "PXKKVCNB: {{so_pxk}}", "Ngày :{{ngay}}"
ws["I3"], ws["L3"] = "Số ĐĐH: {{so_po}}", "Ngày :{{ngay_po}}"
r = first
ws.cell(r, 1).value = "{{stt}}"
ws.cell(r, 3).value, ws.cell(r, 3).number_format = "{{phi}}", '" Ø"General'
ws.cell(r, 5).value, ws.cell(r, 5).number_format = "{{day}}", "General"
ws.cell(r, 7).value = "{{dai}}"
ws.cell(r, 8).value = "{{dvt_hoa}}"
ws.cell(r, 9).value = "{{sl}}"
ws.cell(r, 10).value = f"=K{r}+{{{{bi}}}}"
ws.cell(r, 11).value = f"=I{r}*{{{{kg}}}}"
ws.cell(r, 12).value = "{{gia}}"
heights = {k: (d.height, d.hidden) for k, d in ws.row_dimensions.items()}
merges = [m.coord for m in ws.merged_cells.ranges]
for m in merges:
    ws.unmerge_cells(m)
ws.delete_rows(first + 1, n_del)
for k in list(ws.row_dimensions.keys()):
    if k > first:
        del ws.row_dimensions[k]
for k, (h, hid) in heights.items():
    if k > first + n_del:
        ws.row_dimensions[k - n_del].height = h
        ws.row_dimensions[k - n_del].hidden = hid


def shift(coord):
    def f(m):
        row = int(m.group(2))
        return f"{m.group(1)}{row - n_del if row > first + n_del else row}"
    return re.sub(r"([A-Z]{1,3})(\d+)", f, coord)


for m in merges:
    ws.merge_cells(shift(m))
t = first + 1  # dòng Tổng
for c in "IJKM":
    ws[f"{c}{t}"] = f"=SUM({c}{first}:{c}{first})"
ws[f"C{t + 1}"] = f"=I{t}/{{{{sl_kien}}}}"  # tổng kiện = tổng SL / SL mỗi kiện, đúng công thức của khách
ws[f"G{t + 1}"], ws[f"I{t + 1}"] = f"=J{t}", f"=K{t}"
ws.title = "Invoice"
buf = io.BytesIO()
wb.save(buf)

profile = {
    "name": "CÔNG TY TNHH CCL DESIGN VIỆT NAM", "label": "CCL", "mst": "0800374886",
    "addr": "Lô XN25-1, KCN Đại An, Phường Tứ Minh, Thành Phố Hải Phòng, Việt Nam",
    "addrKho": "Lô XN25-1, KCN Đại An, Phường Tứ Minh, Thành Phố Hải Phòng, Việt Nam",
    "unit": "chiếc", "tare": 1.0, "payDays": 60, "docSet": "chuan", "pickItems": True,
    "linePo": False, "poInDocs": False, "noErp": True, "deliveryTerm": "DAP",
    "po_pattern": r"(?<![A-Za-z0-9])VN\d{7}(?![A-Za-z0-9])", "bkavId": "ccl {dd}.{mm}",
    "veViec": "Xuất kho làm thủ tục hải quan cho",
    "note": ("CCL Design (KCN Đại An, Hải Phòng) chỉ có PO scan (số PO VNyymmnnn, VD VN2610019; PO ghi mã T023/T482 và tên "
             "'Lõi Giấy Phi 76 mm dày 3 mm', không ghi chiều dài). App nhận dòng theo đơn giá đã học, SL = thành tiền / đơn giá khi ô SL đọc hỏng. "
             "Bộ chứng từ: Invoice (form của khách, kiện = tổng SL/10, bì 1 kg/dòng, ống phi 53: 2 kg), Hóa đơn VAT + PXK Bkav "
             "(IDChungTu 'ccl dd.mm', thuế 0%, ĐVT chiếc, không ghi UDD_PO). Không dùng ERP. Thanh toán 60 ngày từ hóa đơn."),
}
data = {"version": "hongthien-hoc-v1",
        "khach_moi": {"key": "ccl", "profile": profile, "items": items, "mau": {"thay/PKL.xlsx": base64.b64encode(buf.getvalue()).decode("ascii")}},
        "item_mem": {it["name"]: {"div": it["div"], "kg": it["kg"], "hs": it["hs"]} for it in items}}
with open(out, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
print(json.dumps(items, ensure_ascii=False, indent=1))
