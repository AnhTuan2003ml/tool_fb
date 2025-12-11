#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.get_user_posts import get_user_posts
from utils.count_post import get_posts_count_json
from utils.parse_cookies import parse_single_cookie_string

def get_base_path():
    """Lấy đường dẫn cơ sở cho _internal files, hỗ trợ cả khi chạy script và khi build với PyInstaller"""
    if hasattr(sys, '_MEIPASS'):
        # Khi build với PyInstaller, sys._MEIPASS là thư mục tạm chứa files
        # Files được copy ra ngoài _internal theo cấu trúc trong main.spec
        return sys._MEIPASS
    else:
        # Khi chạy script, dùng thư mục chứa main.py
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_internal_path(*sub_paths):
    """Lấy đường dẫn đến internal file/folder"""
    base_path = get_base_path()
    
    # Khi chạy script, luôn thêm _internal
    # Khi build, files đã được copy ra ngoài _internal theo main.spec
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(base_path, *sub_paths)
    else:
        return os.path.join(base_path, '_internal', *sub_paths)

class TokenManager:
    """
    Quản lý token pool với tối đa 5 token hoạt động cùng lúc
    """
    def __init__(self, max_active_tokens=5):
        self.max_active_tokens = max_active_tokens
        self.active_tokens = set()
        self.token_queue = queue.Queue()
        self.lock = threading.Lock()
        self.waiting_tokens = []  # Danh sách token đang chờ
        
    def acquire_token(self, token_data):
        """Lấy token để sử dụng, chờ nếu đã đủ 3 token"""
        username = token_data['username']
        
        with self.lock:
            # Nếu đã đủ 3 token, thêm vào hàng chờ
            if len(self.active_tokens) >= self.max_active_tokens:
                if username not in [t['username'] for t in self.waiting_tokens]:
                    self.waiting_tokens.append(token_data)
                    print(f"⏳ Token {username} đang chờ (hàng chờ: {len(self.waiting_tokens)}, đang dùng: {len(self.active_tokens)}/{self.max_active_tokens})")
                
                # Chờ cho đến khi có slot trống
                while len(self.active_tokens) >= self.max_active_tokens:
                    self.lock.release()
                    time.sleep(0.5)  # Chờ ngắn hơn để phản hồi nhanh hơn
                    self.lock.acquire()
            
            # Thêm token vào danh sách đang hoạt động
            self.active_tokens.add(username)
            
            # Xóa khỏi hàng chờ nếu có
            self.waiting_tokens = [t for t in self.waiting_tokens if t['username'] != username]
            
            print(f"🔑 Token {username} đã được kích hoạt (đang dùng: {len(self.active_tokens)}/{self.max_active_tokens}, hàng chờ: {len(self.waiting_tokens)})")
            return token_data
    
    def release_token(self, token_data):
        """Giải phóng token sau khi sử dụng xong"""
        username = token_data['username']
        
        with self.lock:
            if username in self.active_tokens:
                self.active_tokens.remove(username)
                print(f"🔓 Token {username} đã được giải phóng (đang dùng: {len(self.active_tokens)}/{self.max_active_tokens}, hàng chờ: {len(self.waiting_tokens)})")
    
    def get_status(self):
        """Lấy trạng thái hiện tại"""
        with self.lock:
            return {
                'active_count': len(self.active_tokens),
                'max_count': self.max_active_tokens,
                'active_tokens': list(self.active_tokens),
                'waiting_count': len(self.waiting_tokens),
                'waiting_tokens': [t['username'] for t in self.waiting_tokens]
            }
    
    def is_available(self):
        """Kiểm tra xem có slot trống không"""
        with self.lock:
            return len(self.active_tokens) < self.max_active_tokens

def process_user_posts_with_token_manager(token_manager, token_data, user_id, since_year, until_year, thread_id):
    """
    Xử lý lấy bài viết và đếm cho một user ID với quản lý token
    """
    # Lấy token từ token manager
    acquired_token = token_manager.acquire_token(token_data)
    
    try:
        result = process_user_posts(
            access_token=acquired_token['token'],
            cookies_dict=acquired_token['cookies_dict'],
            user_id=user_id,
            since_year=since_year,
            until_year=until_year,
            thread_id=thread_id
        )
        return result
    finally:
        # Luôn giải phóng token sau khi sử dụng xong
        token_manager.release_token(acquired_token)

def process_user_posts(access_token, cookies_dict, user_id, since_year, until_year, thread_id):
    """
    Xử lý lấy bài viết và đếm cho một user ID cụ thể
    Trả về dict: {user_id: {year: count}}
    """
    print(f"[Thread {thread_id}] Bat dau xu ly user ID: {user_id}")
    
    try:
        # Lấy bài viết của user
        posts_data = get_user_posts(
            access_token=access_token,
            user_id=user_id,
            cookies_dict=cookies_dict,
            since_year=since_year,
            until_year=until_year
        )
        
        # Kiểm tra nếu là locked profile
        if posts_data == "locked_profile":
            print(f"[Thread {thread_id}] User {user_id} la locked profile")
            locked_result = {
                "status": "locked",
                "data": {}
            }
            for year in range(since_year, until_year + 1):
                locked_result["data"][str(year)] = "locked profile"
            return {user_id: locked_result}
        
        if not posts_data:
            print(f"[Thread {thread_id}] Khong lay duoc bai viet cho user {user_id}")
            # Trả về tất cả năm với giá trị "0"
            empty_result = {
                "status": "normal",
                "data": {}
            }
            for year in range(since_year, until_year + 1):
                empty_result["data"][str(year)] = "0"
            return {user_id: empty_result}
        
        # Đếm bài viết theo năm
        count_result = get_posts_count_json(posts_data)
        
        # Đảm bảo tất cả năm từ since_year đến until_year đều có trong kết quả
        final_result = {
            "status": "normal",
            "data": {}
        }
        for year in range(since_year, until_year + 1):
            final_result["data"][str(year)] = count_result.get(str(year), "0")
        
        print(f"[Thread {thread_id}] User {user_id}: {final_result}")
        return {user_id: final_result}
            
    except Exception as e:
        error_msg = str(e)
        print(f"[Thread {thread_id}] Loi khi xu ly user {user_id}: {e}")
        
        # Kiểm tra nếu là lỗi locked profile
        if "does not exist" in error_msg or "missing permissions" in error_msg or "cannot be loaded" in error_msg:
            print(f"[Thread {thread_id}] User {user_id} co the la locked profile")
            locked_result = {
                "status": "locked",
                "data": {}
            }
            for year in range(since_year, until_year + 1):
                locked_result["data"][str(year)] = "locked profile"
            return {user_id: locked_result}
        else:
            # Lỗi khác, trả về "0"
            error_result = {
                "status": "normal",
                "data": {}
            }
            for year in range(since_year, until_year + 1):
                error_result["data"][str(year)] = "0"
            return {user_id: error_result}

