import json
import logging
import re
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from bs4 import BeautifulSoup

# ========== LOGGER SETUP ==========
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("FacebookFriendsScraper")

def scroll_to_load_friends(driver, pause_time=0.5, max_scroll=100):
    """
    Cuon xuong trang de tai them ban be voi khoang cach cuon rat ngan.
    
    Args:
        driver: Selenium WebDriver instance
        pause_time (int): Thoi gian cho giua cac lan cuon (giay)
        max_scroll (int): So lan cuon toi da
    """
    scroll_count = 0
    
    logger.info(" Bat dau cuon de tai them ban be...")
    
    while scroll_count < max_scroll:
        # Cuon xuong mot doan rat ngan (giảm từ 300 xuống 150)
        driver.execute_script("window.scrollBy(0, 150);")
        time.sleep(pause_time)
        
        # Kiem tra xem co noi dung moi duoc tai khong
        current_height = driver.execute_script("return document.documentElement.scrollTop")
        total_height = driver.execute_script("return document.documentElement.scrollHeight")
        
        # Neu da cuon gan den cuoi trang
        if current_height + 400 >= total_height:  # Giảm từ 800 xuống 400
            logger.info(" Da cuon gan den cuoi trang.")
            break
            
        scroll_count += 1
        if scroll_count % 10 == 0:  # Log moi 10 lan cuon
            logger.debug(f"Da cuon {scroll_count} lan...")
    
    logger.info(f" Hoan thanh cuon sau {scroll_count} lan")

def get_total_friends_count(driver):
    """
    Lay tong so ban be tu XPath duoc chi dinh.
    
    Args:
        driver: Selenium WebDriver instance
        
    Returns:
        int: Tong so ban be hoac 0 neu khong tim thay
    """
    try:
        # XPath de lay tong so ban be
        total_friends_xpath = '//*[@id="mount_0_0_Pd"]/div/div[1]/div/div[3]/div/div/div[1]/div[1]/div/div/div[1]/div[2]/div/div/div/div[3]/div/div/div[2]/span/a'
        
        # Thu tim element voi XPath cu the
        try:
            total_element = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, total_friends_xpath))
            )
            total_text = total_element.text.strip()
        except TimeoutException:
            # Fallback: tim element chua so ban be bang text pattern
            logger.warning(" Khong tim thay element bang XPath cu the, thu tim bang pattern...")
            elements = driver.find_elements(By.XPATH, "//a[contains(@href, '/friends/')]")
            total_text = None
            
            for element in elements:
                text = element.text.strip()
                if re.search(r'\d+', text):  # Chua so
                    total_text = text
                    break
        
        if total_text:
            # Trich xuat so tu text (vi du: "1,234 ban be" -> 1234)
            numbers = re.findall(r'[\d,]+', total_text.replace('.', ''))
            if numbers:
                # Loai bo dau phay va chuyen thanh int
                total_count = int(numbers[0].replace(',', ''))
                logger.info(f" Tong so ban be: {total_count}")
                return total_count
        
        logger.warning(" Khong the lay duoc tong so ban be")
        return 0
        
    except Exception as e:
        logger.error(f" Loi khi lay tong so ban be: {e}")
        return 0

