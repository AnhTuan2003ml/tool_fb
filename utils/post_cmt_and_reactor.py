import time
import os
import re
import random
import json
import hashlib
from datetime import datetime
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException, ElementClickInterceptedException
from utils.dictionary import apply_dictionary

def remove_emoji(text):
    """
    Loại bỏ emoji và ký tự ngoài BMP từ text vì ChromeDriver chỉ hỗ trợ BMP.
    
    Args:
        text: Chuỗi văn bản có thể chứa emoji
        
    Returns:
        str: Chuỗi văn bản đã loại bỏ emoji
    """
    if not text:
        return text
    
    # Regex để match emoji và ký tự ngoài BMP (U+10000 trở lên)
    emoji_pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"  # emoticons
        "\U0001F300-\U0001F5FF"  # symbols & pictographs
        "\U0001F680-\U0001F6FF"  # transport & map symbols
        "\U0001F1E0-\U0001F1FF"  # flags (iOS)
        "\U00002500-\U00002BEF"  # chinese char
        "\U00002702-\U000027B0"
        "\U000024C2-\U0001F251"
        "\U0001f926-\U0001f937"
        "\U00010000-\U0010ffff"
        "\u2640-\u2642"
        "\u2600-\u2B55"
        "\u200d"
        "\u23cf"
        "\u23e9"
        "\u231a"
        "\ufe0f"  # dingbats
        "\u3030"
        "]+",
        flags=re.UNICODE
    )
    return emoji_pattern.sub('', text).strip()

def log_interaction_to_file(post_id, reaction_type, comment_content=None, image_path=None, sticker_category=None, gif_category=None, success=True, error_msg=None, profile_id=None):
    """
    Ghi log tương tác vào file JSON sau mỗi lần tương tác xong.
    
    Args:
        post_id: ID của bài viết
        reaction_type: Loại reaction
        comment_content: Nội dung comment
        image_path: Đường dẫn ảnh
        sticker_category: Từ khóa sticker
        gif_category: Từ khóa GIF
        success: True nếu thành công, False nếu thất bại
        error_msg: Thông báo lỗi nếu có
        profile_id: ID của profile (nếu có)
    """
    try:
        # Tạo thư mục logs nếu chưa có
        log_dir = "_internal/logs"
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)
        
        # Tạo tên file log theo ngày
        today = datetime.now().strftime("%Y%m%d")
        log_file = os.path.join(log_dir, f"interactions_{today}.json")
        
        # Đọc dữ liệu hiện có nếu file đã tồn tại
        interactions = []
        if os.path.exists(log_file):
            try:
                with open(log_file, 'r', encoding='utf-8') as f:
                    interactions = json.load(f)
            except:
                interactions = []
        
        # Tạo entry mới
        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "post_id": post_id,
            "reaction_type": reaction_type,
            "comment_content": comment_content,
            "image_path": image_path,
            "sticker_category": sticker_category,
            "gif_category": gif_category,
            "success": success,
            "error_msg": error_msg,
            "profile_id": profile_id
        }
        
        # Thêm entry mới
        interactions.append(entry)
        
        # Ghi lại vào file
        with open(log_file, 'w', encoding='utf-8') as f:
            json.dump(interactions, f, ensure_ascii=False, indent=2)
        
    except Exception as e:
        print(f"⚠️ Lỗi khi ghi log tương tác: {e}")

def _extract_local_image_paths_from_text(text: str):
    """
    Trích xuất các đường dẫn ảnh LOCAL từ text (ưu tiên hỗ trợ Windows path).
    Hỗ trợ các phần mở rộng phổ biến: .png, .jpg, .jpeg, .gif, .bmp, .webp
    """
    if not text:
        return []
    # Windows absolute paths: C:\folder\file.png hoặc với khoảng trắng
    windows_path_regex = r'([a-zA-Z]:\\\\[^\s"|<>:*?]+?\.(?:png|jpg|jpeg|gif|bmp|webp))'
    # Cho phép cả dạng dùng / (ít gặp trên Windows nhưng vẫn xử lý)
    windows_slash_regex = r'([a-zA-Z]:\/[^\s"|<>:*?]+?\.(?:png|jpg|jpeg|gif|bmp|webp))'
    # file URI
    file_uri_regex = r'(file:\/\/\/[^\s"|<>:*?]+?\.(?:png|jpg|jpeg|gif|bmp|webp))'

    matches = []
    for rgx in (windows_path_regex, windows_slash_regex, file_uri_regex):
        for m in re.findall(rgx, text, flags=re.IGNORECASE):
            matches.append(m)

    # Làm sạch và chuẩn hóa backslash
    cleaned = []
    for p in matches:
        p = p.strip()
        if p.lower().startswith('file:///'):
            # chuyển file:///C:/path/to/img.png -> C:\path\to\img.png
            local = p[8:]  # sau file:///
            local = local.replace('/', '\\')
            cleaned.append(local)
        else:
            # Chuẩn hóa thành backslash Windows
            if '\\\\' in p:
                # từ chuỗi escape -> backslash thật
                p = p.replace('\\\\', '\\')
            cleaned.append(p)
    # Chỉ giữ những path tồn tại
    existing = [p for p in cleaned if os.path.isfile(p)]
    return existing

def attach_image_from_path(driver, image_path: str, timeout: int = 8) -> bool:
    """
    Đính kèm một ảnh LOCAL theo đường dẫn đã cho:
    1) Click vào vùng mở hộp thoại ảnh (theo selector được cung cấp)
    2) Tìm input[type=file] và send_keys đường dẫn ảnh để đính kèm

    Lưu ý: Không thể thao tác hộp thoại chọn file của hệ điều hành bằng Selenium.
    Cách đúng là tìm input[type=file] rồi send_keys đường dẫn local đến file đó.
    """
    if not image_path:
        return False
    if not os.path.isfile(image_path):
        print(f"❌ Ảnh không tồn tại: {image_path}")
        return False

    # Cố gắng click vào khu vực mở dialog theo selector bạn cung cấp
    possible_selectors = [
        'div.x1ey2m1c.xtijo5x.x1o0tod.xg01cxk.x47corl.x10l6tqk.x13vifvy.x1ebt8du.x19991ni.x1dhq9h.x1iwo8zk.x1033uif.x179ill4.x1b60jn0[role="none"][data-visualcompletion="ignore"]',
        'div[role="none"][data-visualcompletion="ignore"][style*="inset"]'
    ]
    clicked = False
    for sel in possible_selectors:
        try:
            area = WebDriverWait(driver, timeout).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, sel))
            )
            area.click()
            clicked = True
            break
        except TimeoutException:
            continue
        except Exception:
            continue

    # Dù click không thành, vẫn thử tìm input file (nhiều khi có sẵn trong DOM)
    file_input = None
    try:
        file_input = WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, 'input[type="file"]'))
        )
    except TimeoutException:
        # Thử selector khác đặc thù cho image accept
        try:
            file_input = WebDriverWait(driver, 3).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, 'input[type="file"][accept*="image"]'))
            )
        except TimeoutException:
            print("❌ Không tìm thấy input[type=file] để đính kèm ảnh")
            return False

    try:
        file_input.send_keys(image_path)
        print(f"✅ Đã đính kèm ảnh: {image_path}")
        return True
    except Exception as e:
        print(f"❌ Lỗi khi đính kèm ảnh: {e}")
        return False

