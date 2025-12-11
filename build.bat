@echo off
echo ========================================
echo Building Facebook Tool Application
echo ========================================
echo.

REM Kiểm tra PyInstaller đã cài chưa
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo [INFO] Installing PyInstaller...
    pip install pyinstaller
    echo.
)

REM Xóa thư mục build và dist cũ (nếu có)
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
REM Không xóa main.spec vì cần nó để build

echo [INFO] Building application...
echo.

REM Build với PyInstaller
pyinstaller main.spec

if errorlevel 1 (
    echo.
    echo [ERROR] Build failed!
    pause
    exit /b 1
)

echo.
echo [INFO] Copying logo.ico to _internal...
if exist logo.ico (
    if not exist dist\main\_internal mkdir dist\main\_internal
    copy /Y logo.ico dist\main\_internal\logo.ico >nul
    if errorlevel 1 (
        echo [WARNING] Failed to copy logo.ico
    ) else (
        echo [SUCCESS] logo.ico copied to dist\main\_internal\logo.ico
    )
) else (
    echo [WARNING] logo.ico not found in root directory
)

echo.
echo ========================================
echo Build completed successfully!
echo ========================================
echo Output folder: dist\main
echo.
echo You can now run the application from: dist\main\main.exe
echo.
pause

