import json
import logging
import re
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, ElementClickInterceptedException
from bs4 import BeautifulSoup

# ========== LOGGER SETUP ==========
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("FacebookCommentExtractor")

def get_post_comments(driver, post_id):
    """
    Lấy danh sách bình luận từ một bài viết Facebook.
    
    Args:
        driver: Selenium WebDriver instance (đã đăng nhập Facebook)
        post_id (str): ID của bài viết hoặc URL đầy đủ
        
    Returns:
        dict: JSON chứa id bài viết, danh sách bình luận với thông tin người bình luận
    """
    logger.info(f"🚀 Bắt đầu lấy danh sách bình luận cho bài viết: {post_id}")
    
    try:
        # Xử lý post_id - nếu không phải URL đầy đủ thì tạo URL
        if not post_id.startswith('http'):
            if post_id.isdigit():
                # Nếu là ID số, tạo URL profile
                post_url = f"https://www.facebook.com/{post_id}"
            else:
                # Nếu là username, tạo URL profile
                post_url = f"https://www.facebook.com/{post_id}"
        else:
            post_url = post_id
        
        logger.info(f"📍 Đang truy cập: {post_url}")
        
        # Truy cập trang bài viết
        driver.get(post_url)
        time.sleep(3)
        
        # Kiểm tra xem có đang ở trang đúng không
        current_url = driver.current_url
        logger.info(f"📍 URL hiện tại: {current_url}")
        
        # Kiểm tra xem bài viết có được mở trong dialog không
        post_dialog = detect_post_dialog(driver)
        if post_dialog:
            logger.info("📱 Phát hiện bài viết đang mở trong dialog")
        else:
            logger.info("📄 Bài viết đang hiển thị trực tiếp trên page")
        
        # Click vào nút "Xem tất cả" trước (nếu có)
        logger.info("🔍 Đang tìm và click nút 'Xem tất cả'...")
        click_see_all_button(driver, post_dialog)
        
        # Tìm và click vào dropdown sắp xếp bình luận
        sort_dropdown = find_comment_sort_dropdown(driver, post_dialog)
        
        if not sort_dropdown:
            logger.error("❌ Không tìm thấy dropdown sắp xếp bình luận")
            return {
                "post_id": post_id,
                "comments": []
            }
        
        # Click vào dropdown để mở menu
        logger.info("🖱️ Đang click vào dropdown sắp xếp bình luận...")
        
        click_success = False
        try:
            # Cách 1: Click thông thường
            sort_dropdown.click()
            logger.info("✅ Click thông thường thành công")
            click_success = True
        except Exception as e1:
            logger.info(f"⚠️ Click thông thường thất bại: {e1}")
            try:
                # Cách 2: Click bằng JavaScript
                driver.execute_script("arguments[0].click();", sort_dropdown)
                logger.info("✅ Click bằng JavaScript thành công")
                click_success = True
            except Exception as e2:
                logger.info(f"⚠️ Click bằng JavaScript thất bại: {e2}")
                try:
                    # Cách 3: Click bằng ActionChains
                    from selenium.webdriver.common.action_chains import ActionChains
                    ActionChains(driver).move_to_element(sort_dropdown).click().perform()
                    logger.info("✅ Click bằng ActionChains thành công")
                    click_success = True
                except Exception as e3:
                    logger.error(f"❌ Tất cả cách click đều thất bại: {e3}")
        
        if not click_success:
            return {
                "post_id": post_id,
                "comments": []
            }
        
        # Chờ menu xuất hiện
        time.sleep(2)
        
        # Click vào "Tất cả bình luận"
        logger.info("🔄 Đang click vào 'Tất cả bình luận'...")
        click_all_comments_option(driver, post_dialog)
        
        # Chờ load bình luận
        time.sleep(3)
        
        # NẾU BÀI ĐĂNG LÀ DIALOG: Cuộn dialog một đoạn dài để load đủ element
        if post_dialog:
            logger.info("📜 Bài đăng trong dialog - Đang cuộn để load element bình luận...")
            pre_scroll_dialog_comments(driver, post_dialog)
            time.sleep(2)
        
        # Sử dụng logic cuộn từng phần và lấy thông tin ngay lập tức
        logger.info("🔍 Đang thu thập bình luận với logic cuộn từng phần...")
        all_comments = extract_comments_incremental_scraping(driver, post_dialog)
        
        logger.info(f"✅ Logic cuộn từng phần đã hoàn thành với {len(all_comments)} bình luận")
        
        # Tạo kết quả JSON với tất cả bình luận
        result = {
            "post_id": post_id,
            "total_comments": len(all_comments),
            "comments": all_comments  # Lưu tất cả bình luận
        }
        
        logger.info(f"✅ Hoàn thành! Đã lấy được {len(all_comments)} bình luận")
        return result
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi lấy danh sách bình luận: {e}")
        return {
            "post_id": post_id,
            "comments": []
        }

def detect_post_dialog(driver):
    """
    Phát hiện xem bài viết có đang được mở trong dialog không.
    
    Args:
        driver: Selenium WebDriver instance
        
    Returns:
        WebElement: Dialog element chứa bài viết hoặc None
    """
    try:
        logger.info("🔍 Đang kiểm tra xem bài viết có mở trong dialog không...")
        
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
                        # Dialog bài viết thường có "Bài viết của", "Bình luận", hoặc phần bình luận
                        if any(keyword in dialog_text for keyword in ['Bài viết của', 'Bình luận', 'Phù hợp nhất', 'Tất cả bình luận']):
                            logger.info("✅ Tìm thấy dialog bài viết")
                            return dialog
            except Exception as e:
                logger.debug(f"⚠️ Lỗi khi kiểm tra selector {selector}: {e}")
                continue
        
        # Fallback: Tìm dialog chứa nút close và có phần bình luận
        try:
            all_dialogs = driver.find_elements(By.XPATH, "//div[@role='dialog']")
            for dialog in all_dialogs:
                try:
                    if not dialog.is_displayed():
                        continue
                    
                    # Kiểm tra xem có nút đóng không
                    close_buttons = dialog.find_elements(By.XPATH, ".//div[@aria-label='Đóng' or contains(@aria-label, 'Đóng')]")
                    
                    # Kiểm tra xem có phần bình luận không
                    has_comments = len(dialog.find_elements(By.XPATH, ".//*[contains(text(), 'Bình luận') or contains(text(), 'bình luận')]")) > 0
                    
                    if close_buttons and has_comments:
                        logger.info("✅ Tìm thấy dialog bài viết (fallback)")
                        return dialog
                except:
                    continue
        except Exception as e:
            logger.debug(f"⚠️ Lỗi khi fallback tìm dialog: {e}")
        
        logger.info("ℹ️ Không tìm thấy dialog bài viết - bài viết hiển thị trực tiếp trên page")
        return None
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi detect post dialog: {e}")
        return None