def send_sticker_by_category(driver, category: str, timeout: int = 10, context_element=None, post_id: str = None) -> bool:
    """
    Mở UI nhãn dán, tìm kiếm theo 'category' và chọn ngẫu nhiên một nhãn dán để chèn vào ô bình luận.
    
    Args:
        driver: Selenium WebDriver instance
        category: Từ khóa tìm kiếm sticker
        timeout: Timeout cho các thao tác
        context_element: Element context (comment box)
        post_id: ID của bài viết (để seed random, đảm bảo mỗi bài viết random sticker riêng)
    """
    if not category:
        return False
    
    # Nếu có post_id, seed random dựa trên post_id để đảm bảo mỗi bài viết random sticker riêng
    if post_id:
        post_id_hash = int(hashlib.md5(str(post_id).encode()).hexdigest()[:8], 16)
        random.seed(post_id_hash)
    # Mở popover sticker thông qua nhiều selector khác nhau (UI Facebook liên tục thay đổi)
    sticker_selectors = [
        (By.CSS_SELECTOR, 'span.html-span div[role="button"][aria-label="Bình luận bằng nhãn dán"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-label="Bình luận bằng nhãn dán"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-label="Comment with a sticker"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-label="Chèn nhãn dán"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-label="Chọn nhãn dán"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-label*="nhãn dán"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-label*="Nhãn dán"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-label*="sticker"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-label*="Sticker"]'),
        (By.XPATH, './/div[@role="button" and contains(translate(@aria-label, "NHÃN DÁNSTICKER", "nhãn dánsticker"), "nhãn dán") and not(contains(translate(@aria-label, "AVATAR", "avatar"), "avatar"))]'),
        (By.XPATH, './/div[@role="button" and contains(translate(@aria-label, "STICKER", "sticker"), "sticker") and not(contains(translate(@aria-label, "AVATAR", "avatar"), "avatar"))]'),
        (By.XPATH, './/button[@aria-label="Bình luận bằng nhãn dán"]'),
        (By.XPATH, './/button[contains(translate(@aria-label, "STICKER", "sticker"), "sticker") and not(contains(translate(@aria-label, "AVATAR", "avatar"), "avatar"))]'),
        (By.CSS_SELECTOR, 'div[aria-expanded="true"][aria-label="Bình luận bằng nhãn dán"]')
    ]

    def _find_clickable_button(roots):
        deadline = time.time() + timeout
        while time.time() < deadline:
            for root in roots:
                if root is None:
                    continue
                for by, query in sticker_selectors:
                    try:
                        elements = root.find_elements(by, query)
                    except StaleElementReferenceException:
                        continue
                    except Exception:
                        continue
                    for element in elements:
                        try:
                            if element.is_displayed() and element.is_enabled():
                                # Loại trừ button "Bình luận bằng nhãn dán avatar"
                                # Kiểm tra aria-label của element
                                aria_label = ''
                                try:
                                    aria_label = element.get_attribute('aria-label') or ''
                                except Exception:
                                    pass
                                
                                # Nếu element không có aria-label, kiểm tra tất cả element con có role="button"
                                if not aria_label:
                                    try:
                                        child_buttons = element.find_elements(By.XPATH, './/div[@role="button"] | .//button')
                                        for child_button in child_buttons:
                                            try:
                                                child_aria_label = child_button.get_attribute('aria-label') or ''
                                                if child_aria_label:
                                                    aria_label = child_aria_label
                                                    break
                                            except Exception:
                                                continue
                                    except Exception:
                                        pass
                                
                                # Loại trừ nếu có chứa "avatar"
                                if aria_label and 'avatar' in aria_label.lower():
                                    continue
                                
                                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
                                return element
                        except StaleElementReferenceException:
                            continue
            time.sleep(0.3)
        return None

    search_roots = []
    if context_element is not None:
        search_roots.append(context_element)
        try:
            ancestor_form = context_element.find_element(By.XPATH, './/ancestor-or-self::form')
            if ancestor_form is not None and ancestor_form not in search_roots:
                search_roots.append(ancestor_form)
        except Exception:
            pass
        try:
            composer_root = context_element.find_element(By.XPATH, './/ancestor::div[@role="presentation"]')
            if composer_root is not None and composer_root not in search_roots:
                search_roots.append(composer_root)
        except Exception:
            pass
    search_roots.append(driver)

    sticker_button = _find_clickable_button(search_roots)
    if not sticker_button:
        print("❌ Không thể mở trình chọn nhãn dán")
        return False

    try:
        sticker_button.click()
    except Exception as e:
        print(f"❌ Lỗi khi click mở nhãn dán: {e}")
        return False

    # Thu thập các vùng chứa popover sticker sau khi mở
    sticker_roots = []
    container_selectors = [
        (By.CSS_SELECTOR, 'div[role="dialog"]'),
        (By.CSS_SELECTOR, 'div[role="menu"]'),
        (By.CSS_SELECTOR, 'div[aria-label*="nhãn dán"]'),
        (By.CSS_SELECTOR, 'div[aria-label*="Nhãn dán"]'),
        (By.CSS_SELECTOR, 'div[aria-label*="sticker"]'),
        (By.CSS_SELECTOR, 'div[aria-label*="Sticker"]'),
        (By.CSS_SELECTOR, 'div[data-pagelet*="Sticker"]'),
        (By.CSS_SELECTOR, 'div[data-pagelet*="sticker"]')
    ]
    for by, query in container_selectors:
        try:
            elements = driver.find_elements(by, query)
        except Exception:
            continue
        for element in elements:
            try:
                if element.is_displayed():
                    sticker_roots.append(element)
            except StaleElementReferenceException:
                continue
    # Ưu tiên vùng gần comment box
    if context_element is not None:
        try:
            context_popovers = context_element.find_elements(By.XPATH, './/following::div[@role="dialog"]')
            for element in context_popovers:
                try:
                    if element.is_displayed() and element not in sticker_roots:
                        sticker_roots.append(element)
                except StaleElementReferenceException:
                    continue
        except Exception:
            pass
    if not sticker_roots:
        sticker_roots.append(driver)

    def _find_search_input():
        search_selectors = [
            'input[aria-label="Tìm kiếm Sticker"]',
            'input[aria-label="Tìm kiếm nhãn dán"]',
            'input[aria-label="Search stickers"]',
            'input[aria-label*="Sticker"]',
            'input[placeholder="Tìm kiếm"]',
            'input[placeholder="Tìm kiếm nhãn dán"]',
            'input[placeholder="Tìm kiếm Sticker"]',
            'input[placeholder="Search stickers"]',
            'input[type="search"]',
            'input[data-testid="sticker_search_input"]',
            'input[data-testid="search_input"]',
            'input[role="combobox"]',
            'input[role="combobox"][aria-label="Tìm kiếm Sticker"]'
        ]
        for root in sticker_roots:
            for sel in search_selectors:
                try:
                    candidates = root.find_elements(By.CSS_SELECTOR, sel)
                except Exception:
                    continue
                for candidate in candidates:
                    try:
                        if candidate.is_displayed() and candidate.is_enabled():
                            return candidate
                    except StaleElementReferenceException:
                        continue
        return None

    def _click_search_toggle():
        toggle_selectors = [
            (By.CSS_SELECTOR, 'div[aria-label="Tìm kiếm nhãn dán"]'),
            (By.CSS_SELECTOR, 'div[aria-label="Tìm kiếm Sticker"]'),
            (By.CSS_SELECTOR, 'div[aria-label="Search stickers"]'),
            (By.CSS_SELECTOR, 'div[aria-label*="Tìm kiếm"][role="button"]'),
            (By.CSS_SELECTOR, 'div[aria-label*="Search"][role="button"]'),
            (By.CSS_SELECTOR, 'div[role="button"][aria-label*="nhãn dán"] svg[aria-hidden="true"]'),
        ]
        for root in sticker_roots:
            for by, query in toggle_selectors:
                try:
                    elements = root.find_elements(by, query)
                except Exception:
                    continue
                for element in elements:
                    try:
                        clickable = element if element.tag_name.lower() == 'div' else element.find_element(By.XPATH, './ancestor-or-self::div[@role="button"]')
                    except Exception:
                        clickable = element
                    try:
                        if clickable.is_displayed() and clickable.is_enabled():
                            clickable.click()
                            time.sleep(0.2)
                            return True
                    except (StaleElementReferenceException, ElementClickInterceptedException):
                        continue
        return False

    # Chờ xuất hiện input tìm kiếm, thử nhấn icon tìm kiếm nếu cần
    search_input = None
    deadline = time.time() + timeout
    toggle_clicked = False
    while time.time() < deadline and search_input is None:
        search_input = _find_search_input()
        if search_input is None and not toggle_clicked:
            toggle_clicked = _click_search_toggle()
        if search_input is None:
            time.sleep(0.3)

    if search_input:
        try:
            driver.execute_script("arguments[0].focus();", search_input)
        except Exception:
            pass
        try:
            search_input.clear()
        except Exception:
            pass
        try:
            search_input.send_keys(category)
            # Tăng thời gian đợi để kết quả tìm kiếm xuất hiện đầy đủ
            time.sleep(3.5)
        except Exception as e:
            print(f"❌ Lỗi khi nhập từ khóa sticker: {e}")
            return False
    else:
        print("⚠ Không tìm thấy ô tìm kiếm nhãn dán, sẽ chọn sticker ngẫu nhiên trong danh sách hiện có")

    def _attempt_click(element, max_retry: int = 2) -> bool:
        for attempt in range(max_retry):
            try:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
            except Exception:
                pass
            try:
                WebDriverWait(driver, 2).until(lambda d: element.is_displayed() and element.is_enabled())
            except Exception:
                pass
            try:
                ActionChains(driver).move_to_element(element).pause(0.05).click().perform()
                return True
            except ElementClickInterceptedException:
                try:
                    time.sleep(0.2)
                    continue
                except Exception:
                    continue
            except Exception:
                try:
                    driver.execute_script("arguments[0].focus();", element)
                except Exception:
                    pass
            try:
                driver.execute_script("arguments[0].click();", element)
                return True
            except Exception:
                time.sleep(0.2)
        return False

    # Chờ danh sách kết quả và chọn ngẫu nhiên 1 sticker
    try:
        # Tìm container cụ thể chứa danh sách sticker: div với class "x78zum5 xdt5ytf x1iyjqo2 x1n2onr6"
        sticker_list_container = None
        container_selectors = [
            (By.CSS_SELECTOR, 'div.x78zum5.xdt5ytf.x1iyjqo2.x1n2onr6'),
            (By.XPATH, './/div[contains(@class, "x78zum5") and contains(@class, "xdt5ytf") and contains(@class, "x1iyjqo2") and contains(@class, "x1n2onr6")]'),
        ]
        for root in sticker_roots:
            for by, query in container_selectors:
                try:
                    found = root.find_elements(by, query)
                    for element in found:
                        try:
                            if element.is_displayed():
                                # Kiểm tra xem container có chứa role="list" không (danh sách sticker)
                                list_elements = element.find_elements(By.CSS_SELECTOR, 'div[role="list"]')
                                if list_elements:
                                    sticker_list_container = element
                                    break
                        except StaleElementReferenceException:
                            continue
                    if sticker_list_container:
                        break
                except Exception:
                    continue
            if sticker_list_container:
                break
        
        # Nếu không tìm thấy container cụ thể, tìm trong toàn bộ driver
        if not sticker_list_container:
            for by, query in container_selectors:
                try:
                    found = driver.find_elements(by, query)
                    for element in found:
                        try:
                            if element.is_displayed():
                                list_elements = element.find_elements(By.CSS_SELECTOR, 'div[role="list"]')
                                if list_elements:
                                    sticker_list_container = element
                                    break
                        except StaleElementReferenceException:
                            continue
                    if sticker_list_container:
                        break
                except Exception:
                    continue
        
        candidate_selectors = [
            'div[role="listitem"] div[role="button"]',
            'div[role="gridcell"] div[role="button"]',
            'div[role="button"][tabindex="0"]',
            'div[role="button"][data-visualcompletion="ignore-dynamic"]',
            '[data-store*="sticker_id"][role="button"]'
        ]
        candidates = []
        
        # Ưu tiên tìm trong container cụ thể nếu có
        if sticker_list_container:
            for sel in candidate_selectors:
                try:
                    found = sticker_list_container.find_elements(By.CSS_SELECTOR, sel)
                except Exception:
                    continue
                for element in found:
                    try:
                        if element.is_displayed():
                            candidates.append(element)
                    except StaleElementReferenceException:
                        continue
        
        # Nếu không tìm thấy trong container cụ thể, tìm trong sticker_roots
        if not candidates:
            for root in sticker_roots:
                for sel in candidate_selectors:
                    try:
                        found = root.find_elements(By.CSS_SELECTOR, sel)
                    except Exception:
                        continue
                    for element in found:
                        try:
                            if element.is_displayed():
                                candidates.append(element)
                        except StaleElementReferenceException:
                            continue
                if candidates:
                    break
        
        # Fallback: tìm trong toàn bộ driver nếu vẫn không có
        if not candidates:
            for sel in candidate_selectors:
                try:
                    found = driver.find_elements(By.CSS_SELECTOR, sel)
                    candidates.extend([el for el in found if el.is_displayed()])
                except Exception:
                    continue
        unique_candidates = []
        for candidate in candidates:
            if candidate not in unique_candidates:
                unique_candidates.append(candidate)
        candidates = unique_candidates
        if not candidates:
            print("❌ Không tìm thấy nhãn dán nào sau khi tìm kiếm")
            return False
        random.shuffle(candidates)
        for candidate in candidates:
            try:
                clickable = candidate
                if candidate.tag_name.lower() != 'div' or candidate.get_attribute('role') != 'button':
                    try:
                        clickable = candidate.find_element(By.XPATH, './ancestor-or-self::div[@role="button"][1]')
                    except Exception:
                        clickable = candidate
                if _attempt_click(clickable):
                    print(f"✅ Đã chọn một nhãn dán cho chủ đề: {category}")
                    return True
            except StaleElementReferenceException:
                continue
        print("❌ Không thể click vào bất kỳ nhãn dán nào (bị chặn bởi popup khác?)")
        return False
    except Exception as e:
        print(f"❌ Lỗi khi chọn nhãn dán: {e}")
        return False

