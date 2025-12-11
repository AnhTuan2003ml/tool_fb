import json
import requests
from urllib.parse import quote
from urllib.parse import urlencode
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
import os
import time
import sys

# Thử import webdriver-manager để tự động quản lý ChromeDriver
try:
    from webdriver_manager.chrome import ChromeDriverManager
    from webdriver_manager.core.os_manager import ChromeType
    WEBDRIVER_MANAGER_AVAILABLE = True
except ImportError:
    WEBDRIVER_MANAGER_AVAILABLE = False
    print("⚠️ webdriver-manager chưa được cài đặt. Cài đặt bằng: pip install webdriver-manager")


def get_base_path():
    """Lấy đường dẫn cơ sở cho internal files, hỗ trợ cả khi chạy script và khi build với PyInstaller"""
    if hasattr(sys, '_MEIPASS'):
        # Khi build với PyInstaller, sys._MEIPASS là thư mục tạm chứa files
        return sys._MEIPASS
    else:
        # Khi chạy script, dùng thư mục chứa main.py
        current_dir = os.path.dirname(os.path.abspath(__file__))
        return os.path.dirname(current_dir)


def get_debugger_port(url: str, max_retries: int = 3, retry_delay: float = 2.0) -> int:
    """
    Gọi API để lấy debugger port từ NST Browser.
    Có retry logic để xử lý trường hợp API cần thời gian để khởi động browser.
    
    Args:
        url: URL của API endpoint
        max_retries: Số lần thử lại tối đa (mặc định: 3)
        retry_delay: Thời gian chờ giữa các lần thử (giây, mặc định: 2.0)
        
    Returns:
        int: Debugger port number
    """
    import time
    
    for attempt in range(1, max_retries + 1):
        try:
            print(f"🔄 Đang thử kết nối API (lần {attempt}/{max_retries})...")
            response = requests.get(url, timeout=15)
            
            # Kiểm tra status code
            if response.status_code == 200:
                data = response.json()
                print(f"📦 Response data: {data}")
        
                # Lấy port từ response (có thể là 'port', 'debuggerPort', hoặc trong 'data')
                port = data.get('port') or data.get('debuggerPort') or data.get('data', {}).get('port')
        
                if port:
                    print(f"✅ Đã lấy được debugger port: {port}")
                    return int(port)
                else:
                    print(f"⚠️ Không tìm thấy port trong response, thử lại...")
                    if attempt < max_retries:
                        time.sleep(retry_delay)
                        continue
                    else:
                        raise ValueError("Không tìm thấy port trong response sau nhiều lần thử")
            else:
                print(f"⚠️ API trả về status code {response.status_code}")
                if response.status_code == 500:
                    print(f"   Lỗi server (500) - có thể browser đang khởi động, thử lại sau {retry_delay}s...")
                    if attempt < max_retries:
                        time.sleep(retry_delay)
                        continue
                    else:
                        print(f"❌ API vẫn trả về lỗi 500 sau {max_retries} lần thử")
                else:
                    response.raise_for_status()
                    
        except requests.exceptions.RequestException as e:
            print(f"⚠️ Lỗi kết nối API (lần {attempt}/{max_retries}): {e}")
            if attempt < max_retries:
                print(f"   Thử lại sau {retry_delay}s...")
                time.sleep(retry_delay)
            else:
                print(f"❌ Không thể kết nối API sau {max_retries} lần thử")
        except Exception as e:
            print(f"❌ Lỗi không mong đợi: {e}")
            if attempt < max_retries:
                time.sleep(retry_delay)
            else:
                break
    
    # Fallback: trả về port mặc định 9222 (Chrome DevTools Protocol default)
    print("⚠️ Sử dụng port mặc định: 9222")
    print("   ⚠️ CẢNH BÁO: Port 9222 có thể không đúng với profile đang mở!")
    print("   Lưu ý: Nếu browser không kết nối được, hãy kiểm tra:")
    print("   - NST Browser đã được khởi động chưa?")
    print("   - Profile ID có đúng không?")
    print("   - API endpoint có đúng không? (http://127.0.0.1:8848)")
    print("   - Browser có đang chạy trên port 9222 không?")
    print("   - Có thể profile chưa được tạo hoặc đang bị lỗi")
    return 9222


