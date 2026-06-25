from __future__ import annotations

import hashlib
import time
from pathlib import Path

from PIL import Image

from . import config
from .schemas import AcquiredImage


class OriginalImageAcquireError(RuntimeError):
    pass


def acquire_latest_image_by_gui(hwnd: int, image_center: tuple[int, int] | None) -> AcquiredImage:
    import pyautogui
    import pyperclip
    import win32gui

    _activate_window(hwnd)
    left, top, _, _ = win32gui.GetWindowRect(hwnd)
    center = image_center or (620, 360)
    click_x, click_y = left + center[0], top + center[1]
    target = _next_target_path()
    before = time.time()

    pyautogui.doubleClick(click_x, click_y)
    time.sleep(1.0)
    viewer_hwnd = _find_front_image_window(hwnd)

    pyautogui.hotkey("ctrl", "s")
    dialog_hwnd = _wait_for_save_dialog(timeout=5.0)
    if not dialog_hwnd:
        if viewer_hwnd:
            _close_window(viewer_hwnd)
        raise OriginalImageAcquireError("未检测到另存为窗口，已中止保存，避免把路径粘贴进微信。")

    _normalize_dialog(dialog_hwnd)
    pyperclip.copy(str(target))
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyautogui.press("enter")
    time.sleep(0.8)
    pyautogui.press("enter")

    stable_seen = 0
    last_size = -1
    for _ in range(40):
        if target.exists() and target.stat().st_mtime >= before:
            size = target.stat().st_size
            if size > 1024 and size == last_size:
                stable_seen += 1
            else:
                stable_seen = 0
            last_size = size
            if stable_seen >= 2:
                _close_window(dialog_hwnd)
                if viewer_hwnd:
                    _close_window(viewer_hwnd)
                return _describe_image(target)
        time.sleep(0.5)

    _close_window(dialog_hwnd)
    if viewer_hwnd:
        _close_window(viewer_hwnd)
    raise OriginalImageAcquireError(f"原图另存为失败: {target}")


def _next_target_path() -> Path:
    config.ensure_dirs()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    millis = int((time.time() % 1) * 1000)
    return config.OLD_DIR / f"wechat_{stamp}_{millis:03d}.png"


def _describe_image(path: Path) -> AcquiredImage:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    width = height = None
    try:
        with Image.open(path) as image:
            width, height = image.size
    except Exception:
        pass
    return AcquiredImage(
        original_path=str(path),
        sha256=digest,
        size=path.stat().st_size,
        width=width,
        height=height,
    )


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


def _wait_for_save_dialog(timeout: float) -> int | None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        hwnd = _find_save_dialog()
        if hwnd:
            return hwnd
        time.sleep(0.2)
    return None


def _find_save_dialog() -> int | None:
    import win32gui

    candidates: list[tuple[int, int]] = []

    def enum(hwnd: int, _: object) -> None:
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        cls = win32gui.GetClassName(hwnd)
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        width, height = right - left, bottom - top
        score = 0
        if title in {"另存为", "保存", "Save As", "Save"}:
            score += 100
        if cls == "#32770":
            score += 40
        if score and width > 300 and height > 200:
            candidates.append((score + width * height // 100000, hwnd))

    win32gui.EnumWindows(enum, None)
    return sorted(candidates, reverse=True)[0][1] if candidates else None


def _normalize_dialog(hwnd: int) -> None:
    import win32con
    import win32gui

    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    time.sleep(0.1)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
    win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 900, 650, win32con.SWP_SHOWWINDOW)
    time.sleep(0.2)


def _find_front_image_window(wechat_hwnd: int) -> int | None:
    import win32gui

    candidates: list[tuple[int, int]] = []

    def enum(hwnd: int, _: object) -> None:
        if hwnd == wechat_hwnd or not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        cls = win32gui.GetClassName(hwnd)
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        width, height = right - left, bottom - top
        if width > 300 and height > 300 and ("QWindow" in cls or title in {"图片查看", "Image", "Weixin"}):
            candidates.append((width * height, hwnd))

    win32gui.EnumWindows(enum, None)
    return sorted(candidates, reverse=True)[0][1] if candidates else None


def _close_window(hwnd: int) -> None:
    import win32con
    import win32gui

    if win32gui.IsWindow(hwnd):
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