def send_gif_by_category(driver, category: str, timeout: int = 10, context_element=None, post_id: str = None) -> bool:
    """
    Mở UI GIF, tìm kiếm theo 'category' và chọn ngẫu nhiên một GIF để chèn vào ô bình luận.
    
    Args:
        driver: Selenium WebDriver instance
        category: Từ khóa tìm kiếm GIF
        timeout: Timeout cho các thao tác
        context_element: Element context (comment box)
        post_id: ID của bài viết (để seed random, đảm bảo mỗi bài viết random GIF riêng)
    """
    if not category:
        return False
    
    # Nếu có post_id, seed random dựa trên post_id để đảm bảo mỗi bài viết random GIF riêng
    if post_id:
        post_id_hash = int(hashlib.md5(str(post_id).encode()).hexdigest()[:8], 16)
        random.seed(post_id_hash)
    
    # Tìm và click vào button "Bình luận bằng file GIF"
    gif_button_selectors = [
        (By.CSS_SELECTOR, 'div[role="button"][aria-label="Bình luận bằng file GIF"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-label="Comment with a GIF"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-label*="GIF"]'),
        (By.CSS_SELECTOR, 'div[role="button"][aria-expanded="true"][aria-label*="GIF"]'),
        (By.XPATH, './/div[@role="button" and contains(@aria-label, "GIF")]'),
        (By.CSS_SELECTOR, 'div[aria-expanded="false"][aria-label="Bình luận bằng file GIF"]')
    ]
    
    def _find_gif_button(roots):
        deadline = time.time() + timeout
        while time.time() < deadline:
            for root in roots:
                if root is None:
                    continue
                for by, query in gif_button_selectors:
                    try:
                        elements = root.find_elements(by, query)
                    except StaleElementReferenceException:
                        continue
                    except Exception:
                        continue
                    for element in elements:
                        try:
                            if element.is_displayed() and element.is_enabled():
                                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
                                return element
                        except StaleElementReferenceException:
                            continue
            time.sleep(0.3)
        return None
    
    search_roots = []
    if context_element is not None:
        search_roots.append(context_element)
        try:
            ancestor_form = context_element.find_element(By.XPATH, './/ancestor-or-self::form')
            if ancestor_form is not None and ancestor_form not in search_roots:
                search_roots.append(ancestor_form)
        except Exception:
            pass
        try:
            composer_root = context_element.find_element(By.XPATH, './/ancestor::div[@role="presentation"]')
            if composer_root is not None and composer_root not in search_roots:
                search_roots.append(composer_root)
        except Exception:
            pass
    search_roots.append(driver)
    
    gif_button = _find_gif_button(search_roots)
    if not gif_button:
        print("❌ Không thể mở trình chọn GIF")
        return False
    
    try:
        gif_button.click()
        time.sleep(1)
    except Exception as e:
        print(f"❌ Lỗi khi click mở GIF: {e}")
        return False
    
    # Thu thập các vùng chứa popover GIF sau khi mở
    gif_roots = []
    container_selectors = [
        (By.CSS_SELECTOR, 'div[role="dialog"]'),
        (By.CSS_SELECTOR, 'div[role="menu"]'),
        (By.CSS_SELECTOR, 'div[aria-label*="GIF"]'),
        (By.CSS_SELECTOR, 'div[data-pagelet*="GIF"]'),
        (By.CSS_SELECTOR, 'div[data-pagelet*="gif"]'),
    ]
    for by, query in container_selectors:
        try:
            elements = driver.find_elements(by, query)
        except Exception:
            continue
        for element in elements:
            try:
                if element.is_displayed():
                    gif_roots.append(element)
            except StaleElementReferenceException:
                continue
    # Ưu tiên vùng gần comment box
    if context_element is not None:
        try:
            context_popovers = context_element.find_elements(By.XPATH, './/following::div[@role="dialog"]')
            for element in context_popovers:
                try:
                    if element.is_displayed() and element not in gif_roots:
                        gif_roots.append(element)
                except StaleElementReferenceException:
                    continue
        except Exception:
            pass
    if not gif_roots:
        gif_roots.append(driver)
    
    # Tìm input tìm kiếm GIF
    def _find_search_input():
        search_selectors = [
            'input[aria-label="Tìm kiếm GIF"]',
            'input[aria-label="Search GIF"]',
            'input[aria-label*="GIF"]',
            'input[placeholder="Tìm kiếm"]',
            'input[placeholder="Search"]',
            'input[type="text"][role="combobox"]',
            'input[role="combobox"][aria-label="Tìm kiếm GIF"]'
        ]
        for root in gif_roots:
            for sel in search_selectors:
                try:
                    candidates = root.find_elements(By.CSS_SELECTOR, sel)
                except Exception:
                    continue
                for candidate in candidates:
                    try:
                        if candidate.is_displayed() and candidate.is_enabled():
                            return candidate
                    except StaleElementReferenceException:
                        continue
        return None
    
    # Chờ xuất hiện input tìm kiếm
    search_input = None
    deadline = time.time() + timeout
    while time.time() < deadline and search_input is None:
        search_input = _find_search_input()
        if search_input is None:
            time.sleep(0.3)
    
    if search_input:
        try:
            driver.execute_script("arguments[0].focus();", search_input)
        except Exception:
            pass
        try:
            search_input.clear()
        except Exception:
            pass
        try:
            search_input.send_keys(category)
            # Tăng thời gian đợi để kết quả tìm kiếm xuất hiện đầy đủ
            time.sleep(3.5)
        except Exception as e:
            print(f"❌ Lỗi khi nhập từ khóa GIF: {e}")
            return False
    else:
        print("⚠ Không tìm thấy ô tìm kiếm GIF, sẽ chọn GIF ngẫu nhiên trong danh sách hiện có")
    
    def _attempt_click(element, max_retry: int = 2) -> bool:
        for attempt in range(max_retry):
            try:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
            except Exception:
                pass
            try:
                WebDriverWait(driver, 2).until(lambda d: element.is_displayed() and element.is_enabled())
            except Exception:
                pass
            try:
                ActionChains(driver).move_to_element(element).pause(0.05).click().perform()
                return True
            except ElementClickInterceptedException:
                try:
                    time.sleep(0.2)
                    continue
                except Exception:
                    continue
            except Exception:
                try:
                    driver.execute_script("arguments[0].focus();", element)
                except Exception:
                    pass
            try:
                driver.execute_script("arguments[0].click();", element)
                return True
            except Exception:
                time.sleep(0.2)
        return False
    
    # Chờ danh sách kết quả và chọn ngẫu nhiên 1 GIF
    try:
        # Tìm container chứa danh sách GIF
        container_selectors = [
            'div.x78zum5.xdt5ytf.x1iyjqo2.x1n2onr6',
            'div[role="listbox"]',
            'div[role="grid"]',
        ]
        
        gif_container = None
        for sel in container_selectors:
            for root in gif_roots:
                try:
                    containers = root.find_elements(By.CSS_SELECTOR, sel)
                    for container in containers:
                        try:
                            if container.is_displayed():
                                gif_container = container
                                break
                        except StaleElementReferenceException:
                            continue
                    if gif_container:
                        break
                except Exception:
                    continue
            if gif_container:
                break
        
        # Tìm các GIF trong container
        candidate_selectors = [
            'div[role="button"][aria-label^="Send GIF:"]',
            'div[role="button"][aria-label*="GIF"]',
            'div[role="button"][tabindex="0"]',
            'div[role="button"] img[alt*="GIF"]',
        ]
        
        candidates = []
        search_scope = [gif_container] if gif_container else gif_roots
        if not gif_container:
            search_scope.append(driver)
        
        for root in search_scope:
            for sel in candidate_selectors:
                try:
                    found = root.find_elements(By.CSS_SELECTOR, sel)
                except Exception:
                    continue
                for element in found:
                    try:
                        # Kiểm tra xem có phải là GIF button không (có aria-label bắt đầu bằng "Send GIF:")
                        aria_label = element.get_attribute('aria-label') or ''
                        if element.is_displayed() and ('Send GIF:' in aria_label or 'GIF' in aria_label):
                            candidates.append(element)
                    except StaleElementReferenceException:
                        continue
            if candidates:
                break
        
        if not candidates:
            # Thử tìm trong toàn bộ driver
            for sel in candidate_selectors:
                try:
                    found = driver.find_elements(By.CSS_SELECTOR, sel)
                    for element in found:
                        try:
                            aria_label = element.get_attribute('aria-label') or ''
                            if element.is_displayed() and ('Send GIF:' in aria_label or 'GIF' in aria_label):
                                candidates.append(element)
                        except StaleElementReferenceException:
                            continue
                except Exception:
                    continue
        
        unique_candidates = []
        for candidate in candidates:
            if candidate not in unique_candidates:
                unique_candidates.append(candidate)
        candidates = unique_candidates
        
        if not candidates:
            print("❌ Không tìm thấy GIF nào sau khi tìm kiếm")
            return False
        
        random.shuffle(candidates)
        for candidate in candidates:
            try:
                clickable = candidate
                if candidate.tag_name.lower() != 'div' or candidate.get_attribute('role') != 'button':
                    try:
                        clickable = candidate.find_element(By.XPATH, './ancestor-or-self::div[@role="button"][1]')
                    except Exception:
                        clickable = candidate
                if _attempt_click(clickable):
                    print(f"✅ Đã chọn một GIF cho chủ đề: {category}")
                    return True
            except StaleElementReferenceException:
                continue
        print("❌ Không thể click vào bất kỳ GIF nào (bị chặn bởi popup khác?)")
        return False
    except Exception as e:
        print(f"❌ Lỗi khi chọn GIF: {e}")
        return False

