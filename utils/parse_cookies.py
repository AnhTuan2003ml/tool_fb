import json
import os
import re

def parse_cookie_string(cookie_string):
    """
    Parse chuỗi cookie thành dict
    """
    cookies = {}
    
    # Tách các cookie theo dấu ;
    cookie_pairs = cookie_string.split(';')
    
    for pair in cookie_pairs:
        pair = pair.strip()
        if not pair:
            continue
            
        # Tách name và value
        if '=' in pair:
            name, value = pair.split('=', 1)
            cookies[name.strip()] = value.strip()
        else:
            # Cookie không có value
            cookies[pair] = ""
    
    return cookies

def parse_single_cookie_string(cookie_input):
    """
    Parse một chuỗi cookie input và trả về dict
    Tự động nhận diện format:
    1. user_id|password|full_string_with_cookies
    2. xs=...; c_user=...; fr=... (chỉ có chuỗi cookies)
    """
    try:
        # Kiểm tra xem có phải format user_id|password|full_string không
        if '|' in cookie_input and cookie_input.count('|') >= 2:
            # Format: user_id|password|full_string
            parts = cookie_input.split('|', 2)
            if len(parts) == 3:
                user_id, password, full_string = parts
                
                print(f"Format: user_id|password|full_string")
                print(f"User ID: {user_id}")
                print(f"Password: {password}")
                print(f"Full string length: {len(full_string)}")
                
                # Tìm phần cookies (từ "xs=" đến trước "||")
                cookie_start = full_string.find('xs=')
                if cookie_start == -1:
                    print("Khong tim thay cookies trong chuoi!")
                    return None
                
                # Tìm vị trí kết thúc cookies (trước "||")
                cookie_end = full_string.find('||', cookie_start)
                if cookie_end == -1:
                    # Nếu không có "||", lấy đến cuối chuỗi
                    cookie_string = full_string[cookie_start:]
                else:
                    # Lấy từ "xs=" đến trước "||"
                    cookie_string = full_string[cookie_start:cookie_end]
                
                print(f"Cookie string extracted: {cookie_string[:100]}...")
                
                # Parse cookies thành dict
                cookies_dict = parse_cookie_string(cookie_string)
                
                return cookies_dict
        
        # Tự động nhận diện: nếu input chứa "xs=" và ";" thì coi như là chuỗi cookies
        if "xs=" in cookie_input and ";" in cookie_input:
            print("Tu dong nhan dien: Day la chuoi cookies!")
            print(f"Input length: {len(cookie_input)}")
            
            # Parse trực tiếp chuỗi cookies
            cookies_dict = parse_cookie_string(cookie_input)
            
            return cookies_dict
        
        # Nếu không nhận diện được format
        print("Khong nhan dien duoc format!")
        print("Cac format hop le:")
        print("1. user_id|password|full_string")
        print("2. xs=...; c_user=...; fr=... (chuoi cookies)")
        return None
            
    except Exception as e:
        print(f"Loi khi parse cookie: {e}")
        return None

def parse_cookies_from_json(cookies_data):
    """
    Chuyển đổi dữ liệu JSON cookies thành dict
    
    Args:
        cookies_data (list/dict): Dữ liệu JSON cookies
            - List format: [{"name": "c_user", "value": "123", ...}, ...]
            - Dict format: {"c_user": "123", "xs": "abc", ...}
        
    Returns:
        dict: Dictionary chứa cookies với key là tên cookie, value là giá trị cookie
        None: Nếu có lỗi xảy ra
    """
    try:
        # Kiểm tra xem có phải là list cookies không
        if isinstance(cookies_data, list):
            # Format từ Selenium: [{"name": "c_user", "value": "123", ...}, ...]
            cookies_dict = {}
            for cookie in cookies_data:
                if isinstance(cookie, dict) and 'name' in cookie and 'value' in cookie:
                    cookies_dict[cookie['name']] = cookie['value']
                else:
                    print(f"⚠️ Cookie không hợp lệ: {cookie}")
            
            print(f"✅ Đã chuyển đổi {len(cookies_dict)} cookies từ JSON list")
            return cookies_dict
            
        elif isinstance(cookies_data, dict):
            # Format đã là dict: {"c_user": "123", "xs": "abc", ...}
            print(f"✅ Dữ liệu đã là format dict với {len(cookies_data)} cookies")
            return cookies_data
            
        else:
            print(f"❌ Format không hợp lệ: {type(cookies_data)}")
            return None
            
    except Exception as e:
        print(f"❌ Lỗi xử lý dữ liệu: {e}")
        return None
    

def main():
    """
    Hàm main
    """
    print("Facebook Cookie Parser")
    print("=" * 50)
    
    print("Chọn chức năng:")
    print("1. Parse chuỗi cookie")
    print("2. Chuyển JSON cookies thành dict")
    
    choice = input("Nhập lựa chọn (1/2): ").strip()
    
    if choice == "1":
        print("\nParse mot chuoi cookie")
        print("Format 1: user_id|password|full_string")
        print("Format 2: xs=...; c_user=...; fr=... (tu dong nhan dien)")
        cookie_input = input("Nhap chuoi cookie: ").strip()
        
        if cookie_input:
            result = parse_single_cookie_string(cookie_input)
            if result:
                print("\n✅ Parse thanh cong!")
                print(f"Cookies: {len(result)} items")
                
                # Tạo thư mục data nếu chưa có
                if not os.path.exists("_internal/data"):
                    os.makedirs("_internal/data")
                
                # Lưu vào file
                output_file = "_internal/data/parsed_cookie.json"
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
                print(f"Da luu vao: {output_file}")
        else:
            print("Khong co input!")
            
    elif choice == "2":
        print("\nChuyển JSON cookies thành dict")
        json_file = input("Nhập đường dẫn file JSON (mặc định: data/facebook_cookies.json): ").strip()
        
        if not json_file:
            json_file = "_internal/data/facebook_cookies.json"
        
        # Đọc file JSON trước
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                cookies_data = json.load(f)
            
            result = parse_cookies_from_json(cookies_data)
            if result:
                print(f"\n✅ Chuyển đổi thành công!")
                print(f"Cookies: {len(result)} items")
                
                # Hiển thị một số cookies quan trọng
                important_cookies = ['c_user', 'xs', 'datr', 'sb', 'fr']
                print("\nCác cookies quan trọng:")
                for cookie_name in important_cookies:
                    if cookie_name in result:
                        value = result[cookie_name]
                        display_value = value[:30] + '...' if len(value) > 30 else value
                        print(f"  {cookie_name}: {display_value}")
                
                # Lưu vào file dict
                output_file = "_internal/data/cookies_dict.json"
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
                print(f"\nĐã lưu dict vào: {output_file}")
            else:
                print("❌ Không thể chuyển đổi!")
        except FileNotFoundError:
            print(f"❌ File không tồn tại: {json_file}")
        except json.JSONDecodeError as e:
            print(f"❌ Lỗi parse JSON: {e}")
        except Exception as e:
            print(f"❌ Lỗi đọc file: {e}")
    else:
        print("❌ Lựa chọn không hợp lệ!")

if __name__ == "__main__":
    main()