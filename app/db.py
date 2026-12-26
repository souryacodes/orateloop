"""SQLite persistence for orateloop experiences and lessons."""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "orateloop.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS experiences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    task_type TEXT NOT NULL,
    skill TEXT NOT NULL,
    drill_id TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT,
    success INTEGER CHECK (success IS NULL OR success IN (0, 1)),
    cause TEXT,
    created_at TEXT NOT NULL,
    judge_ms INTEGER NOT NULL DEFAULT 0,
    judge_tokens INTEGER NOT NULL DEFAULT 0,
    explain_ms INTEGER NOT NULL DEFAULT 0,
    explain_tokens INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_experiences_user_id
    ON experiences (user_id);

CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    skill TEXT NOT NULL,
    drill_id TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '',
    wins INTEGER NOT NULL DEFAULT 0,
    losses INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    source_task TEXT,
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    UNIQUE (user_id, skill, drill_id)
);

CREATE INDEX IF NOT EXISTS idx_lessons_user_skill
    ON lessons (user_id, skill);

CREATE TABLE IF NOT EXISTS lesson_history (
    lesson_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    text TEXT NOT NULL,
    reason TEXT NOT NULL,
    changed_at TEXT NOT NULL,
    PRIMARY KEY (lesson_id, version)
);
"""


def _resolve_db_path(db_path: str | Path | None = None) -> str | Path:
    if db_path is not None:
        return db_path
    env_path = os.environ.get("ORATELOOP_DB")
    if env_path:
        return env_path
    return DEFAULT_DB_PATH


@contextmanager
def _connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    path = _resolve_db_path(db_path)
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.executescript(SCHEMA_SQL)
        # Migrate databases created before the version column existed.
        lesson_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(lessons)").fetchall()
        }
        if "version" not in lesson_columns:
            conn.execute(
                "ALTER TABLE lessons ADD COLUMN version INTEGER NOT NULL DEFAULT 1"
            )
        experience_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(experiences)").fetchall()
        }
        for column in ("judge_ms", "judge_tokens", "explain_ms", "explain_tokens"):
            if column not in experience_columns:
                conn.execute(
                    f"ALTER TABLE experiences ADD COLUMN {column} "
                    "INTEGER NOT NULL DEFAULT 0"
                )
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_json(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _success_int(value: Any) -> int | None:
    if value is None:
        return None
    return 1 if value else 0


def _lesson_row(row: sqlite3.Row) -> dict[str, Any]:
    lesson = dict(row)
    lesson["active"] = bool(lesson["active"])
    return lesson


def start_experience(
    user_id: str,
    task_type: str,
    skill: str,
    drill_id: str,
    before_json: Any = None,
    *,
    db_path: str | Path | None = None,
) -> int:
    """Create an unverified experience and return its id."""
    created_at = _now_iso()
    with _connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO experiences
                (user_id, task_type, skill, drill_id, before_json,
                 after_json, success, cause, created_at)
            VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, ?)
            """,
            (
                user_id,
                task_type,
                skill,
                drill_id,
                _to_json(before_json),
                created_at,
            ),
        )
        return int(cursor.lastrowid)


def finish_experience(
    experience_id: int,
    after_json: Any,
    success: bool | None,
    cause: str | None = None,
    *,
    db_path: str | Path | None = None,
) -> bool:
    """Record the verified result for an experience. Returns True if found."""
    with _connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE experiences
            SET after_json = ?, success = ?, cause = ?
            WHERE id = ?
            """,
            (
                _to_json(after_json),
                _success_int(success),
                cause,
                int(experience_id),
            ),
        )
        return cursor.rowcount > 0


def get_experience(
    experience_id: int,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Return one experience row, or None if it does not exist."""
    with _connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, user_id, task_type, skill, drill_id, before_json,
                   after_json, success, cause, created_at, judge_ms,
                   judge_tokens, explain_ms, explain_tokens
            FROM experiences
            WHERE id = ?
            """,
            (int(experience_id),),
        ).fetchone()
        if row is None:
            return None
        experience = dict(row)
        experience["success"] = (
            None if experience["success"] is None else bool(experience["success"])
        )
        return experience


_LLM_USAGE_COLUMNS = {
    "judge": ("judge_ms", "judge_tokens"),
    "explain": ("explain_ms", "explain_tokens"),
}


def record_llm_usage(
    experience_id: int,
    stage: str,
    elapsed_ms: int,
    tokens: int,
    *,
    db_path: str | Path | None = None,
) -> bool:
    """Store one LLM call's time and token count on an experience row."""
    if stage not in _LLM_USAGE_COLUMNS:
        raise ValueError(f"Unknown LLM stage: {stage!r}")
    ms_column, token_column = _LLM_USAGE_COLUMNS[stage]
    with _connection(db_path) as conn:
        cursor = conn.execute(
            f"""
            UPDATE experiences
            SET {ms_column} = ?, {token_column} = ?
            WHERE id = ?
            """,
            (
                max(0, int(elapsed_ms)),
                max(0, int(tokens)),
                int(experience_id),
            ),
        )
        return cursor.rowcount > 0


def get_recent_results(
    user_id: str,
    skill: str,
    drill_id: str,
    limit: int = 2,
    *,
    db_path: str | Path | None = None,
) -> list[bool]:
    """Return newest verified results (True success / False failure) for a drill."""
    with _connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT success
            FROM experiences
            WHERE user_id = ? AND skill = ? AND drill_id = ?
              AND success IS NOT NULL
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, skill, drill_id, max(0, int(limit))),
        ).fetchall()
        return [bool(row["success"]) for row in rows]