def detect_post_dialog(driver):
    """
    Phát hiện xem bài viết có đang được mở trong dialog không.
    
    Args:
        driver: Selenium WebDriver instance
        
    Returns:
        WebElement: Dialog element chứa bài viết hoặc None
    """
    try:
        # Tìm dialog có tiêu đề chứa "Bài viết của" hoặc có cấu trúc dialog bài viết
        post_dialog_selectors = [
            # Dialog có aria-labelledby và role="dialog"
            "//div[@role='dialog' and contains(@aria-labelledby, '_R_')]",
            # Dialog có tiêu đề "Bài viết của"
            "//div[@role='dialog']//h2[contains(., 'Bài viết của')]/..",
            "//div[@role='dialog']//span[contains(., 'Bài viết của')]/../..",
            # Dialog với class structure cụ thể
            "//div[@role='dialog' and contains(@class, 'x1n2onr6') and contains(@class, 'x1ja2u2z') and contains(@class, 'x1afcbsf')]"
        ]
        
        for selector in post_dialog_selectors:
            try:
                dialogs = driver.find_elements(By.XPATH, selector)
                for dialog in dialogs:
                    if dialog.is_displayed():
                        # Kiểm tra xem dialog có chứa nội dung bài viết không
                        dialog_text = dialog.text
                        # Dialog bài viết thường có "Bài viết của", "Tất cả cảm xúc", "Bình luận", "Chia sẻ"
                        if any(keyword in dialog_text for keyword in ['Bài viết của', 'Tất cả cảm xúc', 'Bình luận', 'Chia sẻ']):
                            return dialog
            except Exception:
                continue
        
        # Fallback: Tìm dialog chứa nút close và có nội dung bài viết
        try:
            all_dialogs = driver.find_elements(By.XPATH, "//div[@role='dialog']")
            for dialog in all_dialogs:
                try:
                    if not dialog.is_displayed():
                        continue
                    
                    # Kiểm tra xem có nút đóng không
                    close_buttons = dialog.find_elements(By.XPATH, ".//div[@aria-label='Đóng' or contains(@aria-label, 'Đóng')]")
                    
                    # Kiểm tra xem có phần cảm xúc không
                    has_reactions = len(dialog.find_elements(By.XPATH, ".//*[contains(text(), 'Tất cả cảm xúc')]")) > 0
                    
                    if close_buttons and has_reactions:
                        return dialog
                except:
                    continue
        except Exception:
            pass
        
        return None
        
    except Exception as e:
        print(f"⚠️ Lỗi khi detect post dialog: {e}")
        return None

