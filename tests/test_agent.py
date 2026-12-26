import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import agent, db, drills
from app.main import app
from app.metrics import compute_metrics


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "agent-test.db"


def transcript(word_count, filler_count=0):
    fillers = ["um"] * filler_count
    words = ["word"] * (word_count - filler_count)
    return " ".join(fillers + words)


def count_rows(db_path, table, user_id=None):
    if not db_path.exists():
        return 0
    conn = sqlite3.connect(db_path)
    try:
        if user_id is None:
            return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return conn.execute(
            f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    except sqlite3.OperationalError:
        return 0
    finally:
        conn.close()


def weak_pace_inputs():
    # 30 words / 20 s = 90 wpm -> weak pace, valid attempt.
    return transcript(30), 20.0, 0


def test_after_one_failure_next_diagnose_chooses_other_drill(db_path):
    user = "user-1"
    text, duration, pauses = weak_pace_inputs()

    first = agent.diagnose(user, "self_intro", text, duration, pauses, db_path=db_path)
    first_drill = first["drill"]["id"]
    assert first["skill"] == "pace"
    assert first["experience_id"] is not None

    verified = agent.verify_experience(
        first["experience_id"],
        user,
        text,
        duration,
        pauses,
        db_path=db_path,
    )
    assert verified["success"] is False
    assert verified["cause"] == "no_change"

    second = agent.diagnose(user, "self_intro", text, duration, pauses, db_path=db_path)
    second_drill = second["drill"]["id"]
    assert second_drill != first_drill
    assert second_drill in {drill["id"] for drill in drills.get_drills("pace")}


def test_invalid_attempts_write_nothing(db_path):
    user = "user-1"
    short_text = "um hello"
    invalid_diag = agent.diagnose(user, "seminar", short_text, 10.0, 0, db_path=db_path)
    assert invalid_diag["valid"] is False
    assert invalid_diag["experience_id"] is None
    assert count_rows(db_path, "experiences") == 0
    assert count_rows(db_path, "lessons") == 0

    text, duration, pauses = weak_pace_inputs()
    valid = agent.diagnose(user, "seminar", text, duration, pauses, db_path=db_path)
    exp_id = valid["experience_id"]
    invalid_verify = agent.verify_experience(
        exp_id, user, short_text, 10.0, 0, db_path=db_path
    )
    assert invalid_verify["valid"] is False
    assert invalid_verify["lesson"] is None
    assert count_rows(db_path, "lessons") == 0

    experience = db.get_experience(exp_id, db_path=db_path)
    assert experience["success"] is None
    assert experience["after_json"] is None


def test_no_weak_skill_creates_no_experience(db_path):
    # 40 words / 20 s = 120 wpm in target, no fillers, no long pauses.
    result = agent.diagnose(
        "user-1",
        "lab_viva",
        transcript(40),
        20.0,
        0,
        db_path=db_path,
    )
    assert result["valid"] is True
    assert result["skill"] is None
    assert result["drill"] is None
    assert result["experience_id"] is None
    assert any("No weak skill" in line for line in result["trace"])
    assert count_rows(db_path, "experiences") == 0


def test_failure_cause_classification():
    before = {"wpm": 90.0, "fillers_per_min": 0.0, "long_pauses_per_min": 0.0}

    assert agent.classify_outcome("pace", before, dict(before)) == (False, "no_change")
    assert agent.classify_outcome(
        "pace", before, {"wpm": 60.0, "fillers_per_min": 0.0, "long_pauses_per_min": 0.0}
    ) == (False, "got_worse")
    assert agent.classify_outcome(
        "pace",
        {"wpm": 60.0, "fillers_per_min": 0.0, "long_pauses_per_min": 0.0},
        {"wpm": 62.0, "fillers_per_min": 0.0, "long_pauses_per_min": 0.0},
    ) == (False, "small_gain")
    assert agent.classify_outcome(
        "pace", before, {"wpm": 135.0, "fillers_per_min": 0.0, "long_pauses_per_min": 0.0}
    ) == (True, None)
    assert agent.classify_outcome(
        "pace", before, {"wpm": 135.0, "fillers_per_min": 4.0, "long_pauses_per_min": 0.0}
    ) == (False, "new_weakness")


def test_verify_new_weakness_cause_in_experience_and_response(db_path):
    user = "user-1"
    before_text = transcript(30)  # 90 wpm, no fillers
    diag = agent.diagnose(user, "seminar", before_text, 20.0, 0, db_path=db_path)
    assert diag["skill"] == "pace"

    after_text = transcript(45, filler_count=5)  # 135 wpm target improved, fillers worsened
    result = agent.verify_experience(
        diag["experience_id"], user, after_text, 20.0, 0, db_path=db_path
    )
    assert result["success"] is False
    assert result["cause"] == "new_weakness"
    saved = db.get_experience(diag["experience_id"], db_path=db_path)
    assert saved["success"] is False
    assert saved["cause"] == "new_weakness"


def test_recall_ranking_transfer_and_trace_scores(db_path):
    user = "user-1"
    pace_a, pace_b = drills.get_drills("pace")

    # A: other task, 5 wins, but old (60 days ago).
    for _ in range(5):
        db.record_outcome(
            user, "pace", pace_a["id"], True, "Lesson A", "seminar", db_path=db_path
        )
    # B: same task, 1 win, recent.
    db.record_outcome(
        user, "pace", pace_b["id"], True, "Lesson B", "self_intro", db_path=db_path
    )
    old_time = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE lessons SET updated_at = ? WHERE user_id = ? AND drill_id = ?",
            (old_time, user, pace_a["id"]),
        )
        conn.commit()
    finally:
        conn.close()

    recalled, trace = agent.recall_lessons(
        user, "pace", "self_intro", db_path=db_path
    )
    assert [lesson["drill_id"] for lesson in recalled] == [pace_b["id"], pace_a["id"]]
    assert recalled[0]["same_task"] is True
    assert recalled[0]["transferred"] is False
    assert recalled[1]["same_task"] is False
    assert recalled[1]["transferred"] is True
    assert recalled[0]["relevance"] > recalled[1]["relevance"]
    assert any("score=" in line for line in trace)
    assert any("transferred from seminar" in line for line in trace)
    assert any("evidence=5" in line for line in trace)


