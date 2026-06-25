from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import httpx

from . import config


class ImageToolError(RuntimeError):
    pass


class ImageToolTimeout(ImageToolError):
    pass


def run_image_actions(brain_output: dict[str, Any]) -> list[str]:
    outputs: list[str] = []
    for action in brain_output.get("actions", []):
        if action.get("type") != "call_image_tool":
            continue
        tool = action.get("tool") or "image_edit_http"
        if tool != "image_edit_http":
            raise ImageToolError(f"未知图片工具: {tool}")
        outputs.append(call_gpt2_img2img(action))
    return outputs


def call_gpt2_img2img(action: dict[str, Any]) -> str:
    input_image = Path(action.get("input_image") or "")
    if not input_image.exists():
        raise ImageToolError(f"输入原图不存在: {input_image}")

    output_image = Path(action.get("output_image") or _default_output(input_image))
    output_image.parent.mkdir(parents=True, exist_ok=True)
    params = action.get("params") or {}
    prompt = (
        params.get("prompt")
        or params.get("edit_prompt")
        or _build_prompt_from_params(params)
        or "请根据用户要求编辑这张图片，保持人物身份、面部特征、构图和光照自然一致。"
    )
    ratio = params.get("ratio") or config.GPT2_DEFAULT_RATIO
    preferred_account = params.get("account_id") or config.GPT2_IMAGE_ACCOUNT_ID
    errors: list[str] = []
    data: Any | None = None
    for account_id in _candidate_accounts(preferred_account):
        payload = {
            "prompt": prompt,
            "ratio": ratio,
            "account_id": account_id,
            "ref_image_locals": [str(input_image)],
        }
        try:
            data = _post_img2img(payload)
            break
        except ImageToolTimeout as exc:
            errors.append(f"{account_id}: {exc}")
            break
        except Exception as exc:  # noqa: BLE001 - keep all account failures visible.
            errors.append(f"{account_id}: {exc}")
    if data is None:
        raise ImageToolError("GPT2 图片接口调用失败: " + " | ".join(errors))

    source_path = _first_existing_path(data)
    if source_path:
        shutil.copy2(source_path, output_image)
        return str(output_image)

    image_url = _first_url(data)
    if image_url:
        with httpx.Client(timeout=120) as client:
            r = client.get(image_url, follow_redirects=True)
            r.raise_for_status()
            output_image.write_bytes(r.content)
        return str(output_image)

    raise ImageToolError(f"GPT2 图片接口未返回可用图片: {data}")


def _post_img2img(payload: dict[str, Any]) -> Any:
    url = f"{config.GPT2_IMAGE_BASE_URL.rstrip('/')}/img2img"
    try:
        with httpx.Client(timeout=config.GPT2_TIMEOUT_SECONDS) as client:
            response = client.post(url, json=payload)
            if response.status_code >= 400:
                detail = response.text[:800]
                raise ImageToolError(f"HTTP {response.status_code}: {detail}")
            return response.json()
    except httpx.TimeoutException as exc:
        raise ImageToolTimeout(f"超过 {config.GPT2_TIMEOUT_SECONDS} 秒未返回") from exc


def _candidate_accounts(preferred_account: str) -> list[str]:
    candidates: list[str] = []
    health_accounts = _health_accounts()
    healthy_idle = [
        account["id"]
        for account in health_accounts
        if account.get("connected") and not account.get("busy") and account.get("id")
    ]
    for account_id in [preferred_account, *healthy_idle, "gpt1", "gpt2"]:
        if account_id and account_id not in candidates:
            candidates.append(account_id)
    busy = {
        account.get("id")
        for account in health_accounts
        if account.get("busy")
    }
    idle_candidates = [account_id for account_id in candidates if account_id not in busy]
    return idle_candidates or candidates


def _health_accounts() -> list[dict[str, Any]]:
    try:
        url = f"{config.GPT2_IMAGE_BASE_URL.rstrip('/')}/health"
        with httpx.Client(timeout=10) as client:
            data = client.get(url).json()
        accounts = data.get("accounts", {}).get("accounts", [])
        return accounts if isinstance(accounts, list) else []
    except Exception:
        return []


def _default_output(input_image: Path) -> Path:
    return config.NEW_DIR / f"{input_image.stem}_done.png"


def _build_prompt_from_params(params: dict[str, Any]) -> str:
    target = params.get("target")
    color = params.get("color")
    if target and color:
        return f"把图片中的{target}改成{color}，保持其他区域自然不变。"
    return ""


def _first_existing_path(data: Any) -> Path | None:
    candidates: list[str] = []
    if isinstance(data, dict):
        for key in ("local_path", "output_path", "path"):
            value = data.get(key)
            if isinstance(value, str):
                candidates.append(value)
        for key in ("local_paths", "output_paths", "paths"):
            value = data.get(key)
            if isinstance(value, list):
                candidates.extend(str(item) for item in value)
    for candidate in candidates:
        path = Path(candidate)
        if path.exists() and path.is_file():
            return path
    return None


def _first_url(data: Any) -> str | None:
    if not isinstance(data, dict):
        return None
    for key in ("url", "image_url"):
        value = data.get(key)
        if isinstance(value, str) and value.startswith("http"):
            return value
    for key in ("image_urls", "urls"):
        value = data.get(key)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, str) and item.startswith("http"):
                    return item
    return None
