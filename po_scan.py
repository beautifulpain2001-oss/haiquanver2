"""Đọc PO dạng bảng scan khó đọc (VD Able: chữ Hán, nhiều PO trong một file PDF) theo từng ô của bảng.

Không dùng numpy (bản .exe bỏ numpy): mọi phép đo đường kẻ dùng Pillow.
Mỗi dòng hàng trả về trạng thái rõ ràng để người dùng biết dòng nào đã đọc đủ, dòng nào phải kiểm tra, dòng nào chưa đọc được:
  read = "ok"      đọc đủ và SL x đơn giá = thành tiền
  read = "suy_ra"  có ô đọc hỏng nhưng suy ra được từ các ô còn lại (kiểm tra lại)
  read = "loi"     không đọc được (điền tay); read_note ghi phần đã đọc được
"""
import os
import re

os.environ.setdefault("OMP_THREAD_LIMIT", "1")  # Tesseract chạy song song nhiều ô: mỗi tiến trình một luồng cho nhanh

from PIL import Image

try:
    import pytesseract
except Exception:  # pragma: no cover
    pytesseract = None

BOX = getattr(getattr(Image, "Resampling", Image), "BOX")


# ------------------------------------------------------------------ đo đường kẻ bằng Pillow
def dark_profile(img, axis, th=170, box=None):
    """Tỷ lệ điểm tối (0..1) theo từng hàng (axis=0) hoặc từng cột (axis=1) trong vùng box=(l, t, r, b)."""
    c = img.crop(box) if box else img
    c = c.point(lambda v: 255 if v < th else 0)
    c = c.resize((1, c.height), BOX) if axis == 0 else c.resize((c.width, 1), BOX)
    return [v / 255.0 for v in c.getdata()]


def runs(flags, gap=4):
    """Gộp các vị trí liên tiếp (cách nhau tối đa gap) thành một vạch; trả vị trí giữa mỗi vạch."""
    out = []
    for i, f in enumerate(flags):
        if f:
            if out and i - out[-1][-1] <= gap:
                out[-1].append(i)
            else:
                out.append([i])
    return [int(sum(r) / len(r)) for r in out]


