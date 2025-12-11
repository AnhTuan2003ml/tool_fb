import os
import re
import sys
import json
import base64
import gc
from google import genai
from bs4 import BeautifulSoup
import requests
from typing import Dict, List, Optional, Tuple, Any

def get_base_path():
    """
    Lấy đường dẫn base directory, hỗ trợ cả khi chạy trực tiếp và khi build thành executable
    """
    try:
        # Khi build với PyInstaller, sys._MEIPASS chứa đường dẫn tạm thời
        if hasattr(sys, '_MEIPASS'):
            # Khi build, lấy thư mục chứa file executable
            base_path = os.path.dirname(sys.executable)
        else:
            # Khi chạy trực tiếp, lấy thư mục chứa file hiện tại
            base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    except:
        # Fallback: sử dụng thư mục làm việc hiện tại
        base_path = os.getcwd()
    
    return base_path

def get_token_file_path():
    """
    Tìm đường dẫn file token_chat.txt, thử nhiều vị trí khác nhau
    """
    base_path = get_base_path()
    
    # Danh sách các đường dẫn có thể có file token_chat.txt
    possible_paths = [
        # Đường dẫn chuẩn: _internal/data/token_chat.txt
        os.path.join(base_path, '_internal', 'data', 'token_chat.txt'),
        # Thử từ thư mục hiện tại
        os.path.join(os.getcwd(), '_internal', 'data', 'token_chat.txt'),
        # Thử từ thư mục chứa file hiện tại (khi chạy trực tiếp)
        os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '_internal', 'data', 'token_chat.txt'),
        # Thử từ thư mục executable (khi build)
        os.path.join(os.path.dirname(sys.executable) if hasattr(sys, 'executable') else base_path, '_internal', 'data', 'token_chat.txt'),
    ]
    
    # Chuẩn hóa các đường dẫn
    possible_paths = [os.path.normpath(path) for path in possible_paths]
    
    # Tìm file đầu tiên tồn tại
    for path in possible_paths:
        if os.path.isfile(path):
            return path
    
    # Nếu không tìm thấy, trả về đường dẫn mặc định
    return os.path.normpath(os.path.join(base_path, '_internal', 'data', 'token_chat.txt'))

def extract_post_content_from_html(html_content: str) -> Dict[str, Any]:
    """
    Trích xuất nội dung bài viết từ HTML (text + ảnh)
    
    Args:
        html_content (str): HTML content của bài viết
    
    Returns:
        dict: {
            'text': str - Nội dung text của bài viết,
            'images': List[str] - Danh sách URL ảnh
        }
    """
    try:
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # Trích xuất text từ các thẻ div có dir="auto"
        text_parts = []
        text_elements = soup.find_all(['div', 'span'], {'dir': 'auto'})
        
        for elem in text_elements:
            text = elem.get_text(strip=True)
            if text and len(text) > 5:  # Bỏ qua text quá ngắn
                # Loại bỏ các text không phải nội dung chính (như tên người dùng, thời gian, etc.)
                if not any(skip in text.lower() for skip in [
                    'đã thêm ảnh', 'đã chia sẻ', 'sponsored', 'quảng cáo',
                    'thích', 'bình luận', 'chia sẻ', 'xem thêm', 'phản hồi'
                ]):
                    text_parts.append(text)
        
        # Lấy text duy nhất và sắp xếp theo độ dài (ưu tiên text dài hơn)
        unique_texts = []
        seen = set()
        for text in sorted(text_parts, key=len, reverse=True):
            if text not in seen and len(text) > 10:
                unique_texts.append(text)
                seen.add(text)
        
        post_text = '\n'.join(unique_texts[:5])  # Lấy 5 đoạn text dài nhất
        
        # Trích xuất ảnh từ thẻ img
        images = []
        img_tags = soup.find_all('img')
        
        for img in img_tags:
            src = img.get('src', '')
            if src and 'http' in src:
                # Bỏ qua emoji và icon nhỏ
                if not any(skip in src.lower() for skip in [
                    'emoji', 'icon', 'static.xx.fbcdn.net/images/emoji',
                    'profile', 'avatar', 'sticker'
                ]):
                    # Lấy ảnh có kích thước lớn hơn (thường là ảnh bài viết)
                    if any(size in src for size in ['_n.jpg', '_n.png', 'scontent', 'fbcdn']):
                        if src not in images:
                            images.append(src)
        
        return {
            'text': post_text,
            'images': images[:5]  # Lấy tối đa 5 ảnh
        }
        
    except Exception as e:
        print(f"❌ Lỗi khi trích xuất nội dung từ HTML: {e}")
        return {'text': '', 'images': []}

