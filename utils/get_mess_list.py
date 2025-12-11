import logging
import re
import time
from typing import List, Dict

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

# Import hàm chuyển ID sang username
try:
    from .id2username import get_facebook_username
except ImportError:
    try:
        from utils.id2username import get_facebook_username
    except ImportError:
        # Fallback nếu không import được
        def get_facebook_username(user_id: str, driver=None) -> str:
            return user_id


# ========== LOGGER SETUP ==========
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("FacebookMessengerExtractor")


def _click_messenger_icon(driver, timeout: int = 10) -> bool:
    """Tìm và click icon Messenger trên thanh header."""
    selectors = [
        "//div[@role='button' and @aria-label='Messenger']",
        "//div[@role='button' and contains(@aria-label, 'Messenger')]",
        "//div[contains(@class,'x1i10hfl') and @role='button' and .//svg and contains(@aria-label, 'Messenger')]",
    ]

    for selector in selectors:
        try:
            elem = WebDriverWait(driver, timeout).until(
                EC.element_to_be_clickable((By.XPATH, selector))
            )
            try:
                driver.execute_script("arguments[0].click();", elem)
            except Exception:
                elem.click()
            logger.info("✅ Đã click icon Messenger")
            return True
        except TimeoutException:
            continue
        except Exception as e:
            logger.debug(f"⚠️ Lỗi khi click Messenger icon với selector {selector}: {e}")
            continue
    logger.warning("⚠️ Không tìm thấy icon Messenger")
    return False


def _wait_for_messenger_dialog(driver, timeout: int = 10):
    """Chờ panel/overlay danh sách đoạn chat của Messenger xuất hiện."""
    selectors = [
        "//div[@role='dialog' and contains(@aria-label, 'Messenger')]",
        "//div[contains(@class,'x1uvtmcs')]//div[@role='dialog' and contains(@aria-label, 'Messenger')]",
    ]
    for selector in selectors:
        try:
            dialog = WebDriverWait(driver, timeout).until(
                EC.presence_of_element_located((By.XPATH, selector))
            )
            logger.info("✅ Đã mở panel Messenger")
            return dialog
        except TimeoutException:
            continue
        except Exception as e:
            logger.debug(f"⚠️ Lỗi chờ dialog Messenger: {e}")
            continue
    return None


def _collect_threads_from_dialog(dialog) -> List[Dict[str, str]]:
    """Thu thập danh sách thread (name, id, time) từ dialog hiện tại (không cuộn)."""
    threads: List[Dict[str, str]] = []

    # Các thẻ link của từng thread thường có href chứa '/messages/t/'
    link_selectors = [
        ".//a[contains(@href, '/messages/t/') and @role='link']",
        ".//a[contains(@href, '/messages/e2ee/t/') and @role='link']",
    ]
    links = []
    for sel in link_selectors:
        try:
            links.extend(dialog.find_elements(By.XPATH, sel))
        except Exception:
            continue

    seen_hrefs = set()
    for a in links:
        try:
            href = a.get_attribute("href") or ""
            if not href or "/messages/" not in href:
                continue

            # Bỏ link "Xem tất cả trong Messenger"
            if a.text and "Xem tất cả" in a.text:
                continue

            if href in seen_hrefs:
                continue
            seen_hrefs.add(href)

            # Lấy name: ưu tiên span[@dir='auto'] gần link
            name = ""
            try:
                name_spans = a.find_elements(By.XPATH, ".//span[@dir='auto']")
                for s in name_spans:
                    t = (s.text or "").strip()
                    if t and len(t) <= 100 and " · " not in t:
                        name = t
                        break
            except Exception:
                pass

            # Lấy id từ href: /messages/t/<id_or_username> hoặc /messages/e2ee/t/<id>
            mid = ""
            try:
                path = href.split("?")[0].rstrip("/")
                if "/messages/e2ee/t/" in path:
                    tail = path.split("/messages/e2ee/t/")[-1]
                    mid = tail.split("/")[-1]
                elif "/messages/t/" in path:
                    tail = path.split("/messages/t/")[-1]
                    mid = tail.split("/")[-1]
            except Exception:
                pass

            # Lấy time: abbr//span hoặc span có aria-label kiểu "khoảng ... trước"
            msg_time = ""
            time_selectors = [
                ".//abbr//span",
                ".//span[contains(@aria-label, 'trước')]",
                ".//span[contains(@aria-label, 'hour') or contains(@aria-label,'minute') or contains(@aria-label,'day')]",
            ]
            for ts in time_selectors:
                try:
                    ts_elems = a.find_elements(By.XPATH, ts)
                    for te in ts_elems:
                        tt = (te.text or "").strip()
                        if tt:
                            msg_time = tt
                            break
                    if msg_time:
                        break
                except Exception:
                    continue

            if name and mid:
                threads.append({"name": name, "id": mid, "time": msg_time})
        except Exception:
            continue

    return threads


