import requests
import logging

logger = logging.getLogger("ID2Username")


def get_facebook_username(user_id: str, driver=None) -> str:
    """
    Lấy username từ Facebook ID.
    
    Args:
        user_id: ID hoặc username Facebook
        driver: Selenium driver (nếu có) - ưu tiên dùng driver để chính xác hơn
    
    Returns:
        str: Username (ví dụ: ngoc.chauxinhhh) hoặc ID nếu không có username
    """
    # Loại bỏ @ ở đầu nếu có
    clean_id = user_id.strip()
    if clean_id.startswith("@"):
        clean_id = clean_id[1:]
    
    # Nếu đã là URL đầy đủ, dùng luôn
    if "facebook.com/" in clean_id:
        url = clean_id
    else:
        url = f"https://www.facebook.com/{clean_id}"
    
    # Phương pháp 1: Dùng Selenium driver nếu có (chính xác hơn vì đã login)
    if driver:
        try:
            # Lưu handle của tab hiện tại
            original_window = driver.current_window_handle
            original_handles = driver.window_handles
            
            # Mở tab mới
            driver.execute_script("window.open('');")
            
            # Đợi tab mới xuất hiện
            import time
            time.sleep(0.5)
            
            # Tìm handle của tab mới
            new_handles = driver.window_handles
            new_window = None
            for handle in new_handles:
                if handle not in original_handles:
                    new_window = handle
                    break
            
            if not new_window:
                # Nếu không tìm thấy tab mới, dùng tab cuối cùng
                new_window = new_handles[-1]
            
            # Chuyển sang tab mới
            driver.switch_to.window(new_window)
            
            # Navigate đến URL trong tab mới
            driver.get(url)
            time.sleep(1.5)  # Chờ redirect
            
            # Lấy URL cuối cùng
            final_url = driver.current_url
            
            # Trích xuất username từ URL
            username = _extract_username_from_url(final_url, clean_id)
            
            # Đóng tab mới
            driver.close()
            
            # Chuyển về tab gốc
            driver.switch_to.window(original_window)
            
            return username
            
        except Exception as e:
            logger.debug(f"Lỗi khi dùng driver (tab mới): {e}")
            # Đảm bảo quay về tab gốc nếu có lỗi
            try:
                driver.switch_to.window(original_window)
            except:
                pass
            # Fallback sang phương pháp 2
    
    # Phương pháp 2: Dùng requests (fallback)
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(url, headers=headers, timeout=10, allow_redirects=True)
        final_url = response.url
        
        # Trích xuất username từ URL
        return _extract_username_from_url(final_url, clean_id)
        
    except Exception as e:
        logger.debug(f"Lỗi requests: {e}")
        return clean_id


def _extract_username_from_url(final_url: str, fallback_id: str) -> str:
    """
    Trích xuất username từ URL cuối cùng.
    
    Args:
        final_url: URL cuối cùng sau khi redirect
        fallback_id: ID gốc để fallback nếu không tìm được username
    
    Returns:
        str: Username hoặc ID
    """
    try:
        if "facebook.com/" not in final_url:
            return fallback_id
        
        # Trường hợp 1: profile.php?id=123456 (không có username)
        if "profile.php?id=" in final_url:
            # Lấy ID từ query string
            try:
                id_part = final_url.split("profile.php?id=")[-1]
                user_id = id_part.split("&")[0].split("#")[0]
                return user_id
            except:
                return fallback_id
        
        # Trường hợp 2: facebook.com/username (có username)
        else:
            username = final_url.split("facebook.com/")[-1]
            # Loại bỏ query string và fragment (#)
            username = username.split("?")[0].split("#")[0]
            
            # Loại bỏ trailing slash
            username = username.rstrip("/")
            
            # Kiểm tra nếu username hợp lệ (không phải là path đặc biệt)
            excluded_paths = ["profile.php", "messages", "settings", "notifications", ""]
            if username in excluded_paths:
                return fallback_id
            
            return username
    
    except Exception as e:
        logger.debug(f"Lỗi khi trích xuất username: {e}")
        return fallback_id


# Test
if __name__ == "__main__":
    # Test với các ID
    test_ids = [
        "100015273852274",  # Có username
        "100006690524699",  # Không có username (giả định)
        "q.mai2566",        # Đã là username
    ]
    
    for user_id in test_ids:
        username = get_facebook_username(user_id)
        print(f"{user_id} -> {username}")
