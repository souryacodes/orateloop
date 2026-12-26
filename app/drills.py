"""Drill definitions and selection."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app import db

DRILLS: tuple[dict[str, Any], ...] = (
    {
        "id": "pace_beat_marking",
        "skill": "pace",
        "title": "Beat-Marked Reading",
        "instruction": (
            "Read one short sentence on every three-second beat. Tap your foot "
            "or follow a slow beat so each sentence lands in a steady rhythm."
        ),
        "duration_sec": 45,
    },
    {
        "id": "pace_chunk_stretch",
        "skill": "pace",
        "title": "Chunk and Stretch",
        "instruction": (
            "Break your talk into eight to ten word chunks. Say each chunk "
            "slowly enough to separate every word, then join the chunks without rushing."
        ),
        "duration_sec": 60,
    },
    {
        "id": "fillers_pause_swap",
        "skill": "fillers",
        "title": "Pause Instead of Filler",
        "instruction": (
            "Whenever a filler word is about to come out, close your mouth and "
            "pause silently for one second, then continue with your next planned word."
        ),
        "duration_sec": 45,
    },
    {
        "id": "fillers_clean_repeat",
        "skill": "fillers",
        "title": "Clean Repeat",
        "instruction": (
            "Say one short sentence aloud, then repeat it immediately with no "
            "filler words. Do five sentences and restart any sentence that slips."
        ),
        "duration_sec": 60,
    },
    {
        "id": "pauses_breath_marks",
        "skill": "pauses",
        "title": "Marked Breath Pauses",
        "instruction": (
            "Mark three or four planned pause points in your notes. Speak up to "
            "each mark, take one slow one-to-two second breath, then continue."
        ),
        "duration_sec": 45,
    },
    {
        "id": "pauses_bridge_phrases",
        "skill": "pauses",
        "title": "Bridge Phrase Transitions",
        "instruction": (
            "Connect each idea with a short bridge phrase such as 'next', "
            "'another point is', or 'so' instead of going silent. Keep every gap under two seconds."
        ),
        "duration_sec": 60,
    },
)

SKILLS = ("pace", "fillers", "pauses")


def get_drills(skill: str | None = None) -> list[dict[str, Any]]:
    """Return drill definitions, optionally filtered by skill."""
    if skill is None:
        return [dict(drill) for drill in DRILLS]
    return [dict(drill) for drill in DRILLS if drill["skill"] == skill]


def get_drill(drill_id: str) -> dict[str, Any] | None:
    """Return one drill definition by id."""
    for drill in DRILLS:
        if drill["id"] == drill_id:
            return dict(drill)
    return None


def drill_score(wins: int, losses: int) -> float:
    """Score = (wins + 1) / (wins + losses + 2)."""
    return (int(wins) + 1.0) / (int(wins) + int(losses) + 2.0)


def choose_drill(
    user_id: str,
    skill: str,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Pick the highest-scoring active drill; retire weak ones safely."""
    candidates = get_drills(skill)
    if not candidates:
        raise ValueError(f"Unknown skill: {skill!r}")

    lessons = {
        lesson["drill_id"]: lesson
        for lesson in db.get_lessons(
            user_id,
            skill,
            include_inactive=True,
            db_path=db_path,
        )
    }

    stats: list[dict[str, Any]] = []
    for order, drill in enumerate(candidates):
        lesson = lessons.get(drill["id"])
        wins = int(lesson["wins"]) if lesson else 0
        losses = int(lesson["losses"]) if lesson else 0
        stats.append(
            {
                "drill": drill,
                "row": lesson,
                "wins": wins,
                "losses": losses,
                "attempts": wins + losses,
                "score": drill_score(wins, losses),
                "active": bool(lesson["active"]) if lesson else True,
                "order": order,
            }
        )

    active_stats = [item for item in stats if item["active"]]

    # Never leave a skill without an active drill.
    if not active_stats:
        best = sorted(
            stats,
            key=lambda item: (-item["score"], item["attempts"], item["order"]),
        )[0]
        if best["row"] is not None:
            db.set_lesson_active(
                user_id,
                skill,
                best["drill"]["id"],
                True,
                db_path=db_path,
            )
        best["active"] = True
        active_stats = [best]

    # Retire drills with losses >= 3 and score < 0.3, keeping one active.
    while len(active_stats) > 1:
        eligible = [
            item
            for item in active_stats
            if item["losses"] >= 3 and item["score"] < 0.3
        ]
        if not eligible:
            break
        eligible.sort(
            key=lambda item: (item["score"], -item["attempts"], -item["order"])
        )
        victim = eligible[0]
        if victim["row"] is not None:
            db.set_lesson_active(
                user_id,
                skill,
                victim["drill"]["id"],
                False,
                db_path=db_path,
            )
        victim["active"] = False
        active_stats.remove(victim)

    winner = sorted(
        active_stats,
        key=lambda item: (-item["score"], item["attempts"], item["order"]),
    )[0]
    return dict(winner["drill"])