def _scroll_dialog(dialog) -> None:
    """Cố gắng cuộn phần danh sách trong dialog để load thêm."""
    # Cách 1: scroll vào phần tử cuối cùng
    try:
        items = []
        try:
            items.extend(dialog.find_elements(By.XPATH, ".//a[contains(@href, '/messages/t/') and @role='link']"))
        except Exception:
            pass
        try:
            items.extend(dialog.find_elements(By.XPATH, ".//a[contains(@href, '/messages/e2ee/t/') and @role='link']"))
        except Exception:
            pass
        if items:
            dialog._parent.execute_script(
                "arguments[0].scrollIntoView({behavior: 'instant', block: 'end'});",
                items[-1],
            )
            time.sleep(0.9)
            return
    except Exception:
        pass

    # Cách 2: tìm container cuộn và scrollTop
    try:
        # Ưu tiên vùng list có role='tablist' (thấy trong cấu trúc HTML)
        containers = []
        try:
            containers.extend(dialog.find_elements(By.XPATH, ".//div[@role='tablist']"))
        except Exception:
            pass
        try:
            containers.extend(dialog.find_elements(By.XPATH, ".//div[contains(@class,'x1cvmir6') or contains(@class,'xt7dq6l') or contains(@class,'x1ey2m1c') or contains(@class,'x1useyqa') or contains(@class,'x1n2onr6')][@style or @class]"))
        except Exception:
            pass
        for c in containers:
            try:
                dialog._parent.execute_script("arguments[0].scrollTop = arguments[0].scrollTop + 900;", c)
                time.sleep(0.6)
                return
            except Exception:
                continue
    except Exception:
        pass

    # Cách 3: Dò tự động phần tử có thể cuộn bằng JS (scrollHeight > clientHeight)
    try:
        js = """
        var root = arguments[0];
        var nodes = root.querySelectorAll('div');
        for (var i = 0; i < nodes.length; i++) {
          var el = nodes[i];
          if (el.scrollHeight && (el.scrollHeight - el.clientHeight) > 16) {
            el.scrollTop = el.scrollTop + 1400;
            return true;
          }
        }
        return false;
        """
        dialog._parent.execute_script(js, dialog)
        time.sleep(0.65)
    except Exception:
        pass

def _should_stop_by_time(time_str: str) -> bool:
    """
    Kiểm tra xem có nên dừng lại khi gặp thời gian này không.
    Dừng khi time >= 6 tháng.
    
    Args:
        time_str: Chuỗi thời gian, ví dụ "40 phút", "3 ngày", "6 tháng", "1 năm"
    
    Returns:
        True nếu nên dừng (>= 6 tháng), False nếu tiếp tục
    """
    if not time_str:
        return False
    
    s = time_str.lower().strip()
    
    # Kiểm tra có chứa "năm" hoặc "year" (luôn dừng vì > 6 tháng)
    if "năm" in s or "year" in s:
        return True
    
    # Kiểm tra tháng >= 6
    if "tháng" in s or "month" in s:
        try:
            # Tìm số đầu tiên
            match = re.search(r'(\d+)', s)
            if match:
                months = int(match.group(1))
                if months >= 6:
                    return True
        except:
            pass
    
    return False