def parse_friends_from_page(driver):
    """
    Trich xuat thong tin ban be tu trang hien tai.
    
    Args:
        driver: Selenium WebDriver instance
        
    Returns:
        list: Danh sach ban be voi thong tin user_id/username va ten
    """
    friends_list = []
    
    try:
        # XPath chinh xac cho container ban be
        friends_container_xpath = "//*[@id='mount_0_0_n2']/div/div[1]/div/div[3]/div/div/div[1]/div[1]/div/div/div[4]/div/div/div/div/div/div/div/div[2]/div[3]"
        
        # Thu tim container bang XPath chinh xac
        try:
            container = WebDriverWait(driver, 5).until(
                EC.presence_of_element_located((By.XPATH, friends_container_xpath))
            )
            logger.debug(f" Tim thay container bang XPath chinh xac")
        except TimeoutException:
            # Fallback: tim container chua danh sach ban be
            logger.warning(" Khong tim thay container bang XPath chinh xac, thu tim bang class...")
            containers = driver.find_elements(By.XPATH, "//div[contains(@class, 'x1iyjqo2') or contains(@class, 'x1n2onr6')]")
            container = containers[0] if containers else None
            logger.debug(f" Tim thay {len(containers)} containers bang class name")
        
        if not container:
            logger.warning(" Khong tim thay container chua danh sach ban be")
            logger.debug(" Dang thu tim tat ca cac div co the chua ban be...")
            
            # Debug: Tim tat ca cac div co the chua ban be
            all_divs = driver.find_elements(By.XPATH, "//div[contains(@class, 'x')]")
            logger.debug(f" Tim thay {len(all_divs)} div elements voi class 'x'")
            
            # Thu tim cac container khac co the chua ban be
            possible_containers = driver.find_elements(By.XPATH, "//div[contains(text(), 'ban be') or contains(text(), 'friends')]")
            logger.debug(f" Tim thay {len(possible_containers)} elements chua text 'ban be' hoac 'friends'")
            
            return friends_list
        
        # Tim tat ca cac element ban be theo cau truc HTML chinh xac
        # Moi ban be nam trong div co class: x6s0dn4 x1obq294 x5a5i1n xde0f50 x15x8krk x1olyfxc x9f619 x78zum5 x1e56ztr xyamay9 xv54qhq x1l90r2v xf7dkkf x1gefphp
        friend_elements = container.find_elements(By.XPATH, ".//div[contains(@class, 'x6s0dn4') and contains(@class, 'x1obq294') and contains(@class, 'x5a5i1n') and contains(@class, 'xde0f50') and contains(@class, 'x15x8krk') and contains(@class, 'x1olyfxc') and contains(@class, 'x9f619') and contains(@class, 'x78zum5') and contains(@class, 'x1e56ztr') and contains(@class, 'xyamay9') and contains(@class, 'xv54qhq') and contains(@class, 'x1l90r2v') and contains(@class, 'xf7dkkf') and contains(@class, 'x1gefphp')]")
        
        # Fallback neu khong tim thay voi class chinh
        if len(friend_elements) == 0:
            logger.warning(" Khong tim thay voi class chinh, thu fallback...")
            friend_elements = container.find_elements(By.XPATH, ".//div[contains(@class, 'x6s0dn4') and contains(@class, 'x1obq294') and contains(@class, 'x5a5i1n') and contains(@class, 'xde0f50')]")
        
        # Fallback thu 2
        if len(friend_elements) == 0:
            logger.warning(" Khong tim thay voi fallback 1, thu fallback 2...")
            friend_elements = container.find_elements(By.XPATH, ".//div[contains(@class, 'x6s0dn4') and contains(@class, 'x1obq294') and contains(@class, 'x5a5i1n')]")
        
        # Fallback thu 3
        if len(friend_elements) == 0:
            logger.warning(" Khong tim thay voi fallback 2, thu fallback 3...")
            friend_elements = container.find_elements(By.XPATH, ".//div[contains(@class, 'x1iyjqo2') or contains(@class, 'x1n2onr6')]")
        
        logger.info(f" Tim thay {len(friend_elements)} elements ban be tren trang")
        
        # Debug: Hien thi mot vai ten tim thay
        if friend_elements:
            logger.info(" Sample elements tim thay:")
            for i, elem in enumerate(friend_elements[:3]):  # Chi hien thi 3 elements dau
                try:
                    # In ra HTML của element để debug
                    logger.info(f"   Element {i+1} HTML:")
                    logger.info(f"   {elem.get_attribute('outerHTML')[:500]}...")
                    
                    # Thử tìm tên bằng nhiều cách
                    name_text = ""
                    try:
                        name_span = elem.find_element(By.XPATH, ".//span[contains(@class, 'x193iq5w') and @dir='auto']")
                        name_text = name_span.text.strip()
                        logger.info(f"   Tìm thấy tên bằng cách 1: '{name_text}'")
                    except:
                        try:
                            name_span = elem.find_element(By.XPATH, ".//span[@dir='auto']")
                            name_text = name_span.text.strip()
                            logger.info(f"   Tìm thấy tên bằng cách 2: '{name_text}'")
                        except:
                            try:
                                name_span = elem.find_element(By.XPATH, ".//a[contains(@href, 'facebook.com/')]//span")
                                name_text = name_span.text.strip()
                                logger.info(f"   Tìm thấy tên bằng cách 3: '{name_text}'")
                            except:
                                logger.info(f"   Không tìm thấy tên bằng tất cả cách")
                    
                    # Thử tìm link
                    href = ""
                    try:
                        link = elem.find_element(By.XPATH, ".//a[contains(@href, 'facebook.com/')]")
                        href = link.get_attribute('href')
                        logger.info(f"   Tìm thấy link: '{href}'")
                    except:
                        logger.info(f"   Không tìm thấy link")
                    
                    logger.info(f"   Element {i+1}: name='{name_text}', href='{href}'")
                except Exception as e:
                    logger.info(f"   Element {i+1}: Lỗi debug: {str(e)}")
        
        for element in friend_elements:
            try:
                friend_info = {}
                
                # Tim ten tu span co dir="auto" va class chua x193iq5w (cau truc chinh xac)
                # Theo HTML: <span class="x193iq5w xeuugli x13faqbe x1vvkbs x1xmvt09 x1lliihq x1s928wv xhkezso x1gmr53x x1cpjm7i x1fgarty x1943h6x xudqn12 x676frb x1lkfr7t x1lbecb7 x1s688f xzsf02u" dir="auto">Đức Tình</span>
                name_spans = element.find_elements(By.XPATH, ".//span[contains(@class, 'x193iq5w') and contains(@class, 'xeuugli') and contains(@class, 'x13faqbe') and contains(@class, 'x1vvkbs') and contains(@class, 'x1xmvt09') and contains(@class, 'x1lliihq') and contains(@class, 'x1s928wv') and contains(@class, 'xhkezso') and contains(@class, 'x1gmr53x') and contains(@class, 'x1cpjm7i') and contains(@class, 'x1fgarty') and contains(@class, 'x1943h6x') and contains(@class, 'xudqn12') and contains(@class, 'x676frb') and contains(@class, 'x1lkfr7t') and contains(@class, 'x1lbecb7') and contains(@class, 'x1s688f') and contains(@class, 'xzsf02u') and @dir='auto']")
                
                # Fallback 1: Tim theo cau truc cu
                if not name_spans:
                    name_spans = element.find_elements(By.XPATH, ".//span[@dir='auto' and contains(@class, 'x193iq5w')]")
                
                # Fallback 2: Tim bat ky span nao co dir="auto"
                if not name_spans:
                    name_spans = element.find_elements(By.XPATH, ".//span[@dir='auto']")
                
                # Fallback 3: Tim span co class x193iq5w
                if not name_spans:
                    name_spans = element.find_elements(By.XPATH, ".//span[contains(@class, 'x193iq5w')]")
                
                for name_span in name_spans:
                    name_text = name_span.text.strip()
                    # Loc bo cac text khong phai ten (cong viec, dia diem, etc.)
                    if (name_text and len(name_text) > 1 and len(name_text) < 100 and 
                        not any(keyword in name_text.lower() for keyword in ['tai', 'postdoctoral', 'research', 'fellow', 'central', 'academia', 'sinica'])):
                        friend_info['name'] = name_text
                        logger.debug(f" Tim thay ten: {name_text}")
                        break
                
                # Tim link profile de lay username tu href
                # Theo HTML: <a class="x1i10hfl xjbqb8w x1ejq31n x18oe1m7 x1sy0etr xstzfhl x972fbf x10w94by x1qhh985 x14e42zd x9f619 x1ypdohk xt0psk2 x3ct3a4 xdj266r x14z9mp xat24cr x1lziwak xexx8yu xyri2b x18d9i69 x1c1uobl x16tdsg8 x1hl2dhg xggy1nq x1a2a7pz x1heor9g xkrqix3 x1sur9pj x1s688f" href="https://www.facebook.com/chuotneeee18" role="link" tabindex="0">
                profile_links = element.find_elements(By.XPATH, ".//a[contains(@href, 'facebook.com/') and not(contains(@href, 'friends_mutual')) and not(contains(@href, 'friends/'))]")
                for link in profile_links:
                    href = link.get_attribute('href')
                    if href and 'facebook.com' in href:
                        # Trich xuat username tu URL
                        if '/profile.php?id=' in href:
                            user_id = href.split('id=')[1].split('&')[0]
                            if user_id.isdigit():
                                friend_info['user_id'] = user_id
                                logger.debug(f" Tim thay user_id: {user_id}")
                                break
                        else:
                            # Lay phan cuoi cua URL lam username
                            username = href.rstrip('/').split('/')[-1]
                            if username and username not in ['friends', 'me', ''] and len(username) > 2:
                                friend_info['username'] = username
                                logger.debug(f" Tim thay username: {username}")
                                break
                
                # Chi them vao danh sach neu co it nhat mot thong tin va tranh trung lap
                if friend_info.get('name') or friend_info.get('user_id') or friend_info.get('username'):
                    # Tranh trung lap - kiem tra chinh xac hon
                    is_duplicate = False
                    for existing_friend in friends_list:
                        # Kiem tra trung ten (chinh xac)
                        if friend_info.get('name') and existing_friend.get('name') and friend_info.get('name') == existing_friend.get('name'):
                            is_duplicate = True
                            break
                        # Kiem tra trung user_id
                        if friend_info.get('user_id') and existing_friend.get('user_id') and friend_info.get('user_id') == existing_friend.get('user_id'):
                            is_duplicate = True
                            break
                        # Kiem tra trung username
                        if friend_info.get('username') and existing_friend.get('username') and friend_info.get('username') == existing_friend.get('username'):
                            is_duplicate = True
                            break
                    
                    if not is_duplicate:
                        friends_list.append(friend_info)
                        logger.debug(f" Da them ban be: {friend_info}")
                    else:
                        logger.debug(f" Bo qua ban be trung lap: {friend_info}")
                
            except Exception as e:
                logger.debug(f" Loi khi parse mot element ban be: {e}")
                continue
        
        logger.info(f" Da trich xuat {len(friends_list)} ban be tu trang")
        return friends_list
        
    except Exception as e:
        logger.error(f" Loi khi parse ban be tu trang: {e}")
        return friends_list

