from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import config, db
from .gui_worker import GuiWorker, capture_window, release_window_topmost
from .task_runner import task_runner
from .wechat_sender import send_text


app = FastAPI(title="wxzdh WeChat Auto Service", version="0.1.0")
worker = GuiWorker(task_runner.handle_change)


class SendTextRequest(BaseModel):
    text: str


@app.on_event("startup")
def startup() -> None:
    config.ensure_dirs()
    db.init_db()
    latest = db.latest_task()
    if latest and latest.get("status") in {
        "DETECTING",
        "ACQUIRING_ORIGINAL",
        "READY_FOR_BRAIN",
        "THINKING",
        "CALLING_IMAGE_TOOL",
        "READY_TO_SEND",
        "SENDING",
    }:
        latest["status"] = "FAILED"
        latest["error"] = "Service restarted while task was in progress."
        db.save_task(latest)
    db.save_runtime_state({"status": "stopped", "target_chat": config.TARGET_CHAT, "worker_alive": False})


@app.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "service": "wxzdh",
        "target_chat": config.TARGET_CHAT,
        "gpt2_image_api": config.GPT2_IMAGE_BASE_URL,
        "yunwu_model": config.YUNWU_MODEL,
    }


@app.get("/runtime/state")
def runtime_state() -> dict:
    state = db.get_runtime_state()
    state["worker_alive"] = worker.is_alive()
    return state


@app.post("/runtime/start")
def runtime_start() -> dict:
    started = worker.start()
    state = db.get_runtime_state()
    state.update({"status": "starting" if started else state.get("status", "running"), "worker_alive": worker.is_alive()})
    db.save_runtime_state(state)
    return {"ok": True, "started": started, "state": state}


@app.post("/runtime/stop")
def runtime_stop() -> dict:
    worker.stop()
    try:
        release_window_topmost()
    except Exception:
        pass
    return {"ok": True, "stopping": True}


@app.get("/conversation")
def conversation() -> dict:
    return {"target_chat": config.TARGET_CHAT, "events": db.latest_events(30)}


@app.post("/conversation/send")
def conversation_send(req: SendTextRequest) -> dict:
    if not worker.hwnd:
        return {"ok": False, "error": "worker hwnd is not ready"}
    worker.suppress_events(8.0)
    send_text(worker.hwnd, req.text)
    screenshot = capture_window(worker.hwnd)
    worker.watcher.mark_processed(screenshot)
    worker.suppress_events(2.0)
    return {"ok": True, "text": req.text, "baseline": screenshot}


@app.get("/tasks/latest")
def tasks_latest() -> dict:
    return {"task": db.latest_task()}


@app.post("/tasks/latest/retry")
def tasks_latest_retry() -> JSONResponse:
    result = task_runner.retry_latest()
    status = 200 if result.get("ok") else 409
    return JSONResponse(result, status_code=status)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8787, reload=False)