def _extract_conversation_info(driver, timeout: int = 10) -> Dict[str, str]:
    """
    Trích xuất thông tin từ conversation hiện tại đang mở.
    
    Args:
        driver: Selenium WebDriver
        timeout: Thời gian chờ tối đa (giây)
    
    Returns:
        Dict với keys: name, id, time
    """
    try:
        # Chờ conversation load bằng cách đợi profile link xuất hiện
        logger.debug("      Đang chờ conversation load...")
        
        # Tìm thẻ <a> chứa profile link và tên
        # <a href="/100045921053949/" ...><h2>Cường Nguyễn</h2></a>
        # Có thể là profile cá nhân, page, hoặc group
        profile_selectors = [
            # Ưu tiên selector cho page/group với class x1qjc9v5 (Nguyễn Hoàng.Anh, Ông Vua Truyền Hình)
            "//a[@role='link' and contains(@class, 'x1i10hfl') and contains(@class, 'x1qjc9v5') and contains(@href, '/')][.//h2]",
            # Profile cá nhân thông thường (có h2)
            "//a[@role='link' and contains(@class, 'x1i10hfl') and contains(@href, '/')][.//h2]",
            # Profile có avatar
            "//a[@role='link' and contains(@class, 'x1i10hfl')][.//img[@alt]][.//h2]",
        ]
        
        user_id = ""
        name = ""
        profile_link = None
        
        # Đợi profile link xuất hiện với WebDriverWait
        for selector in profile_selectors:
            try:
                logger.debug(f"      🔍 Thử selector: {selector[:60]}...")
                profile_link = WebDriverWait(driver, timeout).until(
                    EC.presence_of_element_located((By.XPATH, selector))
                )
                logger.debug(f"      ✅ Tìm thấy profile link với selector: {selector[:60]}...")
                break
            except TimeoutException:
                logger.debug(f"      ⏰ Timeout với selector: {selector[:60]}...")
                continue
            except Exception as e:
                logger.debug(f"      ⚠️ Lỗi khi tìm profile link: {e}")
                continue
        
        if not profile_link:
            logger.debug("      Không tìm thấy profile link sau khi chờ")
            return {"name": "", "id": "", "time": ""}
        
        # Lấy thông tin từ profile link đã tìm thấy
        try:
            href_found = profile_link.get_attribute("href") or ""
            logger.debug(f"      🔗 Profile href: {href_found}")
            
            # Lấy ID/username từ href
            if href_found and "/" in href_found:
                path = href_found.split("facebook.com")[-1].split("?")[0].strip("/")
                parts = [p for p in path.split("/") if p]
                
                if len(parts) >= 1:
                    potential_id = parts[0]
                    
                    # Loại bỏ các path không phải profile
                    excluded = ["messages", "settings", "notifications", "search", "groups", "pages", "events"]
                    if potential_id not in excluded:
                        user_id = potential_id
                        
                        # Lấy tên từ <h2>
                        try:
                            h2_elem = profile_link.find_element(By.XPATH, ".//h2")
                            name_text = (h2_elem.text or "").strip()
                            if name_text:
                                name = name_text
                                logger.debug(f"      ✅ Lấy được thông tin: name={name}, id={user_id}")
                        except Exception as e:
                            logger.debug(f"      ⚠️ Không lấy được tên từ h2: {e}")
        except Exception as e:
            logger.debug(f"      ⚠️ Lỗi khi trích xuất từ profile link: {e}")
        
        # Nếu vẫn chưa có thông tin, thử tìm lại với tất cả selectors
        if not user_id or not name:
            logger.debug("      🔄 Retry: Tìm lại profile link...")
            for selector in profile_selectors:
                try:
                    links = driver.find_elements(By.XPATH, selector)
                    for link in links:
                        try:
                            href = link.get_attribute("href") or ""
                            
                            # Lấy ID/username từ href
                            if href and "/" in href:
                                path = href.split("facebook.com")[-1].split("?")[0].strip("/")
                                parts = [p for p in path.split("/") if p]
                                
                                if len(parts) >= 1:
                                    potential_id = parts[0]
                                    
                                    # Loại bỏ các path không phải profile
                                    excluded = ["messages", "settings", "notifications", "search", "groups", "pages", "events"]
                                    if potential_id not in excluded:
                                        user_id = potential_id
                                        
                                        # Lấy tên từ <h2>
                                        try:
                                            h2_elem = link.find_element(By.XPATH, ".//h2")
                                            name_text = (h2_elem.text or "").strip()
                                            if name_text:
                                                name = name_text
                                                logger.debug(f"      ✅ Retry thành công: name={name}, id={user_id}")
                                                break
                                        except:
                                            pass
                        except:
                            continue
                    
                    if user_id and name:
                        break
                except:
                    continue
        
        # KHÔNG LẤY TIME TỪ HEADER (vì header conversation không hiển thị time)
        # Time sẽ được lấy từ preview_time (thời gian trong danh sách conversation)
        msg_time = ""
        
        return {
            "name": name,
            "id": user_id,
            "time": msg_time  # Để trống, sẽ dùng preview_time
        }
        
    except Exception as e:
        logger.debug(f"⚠️ Lỗi khi trích xuất thông tin conversation: {e}")
        return {"name": "", "id": "", "time": ""}


