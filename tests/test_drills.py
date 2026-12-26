import pytest

from app import db, drills


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "drills-test.db"


def test_six_drills_two_per_skill_with_distinct_methods():
    all_drills = drills.get_drills()
    assert len(all_drills) == 6
    assert len({drill["id"] for drill in all_drills}) == 6

    for skill in ("pace", "fillers", "pauses"):
        skill_drills = drills.get_drills(skill)
        assert len(skill_drills) == 2
        assert len({drill["title"] for drill in skill_drills}) == 2
        assert len({drill["instruction"] for drill in skill_drills}) == 2
        for drill in skill_drills:
            assert set(drill) == {
                "id",
                "skill",
                "title",
                "instruction",
                "duration_sec",
            }
            assert drill["skill"] == skill
            assert 30 <= drill["duration_sec"] <= 60
            assert drill["title"]
            assert drill["instruction"]


def test_choose_drill_tie_prefers_fewest_attempts(db_path):
    user = "user-1"
    first, second = drills.get_drills("pace")

    assert drills.choose_drill(user, "pace", db_path=db_path)["id"] == first["id"]

    # first: 1 win, 1 loss -> score .5, attempts 2
    db.record_outcome(user, "pace", first["id"], True, "text", "self_intro", db_path=db_path)
    db.record_outcome(user, "pace", first["id"], False, None, "self_intro", db_path=db_path)
    # second: no history -> score .5, attempts 0
    chosen = drills.choose_drill(user, "pace", db_path=db_path)
    assert chosen["id"] == second["id"]


def test_choose_drill_picks_highest_score(db_path):
    user = "user-1"
    first, second = drills.get_drills("pace")
    db.record_outcome(user, "pace", second["id"], True, "text", "seminar", db_path=db_path)
    assert drills.choose_drill(user, "pace", db_path=db_path)["id"] == second["id"]


def test_choose_drill_retires_low_score_drill(db_path):
    user = "user-1"
    first, second = drills.get_drills("pace")
    for _ in range(3):
        db.record_outcome(user, "pace", first["id"], False, "text", "seminar", db_path=db_path)

    # first has losses=3 and score=1/5=0.2, so it is retired.
    chosen = drills.choose_drill(user, "pace", db_path=db_path)
    assert chosen["id"] == second["id"]
    lessons = {row["drill_id"]: row for row in db.get_lessons(
        user, "pace", include_inactive=True, db_path=db_path
    )}
    assert lessons[first["id"]]["active"] is False
    assert lessons.get(second["id"], {"active": True})["active"] is True


def test_choose_drill_never_leaves_skill_without_active_drill(db_path):
    user = "user-1"
    first, second = drills.get_drills("pace")
    for drill in (first, second):
        for _ in range(3):
            db.record_outcome(user, "pace", drill["id"], False, "text", "seminar", db_path=db_path)

    # Both are eligible for retirement, but one must remain active.
    chosen = drills.choose_drill(user, "pace", db_path=db_path)
    assert chosen["id"] in {first["id"], second["id"]}
    lessons = db.get_lessons(user, "pace", include_inactive=True, db_path=db_path)
    assert sum(1 for row in lessons if row["active"]) >= 1

    # If data was left with no active rows, choose_drill reactivates one.
    for row in lessons:
        db.set_lesson_active(user, "pace", row["drill_id"], False, db_path=db_path)
    reactivated = drills.choose_drill(user, "pace", db_path=db_path)
    lessons = db.get_lessons(user, "pace", include_inactive=True, db_path=db_path)
    active = [row for row in lessons if row["active"]]
    assert len(active) == 1
    assert active[0]["drill_id"] == reactivated["id"]


def test_drill_not_retired_when_losses_three_but_score_not_below_point_three(db_path):
    user = "user-1"
    first, second = drills.get_drills("fillers")
    # 1 win + 3 losses => score 2/6 = 0.333, not below 0.3.
    db.record_outcome(user, "fillers", first["id"], True, "text", "seminar", db_path=db_path)
    for _ in range(3):
        db.record_outcome(user, "fillers", first["id"], False, None, "seminar", db_path=db_path)

    drills.choose_drill(user, "fillers", db_path=db_path)
    lessons = {row["drill_id"]: row for row in db.get_lessons(
        user, "fillers", include_inactive=True, db_path=db_path
    )}
    assert lessons[first["id"]]["active"] is True
    assert second["id"] not in lessons