def get_comment_and_reactor_from_api(html_content: Optional[str] = None, post_text: Optional[str] = None, image_urls: Optional[List[str]] = None, api_key: Optional[str] = None) -> Dict[str, str]:
    """
    Lấy comment và reactor type từ Gemini API dựa trên nội dung bài viết
    
    Args:
        html_content (str, optional): HTML content của bài viết
        post_text (str, optional): Text content của bài viết (nếu đã extract sẵn)
        image_urls (List[str], optional): Danh sách URL ảnh (nếu đã extract sẵn)
        api_key (str, optional): Gemini API key
    
    Returns:
        dict: {
            'comment': str - Nội dung comment,
            'reactor_type': str - Loại reaction ('like', 'love', 'haha', 'wow', 'sad')
        }
    """
    # Extract nội dung từ HTML nếu có
    if html_content:
        extracted = extract_post_content_from_html(html_content)
        post_text = extracted['text'] or post_text
        image_urls = extracted['images'] or image_urls
    
    # Nếu không có text, sử dụng text mặc định
    if not post_text:
        post_text = "Viết cho tôi một comment phù hợp cho bài viết này"
    
    # Đọc api_key từ file token_chat.txt nếu không được truyền vào
    if api_key is None:
        try:
            token_file_path = get_token_file_path()
            
            if not os.path.isfile(token_file_path):
                raise FileNotFoundError(f"Không tìm thấy file token_chat.txt tại: {token_file_path}")
            
            with open(token_file_path, 'r', encoding='utf-8') as f:
                api_key = f.read().strip()
            
            if not api_key:
                raise ValueError("API key không được tìm thấy trong file token_chat.txt (file rỗng)")
            
            print(f"✅ Đã đọc API key từ file: {token_file_path}")
        except FileNotFoundError as e:
            raise FileNotFoundError(f"Không tìm thấy file token_chat.txt. Đã thử tìm tại: {get_base_path()}")
        except Exception as e:
            raise Exception(f"Lỗi khi đọc API key từ file: {e}")

    # Set API key vào environment variable
    os.environ['GEMINI_API_KEY'] = api_key
    client = genai.Client()

    # Tạo prompt cho Gemini
    prompt = f"""Dựa trên cảm xúc và nội dung chung của bài viết sau, hãy PHÂN TÍCH KỸ nội dung ảnh và text được gửi lên, sau đó tạo một comment BÁM SÁT với chủ đề, cảm xúc, và nội dung thực tế (ƯU TIÊN LỜI KHEN) và chọn loại reaction phù hợp.

Nội dung bài viết (phân tích để tạo comment bám sát nội dung):
{post_text}

YÊU CẦU QUAN TRỌNG:
1. ƯU TIÊN TẬP TRUNG VÀO LỜI KHEN - Hãy tạo comment là lời khen tích cực, khuyến khích, động viên
2. CHỈ CHIA BUỒN KHI: Ảnh đăng chỉ toàn màu đen hoặc có hình bông sen (hoa sen). Nếu không phải trường hợp này, LUÔN dùng lời khen
3. NỘI DUNG BÌNH LUẬN PHẢI BÁM SÁT NỘI DUNG ẢNH VÀ TEXT - Hãy phân tích kỹ nội dung ảnh và text được gửi lên, tạo comment phù hợp với chủ đề, cảm xúc, và nội dung thực tế của ảnh và text. KHÔNG tạo comment chung chung không liên quan đến nội dung.
4. TUYỆT ĐỐI KHÔNG được đề cập đến:
   - Tên người cụ thể
   - Sự kiện cụ thể (sinh nhật, kỷ niệm, ngày đặc biệt, v.v.)
   - Chi tiết cụ thể trong bài viết
   - Thông tin cá nhân
5. Comment ngắn gọn (tối đa 50 từ)
6. Chọn một loại reaction phù hợp từ các lựa chọn: like, love, haha, wow, sad

Ví dụ comment đúng (ƯU TIÊN LỜI KHEN):
- "Bài viết hay quá! ❤️"
- "Thật tuyệt vời! 👍"
- "Tuyệt vời lắm! 🎉"
- "Rất hay! Cảm ơn bạn đã chia sẻ! 🙏"
- "Ấn tượng quá! 👏"
- "Tuyệt! 👍"
- "Hay quá! ❤️"

Ví dụ comment chia buồn (CHỈ dùng khi ảnh toàn màu đen hoặc có hình bông sen):
- "Xin chia buồn cùng bạn 😢" (CHỈ khi ảnh đen hoặc có bông sen)

Ví dụ comment SAI (KHÔNG được dùng):
- "Chúc mừng sinh nhật Gerome!" (có tên và sự kiện cụ thể)
- "Chúc mừng bạn nhân dịp 18 tuổi!" (có sự kiện cụ thể)
- "Chúc mừng [tên người]!" (có tên cụ thể)

Hướng dẫn phân tích ảnh và text (QUAN TRỌNG):
- PHẢI PHÂN TÍCH KỸ nội dung ảnh và text được gửi lên để tạo comment BÁM SÁT với chủ đề, cảm xúc, và nội dung thực tế
- Nếu ảnh đăng chỉ toàn màu đen (black background, dark image) → Có thể là bài viết chia buồn → Dùng "sad" reaction và comment chia buồn
- Nếu ảnh có hình bông sen (lotus flower, hoa sen) → Có thể là bài viết chia buồn → Dùng "sad" reaction và comment chia buồn
- Nếu KHÔNG phải 2 trường hợp trên → LUÔN dùng lời khen tích cực và reaction "like", "love", hoặc "haha"
- Comment phải phản ánh đúng chủ đề, cảm xúc, và nội dung của ảnh và text (ví dụ: nếu ảnh về thiên nhiên → comment về thiên nhiên; nếu text về công việc → comment về công việc; nếu ảnh về gia đình → comment về gia đình)

Hướng dẫn chọn reaction type (QUAN TRỌNG - hãy tuân thủ nghiêm ngặt):
- "like": Dùng cho bài viết thông thường, tích cực, chia sẻ thông tin, cập nhật cuộc sống hàng ngày (ƯU TIÊN)
- "love": Dùng cho bài viết về tình cảm, gia đình, bạn bè, yêu thương, cảm động, ấm áp (ƯU TIÊN)
- "haha": Dùng cho bài viết hài hước, vui vẻ, meme, câu chuyện vui, giải trí (ƯU TIÊN)
- "wow": CHỈ dùng khi bài viết thực sự BẤT NGỜ, ẤN TƯỢNG MẠNH, thành tích đặc biệt, tin tức sốc, hoặc điều gì đó thực sự đáng kinh ngạc. KHÔNG dùng cho bài viết thông thường.
- "sad": CHỈ dùng khi ảnh đăng chỉ toàn màu đen hoặc có hình bông sen. Nếu không phải trường hợp này, TUYỆT ĐỐI KHÔNG dùng "sad"

Lưu ý QUAN TRỌNG: 
- ƯU TIÊN TẬP TRUNG VÀO LỜI KHEN - Hãy tạo comment tích cực, khuyến khích, động viên
- NỘI DUNG BÌNH LUẬN PHẢI BÁM SÁT NỘI DUNG ẢNH VÀ TEXT - Phân tích kỹ nội dung ảnh và text, tạo comment phù hợp với chủ đề, cảm xúc, và nội dung thực tế. KHÔNG tạo comment chung chung không liên quan.
- CHỈ chia buồn khi ảnh đăng chỉ toàn màu đen hoặc có hình bông sen
- Hãy ưu tiên sử dụng "like", "love", "haha" cho các bài viết thông thường
- CHỈ dùng "wow" khi thực sự cần thiết (bất ngờ, ấn tượng mạnh)
- CHỈ dùng "sad" khi ảnh đen hoặc có bông sen, nếu không thì LUÔN dùng lời khen
- TUYỆT ĐỐI KHÔNG sử dụng "angry" - nếu bài viết có nội dung phẫn nộ/bất công, hãy dùng "like" thay thế

Trả về kết quả theo định dạng JSON sau (chỉ trả về JSON, không có text khác):
{{
    "comment": "lời khen tích cực BÁM SÁT nội dung ảnh và text (ƯU TIÊN) hoặc chia buồn (CHỈ khi ảnh đen/bông sen) - KHÔNG có tên hay sự kiện cụ thể, nhưng PHẢI phù hợp với chủ đề và nội dung thực tế của ảnh và text",
    "reactor_type": "like" hoặc "love" hoặc "haha" hoặc "wow" hoặc "sad" (CHỈ dùng sad khi ảnh đen/bông sen)
}}"""

    # Chuẩn bị nội dung để gửi (text + ảnh nếu có)
    # Gemini API hỗ trợ gửi ảnh dưới dạng Part với mime_type và data (base64)
    contents = []
    
    # Danh sách lưu trữ các biến tạm để xóa sau khi sử dụng
    temp_image_data = []
    
    # Thêm text prompt
    contents.append(prompt)
    
    # Thêm ảnh nếu có
    if image_urls:
        for img_url in image_urls[:3]:  # Tối đa 3 ảnh
            try:
                # Download ảnh
                img_response = requests.get(img_url, timeout=10, headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                })
                if img_response.status_code == 200:
                    # Lưu response để xóa sau
                    temp_image_data.append({
                        'response': img_response,
                        'content': img_response.content,
                        'url': img_url
                    })
                    
                    # Xác định mime type
                    content_type = img_response.headers.get('Content-Type', '')
                    if 'image' not in content_type:
                        # Fallback dựa trên URL
                        if '.png' in img_url.lower():
                            content_type = 'image/png'
                        elif '.jpg' in img_url.lower() or '.jpeg' in img_url.lower():
                            content_type = 'image/jpeg'
                        elif '.webp' in img_url.lower():
                            content_type = 'image/webp'
                        else:
                            content_type = 'image/jpeg'
                    else:
                        # Lấy mime type từ header
                        content_type = content_type.split(';')[0].strip()
                    
                    # Encode ảnh thành base64
                    img_base64 = base64.b64encode(img_response.content).decode('utf-8')
                    
                    # Lưu base64 để xóa sau
                    temp_image_data[-1]['base64'] = img_base64
                    
                    # Tạo Part object cho ảnh
                    image_part = {
                        "inline_data": {
                            "mime_type": content_type,
                            "data": img_base64
                        }
                    }
                    contents.append(image_part)
                    print(f"✅ Đã tải ảnh: {img_url[:50]}...")
            except Exception as e:
                print(f"⚠️ Không thể tải ảnh {img_url[:50]}...: {e}")
                continue

    # Gửi request đến Gemini và xóa ảnh sau khi sử dụng
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=contents
        )
        
        # Parse response
        result = extract_comment_and_reactor_from_response(response.text)
        
        # Xóa ảnh khỏi bộ nhớ sau khi đã nhận kết quả
        _cleanup_image_data(temp_image_data, contents)
        
        return result
        
    except Exception as e:
        print(f"❌ Lỗi khi gọi Gemini API: {e}")
        
        # Xóa ảnh khỏi bộ nhớ ngay cả khi có lỗi
        _cleanup_image_data(temp_image_data, contents)
        
        # Trả về giá trị mặc định
        return {
            'comment': 'Bài viết hay quá! 👍',
            'reactor_type': 'like'
        }

