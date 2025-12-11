from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import WebDriverException
import time
import json


def get_facebook_cookies(auto_save=True, filename='facebook_cookies.json'):
    """
    Mo trinh duyet Chrome, dieu huong den facebook.com va doi nguoi dung dong trinh duyet.
    Tu dong phat hien khi dang nhap thanh cong va luu cookies.
    
    Args:
        auto_save (bool): Tu dong luu cookies khi dang nhap thanh cong
        filename (str): Ten file de luu cookies
    
    Returns:
        list: Danh sach cookies tu facebook.com
    """
    driver = None
    cookies = []
    is_logged_in = False
    cookies_saved = False
    
    try:
        # Cau hinh Chrome options
        chrome_options = Options()
        # Khong chay headless de nguoi dung co the tuong tac
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # Khoi tao driver
        print("Dang khoi tao Chrome driver...")
        driver = webdriver.Chrome(options=chrome_options)
        print("Chrome driver da khoi tao thanh cong!")
        
        # Mo Facebook
        print("Dang mo Facebook.com...")
        driver.get("https://www.facebook.com")
        print("Vui long dang nhap vao Facebook.")
        print("He thong se tu dong phat hien va luu cookies khi ban dang nhap thanh cong.")
        print("Ban co the dong trinh duyet bat ky luc nao sau khi dang nhap.")
        
        # Doi vo han cho den khi trinh duyet bi dong
        while True:
            try:
                # Kiem tra xem trinh duyet con mo khong va lay cookies lien tuc
                _ = driver.current_url
                cookies = driver.get_cookies()
                
                # Kiem tra xem da dang nhap chua (cookie c_user chi co khi da dang nhap)
                if not is_logged_in:
                    for cookie in cookies:
                        if cookie['name'] == 'c_user':
                            is_logged_in = True
                            print("\n Dang nhap thanh cong! Da phat hien session.")
                            
                            # Tu dong luu cookies neu duoc bat
                            if auto_save and not cookies_saved:
                                try:
                                    save_cookies_to_file(cookies, filename)
                                    cookies_saved = True
                                    print(f" Da tu dong luu cookies vao file: {filename}")
                                except Exception as save_error:
                                    print(f" Khong the luu file: {save_error}")
                            print(" Ban co the tiep tuc su dung trinh duyet hoac dong no.")
                            break
                
                time.sleep(1)  # Doi 1 giay truoc khi kiem tra lai
                
            except WebDriverException:
                # Trinh duyet da bi dong
                print("\nTrinh duyet da dong. Dang tra ve cookies...")
                break
        
        return cookies
        
    except Exception as e:
        print(f"Loi khi khoi tao hoac su dung Chrome driver: {e}")
        print("Vui long kiem tra:")
        print("1. Chrome browser da duoc cai dat chua?")
        print("2. ChromeDriver co duoc cai dat va co trong PATH khong?")
        print("3. Co phien ban ChromeDriver phu hop voi phien ban Chrome khong?")
        return cookies  # Tra ve cookies cuoi cung da lay duoc
    
    finally:
        # Chi dong driver neu no da duoc khoi tao thanh cong
        if driver is not None:
            try:
                driver.quit()
                print("Da dong Chrome driver.")
            except Exception as e:
                print(f"Loi khi dong driver: {e}")


