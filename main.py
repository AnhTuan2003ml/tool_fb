#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ứng dụng Facebook Tool - ScanPostMeta v2
Sử dụng PyQt6 để tạo giao diện người dùng
"""

import sys
import os
import json
import shutil
from PyQt6.QtWidgets import (QApplication, QMainWindow, QMessageBox, 
                            QFileDialog, QTableWidgetItem, QHeaderView, QTableWidget, QSpinBox, QTextEdit,
                            QProgressBar, QLabel, QLineEdit, QRadioButton, QCheckBox, QPushButton, QWidget, QHBoxLayout, QInputDialog, QDialog, QVBoxLayout, QDialogButtonBox, QFormLayout)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt6.QtGui import QFont, QIcon, QColor, QTextCursor
from PyQt6 import uic
import sys
import os

from utils.parse_cookies import parse_cookie_string
from utils.get_user_posts import get_user_posts
# from worker.get_token import process_token_list  # Không sử dụng, dùng TokenWorker thay thế
from worker.token_worker import TokenWorker
from utils.dictionary import load_dictionary, save_dictionary_text, get_dictionary_text, apply_dictionary



def get_base_path():
    """Lấy đường dẫn cơ sở cho _internal files, hỗ trợ cả khi chạy script và khi build với PyInstaller"""
    if hasattr(sys, '_MEIPASS'):
        # Khi build với PyInstaller, sys._MEIPASS là thư mục tạm chứa files
        # Files được copy ra ngoài _internal theo cấu trúc trong main.spec
        return sys._MEIPASS
    else:
        # Khi chạy script, dùng thư mục chứa main.py
        return os.path.dirname(os.path.abspath(__file__))


def get_internal_path(*sub_paths):
    """Lấy đường dẫn đến internal file/folder"""
    base_path = get_base_path()
    
    # Khi chạy script, luôn thêm _internal
    # Khi build, files đã được copy ra ngoài _internal theo main.spec
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(base_path, *sub_paths)
    else:
        return os.path.join(base_path, '_internal', *sub_paths)





class FacebookToolApp(QMainWindow):
    """Lớp chính của ứng dụng Facebook Tool"""
    
    def __init__(self):
        super().__init__()
        # Khởi tạo biến để quản lý các thread và flag dừng
        self.point_statistics_threads = []  # Lưu các thread đang chạy
        self.stop_point_statistics = False  # Flag để báo hiệu dừng
        self.point_statistics_executors = []  # Lưu các ThreadPoolExecutor đang chạy
        self.point_statistics_drivers = []  # Lưu các driver đang chạy để có thể đóng ngay lập tức
        self.current_user_id = None  # Lưu user_id hiện tại khi click vào table
        self.interaction_threads = []  # Lưu các thread tương tác đang chạy
        self.stop_interactions = False  # Flag để báo hiệu dừng tương tác
        
        self.setup_ui()
        self.setup_connections()
        # Load dữ liệu mặc định khi khởi động
        self.load_default_data()
        
        
    def setup_ui(self):
        """Load UI từ file main.ui"""
        try:
            # Load UI file
            ui_path = get_internal_path('UI', 'main.ui')
            uic.loadUi(ui_path, self)
            
            # Thiết lập tiêu đề cửa sổ
            self.setWindowTitle("Facebook Tool - ScanPostMeta v2")
            self.setMinimumSize(1151, 859)
            
            # Thiết lập icon (nếu có)
            # self.setWindowIcon(QIcon('icon.png'))
                       
        except Exception as e:
            print(f"[ERROR] Loi load UI: {str(e)}")
            sys.exit(1)
    
    def setup_connections(self):
        """Kết nối các signal và slot"""
        try:
            # Chỉ kết nối button read_list_id
            if hasattr(self, 'read_list_id'):
                self.read_list_id.clicked.connect(self.read_id_list)
            
            # Kết nối button read_list_cookies
            if hasattr(self, 'read_list_cookies'):
                self.read_list_cookies.clicked.connect(self.read_cookies_list)
            # Kết nối button get_posts_btn_2
            if hasattr(self, 'get_posts_btn_2'):
                self.get_posts_btn_2.clicked.connect(self.get_posts_btn_2_handler)
            if hasattr(self, 'duyet_btn'):
                self.duyet_btn.clicked.connect(self.get_posts)
            if hasattr(self, 'xuat_file_btn'):
                self.xuat_file_btn.clicked.connect(self.export_table_to_csv)
            
            
            # Kết nối nút get friends
            if hasattr(self, 'get_friend_btn'):
                self.get_friend_btn.clicked.connect(self.get_friend_btn_handler)
            
            # Kết nối nút write_friends
            if hasattr(self, 'write_friends'):
                self.write_friends.clicked.connect(self.write_friends_handler)
            
            # Kết nối nút lọc dữ liệu
            if hasattr(self, 'loc_btn'):
                self.loc_btn.clicked.connect(self.filter_data_by_value)
            
            # Kết nối sự kiện đúp chuột cho table_loc
            if hasattr(self, 'table_loc'):
                self.table_loc.itemDoubleClicked.connect(self.on_table_item_double_clicked)
            
            # Kết nối sự kiện click cho table (hiển thị kết quả thống kê)
            table = self.findChild(QTableWidget, 'table')
            if table:
                # Bắt nhiều kiểu tín hiệu để đảm bảo bắt được thao tác người dùng
                table.cellClicked.connect(self.on_table_cell_clicked)
                table.itemClicked.connect(lambda item: self.on_table_cell_clicked(item.row(), item.column()))
                selection_model = table.selectionModel()
                if selection_model:
                    table.itemSelectionChanged.connect(self.on_table_selection_changed)
            
            # Kết nối sự kiện click cho table_2 (hiển thị kết quả thống kê tương tự table)
            table_2 = self.findChild(QTableWidget, 'table_2')
            if table_2:
                # Bắt sự kiện click cell
                table_2.cellClicked.connect(self.on_table_2_cell_clicked)
                selection_model_2 = table_2.selectionModel()
                if selection_model_2:
                    table_2.itemSelectionChanged.connect(self.on_table_2_selection_changed)
            
            # Kết nối button Load_token (nếu có)
            if hasattr(self, 'Load_token'):
                self.Load_token.clicked.connect(self.load_token_handler)
            
            # Kết nối text area để tự động format khi paste
            if hasattr(self, 'text_area'):
                self.text_area.textChanged.connect(self.on_text_area_changed)
            
            # Kết nối button get_posts_btn (tab Trích xuất)
            if hasattr(self, 'get_posts_btn'):
                self.get_posts_btn.clicked.connect(self.get_posts_btn_handler)
            
            # Kết nối button open_profile
            # if hasattr(self, 'open_profile'):
            #     self.open_profile.clicked.connect(self.open_profile_handler)
            
            # Kết nối button stop_all
            if hasattr(self, 'stop_all'):
                self.stop_all.clicked.connect(self.stop_all_workers)
            
            # Kết nối button interaction_btn
            if hasattr(self, 'interaction_btn'):
                self.interaction_btn.clicked.connect(self.interaction_btn_handler)
            
            # Kết nối button edit_dic
            if hasattr(self, 'edit_dic'):
                self.edit_dic.clicked.connect(self.edit_dictionary_handler)
            
            # Kết nối button add_img
            if hasattr(self, 'add_img'):
                self.add_img.clicked.connect(self.add_img_handler)
            
            if hasattr(self, 'add_profile'):
                self.add_profile.clicked.connect(self.add_profile_handler)
            btn_delete = self.findChild(QPushButton, 'delete_profile_btn')
            if btn_delete:
                btn_delete.clicked.connect(self.delete_profile_handler)

            # Kết nối add_profile_2 và delete_profile_btn_2 cho table_2
            if hasattr(self, 'add_profile_2'):
                self.add_profile_2.clicked.connect(self.add_profile_2_handler)
            btn_delete_2 = self.findChild(QPushButton, 'delete_profile_btn_2')
            if btn_delete_2:
                btn_delete_2.clicked.connect(self.delete_profile_2_handler)


            self.setup_comment_mode_mutex()
            self.setup_media_mode_mutex()
        except Exception as e:
            print(f"[WARNING] Lỗi kết nối: {e}")
            import traceback
            traceback.print_exc()
    
    def add_profile_handler(self):
        """Mở giao diện nhập profile_id, user_id, token và lưu vào data/profile.json"""
        try:
            dialog = QDialog(self)
            dialog.setWindowTitle("Thêm Profile Mới")
            dialog.setFixedSize(400, 250)

            layout = QVBoxLayout(dialog)

            # Trường nhập liệu
            profile_id_input = QLineEdit()
            profile_id_input.setPlaceholderText("Nhập profile_id")
            user_id_input = QLineEdit()
            user_id_input.setPlaceholderText("Nhập user_id")
            token_input = QLineEdit()
            token_input.setPlaceholderText("Nhập token (EAAG...)")

            layout.addWidget(QLabel("Profile ID:"))
            layout.addWidget(profile_id_input)
            layout.addWidget(QLabel("User ID:"))
            layout.addWidget(user_id_input)
            layout.addWidget(QLabel("Token:"))
            layout.addWidget(token_input)

            # Nút lưu / hủy
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
            layout.addWidget(buttons)

            def save_profile():
                profile_id = profile_id_input.text().strip()
                user_id = user_id_input.text().strip()
                token = token_input.text().strip()

                if not profile_id or not user_id or not token:
                    QMessageBox.warning(dialog, "Cảnh báo", "Vui lòng nhập đầy đủ thông tin!")
                    return

                # Đường dẫn file JSON
                base_path = get_base_path()
                profile_file = get_internal_path('data', 'profile.json')

                # Đọc file hiện tại (nếu có)
                profiles = []
                if os.path.exists(profile_file):
                    with open(profile_file, "r", encoding="utf-8") as f:
                        try:
                            profiles = json.load(f)
                        except json.JSONDecodeError:
                            profiles = []

                # Kiểm tra trùng profile_id
                for p in profiles:
                    if p.get("profile_id") == profile_id:
                        QMessageBox.warning(dialog, "Trùng ID", f"Profile ID {profile_id} đã tồn tại!")
                        return

                # Thêm profile mới
                profiles.append({
                    "profile_id": profile_id,
                    "user_id": user_id,
                    "token": token
                })

                # Ghi lại file
                with open(profile_file, "w", encoding="utf-8") as f:
                    json.dump(profiles, f, ensure_ascii=False, indent=2)

                QMessageBox.information(dialog, "Thành công", f"Đã thêm profile {profile_id} thành công!")
                dialog.accept()

                # Cập nhật lại bảng nếu có hàm load_profiles_to_table()
                if hasattr(self, "load_profiles_to_table"):
                    self.load_profiles_to_table()
                    self.load_profiles_to_table_2()

            buttons.accepted.connect(save_profile)
            buttons.rejected.connect(dialog.reject)

            dialog.exec()

        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi thêm profile: {e}")
    def _get_selected_profile_ids(self):
        """Trả về list profile_id đang được chọn trong table (tích checkbox ở cột 0). 
        Nếu không có checkbox, sẽ lấy theo hàng đang được chọn (currentRow)."""
        table = self.findChild(QTableWidget, 'table')
        if not table:
            return []

        selected = []

        # Ưu tiên: lấy theo checkbox ở cột 0
        for row in range(table.rowCount()):
            w = table.cellWidget(row, 0)
            if isinstance(w, QCheckBox) and w.isChecked():
                item = table.item(row, 1)  # cột 1: profile_id
                if item and item.text().strip():
                    selected.append((row, item.text().strip()))

        # Nếu chưa có gì, fallback: lấy hàng đang bôi xanh (currentRow)
        if not selected:
            row = table.currentRow()
            if row >= 0:
                item = table.item(row, 1)  # cột 1: profile_id
                if item and item.text().strip():
                    selected.append((row, item.text().strip()))

        # Nếu vẫn chưa có, thử tìm cột có header "profile_id"
        if not selected:
            # tìm cột "profile_id"
            pid_col = None
            for c in range(table.columnCount()):
                h = table.horizontalHeaderItem(c)
                if h and h.text().strip().lower() in ("profile_id", "profile id"):
                    pid_col = c
                    break
            if pid_col is not None:
                row = table.currentRow()
                if row >= 0:
                    item = table.item(row, pid_col)
                    if item and item.text().strip():
                        selected.append((row, item.text().strip()))

        return selected  # dạng [(row_index, profile_id), ...]
    def _get_selected_profile_ids_2(self):
        """Trả về list profile_id đang được chọn trong table_2 (tích checkbox ở cột 0). 
        Nếu không có checkbox, sẽ lấy theo hàng đang được chọn (currentRow)."""
        table_2 = self.findChild(QTableWidget, 'table_2')
        if not table_2:
            return []

        selected = []

        # Ưu tiên: lấy theo checkbox ở cột 0
        for row in range(table_2.rowCount()):
            w = table_2.cellWidget(row, 0)
            if isinstance(w, QCheckBox) and w.isChecked():
                item = table_2.item(row, 1)  # cột 1: profile_id
                if item and item.text().strip():
                    selected.append((row, item.text().strip()))

        # Nếu chưa có gì, fallback: lấy hàng đang bôi xanh (currentRow)
        if not selected:
            row = table_2.currentRow()
            if row >= 0:
                item = table_2.item(row, 1)  # cột 1: profile_id
                if item and item.text().strip():
                    selected.append((row, item.text().strip()))

        # Nếu vẫn chưa có, thử tìm cột có header "profile_id"
        if not selected:
            # tìm cột "profile_id"
            pid_col = None
            for c in range(table_2.columnCount()):
                h = table_2.horizontalHeaderItem(c)
                if h and h.text().strip().lower() in ("profile_id", "profile id"):
                    pid_col = c
                    break
            if pid_col is not None:
                row = table_2.currentRow()
                if row >= 0:
                    item = table_2.item(row, pid_col)
                    if item and item.text().strip():
                        selected.append((row, item.text().strip()))

        return selected  # dạng [(row_index, profile_id), ...]
    def delete_profile_handler(self):
        """Xóa profile (theo profile_id) đang chọn trong table, cập nhật data/profile.json và làm mới bảng."""
        try:
            selected = self._get_selected_profile_ids()
            if not selected:
                QMessageBox.warning(self, "Cảnh báo", "Vui lòng chọn (tích) ít nhất 1 profile trước khi xóa.")
                return

            # Hiển thị xác nhận
            pids = ", ".join(pid for _, pid in selected)
            reply = QMessageBox.question(
                self,
                "Xác nhận xóa",
                f"Bạn có chắc muốn xóa {len(selected)} profile?\n\nProfile ID: {pids}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

            # Đường dẫn file
            base_path = get_base_path()
            profile_file = get_internal_path('data', 'profile.json')

            # Đọc danh sách hiện có
            profiles = []
            if os.path.exists(profile_file):
                with open(profile_file, "r", encoding="utf-8") as f:
                    try:
                        profiles = json.load(f)
                        if not isinstance(profiles, list):
                            profiles = []
                    except json.JSONDecodeError:
                        profiles = []

            if not profiles:
                QMessageBox.information(self, "Thông báo", "Không có profile nào trong file để xóa.")
                return

            # Lọc bỏ profile_id được chọn
            delete_set = {pid for _, pid in selected}
            new_profiles = [p for p in profiles if str(p.get("profile_id", "")).strip() not in delete_set]

            # Ghi lại file
            with open(profile_file, "w", encoding="utf-8") as f:
                json.dump(new_profiles, f, ensure_ascii=False, indent=2)

            # Cập nhật UI:
            # nếu có hàm load_profiles_to_table() thì gọi để refresh toàn bộ
            if hasattr(self, "load_profiles_to_table"):
                self.load_profiles_to_table()
            if hasattr(self, "load_profiles_to_table_2"):
                self.load_profiles_to_table_2()
            else:
                # Nếu chưa có, xóa row trực tiếp (xóa từ dưới lên để không lệch chỉ số)
                table = self.findChild(QTableWidget, 'table')
                if table:
                    for row, _ in sorted(selected, key=lambda x: x[0], reverse=True):
                        if 0 <= row < table.rowCount():
                            table.removeRow(row)

            QMessageBox.information(self, "Thành công", f"Đã xóa {len(delete_set)} profile: {pids}")

        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi xóa profile: {e}")


    def add_profile_2_handler(self):
        """Mở giao diện nhập profile_id, user_id, token và lưu vào data/profile.json (cho table_2)"""
        try:
            dialog = QDialog(self)
            dialog.setWindowTitle("Thêm Profile Mới")
            dialog.setFixedSize(400, 250)

            layout = QVBoxLayout(dialog)

            # Trường nhập liệu
            profile_id_input = QLineEdit()
            profile_id_input.setPlaceholderText("Nhập profile_id")
            user_id_input = QLineEdit()
            user_id_input.setPlaceholderText("Nhập user_id")
            token_input = QLineEdit()
            token_input.setPlaceholderText("Nhập token (EAAG...)")

            layout.addWidget(QLabel("Profile ID:"))
            layout.addWidget(profile_id_input)
            layout.addWidget(QLabel("User ID:"))
            layout.addWidget(user_id_input)
            layout.addWidget(QLabel("Token:"))
            layout.addWidget(token_input)

            # Nút lưu / hủy
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
            layout.addWidget(buttons)

            def save_profile():
                profile_id = profile_id_input.text().strip()
                user_id = user_id_input.text().strip()
                token = token_input.text().strip()

                if not profile_id or not user_id or not token:
                    QMessageBox.warning(dialog, "Cảnh báo", "Vui lòng nhập đầy đủ thông tin!")
                    return

                # Đường dẫn file JSON
                base_path = get_base_path()
                profile_file = get_internal_path('data', 'profile.json')

                # Đọc file hiện tại (nếu có)
                profiles = []
                if os.path.exists(profile_file):
                    with open(profile_file, "r", encoding="utf-8") as f:
                        try:
                            profiles = json.load(f)
                        except json.JSONDecodeError:
                            profiles = []

                # Kiểm tra trùng profile_id
                for p in profiles:
                    if p.get("profile_id") == profile_id:
                        QMessageBox.warning(dialog, "Trùng ID", f"Profile ID {profile_id} đã tồn tại!")
                        return

                # Thêm profile mới
                profiles.append({
                    "profile_id": profile_id,
                    "user_id": user_id,
                    "token": token
                })

                # Ghi lại file
                with open(profile_file, "w", encoding="utf-8") as f:
                    json.dump(profiles, f, ensure_ascii=False, indent=2)

                QMessageBox.information(dialog, "Thành công", f"Đã thêm profile {profile_id} thành công!")
                dialog.accept()

                # Cập nhật lại bảng nếu có hàm load_profiles_to_table()
                if hasattr(self, "load_profiles_to_table"):
                    self.load_profiles_to_table()
                    self.load_profiles_to_table_2()

            buttons.accepted.connect(save_profile)
            buttons.rejected.connect(dialog.reject)

            dialog.exec()

        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi thêm profile: {e}")


    def delete_profile_2_handler(self):
        """Xóa profile (theo profile_id) đang chọn trong table_2, cập nhật data/profile.json và làm mới bảng."""
        try:
            selected = self._get_selected_profile_ids_2()
            if not selected:
                QMessageBox.warning(self, "Cảnh báo", "Vui lòng chọn (tích) ít nhất 1 profile trước khi xóa.")
                return

            # Hiển thị xác nhận
            pids = ", ".join(pid for _, pid in selected)
            reply = QMessageBox.question(
                self,
                "Xác nhận xóa",
                f"Bạn có chắc muốn xóa {len(selected)} profile?\n\nProfile ID: {pids}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

            # Đường dẫn file
            base_path = get_base_path()
            profile_file = get_internal_path('data', 'profile.json')

            # Đọc danh sách hiện có
            profiles = []
            if os.path.exists(profile_file):
                with open(profile_file, "r", encoding="utf-8") as f:
                    try:
                        profiles = json.load(f)
                        if not isinstance(profiles, list):
                            profiles = []
                    except json.JSONDecodeError:
                        profiles = []

            if not profiles:
                QMessageBox.information(self, "Thông báo", "Không có profile nào trong file để xóa.")
                return

            # Lọc bỏ profile_id được chọn
            delete_set = {pid for _, pid in selected}
            new_profiles = [p for p in profiles if str(p.get("profile_id", "")).strip() not in delete_set]

            # Ghi lại file
            with open(profile_file, "w", encoding="utf-8") as f:
                json.dump(new_profiles, f, ensure_ascii=False, indent=2)

            # Cập nhật UI:
            # nếu có hàm load_profiles_to_table() thì gọi để refresh toàn bộ
            if hasattr(self, "load_profiles_to_table_2"):
                self.load_profiles_to_table_2()
            if hasattr(self, "load_profiles_to_table"):
                self.load_profiles_to_table()
            else:
                # Nếu chưa có, xóa row trực tiếp (xóa từ dưới lên để không lệch chỉ số)
                table_2 = self.findChild(QTableWidget, 'table_2')
                if table_2:
                    for row, _ in sorted(selected, key=lambda x: x[0], reverse=True):
                        if 0 <= row < table_2.rowCount():
                            table_2.removeRow(row)

            QMessageBox.information(self, "Thành công", f"Đã xóa {len(delete_set)} profile: {pids}")

        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi xóa profile: {e}")


    def setup_comment_mode_mutex(self):
        """Đảm bảo chỉ một trong hai checkbox cmt_ai hoặc cmt_tc được chọn"""
        try:
            if hasattr(self, 'cmt_ai') and hasattr(self, 'cmt_tc'):
                self.cmt_ai.toggled.connect(
                    lambda checked, src=self.cmt_ai, target=self.cmt_tc: self._on_comment_mode_toggled(src, target, checked)
                )
                self.cmt_tc.toggled.connect(
                    lambda checked, src=self.cmt_tc, target=self.cmt_ai: self._on_comment_mode_toggled(src, target, checked)
                )
                self.setup_reaction_controls()
        except Exception as e:
            print(f"[WARNING] Lỗi setup_comment_mode_mutex: {e}")

    def _on_comment_mode_toggled(self, source_checkbox, target_checkbox, checked):
        """Xử lý sự kiện toggle để đảm bảo 2 checkbox không cùng được chọn"""
        try:
            if checked and target_checkbox and target_checkbox.isChecked():
                target_checkbox.blockSignals(True)
                target_checkbox.setChecked(False)
                target_checkbox.blockSignals(False)
        except Exception as e:
            print(f"[WARNING] Lỗi _on_comment_mode_toggled: {e}")

    def setup_media_mode_mutex(self):
        """Đảm bảo chỉ một trong ba checkbox img, nhandan, gif được chọn"""
        try:
            img_checkbox = getattr(self, 'img', None)
            nhandan_checkbox = getattr(self, 'nhandan', None)
            gif_checkbox = getattr(self, 'gif', None)
            
            if img_checkbox and nhandan_checkbox and gif_checkbox:
                # Kết nối img checkbox
                img_checkbox.toggled.connect(
                    lambda checked: self._on_media_mode_toggled('img', checked)
                )
                # Kết nối nhandan checkbox
                nhandan_checkbox.toggled.connect(
                    lambda checked: self._on_media_mode_toggled('nhandan', checked)
                )
                # Kết nối gif checkbox
                gif_checkbox.toggled.connect(
                    lambda checked: self._on_media_mode_toggled('gif', checked)
                )
        except Exception as e:
            print(f"[WARNING] Lỗi setup_media_mode_mutex: {e}")

    def _on_media_mode_toggled(self, source_name, checked):
        """Xử lý sự kiện toggle để đảm bảo chỉ một trong ba checkbox img, nhandan, gif được chọn"""
        try:
            if not checked:
                return  # Nếu đang bỏ chọn thì không cần làm gì
            
            # Lấy các checkbox
            img_checkbox = getattr(self, 'img', None)
            nhandan_checkbox = getattr(self, 'nhandan', None)
            gif_checkbox = getattr(self, 'gif', None)
            
            # Bỏ chọn các checkbox khác
            if source_name == 'img':
                if nhandan_checkbox and nhandan_checkbox.isChecked():
                    nhandan_checkbox.blockSignals(True)
                    nhandan_checkbox.setChecked(False)
                    nhandan_checkbox.blockSignals(False)
                if gif_checkbox and gif_checkbox.isChecked():
                    gif_checkbox.blockSignals(True)
                    gif_checkbox.setChecked(False)
                    gif_checkbox.blockSignals(False)
            elif source_name == 'nhandan':
                if img_checkbox and img_checkbox.isChecked():
                    img_checkbox.blockSignals(True)
                    img_checkbox.setChecked(False)
                    img_checkbox.blockSignals(False)
                if gif_checkbox and gif_checkbox.isChecked():
                    gif_checkbox.blockSignals(True)
                    gif_checkbox.setChecked(False)
                    gif_checkbox.blockSignals(False)
            elif source_name == 'gif':
                if img_checkbox and img_checkbox.isChecked():
                    img_checkbox.blockSignals(True)
                    img_checkbox.setChecked(False)
                    img_checkbox.blockSignals(False)
                if nhandan_checkbox and nhandan_checkbox.isChecked():
                    nhandan_checkbox.blockSignals(True)
                    nhandan_checkbox.setChecked(False)
                    nhandan_checkbox.blockSignals(False)
        except Exception as e:
            print(f"[WARNING] Lỗi _on_media_mode_toggled: {e}")

    def setup_reaction_controls(self):
        """Thiết lập trạng thái và sự kiện cho các checkbox cảm xúc"""
        try:
            if getattr(self, '_reaction_controls_initialized', False):
                return

            reaction_names = ['like', 'love', 'care', 'haha', 'wow', 'sad', 'angry']
            self.reaction_checkboxes = []

            for name in reaction_names:
                checkbox = getattr(self, name, None)
                if checkbox:
                    self.reaction_checkboxes.append(checkbox)
                    # Bỏ kết nối _on_reaction_toggled để cho phép chọn nhiều checkbox

            if hasattr(self, 'cmt_tc'):
                self.cmt_tc.toggled.connect(lambda *_: self._update_reaction_state())
            if hasattr(self, 'cmt_ai'):
                self.cmt_ai.toggled.connect(lambda *_: self._update_reaction_state())

            self._update_reaction_state()

            self._reaction_controls_initialized = True
        except Exception as e:
            print(f"[WARNING] Lỗi setup_reaction_controls: {e}")

    def _update_reaction_state(self):
        """Bật/tắt và reset các checkbox cảm xúc theo trạng thái của cmt_tc và cmt_ai"""
        try:
            enabled = False
            if hasattr(self, 'cmt_tc') and self.cmt_tc.isChecked():
                enabled = not (hasattr(self, 'cmt_ai') and self.cmt_ai.isChecked())

            for checkbox in getattr(self, 'reaction_checkboxes', []):
                checkbox.setEnabled(enabled)
                if not enabled and checkbox.isChecked():
                    checkbox.blockSignals(True)
                    checkbox.setChecked(False)
                    checkbox.blockSignals(False)
        except Exception as e:
            print(f"[WARNING] Lỗi _update_reaction_state: {e}")

    # Bỏ hàm _on_reaction_toggled để cho phép chọn nhiều reaction cùng lúc

    def load_token_handler(self):
        """Xử lý khi click button Load_token"""
        try:
            print("🔄 Bắt đầu xử lý Load Token...")
            
            # Tìm text area cookies_tokens
            cookies_tokens = self.findChild(QTextEdit, 'cookies_tokens')
            if not cookies_tokens:
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy text area cookies_tokens!")
                return
            
            # Lấy danh sách tài khoản từ text area
            accounts_text = cookies_tokens.toPlainText().strip()
            if not accounts_text:
                QMessageBox.warning(self, "Cảnh báo", "Vui lòng nhập danh sách tài khoản!")
                return
            
            # Parse danh sách tài khoản
            account_lines = [line.strip() for line in accounts_text.split('\n') if line.strip()]
            if not account_lines:
                QMessageBox.warning(self, "Cảnh báo", "Không có tài khoản hợp lệ nào!")
                return
            
            print(f"📋 Tìm thấy {len(account_lines)} tài khoản")
            
            # Tạo và chạy TokenWorker với tối đa 5 luồng
            self.token_worker = TokenWorker(account_lines, max_workers=5)
            self.token_worker.progress_updated.connect(self.update_token_progress)
            self.token_worker.result_ready.connect(self.on_token_result)
            self.token_worker.finished.connect(self.on_token_finished)
            
            # Bắt đầu xử lý
            self.token_worker.start()
            
        except Exception as e:
            print(f"❌ Lỗi load_token_handler: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi xử lý token: {e}")
    
    def update_token_progress(self, current, total):
        """Cập nhật tiến độ xử lý token"""
        try:
            if hasattr(self, 'progress_bar'):
                # Sử dụng QTimer để tránh repaint recursive
                from PyQt6.QtCore import QTimer
                QTimer.singleShot(0, lambda: self._safe_update_progress(current, total))
            
            print(f"📊 Tiến độ: {current}/{total}")
        except Exception as e:
            print(f"Lỗi update_token_progress: {e}")
    
    def _safe_update_progress(self, current, total):
        """Cập nhật progress bar một cách an toàn"""
        try:
            if hasattr(self, 'progress_bar'):
                self.progress_bar.setMaximum(total)
                self.progress_bar.setValue(current)
        except Exception as e:
            print(f"Lỗi _safe_update_progress: {e}")
    
    def on_token_result(self, result_string, success):
        """Xử lý kết quả từng token"""
        try:
            if success:
                print(f"✅ Token thành công: {result_string.split('|')[0]}")
            else:
                print(f"❌ Token thất bại: {result_string.split('|')[0] if '|' in result_string else result_string}")
        except Exception as e:
            print(f"Lỗi on_token_result: {e}")
    
    def on_token_finished(self, results):
        """Xử lý khi hoàn thành xử lý token"""
        try:
            print(f"🎉 Hoàn thành! Đã xử lý {len(results)} tài khoản")
            
            # Tìm text area cookies_tokens và cập nhật với kết quả
            cookies_tokens = self.findChild(QTextEdit, 'cookies_tokens')
            if cookies_tokens:
                result_text = '\n'.join(results)
                cookies_tokens.setPlainText(result_text)
                print(f"✅ Đã cập nhật kết quả vào cookies_tokens")
            else:
                print("⚠️ Không tìm thấy cookies_tokens để cập nhật kết quả")
            
            # Lưu kết quả vào file data/config.txt
            self.save_tokens_to_config_file(results)
            
            # Hiển thị thông báo
            success_count = len([r for r in results if '|' in r and len(r.split('|')) >= 4])
            QMessageBox.information(
                self, 
                "Hoàn thành", 
                f"Đã xử lý {len(results)} tài khoản\nThành công: {success_count}\nThất bại: {len(results) - success_count}\n\n💾 Đã lưu kết quả vào config/config.txt"
            )
            
        except Exception as e:
            print(f"Lỗi on_token_finished: {e}")
            import traceback
            traceback.print_exc()
    
    def save_tokens_to_config_file(self, results):
        """Lưu kết quả token vào file config/config.txt"""
        try:
            import os
            
            # Tạo thư mục config nếu chưa có
            base_path = get_base_path()
            config_dir = os.path.join(base_path, '_internal', 'config')
            if not os.path.exists(config_dir):
                os.makedirs(config_dir)
                print(f"📁 Đã tạo thư mục: {config_dir}")
            
            # Đường dẫn file config
            config_file = get_internal_path('config', 'config.txt')
            
            # Lọc chỉ những kết quả thành công (có token)
            successful_results = []
            for result in results:
                if '|' in result and len(result.split('|')) >= 4:
                    # Kiểm tra có token hợp lệ không (bắt đầu bằng EAAG)
                    parts = result.split('|')
                    if len(parts) >= 4 and parts[-1].startswith('EAAG'):
                        successful_results.append(result)
            
            # Ghi vào file
            with open(config_file, 'w', encoding='utf-8') as f:
                if successful_results:
                    f.write('\n'.join(successful_results))
                    print(f"💾 Đã lưu {len(successful_results)} token thành công vào {config_file}")
                else:
                    f.write("")  # File trống nếu không có token nào thành công
                    print(f"⚠️ Không có token thành công nào để lưu vào {config_file}")
            
            return True
            
        except Exception as e:
            print(f"❌ Lỗi khi lưu file config: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def load_config_to_cookies_tokens(self):
        """Load nội dung file config/config.txt vào cookies_tokens khi khởi động"""
        try:
            import os
            
            # Đường dẫn file config
            config_file = get_internal_path('config', 'config.txt')
            
            # Kiểm tra file có tồn tại không
            if not os.path.exists(config_file):
                print(f"📁 File config không tồn tại: {config_file}")
                return
            
            # Đọc nội dung file
            with open(config_file, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            
            if not content:
                print(f"📄 File config trống: {config_file}")
                return
            
            # Tìm text area cookies_tokens và cập nhật
            cookies_tokens = self.findChild(QTextEdit, 'cookies_tokens')
            if cookies_tokens:
                cookies_tokens.setPlainText(content)
                print(f"✅ Đã load {len(content.splitlines())} dòng từ {config_file} vào cookies_tokens")
            else:
                print("⚠️ Không tìm thấy cookies_tokens để load config")
            
        except Exception as e:
            print(f"❌ Lỗi khi load config: {e}")
            import traceback
            traceback.print_exc()
    
    def load_token_chat_to_lineEdit(self):
        """Load nội dung file config/token_chat.txt vào lineEdit (token_chat_gpt) khi khởi động"""
        try:
            import os
            
            # Đường dẫn file token_chat
            token_chat_file = get_internal_path('config', 'token_chat.txt')
            
            # Kiểm tra file có tồn tại không
            if not os.path.exists(token_chat_file):
                print(f"📁 File token_chat không tồn tại: {token_chat_file}")
                return
            
            # Đọc nội dung file
            with open(token_chat_file, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            
            if not content:
                print(f"📄 File token_chat trống: {token_chat_file}")
                return
            
            # Tìm lineEdit (token_chat_gpt) và cập nhật
            lineEdit = self.findChild(QLineEdit, 'lineEdit')
            if lineEdit:
                lineEdit.setText(content)
                print(f"✅ Đã load token ChatGPT từ {token_chat_file} vào lineEdit")
            else:
                print("⚠️ Không tìm thấy lineEdit để load token_chat")
            
        except Exception as e:
            print(f"❌ Lỗi khi load token_chat: {e}")
            import traceback
            traceback.print_exc()
    
    def load_api_nst_to_token_nst(self):
        """Load nội dung file config/api_nst.txt vào token_nst khi khởi động"""
        try:
            import os
            
            # Đường dẫn file api_nst
            api_nst_file = get_internal_path('config', 'api_nst.txt')
            
            # Kiểm tra file có tồn tại không
            if not os.path.exists(api_nst_file):
                print(f"📁 File api_nst không tồn tại: {api_nst_file}")
                return
            
            # Đọc nội dung file
            with open(api_nst_file, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            
            if not content:
                print(f"📄 File api_nst trống: {api_nst_file}")
                return
            
            # Tìm lineEdit token_nst và cập nhật
            token_nst = self.findChild(QLineEdit, 'token_nst')
            if token_nst:
                token_nst.setText(content)
                print(f"✅ Đã load API NST từ {api_nst_file} vào token_nst")
            else:
                print("⚠️ Không tìm thấy token_nst để load api_nst")
            
        except Exception as e:
            print(f"❌ Lỗi khi load api_nst: {e}")
            import traceback
            traceback.print_exc()
    
    def load_api_nst_to_token_nst_2(self):
        """Load nội dung file config/api_nst.txt vào token_nst_2 khi khởi động"""
        try:
            import os
            
            # Đường dẫn file api_nst
            api_nst_file = get_internal_path('config', 'api_nst.txt')
            
            # Kiểm tra file có tồn tại không
            if not os.path.exists(api_nst_file):
                print(f"📁 File api_nst không tồn tại: {api_nst_file}")
                return
            
            # Đọc nội dung file
            with open(api_nst_file, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            
            if not content:
                print(f"📄 File api_nst trống: {api_nst_file}")
                return
            
            # Tìm lineEdit token_nst_2 và cập nhật
            token_nst_2 = self.findChild(QLineEdit, 'token_nst_2')
            if token_nst_2:
                token_nst_2.setText(content)
                print(f"✅ Đã load API NST từ {api_nst_file} vào token_nst_2")
            else:
                print("⚠️ Không tìm thấy token_nst_2 để load api_nst")
            
        except Exception as e:
            print(f"❌ Lỗi khi load api_nst_2: {e}")
            import traceback
            traceback.print_exc()
    
    def save_token_nst_to_api_nst(self):
        """Lưu nội dung token_nst vào file config/api_nst.txt"""
        try:
            import os
            
            # Tìm token_nst và lấy nội dung
            token_nst = self.findChild(QLineEdit, 'token_nst')
            if not token_nst:
                print("⚠️ Không tìm thấy token_nst để lưu")
                return
            
            content = token_nst.text().strip()
            
            # Đường dẫn file api_nst
            api_nst_file = get_internal_path('config', 'api_nst.txt')
            
            # Đảm bảo thư mục tồn tại
            os.makedirs(os.path.dirname(api_nst_file), exist_ok=True)
            
            # Ghi nội dung vào file
            with open(api_nst_file, 'w', encoding='utf-8') as f:
                f.write(content)
            
            print(f"✅ Đã lưu API NST từ token_nst vào {api_nst_file}")
            
        except Exception as e:
            print(f"❌ Lỗi khi lưu api_nst: {e}")
            import traceback
            traceback.print_exc()
    
    def on_text_area_changed(self):
        """Xử lý khi text area thay đổi"""
        # Bỏ logic tự động format
        pass
    
    def clean_temp_directory(self):
        """Làm sạch thư mục temp"""
        try:
            temp_dir = get_internal_path('temp')
            if os.path.exists(temp_dir):
                import shutil
                shutil.rmtree(temp_dir)
                print(f"Đã làm sạch thư mục {temp_dir}")
            # Tạo lại thư mục temp
            os.makedirs(temp_dir, exist_ok=True)
        except Exception as e:
            print(f"Lỗi khi làm sạch thư mục temp: {e}")
    
    def on_table_cell_clicked(self, row, column):
        """Xử lý khi click vào cell trong table (hiển thị kết quả thống kê)
        
        Khi click vào bất kỳ cell nào trong hàng, sẽ lấy profile ID từ cột 0 (ID) 
        và load file {user_id}_total_points.json để hiển thị lên table_count
        """
        try:
            table = self.findChild(QTableWidget, 'table')
            if not table:
                print("⚠️ Không tìm thấy widget 'table' trong UI.")
                return
            
            # Thử lấy user_id theo nhiều cách thay vì chỉ cột 0
            def extract_user_id_from_row(t: QTableWidget, r: int) -> str:
                # 1) Ưu tiên theo tiêu đề cột 'user_id' hoặc 'id'
                try:
                    col_count = t.columnCount()
                    for c in range(col_count):
                        header_item = t.horizontalHeaderItem(c)
                        header = header_item.text().strip().lower() if header_item else ""
                        if header in ("user_id", "userid", "id", "uid"):
                            cell = t.item(r, c)
                            if cell and cell.text().strip():
                                return cell.text().strip()
                except Exception:
                    pass
                # 2) Nếu không có tiêu đề phù hợp, thử tất cả ô: chọn ô có toàn số và dài >= 8
                try:
                    col_count = t.columnCount()
                    candidate = None
                    for c in range(col_count):
                        cell = t.item(r, c)
                        text = cell.text().strip() if cell else ""
                        if text and text.isdigit() and len(text) >= 8:
                            candidate = text
                            break
                    if candidate:
                        return candidate
                except Exception:
                    pass
                # 3) Cuối cùng, thử cột 0 như cũ
                item0 = t.item(r, 0)
                return item0.text().strip() if item0 and item0.text().strip() else ""
            
            user_id = extract_user_id_from_row(table, row)
            print(f"👉 on_table_cell_clicked(row={row}, col={column}), user_id={user_id if user_id else None}")
            # Lưu user_id hiện tại để dùng cho interaction
            if user_id and user_id != 'N/A':
                self.current_user_id = user_id
            if user_id:
                if user_id and user_id != 'N/A':
                    # Chỉ load cấu hình profile khi click vào profile trên table
                    self.load_profile_config(user_id)
        except Exception as e:
            print(f"❌ Lỗi khi xử lý click vào table: {e}")
            import traceback
            traceback.print_exc()
    
    def load_profile_config(self, user_id):
        """Load cấu hình từ reator.json và áp dụng vào UI"""
        try:
            # Đường dẫn file reator.json
            reator_file = get_internal_path('data', 'options', user_id, 'reator.json')
            
            if not os.path.exists(reator_file):
                print(f"⚠️ Không tìm thấy file cấu hình: {reator_file}")
                # Không có file config, tiếp tục xử lý id_reaction.txt
            else:
                # Đọc file reator.json
                with open(reator_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                
                print(f"✅ Đã load cấu hình từ: {reator_file}")
                
                # Áp dụng mode (cmt_ai hoặc cmt_tc)
                mode = config.get('mode', 'cmt_tc')
                if mode == 'cmt_ai':
                    if hasattr(self, 'cmt_ai'):
                        self.cmt_ai.setChecked(True)
                    if hasattr(self, 'cmt_tc'):
                        self.cmt_tc.setChecked(False)
                else:  # cmt_tc
                    if hasattr(self, 'cmt_tc'):
                        self.cmt_tc.setChecked(True)
                    if hasattr(self, 'cmt_ai'):
                        self.cmt_ai.setChecked(False)
                
                # Áp dụng reactor_name (tích các checkbox reaction)
                reactor_names = config.get('reactor_name', [])
                
                # Reset tất cả reaction checkboxes
                reaction_checkboxes = getattr(self, 'reaction_checkboxes', [])
                for checkbox in reaction_checkboxes:
                    checkbox.setChecked(False)
                
                # Tích các reaction được chọn
                for reaction in reactor_names:
                    checkbox = getattr(self, reaction, None)
                    if checkbox:
                        checkbox.setChecked(True)
                
                # Áp dụng emoj (img, nhandan, gif)
                emoj = config.get('emoj', 'img')
                if emoj == 'nhandan':
                    if hasattr(self, 'nhandan'):
                        self.nhandan.setChecked(True)
                    if hasattr(self, 'img'):
                        self.img.setChecked(False)
                    if hasattr(self, 'gif'):
                        self.gif.setChecked(False)
                elif emoj == 'gif':
                    if hasattr(self, 'gif'):
                        self.gif.setChecked(True)
                    if hasattr(self, 'img'):
                        self.img.setChecked(False)
                    if hasattr(self, 'nhandan'):
                        self.nhandan.setChecked(False)
                else:  # img
                    if hasattr(self, 'img'):
                        self.img.setChecked(True)
                    if hasattr(self, 'nhandan'):
                        self.nhandan.setChecked(False)
                    if hasattr(self, 'gif'):
                        self.gif.setChecked(False)
                
                # Áp dụng post_id (from-to)
                post_id_range = config.get('post_id', '1-10')
                try:
                    post_id_from, post_id_to = post_id_range.split('-')
                    post_id_from = int(post_id_from.strip())
                    post_id_to = int(post_id_to.strip())
                    
                    if hasattr(self, 'post_id_from'):
                        self.post_id_from.setValue(post_id_from)
                    if hasattr(self, 'post_id_to'):
                        self.post_id_to.setValue(post_id_to)
                        
                    print(f"✅ Đã áp dụng post_id: {post_id_from}-{post_id_to}")
                except (ValueError, AttributeError) as e:
                    print(f"⚠️ Lỗi khi parse post_id '{post_id_range}': {e}")
                    # Fallback to default values
                    if hasattr(self, 'post_id_from'):
                        self.post_id_from.setValue(1)
                    if hasattr(self, 'post_id_to'):
                        self.post_id_to.setValue(10)
                
                # Áp dụng comment_list (đặt lại text cho nd_cmt nếu có)
                comment_list = config.get('comment_list', [])
                if comment_list and hasattr(self, 'nd_cmt'):
                    # Join các comment thành text với mỗi dòng là một comment
                    comment_text = '\n'.join(comment_list)
                    self.nd_cmt.setPlainText(comment_text)
                    print(f"✅ Đã load {len(comment_list)} comment từ reator.json")
        
        except Exception as e:
            print(f"❌ Lỗi khi load cấu hình profile: {e}")
            import traceback
            traceback.print_exc()
        try:
            # Load thông tin tương tác từ info.json và hiển thị trong table_interaction
            info_file = get_internal_path('data', 'options', user_id, 'info.json')
            print(f"🔍 Đường dẫn file info.json: {info_file}")
            if os.path.exists(info_file):
                print(f"✅ File info.json tồn tại")
                with open(info_file, 'r', encoding='utf-8') as f:
                    info_data = json.load(f)
                    print(f"📖 Đã load dữ liệu từ info.json")
                
                # Hiển thị thông tin trong table_interaction
                self.display_info_in_table_interaction(info_data)
                print(f"📋 Đã hiển thị thông tin tương tác từ {info_file}")
            else:
                print(f"⚠️ Không tìm thấy file info.json: {info_file}")
                # Fallback: hiển thị id_reaction.txt nếu có
                id_reaction_file = get_internal_path('data', 'options', user_id, 'id_reaction.txt')
                if os.path.exists(id_reaction_file):
                    print(f"🔄 Fallback: hiển thị id_reaction.txt")
                    with open(id_reaction_file, 'r', encoding='utf-8') as f:
                        id_content = f.read().strip()
                    
                    if id_content:
                        ids = [line.strip() for line in id_content.splitlines() if line.strip()]
                        self.display_ids_in_table_interaction(ids)
                        print(f"📋 Đã hiển thị {len(ids)} ID từ {id_reaction_file}")
                else:
                    print(f"⚠️ Không tìm thấy cả info.json và id_reaction.txt")
                
        except Exception as e:
            print(f"❌ Lỗi khi load info.json: {e}")
            import traceback
            traceback.print_exc()
    
    def display_info_in_table_interaction(self, info_data):
        """Hiển thị thông tin tương tác chi tiết từ info.json trong table_interaction"""
        try:
            table_interaction = self.findChild(QTableWidget, 'table_interaction')
            if not table_interaction:
                print("⚠️ Không tìm thấy table_interaction")
                return
            
            # Xóa dữ liệu cũ
            table_interaction.clearContents()
            table_interaction.setRowCount(0)
            
            # Thiết lập tiêu đề cột
            table_interaction.setColumnCount(6)
            table_interaction.setHorizontalHeaderLabels([
                "ID tương tác", 
                "Mode", 
                "Post ID", 
                "Reaction", 
                "Comment",
                "Emoji"
            ])
            
            row = 0
            total_interactions = 0
            
            # Duyệt qua từng interaction_id trong info_data
            for interaction_id, interaction_data in info_data.items():
                mode = interaction_data.get('mode', 'unknown')
                posts = interaction_data.get('posts', {})
                
                if not posts:
                    # Nếu không có posts, vẫn hiển thị interaction_id với mode
                    table_interaction.insertRow(row)
                    
                    # Cột 1: ID tương tác
                    id_item = QTableWidgetItem(interaction_id)
                    id_item.setForeground(QColor(255, 255, 255))
                    table_interaction.setItem(row, 0, id_item)
                    
                    # Cột 2: Mode
                    mode_item = QTableWidgetItem(mode)
                    mode_item.setForeground(QColor(255, 255, 255))
                    table_interaction.setItem(row, 1, mode_item)
                    
                    # Các cột còn lại để trống
                    for col in range(2, 6):
                        empty_item = QTableWidgetItem("")
                        empty_item.setForeground(QColor(255, 255, 255))
                        table_interaction.setItem(row, col, empty_item)
                    
                    row += 1
                    continue
                
                # Duyệt qua từng post và tạo hàng riêng cho mỗi post
                post_count = len(posts)
                start_row = row
                
                for i, (post_id, post_data) in enumerate(posts.items()):
                    table_interaction.insertRow(row)
                    total_interactions += 1
                    
                    # Cột 3: Post ID
                    post_id_item = QTableWidgetItem(post_id)
                    post_id_item.setForeground(QColor(255, 255, 255))
                    table_interaction.setItem(row, 2, post_id_item)
                    
                    # Cột 4: Reaction
                    reaction = post_data.get('reaction', 'none')
                    reaction_emojis = {
                        'like': '👍',
                        'love': '❤',
                        'care': '😘',
                        'haha': '🤣',
                        'wow': '😮',
                        'sad': '😢',
                        'angry': '😡',
                        'none': '❌'
                    }
                    reaction_display = reaction_emojis.get(reaction, reaction)
                    reaction_item = QTableWidgetItem(reaction_display)
                    reaction_item.setForeground(QColor(255, 255, 255))
                    table_interaction.setItem(row, 3, reaction_item)
                    
                    # Cột 5: Comment
                    comment = post_data.get('comment', '')
                    comment_display = comment[:50] + ("..." if len(comment) > 50 else "")
                    
                    comment_item = QTableWidgetItem(comment_display)
                    comment_item.setForeground(QColor(255, 255, 255))
                    table_interaction.setItem(row, 4, comment_item)
                    
                    # Cột 6: Emoji
                    emoji = post_data.get('emoji')
                    emoji_display = ""
                    if emoji == 'img':
                        emoji_display = "Ảnh"
                    elif emoji == 'nhandan':
                        emoji_display = "Nhãn nhán"
                    elif emoji == 'gif':
                        emoji_display = "GIF"
                    
                    emoji_item = QTableWidgetItem(emoji_display)
                    emoji_item.setForeground(QColor(255, 255, 255))
                    table_interaction.setItem(row, 5, emoji_item)
                    
                    row += 1
                
                # Sau khi tạo tất cả hàng, set rowspan cho ID và Mode ở hàng đầu tiên
                if post_count > 1:
                    # Merge ID tương tác (cột 0) cho tất cả hàng của nhóm này
                    id_item = QTableWidgetItem(interaction_id)
                    id_item.setForeground(QColor(255, 255, 255))
                    table_interaction.setItem(start_row, 0, id_item)
                    table_interaction.setSpan(start_row, 0, post_count, 1)
                    
                    # Merge Mode (cột 1) cho tất cả hàng của nhóm này
                    mode_item = QTableWidgetItem(mode)
                    mode_item.setForeground(QColor(255, 255, 255))
                    table_interaction.setItem(start_row, 1, mode_item)
                    table_interaction.setSpan(start_row, 1, post_count, 1)
            
            # Điều chỉnh kích thước cột
            table_interaction.resizeColumnsToContents()
            
            # Tự động căn chỉnh để lấp đầy bảng
            header = table_interaction.horizontalHeader()
            if header:
                from PyQt6.QtWidgets import QHeaderView
                header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            
            # Đặt màu chữ mặc định cho cả bảng
            table_interaction.setStyleSheet("""
                QTableWidget {
                    color: white;
                }
                QHeaderView::section {
                    color: white;
                }
            """)
            
            print(f"✅ Đã hiển thị {total_interactions} tương tác chi tiết từ info.json")
            
        except Exception as e:
            print(f"❌ Lỗi khi hiển thị info.json trong table_interaction: {e}")
            import traceback
            traceback.print_exc()
    
    def display_ids_in_table_interaction(self, ids):
        """Hiển thị danh sách ID trong table_interaction"""
        try:
            table_interaction = self.findChild(QTableWidget, 'table_interaction')
            if not table_interaction:
                print("⚠️ Không tìm thấy table_interaction")
                return
            
            # Xóa dữ liệu cũ
            table_interaction.clearContents()
            table_interaction.setRowCount(0)
            
            # Đảm bảo có đủ cột (chỉ cần 1 cột cho ID)
            if table_interaction.columnCount() < 1:
                table_interaction.setColumnCount(1)
                table_interaction.setHorizontalHeaderLabels(["ID tương tác"])
            
            # Thêm một hàng duy nhất với danh sách ID
            row = table_interaction.rowCount()
            table_interaction.insertRow(row)
            
            print(f"🔍 DEBUG: After insertRow, rowCount={table_interaction.rowCount()}, columnCount={table_interaction.columnCount()}")
            
            # Duy nhất 1 cột: ID tương tác (hiển thị danh sách ID)
            ids_text = '\n'.join(ids)
            ids_item = QTableWidgetItem(ids_text)
            ids_item.setForeground(QColor(255, 255, 255))
            table_interaction.setItem(row, 0, ids_item)
            
            print(f"🔍 DEBUG: Setting ids_text='{repr(ids_text)}' to table_interaction row {row}, col 0")
            print(f"🔍 DEBUG: ids_item.text() after setting: '{repr(ids_item.text())}'")
            
            # Kiểm tra xem item có được set đúng không
            check_item = table_interaction.item(row, 0)
            if check_item:
                print(f"🔍 DEBUG: Retrieved item text: '{repr(check_item.text())}'")
            else:
                print(f"🔍 DEBUG: No item found at row {row}, col 0")
            
            # Điều chỉnh kích thước cột
            table_interaction.resizeColumnsToContents()
            
            # Tự động căn chỉnh để lấp đầy bảng
            header = table_interaction.horizontalHeader()
            if header:
                from PyQt6.QtWidgets import QHeaderView
                header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            
            # Đặt màu chữ mặc định cho cả bảng
            table_interaction.setStyleSheet("""
                QTableWidget {
                    color: white;
                }
                QHeaderView::section {
                    color: white;
                }
            """)
            
            print(f"✅ Đã hiển thị {len(ids)} ID trong table_interaction")
            
        except Exception as e:
            print(f"❌ Lỗi khi hiển thị ID trong table_interaction: {e}")
            import traceback
            traceback.print_exc()
    
    def on_table_selection_changed(self):
        """Hiển thị theo hàng đang chọn khi thay đổi lựa chọn (bằng chuột/bàn phím)"""
        try:
            table = self.findChild(QTableWidget, 'table')
            if not table:
                return
            selected = table.selectedItems()
            if not selected:
                return
            # Lấy hàng đầu tiên trong lựa chọn
            row = selected[0].row()
            self.on_table_cell_clicked(row, 0)
        except Exception as e:
            print(f"❌ Lỗi on_table_selection_changed: {e}")
    
    def on_table_2_cell_clicked(self, row, column):
        """Xử lý khi click vào cell trong table_2 (hiển thị kết quả thống kê)
        
        Khi click vào bất kỳ cell nào trong hàng, sẽ lấy user_id từ cột 2 (User ID) 
        và hiển thị dialog hỏi hiển thị danh sách bạn bè hay danh sách tương tác
        """
        try:
            table_2 = self.findChild(QTableWidget, 'table_2')
            if not table_2:
                print("⚠️ Không tìm thấy widget 'table_2' trong UI.")
                return
            
            # Lấy user_id từ cột 2 (User ID)
            user_id_item = table_2.item(row, 2)  # Cột 2 là User ID
            if not user_id_item:
                print(f"⚠️ Không tìm thấy User ID ở hàng {row}")
                return
            
            user_id = user_id_item.text().strip()
            if not user_id or user_id == 'N/A':
                QMessageBox.warning(self, "Cảnh báo", "Không có User ID để hiển thị dữ liệu!")
                return
            
            print(f"👉 on_table_2_cell_clicked(row={row}, col={column}), user_id={user_id}")
            
            # Lưu user_id hiện tại để dùng cho interaction
            self.current_user_id = user_id
            
            # Load cấu hình từ reator.json nếu có
            self.load_profile_config(user_id)
            
            # Hiển thị dialog hỏi chọn loại dữ liệu
            msg_box = QMessageBox(self)
            msg_box.setWindowTitle("Chọn loại dữ liệu")
            msg_box.setText(f"Bạn muốn hiển thị loại dữ liệu nào cho User ID: {user_id}?")
            msg_box.setIcon(QMessageBox.Icon.Question)
            
            # Tạo các button
            friends_button = msg_box.addButton("👥 Danh sách bạn bè", QMessageBox.ButtonRole.ActionRole)
            interaction_button = msg_box.addButton("📊 Danh sách tương tác", QMessageBox.ButtonRole.ActionRole)
            cancel_button = msg_box.addButton("❌ Hủy", QMessageBox.ButtonRole.RejectRole)
            
            # Set màu cho các button
            friends_button.setStyleSheet("QPushButton { background-color: #4CAF50; color: white; font-weight: bold; }")
            interaction_button.setStyleSheet("QPushButton { background-color: #2196F3; color: white; font-weight: bold; }")
            cancel_button.setStyleSheet("QPushButton { background-color: #f44336; color: white; font-weight: bold; }")
            
            msg_box.setDefaultButton(friends_button)
            msg_box.exec()
            
            clicked_button = msg_box.clickedButton()
            
            if clicked_button == friends_button:
                # Hiển thị danh sách bạn bè
                self.display_friends_for_user(user_id)
            elif clicked_button == interaction_button:
                # Hiển thị danh sách tương tác (như cũ)
                # Thử nhiều tên file để tránh lệch chuẩn (_total_points.json vs _total_point.json)
                import os
                base_path = get_base_path()
                candidate_files = [
                    get_internal_path('data', 'statistics', f"{user_id}_total_points.json"),
                    get_internal_path('data', 'statistics', f"{user_id}_total_point.json"),
                    get_internal_path('temp', "total_points.json"),
                    get_internal_path('temp', "total_point.json"),
                ]
                existing_file = next((p for p in candidate_files if os.path.exists(p)), None)
                if existing_file:
                    print(f"🖱️ Click table_2: {user_id} → hiển thị danh sách tương tác từ {existing_file}")
                    self.load_and_display_total_points_to_table_count(existing_file)
                else:
                    print(f"📁 Không tìm thấy file điểm cho {user_id}. Đã thử: {', '.join(candidate_files)}")
            # Nếu hủy thì không làm gì
            
        except Exception as e:
            print(f"❌ Lỗi khi xử lý click vào table_2: {e}")
            import traceback
            traceback.print_exc()
    
    def display_friends_for_user(self, user_id):
        """Load và hiển thị danh sách bạn bè cho user_id từ file _internal/data/friends/{user_id}.json"""
        try:
            import os
            import json
            
            # Đường dẫn file bạn bè
            friends_file = get_internal_path('data', 'friends', f"{user_id}.json")
            
            # Kiểm tra file có tồn tại không
            if not os.path.exists(friends_file):
                QMessageBox.warning(self, "Cảnh báo", 
                    f"Không tìm thấy file danh sách bạn bè!\n\n"
                    f"File: {friends_file}\n\n"
                    f"Vui lòng chạy chức năng 'Lấy danh sách bạn bè' trước.")
                return
            
            # Đọc dữ liệu từ file JSON
            with open(friends_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if not data or not isinstance(data, dict):
                QMessageBox.warning(self, "Cảnh báo", "File dữ liệu bạn bè trống hoặc không đúng định dạng!")
                return
            
            # Lấy danh sách bạn bè từ data
            friends_list = data.get('friends', [])
            if not friends_list:
                QMessageBox.warning(self, "Cảnh báo", "Không có dữ liệu bạn bè nào trong file!")
                return
            
            # Hiển thị lên table_count
            self.display_friends_in_table_count(friends_list)
            
            # Hiển thị thông báo thành công
            total_friends = data.get('total_friends', 0)
            friends_found = data.get('friends_found', len(friends_list))
            
            QMessageBox.information(self, "Thành công", 
                f"✅ Đã hiển thị danh sách bạn bè thành công!\n\n"
                f"👤 User ID: {user_id}\n"
                f"📊 Tổng bạn bè: {total_friends}\n"
                f"✅ Đã tìm thấy: {friends_found}\n"
                f"📁 File: {os.path.basename(friends_file)}")
            
            print(f"✅ Đã hiển thị {friends_found} bạn bè của user {user_id} từ {friends_file}")
            
        except json.JSONDecodeError as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi đọc file JSON:\n{str(e)}")
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi hiển thị danh sách bạn bè:\n{str(e)}")
            import traceback
            traceback.print_exc()
    
    def on_table_2_selection_changed(self):
        """Hiển thị theo hàng đang chọn khi thay đổi lựa chọn trong table_2 (bằng chuột/bàn phím)"""
        try:
            table_2 = self.findChild(QTableWidget, 'table_2')
            if not table_2:
                return
            selected = table_2.selectedItems()
            if not selected:
                return
            # Lấy hàng đầu tiên trong lựa chọn
            row = selected[0].row()
            self.on_table_2_cell_clicked(row, 0)
        except Exception as e:
            print(f"❌ Lỗi on_table_2_selection_changed: {e}")
    
    def on_table_item_double_clicked(self, item):
        """Xử lý khi đúp chuột vào item trong table"""
        try:
            # Lấy hàng và cột của item được đúp chuột
            row = item.row()
            column = item.column()
            
            # Nếu đúp chuột vào cột đầu tiên (cột ID)
            if column == 0:
                # Lấy ID từ cột đầu tiên
                id_item = self.table_loc.item(row, 0)
                if id_item:
                    user_id = id_item.text().strip()
                    if user_id:
                        # Mở Facebook profile trên trình duyệt
                        import webbrowser
                        facebook_url = f"https://facebook.com/{user_id}"
                        webbrowser.open(facebook_url)
                        print(f"Đã mở Facebook profile: {facebook_url}")
        except Exception as e:
            print(f"Lỗi khi mở Facebook profile: {e}")
    
    def apply_table_colors(self):
        """Áp dụng màu sắc cho các ô trong bảng"""
        try:
            if not hasattr(self, 'table_loc'):
                return
                
            # Lấy số hàng và cột
            row_count = self.table_loc.rowCount()
            col_count = self.table_loc.columnCount()
            
            for row in range(row_count):
                for col in range(col_count):
                    item = self.table_loc.item(row, col)
                    if item is None:
                        continue
                    
                    text = item.text().strip()
                    
                    # Tô màu cho cột status
                    if col == 1:  # Cột status (giả sử là cột thứ 2)
                        if text.lower() == 'locked':
                            item.setBackground(QColor(255, 200, 200))  # Màu đỏ nhạt
                        elif text.lower() == 'normal':
                            item.setBackground(QColor(200, 255, 200))  # Màu xanh nhạt
                    
                    # Tô màu cho các cột năm (từ cột 2 trở đi)
                    elif col >= 2:
                        try:
                            value = int(text) if text.isdigit() else 0
                            if value > 0:
                                item.setBackground(QColor(200, 255, 200))  # Màu xanh nhạt
                        except ValueError:
                            pass
                            
        except Exception as e:
            print(f"Lỗi khi áp dụng màu sắc: {e}")
    
    def get_posts(self):
        """Xử lý khi click button duyet_btn"""
        try:
            # Làm sạch thư mục temp trước khi bắt đầu
            self.clean_temp_directory()
            
            # Tự động lưu cookies_tokens vào config/config.txt trước khi xử lý
            self.auto_save_cookies_tokens()
            
            # Lấy dữ liệu từ UI
            year_from = self.Year_from.text().strip()
            year_to = self.Year_to.text().strip()
                
            if not year_from or not year_to:
                QMessageBox.warning(self, "Cảnh báo", "Vui lòng nhập năm bắt đầu và năm kết thúc!")
                return
                
            try:
                since_year = int(year_from)
                until_year = int(year_to)
            except ValueError:
                QMessageBox.warning(self, "Cảnh báo", "Năm phải là số nguyên!")
                return
            
            # Ưu tiên lấy danh sách ID từ field Ids trên giao diện
            user_ids = []
            
            # Kiểm tra field Ids trên giao diện
            if hasattr(self, 'Ids') and self.Ids.toPlainText().strip():
                ids_text = self.Ids.toPlainText().strip()
                user_ids = [line.strip() for line in ids_text.splitlines() if line.strip()]
                print(f"📋 Đã lấy {len(user_ids)} ID từ field Ids trên giao diện")
            
            # Nếu không có ID từ giao diện, fallback về file config/IDs.txt
            if not user_ids:
                base_path = get_base_path()
                ids_file = get_internal_path('config', 'IDs.txt')
                if os.path.exists(ids_file):
                    with open(ids_file, 'r', encoding='utf-8') as f:
                        user_ids = [line.strip() for line in f.readlines() if line.strip()]
                    print(f"📋 Đã lấy {len(user_ids)} ID từ file config/IDs.txt")
                else:
                    QMessageBox.warning(self, "Cảnh báo", 
                        "Không tìm thấy ID nào!\n\n"
                        "Vui lòng:\n"
                        "• Nhập ID vào field 'Danh sách ID' trên giao diện, hoặc\n"
                        "• Đọc danh sách ID từ file trước.")
                    return
            
            if not user_ids:
                QMessageBox.warning(self, "Cảnh báo", "Không có ID nào để xử lý!")
                return
            
            # Xử lý tất cả ID như nhau: copy vào config/IDs.txt và sử dụng logic ban đầu
            print(f"📊 Xử lý {len(user_ids)} ID - đang copy vào config/IDs.txt...")
            
            # Copy danh sách ID vào config/IDs.txt (dù 1 ID hay nhiều ID)
            self.save_ids_to_file(user_ids)
            
            # Sử dụng logic ban đầu (process_count_with_ui) cho tất cả trường hợp
            self.process_count_with_ui(since_year, until_year, user_ids)
            
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi xử lý: {str(e)}")
            import traceback
            traceback.print_exc()
    
    def auto_save_cookies_tokens(self):
        """Tự động lưu cookies_tokens vào config/config.txt theo từng dòng"""
        try:
            # Tìm text area cookies_tokens
            cookies_tokens = self.findChild(QTextEdit, 'cookies_tokens')
            if not cookies_tokens:
                print("⚠️ Không tìm thấy cookies_tokens để lưu")
                return
            
            # Lấy nội dung từ cookies_tokens
            content = cookies_tokens.toPlainText().strip()
            if not content:
                print("⚠️ cookies_tokens trống, không có gì để lưu")
                return
            
            # Tạo thư mục config nếu chưa có
            base_path = get_base_path()
            data_dir = get_internal_path('config')
            if not os.path.exists(data_dir):
                os.makedirs(data_dir)
            
            # Lưu vào config/config.txt theo từng dòng
            config_file = get_internal_path('config', 'config.txt')
            with open(config_file, 'w', encoding='utf-8') as f:
                f.write(content)
            
            # Đếm số dòng
            lines = [line.strip() for line in content.splitlines() if line.strip()]
            print(f"✅ Đã tự động lưu {len(lines)} dòng cookies_tokens vào config/config.txt")
            
        except Exception as e:
            print(f"❌ Lỗi khi tự động lưu cookies_tokens: {e}")
            import traceback
            traceback.print_exc()
    
    def save_ids_to_file(self, user_ids):
        """Lưu danh sách ID vào file config/IDs.txt"""
        try:
            # Tạo thư mục config nếu chưa có
            base_path = get_base_path()
            data_dir = get_internal_path('config')
            if not os.path.exists(data_dir):
                os.makedirs(data_dir)
            
            # Lưu danh sách ID vào config/IDs.txt
            ids_file_path = get_internal_path('config', 'IDs.txt')
            with open(ids_file_path, 'w', encoding='utf-8') as f:
                for user_id in user_ids:
                    f.write(f"{user_id}\n")
            
            print(f"✅ Đã lưu {len(user_ids)} ID vào file: {ids_file_path}")
            
        except Exception as e:
            print(f"❌ Lỗi khi lưu danh sách ID: {e}")
            import traceback
            traceback.print_exc()
    
    def process_count_with_ui(self, since_year, until_year, user_ids):
        """Xử lý đếm bài viết với UI progress - sử dụng QThread"""
        from PyQt6.QtWidgets import QProgressDialog, QVBoxLayout, QLabel, QWidget, QProgressBar
        from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
        from worker.get_count_year import process_count_year_from_ui
        
        # Tạo custom progress dialog
        self.progress_widget = QWidget()
        self.progress_widget.setWindowTitle("Xử lý đếm bài viết")
        self.progress_widget.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.progress_widget.setFixedSize(400, 250)
        self.progress_widget.setStyleSheet("""
            QWidget {
                background-color: #f0f0f0;
                border-radius: 10px;
            }
            QLabel {
                color: #333;
                font-size: 12px;
            }
            QProgressBar {
                border: 2px solid #ddd;
                border-radius: 5px;
                text-align: center;
                background-color: #fff;
            }
            QProgressBar::chunk {
                background-color: #4CAF50;
                border-radius: 3px;
            }
            QPushButton {
                background-color: #e74c3c;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
            QPushButton:pressed {
                background-color: #a93226;
            }
        """)
        
        # Layout chính
        layout = QVBoxLayout(self.progress_widget)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Label tiêu đề
        title_label = QLabel("Đang xử lý đếm bài viết...")
        title_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #2c3e50;")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
        
        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, len(user_ids))
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Đang xử lý...")
        layout.addWidget(self.progress_bar)
        
        # Label hiển thị tiến độ xử lý
        self.progress_label = QLabel(f"Đang chuẩn bị xử lý {len(user_ids)} ID...")
        self.progress_label.setObjectName("progress_label")
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress_label.setStyleSheet("font-weight: bold; color: #2c3e50; font-size: 14px;")
        layout.addWidget(self.progress_label)
        
        # Label thời gian ước tính
        self.time_label = QLabel("Thời gian ước tính: Đang tính toán...")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time_label.setStyleSheet("color: #7f8c8d; font-size: 10px;")
        layout.addWidget(self.time_label)
        
        # Nút hủy
        from PyQt6.QtWidgets import QPushButton
        self.cancel_button = QPushButton("❌ HỦY")
        self.cancel_button.clicked.connect(self.cancel_processing)
        self.cancel_button.setFixedHeight(35)
        layout.addWidget(self.cancel_button)
        
        self.progress_widget.show()
        
        # Lưu thời gian bắt đầu
        import time
        self.start_time = time.time()
        
        # Khởi tạo biến hủy
        self.is_cancelled = False
        
        # Lấy cookies_tokens từ UI
        cookies_tokens_text = ""
        if hasattr(self, 'cookies_tokens') and self.cookies_tokens.toPlainText().strip():
            cookies_tokens_text = self.cookies_tokens.toPlainText().strip()
        
        # Chuyển đổi user_ids thành text
        user_ids_text = "\n".join(user_ids)
        
        # Tạo QThread worker
        class CountWorker(QThread):
            progress_updated = pyqtSignal(int, int)  # current, total
            finished_processing = pyqtSignal(dict)  # results
            error_occurred = pyqtSignal(str)  # error message
            cancelled = pyqtSignal()  # signal khi bị hủy
            
            def __init__(self, cookies_tokens_text, user_ids_text, since_year, until_year, parent_app):
                super().__init__()
                self.cookies_tokens_text = cookies_tokens_text
                self.user_ids_text = user_ids_text
                self.since_year = since_year
                self.until_year = until_year
                self.parent_app = parent_app
            
            def run(self):
                try:
                    def progress_callback(current, total):
                        # Kiểm tra nếu đã bị hủy
                        if hasattr(self.parent_app, 'is_cancelled') and self.parent_app.is_cancelled:
                            print("🛑 Worker đã bị hủy, dừng xử lý...")
                            self.cancelled.emit()
                            return
                        self.progress_updated.emit(current, total)
                    
                    # Kiểm tra hủy trước khi bắt đầu
                    if hasattr(self.parent_app, 'is_cancelled') and self.parent_app.is_cancelled:
                        print("🛑 Worker bị hủy trước khi bắt đầu...")
                        self.cancelled.emit()
                        return
                    
                    results = process_count_year_from_ui(
                        cookies_tokens_text=self.cookies_tokens_text,
                        user_ids_text=self.user_ids_text,
                        since_year=self.since_year,
                        until_year=self.until_year,
                        progress_callback=progress_callback,
                        cancel_check=lambda: hasattr(self.parent_app, 'is_cancelled') and self.parent_app.is_cancelled
                    )
                    
                    # Kiểm tra hủy trước khi emit kết quả
                    if hasattr(self.parent_app, 'is_cancelled') and self.parent_app.is_cancelled:
                        print("🛑 Worker bị hủy trước khi trả kết quả...")
                        self.cancelled.emit()
                        return
                    
                    self.finished_processing.emit(results)
                    
                except Exception as e:
                    if hasattr(self.parent_app, 'is_cancelled') and self.parent_app.is_cancelled:
                        print("🛑 Worker bị hủy do exception...")
                        self.cancelled.emit()
                    else:
                        self.error_occurred.emit(str(e))
        
        # Tạo và kết nối worker
        self.count_worker = CountWorker(cookies_tokens_text, user_ids_text, since_year, until_year, self)
        
        # Kết nối signals
        self.count_worker.progress_updated.connect(self.update_progress)
        self.count_worker.finished_processing.connect(self.handle_results)
        self.count_worker.error_occurred.connect(self.handle_error)
        self.count_worker.cancelled.connect(self.handle_cancelled)
        
        # Bắt đầu worker
        self.count_worker.start()
    
    
    def update_progress(self, current, total):
        """Cập nhật progress dialog - hiển thị số ID đã xử lý / tổng số"""
        import time
        
        if not hasattr(self, 'progress_widget') or not self.progress_widget:
            return
        
        # Tìm các widget trong progress dialog
        progress_bar = self.progress_widget.findChild(QProgressBar)
        progress_label = self.progress_widget.findChild(QLabel, "progress_label")
        time_label = self.progress_widget.findChild(QLabel, "time_label")
        
        if progress_bar:
            # Cập nhật progress bar
            progress_bar.setValue(current)
            progress_bar.setMaximum(total)
            progress_bar.setFormat(f"{current}/{total} ID ({int(current/total*100)}%)")
        
        if progress_label:
            # Cập nhật label tiến độ - chỉ hiển thị số ID đã xử lý
            progress_label.setText(f"Đã xử lý: {current}/{total} ID")
        
        # Hiển thị thời gian đã trôi qua
        if current > 0 and hasattr(self, 'start_time'):
            elapsed_time = time.time() - self.start_time
            elapsed_minutes = int(elapsed_time // 60)
            elapsed_seconds = int(elapsed_time % 60)
            
            if elapsed_minutes > 0:
                time_text = f"Thời gian đã trôi qua: {elapsed_minutes}m {elapsed_seconds}s"
            else:
                time_text = f"Thời gian đã trôi qua: {elapsed_seconds}s"
            
            if time_label:
                time_label.setText(time_text)
        
        # Kiểm tra nếu hoàn thành 100% thì đóng ngay lập tức
        if current >= total and total > 0:
            print(f"✅ Hoàn thành 100% - đóng progress dialog ngay lập tức")
            self.close_progress_dialog()
    
    def update_status(self, status):
        """Cập nhật trạng thái hiện tại"""
        if not hasattr(self, 'progress_widget') or not self.progress_widget:
            return
        
        detail_label = self.progress_widget.findChild(QLabel, "detail_label")
        if detail_label:
            detail_label.setText(status)
        QApplication.processEvents()
    
    def handle_results(self, results):
        """Xử lý kết quả cuối cùng - đóng dialog và hiển thị kết quả"""
        try:
            print(f"🔄 Đang xử lý kết quả cuối cùng...")
            
            # Đóng progress dialog ngay lập tức
            self.close_progress_dialog()
            
            if results:
                # Kết quả đã được gộp trong worker, chỉ cần hiển thị
                print(f"📊 Hiển thị kết quả cho {len(results)} user...")
                self.display_results_in_table(results)
                
                QMessageBox.information(self, "Hoàn thành", 
                    f"Đã xử lý xong {len(results)} ID!\nKết quả đã được hiển thị trong bảng.")
            else:
                print(f"⚠️ Không có kết quả nào!")
                QMessageBox.warning(self, "Cảnh báo", "Không có kết quả nào!")
                
        except Exception as e:
            print(f"❌ Lỗi khi xử lý kết quả: {e}")
            import traceback
            traceback.print_exc()
            # Force close dialog nếu có lỗi
            self.close_progress_dialog()
    
    def handle_error(self, error_msg):
        """Xử lý lỗi - đóng dialog và hiển thị thông báo"""
        try:
            print(f"❌ Đang xử lý lỗi: {error_msg}")
            
            # Đóng progress dialog
            self.close_progress_dialog()
            
            # Hiển thị thông báo lỗi
            QMessageBox.critical(self, "Lỗi", error_msg)
            
        except Exception as e:
            print(f"❌ Lỗi khi xử lý lỗi: {e}")
            import traceback
            traceback.print_exc()
            # Force close dialog nếu có lỗi
            self.close_progress_dialog()
    
    def cancel_processing(self):
        """Xử lý khi ấn nút hủy"""
        try:
            print("🛑 Người dùng ấn nút hủy...")
            
            # Đặt flag hủy
            self.is_cancelled = True
            
            # Dừng worker nếu đang chạy
            if hasattr(self, 'count_worker') and self.count_worker.isRunning():
                print("🛑 Đang dừng worker...")
                self.count_worker.terminate()  # Dừng worker ngay lập tức
                self.count_worker.wait(3000)  # Chờ tối đa 3 giây
            
            # Đóng progress dialog
            self.close_progress_dialog()
            
            print("✅ Đã hủy thành công")
            
        except Exception as e:
            print(f"❌ Lỗi khi hủy: {e}")
            import traceback
            traceback.print_exc()
            # Force close dialog nếu có lỗi
            self.close_progress_dialog()
    
    def handle_cancelled(self):
        """Xử lý khi worker bị hủy"""
        try:
            print("🛑 Worker đã bị hủy")
            
            # Đóng progress dialog
            self.close_progress_dialog()
            
            
        except Exception as e:
            print(f"❌ Lỗi khi xử lý hủy: {e}")
            import traceback
            traceback.print_exc()
            # Force close dialog nếu có lỗi
            self.close_progress_dialog()
    
    def close_progress_dialog(self):
        """Đóng progress dialog ngay lập tức"""
        try:
            if hasattr(self, 'progress_widget') and self.progress_widget:
                print(f"🔒 Đang đóng progress dialog...")
                self.progress_widget.close()
                self.progress_widget.hide()
                self.progress_widget.deleteLater()
                self.progress_widget = None
                print(f"✅ Đã đóng progress dialog")
        except Exception as e:
            print(f"❌ Lỗi khi đóng progress dialog: {e}")
    
    def display_results_in_table(self, results):
        """Hiển thị kết quả lên table_loc"""
        try:
            table_loc = self.findChild(QTableWidget, 'table_loc')
            if not table_loc:
                print("Không tìm thấy table_loc")
                return
            
            # Lấy tất cả năm từ kết quả
            all_years = set()
            for user_result in results.values():
                if user_result.get("status") == "normal":
                    all_years.update(user_result.get("data", {}).keys())
            
            all_years = sorted(all_years)
            
            # Thiết lập bảng
            table_loc.setRowCount(len(results))
            table_loc.setColumnCount(len(all_years) + 2)  # +2 cho ID và Status
            
            # Đặt header
            headers = ['ID', 'Status'] + [str(year) for year in all_years]
            table_loc.setHorizontalHeaderLabels(headers)
            
            # Điền dữ liệu
            for row, (user_id, user_result) in enumerate(results.items()):
                # Cột ID
                table_loc.setItem(row, 0, QTableWidgetItem(str(user_id)))
                
                # Cột Status
                status = user_result.get("status", "unknown")
                table_loc.setItem(row, 1, QTableWidgetItem(status))
                
                # Các cột năm
                if status == "normal":
                    year_data = user_result.get("data", {})
                    for col, year in enumerate(all_years, start=2):
                        count = year_data.get(str(year), "0")
                        table_loc.setItem(row, col, QTableWidgetItem(str(count)))
                else:
                    # Nếu không phải normal, điền "0" cho tất cả năm
                    for col in range(2, len(all_years) + 2):
                        table_loc.setItem(row, col, QTableWidgetItem("0"))
            
            # Tự động điều chỉnh kích thước cột
            table_loc.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            
            # Áp dụng màu sắc cho bảng
            self.apply_table_colors()
            
        except Exception as e:
            print(f"Lỗi hiển thị kết quả: {e}")
            import traceback
            traceback.print_exc()
    
    def display_json_results_in_table(self, json_file=None):
        """Hiển thị kết quả từ file JSON lên bảng"""
        try:
            # Import hàm đọc JSON
            from worker.get_count_year import load_results_from_json
            
            if json_file is None:
                base_path = get_base_path()
                json_file = get_internal_path('temp', 'results_count_by_year.json')
            
            # Đọc kết quả từ file JSON
            results = load_results_from_json(json_file)
            if not results:
                QMessageBox.warning(self, "Cảnh báo", "Không có dữ liệu để hiển thị")
                return
            
            # Hiển thị kết quả lên bảng
            self.display_results_in_table(results)
            
            QMessageBox.information(self, "Thành công", 
                                  f"Đã hiển thị {len(results)} kết quả từ file JSON")
            
        except Exception as e:
            print(f"❌ Lỗi display_json_results_in_table: {e}")
            QMessageBox.critical(self, "Lỗi", f"Không thể hiển thị kết quả: {e}")
            import traceback
            traceback.print_exc()
    
    def load_data_from_file(self, file_path):
        """Load dữ liệu từ file JSON"""
        try:
            import json
            
            if not os.path.exists(file_path):
                print(f"File không tồn tại: {file_path}")
                return None
                
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                print(f"Đã load dữ liệu từ file: {file_path}")
                return data
                
        except Exception as e:
            print(f"Lỗi load dữ liệu từ file: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def load_default_data(self):
        """Load dữ liệu mặc định từ file results_count_by_year.json, config.txt, token_chat.txt và total_points.json"""
        try:
            import glob
            import os
            
            # 1. Load file config.txt vào cookies_tokens
            self.load_config_to_cookies_tokens()
            
            # 2. Load file token_chat.txt vào lineEdit (token_chat_gpt)
            self.load_token_chat_to_lineEdit()
            
            # 2.5. Load file api_nst.txt vào token_nst
            self.load_api_nst_to_token_nst()
            
            # 2.6. Load file api_nst.txt vào token_nst_2
            self.load_api_nst_to_token_nst_2()
            
            # 3. Load profiles từ data/profile.json vào table (tab Trích xuất)
            self.load_profiles_to_table()
            
            # 3.1. Load profiles từ data/profile.json vào table_2 (tab Lọc tương tác)
            self.load_profiles_to_table_2()
            
            # 3.2. Set ngày hiện tại cho time_to
            self.set_current_date_to_time_to()
            
            # 4. Load file total_points.json vào table (tab Trích xuất) - chỉ nếu không có profiles
            # self.load_total_points_from_file()
            
            # 5. Bỏ logic load file results_count_by_year.json mặc định
            # (Đã xóa để tránh lỗi không tìm thấy file)
            
        except Exception as e:
            print(f"Lỗi load dữ liệu mặc định: {e}")
            import traceback
            traceback.print_exc()
    
    def save_results_to_file(self, results):
        """Lưu kết quả vào file JSON"""
        try:
            import json
            from datetime import datetime
            
            # Tạo tên file với timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"results_count_{timestamp}.json"
            
            # Lưu vào thư mục temp
            base_path = get_base_path()
            temp_dir = get_internal_path('temp')
            if not os.path.exists(temp_dir):
                os.makedirs(temp_dir)
                
            filepath = os.path.join(temp_dir, filename)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(results, f, ensure_ascii=False, indent=2)
            
            print(f"Đã lưu kết quả vào: {filepath}")
            
        except Exception as e:
            print(f"Lỗi lưu file: {e}")
    
    def export_table_to_csv(self):
        """Xuất dữ liệu từ table_loc ra file CSV"""
        try:
            if not hasattr(self, 'table_loc'):
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy bảng dữ liệu!")
                return
            
            # Hiển thị hộp thoại chọn file
            file_path, _ = QFileDialog.getSaveFileName(
                self,
                "Lưu file CSV",
                "table_data.csv",
                "CSV Files (*.csv);;All Files (*)"
            )
            
            if not file_path:
                return  # Người dùng hủy
            
            # Lấy dữ liệu từ bảng
            table = self.table_loc
            rows = table.rowCount()
            cols = table.columnCount()
            
            if rows == 0 or cols == 0:
                QMessageBox.warning(self, "Cảnh báo", "Bảng không có dữ liệu!")
                return
            
            # Ghi dữ liệu ra file CSV
            import csv
            with open(file_path, 'w', newline='', encoding='utf-8-sig') as csvfile:
                writer = csv.writer(csvfile)
                
                # Ghi header (tên cột)
                header = []
                for col in range(cols):
                    header_item = table.horizontalHeaderItem(col)
                    header.append(header_item.text() if header_item else f"Column {col}")
                writer.writerow(header)
                
                # Ghi dữ liệu từng dòng
                for row in range(rows):
                    row_data = []
                    for col in range(cols):
                        item = table.item(row, col)
                        row_data.append(item.text() if item else "")
                    writer.writerow(row_data)
            
            QMessageBox.information(self, "Thành công", f"Đã xuất dữ liệu ra file:\n{file_path}")
            print(f"Đã xuất CSV: {file_path}")
            
        except Exception as e:
            print(f"Lỗi xuất CSV: {e}")
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi xuất file CSV:\n{str(e)}")
            import traceback
            traceback.print_exc()
    
    
    def read_id_list(self):
        """Đọc danh sách ID từ file và copy vào data\IDs.txt"""
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self, "Chọn file danh sách ID", "", "Text Files (*.txt);;All Files (*)")
            
            if file_path:
                # Đọc nội dung file được chọn
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # Tạo thư mục data nếu chưa có
                data_dir = get_internal_path('data')
                if not os.path.exists(data_dir):
                    os.makedirs(data_dir)
                
                # Copy nội dung vào data\IDs.txt
                target_path = os.path.join(data_dir, "IDs.txt")
                with open(target_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                
                # Đọc lại để hiển thị trong table
                ids = [line.strip() for line in content.splitlines() if line.strip()]
                
                # Hiển thị danh sách lên table_loc
                self.display_ids_in_table_loc(ids)
                
                # Đồng thời hiển thị lên field Ids trên giao diện
                if hasattr(self, 'Ids') and self.Ids:
                    # Chuyển đổi danh sách IDs thành text để hiển thị
                    ids_text = '\n'.join(ids)
                    self.Ids.setPlainText(ids_text)
                    print(f"✅ Đã hiển thị {len(ids)} ID lên field Ids trên giao diện")
                else:
                    print("⚠️ Không tìm thấy field Ids trên giao diện")
                
                QMessageBox.information(self, "Thành công", 
                    f"Đã copy {len(ids)} ID từ {os.path.basename(file_path)} vào data\\IDs.txt\n"
                    f"Và hiển thị lên field 'Danh sách ID' trên giao diện")
                
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Không thể đọc danh sách ID: {str(e)}")
    
    def read_cookies_list(self):
        """Đọc danh sách cookies từ file txt và hiển thị lên cookies_tokens"""
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self, "Chọn file danh sách cookies", "", "Text Files (*.txt);;All Files (*)")
            
            if file_path:
                # Đọc nội dung file được chọn
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # Tìm text area cookies_tokens và hiển thị nội dung
                cookies_tokens = self.findChild(QTextEdit, 'cookies_tokens')
                
                if cookies_tokens:
                    # Xử lý nội dung để đảm bảo format đúng từng dòng
                    lines = content.strip().splitlines()
                    formatted_content = '\n'.join(line.strip() for line in lines if line.strip())
                    
                    # Set nội dung vào QTextEdit
                    cookies_tokens.setPlainText(formatted_content)
                    
                    # Scroll lên đầu để đảm bảo người dùng thấy nội dung
                    cursor = cookies_tokens.textCursor()
                    cursor.movePosition(QTextCursor.MoveOperation.Start)
                    cookies_tokens.setTextCursor(cursor)
                    
                    # Đếm số dòng có nội dung
                    non_empty_lines = [line.strip() for line in lines if line.strip()]
                    
                    QMessageBox.information(self, "Thành công", 
                        f"Đã đọc {len(non_empty_lines)} dòng cookies từ {os.path.basename(file_path)}")
                else:
                    QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy text area cookies_tokens")
                
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Không thể đọc file cookies: {str(e)}")
    
    def display_ids_in_table_loc(self, ids):
        """Hiển thị danh sách ID trong bảng table_loc"""
        try:
            table_loc = self.findChild(QTableWidget, 'table_loc')
            if table_loc:
                table_loc.setRowCount(len(ids))
                table_loc.setColumnCount(1)
                table_loc.setHorizontalHeaderLabels(['ID'])
                
                # Điền dữ liệu vào bảng
                for i, id_value in enumerate(ids):
                    item = QTableWidgetItem(str(id_value))
                    table_loc.setItem(i, 0, item)
                
                # Tự động điều chỉnh kích thước cột
                table_loc.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
                
        except Exception as e:
            print(f"Lỗi hiển thị danh sách ID trong table_loc: {e}")
    
    
    
    
    
    
    
    
    def get_friend_btn_handler(self):
        """Xử lý khi click button get_friend_btn - lấy danh sách bạn bè"""
        try:
            print("🚀 Bắt đầu lấy danh sách bạn bè...")
            
            # Đọc profile.json để lấy thông tin profile
            import json
            import os
            profile_file = get_internal_path('data', 'profile.json')
            if not os.path.exists(profile_file):
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy file profile.json!")
                return
            
            with open(profile_file, 'r', encoding='utf-8') as f:
                all_profiles = json.load(f)
            
            if not all_profiles:
                QMessageBox.warning(self, "Cảnh báo", "File profile.json trống!")
                return
            
            # Lấy profile đầu tiên (hoặc có thể mở rộng để chọn profile từ table_2 sau)
            profile_info = all_profiles[0]  # Lấy profile đầu tiên
            profile_id = profile_info.get('profile_id')
            user_id = profile_info.get('user_id')
            
            if not profile_id or not user_id:
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy profile_id hoặc user_id trong file profile.json!")
                return
            
            # Hiển thị dialog xác nhận
            reply = QMessageBox.question(
                self, 
                "Xác nhận", 
                f"Bạn có muốn bắt đầu lấy danh sách bạn bè không?\n\n"
                f"Profile ID: {profile_id}\n\n"
                "Quá trình này có thể mất vài phút tùy thuộc vào số lượng bạn bè.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes
            )
            
            if reply != QMessageBox.StandardButton.Yes:
                return
            
            # Tạo thư mục data/friends nếu chưa có
            friends_dir = get_internal_path('data', 'friends')
            if not os.path.exists(friends_dir):
                os.makedirs(friends_dir)
            
            # Lưu file theo user_id
            output_file = os.path.join(friends_dir, f"{user_id}.json")
            
            # Sử dụng NST Browser để lấy driver
            print("📋 Đang khởi tạo driver từ NST Browser...")
            from nst_browser.open_profile import launch_and_connect_to_browser
            
            driver = launch_and_connect_to_browser(profile_id)
            
            if not driver:
                QMessageBox.critical(self, "Lỗi", "Không thể khởi tạo driver từ NST Browser!")
                return
            
            try:
                # Truy cập vào trang bạn bè trước
                print("🌐 Đang truy cập facebook.com/me/friends/...")
                driver.get("https://facebook.com/me/friends/")
                
                # Chờ trang load
                import time
                time.sleep(3)
                
                # Kiểm tra xem có đang ở trang bạn bè không
                current_url = driver.current_url
                print(f"📍 URL hiện tại: {current_url}")
                
                # [Phần code để lấy friends_list sẽ được thêm vào đây sau]
                # Hiện tại tôi sẽ giả sử friends_list, total_friends, friends_found đã có
                
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump({
                        'total_friends': total_friends,
                        'friends_found': friends_found,
                        'friends': friends_list
                    }, f, ensure_ascii=False, indent=2)
                
                print(f"✅ Đã lưu {friends_found} bạn bè vào file: {output_file}")
                
            finally:
                # Đóng driver
                try:
                    driver.quit()
                    print("🔒 Đã đóng driver")
                except:
                    pass
                    
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi lấy danh sách bạn bè:\n{str(e)}")
            print(f"❌ Lỗi get_friend_btn_handler: {e}")
            import traceback
            traceback.print_exc()
    
    def display_friends_in_table(self, friends_list):
        """Hiển thị danh sách bạn bè trong table_loc"""
        try:
            table_loc = self.findChild(QTableWidget, 'table_loc')
            if not table_loc:
                print("Không tìm thấy table_loc")
                return
            
            # Thiết lập bảng với 3 cột: ID, Username, Name
            table_loc.setRowCount(len(friends_list))
            table_loc.setColumnCount(3)
            
            # Đặt header
            headers = ['ID', 'Username', 'Name']
            table_loc.setHorizontalHeaderLabels(headers)
            
            # Điền dữ liệu
            for row, friend in enumerate(friends_list):
                # Cột ID
                user_id = friend.get('user_id', 'N/A')
                table_loc.setItem(row, 0, QTableWidgetItem(str(user_id)))
                
                # Cột Username
                username = friend.get('username', 'N/A')
                table_loc.setItem(row, 1, QTableWidgetItem(str(username)))
                
                # Cột Name
                name = friend.get('name', 'N/A')
                table_loc.setItem(row, 2, QTableWidgetItem(str(name)))
            
            # Tự động điều chỉnh kích thước cột
            table_loc.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            
            print(f"✅ Đã hiển thị {len(friends_list)} bạn bè lên bảng")
            
        except Exception as e:
            print(f"Lỗi hiển thị danh sách bạn bè: {e}")
            import traceback
            traceback.print_exc()
    
    def display_friends_in_main_table(self, friends_list):
        """Hiển thị danh sách profiles trong table chính (tab Trích xuất) như table_2"""
        # Thay vì hiển thị friends_list, load profiles từ file như table_2
        self.load_profiles_to_table()
    
    def write_friends_handler(self):
        """Xử lý khi click button write_friends - xuất file friends theo user_id ra CSV"""
        try:
            import os
            import csv
            import json
            
            # Hiển thị dialog chọn user_id
            user_id, ok = QInputDialog.getText(
                self,
                "Chọn User ID",
                "Nhập User ID để xuất danh sách bạn bè:",
                QLineEdit.EchoMode.Normal,
                ""
            )
            
            if not ok or not user_id.strip():
                return
            
            user_id = user_id.strip()
            
            # Đường dẫn file JSON đầu vào
            json_file = get_internal_path('data', 'friends', f"{user_id}.json")
            
            # Kiểm tra file có tồn tại không
            if not os.path.exists(json_file):
                QMessageBox.warning(self, "Cảnh báo", f"Không tìm thấy file dữ liệu bạn bè!\n\nFile: {json_file}")
                return
            
            # Đọc dữ liệu từ file JSON
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if not data or not isinstance(data, dict):
                QMessageBox.warning(self, "Cảnh báo", "File dữ liệu bạn bè trống hoặc không đúng định dạng!")
                return
            
            # Lấy danh sách bạn bè từ data
            friends_list = data.get('friends', [])
            if not friends_list:
                QMessageBox.warning(self, "Cảnh báo", "Không có dữ liệu bạn bè nào trong file!")
                return
            
            # Hiển thị dialog chọn nơi lưu file CSV
            csv_file_path, _ = QFileDialog.getSaveFileName(
                self,
                "Lưu file CSV",
                f"danh_sach_ban_be_{user_id}.csv",
                "CSV Files (*.csv);;All Files (*)"
            )
            
            if not csv_file_path:
                return  # Người dùng hủy
            
            # Xuất dữ liệu ra file CSV
            with open(csv_file_path, 'w', newline='', encoding='utf-8-sig') as csvfile:
                # Tạo writer với delimiter là dấu phẩy
                writer = csv.writer(csvfile)
                
                # Ghi header
                writer.writerow(['ID/Username', 'Tên'])
                
                # Ghi dữ liệu từng bạn bè
                for friend in friends_list:
                    user_id_friend = friend.get('user_id', '')
                    username = friend.get('username', '')
                    name = friend.get('name', '')
                    
                    # Ưu tiên hiển thị user_id, nếu không có thì username
                    id_username = user_id_friend if user_id_friend else username
                    
                    writer.writerow([id_username if id_username else 'N/A', name if name else 'N/A'])
            
            QMessageBox.information(
                self, 
                "Thành công", 
                f"✅ Đã xuất danh sách bạn bè thành công!\n\n"
                f"👤 User ID: {user_id}\n"
                f"📊 Tổng số bạn bè: {len(friends_list)}\n"
                f"📁 File CSV: {csv_file_path}\n"
                f"📄 File nguồn: {os.path.basename(json_file)}"
            )
            
            print(f"✅ Đã xuất {len(friends_list)} bạn bè của user {user_id} từ {json_file} ra CSV: {csv_file_path}")
            
        except json.JSONDecodeError as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi đọc file JSON:\n{str(e)}")
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi xuất file CSV:\n{str(e)}")
            import traceback
            traceback.print_exc()

    def get_posts_btn_handler(self):
        """Xử lý khi click button get_posts_btn - thống kê tương tác"""
        try:
            print("🚀 Bắt đầu thống kê tương tác...")
            
            # Lấy các profile được chọn từ table_2
            table = self.findChild(QTableWidget, 'table_2')
            if not table:
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy table_2!")
                return
            
            # Đọc profile.json để lấy thông tin đầy đủ (bao gồm token)
            import json
            import os
            profile_file = get_internal_path('data', 'profile.json')
            if not os.path.exists(profile_file):
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy file profile.json!")
                return
            
            with open(profile_file, 'r', encoding='utf-8') as f:
                all_profiles = json.load(f)
            
            # Tạo dictionary để tra cứu nhanh profile theo profile_id
            profiles_dict = {p.get('profile_id'): p for p in all_profiles}
            
            # Lấy các profile được chọn từ table_2
            selected_profiles = []
            row_count = table.rowCount()
            
            for row in range(row_count):
                # Lấy checkbox ở cột 0
                checkbox = table.cellWidget(row, 0)
                if checkbox and isinstance(checkbox, QCheckBox) and checkbox.isChecked():
                    # Lấy profile_id từ cột 1
                    profile_id_item = table.item(row, 1)
                    # Lấy user_id từ cột 2
                    user_id_item = table.item(row, 2)
                    
                    if profile_id_item and user_id_item:
                        profile_id = profile_id_item.text().strip()
                        user_id = user_id_item.text().strip()
                        
                        if profile_id and profile_id != 'N/A' and user_id and user_id != 'N/A':
                            # Lấy token từ profiles_dict
                            profile_info = profiles_dict.get(profile_id, {})
                            token = profile_info.get('token', '')
                            
                            if not token:
                                QMessageBox.warning(self, "Cảnh báo", 
                                    f"Profile {profile_id} không có token! Vui lòng kiểm tra lại file profile.json.")
                                return
                            
                            selected_profiles.append({
                                'profile_id': profile_id,
                                'user_id': user_id,
                                'token': token,
                                'row': row
                            })
            
            if not selected_profiles:
                QMessageBox.warning(self, "Cảnh báo", 
                    "Vui lòng chọn ít nhất một profile để thống kê!\n\n"
                    "Hãy tích vào checkbox ở cột 'Chọn' của các profile bạn muốn thống kê trong table_2.")
                return
            
            print(f"📋 Đã chọn {len(selected_profiles)} profile để thống kê")
            
            # Kiểm tra radio button nào được chọn
            time_radio = self.findChild(QRadioButton, 'time')
            soluong_radio = self.findChild(QRadioButton, 'soluong')
            
            since_date = None
            until_date = None
            limit = None
            
            if time_radio and time_radio.isChecked():
                # Lấy thời gian từ time_from và time_to
                time_from = self.findChild(QLineEdit, 'time_from')
                time_to = self.findChild(QLineEdit, 'time_to')
                
                if not time_from or not time_to:
                    QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy trường thời gian!")
                    return
                
                since_date_text = time_from.text().strip()
                until_date_text = time_to.text().strip()
                
                if not since_date_text or not until_date_text:
                    QMessageBox.warning(self, "Cảnh báo", 
                        "Vui lòng nhập thời gian bắt đầu và kết thúc!\nFormat: dd/mm/yyyy")
                    return
                
                # Chuyển đổi dd/mm/yyyy sang yyyy-mm-dd
                try:
                    from datetime import datetime
                    since_dt = datetime.strptime(since_date_text, "%d/%m/%Y")
                    until_dt = datetime.strptime(until_date_text, "%d/%m/%Y")
                    since_date = since_dt.strftime("%Y-%m-%d")
                    until_date = until_dt.strftime("%Y-%m-%d")
                    
                    print(f"📅 Thời gian: {since_date} đến {until_date}")
                    limit = None  # Lấy tất cả bài trong khoảng thời gian
                    
                except ValueError as e:
                    QMessageBox.warning(self, "Cảnh báo", 
                        f"Format thời gian không đúng!\nVui lòng nhập theo format dd/mm/yyyy\nLỗi: {e}")
                    return
                    
            elif soluong_radio and soluong_radio.isChecked():
                # Lấy số lượng từ inp_sl
                inp_sl = self.findChild(QSpinBox, 'inp_sl')
                
                if not inp_sl:
                    QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy trường số lượng!")
                    return
                
                limit = inp_sl.value()
                print(f"🔢 Số lượng bài: {limit}")
                since_date = None
                until_date = None
            else:
                QMessageBox.warning(self, "Cảnh báo", 
                    "Vui lòng chọn một trong hai:\n• Thời gian\n• Số lượng")
                return
            
            # Hiển thị xác nhận
            confirm_msg = f"Bắt đầu thống kê tương tác cho {len(selected_profiles)} profile:\n\n"
            for profile in selected_profiles:
                confirm_msg += f"• Profile ID: {profile['profile_id']} (User ID: {profile['user_id']})\n"
            confirm_msg += "\n"
            if limit:
                confirm_msg += f"• Số lượng bài: {limit}\n"
            else:
                confirm_msg += f"• Từ ngày: {since_date}\n"
                confirm_msg += f"• Đến ngày: {until_date}\n"
            confirm_msg += "\nQuá trình này có thể mất vài phút. Bạn có muốn tiếp tục?"
            
            reply = QMessageBox.question(
                self, 
                "Xác nhận", 
                confirm_msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes
            )
            
            if reply != QMessageBox.StandardButton.Yes:
                return
            
            # Reset flag dừng trước khi bắt đầu
            self.stop_point_statistics = False
            
            # Tạo luồng song song cho mỗi profile_id
            import threading
            threads = []
            
            for profile in selected_profiles:
                # Lấy token từ profile được chọn
                access_token = profile['token']
                # Cookies string để trống vì đã có profile_id (cookies có sẵn trong browser)
                cookies_string = ""
                
                print(f"🔑 Sử dụng token từ profile {profile['profile_id']}: {access_token[:50]}...")
                
                thread = threading.Thread(
                    target=self.run_point_statistics_worker,
                    args=(),
                    kwargs={
                        'access_token': access_token,
                        'cookies_string': cookies_string,
                        'since_date': since_date,
                        'until_date': until_date,
                        'limit': limit,
                        'profile_id': profile['profile_id'],
                        'user_id': profile['user_id']
                    },
                    daemon=True
                )
                threads.append(thread)
                # Lưu thread vào list để có thể dừng sau này
                self.point_statistics_threads.append(thread)
                thread.start()
                print(f"🚀 Đã khởi động luồng cho profile_id: {profile['profile_id']}")
            
            print(f"✅ Đã khởi động {len(threads)} luồng song song")
            QMessageBox.information(self, "Thông báo", 
                f"✅ Đã khởi động {len(threads)} luồng song song để thống kê!\n\n"
                f"Các luồng đang chạy trong background. Kết quả sẽ được lưu tự động.")
            
            # Xóa thư mục temp sau khi bắt đầu thống kê
            import shutil
            temp_dir = get_internal_path('temp')
            if os.path.exists(temp_dir):
                try:
                    shutil.rmtree(temp_dir)
                    print(f"🗑️ Đã xóa thư mục temp: {temp_dir}")
                except Exception as e:
                    print(f"⚠️ Không thể xóa thư mục temp: {e}")
            
        except Exception as e:
            print(f"❌ Lỗi get_posts_btn_handler: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi xử lý: {e}")
    
    def run_point_statistics_worker(self, access_token, cookies_string, since_date, until_date, limit, profile_id=None, user_id=None):
        """Chạy worker để thống kê điểm tương tác cho một profile"""
        try:
            from worker.get_point import run_point_statistics
            
            print("\n" + "="*80)
            if profile_id:
                print(f"🔄 BẮT ĐẦU THỐNG KÊ TƯƠNG TÁC - Profile ID: {profile_id}")
            else:
                print("🔄 BẮT ĐẦU THỐNG KÊ TƯƠNG TÁC")
            print("="*80)
            
            # Kiểm tra flag dừng trước khi bắt đầu
            if self.stop_point_statistics:
                print(f"🛑 Worker bị dừng trước khi bắt đầu (profile_id: {profile_id})")
                return
            
            # Gọi hàm run_point_statistics với profile_id nếu có và truyền stop_flag
            results = run_point_statistics(
                access_token=access_token,
                cookies_string=cookies_string,
                target_user_id=user_id if user_id else "me",
                since_date=since_date,
                until_date=until_date,
                limit=limit,
                max_scrolls=30,
                profile_id=profile_id,
                stop_flag=lambda: getattr(self, 'stop_point_statistics', False),  # Truyền hàm kiểm tra flag
                executor_callback=lambda ex: self.point_statistics_executors.append(ex),  # Lưu executor vào list
                driver_callback=lambda drv: self.point_statistics_drivers.append(drv) if drv else None  # Lưu driver vào list
            )
            
            # Kiểm tra nếu bị dừng
            if self.stop_point_statistics:
                print(f"🛑 Worker bị dừng (profile_id: {profile_id})")
                return
            
            if results:
                # Hiển thị kết quả
                print(f"\n✅ Hoàn thành! Đã thống kê {len(results)} người dùng")
                if profile_id:
                    print(f"📋 Profile ID: {profile_id}")
                
                # Hiển thị kết quả lên table_2 (chỉ từ luồng chính, tránh conflict)
                # Note: Có thể cần lock để tránh race condition khi nhiều thread cùng update table
                # Tạm thời comment lại để tránh lỗi
                # self.display_results_in_table_2(results)
                
                # Tự động load và hiển thị file total_points.json lên table_count
                actual_user_id = user_id if user_id and user_id != "me" else None
                if actual_user_id:
                    total_points_file = get_internal_path('data', 'statistics', f"{actual_user_id}_total_points.json")
                else:
                    total_points_file = get_internal_path('temp', "total_points.json")
                
                # Sử dụng QTimer để đảm bảo update UI trên main thread
                from PyQt6.QtCore import QTimer
                QTimer.singleShot(100, lambda: self.load_and_display_total_points_to_table_count(total_points_file))
                
                print(f"📄 Kết quả đã lưu vào: {total_points_file}")
            else:
                print(f"⚠️ Không có kết quả nào cho profile_id: {profile_id}")
                
        except Exception as e:
            if not self.stop_point_statistics:  # Chỉ in lỗi nếu không phải do dừng
                print(f"❌ Lỗi run_point_statistics_worker (profile_id: {profile_id}): {e}")
                import traceback
                traceback.print_exc()
        finally:
            # Xóa thread khỏi list khi hoàn thành
            try:
                import threading
                current_thread = threading.current_thread()
                if current_thread in self.point_statistics_threads:
                    self.point_statistics_threads.remove(current_thread)
            except:
                pass
    
    def display_point_results_in_table(self, results):
        """Hiển thị kết quả thống kê điểm lên table chính
        
        Args:
            results: Dict có thể là:
                - {"user_key": {"name": ..., "post_points": ..., ...}}
                - {"total_users": X, "data": {"user_key": {...}}}
        """
        try:
            table = self.findChild(QTableWidget, 'table')
            if not table:
                print("❌ Không tìm thấy table")
                return
            
            # Xử lý format dữ liệu
            data_dict = results
            if isinstance(results, dict) and "data" in results:
                # Format: {"total_users": X, "data": {...}}
                data_dict = results.get("data", {})
            
            # Chuyển đổi results thành list và sắp xếp theo total_score
            results_list = []
            for key, data in data_dict.items():
                results_list.append(data)
            
            # Sắp xếp theo total_score giảm dần
            results_list.sort(key=lambda x: x.get('total_score', 0), reverse=True)
            
            # Thiết lập bảng với 6 cột: ID, Username, Tên, Điểm Bài viết, Điểm Messenger, Tổng điểm
            table.setRowCount(len(results_list))
            table.setColumnCount(6)
            
            # Đặt header
            headers = ['ID', 'Username', 'Tên', 'Điểm Bài viết', 'Điểm Messenger', 'Tổng điểm']
            table.setHorizontalHeaderLabels(headers)
            
            # Điền dữ liệu
            for row, data in enumerate(results_list):
                # Cột ID
                user_id = data.get('user_id', '')
                table.setItem(row, 0, QTableWidgetItem(str(user_id) if user_id else 'N/A'))
                
                # Cột Username
                username = data.get('username', '')
                table.setItem(row, 1, QTableWidgetItem(str(username) if username else 'N/A'))
                
                # Cột Tên
                name = data.get('name', 'N/A')
                table.setItem(row, 2, QTableWidgetItem(str(name)))
                
                # Cột Điểm Bài viết
                post_points = data.get('post_points', 0)
                table.setItem(row, 3, QTableWidgetItem(str(post_points)))
                
                # Cột Điểm Messenger
                messenger_points = data.get('messenger_points', 0)
                table.setItem(row, 4, QTableWidgetItem(str(messenger_points)))
                
                # Cột Tổng điểm
                total_score = data.get('total_score', 0)
                item = QTableWidgetItem(str(total_score))
                table.setItem(row, 5, item)
            
            # Tự động điều chỉnh kích thước cột
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            
            print(f"✅ Đã hiển thị {len(results_list)} kết quả lên bảng với ID và Username")
            
        except Exception as e:
            print(f"❌ Lỗi display_point_results_in_table: {e}")
            import traceback
            traceback.print_exc()

    def display_results_in_table_2(self, results):
        """Hiển thị kết quả thống kê điểm lên table_2
        
        Args:
            results: Dict có thể là:
                - {"user_key": {"name": ..., "post_points": ..., ...}}
                - {"total_users": X, "data": {"user_key": {...}}}
        """
        try:
            table_2 = self.findChild(QTableWidget, 'table_2')
            if not table_2:
                print("❌ Không tìm thấy table_2")
                return
            
            # Xử lý format dữ liệu
            data_dict = results
            if isinstance(results, dict) and "data" in results:
                # Format: {"total_users": X, "data": {...}}
                data_dict = results.get("data", {})
            
            # Chuyển đổi results thành list và sắp xếp theo total_score
            results_list = []
            for key, data in data_dict.items():
                results_list.append(data)
            
            # Sắp xếp theo total_score giảm dần
            results_list.sort(key=lambda x: x.get('total_score', 0), reverse=True)
            
            # Thiết lập bảng với 6 cột: ID, Username, Tên, Điểm Bài viết, Điểm Messenger, Tổng điểm
            table_2.setRowCount(len(results_list))
            table_2.setColumnCount(6)
            
            # Đặt header
            headers = ['ID', 'Username', 'Tên', 'Điểm Bài viết', 'Điểm Messenger', 'Tổng điểm']
            table_2.setHorizontalHeaderLabels(headers)
            
            # Điền dữ liệu
            for row, data in enumerate(results_list):
                # Cột ID
                user_id = data.get('user_id', '')
                table_2.setItem(row, 0, QTableWidgetItem(str(user_id) if user_id else 'N/A'))
                
                # Cột Username
                username = data.get('username', '')
                table_2.setItem(row, 1, QTableWidgetItem(str(username) if username else 'N/A'))
                
                # Cột Tên
                name = data.get('name', 'N/A')
                table_2.setItem(row, 2, QTableWidgetItem(str(name)))
                
                # Cột Điểm Bài viết
                post_points = data.get('post_points', 0)
                table_2.setItem(row, 3, QTableWidgetItem(str(post_points)))
                
                # Cột Điểm Messenger
                messenger_points = data.get('messenger_points', 0)
                table_2.setItem(row, 4, QTableWidgetItem(str(messenger_points)))
                
                # Cột Tổng điểm
                total_score = data.get('total_score', 0)
                item = QTableWidgetItem(str(total_score))
                table_2.setItem(row, 5, item)
            
            # Tự động điều chỉnh kích thước cột
            table_2.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            
            print(f"✅ Đã hiển thị {len(results_list)} kết quả lên table_2")
            
        except Exception as e:
            print(f"❌ Lỗi display_results_in_table_2: {e}")
            import traceback
            traceback.print_exc()

    def display_friends_in_table_count(self, friends_list):
        """Hiển thị danh sách bạn bè trong table_count với 2 cột: ID/Username và Tên"""
        try:
            table_count = self.findChild(QTableWidget, 'table_count')
            if not table_count:
                print("Không tìm thấy table_count")
                return
            
            # Thiết lập bảng với 2 cột: ID/Username, Tên
            table_count.setRowCount(len(friends_list))
            table_count.setColumnCount(2)
            
            # Đặt header
            headers = ['ID/Username', 'Tên']
            table_count.setHorizontalHeaderLabels(headers)
            
            # Điền dữ liệu
            for row, friend in enumerate(friends_list):
                # Cột ID/Username - ưu tiên hiển thị ID nếu có, nếu không thì Username
                user_id = friend.get('user_id', '')
                username = friend.get('username', '')
                
                # Ưu tiên hiển thị user_id, nếu không có thì username
                id_username = user_id if user_id else username
                table_count.setItem(row, 0, QTableWidgetItem(str(id_username) if id_username else 'N/A'))
                
                # Cột Tên
                name = friend.get('name', 'N/A')
                table_count.setItem(row, 1, QTableWidgetItem(str(name)))
            
            # Tự động điều chỉnh kích thước cột
            table_count.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            
            print(f"✅ Đã hiển thị {len(friends_list)} bạn bè lên table_count")
            
        except Exception as e:
            print(f"❌ Lỗi display_friends_in_table_count: {e}")
            import traceback
            traceback.print_exc()

    def load_and_display_total_points_to_table_count(self, file_path):
        """Load file total_points.json và hiển thị lên table_count"""
        try:
            import os
            
            # Kiểm tra file có tồn tại không
            if not os.path.exists(file_path):
                print(f"📁 File total_points.json không tồn tại: {file_path}")
                return
            
            # Đọc file JSON
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if not data:
                print(f"📄 File total_points.json trống: {file_path}")
                return
            
            # Hiển thị lên table_count
            self.display_point_results_in_table_count(data)
            
            print(f"✅ Đã load và hiển thị thống kê tương tác từ {file_path} lên table_count")
            
        except json.JSONDecodeError as e:
            print(f"❌ Lỗi parse JSON từ total_points.json: {e}")
        except Exception as e:
            print(f"❌ Lỗi khi load total_points.json: {e}")
            import traceback
            traceback.print_exc()
    
    def display_point_results_in_table_count(self, results):
        """Hiển thị kết quả thống kê điểm lên table_count
        
        Args:
            results: Dict có thể là:
                - {"user_key": {"name": ..., "post_points": ..., ...}}
                - {"total_users": X, "data": {"user_key": {...}}}
        """
        try:
            table_count = self.findChild(QTableWidget, 'table_count')
            if not table_count:
                print("❌ Không tìm thấy table_count")
                return
            
            # Xử lý format dữ liệu
            data_dict = results
            if isinstance(results, dict) and "data" in results:
                # Format: {"total_users": X, "data": {...}}
                data_dict = results.get("data", {})
            
            # Chuyển đổi results thành list và sắp xếp theo total_score
            results_list = []
            for key, data in data_dict.items():
                # Nếu data là dict có các trường như name, post_points, etc.
                if isinstance(data, dict):
                    results_list.append(data)
                else:
                    # Nếu data chỉ là số (total_score), tạo dict đơn giản
                    results_list.append({
                        'user_key': key,
                        'total_score': data if isinstance(data, (int, float)) else 0
                    })
            
            # Sắp xếp theo total_score giảm dần
            results_list.sort(key=lambda x: x.get('total_score', 0), reverse=True)
            
            # Thiết lập bảng với 6 cột: ID, Username, Tên, Điểm Bài viết, Điểm Messenger, Tổng điểm
            table_count.setRowCount(len(results_list))
            table_count.setColumnCount(6)
            
            # Đặt header
            headers = ['ID', 'Username', 'Tên', 'Điểm Bài viết', 'Điểm Messenger', 'Tổng điểm']
            table_count.setHorizontalHeaderLabels(headers)
            
            # Điền dữ liệu
            for row, data in enumerate(results_list):
                # Cột ID
                user_id = data.get('user_id', data.get('user_key', ''))
                table_count.setItem(row, 0, QTableWidgetItem(str(user_id) if user_id else 'N/A'))
                
                # Cột Username
                username = data.get('username', '')
                table_count.setItem(row, 1, QTableWidgetItem(str(username) if username else 'N/A'))
                
                # Cột Tên
                name = data.get('name', 'N/A')
                table_count.setItem(row, 2, QTableWidgetItem(str(name)))
                
                # Cột Điểm Bài viết
                post_points = data.get('post_points', 0)
                table_count.setItem(row, 3, QTableWidgetItem(str(post_points)))
                
                # Cột Điểm Messenger
                messenger_points = data.get('messenger_points', 0)
                table_count.setItem(row, 4, QTableWidgetItem(str(messenger_points)))
                
                # Cột Tổng điểm
                total_score = data.get('total_score', 0)
                item = QTableWidgetItem(str(total_score))
                table_count.setItem(row, 5, item)
            
            # Tự động điều chỉnh kích thước cột
            table_count.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            
            print(f"✅ Đã hiển thị {len(results_list)} kết quả lên table_count")
            
        except Exception as e:
            print(f"❌ Lỗi display_point_results_in_table_count: {e}")
            import traceback
            traceback.print_exc()
    
    def get_posts_btn_2_handler(self):
        """Handler cho button get_posts_btn_2 - hiển thị dữ liệu lên table_2"""
        try:
            print("🚀 Hiển thị dữ liệu thống kê tương tác lên table_2...")
            
            # Tìm file total_points.json gần nhất trong statistics và temp
            import os
            import glob
            
            base_path = get_base_path()
            total_points_files = []
            
            # Tìm trong statistics
            statistics_dir = get_internal_path('data', 'statistics')
            if os.path.exists(statistics_dir):
                pattern = os.path.join(statistics_dir, "*total_points.json")
                total_points_files.extend(glob.glob(pattern))
            
            # Tìm trong temp
            temp_dir = get_internal_path('temp')
            if os.path.exists(temp_dir):
                pattern = os.path.join(temp_dir, "*total_points.json")
                total_points_files.extend(glob.glob(pattern))
            
            # Sắp xếp theo thời gian sửa đổi (mới nhất trước)
            if total_points_files:
                total_points_files.sort(key=os.path.getmtime, reverse=True)
                total_points_file = total_points_files[0]
            else:
                # Fallback: thử file không có prefix trong cả statistics và temp
                fallback_files = [
                    os.path.join(statistics_dir, "total_points.json"),
                    os.path.join(temp_dir, "total_points.json"),
                ]
                total_points_file = next((f for f in fallback_files if os.path.exists(f)), None)
                if not total_points_file:
                    total_points_file = fallback_files[0]  # Dùng statistics nếu không có
            
            # Kiểm tra file có tồn tại không
            if not os.path.exists(total_points_file):
                QMessageBox.warning(self, "Cảnh báo", 
                    f"Không tìm thấy file thống kê tương tác!\n\n"
                    f"File: {total_points_file}\n\n"
                    f"Vui lòng chạy thống kê tương tác trước để tạo file này.")
                return
            
            # Đọc file JSON
            with open(total_points_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if not data:
                QMessageBox.warning(self, "Cảnh báo", 
                    f"File thống kê tương tác trống!\n\n"
                    f"File: {total_points_file}")
                return
            
            # Hiển thị lên table_2
            self.display_results_in_table_2(data)
            
            # Lấy số lượng người dùng
            total_users = data.get("total_users", 0)
            if total_users == 0:
                # Nếu không có key total_users, đếm từ data
                if "data" in data:
                    total_users = len(data.get("data", {}))
                else:
                    total_users = len(data)
            
            QMessageBox.information(self, "Thành công", 
                f"✅ Đã hiển thị thống kê tương tác lên table_2!\n\n"
                f"📊 Tổng số người dùng: {total_users}\n"
                f"📄 File: {os.path.basename(total_points_file)}")
            
            print(f"✅ Đã hiển thị thống kê tương tác từ {total_points_file} lên table_2")
            print(f"📊 Tổng số người dùng: {total_users}")
            
        except Exception as e:
            print(f"❌ Lỗi get_posts_btn_2_handler: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi hiển thị dữ liệu: {e}")

    def filter_data_by_value(self):
        """Lọc dữ liệu từ file JSON theo giá trị inp_loc và hiển thị lên table_loc"""
        try:
            # Lấy giá trị từ inp_loc
            inp_loc = self.findChild(QSpinBox, 'inp_loc')
            if not inp_loc:
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy inp_loc!")
                return
            
            filter_value = inp_loc.value()
            if filter_value < 0:
                QMessageBox.warning(self, "Cảnh báo", "Giá trị lọc phải >= 0!")
                return
            
            # Sử dụng file results_count_by_year.json mặc định trong statistics
            json_path = get_internal_path('data', 'statistics', 'results_count_by_year.json')
            if not os.path.exists(json_path):
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy file data/statistics/results_count_by_year.json!")
                return
            
            # Đọc dữ liệu từ file JSON
            with open(json_path, 'r', encoding='utf-8') as f:
                results = json.load(f)
            
            # Lọc dữ liệu
            filtered_results = {}
            for user_id, user_data in results.items():
                if user_data.get("status") == "normal":
                    year_data = user_data.get("data", {})
                    # Kiểm tra TẤT CẢ các năm phải >= filter_value
                    # Ép kiểu string sang int để so sánh
                    all_years_valid = True
                    for year, count_str in year_data.items():
                        try:
                            count_int = int(count_str)  # Ép string sang int
                            if count_int < filter_value:
                                all_years_valid = False
                                break
                        except (ValueError, TypeError):
                            # Bỏ qua nếu không thể ép kiểu
                            all_years_valid = False
                            break
                    
                    if all_years_valid and year_data:  # Đảm bảo có dữ liệu năm
                        filtered_results[user_id] = user_data
            
            # Hiển thị kết quả lọc lên table_loc (không hiển thị dialog)
            self.display_results_in_table(filtered_results)
            
        except Exception as e:
            print(f"Lỗi khi lọc dữ liệu: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi lọc dữ liệu: {str(e)}")

    def load_profiles_to_table_2(self):
        """Load profiles từ data/profile.json và hiển thị vào table_2"""
        try:
            profile_file = get_internal_path('data', 'profile.json')
            
            if not os.path.exists(profile_file):
                print(f"📁 File profile.json không tồn tại: {profile_file}")
                return
            
            # Đọc file JSON
            with open(profile_file, 'r', encoding='utf-8') as f:
                profiles = json.load(f)
            
            if not profiles or not isinstance(profiles, list):
                print(f"📄 File profile.json trống hoặc không đúng định dạng")
                return
            
            # Hiển thị lên table_2
            self.display_profiles_in_table_2(profiles)
            
            print(f"✅ Đã load {len(profiles)} profiles từ {profile_file} lên table_2")
            
        except json.JSONDecodeError as e:
            print(f"❌ Lỗi parse JSON từ profile.json: {e}")
        except Exception as e:
            print(f"❌ Lỗi khi load profile.json cho table_2: {e}")
            import traceback
            traceback.print_exc()

    def set_current_date_to_time_to(self):
        """Set ngày hiện tại cho field time_to"""
        try:
            from datetime import datetime
            
            # Lấy ngày hiện tại
            current_date = datetime.now()
            # Format thành dd/mm/yyyy
            formatted_date = current_date.strftime("%d/%m/%Y")
            
            # Tìm field time_to và set giá trị
            time_to = self.findChild(QLineEdit, 'time_to')
            if time_to:
                time_to.setText(formatted_date)
                print(f"✅ Đã set ngày hiện tại {formatted_date} cho time_to")
            else:
                print("⚠️ Không tìm thấy field time_to để set ngày hiện tại")
            
        except Exception as e:
            print(f"❌ Lỗi khi set ngày hiện tại cho time_to: {e}")
            import traceback
            traceback.print_exc()

    def load_profiles_to_table(self):
        """Load profiles từ data/profile.json và hiển thị vào table"""
        try:
            profile_file = get_internal_path('data', 'profile.json')
            
            if not os.path.exists(profile_file):
                print(f"📁 File profile.json không tồn tại: {profile_file}")
                return
            
            # Đọc file JSON
            with open(profile_file, 'r', encoding='utf-8') as f:
                profiles = json.load(f)
            
            if not profiles or not isinstance(profiles, list):
                print(f"📄 File profile.json trống hoặc không đúng định dạng")
                return
            
            # Hiển thị lên table
            self.display_profiles_in_table(profiles)
            
            print(f"✅ Đã load {len(profiles)} profiles từ {profile_file}")
            
        except json.JSONDecodeError as e:
            print(f"❌ Lỗi parse JSON từ profile.json: {e}")
        except Exception as e:
            print(f"❌ Lỗi khi load profile.json: {e}")
            import traceback
            traceback.print_exc()

    def display_profiles_in_table(self, profiles):
        """Hiển thị danh sách profiles vào table với checkbox, profile_id, user_id, token và tùy chọn"""
        try:
            table = self.findChild(QTableWidget, 'table')
            if not table:
                print("❌ Không tìm thấy table")
                return
            
            # Vô hiệu hóa click vào hàng và chỉnh sửa
            table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
            
            # Thiết lập bảng với 5 cột: Checkbox, Profile ID, User ID, Token, Tùy chọn
            table.setRowCount(len(profiles))
            table.setColumnCount(5)
            
            # Đặt header
            headers = ['Chọn', 'Profile ID', 'User ID', 'Token', 'Tùy chọn']
            table.setHorizontalHeaderLabels(headers)
            
            # Điền dữ liệu
            for row, profile in enumerate(profiles):
                # Cột Checkbox
                checkbox = QCheckBox()
                checkbox.setObjectName(f"checkbox_{row}")
                table.setCellWidget(row, 0, checkbox)
                
                # Cột Profile ID
                profile_id = profile.get('profile_id', 'N/A')
                table.setItem(row, 1, QTableWidgetItem(str(profile_id)))
                
                # Cột User ID
                user_id = profile.get('user_id', 'N/A')
                table.setItem(row, 2, QTableWidgetItem(str(user_id)))
                
                # Cột Token
                token = profile.get('token', 'N/A')
                # Hiển thị token rút gọn (50 ký tự đầu + ...)
                token_display = token[:50] + "..." if token != 'N/A' and len(token) > 50 else token
                table.setItem(row, 3, QTableWidgetItem(token_display))
                # Lưu token đầy đủ vào tooltip
                if token != 'N/A':
                    table.item(row, 3).setToolTip(token)
                
                # Cột Tùy chọn - chứa nút add_img, add_id và edit
                options_widget = QWidget()
                options_layout = QHBoxLayout(options_widget)
                options_layout.setContentsMargins(5, 5, 5, 5)
                options_layout.setSpacing(5)
                
                # Nút Edit (đặt đầu tiên)
                edit_btn = QPushButton("✏️ Edit")
                edit_btn.setFixedSize(70, 25)
                edit_btn.clicked.connect(lambda checked, pid=profile_id, uid=user_id, r=row: self.show_edit_profile_dialog(pid, uid, r))
                options_layout.addWidget(edit_btn)
                
                # Nút add_img
                add_img_btn = QPushButton("📷 Ảnh")
                add_img_btn.setFixedSize(60, 25)
                add_img_btn.clicked.connect(lambda checked, uid=user_id, pid=profile_id: self.add_img_handler(uid, pid))
                options_layout.addWidget(add_img_btn)
                
                # Nút add_id
                add_id_btn = QPushButton("🆔 ID")
                add_id_btn.setFixedSize(60, 25)
                add_id_btn.clicked.connect(lambda checked, uid=user_id, pid=profile_id: self.add_id_handler(uid, pid))
                options_layout.addWidget(add_id_btn)
                
                options_layout.addStretch()
                table.setCellWidget(row, 4, options_widget)
            
            # Điều chỉnh kích thước cột: cột "Chọn" nhỏ, cột "Tùy chọn" vừa phải
            table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)  # Cột Chọn: cố định
            table.setColumnWidth(0, 50)  # Đặt chiều rộng cột checkbox là 50px
            table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)  # Profile ID: stretch
            table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)  # User ID: stretch
            table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)  # Token: stretch
            table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)  # Tùy chọn: cố định
            table.setColumnWidth(4, 200)  # Đặt chiều rộng cột tùy chọn (tăng lên để chứa nút Edit)
            
            print(f"✅ Đã hiển thị {len(profiles)} profiles lên bảng với cột tùy chọn")
            
        except Exception as e:
            print(f"❌ Lỗi display_profiles_in_table: {e}")
            import traceback
            traceback.print_exc()

    def display_profiles_in_table_2(self, profiles):
        """Hiển thị danh sách profiles vào table_2 với checkbox, profile_id, user_id, token và tùy chọn"""
        try:
            table_2 = self.findChild(QTableWidget, 'table_2')
            if not table_2:
                print("❌ Không tìm thấy table_2")
                return
            
            # Vô hiệu hóa click vào hàng và chỉnh sửa
            table_2.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
            table_2.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            table_2.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
            
            # Thiết lập bảng với 5 cột: Checkbox, Profile ID, User ID, Token, Tùy chọn
            table_2.setRowCount(len(profiles))
            table_2.setColumnCount(5)
            
            # Đặt header
            headers = ['Chọn', 'Profile ID', 'User ID', 'Token', 'Tùy chọn']
            table_2.setHorizontalHeaderLabels(headers)
            
            # Điền dữ liệu
            for row, profile in enumerate(profiles):
                # Cột Checkbox
                checkbox = QCheckBox()
                checkbox.setObjectName(f"checkbox_table2_{row}")
                table_2.setCellWidget(row, 0, checkbox)
                
                # Cột Profile ID
                profile_id = profile.get('profile_id', 'N/A')
                table_2.setItem(row, 1, QTableWidgetItem(str(profile_id)))
                
                # Cột User ID
                user_id = profile.get('user_id', 'N/A')
                table_2.setItem(row, 2, QTableWidgetItem(str(user_id)))
                
                # Cột Token
                token = profile.get('token', 'N/A')
                # Hiển thị token rút gọn (50 ký tự đầu + ...)
                token_display = token[:50] + "..." if token != 'N/A' and len(token) > 50 else token
                table_2.setItem(row, 3, QTableWidgetItem(token_display))
                # Lưu token đầy đủ vào tooltip
                if token != 'N/A':
                    table_2.item(row, 3).setToolTip(token)
                
                # Cột Tùy chọn - chứa nút add_img, add_id và edit
                options_widget = QWidget()
                options_layout = QHBoxLayout(options_widget)
                options_layout.setContentsMargins(5, 5, 5, 5)
                options_layout.setSpacing(5)
                
                # Nút Edit (đặt đầu tiên)
                edit_btn = QPushButton("✏️ Edit")
                edit_btn.setFixedSize(70, 25)
                edit_btn.clicked.connect(lambda checked, pid=profile_id, uid=user_id, r=row: self.show_edit_profile_dialog(pid, uid, r))
                options_layout.addWidget(edit_btn)
                
                # Nút add_img
                add_img_btn = QPushButton("📷 Ảnh")
                add_img_btn.setFixedSize(60, 25)
                add_img_btn.clicked.connect(lambda checked, uid=user_id, pid=profile_id: self.add_img_handler(uid, pid))
                options_layout.addWidget(add_img_btn)
                
                # Nút add_id
                add_id_btn = QPushButton("🆔 ID")
                add_id_btn.setFixedSize(60, 25)
                add_id_btn.clicked.connect(lambda checked, uid=user_id, pid=profile_id: self.add_id_handler(uid, pid))
                options_layout.addWidget(add_id_btn)
                
                options_layout.addStretch()
                table_2.setCellWidget(row, 4, options_widget)
            
            # Điều chỉnh kích thước cột: cột "Chọn" nhỏ, cột "Tùy chọn" vừa phải
            table_2.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)  # Cột Chọn: cố định
            table_2.setColumnWidth(0, 50)  # Đặt chiều rộng cột checkbox là 50px
            table_2.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)  # Profile ID: stretch
            table_2.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)  # User ID: stretch
            table_2.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)  # Token: stretch
            table_2.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)  # Tùy chọn: cố định
            table_2.setColumnWidth(4, 200)  # Đặt chiều rộng cột tùy chọn (tăng lên để chứa nút Edit)
            
            print(f"✅ Đã hiển thị {len(profiles)} profiles lên table_2 với cột tùy chọn")
            
        except Exception as e:
            print(f"❌ Lỗi display_profiles_in_table_2: {e}")
            import traceback
            traceback.print_exc()

    def delete_profile(self, row, profile_id):
        """Xóa profile khỏi data/profile.json"""
        try:
            # Xác nhận xóa
            reply = QMessageBox.question(
                self,
                "Xác nhận xóa",
                f"Bạn có chắc chắn muốn xóa profile:\nProfile ID: {profile_id}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            
            if reply != QMessageBox.StandardButton.Yes:
                return
            
            # Đọc file profile.json
            profile_file = get_internal_path('data', 'profile.json')
            if not os.path.exists(profile_file):
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy file profile.json!")
                return
            
            with open(profile_file, 'r', encoding='utf-8') as f:
                profiles = json.load(f)
            
            # Xóa profile có profile_id tương ứng
            profiles = [p for p in profiles if p.get('profile_id') != profile_id]
            
            # Lưu lại file
            with open(profile_file, 'w', encoding='utf-8') as f:
                json.dump(profiles, f, ensure_ascii=False, indent=4)
            
            # Reload table và table_2
            self.load_profiles_to_table()
            self.load_profiles_to_table_2()
            
            QMessageBox.information(self, "Thành công", f"Đã xóa profile: {profile_id}")
            print(f"✅ Đã xóa profile: {profile_id}")
            
        except Exception as e:
            print(f"❌ Lỗi delete_profile: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi xóa profile: {e}")
    
    def open_profile_handler(self):
        """Xử lý khi click button open_profile - mở các profile được chọn bằng NST Browser"""
        try:
            print("🚀 Bắt đầu mở profile bằng NST Browser...")
            
            # Tìm table chính
            table = self.findChild(QTableWidget, 'table')
            if not table:
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy table!")
                return
            
            # Lấy các profile được chọn (checkbox được check)
            selected_profiles = []
            row_count = table.rowCount()
            
            for row in range(row_count):
                # Lấy checkbox ở cột 0
                checkbox = table.cellWidget(row, 0)
                if checkbox and isinstance(checkbox, QCheckBox) and checkbox.isChecked():
                    # Lấy profile_id từ cột 1
                    profile_id_item = table.item(row, 1)
                    # Lấy user_id từ cột 2
                    user_id_item = table.item(row, 2)
                    
                    if profile_id_item and user_id_item:
                        profile_id = profile_id_item.text().strip()
                        user_id = user_id_item.text().strip()
                        
                        if profile_id and profile_id != 'N/A' and user_id and user_id != 'N/A':
                            selected_profiles.append({
                                'profile_id': profile_id,
                                'user_id': user_id,
                                'row': row
                            })
            
            if not selected_profiles:
                QMessageBox.warning(self, "Cảnh báo", 
                    "Vui lòng chọn ít nhất một profile để mở!\n\n"
                    "Hãy tích vào checkbox ở cột 'Chọn' của các profile bạn muốn mở.")
                return
            
            print(f"📋 Đã chọn {len(selected_profiles)} profile để mở")
            
            # Import hàm từ nst_browser/open_profile.py
            import sys
            import os
            import importlib.util
            
            # Thêm thư mục nst_browser vào sys.path nếu chưa có
            current_dir = os.path.dirname(os.path.abspath(__file__))
            nst_browser_path = os.path.join(current_dir, 'nst_browser')
            open_profile_file = os.path.join(nst_browser_path, "open_profile.py")
            
            # Import trực tiếp từ file
            if not os.path.exists(open_profile_file):
                QMessageBox.warning(
                    self,
                    "Lỗi",
                    f"Không tìm thấy file open_profile.py tại:\n{open_profile_file}"
                )
                return
            
            spec = importlib.util.spec_from_file_location(
                "open_profile", 
                open_profile_file
            )
            if spec and spec.loader:
                open_profile_module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(open_profile_module)
                launch_and_connect_to_browser = open_profile_module.launch_and_connect_to_browser
            else:
                QMessageBox.warning(
                    self,
                    "Lỗi",
                    f"Không thể import open_profile từ {open_profile_file}"
                )
                return
            
            # Mở từng profile
            success_count = 0
            failed_profiles = []
            
            for idx, profile_info in enumerate(selected_profiles):
                profile_id = profile_info['profile_id']
                user_id = profile_info['user_id']
                
                try:
                    print(f"\n🔄 Đang mở profile: {profile_id} (User ID: {user_id})...")
                    
                    # Mở browser với profile_id
                    driver = launch_and_connect_to_browser(profile_id)
                    
                    if driver:
                        # Mở Facebook profile với user_id
                        facebook_url = f"https://facebook.com/{user_id}"
                        driver.get(facebook_url)
                        print(f"✅ Đã mở Facebook profile: {facebook_url} trong browser với profile_id: {profile_id}")
                        success_count += 1
                    else:
                        print(f"❌ Không thể kết nối browser với profile_id: {profile_id}")
                        failed_profiles.append(profile_id)
                        
                except Exception as e:
                    print(f"❌ Lỗi khi mở profile {profile_id}: {e}")
                    import traceback
                    traceback.print_exc()
                    failed_profiles.append(profile_id)
            
            # Hiển thị kết quả
            result_msg = f"✅ Đã mở {success_count}/{len(selected_profiles)} profile thành công!"
            if failed_profiles:
                result_msg += f"\n\n❌ Thất bại ({len(failed_profiles)}):\n"
                result_msg += "\n".join(f"  • {pid}" for pid in failed_profiles[:5])
                if len(failed_profiles) > 5:
                    result_msg += f"\n  ... và {len(failed_profiles) - 5} profile khác"
            
            QMessageBox.information(self, "Hoàn thành", result_msg)
            print(f"\n🎉 Hoàn thành! Đã mở {success_count}/{len(selected_profiles)} profile")
            
        except Exception as e:
            print(f"❌ Lỗi open_profile_handler: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi mở profile: {e}")
    
    def open_profile(self, row, profile_id, user_id):
        """Mở Facebook profile trong trình duyệt (hàm cũ, giữ lại để tương thích)"""
        try:
            if user_id == 'N/A' or not user_id:
                QMessageBox.warning(self, "Cảnh báo", "Không có User ID để mở profile!")
                return
            
            # Mở Facebook profile trên trình duyệt
            import webbrowser
            facebook_url = f"https://facebook.com/{user_id}"
            webbrowser.open(facebook_url)
            print(f"✅ Đã mở Facebook profile: {facebook_url}")
            
        except Exception as e:
            print(f"❌ Lỗi open_profile: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi mở profile: {e}")
    
    def stop_all_workers(self):
        """Dừng tất cả các luồng và tiến trình song song của worker/get_point.py NGAY LẬP TỨC"""
        try:
            print("🛑 Bắt đầu dừng tất cả các luồng thống kê tương tác NGAY LẬP TỨC...")
            
            # 1. Đặt flag dừng NGAY LẬP TỨC
            # Dừng interactions
            self.stop_interactions = True
            print(f"🛑 Đã set flag dừng cho {len(self.interaction_threads)} thread tương tác")
            
            # Dừng point statistics
            self.stop_point_statistics = True
            print("🛑 Đã đặt flag dừng")
            
            # 2. Đóng tất cả driver NGAY LẬP TỨC
            stopped_drivers = 0
            for driver in self.point_statistics_drivers[:]:  # Copy list để tránh lỗi khi modify
                try:
                    if driver:
                        driver.quit()
                        stopped_drivers += 1
                        print(f"🛑 Đã đóng driver")
                except Exception as e:
                    print(f"⚠️ Lỗi khi đóng driver: {e}")
            
            # Xóa danh sách driver
            self.point_statistics_drivers.clear()
            
            # 3. Hủy tất cả ThreadPoolExecutor NGAY LẬP TỨC
            stopped_executors = 0
            for executor in self.point_statistics_executors[:]:  # Copy list để tránh lỗi khi modify
                try:
                    executor.shutdown(wait=False, cancel_futures=True)
                    stopped_executors += 1
                    print(f"🛑 Đã hủy ThreadPoolExecutor")
                except Exception as e:
                    print(f"⚠️ Lỗi khi hủy executor: {e}")
            
            # Xóa danh sách executor
            self.point_statistics_executors.clear()
            
            # 4. Đếm số thread đang chạy
            running_threads = [t for t in self.point_statistics_threads if t.is_alive()]
            stopped_threads = len(self.point_statistics_threads) - len(running_threads)
            
            # 5. Hiển thị thông báo
            if len(running_threads) > 0:
                QMessageBox.information(
                    self,
                    "Đã dừng",
                    f"✅ Đã dừng NGAY LẬP TỨC!\n\n"
                    f"📊 Thống kê:\n"
                    f"   • Driver đã đóng: {stopped_drivers}\n"
                    f"   • Executor đã hủy: {stopped_executors}\n"
                    f"   • Thread đã dừng: {stopped_threads}\n"
                    f"   • Thread còn chạy: {len(running_threads)}\n\n"
                    f"Các thread sẽ tự dừng trong vài giây tới."
                )
            else:
                QMessageBox.information(
                    self,
                    "Đã dừng",
                    f"✅ Đã dừng NGAY LẬP TỨC tất cả các luồng!\n\n"
                    f"📊 Thống kê:\n"
                    f"   • Driver đã đóng: {stopped_drivers}\n"
                    f"   • Executor đã hủy: {stopped_executors}\n"
                    f"   • Tổng số thread: {len(self.point_statistics_threads)}"
                )
            
            print(f"✅ Đã dừng NGAY LẬP TỨC: {stopped_drivers} driver, {stopped_executors} executor, {len(self.point_statistics_threads)} thread")
            
        except Exception as e:
            print(f"❌ Lỗi stop_all_workers: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi dừng các luồng: {e}")
    
    def interaction_btn_handler(self):
        """Xử lý khi click button interaction_btn - bắt đầu tương tác"""
        try:
            print("🚀 Bắt đầu tương tác...")
            
            # Lưu token_nst vào file api_nst.txt
            self.save_token_nst_to_api_nst()
            
            # Kiểm tra user_id hiện tại
            if not self.current_user_id:
                QMessageBox.warning(self, "Cảnh báo", 
                    "Vui lòng click vào một hàng trong bảng để chọn user_id!\n\n"
                    "Hãy click vào bảng 'table' để chọn user_id cần tương tác.")
                return
            
            user_id = self.current_user_id
            print(f"📋 User ID được chọn: {user_id}")
            
            # Kiểm tra mode từ reator.json
            mode = 'cmt_tc'  # mặc định
            reator_file_path = get_internal_path('data', 'options', user_id, 'reator.json')
            if os.path.exists(reator_file_path):
                try:
                    with open(reator_file_path, 'r', encoding='utf-8') as f:
                        reator_config = json.load(f)
                        mode = reator_config.get('mode', 'cmt_tc')
                except Exception as e:
                    print(f"⚠️ Lỗi đọc file reator.json: {e}")
            
            print(f"📋 Mode: {mode}")
            
            if mode == 'cmt_tc':
                # Load danh sách ID từ id_reaction.txt
                ids_file = get_internal_path('data', 'options', user_id, 'id_reaction.txt')
                if not os.path.exists(ids_file):
                    QMessageBox.warning(self, "Cảnh báo", 
                        f"Không tìm thấy file id_reaction.txt!\n\n"
                        f"File: {ids_file}\n\n"
                        f"Vui lòng đảm bảo file tồn tại.")
                    return
                
                with open(ids_file, 'r', encoding='utf-8') as f:
                    ids_content = f.read().strip()
                
                if not ids_content:
                    QMessageBox.warning(self, "Cảnh báo", "File id_reaction.txt trống!")
                    return
                
                # Parse IDs (mỗi dòng là một ID)
                selected_user_ids = [line.strip() for line in ids_content.splitlines() if line.strip()]
                
                if not selected_user_ids:
                    QMessageBox.warning(self, "Cảnh báo", "Không có ID nào trong file id_reaction.txt!")
                    return
                
                print(f"📋 Đã load {len(selected_user_ids)} ID từ id_reaction.txt: {selected_user_ids}")
            else:
                # Logic cũ: load từ _total_points.json
                # Đọc file _total_points.json từ statistics
                points_file = get_internal_path('data', 'statistics', f"{user_id}_total_points.json")
                if not os.path.exists(points_file):
                    QMessageBox.warning(self, "Cảnh báo", 
                        f"Không tìm thấy file điểm tương tác!\n\n"
                        f"File: {points_file}\n\n"
                        f"Vui lòng chạy thống kê tương tác trước để tạo file này.")
                    return
                
                with open(points_file, 'r', encoding='utf-8') as f:
                    points_data = json.load(f)
                
                # Lấy danh sách user_ids từ data
                data_dict = points_data.get('data', {})
                if not data_dict:
                    QMessageBox.warning(self, "Cảnh báo", 
                        "File điểm tương tác không có dữ liệu!\n\n"
                        "Vui lòng chạy thống kê tương tác trước.")
                    return
                
                # Chuyển dict thành list để có thứ tự (Python 3.7+ giữ thứ tự)
                user_ids_list = list(data_dict.keys())
                total_users = len(user_ids_list)
                
                print(f"📊 Tổng số user trong file: {total_users}")
                
                # Sử dụng tất cả user_ids thay vì khoảng id_from/id_to
                selected_user_ids = []
                for user_key in user_ids_list:
                    user_info = data_dict.get(user_key, {})
                    # Lấy user_id từ thông tin user (ưu tiên user_id, nếu không có thì dùng key)
                    target_user_id = user_info.get('user_id')
                    if not target_user_id:
                        # Nếu không có user_id, thử dùng key (có thể là user_id dạng số)
                        target_user_id = user_key if user_key.isdigit() else None
                    if target_user_id:
                        selected_user_ids.append(target_user_id)
                
                if not selected_user_ids:
                    QMessageBox.warning(self, "Cảnh báo", "Không có user_id nào trong file điểm tương tác!")
                    return
                
                print(f"✅ Đã sử dụng tất cả {len(selected_user_ids)} user_ids từ file")
            
            # Lấy post_id_from và post_id_to
            post_id_from_widget = self.findChild(QSpinBox, 'post_id_from')
            post_id_to_widget = self.findChild(QSpinBox, 'post_id_to')
            if not post_id_from_widget or not post_id_to_widget:
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy trường post_id_from hoặc post_id_to!")
                return
            post_id_from = post_id_from_widget.value()
            post_id_to = post_id_to_widget.value()
            
            # Kiểm tra tính hợp lệ
            if post_id_from < 1:
                QMessageBox.warning(self, "Cảnh báo", "post_id_from phải >= 1!")
                return
            if post_id_to < post_id_from:
                QMessageBox.warning(self, "Cảnh báo", "post_id_to phải >= post_id_from!")
                return
            
            # Kiểm tra xem có sử dụng AI comment không
            cmt_ai_checkbox = getattr(self, 'cmt_ai', None)
            use_ai_comment = cmt_ai_checkbox and cmt_ai_checkbox.isChecked()
            
            # Lấy comment_content từ nd_cmt (chỉ khi không dùng AI)
            nd_cmt_widget = self.findChild(QTextEdit, 'nd_cmt')
            comment_content = None
            comment_list = None
            
            if not use_ai_comment and nd_cmt_widget:
                comment_text = nd_cmt_widget.toPlainText().strip()
                if comment_text:
                    # Áp dụng từ điển để thay thế các từ
                    processed_text = apply_dictionary(comment_text)
                    # Chia thành danh sách bình luận, mỗi dòng là một bình luận
                    comment_list = [line.strip() for line in processed_text.splitlines() if line.strip()]
                    # Giữ lại comment_content dưới dạng chuỗi để tương thích ngược
                    comment_content = processed_text
                    print(f"📝 Comment gốc: {comment_text}")
                    print(f"📝 Comment sau khi áp dụng từ điển: {comment_content}")
                    print(f"📝 Danh sách bình luận: {comment_list}")
            
            # Lấy danh sách reaction_type từ các checkbox được tích (chỉ khi không dùng AI)
            reaction_types = []
            reaction_type = None
            reaction_types_list = None
            
            if not use_ai_comment:
                reaction_mapping = {
                    'like': 'like',
                    'love': 'love',
                    'care': 'care',
                    'haha': 'haha',
                    'wow': 'wow',
                    'sad': 'sad',
                    'angry': 'angry'
                }
                
                for checkbox_name, reaction_value in reaction_mapping.items():
                    checkbox = getattr(self, checkbox_name, None)
                    if checkbox and checkbox.isChecked():
                        reaction_types.append(reaction_value)
                
                # Luôn sử dụng reaction_types_list để random từ các loại được chọn
                # Nếu không chọn gì thì reaction_types_list = None
                reaction_type = None
                reaction_types_list = reaction_types if reaction_types else None
            else:
                print("🤖 Sử dụng AI để tạo comment và chọn reaction type cho mỗi bài viết")
            
            # Lấy image_path nếu img được tích
            img_files = []
            img_enabled = False
            img_checkbox = getattr(self, 'img', None)
            if img_checkbox and img_checkbox.isChecked():
                img_enabled = True
                # Ưu tiên lấy từ thư mục options của profile hiện tại
                if self.current_user_id and self.current_user_id != 'N/A':
                    options_img_dir = get_internal_path('data', 'options', self.current_user_id, 'img')
                    if os.path.exists(options_img_dir):
                        img_files = [os.path.join(options_img_dir, f) for f in os.listdir(options_img_dir) 
                                    if f.lower().endswith(('.jpg', '.jpeg', '.png', '.gif'))]
                        print(f"📷 Đã load {len(img_files)} ảnh từ profile options")
                
                # Nếu không có ảnh trong thư mục options, fallback về img_post
                if not img_files:
                    img_dir = "img_post"
                    if os.path.exists(img_dir):
                        img_files = [os.path.join(img_dir, f) for f in os.listdir(img_dir) 
                                    if f.lower().endswith(('.jpg', '.jpeg', '.png', '.gif'))]
                        print(f"📷 Đã load {len(img_files)} ảnh từ img_post (fallback)")
            
            # Lấy sticker_category nếu nhandan được tích (chỉ khi không dùng AI)
            sticker_category = None
            nhandan_checkbox = getattr(self, 'nhandan', None)
            if not use_ai_comment and nhandan_checkbox and nhandan_checkbox.isChecked():
                # Map reaction_type sang sticker category - sử dụng random từ reaction_types_list
                if reaction_types_list:
                    import random
                    random_reaction = random.choice(reaction_types_list)
                    sticker_mapping = {
                        'like': 'like',
                        'love': 'love',
                        'care': 'care',
                        'haha': 'fun',
                        'wow': 'wow',
                        'sad': 'sad',
                        'angry': 'angry'
                    }
                    sticker_category = sticker_mapping.get(random_reaction, random_reaction)
            
            # Lấy gif_category nếu gif được tích (chỉ khi không dùng AI)
            gif_category = None
            gif_checkbox = getattr(self, 'gif', None)
            if not use_ai_comment and gif_checkbox and gif_checkbox.isChecked():
                # Map reaction_type sang gif category - sử dụng random từ reaction_types_list
                if reaction_types_list:
                    import random
                    random_reaction = random.choice(reaction_types_list)
                    gif_mapping = {
                        'like': 'like',
                        'love': 'love',
                        'care': 'care',
                        'haha': 'fun',
                        'wow': 'wow',
                        'sad': 'sad',
                        'angry': 'angry'
                    }
                    gif_category = gif_mapping.get(random_reaction, random_reaction)
            
            # Lấy thông tin về sticker và GIF checkbox (để dùng khi AI comment)
            nhandan_checkbox = getattr(self, 'nhandan', None)
            gif_checkbox = getattr(self, 'gif', None)
            nhandan_enabled = nhandan_checkbox and nhandan_checkbox.isChecked()
            gif_enabled = gif_checkbox and gif_checkbox.isChecked()
            
            # Tạo options
            # Nếu có nhiều reaction_types, truyền danh sách để random cho mỗi bài viết
            options = {
                'use_ai_comment': use_ai_comment,  # Flag để báo sử dụng AI comment
                'reaction_type': reaction_type,  # Dùng khi chỉ có 1 checkbox được tích (None nếu dùng AI)
                'reaction_types': reaction_types_list,  # Danh sách để random khi có nhiều checkbox (None nếu dùng AI)
                'comment_content': comment_content,  # None nếu dùng AI (để tương thích ngược)
                'comment_list': comment_list,  # Danh sách bình luận, mỗi dòng là một bình luận
                'image_path': None,  # Không dùng nữa, thay bằng img_files
                'img_files': img_files,  # Danh sách đường dẫn ảnh để random cho mỗi bài viết
                'img_enabled': img_enabled,  # Flag để báo có bật ảnh không
                'sticker_category': sticker_category,  # None nếu dùng AI (sẽ được set theo reaction_type từ AI)
                'gif_category': gif_category,  # None nếu dùng AI (sẽ được set theo reaction_type từ AI)
                'nhandan_enabled': nhandan_enabled,  # Flag để báo có bật sticker không
                'gif_enabled': gif_enabled  # Flag để báo có bật GIF không
            }
            
            print(f"📋 Options: {options}")
            
            # Lưu cấu hình vào file reator.json
            reator_config = {
                'mode': 'cmt_ai' if use_ai_comment else 'cmt_tc',  # cmt_ai hoặc cmt_tc
                'reactor_name': reaction_types,  # Danh sách các reactor name được chọn
                'emoj': 'nhandan' if nhandan_enabled else ('gif' if gif_enabled else 'img'),  # nhandan hoặc gif hoặc img
                'post_id': f"{post_id_from}-{post_id_to}",  # from-to
                'comment_list': comment_list if not use_ai_comment else []  # Danh sách comment, mỗi dòng là một comment
            }
            
            # Tạo thư mục nếu chưa có
            options_dir = get_internal_path('data', 'options', user_id)
            if not os.path.exists(options_dir):
                os.makedirs(options_dir)
            
            # Lưu file reator.json
            reator_file = os.path.join(options_dir, 'reator.json')
            with open(reator_file, 'w', encoding='utf-8') as f:
                json.dump(reator_config, f, ensure_ascii=False, indent=2)
            
            print(f"💾 Đã lưu cấu hình vào: {reator_file}")
            
            # Lấy các profile được chọn từ table
            table = self.findChild(QTableWidget, 'table')
            if not table:
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy table!")
                return
            
            # Đọc profile.json
            profile_file = get_internal_path('data', 'profile.json')
            if not os.path.exists(profile_file):
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy file profile.json!")
                return
            
            with open(profile_file, 'r', encoding='utf-8') as f:
                all_profiles = json.load(f)
            
            profiles_dict = {p.get('profile_id'): p for p in all_profiles}
            
            # Lấy các profile được chọn từ table
            selected_profiles = []
            row_count = table.rowCount()
            
            for row in range(row_count):
                checkbox = table.cellWidget(row, 0)
                if checkbox and isinstance(checkbox, QCheckBox) and checkbox.isChecked():
                    profile_id_item = table.item(row, 1)
                    if profile_id_item:
                        profile_id = profile_id_item.text().strip()
                        if profile_id and profile_id != 'N/A':
                            profile_info = profiles_dict.get(profile_id, {})
                            token = profile_info.get('token', '')
                            
                            if not token:
                                QMessageBox.warning(self, "Cảnh báo", 
                                    f"Profile {profile_id} không có token!")
                                return
                            
                            selected_profiles.append({
                                'profile_id': profile_id,
                                'user_id': profile_info.get('user_id', ''),
                                'token': token
                            })
            
            if not selected_profiles:
                QMessageBox.warning(self, "Cảnh báo", 
                    "Vui lòng chọn ít nhất một profile từ bảng!\n\n"
                    "Hãy tích vào checkbox ở cột 'Chọn' của các profile bạn muốn dùng.")
                return
            
            print(f"📋 Đã chọn {len(selected_profiles)} profile(s)")
            
            # Hiển thị options trong table_interaction
            self.display_interaction_options_in_table(selected_profiles, options, post_id_from, post_id_to)
            
            # Tạo user_ids_dict: mỗi profile_id load danh sách user_id từ id_reaction.txt
            user_ids_dict = {}
            for profile in selected_profiles:
                profile_user_id = profile.get('user_id', '')
                if profile_user_id:
                    # Load danh sách user_id từ file id_reaction.txt của profile này
                    id_reaction_file = get_internal_path('data', 'options', profile_user_id, 'id_reaction.txt')
                    if os.path.exists(id_reaction_file):
                        try:
                            with open(id_reaction_file, 'r', encoding='utf-8') as f:
                                id_content = f.read().strip()
                                if id_content:
                                    # Tách từng dòng thành list user_ids
                                    user_ids = [line.strip() for line in id_content.splitlines() if line.strip()]
                                    if user_ids:
                                        user_ids_dict[profile['profile_id']] = user_ids
                                        print(f"📋 Profile {profile['profile_id']}: loaded {len(user_ids)} user_ids từ {id_reaction_file}")
                                    else:
                                        print(f"⚠️ File id_reaction.txt của profile {profile['profile_id']} trống, bỏ qua")
                                        continue
                                else:
                                    print(f"⚠️ File id_reaction.txt của profile {profile['profile_id']} trống, bỏ qua")
                                    continue
                        except Exception as e:
                            print(f"❌ Lỗi đọc file id_reaction.txt cho profile {profile['profile_id']}: {e}")
                            continue
                    else:
                        print(f"⚠️ Không tìm thấy file id_reaction.txt cho profile {profile['profile_id']}, bỏ qua")
                        continue
                else:
                    print(f"⚠️ Profile {profile['profile_id']} không có user_id, bỏ qua")
                    continue
            
            # Kiểm tra xem có profile nào có user_ids không
            if not user_ids_dict:
                QMessageBox.warning(self, "Cảnh báo", 
                    "Không có profile nào có file id_reaction.txt hợp lệ!\n\n"
                    "Vui lòng đảm bảo:\n"
                    "• Các profile đã chọn có user_id\n"
                    "• File id_reaction.txt tồn tại và có nội dung trong thư mục _internal/data/options/{user_id}/")
                return
            
            # Hiển thị xác nhận
            confirm_msg = f"Bắt đầu tương tác:\n\n"
            confirm_msg += f"• User ID gốc: {user_id}\n"
            confirm_msg += f"• Số profile được chọn: {len(selected_profiles)}\n"
            
            # Đếm tổng số user_ids từ tất cả profiles
            total_user_ids = sum(len(user_ids) for user_ids in user_ids_dict.values())
            confirm_msg += f"• Tổng user_ids cần xử lý: {total_user_ids}\n"
            confirm_msg += f"• Load user_ids từ file id_reaction.txt của từng profile\n"
            confirm_msg += f"• Bài viết từ: {post_id_from} đến {post_id_to}\n"
            if use_ai_comment:
                confirm_msg += f"• Reaction: AI tự chọn\n"
            else:
                if reaction_types_list:
                    reaction_emojis = {
                        'like': '👍',
                        'love': '❤',
                        'care': '😘',
                        'haha': '🤣',
                        'wow': '😮',
                        'sad': '😢',
                        'angry': '😡'
                    }
                    selected_emojis = [reaction_emojis.get(r, r) for r in reaction_types_list]
                    confirm_msg += f"• Reaction: Random từ {', '.join(selected_emojis)}\n"
                else:
                    confirm_msg += f"• Reaction: Không có\n"
            
            confirm_msg += f"• Comment: {'AI tự tạo' if use_ai_comment else ('Có' if comment_content else 'Không')}\n"
            confirm_msg += f"• Ảnh: {'Có ({len(img_files)} ảnh để random)' if img_enabled and img_files else 'Không'}\n"
            confirm_msg += f"• Sticker: {'Có' if sticker_category else 'Không'}\n"
            confirm_msg += f"• GIF: {'Có' if gif_category else 'Không'}\n"
            confirm_msg += "\nQuá trình này có thể mất nhiều thời gian. Bạn có muốn tiếp tục?"
            
            reply = QMessageBox.question(
                self, 
                "Xác nhận", 
                confirm_msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes
            )
            
            if reply != QMessageBox.StandardButton.Yes:
                return
            
            # Reset flag dừng
            self.stop_interactions = False
            
            # Chạy tương tác trong thread riêng
            from worker.interaction import run_interactions
            
            # Callback để cập nhật UI sau mỗi tương tác thành công
            def ui_update_callback(profile_id, user_id, post_id, success):
                if success:
                    # Cập nhật table_interaction với post_id mới
                    try:
                        QTimer.singleShot(0, lambda: self.update_table_interaction_with_post(post_id))
                    except Exception as e:
                        print(f"⚠️ Lỗi khi cập nhật UI với post_id {post_id}: {e}")
            
            def run_in_thread():
                try:
                    results = run_interactions(
                        profiles=selected_profiles,
                        user_ids_dict=user_ids_dict,
                        post_id_from=post_id_from,
                        post_id_to=post_id_to,
                        options=options,
                        stop_flag=lambda: self.stop_interactions,
                        progress_callback=None,
                        ui_callback=ui_update_callback
                    )
                    
                    # Hiển thị kết quả - sử dụng QTimer để đưa về main thread
                    total_interactions = sum(r.get('total_interactions', 0) for r in results.values())
                    total_errors = sum(len(r.get('errors', [])) for r in results.values())
                    
                    # Sử dụng QTimer.singleShot để gọi từ main thread
                    QTimer.singleShot(0, lambda: QMessageBox.information(
                        self,
                        "Hoàn thành",
                        f"Đã hoàn thành tương tác!\n\n"
                        f"• Tổng interactions: {total_interactions}\n"
                        f"• Tổng lỗi: {total_errors}\n\n"
                        f"Xem console để biết chi tiết."
                    ))
                except Exception as e:
                    print(f"❌ Lỗi trong thread tương tác: {e}")
                    import traceback
                    traceback.print_exc()
                    # Sử dụng QTimer.singleShot để gọi từ main thread
                    QTimer.singleShot(0, lambda: QMessageBox.critical(self, "Lỗi", f"Lỗi khi chạy tương tác: {e}"))
            
            import threading
            thread = threading.Thread(target=run_in_thread, daemon=True)
            thread.start()
            self.interaction_threads.append(thread)
            
            QMessageBox.information(self, "Thông báo", 
                f"Đã bắt đầu tương tác trong background!\n\n"
                f"Xem console để theo dõi tiến độ.\n\n"
                f"Nhấn nút 'Huỷ' để dừng tương tác.")
            
        except Exception as e:
            print(f"❌ Lỗi interaction_btn_handler: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi xử lý tương tác: {e}")
    
    def update_table_interaction_with_post(self, post_id):
        """Cập nhật table_interaction với post_id mới đã tương tác thành công"""
        try:
            table_interaction = self.findChild(QTableWidget, 'table_interaction')
            if not table_interaction:
                print("⚠️ Không tìm thấy table_interaction")
                return
            
            # Thiết lập tiêu đề cột nếu chưa có
            if table_interaction.columnCount() < 2:
                table_interaction.setColumnCount(2)
                table_interaction.setHorizontalHeaderLabels([
                    "Post ID", 
                    "Trạng thái"
                ])
            
            # Thêm post_id mới vào table
            row = table_interaction.rowCount()
            table_interaction.insertRow(row)
            
            # Cột 1: Post ID
            post_id_item = QTableWidgetItem(post_id)
            post_id_item.setForeground(QColor(255, 255, 255))
            table_interaction.setItem(row, 0, post_id_item)
            
            # Cột 2: Status (thành công)
            status_item = QTableWidgetItem("✅ Thành công")
            status_item.setForeground(QColor(0, 255, 0))  # Màu xanh lá
            table_interaction.setItem(row, 1, status_item)
            
            # Điều chỉnh kích thước cột
            table_interaction.resizeColumnsToContents()
            
            # Đặt màu nền cho table
            table_interaction.setStyleSheet("""
                QTableWidget {
                    background-color: #2d2d2d;
                    color: white;
                }
                QHeaderView::section {
                    background-color: #404040;
                    color: white;
                    padding: 5px;
                    border: 1px solid #555;
                }
            """)
            
            print(f"✅ Đã cập nhật table_interaction với post_id: {post_id}")
            
        except Exception as e:
            print(f"❌ Lỗi khi cập nhật table_interaction với post_id {post_id}: {e}")
            import traceback
            traceback.print_exc()
    
    def display_interaction_options_in_table(self, selected_profiles, options, post_id_from, post_id_to):
        """Hiển thị tùy chọn tương tác trong table_interaction cho mỗi profile"""
        try:
            table_interaction = self.findChild(QTableWidget, 'table_interaction')
            if not table_interaction:
                print("⚠️ Không tìm thấy table_interaction")
                return
            
            # Xóa dữ liệu cũ
            table_interaction.clearContents()
            table_interaction.setRowCount(0)
            
            # Thiết lập tiêu đề cột
            table_interaction.setColumnCount(4)
            table_interaction.setHorizontalHeaderLabels([
                "Profile ID", 
                "Tương tác", 
                "Bình luận", 
                "ID tương tác"
            ])
            
            # Thêm dữ liệu cho mỗi profile
            for profile in selected_profiles:
                row = table_interaction.rowCount()
                table_interaction.insertRow(row)
                
                # Cột 1: Profile ID
                profile_id_item = QTableWidgetItem(profile['profile_id'])
                table_interaction.setItem(row, 0, profile_id_item)
                
                # Cột 2: Tương tác (reactions)
                interaction_text = ""
                if options.get('use_ai_comment'):
                    interaction_text = "🤖 AI tự chọn"
                else:
                    reactions = options.get('reaction_types', [])
                    if reactions:
                        reaction_emojis = {
                            'like': '👍',
                            'love': '❤',
                            'care': '😘',
                            'haha': '🤣',
                            'wow': '😮',
                            'sad': '😢',
                            'angry': '😡'
                        }
                        interaction_text = ', '.join([reaction_emojis.get(r, r) for r in reactions])
                    else:
                        interaction_text = "Không có"
                
                # Thêm thông tin bổ sung
                extra_info = []
                if options.get('img_enabled') and options.get('img_files'):
                    extra_info.append(f"📷 {len(options['img_files'])} ảnh")
                if options.get('sticker_category') or options.get('nhandan_enabled'):
                    extra_info.append("🎭 Sticker")
                if options.get('gif_category') or options.get('gif_enabled'):
                    extra_info.append("🎬 GIF")
                
                if extra_info:
                    interaction_text += f" ({', '.join(extra_info)})"
                
                interaction_item = QTableWidgetItem(interaction_text)
                table_interaction.setItem(row, 1, interaction_item)
                
                # Cột 3: Bình luận
                comment_text = ""
                if options.get('use_ai_comment'):
                    comment_text = "🤖 AI tự tạo"
                else:
                    comment_list = options.get('comment_list', [])
                    if comment_list:
                        # Hiển thị số lượng bình luận và preview
                        if len(comment_list) == 1:
                            comment_text = f"1 bình luận: {comment_list[0][:50]}{'...' if len(comment_list[0]) > 50 else ''}"
                        else:
                            comment_text = f"{len(comment_list)} bình luận"
                            # Thêm preview của bình luận đầu tiên
                            if comment_list:
                                preview = comment_list[0][:30]
                                comment_text += f": {preview}{'...' if len(comment_list[0]) > 30 else ''}"
                    else:
                        comment_text = "Không có"
                
                comment_item = QTableWidgetItem(comment_text)
                table_interaction.setItem(row, 2, comment_item)
                
                # Cột 4: ID tương tác (post_id_from đến post_id_to)
                interaction_ids_text = f"{post_id_from} → {post_id_to}"
                interaction_ids_item = QTableWidgetItem(interaction_ids_text)
                table_interaction.setItem(row, 3, interaction_ids_item)
            
            # Điều chỉnh kích thước cột
            table_interaction.resizeColumnsToContents()
            
            print(f"✅ Đã hiển thị tùy chọn tương tác cho {len(selected_profiles)} profile trong table_interaction")
            
        except Exception as e:
            print(f"❌ Lỗi khi hiển thị table_interaction: {e}")
            import traceback
            traceback.print_exc()
    
    def export_cookies(self, row, profile_id, user_id):
        """Xuất cookies liên quan đến profile"""
        try:
            # Tìm file cookies có thể liên quan đến profile_id hoặc user_id
            cookies_files = []
            
            # Tìm các file cookies có thể liên quan
            data_dir = "data"
            if os.path.exists(data_dir):
                # Tìm file facebook_cookies.json mặc định
                default_cookies = os.path.join(data_dir, "facebook_cookies.json")
                if os.path.exists(default_cookies):
                    cookies_files.append(("Cookies mặc định", default_cookies))
                
                # Tìm file cookies theo profile_id
                profile_cookies = os.path.join(data_dir, f"cookies_{profile_id}.json")
                if os.path.exists(profile_cookies):
                    cookies_files.append((f"Cookies Profile {profile_id[:8]}...", profile_cookies))
                
                # Tìm file cookies theo user_id
                user_cookies = os.path.join(data_dir, f"cookies_{user_id}.json")
                if os.path.exists(user_cookies):
                    cookies_files.append((f"Cookies User {user_id}", user_cookies))
            
            if not cookies_files:
                QMessageBox.warning(
                    self,
                    "Cảnh báo",
                    f"Không tìm thấy file cookies nào cho profile:\n"
                    f"Profile ID: {profile_id}\n"
                    f"User ID: {user_id}\n\n"
                    f"Vui lòng đảm bảo file cookies tồn tại trong thư mục data/"
                )
                return
            
            # Nếu có nhiều file, cho người dùng chọn
            if len(cookies_files) == 1:
                selected_file = cookies_files[0][1]
            else:
                # Hiển thị dialog chọn file
                items = [f[0] for f in cookies_files]
                item, ok = QInputDialog.getItem(
                    self,
                    "Chọn file cookies",
                    "Chọn file cookies để xuất:",
                    items,
                    0,
                    False
                )
                if not ok:
                    return
                selected_file = cookies_files[items.index(item)][1]
            
            # Hiển thị dialog chọn nơi lưu
            file_path, _ = QFileDialog.getSaveFileName(
                self,
                "Lưu file cookies",
                f"cookies_{profile_id}.json",
                "JSON Files (*.json);;All Files (*)"
            )
            
            if not file_path:
                return
            
            # Copy file cookies
            import shutil
            shutil.copy2(selected_file, file_path)
            
            QMessageBox.information(
                self,
                "Thành công",
                f"Đã xuất cookies thành công!\n\n"
                f"File: {os.path.basename(file_path)}\n"
                f"Profile ID: {profile_id}\n"
                f"User ID: {user_id}"
            )
            print(f"✅ Đã xuất cookies từ {selected_file} sang {file_path}")
            
        except Exception as e:
            print(f"❌ Lỗi export_cookies: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi xuất cookies: {e}")

    def edit_dictionary_handler(self):
        """Xử lý khi click button edit_dic - mở dialog chỉnh sửa từ điển"""
        try:
            # Tạo dialog
            dialog = QDialog(self)
            dialog.setWindowTitle("Chỉnh sửa từ điển")
            dialog.setMinimumSize(800, 600)
            
            # Tạo layout
            layout = QVBoxLayout(dialog)
            
            # Tạo label hướng dẫn
            label = QLabel("Chỉnh sửa từ điển (Format: Từ gốc = từ thay thế 1 / từ thay thế 2 / ...)")
            label.setWordWrap(True)
            layout.addWidget(label)
            
            # Tạo text edit để chỉnh sửa
            text_edit = QTextEdit()
            text_edit.setPlainText(get_dictionary_text())
            text_edit.setFont(QFont("Consolas", 10))
            layout.addWidget(text_edit)
            
            # Tạo button box
            button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
            button_box.accepted.connect(lambda: self.save_dictionary_dialog(dialog, text_edit))
            button_box.rejected.connect(dialog.reject)
            layout.addWidget(button_box)
            
            # Hiển thị dialog
            dialog.exec()
            
        except Exception as e:
            print(f"❌ Lỗi edit_dictionary_handler: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi mở dialog chỉnh sửa từ điển: {e}")
    
    def save_dictionary_dialog(self, dialog, text_edit):
        """Lưu từ điển từ dialog"""
        try:
            text = text_edit.toPlainText()
            if save_dictionary_text(text):
                QMessageBox.information(dialog, "Thành công", "Đã lưu từ điển thành công!")
                dialog.accept()
            else:
                QMessageBox.warning(dialog, "Lỗi", "Không thể lưu từ điển!")
        except Exception as e:
            print(f"❌ Lỗi save_dictionary_dialog: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(dialog, "Lỗi", f"Lỗi khi lưu từ điển: {e}")
    
    def add_img_handler(self, user_id=None, profile_id=None):
        """Xử lý khi click button add_img - chọn nhiều ảnh và lưu vào thư mục profile-specific"""
        try:
            # Mở dialog chọn nhiều ảnh
            file_paths, _ = QFileDialog.getOpenFileNames(
                self,
                "Chọn ảnh cho profile",
                "",
                "Ảnh (*.jpg *.jpeg *.png *.gif);;Tất cả các file (*.*)"
            )
            
            # Kiểm tra nếu người dùng đã chọn file
            if not file_paths:
                return  # Người dùng đã hủy
            
            # Kiểm tra user_id
            if not user_id or user_id == 'N/A':
                QMessageBox.warning(self, "Cảnh báo", "Không có User ID để lưu ảnh!")
                return
            
            # Tạo thư mục đích: _internal/data/options/{user_id}/img
            options_dir = get_internal_path('data', 'options', user_id, 'img')
            if not os.path.exists(options_dir):
                os.makedirs(options_dir)
            
            # Copy các ảnh đã chọn vào thư mục đích
            copied_files = []
            for file_path in file_paths:
                filename = os.path.basename(file_path)
                dest_path = os.path.join(options_dir, filename)
                
                # Copy file
                shutil.copy2(file_path, dest_path)
                copied_files.append(filename)
                print(f"✅ Đã copy ảnh: {filename} vào {options_dir}")
            
            QMessageBox.information(
                self,
                "Thành công",
                f"Đã thêm {len(copied_files)} ảnh thành công cho profile!\n\n"
                f"User ID: {user_id}\n"
                f"Thư mục: {options_dir}\n"
                f"Ảnh: {', '.join(copied_files)}"
            )

        except Exception as e:
            print(f"❌ Lỗi add_img_handler: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(
                self,
                "Lỗi",
                f"Lỗi khi thêm ảnh: {e}"
            )

    def add_id_handler(self, user_id=None, profile_id=None):
        """Xử lý khi click button add_id - chọn file id_reaction.txt và lưu vào thư mục profile-specific"""
        try:
            # Mở dialog chọn file
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "Chọn file ID reaction",
                "",
                "Text Files (*.txt);;Tất cả các file (*.*)"
            )

            # Kiểm tra nếu người dùng đã chọn file
            if not file_path:
                return  # Người dùng đã hủy

            # Kiểm tra user_id
            if not user_id or user_id == 'N/A':
                QMessageBox.warning(self, "Cảnh báo", "Không có User ID để lưu file ID!")
                return

            # Tạo thư mục đích: _internal/data/options/{user_id}
            options_dir = get_internal_path('data', 'options', user_id)
            if not os.path.exists(options_dir):
                os.makedirs(options_dir)

            # Đường dẫn file đích: id_reaction.txt
            dest_path = os.path.join(options_dir, 'id_reaction.txt')

            # Copy file vào thư mục đích
            shutil.copy2(file_path, dest_path)

            print(f"✅ Đã copy file ID reaction vào {dest_path}")
            QMessageBox.information(
                self,
                "Thành công",
                f"Đã thêm file ID reaction thành công cho profile!\n\n"
                f"User ID: {user_id}\n"
                f"File đích: {dest_path}"
            )

        except Exception as e:
            print(f"❌ Lỗi add_id_handler: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(
                self,
                "Lỗi",
                f"Lỗi khi thêm file ID: {e}"
            )

    def show_edit_profile_dialog(self, profile_id, user_id, row):
        """Hiển thị dialog chỉnh sửa thông tin profile"""
        try:
            # Đọc file profile.json để lấy thông tin đầy đủ
            import json
            import os
            profile_file = get_internal_path('data', 'profile.json')
            
            if not os.path.exists(profile_file):
                QMessageBox.warning(self, "Cảnh báo", "Không tìm thấy file profile.json!")
                return
            
            with open(profile_file, 'r', encoding='utf-8') as f:
                all_profiles = json.load(f)
            
            # Tìm profile cần chỉnh sửa
            profile_data = None
            for profile in all_profiles:
                if profile.get('profile_id') == profile_id:
                    profile_data = profile
                    break
            
            if not profile_data:
                QMessageBox.warning(self, "Cảnh báo", f"Không tìm thấy profile {profile_id}!")
                return
            
            # Tạo dialog chỉnh sửa
            dialog = QDialog(self)
            dialog.setWindowTitle(f"Chỉnh sửa Profile: {profile_id}")
            dialog.setModal(True)
            dialog.setFixedSize(500, 300)
            
            # Layout chính
            layout = QVBoxLayout(dialog)
            layout.setSpacing(15)
            layout.setContentsMargins(20, 20, 20, 20)
            
            # Tiêu đề
            title_label = QLabel(f"Chỉnh sửa thông tin Profile: {profile_id}")
            title_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #2c3e50;")
            layout.addWidget(title_label)
            
            # Form layout cho các trường
            form_layout = QFormLayout()
            form_layout.setSpacing(10)
            
            # Profile ID (read-only)
            profile_id_edit = QLineEdit(profile_data.get('profile_id', ''))
            profile_id_edit.setReadOnly(True)
            profile_id_edit.setStyleSheet("background-color: #f0f0f0; color: #666;")
            form_layout.addRow("Profile ID:", profile_id_edit)
            
            # User ID
            user_id_edit = QLineEdit(profile_data.get('user_id', ''))
            user_id_edit.setStyleSheet("padding: 5px; border: 1px solid #ccc; border-radius: 3px;")
            form_layout.addRow("User ID:", user_id_edit)
            
            # Token (password mode để ẩn token dài)
            token_edit = QLineEdit(profile_data.get('token', ''))
            token_edit.setEchoMode(QLineEdit.EchoMode.Password)
            token_edit.setStyleSheet("padding: 5px; border: 1px solid #ccc; border-radius: 3px;")
            form_layout.addRow("Token:", token_edit)
            
            # Checkbox để hiển thị/ẩn token
            show_token_checkbox = QCheckBox("Hiển thị token")
            show_token_checkbox.stateChanged.connect(
                lambda state: token_edit.setEchoMode(
                    QLineEdit.EchoMode.Normal if state == 2 else QLineEdit.EchoMode.Password
                )
            )
            form_layout.addRow("", show_token_checkbox)
            
            layout.addLayout(form_layout)
            
            # Buttons
            button_layout = QHBoxLayout()
            button_layout.addStretch()
            
            save_button = QPushButton("💾 Lưu")
            save_button.setStyleSheet("""
                QPushButton {
                    background-color: #4CAF50;
                    color: white;
                    border: none;
                    padding: 8px 16px;
                    border-radius: 4px;
                    font-weight: bold;
                    min-width: 80px;
                }
                QPushButton:hover {
                    background-color: #45a049;
                }
            """)
            
            cancel_button = QPushButton("❌ Hủy")
            cancel_button.setStyleSheet("""
                QPushButton {
                    background-color: #f44336;
                    color: white;
                    border: none;
                    padding: 8px 16px;
                    border-radius: 4px;
                    font-weight: bold;
                    min-width: 80px;
                }
                QPushButton:hover {
                    background-color: #da190b;
                }
            """)
            
            button_layout.addWidget(save_button)
            button_layout.addWidget(cancel_button)
            layout.addLayout(button_layout)
            
            # Xử lý sự kiện
            def save_changes():
                try:
                    new_user_id = user_id_edit.text().strip()
                    new_token = token_edit.text().strip()
                    
                    if not new_user_id:
                        QMessageBox.warning(dialog, "Cảnh báo", "User ID không được để trống!")
                        return
                    
                    if not new_token:
                        QMessageBox.warning(dialog, "Cảnh báo", "Token không được để trống!")
                        return
                    
                    # Cập nhật profile_data
                    profile_data['user_id'] = new_user_id
                    profile_data['token'] = new_token
                    
                    # Lưu lại file profile.json
                    with open(profile_file, 'w', encoding='utf-8') as f:
                        json.dump(all_profiles, f, ensure_ascii=False, indent=2)
                    
                    # Load lại profiles cho cả table và table_2
                    if hasattr(self, "load_profiles_to_table"):
                        self.load_profiles_to_table()
                    if hasattr(self, "load_profiles_to_table_2"):
                        self.load_profiles_to_table_2()
                    
                    QMessageBox.information(dialog, "Thành công", 
                        "✅ Đã lưu thay đổi profile thành công!")
                    
                    dialog.accept()
                    
                    print(f"✅ Đã cập nhật profile {profile_id}: User ID = {new_user_id}, Token đã được cập nhật")
                    
                except Exception as e:
                    QMessageBox.critical(dialog, "Lỗi", f"Lỗi khi lưu:\n{str(e)}")
                    print(f"❌ Lỗi khi lưu profile: {e}")
            
            def cancel_changes():
                dialog.reject()
            
            save_button.clicked.connect(save_changes)
            cancel_button.clicked.connect(cancel_changes)
            
            # Hiển thị dialog
            dialog.exec()
            
        except Exception as e:
            print(f"❌ Lỗi show_edit_profile_dialog: {e}")
            QMessageBox.critical(self, "Lỗi", f"Lỗi khi mở dialog chỉnh sửa:\n{str(e)}")
            import traceback
            traceback.print_exc()


def main():
    """Hàm main để chạy ứng dụng"""
    app = QApplication(sys.argv)

    # Thiết lập font
    font = QFont("Segoe UI", 9)
    app.setFont(font)

    # Tạo và hiển thị cửa sổ chính
    window = FacebookToolApp()
    window.show()
    
    # Chạy ứng dụng
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
