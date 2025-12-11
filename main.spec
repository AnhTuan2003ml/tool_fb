# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('_internal/UI/main.ui', 'UI'),
        ('_internal/driver/chromedriver.exe', 'driver'),
        ('_internal/data', 'data'),
        ('_internal/temp', 'temp'),
        ('_internal/logs', 'logs'),
        ('_internal/img_post', 'img_post'),
        ('_internal/config', 'config'),
    ],
    hiddenimports=[
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'PyQt6.QtWidgets',
        'PyQt6.uic',
        'selenium',
        'selenium.webdriver',
        'selenium.webdriver.chrome',
        'selenium.webdriver.chrome.service',
        'selenium.webdriver.common.by',
        'selenium.webdriver.support.ui',
        'selenium.webdriver.support.wait',
        'requests',
        'google.generativeai',
        'utils.parse_cookies',
        'utils.get_user_posts',
        'utils.dictionary',
        'utils.count_post',
        'utils.count_processor',
        'utils.gen_reactor_cmt',
        'utils.get_comment',
        'utils.get_cookies',
        'utils.get_friends',
        'utils.get_mess_list',
        'utils.get_reactor',
        'utils.get_token',
        'utils.id2username',
        'utils.post_cmt_and_reactor',
        'utils.use_cookies',
        'worker.token_worker',
        'worker.get_cookies',
        'worker.get_count_year',
        'worker.get_point',
        'worker.get_token',
        'worker.interaction',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='main',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,  # Hiển thị console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='logo.ico',  # Icon cho file exe
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='main',
)
