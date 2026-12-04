"""Trạng thái một lô hàng đang làm trong giao diện mới. Thuần Python (không Qt) để test được.

Mọi tính toán/đọc/xuất/lưu đều gọi các hàm lot_* của lõi (`core` = hongthien_desktop_app),
nên giao diện và các kiểm thử dùng chung một đường xử lý.
"""

import datetime
import re
import os


class Lot:
    def __init__(self, core, store):
        self.core, self.store = core, store
        self.reset(None)

    # ---- khởi tạo / đổi khách -------------------------------------------------
    def reset(self, customer):
        self.customer = customer
        self.items = []
        self.po_dates = {}
        self.schedules = None  # Shirai: các ngày giao của PO {ngày: {dateStr, items}}
        self.selected_dates = []  # ngày giao được chọn để khai; chọn nhiều ngày = một invoice, một tờ khai
        self.record_id = None  # mã hồ sơ đang sửa (None = hồ sơ mới)
        self.po_files = []  # file PO gốc đã nạp (được lưu cùng chứng từ)
        self.read_text = ""  # câu tóm tắt kết quả đọc PO (hiện ở đầu bước ③)
        self.rule_note = ""
        self.po_auto, self.po_touched = False, False
        self.pxk_auto, self.pxk_touched = False, False  # số PXK tự điền (số lớn nhất + 1) / người dùng đã tự sửa
        self.exported = {}  # ô chứng từ của hồ sơ (vat, pxk, pkl, tk) -> file
        self.files = []  # mọi file đã xuất trong lô này, để hiển thị
        self.saved = False
        self.skip_h = False  # Kodi: Invoice không lấy cột Thành Tiền
        self.tk_files = []  # bước ⑤: file tờ khai nháp đã nạp (bản sao nằm trong thư mục lô sau lần kiểm tra đầu)
        self.tk_paste = ""  # bước ⑤: tờ khai dán từ clipboard (chưa lưu thành file)
        self.tk_tol = 0.0  # không cho phép sai số
        self.tk_result = None  # kết quả lần kiểm tra gần nhất (tokhai_check.run_check)
        self._field_docs = (None, {})  # (khóa, {ô bước ④: [chứng từ dùng ô đó]}): tính một lần cho mỗi khách / bộ chứng từ
        self.form = {"doc_date": datetime.date.today().strftime("%Y-%m-%d"), "po": "", "po_date": "", "pxk": "", "hd": "", "tk": "", "tk_nhap": ""}
        if customer:
            self.apply_defaults()

    def apply_defaults(self):
        d = self.core.lot_defaults(self.customer)
        self.form.update(xe=d["xe"], driver=d["driver"], ldd=d["ldd"], tare=d["tare"], pay_days=d["pay_days"],
                         delivery=d["delivery"], luong=d["luong"])

    def fill_next_po(self):
        """Khách có công thức số PO (poGen, VD Betterial HT202610 + số thứ tự): PO còn trống thì điền số kế tiếp và gán cho các dòng chưa có số PO."""
        if str(self.form.get("po", "")).strip() or self.po_touched or self.record_id or not self.customer:
            return
        nxt = self.store.next_po_number(self.customer, self.form.get("doc_date", ""))
        if nxt:
            self.form["po"], self.po_auto = nxt, True
            for it in self.items:
                if not str(it.get("po") or "").strip():
                    it["po"] = nxt

    def fill_next_pxk(self):
        """Số PXK còn trống thì điền số kế tiếp (lớn nhất đã có + 1); người dùng sửa tay thì không điền lại."""
        if str(self.form.get("pxk", "")).strip() or self.pxk_touched or self.record_id:
            return
        nxt = self.store.next_pxk()
        if nxt:
            self.form["pxk"], self.pxk_auto = nxt, True

    def fill_vehicle_defaults(self):
        """Biển số, lái xe còn trống: lấy cặp cố định của khách (nếu có), không thì 1 cặp ngẫu nhiên trong danh sách.
        Chỉ trống một ô thì lấy ô kia theo đúng cặp (lái xe nào thì biển số đó)."""
        if not self.customer:
            return
        drv, xe = str(self.form.get("driver", "")).strip(), str(self.form.get("xe", "")).strip()
        if drv and xe:
            return
        pair = (self.core.vehicle_pair_of(drv, xe) if (drv or xe) else None) or self.core.pick_vehicle(self.customer)
        if not drv:
            self.form["driver"] = pair.get("driver", "")
        if not xe:
            self.form["xe"] = pair.get("xe", "")

    def match_vehicle(self, key):
        """Người dùng vừa sửa tay lái xe (hoặc biển số): nếu có trong danh sách cặp xe thì ô kia đổi theo đúng cặp. Trả True nếu có đổi."""
        other = "xe" if key == "driver" else "driver"
        val = str(self.form.get(key, "")).strip()
        pair = self.core.vehicle_pair_of(val, "") if key == "driver" else self.core.vehicle_pair_of("", val)
        if not pair or self.core._vkey(pair[other]) == self.core._vkey(self.form.get(other, "")):
            return False
        self.form[other] = pair[other]
        return True

    def select_customer(self, customer):
        if customer != self.customer:
            self.reset(customer)

    @property
    def profile(self):
        return self.core.PROFILES[self.customer]

    @property
    def is_best(self):
        return bool(self.customer) and self.core.is_best_docset(self.profile)

    @property
    def fixed_order(self):
        """Khách chỉ đặt một mã hàng cố định (VD Sunlu): không đọc file PO, chỉ xác nhận số PO, số lượng, đơn giá."""
        return bool(self.customer) and self.customer not in self.core.BUILTIN_CUSTOMERS and self.core.is_fixed_order(self.profile)

    def fixed_defaults(self):
        """Số PO kế tiếp (3 phần), ngày PO, số lượng và đơn giá gần nhất để điền sẵn."""
        return self.core.lot_fixed_order_defaults(self.store, self.customer)

    def confirm_fixed_order(self, po, po_date, qty, price):
        """Tạo lô một dòng hàng từ số liệu người dùng xác nhận. Ném ValueError (tiếng Việt) nếu thiếu/sai."""
        po = str(po or "").strip()
        items = self.core.lot_fixed_order_items(self.store, self.customer, po, qty, price, self.form.get("tare", ""))
        self.items = items
        self.form["po"], self.form["po_date"] = po, str(po_date or "").strip()
        self.po_dates = {po: self.form["po_date"]}
        self.po_touched, self.po_auto = True, False
        self.schedules, self.selected_dates, self.po_files = None, [], []
        it = items[0]
        self.read_text = f"Đơn {po}: {it['ten_sp']} — {it['qty']:,} {it.get('unit', '')} × {it['price']:,} đ."
        self.saved = False
        return items

    @property
    def pick_items(self):
        """Khách ít mã hàng (VD Inoac, cờ pickItems): PO không đọc được hoặc đọc chưa chắc thì người dùng chọn mã trong danh mục."""
        return bool(self.customer) and self.customer not in self.core.BUILTIN_CUSTOMERS and self.core.is_pick_items(self.profile)

    @property
    def no_po(self):
        """Khách không có PO đầu vào (VD Betterial, cờ noPo): bước ② không quét PO, chọn mã + số lượng; số PO tự tạo theo poGen."""
        return bool(self.customer) and self.customer not in self.core.BUILTIN_CUSTOMERS and self.core.is_no_po(self.profile)

    def no_po_defaults(self):
        """Số PO kế tiếp theo công thức của khách (VD HT20260901) và ngày PO hôm nay (dd/mm/yyyy)."""
        po = self.store.next_po_number(self.customer, self.form.get("doc_date", "")) if self.customer else ""
        return {"po": po, "po_date": datetime.date.today().strftime("%d/%m/%Y")}

    def pick_choices(self):
        """Các mã của khách để chọn: [{code, name, price, price_from}] (giá = giá của hồ sơ gần nhất có mã đó, chưa có thì giá danh mục)."""
        out = []
        for it in self.store.items_for_customer(self.customer) or []:
            rec, last = self.core.last_fixed_order(self.store, self.customer, it)
            price = (last or {}).get("price") or it.get("price") or 0
            out.append({"code": str(it.get("code") or it.get("name")), "name": it.get("name", ""), "price": price,
                        "price_from": "hồ sơ gần nhất" if last else "danh mục khách"})
        return out

    def confirm_pick(self, picks, po, po_date="", pr=""):
        """Lô gồm các mã người dùng chọn: picks = [(mã, SL, đơn giá)]. Ném ValueError (tiếng Việt) nếu thiếu/sai."""
        po, po_date = str(po or "").strip(), str(po_date or "").strip()
        if po_date and not self.core._parse_dmy(po_date):
            raise ValueError("Ngày PO phải dạng dd/mm/yyyy.")
        items = self.core.lot_pick_items(self.store, self.customer, picks, po, self.form.get("tare", ""), pr)
        self.items = items
        self.form["po"], self.form["po_date"] = po, po_date
        self.po_dates = {po: po_date}
        self.po_touched, self.po_auto = True, False
        self.schedules, self.selected_dates = None, []
        self.read_text = f"PO {po}: chọn mã bằng tay " + "; ".join(f"{it['ten_sp']} — {it['qty']:,} × {it['price']:,} đ" for it in items) + "."
        self.saved = False
        return items

    @property
    def contract_order(self):
        """Khách không gửi PO (VD Deli): Hồng Thiên lập Sale Contract, nhập số hợp đồng rồi tra mã thêm dòng hàng bằng tay."""
        return bool(self.customer) and self.customer not in self.core.BUILTIN_CUSTOMERS and self.core.is_contract_order(self.profile)

    def contract_defaults(self):
        return self.core.lot_contract_defaults(self.store, self.customer, self.form.get("doc_date", ""))

    def confirm_contract(self, po, po_date):
        """Đặt số hợp đồng (dùng làm số PO của lô) + ngày hợp đồng; gán số này cho các dòng hàng đã có. Ném ValueError nếu thiếu."""
        po, po_date = str(po or "").strip(), str(po_date or "").strip()
        if not po:
            raise ValueError("Chưa có số hợp đồng.")
        if po_date and not self.core._parse_dmy(po_date):
            raise ValueError("Ngày hợp đồng phải dạng dd/mm/yyyy.")
        self.form["po"], self.form["po_date"] = po, po_date
        self.po_dates = {po: po_date}
        self.po_touched, self.po_auto = True, False
        self.schedules, self.selected_dates, self.po_files = None, [], []
        for it in self.items:
            it["po"] = po
        self.read_text = f"Sale Contract {po} ngày {po_date}: thêm dòng hàng bằng nút “Tra mã để thêm dòng”."
        self.saved = False

    @property
    def multi_po(self):
        """Khách gom nhiều PO một lô (khách đã học)."""
        return bool(self.customer) and self.customer not in self.core.BUILTIN_CUSTOMERS

    # ---- nạp PO ----------------------------------------------------------------
    def read_po(self, path, append=False, progress=None):
        """Đọc PO (chạy được ở luồng nền: không đụng trạng thái). Trả kết quả để `apply_po` áp dụng.
        progress(text, fraction) báo tiến trình đọc (nếu có)."""
        res = self.core.lot_load_po(self.store, path, self.customer, self.form.get("tare", ""), self.items, append, self.po_dates, progress)
        res["path"], res["append"] = path, append
        return res

    def apply_po(self, res):
        if not res["ok"]:
            return False
        if res["customer"] != self.customer:  # app tự nhận ra khách theo nội dung file
            self.customer = res["customer"]
            self.apply_defaults()
        if res.get("path"):
            self.po_files = (self.po_files if res.get("append") else []) + [res["path"]]
        self.items = res["items"]
        catalog = self.store.items_for_customer(self.customer) if self.customer else []
        self.rule_note = ""
        if res.get("raw_text") and self.customer and self.customer not in self.core.BUILTIN_CUSTOMERS:
            self.core.attach_sources(self.items, res["raw_text"])  # dòng PO gốc của từng dòng hàng: để chọn lại số đúng khi máy đọc sai
            rules = self.store.read_rules(self.customer)
            if rules:
                fixed = self.core.apply_read_rules(self.items, rules)
                self.core.lot_recalc(self.items, self.customer, self.form.get("tare", ""))
                self.rule_note = f"Đã đọc theo quy tắc đã học cho khách này (sửa {fixed} dòng)." if fixed else "Đã áp quy tắc đọc đã học cho khách này."
        self.core.lot_fix_code_names(self.store, self.customer, self.items)  # mã bị điền nhầm vào ô tên -> chuyển sang ô mã
        self.core.lot_recalc(self.items, self.customer, self.form.get("tare", ""))
        self.core.mark_read(self.items, catalog)
        for it in self.items:  # nhớ file PO và trang của từng dòng để mở đúng chỗ khi cần soát
            it.setdefault("po_file", res.get("path") or "")
        rep = res.get("read_report") or self.core.read_report(self.items, res.get("po_check", ""))
        po_tag = f"PO {res['po']}: " if res.get("po") and not res.get("read_report") else ""
        self.read_text = po_tag + rep.get("text", "") + ((" " + self.rule_note) if self.rule_note else "")  # luôn báo đọc được hay không, kể cả PO có lớp chữ
        self.po_dates = res["po_dates"]
        self.form["po"] = res["po"] or self.form["po"]
        if res["po_date"]:
            self.form["po_date"] = res["po_date"]
        if res["schedules"]:
            self.schedules = res["schedules"]
            self.selected_dates = list(self.schedules)  # mặc định: cả PO là một invoice
        else:
            self.schedules, self.selected_dates = None, []
        self.record_id = None
        self.saved = False
        self.apply_suppliers()
        return True

    # ---- Shirai: nhà cung ứng theo nhóm hàng + tên theo khách hàng (ERP) --------------------------------------------------
    @property
    def is_shirai(self):
        return self.customer == "shirai"

    @staticmethod
    def ncu_ident(code):
        """Mã định danh nhà cung ứng nằm trong mã ERP: TM91177-001-00124 -> 91177 (cùng tên sản phẩm mà khác nhà cung ứng thì khác mã định danh)."""
        m = re.match(r"[A-Za-z]{2}(\d{5})-", str(code or "").strip())
        return m.group(1) if m else ""

    def apply_suppliers(self):
        """Mỗi dòng Shirai: nhóm hàng, tên theo khách hàng (ERP, không có thì tên đã nhập tay) thay cho tên hàng, nhà cung ứng theo mã định danh của mã ERP."""
        if not self.is_shirai:
            return
        st = self.store
        for it in self.items:
            code = str(it.get("ma_sp") or "").strip()
            goc = it.setdefault("ten_goc", it.get("ten_sp") or "")  # tên trên PO, trước khi thay bằng tên theo khách hàng
            it.setdefault("ncu_nhom", st.shirai_group(goc))
            ten, _src = st.shirai_ten_kh(code, goc)
            it["ten_kh"] = ten
            if ten:
                it["ten_sp"] = ten
                it["ten_hq"] = ten
            ident = self.ncu_ident(code)
            it["ncu_id"] = ident
            it["ncu"] = (st.supplier_pref.get("id:" + ident) if ident else "") or st.supplier_pref.get("ma:" + code) or ""

    def ncu_groups(self):
        """[(mã nhóm, tên nhóm, [chỉ số dòng])] theo thứ tự carton, inner, pad, khác; chỉ nhóm có dòng."""
        out = []
        for key, label in self.store.SHIRAI_GROUPS:
            idx = [i for i, it in enumerate(self.items) if it.get("ncu_nhom") == key]
            if idx:
                out.append((key, label, idx))
        return out

    def set_ident_supplier(self, ident, name, code=""):
        """Chọn nhà cung ứng cho một mã định danh (mọi mã cùng định danh dùng chung, nhớ cho lô sau). Mã không có định danh thì nhớ theo mã."""
        key = ("id:" + ident) if ident else ("ma:" + str(code or ""))
        if name:
            self.store.supplier_pref[key] = name
        else:
            self.store.supplier_pref.pop(key, None)
        self.store.save_catalog()
        self.apply_suppliers()
        self.saved = False

    def set_ten_kh(self, code, name, goc=""):
        self.store.set_ten_kh_tay(code, name, goc)
        self.apply_suppliers()
        self.saved = False

    def ncu_blockers(self):
        """Những việc phải xong trước khi sang bước sau (Shirai): tên theo khách hàng của từng mã, nhà cung ứng của từng mã định danh."""
        if not self.is_shirai or not self.items:
            return []
        out = []
        missing = sorted({str(it.get("ma_sp") or "") or f"(không mã) {str(it.get('ten_goc') or '')[:30]}" for it in self.items if not it.get("ten_kh")})
        if missing:
            out.append(f"Chưa có tên theo khách hàng trong ERP cho {len(missing)} mã ({', '.join(missing[:4])}{'…' if len(missing) > 4 else ''}). Nhập tên rồi mới xuất được.")
        if not self.store.suppliers:
            out.append("Chưa có nhà cung ứng nào trong danh sách: bấm “Quản lý nhà cung ứng” để thêm.")
        else:
            nogo = sorted({it.get("ncu_id") or str(it.get("ma_sp") or "(không mã)") for it in self.items if not it.get("ncu")})
            if nogo:
                out.append(f"Chưa chọn nhà cung ứng cho mã định danh: {', '.join(nogo[:6])}{'…' if len(nogo) > 6 else ''}.")
        return out

    def set_dates(self, keys):
        """Chọn các ngày giao để khai (invoice và tờ khai chỉ gồm những ngày này). Ném ValueError nếu không chọn ngày nào."""
        keys = [k for k in (self.schedules or {}) if k in keys]
        if not keys:
            raise ValueError("Phải chọn ít nhất một ngày giao để khai.")
        self.selected_dates = keys
        self.items = self.core.lot_merge_dates(self.schedules, keys)
        self.apply_suppliers()
        self.saved = False

    # ---- dòng hàng -------------------------------------------------------------
    def new_item_values(self):
        return self.core.lot_item_defaults(self.customer, str(self.form.get("po", "")).split(" + ")[-1], self.form.get("tare", ""))

    def save_item(self, vals, idx=None):
        base = self.items[idx] if idx is not None else None
        item = self.core.lot_item_from_values(self.store, self.customer, vals, self.form.get("tare", ""), base)
        if base is None:
            item["read"] = "tay"  # dòng thêm bằng tay
        elif base.get("read") in ("loi", "suy_ra"):
            item["read"], item["read_note"] = "tay", "Đã nhập/sửa tay"  # người dùng đã xác nhận dòng máy không đọc chắc
        if idx is None:
            self.items.append(item)
        else:
            self.items[idx] = item
        code = str(item.get("ma_sp") or "").strip()
        if code:  # cùng mã hàng ở các dòng/PO khác trong lô: dùng ngay SL/kiện và kg/chiếc vừa sửa để file xuất ra không còn số cũ
            for j, other in enumerate(self.items):
                if other is not item and str(other.get("ma_sp") or "").strip() == code and (float(item.get("div") or 0) > 0 or float(item.get("kg") or 0) > 0):
                    if float(item.get("div") or 0) > 0:
                        other["div"] = item["div"]
                    if float(item.get("kg") or 0) > 0:
                        other["kg"] = item["kg"]
                    self.core.lot_recalc([other], self.customer, self.form.get("tare", ""))
        self.saved = False
        return item

    def can_merge(self):
        return bool(self._dup_groups())

    def has_merged(self):
        return any(it.get("parts") for it in self.items)

    def _dup_groups(self):
        groups = {}
        for i, it in enumerate(self.items):
            code = str(it.get("ma_sp") or "").strip()
            if code and not it.get("parts"):
                groups.setdefault((code, float(it.get("price") or 0)), []).append(i)
        return [g for g in groups.values() if len(g) > 1]

    def merge_duplicates(self):
        """Gộp các dòng cùng mã hàng + cùng đơn giá thành một dòng (cộng SL), nhớ các dòng gốc trong `parts` để xem lại trên PO hoặc tách ra. Trả số dòng đã giảm."""
        groups = self._dup_groups()
        first = {g[0]: g for g in groups}
        skip = {i for g in groups for i in g[1:]}
        out = []
        for i, it in enumerate(self.items):
            if i in skip:
                continue
            if i in first:
                parts = [dict(self.items[j]) for j in first[i]]
                it = dict(it, parts=parts, qty=sum(float(x.get("qty") or 0) for x in parts))
                pos = [str(x.get("po") or "") for x in parts]
                it["po"] = " + ".join(dict.fromkeys(p for p in pos if p))
                reads = [x.get("read") for x in parts]
                it["read"] = next((r for r in ("loi", "suy_ra") if r in reads), it.get("read"))
                self.core.lot_recalc([it], self.customer, self.form.get("tare", ""))
            out.append(it)
        n = len(self.items) - len(out)
        self.items = out
        self.saved = False
        return n

    def split_merged(self):
        out = []
        for it in self.items:
            out.extend(dict(x) for x in it["parts"]) if it.get("parts") else out.append(it)
        self.items = out
        self.saved = False

    def delete_item(self, idx):
        if 0 <= idx < len(self.items):
            self.items.pop(idx)
            self.saved = False

    def recalc(self):
        self.core.lot_recalc(self.items, self.customer, self.form.get("tare", ""))
        self.saved = False

    def normalize(self):
        for i, it in enumerate(self.items, 1):
            it["stt"] = i
            it["amount"] = round(float(it.get("qty", 0)) * float(it.get("price", 0)))

    # ---- trạng thái đọc PO theo từng dòng -------------------------------------
    def row_status(self, it):
        """(mã, nhãn, ghi chú): mã ok/check/bad/hand hoặc '' khi dòng không có thông tin đọc (PO đọc theo cách cũ)."""
        r = it.get("read")
        code = {"ok": "ok", "suy_ra": "check", "loi": "bad", "tay": "hand"}.get(r, "")
        return code, self.core.READ_LABELS.get(r, ""), str(it.get("read_note") or "")

    def has_read_info(self):
        return any(it.get("read") for it in self.items)

    def read_counts(self):
        n = {"ok": 0, "check": 0, "bad": 0, "hand": 0}
        for it in self.items:
            c = self.row_status(it)[0]
            if c:
                n[c] += 1
        return n

    def attention_rows(self):
        """Chỉ số các dòng cần xem: chưa đọc được trước, rồi dòng phải suy ra."""
        bad = [i for i, it in enumerate(self.items) if it.get("read") == "loi"]
        chk = [i for i, it in enumerate(self.items) if it.get("read") == "suy_ra"]
        return bad + chk

    # ---- chọn lại số đúng từ các số máy đọc được trong dòng PO ------------------------------
    def pick_info(self, idx):
        """Thông tin để người dùng chọn lại số: dòng PO gốc, các số trong dòng (đúng như in trên PO), SL/đơn giá máy đang dùng. None nếu dòng không có dòng PO gốc."""
        it = self.items[idx] if 0 <= idx < len(self.items) else None
        if not it or not it.get("src"):
            return None
        return {"src": it["src"], "numbers": self.core.line_numbers(it["src"]), "qty": it.get("qty"), "price": it.get("price")}

    def apply_pick(self, idx, qty_text, price_text):
        """Người dùng chọn/gõ SL và đơn giá đúng. Chọn từ các số máy đọc được ở cả hai ô -> nhớ quy tắc vị trí cho khách (lần sau tự đọc đúng);
        gõ tay thì chỉ ghi nhật ký chỗ máy đọc sai. Trả câu thông báo cho người dùng."""
        info = self.pick_info(idx)
        if info is None:
            raise ValueError("Dòng này không có dòng PO gốc để chọn lại.")
        nums = info["numbers"]
        try:
            qty = float(str(qty_text).replace(",", "").strip())
            price = float(str(price_text).replace(",", "").strip())
        except ValueError:
            raise ValueError("Số lượng và đơn giá phải là số.")
        if qty <= 0 or price <= 0:
            raise ValueError("Số lượng và đơn giá phải lớn hơn 0.")
        it = self.items[idx]
        old_q, old_p = it.get("qty"), it.get("price")
        def pos(txt):
            t = str(txt).strip()
            return nums.index(t) if t in nums else None
        pq, pp = pos(qty_text), pos(price_text)
        num = lambda v: int(v) if v == int(v) else v
        it["qty"], it["price"], it["amount"] = num(qty), num(price), round(qty * price)
        it["read"], it["read_note"] = "tay", "Đã chọn/sửa từ PO"
        self.core.lot_recalc(self.items, self.customer, self.form.get("tare", ""))
        self.saved = False
        fixes = []
        for field, label, old, new, p_ in (("qty", "Số lượng", old_q, num(qty), pq), ("price", "Đơn giá", old_p, num(price), pp)):
            if str(old) != str(new):
                fixes.append({"field": field, "label": label, "read": old, "correct": new, "how": "chọn từ số máy đọc" if p_ is not None else "gõ tay",
                              "line": info["src"], "po": it.get("po", ""), "file": os.path.basename(it.get("po_file") or "")})
        rule, msg = None, ""
        if pq is not None and pp is not None and pq != pp and self.customer not in self.core.BUILTIN_CUSTOMERS:
            n = len(nums)
            rule = {"qty": pq - n, "price": pp - n, "n": n}
            if pp + 1 < n and abs(qty * price - float(nums[pp + 1].replace(",", ""))) <= max(1.0, price * 1e-3):
                rule["amount"] = pp + 1 - n  # số ngay sau đơn giá đúng là thành tiền: dùng để tự kiểm tra lần sau
            msg = (f"Đã nhớ cách đọc cho khách này: SL là số thứ {abs(rule['qty'])} tính từ cuối dòng, đơn giá là số thứ {abs(rule['price'])}. "
                   "Lần sau máy tự đọc theo cách này (dòng nào lệch cách bố trí thì máy bỏ qua).")
        elif fixes:
            msg = "Đã sửa dòng và ghi lại chỗ máy đọc sai (số bạn nhập không nằm trong các số máy đọc được nên chưa tạo quy tắc tự đọc)."
        if fixes or rule:
            self.store.learn_read_rule(self.customer, rule, fixes)
        return msg or "Đã cập nhật dòng."

    # ---- tra mặt hàng để thêm dòng ---------------------------------------------
    def search_items(self, query, limit=60):
        return self.core.lot_search_items(self.store, self.customer, query, limit) if self.customer else []

    def add_from_catalog(self, hit, qty, po=""):
        item = self.core.lot_item_from_catalog(self.store, self.customer, hit, qty, po or str(self.form.get("po", "")).split(" + ")[-1], self.form.get("tare", ""))
        item["read"] = "tay"
        self.items.append(item)
        self.saved = False
        return item

    def row_issues(self, it):
        out = []
        if float(it.get("qty") or 0) <= 0:
            out.append("Số lượng bằng 0")
        if float(it.get("kg") or 0) <= 0:
            out.append("Thiếu kg/chiếc")
        if float(it.get("div") or 0) <= 0:
            out.append("Thiếu SL/kiện")
        return out

    # ---- hồ sơ, kiểm tra, xuất, lưu -------------------------------------------
    def record(self):
        self.apply_suppliers()
        self.core.lot_fix_code_names(self.store, self.customer, self.items)  # dòng đã đọc từ bản cũ có tên = mã: sửa trước khi xuất
        self.core.lot_apply_ten_khai_bao(self.store, self.customer, self.items)  # tên khai báo đã học từ tờ khai (bước ⑤)
        self.normalize()
        self.core.lot_recalc(self.items, self.customer, self.form.get("tare", ""))  # cả bì = tịnh + bì cộng thêm mỗi dòng đang nhập ở bước ④, cho mọi invoice
        form = dict(self.form, customer=self.customer, schedule="", po_dates=self.po_dates, record_id=self.record_id, po_files=self.po_files,
                    tk_files=self.tk_files, tk_tol=self.tk_tol)
        return self.core.lot_build_record(self.store, form, self.items)

    def totals(self):
        return self.core.lot_totals(self.record())

    def field_docs(self):
        """{ô bước ④: [tên chứng từ có in số của ô đó]} theo đúng bộ chứng từ và mẫu của khách đang làm."""
        if not self.customer or not self.items:
            return {}
        modes = list(self.core.lot_bundle_modes({"customer": self.customer, "items": self.items}))
        # chứng từ có nút xuất riêng ở bước ④ dù không nằm trong trọn bộ (ĐNTT, biên bản bàn giao, Phụ lục X của 3 khách gốc)
        modes += [m for m in ("DNTT", "BBGH", "PLX") if m not in modes and (m != "PLX" or self.customer in self.core.BUILTIN_CUSTOMERS)]
        key = (self.customer, tuple(modes), self.skip_h)
        if self._field_docs[0] != key:
            try:
                docs = self.core.lot_field_docs(self.store, self.record(), self.skip_h, modes)
            except Exception:  # noqa: BLE001 - chỉ là gợi ý tô màu, không để chặn bước ④
                docs = {}
            self._field_docs = (key, docs)
        return self._field_docs[1]

    def missing_fields(self):
        """{ô bước ④ còn trống mà chứng từ cần: (tên ô, [chứng từ sẽ thiếu số])}."""
        docs, prof, out = self.field_docs(), self.profile, {}
        for key, _rk, label, _s in self.core.LOT_INFO_FIELDS:
            need = docs.get(key) or []
            if not need or str(self.form.get(key, "")).strip() or self.core.lot_field_fallback(prof, key):
                continue
            if key == "po_date" and self.po_dates and all(str(v or "").strip() for v in self.po_dates.values()):
                continue  # nhiều PO: ngày từng PO đã có
            out[key] = (label, need)
        return out

    def validate(self):
        """(lỗi chặn xuất, cảnh báo cho phép xuất), mỗi mục là một câu tiếng Việt."""
        errors, warns = [], []
        if not self.customer:
            return ["Chưa chọn khách hàng."], warns
        if not self.items:
            return ["Chưa có dòng hàng nào. Hãy nạp file PO ở bước ② hoặc thêm dòng ở bước ③."], warns
        blockers = self.ncu_blockers()
        if blockers:
            return blockers, warns
        bad = [i for i, it in enumerate(self.items, 1) if it.get("read") == "loi"]
        if bad:
            errors.append(f"Còn {len(bad)} dòng chưa đọc được từ PO (dòng {', '.join(map(str, bad))}). Hãy nhập tay (bấm đúp vào dòng) hoặc xóa dòng đó.")
            return errors, warns
        chk = [i for i, it in enumerate(self.items, 1) if it.get("read") == "suy_ra"]
        if chk:
            warns.append(f"Dòng {', '.join(map(str, chk))} máy phải suy ra từ ô khác của PO: hãy so lại với PO.")
        if not str(self.form.get("po", "")).strip():
            warns.append("Chưa nhập số PO.")
        if not str(self.form.get("pxk", "")).strip():
            warns.append("Chưa nhập số PXK (file Invoice sẽ dùng số tạm).")
        for key, (label, need) in self.missing_fields().items():
            if key not in ("po", "pxk", "tk_nhap"):  # ba ô này đã có câu nhắc riêng ở trên/dưới
                warns.append(f"Chưa nhập {label[0].lower() + label[1:]}: {', '.join(need)} sẽ thiếu số này (chứng từ không hoàn chỉnh).")
        if self.core.is_arizon(self.profile) and not str(self.form.get("tk_nhap", "")).strip():
            warns.append("Chưa nhập số tờ khai nhập khẩu của khách: Mẫu số 22 sẽ để dấu chấm ở chỗ đó để điền tay.")
        warns += [w for w in self.core.check_lot(self.record()) if w not in warns]
        note = str(self.profile.get("note") or "").strip()
        if note:  # lưu ý đặc thù của khách (ghi ở trang Khách hàng) luôn nhắc ở bước xuất
            warns.insert(0, "Lưu ý khách này: " + note)
        return errors, warns

    def _note_file(self, mode, name, path, now):
        entry = {"mode": mode, "label": self.core.lot_mode_label(mode), "name": name, "path": path, "time": now}
        self.files = [f for f in self.files if f["mode"] != mode] + [entry]
        slot = {"VAT": "vat", "PXK": "pxk", "PKL": "pkl", "ALL": None}.get(mode)
        if slot:
            self.exported[slot] = {"name": name, "path": path, "time": now}
        if mode == "PLX" and "tk" not in self.exported:
            self.exported["tk"] = {"name": name, "path": path, "time": now}

    def _repoint(self, old_dir, new_dir):
        """Thư mục hồ sơ vừa được đổi tên theo số PXK mới: các file đã xuất trước đó trỏ sang thư mục mới (invoice đổi số PXK trong tên thì tìm theo tiền tố)."""
        def fix(path):
            if os.path.dirname(path) != old_dir:
                return path
            np = os.path.join(new_dir, os.path.basename(path))
            if os.path.exists(np):
                return np
            pre = "_".join(os.path.basename(path).split("_")[:2]) + "_"
            alt = next((f for f in sorted(os.listdir(new_dir)) if f.startswith(pre)), None) if os.path.isdir(new_dir) else None
            return os.path.join(new_dir, alt) if alt else path
        for f in self.files:
            f["path"] = fix(f["path"])
            f["name"] = os.path.basename(f["path"])
        for v in self.exported.values():
            if isinstance(v, dict) and v.get("path"):
                v["path"] = fix(v["path"])
                v["name"] = os.path.basename(v["path"])

    def export(self, mode):
        """mode "ALL": mỗi chứng từ một file riêng. Mode khác: chỉ chứng từ đó.
        Trả {"files": [...], "problems": [...], "dsh": None}."""
        rec = self.record()
        old_dir = os.path.dirname(self.files[0]["path"]) if self.files else ""
        now = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
        if mode == "ALL":
            res = self.core.lot_export_each(self.store, rec, skip_h=self.skip_h)
            if old_dir and res["files"] and os.path.dirname(res["files"][0]["path"]) != old_dir:
                self._repoint(old_dir, os.path.dirname(res["files"][0]["path"]))
            for f in res["files"]:
                self._note_file(f["mode"], f["name"], f["path"], now)
            return {"files": res["files"], "problems": res["problems"], "dsh": None}
        res = self.core.lot_export(self.store, rec, mode, skip_h=self.skip_h)
        if old_dir and os.path.dirname(res["path"]) != old_dir:
            self._repoint(old_dir, os.path.dirname(res["path"]))
        self._note_file(mode, res["fname"], res["path"], now)
        one = {"mode": mode, "label": self.core.lot_mode_label(mode), "name": res["fname"], "path": res["path"]}
        return {"files": [one], "problems": res["problems"], "dsh": res["dsh"]}

    # ---- bước ⑤: kiểm tra tờ khai nháp ----------------------------------------
    def set_tokhai_files(self, paths, append=False):
        ok = [p for p in paths if str(p).lower().endswith((".xlsx", ".xlsm", ".xls", ".csv"))]
        if not ok:
            raise ValueError("File tờ khai phải là Excel (.xlsx, .xlsm, .xls) hoặc CSV.")
        base = self.tk_files if append else []
        self.tk_files = base + [p for p in ok if p not in base]
        if not append:
            self.tk_paste = ""
        self.tk_result = None
        self.saved = False

    def set_tokhai_paste(self, text):
        self.tk_paste = str(text or "")
        self.tk_files = []
        self.tk_result = None
        self.saved = False

    def clear_tokhai(self):
        self.tk_files, self.tk_paste, self.tk_result = [], "", None

    def check_tokhai(self):
        """Đối chiếu tờ khai nháp với chứng từ của lô, ghi file KiemTraToKhai_... vào thư mục lô. Trả kết quả của core."""
        rec = self.record()
        old_dir = os.path.dirname(self.files[0]["path"]) if self.files else ""
        res = self.core.lot_tokhai_check(self.store, rec, list(self.tk_files), self.tk_tol, self.tk_paste or None)
        if old_dir and os.path.dirname(res["path"]) != old_dir:
            self._repoint(old_dir, os.path.dirname(res["path"]))
        self.tk_files, self.tk_paste = list(res["tkFiles"]), ""  # từ giờ dùng bản sao trong thư mục lô (đoạn dán đã lưu thành CSV)
        self.tk_result = res
        self._note_file("TKCHECK", res["fname"], res["path"], datetime.datetime.now().strftime("%d/%m/%Y %H:%M"))
        return res

    def name_fixes(self):
        """Các dòng SAI TÊN của lần kiểm tra gần nhất: [(tên trên Invoice, tên trên tờ khai)]."""
        res = (self.tk_result or {}).get("result")
        if not res:
            return []
        return [(r["inv"]["name"], r["tk"]["raw"]) for r in res["rows"] if r["status"] == "SAI TÊN" and r["tk"] and r["inv"]]

    def learn_tokhai_names(self):
        """Tên trên tờ khai là đúng: nhớ cho mã hàng và áp luôn vào các dòng của lô. Trả số dòng đã học."""
        res = (self.tk_result or {}).get("result")
        if not res:
            return 0
        rec = self.record()
        done = self.core.lot_learn_tokhai_names(self.store, rec, res)
        for i, _old, new in done:
            if 0 <= i < len(self.items):
                self.items[i]["ten_hq"] = new
        self.saved = False
        return len(done)

    def save(self):
        rec = self.core.lot_save_new(self.store, self.record(), self.exported)
        self.record_id = rec["id"]
        self.saved = True
        return rec

    def folder(self):
        return self.store.get_record_folder_path(self.record())

    def load_record(self, rec):
        """Nạp hồ sơ đã lưu để làm tiếp."""
        self.reset(rec.get("customer") or "kodi")
        g = lambda k, d="": rec.get(k, d) or d
        self.form.update(doc_date=g("docDate", self.form["doc_date"]), po=g("poNumber"), po_date=g("poDate"), pxk=g("pxkNo"),
                         hd=g("hdNo"), tk=g("tkNo"), tk_nhap=g("tkNhap"), luong=g("luong", "Xanh"), xe=g("xeNo", self.form.get("xe", "")),
                         driver=g("driver", self.form.get("driver", "")), ldd=g("lddSeq", self.form.get("ldd", "")))
        if rec.get("payDays"):
            self.form["pay_days"] = str(rec["payDays"])
        self.form["delivery"] = g("deliveryDate")
        self.po_dates = dict(rec.get("poDates") or {})
        self.items = [dict(x) for x in rec.get("items", [])]
        if self.customer == "tesa":  # hồ sơ Tesa lưu từ bản cũ: dòng đủ mã, tên, kg, SL/kiện thì không còn cảnh báo 'máy phải suy ra'
            for it in self.items:
                if it.get("read") == "suy_ra" and it.get("ma_sp") and it.get("ten_sp") and float(it.get("kg") or 0) > 0 and float(it.get("div") or 0) > 0 \
                        and float(it.get("qty") or 0) > 0 and float(it.get("price") or 0) > 0:
                    it["read"], it["read_note"] = "ok", ""
        self.exported = {k: v for k, v in (rec.get("files") or {}).items() if v}
        self.tk_files = [p for p in (rec.get("tkDraftFiles") or []) if p and os.path.isfile(p)]
        self.tk_tol = 0.0  # so khớp tuyệt đối, bỏ qua tkTol lưu ở bản cũ
        self.files = []
        self.record_id = rec.get("id")
        self.saved = True
