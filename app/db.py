from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from . import config
from .schemas import now_iso


def connect() -> sqlite3.Connection:
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS runtime_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )


def save_runtime_state(payload: dict[str, Any]) -> None:
    config.ensure_dirs()
    payload["updated_at"] = now_iso()
    config.STATE_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO runtime_state(id, payload, updated_at)
            VALUES(1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at
            """,
            (json.dumps(payload, ensure_ascii=False), payload["updated_at"]),
        )


def get_runtime_state() -> dict[str, Any]:
    if config.STATE_JSON.exists():
        return json.loads(config.STATE_JSON.read_text(encoding="utf-8"))
    with connect() as conn:
        row = conn.execute("SELECT payload FROM runtime_state WHERE id=1").fetchone()
    return json.loads(row["payload"]) if row else {"status": "stopped"}


def save_task(task: dict[str, Any]) -> None:
    task["updated_at"] = now_iso()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO tasks(task_id, status, payload, created_at, updated_at)
            VALUES(?, ?, ?, ?, ?)
            ON CONFLICT(task_id) DO UPDATE SET
                status=excluded.status,
                payload=excluded.payload,
                updated_at=excluded.updated_at
            """,
            (
                task["task_id"],
                task["status"],
                json.dumps(task, ensure_ascii=False),
                task.get("created_at") or now_iso(),
                task["updated_at"],
            ),
        )


def latest_task() -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT payload FROM tasks ORDER BY updated_at DESC LIMIT 1").fetchone()
    return json.loads(row["payload"]) if row else None


def add_event(kind: str, payload: dict[str, Any]) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO events(kind, payload, created_at) VALUES(?, ?, ?)",
            (kind, json.dumps(payload, ensure_ascii=False), now_iso()),
        )


def latest_events(limit: int = 20) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT kind, payload, created_at FROM events ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [
        {"kind": row["kind"], "payload": json.loads(row["payload"]), "created_at": row["created_at"]}
        for row in rows
    ]