def deskew_angle(img):
    """Góc xoay nhẹ (độ) làm các đường kẻ ngang thật thẳng (scan hay lệch 0.3-1 độ): chọn góc làm các vạch ngang sắc nhất."""
    small = img.resize((img.width // 4, img.height // 4), BOX)
    best_a, best_s = 0.0, -1.0
    a = -1.5
    while a <= 1.5001:
        r = small.rotate(a, resample=Image.BILINEAR, fillcolor=255)
        prof = dark_profile(r, 0, 150, (int(r.width * 0.08), 0, int(r.width * 0.92), r.height))
        s = sum(p * p for p in prof)
        if s > best_s:
            best_a, best_s = a, s
        a = round(a + 0.25, 2)
    return best_a


def deskew(img):
    a = deskew_angle(img)
    return img.rotate(a, resample=Image.BILINEAR, fillcolor=255) if abs(a) > 1e-6 else img


def unrotate_point(x, y, angle, W, H):
    """Điểm (x, y) trên ảnh đã xoay `angle` độ (PIL rotate, ngược chiều kim đồng hồ, quanh tâm) -> vị trí tương ứng trên ảnh gốc chưa xoay."""
    import math
    a = math.radians(angle)
    cx, cy = W / 2.0, H / 2.0
    dx, dy = x - cx, y - cy
    return cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a)


# ------------------------------------------------------------------ khung bảng
def table_grid(img):
    """(các đường ngang của bảng đã bù đường bị khuyết, các đường dọc). [] nếu không thấy bảng."""
    W, H = img.size
    x0, x1 = int(W * 0.08), int(W * 0.92)
    prof = dark_profile(img, 0, 170, (x0, 0, x1, H))
    ys = runs([p > 0.3 for p in prof], 4)
    if len(ys) < 3:
        return [], []
    diffs = [b - a for a, b in zip(ys, ys[1:])]
    small = [d for d in diffs if 25 <= d <= 120]
    if not small:
        return [], []
    mode = max(set(round(d / 3) * 3 for d in small), key=[round(d / 3) * 3 for d in small].count)
    near = sorted(d for d in small if abs(d - mode) <= mode * 0.2)
    pitch = near[len(near) // 2]
    # đoạn đường kẻ liên tục từ khung tiêu đề; chỗ khuyết bù theo bước đều
    start = next((i for i, d in enumerate(diffs) if abs(d - pitch) <= pitch * 0.25), None)
    if start is None:
        return [], []
    full = [ys[start]]
    for y in ys[start + 1:]:
        gap = y - full[-1]
        n = round(gap / pitch)
        if n < 1:
            continue
        if gap > pitch * 4 and len(full) >= 3:
            break
        if n > 1 and abs(gap - n * pitch) > pitch * 0.35 * n:
            if len(full) >= 3:
                break
            full = [y]
            continue
        for k in range(1, n):
            full.append(int(full[-1] + gap / n))
        full.append(y)
    if len(full) < 3:
        return [], []
    # đường dọc đo ở vài dòng dữ liệu đầu (bỏ dòng tiêu đề)
    top = full[1] + 6
    xs = []
    for k in (1, 3, 6):  # dòng đầu trước (trang chỉ có 1 dòng hàng thì các dòng dưới đã ngoài bảng)
        bot = min(full[-1], full[1] + k * pitch) - 6
        xs = runs([p > 0.6 for p in dark_profile(img, 1, 200, (0, top, W, max(bot, top + 10)))], 5)
        if len(xs) >= 7:
            break
    if len(xs) < 7:
        return [], []
    left, right = xs[0], xs[-1]

    def inside(y0, y1):  # dòng thuộc bảng khi cả hai viền trái/phải còn liền nét
        lo = dark_profile(img, 1, 200, (left - 20, y0 + 4, left + 20, y1 - 4))
        hi = dark_profile(img, 1, 200, (right - 20, y0 + 4, right + 20, y1 - 4))
        return max(lo) > 0.6 or max(hi) > 0.6  # scan lệch/cong: một trong hai viền còn thấy là đủ

    kept = [full[0], full[1]]
    for y0, y1 in zip(full[1:-1], full[2:]):  # cắt phần ngoài bảng (khung chữ ký, chữ viết tay)
        if not inside(y0, y1):
            break
        kept.append(y1)
    while inside(kept[-1], kept[-1] + pitch):  # đường kẻ ngang mờ nên bị khuyết ở cuối bảng: nối tiếp theo bước đều
        kept.append(kept[-1] + pitch)
    return kept, xs


# ------------------------------------------------------------------ OCR từng ô
def _ocr(cell, config):
    if cell.width < 6 or cell.height < 6:
        return ""
    c = cell.resize((int(cell.width * 1.6), int(cell.height * 1.6)), Image.LANCZOS)
    try:
        return pytesseract.image_to_string(c, lang="eng", config=config).strip()
    except Exception:
        return ""


NUM = "--psm 7 -c tessedit_char_whitelist=0123456789,."
INT = "--psm 7 -c tessedit_char_whitelist=0123456789"
SPEC = "--psm 7 -c tessedit_char_whitelist=0123456789*xX%^"
REF = "--psm 7 -c tessedit_char_whitelist=VN0123456789-"


def vnd_candidates(t):
    """Số tiền VND từ chuỗi OCR như '5,239.00 đ' ('5,239,004': dấu chấm thành phẩy, chữ đ thành số 4/1). Mọi số tiền trên PO
    đều có phần thập phân .00 nên thử cắt 2 chữ số cuối, và cắt thêm 1 ký tự nếu chữ đ bị đọc thành số. Trả danh sách số nguyên."""
    d = re.sub(r"\D", "", t or "")
    out = []
    if len(d) >= 3 and d.endswith("00"):
        out.append(int(d[:-2]))
    if len(d) >= 4 and d[:-1].endswith("00"):
        out.append(int(d[:-3]))
    if not out and d and 2 <= len(d) <= 9:  # không thấy phần thập phân: coi cả chuỗi là số nguyên
        out.append(int(d))
    return [x for x in dict.fromkeys(out) if x > 0]


def close(a, b):
    """Cùng độ dài, lệch tối đa 1 chữ số (OCR hay nhầm 0/3/8, 1/7)."""
    a, b = str(int(a)), str(int(b))
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) <= 1


# ------------------------------------------------------------------ Able
def _catalog_index(catalog):
    """[(mã, mục, phi, dày, dài, gam, giá, có_in)] từ mã dạng 38*5*460*250g hoặc 38*5*460*250g-ko-in."""
    out = []
    for it in catalog:
        m = re.fullmatch(r"(\d+)\*(\d+)\*(\d+)\*(\d+(?:\.\d+)?)g(-ko-in)?", str(it.get("code") or ""))
        if m:
            out.append((it["code"], it, m.group(1), m.group(2), m.group(3), m.group(4), float(it.get("price") or 0), not m.group(5)))
    return out


def _dist(a, b):
    return sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))


def _solve_from(r, idx, in_hint):
    qs = list(dict.fromkeys(int(re.sub(r"\D", "", x)) for x in r["qty_t"] if re.sub(r"\D", "", x) and len(re.sub(r"\D", "", x)) <= 7))
    ps = list(dict.fromkeys(v for x in r["price_t"] for v in vnd_candidates(x)))
    ams = list(dict.fromkeys(v for x in r["amount_t"] for v in vnd_candidates(x)))
    return solve_row(qs, ps, ams, r["digits"], idx, in_hint)


