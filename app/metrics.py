"""Pure speech metrics functions. Scores are computed in code, never by the LLM."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

FILLER_KEYS = (
    "um",
    "uh",
    "hmm",
    "basically",
    "actually",
    "literally",
    "like",
    "you know",
    "i mean",
)
_SINGLE_FILLERS = {
    "um",
    "uh",
    "hmm",
    "basically",
    "actually",
    "literally",
    "like",
}
_PHRASE_FILLERS = {
    ("you", "know"): "you know",
    ("i", "mean"): "i mean",
}

WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’\-][A-Za-z0-9]+)*")

MIN_DURATION_SEC = 20.0
MIN_WORDS = 30

PACE_MIN_WPM = 110.0
PACE_MAX_WPM = 160.0
PACE_DISTANCE_DIVISOR = 50.0
FILLER_TARGET_PER_MIN = 3.0
FILLER_DIVISOR = 10.0
PAUSE_TARGET_PER_MIN = 2.0
PAUSE_DIVISOR = 6.0
REQUIRED_IMPROVEMENT = 0.15

SKILL_METRIC_KEYS = {
    "pace": "wpm",
    "fillers": "fillers_per_min",
    "pauses": "long_pauses_per_min",
}


def _tokens(transcript: str) -> list[str]:
    if not transcript:
        return []
    return [match.group(0).lower() for match in WORD_RE.finditer(transcript)]


def _clamp_severity(value: float) -> float:
    return max(0.0, min(1.0, value))


def count_fillers(transcript: str) -> dict[str, int]:
    """Count filler words/phrases using whole-word matching, plus a total."""
    tokens = _tokens(transcript)
    counts = {key: 0 for key in FILLER_KEYS}
    index = 0
    while index < len(tokens):
        if index + 1 < len(tokens):
            phrase = (tokens[index], tokens[index + 1])
            phrase_key = _PHRASE_FILLERS.get(phrase)
            if phrase_key is not None:
                counts[phrase_key] += 1
                index += 2
                continue
        token = tokens[index]
        if token in _SINGLE_FILLERS:
            counts[token] += 1
        index += 1

    counts["total"] = sum(counts[key] for key in FILLER_KEYS)
    return counts


def compute_metrics(transcript: str, duration_sec: float, long_pauses: int) -> dict[str, Any]:
    """Compute speaking metrics from a transcript, duration and long-pause count."""
    tokens = _tokens(transcript)
    word_count = len(tokens)
    duration = float(duration_sec) if duration_sec is not None else 0.0
    pauses = max(0, int(long_pauses or 0))

    fillers = count_fillers(transcript)
    if duration > 0:
        minutes = duration / 60.0
        wpm = word_count / minutes
        fillers_per_min = fillers["total"] / minutes
        long_pauses_per_min = pauses / minutes
    else:
        wpm = 0.0
        fillers_per_min = 0.0
        long_pauses_per_min = 0.0

    return {
        "word_count": word_count,
        "wpm": wpm,
        "fillers": fillers,
        "fillers_per_min": fillers_per_min,
        "long_pauses_per_min": long_pauses_per_min,
    }


def attempt_issues(duration_sec: float, word_count: int) -> list[str]:
    """Return readable reasons an attempt is invalid, or an empty list."""
    issues: list[str] = []
    if float(duration_sec) < MIN_DURATION_SEC:
        issues.append("Under 20 seconds")
    if int(word_count) < MIN_WORDS:
        issues.append("Under 30 words")
    return issues


def is_valid_attempt(duration_sec: float, word_count: int) -> bool:
    """An attempt is valid only at 20 s or more and 30 words or more."""
    return not attempt_issues(duration_sec, word_count)


def pace_distance(wpm: float) -> float:
    """Distance outside the target 110-160 wpm range (0 when inside)."""
    value = float(wpm)
    if value < PACE_MIN_WPM:
        return PACE_MIN_WPM - value
    if value > PACE_MAX_WPM:
        return value - PACE_MAX_WPM
    return 0.0


def skill_severities(metrics: Mapping[str, Any]) -> dict[str, float]:
    """Severity from 0 to 1 for pace, fillers and pauses."""
    wpm = float(metrics.get("wpm", 0.0))
    fillers_per_min = float(metrics.get("fillers_per_min", 0.0))
    pauses_per_min = float(metrics.get("long_pauses_per_min", 0.0))

    return {
        "pace": _clamp_severity(pace_distance(wpm) / PACE_DISTANCE_DIVISOR),
        "fillers": _clamp_severity(
            (fillers_per_min - FILLER_TARGET_PER_MIN) / FILLER_DIVISOR
        ),
        "pauses": _clamp_severity(
            (pauses_per_min - PAUSE_TARGET_PER_MIN) / PAUSE_DIVISOR
        ),
    }


def weakest_skill(metrics: Mapping[str, Any]) -> str | None:
    """Return the skill with the highest severity, or None if all are zero."""
    severities = skill_severities(metrics)
    skill = max(severities, key=lambda name: severities[name])
    if severities[skill] <= 0.0:
        return None
    return skill


def _skill_value(skill: str, value: Any) -> float:
    if isinstance(value, Mapping):
        return float(value[SKILL_METRIC_KEYS[skill]])
    return float(value)


def is_success(skill: str, before: Any, after: Any) -> bool:
    """Whether a skill improved by at least 15% (or pace reached target range)."""
    if skill not in SKILL_METRIC_KEYS:
        raise ValueError(f"Unknown skill: {skill!r}")

    before_value = _skill_value(skill, before)
    after_value = _skill_value(skill, after)

    if skill == "pace":
        before_distance = pace_distance(before_value)
        after_distance = pace_distance(after_value)
        if after_distance == 0.0:
            return True
        if before_distance <= 0.0:
            return False
        return after_distance <= before_distance * (1.0 - REQUIRED_IMPROVEMENT)

    if before_value <= 0.0:
        return after_value <= 0.0
    return after_value <= before_value * (1.0 - REQUIRED_IMPROVEMENT)
