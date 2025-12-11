import json
from collections import defaultdict
from datetime import datetime, timezone, timedelta

def count_posts_by_year(data):
    """
    Đếm số lượng bài đăng theo năm từ JSON data
    Chỉ xử lý posts
    Loại trừ profile_media và cover_photo
    
    Args:
        data (dict): JSON data chứa posts
        
    Returns:
        dict: Dictionary với key là năm, value là số lượng bài đăng
    """
    try:
        
        # Khởi tạo dictionary để đếm theo năm
        year_count = defaultdict(int)
        
        # Chỉ đếm posts
        post_types = ['posts']

        total_posts = 0
        
        print("Dang phan tich posts...")
        
        for post_type in post_types:
            posts = data.get(post_type, {}).get('data', [])
            print(f"{post_type.upper()}: {len(posts)} bai viet")
            total_posts += len(posts)
            
            for post in posts:
                # Lấy thời gian tạo
                created_time = post.get('created_time')
                if not created_time:
                    continue
                    
                # Chuyển đổi thời gian thành datetime và chuyển về múi giờ Việt Nam (+7)
                # Xử lý định dạng thời gian từ Facebook API
                if created_time.endswith('+0000'):
                    # Thay thế +0000 bằng +00:00 để Python hiểu
                    created_time = created_time.replace('+0000', '+00:00')
                elif created_time.endswith('Z'):
                    # Thay thế Z bằng +00:00
                    created_time = created_time.replace('Z', '+00:00')
                
                # Parse thời gian UTC
                dt_utc = datetime.fromisoformat(created_time)
                
                # Chuyển đổi từ UTC sang múi giờ Việt Nam (UTC+7)
                vietnam_tz = timezone(timedelta(hours=7))
                dt_vn = dt_utc.astimezone(vietnam_tz)
                year = dt_vn.year
                
                # Debug: hiển thị thời gian UTC và VN
                print(f"🕐 UTC: {dt_utc.strftime('%Y-%m-%d %H:%M:%S')} -> VN: {dt_vn.strftime('%Y-%m-%d %H:%M:%S')} -> Năm: {year}")
                
                # Lấy loại attachment
                attachments = post.get('attachments', {}).get('data', [])
                
                # Kiểm tra nếu có attachment và loại trừ profile_media, cover_photo
                if attachments:
                    attachment_type = attachments[0].get('type', '')
                    
                    # Loại trừ profile_media và cover_photo
                    if attachment_type not in ['profile_media', 'cover_photo']:
                        year_count[year] += 1
                        print(f"BAO GOM: {year} (VN): {post_type} - {attachment_type} - {created_time}")
                    else:
                        print(f"LOAI TRU: {year} (VN): {post_type} - {attachment_type} (loai tru) - {created_time}")
                else:
                    # Nếu không có attachment, vẫn đếm
                    year_count[year] += 1
                    print(f"BAO GOM: {year} (VN): {post_type} - no_attachment - {created_time}")
        
        print(f"Tong so bai viet: {total_posts}")
        
        # Sắp xếp theo năm
        result = dict(sorted(year_count.items()))
        
        return result
        
    except Exception as e:
        print(f"LOI: {str(e)}")
        return {}

def print_summary(year_count):
    """
    In ra tóm tắt kết quả
    
    Args:
        year_count (dict): Dictionary với key là năm, value là số lượng
    """
    if not year_count:
        print("Khong co du lieu de hien thi")
        return {}
    
    print("\n" + "="*50)
    print("TOM TAT SO LUONG BAI DANG THEO NAM")
    print("="*50)
    
    total_posts = 0
    for year, count in year_count.items():
        print(f"{year}: {count} bai dang")
        total_posts += count
    
    print("-"*50)
    print(f"Tong cong: {total_posts} bai dang")
    print(f"Trung binh: {total_posts/len(year_count):.1f} bai/nam")
    
    return year_count

def get_posts_count_json(data):
    """
    Trả về kết quả đếm bài đăng theo năm dạng JSON với string values
    
    Args:
        data (dict): JSON data chứa posts
        
    Returns:
        dict: Dictionary với key là năm, value là string số lượng bài đăng
    """
    year_count = count_posts_by_year(data)
    
    # Chuyển đổi số thành string
    result = {}
    for year, count in year_count.items():
        result[str(year)] = str(count)
    
    return result

# Ví dụ sử dụng
if __name__ == "__main__":
    # Đường dẫn file JSON
    filepath = "posts_2020_2025_100013681742807.json"
    
    try:
        # Đọc file JSON
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Đếm bài đăng theo năm
        year_count = count_posts_by_year(data)
        
        # In kết quả
        result = print_summary(year_count)
        
        # Xuất kết quả dạng JSON
        print("\n" + "="*50)
        print("KET QUA DANG JSON:")
        print("="*50)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        
    except FileNotFoundError:
        print(f"Khong tim thay file: {filepath}")
    except Exception as e:
        print(f"LOI: {str(e)}")