def get_lessons(
    user_id: str,
    skill: str | None = None,
    *,
    include_inactive: bool = False,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return lessons for a user, optionally filtered by skill."""
    with _connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, user_id, skill, drill_id, text, wins, losses,
                   active, source_task, updated_at, version
            FROM lessons
            WHERE user_id = ?
              AND (? IS NULL OR skill = ?)
              AND (? = 1 OR active = 1)
            ORDER BY updated_at DESC, wins DESC, id DESC
            """,
            (
                user_id,
                skill,
                skill,
                1 if include_inactive else 0,
            ),
        ).fetchall()
        return [_lesson_row(row) for row in rows]


def record_outcome(
    user_id: str,
    skill: str,
    drill_id: str,
    success: bool,
    text: str | None = None,
    source_task: str | None = None,
    *,
    active: bool | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Create or update a lesson outcome, incrementing wins/losses."""
    success_value = 1 if success else 0
    wins = success_value
    losses = 1 - success_value
    if active is None:
        insert_active = 1
        active_override = None
    else:
        insert_active = 1 if active else 0
        active_override = insert_active
    text_value = text if text is not None else ""
    updated_at = _now_iso()

    with _connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO lessons
                (user_id, skill, drill_id, text, wins, losses,
                 active, source_task, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (user_id, skill, drill_id) DO UPDATE SET
                text = CASE
                    WHEN excluded.text != '' THEN excluded.text
                    ELSE lessons.text
                END,
                wins = lessons.wins + excluded.wins,
                losses = lessons.losses + excluded.losses,
                active = CASE
                    WHEN ? IS NULL THEN lessons.active
                    ELSE ?
                END,
                source_task = CASE
                    WHEN excluded.source_task IS NOT NULL
                    THEN excluded.source_task
                    ELSE lessons.source_task
                END,
                updated_at = excluded.updated_at
            """,
            (
                user_id,
                skill,
                drill_id,
                text_value,
                wins,
                losses,
                insert_active,
                source_task,
                updated_at,
                active_override,
                active_override,
            ),
        )
        row = conn.execute(
            """
            SELECT id, user_id, skill, drill_id, text, wins, losses,
                   active, source_task, updated_at, version
            FROM lessons
            WHERE user_id = ? AND skill = ? AND drill_id = ?
            """,
            (user_id, skill, drill_id),
        ).fetchone()
        if row is None:
            raise RuntimeError("Lesson was not saved")
        return _lesson_row(row)


def set_lesson_active(
    user_id: str,
    skill: str,
    drill_id: str,
    active: bool,
    *,
    db_path: str | Path | None = None,
) -> bool:
    """Activate or retire a lesson/drill row. Returns True if it existed."""
    with _connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE lessons
            SET active = ?, updated_at = ?
            WHERE user_id = ? AND skill = ? AND drill_id = ?
            """,
            (
                1 if active else 0,
                _now_iso(),
                user_id,
                skill,
                drill_id,
            ),
        )
        return cursor.rowcount > 0


def update_lesson_text(
    lesson_id: int,
    new_text: str,
    reason: str,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Rewrite a lesson, bump version and archive the old text in history."""
    changed_at = _now_iso()
    with _connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, user_id, skill, drill_id, text, wins, losses,
                   active, source_task, updated_at, version
            FROM lessons
            WHERE id = ?
            """,
            (int(lesson_id),),
        ).fetchone()
        if row is None:
            return None
        old_version = int(row["version"])
        new_version = old_version + 1
        conn.execute(
            """
            INSERT INTO lesson_history
                (lesson_id, version, text, reason, changed_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                int(row["id"]),
                old_version,
                row["text"],
                reason,
                changed_at,
            ),
        )
        conn.execute(
            """
            UPDATE lessons
            SET text = ?, version = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_text, new_version, changed_at, int(row["id"])),
        )
        updated = conn.execute(
            """
            SELECT id, user_id, skill, drill_id, text, wins, losses,
                   active, source_task, updated_at, version
            FROM lessons
            WHERE id = ?
            """,
            (int(row["id"]),),
        ).fetchone()
        return _lesson_row(updated)


def get_lesson_history(
    lesson_id: int,
    *,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return archived versions of a lesson, newest first."""
    with _connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT lesson_id, version, text, reason, changed_at
            FROM lesson_history
            WHERE lesson_id = ?
            ORDER BY version DESC
            """,
            (int(lesson_id),),
        ).fetchall()
        return [dict(row) for row in rows]


def delete_user(
    user_id: str,
    *,
    db_path: str | Path | None = None,
) -> dict[str, int]:
    """Delete all experiences, lessons and lesson history for one user."""
    with _connection(db_path) as conn:
        history = conn.execute(
            """
            DELETE FROM lesson_history
            WHERE lesson_id IN (SELECT id FROM lessons WHERE user_id = ?)
            """,
            (user_id,),
        ).rowcount
        experiences = conn.execute(
            "DELETE FROM experiences WHERE user_id = ?",
            (user_id,),
        ).rowcount
        lessons = conn.execute(
            "DELETE FROM lessons WHERE user_id = ?",
            (user_id,),
        ).rowcount
        return {
            "experiences": int(experiences),
            "lessons": int(lessons),
            "lesson_history": int(history),
        }