def pre_scroll_dialog_comments(driver, post_dialog, max_scrolls=15):
    """
    Cuộn dialog bình luận để load đủ các element bình luận.
    Logic tương tự scroll_dialog_to_load_all trong get_reactor.py (ĐÃ HOẠT ĐỘNG TỐT).
    
    Args:
        driver: Selenium WebDriver instance
        post_dialog: Dialog element chứa bài viết
        max_scrolls: Số lần cuộn tối đa
        
    Returns:
        bool: True nếu cuộn thành công
    """
    try:
        if not post_dialog:
            logger.warning("⚠️ Không có dialog để cuộn")
            return False
        
        logger.info(f"🔄 Bắt đầu cuộn comment dialog để load element...")
        
        # Tìm container chính để cuộn trong COMMENT DIALOG
        # Áp dụng logic từ get_reactor.py
        scrollable_element = None
        
        try:
            # Thử nhiều selector khác nhau cho scroll container trong comment dialog
            # SẮP XẾP THEO ĐỘ ƯU TIÊN (giống get_reactor.py)
            container_selectors = [
                # Selector MỚI: Container cha của data-visualcompletion="ignore-dynamic" (cho dialog đè lên dialog)
                ".//div[@data-visualcompletion='ignore-dynamic']/parent::div",
                # Selector 1: Container với overflow và scrollable
                ".//div[contains(@style, 'overflow') and contains(@class, 'x78zum5')]",
                # Selector 2: Container chứa danh sách comment
                ".//div[contains(@class, 'x78zum5') and contains(@class, 'xdt5ytf') and contains(@class, 'x1iyjqo2')]",
                # Selector 3: Container đặc trưng cho comment dialog
                ".//div[contains(@class, 'x14nfmen') and contains(@class, 'x1s85apg') and contains(@class, 'x5yr21d')]",
                # Selector 4: Container với data-visualcompletion
                ".//div[@data-visualcompletion='ignore' and @data-thumb='1']",
                # Selector 5: Tìm div có scrollHeight > clientHeight
                ".//div[contains(@class, 'x78zum5')]"
            ]
            
            for idx, selector in enumerate(container_selectors):
                try:
                    containers = post_dialog.find_elements(By.XPATH, selector)
                    logger.info(f"🔍 Selector {idx+1}: Tìm thấy {len(containers)} container(s)")
                    
                    for container in containers:
                        try:
                            # Kiểm tra xem container có thể cuộn được không
                            scroll_height = driver.execute_script("return arguments[0].scrollHeight", container)
                            client_height = driver.execute_script("return arguments[0].clientHeight", container)
                            
                            # Container phải có scrollHeight > clientHeight để có thể cuộn
                            if scroll_height > client_height and client_height > 100:
                                scrollable_element = container
                                logger.info(f"✅ Tìm thấy container cuộn được bằng selector {idx+1} (scrollHeight: {scroll_height}, clientHeight: {client_height})")
                                break
                            else:
                                logger.debug(f"⏭️ Container không thể cuộn (scrollHeight: {scroll_height}, clientHeight: {client_height})")
                        except Exception as e:
                            logger.debug(f"⚠️ Lỗi khi kiểm tra container: {e}")
                            continue
                    
                    if scrollable_element:
                        break
                        
                except Exception as e:
                    logger.debug(f"⚠️ Lỗi với selector {idx+1}: {e}")
                    continue
                    
        except Exception as e:
            logger.warning(f"⚠️ Lỗi khi tìm container: {e}")
        
        if not scrollable_element:
            logger.warning("⚠️ Không tìm thấy container cuộn được - thử cuộn window")
            # Fallback: Cuộn window
            for i in range(5):
                driver.execute_script("window.scrollBy(0, 800);")
                time.sleep(1.5)
                logger.debug(f"📜 Pre-scroll window {i+1}/5")
            return True
        
        # Cuộn để load tất cả comments (giống logic reactor)
        previous_scroll_height = 0
        no_change_count = 0
        
        for i in range(max_scrolls):
            try:
                # Cuộn xuống từng chút một (300px như reactor, KHÔNG PHẢI 800px)
                scroll_amount = 300
                driver.execute_script("arguments[0].scrollTop = arguments[0].scrollTop + arguments[1]", scrollable_element, scroll_amount)
                logger.debug(f"📜 Đã cuộn lần {i+1}/{max_scrolls} trong dialog (cuộn {scroll_amount}px)")
                
                # Chờ load nội dung mới - tăng thời gian chờ lên 3 giây (giống reactor)
                time.sleep(3)
                
                # Chờ thêm một chút để đảm bảo DOM đã cập nhật hoàn toàn
                # Kiểm tra xem có đang load không bằng cách theo dõi scrollHeight (giống reactor)
                try:
                    last_scroll_height = driver.execute_script("return arguments[0].scrollHeight", scrollable_element)
                    time.sleep(1)  # Chờ thêm 1 giây
                    new_scroll_height = driver.execute_script("return arguments[0].scrollHeight", scrollable_element)
                    # Nếu scrollHeight thay đổi, có thể đang load thêm nội dung
                    if new_scroll_height > last_scroll_height:
                        logger.debug(f"🔄 Phát hiện nội dung mới đang load, chờ thêm 1 giây...")
                        time.sleep(1)
                except:
                    pass
                
                # Lấy scrollHeight hiện tại để kiểm tra thay đổi
                current_scroll_height = driver.execute_script("return arguments[0].scrollHeight", scrollable_element)
                
                logger.info(f"📊 Cuộn {i+1}/{max_scrolls}: scrollHeight = {current_scroll_height}")
                
                # Kiểm tra xem scrollHeight có thay đổi không
                if current_scroll_height == previous_scroll_height:
                    no_change_count += 1
                    # Dừng sau 8 lần không thay đổi (giống reactor: 10 lần)
                    if no_change_count >= 8:
                        logger.info(f"🔄 Đã {no_change_count} lần cuộn liên tiếp không có thay đổi, dừng cuộn")
                        # Cuộn thêm một lần nữa về cuối để chắc chắn (giống reactor)
                        try:
                            driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", scrollable_element)
                            time.sleep(2)
                            logger.info(f"✅ Đã cuộn đến cuối dialog để chắc chắn")
                        except:
                            pass
                        break
                else:
                    no_change_count = 0
                
                previous_scroll_height = current_scroll_height
                
                # Kiểm tra xem đã đến cuối chưa
                try:
                    scroll_top = driver.execute_script("return arguments[0].scrollTop", scrollable_element)
                    scroll_height = driver.execute_script("return arguments[0].scrollHeight", scrollable_element)
                    client_height = driver.execute_script("return arguments[0].clientHeight", scrollable_element)
                    
                    # Nếu đã gần cuối, dừng lại
                    if scroll_top + client_height >= scroll_height - 50:
                        logger.info(f"✅ Đã cuộn đến cuối dialog sau {i+1} lần cuộn")
                        break
                except:
                    pass
                    
            except Exception as e:
                logger.debug(f"⚠️ Lỗi khi cuộn lần {i+1}: {e}")
                continue
        
        logger.info(f"✅ Hoàn thành cuộn dialog - Đã load đủ element")
        return True
        
    except Exception as e:
        logger.warning(f"⚠️ Lỗi khi cuộn dialog: {e}")
        return False

def click_see_all_button(driver, post_dialog=None):
    """
    Tìm và click vào nút "Xem tất cả" để mở rộng phần bình luận.
    
    Args:
        driver: Selenium WebDriver instance
        post_dialog: Dialog element chứa bài viết (nếu bài viết mở trong dialog)
        
    Returns:
        bool: True nếu click thành công, False nếu không tìm thấy hoặc không click được
    """
    try:
        # Xác định scope tìm kiếm
        search_scope = post_dialog if post_dialog else driver
        scope_name = "trong dialog bài viết" if post_dialog else "trên page"
        
        logger.info(f"🔍 Đang tìm nút 'Xem tất cả' {scope_name}...")
        
        # Selector cho nút "Xem tất cả" dựa trên HTML cung cấp
        see_all_selectors = [
            # Selector chính với aria-label
            ".//div[@aria-label='Xem tất cả' and @role='button']",
            # Selector dự phòng với text
            ".//div[@role='button']//span[contains(text(), 'Xem tất cả')]",
            ".//span[contains(text(), 'Xem tất cả')]/ancestor::div[@role='button']",
            # Selector với class cụ thể
            ".//div[contains(@class, 'x1i10hfl') and @role='button' and @aria-label='Xem tất cả']"
        ]
        
        for selector in see_all_selectors:
            try:
                if post_dialog:
                    # Tìm trong dialog
                    see_all_button = post_dialog.find_element(By.XPATH, selector)
                    if not see_all_button.is_displayed():
                        continue
                else:
                    # Tìm trên page
                    see_all_button = WebDriverWait(driver, 3).until(
                        EC.element_to_be_clickable((By.XPATH, selector))
                    )
                
                # Thử click bằng JavaScript
                try:
                    driver.execute_script("arguments[0].click();", see_all_button)
                    logger.info(f"✅ Đã click vào nút 'Xem tất cả' bằng JavaScript {scope_name}")
                    time.sleep(2)  # Chờ UI cập nhật
                    return True
                except Exception as e:
                    logger.debug(f"⚠️ JavaScript click thất bại: {e}")
                    
                    # Thử click thông thường
                    try:
                        see_all_button.click()
                        logger.info(f"✅ Đã click vào nút 'Xem tất cả' bằng click thông thường {scope_name}")
                        time.sleep(2)  # Chờ UI cập nhật
                        return True
                    except Exception as e2:
                        logger.debug(f"⚠️ Click thông thường thất bại: {e2}")
                        continue
                        
            except (TimeoutException, NoSuchElementException):
                logger.debug(f"⚠️ Timeout hoặc không tìm thấy với selector: {selector[:50]}...")
                continue
            except Exception as e:
                logger.debug(f"⚠️ Lỗi với selector: {e}")
                continue
        
        logger.info(f"ℹ️ Không tìm thấy nút 'Xem tất cả' {scope_name} (có thể đã mở rộng sẵn hoặc không có nút này)")
        return False
        
    except Exception as e:
        logger.warning(f"⚠️ Lỗi khi click nút 'Xem tất cả': {e}")
        return False

