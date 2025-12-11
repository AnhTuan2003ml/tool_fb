import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturesTimeoutError
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Callable
import threading

# Ensure project root is on sys.path when running as a script
import os
import sys
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_THIS_DIR)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

# External utilities
from utils.get_user_posts import get_user_posts
from utils.get_comment import get_post_comments
from utils.get_reactor import get_post_reactors
from utils.get_mess_list import get_mess_list


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("PointWorker")




def _get_user_id_from_cookies(cookies_dict: Dict) -> Optional[str]:
    """Lấy user_id từ cookies (từ cookie 'c_user').
    
    Args:
        cookies_dict: Dictionary chứa cookies
        
    Returns:
        str: User ID hoặc None nếu không tìm thấy
    """
    if not cookies_dict:
        return None
    
    # Tìm cookie 'c_user' trong cookies_dict
    if 'c_user' in cookies_dict:
        return cookies_dict['c_user']
    
    # Nếu cookies_dict là dict của dict (từ parse_cookies)
    for key, value in cookies_dict.items():
        if key == 'c_user' or (isinstance(value, dict) and value.get('name') == 'c_user'):
            if isinstance(value, dict):
                return value.get('value')
            return value
    
    return None


def _normalize_username(username: str) -> str:
    """Chuẩn hóa username: loại bỏ dấu # ở cuối và khoảng trắng."""
    if not username:
        return ""
    cleaned = username.strip().rstrip("#")
    return cleaned


def _normalize_identifier(name: Optional[str], user_id: Optional[str], username: Optional[str]) -> Tuple[str, str]:
    """Return (key, display_name) for a person.

    Priority for key: user_id (numeric) -> username -> name.
    """
    display_name = name or username or user_id or ""
    if user_id and user_id.strip():
        return (user_id.strip(), display_name)
    if username and username.strip():
        return (_normalize_username(username), display_name)
    if name and name.strip():
        return (name.strip(), display_name)
    return ("", display_name)


def _parse_vn_time_to_days(value: str) -> Optional[int]:
    """Parse Vietnamese/English relative time label from Messenger to days.

    Examples: "1 giờ", "22 giờ", "1 ngày", "2 tuần", "3 tháng", "1 hour", "2 days".
    Returns integer days (rounded), or None if unknown.
    """
    try:
        s = (value or "").strip().lower()
        if not s:
            return None

        # numbers may be like "1", "22" etc.
        import re
        num_match = re.search(r"(\d+)", s)
        if not num_match:
            return None
        num = int(num_match.group(1))

        # Vietnamese units
        if "phút" in s or "minute" in s or "min" in s:
            # treat minutes as < 1 day
            return 0
        if "giờ" in s or "hour" in s or "hrs" in s:
            # treat hours as < 1 day
            return 0
        if "ngày" in s or "day" in s:
            return num
        if "tuần" in s or "week" in s:
            return num * 7
        if "tháng" in s or "month" in s:
            # approximate 30 days per month
            return num * 30
        if "năm" in s or "year" in s:
            return num * 365

        # fallback: if only number, assume days
        return num
    except Exception:
        return None


def _score_from_message_time(time_label: str) -> int:
    """Compute score from a Messenger time label.

    Rules (latest request):
    - < 30 days: +50
    - >= 30 days: +40
    - Unknown: +40 (conservative)
    """
    days = _parse_vn_time_to_days(time_label)
    if days is None:
        return 40
    return 50 if days < 30 else 40


def _collect_posts(access_token: str, target_user_id: str, cookies: Dict, since_year: Optional[int], until_year: Optional[int]) -> List[Dict]:
    data = get_user_posts(access_token, target_user_id, cookies, since_year=since_year, until_year=until_year)
    if not data or data == "locked_profile":
        logger.warning("⚠️ Không lấy được bài đăng hoặc profile bị khóa")
        return []
    posts = data.get("posts", {}).get("data", [])
    return posts


def _fetch_comments_for_post(driver, post_id: str) -> List[Dict]:
    try:
        res = get_post_comments(driver, post_id)
        return res.get("comments", []) if isinstance(res, dict) else []
    except Exception as e:
        logger.debug(f"Lỗi lấy bình luận cho {post_id}: {e}")
        return []


def _fetch_reactors_for_post(driver, post_id: str) -> List[Dict]:
    try:
        res = get_post_reactors(driver, post_id)
        return res.get("reactors", []) if isinstance(res, dict) else []
    except Exception as e:
        logger.debug(f"Lỗi lấy reactor cho {post_id}: {e}")
        return []


def _get_first_n_posts(access_token: str, target_user_id: str, cookies: Dict, n: int = 10) -> List[Dict]:
    posts = _collect_posts(access_token, target_user_id, cookies, since_year=None, until_year=None)
    # Chỉ lấy bài có privacy.value khác SELF
    filtered = []
    for p in posts:
        try:
            value = (p.get("privacy", {}).get("value") or "").strip().upper()
        except Exception:
            value = ""
        if value != "SELF":
            filtered.append(p)

    top_posts = filtered[: max(0, n)]
    try:
        os.makedirs("_internal/temp", exist_ok=True)
        with open("_internal/temp/top_posts.json", "w", encoding="utf-8") as f:
            json.dump({
                "count": len(top_posts),
                "total": len(posts),
                "filtered_non_self": len(filtered),
                "data": top_posts
            }, f, ensure_ascii=False, indent=2)
        logger.info(
            f"💾 Đã lưu danh sách {len(top_posts)}/{len(filtered)} bài (privacy != SELF) vào _internal/temp/top_posts.json"
        )
    except Exception as e:
        logger.warning(f"Không thể lưu danh sách top posts: {e}")
    return top_posts


