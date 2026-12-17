"""Thư mục dữ liệu chung (OneDrive) chưa tải về máy: phần mềm phải nhận ra và báo, không lặng lẽ chỉ hiện 3 khách."""
import hongthien_desktop_app as app


def test_empty_shared_folder_is_flagged(tmp_path):
    d = tmp_path / "OneDrive" / "HAI_QUAN"
    s = app.DedicatedDataStore(base_dir=str(d))
    assert s.thu_muc_trong


def test_folder_with_data_is_not_flagged(tmp_path):
    d = tmp_path / "chung"
    s = app.DedicatedDataStore(base_dir=str(d))  # lần đầu: trống, phần mềm tạo dữ liệu
    s.save_records()
    s.save_catalog()
    again = app.DedicatedDataStore(base_dir=str(d))
    assert not again.thu_muc_trong


def test_warning_text_names_folder(tmp_path):
    import pytest
    pytest.importorskip("PySide6")
    from ui_qt import main_window
    s = app.DedicatedDataStore(base_dir=str(tmp_path / "X" / "HAI_QUAN"))
    txt = main_window.empty_data_dir_text(s)
    assert str(s.base_dir) in txt and "OneDrive" in txt
