# workers_cookies.py
# PyQt6 worker chỉ chuyên trách lấy cookies + hàm kill dự phòng

from __future__ import annotations
from PyQt6 import QtCore
from typing import Optional

class CookiesWorker(QtCore.QThread):
    """
    QThread chạy nền để mở trình duyệt, chờ đăng nhập Facebook và lấy cookies.
    Không tự đóng trình duyệt; việc đóng sẽ do UI gọi hàm utils hoặc kill dự phòng.
    """
    started_signal  = QtCore.pyqtSignal(str)    # thông báo ngắn khi bắt đầu
    log_signal      = QtCore.pyqtSignal(str)    # log chi tiết
    success_signal  = QtCore.pyqtSignal(list)   # danh sách cookies (có thể rỗng)
    error_signal    = QtCore.pyqtSignal(str)    # thông báo lỗi
    finished_signal = QtCore.pyqtSignal()       # luôn phát khi xong (thành/bại)

    def __init__(self, save_path: str, parent: Optional[QtCore.QObject] = None):
        super().__init__(parent)
        self._save_path = save_path
        self._stop_requested = False  # cờ dừng “mềm” (không ép kill)

    def request_stop(self):
        self._stop_requested = True

    def run(self):
        self.started_signal.emit("🧵 Worker bắt đầu.")
        try:
            # bạn đã có module này
            from utils.get_cookies import get_facebook_cookies
            self.log_signal.emit("🔎 Mở trình duyệt & chờ bạn đăng nhập Facebook...")
            cookies = get_facebook_cookies(auto_save=True, filename=self._save_path)
            if self._stop_requested:
                self.log_signal.emit("⏹ Đã nhận yêu cầu dừng sau khi lấy cookies.")
            self.success_signal.emit(cookies or [])
        except ImportError as e:
            error_msg = f"❌ Không thể import utils.get_cookies: {e}"
            self.log_signal.emit(error_msg)
            self.error_signal.emit(error_msg)
        except Exception as e:
            error_msg = f"❌ Lỗi không xác định: {e}"
            self.log_signal.emit(error_msg)
            self.error_signal.emit(error_msg)
        finally:
            self.finished_signal.emit()


def kill_automation_processes() -> bool:
    """
    Dự phòng: đóng chromedriver/edge driver + các phiên Chrome/Edge mở theo automation.
    Trả về True nếu đã cố gắng kill, False nếu không có psutil.
    """
    try:
        import psutil
    except Exception:
        return False

    targets_driver  = {"chromedriver.exe", "chromedriver", "msedgedriver.exe", "msedgedriver"}
    targets_browser = {"chrome.exe", "chrome", "msedge.exe", "msedge"}

    def safe_terminate(p):
        try:
            p.terminate(); p.wait(timeout=2)
        except Exception:
            try: p.kill()
            except Exception: pass

    # Kill driver trước
    for p in psutil.process_iter(["name", "cmdline"]):
        n = (p.info.get("name") or "").lower()
        if n in targets_driver:
            safe_terminate(p)

    # Kill browser automation (có cờ remote-debugging/webdriver)
    for p in psutil.process_iter(["name", "cmdline"]):
        n = (p.info.get("name") or "").lower()
        if n in targets_browser:
            cmd = " ".join(p.info.get("cmdline") or [])
            if ("--remote-debugging-port" in cmd) or ("--remote-debugging-pipe" in cmd) or ("webdriver" in cmd.lower()):
                safe_terminate(p)

    return True