def find_comment_sort_dropdown(driver, post_dialog=None):
    """
    Tìm dropdown sắp xếp bình luận.
    
    Args:
        driver: Selenium WebDriver instance
        post_dialog: Dialog element chứa bài viết (nếu bài viết mở trong dialog)
        
    Returns:
        WebElement: Dropdown element hoặc None
    """
    try:
        # Xác định scope tìm kiếm
        search_scope = post_dialog if post_dialog else driver
        scope_name = "trong dialog bài viết" if post_dialog else "trên page"
        
        logger.info(f"🔍 Đang tìm dropdown sắp xếp bình luận {scope_name}...")
        
        # Tìm dropdown theo text "Phù hợp nhất"
        dropdown_selectors = [
            ".//div[contains(@aria-expanded, 'false') and contains(@aria-haspopup, 'menu') and contains(@class, 'x1i10hfl')]//span[contains(text(), 'Phù hợp nhất')]",
            ".//div[contains(@aria-expanded, 'false') and contains(@aria-haspopup, 'menu')]//span[contains(text(), 'Phù hợp nhất')]",
            ".//div[@role='button' and contains(@class, 'x1i10hfl')]//span[contains(text(), 'Phù hợp nhất')]",
            ".//span[contains(text(), 'Phù hợp nhất')]/ancestor::div[@role='button']"
        ]
        
        for selector in dropdown_selectors:
            try:
                if post_dialog:
                    # Tìm trong dialog
                    element = post_dialog.find_element(By.XPATH, selector)
                    if element.is_displayed():
                        logger.info(f"✅ Tìm thấy dropdown sắp xếp bình luận trong dialog bằng selector: {selector}")
                        return element
                else:
                    # Tìm trên page
                    element = WebDriverWait(driver, 5).until(
                        EC.element_to_be_clickable((By.XPATH, selector))
                    )
                    logger.info(f"✅ Tìm thấy dropdown sắp xếp bình luận trên page bằng selector: {selector}")
                    return element
            except (TimeoutException, NoSuchElementException):
                continue
        
        # Fallback: Tìm theo class cụ thể
        logger.info(f"🔍 Đang tìm dropdown sắp xếp bình luận bằng fallback {scope_name}...")
        
        fallback_selectors = [
            ".//div[contains(@class, 'x1i10hfl') and contains(@class, 'xjbqb8w') and contains(@class, 'x1ejq31n') and contains(@aria-expanded, 'false')]",
            ".//div[contains(@class, 'x1i10hfl') and contains(@aria-haspopup, 'menu')]"
        ]
        
        for selector in fallback_selectors:
            try:
                elements = search_scope.find_elements(By.XPATH, selector)
                for element in elements:
                    if 'Phù hợp nhất' in element.text and element.is_displayed():
                        logger.info(f"✅ Tìm thấy dropdown sắp xếp bình luận bằng fallback: {element.text}")
                        return element
            except:
                continue
        
        # Fallback cuối: Tìm tất cả div có chứa text "Phù hợp nhất"
        logger.info(f"🔍 Fallback cuối: Tìm tất cả div chứa 'Phù hợp nhất' {scope_name}...")
        all_divs = search_scope.find_elements(By.XPATH, ".//div")
        for div in all_divs:
            try:
                if 'Phù hợp nhất' in div.text and 'role' in div.get_attribute('outerHTML') and div.is_displayed():
                    logger.info(f"✅ Tìm thấy dropdown sắp xếp bình luận bằng fallback cuối: {div.text}")
                    return div
            except:
                continue
        
        logger.warning(f"⚠️ Không tìm thấy dropdown sắp xếp bình luận {scope_name}")
        return None
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi tìm dropdown sắp xếp bình luận: {e}")
        return None

def click_all_comments_option(driver, post_dialog=None):
    """
    Click vào option "Tất cả bình luận" trong menu dropdown.
    
    Args:
        driver: Selenium WebDriver instance
        post_dialog: Dialog element chứa bài viết (nếu bài viết mở trong dialog)
        
    Returns:
        bool: True nếu click thành công
    """
    try:
        # Xác định scope tìm kiếm
        search_scope = post_dialog if post_dialog else driver
        scope_name = "trong dialog bài viết" if post_dialog else "trên page"
        
        logger.info(f"🔄 Đang tìm và click option 'Tất cả bình luận' {scope_name}...")
        
        # Tìm option "Tất cả bình luận" với nhiều selector khác nhau
        all_comments_selectors = [
            ".//div[@role='menuitem']//span[contains(text(), 'Tất cả bình luận')]",
            ".//span[contains(text(), 'Tất cả bình luận')]/ancestor::div[@role='menuitem']",
            ".//div[contains(@class, 'x1i10hfl') and contains(@class, 'xjbqb8w')]//span[contains(text(), 'Tất cả bình luận')]",
            ".//span[text()='Tất cả bình luận']/ancestor::div[contains(@class, 'x1i10hfl')]"
        ]
        
        for i, selector in enumerate(all_comments_selectors):
            try:
                logger.debug(f"🔍 Thử selector {i+1}: {selector}")
                if post_dialog:
                    # Tìm trong dialog (menu có thể nằm ngoài dialog, nên tìm từ driver)
                    all_comments_option = WebDriverWait(driver, 5).until(
                        EC.element_to_be_clickable((By.XPATH, selector.replace('./', '//')))
                    )
                else:
                    all_comments_option = WebDriverWait(driver, 5).until(
                        EC.element_to_be_clickable((By.XPATH, selector))
                    )
                
                # Thử click bằng JavaScript trước
                try:
                    driver.execute_script("arguments[0].click();", all_comments_option)
                    logger.info("✅ Đã click 'Tất cả bình luận' bằng JavaScript")
                    time.sleep(2)  # Chờ UI cập nhật
                    return True
                except Exception as e:
                    logger.debug(f"⚠️ JavaScript click thất bại: {e}")
                    
                    # Thử click thông thường
                    try:
                        all_comments_option.click()
                        logger.info("✅ Đã click 'Tất cả bình luận' bằng click thông thường")
                        time.sleep(2)  # Chờ UI cập nhật
                        return True
                    except Exception as e2:
                        logger.debug(f"⚠️ Click thông thường thất bại: {e2}")
                        continue
                        
            except TimeoutException:
                logger.debug(f"⚠️ Timeout với selector {i+1}")
                continue
            except Exception as e:
                logger.debug(f"⚠️ Lỗi với selector {i+1}: {e}")
                continue
        
        # Fallback: Tìm theo text content
        try:
            all_spans = driver.find_elements(By.XPATH, "//span")
            for span in all_spans:
                try:
                    if span.text.strip() == "Tất cả bình luận":
                        parent = span.find_element(By.XPATH, "./ancestor::div[contains(@class, 'x1i10hfl')]")
                        driver.execute_script("arguments[0].click();", parent)
                        logger.info("✅ Đã click 'Tất cả bình luận' bằng fallback")
                        time.sleep(2)
                        return True
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"⚠️ Fallback tìm 'Tất cả bình luận' thất bại: {e}")
        
        logger.warning("⚠️ Không thể tìm thấy hoặc click 'Tất cả bình luận'")
        return False
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi click 'Tất cả bình luận': {e}")
        return False


def click_reply_buttons(driver, post_dialog=None):
    """
    Click vào tất cả các nút "Xem phản hồi" để load reply comments.
    
    Args:
        driver: Selenium WebDriver instance
        post_dialog: Dialog element chứa bài viết (nếu bài viết mở trong dialog)
        
    Returns:
        int: Số lượng nút đã click thành công
    """
    try:
        # Xác định scope tìm kiếm
        search_scope = post_dialog if post_dialog else driver
        scope_name = "trong dialog" if post_dialog else "trên page"
        
        logger.info(f"🔄 Đang tìm và click các nút 'Xem phản hồi' {scope_name}...")
        
        # Tìm tất cả các nút có chứa text "phản hồi" hoặc "trả lời"
        reply_selectors = [
            ".//div[@role='button']//span[contains(text(), 'phản hồi') or contains(text(), 'Phản hồi')]",
            ".//div[@role='button']//span[contains(text(), 'trả lời') or contains(text(), 'Trả lời')]",
            ".//span[contains(text(), 'phản hồi') or contains(text(), 'Phản hồi')]/ancestor::div[@role='button']",
            ".//span[contains(text(), 'trả lời') or contains(text(), 'Trả lời')]/ancestor::div[@role='button']"
        ]
        
        clicked_count = 0
        processed_buttons = set()  # Để tránh click trùng lặp
        
        for selector in reply_selectors:
            try:
                reply_buttons = search_scope.find_elements(By.XPATH, selector)
                for button in reply_buttons:
                    try:
                        # Lấy text của button để kiểm tra
                        button_text = button.text.strip()
                        if not button_text or len(button_text) > 50:  # Bỏ qua button không có text hoặc text quá dài
                            continue
                            
                        # Kiểm tra xem đã click button này chưa
                        button_id = id(button)
                        if button_id in processed_buttons:
                            continue
                        processed_buttons.add(button_id)
                        
                        # Kiểm tra text có chứa từ khóa reply không
                        if any(keyword in button_text.lower() for keyword in ['phản hồi', 'trả lời']):
                            # Click vào button
                            driver.execute_script("arguments[0].click();", button)
                            logger.info(f"✅ Đã click vào nút reply: '{button_text}'")
                            clicked_count += 1
                            time.sleep(1)  # Chờ một chút giữa các lần click
                            
                    except Exception as e:
                        logger.debug(f"⚠️ Không thể click button: {e}")
                        continue
                        
            except Exception as e:
                logger.debug(f"⚠️ Lỗi với selector: {e}")
                continue
        
        if clicked_count > 0:
            logger.info(f"✅ Đã click vào {clicked_count} nút reply {scope_name}")
            time.sleep(3)  # Chờ load reply comments
        else:
            logger.info(f"ℹ️ Không tìm thấy nút reply nào để click {scope_name}")
        
        return clicked_count
            
    except Exception as e:
        logger.warning(f"⚠️ Lỗi khi click nút reply: {e}")
        return False