def _get_chrome_version_from_browser(debugger_address: str):
    """Lấy Chrome version từ browser đã mở thông qua debugger port"""
    try:
        import requests
        host, port = debugger_address.split(':')
        url = f"http://{host}:{port}/json/version"
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            data = response.json()
            version = data.get('Browser', '').split('/')[-1]
            if version:
                # Lấy major version (ví dụ: 140.0.7339.123 -> 140)
                major_version = version.split('.')[0]
                return int(major_version)
    except Exception as e:
        print(f"⚠️ Không thể lấy Chrome version từ browser: {e}")
    return None


def _get_chromedriver_path():
    """Lấy đường dẫn đến ChromeDriver từ driver/chromedriver.exe
    Hỗ trợ cả khi chạy trực tiếp và khi build thành executable với PyInstaller
    """
    import sys
    
    # Danh sách các đường dẫn có thể để thử
    possible_paths = []
    
    # Khi build với PyInstaller (COLLECT mode)
    if hasattr(sys, '_MEIPASS'):
        # sys._MEIPASS là thư mục tạm thời khi PyInstaller extract files
        # chromedriver.exe có thể ở đây hoặc ở thư mục chứa exe
        meipass_driver = os.path.join(sys._MEIPASS, "driver", "chromedriver.exe")
        possible_paths.append(meipass_driver)
        
        # Thư mục chứa exe (khi dùng COLLECT mode, files nằm cùng thư mục với exe)
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        exe_dir_driver = os.path.join(exe_dir, "driver", "chromedriver.exe")
        possible_paths.append(exe_dir_driver)
        
        # Thư mục hiện tại (current working directory)
        cwd_driver = os.path.join(os.getcwd(), "driver", "chromedriver.exe")
        possible_paths.append(cwd_driver)
        
        print(f"🔍 Đang tìm ChromeDriver (build mode):")
        print(f"   sys._MEIPASS: {sys._MEIPASS}")
        print(f"   sys.executable: {sys.executable}")
        print(f"   exe_dir: {exe_dir}")
        print(f"   cwd: {os.getcwd()}")
    else:
        # Khi chạy trực tiếp, lấy từ _internal/driver/chromedriver.exe
        base_path = get_base_path()
        script_driver = os.path.join(base_path, "_internal", "driver", "chromedriver.exe")
        possible_paths.append(script_driver)
        
        # Thử thư mục hiện tại (fallback)
        cwd_driver = os.path.join(os.getcwd(), "driver", "chromedriver.exe")
        possible_paths.append(cwd_driver)
        
        print(f"🔍 Đang tìm ChromeDriver (script mode):")
        print(f"   base_path: {base_path}")
        print(f"   cwd: {os.getcwd()}")
    
    # Thử từng đường dẫn
    for path in possible_paths:
        abs_path = os.path.abspath(path)
        print(f"   Thử: {abs_path} -> {os.path.exists(abs_path)}")
        if os.path.exists(abs_path):
            print(f"✅ Tìm thấy ChromeDriver tại: {abs_path}")
            return abs_path
    
    # Nếu không tìm thấy, trả về đường dẫn đầu tiên (để hiển thị lỗi rõ ràng)
    print(f"❌ Không tìm thấy ChromeDriver tại bất kỳ vị trí nào!")
    return possible_paths[0] if possible_paths else "driver/chromedriver.exe"


