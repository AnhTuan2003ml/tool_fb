#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import requests
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Union

def get_base_path():
    """Lấy đường dẫn cơ sở cho _internal files, hỗ trợ cả khi chạy script và khi build với PyInstaller"""
    if hasattr(sys, '_MEIPASS'):
        # Khi build với PyInstaller, sys._MEIPASS là thư mục tạm chứa files
        # Files được copy ra ngoài _internal theo cấu trúc trong main.spec
        return sys._MEIPASS
    else:
        # Khi chạy script, dùng thư mục chứa main.py
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def get_internal_path(*sub_paths):
    """Lấy đường dẫn đến internal file/folder"""
    base_path = get_base_path()
    
    # Khi chạy script, luôn thêm _internal
    # Khi build, files đã được copy ra ngoài _internal theo main.spec
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(base_path, *sub_paths)
    else:
        return os.path.join(base_path, '_internal', *sub_paths)

def get_user_posts(
    access_token: str,
    user_id: str,
    cookies_dict: Dict,
    since_year: Optional[int] = None,
    until_year: Optional[int] = None,
) -> Optional[Dict]:
    """
    Lấy data từ Facebook API và lưu vào file JSON
    Sử dụng cả access_token và cookies để tăng khả năng thành công
    
    Args:
        access_token (str): Facebook access token
        user_id (str): ID của user cần lấy bài viết
        cookies_dict (Dict): Cookies dạng dictionary từ trình duyệt
        since_year (Optional[int]): Lấy bài đăng từ năm này trở đi (VD: 2020)
        until_year (Optional[int]): Lấy bài đăng đến năm này (VD: 2023)
    
    Returns:
        Optional[Dict]: Data từ Facebook API hoặc None nếu lỗi
    """
    
    print(f"Bat dau lay bai viet cho user ID: {user_id}")
    
    # Tạo thư mục temp nếu chưa có
    temp_dir = get_internal_path('temp')
    if not os.path.exists(temp_dir):
        os.makedirs(temp_dir)
    
    output_file = os.path.join(temp_dir, f"posts_{since_year}_{until_year}_{user_id}.json")
    
    # Kiểm tra cookies
    if not isinstance(cookies_dict, dict):
        print("Loi: cookies_dict phai la dictionary")
        return None
    
    print(f"Da load {len(cookies_dict)} cookies")
    
    # Xử lý tham số thời gian
    if since_year:
        print(f"Lay bai dang tu nam: {since_year}")
    if until_year:
        print(f"Lay bai dang den nam: {until_year}")
    
    # Tạo Cookie header từ cookies_dict
    cookie_header = '; '.join([f"{name}={value}" for name, value in cookies_dict.items()])
    
    # Headers với cookies để mô phỏng trình duyệt thật
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.6381.20 Safari/537.36',
        'Accept': 'application/json',
        'Accept-Language': 'en-US,en;q=0.9',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
        'Referer': 'https://www.facebook.com/',
        'Origin': 'https://www.facebook.com',
        'Cookie': cookie_header  # Thêm cookies vào header
    }
    
    # Tạo session với cookies
    session = requests.Session()
    session.cookies.update(cookies_dict)
    
    # URL để lấy posts
    base_url = f"https://graph.facebook.com/v24.0/{user_id}/posts"
    params = {
        'access_token': access_token,
        'limit': 100,
        'fields': 'created_time,attachments{type},privacy'
    }
    
    # Chỉ lấy posts
    all_data = {
        'posts': {'data': []}
    }
    
    # Dictionary để lưu next_url cho posts
    next_urls = {
        'posts': None
    }
    
    page_count = 0
    should_stop = False
    post_types = ['posts']
    
    print(f"Bat dau lay du lieu...")
    
    # Lấy dữ liệu cho posts
    for post_type in post_types:
        print(f"\n🔄 Đang lấy dữ liệu cho {post_type.upper()}...")
        
        # Sử dụng base_url và params đã định nghĩa
        type_url = base_url
        type_params = params
        
        page_count = 0
        type_should_stop = False
        
        while True:
            page_count += 1
            print(f"  📄 Trang {page_count} của {post_type}...")
            
            if next_urls[post_type]:
                # Sử dụng URL từ pagination
                response = session.get(next_urls[post_type], headers=headers)
            else:
                # Request đầu tiên
                response = session.get(type_url, params=type_params, headers=headers)
            
            print(f"  Status: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                posts_data = data.get('data', [])
                
                if not posts_data:
                    print(f"  📭 Không có dữ liệu {post_type} trong trang này")
                    break
                
                print(f"  📊 {post_type.upper()}: {len(posts_data)} bài viết")
                
                # Kiểm tra từng bài đăng trong loại này
                for post in posts_data:
                    created_time = post.get('created_time', '')
                    if created_time:
                        try:
                            # Parse thời gian tạo bài đăng và chuyển về múi giờ Việt Nam (+7)
                            # Format: "2025-01-26T04:06:46+0000" 
                            post_date_utc = datetime.strptime(created_time, '%Y-%m-%dT%H:%M:%S%z')
                            
                            # Chuyển đổi từ UTC sang múi giờ Việt Nam (UTC+7)
                            vietnam_tz = timezone(timedelta(hours=7))
                            post_date_vn = post_date_utc.astimezone(vietnam_tz)
                            post_year = post_date_vn.year
                            
                            print(f"  🕐 UTC: {post_date_utc.strftime('%Y-%m-%d %H:%M:%S')} -> VN: {post_date_vn.strftime('%Y-%m-%d %H:%M:%S')}")
                            
                            # Kiểm tra xem bài đăng có trong khoảng thời gian yêu cầu không
                            include_post = True
                            
                            # Kiểm tra since_year: bài đăng phải >= since_year (theo giờ VN)
                            if since_year and post_year < since_year:
                                include_post = False
                                print(f"  ❌ Bỏ qua {post_type} năm {post_year} < {since_year} (VN time)")
                                
                                # Nếu bài đăng quá cũ, dừng lấy dữ liệu (vì posts được sắp xếp từ mới đến cũ)
                                print(f"  🛑 Gặp bài đăng năm {post_year} < {since_year}, dừng lấy dữ liệu {post_type}")
                                type_should_stop = True
                                break
                            
                            # Kiểm tra until_year: bài đăng phải <= until_year (theo giờ VN)
                            if until_year and post_year > until_year:
                                include_post = False
                                print(f"  ❌ Bỏ qua {post_type} năm {post_year} > {until_year} (VN time)")
                                
                                # Nếu bài đăng quá mới, dừng lấy dữ liệu (vì posts được sắp xếp từ mới đến cũ)
                                print(f"  🛑 Gặp bài đăng năm {post_year} > {until_year}, dừng lấy dữ liệu {post_type}")
                                type_should_stop = True
                                break
                            
                            if include_post:
                                # Lưu toàn bộ post object (bao gồm attachments nếu có)
                                all_data[post_type]['data'].append(post)
                                print(f"  ✅ Giữ lại {post_type} năm {post_year} (VN time)")
                            else:
                                print(f"  ❌ Bỏ qua {post_type} năm {post_year} (VN time)")
                                
                        except ValueError as e:
                            print(f"  Khong the parse thoi gian: {created_time} - {e}")
                            # Nếu không parse được, giữ lại bài đăng
                            all_data[post_type]['data'].append(post)
                    else:
                        # Nếu không có thời gian, giữ lại bài đăng
                        all_data[post_type]['data'].append(post)
                
                if type_should_stop:
                    break
                    
                print(f"  📊 Tổng cộng lấy được {len(all_data[post_type]['data'])} bài đăng {post_type}")
                
                # Kiểm tra pagination cho loại này
                paging = data.get('paging', {})
                next_urls[post_type] = paging.get('next')
                
                if not next_urls[post_type]:
                    print(f"  ✅ Đã lấy hết tất cả bài đăng {post_type}")
                    break
                    
            else:
                print(f"  ❌ Lỗi: {response.status_code}")
                print(f"  Response: {response.text}")
                
                # Kiểm tra nếu là lỗi locked profile
                if response.status_code == 400:
                    try:
                        error_data = response.json()
                        error_msg = error_data.get('error', {}).get('message', '')
                        if "does not exist" in error_msg or "missing permissions" in error_msg or "cannot be loaded" in error_msg:
                            print(f"Profile {user_id} co the la locked profile")
                            return "locked_profile"
                    except:
                        pass
                
                break
    
    # Kiểm tra xem có dữ liệu nào không
    total_posts = sum(len(all_data[pt]['data']) for pt in post_types)
    
    if total_posts > 0:
        # Tạo cấu trúc dữ liệu giống như API trả về với tất cả loại posts
        result_data = all_data.copy()
        
        # Thêm thông tin paging nếu có
        if next_urls['posts']:
            result_data['posts']['paging'] = {'next': next_urls['posts']}
        
        print(f"📊 Tổng cộng lấy được {total_posts} bài đăng posts:")
        count = len(all_data['posts']['data'])
        if count > 0:
            print(f"  - POSTS: {count} bài")
        
        # Lưu data vào file JSON trong thư mục temp
        if output_file is None:
            # Tạo thư mục temp nếu chưa có
            os.makedirs(get_internal_path('temp'), exist_ok=True)
            output_file = get_internal_path('temp', f"user_{user_id}_posts.json")
        
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(result_data, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Đã lưu data vào file: {output_file}")
        return result_data
    else:
        print("Khong lay duoc bai dang nao")
        return None