def has_more_comments_button(driver):
    """
    Kiểm tra xem còn nút "Xem thêm bình luận" không.
    
    Args:
        driver: Selenium WebDriver instance
        
    Returns:
        bool: True nếu còn nút "Xem thêm bình luận"
    """
    try:
        # Selector cho nút "Xem thêm bình luận"
        see_more_selectors = [
            ".//div[contains(@class, 'x1i10hfl') and contains(@class, 'xjbqb8w') and contains(@class, 'x1q0g3np')]//span[contains(text(), 'Xem thêm bình luận')]",
            ".//span[contains(text(), 'Xem thêm bình luận')]",
            ".//div[@role='button']//span[contains(text(), 'Xem thêm bình luận')]",
            ".//div[contains(@class, 'x1i10hfl')]//span[contains(text(), 'Xem thêm bình luận')]"
        ]
        
        for selector in see_more_selectors:
            try:
                see_more_elements = driver.find_elements(By.XPATH, selector)
                for element in see_more_elements:
                    try:
                        if element.is_displayed() and element.is_enabled():
                            return True
                    except Exception:
                        continue
            except Exception:
                continue
        
        return False
    except Exception as e:
        logger.debug(f"Lỗi khi kiểm tra nút 'Xem thêm bình luận': {e}")
        return False

def click_see_more_comments(driver, post_dialog=None):
    """
    Tìm và click vào nút "Xem thêm bình luận" nếu có.
    
    Args:
        driver: Selenium WebDriver instance
        post_dialog: Dialog element chứa bài viết (nếu bài viết mở trong dialog)
        
    Returns:
        bool: True nếu đã click vào ít nhất một nút
    """
    try:
        # Xác định scope tìm kiếm
        search_scope = post_dialog if post_dialog else driver
        
        # Selector cho nút "Xem thêm bình luận"
        see_more_selectors = [
            ".//div[contains(@class, 'x1i10hfl') and contains(@class, 'xjbqb8w') and contains(@class, 'x1q0g3np')]//span[contains(text(), 'Xem thêm bình luận')]",
            ".//span[contains(text(), 'Xem thêm bình luận')]",
            ".//div[@role='button']//span[contains(text(), 'Xem thêm bình luận')]",
            ".//div[contains(@class, 'x1i10hfl')]//span[contains(text(), 'Xem thêm bình luận')]"
        ]
        
        for selector in see_more_selectors:
            try:
                see_more_elements = search_scope.find_elements(By.XPATH, selector)
                for element in see_more_elements:
                    try:
                        # Kiểm tra xem element có visible và clickable không
                        if element.is_displayed() and element.is_enabled():
                            # Scroll đến element trước khi click
                            driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", element)
                            time.sleep(1)
                            
                            # Click vào element
                            driver.execute_script("arguments[0].click();", element)
                            logger.info("🔄 Đã click vào 'Xem thêm bình luận'")
                            time.sleep(3)  # Chờ load thêm bình luận
                            return True
                    except Exception as e:
                        logger.debug(f"Không thể click element: {e}")
                        continue
            except Exception as e:
                logger.debug(f"Lỗi với selector {selector}: {e}")
                continue
        
        return False
    except Exception as e:
        logger.debug(f"Lỗi khi tìm 'Xem thêm bình luận': {e}")
        return False

def scroll_to_load_all_comments(driver, max_scrolls=50):
    """
    Cuộn trang để load tất cả bình luận với logic thông minh dừng sớm.
    
    Args:
        driver: Selenium WebDriver instance
        max_scrolls: Số lần cuộn tối đa
        
    Returns:
        bool: True nếu đã cuộn đủ
    """
    try:
        logger.info(f"🔄 Bắt đầu cuộn để load tất cả bình luận...")
        
        # Theo dõi comment_id để phát hiện bình luận mới
        previous_comment_ids = set()
        no_new_comments_count = 0
        scroll_strategies = [
            "window.scrollTo(0, document.body.scrollHeight);",  # Cuộn xuống cuối trang
            "window.scrollBy(0, 1000);",  # Cuộn từng đoạn nhỏ
            "window.scrollBy(0, 500);",   # Cuộn chậm hơn
        ]
        
        for i in range(max_scrolls):
            try:
                # Kiểm tra xem còn nút "Xem thêm bình luận" không trước khi cuộn
                if not has_more_comments_button(driver):
                    logger.info("✅ Không còn nút 'Xem thêm bình luận' - dừng cuộn")
                    break
                
                # Sử dụng chiến lược cuộn khác nhau
                strategy_index = i % len(scroll_strategies)
                scroll_script = scroll_strategies[strategy_index]
                
                # Cuộn trang
                driver.execute_script(scroll_script)
                logger.debug(f"📜 Đã cuộn lần {i+1} (chiến lược {strategy_index + 1})")
                
                # Chờ load nội dung mới với thời gian khác nhau
                if i % 5 == 0:  # Mỗi 5 lần cuộn, chờ lâu hơn
                    time.sleep(3)
                else:
                    time.sleep(1.5)
                
                # Kiểm tra và click "Xem thêm bình luận" nếu có
                if click_see_more_comments(driver):
                    logger.info("🔄 Đã click 'Xem thêm bình luận', chờ load...")
                    time.sleep(2)
                
                # Thử cuộn đến phần tử bình luận cuối cùng
                try:
                    last_comment = driver.find_elements(By.XPATH, "//div[@class='x78zum5 xdt5ytf' and @data-virtualized='false']")[-1]
                    driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", last_comment)
                    time.sleep(1)
                except:
                    pass
                
                # Lấy danh sách comment_id hiện tại
                current_comment_ids = get_comment_ids_from_page(driver)
                current_count = len(current_comment_ids)
                
                # Kiểm tra xem có comment_id mới nào không
                new_comment_ids = current_comment_ids - previous_comment_ids
                
                if new_comment_ids:
                    logger.info(f"📊 Cuộn {i+1}: Tìm thấy {len(new_comment_ids)} comment_id mới, tổng cộng {current_count} bình luận")
                    no_new_comments_count = 0  # Reset counter khi có bình luận mới
                    previous_comment_ids = current_comment_ids.copy()
                else:
                    no_new_comments_count += 1
                    logger.info(f"📊 Cuộn {i+1}: Không có comment_id mới ({no_new_comments_count}/3), tổng cộng {current_count} bình luận")
                    
                    # Dừng sớm nếu không có bình luận mới sau 3 lần cuộn liên tiếp
                    if no_new_comments_count >= 3:
                        logger.info("🔄 Không có bình luận mới sau 3 lần cuộn liên tiếp - dừng cuộn")
                        break
                
                # Nếu đã lấy được nhiều bình luận, có thể dừng sớm
                if current_count > 50 and i > 10:
                    logger.info(f"✅ Đã lấy được {current_count} người bình luận, có thể dừng sớm")
                    break
                    
            except Exception as e:
                logger.warning(f"⚠️ Lỗi trong vòng cuộn {i+1}: {e}")
                continue
        
        logger.info(f"🔄 Hoàn thành cuộn sau {i+1} lần")
        return True
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi cuộn trang: {e}")
        return False

def get_comment_ids_from_page(driver):
    """
    Lấy danh sách comment_id từ trang hiện tại.
    
    Args:
        driver: Selenium WebDriver instance
        
    Returns:
        set: Set các comment_id tìm được
    """
    comment_ids = set()
    
    try:
        # Tìm tất cả link có chứa comment_id
        comment_id_selectors = [
            "//a[contains(@href, 'comment_id=')]",
            "//a[contains(@href, 'comment_id=') and contains(@href, 'fbid=')]"
        ]
        
        for selector in comment_id_selectors:
            try:
                links = driver.find_elements(By.XPATH, selector)
                for link in links:
                    try:
                        href = link.get_attribute('href')
                        if href and 'comment_id=' in href:
                            comment_id = href.split('comment_id=')[1].split('&')[0]
                            if comment_id and comment_id.strip():
                                comment_ids.add(comment_id.strip())
                    except Exception:
                        continue
            except Exception:
                continue
        
        return comment_ids
        
    except Exception as e:
        logger.debug(f"⚠️ Lỗi khi lấy comment_id: {e}")
        return comment_ids