def solve_row(qs, ps, ams, spec_digits, idx, in_hint=None):
    """Chọn mặt hàng + SL + đơn giá + thành tiền khớp nhất từ các cách đọc của từng ô.
    qs/ps/ams: danh sách giá trị có thể (OCR nhiều cách). spec_digits: chuỗi số đọc được ở ô quy cách (phi*dày*dài).
    Trả (mục, qty, price, amount, read, note) hoặc None. read = ok (mọi ô khớp nhau) | suy_ra (phải suy từ ô khác)."""
    prices = sorted({c[6] for c in idx if c[6]})
    def like(x, v):  # đơn giá đọc hỏng: lệch 1 chữ số, hoặc mất chữ số đầu (',239' của 5,239)
        return close(x, v) or (len(str(v)) >= 3 and str(int(x)).endswith(str(v)))
    cand_p = [x for x in prices if x in ps] + [x for x in prices if x not in ps and any(like(x, v) for v in ps if v)]
    price_known = bool(cand_p)
    if not cand_p:
        cand_p = prices
    best = None
    for price in cand_p:
        for q in qs:
            if any(abs(q * price - am) <= 1 for am in ams):
                best = (price, q, "ok")  # SL và thành tiền đọc được khớp nhau với một đơn giá đã học
                break
        if best:
            break
        for am in ams:  # SL đọc hỏng: suy từ thành tiền / đơn giá (khi chưa biết đơn giá thì phải khớp SL đã đọc)
            if am % price == 0 and 0 < am // price < 5_000_000 and (price_known or not qs or am // price in qs):
                best = (price, am // price, "suy_ra")
                break
        if best:
            break
        if not ams and qs and price_known:  # thành tiền đọc hỏng: SL x đơn giá
            best = (price, qs[0], "suy_ra")
            break
    if not best:
        return None
    price, qty, how = best
    length = spec_digits[-3:] if len(spec_digits) >= 3 else ""
    cands = [c for c in idx if abs(c[6] - price) < 1e-9]
    if length and cands:
        dmin = min(_dist(c[4], length) for c in cands)
        near = [c for c in cands if _dist(c[4], length) == dmin]
        if dmin > 1 or len({c[4] for c in near}) > 1:
            how = "suy_ra"
        cands = near
    if not cands:
        return None
    pick = None
    if in_hint is not None:
        pick = next((c for c in cands if c[7] == in_hint), None)
    if pick is None:
        pick = next((c for c in cands if c[7]), cands[0])  # chưa phân biệt in / không in: lấy bản in (loại phổ biến)
    return pick[1], int(qty), int(round(price)), int(round(qty * price)), how, len(cands)


def read_able_page(img, idx, page_no=1, on_row=None):
    """Đọc một trang PO Able. Trả (số hợp đồng, dòng [dict], tổng SL, tổng tiền, ghi chú)."""
    angle = deskew_angle(img)
    W, H = img.size
    img = img.rotate(angle, resample=Image.BILINEAR, fillcolor=255) if abs(angle) > 1e-6 else img
    ys, xs = table_grid(img)
    if not ys or len(xs) < 7:
        return "", [], None, None, "không thấy khung bảng"
    # cột tính từ bên phải: ghi chú | thành tiền | đơn giá | SL | quy cách
    cols = {"ref": (xs[-2], xs[-1]), "amount": (xs[-3], xs[-2]), "price": (xs[-4], xs[-3]), "qty": (xs[-5], xs[-4]), "spec": (xs[-6], xs[-5])}
    ncol = (xs[1], xs[-6]) if len(xs) >= 8 else (xs[0], xs[-6])
    idx_rows = list(zip(ys[1:-1], ys[2:]))

    def read_row(span):
        y0, y1 = span

        def cell(key, cfg, shrink=10):
            a, b = cols[key]
            return _ocr(img.crop((a + shrink, y0 + 8, b - shrink, y1 - 8)), cfg)
        spec_t = cell("spec", SPEC)
        r = {"spec_t": spec_t, "digits": re.sub(r"\D", "", spec_t), "qty_t": [cell("qty", INT)], "price_t": [cell("price", NUM)],
             "amount_t": [cell("amount", NUM)], "ref_t": cell("ref", REF), "y": span}
        sol = _solve_from(r, idx, None)
        if not sol or sol[4] != "ok":  # cách đọc đầu chưa khớp: đọc lại từng ô bằng chế độ khác rồi mới kết luận
            r["qty_t"].append(cell("qty", "--psm 8 -c tessedit_char_whitelist=0123456789"))
            r["price_t"].append(cell("price", "--psm 8 -c tessedit_char_whitelist=0123456789,."))
            r["amount_t"].append(cell("amount", "--psm 8 -c tessedit_char_whitelist=0123456789,."))
        ink = img.crop((ncol[0] + 8, y0 + 8, ncol[1] - 8, y1 - 8)).point(lambda v: 255 if v < 150 else 0).getbbox()
        r["name_w"] = (ink[2] - ink[0]) if ink else 0
        if on_row:
            on_row()
        return r

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as ex:
        rows = list(ex.map(read_row, idx_rows))
    name_w = [r["name_w"] for r in rows]
    # dòng tổng (大写金额): không có quy cách, là dòng cuối
    total_q = total_a = None
    if rows and len(re.sub(r"\D", "", rows[-1]["spec_t"])) < 5:
        last = rows.pop()
        name_w.pop()
        tq = [int(re.sub(r"\D", "", x)) for x in last["qty_t"] if re.sub(r"\D", "", x)]
        ta = [v for x in last["amount_t"] for v in vnd_candidates(x)]
        total_q = tq[0] if tq else None
        total_a = ta[0] if ta else None
    # bản in (印刷纸管) hay không in (纸管): chữ Hán dài hơn ở ô tên; chỉ tin khi hai nhóm độ rộng tách biệt rõ
    in_flags = [None] * len(rows)
    if len(rows) >= 3 and max(name_w) > 0:
        lo, hi = min(name_w), max(name_w)
        if (hi - lo) / hi > 0.22:
            mid = (lo + hi) / 2
            in_flags = [w > mid for w in name_w]
    # số hợp đồng ở phía trên bảng
    po = ""
    try:
        top = ys[0]
        head = img.crop((int(W * 0.45), max(0, top - 330), int(W * 0.95), max(0, top - 10)))
        head = head.resize((head.width * 2, head.height * 2), Image.LANCZOS)
        txt = pytesseract.image_to_string(head, lang="eng", config="--psm 6")
        txt = re.sub(r"(?<=\d) (?=\d)", "", txt)
        found = re.findall(r"(?<!\d)(20\d{6}\s?[-–]\s?\d{5})(?!\d)", txt)
        po = re.sub(r"\s+", "", found[-1]).replace("–", "-") if found else ""
    except Exception:
        po = ""
    out = []
    for i, r in enumerate(rows, 1):
        qs = [int(re.sub(r"\D", "", x)) for x in r["qty_t"] if re.sub(r"\D", "", x) and len(re.sub(r"\D", "", x)) <= 7]
        qs = list(dict.fromkeys(qs))
        ps = list(dict.fromkeys(v for x in r["price_t"] for v in vnd_candidates(x)))
        ams = list(dict.fromkeys(v for x in r["amount_t"] for v in vnd_candidates(x)))
        sol = solve_row(qs, ps, ams, r["digits"], idx, in_flags[i - 1])
        ref = re.search(r"VN?\d{4}-\d{4}-\d{3}|20\d{2}-\d{3,4}-\d{3}", r["ref_t"]) or None
        y0, y1 = r["y"]
        # khung của dòng trên trang PO gốc (toạ độ 0..1 theo bề rộng/cao trang, đã bù góc xoay) để tô sáng khi chọn dòng
        box = [[round(px / W, 4), round(py / H, 4)] for px, py in (unrotate_point(x, y, angle, W, H) for x, y in ((xs[0], y0), (xs[-1], y0), (xs[-1], y1), (xs[0], y1)))]
        base = {"page": page_no, "idx": i, "spec_t": r["spec_t"], "ref": (ref.group(0) if ref else r["ref_t"]), "po": po, "box": box}
        if sol:
            item, qty, price, amount, how, nc = sol
            out.append({**base, "code": item["code"], "name": item["name"], "qty": qty, "price": price, "amount": amount, "read": how,
                        "read_note": "" if how == "ok" else "suy ra từ các ô còn lại, kiểm tra với PO"})
        else:
            got = []
            if r["spec_t"]:
                got.append(f"quy cách “{r['spec_t']}”")
            if qs:
                got.append(f"SL {qs[0]}")
            if ps:
                got.append(f"giá {ps[0]:,}")
            out.append({**base, "code": "", "name": "", "qty": 0, "price": 0, "amount": 0, "read": "loi",
                        "read_note": "Không đọc được dòng này, hãy nhập tay" + (f" (máy chỉ thấy: {', '.join(got)})" if got else "")})
    return po, out, total_q, total_a, ""


def read_able_pdf(core, path, catalog, scale=4, progress=None):
    """Đọc mọi trang PO Able dạng scan. Trả {rows, pages, check}. rows = danh sách dòng có trạng thái; check = câu nói về việc tổng có khớp PO.
    progress(text, fraction 0..1) được gọi trong lúc đọc để giao diện hiện tiến trình. [] nếu không phải bảng Able / không đọc được gì."""
    if core.pdfium is None or pytesseract is None:
        return {"rows": [], "pages": 0, "check": ""}
    idx = _catalog_index(catalog)
    if not idx:
        return {"rows": [], "pages": 0, "check": ""}
    import threading
    doc = core.pdfium.PdfDocument(path)
    total_pages = len(doc)
    rows, notes, pages = [], [], 0
    lock = threading.Lock()
    for n in range(total_pages):
        if progress:
            progress(f"Đang đọc trang {n + 1}/{total_pages}…", n / total_pages)
        img = core.auto_rotate_scan(doc[n].render(scale=scale).to_pil()).convert("L")
        done = [0]

        def on_row(n=n):
            with lock:
                done[0] += 1
                if progress:
                    progress(f"Đang đọc trang {n + 1}/{total_pages} · {done[0]} dòng đã xong", (n + min(0.95, done[0] / 40.0)) / total_pages)
        po, got, tq, ta, why = read_able_page(img, idx, n + 1, on_row)
        if not got:
            continue
        pages += 1
        sa = sum(r["amount"] for r in got)
        bad = sum(1 for r in got if r["read"] == "loi")
        if ta and abs(sa - ta) <= 1 and not bad:
            notes.append(f"Trang {n + 1}: {len(got)} dòng, tổng tiền khớp PO ✓")
        elif ta:
            notes.append(f"Trang {n + 1}: tổng tiền đọc được {sa:,.0f} ≠ tổng trên PO {ta:,.0f} — có dòng sai hoặc chưa đọc")
        rows += got
    if progress:
        progress("Đã đọc xong, đang kiểm tra…", 1.0)
    return {"rows": rows, "pages": pages, "check": "; ".join(notes)}


def page_row_boxes(core, path, page_idx, scale=2.5):
    """Khung (0..1 theo trang) của từng dòng hàng trên một trang PO Able, chỉ đo đường kẻ (không OCR, khoảng 1 giây).
    Dùng cho dòng của lô đọc từ trước khi có tính năng tô sáng hoặc lô mở lại từ hồ sơ đã lưu. [] nếu không thấy bảng."""
    if core.pdfium is None:
        return []
    doc = core.pdfium.PdfDocument(path)
    if not 0 <= page_idx < len(doc):
        return []
    img = core.auto_rotate_scan(doc[page_idx].render(scale=scale).to_pil()).convert("L")
    angle = deskew_angle(img)
    W, H = img.size
    img = img.rotate(angle, resample=Image.BILINEAR, fillcolor=255) if abs(angle) > 1e-6 else img
    ys, xs = table_grid(img)
    if not ys or len(xs) < 7:
        return []
    boxes = []
    for y0, y1 in zip(ys[1:-1], ys[2:]):
        pts = [unrotate_point(x, y, angle, W, H) for x, y in ((xs[0], y0), (xs[-1], y0), (xs[-1], y1), (xs[0], y1))]
        boxes.append([[round(px / W, 4), round(py / H, 4)] for px, py in pts])
    return boxes


# ------------------------------------------------------------------ PO scan kiểu ERP chữ Hán (AVG...): 物料编码 | 物料名称 | 规格型号 | 单位 | 数量 | 交货日期 | 单价 | 金额 | 价税合计
def _digits(t):
    return re.sub(r"\D", "", t or "")


def _edit1(a, b):
    """Hai chuỗi cùng độ dài, lệch tối đa 1 ký tự."""
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) <= 1


