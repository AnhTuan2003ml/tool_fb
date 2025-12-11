import re
import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# Thiết lập logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def parse_input_string(input_string):
    """
    Parse input string dạng id|pass|cookies
    Returns: dict với keys: user_id, password, cookies
    """
    try:
        parts = input_string.split('|')
        if len(parts) != 3:
            raise ValueError("Input phải có đúng 3 phần: id|pass|cookies")
        
        return {
            'user_id': parts[0].strip(),
            'password': parts[1].strip(),
            'cookies': parts[2].strip()
        }
    except Exception as e:
        logger.error(f"Lỗi parse input: {e}")
        return None

def setup_driver():
    """Thiết lập Chrome driver"""
    try:
        chrome_options = Options()
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        
        driver = webdriver.Chrome(options=chrome_options)
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        return driver
    except Exception as e:
        logger.error(f"Lỗi setup driver: {e}")
        return None

def load_cookies_to_driver(driver, cookies_string):
    """
    Load cookies từ string vào driver
    """
    try:
        # Truy cập Facebook trước để set domain
        driver.get("https://www.facebook.com")
        time.sleep(2)
        
        # Parse cookies string
        cookies_list = []
        cookie_pairs = cookies_string.split(';')
        
        for cookie_pair in cookie_pairs:
            if '=' in cookie_pair:
                name, value = cookie_pair.strip().split('=', 1)
                cookie_dict = {
                    'name': name.strip(),
                    'value': value.strip(),
                    'domain': '.facebook.com'
                }
                cookies_list.append(cookie_dict)
        
        # Add cookies to driver
        for cookie in cookies_list:
            try:
                driver.add_cookie(cookie)
            except Exception as e:
                logger.warning(f"Không thể add cookie {cookie['name']}: {e}")
        
        logger.info(f"Đã load {len(cookies_list)} cookies vào driver")
        return True
        
    except Exception as e:
        logger.error(f"Lỗi load cookies: {e}")
        return False

def get_updated_cookies(driver):
    """
    Lấy cookies mới từ driver sau khi đã login
    """
    try:
        cookies = driver.get_cookies()
        cookie_strings = []
        
        for cookie in cookies:
            cookie_strings.append(f"{cookie['name']}={cookie['value']}")
        
        updated_cookies = '; '.join(cookie_strings)
        logger.info(f"Đã lấy {len(cookies)} cookies mới")
        return updated_cookies
        
    except Exception as e:
        logger.error(f"Lỗi lấy cookies mới: {e}")
        return None

def find_access_token_in_page_source(driver, debug=False):
    """
    Tìm access token trong page source của business.facebook.com
    """
    try:
        # Truy cập view-source của business.facebook.com
        logger.info("Đang truy cập view-source:business.facebook.com...")
        driver.get("view-source:https://business.facebook.com/business_locations")
        time.sleep(5)
        
        # Lấy page source (HTML source code)
        page_source = driver.page_source
        logger.info("Đã lấy page source từ view-source")
        
        # Debug: lưu page source vào file nếu cần
        if debug:
            with open("debug_page_source.html", "w", encoding="utf-8") as f:
                f.write(page_source)
            logger.info("Đã lưu page source vào debug_page_source.html")
        
        # Tìm access token với nhiều pattern khác nhau
        patterns = [
            r'EAAGNO[A-Za-z0-9_-]+',  # Pattern chính
            r'EAAG[A-Za-z0-9_-]+',    # Pattern rộng hơn
            r'"access_token":"([^"]+)"',  # Trong JSON
            r'access_token["\']?\s*[:=]\s*["\']?([A-Za-z0-9_-]+)',  # Key-value
        ]
        
        for i, pattern in enumerate(patterns):
            matches = re.findall(pattern, page_source)
            if matches:
                if i == 2 or i == 3:  # JSON patterns trả về group
                    access_token = matches[0]
                else:
                    access_token = matches[0]
                
                logger.info(f"Tìm thấy access token với pattern {i+1}: {access_token[:20]}...")
                return access_token
        
        logger.warning("Không tìm thấy access token với bất kỳ pattern nào")
        # Debug: in ra một phần page source để kiểm tra
        logger.debug(f"Page source preview: {page_source[:500]}...")
        return None
            
    except Exception as e:
        logger.error(f"Lỗi tìm access token: {e}")
        return None

def get_access_token_from_input(input_string):
    """
    Hàm chính: xử lý input string và trả về access token
    Input: "id|pass|cookies"
    Output: dict với access_token và updated_cookies
    """
    driver = None
    try:
        # Parse input
        parsed_data = parse_input_string(input_string)
        if not parsed_data:
            return None
        
        logger.info(f"Đang xử lý user_id: {parsed_data['user_id']}")
        
        # Setup driver
        driver = setup_driver()
        if not driver:
            return None
        
        # Load cookies vào driver
        if not load_cookies_to_driver(driver, parsed_data['cookies']):
            return None
        
        # Refresh page để cookies có hiệu lực
        driver.refresh()
        time.sleep(3)
        
        # Lấy cookies mới
        updated_cookies = get_updated_cookies(driver)
        if not updated_cookies:
            return None
        
        # Tìm access token
        access_token = find_access_token_in_page_source(driver, debug=True)
        
        result = {
            'user_id': parsed_data['user_id'],
            'access_token': access_token,
            'updated_cookies': updated_cookies,
            'success': access_token is not None
        }
        
        logger.info(f"Kết quả: {'Thành công' if result['success'] else 'Thất bại'}")
        return result
        
    except Exception as e:
        logger.error(f"Lỗi trong get_access_token_from_input: {e}")
        return None
        
    finally:
        if driver:
            driver.quit()

# Test function
def test_function():
    """Test function với input mẫu"""
    test_input = "100067042473928|zihad123|datr=Yhn9aCpd2hZNWe9rJXxN1ERa; m_pixel_ratio=2.75; wd=393x851; sb=ZRn9aDn5S2SRbJ3hlLs2lKyg; c_user=100067042473928; xs=50%3Aipfu1zAb5Ix4Jg%3A2%3A1761417596%3A-1%3A-1; fr=0ZxUZ8fRVtTG2AU5d.AWfr-qeG096YEN8VhgTfcnwFlMjejtjpBzfTsIbPFOWXLpaI3BU.Bo_Rlj..AAA.0.0.Bo_RmK.AWe0YM7ETUdexSoClnY8D89MwjY; locale=fr_FR; pas=100067042473928%3A52s4ATm5Cy; wl_cbv=v2%3Bclient_version%3A2964%3Btimestamp%3A1761417612; fbl_st=100634238%3BT%3A29356960; vpd=v1%3B694x392x2.75"
    
    result = get_access_token_from_input(test_input)
    print("Kết quả:")
    print(f"User ID: {result['user_id'] if result else 'None'}")
    print(f"Access Token: {result['access_token'] if result else 'None'}")
    print(f"Success: {result['success'] if result else 'False'}")
    
    return result

if __name__ == "__main__":
    test_function()