def post_comment_and_react(driver, post_id, reaction_type, comment_content=None, image_path: str = None, sticker_category: str = None, gif_category: str = None, skip_navigation: bool = False):
    """
    Thả reaction và comment trên bài viết Facebook
    
    Args:
        driver: Selenium WebDriver instance
        post_id: ID của bài viết (có thể là URL hoặc ID)
        reaction_type: Loại reaction ('like', 'love', 'haha', 'wow', 'sad', 'angry')
        comment_content: Nội dung comment (None nếu không muốn comment)
        image_path: Đường dẫn ảnh local để đính kèm (None nếu không đính kèm)
        sticker_category: Từ khóa tìm nhãn dán (fun | sad | angry | ...) để chèn sticker
        gif_category: Từ khóa tìm GIF (love | happy | sad | ...) để chèn GIF
        skip_navigation: Nếu True, bỏ qua việc điều hướng đến bài viết (đã ở đúng trang rồi)
    
    Returns:
        bool: True nếu thành công, False nếu thất bại
    """
    try:
        print(f"🚀 Bắt đầu thả reaction '{reaction_type}' và comment cho bài viết {post_id}")
        
        # Áp dụng từ điển cho comment_content nếu có
        original_comment = comment_content
        if comment_content:
            comment_content = apply_dictionary(comment_content)
            if original_comment != comment_content:
                print(f"📝 Comment gốc: {original_comment}")
                print(f"📝 Comment sau khi áp dụng từ điển: {comment_content}")
        
        # Lưu ý: Seed random cho sticker/GIF sẽ được tạo trong các hàm send_sticker_by_category và send_gif_by_category
        # để đảm bảo mỗi bài viết có sticker/GIF riêng (deterministic dựa trên post_id)
        
        # Điều hướng đến bài viết (chỉ khi skip_navigation=False)
        if not skip_navigation:
            if not post_id.startswith('http'):
                post_url = f"https://www.facebook.com/{post_id}"
            else:
                post_url = post_id
                
            driver.get(post_url)
            time.sleep(3)
        else:
            print("⏭️ Bỏ qua điều hướng trang (đã ở đúng trang từ trước)")
        
        # Kiểm tra xem bài viết có đang hiển thị trong dialog không (trước khi tìm like button)
        post_dialog = detect_post_dialog(driver)
        
        # Tìm và hover vào nút like (thử cả tiếng Việt và tiếng Anh)
        # Nếu có dialog, tìm trong dialog, nếu không thì tìm trong toàn bộ page
        like_button = None
        search_scope = post_dialog if post_dialog else driver
        
        def find_like_button(scope):
            """Tìm like button trong scope đã cho (scope có thể là driver hoặc WebElement)"""
            selectors = [
                'div[aria-label="Thích"]',
                'div[aria-label="Like"]',
                '[data-testid="like_button"]'
            ]
            
            # Nếu scope là driver, dùng WebDriverWait
            if scope == driver:
                for selector in selectors:
                    try:
                        like_btn = WebDriverWait(scope, 3).until(
                            EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
                        )
                        return like_btn
                    except TimeoutException:
                        continue
            else:
                # Nếu scope là WebElement (dialog), dùng find_element
                for selector in selectors:
                    try:
                        like_btn = scope.find_element(By.CSS_SELECTOR, selector)
                        if like_btn and like_btn.is_displayed() and like_btn.is_enabled():
                            return like_btn
                    except (NoSuchElementException, StaleElementReferenceException):
                        continue
            
            return None
        
        like_button = find_like_button(search_scope)
        if not like_button:
            print("❌ Không tìm thấy nút Like/Thích")
            return False
        
        # Hover vào nút like để hiện reaction menu
        actions = ActionChains(driver)
        actions.move_to_element(like_button).perform()
        time.sleep(2)  # Tăng thời gian chờ để menu xuất hiện
        
        # Mapping reaction types với aria-label (hỗ trợ cả tiếng Việt và tiếng Anh)
        reaction_mapping = {
            'like': ['Thích', 'Like'],
            'love': ['Yêu thích', 'Love'], 
            'care': ['Thương thương', 'Care'],
            'haha': ['Haha', 'Haha'],
            'wow': ['Wow', 'Wow'],
            'sad': ['Buồn', 'Sad'],
            'angry': ['Phẫn nộ', 'Angry']
        }
        
        if reaction_type not in reaction_mapping:
            print(f"❌ Loại reaction '{reaction_type}' không hợp lệ. Sử dụng: {list(reaction_mapping.keys())}")
            return False
        
        # Tìm và click vào reaction tương ứng bằng aria-label (thử cả tiếng Việt và tiếng Anh)
        aria_labels = reaction_mapping[reaction_type]
        
        def find_reaction_button():
            """Tìm reaction button với các aria-label đã cho"""
            for aria_label in aria_labels:
                try:
                    # Tìm reaction button với aria-label cụ thể
                    button = WebDriverWait(driver, 3).until(
                        EC.element_to_be_clickable((By.CSS_SELECTOR, f'div[aria-label="{aria_label}"]'))
                    )
                    return button, aria_label
                except TimeoutException:
                    continue
            return None, None
        
        def try_react(like_btn=None):
            """Thực hiện logic thả reactor đầy đủ: hover vào like button, chờ menu, tìm và click reaction"""
            try:
                # Nếu không có like_btn được truyền vào, dùng like_button toàn cục
                target_like_button = like_btn if like_btn else like_button
                
                if not target_like_button:
                    print("⚠️ Không tìm thấy like button để hover")
                    return False
                
                # Hover vào nút like để hiện reaction menu
                actions = ActionChains(driver)
                actions.move_to_element(target_like_button).perform()
                time.sleep(2)  # Chờ menu xuất hiện
                
                # Tìm reaction button
                reaction_btn, label = find_reaction_button()
                if reaction_btn:
                    # Thử nhiều cách click để đảm bảo thành công
                    try:
                        # Cách 1: Click trực tiếp
                        reaction_btn.click()
                        time.sleep(1)
                        print(f"✅ Đã click reaction '{reaction_type}' ({label})")
                    except Exception as e1:
                        try:
                            # Cách 2: Dùng JavaScript click
                            driver.execute_script("arguments[0].click();", reaction_btn)
                            time.sleep(1)
                            print(f"✅ Đã click reaction '{reaction_type}' bằng JavaScript ({label})")
                        except Exception as e2:
                            try:
                                # Cách 3: Dùng ActionChains
                                ActionChains(driver).move_to_element(reaction_btn).click().perform()
                                time.sleep(1)
                                print(f"✅ Đã click reaction '{reaction_type}' bằng ActionChains ({label})")
                            except Exception as e3:
                                print(f"❌ Không thể click reaction: {e1}, {e2}, {e3}")
                                return False
                    
                    # Verify reaction đã được thả thành công (kiểm tra aria-label của like button có thay đổi không)
                    time.sleep(1)
                    try:
                        # Kiểm tra xem like button có thay đổi aria-label không (nếu đã react thì aria-label sẽ khác)
                        current_like = find_like_button(search_scope)
                        if current_like:
                            current_aria = current_like.get_attribute('aria-label')
                            # Nếu aria-label không còn là "Thích" hoặc "Like" nữa, có thể đã react thành công
                            if current_aria and current_aria not in ['Thích', 'Like']:
                                print(f"✅ Xác nhận: Reaction '{reaction_type}' đã được thả thành công (aria-label: {current_aria})")
                            else:
                                print(f"ℹ️ Reaction có thể đã được thả (aria-label: {current_aria})")
                    except:
                        pass
                    
                    return True
                return False
            except Exception as e:
                print(f"⚠️ Lỗi khi thử thả reactor: {e}")
                return False
        
        # Biến flag để theo dõi xem đã thả được reactor chưa
        reaction_success = False
        
        # Thử thả reactor lần đầu
        if try_react():
            # Đã thả thành công, không cần cuộn
            reaction_success = True
        else:
            print(f"⚠️ Không tìm thấy reaction '{reaction_type}' lần đầu")
            
            if not post_dialog:
                print("ℹ️ Bài viết không hiển thị trong dialog, không áp dụng logic cuộn")
            else:
                print(f"📱 Phát hiện bài viết đang mở trong dialog, thử scroll dialog xuống...")
                try:
                    # Sử dụng post_dialog đã tìm được
                    dialog_element = post_dialog
                    # Tìm container scrollable trong dialog (giống logic trong get_reactor.py)
                    scrollable_element = None
                    container_selectors = [
                        # Selector 1: Container với overflow và scrollable
                        ".//div[contains(@style, 'overflow') and contains(@class, 'x78zum5')]",
                        # Selector 2: Container chứa danh sách
                        ".//div[contains(@class, 'x78zum5') and contains(@class, 'xdt5ytf') and contains(@class, 'x1iyjqo2')]",
                        # Selector 3: Container với class cụ thể
                        ".//div[contains(@class, 'xb57i2i') and contains(@class, 'x1q594ok') and contains(@class, 'x5lxg6s')]",
                        # Selector 4: Tìm div có scrollHeight > clientHeight
                        ".//div[contains(@class, 'x78zum5')]"
                    ]
                    
                    for selector in container_selectors:
                        try:
                            containers = dialog_element.find_elements(By.XPATH, selector)
                            for container in containers:
                                try:
                                    # Kiểm tra xem container có thể cuộn được không
                                    scroll_height = driver.execute_script("return arguments[0].scrollHeight", container)
                                    client_height = driver.execute_script("return arguments[0].clientHeight", container)
                                    
                                    # Container phải có scrollHeight > clientHeight để có thể cuộn
                                    if scroll_height > client_height and client_height > 100:
                                        scrollable_element = container
                                        print(f"✅ Tìm thấy container cuộn được (scrollHeight: {scroll_height}, clientHeight: {client_height})")
                                        break
                                except Exception:
                                    continue
                            if scrollable_element:
                                break
                        except Exception:
                            continue
                    
                    # Nếu không tìm thấy container scrollable, thử dùng chính dialog
                    if not scrollable_element:
                        try:
                            scroll_height = driver.execute_script("return arguments[0].scrollHeight", dialog_element)
                            client_height = driver.execute_script("return arguments[0].clientHeight", dialog_element)
                            if scroll_height > client_height:
                                scrollable_element = dialog_element
                                print(f"✅ Sử dụng dialog làm container cuộn (scrollHeight: {scroll_height}, clientHeight: {client_height})")
                        except Exception:
                            pass
                    
                    # Cuộn dialog để tìm reaction button
                    if scrollable_element:
                        try:
                            # Cuộn xuống từng chút một (300px) giống get_reactor.py
                            max_scrolls = 5  # Chỉ cuộn tối đa 5 lần để tìm reaction button
                            for i in range(max_scrolls):
                                # Cuộn xuống 300px
                                driver.execute_script(
                                    "arguments[0].scrollTop = arguments[0].scrollTop + arguments[1]",
                                    scrollable_element, 300
                                )
                                print(f"📜 Đã cuộn lần {i+1}/{max_scrolls} trong dialog (cuộn 300px)")
                                
                                # Chờ load nội dung mới
                                time.sleep(2)
                                
                                # Kiểm tra xem có đang load không bằng cách theo dõi scrollHeight
                                try:
                                    last_scroll_height = driver.execute_script("return arguments[0].scrollHeight", scrollable_element)
                                    time.sleep(1)
                                    new_scroll_height = driver.execute_script("return arguments[0].scrollHeight", scrollable_element)
                                    if new_scroll_height > last_scroll_height:
                                        print("🔄 Phát hiện nội dung mới đang load, chờ thêm...")
                                        time.sleep(1)
                                except:
                                    pass
                                
                                # Sau mỗi lần cuộn, tìm lại like button trong dialog và thử thả reactor
                                # Tìm lại like button trong dialog (có thể đã thay đổi sau khi scroll)
                                current_like_button = find_like_button(post_dialog)
                                if current_like_button:
                                    if try_react(current_like_button):
                                        print(f"✅ Đã thả reaction '{reaction_type}' sau khi cuộn lần {i+1}")
                                        reaction_success = True
                                        break  # Thả thành công, không cần cuộn nữa
                                else:
                                    # Nếu không tìm thấy like button, thử lại với like_button cũ
                                    if try_react():
                                        print(f"✅ Đã thả reaction '{reaction_type}' sau khi cuộn lần {i+1}")
                                        reaction_success = True
                                        break
                            
                            # Nếu vẫn chưa thả được, cuộn đến cuối và thử lại
                            if not reaction_success:
                                try:
                                    driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", scrollable_element)
                                    time.sleep(2)
                                    # Tìm lại like button và thử thả reactor lần cuối
                                    final_like_button = find_like_button(post_dialog)
                                    if final_like_button:
                                        if try_react(final_like_button):
                                            reaction_success = True
                                    else:
                                        if try_react():
                                            reaction_success = True
                                except:
                                    pass
                        except Exception as e:
                            print(f"⚠️ Lỗi khi scroll dialog: {e}")
                    else:
                        print("⚠️ Không tìm thấy container có thể cuộn trong dialog")
                except Exception as e:
                    print(f"⚠️ Lỗi khi tìm và scroll dialog: {e}")
            
            # Kiểm tra lại xem đã thả được reactor chưa (sau khi cuộn)
            # Nếu vẫn chưa thả được thì return False
            if not reaction_success:
                print(f"❌ Không tìm thấy reaction '{reaction_type}' với các label: {aria_labels}")
                return False
        
        time.sleep(2)
        
        # Nếu có nội dung bình luận, ảnh, sticker, hoặc GIF thì thực hiện bình luận
        if comment_content or image_path or sticker_category or gif_category:
            try:
                # Tìm comment box (thử cả tiếng Việt và tiếng Anh)
                comment_box = None
                try:
                    comment_box = WebDriverWait(driver, 5).until(
                        EC.element_to_be_clickable((By.CSS_SELECTOR, 'div[aria-label="Viết bình luận..."]'))
                    )
                except TimeoutException:
                    try:
                        comment_box = WebDriverWait(driver, 5).until(
                            EC.element_to_be_clickable((By.CSS_SELECTOR, 'div[aria-label="Write a comment…"]'))
                        )
                    except TimeoutException:
                        try:
                            comment_box = WebDriverWait(driver, 5).until(
                                EC.element_to_be_clickable((By.CSS_SELECTOR, 'div[aria-label="Write a comment..."]'))
                            )
                        except TimeoutException:
                            print("❌ Không tìm thấy comment box")
                            return False
                
                # Click vào comment box
                comment_box.click()
                time.sleep(1)
                
                # Clear và nhập nội dung comment nếu có
                safe_comment = comment_content
                if comment_content: 
                    # Loại bỏ emoji vì ChromeDriver chỉ hỗ trợ BMP
                    safe_comment = remove_emoji(comment_content)
                    if safe_comment != comment_content:
                        print(f"📝 Comment gốc có emoji: {comment_content}")
                        print(f"📝 Comment đã loại bỏ emoji: {safe_comment}")
                    comment_box.clear(); 
                    comment_box.send_keys(safe_comment); 
                    time.sleep(1)
                
                # Đính kèm ảnh nếu có image_path
                if image_path:
                    try:
                        attached = attach_image_from_path(driver, image_path)
                        if attached:
                            print("📎 Đã đính kèm ảnh từ image_path")
                    except Exception as e:
                        print(f"⚠ Không thể đính kèm ảnh từ image_path: {e}")

                # Chèn sticker nếu có sticker_category
                if sticker_category:
                    try:
                        sent = send_sticker_by_category(driver, sticker_category, context_element=comment_box, post_id=post_id)
                        if sent:
                            print("🎭 Đã chèn sticker theo chủ đề yêu cầu")
                    except Exception as e:
                        print(f"⚠ Không thể chèn sticker: {e}")

                # Chèn GIF nếu có gif_category
                if gif_category:
                    try:
                        sent = send_gif_by_category(driver, gif_category, context_element=comment_box, post_id=post_id)
                        if sent:
                            print("🎬 Đã chèn GIF theo chủ đề yêu cầu")
                    except Exception as e:
                        print(f"⚠ Không thể chèn GIF: {e}")

                # Chờ một chút để đảm bảo tất cả nội dung đã được nhập/chèn
                time.sleep(1)
                
                # Tìm lại comment box hoặc textarea để nhấn Enter
                # Thử tìm textarea hoặc div có thể nhận keyboard input
                comment_input = None
                try:
                    # Thử tìm textarea trước
                    comment_input = WebDriverWait(driver, 3).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, 'div[aria-label="Viết bình luận..."] textarea, div[aria-label="Write a comment…"] textarea, div[aria-label="Write a comment..."] textarea'))
                    )
                except TimeoutException:
                    try:
                        # Thử tìm div comment box
                        comment_input = WebDriverWait(driver, 3).until(
                            EC.presence_of_element_located((By.CSS_SELECTOR, 'div[aria-label="Viết bình luận..."], div[aria-label="Write a comment…"], div[aria-label="Write a comment..."]'))
                        )
                    except TimeoutException:
                        # Thử tìm bất kỳ textarea nào trong form comment
                        try:
                            comment_input = driver.find_element(By.CSS_SELECTOR, 'form textarea, div[contenteditable="true"]')
                        except NoSuchElementException:
                            pass
                
                # Nhấn Enter để gửi comment
                comment_sent = False
                if comment_input:
                    # Thử nhiều cách để gửi comment
                    try:
                        # Cách 1: Focus và nhấn Enter trực tiếp
                        driver.execute_script("arguments[0].focus();", comment_input)
                        time.sleep(0.5)
                        comment_input.send_keys(Keys.RETURN)
                        print("✅ Đã nhấn Enter để gửi comment (cách 1)")
                        time.sleep(2)
                        comment_sent = True
                    except Exception as e1:
                        print(f"⚠ Cách 1 không thành công: {e1}")
                        try:
                            # Cách 2: Dùng ActionChains
                            driver.execute_script("arguments[0].focus();", comment_input)
                            time.sleep(0.5)
                            ActionChains(driver).send_keys(Keys.RETURN).perform()
                            print("✅ Đã nhấn Enter bằng ActionChains (cách 2)")
                            time.sleep(2)
                            comment_sent = True
                        except Exception as e2:
                            print(f"⚠ Cách 2 không thành công: {e2}")
                            try:
                                # Cách 3: Tìm và click nút gửi comment
                                send_button_selectors = [
                                    'div[aria-label="Đăng"]',
                                    'div[aria-label="Post"]',
                                    'div[aria-label="Gửi"]',
                                    'div[aria-label="Send"]',
                                    'button[type="submit"]',
                                    'div[role="button"][aria-label*="Đăng"]',
                                    'div[role="button"][aria-label*="Post"]'
                                ]
                                for selector in send_button_selectors:
                                    try:
                                        send_btn = WebDriverWait(driver, 2).until(
                                            EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
                                        )
                                        send_btn.click()
                                        print(f"✅ Đã click nút gửi comment (cách 3: {selector})")
                                        time.sleep(2)
                                        comment_sent = True
                                        break
                                    except:
                                        continue
                            except Exception as e3:
                                print(f"⚠ Cách 3 không thành công: {e3}")
                else:
                    print("⚠ Không tìm thấy comment input để nhấn Enter")
                    # Thử tìm lại comment box và nhấn Enter
                    try:
                        comment_box_retry = WebDriverWait(driver, 3).until(
                            EC.presence_of_element_located((By.CSS_SELECTOR, 'div[aria-label*="comment" i], div[aria-label*="bình luận" i]'))
                        )
                        comment_box_retry.send_keys(Keys.RETURN)
                        print("✅ Đã nhấn Enter trên comment box (retry)")
                        time.sleep(2)
                        comment_sent = True
                    except:
                        pass
                
                # Verify comment đã được gửi thành công
                if comment_sent:
                    time.sleep(2)  # Chờ comment được gửi
                    try:
                        # Kiểm tra xem comment box có trống không (nếu trống thì có thể đã gửi thành công)
                        comment_box_check = driver.find_elements(By.CSS_SELECTOR, 'div[aria-label*="comment" i], div[aria-label*="bình luận" i]')
                        if comment_box_check:
                            comment_text = comment_box_check[0].text.strip()
                            if not comment_text or len(comment_text) == 0:
                                print("✅ Xác nhận: Comment đã được gửi thành công (comment box đã trống)")
                            else:
                                print(f"ℹ️ Comment box vẫn còn nội dung: {comment_text[:50]}...")
                    except:
                        pass
                else:
                    print("⚠ Không thể gửi comment tự động, vui lòng kiểm tra thủ công")
                
            except Exception as e:
                print(f"❌ Lỗi khi gửi comment: {e}")
                return False
        
        print("✅ Hoàn thành thả reaction và comment")
        
        # Ghi log tương tác thành công
        log_interaction_to_file(
            post_id=post_id,
            reaction_type=reaction_type,
            comment_content=safe_comment,  # Lưu comment đã loại bỏ emoji
            image_path=image_path,
            sticker_category=sticker_category,
            gif_category=gif_category,
            success=True
        )
        
        return True
        
    except Exception as e:
        error_msg = str(e)
        print(f"❌ Lỗi trong quá trình thả reaction và comment: {e}")
        import traceback
        traceback.print_exc()
        
        # Ghi log tương tác thất bại
        log_interaction_to_file(
            post_id=post_id,
            reaction_type=reaction_type,
            comment_content=comment_content,
            image_path=image_path,
            sticker_category=sticker_category,
            gif_category=gif_category,
            success=False,
            error_msg=error_msg
        )
        
        return False

