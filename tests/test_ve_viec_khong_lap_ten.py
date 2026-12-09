"""PXK Bkav: cột 'Về việc' (P) và 'Lý do xuất' (Q) = cụm chữ + tên khách.
Nếu ô 'Về việc (PXK)' ở hồ sơ khách đã ghi sẵn cả tên khách (VD Able: 'xuất kho bán hàng cho CÔNG TY TNHH BAO BÌ ĐÓNG GÓI ABLE'),
không được nối tên lần nữa (lỗi 09/12: tên công ty bị lặp 2 lần).
Dữ liệu giả, trừ tên Able để mô tả đúng lỗi Huy báo."""

import openpyxl
import pytest

import hongthien_desktop_app as app
from tests.test_khach_khong_po import FAKE, ITEMS, make_rec, po_template, pkl_form  # noqa: F401

ABLE = "CÔNG TY TNHH BAO BÌ ĐÓNG GÓI ABLE"


@pytest.mark.parametrize("prefix, name, want", [
    ("xuất kho bán hàng cho", ABLE, "xuất kho bán hàng cho " + ABLE),
    ("xuất kho bán hàng cho " + ABLE, ABLE, "xuất kho bán hàng cho " + ABLE),
    ("xuất kho bán hàng cho  công ty tnhh bao bì đóng gói able ", ABLE, "xuất kho bán hàng cho  công ty tnhh bao bì đóng gói able"),
    ("xuat kho ban hang cho CONG TY TNHH BAO BI DONG GOI ABLE", ABLE, "xuat kho ban hang cho CONG TY TNHH BAO BI DONG GOI ABLE"),
    ("", ABLE, ABLE),
    (ABLE, ABLE, ABLE),
])
def test_noi_ten_khach_khong_lap(prefix, name, want):
    assert app.join_with_customer_name(prefix, name) == want


@pytest.fixture(autouse=True)
def restore_profiles():
    before = dict(app.PROFILES)
    yield
    app.PROFILES.clear()
    app.PROFILES.update(before)


def test_pxk_bkav_khong_lap_ten_khi_ve_viec_da_co_ten(store):
    fake = dict(FAKE, name=ABLE, veViec="xuất kho bán hàng cho " + ABLE, lyDoXuat="Xuất chuyển kho cho " + ABLE)
    key = store.save_learned_customer("ablethu", fake, [dict(x) for x in ITEMS])
    store.save_templates(key, {"po": po_template(), "thay/PKL.xlsx": pkl_form()})
    items = app.lot_pick_items(store, key, [("99X000.0001", "1200", "20000")], "HT20261029")
    rec = make_rec(store, key, items, "HT20261029")
    pxk = app.build_pxk_bkav_sheet(openpyxl.Workbook(), rec)
    assert pxk["P3"].value == "xuất kho bán hàng cho " + ABLE
    assert pxk["Q3"].value == "Xuất chuyển kho cho " + ABLE