def _cleanup_image_data(temp_image_data: List[Dict], contents: List) -> None:
    """
    Xóa dữ liệu ảnh khỏi bộ nhớ hệ thống
    
    Args:
        temp_image_data: Danh sách các biến tạm chứa dữ liệu ảnh
        contents: Danh sách contents đã gửi lên API
    """
    try:
        # Lưu số lượng ảnh trước khi xóa
        image_count = len(temp_image_data)
        
        # Xóa dữ liệu từ temp_image_data
        for img_data in temp_image_data:
            if 'response' in img_data:
                img_data['response'].close()  # Đóng connection
            if 'content' in img_data:
                del img_data['content']  # Xóa binary content
            if 'base64' in img_data:
                del img_data['base64']  # Xóa base64 string
        
        # Xóa toàn bộ list
        temp_image_data.clear()
        
        # Xóa dữ liệu ảnh từ contents (chỉ giữ lại text prompt)
        for i in range(len(contents) - 1, -1, -1):
            if isinstance(contents[i], dict) and 'inline_data' in contents[i]:
                if 'data' in contents[i]['inline_data']:
                    del contents[i]['inline_data']['data']
                del contents[i]
        
        # Gọi garbage collector để giải phóng bộ nhớ ngay lập tức
        gc.collect()
        
        if image_count > 0:
            print(f"🗑️ Đã xóa {image_count} ảnh khỏi bộ nhớ")
    except Exception as e:
        print(f"⚠️ Lỗi khi xóa ảnh khỏi bộ nhớ: {e}")