def _build_reactors_by_post(driver, post_ids: List[str]) -> Dict[str, List[Dict]]:
    result: Dict[str, List[Dict]] = {}
    for pid in post_ids:
        result[pid] = _fetch_reactors_for_post(driver, pid)
    try:
        os.makedirs("_internal/temp", exist_ok=True)
        with open("_internal/temp/reactors_by_post.json", "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        logger.info("💾 Đã lưu reactors theo bài viết vào _internal/temp/reactors_by_post.json")
    except Exception as e:
        logger.warning(f"Không thể lưu reactors_by_post: {e}")
    return result


def _build_commenters_count_by_post(driver, post_ids: List[str]) -> Dict[str, Dict[str, int]]:
    def _key_for_user(item: Dict) -> str:
        user_id = (item.get("user_id") or "").strip()
        if user_id:
            return user_id
        username = (item.get("username") or "").strip()
        if username:
            return username
        name = (item.get("name") or "").strip()
        return name or ""

    result: Dict[str, Dict[str, int]] = {}
    for pid in post_ids:
        comments = _fetch_comments_for_post(driver, pid)
        counts: Dict[str, int] = {}
        for c in comments:
            key = _key_for_user(c)
            if not key:
                continue
            counts[key] = counts.get(key, 0) + 1
        result[pid] = counts

    try:
        os.makedirs("_internal/temp", exist_ok=True)
        with open("_internal/temp/commenters_count_by_post.json", "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        logger.info("💾 Đã lưu thống kê người dùng bình luận theo bài viết vào _internal/temp/commenters_count_by_post.json")
    except Exception as e:
        logger.warning(f"Không thể lưu commenters_count_by_post: {e}")
    return result


def _user_key_from_record(item: Dict) -> str:
    user_id = (item.get("user_id") or "").strip()
    if user_id:
        return user_id
    username = (item.get("username") or "").strip()
    if username:
        return username
    name = (item.get("name") or "").strip()
    return name or ""


def _compute_points_per_post(
    reactors_by_post: Dict[str, List[Dict]],
    commenters_count_by_post: Dict[str, Dict[str, int]],
    file_prefix: str = "",
) -> Dict[str, Dict[str, int]]:
    points: Dict[str, Dict[str, int]] = {}
    for pid, commenters in commenters_count_by_post.items():
        points[pid] = {}
        # 评论积分：每次出现 2 分
        for user_key, cmt_count in commenters.items():
            if not user_key:
                continue
            points[pid][user_key] = points[pid].get(user_key, 0) + cmt_count * 2

    for pid, reactors in reactors_by_post.items():
        if pid not in points:
            points[pid] = {}
        # 点赞/表情积分：每人 +1 分（若已有评论积分则叠加）
        for r in reactors:
            key = _user_key_from_record(r)
            if not key:
                continue
            points[pid][key] = points[pid].get(key, 0) + 1

    # 保存
    try:
        os.makedirs("_internal/temp", exist_ok=True)
        points_file = f"_internal/temp/{file_prefix}points_by_post.json"
        with open(points_file, "w", encoding="utf-8") as f:
            json.dump(points, f, ensure_ascii=False, indent=2)
        logger.info(f"💾 Đã lưu điểm theo bài viết vào {points_file}")
    except Exception as e:
        logger.warning(f"Không thể lưu points_by_post: {e}")
    return points


def _compute_total_points(points_by_post: Dict[str, Dict[str, int]], file_prefix: str = "") -> Dict[str, int]:
    """Tính tổng điểm cho mỗi user qua tất cả các bài viết.
    
    Args:
        points_by_post: Dict mapping post_id -> {user_key: points}
        
    Returns:
        Dict mapping user_key -> total_points
    """
    total_points: Dict[str, int] = {}
    
    for post_id, user_points in points_by_post.items():
        for user_key, points in user_points.items():
            if not user_key:
                continue
            total_points[user_key] = total_points.get(user_key, 0) + points
    
    # Sắp xếp theo điểm giảm dần
    sorted_points = dict(sorted(total_points.items(), key=lambda x: x[1], reverse=True))
    
    # Lưu kết quả
    try:
        if file_prefix:
            # Có user_id, lưu vào statistics
            os.makedirs("_internal/data/statistics", exist_ok=True)
            total_points_file = f"_internal/data/statistics/{file_prefix}total_points.json"
        else:
            # Không có user_id, lưu vào temp
            os.makedirs("_internal/temp", exist_ok=True)
            total_points_file = f"_internal/temp/total_points.json"
        with open(total_points_file, "w", encoding="utf-8") as f:
            json.dump(sorted_points, f, ensure_ascii=False, indent=2)
        logger.info(f"💾 Đã lưu tổng điểm của {len(sorted_points)} user vào {total_points_file}")
    except Exception as e:
        logger.warning(f"Không thể lưu total_points: {e}")
    
    return sorted_points


def _compute_total_points_from_files(file_prefix: str = "") -> Dict[str, Dict]:
    """Tính tổng điểm qua tất cả các bài viết và kết hợp với Messenger.
    
    Đọc từ:
    - _internal/data/statistics/{file_prefix}points_by_post.json: điểm theo từng bài
    - _internal/data/statistics/{file_prefix}messenger_list.json: danh sách tin nhắn
    
    Args:
        file_prefix: Prefix cho tên file (thường là user_id_)
    
    Returns:
        Dict mapping user_key -> {name, user_id, username, post_points, messenger_points, total_score}
    """
    # Đọc điểm theo bài
    points_by_post: Dict[str, Dict[str, int]] = {}
    try:
        points_file = f"_internal/temp/{file_prefix}points_by_post.json"
        with open(points_file, "r", encoding="utf-8") as f:
            points_by_post = json.load(f)
        logger.info(f"✅ Đã đọc {points_file} ({len(points_by_post)} bài)")
    except Exception as e:
        logger.warning(f"⚠️ Không thể đọc {points_file}: {e}")
        return {}
    
    # Đọc danh sách Messenger
    messenger_list: List[Dict] = []
    try:
        messenger_file = f"_internal/temp/{file_prefix}messenger_list.json"
        with open(messenger_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            messenger_list = data.get("data", [])
        logger.info(f"✅ Đã đọc {messenger_file} ({len(messenger_list)} cuộc hội thoại)")
    except Exception as e:
        logger.warning(f"⚠️ Không thể đọc {messenger_file}: {e}")
    
    # Tạo mapping từ username/id -> thông tin đầy đủ từ messenger
    # Để có thể điền user_id và username cho các entry từ bài viết
    messenger_mapping: Dict[str, Dict] = {}
    for thread in messenger_list:
        user_id = (thread.get("id") or "").strip()
        username = _normalize_username(thread.get("username") or "")
        user_name = (thread.get("name") or "").strip()
        time_label = (thread.get("time") or "").strip()
        
        if not user_id:
            continue
        
        info = {
            "user_id": user_id,
            "username": username,
            "name": user_name,
            "time": time_label
        }
        
        # Lưu mapping với cả user_id và username làm key
        messenger_mapping[user_id] = info
        if username and username != user_id:
            messenger_mapping[username] = info
    
    logger.info(f"📋 Đã tạo mapping từ {len(messenger_list)} cuộc hội thoại Messenger")
    
    # Tổng hợp điểm từ các bài viết
    total_points: Dict[str, Dict] = {}
    
    for post_id, users_points in points_by_post.items():
        for user_key, points in users_points.items():
            if user_key not in total_points:
                # Thử tìm thông tin từ messenger mapping
                messenger_info = messenger_mapping.get(user_key, {})
                
                # Xác định user_id và username
                # Nếu key là số (numeric ID), đó là user_id
                # Nếu không, có thể là username
                is_numeric_id = user_key.isdigit()
                
                total_points[user_key] = {
                    "key": user_key,
                    "user_id": messenger_info.get("user_id", user_key if is_numeric_id else ""),
                    "username": messenger_info.get("username", "" if is_numeric_id else user_key),
                    "name": messenger_info.get("name", user_key),
                    "post_points": 0,
                    "messenger_points": 0,
                    "total_score": 0
                }
            total_points[user_key]["post_points"] += points
    
    logger.info(f"📊 Đã tổng hợp điểm từ {len(points_by_post)} bài cho {len(total_points)} người dùng")
    
    # Cộng điểm từ Messenger
    messenger_score_count = 0
    for thread in messenger_list:
        user_id = (thread.get("id") or "").strip()
        username = _normalize_username(thread.get("username") or "")
        user_name = (thread.get("name") or "").strip()
        time_label = (thread.get("time") or "").strip()
        
        if not user_id:
            continue
        
        # Tính điểm tin nhắn
        messenger_pts = _score_from_message_time(time_label)
        
        # Thử match theo thứ tự: user_id -> username -> tạo mới
        matched_key = None
        if user_id in total_points:
            matched_key = user_id
        elif username and username in total_points:
            matched_key = username
        
        if matched_key:
            total_points[matched_key]["messenger_points"] = messenger_pts
            # Cập nhật thông tin đầy đủ từ messenger
            if user_name:
                total_points[matched_key]["name"] = user_name
            if user_id:
                total_points[matched_key]["user_id"] = user_id
            if username:
                total_points[matched_key]["username"] = username
            messenger_score_count += 1
        else:
            # Người chỉ có tin nhắn, không có tương tác bài viết
            # Ưu tiên dùng username làm key nếu có, không thì dùng user_id
            key_to_use = username if username else user_id
            total_points[key_to_use] = {
                "key": key_to_use,
                "user_id": user_id,
                "username": username,
                "name": user_name or username or user_id,
                "post_points": 0,
                "messenger_points": messenger_pts,
                "total_score": 0
            }
            messenger_score_count += 1
    
    logger.info(f"💬 Đã cộng điểm Messenger cho {messenger_score_count} người dùng")
    
    # Tính tổng điểm
    for user_key, data in total_points.items():
        data["total_score"] = data["post_points"] + data["messenger_points"]
    
    # Lưu kết quả
    try:
        if file_prefix:
            os.makedirs("_internal/data/statistics", exist_ok=True)
            total_points_file = f"_internal/data/statistics/{file_prefix}total_points.json"
        else:
            os.makedirs("_internal/temp", exist_ok=True)
            total_points_file = f"_internal/temp/total_points.json"
        
        sorted_results = dict(sorted(total_points.items(), key=lambda x: x[1]["total_score"], reverse=True))
        
        with open(total_points_file, "w", encoding="utf-8") as f:
            json.dump({
                "total_users": len(total_points),
                "data": sorted_results
            }, f, ensure_ascii=False, indent=2)
        
        logger.info(f"💾 Đã lưu tổng điểm vào {total_points_file}")
        
        # In top 10
        top_10 = list(sorted_results.items())[:10]
        logger.info("\n🏆 TOP 10 NGƯỜI DÙNG CÓ ĐIỂM CAO NHẤT:")
        for idx, (key, data) in enumerate(top_10, 1):
            user_id_str = data.get('user_id', '')
            username_str = data.get('username', '')
            identity = f"ID: {user_id_str}" if user_id_str else f"Username: {username_str}"
            
            logger.info(
                f"{idx:2d}. {data['name']:30s} | {identity:30s} | "
                f"Tổng: {data['total_score']:4d} = "
                f"Bài viết: {data['post_points']:3d} + "
                f"Messenger: {data['messenger_points']:3d}"
            )
        
    except Exception as e:
        logger.warning(f"⚠️ Không thể lưu _internal/data/statistics/total_points.json: {e}")
    
    return total_points


def run_point_statistics(
    access_token: str,
    cookies_string: str,
    target_user_id: str = "me",
    since_date: Optional[str] = None,
    until_date: Optional[str] = None,
    limit: Optional[int] = None,
    max_scrolls: int = 30,
    profile_id: Optional[str] = None,
    stop_flag: Optional[Callable[[], bool]] = None,
    executor_callback: Optional[Callable[[ThreadPoolExecutor], None]] = None,
    driver_callback: Optional[Callable[[object], None]] = None
) -> Dict[str, Dict]:
    """Hàm chính để thống kê điểm tương tác từ Facebook posts và Messenger.
    
    Args:
        access_token: Facebook access token
        cookies_string: Chuỗi cookies Facebook dạng "key1=value1; key2=value2; ..."
        target_user_id: ID người dùng cần thống kê (mặc định "me")
        since_date: Thời gian bắt đầu (format: "YYYY-MM-DD" hoặc None)
        until_date: Thời gian kết thúc (format: "YYYY-MM-DD" hoặc None)
        limit: Số lượng bài viết cần thống kê (None = lấy tất cả trong khoảng thời gian)
        max_scrolls: Số lần scroll để lấy danh sách Messenger (mặc định 30)
        profile_id: Profile ID của NST Browser (nếu có, sẽ sử dụng thay vì cookies file)
        
    Returns:
        Dict mapping user_key -> {name, post_points, messenger_points, total_score}
        
    Logic:
        - Nếu limit = None: lấy tất cả bài viết từ since_date đến until_date
        - Nếu limit có giá trị: lấy X bài đầu tiên phù hợp điều kiện
    """
    from utils.parse_cookies import parse_single_cookie_string
    
    # Parse cookies string thành dictionary (để dùng cho API calls)
    # Nếu có profile_id, cookies_string có thể không cần thiết (đã có cookies sẵn trong profile)
    cookies_dict = {}
    if not profile_id:
        # Chỉ parse cookies nếu không có profile_id
        if cookies_string and cookies_string.strip():
            cookies_dict = parse_single_cookie_string(cookies_string) or {}
            if not cookies_dict:
                logger.warning("⚠️ Không thể parse cookies_string! Có thể gây lỗi khi gọi API.")
        else:
            logger.warning("⚠️ cookies_string rỗng! Có thể gây lỗi khi gọi API.")
    else:
        # Nếu có profile_id, vẫn cố parse cookies_string để dùng cho API (nếu có)
        if cookies_string and cookies_string.strip():
            cookies_dict = parse_single_cookie_string(cookies_string) or {}
            if not cookies_dict:
                logger.warning("⚠️ Không thể parse cookies_string, nhưng có profile_id nên vẫn tiếp tục.")
    
    # Xác định user_id thực để dùng trong tên file
    actual_user_id = target_user_id
    if target_user_id == "me":
        # Lấy user_id từ cookies
        user_id_from_cookies = _get_user_id_from_cookies(cookies_dict)
        if user_id_from_cookies:
            actual_user_id = user_id_from_cookies
        else:
            # Nếu không lấy được từ cookies, thử đọc từ file cookies
            try:
                from utils.use_cookies import get_user_info_from_cookies
                cookies_file = '_internal/data/facebook_cookies.json'
                user_info = get_user_info_from_cookies(cookies_file)
                if user_info and user_info.get('user_id'):
                    actual_user_id = user_info['user_id']
            except Exception:
                pass
    
    # Tạo prefix cho tên file
    file_prefix = f"{actual_user_id}_" if actual_user_id and actual_user_id != "me" else ""
    
    # Chuyển đổi date string thành year (nếu có)
    since_year = None
    until_year = None
    if since_date:
        try:
            since_year = int(since_date.split("-")[0])
        except Exception:
            logger.warning(f"⚠️ Không thể parse since_date: {since_date}")
    if until_date:
        try:
            until_year = int(until_date.split("-")[0])
        except Exception:
            logger.warning(f"⚠️ Không thể parse until_date: {until_date}")
    
    # Khởi tạo driver: sử dụng profile_id nếu có, nếu không thì dùng cookies file
    driver = None
    if profile_id:
        # Sử dụng NST Browser với profile_id (đã có cookies sẵn)
        try:
            from nst_browser.open_profile import launch_and_connect_to_browser
            logger.info(f"\n🔐 Đang kết nối với NST Browser profile: {profile_id}")
            driver = launch_and_connect_to_browser(profile_id)
            if not driver:
                logger.error("❌ Không thể kết nối với NST Browser!")
                return {}
            # Lưu driver vào callback nếu có
            if driver_callback:
                driver_callback(driver)
        except Exception as e:
            logger.error(f"❌ Lỗi khi kết nối với NST Browser: {e}")
            import traceback
            traceback.print_exc()
            return {}
    else:
        # Fallback: sử dụng cookies file như cũ
        try:
            from utils.use_cookies import use_facebook_cookies
            cookies_file = '_internal/data/facebook_cookies.json'
            logger.info(f"\n🔐 Đang đăng nhập Facebook bằng cookies từ: {cookies_file}")
            result = use_facebook_cookies(cookies_file, stay_open=False)
            if not result or not result.get("success"):
                logger.error("❌ Không thể đăng nhập Facebook!")
                return {}
            driver = result.get("driver")
            # Lưu driver vào callback nếu có
            if driver_callback and driver:
                driver_callback(driver)
        except Exception as e:
            logger.error(f"❌ Lỗi khi đăng nhập Facebook: {e}")
            import traceback
            traceback.print_exc()
            return {}
    
    try:
        driver.get("https://www.facebook.com/")
        
        # 1) Lấy danh sách bài post
        logger.info("📥 Đang lấy danh sách bài viết...")
        all_posts = _collect_posts(access_token, target_user_id, cookies_dict, since_year, until_year)
        
        # Lọc bài có privacy.value != SELF
        filtered_posts = []
        for p in all_posts:
            try:
                # Lọc theo thời gian nếu có
                if since_date or until_date:
                    created_time = p.get("created_time", "")
                    if since_date and created_time < since_date:
                        continue
                    if until_date and created_time > until_date:
                        continue
                
                value = (p.get("privacy", {}).get("value") or "").strip().upper()
                if value != "SELF":
                    filtered_posts.append(p)
            except Exception:
                continue
        
        # Áp dụng limit nếu có
        if limit is not None:
            top_posts = filtered_posts[:limit]
            logger.info(f"📌 Lấy {len(top_posts)}/{len(filtered_posts)} bài đầu tiên (limit={limit})")
        else:
            top_posts = filtered_posts
            logger.info(f"📌 Lấy tất cả {len(top_posts)} bài trong khoảng thời gian")
        
        # Lưu danh sách bài viết
        try:
            os.makedirs("_internal/temp", exist_ok=True)
            top_posts_file = f"_internal/temp/{file_prefix}top_posts.json"
            with open(top_posts_file, "w", encoding="utf-8") as f:
                json.dump({
                    "count": len(top_posts),
                    "total": len(all_posts),
                    "filtered_non_self": len(filtered_posts),
                    "data": top_posts
                }, f, ensure_ascii=False, indent=2)
            logger.info(f"💾 Đã lưu danh sách bài viết vào {top_posts_file}")
        except Exception as e:
            logger.warning(f"Không thể lưu top_posts.json: {e}")
        
        post_ids = [p.get("id") for p in top_posts if p.get("id")]
        logger.info(f"📌 Số bài sẽ xử lý: {len(post_ids)}")
        
        # 2) Lấy danh sách Messenger
        from utils.get_mess_list import get_mess_list as _runner_get_mess_list
        logger.info("💬 Đang lấy danh sách Messenger...")
        threads = []
        try:
            # Đảm bảo driver vẫn còn hoạt động trước khi lấy Messenger
            try:
                _ = driver.current_url
            except Exception:
                logger.warning("⚠️ Driver đã bị đóng, khởi tạo lại...")
                if profile_id:
                    from nst_browser.open_profile import launch_and_connect_to_browser
                    driver = launch_and_connect_to_browser(profile_id)
                else:
                    from utils.use_cookies import use_facebook_cookies
                    cookies_file = '_internal/data/facebook_cookies.json'
                    result = use_facebook_cookies(cookies_file, stay_open=False)
                    if result and result.get("success"):
                        driver = result.get("driver")
                    else:
                        raise Exception("Không thể khởi tạo lại driver")
                driver.get("https://www.facebook.com/")
            
            # Kiểm tra flag dừng trước khi lấy Messenger
            if stop_flag and stop_flag():
                logger.warning("🛑 Đã nhận lệnh dừng trước khi lấy danh sách Messenger")
                threads = []
            else:
                threads = _runner_get_mess_list(driver, max_scrolls=max_scrolls, extract_real_ids=True)
        except Exception as e:
            logger.warning(f"⚠️ Không thể lấy danh sách Messenger: {e}")
            import traceback
            traceback.print_exc()
        
        try:
            os.makedirs("_internal/temp", exist_ok=True)
            messenger_list_file = f"_internal/temp/{file_prefix}messenger_list.json"
            with open(messenger_list_file, "w", encoding="utf-8") as f:
                json.dump({"count": len(threads), "data": threads}, f, ensure_ascii=False, indent=2)
            logger.info(f"💾 Đã lưu danh sách Messenger vào {messenger_list_file} ({len(threads)} cuộc hội thoại)")
        except Exception as e:
            logger.warning(f"Không thể lưu messenger_list.json: {e}")
        
        # 3) Loại trùng ID
        _seen = set()
        uniq_post_ids: List[str] = []
        _dup = 0
        for pid in post_ids:
            if pid in _seen:
                _dup += 1
                continue
            _seen.add(pid)
            uniq_post_ids.append(pid)
        if _dup:
            logger.info(f"♻️ Loại {_dup} post ID trùng lặp. Còn lại {len(uniq_post_ids)}")
        
        # 4) Xử lý từng bài với work queue động (3 workers song song)
        logger.info(f"🔀 Xử lý {len(uniq_post_ids)} bài viết với 3 luồng song song (work queue động)")
        
        # Kiểm tra flag dừng trước khi bắt đầu xử lý
        if stop_flag and stop_flag():
            logger.warning("🛑 Đã nhận lệnh dừng trước khi xử lý bài viết")
            return {}
        
        # Tạo lock để đồng bộ hóa khi sử dụng driver chính
        import threading
        driver_lock = threading.Lock()
        
        # Định nghĩa worker function xử lý 1 bài
        # Sử dụng driver chính với lock để tránh xung đột giữa các thread
        # Để tránh lỗi "invalid session id" và giữ session ổn định
        def _process_single_post(post_id: str) -> Tuple[str, List[Dict], Dict[str, int]]:
            """Xử lý 1 bài viết - trả về (post_id, reactors, commenters_count)"""
            nonlocal driver  # Khai báo nonlocal trước khi sử dụng
            drv = None
            try:
                # Kiểm tra flag dừng trước khi xử lý
                if stop_flag and stop_flag():
                    logger.info(f"🛑 Đã nhận lệnh dừng, bỏ qua bài {post_id}")
                    return post_id, [], {}
                
                # Sử dụng driver chính với lock để tránh xung đột
                # Điều này giúp giữ session ổn định và tránh lỗi "invalid session id"
                # Sử dụng lock cho toàn bộ quá trình xử lý bài viết để tránh xung đột
                with driver_lock:
                    # Kiểm tra flag dừng trong lock
                    if stop_flag and stop_flag():
                        logger.info(f"🛑 Đã nhận lệnh dừng trong lock, bỏ qua bài {post_id}")
                        return post_id, [], {}
                    
                    drv = driver
                    
                    # Kiểm tra driver còn hoạt động không
                    try:
                        _ = drv.current_url
                    except Exception:
                        logger.warning(f"⚠️ Driver đã bị đóng, khởi tạo lại cho bài {post_id}...")
                        if profile_id:
                            from nst_browser.open_profile import launch_and_connect_to_browser
                            drv = launch_and_connect_to_browser(profile_id)
                        else:
                            from utils.use_cookies import use_facebook_cookies
                            cookies_file = '_internal/data/facebook_cookies.json'
                            res = use_facebook_cookies(cookies_file, stay_open=False)
                            if not res or not res.get("success"):
                                logger.warning(f"❌ Không thể khởi tạo driver cho bài {post_id}")
                                return post_id, [], {}
                            drv = res.get("driver")
                        drv.get("https://www.facebook.com/")
                        # Cập nhật driver chính
                        driver = drv
                    
                    # Kiểm tra flag dừng sau khi khởi tạo driver
                    if stop_flag and stop_flag():
                        logger.info(f"🛑 Đã nhận lệnh dừng sau khi khởi tạo driver, bỏ qua bài {post_id}")
                        return post_id, [], {}
                    
                    # Lấy reactors
                    logger.info(f"📥 Đang xử lý bài {post_id}...")
                    r = _fetch_reactors_for_post(drv, post_id)
                    try:
                        os.makedirs("_internal/data/statistics", exist_ok=True)
                        reactors_file = f"_internal/data/statistics/{file_prefix}post_{post_id}_reactors.json"
                        with open(reactors_file, "w", encoding="utf-8") as f:
                            json.dump({"post_id": post_id, "reactors": r}, f, ensure_ascii=False, indent=2)
                    except Exception as e:
                        logger.debug(f"Không thể lưu reactors cho {post_id}: {e}")
                    
                    # Lấy comments
                    c = _fetch_comments_for_post(drv, post_id)
                    counts: Dict[str, int] = {}
                    for item in c:
                        key = _user_key_from_record(item)
                        if not key:
                            continue
                        counts[key] = counts.get(key, 0) + 1
                    
                    try:
                        os.makedirs("_internal/data/statistics", exist_ok=True)
                        comments_file = f"_internal/data/statistics/{file_prefix}post_{post_id}_comments.json"
                        with open(comments_file, "w", encoding="utf-8") as f:
                            json.dump({"post_id": post_id, "comments": c}, f, ensure_ascii=False, indent=2)
                    except Exception as e:
                        logger.debug(f"Không thể lưu comments cho {post_id}: {e}")
                
                logger.info(f"✅ Hoàn thành bài {post_id} - {len(r)} reactors, {len(counts)} commenters")
                return post_id, r, counts
                
            except Exception as e:
                # Kiểm tra nếu lỗi do dừng
                if stop_flag and stop_flag():
                    logger.info(f"🛑 Đã nhận lệnh dừng, bỏ qua lỗi bài {post_id}")
                    return post_id, [], {}
                logger.warning(f"❌ Lỗi xử lý bài {post_id}: {e}")
                import traceback
                traceback.print_exc()
                return post_id, [], {}
            # KHÔNG đóng driver ở đây - giữ driver mở để sử dụng cho các bước tiếp theo
            # Driver sẽ được đóng ở cuối hàm run_point_statistics
        
        # Submit từng bài riêng lẻ - ThreadPoolExecutor tự động phân phối
        reactors_by_post: Dict[str, List[Dict]] = {}
        commenters_count_by_post: Dict[str, Dict[str, int]] = {}
        
        ex = ThreadPoolExecutor(max_workers=3)
        # Lưu executor vào callback nếu có
        if executor_callback:
            executor_callback(ex)
        
        try:
            # Submit tất cả các bài như các task độc lập
            futures = {ex.submit(_process_single_post, pid): pid for pid in uniq_post_ids}
            
            # Thu thập kết quả khi hoàn thành (as_completed để xử lý ngay khi có kết quả)
            completed_count = 0
            for future in as_completed(futures):
                # Kiểm tra flag dừng trước khi xử lý kết quả
                if stop_flag and stop_flag():
                    logger.warning("🛑 Đã nhận lệnh dừng, hủy các task còn lại...")
                    # Hủy các future còn lại
                    for f in futures:
                        if not f.done():
                            f.cancel()
                    break
                
                try:
                    post_id, reactors, commenters = future.result()
                    reactors_by_post[post_id] = reactors
                    commenters_count_by_post[post_id] = commenters
                    
                    completed_count += 1
                    logger.info(f"📊 Tiến độ: {completed_count}/{len(uniq_post_ids)} bài")
                except Exception as e:
                    if stop_flag and stop_flag():
                        logger.info("🛑 Đã nhận lệnh dừng, bỏ qua lỗi")
                        break
                    logger.warning(f"⚠️ Lỗi khi xử lý kết quả: {e}")
        finally:
            # Hủy executor nếu flag dừng được set
            if stop_flag and stop_flag():
                logger.warning("🛑 Đang hủy ThreadPoolExecutor...")
                ex.shutdown(wait=False, cancel_futures=True)
            else:
                ex.shutdown(wait=True)
        
        # 6) In tóm tắt
        logger.info("\n📄 Tóm tắt các bài đăng:")
        for idx, pid in enumerate(uniq_post_ids[:10], 1):  # Chỉ in 10 bài đầu
            num_reactors = len(reactors_by_post.get(pid, []))
            num_commenters = len(commenters_count_by_post.get(pid, {}))
            logger.info(f"{idx:2d}. post_id={pid} | reactors={num_reactors} | unique_commenters={num_commenters}")
        if len(uniq_post_ids) > 10:
            logger.info(f"... và {len(uniq_post_ids) - 10} bài khác")
        
        # 7) Tính điểm
        points_by_post = _compute_points_per_post(reactors_by_post, commenters_count_by_post, file_prefix)
        total_points = _compute_total_points(points_by_post, file_prefix)
        
        # 8) In top 10 user
        logger.info("\n🏆 TOP 10 USER CÓ ĐIỂM CAO NHẤT (chỉ từ bài viết):")
        logger.info("=" * 60)
        for idx, (user_key, total_pts) in enumerate(list(total_points.items())[:10], 1):
            num_posts = sum(1 for pid in points_by_post if user_key in points_by_post[pid])
            logger.info(f"{idx:2d}. {user_key:30s} | Tổng: {total_pts:3d} điểm | Tham gia: {num_posts} bài")
        logger.info("=" * 60)
        
        # 9) Tính tổng điểm cuối cùng (bài viết + Messenger)
        logger.info("\n" + "="*80)
        logger.info("📊 TÍNH TỔNG ĐIỂM QUA TẤT CẢ CÁC BÀI VIẾT + MESSENGER")
        logger.info("="*80)
        total_results = _compute_total_points_from_files(file_prefix)
        
        if total_results:
            logger.info(f"\n✅ Đã tính tổng điểm cho {len(total_results)} người dùng")
            logger.info("📄 Kết quả đã được lưu vào: _internal/data/statistics/total_points.json")
        
        return total_results
        
    finally:
        # Kiểm tra flag dừng trước khi đóng driver
        if stop_flag and stop_flag():
            logger.warning("🛑 Đã nhận lệnh dừng, đóng trình duyệt ngay lập tức...")
        try:
            if driver:
                driver.quit()
                logger.info("\n🔒 Đã đóng trình duyệt.")
        except Exception:
            pass


def compute_points(
    driver,
    access_token: str,
    target_user_id: str,
    cookies_dict: Dict,
    since_year: Optional[int] = None,
    until_year: Optional[int] = None,
    max_workers: int = 8,
    per_post_timeout_sec: int = 20,
) -> Dict[str, Dict]:
    """Compute points by merging reactors, comments, and messenger recency.

    Returns mapping: key -> { name, key, reactors: bool, comments_count: int, messenger_time: str, score: int }
    """
    
    # Xác định user_id thực để dùng trong tên file
    actual_user_id = target_user_id
    if target_user_id == "me":
        # Lấy user_id từ cookies
        user_id_from_cookies = _get_user_id_from_cookies(cookies_dict)
        if user_id_from_cookies:
            actual_user_id = user_id_from_cookies
    
    # Tạo prefix cho tên file
    file_prefix = f"{actual_user_id}_" if actual_user_id and actual_user_id != "me" else ""

    # 1) Lấy danh sách bài viết và lưu file
    logger.info("🚀 Đang lấy danh sách bài viết...")
    posts: List[Dict] = _collect_posts(access_token, target_user_id, cookies_dict, since_year, until_year)
    try:
        posts_list_file = f"_internal/data/statistics/{file_prefix}posts_list.json"
        with open(posts_list_file, "w", encoding="utf-8") as f:
            json.dump({"count": len(posts), "data": posts}, f, ensure_ascii=False, indent=2)
        logger.info(f"💾 Đã lưu danh sách bài viết vào {posts_list_file} ({len(posts)} bài)")
    except Exception as e:
        logger.warning(f"Không thể lưu posts_list.json: {e}")

    # Build unique post ids (giữ thứ tự, loại trùng)
    seen: set = set()
    post_ids: List[str] = []
    dup_count = 0
    for p in posts:
        pid = (p.get("id") or "").strip()
        if not pid:
            continue
        if pid in seen:
            dup_count += 1
            continue
        seen.add(pid)
        post_ids.append(pid)
    if dup_count:
        logger.info(f"♻️ Loại bỏ {dup_count} post ID trùng lặp. Còn lại: {len(post_ids)}")
    logger.info(f"📌 Tổng số bài đăng để xử lý: {len(post_ids)}")

    # 2) Sau đó lấy danh sách Messenger
    logger.info("💬 Đang gọi utils/get_mess_list.py để lấy danh sách Messenger...")
    threads: List[Dict] = []
    try:
        # Note: get_mess_list không có tham số stop_flag, nhưng vẫn cố gắng lấy
        threads = get_mess_list(driver, max_scrolls=30, extract_real_ids=True)
    except Exception as e:
        logger.warning(f"⚠️ Không thể lấy danh sách Messenger: {e}")
        threads = []

    # Lưu danh sách Messenger ra file để xác nhận đã gọi xong trước khi duyệt bài
    try:
        os.makedirs("_internal/data/statistics", exist_ok=True)
        messenger_list_file = f"_internal/data/statistics/{file_prefix}messenger_list.json"
        with open(messenger_list_file, "w", encoding="utf-8") as f:
            json.dump({"count": len(threads), "data": threads}, f, ensure_ascii=False, indent=2)
        logger.info(f"💾 Đã lưu danh sách Messenger vào {messenger_list_file} ({len(threads)} cuộc hội thoại)")
    except Exception as e:
        logger.warning(f"Không thể lưu messenger_list.json: {e}")

    messenger_map: Dict[str, Tuple[str, str]] = {}
    for t in threads:
        tid = (t.get("id") or "").strip()
        username = _normalize_username(t.get("username") or "")
        if not tid:
            continue
        # Lưu cả ID và username (nếu có) để matching tốt hơn
        messenger_map[tid] = (t.get("name", ""), t.get("time", ""))
        if username and username != tid:
            messenger_map[username] = (t.get("name", ""), t.get("time", ""))

    # 2.5) Chuẩn bị cấu trúc chia 3 luồng xử lý post_ids
    reactors_by_key: Dict[str, str] = {}
    comments_count_by_key: Dict[str, Tuple[str, int]] = {}
    map_lock = threading.Lock()

    # Với compute_points (API), vẫn dùng 1 driver chung nhưng đổi thứ tự: reactors -> comments
    def _process_chunk_shared_driver(chunk_ids: List[str]):
        for pid in chunk_ids:
            # 1) Reactors trước
            try:
                with map_lock:
                    pass
                r = _fetch_reactors_for_post(driver, pid)
                # Lưu reactors theo bài viết
                try:
                    os.makedirs("_internal/data/statistics", exist_ok=True)
                    reactors_file = f"_internal/data/statistics/{file_prefix}post_{pid}_reactors.json"
                    with open(reactors_file, "w", encoding="utf-8") as f:
                        json.dump({"post_id": pid, "reactors": r}, f, ensure_ascii=False, indent=2)
                except Exception as e:
                    logger.debug(f"Không thể lưu reactors cho {pid}: {e}")
            except Exception as e:
                logger.debug(f"Lỗi lấy reactors cho {pid}: {e}")
                r = []
            for rec in r:
                key, disp = _normalize_identifier(rec.get("name"), rec.get("user_id"), rec.get("username"))
                if not key:
                    continue
                with map_lock:
                    reactors_by_key[key] = reactors_by_key.get(key, disp or "") or (disp or "")

            # 2) Comments sau
            try:
                c = _fetch_comments_for_post(driver, pid)
                # Lưu comments theo bài viết
                try:
                    os.makedirs("_internal/data/statistics", exist_ok=True)
                    comments_file = f"_internal/data/statistics/{file_prefix}post_{pid}_comments.json"
                    with open(comments_file, "w", encoding="utf-8") as f:
                        json.dump({"post_id": pid, "comments": c}, f, ensure_ascii=False, indent=2)
                except Exception as e:
                    logger.debug(f"Không thể lưu comments cho {pid}: {e}")
            except Exception as e:
                logger.debug(f"Lỗi lấy comments cho {pid}: {e}")
                c = []
            for cm in c:
                key, disp = _normalize_identifier(cm.get("name"), cm.get("user_id"), cm.get("username"))
                if not key:
                    continue
                with map_lock:
                    name, count = comments_count_by_key.get(key, (disp, 0))
                    comments_count_by_key[key] = (name or disp, count + 1)

    # Chia bài theo 3 nhóm gần bằng nhau
    n = len(post_ids)
    if n == 0:
        logger.info("Không có bài đăng nào để xử lý.")
    else:
        groups: List[List[str]] = [post_ids[i::3] for i in range(3)]
        with ThreadPoolExecutor(max_workers=3) as ex:
            futs = [ex.submit(_process_chunk_shared_driver, g) for g in groups if g]
            for f in futs:
                try:
                    f.result()
                except Exception as e:
                    logger.debug(f"Lỗi ở một luồng xử lý bài viết: {e}")

    # 4) Merge and compute score
    results: Dict[str, Dict] = {}

    # Tập hợp khóa và tên từ danh sách đã phản ứng để tăng độ bền khi khớp
    reactor_keys_set = set(reactors_by_key.keys())
    reactor_names_set = set((v or "").strip().lower() for v in reactors_by_key.values() if (v or "").strip())

    # Include from comments
    for key, (name, cnt) in comments_count_by_key.items():
        # Đánh dấu reacted nếu trùng key HOẶC tên trùng (bất chấp khác key)
        reacted_flag = (key in reactor_keys_set) or ((name or "").strip().lower() in reactor_names_set)

        results[key] = {
            "key": key,
            "name": name,
            "reacted": reacted_flag,
            "comments_count": cnt,
            "messenger_time": messenger_map.get(key, ("", ""))[1],
            "score": 0,
        }

    # Include from reactors-only
    for key, name in reactors_by_key.items():
        if key not in results:
            results[key] = {
                "key": key,
                "name": name,
                "reacted": True,
                "comments_count": 0,
                "messenger_time": messenger_map.get(key, ("", ""))[1],
                "score": 0,
            }

    # Include from messenger-only
    for key, (name, tlabel) in messenger_map.items():
        if key not in results:
            results[key] = {
                "key": key,
                "name": name,
                "reacted": False,
                "comments_count": 0,
                "messenger_time": tlabel,
                "score": 0,
            }

    # Compute score as per latest rules:
    # - Reactor presence: +1 if reacted and no other actions, but in general: +1 if present
    # - Comments: appearances * 2
    # - Messenger: < 30 days +3 else +2; if not in messenger, +0
    for key, row in results.items():
        score = 0
        if row.get("reacted"):
            score += 1
        score += int(row.get("comments_count", 0)) * 2
        tlabel = row.get("messenger_time") or ""
        if tlabel:
            score += _score_from_message_time(tlabel)
        row["score"] = score

    return results


if __name__ == "__main__":
    """
    Ví dụ sử dụng hàm run_point_statistics.
    
    Sử dụng hàm này để thống kê điểm tương tác với các tham số:
    - access_token: Facebook access token
    - cookies_string: Chuỗi cookies
    - target_user_id: ID người dùng (mặc định "me")
    - since_date: Thời gian bắt đầu (format "YYYY-MM-DD", None = không giới hạn)
    - until_date: Thời gian kết thúc (format "YYYY-MM-DD", None = không giới hạn)
    - limit: Số lượng bài viết (None = lấy tất cả trong khoảng thời gian)
    - max_scrolls: Số lần scroll Messenger
    """
    
    # Cấu hình
    ACCESS_TOKEN = "EAAGNO4a7r2wBPwk6pH96Up2pTGMCMQAbtCWO2GtevmgmtBg7ZB8ZBRBZBGvELjr5sjvtBQVOn29P1QGnGYSJoKcmT9j6WZCyGUrF3ZAoT5AqUntkRS7NSgoY7CH0TLKhQrBRZACLHjGt714ZBtSvrvRvC8j3stE5ziLLrQNIJNed0FXWdMWGAo9lapQYZAhlYZBcsmQFjjydlSsCxSLCOZAAZDZD"
    TARGET_USER_ID = "me"
    
    COOKIES_STRING = (
        "sb=KBKaaKs-55w3OPrtl37ElZmP; ps_l=1; ps_n=1; datr=aybWaNL75XQPdA6NYjjUV_5M; "
        "c_user=100013681742807; dpr=1.100000023841858; presence=C%7B%22t3%22%3A%5B%7B%22o%22%3A0%2C%22i%22%3A%22sc.7911564382274308%22%7D%5D%2C%22utc3%22%3A1761721570331%2C%22v%22%3A1%7D; "
        "fr=1DzEjs7tlNCO6Kw2c.AWeDcW9HnUhav-PT9-R5bXwvnHOwFNoQIkykYFWfVhsD-YR4vSE.BpAcQ0..AAA.0.0.BpAcQ0.AWcrGi_vQB2dAmZ_Y0hP8tF9pNU; "
        "xs=42%3AoAXP9_noq1cKkA%3A2%3A1760105648%3A-1%3A-1%3A%3AAcwapVu8vR5DpTDkWEWBYiOs_WwFrO9ju-CtTcop8ekH; "
        "wd=1204x919"
    )
    
    # Các ví dụ sử dụng:
    
    # Ví dụ 1: Lấy 3 bài đầu tiên (không giới hạn thời gian)
    print("\n" + "="*80)
    print("VÍ DỤ 1: Lấy 3 bài đầu tiên")
    print("="*80)
    results = run_point_statistics(
        access_token=ACCESS_TOKEN,
        cookies_string=COOKIES_STRING,
        target_user_id=TARGET_USER_ID,
        since_date=None,
        until_date=None,
        limit=3,
        max_scrolls=30
    )
    
    # Ví dụ 2: Lấy tất cả bài trong khoảng thời gian
    # Uncomment để chạy:
    # print("\n" + "="*80)
    # print("VÍ DỤ 2: Lấy tất cả bài từ 2024-01-01 đến 2024-12-31")
    # print("="*80)
    # results = run_point_statistics(
    #     access_token=ACCESS_TOKEN,
    #     cookies_string=COOKIES_STRING,
    #     target_user_id=TARGET_USER_ID,
    #     since_date="2024-01-01",
    #     until_date="2024-12-31",
    #     limit=None,  # Lấy tất cả
    #     max_scrolls=30
    # )
    
    # Ví dụ 3: Lấy 10 bài gần nhất từ năm 2024
    # Uncomment để chạy:
    # print("\n" + "="*80)
    # print("VÍ DỤ 3: Lấy 10 bài gần nhất từ năm 2024")
    # print("="*80)
    # results = run_point_statistics(
    #     access_token=ACCESS_TOKEN,
    #     cookies_string=COOKIES_STRING,
    #     target_user_id=TARGET_USER_ID,
    #     since_date="2024-01-01",
    #     until_date=None,
    #     limit=10,
    #     max_scrolls=30
    # )