def load_user_ids(file_path=None):
    """
    Đọc danh sách user IDs từ file
    """
    if file_path is None:
        file_path = get_internal_path('data', 'IDs.txt')
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            ids = [line.strip() for line in f if line.strip()]
        print(f"Da doc duoc {len(ids)} user IDs tu {file_path}")
        return ids
    except FileNotFoundError:
        print(f"Khong tim thay file {file_path}")
        return []
    except Exception as e:
        print(f"Loi khi doc file {file_path}: {e}")
        return []

def parse_cookies_tokens_input(cookies_tokens_text):
    """
    Parse input từ cookies_tokens dạng id|pass|cookies|token
    Trả về list các dict: [{"user_id": ..., "username": ..., "cookies_dict": ..., "token": ...}]
    """
    parsed_data = []
    
    lines = cookies_tokens_text.strip().split('\n')
    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue
            
        parts = line.split('|')
        if len(parts) >= 4:
            user_id = parts[0].strip()
            username = parts[1].strip()
            cookies_string = parts[2].strip()
            token = parts[3].strip()
            
            # Kiểm tra token hợp lệ
            if token.startswith('EAAG'):
                # Parse cookies qua utils/parse_cookies.py
                print(f"🔄 Đang parse cookies cho user {user_id}...")
                cookies_dict = parse_single_cookie_string(cookies_string)
                
                if cookies_dict:
                    parsed_data.append({
                        "user_id": user_id,
                        "username": username,
                        "cookies_dict": cookies_dict,  # Đã được parse thành dict
                        "cookies_string": cookies_string,  # Giữ nguyên string để debug
                        "token": token
                    })
                    print(f"✅ Parsed line {i+1}: {username} ({user_id}) - {len(cookies_dict)} cookies")
                else:
                    print(f"❌ Không thể parse cookies cho user {user_id}")
            else:
                print(f"⚠️ Token không hợp lệ ở line {i+1}: {token[:20]}...")
        else:
            print(f"⚠️ Format không đúng ở line {i+1}: {line}")
    
    print(f"📊 Tổng cộng parse được {len(parsed_data)} cookies/token hợp lệ")
    return parsed_data

def split_ids_into_chunks(ids, num_threads=3):
    """
    Chia danh sách IDs thành các chunk cho 3 luồng
    """
    chunk_size = len(ids) // num_threads
    chunks = []
    
    for i in range(num_threads):
        start = i * chunk_size
        if i == num_threads - 1:  # Chunk cuối lấy hết phần còn lại
            end = len(ids)
        else:
            end = (i + 1) * chunk_size
        
        chunks.append(ids[start:end])
    
    return chunks

def process_chunk_with_cookies_token(cookies_token_data, user_ids, since_year, until_year, thread_id, progress_callback=None, total_user_ids=None, token_manager=None):
    """
    Xử lý một chunk của user IDs với cookies và token riêng biệt
    """
    access_token = cookies_token_data["token"]
    cookies_dict = cookies_token_data["cookies_dict"]  # Đã được parse sẵn
    username = cookies_token_data["username"]
    
    print(f"[Thread {thread_id}] Bắt đầu xử lý {len(user_ids)} user IDs với token của {username}")
    print(f"[Thread {thread_id}] Sử dụng {len(cookies_dict)} cookies đã parse cho {username}")
    results = {}
    
    # Import global counter để track progress
    import threading
    if not hasattr(process_chunk_with_cookies_token, 'processed_count'):
        process_chunk_with_cookies_token.processed_count = 0
        process_chunk_with_cookies_token.lock = threading.Lock()
    
    for i, user_id in enumerate(user_ids):
        # Kiểm tra hủy trước khi xử lý mỗi user ID
        # Lưu ý: cancel_check được truyền qua progress_callback từ get_count_year_parallel_with_cookies_tokens
        # Chúng ta có thể kiểm tra thông qua một biến global hoặc tham số
        
        # Sử dụng token manager nếu có
        if token_manager:
            result = process_user_posts_with_token_manager(
                token_manager=token_manager,
                token_data=cookies_token_data,
                user_id=user_id,
                since_year=since_year,
                until_year=until_year,
                thread_id=thread_id
            )
        else:
            # Fallback về cách cũ nếu không có token manager
            result = process_user_posts(
                access_token=access_token,
                cookies_dict=cookies_dict,
                user_id=user_id,
                since_year=since_year,
                until_year=until_year,
                thread_id=thread_id
            )
        
        results.update(result)
        
        # Cập nhật counter và gọi progress callback realtime
        # Chỉ tăng counter khi xử lý xong 1 ID thành công
        with process_chunk_with_cookies_token.lock:
            process_chunk_with_cookies_token.processed_count += 1
            current_processed = process_chunk_with_cookies_token.processed_count
        
        # Gọi progress callback realtime cho mỗi ID đã xử lý xong
        if progress_callback and total_user_ids:
            progress_callback(current_processed, total_user_ids)
            print(f"📊 Tiến độ: {current_processed}/{total_user_ids} ({current_processed/total_user_ids*100:.1f}%)")
        
        # Nghỉ lâu hơn để tránh bị ban
        time.sleep(2.0)
    
    print(f"[Thread {thread_id}] Hoàn thành xử lý {len(user_ids)} user IDs với token của {username}")
    return results