def post_comment_only(driver, post_id, comment_content):
    """
    Chỉ comment trên bài viết (không thả reaction)
    
    Args:
        driver: Selenium WebDriver instance
        post_id: ID của bài viết
        comment_content: Nội dung comment
    
    Returns:
        bool: True nếu thành công, False nếu thất bại
    """
    return post_comment_and_react(driver, post_id, None, comment_content)

def react_only(driver, post_id, reaction_type):
    """
    Chỉ thả reaction (không comment)
    
    Args:
        driver: Selenium WebDriver instance
        post_id: ID của bài viết
        reaction_type: Loại reaction
    
    Returns:
        bool: True nếu thành công, False nếu thất bại
    """
    return post_comment_and_react(driver, post_id, reaction_type, None)

# Ví dụ sử dụng
if __name__ == "__main__":
    import sys
    import os
    # Cho phép import module ở root project
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    # Sử dụng NST Browser để mở profile và lấy driver
    from nst_browser.open_profile import launch_and_connect_to_browser

    PROFILE_ID = "aa2b789d-112a-4b69-90af-490908af21c8"
    driver = launch_and_connect_to_browser(PROFILE_ID)
    if driver is None:
        print("❌ Không thể kết nối NST Browser để lấy driver!")
        exit(1)
    
    try:
        # Test với ID bài viết thực tế
        post_id = "2244005779398792"
        reaction_type = "love"       # like, love, care, haha, wow, sad, angry
        comment_content = "Đẹp trai quá!"
        gif_category = "love"        # Từ khóa tìm GIF (love, happy, sad, angry, ...)
        
        print(f"🎯 Test với bài viết: {post_id}")
        print(f"🎯 Reaction: {reaction_type}")
        print(f"🎯 Comment: {comment_content}")
        print(f"🎯 GIF Category: {gif_category}")
        
        # Thả reaction và comment với GIF
        success = post_comment_and_react(driver, post_id, reaction_type, comment_content, gif_category=gif_category)
        
        if success:
            print("🎉 Thành công!")
        else:
            print("💥 Thất bại!")
            
    except Exception as e:
        print(f"❌ Lỗi: {e}")
        import traceback
        traceback.print_exc()
    finally:
        try:
            driver.quit()
        except:
            pass
