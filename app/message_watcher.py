from __future__ import annotations

from collections import deque

from PIL import Image, ImageDraw, ImageOps

from .schemas import ChangeEvent


CHAT_BOX = (480, 78, 1080, 616)
INCOMING_BOX = (480, 78, 800, 630)


class MessageWatcher:
    def __init__(self) -> None:
        self.last_hash: str | None = None
        self.last_incoming_hash: str | None = None
        self.recent_hashes: deque[str] = deque(maxlen=8)
        self.recent_incoming_hashes: deque[str] = deque(maxlen=8)
        self.initialized = False

    def inspect(self, screenshot_path: str) -> ChangeEvent | None:
        image = Image.open(screenshot_path).convert("RGB")
        chat_hash = _dhash(_erase_outgoing_green(image.crop(CHAT_BOX)))
        incoming_hash = _dhash(_erase_outgoing_green(image.crop(INCOMING_BOX)))
        if not self.initialized:
            self.initialized = True
            self.last_hash = chat_hash
            self.last_incoming_hash = incoming_hash
            self.recent_hashes.append(chat_hash)
            self.recent_incoming_hashes.append(incoming_hash)
            return None

        if incoming_hash == self.last_incoming_hash or incoming_hash in self.recent_incoming_hashes:
            self.last_hash = chat_hash
            self.recent_hashes.append(chat_hash)
            return None

        has_image, center = _find_latest_image_candidate(image)
        self.last_hash = chat_hash
        self.last_incoming_hash = incoming_hash
        self.recent_hashes.append(chat_hash)
        self.recent_incoming_hashes.append(incoming_hash)
        return ChangeEvent(
            screenshot_path=screenshot_path,
            chat_hash=chat_hash,
            has_image_candidate=has_image,
            image_center=center,
        )

    def mark_processed(self, screenshot_path: str) -> None:
        try:
            image = Image.open(screenshot_path).convert("RGB")
            chat_hash = _dhash(_erase_outgoing_green(image.crop(CHAT_BOX)))
            incoming_hash = _dhash(_erase_outgoing_green(image.crop(INCOMING_BOX)))
            self.last_hash = chat_hash
            self.last_incoming_hash = incoming_hash
            self.recent_hashes.append(chat_hash)
            self.recent_incoming_hashes.append(incoming_hash)
        except Exception:
            pass


def _dhash(image: Image.Image, size: int = 16) -> str:
    gray = ImageOps.grayscale(image).resize((size + 1, size), Image.Resampling.LANCZOS)
    pixels = list(gray.getdata())
    bits: list[str] = []
    for y in range(size):
        row = pixels[y * (size + 1) : (y + 1) * (size + 1)]
        for x in range(size):
            bits.append("1" if row[x] > row[x + 1] else "0")
    value = int("".join(bits), 2)
    return f"{value:0{size * size // 4}x}"


def _erase_outgoing_green(image: Image.Image) -> Image.Image:
    crop = image.copy().convert("RGB")
    w, h = crop.size
    pixels = crop.load()
    green = [[False] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            r, g, b = pixels[x, y]
            if g > 160 and r < 190 and b < 180 and g - r > 25:
                green[y][x] = True

    seen = [[False] * w for _ in range(h)]
    draw = ImageDraw.Draw(crop)
    for sy in range(h):
        for sx in range(w):
            if not green[sy][sx] or seen[sy][sx]:
                continue
            q = [(sx, sy)]
            seen[sy][sx] = True
            min_x = max_x = sx
            min_y = max_y = sy
            area = 0
            while q:
                x, y = q.pop()
                area += 1
                min_x, max_x = min(min_x, x), max(max_x, x)
                min_y, max_y = min(min_y, y), max(max_y, y)
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and green[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        q.append((nx, ny))
            if area > 80:
                draw.rectangle(
                    (
                        max(0, min_x - 8),
                        max(0, min_y - 8),
                        min(w - 1, max_x + 8),
                        min(h - 1, max_y + 8),
                    ),
                    fill=(245, 245, 245),
                )
    return crop


def _find_latest_image_candidate(image: Image.Image) -> tuple[bool, tuple[int, int] | None]:
    crop = _erase_outgoing_green(image.crop(INCOMING_BOX)).resize((192, 331), Image.Resampling.BILINEAR)
    w, h = crop.size
    pixels = crop.load()
    mask = [[False] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            r, g, b = pixels[x, y]
            near_white = r > 232 and g > 232 and b > 232
            near_panel = abs(r - g) < 6 and abs(g - b) < 6 and 218 <= r <= 248
            green_bubble = g > 160 and r < 190 and b < 180 and g - r > 25
            if not near_white and not near_panel and not green_bubble:
                mask[y][x] = True

    seen = [[False] * w for _ in range(h)]
    components: list[tuple[int, int, int, int, int]] = []
    for sy in range(h):
        for sx in range(w):
            if not mask[sy][sx] or seen[sy][sx]:
                continue
            q = [(sx, sy)]
            seen[sy][sx] = True
            min_x = max_x = sx
            min_y = max_y = sy
            area = 0
            while q:
                x, y = q.pop()
                area += 1
                min_x, max_x = min(min_x, x), max(max_x, x)
                min_y, max_y = min(min_y, y), max(max_y, y)
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and mask[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        q.append((nx, ny))
            bw, bh = max_x - min_x + 1, max_y - min_y + 1
            if area > 900 and bw > 35 and bh > 35:
                components.append((area, min_x, min_y, max_x, max_y))

    if not components:
        return False, None
    _, min_x, min_y, max_x, max_y = sorted(components, key=lambda c: (c[4], c[0]), reverse=True)[0]
    scale_x = (INCOMING_BOX[2] - INCOMING_BOX[0]) / w
    scale_y = (INCOMING_BOX[3] - INCOMING_BOX[1]) / h
    center = (
        int(INCOMING_BOX[0] + ((min_x + max_x) / 2) * scale_x),
        int(INCOMING_BOX[1] + ((min_y + max_y) / 2) * scale_y),
    )
    return True, center
