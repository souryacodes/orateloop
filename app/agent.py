"""Agent loop logic: observe, diagnose, recall, drill, verify, learn."""

from __future__ import annotations

import json
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app import db, drills, llm
from app.metrics import (
    attempt_issues,
    compute_metrics,
    is_success,
    pace_distance,
    weakest_skill,
)


class ExperienceNotFoundError(LookupError):
    """Raised when an experience does not exist for the given user."""


class ExperienceAlreadyVerifiedError(RuntimeError):
    """Raised when an experience is verified a second time."""


def _load_metrics(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        loaded = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _performance(skill: str, metrics: dict[str, Any]) -> float:
    """Lower is better for every skill."""
    if skill == "pace":
        return pace_distance(float(metrics.get("wpm", 0.0)))
    if skill == "fillers":
        return float(metrics.get("fillers_per_min", 0.0))
    if skill == "pauses":
        return float(metrics.get("long_pauses_per_min", 0.0))
    raise ValueError(f"Unknown skill: {skill!r}")


def _worsened(skill: str, before: dict[str, Any], after: dict[str, Any]) -> bool:
    return _performance(skill, after) > _performance(skill, before)


def _improved(skill: str, before: dict[str, Any], after: dict[str, Any]) -> bool:
    return _performance(skill, after) < _performance(skill, before)


def classify_outcome(
    skill: str,
    before_metrics: dict[str, Any],
    after_metrics: dict[str, Any],
) -> tuple[bool, str | None]:
    """Return (success, failure_cause) for the target skill."""
    target_improved = is_success(skill, before_metrics, after_metrics)
    if target_improved:
        other_worse = [
            other
            for other in drills.SKILLS
            if other != skill and _worsened(other, before_metrics, after_metrics)
        ]
        if other_worse:
            return False, "new_weakness"
        return True, None

    if _worsened(skill, before_metrics, after_metrics):
        return False, "got_worse"
    if _improved(skill, before_metrics, after_metrics):
        return False, "small_gain"
    return False, "no_change"


def template_lesson_text(
    skill: str,
    drill_id: str,
    version: int = 1,
    reason: str | None = None,
) -> str:
    """Deterministic lesson text used until the LLM writes lessons."""
    drill = drills.get_drill(drill_id)
    if drill is not None:
        base = (
            f"To improve {skill}, practise '{drill['title']}': "
            f"{drill['instruction']}"
        )
    else:
        base = f"To improve {skill}, practise drill {drill_id}."
    text = f"{base} (lesson v{version})"
    if reason:
        text = f"{text} Rewritten after {reason}."
    return text


def _distinct_lesson_text(candidate: str, old_text: str, version: int) -> str:
    """Return a rewritten lesson, keeping it under 25 words and different."""
    text = candidate.strip()
    if text == old_text.strip():
        words = text.split()
        if len(words) >= 24:
            words = words[:23]
        text = " ".join(words + [f"v{version}"])
    return text


def recall_lessons(
    user_id: str,
    skill: str,
    task_type: str,
    *,
    now: datetime | None = None,
    db_path: str | Path | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Rank this skill's active lessons by relevance and build trace lines."""
    current_time = now or datetime.now(timezone.utc)
    lessons = db.get_lessons(user_id, skill, db_path=db_path)
    trace: list[str] = []

    if not lessons:
        trace.append(f"RECALL {skill}: no active lessons found.")
        return [], trace

    ranked: list[dict[str, Any]] = []
    for lesson in lessons:
        wins = int(lesson.get("wins", 0))
        losses = int(lesson.get("losses", 0))
        evidence_count = wins + losses
        evidence_score = min(evidence_count, 10) / 10.0

        same_task = lesson.get("source_task") == task_type
        same_task_score = 1.0 if same_task else 0.0

        updated_at = lesson.get("updated_at")
        recency_score = 1.0
        if updated_at:
            try:
                changed = datetime.fromisoformat(updated_at)
                if changed.tzinfo is None:
                    changed = changed.replace(tzinfo=timezone.utc)
                age_days = max(0.0, (current_time - changed).total_seconds() / 86400.0)
                recency_score = max(0.0, 1.0 - age_days / 30.0)
            except ValueError:
                recency_score = 0.0

        relevance = 2.0 * same_task_score + evidence_score + recency_score
        transferred = bool(
            lesson.get("source_task") and lesson.get("source_task") != task_type
        )
        item = dict(lesson)
        item.update(
            {
                "relevance": round(relevance, 4),
                "same_task": same_task,
                "evidence_count": evidence_count,
                "recency": round(recency_score, 4),
                "transferred": transferred,
            }
        )
        ranked.append(item)

    # get_lessons already sorts newest first, so stable sort keeps recency on ties.
    ranked.sort(key=lambda item: item["relevance"], reverse=True)

    for lesson in ranked:
        transfer_note = (
            f"; transferred from {lesson['source_task']}"
            if lesson["transferred"]
            else ""
        )
        trace.append(
            f"RECALL lesson {lesson['id']} ({skill}): "
            f"score={lesson['relevance']:.4f} "
            f"[same_task={int(lesson['same_task'])}, "
            f"evidence={lesson['evidence_count']}, "
            f"recency={lesson['recency']:.4f}]{transfer_note}"
        )

    return ranked, trace


def diagnose(
    user_id: str,
    task_type: str,
    transcript: str,
    duration_sec: float,
    long_pauses: int,
    memory: bool = True,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Observe an attempt, pick a weak skill and a drill, and start an experience."""
    metrics = compute_metrics(transcript, duration_sec, long_pauses)
    issues = attempt_issues(duration_sec, metrics["word_count"])
    if issues:
        trace = [
            f"OBSERVE invalid attempt: {', '.join(issues)}. "
            "No experience created and no memory changed."
        ]
        return {
            "valid": False,
            "invalid_reasons": issues,
            "metrics": metrics,
            "skill": None,
            "drill": None,
            "recalled_lessons": [],
            "clarity": None,
            "tip": None,
            "trace": trace,
            "experience_id": None,
        }

    skill = weakest_skill(metrics)
    if skill is None:
        clarity = llm.judge_clarity(transcript, task_type)
        trace = [
            "OBSERVE all skills are in the target range.",
            "No weak skill found; no experience created.",
            f"CLARITY source={clarity['source']}: "
            f"clarity={clarity['clarity']}/5, "
            f"structure={clarity['structure']}/5 "
            f"(ms={clarity['ms']}, tokens={clarity['tokens']}).",
            f"TIP {clarity['tip']}",
        ]
        return {
            "valid": True,
            "invalid_reasons": [],
            "metrics": metrics,
            "skill": None,
            "drill": None,
            "recalled_lessons": [],
            "clarity": clarity,
            "tip": clarity["tip"],
            "trace": trace,
            "experience_id": None,
        }

    trace = [f"OBSERVE weakest skill is {skill}."]

    if memory:
        recalled_lessons, recall_trace = recall_lessons(
            user_id,
            skill,
            task_type,
            db_path=db_path,
        )
        trace.extend(recall_trace)
        drill = drills.choose_drill(user_id, skill, db_path=db_path)
        trace.append(
            f"DRILL selected {drill['id']} for {skill} using lesson memory."
        )
    else:
        recalled_lessons = []
        drill = random.choice(drills.get_drills(skill))
        trace.append("Memory disabled: skipped lesson recall.")
        trace.append(
            f"DRILL selected at random: {drill['id']} for {skill}."
        )

    experience_id = db.start_experience(
        user_id,
        task_type,
        skill,
        drill["id"],
        before_json=metrics,
        db_path=db_path,
    )
    trace.append(
        f"EXPERIENCE {experience_id} started for {task_type} with {drill['id']}."
    )

    clarity = llm.judge_clarity(transcript, task_type)
    db.record_llm_usage(
        experience_id,
        "judge",
        clarity["ms"],
        clarity["tokens"],
        db_path=db_path,
    )
    trace.append(
        f"CLARITY source={clarity['source']}: "
        f"clarity={clarity['clarity']}/5, "
        f"structure={clarity['structure']}/5 "
        f"(ms={clarity['ms']}, tokens={clarity['tokens']})."
    )
    trace.append(f"TIP {clarity['tip']}")

    return {
        "valid": True,
        "invalid_reasons": [],
        "metrics": metrics,
        "skill": skill,
        "drill": drill,
        "recalled_lessons": recalled_lessons,
        "clarity": clarity,
        "tip": clarity["tip"],
        "trace": trace,
        "experience_id": experience_id,
    }


def verify_experience(
    experience_id: int,
    user_id: str,
    transcript: str,
    duration_sec: float,
    long_pauses: int,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Verify one attempt, record the outcome, and update/rewrite the lesson."""
    experience = db.get_experience(int(experience_id), db_path=db_path)
    if experience is None or experience["user_id"] != user_id:
        raise ExperienceNotFoundError(
            f"Experience {experience_id} was not found for this user."
        )
    if experience["success"] is not None:
        raise ExperienceAlreadyVerifiedError(
            f"Experience {experience_id} has already been verified."
        )

    after_metrics = compute_metrics(transcript, duration_sec, long_pauses)
    issues = attempt_issues(duration_sec, after_metrics["word_count"])
    if issues:
        trace = [
            f"VERIFY invalid attempt: {', '.join(issues)}. "
            "No changes saved and the experience stays unverified."
        ]
        return {
            "valid": False,
            "invalid_reasons": issues,
            "metrics": after_metrics,
            "after_metrics": after_metrics,
            "success": None,
            "cause": None,
            "lesson": None,
            "explanation": None,
            "explanation_source": None,
            "trace": trace,
            "experience_id": int(experience_id),
        }

    skill = experience["skill"]
    drill_id = experience["drill_id"]
    task_type = experience["task_type"]
    before_metrics = _load_metrics(experience["before_json"])

    success, cause = classify_outcome(skill, before_metrics, after_metrics)
    trace = [f"VERIFY {skill}: success={success}, cause={cause or 'none'}."]

    if cause == "new_weakness":
        worse_skills = [
            other
            for other in drills.SKILLS
            if other != skill and _worsened(other, before_metrics, after_metrics)
        ]
        trace.append(
            f"CAUSE new_weakness: {skill} improved but "
            f"{', '.join(worse_skills)} got worse."
        )

    drill_info = drills.get_drill(drill_id) or drill_id
    explanation = llm.explain_outcome(
        skill,
        drill_info,
        before_metrics,
        after_metrics,
        success,
        cause,
    )

    db.finish_experience(
        int(experience_id),
        after_metrics,
        success,
        cause,
        db_path=db_path,
    )
    db.record_llm_usage(
        experience_id,
        "explain",
        explanation["ms"],
        explanation["tokens"],
        db_path=db_path,
    )
    trace.append(
        f"EXPLAIN source={explanation['source']} "
        f"(ms={explanation['ms']}, tokens={explanation['tokens']}): "
        f"{explanation['explanation']}"
    )

    existing_rows = db.get_lessons(
        user_id,
        skill,
        include_inactive=True,
        db_path=db_path,
    )
    existing = next(
        (row for row in existing_rows if row["drill_id"] == drill_id),
        None,
    )

    lesson_text = None if existing is not None else explanation["lesson"]
    lesson = db.record_outcome(
        user_id,
        skill,
        drill_id,
        success,
        text=lesson_text,
        source_task=task_type,
        db_path=db_path,
    )
    trace.append(
        f"LEARN lesson {lesson['id']} v{lesson['version']}: "
        f"wins={lesson['wins']}, losses={lesson['losses']}."
    )

    if existing is not None:
        recent_results = db.get_recent_results(
            user_id,
            skill,
            drill_id,
            limit=2,
            db_path=db_path,
        )
        if len(recent_results) >= 2 and all(result is False for result in recent_results[:2]):
            reason = f"last 2 results contradicted the lesson ({cause or 'failure'})"
            next_version = int(lesson["version"]) + 1
            new_text = _distinct_lesson_text(
                explanation["lesson"],
                existing["text"],
                next_version,
            )
            rewritten = db.update_lesson_text(
                lesson["id"],
                new_text,
                reason,
                db_path=db_path,
            )
            if rewritten is not None:
                lesson = rewritten
                trace.append(
                    f"OUTDATED lesson {lesson['id']}: last 2 results contradicted it; "
                    f"rewritten to v{lesson['version']} and old text saved to lesson_history."
                )

    return {
        "valid": True,
        "invalid_reasons": [],
        "metrics": after_metrics,
        "after_metrics": after_metrics,
        "success": success,
        "cause": cause,
        "lesson": lesson,
        "explanation": explanation["explanation"],
        "explanation_source": explanation["source"],
        "trace": trace,
        "experience_id": int(experience_id),
    }
