from __future__ import annotations

import base64
import json
import mimetypes
import re
from pathlib import Path
from typing import Any

import httpx

from . import config


SYSTEM_PROMPT = f"""You are the brain of a WeChat image-processing customer-service agent.
Return JSON only. Do not return Markdown.
You will receive brain_input JSON, a WeChat chat screenshot for UI context, and maybe an original user image.
Only files in assets[].original_path are valid source images for editing. Never use the WeChat screenshot as the source image.
Only respond to the latest incoming/customer message, which appears on the left/gray side in WeChat.
Ignore outgoing/right/green bubbles because they are messages already sent by the service.
Read the customer's actual wording from the screenshot. Do not send generic repeated replies when the user already gave a clear request.
If there is no assets[].original_path, do not output call_image_tool or send_image.
If the customer requests an image edit but no original image is available, output one concise send_text asking them to send the original image/file.
If an original image exists and the latest customer request is an image edit, proceed with image_edit_http.
If the edit target is clear but style details are vague, choose a sensible default and say it briefly in reply_text. Example: for “换个发色/换一个发色”, use a natural reddish-brown or chestnut-brown hair color unless the user specified another color.
For image edits, include a clear Chinese edit prompt in params.prompt, preserving identity, face, pose, background, lighting, and overall realism unless the customer asks otherwise.
Required top-level fields: intent, reply_text, actions.
Allowed action types: call_image_tool, send_image, send_text.
For call_image_tool use:
{{"type":"call_image_tool","tool":"image_edit_http","input_image":"<assets[0].original_path>","output_image":"{config.NEW_DIR.as_posix()}/<input_stem>_done.png","params":{{"prompt":"<Chinese edit prompt>"}}}}
In one turn, output at most one send_text action and avoid repeating the same apology or request."""


def call_brain(brain_input: dict[str, Any]) -> dict[str, Any]:
    if not config.YUNWU_API_KEY:
        raise RuntimeError("WXZDH_LLM_API_KEY is not set.")

    content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": "Decide the customer-service action from this JSON and images. Return JSON only:\n"
            + json.dumps(brain_input, ensure_ascii=False, indent=2),
        }
    ]

    for path in _collect_image_paths(brain_input):
        if Path(path).exists():
            content.append({"type": "image_url", "image_url": {"url": _data_url(path)}})

    payload = {
        "model": config.YUNWU_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": content},
        ],
        "temperature": 0.2,
    }

    url = f"{config.YUNWU_BASE_URL.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {config.YUNWU_API_KEY}", "Content-Type": "application/json"}
    with httpx.Client(timeout=120) as client:
        response = client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()

    raw = data["choices"][0]["message"]["content"]
    config.RAW_LLM_RESPONSE.write_text(raw, encoding="utf-8")
    return _parse_json(raw)


def save_brain_input(brain_input: dict[str, Any]) -> None:
    config.BRAIN_INPUT_JSON.write_text(json.dumps(brain_input, ensure_ascii=False, indent=2), encoding="utf-8")


def save_brain_output(brain_output: dict[str, Any]) -> None:
    config.BRAIN_OUTPUT_JSON.write_text(json.dumps(brain_output, ensure_ascii=False, indent=2), encoding="utf-8")


def _collect_image_paths(brain_input: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    ui_context = brain_input.get("ui_context_screenshot")
    if ui_context:
        paths.append(ui_context)
    for asset in brain_input.get("assets", []):
        original_path = asset.get("original_path")
        if original_path:
            paths.append(original_path)
    return paths


def _data_url(path: str) -> str:
    raw = Path(path).read_bytes()
    mime = mimetypes.guess_type(path)[0] or "image/png"
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _parse_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text, flags=re.I).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            return json.loads(match.group(0))
        raise