def read_cn_erp_page(img, catalog, desc_dims, po_prefix="", page_no=1, on_row=None):
    """Đọc một trang PO dạng bảng ERP chữ Hán có đường kẻ: mỗi dòng cao khác nhau, 9 cột. Trả (số PO, dòng, tổng tiền trên PO hoặc None, ghi chú)."""
    angle = deskew_angle(img)
    W, H = img.size
    img = img.rotate(angle, resample=Image.BILINEAR, fillcolor=255) if abs(angle) > 1e-6 else img
    prof = dark_profile(img, 0, 170, (int(W * 0.05), 0, int(W * 0.95), H))
    ys = runs([p > 0.5 for p in prof], 4)
    if len(ys) < 4:
        return "", [], None, "không thấy khung bảng"
    xs = runs([p > 0.6 for p in dark_profile(img, 1, 170, (0, ys[1] + 8, W, ys[2] - 8))], 5)
    if len(xs) != 10:
        return "", [], None, f"bảng có {len(xs) - 1} cột, không phải 9 cột"
    col = {k: (xs[i], xs[i + 1]) for i, k in enumerate(("code", "name", "spec", "unit", "qty", "date", "price", "amount", "total"))}

    def crop(key, y0, y1, shrink=8):
        a, b = col[key]
        return img.crop((a + shrink, y0 + 8, b - shrink, y1 - 8))

    po = ""
    try:  # số đơn ở phía trên bảng: 单据编号: CGDD-2609-0207
        head = img.crop((int(W * 0.1), max(0, ys[0] - 520), int(W * 0.62), max(0, ys[0] - 90)))
        head = head.resize((head.width * 2, head.height * 2), Image.LANCZOS)
        txt = pytesseract.image_to_string(head, lang="eng", config="--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-:")
        m = re.search(r"([A-Z0]{2,6})\s*-\s*(\d{4})\s*-\s*(\d{4})", txt)
        if m:
            pre = po_prefix or m.group(1).replace("0", "O")
            po = f"{pre}-{m.group(2)}-{m.group(3)}"
    except Exception:
        po = ""
    rows = []
    for y0, y1 in zip(ys[1:-2], ys[2:-1]):
        code_t = _ocr(crop("code", y0, y1), "--psm 6 -c tessedit_char_whitelist=0123456789.")
        spec_t = _ocr(crop("spec", y0, y1), "--psm 6 -c tessedit_char_whitelist=0123456789")
        qty_t = _ocr(crop("qty", y0, y1), INT)
        price_t = _ocr(crop("price", y0, y1), "--psm 7 -c tessedit_char_whitelist=0123456789,.")
        amt_t = _ocr(crop("amount", y0, y1), "--psm 7 -c tessedit_char_whitelist=0123456789,.")
        rows.append({"code_t": re.sub(r"\s+", "", code_t), "spec_t": spec_t, "qty_t": qty_t, "price_t": price_t, "amount_t": amt_t, "y": (y0, y1)})
        if on_row:
            on_row()
    total = None
    try:
        tt = _ocr(crop("amount", ys[-2], ys[-1]), "--psm 7 -c tessedit_char_whitelist=0123456789,.")
        total = int(_digits(tt)) if _digits(tt) else None
    except Exception:
        total = None
    out = []
    by_code = {str(it.get("code") or ""): it for it in catalog if it.get("code")}
    for i, r in enumerate(rows, 1):
        qty = int(_digits(r["qty_t"]) or 0)
        price = int(_digits(r["price_t"]) or 0)
        amt = int(_digits(r["amount_t"]) or 0)
        nums = re.findall(r"\d+", r["spec_t"].replace("\n", " "))
        want = sorted(float(x) for x in nums)[:3] if len(nums) >= 3 else []
        how = "ok"
        if qty and price and not amt:
            amt, how = qty * price, "suy_ra"
        if qty and amt and (not price or qty * price != amt):
            if amt % qty == 0:
                price, how = amt // qty, "suy_ra"
            elif price and amt % price == 0:
                qty, how = amt // price, "suy_ra"
        elif price and amt and not qty and amt % price == 0:
            qty, how = amt // price, "suy_ra"
        # mặt hàng: mã liệu (lệch tối đa 1 ký tự) nhưng kích thước trong quy cách phải khớp; không có mã thì theo kích thước
        def dims_ok(it):
            d2 = sorted(float(x) for x in desc_dims(it.get("name", "")))[:3]
            return (not want) or (not d2) or d2 == want
        code_n = r["code_t"]
        item = by_code.get(code_n)
        if item is None and code_n:
            item = next((it for c, it in by_code.items() if _edit1(c, code_n)), None)
        if item is not None and not dims_ok(item):
            item = None
        if item is None and want:
            cands = [it for it in catalog if dims_ok(it) and desc_dims(it.get("name", ""))]
            item = next((it for it in cands if it.get("price") and price and abs(float(it["price"]) - price) <= max(1, price * 0.02)), None) or (cands[0] if len(cands) == 1 else None)
            if item is not None:
                how = "suy_ra" if how == "ok" else how
        y0, y1 = r["y"]
        box = [[round(px / W, 4), round(py / H, 4)] for px, py in (unrotate_point(x, y, angle, W, H) for x, y in ((xs[0], y0), (xs[-1], y0), (xs[-1], y1), (xs[0], y1)))]
        base = {"page": page_no, "idx": i, "po": po, "box": box, "spec_t": r["spec_t"], "ref": ""}
        if item is not None and qty > 0 and price > 0:
            out.append({**base, "code": str(item.get("code") or code_n), "name": item["name"], "qty": qty, "price": price, "amount": qty * price, "read": how,
                        "read_note": "" if how == "ok" else "suy ra từ các ô còn lại, kiểm tra với PO", "_known": item})
        else:
            got = [t for t in (f"mã “{code_n}”" if code_n else "", f"quy cách {'x'.join(nums)}" if nums else "", f"SL {qty}" if qty else "", f"giá {price:,}" if price else "") if t]
            out.append({**base, "code": code_n, "name": "", "qty": qty, "price": price, "amount": qty * price, "read": "loi",
                        "read_note": "Không đọc được hoặc chưa có mặt hàng này trong danh mục khách" + (f" (máy thấy: {', '.join(got)})" if got else "")})
    return po, out, total, ""