def get_comment_from_api(post_content="Viết cho tôi chỉ một commnet bài viết bạn bè  và tôi có thể copy và dán vào bài viết của bạn bè luôn", api_key=None):
    # Đọc api_key từ file token_chat.txt nếu không được truyền vào
    if api_key is None:
        try:
            # Tìm đường dẫn file token_chat.txt
            token_file_path = get_token_file_path()
            
            if not os.path.isfile(token_file_path):
                raise FileNotFoundError(f"Không tìm thấy file token_chat.txt tại: {token_file_path}")
            
            with open(token_file_path, 'r', encoding='utf-8') as f:
                api_key = f.read().strip()
            
            if not api_key:
                raise ValueError("API key không được tìm thấy trong file token_chat.txt (file rỗng)")
            
            print(f"✅ Đã đọc API key từ file: {token_file_path}")
        except FileNotFoundError as e:
            raise FileNotFoundError(f"Không tìm thấy file token_chat.txt. Đã thử tìm tại: {get_base_path()}")
        except Exception as e:
            raise Exception(f"Lỗi khi đọc API key từ file: {e}")

    # Cách 1: Set API key vào environment variable
    os.environ['GEMINI_API_KEY'] = api_key

    # The client gets the API key from the environment variable `GEMINI_API_KEY`.
    client = genai.Client()

    response = client.models.generate_content(
        model="gemini-2.5-flash", contents=post_content
    )
    
    # Trích xuất nội dung bên trong dấu **" "**
    comment_text = extract_comment_from_response(response.text)
    
    
    return comment_text

