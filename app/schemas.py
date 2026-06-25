from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4


TaskStatus = Literal[
    "IDLE",
    "DETECTING",
    "ACQUIRING_ORIGINAL",
    "READY_FOR_BRAIN",
    "THINKING",
    "CALLING_IMAGE_TOOL",
    "READY_TO_SEND",
    "SENDING",
    "DONE",
    "FAILED",
    "NEED_ORIGINAL_IMAGE",
    "NEED_IMAGE_TOOL_CONFIG",
]


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


@dataclass
class RuntimeState:
    status: str = "stopped"
    target_chat: str = "septem"
    hwnd: int | None = None
    rect: list[int] | None = None
    latest_screenshot: str | None = None
    last_error: str = ""
    worker_alive: bool = False
    updated_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AcquiredImage:
    original_path: str
    sha256: str
    size: int
    width: int | None = None
    height: int | None = None
    source: str = "wechat_gui_save_as"
    derived_from_screenshot: bool = False

    def to_brain_asset(self) -> dict[str, Any]:
        return {
            "type": "image",
            "original_path": self.original_path,
            "sha256": self.sha256,
            "size": self.size,
            "width": self.width,
            "height": self.height,
            "source": self.source,
            "derived_from_screenshot": self.derived_from_screenshot,
        }


@dataclass
class ChangeEvent:
    screenshot_path: str
    chat_hash: str
    has_image_candidate: bool
    image_center: tuple[int, int] | None = None
    created_at: str = field(default_factory=now_iso)


@dataclass
class TaskRecord:
    task_id: str = field(default_factory=lambda: new_id("task"))
    status: TaskStatus = "IDLE"
    message_text: str = ""
    screenshot_path: str = ""
    original_image: AcquiredImage | None = None
    brain_input_path: str = ""
    brain_output_path: str = ""
    output_images: list[str] = field(default_factory=list)
    reply_text: str = ""
    error: str = ""
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


def normalize_path(path: str | Path) -> str:
    return str(Path(path)).replace("\\", "/")