def get_facebook_cookies_firefox(auto_save=True, filename='facebook_cookies.json'):
    """
    Phien ban su dung Firefox thay vi Chrome.
    Mo trinh duyet Firefox, dieu huong den facebook.com va doi nguoi dung dong trinh duyet.
    Tu dong phat hien khi dang nhap thanh cong va luu cookies.
    
    Args:
        auto_save (bool): Tu dong luu cookies khi dang nhap thanh cong
        filename (str): Ten file de luu cookies
    
    Returns:
        list: Danh sach cookies tu facebook.com
    """
    # Cau hinh Firefox options
    firefox_options = webdriver.FirefoxOptions()
    
    # Khoi tao driver
    driver = webdriver.Firefox(options=firefox_options)
    
    cookies = []
    is_logged_in = False
    cookies_saved = False
    
    try:
        # Mo Facebook
        print("Dang mo Facebook.com...")
        driver.get("https://www.facebook.com")
        print("Vui long dang nhap vao Facebook.")
        print("He thong se tu dong phat hien va luu cookies khi ban dang nhap thanh cong.")
        print("Ban co the dong trinh duyet bat ky luc nao sau khi dang nhap.")
        
        # Doi vo han cho den khi trinh duyet bi dong
        while True:
            try:
                # Kiem tra xem trinh duyet con mo khong va lay cookies lien tuc
                _ = driver.current_url
                cookies = driver.get_cookies()
                
                # Kiem tra xem da dang nhap chua (cookie c_user chi co khi da dang nhap)
                if not is_logged_in:
                    for cookie in cookies:
                        if cookie['name'] == 'c_user':
                            is_logged_in = True
                            print("\n Dang nhap thanh cong! Da phat hien session.")
                            
                            # Tu dong luu cookies neu duoc bat
                            if auto_save and not cookies_saved:
                                try:
                                    save_cookies_to_file(cookies, filename)
                                    cookies_saved = True
                                    print(f" Da tu dong luu cookies vao file: {filename}")
                                except Exception as save_error:
                                    print(f" Khong the luu file: {save_error}")
                            print(" Ban co the tiep tuc su dung trinh duyet hoac dong no.")
                            break
                
                time.sleep(1)  # Doi 1 giay truoc khi kiem tra lai
                
            except WebDriverException:
                # Trinh duyet da bi dong
                print("\nTrinh duyet da dong. Dang tra ve cookies...")
                break
        
        return cookies
        
    except Exception as e:
        print(f"Loi: {e}")
        return cookies  # Tra ve cookies cuoi cung da lay duoc
    
    finally:
        try:
            driver.quit()
        except:
            pass


def cookies_to_dict(cookies_list):
    """
    Chuyen doi danh sach cookies thanh dictionary voi key la ten cookie.
    
    Args:
        cookies_list (list): Danh sach cookies tu Selenium
        
    Returns:
        dict: Dictionary chua cookies
    """
    return {cookie['name']: cookie['value'] for cookie in cookies_list}


def save_cookies_to_file(cookies, filename='cookies.txt'):
    """
    Luu cookies vao file.
    
    Args:
        cookies (list): Danh sach cookies
        filename (str): Ten file de luu cookies
    """
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(cookies, f, indent=2, ensure_ascii=False)


# Su dung vi du
if __name__ == "__main__":
    print("="*60)
    print("CHUONG TRINH LAY COOKIES TU FACEBOOK")
    print("="*60)
    
    # Lay cookies tu Facebook (tu dong luu khi dang nhap thanh cong)
    cookies = get_facebook_cookies(auto_save=True, filename='facebook_cookies.json')
    
    if cookies:
        print(f"\n{'='*60}")
        print(f"KET QUA: Da lay duoc {len(cookies)} cookies")
        print(f"{'='*60}")
        
        # Hien thi mot so cookies quan trong
        important_cookies = ['c_user', 'xs', 'datr', 'sb']
        print("\nCac cookies quan trong:")
        for cookie in cookies:
            if cookie['name'] in important_cookies:
                value_display = cookie['value'][:30] + '...' if len(cookie['value']) > 30 else cookie['value']
                print(f"   {cookie['name']}: {value_display}")
        
        # Thong tin cookies dictionary
        cookies_dict = cookies_to_dict(cookies)
        print(f"\nTong so cookies: {len(cookies_dict)}")
        print(f"File cookies: facebook_cookies.json")
    else:
        print("\n Khong lay duoc cookies")
        print("Co the ban chua dang nhap hoac da dong trinh duyet qua som.")

