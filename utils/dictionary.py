#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module xử lý từ điển thay thế từ trong comment
"""

import os
import random
import re


def get_base_path():
    """Lấy đường dẫn cơ sở cho internal files, hỗ trợ cả khi chạy script và khi build với PyInstaller"""
    if hasattr(__import__('sys'), '_MEIPASS'):
        # Khi build với PyInstaller, sys._MEIPASS là thư mục tạm chứa files
        return __import__('sys')._MEIPASS
    else:
        # Khi chạy script, dùng thư mục gốc chứa main.py (đi lên 2 cấp từ utils/)
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_internal_path(*args):
    """Lấy đường dẫn cho internal files, tương thích với cả development và build"""
    base = get_base_path()
    if hasattr(__import__('sys'), '_MEIPASS'):
        # Trong build, cấu trúc là build_dir/config/... (không có _internal)
        return os.path.join(base, *args)
    else:
        # Trong development, cấu trúc là base/_internal/config/...
        return os.path.join(base, "_internal", *args)


DICTIONARY_FILE = get_internal_path("config", "diction.txt")


def load_dictionary(file_path=None):
    """
    Load từ điển từ file
    
    Args:
        file_path: Đường dẫn file từ điển (mặc định: _internal/config/diction.txt)
    
    Returns:
        Dict: Từ điển với format {từ_gốc: [các_từ_thay_thế]}
    """
    if file_path is None:
        file_path = DICTIONARY_FILE
    
    dictionary = {}
    
    # Tạo thư mục nếu chưa có
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    # Tạo file nếu chưa có
    if not os.path.exists(file_path):
        with open(file_path, 'w', encoding='utf-8') as f:
            pass  # Tạo file rỗng
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                
                # Format: "Từ gốc = từ thay thế 1 / từ thay thế 2 / ..."
                if '=' in line:
                    parts = line.split('=', 1)
                    if len(parts) == 2:
                        original = parts[0].strip()
                        replacements = parts[1].strip()
                        
                        # Phân tách các từ thay thế bằng "/"
                        replacement_list = [r.strip() for r in replacements.split('/') if r.strip()]
                        
                        if original and replacement_list:
                            dictionary[original] = replacement_list
    except Exception as e:
        print(f"⚠️ Lỗi khi load từ điển: {e}")
    
    return dictionary


def save_dictionary(dictionary, file_path=None):
    """
    Lưu từ điển vào file
    
    Args:
        dictionary: Dict với format {từ_gốc: [các_từ_thay_thế]}
        file_path: Đường dẫn file từ điển (mặc định: _internal/config/diction.txt)
    """
    if file_path is None:
        file_path = DICTIONARY_FILE
    
    # Tạo thư mục nếu chưa có
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            for original, replacements in sorted(dictionary.items()):
                # Format: "Từ gốc = từ thay thế 1 / từ thay thế 2 / ..."
                replacement_str = ' / '.join(replacements)
                f.write(f"{original} = {replacement_str}\n")
        return True
    except Exception as e:
        print(f"⚠️ Lỗi khi lưu từ điển: {e}")
        return False


def apply_dictionary(text, dictionary=None):
    """
    Áp dụng từ điển để thay thế các từ trong text
    
    Args:
        text: Text cần thay thế
        dictionary: Từ điển (nếu None thì load từ file)
    
    Returns:
        str: Text đã được thay thế
    """
    if not text:
        return text
    
    if dictionary is None:
        dictionary = load_dictionary()
    
    if not dictionary:
        return text
    
    result = text
    
    # Sắp xếp các từ theo độ dài giảm dần để thay thế từ dài trước
    # (tránh trường hợp "Cảm ơn nhiều" bị thay thế bởi "Cảm ơn" trước)
    sorted_keys = sorted(dictionary.keys(), key=len, reverse=True)
    
    for original in sorted_keys:
        replacements = dictionary.get(original)
        if not replacements:
            continue
        
        # Chọn ngẫu nhiên một từ thay thế
        replacement = random.choice(replacements)
        
        # Thay thế tất cả các lần xuất hiện (case-insensitive)
        # Sử dụng regex để thay thế toàn bộ từ (word boundary)
        pattern = re.compile(re.escape(original), re.IGNORECASE)
        result = pattern.sub(replacement, result)
    
    return result


def get_dictionary_text(file_path=None):
    """
    Lấy nội dung file từ điển dưới dạng text
    
    Args:
        file_path: Đường dẫn file từ điển (mặc định: _internal/config/diction.txt)
    
    Returns:
        str: Nội dung file
    """
    if file_path is None:
        file_path = DICTIONARY_FILE
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            return content
    except Exception as e:
        print(f"⚠️ Lỗi khi đọc file từ điển: {e}")
        return ""


def save_dictionary_text(text, file_path=None):
    """
    Lưu nội dung text vào file từ điển
    
    Args:
        text: Nội dung text cần lưu
        file_path: Đường dẫn file từ điển (mặc định: _internal/config/diction.txt)
    
    Returns:
        bool: True nếu thành công, False nếu thất bại
    """
    if file_path is None:
        file_path = DICTIONARY_FILE
    
    # Tạo thư mục nếu chưa có
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(text)
        return True
    except Exception as e:
        print(f"⚠️ Lỗi khi lưu file từ điển: {e}")
        return False