def extract_comment_and_reactor_from_response(response_text: str) -> Dict[str, str]:
    """
    Trích xuất comment và reactor_type từ response JSON của Gemini
    
    Args:
        response_text (str): Text response từ AI (có thể là JSON hoặc text thường)
    
    Returns:
        dict: {
            'comment': str - Nội dung comment,
            'reactor_type': str - Loại reaction
        }
    """
    try:
        # Thử parse JSON trực tiếp
        # Tìm JSON block trong response
        json_match = re.search(r'\{[^{}]*"comment"[^{}]*"reactor_type"[^{}]*\}', response_text, re.DOTALL)
        if json_match:
            json_str = json_match.group(0)
            try:
                result = json.loads(json_str)
                if 'comment' in result and 'reactor_type' in result:
                    # Validate reactor_type (bao gồm angry để validate, nhưng sẽ chuyển thành like nếu là angry)
                    valid_reactors = ['like', 'love', 'haha', 'wow', 'sad', 'angry']
                    reactor = result['reactor_type'].lower()
                    if reactor not in valid_reactors:
                        result['reactor_type'] = 'like'
                    elif reactor == 'angry':
                        # Chuyển angry thành like
                        result['reactor_type'] = 'like'
                    return result
            except json.JSONDecodeError:
                pass
        
        # Nếu không parse được JSON, thử tìm trong code block
        code_block_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', response_text, re.DOTALL)
        if code_block_match:
            json_str = code_block_match.group(1)
            try:
                result = json.loads(json_str)
                if 'comment' in result and 'reactor_type' in result:
                    valid_reactors = ['like', 'love', 'haha', 'wow', 'sad', 'angry']
                    reactor = result['reactor_type'].lower()
                    if reactor not in valid_reactors:
                        result['reactor_type'] = 'like'
                    elif reactor == 'angry':
                        # Chuyển angry thành like
                        result['reactor_type'] = 'like'
                    return result
            except json.JSONDecodeError:
                pass
        
        # Nếu vẫn không parse được, thử extract từ text
        # Tìm comment trong dấu ngoặc kép
        comment_match = re.search(r'"comment"\s*:\s*"([^"]+)"', response_text)
        reactor_match = re.search(r'"reactor_type"\s*:\s*"([^"]+)"', response_text)
        
        comment = None
        reactor_type = 'like'
        
        if comment_match:
            comment = comment_match.group(1)
        
        if reactor_match:
            reactor = reactor_match.group(1).lower()
            valid_reactors = ['like', 'love', 'haha', 'wow', 'sad', 'angry']
            if reactor in valid_reactors:
                # Chuyển angry thành like
                reactor_type = 'like' if reactor == 'angry' else reactor
        
        if comment:
            return {
                'comment': comment,
                'reactor_type': reactor_type
            }
        
        # Fallback: tìm comment trong dấu ngoặc kép đơn giản
        quote_match = re.search(r'"([^"]{10,})"', response_text)
        if quote_match:
            return {
                'comment': quote_match.group(1),
                'reactor_type': 'like'
            }
        
        # Cuối cùng, trả về toàn bộ response làm comment
        return {
            'comment': response_text.strip()[:200],  # Giới hạn 200 ký tự
            'reactor_type': 'like'
        }
        
    except Exception as e:
        print(f"❌ Lỗi khi trích xuất comment và reactor: {e}")
        return {
            'comment': 'Bài viết hay quá! 👍',
            'reactor_type': 'like'
        }

