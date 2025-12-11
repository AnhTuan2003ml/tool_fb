import threading
import time
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from queue import Queue
import sys
import os

# Thêm đường dẫn utils vào sys.path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from utils.get_token import get_access_token_from_input

# Thiết lập logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(threadName)s] %(levelname)s: %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

class TokenProcessor:
    """Class xử lý token với đa luồng"""
    
    def __init__(self, max_workers=5):
        self.max_workers = max_workers
        self.results = []
        self.lock = threading.Lock()
    
    def process_single_account(self, account_data):
        """
        Xử lý một tài khoản và trả về kết quả
        
        Args:
            account_data (str): Chuỗi dạng "id|pass|cookies"
            
        Returns:
            str: Chuỗi kết quả dạng "id|pass|cookies|token" hoặc None nếu thất bại
        """
        thread_name = threading.current_thread().name
        logger.info(f"[{thread_name}] Bắt đầu xử lý: {account_data.split('|')[0]}")
        
        try:
            # Gọi hàm từ utils/get_token.py
            result = get_access_token_from_input(account_data)
            
            if result and result.get('success') and result.get('access_token'):
                # Tạo chuỗi kết quả: id|pass|cookies|token
                parts = account_data.split('|')
                if len(parts) >= 3:
                    user_id = parts[0]
                    password = parts[1] 
                    cookies = result.get('updated_cookies', parts[2])  # Sử dụng cookies mới nếu có
                    token = result.get('access_token')
                    
                    result_string = f"{user_id}|{password}|{cookies}|{token}"
                    
                    with self.lock:
                        self.results.append(result_string)
                    
                    logger.info(f"[{thread_name}] ✅ Thành công: {user_id}")
                    return result_string
                else:
                    logger.error(f"[{thread_name}] ❌ Định dạng input không đúng: {account_data}")
                    return None
            else:
                logger.error(f"[{thread_name}] ❌ Không lấy được token cho: {account_data.split('|')[0]}")
                return None
                
        except Exception as e:
            logger.error(f"[{thread_name}] ❌ Lỗi xử lý {account_data.split('|')[0]}: {e}")
            return None
    
    def process_accounts_parallel(self, account_list):
        """
        Xử lý danh sách tài khoản với đa luồng
        
        Args:
            account_list (list): Danh sách các chuỗi "id|pass|cookies"
            
        Returns:
            list: Danh sách kết quả "id|pass|cookies|token"
        """
        logger.info(f"🚀 Bắt đầu xử lý {len(account_list)} tài khoản với {self.max_workers} luồng")
        
        self.results = []  # Reset results
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Submit tất cả tasks
            future_to_account = {
                executor.submit(self.process_single_account, account): account 
                for account in account_list
            }
            
            # Xử lý kết quả khi hoàn thành
            completed_count = 0
            for future in as_completed(future_to_account):
                account = future_to_account[future]
                completed_count += 1
                
                try:
                    result = future.result()
                    if result:
                        logger.info(f"📊 Tiến độ: {completed_count}/{len(account_list)} - Thành công: {account.split('|')[0]}")
                    else:
                        logger.warning(f"📊 Tiến độ: {completed_count}/{len(account_list)} - Thất bại: {account.split('|')[0]}")
                except Exception as e:
                    logger.error(f"📊 Tiến độ: {completed_count}/{len(account_list)} - Lỗi: {e}")
        
        logger.info(f"✅ Hoàn thành! Đã xử lý {len(account_list)} tài khoản, thành công {len(self.results)} tài khoản")
        return self.results.copy()

def process_token_list(account_list, max_workers=5):
    """
    Hàm chính để xử lý danh sách tài khoản
    
    Args:
        account_list (list): Danh sách các chuỗi "id|pass|cookies"
        max_workers (int): Số luồng tối đa (mặc định 5)
        
    Returns:
        list: Danh sách kết quả "id|pass|cookies|token"
    """
    if not account_list:
        logger.warning("⚠️ Danh sách tài khoản trống!")
        return []
    
    # Validate input format
    valid_accounts = []
    for i, account in enumerate(account_list):
        if not account or not isinstance(account, str):
            logger.warning(f"⚠️ Bỏ qua tài khoản {i+1}: Không hợp lệ")
            continue
            
        parts = account.split('|')
        if len(parts) < 3:
            logger.warning(f"⚠️ Bỏ qua tài khoản {i+1}: Định dạng không đúng (cần id|pass|cookies)")
            continue
            
        valid_accounts.append(account.strip())
    
    if not valid_accounts:
        logger.error("❌ Không có tài khoản hợp lệ nào!")
        return []
    
    logger.info(f"📋 Tổng số tài khoản hợp lệ: {len(valid_accounts)}")
    
    # Tạo processor và xử lý
    processor = TokenProcessor(max_workers=max_workers)
    results = processor.process_accounts_parallel(valid_accounts)
    
    return results