def read_cn_erp_pdf(core, path, catalog, po_pattern="", scale=4, progress=None):
    """PO scan kiểu ERP chữ Hán nhiều trang (mỗi trang một đơn). Trả {rows, pages, check} như read_able_pdf."""
    if core.pdfium is None or pytesseract is None:
        return {"rows": [], "pages": 0, "check": ""}
    prefix = ""
    m = re.match(r"(?:\(\?<![^)]*\))?([A-Za-z]{2,6})", po_pattern or "")
    if m:
        prefix = m.group(1)
    doc = core.pdfium.PdfDocument(path)
    n_pages = len(doc)
    rows, notes, pages = [], [], 0
    for n in range(n_pages):
        if progress:
            progress(f"Đang đọc trang {n + 1}/{n_pages}…", n / n_pages)
        img = core.auto_rotate_scan(doc[n].render(scale=scale).to_pil()).convert("L")
        po, got, total, why = read_cn_erp_page(img, catalog, core.desc_dims, prefix, n + 1)
        if not got:
            continue
        pages += 1
        s = sum(r["amount"] for r in got)
        if total and s == total and not any(r["read"] == "loi" for r in got):
            notes.append(f"Trang {n + 1} ({po}): {len(got)} dòng, tổng tiền khớp PO ✓")
        elif total:
            notes.append(f"Trang {n + 1} ({po}): tổng đọc được {s:,} ≠ tổng trên PO {total:,}: có dòng sai hoặc chưa đọc")
        rows += got
    if progress:
        progress("Đã đọc xong, đang kiểm tra…", 1.0)
    return {"rows": rows, "pages": pages, "check": "; ".join(notes)}