def extract_single_comment_info(element, index):
    """Trích xuất thông tin từ một element bình luận đơn lẻ - chỉ lấy comment_id, name, content, username"""
    comment_info = {
        'comment_id': None,
        'name': '',
        'content': '',
        'username': None
    }
    
    try:
        # Tìm tên người bình luận
        name_selectors = [
            ".//a[contains(@href, 'facebook.com/') and contains(@href, 'comment_id=')]//span[@dir='auto' and contains(@class, 'x193iq5w')]",
            ".//a[contains(@href, 'facebook.com/')]//span[@dir='auto']",
            ".//span[@dir='auto' and contains(@class, 'x193iq5w') and contains(@class, 'xeuugli')]",
            ".//div[contains(@class, 'xmjcpbm')]//a[contains(@href, 'facebook.com/')]//span[@dir='auto']",
            ".//div[contains(@class, 'xmjcpbm')]//span[@dir='auto' and contains(@class, 'x193iq5w')]",
            ".//span[@dir='auto']",
            ".//a[contains(@class, 'x1i10hfl')]//span"
        ]
        
        for selector in name_selectors:
            name_spans = element.find_elements(By.XPATH, selector)
            for name_span in name_spans:
                name_text = name_span.text.strip()
                
                if (name_text and 
                    len(name_text) > 1 and 
                    len(name_text) < 100 and
                    not any(skip_word in name_text.lower() for skip_word in [
                        'bình luận', 'chia sẻ', 'xem thêm', 'phản hồi', 'đã trả lời',
                        'chỉ báo trạng thái', 'đang hoạt động', 'bạn chung',
                        'nhắn tin', 'thêm bạn', 'theo dõi', 'hủy theo dõi',
                        'thích', 'trả lời', 'tuần', 'ngày', 'giờ', 'phút',
                        'xem', 'thêm', 'bạn', 'chung', 'hoạt động', 'trạng thái',
                        'chỉnh sửa', 'chỉ báo', 'trạng thái', 'online'
                    ]) and
                    not name_text.startswith('·') and
                    not name_text.isdigit() and
                    '\n' not in name_text and
                    not any(char.isdigit() for char in name_text) and
                    not name_text.endswith('...') and
                    not name_text in ['Chỉnh sửa', 'Xóa', 'Báo cáo', 'Ẩn', 'Thích', 'Trả lời']):
                    
                    comment_info['name'] = name_text
                    break
            
            if comment_info.get('name'):
                break
        
        # Tìm link profile để lấy user_id hoặc username
        profile_selectors = [
            ".//a[contains(@href, 'facebook.com/') and contains(@href, 'comment_id=')]",
            ".//a[contains(@href, 'facebook.com/')]",
            ".//a[contains(@href, 'profile.php?id=')]"
        ]
        
        for selector in profile_selectors:
            profile_links = element.find_elements(By.XPATH, selector)
            for link in profile_links:
                try:
                    href = link.get_attribute('href')
                    if href and 'facebook.com' in href:
                        # Lấy comment_id từ href nếu có
                        if 'comment_id=' in href:
                            comment_id = href.split('comment_id=')[1].split('&')[0]
                            if comment_id:
                                comment_info['comment_id'] = comment_id
                        
                        # Lấy user_id hoặc username
                        if '/profile.php?id=' in href:
                            user_id = href.split('id=')[1].split('&')[0]
                            if user_id.isdigit() and len(user_id) > 5:
                                comment_info['user_id'] = user_id
                                break
                        else:
                            # Lấy username từ URL (loại bỏ comment_id)
                            url_parts = href.split('?')[0].rstrip('/').split('/')
                            username = url_parts[-1] if url_parts else ''
                            if (username and 
                                username not in ['friends', 'me', '', 'www.facebook.com', 'facebook.com'] and 
                                len(username) > 2 and
                                not username.startswith('?') and
                                not username.startswith('#') and
                                'comment_id' not in username):
                                comment_info['username'] = username
                                break
                except Exception as e:
                    continue
            
            if comment_info.get('user_id') or comment_info.get('username'):
                break
        
        # Tìm nội dung bình luận
        content_selectors = [
            ".//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6') and contains(@class, 'x1iorvi4')]//span[@dir='auto' and contains(@class, 'x193iq5w')]//div[contains(@class, 'xdj266r')]//div[@dir='auto']",
            ".//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6') and contains(@class, 'x1iorvi4')]//div[@dir='auto']",
            ".//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6')]//span[@dir='auto']//div[@dir='auto']",
            ".//div[contains(@class, 'xmjcpbm')]//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6')]//span[@dir='auto']//div[@dir='auto']",
            ".//div[contains(@class, 'xmjcpbm')]//span[@dir='auto' and contains(@class, 'x193iq5w')]//div[@dir='auto']",
            ".//div[@data-ad-preview='message']//span[@dir='auto']",
            ".//span[@dir='auto' and contains(@class, 'x193iq5w') and not(ancestor::a)]",
            ".//div[contains(@class, 'x11i5rnm')]//span[@dir='auto']",
            ".//div[contains(@class, 'x1iorvi4')]//span[@dir='auto']"
        ]
        
        for selector in content_selectors:
            try:
                content_spans = element.find_elements(By.XPATH, selector)
                for content_span in content_spans:
                    content_text = content_span.text.strip()
                    if (content_text and 
                        len(content_text) > 0 and 
                        content_text != comment_info.get('name', '') and
                        len(content_text) > 2 and
                        not content_text.isdigit() and
                        not any(skip_word in content_text.lower() for skip_word in [
                            'thích', 'trả lời', 'tuần', 'ngày', 'giờ', 'phút',
                            'xem', 'thêm', 'bạn', 'chung', 'hoạt động', 'trạng thái',
                            'bình luận', 'chia sẻ', 'xem thêm', 'phản hồi', 'đã trả lời',
                            'chỉnh sửa', 'chỉ báo trạng thái', 'đang hoạt động'
                        ]) and
                        not (len(content_text) < 20 and not any(char in content_text for char in '.,!?;:') and not ' ' in content_text) and
                        not any(time_word in content_text.lower() for time_word in ['tuần', 'ngày', 'giờ', 'phút', 'week', 'day', 'hour', 'minute'])):
                        comment_info['content'] = content_text
                        break
                if comment_info['content']:
                    break
            except Exception as e:
                continue
        
            
    except Exception as e:
        logger.debug(f"⚠️ Lỗi khi trích xuất thông tin bình luận: {e}")
    
    return comment_info

def find_reply_button_in_element(element):
    """Tìm nút 'Xem phản hồi' trong một element bình luận"""
    reply_button_selectors = [
        ".//span[contains(text(), 'Xem phản hồi') or contains(text(), 'phản hồi')]//ancestor::div[@role='button']",
        ".//div[@role='button']//span[contains(text(), 'Xem phản hồi') or contains(text(), 'phản hồi')]",
        ".//a[contains(text(), 'Xem phản hồi') or contains(text(), 'phản hồi')]",
        ".//span[contains(text(), 'trả lời')]//ancestor::div[@role='button']",
        ".//div[@role='button']//span[contains(text(), 'trả lời')]"
    ]
    
    for selector in reply_button_selectors:
        try:
            button = element.find_element(By.XPATH, selector)
            if button.is_displayed() and button.is_enabled():
                return button
        except:
            continue
    return None

def extract_reply_comments_from_element(element, parent_index):
    """Lấy các reply comments từ một element bình luận đã mở"""
    reply_comments = []
    
    try:
        # Tìm các reply comments trong element
        reply_selectors = [
            ".//div[contains(@class, 'xmjcpbm') and contains(@class, 'xrgxkkn')]",
            ".//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6')]//ancestor::div[contains(@class, 'x78zum5')]//div[contains(@class, 'xmjcpbm')]"
        ]
        
        for selector in reply_selectors:
            try:
                reply_elements = element.find_elements(By.XPATH, selector)
                for j, reply_element in enumerate(reply_elements):
                    try:
                        reply_info = extract_single_comment_info(reply_element, f"{parent_index}_reply_{j}")
                        if reply_info and reply_info.get('name'):
                            reply_comments.append(reply_info)
                            logger.debug(f"✅ Đã thêm reply: {reply_info['name']} - '{reply_info['content'][:30]}...'")
                    except Exception as e:
                        logger.debug(f"⚠️ Lỗi khi xử lý reply: {e}")
                        continue
            except Exception as e:
                logger.debug(f"⚠️ Lỗi với reply selector: {e}")
                continue
                
    except Exception as e:
        logger.debug(f"⚠️ Lỗi khi lấy reply comments: {e}")
    
    return reply_comments

