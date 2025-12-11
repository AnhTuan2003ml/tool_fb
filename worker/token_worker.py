"""
TokenWorker - Class xử lý token với đa luồng cho PyQt6
"""

from PyQt6.QtCore import QThread, pyqtSignal
import sys
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

# Thêm đường dẫn utils vào sys.path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))


class TokenWorker(QThread):
    """Worker thread để xử lý token với đa luồng"""
    progress_updated = pyqtSignal(int, int)  # current, total
    result_ready = pyqtSignal(str, bool)  # result_string, success
    finished = pyqtSignal(list)  # all_results
    
    def __init__(self, account_list, max_workers=5):
        super().__init__()
        self.account_list = account_list
        self.max_workers = max_workers
        self.results = []
    
    def process_single_account(self, account):
        """Xử lý một tài khoản đơn lẻ"""
        try:
            # Lấy id|pass|cookies từ dòng (bỏ token nếu có)
            parts = account.split('|')
            if len(parts) >= 3:
                # Chỉ lấy 3 phần đầu: id|pass|cookies
                account_data = '|'.join(parts[:3])
                
                # Gọi hàm xử lý token
                from utils.get_token import get_access_token_from_input
                result = get_access_token_from_input(account_data)
                
                if result and result.get('success') and result.get('access_token'):
                    # Tạo chuỗi kết quả: id|pass|cookies|token
                    user_id = parts[0]
                    password = parts[1]
                    cookies = result.get('updated_cookies', parts[2])
                    token = result.get('access_token')
                    
                    result_string = f"{user_id}|{password}|{cookies}|{token}"
                    return result_string, True
                else:
                    # Thất bại, giữ nguyên dòng gốc
                    return account, False
            else:
                # Định dạng không đúng, giữ nguyên
                return account, False
                
        except Exception as e:
            print(f"Lỗi xử lý tài khoản {account.split('|')[0] if '|' in account else account}: {e}")
            return account, False

    def run(self):
        """Chạy xử lý token với đa luồng"""
        try:
            total_accounts = len(self.account_list)
            self.progress_updated.emit(0, total_accounts)
            
            # Sử dụng ThreadPoolExecutor để xử lý song song
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                # Submit tất cả tasks
                future_to_account = {
                    executor.submit(self.process_single_account, account): account 
                    for account in self.account_list
                }
                
                # Xử lý kết quả khi hoàn thành
                completed_count = 0
                for future in as_completed(future_to_account):
                    account = future_to_account[future]
                    completed_count += 1
                    
                    try:
                        result_string, success = future.result()
                        self.results.append(result_string)
                        self.result_ready.emit(result_string, success)
                        
                        # Cập nhật tiến độ
                        self.progress_updated.emit(completed_count, total_accounts)
                        
                    except Exception as e:
                        print(f"Lỗi xử lý tài khoản {account}: {e}")
                        self.results.append(account)
                        self.result_ready.emit(account, False)
                        self.progress_updated.emit(completed_count, total_accounts)
            
            self.finished.emit(self.results)
            
        except Exception as e:
            print(f"Lỗi trong TokenWorker: {e}")
            self.finished.emit(self.results)