def test_lessons_transfer_to_unseen_task_type(db_path):
    user = "user-1"
    pace_a, pace_b = drills.get_drills("pace")
    db.record_outcome(
        user, "pace", pace_a["id"], True, "Lesson A", "seminar", db_path=db_path
    )
    db.record_outcome(
        user, "pace", pace_b["id"], True, "Lesson B", "self_intro", db_path=db_path
    )

    result = agent.diagnose(
        user,
        "lab_viva",
        transcript(30),
        20.0,
        0,
        db_path=db_path,
    )
    assert len(result["recalled_lessons"]) == 2
    assert all(lesson["transferred"] for lesson in result["recalled_lessons"])
    assert any("transferred from seminar" in line for line in result["trace"])
    assert any("transferred from self_intro" in line for line in result["trace"])


def test_memory_false_skips_recall_and_chooses_random_drill(db_path, monkeypatch):
    user = "user-1"
    first, second = drills.get_drills("pace")
    for _ in range(5):
        db.record_outcome(
            user, "pace", first["id"], True, "Strong lesson", "seminar", db_path=db_path
        )

    # Force random.choice to pick the second drill to prove it is not using scores.
    monkeypatch.setattr(agent.random, "choice", lambda items: items[-1])
    result = agent.diagnose(
        user,
        "self_intro",
        transcript(30),
        20.0,
        0,
        memory=False,
        db_path=db_path,
    )
    assert result["recalled_lessons"] == []
    assert result["drill"]["id"] == second["id"]
    assert not any(line.startswith("RECALL") for line in result["trace"])
    assert any("Memory disabled" in line for line in result["trace"])
    assert result["experience_id"] is not None