def scroll_and_load_more_comments(driver):
    """Cuộn và click 'Xem thêm bình luận' để load thêm bình luận. Trong quá trình cuộn, nếu thấy nút 'Xem phản hồi' thì vẫn click vào."""
    try:
        # Cuộn xuống để load thêm bình luận
        logger.info("📜 Bắt đầu cuộn để load thêm bình luận...")
        
        # Cuộn từ từ để load thêm bình luận
        for scroll_attempt in range(5):  # Cuộn tối đa 5 lần
            try:
                # Cuộn xuống
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)
                
                # TÌM VÀ CLICK NÚT "XEM PHẢN HỒI" TRONG QUÁ TRÌNH CUỘN
                logger.debug(f"🔍 Tìm nút 'Xem phản hồi' trong lần cuộn {scroll_attempt + 1}...")
                reply_buttons = driver.find_elements(By.XPATH, "//span[contains(text(), 'Xem phản hồi')]//ancestor::div[@role='button']")
                reply_clicked_count = 0
                
                for button in reply_buttons:
                    try:
                        if button.is_displayed() and button.is_enabled():
                            driver.execute_script("arguments[0].click();", button)
                            reply_clicked_count += 1
                            logger.debug(f"🔄 Đã click 'Xem phản hồi' trong quá trình cuộn (lần {reply_clicked_count})")
                            time.sleep(1)  # Chờ ngắn để load reply
                    except Exception as e:
                        continue
                
                if reply_clicked_count > 0:
                    logger.info(f"✅ Đã click {reply_clicked_count} nút 'Xem phản hồi' trong lần cuộn {scroll_attempt + 1}")
                
                # Tìm nút "Xem thêm bình luận" hoặc "Xem thêm"
                load_more_selectors = [
                    "//span[contains(text(), 'Xem thêm bình luận') or contains(text(), 'Xem thêm')]//ancestor::div[@role='button']",
                    "//div[@role='button']//span[contains(text(), 'Xem thêm bình luận') or contains(text(), 'Xem thêm')]",
                    "//a[contains(text(), 'Xem thêm bình luận') or contains(text(), 'Xem thêm')]",
                    "//span[contains(text(), 'Xem thêm')]//ancestor::div[@role='button']",
                    "//div[@role='button']//span[contains(text(), 'Xem thêm')]"
                ]
                
                load_more_clicked = False
                for selector in load_more_selectors:
                    try:
                        load_more_buttons = driver.find_elements(By.XPATH, selector)
                        for button in load_more_buttons:
                            if button.is_displayed() and button.is_enabled():
                                driver.execute_script("arguments[0].click();", button)
                                logger.info(f"🔄 Đã click 'Xem thêm bình luận' (lần {scroll_attempt + 1})")
                                load_more_clicked = True
                                time.sleep(3)  # Chờ load
                                break
                        if load_more_clicked:
                            break
                    except Exception as e:
                        continue
                
                if not load_more_clicked:
                    logger.debug(f"⏭️ Không tìm thấy nút 'Xem thêm' ở lần cuộn {scroll_attempt + 1}")
                    break
                    
            except Exception as e:
                logger.debug(f"⚠️ Lỗi khi cuộn lần {scroll_attempt + 1}: {e}")
                continue
        
        logger.info("✅ Hoàn thành cuộn và load thêm bình luận")
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi cuộn và load thêm bình luận: {e}")

def extract_comments_incremental_scraping(driver, post_dialog=None):
    """Thu thập bình luận với logic: lấy thông tin → cuộn → click Xem thêm → lặp lại
    
    Args:
        driver: Selenium WebDriver instance
        post_dialog: Dialog element chứa bài viết (nếu bài viết mở trong dialog)
    """
    comments = []
    seen_comment_ids = set()
    
    try:
        scope_name = "trong dialog" if post_dialog else "trên page"
        logger.info(f"🚀 Bắt đầu thu thập bình luận {scope_name} với logic: lấy thông tin → cuộn → click Xem thêm")
        
        # Tìm scroll container nếu là dialog
        scroll_container = None
        if post_dialog:
            # Tìm scroll container trong dialog
            scroll_selectors = [
                ".//div[contains(@class, 'x14nfmen') and contains(@class, 'x1s85apg') and contains(@class, 'x5yr21d')]",
                ".//div[@data-visualcompletion='ignore' and @data-thumb='1']",
                ".//div[contains(@style, 'overflow')]"
            ]
            for selector in scroll_selectors:
                try:
                    containers = post_dialog.find_elements(By.XPATH, selector)
                    if containers:
                        scroll_container = containers[0]
                        logger.info(f"✅ Tìm thấy scroll container trong dialog")
                        break
                except:
                    continue
        
        round_count = 0
        max_rounds = 20  # Tối đa 20 vòng lặp
        
        while round_count < max_rounds:
            round_count += 1
            logger.info(f"🔄 === VÒNG LẶP {round_count} ===")
            
            # BƯỚC 1: Lấy thông tin bình luận hiện tại TRƯỚC
            logger.info("📊 Bước 1: Lấy thông tin bình luận hiện tại...")
            new_comments_count = extract_comments_from_current_page(driver, comments, seen_comment_ids, post_dialog)
            logger.info(f"📊 Vòng {round_count}: Thêm {new_comments_count} bình luận mới (Tổng: {len(comments)})")
            
            # BƯỚC 2: Cuộn xuống để load thêm nội dung
            logger.info("📜 Bước 2: Cuộn xuống để load thêm nội dung...")
            if scroll_container:
                # Cuộn trong dialog container
                driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", scroll_container)
            else:
                # Cuộn page bình thường
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(2)
            
            # BƯỚC 3: Click nút "Xem phản hồi" nếu có
            logger.info("🔄 Bước 3: Click nút 'Xem phản hồi' nếu có...")
            reply_clicked = click_reply_buttons(driver, post_dialog)
            if reply_clicked:
                logger.info(f"✅ Đã click {reply_clicked} nút 'Xem phản hồi'")
                time.sleep(2)  # Chờ load reply
            
            # BƯỚC 4: Click nút "Xem thêm bình luận" nếu có
            logger.info("🔄 Bước 4: Click nút 'Xem thêm bình luận' nếu có...")
            load_more_clicked = click_see_more_comments(driver, post_dialog)
            
            # BƯỚC 5: Kiểm tra điều kiện dừng
            if not load_more_clicked and new_comments_count == 0:
                logger.info("⏹️ Không còn nút 'Xem thêm bình luận' và không có bình luận mới - dừng vòng lặp")
                break
            elif load_more_clicked:
                logger.info("✅ Đã click 'Xem thêm bình luận', tiếp tục vòng lặp...")
                time.sleep(3)  # Chờ load thêm bình luận
            else:
                logger.info("ℹ️ Không có nút 'Xem thêm' nào, nhưng vẫn có bình luận mới - tiếp tục...")
                time.sleep(1)
                
    except Exception as e:
        logger.error(f"❌ Lỗi khi thu thập bình luận: {e}")
    
    logger.info(f"✅ Hoàn thành! Đã thu thập {len(comments)} bình luận sau {round_count} vòng lặp")
    return comments

def extract_comments_from_current_page(driver, comments, seen_comment_ids, post_dialog=None):
    """Lấy thông tin bình luận từ trang hiện tại và thêm vào danh sách
    
    Args:
        driver: Selenium WebDriver instance
        comments: List chứa các bình luận đã thu thập
        seen_comment_ids: Set chứa các comment_id đã thấy
        post_dialog: Dialog element chứa bài viết (nếu bài viết mở trong dialog)
    """
    new_comments_count = 0
    
    try:
        # Xác định scope tìm kiếm
        search_scope = post_dialog if post_dialog else driver
        scope_name = "trong dialog" if post_dialog else "trên trang"
        
        # Tìm tất cả phần tử bình luận
        comment_elements = search_scope.find_elements(By.XPATH, ".//div[@role='article']")
        logger.info(f"🔍 Tìm thấy {len(comment_elements)} phần tử bình luận {scope_name}")
        
        for i, element in enumerate(comment_elements):
            try:
                # Lấy thông tin bình luận chính
                comment_info = extract_single_comment_info(element, i)
                
                if comment_info and comment_info.get('name'):
                    # Kiểm tra trùng lặp
                    comment_id = comment_info.get('comment_id')
                    if comment_id and comment_id not in seen_comment_ids:
                        comments.append(comment_info)
                        seen_comment_ids.add(comment_id)
                        new_comments_count += 1
                        logger.debug(f"✅ Đã thêm bình luận chính: {comment_info['name']} - '{comment_info['content'][:50]}...'")
                        
                        # Tìm và lấy các reply comments trong phần tử này
                        reply_comments = extract_reply_comments_from_element(element, i)
                        for reply in reply_comments:
                            reply_id = reply.get('comment_id')
                            if reply_id and reply_id not in seen_comment_ids:
                                comments.append(reply)
                                seen_comment_ids.add(reply_id)
                                new_comments_count += 1
                        
                        if reply_comments:
                            logger.debug(f"✅ Đã thêm {len(reply_comments)} reply cho bình luận: {comment_info['name']}")
                    else:
                        logger.debug(f"⏭️ Bỏ qua bình luận trùng lặp hoặc không có ID: {comment_info.get('name', 'N/A')}")
                else:
                    logger.debug(f"⏭️ Bỏ qua phần tử không có tên người dùng hợp lệ")
                    
            except Exception as e:
                logger.debug(f"⚠️ Lỗi khi xử lý một phần tử bình luận: {e}")
                continue
                
    except Exception as e:
        logger.error(f"❌ Lỗi khi lấy thông tin bình luận từ trang: {e}")
    
    return new_comments_count