def get_mess_list(driver, max_scrolls: int = 30, extract_real_ids: bool = True) -> List[Dict[str, str]]:
    """
    Truy cập trang Messages, cuộn và click vào từng conversation để lấy thông tin.

    Args:
        driver: Selenium WebDriver
        max_scrolls: Số lần cuộn tối đa
        extract_real_ids: Tham số này được giữ cho tương thích, luôn lấy ID thực
    
    Trả về mỗi phần tử: { name, id, username, time }
    - name: Tên người dùng
    - id: ID Facebook gốc từ profile link
    - username: Username sau khi chuyển từ ID (mở tab mới để lấy), ví dụ: ngoc.chauxinhhh
    - time: Thời gian tin nhắn cuối (ví dụ: "40 phút", "3 ngày")
    
    Lưu ý: Hàm sẽ mở tab mới để lấy username, không ảnh hưởng đến tab Messages hiện tại
    """
    logger.info("🚀 Bắt đầu lấy danh sách Messenger từ trang Messages")

    try:
        # Truy cập trang Messages
        messages_url = "https://www.facebook.com/messages/e2ee/t/"
        logger.info(f"📍 Đang truy cập {messages_url}")
        driver.get(messages_url)
        time.sleep(4)  # Chờ trang load
        
        all_threads: List[Dict[str, str]] = []
        seen_ids = set()
        processed_hrefs = set()  # Lưu các href đã xử lý để tránh trùng
        
        # Tìm sidebar/container chứa danh sách conversations để cuộn
        sidebar_container = None
        try:
            # Tìm container có thể cuộn (thường là sidebar bên trái)
            possible_containers = driver.find_elements(
                By.XPATH,
                "//div[@role='navigation' or @role='complementary' or contains(@class, 'x78zum5')]"
            )
            for container in possible_containers:
                try:
                    scroll_height = driver.execute_script("return arguments[0].scrollHeight", container)
                    client_height = driver.execute_script("return arguments[0].clientHeight", container)
                    if scroll_height > client_height:
                        sidebar_container = container
                        logger.info(f"✅ Tìm thấy sidebar cuộn được (scrollHeight: {scroll_height}, clientHeight: {client_height})")
                        break
                except:
                    continue
        except:
            pass
        
        # Cuộn và thu thập conversations
        should_stop_scrolling = False  # Flag để dừng khi gặp time >= 6 tháng
        
        for scroll_idx in range(max_scrolls):
            # Tìm tất cả conversation items theo cấu trúc HTML cụ thể
            conversation_items = []
            try:
                # Tìm các div[@role='row'] chứa conversations
                # Theo HTML snippet: div[@role='row']//a[@role='link' and contains(@href, '/messages/')]
                conversation_rows = driver.find_elements(
                    By.XPATH,
                    "//div[@role='row' and contains(@class, 'xdj266r')]"
                )
                
                logger.info(f"🔍 Cuộn {scroll_idx + 1}/{max_scrolls}: Tìm thấy {len(conversation_rows)} conversation rows")
                
                # Với mỗi row, tìm link và lấy thông tin cơ bản
                for row in conversation_rows:
                    try:
                        # Tìm link trong row
                        link = row.find_element(
                            By.XPATH,
                            ".//a[@role='link' and contains(@href, '/messages/')]"
                        )
                        
                        href = link.get_attribute("href") or ""
                        if "/messages/e2ee/t/" not in href and "/messages/t/" not in href:
                            continue
                        if href in processed_hrefs:
                            continue
                        
                        # Lấy tên trước khi click (từ span trong row)
                        # Tên: <span class="x1lliihq x6ikm8r x10wlt62 x1n2onr6 xlyipyv xuxw1ft">Quỳnh Mai</span>
                        # Message: <span class="x1lliihq x6ikm8r x10wlt62 x1n2onr6 xlyipyv xuxw1ft x1j85h84">Bạn: ...</span>
                        # Phân biệt: tên KHÔNG có class x1j85h84
                        name = ""
                        try:
                            # Tìm span tên (không có x1j85h84 và không trong abbr)
                            name_elem = row.find_element(
                                By.XPATH,
                                ".//span[contains(@class, 'x1lliihq') and contains(@class, 'xuxw1ft') and not(contains(@class, 'x1j85h84')) and not(ancestor::abbr)]"
                            )
                            name = (name_elem.text or "").strip()
                        except:
                            # Fallback: lấy span đầu tiên
                            try:
                                name_spans = row.find_elements(
                                    By.XPATH,
                                    ".//span[contains(@class, 'x1lliihq') and contains(@class, 'xuxw1ft') and not(ancestor::abbr)]"
                                )
                                for ns in name_spans:
                                    n = (ns.text or "").strip()
                                    if n and not n.startswith("Bạn:") and "·" not in n and len(n) < 100:
                                        name = n
                                        break
                            except:
                                pass
                        
                        # Lấy thời gian từ cấu trúc:
                        # <span class="html-span ... x4k7w5x x1h91t0o x1h9r5lt ...">
                        #   <abbr aria-label="40 phút trước">
                        #     <span>40 phút</span>
                        #   </abbr>
                        # </span>
                        # TIME nằm TRONG link element, không phải ngoài row
                        msg_time = ""
                        try:
                            # Cách 1: Tìm span có class x4k7w5x (đặc trưng cho time wrapper)
                            time_wrapper = link.find_element(
                                By.XPATH,
                                ".//span[contains(@class, 'x4k7w5x') and contains(@class, 'x1h91t0o')]//abbr[@aria-label]//span"
                            )
                            msg_time = (time_wrapper.text or "").strip()
                            logger.debug(f"      🕐 [{name}] Time (cách 1): {msg_time}")
                        except:
                            # Cách 2: Tìm tất cả abbr trong link, lấy cái cuối có "trước"
                            try:
                                abbr_elems = link.find_elements(By.XPATH, ".//abbr[@aria-label]")
                                for abbr in reversed(abbr_elems):
                                    try:
                                        aria_label = abbr.get_attribute("aria-label") or ""
                                        if "trước" in aria_label.lower() or "ago" in aria_label.lower():
                                            time_span = abbr.find_element(By.XPATH, ".//span")
                                            msg_time = (time_span.text or "").strip()
                                            if msg_time and any(unit in msg_time for unit in ["phút", "giờ", "ngày", "tuần", "tháng"]):
                                                logger.debug(f"      🕐 [{name}] Time (cách 2): {msg_time}, aria={aria_label}")
                                                break
                                    except:
                                        continue
                            except Exception as e2:
                                logger.debug(f"      ⚠️ Lỗi lấy thời gian cách 2: {e2}")
                                pass
                        
                        if href not in processed_hrefs:
                            logger.debug(f"      💾 Lưu: {name} | Time: {msg_time} | href: {href[-20:]}")
                            
                            # Kiểm tra nếu time >= 6 tháng thì đánh dấu để dừng
                            if _should_stop_by_time(msg_time):
                                logger.warning(f"⏸️  Gặp conversation >= 6 tháng: {name} ({msg_time}) - Sẽ dừng sau conversation này")
                                should_stop_scrolling = True
                            
                            conversation_items.append({
                                "link": link,
                                "href": href,
                                "preview_name": name,
                                "preview_time": msg_time
                            })
                            processed_hrefs.add(href)
                    except:
                        continue
                
                logger.info(f"   → {len(conversation_items)} conversations mới để xử lý")
                
            except Exception as e:
                logger.warning(f"⚠️ Lỗi khi tìm conversation items: {e}")
            
            # Click vào từng conversation và lấy thông tin
            for idx, conv_item in enumerate(conversation_items):
                try:
                    conv_link = conv_item["link"]
                    href = conv_item["href"]
                    preview_name = conv_item.get("preview_name", "")
                    preview_time = conv_item.get("preview_time", "")
                    
                    logger.info(f"   📍 [{len(all_threads) + 1}] Click vào: {preview_name or 'N/A'} (preview_time: {preview_time})")
                    
                    # Lưu tab hiện tại (tab Messages) và URL
                    original_window = driver.current_window_handle
                    original_tabs = driver.window_handles
                    messages_url = driver.current_url  # Lưu URL để quay lại nếu cần
                    tab_opened = False  # Flag để biết có mở được tab mới không
                    
                    # Tìm lại link element (có thể bị stale sau khi cuộn)
                    try:
                        # Scroll element vào view trước khi click
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", conv_link)
                        time.sleep(0.3)
                    except:
                        # Nếu element bị stale, tìm lại bằng href
                        try:
                            logger.debug(f"      🔄 Element bị stale, tìm lại bằng href...")
                            # Dùng contains vì href có thể có query params
                            href_base = href.split('?')[0]  # Lấy phần base của href
                            conv_link = driver.find_element(
                                By.XPATH,
                                f"//a[@role='link' and contains(@href, '{href_base}')]"
                            )
                            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", conv_link)
                            time.sleep(0.3)
                        except Exception as e:
                            logger.warning(f"      ⚠️ Không tìm lại được element: {e}, dùng href trực tiếp...")
                            # Nếu không tìm được, dùng href trực tiếp
                            pass
                    
                    # Mở conversation trong tab mới
                    try:
                        # Mở tab mới bằng JavaScript
                        driver.execute_script("window.open(arguments[0], '_blank');", href)
                        time.sleep(1.5)
                        
                        # Chuyển sang tab mới
                        new_tabs = driver.window_handles
                        new_tab = [t for t in new_tabs if t not in original_tabs]
                        if new_tab:
                            driver.switch_to.window(new_tab[0])
                            tab_opened = True
                            logger.debug(f"      ✅ Đã mở tab mới bằng window.open()")
                        else:
                            # Không có tab mới, có thể bị chặn popup
                            logger.debug(f"      ⚠️ window.open() không tạo tab mới, thử cách khác...")
                            # Quay lại tab Messages trước
                            driver.switch_to.window(original_window)
                            raise Exception("window.open() không tạo tab mới")
                    except Exception as e:
                        logger.debug(f"      ⚠️ Lỗi khi mở tab mới bằng window.open(): {e}, thử Ctrl+Click...")
                        # Đảm bảo đang ở tab Messages
                        try:
                            if driver.current_window_handle != original_window:
                                driver.switch_to.window(original_window)
                        except:
                            pass
                        
                        # Fallback: dùng Ctrl+Click
                        try:
                            from selenium.webdriver.common.keys import Keys
                            from selenium.webdriver.common.action_chains import ActionChains
                            # Đảm bảo element vẫn hợp lệ
                            try:
                                ActionChains(driver).key_down(Keys.CONTROL).click(conv_link).key_up(Keys.CONTROL).perform()
                            except:
                                # Nếu element bị stale, tìm lại
                                href_base = href.split('?')[0]
                                conv_link = driver.find_element(
                                    By.XPATH,
                                    f"//a[@role='link' and contains(@href, '{href_base}')]"
                                )
                                ActionChains(driver).key_down(Keys.CONTROL).click(conv_link).key_up(Keys.CONTROL).perform()
                            time.sleep(1.5)
                            new_tabs = driver.window_handles
                            new_tab = [t for t in new_tabs if t not in original_tabs]
                            if new_tab:
                                driver.switch_to.window(new_tab[0])
                                tab_opened = True
                                logger.debug(f"      ✅ Đã mở tab mới bằng Ctrl+Click")
                            else:
                                raise Exception("Ctrl+Click không tạo tab mới")
                        except Exception as e2:
                            logger.debug(f"      ⚠️ Ctrl+Click cũng không hoạt động: {e2}, dùng click trực tiếp...")
                            # Fallback cuối: click trực tiếp (sẽ mở trong tab hiện tại)
                            # Đảm bảo đang ở tab Messages
                            try:
                                if driver.current_window_handle != original_window:
                                    driver.switch_to.window(original_window)
                            except:
                                pass
                            # Đảm bảo element vẫn hợp lệ
                            try:
                                driver.execute_script("arguments[0].click();", conv_link)
                            except:
                                # Nếu element bị stale, tìm lại
                                href_base = href.split('?')[0]
                                conv_link = driver.find_element(
                                    By.XPATH,
                                    f"//a[@role='link' and contains(@href, '{href_base}')]"
                                )
                                driver.execute_script("arguments[0].click();", conv_link)
                            time.sleep(1)
                            tab_opened = False  # Không có tab mới, đã mở trong tab hiện tại
                    
                    # Chờ một chút trước khi lấy thông tin
                    time.sleep(0.5)
                    
                    # Lấy thông tin từ conversation đang mở (ID thực)
                    # WebDriverWait đã được tích hợp trong _extract_conversation_info
                    info = _extract_conversation_info(driver, timeout=15)
                    
                    # Nếu không lấy được từ header, dùng thông tin preview
                    if not info.get("name"):
                        info["name"] = preview_name
                    if not info.get("time"):
                        logger.debug(f"      🔄 Dùng preview_time: {preview_time}")
                        info["time"] = preview_time
                    
                    if info.get("id") and info.get("id") not in seen_ids:
                        # Chuyển ID sang username (mở tab mới để không ảnh hưởng tab hiện tại)
                        user_id = info["id"]
                        logger.info(f"      🔄 Đang chuyển ID {user_id} sang username...")
                        
                        try:
                            username = get_facebook_username(user_id, driver=driver)
                            info["username"] = username
                            logger.info(f"      ✅ Username: {username}")
                        except Exception as e:
                            logger.warning(f"      ⚠️ Không chuyển được sang username: {e}")
                            info["username"] = user_id  # Fallback: dùng ID
                        
                        seen_ids.add(info["id"])
                        all_threads.append(info)
                        logger.info(f"      ✅ {info.get('name', 'N/A')} | ID: {info.get('id', 'N/A')} | Username: {info.get('username', 'N/A')} | {info.get('time', '')}")
                    else:
                        if not info.get("id"):
                            logger.warning(f"      ⚠️ Không lấy được ID cho: {preview_name} - Bỏ qua")
                        else:
                            logger.debug(f"      ⚠️ Bỏ qua (ID đã tồn tại)")
                    
                    # Quay lại tab Messages
                    try:
                        if tab_opened:
                            # Đã mở tab mới, đóng tab conversation và quay lại tab Messages
                            current_tabs = driver.window_handles
                            if len(current_tabs) > len(original_tabs):
                                # Đóng tab hiện tại (tab conversation)
                                driver.close()
                                # Chuyển về tab Messages
                                driver.switch_to.window(original_window)
                                time.sleep(0.3)
                                logger.debug(f"      ✅ Đã đóng tab conversation và quay lại tab Messages")
                            else:
                                # Tab mới đã bị đóng, quay lại tab Messages
                                if original_window in driver.window_handles:
                                    driver.switch_to.window(original_window)
                                else:
                                    # Tab Messages đã bị đóng, navigate về URL
                                    driver.get(messages_url)
                                    time.sleep(1)
                        else:
                            # Không mở được tab mới, đã click trực tiếp trong tab hiện tại
                            # Navigate về URL Messages
                            logger.debug(f"      🔄 Quay lại tab Messages bằng URL...")
                            driver.get(messages_url)
                            time.sleep(1.5)
                            # Đảm bảo sidebar đã load lại
                            try:
                                WebDriverWait(driver, 5).until(
                                    EC.presence_of_element_located((By.XPATH, "//div[@role='complementary']"))
                                )
                            except:
                                pass
                            logger.debug(f"      ✅ Đã quay lại tab Messages")
                    except Exception as e:
                        logger.debug(f"      ⚠️ Lỗi khi quay lại tab Messages: {e}, thử navigate về URL...")
                        try:
                            # Fallback: navigate về URL Messages
                            driver.get(messages_url)
                            time.sleep(1.5)
                        except Exception as e2:
                            logger.warning(f"      ⚠️ Không thể quay lại tab Messages: {e2}")
                            # Thử quay lại tab Messages bằng window handle
                            try:
                                if original_window in driver.window_handles:
                                    driver.switch_to.window(original_window)
                            except:
                                pass
                    
                    # KHÔNG CẦN load lại trang, conversation tiếp theo sẽ được click từ sidebar
                    
                except Exception as e:
                    logger.warning(f"   ⚠️ Lỗi khi xử lý conversation {preview_name}: {e}")
                    # Đảm bảo quay lại tab Messages khi có lỗi
                    try:
                        if 'original_window' in locals():
                            current_handles = driver.window_handles
                            if original_window in current_handles:
                                driver.switch_to.window(original_window)
                            elif 'messages_url' in locals():
                                # Nếu tab Messages đã bị đóng, navigate về URL
                                driver.get(messages_url)
                                time.sleep(1.5)
                            elif len(current_handles) > 0:
                                # Nếu tab Messages đã bị đóng, chuyển về tab đầu tiên
                                driver.switch_to.window(current_handles[0])
                    except Exception as e2:
                        logger.debug(f"      ⚠️ Lỗi khi quay lại tab Messages: {e2}")
                    continue
            
            # Kiểm tra nếu cần dừng vì gặp conversation >= 6 tháng
            if should_stop_scrolling:
                logger.info("✅ Đã gặp conversation >= 6 tháng, dừng cuộn")
                break
            
            # Cuộn xuống sidebar để load thêm conversations
            if sidebar_container:
                try:
                    # Cuộn sidebar xuống
                    driver.execute_script("arguments[0].scrollTop = arguments[0].scrollTop + 500;", sidebar_container)
                    time.sleep(1.5)
                    logger.debug(f"   📜 Đã cuộn sidebar xuống")
                except Exception as e:
                    logger.debug(f"   ⚠️ Lỗi khi cuộn sidebar: {e}")
            else:
                # Fallback: cuộn toàn trang
                try:
                    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    time.sleep(1.5)
                except:
                    pass
            
            # Nếu không có conversation mới, dừng
            if len(conversation_items) == 0:
                logger.info("✅ Không còn conversations mới, dừng cuộn")
                break
        
        logger.info(f"✅ Hoàn thành. Tổng số thread: {len(all_threads)}")
        return all_threads
        
    except Exception as e:
        logger.error(f"❌ Lỗi khi lấy danh sách Messenger: {e}")
        return []