def _get_api_key():
    """Lấy API key từ file data/api_nst.txt
    Hỗ trợ cả khi chạy trực tiếp và khi build thành executable với PyInstaller
    """
    import sys
    try:
        # Khi build với PyInstaller
        if hasattr(sys, '_MEIPASS'):
            base_path = os.path.dirname(sys.executable)
            api_nst_file = os.path.join(base_path, "data", "api_nst.txt")
        else:
            # Khi chạy trực tiếp, sử dụng get_base_path + _internal
            base_path = get_base_path()
            api_nst_file = os.path.join(base_path, "_internal", "data", "api_nst.txt")
        
        # Kiểm tra file có tồn tại không
        if not os.path.exists(api_nst_file):
            print(f"⚠️ File api_nst không tồn tại: {api_nst_file}")
            print("   Sử dụng API key mặc định")
            return '7dc82957-430e-4e4b-8312-dd52fc23ff7b'  # Fallback về giá trị mặc định
        
        # Đọc nội dung file
        with open(api_nst_file, 'r', encoding='utf-8') as f:
            api_key = f.read().strip()
        
        if not api_key:
            print(f"⚠️ File api_nst trống: {api_nst_file}")
            print("   Sử dụng API key mặc định")
            return '7dc82957-430e-4e4b-8312-dd52fc23ff7b'  # Fallback về giá trị mặc định
        
        print(f"✅ Đã đọc API key từ {api_nst_file}")
        return api_key
        
    except Exception as e:
        print(f"❌ Lỗi khi đọc API key từ file: {e}")
        print("   Sử dụng API key mặc định")
        return '7dc82957-430e-4e4b-8312-dd52fc23ff7b'  # Fallback về giá trị mặc định


def get_window_info(driver):
    """
    Lấy thông tin về kích thước và vị trí cửa sổ hiện tại.
    
    Args:
        driver: Selenium WebDriver instance
        
    Returns:
        dict: Dictionary chứa thông tin về kích thước và vị trí cửa sổ
              {
                  'width': int,
                  'height': int,
                  'x': int,
                  'y': int
              }
    """
    try:
        size = driver.get_window_size()
        position = driver.get_window_position()
        
        info = {
            'width': size.get('width'),
            'height': size.get('height'),
            'x': position.get('x'),
            'y': position.get('y')
        }
        
        print(f"📏 Kích thước cửa sổ: {info['width']}x{info['height']}px")
        print(f"📍 Vị trí cửa sổ: ({info['x']}, {info['y']})")
        
        return info
    except Exception as e:
        print(f"⚠️ Không thể lấy thông tin cửa sổ: {e}")
        return None


