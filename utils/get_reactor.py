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
from urllib.parse import urlparse, parse_qs

# ========== LOGGER SETUP ==========
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("FacebookReactorExtractor")

def get_post_reactors(driver, post_id):
    """
    Lấy danh sách người đã bày tỏ cảm xúc về một bài viết Facebook.
    
    Args:
        driver: Selenium WebDriver instance (đã đăng nhập Facebook)
        post_id (str): ID của bài viết hoặc URL đầy đủ
        
    Returns:
        dict: JSON chứa id bài viết, id người tương tác, tên người tương tác
    """
    logger.info(f"🚀 Bắt đầu lấy danh sách người đã bày tỏ cảm xúc cho bài viết: {post_id}")
    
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
        
        # Tìm và click vào phần hiển thị số lượng cảm xúc
        # Ưu tiên tìm trong dialog nếu có
        reaction_count_element = find_reaction_count_element(driver, post_dialog)
        
        if not reaction_count_element:
            logger.error("❌ Không tìm thấy phần hiển thị số lượng cảm xúc")
            return {
                "post_id": post_id,
                "reactors": []
            }
        
        # Click vào phần "Tất cả cảm xúc:" để mở dialog
        logger.info("🖱️ Đang click vào phần 'Tất cả cảm xúc:'...")
        
        # Thử nhiều cách click khác nhau
        click_success = False
        try:
            # Cách 1: Click thông thường
            reaction_count_element.click()
            logger.info("✅ Click thông thường thành công")
            click_success = True
        except Exception as e1:
            logger.info(f"⚠️ Click thông thường thất bại: {e1}")
            try:
                # Cách 2: Click bằng JavaScript
                driver.execute_script("arguments[0].click();", reaction_count_element)
                logger.info("✅ Click bằng JavaScript thành công")
                click_success = True
            except Exception as e2:
                logger.info(f"⚠️ Click bằng JavaScript thất bại: {e2}")
                try:
                    # Cách 3: Click bằng ActionChains
                    from selenium.webdriver.common.action_chains import ActionChains
                    ActionChains(driver).move_to_element(reaction_count_element).click().perform()
                    logger.info("✅ Click bằng ActionChains thành công")
                    click_success = True
                except Exception as e3:
                    logger.error(f"❌ Tất cả cách click đều thất bại: {e3}")
        
        if not click_success:
            return {
                "post_id": post_id,
                "reactors": []
            }
        
        # Chờ một chút để dialog load
        time.sleep(3)
        
        # Chờ dialog xuất hiện
        logger.info("⏳ Đang chờ dialog hiển thị...")
        dialog_element = wait_for_reaction_dialog(driver)
        
        if not dialog_element:
            logger.error("❌ Không tìm thấy dialog hiển thị người đã bày tỏ cảm xúc")
            return {
                "post_id": post_id,
                "reactors": []
            }
        
        # Click vào tab "Tất cả" để hiển thị tất cả các loại reaction
        logger.info("🔄 Đang click tab 'Tất cả' để hiển thị tất cả reaction...")
        click_all_tab_in_dialog(driver, dialog_element)
        
        # Lấy tổng số người đã bày tỏ cảm xúc
        logger.info("🔍 Đang lấy tổng số người đã bày tỏ cảm xúc...")
        total_count = get_total_reaction_count(driver)
        
        # Cuộn dialog để load tất cả người
        if total_count > 0:
            logger.info(f"📊 Tổng số người đã bày tỏ cảm xúc: {total_count}")
            # Tăng max_scrolls dựa trên số lượng reactors (ít nhất 50 lần)
            estimated_scrolls = max(50, (total_count // 10) + 20)
            scroll_dialog_to_load_all(driver, dialog_element, total_count, max_scrolls=estimated_scrolls)
        else:
            logger.info("📊 Không tìm thấy tổng số, sẽ cuộn tối đa 50 lần")
            scroll_dialog_to_load_all(driver, dialog_element, 999, max_scrolls=50)
        
        # Lấy danh sách người đã bày tỏ cảm xúc (chỉ name và username/id)
        logger.info("🔍 Đang lấy danh sách người đã bày tỏ cảm xúc...")
        reactors = extract_reactors_from_dialog(driver, dialog_element)
        
        # Đóng dialog
        close_reaction_dialog(driver)
        
        # Tạo kết quả JSON đơn giản
        result = {
            "post_id": post_id,
            "reactors": reactors
        }
        
        logger.info(f"✅ Hoàn thành! Đã lấy được {len(reactors)} người đã bày tỏ cảm xúc")
        return result
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi lấy danh sách người đã bày tỏ cảm xúc: {e}")
        return {
            "post_id": post_id,
            "reactors": []
        }

def find_reaction_count_element(driver, post_dialog=None):
    """
    Tìm phần tử hiển thị "Tất cả cảm xúc:" để click vào.
    
    Args:
        driver: Selenium WebDriver instance
        post_dialog: Dialog element chứa bài viết (nếu bài viết mở trong dialog)
        
    Returns:
        WebElement: Phần tử hiển thị "Tất cả cảm xúc:" hoặc None
    """
    try:
        # Xác định scope tìm kiếm
        search_scope = post_dialog if post_dialog else driver
        scope_name = "trong dialog bài viết" if post_dialog else "trên page"
        
        logger.info(f"🔍 Đang tìm 'Tất cả cảm xúc:' {scope_name}...")
        
        # Tìm theo text "Tất cả cảm xúc:"
        reaction_selectors = [
            ".//div[contains(text(), 'Tất cả cảm xúc:')]",
            ".//div[contains(text(), 'Tất cả cảm xúc')]",
            ".//span[contains(text(), 'Tất cả cảm xúc:')]",
            ".//span[contains(text(), 'Tất cả cảm xúc')]",
            ".//div[contains(@class, 'x9f619') and contains(@class, 'x1ja2u2z') and contains(text(), 'Tất cả cảm xúc')]"
        ]
        
        for selector in reaction_selectors:
            try:
                if post_dialog:
                    # Tìm trong dialog
                    element = post_dialog.find_element(By.XPATH, selector)
                    if element.is_displayed():
                        logger.info(f"✅ Tìm thấy 'Tất cả cảm xúc:' trong dialog bằng selector: {selector}")
                        return element
                else:
                    # Tìm trên page
                    element = WebDriverWait(driver, 5).until(
                        EC.element_to_be_clickable((By.XPATH, selector))
                    )
                    logger.info(f"✅ Tìm thấy 'Tất cả cảm xúc:' trên page bằng selector: {selector}")
                    return element
            except (TimeoutException, NoSuchElementException):
                continue
        
        # Fallback: Tìm theo class cụ thể
        logger.info(f"🔍 Đang tìm 'Tất cả cảm xúc:' bằng fallback {scope_name}...")
        
        fallback_selectors = [
            ".//div[contains(@class, 'x9f619') and contains(@class, 'x1ja2u2z') and contains(@class, 'xzpqnlu')]",
            ".//div[contains(@class, 'x9f619') and contains(@class, 'x1ja2u2z')]"
        ]
        
        for selector in fallback_selectors:
            try:
                elements = search_scope.find_elements(By.XPATH, selector)
                for element in elements:
                    if 'Tất cả cảm xúc' in element.text and element.is_displayed():
                        logger.info(f"✅ Tìm thấy 'Tất cả cảm xúc:' bằng fallback: {element.text}")
                        return element
            except:
                continue
        
        # Fallback cuối: Tìm tất cả div có chứa text "Tất cả cảm xúc"
        logger.info(f"🔍 Fallback cuối: Tìm tất cả div chứa 'Tất cả cảm xúc' {scope_name}...")
        all_divs = search_scope.find_elements(By.XPATH, ".//div")
        for div in all_divs:
            try:
                if 'Tất cả cảm xúc' in div.text and div.is_displayed():
                    logger.info(f"✅ Tìm thấy 'Tất cả cảm xúc:' bằng fallback cuối: {div.text[:50]}...")
                    return div
            except:
                continue
        
        logger.warning(f"⚠️ Không tìm thấy 'Tất cả cảm xúc:' {scope_name}")
        return None
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi tìm 'Tất cả cảm xúc:': {e}")
        return None

def click_all_tab_in_dialog(driver, dialog_element):
    """
    Click vào tab "Tất cả" trong dialog reaction để hiển thị tất cả các loại reaction.
    
    Args:
        driver: Selenium WebDriver instance
        dialog_element: Dialog element
        
    Returns:
        bool: True nếu click thành công
    """
    try:
        logger.info("🔄 Đang tìm và click tab 'Tất cả'...")
        
        # Tìm tab "Tất cả" với nhiều selector khác nhau
        all_tab_selectors = [
            ".//span[contains(@class, 'x193iq5w') and contains(text(), 'Tất cả')]",
            ".//span[text()='Tất cả']",
            ".//div[contains(@aria-label, 'Tất cả')]",
            ".//div[contains(@aria-label, 'Hiển thị') and contains(@aria-label, 'Tất cả')]",
            ".//span[contains(@class, 'html-span') and contains(text(), 'Tất cả')]"
        ]
        
        for i, selector in enumerate(all_tab_selectors):
            try:
                logger.debug(f"🔍 Thử selector {i+1}: {selector}")
                all_tab = dialog_element.find_element(By.XPATH, selector)
                
                # Kiểm tra xem element có thể click được không
                if all_tab.is_displayed() and all_tab.is_enabled():
                    # Thử click bằng JavaScript trước
                    try:
                        driver.execute_script("arguments[0].click();", all_tab)
                        logger.info("✅ Đã click tab 'Tất cả' bằng JavaScript")
                        time.sleep(1)  # Chờ UI cập nhật
                        return True
                    except Exception as e:
                        logger.debug(f"⚠️ JavaScript click thất bại: {e}")
                        
                        # Thử click thông thường
                        try:
                            all_tab.click()
                            logger.info("✅ Đã click tab 'Tất cả' bằng click thông thường")
                            time.sleep(1)  # Chờ UI cập nhật
                            return True
                        except Exception as e2:
                            logger.debug(f"⚠️ Click thông thường thất bại: {e2}")
                            continue
                            
            except Exception as e:
                logger.debug(f"⚠️ Không tìm thấy tab 'Tất cả' với selector {i+1}: {e}")
                continue
        
        # Fallback: Tìm theo text content
        try:
            all_spans = dialog_element.find_elements(By.XPATH, ".//span")
            for span in all_spans:
                try:
                    if span.text.strip() == "Tất cả":
                        driver.execute_script("arguments[0].click();", span)
                        logger.info("✅ Đã click tab 'Tất cả' bằng fallback")
                        time.sleep(1)
                        return True
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"⚠️ Fallback tìm tab 'Tất cả' thất bại: {e}")
        
        logger.warning("⚠️ Không thể tìm thấy hoặc click tab 'Tất cả'")
        return False
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi click tab 'Tất cả': {e}")
        return False

def wait_for_reaction_dialog(driver, timeout=15):
    """
    Chờ dialog hiển thị người đã bày tỏ cảm xúc xuất hiện.
    Dialog này có thể đè lên dialog bài viết (nếu bài viết mở trong dialog).
    
    Chiến lược: Tìm dialog MỚI NHẤT (z-index cao nhất hoặc dialog cuối cùng trong DOM)
    
    Args:
        driver: Selenium WebDriver instance
        timeout (int): Thời gian chờ tối đa (giây)
        
    Returns:
        WebElement: Dialog element hoặc None
    """
    try:
        logger.info("⏳ Đang chờ dialog reaction hiển thị...")
        time.sleep(2)  # Chờ dialog xuất hiện
        
        # Tìm TẤT CẢ dialog hiện tại
        all_dialogs = driver.find_elements(By.XPATH, "//div[@role='dialog']")
        logger.info(f"🔍 Tìm thấy {len(all_dialogs)} dialog(s) trên trang")
        
        # CHIẾN LƯỢC 1: Tìm dialog có tab reaction và KHÔNG có "Bài viết của"
        # Ưu tiên dialog xuất hiện SAU (dialog cuối cùng thỏa mãn điều kiện)
        reaction_dialogs = []
        
        for i, dialog in enumerate(all_dialogs):
            try:
                if not dialog.is_displayed():
                    logger.debug(f"⏭️ Dialog {i+1} không visible")
                    continue
                
                dialog_text = dialog.text
                
                # Dialog reaction có đặc điểm:
                # 1. Chứa tab "Tất cả", "Thích", "Yêu thích", etc.
                # 2. KHÔNG chứa "Bài viết của" (đó là post dialog)
                # 3. Có danh sách người dùng
                has_reaction_tabs = any(keyword in dialog_text for keyword in ['Tất cả', 'Thích', 'Yêu thích', 'Haha', 'Wow', 'Buồn', 'Phẫn nộ'])
                is_not_post_dialog = 'Bài viết của' not in dialog_text
                
                if has_reaction_tabs and is_not_post_dialog:
                    reaction_dialogs.append((i, dialog, dialog_text))
                    logger.debug(f"✅ Dialog {i+1} là ứng viên reaction dialog")
                else:
                    logger.debug(f"⏭️ Dialog {i+1} không phải reaction dialog (has_tabs={has_reaction_tabs}, not_post={is_not_post_dialog})")
                    
            except Exception as e:
                logger.debug(f"⚠️ Lỗi khi kiểm tra dialog {i+1}: {e}")
                continue
        
        # Nếu tìm thấy ứng viên, chọn dialog CUỐI CÙNG (mới nhất, có z-index cao nhất)
        if reaction_dialogs:
            # Lấy dialog cuối cùng trong danh sách (dialog mới nhất)
            idx, reaction_dialog, dialog_text = reaction_dialogs[-1]
            logger.info(f"✅ Tìm thấy dialog reaction (dialog {idx+1}/{len(all_dialogs)}) - Chọn dialog mới nhất")
            logger.debug(f"Dialog text preview: {dialog_text[:200]}...")
            return reaction_dialog
        
        # CHIẾN LƯỢC 2: Tìm dialog có nhiều user elements nhất
        logger.info("🔍 Fallback: Tìm dialog có nhiều user elements nhất...")
        max_users = 0
        best_dialog = None
        best_dialog_idx = -1
        
        for i, dialog in enumerate(all_dialogs):
            try:
                if not dialog.is_displayed():
                    continue
                
                # Bỏ qua dialog có "Bài viết của" (post dialog)
                try:
                    dialog_text = dialog.text
                    if 'Bài viết của' in dialog_text:
                        logger.debug(f"⏭️ Dialog {i+1} là post dialog, bỏ qua")
                        continue
                except:
                    pass
                
                # Đếm số lượng user elements
                user_elements = dialog.find_elements(By.XPATH, ".//div[contains(@class, 'x6s0dn4') and contains(@class, 'x1obq294')]")
                user_count = len(user_elements)
                
                logger.debug(f"Dialog {i+1}: {user_count} user elements")
                
                if user_count > max_users:
                    max_users = user_count
                    best_dialog = dialog
                    best_dialog_idx = i
                    
            except:
                continue
        
        if best_dialog and max_users > 0:
            logger.info(f"✅ Tìm thấy dialog reaction bằng fallback (dialog {best_dialog_idx+1}, {max_users} user elements)")
            return best_dialog
        
        logger.warning("⚠️ Không tìm thấy dialog hiển thị người đã bày tỏ cảm xúc")
        return None
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi chờ dialog: {e}")
        return None

def extract_reactors_from_dialog(driver, dialog_element):
    """
    Trích xuất danh sách người đã bày tỏ cảm xúc từ dialog.
    
    Args:
        driver: Selenium WebDriver instance
        dialog_element: Dialog element chứa danh sách người đã bày tỏ cảm xúc
        
    Returns:
        list: Danh sách người đã bày tỏ cảm xúc
    """
    reactors = []
    
    try:
        # Tìm các phần tử chứa thông tin người dùng trong dialog
        # CẤU TRÚC MỚI: Khi bài viết trong dialog, reaction dialog đè lên
        # User container: <div data-visualcompletion="ignore-dynamic" style="padding-left: 8px; padding-right: 8px;">
        # User element: <div class="x6s0dn4 x1q0q8m5 x1qhh985 x18b5jzi x10w94by x1t7ytsu x14e42zd x13fuv20 x972fbf x9f619 x78zum5 x1q0g3np x1iyjqo2 xs83m0k x1qughib xat24cr x14z9mp x1lziwak xdj266r xeuugli x18d9i69 xf159sx xmzvs34 xexx8yu x1n2onr6 x1ja2u2z x1gg8mnh">
        
        user_elements = []
        
        # Thử tìm trong container mới (khi bài viết trong dialog)
        try:
            container = dialog_element.find_element(By.XPATH, ".//div[@data-visualcompletion='ignore-dynamic']")
            logger.info("✅ Tìm thấy container mới (data-visualcompletion='ignore-dynamic')")
            user_elements = container.find_elements(By.XPATH, ".//div[contains(@class, 'x6s0dn4') and contains(@class, 'x1q0g3np') and contains(@class, 'x1iyjqo2')]")
            logger.info(f"🔍 Tìm thấy {len(user_elements)} user elements trong container mới")
        except:
            logger.debug("⏭️ Không tìm thấy container mới, thử cấu trúc cũ...")
        
        # Fallback 1: Tìm theo cấu trúc cũ
        if not user_elements:
            user_elements = dialog_element.find_elements(By.XPATH, ".//div[contains(@class, 'x6s0dn4') and contains(@class, 'x1obq294') and contains(@class, 'x5a5i1n')]")
            logger.info(f"🔍 Fallback 1: Tìm thấy {len(user_elements)} user elements (cấu trúc cũ)")
        
        # Fallback 2: Tìm theo class khác
        if not user_elements:
            user_elements = dialog_element.find_elements(By.XPATH, ".//div[contains(@class, 'x1iyjqo2') and contains(@class, 'x1n2onr6')]")
            logger.info(f"🔍 Fallback 2: Tìm thấy {len(user_elements)} user elements")
        
        logger.info(f"📊 Tổng cộng tìm thấy {len(user_elements)} phần tử người dùng trong dialog")
        
        for element in user_elements:
            try:
                reactor_info = {}
                
                # Tìm tên người dùng - chỉ lấy tên thật, bỏ qua text khác
                name_spans = element.find_elements(By.XPATH, ".//span[@dir='auto' and contains(@class, 'x193iq5w')]")
                if not name_spans:
                    name_spans = element.find_elements(By.XPATH, ".//span[@dir='auto']")
                
                for name_span in name_spans:
                    name_text = name_span.text.strip()
                    
                    # Bỏ qua những text không phải tên người dùng
                    if (name_text and 
                        len(name_text) > 1 and 
                        len(name_text) < 100 and
                        not any(skip_word in name_text.lower() for skip_word in [
                            'bình luận', 'chia sẻ', 'xem thêm', 'phản hồi', 'đã trả lời',
                            'chỉ báo trạng thái', 'đang hoạt động', 'bạn chung',
                            'nhắn tin', 'thêm bạn', 'theo dõi', 'hủy theo dõi'
                        ]) and
                        not name_text.startswith('·') and
                        not name_text.isdigit() and
                        '\n' not in name_text):  # Bỏ qua text có xuống dòng
                        
                        reactor_info['name'] = name_text
                        break
                
                # Tìm link profile để lấy user_id hoặc username
                profile_links = element.find_elements(By.XPATH, ".//a[contains(@href, 'facebook.com/')]")
                for link in profile_links:
                    href = link.get_attribute('href')
                    if href and 'facebook.com' in href:
                        try:
                            parsed = urlparse(href)
                            path = (parsed.path or '').rstrip('/')
                            # Trường hợp profile.php?id=...
                            if path.endswith('/profile.php') or path == '/profile.php':
                                qs = parse_qs(parsed.query or '')
                                user_id = (qs.get('id', [''])[0] or '').strip()
                                if user_id.isdigit():
                                    reactor_info['user_id'] = user_id
                                    break
                            else:
                                # Lấy username từ path, loại bỏ query/fragment
                                username = path.split('/')[-1]
                                # Một số link có thể có dạng .../user/username hoặc .../people/...
                                # Ở đây ta chỉ cần slug cuối cùng
                                if username:
                                    # Lọc bỏ các slug không hợp lệ và từ khóa đặc biệt
                                    invalid_slugs = {'friends', 'me', 'groups', 'events'}
                                    if username not in invalid_slugs and len(username) > 2:
                                        reactor_info['username'] = username
                                        break
                        except Exception:
                            # Fallback cũ nếu urlparse lỗi
                            if '/profile.php?id=' in href:
                                user_id = href.split('id=')[1].split('&')[0]
                                if user_id.isdigit():
                                    reactor_info['user_id'] = user_id
                                    break
                            else:
                                username = href.rstrip('/').split('/')[-1].split('?')[0]
                                if username and username not in ['friends', 'me', ''] and len(username) > 2:
                                    reactor_info['username'] = username
                                    break
                
                # Chỉ thêm vào danh sách nếu có tên người dùng hợp lệ
                if reactor_info.get('name'):
                    # Tránh trùng lặp
                    is_duplicate = False
                    for existing_reactor in reactors:
                        if (reactor_info.get('name') and existing_reactor.get('name') and 
                            reactor_info.get('name') == existing_reactor.get('name')):
                            is_duplicate = True
                            break
                        if (reactor_info.get('user_id') and existing_reactor.get('user_id') and 
                            reactor_info.get('user_id') == existing_reactor.get('user_id')):
                            is_duplicate = True
                            break
                        if (reactor_info.get('username') and existing_reactor.get('username') and 
                            reactor_info.get('username') == existing_reactor.get('username')):
                            is_duplicate = True
                            break
                    
                    if not is_duplicate:
                        reactors.append(reactor_info)
                        logger.debug(f"✅ Đã thêm người dùng: {reactor_info}")
                else:
                    logger.debug(f"⏭️ Bỏ qua phần tử không có tên người dùng hợp lệ")
                
            except Exception as e:
                logger.debug(f"⚠️ Lỗi khi xử lý một phần tử người dùng: {e}")
                continue
        
        logger.info(f"✅ Đã trích xuất {len(reactors)} người đã bày tỏ cảm xúc")
        return reactors
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi trích xuất danh sách người đã bày tỏ cảm xúc: {e}")
        return reactors

def get_total_reaction_count(driver):
    """
    Lấy tổng số người đã bày tỏ cảm xúc từ span chứa số.
    
    Args:
        driver: Selenium WebDriver instance
        
    Returns:
        int: Tổng số người đã bày tỏ cảm xúc
    """
    try:
        # Tìm span chứa số tổng cảm xúc
        count_selectors = [
            "//span[contains(@class, 'x1kmio9f') and contains(@class, 'x6ikm8r')]//span[contains(@class, 'xt0b8zv')]",
            "//span[contains(@class, 'xt0b8zv') and contains(@class, 'x135b78x')]",
            "//span[contains(@class, 'xt0b8zv')]"
        ]
        
        for selector in count_selectors:
            try:
                elements = driver.find_elements(By.XPATH, selector)
                for element in elements:
                    text = element.text.strip()
                    if text.isdigit():
                        count = int(text)
                        logger.info(f"✅ Tìm thấy tổng số cảm xúc: {count}")
                        return count
            except:
                continue
        
        logger.warning("⚠️ Không tìm thấy tổng số cảm xúc")
        return 0
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi lấy tổng số cảm xúc: {e}")
        return 0


def scroll_dialog_to_load_all(driver, dialog_element, target_count, max_scrolls=10):
    """
    Cuộn dialog để load tất cả người đã bày tỏ cảm xúc.
    Dialog này là reaction dialog (có thể đè lên dialog bài viết).
    
    Args:
        driver: Selenium WebDriver instance
        dialog_element: Dialog element để cuộn (reaction dialog)
        target_count: Số lượng người cần lấy
        max_scrolls: Số lần cuộn tối đa
        
    Returns:
        bool: True nếu đã load đủ hoặc không thể load thêm
    """
    try:
        if not dialog_element:
            logger.warning("⚠️ Không có dialog để cuộn")
            return False
        
        logger.info(f"🔄 Bắt đầu cuộn reaction dialog để load tất cả người dùng...")
        
        # Tìm container chính để cuộn trong REACTION DIALOG
        scrollable_element = None
        
        try:
            # Thử nhiều selector khác nhau cho scroll container trong reaction dialog
            container_selectors = [
                # Selector MỚI: Container cha của data-visualcompletion="ignore-dynamic" (cho dialog đè lên dialog)
                ".//div[@data-visualcompletion='ignore-dynamic']/parent::div",
                # Selector 1: Container với overflow và scrollable
                ".//div[contains(@style, 'overflow') and contains(@class, 'x78zum5')]",
                # Selector 2: Container chứa danh sách user
                ".//div[contains(@class, 'x78zum5') and contains(@class, 'xdt5ytf') and contains(@class, 'x1iyjqo2')]",
                # Selector 3: Container với class cụ thể cho reaction dialog
                ".//div[contains(@class, 'x78zum5') and contains(@class, 'xdt5ytf') and contains(@class, 'x1iyjqo2') and contains(@class, 'xs83m0k') and contains(@class, 'x1xzczws') and contains(@class, 'x6ikm8r') and contains(@class, 'x1odjw0f') and contains(@class, 'x1n2onr6')]",
                # Selector 4: Container cũ (fallback)
                ".//div[contains(@class, 'xb57i2i') and contains(@class, 'x1q594ok') and contains(@class, 'x5lxg6s')]",
                # Selector 5: Tìm div có scrollHeight > clientHeight
                ".//div[contains(@class, 'x78zum5')]"
            ]
            
            for idx, selector in enumerate(container_selectors):
                try:
                    containers = dialog_element.find_elements(By.XPATH, selector)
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
            logger.error("❌ Không tìm thấy container cuộn được")
            return False
        
        # Cuộn để load tất cả người dùng
        previous_count = 0
        no_change_count = 0
        
        for i in range(max_scrolls):
            try:
                # Cuộn xuống từng chút một để đảm bảo load đủ (300px thay vì 500px)
                scroll_amount = 300
                driver.execute_script("arguments[0].scrollTop = arguments[0].scrollTop + arguments[1]", scrollable_element, scroll_amount)
                logger.debug(f"📜 Đã cuộn lần {i+1}/{max_scrolls} trong dialog (cuộn {scroll_amount}px)")
                
                # Chờ load nội dung mới - tăng thời gian chờ lên 3-4 giây
                time.sleep(3)
                
                # Chờ thêm một chút để đảm bảo DOM đã cập nhật hoàn toàn
                # Kiểm tra xem có đang load không bằng cách theo dõi scrollHeight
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
                
                # Kiểm tra số lượng người dùng hiện tại
                current_reactors = extract_reactors_from_dialog(driver, dialog_element)
                current_count = len(current_reactors)
                
                logger.info(f"📊 Cuộn {i+1}/{max_scrolls}: Đã lấy được {current_count}/{target_count} người")
                
                # Kiểm tra xem có thêm người dùng mới không
                if current_count == previous_count:
                    no_change_count += 1
                    # Tăng số lần kiểm tra không thay đổi lên 10 lần để đảm bảo đã load hết
                    if no_change_count >= 10:
                        logger.info(f"🔄 Đã {no_change_count} lần cuộn liên tiếp không có thay đổi, dừng cuộn")
                        # Cuộn thêm một lần nữa về cuối để chắc chắn
                        try:
                            driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", scrollable_element)
                            time.sleep(2)
                            final_reactors = extract_reactors_from_dialog(driver, dialog_element)
                            final_count = len(final_reactors)
                            if final_count > current_count:
                                logger.info(f"✅ Sau khi cuộn đến cuối, tìm thấy thêm {final_count - current_count} người")
                                current_count = final_count
                        except:
                            pass
                        break
                else:
                    no_change_count = 0
                    previous_count = current_count
                
                # Kiểm tra xem đã đạt mục tiêu chưa
                if current_count >= target_count:
                    logger.info(f"✅ Đã lấy đủ {current_count} người (mục tiêu: {target_count})")
                    # Cuộn đến cuối một lần nữa để đảm bảo không bỏ sót
                    try:
                        driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", scrollable_element)
                        time.sleep(2)
                        final_check = extract_reactors_from_dialog(driver, dialog_element)
                        final_check_count = len(final_check)
                        if final_check_count > current_count:
                            logger.info(f"✅ Sau khi cuộn đến cuối, tìm thấy thêm {final_check_count - current_count} người")
                    except:
                        pass
                    return True
                    
            except Exception as e:
                logger.warning(f"⚠️ Lỗi trong vòng cuộn {i+1}: {e}")
                # Không break ngay, tiếp tục thử
                time.sleep(2)
                continue
        
        logger.info(f"🔄 Đã cuộn {max_scrolls} lần, dừng lại")
        return True
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi cuộn dialog: {e}")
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
                        # Dialog bài viết thường có "Bài viết của", "Tất cả cảm xúc", "Bình luận", "Chia sẻ"
                        if any(keyword in dialog_text for keyword in ['Bài viết của', 'Tất cả cảm xúc', 'Bình luận', 'Chia sẻ']):
                            logger.info("✅ Tìm thấy dialog bài viết")
                            return dialog
            except Exception as e:
                logger.debug(f"⚠️ Lỗi khi kiểm tra selector {selector}: {e}")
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

def close_reaction_dialog(driver):
    """
    Đóng dialog hiển thị người đã bày tỏ cảm xúc.
    
    Args:
        driver: Selenium WebDriver instance
    """
    try:
        # Tìm nút đóng dialog
        close_selectors = [
            "//div[@aria-label='Đóng']",
            "//div[contains(@aria-label, 'Đóng')]",
            "//div[contains(@class, 'x1i10hfl') and contains(@class, 'xjqpnuy') and contains(@class, 'xc5r6h4')]//svg[contains(@viewBox, '24 24')]",
            "//button[contains(@aria-label, 'Close')]",
            "//button[contains(@aria-label, 'Đóng')]"
        ]
        
        for selector in close_selectors:
            try:
                close_button = driver.find_element(By.XPATH, selector)
                driver.execute_script("arguments[0].click();", close_button)
                logger.info("✅ Đã đóng dialog")
                time.sleep(1)
                return
            except:
                continue
        
        # Fallback: Nhấn ESC để đóng dialog
        try:
            from selenium.webdriver.common.keys import Keys
            driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.ESCAPE)
            logger.info("✅ Đã đóng dialog bằng phím ESC")
            time.sleep(1)
        except:
            pass
            
    except Exception as e:
        logger.debug(f"⚠️ Không thể đóng dialog: {e}")

# ========== STANDALONE EXECUTION ==========

if __name__ == "__main__":
    from use_cookies import use_facebook_cookies
    
    print("="*70)
    print("FACEBOOK REACTOR EXTRACTOR - CÔNG CỤ LẤY DANH SÁCH NGƯỜI ĐÃ BÀY TỎ CẢM XÚC")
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
        
        # Lấy danh sách người đã bày tỏ cảm xúc
        result = get_post_reactors(driver, post_id)
        
        print(f"\n✅ KẾT QUẢ:")
        print(f"   📊 Tổng số người đã bày tỏ cảm xúc: {len(result['reactors'])}")
        
        # Hiển thị một vài người đầu tiên
        if result['reactors']:
            print(f"\n👥 Một số người đã bày tỏ cảm xúc:")
            for i, reactor in enumerate(result['reactors'][:5]):
                name = reactor.get('name', 'N/A')
                user_id = reactor.get('user_id', reactor.get('username', 'N/A'))
                print(f"   {i+1}. {name} (ID: {user_id})")
        
        # In ra JSON kết quả
        print(f"\n📄 JSON kết quả:")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    
    finally:
        try:
            driver.quit()
            print("\n🔒 Đã đóng trình duyệt.")
        except:
            pass
