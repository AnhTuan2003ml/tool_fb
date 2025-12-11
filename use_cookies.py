from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import WebDriverException
import json
import time
import os
from datetime import datetime


def _log_failed_cookie(filename):
    """
    Ghi tên file cookies lỗi vào file txt.
    
    Args:
        filename (str): Tên file cookies lỗi
    """
    try:
        log_file = 'failed_cookies.txt'
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Append vào file
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f"{timestamp} - {filename}\n")
        
        print(f" Da ghi file loi vao: {log_file}")
    except Exception as e:
        print(f" Loi khi ghi file loi: {e}")


def load_cookies_from_file(filename='facebook_cookies.json'):
    """
    Doc cookies tu file JSON.
    
    Args:
        filename (str): Ten file chua cookies
        
    Returns:
        list: Danh sach cookies hoac None neu loi
    """
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            cookies = json.load(f)
        print(f" Da doc {len(cookies)} cookies tu file: {filename}")
        return cookies
    except FileNotFoundError:
        print(f" Khong tim thay file: {filename}")
        # Ghi file lỗi vào txt
        _log_failed_cookie(filename)
        return None
    except json.JSONDecodeError:
        print(f" File {filename} khong dung dinh dang JSON")
        # Ghi file lỗi vào txt
        _log_failed_cookie(filename)
        return None
    except Exception as e:
        print(f" Loi khi doc file: {e}")
        # Ghi file lỗi vào txt
        _log_failed_cookie(filename)
        return None


def use_facebook_cookies(cookies_file='facebook_cookies.json', stay_open=True):
    """
    Mo trinh duyet Chrome va su dung cookies da luu de dang nhap Facebook.
    
    Args:
        cookies_file (str): Ten file chua cookies
        stay_open (bool): Giu trinh duyet mo (True) hay dong sau khi test (False)
        
    Returns:
        webdriver: Driver instance hoặc dict với driver
    """
    # Doc cookies tu file
    cookies = load_cookies_from_file(cookies_file)
    if not cookies:
        # Ghi file lỗi vào txt
        _log_failed_cookie(cookies_file)
        return None
    
    # Cau hinh Chrome options
    chrome_options = Options()
    # chrome_options.add_argument('--headless')  # Chạy trình duyệt ở chế độ ẩn (không hiển thị giao diện)
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    
    # Khoi tao driver
    driver = webdriver.Chrome(options=chrome_options)
    
    try:
        print("\n Dang mo Facebook...")
        # Truoc tien phai truy cap domain facebook.com
        driver.get("https://www.facebook.com")
        
        # Doi trang load
        time.sleep(1)
        
        print(" Dang ap dung cookies...")
        # Them tung cookie vao browser
        cookies_added = 0
        for cookie in cookies:
            try:
                # Mot so cookie co the co truong khong hop le, can xu ly
                cookie_dict = {
                    'name': cookie['name'],
                    'value': cookie['value'],
                    'domain': cookie.get('domain', '.facebook.com'),
                    'path': cookie.get('path', '/'),
                }
                
                # Them cac truong tuy chon neu co
                if 'expiry' in cookie:
                    cookie_dict['expiry'] = cookie['expiry']
                if 'secure' in cookie:
                    cookie_dict['secure'] = cookie['secure']
                if 'httpOnly' in cookie:
                    cookie_dict['httpOnly'] = cookie['httpOnly']
                if 'sameSite' in cookie:
                    cookie_dict['sameSite'] = cookie['sameSite']
                
                driver.add_cookie(cookie_dict)
                cookies_added += 1
            except Exception as e:
                # Bo qua cookie loi
                pass
        
        print(f" Da them {cookies_added}/{len(cookies)} cookies vao trinh duyet")
        
        # Refresh de cookies co hieu luc
        print(" Dang tai lai trang voi cookies moi...")
        driver.refresh()
        
        # Doi trang load hoan toan
        time.sleep(1)
        
        print(" Da khoi tao driver thanh cong!")
        
        if stay_open:
            print("\n Trinh duyet se mo cho den khi ban dong no...")
            print(" Ban co the su dung Facebook nhu binh thuong.")
            
            # Doi cho den khi nguoi dung dong trinh duyet
            try:
                while True:
                    _ = driver.current_url
                    time.sleep(1)
            except WebDriverException:
                print("\n Trinh duyet da dong.")
            finally:
                try:
                    driver.quit()
                except:
                    pass
            return None
        else:
            print("\n Tra ve driver de su dung tiep.")
            # Trả về dict để backward compatibility
            return {
                "success": True,
                "error": None,
                "message": "Khởi tạo thành công",
                "driver": driver
            }
            
    except Exception as e:
        print(f" Loi: {e}")
        # Ghi file lỗi vào txt
        _log_failed_cookie(cookies_file)
        try:
            driver.quit()
        except:
            pass
        return None


def check_cookies_validity(cookies_file='facebook_cookies.json'):
    """
    Kiem tra xem cookies co con hop le khong ma khong can mo trinh duyet lau.
    
    Args:
        cookies_file (str): Ten file chua cookies
        
    Returns:
        dict: Thong tin chi tiet ve trang thai cookies
    """
    print(" Dang kiem tra tinh hop le cua cookies...")
    result = use_facebook_cookies(cookies_file, stay_open=False)
    
    if isinstance(result, dict) and result.get("success"):
        driver = result.get("driver")
        if driver:
            try:
                # Kiem tra xem co dang nhap khong
                current_cookies = driver.get_cookies()
                is_valid = any(cookie['name'] == 'c_user' for cookie in current_cookies)
                driver.quit()
                return {
                    "success": True,
                    "valid": is_valid,
                    "message": "Cookies hợp lệ" if is_valid else "Cookies không hợp lệ"
                }
            except:
                try:
                    driver.quit()
                except:
                    pass
                return {
                    "success": False,
                    "valid": False,
                    "message": "Lỗi khi kiểm tra cookies"
                }
    
    return result if isinstance(result, dict) else {
        "success": False,
        "valid": False,
        "message": "Không thể kiểm tra cookies"
    }


def get_user_info_from_cookies(cookies_file='facebook_cookies.json'):
    """
    Lay thong tin user ID tu cookies (khong can mo trinh duyet).
    
    Args:
        cookies_file (str): Ten file chua cookies
        
    Returns:
        dict: Thong tin user hoac None
    """
    cookies = load_cookies_from_file(cookies_file)
    if not cookies:
        return None
    
    user_info = {}
    
    for cookie in cookies:
        # c_user chua Facebook User ID
        if cookie['name'] == 'c_user':
            user_info['user_id'] = cookie['value']
        # xs chua session token
        elif cookie['name'] == 'xs':
            user_info['session_token'] = cookie['value'][:20] + '...'
        # datr la device token
        elif cookie['name'] == 'datr':
            user_info['device_token'] = cookie['value'][:20] + '...'
        # sb chua username (neu co)
        elif cookie['name'] == 'sb' and 'username' not in user_info:
            # sb cookie co the chua username, nhung can decode
            try:
                # Thu lay username tu sb cookie (co the can xu ly them)
                sb_value = cookie['value']
                if len(sb_value) > 10:  # Neu sb cookie co gia tri hop le
                    user_info['username'] = sb_value[:10]  # Lay 10 ky tu dau lam username tam thoi
            except:
                pass
    
    if user_info:
        print("\n Thong tin tu cookies:")
        for key, value in user_info.items():
            print(f"   {key}: {value}")
        return user_info
    
    return None



