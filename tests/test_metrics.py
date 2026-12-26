import pytest

from app.metrics import (
    FILLER_KEYS,
    attempt_issues,
    compute_metrics,
    count_fillers,
    is_success,
    is_valid_attempt,
    pace_distance,
    skill_severities,
    weakest_skill,
)


def test_compute_metrics_output_and_rates():
    transcript = "um like actually one two three four five six"
    metrics = compute_metrics(transcript, 30.0, 2)

    assert set(metrics) == {
        "word_count",
        "wpm",
        "fillers",
        "fillers_per_min",
        "long_pauses_per_min",
    }
    assert metrics["word_count"] == 9
    assert metrics["wpm"] == pytest.approx(18.0)
    assert metrics["fillers"]["um"] == 1
    assert metrics["fillers"]["like"] == 1
    assert metrics["fillers"]["actually"] == 1
    assert metrics["fillers"]["total"] == 3
    assert metrics["fillers_per_min"] == pytest.approx(6.0)
    assert metrics["long_pauses_per_min"] == pytest.approx(4.0)


def test_filler_matching_is_whole_word_or_phrase_only():
    transcript = (
        "Um, uh, hmm... basically actually literally like; you know, I mean. "
        "likely umbrella hmmm."
    )
    fillers = count_fillers(transcript)

    assert set(fillers) == set(FILLER_KEYS) | {"total"}
    for key in FILLER_KEYS:
        assert fillers[key] == 1, key
    assert fillers["total"] == 9
    # "likely", "umbrella" and "hmmm" are not the listed fillers.
    assert fillers["like"] == 1
    assert fillers["um"] == 1
    assert fillers["hmm"] == 1


def test_repeated_and_case_insensitive_phrases():
    fillers = count_fillers("You know, you KNOW, I MEAN it.")
    assert fillers["you know"] == 2
    assert fillers["i mean"] == 1
    assert fillers["total"] == 3


def test_zero_duration_does_not_divide_by_zero():
    metrics = compute_metrics("um hello", 0, 1)
    assert metrics["word_count"] == 2
    assert metrics["wpm"] == 0.0
    assert metrics["fillers_per_min"] == 0.0
    assert metrics["long_pauses_per_min"] == 0.0


def test_attempt_validity_thresholds():
    assert is_valid_attempt(20.0, 30) is True
    assert is_valid_attempt(25.0, 40) is True
    assert is_valid_attempt(19.9, 30) is False
    assert is_valid_attempt(20.0, 29) is False
    assert is_valid_attempt(10.0, 10) is False
    assert attempt_issues(19.9, 29) == [
        "Under 20 seconds",
        "Under 30 words",
    ]
    assert attempt_issues(20.0, 30) == []


def test_pace_distance_target_range():
    assert pace_distance(109.0) == pytest.approx(1.0)
    assert pace_distance(110.0) == 0.0
    assert pace_distance(135.0) == 0.0
    assert pace_distance(160.0) == 0.0
    assert pace_distance(161.0) == pytest.approx(1.0)


def test_skill_severities_formulas_and_clamping():
    severities = skill_severities(
        {
            "wpm": 85.0,  # distance 25 -> 0.5
            "fillers_per_min": 8.0,  # (8 - 3) / 10 -> 0.5
            "long_pauses_per_min": 5.0,  # (5 - 2) / 6 -> 0.5
        }
    )
    assert severities["pace"] == pytest.approx(0.5)
    assert severities["fillers"] == pytest.approx(0.5)
    assert severities["pauses"] == pytest.approx(0.5)

    clamped = skill_severities(
        {"wpm": 20.0, "fillers_per_min": 50.0, "long_pauses_per_min": 20.0}
    )
    assert clamped == {"pace": 1.0, "fillers": 1.0, "pauses": 1.0}

    below_targets = skill_severities(
        {"wpm": 140.0, "fillers_per_min": 3.0, "long_pauses_per_min": 2.0}
    )
    assert below_targets == {"pace": 0.0, "fillers": 0.0, "pauses": 0.0}


def test_weakest_skill_picks_highest_or_none():
    assert weakest_skill(
        {"wpm": 135.0, "fillers_per_min": 2.0, "long_pauses_per_min": 1.0}
    ) is None
    assert weakest_skill(
        {"wpm": 70.0, "fillers_per_min": 4.0, "long_pauses_per_min": 3.0}
    ) == "pace"
    assert weakest_skill(
        {"wpm": 135.0, "fillers_per_min": 8.0, "long_pauses_per_min": 3.0}
    ) == "fillers"
    assert weakest_skill(
        {"wpm": 135.0, "fillers_per_min": 3.0, "long_pauses_per_min": 5.0}
    ) == "pauses"


def test_is_success_lower_is_better_requires_15_percent():
    assert is_success("fillers", 10.0, 8.5) is True  # exactly 15%
    assert is_success("fillers", 10.0, 8.4) is True
    assert is_success("fillers", 10.0, 8.6) is False
    assert is_success("fillers", 10.0, 10.0) is False

    assert is_success("pauses", 4.0, 3.4) is True  # exactly 15%
    assert is_success("pauses", 4.0, 3.5) is False
    assert is_success("pauses", 2.0, 0.0) is True
    assert is_success("pauses", 0.0, 0.0) is True
    assert is_success("pauses", 0.0, 0.1) is False


def test_is_success_pace_shrinks_distance_or_reaches_target():
    assert is_success("pace", 90.0, 93.0) is True  # dist 20 -> 17, 15%
    assert is_success("pace", 90.0, 92.0) is False  # dist 20 -> 18, 10%
    assert is_success("pace", 90.0, 120.0) is True  # reaches target
    assert is_success("pace", 180.0, 155.0) is True  # reaches target
    assert is_success("pace", 140.0, 130.0) is True  # target -> target
    assert is_success("pace", 140.0, 100.0) is False  # target -> outside
    assert is_success("pace", 180.0, 165.0) is True  # dist 20 -> 5


def test_is_success_accepts_metrics_dicts_and_rejects_unknown_skill():
    before = {"wpm": 90.0, "fillers_per_min": 10.0, "long_pauses_per_min": 4.0}
    after = {"wpm": 125.0, "fillers_per_min": 8.5, "long_pauses_per_min": 3.4}
    assert is_success("pace", before, after) is True
    assert is_success("fillers", before, after) is True
    assert is_success("pauses", before, after) is True

    with pytest.raises(ValueError):
        is_success("volume", 1.0, 0.0)
