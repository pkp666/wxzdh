from __future__ import annotations

import threading
import time
import traceback
from dataclasses import asdict
from typing import Callable

from PIL import Image, ImageGrab

from . import config, db
from .message_watcher import MessageWatcher
from .schemas import RuntimeState


class GuiWorker:
    def __init__(self, on_change: Callable[[int, object], None]) -> None:
        self.on_change = on_change
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.watcher = MessageWatcher()
        self.hwnd: int | None = None
        self.suppress_until = 0.0

    def start(self) -> bool:
        if self.thread and self.thread.is_alive():
            return False
        self.watcher = MessageWatcher()
        self.suppress_until = time.time() + 3.0
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run, name="wxzdh-gui-worker", daemon=True)
        self.thread.start()
        return True

    def stop(self) -> None:
        self.stop_event.set()

    def is_alive(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def suppress_events(self, seconds: float) -> None:
        self.suppress_until = max(self.suppress_until, time.time() + seconds)

    def _run(self) -> None:
        opened_chat = False
        while not self.stop_event.is_set():
            try:
                window = normalize_wechat_window(self.hwnd)
                self.hwnd = window["hwnd"]
                if not opened_chat:
                    open_chat(self.hwnd, config.TARGET_CHAT)
                    opened_chat = True
                    window = normalize_wechat_window(self.hwnd)

                screenshot = capture_window(self.hwnd)
                state = RuntimeState(
                    status="running",
                    target_chat=config.TARGET_CHAT,
                    hwnd=self.hwnd,
                    rect=list(window["rect"]),
                    latest_screenshot=screenshot,
                    worker_alive=True,
                )
                db.save_runtime_state(state.to_dict())
                if time.time() < self.suppress_until:
                    self.watcher.mark_processed(screenshot)
                    time.sleep(config.HEARTBEAT_SECONDS)
                    continue
                event = self.watcher.inspect(screenshot)
                if event:
                    db.add_event("wechat_change", asdict(event))
                    self.on_change(self.hwnd, event)
                    fresh_screenshot = capture_window(self.hwnd)
                    self.watcher.mark_processed(fresh_screenshot)
            except Exception as exc:  # noqa: BLE001 - background worker must report and keep retrying.
                opened_chat = False
                self.hwnd = None
                db.save_runtime_state(
                    RuntimeState(
                        status="error",
                        target_chat=config.TARGET_CHAT,
                        hwnd=self.hwnd,
                        latest_screenshot=str(config.LATEST_SCREENSHOT) if config.LATEST_SCREENSHOT.exists() else None,
                        worker_alive=True,
                        last_error=f"{exc}\n{traceback.format_exc()}",
                    ).to_dict()
                )
                time.sleep(2.0)
            time.sleep(config.HEARTBEAT_SECONDS)

        db.save_runtime_state(
            RuntimeState(
                status="stopped",
                target_chat=config.TARGET_CHAT,
                hwnd=self.hwnd,
                latest_screenshot=str(config.LATEST_SCREENSHOT) if config.LATEST_SCREENSHOT.exists() else None,
                worker_alive=False,
            ).to_dict()
        )


def find_wechat_window() -> int:
    import win32gui

    candidates: list[tuple[int, int]] = []

    def enum_handler(hwnd: int, _: object) -> None:
        if not is_wechat_main_window(hwnd):
            return
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        width, height = right - left, bottom - top
        title = win32gui.GetWindowText(hwnd)
        class_name = win32gui.GetClassName(hwnd)
        score = width * height // 100000
        if title == "微信":
            score += 100
        elif title == "Weixin":
            score += 80
        if class_name == "Qt51514QWindowIcon":
            score += 50
        candidates.append((score, hwnd))

    win32gui.EnumWindows(enum_handler, None)
    if not candidates:
        raise RuntimeError("未找到已登录并可见的 Windows 微信主窗口。请先打开你已登录的微信聊天主窗口。")
    return sorted(candidates, reverse=True)[0][1]


def is_wechat_main_window(hwnd: int | None) -> bool:
    import win32gui

    if not hwnd or not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd):
        return False
    if win32gui.IsIconic(hwnd):
        return False
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width, height = right - left, bottom - top
    if left <= -30000 or top <= -30000:
        return False
    if width < 500 or height < 500:
        return False
    process_name = _process_name_for_hwnd(hwnd)
    if process_name not in {"weixin.exe", "wechat.exe"}:
        return False
    title = win32gui.GetWindowText(hwnd)
    class_name = win32gui.GetClassName(hwnd)
    return title in {"微信", "Weixin"} and class_name.startswith("Qt") and "QWindowIcon" in class_name