# ------------------------------------------------------------------ PO có lớp chữ (Quang Ích, Best...): tìm vị trí dòng theo mã hàng
def _to_view(x, y, crop, rot):
    """Điểm (x, y) trong hệ tọa độ PDF (gốc dưới-trái) -> (0..1, 0..1) trên ảnh trang đã xoay như khi xem (gốc trên-trái)."""
    l, b, r, t = crop
    nx, ny = (x - l) / max(1e-6, r - l), (y - b) / max(1e-6, t - b)
    if rot == 90:
        return ny, nx
    if rot == 180:
        return 1 - nx, ny
    if rot == 270:
        return 1 - ny, 1 - nx
    return nx, 1 - ny


def text_code_boxes(core, path, codes):
    """Vị trí các dòng hàng trên PO PDF có lớp chữ, tìm theo mã hàng: {mã: [(trang 0.., khung 4 điểm 0..1), ...]} xếp từ trên xuống.
    Khung trải hết các chữ cùng hàng với mã (mã, tên, SL, tiền, ngày giao) để tô sáng cả dòng. Không cần OCR, rất nhanh.
    Mã gặp nhiều lần (cùng mã khác ngày giao) thì có nhiều khung theo thứ tự trên PO. PDF scan (không có chữ) -> {}."""
    codes = [c for c in dict.fromkeys(str(c or "").strip() for c in codes) if len(c) >= 4]
    if not codes or core.pdfium is None or not str(path or "").lower().endswith(".pdf"):
        return {}
    out = {c: [] for c in codes}
    doc = core.pdfium.PdfDocument(path)
    for pi in range(len(doc)):
        page = doc[pi]
        tp = page.get_textpage()
        n = tp.count_chars()
        if n <= 0:
            continue
        try:
            crop = page.get_cropbox()
        except Exception:  # noqa: BLE001
            crop = (0, 0, page.get_width(), page.get_height())
        rot = int(page.get_rotation() or 0) % 360
        cb = [tp.get_charbox(i) for i in range(n)]
        solid = [(l, b, r, t) for (l, b, r, t) in cb if r > l and t > b]
        for code in codes:
            s = tp.search(code, match_case=False)
            while True:
                hit = s.get_next()
                if not hit:
                    break
                i0, cnt = hit
                mine = [x for x in cb[i0:i0 + cnt] if x[2] > x[0] and x[3] > x[1]]
                if not mine:
                    continue
                y0, y1 = min(x[1] for x in mine), max(x[3] for x in mine)
                tol = (y1 - y0) * 0.35
                row = [x for x in solid if y0 - tol <= (x[1] + x[3]) / 2 <= y1 + tol]
                l = min(x[0] for x in row) - 3
                r = max(x[2] for x in row) + 3
                b, t = min(x[1] for x in row) - 2, max(x[3] for x in row) + 2
                box = [[round(v, 4) for v in _to_view(px, py, crop, rot)] for px, py in ((l, t), (r, t), (r, b), (l, b))]
                out[code].append((pi, box, -t))
    return {c: [(p, bx) for p, bx, _k in sorted(v, key=lambda z: (z[0], z[2]))] for c, v in out.items() if v}