def extract_comment_from_response(response_text):
    """
    Trích xuất nội dung bên trong dấu **" "** từ response
    
    Args:
        response_text (str): Text response từ AI
    
    Returns:
        str: Comment đã được trích xuất
    """
    try:
        # Tìm pattern **"nội dung"**
        pattern = r'\*\*"([^"]+)"\*\*'
        matches = re.findall(pattern, response_text)
        
        if matches:
            # Lấy comment đầu tiên tìm thấy
            comment = matches[0]
            return comment
        else:
            # Nếu không tìm thấy pattern **" "**, tìm pattern "nội dung" đơn giản
            pattern2 = r'"([^"]+)"'
            matches2 = re.findall(pattern2, response_text)
            
            if matches2:
                # Lấy comment dài nhất (thường là comment chính)
                comment = max(matches2, key=len)
                return comment
            else:
                # Nếu không tìm thấy dấu ngoặc kép, trả về toàn bộ response
                return response_text.strip()
                
    except Exception as e:
        print(f"❌ Lỗi khi trích xuất comment: {e}")
        return response_text.strip()

# Test function
if __name__ == "__main__":    
    import time
    import sys
    
    # Thêm đường dẫn nst_browser vào sys.path
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(current_dir)
    nst_browser_path = os.path.join(project_root, 'nst_browser')
    if nst_browser_path not in sys.path:
        sys.path.insert(0, nst_browser_path)
    
    try:
        from open_profile import launch_and_connect_to_browser  # type: ignore
    except ImportError:
        print("❌ Không thể import open_profile từ nst_browser!")
        print(f"   Đã thử tìm tại: {nst_browser_path}")
        exit(1)
    
    print("\n" + "="*70)
    print("🚀 LẤY REACTOR TYPE VÀ COMMENT TỪ FACEBOOK POST")
    print("="*70)
    
    # Cấu hình
    profile_id = "aa2b789d-112a-4b69-90af-490908af21c8"
    api_key = "7dc82957-430e-4e4b-8312-dd52fc23ff7b"
    gemini_api_key = None  # Sẽ đọc từ file token_chat.txt
    
    # Danh sách posts cần xử lý
    posts = [
        "https://www.facebook.com/anh.tuan.111003/posts/pfbid025Qn4UoN99PQ4YqG5fdTxwMxmThvNd1EL6Z3C4h7ksH7wTaAg8N9AwBthHaJQhdgil#",
        "2244005779398792"
    ]
    
    # Ghi API key vào file api_nst.txt
    api_nst_file = os.path.join(project_root, '_internal', 'data', 'api_nst.txt')
    try:
        os.makedirs(os.path.dirname(api_nst_file), exist_ok=True)
        with open(api_nst_file, 'w', encoding='utf-8') as f:
            f.write(api_key)
        print(f"✅ Đã ghi API key vào {api_nst_file}")
    except Exception as e:
        print(f"⚠️ Không thể ghi API key vào file: {e}")
        print("   Sẽ thử tiếp tục...")
    
    # Khởi động browser
    print(f"\n🌐 Đang khởi động browser với profile_id: {profile_id}")
    driver = None
    try:
        driver = launch_and_connect_to_browser(profile_id)
        if not driver:
            print("❌ Không thể khởi động browser!")
            exit(1)
        
        print("✅ Đã kết nối browser thành công!")
        time.sleep(2)
        
        # Xử lý từng post
        for i, post_id in enumerate(posts, 1):
            print(f"\n{'='*70}")
            print(f"📝 POST {i}/{len(posts)}: {post_id}")
            print(f"{'='*70}")
            
            try:
                # Xử lý post_id - tạo URL nếu cần
                if not post_id.startswith('http'):
                    if post_id.isdigit():
                        post_url = f"https://www.facebook.com/{post_id}"
                    else:
                        post_url = f"https://www.facebook.com/{post_id}"
                else:
                    post_url = post_id
                
                print(f"📍 Đang truy cập: {post_url}")
                driver.get(post_url)
                time.sleep(5)  # Đợi page load
                
                # Lấy HTML content của page
                print("📄 Đang lấy HTML content...")
                html_content = driver.page_source
                
                # Gọi API để lấy comment và reactor type
                print("🤖 Đang gọi Gemini API để tạo comment và chọn reactor type...")
                result = get_comment_and_reactor_from_api(
                    html_content=html_content,
                    api_key=gemini_api_key
                )
                
                # Hiển thị kết quả
                print(f"\n✅ KẾT QUẢ:")
                print(f"   📝 Comment: {result.get('comment', 'N/A')}")
                print(f"   ❤️  Reactor Type: {result.get('reactor_type', 'N/A')}")
                print(f"\n📋 JSON:")
                print(json.dumps(result, ensure_ascii=False, indent=2))
                
            except Exception as e:
                print(f"❌ Lỗi khi xử lý post {post_id}: {e}")
                import traceback
                traceback.print_exc()
                continue
        
        print(f"\n{'='*70}")
        print("✅ Hoàn thành!")
        print(f"{'='*70}")
        
    except Exception as e:
        print(f"❌ Lỗi: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # Đóng browser
        if driver:
            try:
                print("\n🔒 Đang đóng browser...")
                driver.quit()
                print("✅ Đã đóng browser")
            except:
                pass