def extract_comments_from_page(driver):
    """
    Trích xuất danh sách bình luận từ trang với nhiều selector khác nhau.
    
    Args:
        driver: Selenium WebDriver instance
        
    Returns:
        list: Danh sách bình luận
    """
    comments = []
    seen_comment_ids = set()  # Set để lưu các comment_id đã thấy
    
    try:
        # Selector chính dựa trên cấu trúc HTML mới được cung cấp
        comment_selectors = [
            # Selector chính cho cấu trúc HTML mới
            "//div[contains(@class, 'xwib8y2') and contains(@class, 'xpdmqnj') and contains(@class, 'x1g0dm76') and contains(@class, 'x1y1aw1k')]",
            # Selector dự phòng
            "//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6') and contains(@class, 'x1iorvi4')]",
            "//div[contains(@class, 'x78zum5') and contains(@class, 'xdt5ytf')]",
            "//div[contains(@class, 'x1i10hfl') and contains(@class, 'x1qjc9v5')]//ancestor::div[contains(@class, 'x78zum5')]"
        ]
        
        # Selector cho reply comments (phản hồi)
        reply_selectors = [
            # Selector cho reply comments dựa trên cấu trúc HTML mới
            "//div[contains(@class, 'xmjcpbm') and contains(@class, 'xrgxkkn') and contains(@class, 'x1cwviid')]",
            "//div[contains(@class, 'xwib8y2') and contains(@class, 'xpdmqnj')]//ancestor::div[contains(@class, 'x78zum5')]//div[contains(@class, 'xmjcpbm')]",
            # Selector dự phòng cho reply
            "//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6')]//ancestor::div[contains(@class, 'x78zum5')]//div[contains(@class, 'xmjcpbm')]"
        ]
        
        comment_elements = []
        
        # Tìm main comments
        for selector in comment_selectors:
            try:
                elements = driver.find_elements(By.XPATH, selector)
                if elements:
                    comment_elements.extend(elements)
                    logger.debug(f"🔍 Tìm thấy {len(elements)} main comments với selector: {selector[:50]}...")
            except Exception as e:
                logger.debug(f"⚠️ Lỗi với selector {selector[:30]}...: {e}")
                continue
        
        # Tìm reply comments
        for selector in reply_selectors:
            try:
                elements = driver.find_elements(By.XPATH, selector)
                if elements:
                    comment_elements.extend(elements)
                    logger.debug(f"🔍 Tìm thấy {len(elements)} reply comments với selector: {selector[:50]}...")
            except Exception as e:
                logger.debug(f"⚠️ Lỗi với reply selector {selector[:30]}...: {e}")
                continue
        
        logger.info(f"🔍 Tìm thấy {len(comment_elements)} phần tử bình luận (main + reply) trên trang")
        
        for element in comment_elements:
            try:
                comment_info = {
                    'comment_id': None,
                    'content': '',
                    'time': '',
                    'replies_count': 0
                }
                
                # Tìm tên người bình luận dựa trên cấu trúc HTML mới
                # Tìm trong thẻ a có href chứa facebook.com và comment_id
                name_selectors = [
                    # Selector chính dựa trên HTML mẫu cho main comments
                    ".//a[contains(@href, 'facebook.com/') and contains(@href, 'comment_id=')]//span[@dir='auto' and contains(@class, 'x193iq5w')]",
                    ".//a[contains(@href, 'facebook.com/')]//span[@dir='auto']",
                    ".//span[@dir='auto' and contains(@class, 'x193iq5w') and contains(@class, 'xeuugli')]",
                    # Selector cho reply comments
                    ".//div[contains(@class, 'xmjcpbm')]//a[contains(@href, 'facebook.com/')]//span[@dir='auto']",
                    ".//div[contains(@class, 'xmjcpbm')]//span[@dir='auto' and contains(@class, 'x193iq5w')]",
                    # Selector dự phòng
                    ".//span[@dir='auto']",
                    ".//a[contains(@class, 'x1i10hfl')]//span"
                ]
                
                for selector in name_selectors:
                    name_spans = element.find_elements(By.XPATH, selector)
                    for name_span in name_spans:
                        name_text = name_span.text.strip()
                        
                        # Lấy tên người dùng (bỏ qua các text không phải tên)
                        if (name_text and 
                            len(name_text) > 1 and 
                            len(name_text) < 100 and
                            not any(skip_word in name_text.lower() for skip_word in [
                                'bình luận', 'chia sẻ', 'xem thêm', 'phản hồi', 'đã trả lời',
                                'chỉ báo trạng thái', 'đang hoạt động', 'bạn chung',
                                'nhắn tin', 'thêm bạn', 'theo dõi', 'hủy theo dõi',
                                'thích', 'trả lời', 'tuần', 'ngày', 'giờ', 'phút',
                                'xem', 'thêm', 'bạn', 'chung', 'hoạt động', 'trạng thái',
                                'chỉnh sửa', 'chỉ báo', 'trạng thái', 'online'
                            ]) and
                            not name_text.startswith('·') and
                            not name_text.isdigit() and
                            '\n' not in name_text and
                            not any(char.isdigit() for char in name_text) and
                            not name_text.endswith('...') and
                            not name_text in ['Chỉnh sửa', 'Xóa', 'Báo cáo', 'Ẩn', 'Thích', 'Trả lời']):
                            
                            comment_info['name'] = name_text
                            break
                    
                    if comment_info.get('name'):
                        break
                
                # Tìm link profile để lấy user_id hoặc username dựa trên cấu trúc HTML mới
                profile_selectors = [
                    # Selector chính dựa trên HTML mẫu - tìm link có comment_id
                    ".//a[contains(@href, 'facebook.com/') and contains(@href, 'comment_id=')]",
                    ".//a[contains(@href, 'facebook.com/')]",
                    ".//a[contains(@href, 'profile.php?id=')]"
                ]
                
                for selector in profile_selectors:
                    profile_links = element.find_elements(By.XPATH, selector)
                    for link in profile_links:
                        try:
                            href = link.get_attribute('href')
                            if href and 'facebook.com' in href:
                                # Lấy comment_id từ href nếu có
                                if 'comment_id=' in href:
                                    comment_id = href.split('comment_id=')[1].split('&')[0]
                                    if comment_id:
                                        comment_info['comment_id'] = comment_id
                                
                                # Lấy user_id hoặc username
                                if '/profile.php?id=' in href:
                                    user_id = href.split('id=')[1].split('&')[0]
                                    if user_id.isdigit() and len(user_id) > 5:
                                        comment_info['user_id'] = user_id
                                        break
                                else:
                                    # Lấy username từ URL (loại bỏ comment_id)
                                    url_parts = href.split('?')[0].rstrip('/').split('/')
                                    username = url_parts[-1] if url_parts else ''
                                    if (username and 
                                        username not in ['friends', 'me', '', 'www.facebook.com', 'facebook.com'] and 
                                        len(username) > 2 and
                                        not username.startswith('?') and
                                        not username.startswith('#') and
                                        'comment_id' not in username):
                                        comment_info['username'] = username
                                        break
                        except Exception as e:
                            logger.debug(f"⚠️ Lỗi khi xử lý link profile: {e}")
                            continue
                    
                    if comment_info.get('user_id') or comment_info.get('username'):
                        break
                
                # Tìm nội dung bình luận dựa trên cấu trúc HTML mới
                content_selectors = [
                    # Selector chính dựa trên HTML mẫu - tìm div chứa nội dung bình luận
                    ".//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6') and contains(@class, 'x1iorvi4')]//span[@dir='auto' and contains(@class, 'x193iq5w')]//div[contains(@class, 'xdj266r')]//div[@dir='auto']",
                    ".//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6') and contains(@class, 'x1iorvi4')]//div[@dir='auto']",
                    ".//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6')]//span[@dir='auto']//div[@dir='auto']",
                    # Selector cho reply comments
                    ".//div[contains(@class, 'xmjcpbm')]//div[contains(@class, 'x1lliihq') and contains(@class, 'xjkvuk6')]//span[@dir='auto']//div[@dir='auto']",
                    ".//div[contains(@class, 'xmjcpbm')]//span[@dir='auto' and contains(@class, 'x193iq5w')]//div[@dir='auto']",
                    # Selector dự phòng
                    ".//div[@data-ad-preview='message']//span[@dir='auto']",
                    ".//span[@dir='auto' and contains(@class, 'x193iq5w') and not(ancestor::a)]",
                    ".//div[contains(@class, 'x11i5rnm')]//span[@dir='auto']",
                    ".//div[contains(@class, 'x1iorvi4')]//span[@dir='auto']"
                ]
                
                for selector in content_selectors:
                    try:
                        content_spans = element.find_elements(By.XPATH, selector)
                        for content_span in content_spans:
                            content_text = content_span.text.strip()
                            if (content_text and 
                                len(content_text) > 0 and 
                                content_text != comment_info.get('name', '') and
                                # Kiểm tra không phải tên người dùng (thường ngắn và không có dấu câu)
                                len(content_text) > 2 and
                                not content_text.isdigit() and
                                not any(skip_word in content_text.lower() for skip_word in [
                                    'thích', 'trả lời', 'tuần', 'ngày', 'giờ', 'phút',
                                    'xem', 'thêm', 'bạn', 'chung', 'hoạt động', 'trạng thái',
                                    'bình luận', 'chia sẻ', 'xem thêm', 'phản hồi', 'đã trả lời',
                                    'chỉnh sửa', 'chỉ báo trạng thái', 'đang hoạt động'
                                ]) and
                                # Bỏ qua text có vẻ như tên người dùng (không có dấu câu, ngắn)
                                not (len(content_text) < 20 and not any(char in content_text for char in '.,!?;:') and not ' ' in content_text) and
                                # Kiểm tra không phải thời gian
                                not any(time_word in content_text.lower() for time_word in ['tuần', 'ngày', 'giờ', 'phút', 'week', 'day', 'hour', 'minute'])):
                                comment_info['content'] = content_text
                                logger.debug(f"📝 Tìm thấy nội dung: '{content_text}'")
                                break
                        if comment_info['content']:
                            break
                    except Exception as e:
                        logger.debug(f"⚠️ Lỗi với selector content: {e}")
                        continue
                
                # Tìm thời gian bình luận - cập nhật dựa trên HTML mẫu
                time_selectors = [
                    # Selector chính dựa trên HTML mẫu
                    ".//a[contains(@href, 'comment_id=') and contains(@href, 'fbid=')]",
                    ".//a[contains(@href, 'comment_id=')]",
                    ".//ul[contains(@class, 'x3ct3a4')]//a[contains(@href, 'comment_id=')]",
                    # Selector dự phòng
                    ".//span[contains(text(), 'tuần') or contains(text(), 'ngày') or contains(text(), 'giờ') or contains(text(), 'phút')]",
                    ".//a[contains(@class, 'x1i10hfl')]//span[contains(text(), 'tuần') or contains(text(), 'ngày') or contains(text(), 'giờ') or contains(text(), 'phút')]"
                ]
                
                for selector in time_selectors:
                    try:
                        time_elements = element.find_elements(By.XPATH, selector)
                        for time_elem in time_elements:
                            time_text = time_elem.text.strip()
                            if (time_text and 
                                any(time_word in time_text.lower() for time_word in ['tuần', 'ngày', 'giờ', 'phút', 'week', 'day', 'hour', 'minute']) and
                                len(time_text) < 50):
                                comment_info['time'] = time_text
                                break
                        if comment_info['time']:
                            break
                    except:
                        continue
                
                # Tìm số lượng phản hồi
                try:
                    reply_elements = element.find_elements(By.XPATH, ".//span[contains(text(), 'phản hồi') or contains(text(), 'trả lời')]")
                    for reply_elem in reply_elements:
                        reply_text = reply_elem.text.strip()
                        if 'phản hồi' in reply_text or 'trả lời' in reply_text:
                            # Tìm số trong text
                            import re
                            numbers = re.findall(r'\d+', reply_text)
                            if numbers:
                                comment_info['replies_count'] = int(numbers[0])
                                break
                except:
                    pass
                
                # Kiểm tra comment_id để lọc trùng lặp
                comment_id = comment_info.get('comment_id')
                
                # Bỏ qua nếu comment_id trống hoặc đã tồn tại
                if not comment_id or comment_id.strip() == '':
                    logger.debug(f"⏭️ Bỏ qua bình luận không có comment_id hợp lệ")
                    continue
                
                if comment_id in seen_comment_ids:
                    logger.debug(f"⏭️ Bỏ qua bình luận trùng lặp với comment_id: {comment_id}")
                    continue
                
                # Thêm vào danh sách nếu có tên người dùng hoặc username/user_id
                if comment_info.get('name') or comment_info.get('username') or comment_info.get('user_id'):
                    comments.append(comment_info)
                    seen_comment_ids.add(comment_id)  # Đánh dấu comment_id đã thấy
                    logger.debug(f"✅ Đã thêm bình luận: {comment_info.get('name', 'N/A')} - '{comment_info.get('content', '')[:50]}...' - {comment_info.get('time', 'N/A')} - ID: {comment_id}")
                else:
                    logger.debug(f"⏭️ Bỏ qua phần tử không có thông tin người dùng hợp lệ")
                
            except Exception as e:
                logger.debug(f"⚠️ Lỗi khi xử lý một phần tử bình luận: {e}")
                continue
        
        logger.info(f"✅ Đã trích xuất {len(comments)} bình luận (đã lọc trùng lặp)")
        logger.info(f"📊 Thống kê: {len(seen_comment_ids)} comment_id duy nhất")
        return comments
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi trích xuất danh sách bình luận: {e}")
        return comments