def save_results_to_file(results, filename="token_results.txt"):
    """
    Lưu kết quả vào file
    
    Args:
        results (list): Danh sách kết quả
        filename (str): Tên file để lưu
    """
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            for result in results:
                f.write(result + '\n')
        
        logger.info(f"💾 Đã lưu {len(results)} kết quả vào file: {filename}")
        return True
    except Exception as e:
        logger.error(f"❌ Lỗi lưu file: {e}")
        return False

def load_accounts_from_file(filename):
    """
    Đọc danh sách tài khoản từ file
    
    Args:
        filename (str): Tên file chứa danh sách tài khoản
        
    Returns:
        list: Danh sách tài khoản
    """
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            accounts = [line.strip() for line in f.readlines() if line.strip()]
        
        logger.info(f"📖 Đã đọc {len(accounts)} tài khoản từ file: {filename}")
        return accounts
    except Exception as e:
        logger.error(f"❌ Lỗi đọc file: {e}")
        return []

# ========== DEMO VÀ TEST ==========

def demo_with_sample_data():
    """Demo với dữ liệu mẫu"""
    print("="*70)
    print("DEMO XỬ LÝ TOKEN VỚI ĐA LUỒNG")
    print("="*70)
    
    # Dữ liệu mẫu (thay thế bằng dữ liệu thật)
    sample_accounts = [
        "100067042473928|zihad123|datr=Yhn9aCpd2hZNWe9rJXxN1ERa; m_pixel_ratio=2.75; wd=393x851; sb=ZRn9aDn5S2SRbJ3hlLs2lKyg; c_user=100067042473928; xs=50%3Aipfu1zAb5Ix4Jg%3A2%3A1761417596%3A-1%3A-1; fr=0ZxUZ8fRVtTG2AU5d.AWfr-qeG096YEN8VhgTfcnwFlMjejtjpBzfTsIbPFOWXLpaI3BU.Bo_Rlj..AAA.0.0.Bo_RmK.AWe0YM7ETUdexSoClnY8D89MwjY; locale=fr_FR; pas=100067042473928%3A52s4ATm5Cy; wl_cbv=v2%3Bclient_version%3A2964%3Btimestamp%3A1761417612; fbl_st=100634238%3BT%3A29356960; vpd=v1%3B694x392x2.75",
        # Thêm các tài khoản khác ở đây...
    ]
    
    # Xử lý với 3 luồng
    results = process_token_list(sample_accounts, max_workers=3)
    
    # Hiển thị kết quả
    print(f"\n📊 KẾT QUẢ:")
    print(f"   Tổng số tài khoản: {len(sample_accounts)}")
    print(f"   Thành công: {len(results)}")
    print(f"   Thất bại: {len(sample_accounts) - len(results)}")
    
    if results:
        print(f"\n✅ DANH SÁCH TOKEN THÀNH CÔNG:")
        for i, result in enumerate(results, 1):
            parts = result.split('|')
            user_id = parts[0]
            token = parts[-1] if len(parts) > 3 else "N/A"
            print(f"   {i}. User ID: {user_id} | Token: {token[:20]}...")
        
        # Lưu kết quả
        save_results_to_file(results, "demo_token_results.txt")
    
    return results

def demo_with_file():
    """Demo đọc từ file"""
    print("="*70)
    print("DEMO ĐỌC TÀI KHOẢN TỪ FILE")
    print("="*70)
    
    # Tạo file mẫu
    sample_file = "sample_accounts.txt"
    sample_data = [
        "100067042473928|zihad123|datr=Yhn9aCpd2hZNWe9rJXxN1ERa; m_pixel_ratio=2.75; wd=393x851; sb=ZRn9aDn5S2SRbJ3hlLs2lKyg; c_user=100067042473928; xs=50%3Aipfu1zAb5Ix4Jg%3A2%3A1761417596%3A-1%3A-1; fr=0ZxUZ8fRVtTG2AU5d.AWfr-qeG096YEN8VhgTfcnwFlMjejtjpBzfTsIbPFOWXLpaI3BU.Bo_Rlj..AAA.0.0.Bo_RmK.AWe0YM7ETUdexSoClnY8D89MwjY; locale=fr_FR; pas=100067042473928%3A52s4ATm5Cy; wl_cbv=v2%3Bclient_version%3A2964%3Btimestamp%3A1761417612; fbl_st=100634238%3BT%3A29356960; vpd=v1%3B694x392x2.75"
    ]
    
    # Ghi file mẫu
    with open(sample_file, 'w', encoding='utf-8') as f:
        for account in sample_data:
            f.write(account + '\n')
    
    print(f"📝 Đã tạo file mẫu: {sample_file}")
    
    # Đọc và xử lý
    accounts = load_accounts_from_file(sample_file)
    if accounts:
        results = process_token_list(accounts, max_workers=2)
        
        print(f"\n📊 KẾT QUẢ:")
        print(f"   Thành công: {len(results)}/{len(accounts)}")
        
        if results:
            save_results_to_file(results, "file_token_results.txt")

if __name__ == "__main__":
    # Chạy demo
    demo_with_sample_data()
    
    # Hoặc demo với file
    # demo_with_file()