__all__ = ["get_mess_list"]



if __name__ == "__main__":
    import json
    from use_cookies import use_facebook_cookies

    print("=" * 70)
    print("FACEBOOK MESSENGER LIST - CÔNG CỤ LẤY DANH SÁCH ĐOẠN CHAT")
    print("=" * 70)

    cookies_file = '_internal/data/facebook_cookies.json'
    print(f"\n🔐 Đang đăng nhập Facebook bằng cookies từ: {cookies_file}")

    result = use_facebook_cookies(cookies_file, stay_open=False)
    if not result or not result.get("success"):
        print("\n❌ Không thể đăng nhập Facebook!")
        raise SystemExit(1)

    driver = result.get("driver")
    try:
        # Logic mới: trực tiếp lấy từ trang messages
        threads = get_mess_list(driver, max_scrolls=15)

        print(f"\n✅ Tổng số đoạn chat lấy được: {len(threads)}")
        for i, t in enumerate(threads[:10]):
            print(f"  {i+1}. {t.get('name','N/A')} | ID: {t.get('id','N/A')} | Username: {t.get('username','N/A')} | Thời gian: {t.get('time','')}")
        if len(threads) > 10:
            print(f"  ... và {len(threads)-10} đoạn chat khác")

        # Lưu kết quả
        import os
        os.makedirs("_internal/temp", exist_ok=True)
        out_path = '_internal/temp/messenger_list.json'
        try:
            with open(out_path, 'w', encoding='utf-8') as f:
                json.dump({"total": len(threads), "threads": threads}, f, ensure_ascii=False, indent=2)
            print(f"\n💾 Đã lưu kết quả vào file: {out_path}")
        except Exception as e:
            print(f"⚠️ Không thể lưu file: {e}")
    finally:
        try:
            driver.quit()
            print("\n🔒 Đã đóng trình duyệt.")
        except Exception:
            pass