def process_chunk(access_token, cookies_dict, user_ids, since_year, until_year, thread_id, progress_callback=None):
    """
    Xử lý một chunk của user IDs (hàm cũ để tương thích)
    """
    print(f"[Thread {thread_id}] Bat dau xu ly {len(user_ids)} user IDs")
    results = {}
    
    for i, user_id in enumerate(user_ids):
        result = process_user_posts(
            access_token=access_token,
            cookies_dict=cookies_dict,
            user_id=user_id,
            since_year=since_year,
            until_year=until_year,
            thread_id=thread_id
        )
        results.update(result)
        
        # Gọi progress callback nếu có (chỉ gọi mỗi 5 lần để tránh repaint recursive)
        if progress_callback and (i + 1) % 5 == 0:
            progress_callback(i + 1, len(user_ids))
        
        # Nghỉ lâu hơn để tránh bị ban
        time.sleep(2.0)
    
    print(f"[Thread {thread_id}] Hoan thanh xu ly {len(user_ids)} user IDs")
    return results

def get_count_year_parallel_with_cookies_tokens(cookies_tokens_list, since_year, until_year, max_threads_per_token=2, progress_callback=None, cancel_check=None):
    """
    Hàm chính để lấy và đếm bài viết của nhiều user song song với danh sách cookies/token
    
    Logic mới:
    - Nếu số ID < 6: Tạo số luồng = số ID, mỗi luồng 1 ID
    - Nếu 6 <= số ID < 2*số_token: Tạo số luồng = số ID, phân bố 2 luồng/token
    - Nếu số ID >= 2*số_token: Chia ID cho 2*số_token luồng
    
    Args:
        cookies_tokens_list: List các dict chứa cookies và token
        since_year: Năm bắt đầu
        until_year: Năm kết thúc
        max_threads_per_token: Số luồng tối đa cho mỗi token (mặc định 2)
        progress_callback: Hàm callback để cập nhật progress (current, total)
        cancel_check: Hàm callback để kiểm tra hủy
    
    Returns:
        dict: {user_id: {year: count}}
    """
    print(f"🚀 Bắt đầu xử lý song song với {len(cookies_tokens_list)} cookies/token")
    print(f"📅 Năm: {since_year} - {until_year}")
    print(f"🔑 Quản lý tối đa 3 token cùng lúc")
    
    # Kiểm tra hủy ngay từ đầu
    if cancel_check and cancel_check():
        print("🛑 Đã bị hủy ngay từ đầu")
        return {}
    
    # 1. Load user IDs
    user_ids = load_user_ids()
    if not user_ids:
        print("❌ Không có user ID nào để xử lý")
        return {}
    
    # Kiểm tra hủy sau khi load user IDs
    if cancel_check and cancel_check():
        print("🛑 Đã bị hủy sau khi load user IDs")
        return {}
    
    print(f"📋 Tổng cộng {len(user_ids)} user IDs cần xử lý")
    
    # 2. Tạo TokenManager để quản lý tối đa 3 token
    token_manager = TokenManager(max_active_tokens=3)
    
    # 3. Tính toán số luồng theo logic mới
    num_tokens = len(cookies_tokens_list)
    num_ids = len(user_ids)
    max_threads_per_token = 2
    max_possible_threads = num_tokens * max_threads_per_token  # Tối đa 6 luồng với 3 token
    
    if num_ids < 6:
        # Trường hợp 1: Số ID < 6 → Tạo số luồng = số ID, mỗi luồng 1 ID
        total_threads = num_ids
        chunk_size = 1
        print(f"📊 Trường hợp 1: {num_ids} ID < 6 → Tạo {total_threads} luồng (1 ID/luồng)")
        
    elif num_ids < 2 * num_tokens:
        # Trường hợp 2: 6 <= số ID < 2*số_token → Tạo số luồng = số ID, phân bố 2 luồng/token
        total_threads = num_ids
        chunk_size = 1
        print(f"📊 Trường hợp 2: {num_ids} ID < {2 * num_tokens} → Tạo {total_threads} luồng (1 ID/luồng, phân bố 2 luồng/token)")
        
    else:
        # Trường hợp 3: Số ID >= 2*số_token → Chia ID cho 2*số_token luồng (tối đa 6 luồng)
        total_threads = min(num_ids, max_possible_threads)
        chunk_size = max(1, num_ids // total_threads)
        print(f"📊 Trường hợp 3: {num_ids} ID >= {2 * num_tokens} → Tạo {total_threads} luồng ({chunk_size} ID/luồng)")
    
    # 4. Chia user IDs thành chunks theo logic mới
    all_user_chunks = []
    for i in range(0, num_ids, chunk_size):
        chunk = user_ids[i:i + chunk_size]
        all_user_chunks.append(chunk)
    
    print(f"📦 Chia {num_ids} ID thành {len(all_user_chunks)} chunks ({chunk_size} ID/chunk)")
    
    # In thông tin chi tiết về các chunks
    for i, chunk in enumerate(all_user_chunks):
        print(f"  Chunk {i+1}: {len(chunk)} IDs")
    
    # Reset global counter - đảm bảo bắt đầu từ 0
    import threading
    if not hasattr(process_chunk_with_cookies_token, 'processed_count'):
        process_chunk_with_cookies_token.processed_count = 0
        process_chunk_with_cookies_token.lock = threading.Lock()
    else:
        with process_chunk_with_cookies_token.lock:
            process_chunk_with_cookies_token.processed_count = 0
    
    print(f"🔄 Reset tiến độ về 0 - sẵn sàng xử lý {num_ids} ID")
    
    # 5. Xử lý song song với ThreadPoolExecutor và TokenManager
    all_results = {}
    completed_tasks = 0
    total_tasks = len(all_user_chunks)
    
    with ThreadPoolExecutor(max_workers=total_threads) as executor:
        # Submit tasks - mỗi chunk 1 thread
        future_to_info = {}
        
        for i, chunk in enumerate(all_user_chunks):
            # Chọn token theo round-robin để phân bố đều
            token_idx = i % num_tokens
            cookies_token_data = cookies_tokens_list[token_idx]
            username = cookies_token_data["username"]
            
            # Mỗi chunk được xử lý bởi 1 thread riêng
            thread_id = f"Thread_{i+1}_{username}"
            future = executor.submit(
                process_chunk_with_cookies_token,
                cookies_token_data,
                chunk,  # Chunk chứa user IDs
                since_year,
                until_year,
                thread_id,
                progress_callback,
                num_ids,  # Truyền tổng số user IDs
                token_manager  # Truyền token manager
            )
            future_to_info[future] = {
                "username": username,
                "chunk": chunk,
                "thread_id": thread_id
            }
            print(f"  📦 Chunk {i+1} ({len(chunk)} IDs) → {thread_id} (token: {username})")
        
        # Collect results
        for future in as_completed(future_to_info):
            # Kiểm tra hủy trước khi xử lý mỗi kết quả
            if cancel_check and cancel_check():
                print("🛑 Đã bị hủy trong quá trình xử lý, dừng tất cả threads...")
                # Hủy tất cả futures còn lại
                for f in future_to_info:
                    f.cancel()
                break
            
            info = future_to_info[future]
            thread_id = info["thread_id"]
            username = info["username"]
            
            try:
                result = future.result()
                all_results.update(result)
                completed_tasks += 1
                
                # Hiển thị trạng thái token manager
                status = token_manager.get_status()
                chunk = info.get("chunk", [])
                print(f"✅ [{thread_id}] Hoàn thành chunk ({len(chunk)} user IDs)")
                print(f"🔑 Token status: {status['active_count']}/{status['max_count']} đang dùng, {status['waiting_count']} đang chờ")
                
                # Gọi progress callback
                if progress_callback:
                    progress_callback(completed_tasks, total_tasks)
                    
            except Exception as e:
                print(f"❌ [{thread_id}] Lỗi khi xử lý: {e}")
                completed_tasks += 1
    
    print(f"🎉 Tổng cộng xử lý được {len(all_results)} user IDs")
    
    # Gộp kết quả từ các luồng thành 1 kết quả tổng
    merged_results = merge_results_from_threads(all_results, since_year, until_year)
    
    # Lưu kết quả tổng ra file
    if merged_results:
        save_merged_results_to_file(merged_results, since_year, until_year)
    
    # Báo hiệu hoàn thành 100% cho progress dialog
    if progress_callback:
        progress_callback(total_tasks, total_tasks)
        print(f"✅ Đã báo hiệu hoàn thành 100% cho progress dialog")
    
    return merged_results

def get_count_year_parallel(access_token, cookies_string, since_year, until_year, max_threads=5, progress_callback=None):
    """
    Hàm cũ để tương thích ngược - sử dụng 1 token duy nhất
    """
    print(f"⚠️ Sử dụng hàm cũ với 1 token duy nhất")
    print(f"Bat dau xu ly song song voi {max_threads} luong")
    print(f"Nam: {since_year} - {until_year}")
    
    # 1. Parse cookies
    try:
        cookies_dict = parse_single_cookie_string(cookies_string)
        print(f"Da parse {len(cookies_dict)} cookies")
    except Exception as e:
        print(f"Loi parse cookies: {e}")
        return {}
    
    # 2. Load user IDs
    user_ids = load_user_ids()
    if not user_ids:
        print("Khong co user ID nao de xu ly")
        return {}
    
    # 3. Chia user IDs thành chunks
    chunks = split_ids_into_chunks(user_ids, max_threads)
    print(f"Chia thanh {len(chunks)} chunks:")
    for i, chunk in enumerate(chunks):
        print(f"  Chunk {i+1}: {len(chunk)} user IDs")
    
    # 4. Xử lý song song với ThreadPoolExecutor
    all_results = {}
    
    with ThreadPoolExecutor(max_workers=max_threads) as executor:
        # Submit tasks
        future_to_thread = {}
        for i, chunk in enumerate(chunks):
            if chunk:  # Chỉ submit nếu chunk không rỗng
                future = executor.submit(
                    process_chunk,
                    access_token,
                    cookies_dict,
                    chunk,
                    since_year,
                    until_year,
                    i + 1,
                    progress_callback
                )
                future_to_thread[future] = i + 1
        
        # Collect results
        completed_count = 0
        total_chunks = len(future_to_thread)
        
        for future in as_completed(future_to_thread):
            thread_id = future_to_thread[future]
            try:
                result = future.result()
                all_results.update(result)
                completed_count += 1
                print(f"[Thread {thread_id}] Da hoan thanh va merge ket qua")
                
                # Gọi progress callback mỗi lần hoàn thành
                if progress_callback:
                    progress_callback(completed_count, total_chunks)
                    
            except Exception as e:
                print(f"[Thread {thread_id}] Loi khi xu ly: {e}")
                completed_count += 1
                
                # Vẫn gọi progress callback ngay cả khi có lỗi
                if progress_callback:
                    progress_callback(completed_count, total_chunks)
        
        # Gọi progress callback cuối cùng để đảm bảo 100%
        if progress_callback:
            progress_callback(total_chunks, total_chunks)
    
    print(f"Tong cong xu ly duoc {len(all_results)} user IDs")
    return all_results

def merge_results_from_threads(results):
    """
    Gộp kết quả từ các luồng thành 1 kết quả tổng
    Args:
        results: Dict chứa kết quả từ các luồng
    Returns:
        Dict kết quả đã được gộp
    """
    try:
        print("🔄 Đang gộp kết quả từ các luồng...")
        
        # Tạo kết quả tổng
        merged_results = {}
        
        # Lấy tất cả năm từ tất cả kết quả
        all_years = set()
        for user_result in results.values():
            if user_result.get("status") == "normal":
                all_years.update(user_result.get("data", {}).keys())
        
        all_years = sorted(all_years)
        print(f"📅 Tìm thấy {len(all_years)} năm: {all_years}")
        
        # Gộp kết quả từng user
        for user_id, user_result in results.items():
            merged_user_result = {
                "status": user_result.get("status", "unknown"),
                "data": {}
            }
            
            if user_result.get("status") == "normal":
                # Copy dữ liệu năm từ kết quả gốc
                year_data = user_result.get("data", {})
                for year in all_years:
                    merged_user_result["data"][str(year)] = year_data.get(str(year), "0")
            else:
                # Nếu không phải normal, điền "0" cho tất cả năm
                for year in all_years:
                    merged_user_result["data"][str(year)] = "0"
            
            merged_results[user_id] = merged_user_result
        
        print(f"✅ Đã gộp kết quả cho {len(merged_results)} user")
        return merged_results
        
    except Exception as e:
        print(f"❌ Lỗi khi gộp kết quả: {e}")
        import traceback
        traceback.print_exc()
        return results  # Trả về kết quả gốc nếu có lỗi

def save_merged_results_to_file(merged_results, since_year, until_year):
    """
    Lưu kết quả tổng đã gộp ra file result
    """
    try:
        # Tạo thư mục temp nếu chưa có
        temp_dir = get_internal_path('temp')
        os.makedirs(temp_dir, exist_ok=True)
        
        # Tạo tên file với timestamp
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = get_internal_path('temp', f"merged_results_{since_year}_{until_year}_{timestamp}.json")
        
        # Lưu kết quả đã gộp
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(merged_results, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Đã lưu kết quả tổng vào {output_file}")
        print(f"📊 Tổng số user IDs: {len(merged_results)}")
        
        # Cũng lưu vào file mặc định để tương thích
        default_file = get_internal_path('temp', 'results_count_by_year.json')
        with open(default_file, "w", encoding="utf-8") as f:
            json.dump(merged_results, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Đã lưu kết quả vào file mặc định: {default_file}")
        return True
        
    except Exception as e:
        print(f"❌ Lỗi khi lưu kết quả tổng: {e}")
        import traceback
        traceback.print_exc()
        return False

def save_results_to_json(results, output_file=None):
    """
    Lưu kết quả ra file JSON với định dạng {id: {năm: count}}
    """
    try:
        if output_file is None:
            output_file = get_internal_path('temp', 'results_count_by_year.json')
        
        # Tạo thư mục temp nếu chưa có
        temp_dir = get_internal_path('temp')
        os.makedirs(temp_dir, exist_ok=True)
        
        # Chuyển đổi kết quả sang định dạng mới: {id: {năm: count}}
        formatted_results = {}
        for user_id, year_data in results.items():
            formatted_results[user_id] = year_data
        
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(formatted_results, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Đã lưu kết quả vào {output_file}")
        print(f"📊 Tổng số user IDs: {len(formatted_results)}")
        return True
    except Exception as e:
        print(f"❌ Lỗi khi lưu file: {e}")
        return False

def load_results_from_json(input_file=None):
    """
    Đọc kết quả từ file JSON
    """
    try:
        if input_file is None:
            input_file = get_internal_path('temp', 'results_count_by_year.json')
        
        if not os.path.exists(input_file):
            print(f"❌ File {input_file} không tồn tại")
            return {}
        
        with open(input_file, "r", encoding="utf-8") as f:
            results = json.load(f)
        
        print(f"✅ Đã đọc kết quả từ {input_file}")
        print(f"📊 Tổng số user IDs: {len(results)}")
        return results
    except Exception as e:
        print(f"❌ Lỗi khi đọc file: {e}")
        return {}

def main():
    """
    Hàm main để test với logic mới
    """
    print("=== BATCH PROCESSING USER POSTS (NEW LOGIC) ===")
    
    # Demo input từ cookies_tokens
    demo_cookies_tokens = """100023794682207|zihad123|ps_l=1; fr=0mlTqnYPTIckeA8pq.AWdDSfRAjOIMvbEGjuo_Ptazm5HGeHQz9RH1_mVhk35LfDX0qJE.Bo_Rm7..AAA.0.0.Bo_kRz.AWf_XKLcrAGzOJ5vNr2ka0RvtSQ; c_user=100023794682207; fbl_st=101724841%3BT%3A29356961; wl_cbv=v2%3Bclient_version%3A2964%3Btimestamp%3A1761417706; vpd=v1%3B694x392x2.75; ps_n=1; datr=uxn9aKCnNR6cy8Z2JzU2avxj; pas=100023794682207%3A1Iepj5VuZk; xs=10%3ANbPM91_MXZvsXA%3A2%3A1761417691%3A-1%3A-1; wd=393x851; sb=vhn9aKfFeNp3DTc8ocKkD5OG; m_pixel_ratio=2.75; locale=fr_FR|EAAGNO4a7r2wBP0X7HfNJC2xCx3T4ph2pccpHIVCIRTGqILyvYH16deYViR4ZAzHOSGGd6BGZAT8Gc5oW9ZBo9Dvdt1ym3cpJSZCH3KlmavDfF7D9PtWz6bSelDMSqeT3IC28puUZBYQlGtyHCZC9niTmAJ6HZAAxkwePZB9dqM1Ko3bpmDQjZBlYLLjkCIPofm1RuVAZDZD
100067042473928|zihad123|wd=929x925; presence=C%7B%22t3%22%3A%5B%5D%2C%22utc3%22%3A1761493932772%2C%22v%22%3A1%7D; ps_l=1; fr=0ZxUZ8fRVtTG2AU5d.AWfU3NaWTauKTMAEuIr-HLyJrir-ptdgmAGD_ZJbAWzhnXbzyG0.Bo_Rlj..AAA.0.0.Bo_kRz.AWfv93wL--mP2B-2QVVipARAwxA; c_user=100067042473928; fbl_st=100634238%3BT%3A29356960; wl_cbv=v2%3Bclient_version%3A2964%3Btimestamp%3A1761417612; vpd=v1%3B694x392x2.75; ps_n=1; datr=Yhn9aCpd2hZNWe9rJXxN1ERa; pas=100067042473928%3A52s4ATm5Cy; xs=50%3Aipfu1zAb5Ix4Jg%3A2%3A1761417596%3A-1%3A-1; sb=ZRn9aDn5S2SRbJ3hlLs2lKyg; m_pixel_ratio=2.75; locale=fr_FR|EAAGNO4a7r2wBPycmpP0SxDaQaXrTpTupSZBKDkZCz3tUVBwG3fN2bpJbD0q0pJ5kvORJYC7GDy73njBNgOCFHDA08DqBBnBUJY6aaSyt8DFjlVaYOjkI1DyfKrT6w9NBTugsHG6XvQSfeSpZA9FForI0RN5Km2Q1lZC3v4S5dzpLNlfjLd7XZBeQQwoXJ0AmbowZDZD"""
    
    # Parse cookies_tokens
    cookies_tokens_list = parse_cookies_tokens_input(demo_cookies_tokens)
    
    if not cookies_tokens_list:
        print("❌ Không có cookies/token hợp lệ để xử lý")
        return
    
    # Thực hiện xử lý song song với logic mới
    results = get_count_year_parallel_with_cookies_tokens(
        cookies_tokens_list=cookies_tokens_list,
        since_year=2020,
        until_year=2025,
        max_threads_per_token=2
    )
    
    if results:
        # Lưu kết quả
        save_results_to_json(results)
        
        # Hiển thị tóm tắt
        print("\n=== TOM TAT KET QUA ===")
        total_users = len(results)
        print(f"Tong so user da xu ly: {total_users}")
        
        # Đếm tổng bài viết theo năm
        year_totals = {}
        for user_id, user_result in results.items():
            if user_result.get("status") == "normal":
                year_data = user_result.get("data", {})
                for year, count_str in year_data.items():
                    try:
                        count = int(count_str) if count_str != "locked profile" else 0
                        year_totals[year] = year_totals.get(year, 0) + count
                    except (ValueError, TypeError):
                        # Bỏ qua nếu không thể chuyển đổi thành số
                        pass
        
        print("Tong bai viet theo nam:")
        for year in sorted(year_totals.keys()):
            print(f"  {year}: {year_totals[year]} bai viet")
        
        print(f"Tong cong: {sum(year_totals.values())} bai viet")
    else:
        print("Khong co ket qua nao")

def main_old():
    """
    Hàm main cũ để test với 1 token
    """
    print("=== BATCH PROCESSING USER POSTS (OLD LOGIC) ===")
    
    # Load config
    try:
        config_file = get_internal_path('data', 'config.json')
        with open(config_file, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        access_token = config.get("token")
        cookies_string = config.get("cookies")
        
        if not access_token:
            print("Khong tim thay token trong config")
            return
        
        if not cookies_string:
            print("Khong tim thay cookies trong config")
            return
            
        print("Da load config thanh cong")
        
    except Exception as e:
        print(f"Loi khi load config: {e}")
        return
    
    # Thực hiện xử lý song song
    results = get_count_year_parallel(
        access_token=access_token,
        cookies_string=cookies_string,
        since_year=2020,
        until_year=2025,
        max_threads=5
    )
    
    if results:
        # Lưu kết quả
        save_results_to_json(results)
        
        # Hiển thị tóm tắt
        print("\n=== TOM TAT KET QUA ===")
        total_users = len(results)
        print(f"Tong so user da xu ly: {total_users}")
        
        # Đếm tổng bài viết theo năm
        year_totals = {}
        for user_id, user_result in results.items():
            if user_result.get("status") == "normal":
                year_data = user_result.get("data", {})
                for year, count_str in year_data.items():
                    try:
                        count = int(count_str) if count_str != "locked profile" else 0
                        year_totals[year] = year_totals.get(year, 0) + count
                    except (ValueError, TypeError):
                        # Bỏ qua nếu không thể chuyển đổi thành số
                        pass
        
        print("Tong bai viet theo nam:")
        for year in sorted(year_totals.keys()):
            print(f"  {year}: {year_totals[year]} bai viet")
        
        print(f"Tong cong: {sum(year_totals.values())} bai viet")
    else:
        print("Khong co ket qua nao")

def create_enhanced_progress_callback(original_callback, token_manager, cancel_check=None):
    """
    Tạo progress callback nâng cao với thông tin token status và hỗ trợ hủy
    """
    def enhanced_callback(current, total):
        # Kiểm tra hủy trước khi xử lý
        if cancel_check and cancel_check():
            print("🛑 Đã bị hủy trong progress callback")
            return
        
        if original_callback:
            # Gọi callback gốc
            original_callback(current, total)
        
        # Thêm thông tin token status
        if token_manager:
            status = token_manager.get_status()
            print(f"📊 Progress: {current}/{total} | Tokens: {status['active_count']}/{status['max_count']} active, {status['waiting_count']} waiting")
    
    return enhanced_callback

def process_count_year_from_ui(cookies_tokens_text, user_ids_text, since_year, until_year, progress_callback=None, cancel_check=None):
    """
    Hàm để gọi từ UI chính
    
    Args:
        cookies_tokens_text: Text từ cookies_tokens text area
        user_ids_text: Text từ user_ids text area (mỗi ID một dòng)
        since_year: Năm bắt đầu
        until_year: Năm kết thúc
        progress_callback: Hàm callback để cập nhật progress
        cancel_check: Hàm callback để kiểm tra hủy
    
    Returns:
        dict: Kết quả xử lý
    """
    print("🚀 Bắt đầu xử lý từ UI")
    
    # Kiểm tra hủy ngay từ đầu
    if cancel_check and cancel_check():
        print("🛑 Đã bị hủy ngay từ đầu")
        return {}
    
    # Parse cookies_tokens
    cookies_tokens_list = parse_cookies_tokens_input(cookies_tokens_text)
    
    if not cookies_tokens_list:
        print("❌ Không có cookies/token hợp lệ để xử lý")
        return {}
    
    # Kiểm tra hủy sau khi parse
    if cancel_check and cancel_check():
        print("🛑 Đã bị hủy sau khi parse cookies")
        return {}
    
    # Lưu danh sách IDs từ UI vào file data/IDs.txt
    if user_ids_text.strip():
        try:
            ids_file = get_internal_path('data', 'IDs.txt')
            with open(ids_file, "w", encoding="utf-8") as f:
                f.write(user_ids_text.strip())
            print(f"✅ Đã lưu danh sách IDs vào data/IDs.txt")
        except Exception as e:
            print(f"❌ Lỗi khi lưu file IDs.txt: {e}")
            return {}
    
    # Kiểm tra hủy sau khi lưu file
    if cancel_check and cancel_check():
        print("🛑 Đã bị hủy sau khi lưu file IDs")
        return {}
    
    print(f"🔑 Tổng cộng {len(cookies_tokens_list)} cookies/token từ UI")
    
    # Thực hiện xử lý song song với logic gộp kết quả
    results = get_count_year_parallel_with_cookies_tokens(
        cookies_tokens_list=cookies_tokens_list,
        since_year=since_year,
        until_year=until_year,
        max_threads_per_token=2,
        progress_callback=progress_callback,
        cancel_check=cancel_check
    )
    
    # Kiểm tra hủy sau khi xử lý
    if cancel_check and cancel_check():
        print("🛑 Đã bị hủy sau khi xử lý")
        return {}
    
    # Kết quả đã được gộp và lưu trong hàm get_count_year_parallel_with_cookies_tokens
    print(f"✅ Đã xử lý xong {len(results)} user IDs với kết quả đã gộp")
    
    # Progress callback đã được gọi trong get_count_year_parallel_with_cookies_tokens
    # Không cần gọi thêm ở đây
    
    return results

def merge_results_from_threads(results, since_year, until_year):
    """
    Gộp kết quả từ các luồng thành 1 kết quả tổng
    Args:
        results: Dict chứa kết quả từ các luồng
        since_year: Năm bắt đầu
        until_year: Năm kết thúc
    Returns:
        Dict kết quả đã được gộp
    """
    try:
        print("🔄 Đang gộp kết quả từ các luồng...")
        
        # Tạo kết quả tổng
        merged_results = {}
        
        # Lấy tất cả năm từ tất cả kết quả
        all_years = set()
        for user_result in results.values():
            if user_result.get("status") == "normal":
                all_years.update(user_result.get("data", {}).keys())
        
        # Đảm bảo có đủ tất cả năm từ since_year đến until_year
        for year in range(since_year, until_year + 1):
            all_years.add(str(year))
        
        all_years = sorted(all_years)
        print(f"📅 Tìm thấy {len(all_years)} năm: {all_years}")
        
        # Gộp kết quả từng user
        for user_id, user_result in results.items():
            merged_user_result = {
                "status": user_result.get("status", "unknown"),
                "data": {}
            }
            
            if user_result.get("status") == "normal":
                # Copy dữ liệu năm từ kết quả gốc
                year_data = user_result.get("data", {})
                for year in all_years:
                    merged_user_result["data"][str(year)] = year_data.get(str(year), "0")
            else:
                # Nếu không phải normal, điền "0" cho tất cả năm
                for year in all_years:
                    merged_user_result["data"][str(year)] = "0"
            
            merged_results[user_id] = merged_user_result
        
        print(f"✅ Đã gộp kết quả cho {len(merged_results)} user")
        return merged_results
        
    except Exception as e:
        print(f"❌ Lỗi khi gộp kết quả: {e}")
        import traceback
        traceback.print_exc()
        return results  # Trả về kết quả gốc nếu có lỗi

def save_merged_results_to_file(merged_results, since_year, until_year):
    """
    Lưu kết quả đã gộp ra file với tên có timestamp
    """
    try:
        import datetime
        
        # Tạo tên file với timestamp
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"_internal/temp/merged_results_{since_year}_{until_year}_{timestamp}.json"
        
        # Tạo thư mục temp nếu chưa có
        os.makedirs("_internal/temp", exist_ok=True)
        
        # Lưu kết quả
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(merged_results, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Đã lưu kết quả đã gộp vào {filename}")
        print(f"📊 Tổng số user IDs: {len(merged_results)}")
        
        # Cũng lưu vào file mặc định để main có thể đọc
        default_filename = "_internal/temp/results_count_by_year.json"
        with open(default_filename, "w", encoding="utf-8") as f:
            json.dump(merged_results, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Đã lưu kết quả vào file mặc định: {default_filename}")
        return True
        
    except Exception as e:
        print(f"❌ Lỗi khi lưu file kết quả đã gộp: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_token_manager():
    """
    Test function để kiểm tra TokenManager
    """
    print("=== TEST TOKEN MANAGER ===")
    
    # Tạo token manager với max 3 token
    token_manager = TokenManager(max_active_tokens=3)
    
    # Tạo một số token data giả
    test_tokens = [
        {"username": "user1", "token": "token1", "cookies_dict": {}},
        {"username": "user2", "token": "token2", "cookies_dict": {}},
        {"username": "user3", "token": "token3", "cookies_dict": {}},
        {"username": "user4", "token": "token4", "cookies_dict": {}},
        {"username": "user5", "token": "token5", "cookies_dict": {}},
    ]
    
    def simulate_token_usage(token_data, duration=2):
        """Simulate việc sử dụng token"""
        print(f"🔄 Bắt đầu sử dụng token {token_data['username']}")
        acquired = token_manager.acquire_token(token_data)
        time.sleep(duration)
        token_manager.release_token(acquired)
        print(f"✅ Hoàn thành sử dụng token {token_data['username']}")
    
    # Test với threading để simulate việc sử dụng đồng thời
    import threading
    
    threads = []
    for i, token_data in enumerate(test_tokens):
        thread = threading.Thread(target=simulate_token_usage, args=(token_data, 3))
        threads.append(thread)
        thread.start()
        time.sleep(0.5)  # Delay nhỏ giữa các thread
    
    # Chờ tất cả thread hoàn thành
    for thread in threads:
        thread.join()
    
    print("=== TEST HOÀN THÀNH ===")

def test_new_thread_logic():
    """
    Test function để minh họa logic phân bố luồng mới
    """
    print("=== TEST NEW THREAD LOGIC ===")
    
    # Tạo 3 tokens giả
    test_tokens = [
        {"username": "token1", "token": "EAAG...1", "cookies_dict": {}},
        {"username": "token2", "token": "EAAG...2", "cookies_dict": {}},
        {"username": "token3", "token": "EAAG...3", "cookies_dict": {}},
    ]
    
    # Test các trường hợp khác nhau
    test_cases = [
        {"ids": 5, "description": "5 IDs < 6"},
        {"ids": 8, "description": "8 IDs < 2*3=6 (sẽ dùng 8 luồng)"},
        {"ids": 10, "description": "10 IDs >= 2*3=6 (sẽ dùng 6 luồng)"},
        {"ids": 15, "description": "15 IDs >= 2*3=6 (sẽ dùng 6 luồng)"},
        {"ids": 20, "description": "20 IDs >= 2*3=6 (sẽ dùng 6 luồng)"},
    ]
    
    for case in test_cases:
        print(f"\n--- {case['description']} ---")
        num_tokens = len(test_tokens)
        num_ids = case['ids']
        max_threads_per_token = 2
        max_possible_threads = num_tokens * max_threads_per_token  # 6 luồng
        
        if num_ids < 6:
            # Trường hợp 1: Số ID < 6 → Tạo số luồng = số ID, mỗi luồng 1 ID
            total_threads = num_ids
            chunk_size = 1
            print(f"📊 Trường hợp 1: {num_ids} ID < 6 → Tạo {total_threads} luồng (1 ID/luồng)")
            
        elif num_ids < 2 * num_tokens:
            # Trường hợp 2: 6 <= số ID < 2*số_token → Tạo số luồng = số ID, phân bố 2 luồng/token
            total_threads = num_ids
            chunk_size = 1
            print(f"📊 Trường hợp 2: {num_ids} ID < {2 * num_tokens} → Tạo {total_threads} luồng (1 ID/luồng, phân bố 2 luồng/token)")
            
        else:
            # Trường hợp 3: Số ID >= 2*số_token → Chia ID cho 2*số_token luồng
            total_threads = min(num_ids, max_possible_threads)
            chunk_size = max(1, num_ids // total_threads)
            print(f"📊 Trường hợp 3: {num_ids} ID >= {2 * num_tokens} → Tạo {total_threads} luồng ({chunk_size} ID/luồng)")
        
        # Tạo danh sách ID giả
        user_ids = [f"user_{i+1}" for i in range(num_ids)]
        
        # Chia thành chunks
        all_user_chunks = []
        for i in range(0, num_ids, chunk_size):
            chunk = user_ids[i:i + chunk_size]
            all_user_chunks.append(chunk)
        
        print(f"📦 Chia {num_ids} ID thành {len(all_user_chunks)} chunks ({chunk_size} ID/chunk)")
        
        # Hiển thị phân bố token
        print("🔑 Phân bố token:")
        for i, chunk in enumerate(all_user_chunks):
            token_idx = i % num_tokens
            username = test_tokens[token_idx]["username"]
            print(f"  Chunk {i+1} ({len(chunk)} IDs) → {username}")
        
        # Tính toán số token được sử dụng
        used_tokens = set()
        for i in range(len(all_user_chunks)):
            token_idx = i % num_tokens
            used_tokens.add(test_tokens[token_idx]["username"])
        
        print(f"🎯 Số token được sử dụng: {len(used_tokens)}/{num_tokens} ({', '.join(used_tokens)})")
        print(f"🧵 Tổng số luồng: {total_threads}")
        print(f"📊 Hiệu suất: {total_threads/num_tokens:.1f} luồng/token")
    
    print("\n=== TEST HOÀN THÀNH ===")

if __name__ == "__main__":
    try:
        # Uncomment để test token manager
        # test_token_manager()
        
        # Uncomment để test logic mới
        test_new_thread_logic()
        
        # Uncomment để chạy main function
        # main()
    except KeyboardInterrupt:
        print("\nDung boi nguoi dung")
    except Exception as e:
        print(f"\nLoi khong mong muon: {e}")
