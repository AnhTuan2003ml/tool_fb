#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import threading
import time
import json
from datetime import datetime
from typing import Dict, List, Optional, Callable
import sys
import os

# Đảm bảo project root có trong sys.path
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_THIS_DIR)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from utils.get_user_posts import get_user_posts
from utils.post_cmt_and_reactor import post_comment_and_react
from utils.get_cookies import cookies_to_dict
from utils.dictionary import apply_dictionary


def get_base_path():
    """Lấy đường dẫn cơ sở cho internal files, hỗ trợ cả khi chạy script và khi build với PyInstaller"""
    if hasattr(sys, '_MEIPASS'):
        # Khi build với PyInstaller, sys._MEIPASS là thư mục tạm chứa files
        return sys._MEIPASS
    else:
        # Khi chạy script, dùng thư mục hiện tại
        return _PROJECT_ROOT


def is_driver_alive(driver):
    """
    Kiểm tra xem driver còn hoạt động không.
    
    Args:
        driver: Selenium WebDriver instance
        
    Returns:
        bool: True nếu driver còn hoạt động, False nếu không
    """
    try:
        # Thử lấy current_url để kiểm tra driver còn hoạt động không
        _ = driver.current_url
        return True
    except Exception:
        return False


def save_interaction_info(profile_id, user_id, interaction_id, post_id, comment_content, reaction_type, emoji_type, mode):
    """
    Lưu thông tin tương tác chi tiết vào file info.json
    
    Args:
        profile_id: ID của profile
        user_id: ID của user
        interaction_id: ID tương tác (từ id_reaction.txt)
        post_id: ID của bài viết được tương tác
        comment_content: Nội dung bình luận
        reaction_type: Loại reaction ('like', 'love', etc.)
        emoji_type: Loại emoji ('img', 'nhandan', 'gif')
        mode: Chế độ ('cmt_ai' hoặc 'cmt_tc')
    """
    import threading
    import platform
    
    # Global lock để tránh race condition giữa các threads
    if not hasattr(save_interaction_info, '_file_locks'):
        save_interaction_info._file_locks = {}
    
    try:
        # Tạo thư mục nếu chưa có (dùng user_id của profile)
        options_dir = os.path.join(get_base_path(), "_internal", "data", "options", user_id)
        if not os.path.exists(options_dir):
            os.makedirs(options_dir)
        
        info_file = os.path.join(options_dir, "info.json")
        
        # Tạo lock riêng cho từng file để tránh block các file khác
        file_key = info_file
        if file_key not in save_interaction_info._file_locks:
            save_interaction_info._file_locks[file_key] = threading.Lock()
        
        lock = save_interaction_info._file_locks[file_key]
        
        with lock:  # Thread-safe lock
            # Đọc dữ liệu hiện có nếu file đã tồn tại
            info_data = {}
            if os.path.exists(info_file):
                try:
                    with open(info_file, 'r', encoding='utf-8') as f:
                        info_data = json.load(f)
                except:
                    info_data = {}
            
            # Khởi tạo cấu trúc nếu chưa có
            if interaction_id not in info_data:
                info_data[interaction_id] = {
                    "mode": mode,
                    "posts": {}
                }
            
            # Lưu thông tin bài viết
            info_data[interaction_id]["posts"][post_id] = {
                "comment": comment_content,
                "reaction": reaction_type,
                "emoji": emoji_type,
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            
            # Ghi lại vào file
            with open(info_file, 'w', encoding='utf-8') as f:
                json.dump(info_data, f, ensure_ascii=False, indent=2)
            
            print(f"✅ Đã lưu thông tin tương tác cho post_id: {post_id} vào info.json")
        
    except Exception as e:
        print(f"❌ Lỗi khi lưu thông tin tương tác: {e}")


def process_profile_interactions(
    profile: Dict,
    user_ids: List[str],
    post_id_from: int,
    post_id_to: int,
    options: Dict,
    thread_id: int,
    stop_flag: Optional[Callable[[], bool]] = None,
    progress_callback: Optional[Callable[[str, str, int, int], None]] = None,
    ui_callback: Optional[Callable[[str, str, int, int], None]] = None
):
    """
    Xử lý tương tác cho một profile cụ thể
    
    Args:
        profile: Dict chứa profile_id, user_id, token
        user_ids: Danh sách user_id cần tương tác
        post_id_from: Số thứ tự bài viết bắt đầu (1-indexed)
        post_id_to: Số thứ tự bài viết kết thúc (1-indexed)
        options: Dict chứa các tùy chọn tương tác:
            - reaction_type: Loại reaction ('like', 'love', 'haha', 'wow', 'sad', 'angry', None)
            - comment_content: Nội dung comment (None nếu không comment)
            - image_path: Đường dẫn ảnh local để đính kèm (None nếu không đính kèm)
            - sticker_category: Từ khóa tìm nhãn dán (None nếu không dùng sticker)
            - gif_category: Từ khóa tìm GIF (None nếu không dùng GIF)
        thread_id: ID của thread hiện tại
        stop_flag: Callable trả về True nếu cần dừng
        progress_callback: Callable(profile_id, user_id, current, total) để báo cáo tiến độ
        ui_callback: Callable(profile_id, user_id, post_id, success) để cập nhật UI sau mỗi tương tác
        ui_callback: Callable(profile_id, user_id, post_id, success) để cập nhật UI sau mỗi tương tác
    
    Returns:
        Dict: Kết quả xử lý với format:
            {
                'profile_id': str,
                'success': bool,
                'total_users': int,
                'total_posts': int,
                'total_interactions': int,
                'errors': List[str]
            }
    """
    profile_id = profile.get('profile_id')
    token = profile.get('token')
    
    if not profile_id or not token:
        return {
            'profile_id': profile_id or 'unknown',
            'success': False,
            'total_users': 0,
            'total_posts': 0,
            'total_interactions': 0,
            'errors': ['Thiếu profile_id hoặc token']
        }
    
    result = {
        'profile_id': profile_id,
        'success': True,
        'total_users': len(user_ids),
        'total_posts': 0,
        'total_interactions': 0,
        'errors': []
    }
    
    print(f"[Thread {thread_id}] Bắt đầu xử lý profile: {profile_id}")
    
    # Khởi tạo driver cho profile này
    driver = None
    try:
        from nst_browser.open_profile import launch_and_connect_to_browser
        print(f"[Thread {thread_id}] Đang kết nối với NST Browser profile: {profile_id}")
        driver = launch_and_connect_to_browser(profile_id)
        if not driver:
            result['success'] = False
            result['errors'].append(f"Không thể kết nối với NST Browser profile: {profile_id}")
            return result
        
        # Truy cập Facebook để set domain cho cookies
        driver.get("https://www.facebook.com/")
        time.sleep(2)
        
        # Lấy cookies từ driver
        cookies_list = driver.get_cookies()
        cookies_dict = cookies_to_dict(cookies_list)
        print(f"[Thread {thread_id}] Đã lấy {len(cookies_dict)} cookies từ driver")
        
    except Exception as e:
        error_msg = f"Lỗi khi khởi tạo driver cho profile {profile_id}: {str(e)}"
        print(f"[Thread {thread_id}] ❌ {error_msg}")
        result['success'] = False
        result['errors'].append(error_msg)
        return result
    
    # Xử lý từng user_id
    for user_idx, user_id in enumerate(user_ids, 1):
        if stop_flag and stop_flag():
            print(f"[Thread {thread_id}] ⚠️ Nhận tín hiệu dừng, dừng xử lý profile {profile_id}")
            break
        
        print(f"[Thread {thread_id}] [{user_idx}/{len(user_ids)}] Đang xử lý user_id: {user_id}")
        
        try:
            # Lấy bài viết cho user_id này
            print(f"[Thread {thread_id}] Đang lấy bài viết từ {post_id_from} đến {post_id_to} cho user_id: {user_id}")
            posts_data = get_user_posts(
                access_token=token,
                user_id=user_id,
                cookies_dict=cookies_dict,
                since_year=None,
                until_year=None
            )
            
            # Kiểm tra kết quả
            if posts_data == "locked_profile":
                error_msg = f"User {user_id} là locked profile"
                print(f"[Thread {thread_id}] ⚠️ {error_msg}")
                result['errors'].append(error_msg)
                continue
            
            if not posts_data:
                error_msg = f"Không lấy được bài viết cho user_id: {user_id}"
                print(f"[Thread {thread_id}] ⚠️ {error_msg}")
                result['errors'].append(error_msg)
                continue
            
            # Lấy danh sách posts
            posts = posts_data.get("posts", {}).get("data", [])
            if not posts:
                error_msg = f"Không có bài viết nào cho user_id: {user_id}"
                print(f"[Thread {thread_id}] ⚠️ {error_msg}")
                result['errors'].append(error_msg)
                continue
            
            # Kiểm tra số lượng bài viết có đủ không
            total_posts = len(posts)
            if post_id_from > total_posts:
                error_msg = f"User {user_id} chỉ có {total_posts} bài viết, không đủ để lấy từ vị trí {post_id_from}"
                print(f"[Thread {thread_id}] ⚠️ {error_msg}")
                result['errors'].append(error_msg)
                continue
            
            # Lấy bài viết từ post_id_from đến post_id_to (1-indexed -> 0-indexed)
            # post_id_from: 1-indexed, cần chuyển sang 0-indexed: post_id_from - 1
            # post_id_to: 1-indexed, cần slice đến: post_id_to (vì slice không bao gồm end)
            start_idx = post_id_from - 1  # Chuyển từ 1-indexed sang 0-indexed
            end_idx = min(post_id_to, total_posts)  # Đảm bảo không vượt quá số bài viết có
            selected_posts = posts[start_idx:end_idx]
            
            print(f"[Thread {thread_id}] Đã lấy được {len(selected_posts)} bài viết (từ vị trí {post_id_from} đến {end_idx} trong tổng số {total_posts} bài)")
            result['total_posts'] += len(selected_posts)
            
            # Danh sách để lưu thông tin bài viết cho log
            posts_log_data = []
            
            # Tương tác với từng bài viết
            for post_idx, post in enumerate(selected_posts, 1):
                if stop_flag and stop_flag():
                    print(f"[Thread {thread_id}] ⚠️ Nhận tín hiệu dừng")
                    break
                
                post_id = post.get('id')
                if not post_id:
                    print(f"[Thread {thread_id}] ⚠️ Bài viết không có ID, bỏ qua")
                    continue
                
                # Tính thứ tự thật trong danh sách posts gốc (1-indexed)
                actual_order = start_idx + post_idx  # start_idx là 0-indexed, post_idx là 1-indexed
                selected_order = post_idx  # Thứ tự trong danh sách đã chọn (1-indexed)
                
                print(f"[Thread {thread_id}] [{user_idx}/{len(user_ids)}] [{post_idx}/{len(selected_posts)}] Đang tương tác với post_id: {post_id} (thứ tự thật: {actual_order})")
                
                # Gọi callback progress nếu có
                if progress_callback:
                    try:
                        progress_callback(profile_id, user_id, post_idx, len(selected_posts))
                    except Exception:
                        pass
                
                try:
                    # Kiểm tra xem có sử dụng AI comment không
                    use_ai_comment = options.get('use_ai_comment', False)
                    
                    reaction_type = None
                    comment_content = None
                    sticker_category = None
                    gif_category = None
                    
                    if use_ai_comment:
                        # Sử dụng AI để tạo comment và chọn reaction type
                        print(f"[Thread {thread_id}] 🤖 Đang gọi AI để tạo comment và chọn reaction type cho post_id: {post_id}")
                        
                        # Kiểm tra driver còn hoạt động không trước khi sử dụng
                        if not is_driver_alive(driver):
                            print(f"[Thread {thread_id}] ❌ Driver đã bị mất kết nối, bỏ qua post_id: {post_id}")
                            result['failed_posts'].append({
                                'post_id': post_id,
                                'error': 'Driver connection lost'
                            })
                            continue
                        
                        try:
                            # Tạo URL cho post
                            if not post_id.startswith('http'):
                                post_url = f"https://www.facebook.com/{post_id}"
                            else:
                                post_url = post_id
                            
                            # Truy cập bài viết để lấy HTML content
                            driver.get(post_url)
                            time.sleep(3)  # Đợi page load
                            
                            # Kiểm tra lại driver sau khi get URL
                            if not is_driver_alive(driver):
                                raise Exception("Driver bị mất kết nối sau khi truy cập bài viết")
                            
                            # Lấy HTML content
                            html_content = driver.page_source
                            
                            # Gọi AI để lấy comment và reaction type (với retry)
                            from utils.gen_reactor_cmt import get_comment_and_reactor_from_api
                            max_retries = 3
                            ai_result = None
                            for retry in range(max_retries):
                                try:
                                    ai_result = get_comment_and_reactor_from_api(html_content=html_content)
                                    break
                                except Exception as ai_error:
                                    if retry < max_retries - 1:
                                        wait_time = (retry + 1) * 2
                                        print(f"[Thread {thread_id}] ⚠️ Lỗi khi gọi AI (lần thử {retry + 1}/{max_retries}), đợi {wait_time}s rồi thử lại...")
                                        time.sleep(wait_time)
                                    else:
                                        raise ai_error
                            
                            comment_content = ai_result.get('comment')
                            reaction_type = ai_result.get('reactor_type')
                            
                            # Áp dụng từ điển cho comment từ AI
                            original_comment = comment_content
                            if comment_content:
                                comment_content = apply_dictionary(comment_content)
                                if original_comment != comment_content:
                                    print(f"[Thread {thread_id}] 📝 Comment gốc từ AI: {original_comment}")
                                    print(f"[Thread {thread_id}] 📝 Comment sau khi áp dụng từ điển: {comment_content}")
                            
                            print(f"[Thread {thread_id}] ✅ AI đã tạo comment: {comment_content[:50]}...")
                            print(f"[Thread {thread_id}] ✅ AI đã chọn reaction: {reaction_type}")
                            
                            # Cập nhật sticker_category và gif_category theo reaction_type từ AI
                            nhandan_checkbox = options.get('nhandan_enabled', False)  # Cần check xem có bật sticker không
                            gif_checkbox = options.get('gif_enabled', False)  # Cần check xem có bật GIF không
                            
                            if reaction_type:
                                if nhandan_checkbox:
                                    sticker_mapping = {
                                        'like': 'like',
                                        'love': 'love',
                                        'care': 'care',
                                        'haha': 'fun',
                                        'wow': 'wow',
                                        'sad': 'sad',
                                        'angry': 'angry'
                                    }
                                    sticker_category = sticker_mapping.get(reaction_type, reaction_type)
                                
                                if gif_checkbox:
                                    gif_mapping = {
                                        'like': 'like',
                                        'love': 'love',
                                        'care': 'care',
                                        'haha': 'fun',
                                        'wow': 'wow',
                                        'sad': 'sad',
                                        'angry': 'angry'
                                    }
                                    gif_category = gif_mapping.get(reaction_type, reaction_type)
                            
                        except Exception as e:
                            error_msg = f"Lỗi khi gọi AI cho post_id {post_id}: {str(e)}"
                            print(f"[Thread {thread_id}] ❌ {error_msg}")
                            import traceback
                            traceback.print_exc()
                            
                            # Kiểm tra xem driver còn hoạt động không
                            if not is_driver_alive(driver):
                                print(f"[Thread {thread_id}] ❌ Driver đã bị mất kết nối, bỏ qua post_id: {post_id}")
                                result['failed_posts'].append({
                                    'post_id': post_id,
                                    'error': f'Driver connection lost: {str(e)}'
                                })
                                continue
                            
                            # Fallback: sử dụng giá trị mặc định chỉ khi driver còn hoạt động
                            print(f"[Thread {thread_id}] ⚠️ Sử dụng comment mặc định do lỗi AI")
                            comment_content = "Bài viết hay quá! 👍"
                            reaction_type = 'like'
                    else:
                        # Sử dụng giá trị từ options (chế độ thủ công)
                        # Random reaction_type cho mỗi bài viết nếu có nhiều reaction_types
                        reaction_type = options.get('reaction_type')
                        reaction_types = options.get('reaction_types')
                        if reaction_types and len(reaction_types) > 0:
                            import random
                            reaction_type = random.choice(reaction_types)
                            print(f"[Thread {thread_id}] 🎲 Đã random reaction_type: {reaction_type} cho post_id: {post_id}")
                        
                        # Random comment cho mỗi bài viết
                        comment_content = options.get('comment_content')
                        comment_list = options.get('comment_list')
                        if comment_list and len(comment_list) > 0:
                            import random
                            comment_content = random.choice(comment_list)
                            print(f"[Thread {thread_id}] 🎲 Đã random comment từ danh sách {len(comment_list)} bình luận cho post_id: {post_id}")
                        
                        # Cập nhật sticker_category và gif_category theo reaction_type mới (nếu có)
                        sticker_category = options.get('sticker_category')
                        gif_category = options.get('gif_category')
                        
                        # Nếu sticker_category hoặc gif_category được set và reaction_type đã thay đổi, cập nhật lại
                        if reaction_type:
                            if sticker_category:
                                # Map reaction_type sang sticker category
                                sticker_mapping = {
                                    'like': 'like',
                                    'love': 'love',
                                    'care': 'care',
                                    'haha': 'fun',
                                    'wow': 'wow',
                                    'sad': 'sad',
                                    'angry': 'angry'
                                }
                                sticker_category = sticker_mapping.get(reaction_type, reaction_type)
                            
                            if gif_category:
                                # Map reaction_type sang gif category
                                gif_mapping = {
                                    'like': 'like',
                                    'love': 'love',
                                    'care': 'care',
                                    'haha': 'fun',
                                    'wow': 'wow',
                                    'sad': 'sad',
                                    'angry': 'angry'
                                }
                                gif_category = gif_mapping.get(reaction_type, reaction_type)
                    
                    # Xử lý ảnh - random cho mỗi bài viết
                    current_image_path = None
                    if options.get('img_enabled', False):
                        img_files = options.get('img_files', [])
                        if img_files:
                            import random
                            selected_img = random.choice(img_files)
                            current_image_path = selected_img
                            print(f"[Thread {thread_id}] 🎲 Đã random ảnh cho post_id {post_id}: {current_image_path}")
                        else:
                            print(f"[Thread {thread_id}] ⚠️ Không có ảnh nào để random cho post_id {post_id}")
                    
                    # Kiểm tra driver còn hoạt động không trước khi gọi hàm tương tác
                    if not is_driver_alive(driver):
                        print(f"[Thread {thread_id}] ❌ Driver đã bị mất kết nối trước khi tương tác, bỏ qua post_id: {post_id}")
                        result['failed_posts'].append({
                            'post_id': post_id,
                            'error': 'Driver connection lost before interaction'
                        })
                        continue
                    
                    # Gọi hàm tương tác
                    # Nếu đã gọi API (use_ai_comment=True), bỏ qua việc reload trang vì đã ở đúng trang rồi
                    skip_navigation = use_ai_comment
                    success = post_comment_and_react(
                        driver=driver,
                        post_id=post_id,
                        reaction_type=reaction_type,
                        comment_content=comment_content,
                        image_path=current_image_path,
                        sticker_category=sticker_category,
                        gif_category=gif_category,
                        skip_navigation=skip_navigation
                    )
                    
                    # Lưu thông tin tương tác vào info.json nếu thành công
                    if success:
                        # Xác định mode
                        mode = 'cmt_ai' if use_ai_comment else 'cmt_tc'
                        
                        # Xác định emoji type
                        emoji_type = None
                        if current_image_path:
                            emoji_type = 'img'
                        elif sticker_category:
                            emoji_type = 'nhandan'
                        elif gif_category:
                            emoji_type = 'gif'
                        
                        # Lưu thông tin
                        save_interaction_info(
                            profile_id=profile_id,
                            user_id=profile.get('user_id'),  # user_id của profile để tạo thư mục
                            interaction_id=user_id,  # user_id được tương tác làm key chính
                            post_id=post_id,
                            comment_content=comment_content,
                            reaction_type=reaction_type,
                            emoji_type=emoji_type,
                            mode=mode
                        )
                        
                        # Gọi UI callback để cập nhật giao diện
                        if ui_callback:
                            try:
                                ui_callback(profile_id, user_id, post_id, True)
                            except Exception as ui_error:
                                print(f"[Thread {thread_id}] ⚠️ Lỗi khi gọi UI callback: {ui_error}")
                        
                        result['total_interactions'] += 1
                    
                    # Lưu thông tin bài viết để log sau
                    posts_log_data.append({
                        "post_id": post_id,
                        "actual_order": actual_order,  # Thứ tự thật trong danh sách posts gốc
                        "selected_order": selected_order,  # Thứ tự trong danh sách đã chọn
                        "success": success
                    })
                    
                    # Nghỉ một chút giữa các lần tương tác để tránh bị phát hiện
                    time.sleep(2)
                    
                except Exception as e:
                    error_msg = f"Lỗi khi tương tác với post_id {post_id}: {str(e)}"
                    print(f"[Thread {thread_id}] ❌ {error_msg}")
                    result['errors'].append(error_msg)
                    
                    # Lưu thông tin bài viết thất bại để log
                    posts_log_data.append({
                        "post_id": post_id,
                        "actual_order": actual_order,
                        "selected_order": selected_order,
                        "success": False
                    })
                    continue
            
            # Ghi log tổng hợp vào file sau khi profile hoàn thành tất cả bài viết của user này
            if posts_log_data:
                log_interaction_summary(
                    profile_id=profile_id,
                    user_id=user_id,
                    posts_data=posts_log_data,
                    thread_id=thread_id
                )
            
        except Exception as e:
            error_msg = f"Lỗi khi xử lý user_id {user_id}: {str(e)}"
            print(f"[Thread {thread_id}] ❌ {error_msg}")
            result['errors'].append(error_msg)
            import traceback
            traceback.print_exc()
            continue
    
    # Đóng driver
    if driver:
        try:
            # Không đóng driver để giữ browser mở (có thể cần cho các tác vụ khác)
            # driver.quit()
            pass
        except Exception:
            pass
    
    print(f"[Thread {thread_id}] ✅ Hoàn thành xử lý profile: {profile_id}")
    print(f"[Thread {thread_id}] Tổng kết: {result['total_users']} users, {result['total_posts']} posts, {result['total_interactions']} interactions")
    
    return result


def run_interactions(
    profiles: List[Dict],
    user_ids_dict: Dict[str, List[str]],
    post_id_from: int,
    post_id_to: int,
    options: Dict,
    stop_flag: Optional[Callable[[], bool]] = None,
    progress_callback: Optional[Callable[[str, str, int, int], None]] = None,
    ui_callback: Optional[Callable[[str, str, str, bool], None]] = None
) -> Dict[str, Dict]:
    """
    Chạy tương tác song song cho nhiều profile
    
    Args:
        profiles: Danh sách các profile dict (mỗi dict có profile_id, user_id, token)
        user_ids_dict: Dict mapping profile_id -> list user_ids cần tương tác
        post_id_from: Số thứ tự bài viết bắt đầu (1-indexed)
        post_id_to: Số thứ tự bài viết kết thúc (1-indexed)
        options: Dict chứa các tùy chọn tương tác:
            - reaction_type: Loại reaction ('like', 'love', 'haha', 'wow', 'sad', 'angry', None)
            - comment_content: Nội dung comment (None nếu không comment)
            - image_path: Đường dẫn ảnh local để đính kèm (None nếu không đính kèm)
            - sticker_category: Từ khóa tìm nhãn dán (None nếu không dùng sticker)
            - gif_category: Từ khóa tìm GIF (None nếu không dùng GIF)
        stop_flag: Callable trả về True nếu cần dừng
        progress_callback: Callable(profile_id, user_id, current, total) để báo cáo tiến độ
        ui_callback: Callable(profile_id, user_id, post_id, success) để cập nhật UI sau mỗi tương tác
        ui_callback: Callable(profile_id, user_id, post_id, success) để cập nhật UI sau mỗi tương tác
    
    Returns:
        Dict: Kết quả xử lý với format:
            {
                'profile_id_1': {
                    'profile_id': str,
                    'success': bool,
                    'total_users': int,
                    'total_posts': int,
                    'total_interactions': int,
                    'errors': List[str]
                },
                ...
            }
    """
    print(f"🚀 Bắt đầu chạy tương tác cho {len(profiles)} profile(s)")
    print(f"📋 Options: {options}")
    
    results = {}
    threads = []
    thread_results = {}
    thread_lock = threading.Lock()
    
    def thread_wrapper(profile, thread_id):
        """Wrapper cho thread để lưu kết quả"""
        try:
            user_ids = user_ids_dict.get(profile.get('profile_id'), [])
            result = process_profile_interactions(
                profile=profile,
                user_ids=user_ids,
                post_id_from=post_id_from,
                post_id_to=post_id_to,
                options=options,
                thread_id=thread_id,
                stop_flag=stop_flag,
                progress_callback=progress_callback,
                ui_callback=ui_callback
            )
            with thread_lock:
                thread_results[profile.get('profile_id')] = result
        except Exception as e:
            error_msg = f"Lỗi trong thread {thread_id}: {str(e)}"
            print(f"❌ {error_msg}")
            with thread_lock:
                thread_results[profile.get('profile_id')] = {
                    'profile_id': profile.get('profile_id'),
                    'success': False,
                    'total_users': 0,
                    'total_posts': 0,
                    'total_interactions': 0,
                    'errors': [error_msg]
                }
            import traceback
            traceback.print_exc()
    
    # Tạo thread cho mỗi profile
    for idx, profile in enumerate(profiles, 1):
        profile_id = profile.get('profile_id')
        if not profile_id:
            print(f"⚠️ Profile thứ {idx} không có profile_id, bỏ qua")
            continue
        
        if profile_id not in user_ids_dict:
            print(f"⚠️ Profile {profile_id} không có trong user_ids_dict, bỏ qua")
            continue
        
        thread = threading.Thread(
            target=thread_wrapper,
            args=(profile, idx),
            name=f"ProfileThread-{profile_id}"
        )
        threads.append(thread)
        thread.start()
        print(f"✅ Đã khởi động thread {idx} cho profile: {profile_id}")
    
    # Đợi tất cả các thread hoàn thành
    for thread in threads:
        thread.join()
    
    # Tổng hợp kết quả
    results = thread_results.copy()
    
    # In tổng kết
    print("\n" + "="*60)
    print("📊 TỔNG KẾT KẾT QUẢ")
    print("="*60)
    total_users = 0
    total_posts = 0
    total_interactions = 0
    total_errors = 0
    
    for profile_id, result in results.items():
        print(f"\nProfile: {profile_id}")
        print(f"  - Success: {result['success']}")
        print(f"  - Users: {result['total_users']}")
        print(f"  - Posts: {result['total_posts']}")
        print(f"  - Interactions: {result['total_interactions']}")
        print(f"  - Errors: {len(result['errors'])}")
        if result['errors']:
            for error in result['errors'][:5]:  # Chỉ hiển thị 5 lỗi đầu
                print(f"    • {error}")
            if len(result['errors']) > 5:
                print(f"    ... và {len(result['errors']) - 5} lỗi khác")
        
        total_users += result['total_users']
        total_posts += result['total_posts']
        total_interactions += result['total_interactions']
        total_errors += len(result['errors'])
    
    print("\n" + "="*60)
    print(f"TỔNG CỘNG:")
    print(f"  - Profiles: {len(results)}")
    print(f"  - Users: {total_users}")
    print(f"  - Posts: {total_posts}")
    print(f"  - Interactions: {total_interactions}")
    print(f"  - Errors: {total_errors}")
    print("="*60)
    
    return results


def log_interaction_summary(profile_id, user_id, posts_data, thread_id):
    """
    Ghi log tổng hợp thông tin tương tác sau khi profile hoàn thành xử lý user_id
    
    Args:
        profile_id: ID của profile
        user_id: ID của user đã xử lý
        posts_data: List các dict chứa thông tin bài viết đã tương tác
        thread_id: ID của thread
    """
    try:
        # Đếm số bài thành công
        successful_posts = [p for p in posts_data if p.get('success', False)]
        total_posts = len(posts_data)
        successful_count = len(successful_posts)
        
        print(f"[Thread {thread_id}] 📊 Profile {profile_id} - User {user_id}: {successful_count}/{total_posts} bài thành công")
        
        # Có thể thêm logic cập nhật UI ở đây sau
        # Ví dụ: lưu danh sách post_id thành công vào file hoặc gửi signal
        
    except Exception as e:
        print(f"[Thread {thread_id}] ❌ Lỗi trong log_interaction_summary: {e}")
        import traceback
        traceback.print_exc()


# Ví dụ sử dụng
if __name__ == "__main__":
    import json
    
    # Đọc profiles từ file
    profile_file = os.path.join(get_base_path(), "data", "profile.json")
    with open(profile_file, 'r', encoding='utf-8') as f:
        profiles = json.load(f)
    
    # Ví dụ user_ids_dict: mỗi profile_id có danh sách user_ids
    user_ids_dict = {
        "3734cd18-32aa-4a95-bbc7-752ba2e3b2f0": ["61582384379069", "100076928139745"],
        "aa2b789d-112a-4b69-90af-490908af21c8": ["61582384379069"]
    }
    
    # Số thứ tự bài viết cần lấy (từ bài 4 đến bài 9)
    post_id_from = 4
    post_id_to = 9
    
    # Options tương tác
    options = {
        'reaction_type': 'like',  # 'like', 'love', 'haha', 'wow', 'sad', 'angry', None
        'comment_content': 'Nice post!',  # None nếu không comment
        'image_path': None,  # Đường dẫn ảnh local nếu muốn đính kèm
        'sticker_category': None,  # Từ khóa tìm sticker (VD: 'fun', 'sad', 'angry')
        'gif_category': None  # Từ khóa tìm GIF (VD: 'love', 'happy', 'sad')
    }
    
    # Chạy tương tác
    results = run_interactions(
        profiles=profiles,
        user_ids_dict=user_ids_dict,
        post_id_from=post_id_from,
        post_id_to=post_id_to,
        options=options
    )
    
    print("\n✅ Hoàn thành!")

