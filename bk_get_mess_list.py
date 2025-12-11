import logging
import time
from typing import List, Dict

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException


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

def _extract_real_user_id(driver, conversation_id: str) -> str:
    """
    Truy cập vào trang conversation và lấy ID thực của người dùng từ profile link.
    
    Args:
        driver: Selenium WebDriver
        conversation_id: ID của conversation (có thể là thread ID)
        
    Returns:
        str: User ID hoặc username thực, hoặc conversation_id nếu không tìm thấy
    """
    try:
        # Thử cả hai định dạng URL
        urls = [
            f"https://www.facebook.com/messages/e2ee/t/{conversation_id}",
            f"https://www.facebook.com/messages/t/{conversation_id}"
        ]
        
        for url in urls:
            try:
                logger.debug(f"🔍 Truy cập {url} để lấy ID thực...")
                driver.get(url)
                time.sleep(2)  # Chờ trang load
                
                # Tìm thẻ <a> chứa profile link
                # Selector cho link profile trong header của conversation
                selectors = [
                    "//a[contains(@class, 'x1i10hfl') and contains(@href, '/')][@role='link'][.//img[@alt]]",
                    "//a[@role='link' and contains(@class, 'x1i10hfl')][.//h2 or .//span[@dir='auto']]",
                ]
                
                for selector in selectors:
                    try:
                        profile_links = driver.find_elements(By.XPATH, selector)
                        for link in profile_links:
                            href = link.get_attribute("href") or ""
                            
                            # Lọc những href hợp lệ (có dạng /user_id/ hoặc /username/)
                            if href and "/" in href:
                                # Bỏ domain và params
                                path = href.split("facebook.com")[-1].split("?")[0].strip("/")
                                
                                # Kiểm tra xem có phải profile link không
                                # Profile link thường có dạng: /100045921053949/ hoặc /username/
                                parts = [p for p in path.split("/") if p]
                                
                                if len(parts) >= 1:
                                    user_id_or_username = parts[0]
                                    
                                    # Loại bỏ các path không phải profile
                                    excluded = ["messages", "settings", "notifications", "search", "groups", "pages", "events"]
                                    if user_id_or_username not in excluded:
                                        logger.info(f"✅ Tìm thấy ID thực: {user_id_or_username} (từ {conversation_id})")
                                        return user_id_or_username
                    except Exception as e:
                        logger.debug(f"⚠️ Lỗi với selector {selector}: {e}")
                        continue
                
                # Nếu tìm thấy trong URL này thì không cần thử URL khác
                break
                
            except Exception as e:
                logger.debug(f"⚠️ Lỗi khi truy cập {url}: {e}")
                continue
        
        logger.warning(f"⚠️ Không tìm thấy ID thực cho {conversation_id}, giữ nguyên")
        return conversation_id
        
    except Exception as e:
        logger.warning(f"⚠️ Lỗi khi lấy ID thực cho {conversation_id}: {e}")
        return conversation_id


def get_mess_list(driver, max_scrolls: int = 30, extract_real_ids: bool = True) -> List[Dict[str, str]]:
    """
    Mở giao diện Messenger popover, cuộn danh sách, và trả về danh sách thread.

    Args:
        driver: Selenium WebDriver
        max_scrolls: Số lần cuộn tối đa
        extract_real_ids: Nếu True, sẽ truy cập vào từng conversation để lấy ID thực
    
    Trả về mỗi phần tử: { name, id, time }
    """
    logger.info("🚀 Bắt đầu lấy danh sách Messenger")

    if not _click_messenger_icon(driver):
        return []

    dialog = _wait_for_messenger_dialog(driver, timeout=12)
    if dialog is None:
        logger.warning("⚠️ Không mở được panel Messenger")
        return []

    all_threads: List[Dict[str, str]] = []
    seen_pairs = set()  # (id, time) để lọc trùng cơ bản

    # Thu thập lần đầu
    batch = _collect_threads_from_dialog(dialog)
    for t in batch:
        key = (t.get("id", ""), t.get("time", ""))
        if t.get("id") and key not in seen_pairs:
            seen_pairs.add(key)
            all_threads.append(t)

    # Cuộn và lặp lại
    stagnant_rounds = 0
    for i in range(max_scrolls):
        prev_count = len(all_threads)
        _scroll_dialog(dialog)
        # Chờ dài hơn để nội dung trong các thẻ được điền đầy đủ
        time.sleep(1.2)
        batch = _collect_threads_from_dialog(dialog)
        added = 0
        for t in batch:
            key = (t.get("id", ""), t.get("time", ""))
            if t.get("id") and key not in seen_pairs:
                seen_pairs.add(key)
                all_threads.append(t)
                added += 1

        logger.info(f"🔄 Cuộn {i+1}: thêm {added} thread (tổng {len(all_threads)})")
        if len(all_threads) == prev_count:
            stagnant_rounds += 1
        else:
            stagnant_rounds = 0

        if stagnant_rounds >= 3:
            logger.info("✅ Không có mục mới sau 3 lần cuộn liên tiếp - dừng")
            break

    # Lấy ID thực của từng người dùng nếu được yêu cầu
    if extract_real_ids and all_threads:
        logger.info(f"🔍 Bắt đầu lấy ID thực cho {len(all_threads)} cuộc hội thoại...")
        
        for idx, thread in enumerate(all_threads, 1):
            conversation_id = thread.get("id", "")
            if not conversation_id:
                continue
            
            logger.info(f"📍 [{idx}/{len(all_threads)}] Đang xử lý: {thread.get('name', 'N/A')}")
            real_id = _extract_real_user_id(driver, conversation_id)
            
            # Cập nhật ID thực
            if real_id != conversation_id:
                thread["original_conversation_id"] = conversation_id  # Lưu ID cũ để tham khảo
                thread["id"] = real_id
                logger.info(f"   ✅ Đã cập nhật ID: {conversation_id} → {real_id}")
            else:
                logger.debug(f"   ℹ️  Giữ nguyên ID: {conversation_id}")
        
        logger.info("✅ Hoàn thành việc lấy ID thực!")

    logger.info(f"✅ Hoàn thành. Tổng số thread: {len(all_threads)}")
    return all_threads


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
        # Vào trang chủ để đảm bảo có icon Messenger trên header
        driver.get("https://www.facebook.com/")
        time.sleep(3)

        # Lấy danh sách với extract_real_ids=True để lấy ID thực
        threads = get_mess_list(driver, max_scrolls=15, extract_real_ids=True)

        print(f"\n✅ Tổng số đoạn chat lấy được: {len(threads)}")
        for i, t in enumerate(threads[:10]):
            print(f"  {i+1}. {t.get('name','N/A')} | ID: {t.get('id','N/A')} | Thời gian: {t.get('time','')}")
        if len(threads) > 10:
            print(f"  ... và {len(threads)-10} đoạn chat khác")

        # Lưu kết quả
        out_path = 'messenger_list.json'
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
