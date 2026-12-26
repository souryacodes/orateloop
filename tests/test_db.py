import json
import sqlite3

import pytest

from app import db


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "orateloop-test.db"


def fetch_all(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def test_schema_columns(db_path):
    # Force schema creation.
    assert db.get_lessons("user-1", db_path=db_path) == []

    experiences = fetch_all(db_path, "PRAGMA table_info(experiences)")
    lessons = fetch_all(db_path, "PRAGMA table_info(lessons)")

    assert [row["name"] for row in experiences] == [
        "id",
        "user_id",
        "task_type",
        "skill",
        "drill_id",
        "before_json",
        "after_json",
        "success",
        "cause",
        "created_at",
        "judge_ms",
        "judge_tokens",
        "explain_ms",
        "explain_tokens",
    ]
    assert [row["name"] for row in lessons] == [
        "id",
        "user_id",
        "skill",
        "drill_id",
        "text",
        "wins",
        "losses",
        "active",
        "source_task",
        "updated_at",
        "version",
    ]

    history = fetch_all(db_path, "PRAGMA table_info(lesson_history)")
    assert [row["name"] for row in history] == [
        "lesson_id",
        "version",
        "text",
        "reason",
        "changed_at",
    ]


def test_start_and_finish_experience(db_path):
    experience_id = db.start_experience(
        "user-1",
        "self_intro",
        "pace",
        "slow_down",
        {"wpm": 80, "fillers_per_min": 5},
        db_path=db_path,
    )

    rows = fetch_all(db_path, "SELECT * FROM experiences WHERE id = ?", (experience_id,))
    assert len(rows) == 1
    row = rows[0]
    assert row["user_id"] == "user-1"
    assert row["task_type"] == "self_intro"
    assert row["skill"] == "pace"
    assert row["drill_id"] == "slow_down"
    assert json.loads(row["before_json"]) == {"fillers_per_min": 5, "wpm": 80}
    assert row["after_json"] is None
    assert row["success"] is None
    assert row["cause"] is None
    assert row["created_at"]

    updated = db.finish_experience(
        experience_id,
        {"wpm": 120, "fillers_per_min": 2},
        True,
        "Pace improved after pausing between points",
        db_path=db_path,
    )
    assert updated is True

    row = fetch_all(db_path, "SELECT * FROM experiences WHERE id = ?", (experience_id,))[0]
    assert json.loads(row["after_json"]) == {"fillers_per_min": 2, "wpm": 120}
    assert row["success"] == 1
    assert row["cause"] == "Pace improved after pausing between points"

    assert (
        db.finish_experience(9999, {"wpm": 120}, False, "missing", db_path=db_path)
        is False
    )


def test_finish_experience_failure_stores_zero(db_path):
    experience_id = db.start_experience(
        "user-1",
        "viva",
        "pauses",
        "pause_drill",
        '{"long_pauses_per_min": 4}',
        db_path=db_path,
    )
    db.finish_experience(
        experience_id,
        '{"long_pauses_per_min": 3}',
        False,
        "Still too many long pauses",
        db_path=db_path,
    )
    row = fetch_all(db_path, "SELECT * FROM experiences WHERE id = ?", (experience_id,))[0]
    assert row["success"] == 0
    assert json.loads(row["before_json"]) == {"long_pauses_per_min": 4}
    assert json.loads(row["after_json"]) == {"long_pauses_per_min": 3}


def test_record_llm_usage_updates_experience_row(db_path):
    experience_id = db.start_experience(
        "user-1", "self_intro", "pace", "d1", {"wpm": 80}, db_path=db_path
    )
    assert db.record_llm_usage(
        experience_id, "judge", 120, 45, db_path=db_path
    ) is True
    assert db.record_llm_usage(
        experience_id, "explain", 240, 90, db_path=db_path
    ) is True

    row = db.get_experience(experience_id, db_path=db_path)
    assert row["judge_ms"] == 120
    assert row["judge_tokens"] == 45
    assert row["explain_ms"] == 240
    assert row["explain_tokens"] == 90

    assert db.record_llm_usage(9999, "judge", 1, 1, db_path=db_path) is False
    with pytest.raises(ValueError):
        db.record_llm_usage(experience_id, "unknown", 1, 1, db_path=db_path)


def test_migration_adds_llm_columns_to_old_experiences_table(tmp_path):
    old_db = tmp_path / "old.db"
    conn = sqlite3.connect(old_db)
    try:
        conn.execute(
            """
            CREATE TABLE experiences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                task_type TEXT NOT NULL,
                skill TEXT NOT NULL,
                drill_id TEXT NOT NULL,
                before_json TEXT,
                after_json TEXT,
                success INTEGER,
                cause TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT INTO experiences (user_id, task_type, skill, drill_id, created_at) "
            "VALUES ('user-1', 'self_intro', 'pace', 'd1', '2026-01-01T00:00:00+00:00')"
        )
        conn.commit()
    finally:
        conn.close()

    row = db.get_experience(1, db_path=old_db)
    assert row["judge_ms"] == 0
    assert row["judge_tokens"] == 0
    assert row["explain_ms"] == 0
    assert row["explain_tokens"] == 0


def test_record_outcome_upserts_unique_lesson(db_path):
    first = db.record_outcome(
        "user-1",
        "fillers",
        "pause_before_like",
        True,
        "Pause before using like.",
        "seminar",
        db_path=db_path,
    )
    assert first["user_id"] == "user-1"
    assert first["skill"] == "fillers"
    assert first["drill_id"] == "pause_before_like"
    assert first["text"] == "Pause before using like."
    assert first["wins"] == 1
    assert first["losses"] == 0
    assert first["active"] is True
    assert first["source_task"] == "seminar"
    assert first["updated_at"]

    second = db.record_outcome(
        "user-1",
        "fillers",
        "pause_before_like",
        True,
        None,
        "viva",
        db_path=db_path,
    )
    assert second["id"] == first["id"]
    assert second["wins"] == 2
    assert second["losses"] == 0
    assert second["text"] == "Pause before using like."
    assert second["source_task"] == "viva"

    third = db.record_outcome(
        "user-1",
        "fillers",
        "pause_before_like",
        False,
        "New lesson text",
        "self_intro",
        db_path=db_path,
    )
    assert third["id"] == first["id"]
    assert third["wins"] == 2
    assert third["losses"] == 1
    assert third["text"] == "New lesson text"
    assert third["source_task"] == "self_intro"

    rows = fetch_all(
        db_path,
        "SELECT COUNT(*) AS count FROM lessons WHERE user_id = ? AND skill = ? AND drill_id = ?",
        ("user-1", "fillers", "pause_before_like"),
    )
    assert rows[0]["count"] == 1


def test_get_lessons_filters_by_user_skill_and_active(db_path):
    db.record_outcome(
        "user-1", "pace", "drill-a", True, "Lesson A", "self_intro", db_path=db_path
    )
    db.record_outcome(
        "user-1", "fillers", "drill-b", True, "Lesson B", "seminar", db_path=db_path
    )
    db.record_outcome(
        "user-1",
        "pauses",
        "drill-c",
        False,
        "Lesson C",
        "viva",
        active=False,
        db_path=db_path,
    )
    db.record_outcome(
        "user-2", "pace", "drill-a", True, "Other user", "viva", db_path=db_path
    )

    all_active = db.get_lessons("user-1", db_path=db_path)
    assert {lesson["skill"] for lesson in all_active} == {"pace", "fillers"}
    assert all(lesson["active"] is True for lesson in all_active)

    pace_only = db.get_lessons("user-1", "pace", db_path=db_path)
    assert len(pace_only) == 1
    assert pace_only[0]["text"] == "Lesson A"

    with_inactive = db.get_lessons("user-1", include_inactive=True, db_path=db_path)
    assert {lesson["skill"] for lesson in with_inactive} == {"pace", "fillers", "pauses"}

    other_user = db.get_lessons("user-2", db_path=db_path)
    assert len(other_user) == 1
    assert other_user[0]["text"] == "Other user"

    assert db.get_lessons("missing-user", db_path=db_path) == []


def test_delete_user_removes_only_that_users_data(db_path):
    first_id = db.start_experience(
        "user-1", "self_intro", "pace", "d1", {"wpm": 80}, db_path=db_path
    )
    db.finish_experience(first_id, {"wpm": 120}, True, "ok", db_path=db_path)
    db.start_experience("user-2", "viva", "pauses", "d2", {"wpm": 120}, db_path=db_path)
    db.record_outcome("user-1", "pace", "d1", True, "Lesson 1", "self_intro", db_path=db_path)
    db.record_outcome("user-2", "pauses", "d2", True, "Lesson 2", "viva", db_path=db_path)

    deleted = db.delete_user("user-1", db_path=db_path)
    assert deleted == {"experiences": 1, "lessons": 1, "lesson_history": 0}

    assert fetch_all(db_path, "SELECT * FROM experiences WHERE user_id = ?", ("user-1",)) == []
    assert fetch_all(db_path, "SELECT * FROM lessons WHERE user_id = ?", ("user-1",)) == []
    assert len(fetch_all(db_path, "SELECT * FROM experiences WHERE user_id = ?", ("user-2",))) == 1
    assert len(fetch_all(db_path, "SELECT * FROM lessons WHERE user_id = ?", ("user-2",))) == 1

    assert db.delete_user("user-1", db_path=db_path) == {
        "experiences": 0,
        "lessons": 0,
        "lesson_history": 0,
    }


def test_parameterised_queries_treat_user_id_as_data(db_path):
    tricky_user = "x'; DROP TABLE lessons; --"
    experience_id = db.start_experience(
        tricky_user, "seminar", "pace", "d1", {"wpm": 90}, db_path=db_path
    )
    assert isinstance(experience_id, int)

    lesson = db.record_outcome(
        tricky_user, "pace", "d1", True, "Safe lesson", "seminar", db_path=db_path
    )
    assert lesson["user_id"] == tricky_user
    assert len(db.get_lessons(tricky_user, db_path=db_path)) == 1
    assert fetch_all(db_path, "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'lessons'")


def test_update_lesson_text_bumps_version_and_archives_history(db_path):
    lesson = db.record_outcome(
        "user-1", "pace", "pace_beat_marking", True, "Old lesson", "seminar", db_path=db_path
    )
    assert lesson["version"] == 1

    updated = db.update_lesson_text(
        lesson["id"], "New lesson", "last 2 results contradicted lesson", db_path=db_path
    )
    assert updated is not None
    assert updated["version"] == 2
    assert updated["text"] == "New lesson"

    history = db.get_lesson_history(lesson["id"], db_path=db_path)
    assert len(history) == 1
    assert history[0]["lesson_id"] == lesson["id"]
    assert history[0]["version"] == 1
    assert history[0]["text"] == "Old lesson"
    assert history[0]["reason"] == "last 2 results contradicted lesson"
    assert history[0]["changed_at"]


def test_delete_user_clears_lesson_history_too(db_path):
    lesson = db.record_outcome(
        "user-1", "pace", "pace_beat_marking", True, "Old", "seminar", db_path=db_path
    )
    db.update_lesson_text(lesson["id"], "New", "reason", db_path=db_path)
    assert len(db.get_lesson_history(lesson["id"], db_path=db_path)) == 1

    deleted = db.delete_user("user-1", db_path=db_path)
    assert deleted == {"experiences": 0, "lessons": 1, "lesson_history": 1}
    assert db.get_lesson_history(lesson["id"], db_path=db_path) == []