# ========== STANDALONE EXECUTION ==========

if __name__ == "__main__":
    from use_cookies import use_facebook_cookies
    
    print("="*70)
    print("FACEBOOK COMMENT EXTRACTOR - CÔNG CỤ LẤY DANH SÁCH BÌNH LUẬN")
    print("="*70)
    
    # Sử dụng cookies để đăng nhập
    cookies_file = '_internal/data/facebook_cookies.json'
    
    print(f"\n🔐 Đang đăng nhập Facebook bằng cookies từ: {cookies_file}")
    result = use_facebook_cookies(cookies_file, stay_open=False)
    
    if not result or not result.get("success"):
        print("\n❌ Không thể đăng nhập Facebook!")
        exit(1)
    
    driver = result.get("driver")
    
    try:
        # Lấy post ID từ user input
        post_id = '100013681742807_2244005779398792'
        
        if not post_id:
            print("❌ Vui lòng nhập ID bài viết!")
            exit(1)
        
        print(f"🚀 Bắt đầu lấy bình luận cho post: {post_id}")
        print("📜 Sử dụng chiến lược cuộn trang nâng cao để lấy nhiều bình luận hơn...")
        
        # Lấy danh sách bình luận
        result = get_post_comments(driver, post_id)
        
        print(f"\n✅ KẾT QUẢ CUỐI CÙNG:")
        print(f"   📝 ID bài viết: {result.get('post_id', 'N/A')}")
        print(f"   💬 Tổng số bình luận: {result.get('total_comments', 0)}")
        
        # Hiển thị danh sách bình luận
        if result.get('comments'):
            print(f"\n💬 DANH SÁCH BÌNH LUẬN:")
            for i, comment in enumerate(result['comments'][:10]):  # Chỉ hiển thị 10 bình luận đầu
                name = comment.get('name', 'N/A')
                content = comment.get('content', 'N/A')[:50] + '...' if len(comment.get('content', '')) > 50 else comment.get('content', 'N/A')
                time = comment.get('time', 'N/A')
                replies = comment.get('replies_count', 0)
                print(f"   {i+1}. {name} | {content} | {time} | {replies} phản hồi")
            
            if len(result['comments']) > 10:
                print(f"   ... và {len(result['comments']) - 10} bình luận khác")
        
        # Lưu kết quả vào file
        try:
            import os
            os.makedirs("_internal/temp", exist_ok=True)
            comments_file = "_internal/temp/comments_list.json"
            with open(comments_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            print(f"\n💾 Đã lưu kết quả vào file: {comments_file}")
        except Exception as e:
            print(f"⚠️ Không thể lưu file: {e}")
        
        # In ra JSON kết quả (chỉ một phần để không quá dài)
        print(f"\n📄 JSON kết quả (mẫu):")
        sample_result = {
            "post_id": result['post_id'],
            "total_comments": result.get('total_comments', 0),
            "comments": result.get('comments', [])[:3]  # Chỉ hiển thị 3 bình luận đầu tiên
        }
        print(json.dumps(sample_result, ensure_ascii=False, indent=2))
    
    finally:
        try:
            driver.quit()
            print("\n🔒 Đã đóng trình duyệt.")
        except:
            pass