def test_contradicted_lesson_gets_new_version_and_history(db_path):
    user = "user-1"
    text, duration, pauses = weak_pace_inputs()

    diag = agent.diagnose(user, "seminar", text, duration, pauses, db_path=db_path)
    drill_id = diag["drill"]["id"]
    before_metrics = diag["metrics"]

    first = agent.verify_experience(
        diag["experience_id"], user, text, duration, pauses, db_path=db_path
    )
    assert first["success"] is False
    assert first["lesson"]["version"] == 1
    old_text = first["lesson"]["text"]
    lesson_id = first["lesson"]["id"]

    # A second failure on the same drill contradicts the lesson.
    second_exp = db.start_experience(
        user,
        "seminar",
        "pace",
        drill_id,
        before_json=before_metrics,
        db_path=db_path,
    )
    second = agent.verify_experience(
        second_exp, user, text, duration, pauses, db_path=db_path
    )
    assert second["success"] is False
    assert second["lesson"]["id"] == lesson_id
    assert second["lesson"]["version"] == 2
    assert second["lesson"]["text"] != old_text
    assert "v2" in second["lesson"]["text"]

    history = db.get_lesson_history(lesson_id, db_path=db_path)
    assert len(history) == 1
    assert history[0]["version"] == 1
    assert history[0]["text"] == old_text
    assert "last 2 results" in history[0]["reason"]
    assert any("lesson_history" in line for line in second["trace"])


def test_experience_can_only_be_verified_once(db_path):
    user = "user-1"
    text, duration, pauses = weak_pace_inputs()
    diag = agent.diagnose(user, "self_intro", text, duration, pauses, db_path=db_path)

    agent.verify_experience(
        diag["experience_id"], user, text, duration, pauses, db_path=db_path
    )
    with pytest.raises(agent.ExperienceAlreadyVerifiedError):
        agent.verify_experience(
            diag["experience_id"], user, text, duration, pauses, db_path=db_path
        )

    with pytest.raises(agent.ExperienceNotFoundError):
        agent.verify_experience(99999, user, text, duration, pauses, db_path=db_path)


def test_agent_uses_llm_results_and_saves_time_and_tokens(db_path, monkeypatch):
    calls = {"judge": 0, "explain": 0}

    def fake_judge(transcript, task_type):
        calls["judge"] += 1
        return {
            "clarity": 4,
            "structure": 5,
            "tip": "Pause after your opening sentence.",
            "source": "llm",
            "ms": 12,
            "tokens": 34,
        }

    def fake_explain(skill, drill, before, after, success, cause):
        calls["explain"] += 1
        # Deliberately wrong claim: code outcome and drill choice must stay fixed.
        return {
            "explanation": "The LLM says this attempt improved.",
            "lesson": "Pause before each new point.",
            "source": "llm",
            "ms": 56,
            "tokens": 78,
        }

    monkeypatch.setattr(agent.llm, "judge_clarity", fake_judge)
    monkeypatch.setattr(agent.llm, "explain_outcome", fake_explain)

    user = "user-1"
    text, duration, pauses = weak_pace_inputs()
    diagnosed = agent.diagnose(
        user, "self_intro", text, duration, pauses, db_path=db_path
    )
    assert calls["judge"] == 1
    assert diagnosed["tip"] == "Pause after your opening sentence."
    assert diagnosed["clarity"]["clarity"] == 4
    assert diagnosed["skill"] == "pace"
    assert diagnosed["drill"]["id"] == drills.get_drills("pace")[0]["id"]

    experience_id = diagnosed["experience_id"]
    saved = db.get_experience(experience_id, db_path=db_path)
    assert saved["judge_ms"] == 12
    assert saved["judge_tokens"] == 34

    verified = agent.verify_experience(
        experience_id, user, text, duration, pauses, db_path=db_path
    )
    assert calls["explain"] == 1
    assert verified["success"] is False
    assert verified["cause"] == "no_change"
    assert verified["explanation"] == "The LLM says this attempt improved."
    assert verified["explanation_source"] == "llm"
    assert verified["lesson"]["text"] == "Pause before each new point."
    assert verified["lesson"]["version"] == 1

    saved = db.get_experience(experience_id, db_path=db_path)
    assert saved["explain_ms"] == 56
    assert saved["explain_tokens"] == 78


