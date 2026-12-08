"""SQLite persistence for voices, generations, and application settings."""

from __future__ import annotations

import json
import os
import sqlite3
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import DATA_DIR, DB_PATH, GENERATIONS_DIR, MODELS_DIR, TEMP_DIR, VOICES_DIR

DEFAULT_SETTINGS: dict[str, Any] = {
    "default_engine": "nano",
    "default_speed": 1.0,
    "default_temperature": 0.8,
    "default_pause_ms": 180,
    "normalize_output": True,
    "confirm_delete": True,
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS voices (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    reference_path TEXT NOT NULL,
    original_path TEXT,
    original_name TEXT,
    duration REAL NOT NULL,
    source_sample_rate INTEGER,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    waveform_json TEXT NOT NULL DEFAULT '[]',
    engine TEXT NOT NULL DEFAULT 'nano',
    consent_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS generations (
    id TEXT PRIMARY KEY,
    voice_id TEXT,
    voice_name TEXT NOT NULL,
    voice_reference_path TEXT,
    text TEXT NOT NULL,
    audio_path TEXT,
    mp3_path TEXT,
    duration REAL,
    waveform_json TEXT NOT NULL DEFAULT '[]',
    engine TEXT NOT NULL,
    settings_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'queued',
    stage TEXT NOT NULL DEFAULT 'Queued',
    progress REAL NOT NULL DEFAULT 0,
    error TEXT,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    generation_seconds REAL,
    rtf REAL,
    FOREIGN KEY (voice_id) REFERENCES voices(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_generations_created ON generations(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_generations_status ON generations(status);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(_SCHEMA)
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (key, json.dumps(value)),
            )
        # Jobs cannot survive a process restart. Mark them as interrupted rather than
        # leaving the UI spinning forever.
        conn.execute(
            """
            UPDATE generations
            SET status = 'failed', stage = 'Interrupted',
                error = 'Generation was interrupted when the app stopped. Please try again.'
            WHERE status IN ('queued', 'running')
            """
        )


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    for key in ("metrics_json", "settings_json", "waveform_json"):
        if key in item:
            try:
                item[key] = json.loads(item.get(key) or "null")
            except (TypeError, json.JSONDecodeError):
                item[key] = {} if key == "metrics_json" else []
    return item


def list_voices() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM voices ORDER BY created_at DESC").fetchall()
    return [_row_to_dict(row) for row in rows]


def get_voice(voice_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM voices WHERE id = ?", (voice_id,)).fetchone()
    return _row_to_dict(row) if row else None


def insert_voice(data: dict[str, Any]) -> dict[str, Any]:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO voices (
                id, name, reference_path, original_path, original_name, duration,
                source_sample_rate, metrics_json, waveform_json, engine, consent_at, created_at
            ) VALUES (
                :id, :name, :reference_path, :original_path, :original_name, :duration,
                :source_sample_rate, :metrics_json, :waveform_json, :engine, :consent_at, :created_at
            )
            """,
            {
                **data,
                "metrics_json": json.dumps(data.get("metrics", {})),
                "waveform_json": json.dumps(data.get("waveform", [])),
            },
        )
    return get_voice(data["id"])  # type: ignore[return-value]


def delete_voice(voice_id: str) -> dict[str, Any] | None:
    voice = get_voice(voice_id)
    if not voice:
        return None
    with connect() as conn:
        conn.execute("DELETE FROM voices WHERE id = ?", (voice_id,))
    return voice


def list_generations(limit: int = 100, status: str | None = None) -> list[dict[str, Any]]:
    query = "SELECT * FROM generations"
    args: list[Any] = []
    if status:
        query += " WHERE status = ?"
        args.append(status)
    query += " ORDER BY created_at DESC LIMIT ?"
    args.append(limit)
    with connect() as conn:
        rows = conn.execute(query, args).fetchall()
    return [_row_to_dict(row) for row in rows]


def get_generation(generation_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM generations WHERE id = ?", (generation_id,)
        ).fetchone()
    return _row_to_dict(row) if row else None


def insert_generation(data: dict[str, Any]) -> dict[str, Any]:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO generations (
                id, voice_id, voice_name, voice_reference_path, text, engine,
                settings_json, status, stage, progress, created_at
            ) VALUES (
                :id, :voice_id, :voice_name, :voice_reference_path, :text, :engine,
                :settings_json, :status, :stage, :progress, :created_at
            )
            """,
            {
                **data,
                "settings_json": json.dumps(data.get("settings", {})),
                "waveform_json": "[]",
            },
        )
    return get_generation(data["id"])  # type: ignore[return-value]


def update_generation(generation_id: str, **fields: Any) -> dict[str, Any] | None:
    if not fields:
        return get_generation(generation_id)
    if "settings" in fields:
        fields["settings_json"] = json.dumps(fields.pop("settings"))
    if "waveform" in fields:
        fields["waveform_json"] = json.dumps(fields.pop("waveform"))
    allowed = {
        "voice_id",
        "voice_name",
        "text",
        "audio_path",
        "mp3_path",
        "duration",
        "waveform_json",
        "engine",
        "settings_json",
        "status",
        "stage",
        "progress",
        "error",
        "completed_at",
        "generation_seconds",
        "rtf",
    }
    updates = {key: value for key, value in fields.items() if key in allowed}
    if not updates:
        return get_generation(generation_id)
    set_sql = ", ".join(f"{key} = ?" for key in updates)
    with connect() as conn:
        conn.execute(
            f"UPDATE generations SET {set_sql} WHERE id = ?",
            [*updates.values(), generation_id],
        )
    return get_generation(generation_id)


def delete_generation(generation_id: str) -> dict[str, Any] | None:
    generation = get_generation(generation_id)
    if not generation:
        return None
    with connect() as conn:
        conn.execute("DELETE FROM generations WHERE id = ?", (generation_id,))
    return generation


def clear_generations() -> int:
    with connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM generations").fetchone()[0]
        conn.execute("DELETE FROM generations")
    return int(count)


def get_settings() -> dict[str, Any]:
    with connect() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    result = dict(DEFAULT_SETTINGS)
    for row in rows:
        try:
            result[row["key"]] = json.loads(row["value"])
        except (TypeError, json.JSONDecodeError):
            result[row["key"]] = row["value"]
    return result


def set_settings(updates: dict[str, Any]) -> dict[str, Any]:
    with connect() as conn:
        for key, value in updates.items():
            if key not in DEFAULT_SETTINGS:
                continue
            conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, json.dumps(value)),
            )
    return get_settings()


def storage_usage() -> dict[str, int]:
    def directory_size(path: Path) -> int:
        """On-disk bytes, counting each real file once.

        The Hugging Face cache stores weights as real files plus symlinks into
        its shared blob store. Following those links would count the same
        gigabytes two or three times.
        """
        if not path.exists():
            return 0
        total = 0
        for root, _dirs, files in os.walk(path):
            for name in files:
                try:
                    info = os.lstat(os.path.join(root, name))
                except OSError:
                    continue
                if stat.S_ISREG(info.st_mode):
                    total += info.st_size
        return total

    db_size = DB_PATH.stat().st_size if DB_PATH.exists() else 0
    return {
        "data_bytes": directory_size(DATA_DIR),
        "voices_bytes": directory_size(VOICES_DIR),
        "generations_bytes": directory_size(GENERATIONS_DIR),
        "temp_bytes": directory_size(TEMP_DIR),
        "models_bytes": directory_size(MODELS_DIR),
        "database_bytes": db_size,
    }


def active_generations_for_voice(voice_id: str) -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM generations WHERE voice_id = ? AND status IN ('queued', 'running')",
            (voice_id,),
        ).fetchone()
    return int(row[0])


def active_generations_count() -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM generations WHERE status IN ('queued', 'running')"
        ).fetchone()
    return int(row[0])