def exec_selenium(debugger_address: str):
    """
    Khởi tạo Selenium WebDriver kết nối với browser đã mở thông qua remote debugging.
    Sử dụng ChromeDriver từ _internal/driver/chromedriver.exe.
    
    Args:
        debugger_address: Địa chỉ debugger (format: "host:port")
        position: Tuple (x, y) để tính toán vị trí cửa sổ. 
                  Ví dụ: (0, 1) sẽ đặt cửa sổ tại tọa độ tương ứng
    """
    chrome_options = Options()
    # Chỉ thiết lập debuggerAddress - option quan trọng nhất để kết nối với browser đã mở
    chrome_options.add_experimental_option("debuggerAddress", debugger_address)
    
    # Thêm các argument để tránh lỗi
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    
    # Lấy đường dẫn ChromeDriver
    chromedriver_path = _get_chromedriver_path()
    print(f"📂 Đường dẫn ChromeDriver: {chromedriver_path}")
    print(f"   File tồn tại: {os.path.exists(chromedriver_path)}")
    
    # Thử nhiều cách để khởi tạo driver
    methods = []
    
    # Cách 1: Sử dụng ChromeDriver từ _internal/driver/chromedriver.exe (ưu tiên)
    if os.path.exists(chromedriver_path):
        # Tạo Service với suppress_initial_log=True để giảm log
        service = Service(chromedriver_path)
        service.creation_flags = 0x08000000  # CREATE_NO_WINDOW flag để ẩn console window
        methods.append(("ChromeDriver từ _internal/driver", lambda: webdriver.Chrome(
            service=service,
            options=chrome_options
        )))
    
    # Cách 2: Sử dụng webdriver-manager (tự động tải ChromeDriver phù hợp)
    if WEBDRIVER_MANAGER_AVAILABLE:
        methods.append(("webdriver-manager", lambda: webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=chrome_options
        )))
    
    # Cách 3: Sử dụng ChromeDriver mặc định (nếu đã có trong PATH)
    methods.append(("default ChromeDriver", lambda: webdriver.Chrome(options=chrome_options)))
    
    # Cách 4: Thử với Service không có path (Selenium sẽ tự tìm)
    methods.append(("Service without path", lambda: webdriver.Chrome(
        service=Service(),
        options=chrome_options
    )))
    
    # Thử từng cách cho đến khi thành công
    for method_name, driver_func in methods:
        try:
            print(f"🔄 Đang thử kết nối với browser bằng {method_name}...")
            driver = driver_func()
            print(f"✅ Đã kết nối Selenium với browser tại {debugger_address} (sử dụng {method_name})")
            
            # Set zoom level về 25%
            try:
                # Sử dụng Chrome DevTools Protocol để set zoom level
                driver.execute_cdp_cmd("Emulation.setPageScaleFactor", {"pageScaleFactor": 0.25})
                print(f"🔍 Đã set zoom level: 25%")
            except Exception as e:
                # Fallback: dùng JavaScript để set zoom cho toàn bộ page
                try:
                    # Set zoom cho cả documentElement và body để đảm bảo áp dụng toàn bộ
                    driver.execute_script("""
                        document.documentElement.style.zoom = '0.25';
                        document.body.style.zoom = '0.25';
                    """)
                    print(f"🔍 Đã set zoom level: 25% (dùng JavaScript)")
                except Exception as e2:
                    print(f"⚠️ Không thể set zoom level: {e2}")
            
            return driver
        except Exception as e:
            error_msg = str(e)
            print(f"⚠️ {method_name} thất bại: {error_msg[:200]}...")
            
            # Nếu là lỗi version mismatch và còn cách khác, tiếp tục thử
            if "version" in error_msg.lower() or "supports Chrome version" in error_msg:
                if method_name != methods[-1][0]:  # Nếu không phải cách cuối cùng
                    print(f"   Lỗi version mismatch, thử cách khác...")
                    continue
            
            # Nếu là lỗi khác và không phải cách cuối, tiếp tục thử
            if method_name != methods[-1][0]:
                continue
            
            # Nếu là cách cuối cùng, in lỗi chi tiết
            print(f"❌ Tất cả các cách đều thất bại. Lỗi cuối cùng: {e}")
            import traceback
            traceback.print_exc()
    
    return None


# launch_and_connect_to_browser: Launch the specified browser and connect
# You need to create the corresponding profile in advance
# Support custom config
def launch_and_connect_to_browser(profile_id: str):
    """
    Launch browser và kết nối với Selenium.
    
    Args:
        profile_id: ID của profile trong NST Browser
        position: Tuple (x, y) để tính toán vị trí cửa sổ.
                  Ví dụ: (0, 1) sẽ đặt cửa sổ tại tọa độ tương ứng
                  None nếu không muốn set vị trí
    """
    host = '127.0.0.1'
    api_key = _get_api_key()  # Đọc từ file _internal/data/api_nst.txt
    config = {
        'headless': False,  # support: true or false
        'autoClose': True,
    }
    query = urlencode({
        'x-api-key': api_key,  # required
        'config': quote(json.dumps(config))
    })
    url = f'http://{host}:8848/api/v2/connect/{profile_id}?{query}'
    print('devtool url: ' + url)
    port = get_debugger_port(url)
    debugger_address = f'{host}:{port}'
    print("debugger_address: " + debugger_address)
    return exec_selenium(debugger_address)