def short_scroll(driver, scroll_distance=200):
    """
    Cuon xuong mot doan de tai them ban be.
    
    Args:
        driver: Selenium WebDriver instance
        scroll_distance (int): Khoang cach cuon (pixel), mac dinh 200px
    """
    driver.execute_script(f"window.scrollBy(0, {scroll_distance});")
    time.sleep(0.3)  # Tăng thời gian chờ từ 0.2 lên 0.3

def wait_for_friends_table(driver, timeout=10):
    """
    Doi cho bang danh sach ban be xuat hien.
    
    Args:
        driver: Selenium WebDriver instance
        timeout (int): Thoi gian cho toi da (giay)
        
    Returns:
        bool: True neu tim thay bang, False neu timeout
    """
    try:
        # XPath chinh xac cho container ban be
        friends_container_xpath = "//*[@id='mount_0_0_n2']/div/div[1]/div/div[3]/div/div/div[1]/div[1]/div/div/div[4]/div/div/div/div/div/div/div/div[2]/div[3]"
        
        logger.info(" Dang doi bang danh sach ban be xuat hien...")
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.XPATH, friends_container_xpath))
        )
        logger.info(" Da tim thay bang danh sach ban be!")
        return True
        
    except TimeoutException:
        logger.warning(" Timeout khi doi bang danh sach ban be")
        return False