def test_agent_loop_uses_rule_fallback_when_groq_fails(db_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    monkeypatch.delenv("MOCK_LLM", raising=False)

    def broken(*args, **kwargs):
        raise RuntimeError("forced Groq failure")

    monkeypatch.setattr(agent.llm, "_complete_json", broken)

    user = "fallback-user"
    text, duration, pauses = weak_pace_inputs()
    diagnosed = agent.diagnose(
        user, "self_intro", text, duration, pauses, db_path=db_path
    )
    assert diagnosed["valid"] is True
    assert diagnosed["skill"] == "pace"
    assert diagnosed["clarity"]["source"] == "rules"
    assert diagnosed["tip"]
    assert diagnosed["drill"]["id"] in {
        drill["id"] for drill in drills.get_drills("pace")
    }

    verified = agent.verify_experience(
        diagnosed["experience_id"],
        user,
        text,
        duration,
        pauses,
        db_path=db_path,
    )
    assert verified["valid"] is True
    assert verified["success"] is False
    assert verified["cause"] == "no_change"
    assert verified["explanation_source"] == "rules"
    assert verified["explanation"]
    assert verified["lesson"]["version"] == 1
    assert 0 < len(verified["lesson"]["text"].split()) < 25

    saved = db.get_experience(diagnosed["experience_id"], db_path=db_path)
    assert saved["judge_tokens"] == 0
    assert saved["explain_tokens"] == 0


def test_invalid_diagnose_does_not_call_llm(db_path, monkeypatch):
    def fail_judge(*args, **kwargs):
        raise AssertionError("judge_clarity must not be called for invalid attempt")

    monkeypatch.setattr(agent.llm, "judge_clarity", fail_judge)
    result = agent.diagnose(
        "user-1", "seminar", "um hello", 10.0, 0, db_path=db_path
    )
    assert result["valid"] is False
    assert result["clarity"] is None
    assert result["experience_id"] is None


def test_diagnose_and_verify_api(tmp_path, monkeypatch):
    monkeypatch.setenv("ORATELOOP_DB", str(tmp_path / "api-test.db"))
    client = TestClient(app)
    user = "api-user"
    text = transcript(30)

    response = client.post(
        "/api/diagnose",
        json={
            "user_id": user,
            "task_type": "self_intro",
            "transcript": text,
            "duration_sec": 20,
            "long_pauses": 0,
            "memory": True,
        },
    )
    assert response.status_code == 200
    diagnosed = response.json()
    assert diagnosed["skill"] == "pace"
    assert diagnosed["experience_id"] is not None
    assert diagnosed["drill"]["skill"] == "pace"
    assert diagnosed["tip"]
    assert diagnosed["clarity"]["source"] in {"llm", "rules"}

    invalid_verify = client.post(
        "/api/verify",
        json={
            "experience_id": diagnosed["experience_id"],
            "user_id": user,
            "transcript": "too short",
            "duration_sec": 5,
            "long_pauses": 0,
        },
    )
    assert invalid_verify.status_code == 200
    assert invalid_verify.json()["valid"] is False
    assert invalid_verify.json()["lesson"] is None
    unverified = db.get_experience(
        diagnosed["experience_id"], db_path=tmp_path / "api-test.db"
    )
    assert unverified["success"] is None

    verify = client.post(
        "/api/verify",
        json={
            "experience_id": diagnosed["experience_id"],
            "user_id": user,
            "transcript": text,
            "duration_sec": 20,
            "long_pauses": 0,
        },
    )
    assert verify.status_code == 200
    verified = verify.json()
    assert verified["success"] is False
    assert verified["cause"] == "no_change"
    assert verified["lesson"]["version"] == 1
    assert verified["explanation"]
    assert verified["explanation_source"] in {"llm", "rules"}
    assert len(verified["lesson"]["text"].split()) < 25

    again = client.post(
        "/api/verify",
        json={
            "experience_id": diagnosed["experience_id"],
            "user_id": user,
            "transcript": text,
            "duration_sec": 20,
            "long_pauses": 0,
        },
    )
    assert again.status_code == 409

    missing = client.post(
        "/api/verify",
        json={
            "experience_id": 99999,
            "user_id": user,
            "transcript": text,
            "duration_sec": 20,
            "long_pauses": 0,
        },
    )
    assert missing.status_code == 404

    # Invalid diagnose request writes nothing.
    invalid = client.post(
        "/api/diagnose",
        json={
            "user_id": "other-user",
            "task_type": "seminar",
            "transcript": "too short",
            "duration_sec": 5,
            "long_pauses": 0,
            "memory": True,
        },
    )
    assert invalid.status_code == 200
    assert invalid.json()["valid"] is False
    assert invalid.json()["experience_id"] is None
