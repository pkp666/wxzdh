from __future__ import annotations

import traceback
from dataclasses import asdict
from pathlib import Path
from typing import Any

from . import config, db
from .image_acquirer import OriginalImageAcquireError, acquire_latest_image_by_gui
from .image_tools import ImageToolError, run_image_actions
from .llm import call_brain, save_brain_input, save_brain_output
from .schemas import ChangeEvent, TaskRecord, normalize_path
from .wechat_sender import send_image, send_text


class TaskRunner:
    def __init__(self) -> None:
        self.busy = False

    def handle_change(self, hwnd: int, event: ChangeEvent) -> None:
        if self.busy:
            db.add_event("task_skipped_busy", {"chat_hash": event.chat_hash})
            return
        self.busy = True
        task = TaskRecord(
            status="DETECTING",
            message_text="请根据微信当前会话截图理解用户最新需求。",
            screenshot_path=event.screenshot_path,
        )
        ack_sent = False
        db.add_event("task_detected", asdict(event))
        try:
            self._save(task)

            if event.has_image_candidate:
                task.status = "ACQUIRING_ORIGINAL"
                self._save(task)
                try:
                    task.original_image = acquire_latest_image_by_gui(hwnd, event.image_center)
                    db.add_event("original_acquired", task.original_image.to_brain_asset())
                    send_text(hwnd, "收到原图了，我先确认需求，马上处理。")
                    ack_sent = True
                except OriginalImageAcquireError as exc:
                    task.status = "NEED_ORIGINAL_IMAGE"
                    task.error = str(exc)
                    self._save(task)
                    db.add_event("original_acquire_failed", {"error": str(exc), "image_center": event.image_center})
                    send_text(hwnd, "这张图需要原图才能处理，请重新发送原图或文件。")
                    return

            task.status = "READY_FOR_BRAIN"
            brain_input = self._build_brain_input(task)
            save_brain_input(brain_input)
            task.brain_input_path = str(config.BRAIN_INPUT_JSON)
            self._save(task)

            task.status = "THINKING"
            self._save(task)
            brain_output = call_brain(brain_input)
            save_brain_output(brain_output)
            db.add_event("brain_output", brain_output)
            task.brain_output_path = str(config.BRAIN_OUTPUT_JSON)
            task.reply_text = brain_output.get("reply_text") or ""
            self._save(task)

            task.status = "CALLING_IMAGE_TOOL"
            self._save(task)
            try:
                if _has_image_tool_action(brain_output) and not ack_sent:
                    send_text(hwnd, "收到，我开始按你的要求处理这张图，处理好后发你。")
                task.output_images = run_image_actions(brain_output)
                if task.output_images:
                    db.add_event("image_tool_outputs", {"paths": task.output_images})
            except ImageToolError as exc:
                task.status = "NEED_IMAGE_TOOL_CONFIG"
                task.error = str(exc)
                self._save(task)
                db.add_event("image_tool_failed", {"error": str(exc)})
                send_text(hwnd, "图片接口这次处理超时或繁忙。我已经拿到原图和需求，等接口恢复后可以重试。")
                return

            task.status = "READY_TO_SEND"
            self._save(task)
            task.status = "SENDING"
            self._save(task)
            self._send_actions(hwnd, brain_output, task.output_images, task.reply_text)
            task.status = "DONE"
            self._save(task)
        except Exception as exc:  # noqa: BLE001 - persist full failure for later retry.
            task.status = "FAILED"
            task.error = f"{exc}\n{traceback.format_exc()}"
            self._save(task)
            db.add_event("task_failed", {"task_id": task.task_id, "error": str(exc)})
        finally:
            self.busy = False

    def retry_latest(self, hwnd: int | None = None) -> dict[str, Any]:
        latest = db.latest_task()
        if not latest:
            return {"ok": False, "error": "no latest task"}
        return {"ok": False, "error": "retry requires GUI event context in MVP", "latest": latest}

    def _build_brain_input(self, task: TaskRecord) -> dict[str, Any]:
        assets = [task.original_image.to_brain_asset()] if task.original_image else []
        return {
            "platform": "wechat",
            "conversation_id": "wechat_septem",
            "customer_name": config.TARGET_CHAT,
            "messages": [
                {
                    "role": "customer",
                    "type": "ui_context",
                    "text": task.message_text,
                }
            ],
            "ui_context_screenshot": normalize_path(task.screenshot_path),
            "assets": assets,
            "available_image_tools": ["image_edit_http"],
            "instructions": {
                "must_use_original_path_for_image_edit": True,
                "do_not_use_ui_screenshot_as_input_image": True,
                "answer_once_per_customer_message": True,
                "read_latest_left_gray_wechat_message": True,
            },
        }

    def _send_actions(self, hwnd: int, brain_output: dict[str, Any], output_images: list[str], reply_text: str) -> None:
        sent_images: set[str] = set()
        sent_texts: set[str] = set()
        for action in brain_output.get("actions", []):
            if action.get("type") == "send_image":
                path = action.get("path")
                if path and Path(path).exists():
                    send_image(hwnd, path)
                    sent_images.add(path)
            elif action.get("type") == "send_text":
                text = action.get("text")
                if text and text not in sent_texts:
                    send_text(hwnd, text)
                    sent_texts.add(text)

        for image_path in output_images:
            if image_path not in sent_images and Path(image_path).exists():
                send_image(hwnd, image_path)
        if reply_text and reply_text not in sent_texts:
            send_text(hwnd, reply_text)

    def _save(self, task: TaskRecord) -> None:
        payload = task.to_dict()
        db.save_task(payload)
        db.save_runtime_state({**db.get_runtime_state(), "latest_task": payload, "status": task.status})


task_runner = TaskRunner()


def _has_image_tool_action(brain_output: dict[str, Any]) -> bool:
    return any(action.get("type") == "call_image_tool" for action in brain_output.get("actions", []))