def _process_name_for_hwnd(hwnd: int) -> str:
    try:
        import psutil
        import win32process

        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        return psutil.Process(pid).name().lower()
    except Exception:
        return ""


def normalize_wechat_window(hwnd: int | None = None) -> dict:
    import win32con
    import win32gui

    if not is_wechat_main_window(hwnd):
        hwnd = find_wechat_window()
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    else:
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
    time.sleep(0.1)
    win32gui.SetWindowPos(
        hwnd,
        win32con.HWND_TOPMOST if config.KEEP_WINDOW_TOPMOST else win32con.HWND_NOTOPMOST,
        config.WINDOW_LEFT,
        config.WINDOW_TOP,
        config.WINDOW_WIDTH,
        config.WINDOW_HEIGHT,
        win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE,
    )
    rect = tuple(int(value) for value in win32gui.GetWindowRect(hwnd))
    return {"hwnd": hwnd, "rect": rect}


def open_chat(hwnd: int, chat_name: str) -> None:
    import pyautogui
    import pyperclip
    import win32gui

    activate_window(hwnd)
    left, top, _, _ = win32gui.GetWindowRect(hwnd)
    pyperclip.copy(chat_name)
    pyautogui.click(left + 105, top + 55)
    time.sleep(0.15)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.35)
    pyautogui.press("enter")
    time.sleep(0.8)


def activate_window(hwnd: int) -> None:
    import win32con
    import win32gui

    if not is_wechat_main_window(hwnd):
        raise RuntimeError(f"当前句柄不是微信主窗口: {hwnd}")
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    time.sleep(0.1)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass


def release_window_topmost(hwnd: int | None = None) -> None:
    import win32con
    import win32gui

    if not is_wechat_main_window(hwnd):
        hwnd = find_wechat_window()
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    win32gui.SetWindowPos(
        hwnd,
        win32con.HWND_NOTOPMOST,
        left,
        top,
        right - left,
        bottom - top,
        win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW,
    )


def capture_window(hwnd: int) -> str:
    import win32gui

    if not is_wechat_main_window(hwnd):
        raise RuntimeError(f"当前句柄不是微信主窗口，拒绝截图: {hwnd}")
    try:
        image = _capture_window_pixels(hwnd)
    except Exception:
        rect = win32gui.GetWindowRect(hwnd)
        activate_window(hwnd)
        time.sleep(0.2)
        image = ImageGrab.grab(bbox=rect)
    config.ensure_dirs()
    image.save(config.LATEST_SCREENSHOT)
    return str(config.LATEST_SCREENSHOT)


def _capture_window_pixels(hwnd: int) -> Image.Image:
    from ctypes import windll

    import win32gui
    import win32ui

    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width, height = right - left, bottom - top
    hwnd_dc = win32gui.GetWindowDC(hwnd)
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    save_dc = mfc_dc.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
    save_dc.SelectObject(bitmap)
    try:
        result = windll.user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), 2)
        if result != 1:
            raise RuntimeError("PrintWindow returned empty result")
        info = bitmap.GetInfo()
        raw = bitmap.GetBitmapBits(True)
        return Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]), raw, "raw", "BGRX", 0, 1).copy()
    finally:
        win32gui.DeleteObject(bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)
