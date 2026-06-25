from __future__ import annotations

import io
import time
from pathlib import Path

from PIL import Image


def send_text(hwnd: int, text: str) -> None:
    import pyautogui
    import pyperclip
    import win32gui

    _activate_window(hwnd)
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    pyperclip.copy(text)
    pyautogui.click(right - 330, bottom - 95)
    time.sleep(0.15)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyautogui.click(right - 54, bottom - 35)
    time.sleep(0.5)


def send_image(hwnd: int, image_path: str | Path) -> None:
    import pyautogui
    import win32clipboard
    import win32con  # noqa: F401 - importing registers clipboard constants in pywin32 environments.
    import win32gui

    image = Image.open(image_path).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, "BMP")
    dib = buffer.getvalue()[14:]
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32clipboard.CF_DIB, dib)
    finally:
        win32clipboard.CloseClipboard()

    _activate_window(hwnd)
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    pyautogui.click(right - 330, bottom - 95)
    time.sleep(0.2)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(1.0)
    pyautogui.click(right - 54, bottom - 35)
    time.sleep(0.8)


def _activate_window(hwnd: int) -> None:
    import win32con
    import win32gui

    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    time.sleep(0.15)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
    time.sleep(0.15)
