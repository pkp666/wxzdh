from __future__ import annotations

import os
from pathlib import Path


ROOT_DIR = Path(os.environ.get("WXZDH_ROOT", Path(__file__).resolve().parents[1])).resolve()
APP_DIR = ROOT_DIR / "app"
DATA_DIR = ROOT_DIR / "data"
OLD_DIR = DATA_DIR / "image" / "old"
NEW_DIR = DATA_DIR / "image" / "new"
RUNTIME_DIR = DATA_DIR / "runtime"
DB_PATH = DATA_DIR / "wxzdh.db"

TARGET_CHAT = os.environ.get("WXZDH_TARGET_CHAT", "target-chat")
WINDOW_LEFT = 0
WINDOW_TOP = 0
WINDOW_WIDTH = 1100
WINDOW_HEIGHT = 850
WINDOW_RECT = [WINDOW_LEFT, WINDOW_TOP, WINDOW_WIDTH, WINDOW_HEIGHT]
HEARTBEAT_SECONDS = 3.0
KEEP_WINDOW_TOPMOST = False

YUNWU_BASE_URL = os.environ.get("WXZDH_LLM_BASE_URL", "https://yunwu.ai/v1")
YUNWU_MODEL = os.environ.get("WXZDH_LLM_MODEL", "gpt-5.5")
YUNWU_API_KEY = os.environ.get("WXZDH_LLM_API_KEY", "")

GPT2_IMAGE_BASE_URL = os.environ.get("WXZDH_GPT2_IMAGE_BASE_URL", "http://127.0.0.1:7865")
GPT2_IMAGE_ACCOUNT_ID = os.environ.get("WXZDH_GPT2_IMAGE_ACCOUNT_ID", "")
GPT2_DEFAULT_RATIO = os.environ.get("WXZDH_GPT2_DEFAULT_RATIO", "1:1")
GPT2_TIMEOUT_SECONDS = int(os.environ.get("WXZDH_GPT2_TIMEOUT_SECONDS", "600"))

LATEST_SCREENSHOT = RUNTIME_DIR / "wechat_latest.png"
BRAIN_INPUT_JSON = RUNTIME_DIR / "brain_input.json"
BRAIN_OUTPUT_JSON = RUNTIME_DIR / "brain_output.json"
STATE_JSON = RUNTIME_DIR / "state.json"
RAW_LLM_RESPONSE = RUNTIME_DIR / "llm_raw_response.txt"
LOG_FILE = RUNTIME_DIR / "wxzdh.log"


def ensure_dirs() -> None:
    for path in (OLD_DIR, NEW_DIR, RUNTIME_DIR):
        path.mkdir(parents=True, exist_ok=True)