def text_item_boxes(core, path, items):
    """(trang 0.., khung) cho từng dòng `items` theo mã hàng trên PO có lớp chữ; dòng thứ k cùng mã lấy chỗ mã đó xuất hiện lần thứ k.
    Dòng không có mã hoặc không tìm thấy -> None."""
    found = text_code_boxes(core, path, [it.get("ma_sp") for it in items])
    seen, res = {}, []
    for it in items:
        code = str(it.get("ma_sp") or "").strip()
        hits = found.get(code) or []
        k = seen.get(code, 0)
        seen[code] = k + 1
        res.append(hits[k] if k < len(hits) else (hits[-1] if hits else None))
    return res


# ------------------------------------------------------------------ PO bảng kẻ ô có dòng tiêu đề cột (Korg): tìm cột theo chữ tiêu đề
def parse_amount(t):
    """Số trên PO dạng '2,800.00' / '16,800,000' / '3.000,00' -> số nguyên (bỏ phần thập phân 1-2 chữ số cuối). Không đọc được thì 0."""
    t = re.sub(r"[^\d.,]", "", t or "").strip(".,")
    if not t:
        return 0
    m = re.match(r"^(.*\d)[.,]\d{1,2}$", t)  # dấu ngăn cuối đứng trước 1-2 chữ số: phần thập phân (.00)
    if m:
        t = m.group(1)
    d = re.sub(r"\D", "", t)
    return int(d) if d else 0


def labelled_po_date(text):
    """Ngày PO ghi sau nhãn 'Date' / 'Ngày' (bỏ 'Delivery Date', 'Print'): '04/2/2026' -> '04/02/2026'. Không thấy thì ''."""
    for m in re.finditer(r"(?<![A-Za-z])(?:Date|Ng[àa]y)\s*[:.]?\s*(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(20\d{2})(?!\d)", text or "", re.I):
        if re.search(r"(?:Delivery|Dlv|Giao)\s*$", (text or "")[max(0, m.start() - 12):m.start()], re.I):
            continue
        return f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3)}"
    return ""


_HEAD_KEYS = (  # (cột, mẫu chữ ở ô tiêu đề); thứ tự = ưu tiên khi một ô khớp nhiều mẫu
    ("price", r"unit\s*price|đơn\s*giá|don\s*gia|u/?p"),
    ("amount", r"amount|thành\s*tiền|thanh\s*tien"),
    ("qty", r"q'?\s*ty|quantity|số\s*lượng|so\s*luong|^sl$"),
    ("code", r"^\W*(?:item\s*)?(?:code|cd)\W*$|mã\s*hàng|ma\s*hang|part\s*no"),
    ("desc", r"desc|tên\s*hàng|ten\s*hang|diễn\s*giải"),
)


def _header_cols(img, ys, xs_of):
    """Tìm dòng tiêu đề của bảng: dòng mà OCR các ô ra đủ cột mã hàng, SL và (đơn giá hoặc thành tiền). Trả (chỉ số dòng, {cột: (x0, x1)})."""
    for i, (y0, y1) in enumerate(zip(ys, ys[1:])):
        if not 40 <= y1 - y0 <= 260:
            continue
        xs = xs_of(y0, y1)
        if len(xs) < 5:
            continue
        cols = {}
        for a, b in zip(xs, xs[1:]):
            t = re.sub(r"\s+", " ", _ocr(img.crop((a + 6, y0 + 6, b - 6, y1 - 6)), "--psm 6")).strip().lower()
            for k, pat in _HEAD_KEYS:
                if k not in cols and t and re.search(pat, t, re.I):
                    cols[k] = (a, b)
                    break
        if {"code", "qty"} <= set(cols) and ({"price", "amount"} & set(cols)):
            return i, cols
    return None, {}