def get_friends_from_driver(driver, output_file="friends_list.json"):
    """
    Ham chinh de lay danh sach ban be tu Facebook.
    
    Args:
        driver: Selenium WebDriver instance (da dang nhap Facebook)
        output_file (str): Ten file de luu ket qua
        
    Returns:
        dict: Thong tin ve ban be da lay duoc
    """
    logger.info(" Bat dau lay danh sach ban be tu Facebook...")
    
    try:
        # Truy cap trang ban be
        logger.info(" Dang truy cap trang ban be...")
        driver.get("https://www.facebook.com/me/friends/")
        
        # Doi trang load
        time.sleep(5)
        
        # Lay tong so ban be
        total_friends = get_total_friends_count(driver)
        
        # Cuon xuong de bang ban be xuat hien
        logger.info(" Cuon xuong de bang ban be xuat hien...")
        scroll_to_load_friends(driver, pause_time=0.2, max_scroll=3)
        
        # Doi bang ban be xuat hien
        if not wait_for_friends_table(driver, timeout=10):
            logger.warning(" Khong tim thay bang ban be, thu tiep tuc...")
        
        all_friends = []
        scroll_count = 0
        max_scrolls = 1000  # Tang len de khong gioi han so lan cuon
        no_new_friends_count = 0
        consecutive_empty_scrolls = 0  # Dem so lan cuon lien tiep khong co ban be moi
        
        logger.info(" Bat dau thu thap danh sach ban be...")
        
        # Test parse ngay lap tuc de debug
        test_friends = parse_friends_from_page(driver)
        logger.info(f" Test parse dau tien: {len(test_friends)} ban be")
        
        while scroll_count < max_scrolls:
            # Parse ban be tu trang hien tai
            current_friends = parse_friends_from_page(driver)
            
            # Dem so ban be moi (khong trung lap)
            new_friends = []
            for friend in current_friends:
                is_new = True
                for existing_friend in all_friends:
                    # Kiem tra trung ten
                    if friend.get('name') and existing_friend.get('name') and friend.get('name') == existing_friend.get('name'):
                        is_new = False
                        break
                    # Kiem tra trung user_id
                    if friend.get('user_id') and existing_friend.get('user_id') and friend.get('user_id') == existing_friend.get('user_id'):
                        is_new = False
                        break
                    # Kiem tra trung username
                    if friend.get('username') and existing_friend.get('username') and friend.get('username') == existing_friend.get('username'):
                        is_new = False
                        break
                
                if is_new:
                    new_friends.append(friend)
            
            # Them ban be moi vao danh sach
            all_friends.extend(new_friends)
            
            logger.info(f" Hien tai: {len(all_friends)} ban be (Moi: +{len(new_friends)})")
            
            # Kiem tra dieu kien dung
            if len(new_friends) == 0:
                no_new_friends_count += 1
                consecutive_empty_scrolls += 1
                
                # Dung neu khong co ban be moi trong 10 lan cuon lien tiep
                if consecutive_empty_scrolls >= 10:
                    logger.info(" Khong co ban be moi sau 10 lan cuon lien tiep  dung lai.")
                    break
                    
                # Hoac dung neu da lay duoc 95% tong so ban be
                if total_friends > 0 and len(all_friends) >= total_friends * 0.95:
                    logger.info(f" Da lay duoc 95% tong so ban be ({len(all_friends)}/{total_friends})  dung lai.")
                    break
            else:
                no_new_friends_count = 0
                consecutive_empty_scrolls = 0  # Reset counter khi co ban be moi
            
            # Cuon xuong de tai them ban be
            short_scroll(driver, scroll_distance=200)  # Cuon 200px moi lan
            scroll_count += 1
            
            # Log tien do moi 10 lan cuon
            if scroll_count % 10 == 0:
                logger.info(f" Da cuon {scroll_count}/{max_scrolls} lan, hien tai co {len(all_friends)} ban be")
        
        # Luu ket qua (luon luu, ke ca khi rong de debug)
        # De-dup cuoi cung: uu tien user_id > username > name
        unique_friends = []
        seen_keys = set()
        for friend in all_friends:
            key = (
                friend.get('user_id') or '',
                friend.get('username') or '',
                friend.get('name') or ''
            )
            if key in seen_keys:
                continue
            seen_keys.add(key)
            unique_friends.append(friend)

        removed_duplicates = len(all_friends) - len(unique_friends)
        if removed_duplicates > 0:
            logger.info(f" Loai bo trung lap: {removed_duplicates} ban be (giu {len(unique_friends)})")

        result = {
            "total_friends": total_friends,
            "friends_found": len(unique_friends),
            "friends": unique_friends,
            "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "debug_info": {
                "scroll_count": scroll_count,
                "max_scrolls": max_scrolls,
                "no_new_friends_count": no_new_friends_count,
                "consecutive_empty_scrolls": consecutive_empty_scrolls
            }
        }
        
        # Luon luu file de debug
        try:
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            
            if all_friends:
                logger.info(f" Da luu {len(all_friends)} ban be vao file: {output_file}")
            else:
                logger.warning(f" Khong lay duoc ban be nao, nhung van luu file debug: {output_file}")
                logger.warning(f" Debug info: scroll_count={scroll_count}, total_friends={total_friends}")
        except Exception as e:
            logger.error(f" Loi khi luu file: {e}")
        
        logger.info(" Hoan thanh lay danh sach ban be!")
        return result
        
    except Exception as e:
        logger.error(f" Loi khi lay danh sach ban be: {e}")
        
        # Luu file debug ngay ca khi co loi
        error_result = {
            "total_friends": 0,
            "friends_found": 0,
            "friends": [],
            "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "error": str(e),
            "debug_info": {
                "scroll_count": 0,
                "max_scrolls": 50,
                "no_new_friends_count": 0
            }
        }
        
        try:
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(error_result, f, ensure_ascii=False, indent=2)
            logger.info(f" Da luu file debug voi loi: {output_file}")
        except Exception as save_error:
            logger.error(f" Khong the luu file debug: {save_error}")
        
        return None

# ========== STANDALONE EXECUTION ==========

if __name__ == "__main__":
    from utils.use_cookies import use_facebook_cookies
    
    print("="*70)
    print("FACEBOOK FRIENDS SCRAPER - CONG CU LAY DANH SACH BAN BE")
    print("="*70)
    
    # Su dung cookies de dang nhap
    cookies_file = 'facebook_cookies.json'
    
    print("\n Dang dang nhap Facebook bang cookies...")
    driver = use_facebook_cookies(cookies_file, stay_open=False)
    
    if not driver:
        print("\n Khong the dang nhap Facebook!")
        print(" Hay chay: python utils/get_cookies.py")
        exit(1)
    
    try:
        # Lay danh sach ban be
        result = get_friends_from_driver(driver, "friends_list.json")
        
        if result:
            print(f"\n KET QUA:")
            print(f"    Tong so ban be: {result['total_friends']}")
            print(f"    Da lay duoc: {result['friends_found']}")
            print(f"    File luu: friends_list.json")
        else:
            print("\n Khong lay duoc danh sach ban be!")
    
    finally:
        driver.quit()
        print("\n Da dong trinh duyet.")
