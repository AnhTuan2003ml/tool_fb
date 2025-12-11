#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module xử lý đếm bài viết theo năm với progress tracking
"""

import os
import sys
import json
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import QProgressDialog, QApplication

# Thêm path để import worker module
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from worker.get_count_year import get_count_year_parallel


class CountProcessor(QThread):
    """Thread xử lý đếm bài viết với progress tracking"""
    
    # Signals
    progress_updated = pyqtSignal(int, int)  # current, total
    result_ready = pyqtSignal(dict)  # kết quả cuối cùng
    error_occurred = pyqtSignal(str)  # lỗi
    status_updated = pyqtSignal(str)  # trạng thái hiện tại
    
    def __init__(self, access_token, cookies_string, since_year, until_year, user_ids, max_threads=5):
        super().__init__()
        self.access_token = access_token
        self.cookies_string = cookies_string
        self.since_year = since_year
        self.until_year = until_year
        self.user_ids = user_ids
        self.max_threads = max_threads
        
    def run(self):
        """Chạy xử lý trong thread riêng"""
        try:
            self.status_updated.emit("Đang khởi tạo...")
            
            # Gọi hàm xử lý song song với progress callback
            results = get_count_year_parallel(
                access_token=self.access_token,
                cookies_string=self.cookies_string,
                since_year=self.since_year,
                until_year=self.until_year,
                max_threads=self.max_threads,
                progress_callback=self.progress_callback
            )
            
            if results:
                self.status_updated.emit("Hoàn thành!")
                # Emit kết quả
                self.result_ready.emit(results)
            else:
                self.error_occurred.emit("Không có kết quả nào được trả về")
                
        except Exception as e:
            self.error_occurred.emit(f"Lỗi xử lý: {str(e)}")
    
    def progress_callback(self, current, total):
        """Callback để cập nhật progress"""
        # Tính tổng progress dựa trên tất cả user IDs
        total_user_ids = len(self.user_ids)
        overall_progress = min(current, total_user_ids)
        
        self.progress_updated.emit(overall_progress, total_user_ids)
        self.status_updated.emit(f"Đang xử lý {current}/{total} ID...")


def process_count_with_progress(parent_widget, access_token, cookies_string, since_year, until_year, user_ids, max_threads=5):
    """
    Xử lý đếm bài viết với progress dialog
    
    Args:
        parent_widget: Widget cha để hiển thị progress dialog
        access_token: Facebook access token
        cookies_string: Cookies string
        since_year: Năm bắt đầu
        until_year: Năm kết thúc
        user_ids: Danh sách user IDs
        max_threads: Số thread tối đa
        
    Returns:
        dict: Kết quả xử lý hoặc None nếu có lỗi
    """
    
    # Tạo progress dialog
    progress_dialog = QProgressDialog("Đang xử lý...", "Hủy", 0, len(user_ids), parent_widget)
    progress_dialog.setWindowTitle("Xử lý đếm bài viết")
    progress_dialog.setWindowModality(2)  # ApplicationModal
    progress_dialog.setMinimumDuration(0)
    progress_dialog.show()
    
    # Tạo processor thread
    processor = CountProcessor(
        access_token=access_token,
        cookies_string=cookies_string,
        since_year=since_year,
        until_year=until_year,
        user_ids=user_ids,
        max_threads=max_threads
    )
    
    # Kết nối signals
    def update_progress(current, total):
        progress_dialog.setValue(current)
        progress_dialog.setLabelText(f"Đang xử lý {current}/{total} ID...")
        QApplication.processEvents()
    
    def handle_result(results):
        progress_dialog.close()
        return results
    
    def handle_error(error_msg):
        progress_dialog.close()
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.critical(parent_widget, "Lỗi", error_msg)
        return None
    
    # Kết nối signals
    processor.progress_updated.connect(update_progress)
    processor.result_ready.connect(handle_result)
    processor.error_occurred.connect(handle_error)
    
    # Bắt đầu xử lý
    processor.start()
    
    # Chờ hoàn thành
    processor.wait()
    
    return None  # Kết quả sẽ được xử lý qua signals