def read_header_grid_page(img, catalog, page_no=1):
    """Đọc một trang PO bảng kẻ ô có dòng tiêu đề cột. Trả (dòng [dict như read_cn_erp_page], tổng tiền trên PO hoặc None, chữ phần đầu trang)."""
    angle = deskew_angle(img)
    W, H = img.size
    img = img.rotate(angle, resample=Image.BILINEAR, fillcolor=255) if abs(angle) > 1e-6 else img
    ys = runs([p > 0.4 for p in dark_profile(img, 0, 170, (int(W * 0.05), 0, int(W * 0.95), H))], 4)

    def xs_of(y0, y1):
        return runs([p > 0.6 for p in dark_profile(img, 1, 170, (0, y0 + 8, W, max(y0 + 9, y1 - 8)))], 5)

    hi, cols = _header_cols(img, ys, xs_of)
    if hi is None:
        return [], None, ""
    head_txt = ""
    try:  # phần đầu trang trên bảng: số PO, ngày PO
        top = img.crop((0, 0, W, ys[hi]))
        head_txt = pytesseract.image_to_string(top, lang="eng", config="--psm 4")
    except Exception:
        head_txt = ""
    by_code = {re.sub(r"\s+", "", str(it.get("code") or "")): it for it in catalog if it.get("code")}
    out, total = [], None
    for y0, y1 in zip(ys[hi + 1:], ys[hi + 2:]):
        if y1 - y0 < 30:
            continue
        def cell(k, cfg):
            a, b = cols[k]
            return _ocr(img.crop((a + 8, y0 + 8, b - 8, y1 - 8)), cfg)
        code_t = re.sub(r"[\s|\[\](){}]", "", cell("code", "--psm 7"))
        amt = parse_amount(cell("amount", NUM)) if "amount" in cols else 0
        if not re.search(r"\d", code_t) or re.search(r"total|tổng|cộng", code_t + " " + (cell("desc", "--psm 7") if "desc" in cols else ""), re.I):
            if amt:
                total = amt
            break
        qty = parse_amount(cell("qty", NUM))
        price = parse_amount(cell("price", NUM)) if "price" in cols else 0
        item = by_code.get(code_t)
        if item is None:
            near = [it for c, it in by_code.items() if _edit1(c, code_t) or (_digits(c) and _digits(c) == _digits(code_t))]
            item = near[0] if len(near) == 1 else None
        how = "ok"
        if item is not None:
            learned = int(float(item.get("price") or 0))
            if not (qty and price and amt and qty * price == amt):  # có ô đọc hỏng: suy từ các ô còn lại, giá đã học làm mốc
                p = price if price and (not learned or price == learned) else learned
                if p and amt and amt % p == 0:
                    qty, price = amt // p, p
                elif p and qty:
                    price, amt = p, qty * p
                how = "suy_ra"
        y_box = [[round(xx / W, 4), round(yy / H, 4)] for xx, yy in (unrotate_point(x, y, angle, W, H)
                 for x, y in ((min(a for a, _ in cols.values()), y0), (max(b for _, b in cols.values()), y0),
                              (max(b for _, b in cols.values()), y1), (min(a for a, _ in cols.values()), y1)))]
        base = {"page": page_no, "idx": len(out) + 1, "po": "", "box": y_box, "ref": ""}
        if item is not None and qty > 0 and price > 0:
            out.append({**base, "code": str(item.get("code")), "name": item["name"], "qty": qty, "price": price, "amount": qty * price, "read": how,
                        "read_note": "" if how == "ok" else "suy ra từ các ô còn lại, kiểm tra với PO", "_known": item})
        else:
            got = [t for t in (f"mã “{code_t}”", f"SL {qty}" if qty else "", f"giá {price:,}" if price else "") if t]
            out.append({**base, "code": code_t, "name": "", "qty": qty, "price": price, "amount": qty * price, "read": "loi",
                        "read_note": "Không đọc được hoặc chưa có mặt hàng này trong danh mục khách (máy thấy: " + ", ".join(got) + ")"})
    return out, total, head_txt


def read_header_grid_pdf(core, path, catalog, po_pattern="", scale=4, progress=None):
    """PO scan bảng kẻ ô có dòng tiêu đề cột (Korg). Trả {rows, pages, check, po, po_date}; trang không có bảng (VD bản in ERP kèm theo) bỏ qua."""
    if core.pdfium is None or pytesseract is None:
        return {"rows": [], "pages": 0, "check": ""}
    doc = core.pdfium.PdfDocument(path)
    n_pages = min(len(doc), 10)
    rows, notes, pages, po, po_date = [], [], 0, "", ""
    for n in range(n_pages):
        if progress:
            progress(f"Đang đọc trang {n + 1}/{n_pages}…", n / n_pages)
        img = core.auto_rotate_scan(doc[n].render(scale=scale).to_pil()).convert("L")
        got, total, head = read_header_grid_page(img, catalog, n + 1)
        if not got:
            continue
        pages += 1
        page_po = ""
        if po_pattern:
            try:
                fixed = re.sub(r"[Oo](?=\d)|(?<=\d)[Oo]", "0", head)  # OCR đọc số 0 thành chữ O ('HTO1')
                found = list(re.finditer(po_pattern, head, re.I)) or list(re.finditer(po_pattern, fixed, re.I))
            except re.error:
                found = []
            if found:
                page_po = re.sub(r"\s+", " ", found[0].group(0)).strip()
        po, po_date = po or page_po, po_date or labelled_po_date(head)
        for r in got:
            r["po"] = page_po or po
        s = sum(r["amount"] for r in got)
        if total and s == total and not any(r["read"] == "loi" for r in got):
            notes.append(f"Trang {n + 1}: {len(got)} dòng, tổng tiền khớp PO ✓")
        elif total:
            notes.append(f"Trang {n + 1}: tổng đọc được {s:,} ≠ tổng trên PO {total:,}: có dòng sai hoặc chưa đọc")
        rows += got
    if progress:
        progress("Đã đọc xong, đang kiểm tra…", 1.0)
    return {"rows": rows, "pages": pages, "check": "; ".join(notes), "po": po, "po_date": po_date}
