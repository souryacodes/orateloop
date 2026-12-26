"""orateloop simulation harness using the real agent loop and a temporary DB.

The simulated learner is synthetic: for each skill one drill works 75% of the
time and the other 25%, with the better drill picked at random for each seed.
In 20% of seeds the better drill flips for the unseen lab_viva task. All scores,
drill choices, lesson updates and recalls come from the real ``app`` modules.
"""

from __future__ import annotations

import os
import random
import sqlite3
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app import agent, db, drills, llm

ROOT = Path(__file__).resolve().parent
RESULTS_PATH = ROOT / "RESULTS.md"

SEEDS = 200
PRACTICE_SESSIONS = 30
LAB_SESSIONS = 6
LAB_FLIP_RATE = 0.20
BETTER_PROB = 0.75
WORSE_PROB = 0.25

SKILLS = drills.SKILLS
PRACTICE_TASKS = ("self_intro", "seminar")
LAB_TASK = "lab_viva"
BLOCKS = ((1, 10), (11, 20), (21, 30))


def _transcript(word_count: int, filler_count: int = 0) -> str:
    fillers = ["um"] * filler_count
    words = ["word"] * (word_count - filler_count)
    return " ".join(fillers + words)


# Inputs are chosen so the real metrics code makes the target skill weakest on
# the baseline and then records the simulated learner's success or failure.
BASELINE_INPUTS = {
    "pace": (_transcript(30), 20.0, 0),  # 90 wpm: slow pace is weakest.
    "fillers": (_transcript(40, 4), 20.0, 0),  # 120 wpm, 12 fillers/min.
    "pauses": (_transcript(40), 20.0, 2),  # 120 wpm, 6 long pauses/min.
}
SUCCESS_INPUTS = {
    "pace": (_transcript(40), 20.0, 0),  # 120 wpm: in the target range.
    "fillers": (_transcript(40, 2), 20.0, 0),  # 6 fillers/min: > 15% drop.
    "pauses": (_transcript(40), 20.0, 1),  # 3 pauses/min: > 15% drop.
}

# Ten labelled retrieval situations. Each lesson tuple is
# (drill_id, source_task, wins, losses, age_days). Every case also gets a
# distractor lesson for another skill so the stored memory is mixed.
RETRIEVAL_CASES: tuple[dict[str, Any], ...] = (
    {
        "case": 1,
        "skill": "pace",
        "task_type": "self_intro",
        "expected": "pace_beat_marking",
        "why": "Same task beats a stronger transferred lesson.",
        "lessons": (
            ("pace_beat_marking", "self_intro", 2, 0, 1),
            ("pace_chunk_stretch", "seminar", 6, 0, 1),
        ),
    },
    {
        "case": 2,
        "skill": "pace",
        "task_type": "seminar",
        "expected": "pace_chunk_stretch",
        "why": "Same task; more evidence outweighs slightly fresher evidence.",
        "lessons": (
            ("pace_chunk_stretch", "seminar", 5, 0, 2),
            ("pace_beat_marking", "seminar", 1, 0, 1),
        ),
    },
    {
        "case": 3,
        "skill": "pace",
        "task_type": "lab_viva",
        "expected": "pace_beat_marking",
        "why": "Both are transfers; equal evidence, fresher lesson wins.",
        "lessons": (
            ("pace_beat_marking", "self_intro", 3, 0, 1),
            ("pace_chunk_stretch", "seminar", 3, 0, 20),
        ),
    },
    {
        "case": 4,
        "skill": "fillers",
        "task_type": "seminar",
        "expected": "fillers_pause_swap",
        "why": "Same task and equal evidence; fresher lesson wins.",
        "lessons": (
            ("fillers_pause_swap", "seminar", 4, 0, 1),
            ("fillers_clean_repeat", "seminar", 4, 0, 18),
        ),
    },
    {
        "case": 5,
        "skill": "fillers",
        "task_type": "self_intro",
        "expected": "fillers_clean_repeat",
        "why": "Same task and recency; more wins is the right lesson.",
        "lessons": (
            ("fillers_clean_repeat", "self_intro", 9, 0, 2),
            ("fillers_pause_swap", "self_intro", 2, 0, 2),
        ),
    },
    {
        "case": 6,
        "skill": "fillers",
        "task_type": "lab_viva",
        "expected": "fillers_pause_swap",
        "why": "Both are transfers; much stronger evidence wins.",
        "lessons": (
            ("fillers_pause_swap", "self_intro", 6, 1, 5),
            ("fillers_clean_repeat", "seminar", 1, 0, 1),
        ),
    },
    {
        "case": 7,
        "skill": "pauses",
        "task_type": "lab_viva",
        "expected": "pauses_breath_marks",
        "why": "Skill filter applies; fresher transferred pauses lesson wins.",
        "lessons": (
            ("pauses_breath_marks", "self_intro", 2, 0, 2),
            ("pauses_bridge_phrases", "seminar", 2, 0, 15),
        ),
    },
    {
        "case": 8,
        "skill": "pauses",
        "task_type": "seminar",
        "expected": "pauses_bridge_phrases",
        "why": "Same task beats a transferred lesson with more wins.",
        "lessons": (
            ("pauses_bridge_phrases", "seminar", 1, 0, 2),
            ("pauses_breath_marks", "self_intro", 8, 0, 1),
        ),
    },
    {
        "case": 9,
        "skill": "pauses",
        "task_type": "self_intro",
        "expected": "pauses_breath_marks",
        "why": "Same task and recency; more wins is the right lesson.",
        "lessons": (
            ("pauses_breath_marks", "self_intro", 6, 0, 2),
            ("pauses_bridge_phrases", "self_intro", 1, 0, 2),
        ),
    },
    {
        "case": 10,
        "skill": "fillers",
        "task_type": "seminar",
        "expected": "fillers_pause_swap",
        "why": "Same task, evidence and recency; wins beat losses on the tie.",
        "lessons": (
            ("fillers_pause_swap", "seminar", 4, 0, 2),
            ("fillers_clean_repeat", "seminar", 0, 4, 2),
        ),
    },
)


def _new_bucket() -> dict[str, Any]:
    return {
        "repeat_numerator": 0,
        "repeat_denominator": 0,
        "blocks": {block: [0, 0] for block in BLOCKS},
        "lab_success": 0,
        "lab_total": 0,
        "loops": 0,
        "recall_calls": 0,
        "recall_ms": 0.0,
        "llm_stage_calls": 0,
        "fallback_calls": 0,
        "real_llm_calls": 0,
        "real_llm_tokens": 0,
        "real_llm_ms": 0,
    }


def _drill_label(drill_id: str) -> str:
    drill = drills.get_drill(drill_id)
    if drill is None:
        return drill_id
    return f"{drill_id} ({drill['title']})"


def _run_seed(
    seed: int,
    user_id: str,
    db_path: Path,
    stats: dict[bool, dict[str, Any]],
    recall_times_ms: list[float],
    llm_events: list[dict[str, Any]],
) -> bool:
    """Run one seed's 30 practice and 6 lab_viva sessions. Returns lab flip."""
    rng = random.Random(seed)
    better_by_skill = {
        skill: rng.choice(drills.get_drills(skill))["id"] for skill in SKILLS
    }
    lab_flip = rng.random() < LAB_FLIP_RATE

    # The agent's memory-off path calls Python's module-level random.choice.
    previous_random_state = random.getstate()
    random.seed(seed)
    try:
        last_practice_by_skill: dict[str, dict[str, Any]] = {}

        def run_one(
            session_no: int,
            session_skill: str,
            task_type: str,
            memory_on: bool,
            effective_better: dict[str, str],
            practice_index: int | None,
        ) -> dict[str, Any]:
            before = BASELINE_INPUTS[session_skill]
            events_before = len(llm_events)
            recalls_before = len(recall_times_ms)

            diagnosed = agent.diagnose(
                user_id,
                task_type,
                *before,
                memory=memory_on,
                db_path=db_path,
            )
            if (
                not diagnosed.get("valid")
                or diagnosed.get("skill") != session_skill
                or not diagnosed.get("drill")
                or diagnosed.get("experience_id") is None
            ):
                raise RuntimeError(
                    f"Seed {seed} session {session_no}: diagnose did not return "
                    f"a valid {session_skill} attempt: {diagnosed.get('trace')}"
                )

            drill_id = diagnosed["drill"]["id"]
            better_drill = effective_better[session_skill]
            probability = BETTER_PROB if drill_id == better_drill else WORSE_PROB
            expected_success = rng.random() < probability
            after = (
                SUCCESS_INPUTS[session_skill]
                if expected_success
                else BASELINE_INPUTS[session_skill]
            )

            verified = agent.verify_experience(
                diagnosed["experience_id"],
                user_id,
                *after,
                db_path=db_path,
            )
            if (
                not verified.get("valid")
                or bool(verified.get("success")) != expected_success
            ):
                raise RuntimeError(
                    f"Seed {seed} session {session_no}: verify outcome "
                    f"{verified.get('success')} did not match simulated "
                    f"{expected_success} ({verified.get('trace')})"
                )

            bucket = stats[memory_on]
            bucket["loops"] += 1

            new_recalls = recall_times_ms[recalls_before:]
            bucket["recall_calls"] += len(new_recalls)
            bucket["recall_ms"] += sum(new_recalls)

            new_events = llm_events[events_before:]
            bucket["llm_stage_calls"] += len(new_events)
            for event in new_events:
                if event.get("source") == "llm":
                    bucket["real_llm_calls"] += 1
                    bucket["real_llm_tokens"] += int(event.get("tokens") or 0)
                    bucket["real_llm_ms"] += int(event.get("ms") or 0)
                else:
                    bucket["fallback_calls"] += 1

            session = {
                "session_no": session_no,
                "skill": session_skill,
                "task_type": task_type,
                "memory_on": memory_on,
                "drill_id": drill_id,
                "success": bool(verified["success"]),
            }

            if practice_index is not None:
                previous = last_practice_by_skill.get(session_skill)
                if previous is not None and previous["success"] is False:
                    bucket["repeat_denominator"] += 1
                    if drill_id == previous["drill_id"]:
                        bucket["repeat_numerator"] += 1
                last_practice_by_skill[session_skill] = session

                block_index = practice_index // 10
                block = BLOCKS[block_index]
                block_counts = bucket["blocks"][block]
                block_counts[1] += 1
                if session["success"]:
                    block_counts[0] += 1
            else:
                bucket["lab_total"] += 1
                if session["success"]:
                    bucket["lab_success"] += 1

            return session

        for index in range(PRACTICE_SESSIONS):
            task_type = PRACTICE_TASKS[index % len(PRACTICE_TASKS)]
            skill = SKILLS[index % len(SKILLS)]
            memory_on = rng.random() < 0.5
            run_one(
                session_no=index + 1,
                session_skill=skill,
                task_type=task_type,
                memory_on=memory_on,
                effective_better=better_by_skill,
                practice_index=index,
            )

        lab_better = dict(better_by_skill)
        if lab_flip:
            for skill in SKILLS:
                all_ids = [drill["id"] for drill in drills.get_drills(skill)]
                lab_better[skill] = next(
                    drill_id for drill_id in all_ids if drill_id != better_by_skill[skill]
                )

        for index in range(LAB_SESSIONS):
            skill = SKILLS[index % len(SKILLS)]
            memory_on = rng.random() < 0.5
            run_one(
                session_no=PRACTICE_SESSIONS + index + 1,
                session_skill=skill,
                task_type=LAB_TASK,
                memory_on=memory_on,
                effective_better=lab_better,
                practice_index=None,
            )
    finally:
        random.setstate(previous_random_state)

    return lab_flip


def _set_lesson_updated_at(db_path: Path, lesson_id: int, when: datetime) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE lessons SET updated_at = ? WHERE id = ?",
            (when.isoformat(), lesson_id),
        )
        conn.commit()
    finally:
        conn.close()


def _seed_lesson(
    db_path: Path,
    user_id: str,
    drill_id: str,
    source_task: str,
    wins: int,
    losses: int,
    age_days: int,
    now: datetime,
) -> int:
    lesson: dict[str, Any] | None = None
    for _ in range(wins):
        lesson = db.record_outcome(
            user_id,
            drills.get_drill(drill_id)["skill"],
            drill_id,
            True,
            f"Lesson for {drill_id}",
            source_task,
            db_path=db_path,
        )
    for _ in range(losses):
        lesson = db.record_outcome(
            user_id,
            drills.get_drill(drill_id)["skill"],
            drill_id,
            False,
            None,
            source_task,
            db_path=db_path,
        )
    if lesson is None:
        raise ValueError(f"Lesson {drill_id} has no outcomes")
    _set_lesson_updated_at(
        db_path,
        int(lesson["id"]),
        now - timedelta(days=age_days),
    )
    return int(lesson["id"])


def run_retrieval_evaluation(db_path: Path) -> list[dict[str, Any]]:
    """Run the 10 labelled mixed-lesson situations through recall_lessons."""
    now = datetime.now(timezone.utc)
    results: list[dict[str, Any]] = []

    for case in RETRIEVAL_CASES:
        user_id = f"retrieval-case-{case['case']}"
        skill = case["skill"]
        task_type = case["task_type"]

        for drill_id, source_task, wins, losses, age_days in case["lessons"]:
            _seed_lesson(
                db_path,
                user_id,
                drill_id,
                source_task,
                wins,
                losses,
                age_days,
                now,
            )

        # Add a mixed-skill distractor: strong, recent and same-task, but for
        # another skill, so recall must filter it out.
        other_skill = next(name for name in SKILLS if name != skill)
        other_drill = drills.get_drills(other_skill)[0]["id"]
        _seed_lesson(
            db_path,
            user_id,
            other_drill,
            task_type,
            8,
            0,
            0,
            now,
        )

        recalled, _trace = agent.recall_lessons(
            user_id,
            skill,
            task_type,
            now=now,
            db_path=db_path,
        )
        top = recalled[0]["drill_id"] if recalled else None
        results.append(
            {
                **case,
                "top": top,
                "correct": top == case["expected"],
                "recalled_count": len(recalled),
            }
        )

    return results


def _pct(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return "n/a (0/0)"
    return f"{100.0 * numerator / denominator:.1f}% ({numerator}/{denominator})"


def _avg_recall(bucket: dict[str, Any]) -> str:
    calls = bucket["recall_calls"]
    if calls == 0:
        return "n/a (0 calls)"
    return f"{bucket['recall_ms'] / calls:.3f} ms ({calls} calls)"


def _llm_per_loop(bucket: dict[str, Any]) -> str:
    loops = bucket["loops"]
    if loops == 0:
        return "n/a"
    return (
        f"{bucket['llm_stage_calls'] / loops:.2f} stage calls/loop "
        f"({bucket['llm_stage_calls']} / {loops} loops)"
    )


def _real_llm_summary(bucket: dict[str, Any]) -> str:
    calls = bucket["real_llm_calls"]
    if calls == 0:
        return (
            f"none yet (0 real LLM calls; {bucket['fallback_calls']} rule-fallback "
            "stage calls)"
        )
    tokens = bucket["real_llm_tokens"]
    elapsed_ms = bucket["real_llm_ms"]
    return (
        f"{calls} calls, {tokens} tokens ({tokens / calls:.1f}/call), "
        f"{elapsed_ms} ms ({elapsed_ms / calls:.1f} ms/call)"
    )


def build_report(
    stats: dict[bool, dict[str, Any]],
    retrieval_results: list[dict[str, Any]],
    total_seeds: int,
    flipped_seeds: int,
) -> str:
    on = stats[True]
    off = stats[False]
    retrieval_correct = sum(1 for row in retrieval_results if row["correct"])
    retrieval_total = len(retrieval_results)
    total_loops = on["loops"] + off["loops"]
    total_real_calls = on["real_llm_calls"] + off["real_llm_calls"]
    total_fallback_calls = on["fallback_calls"] + off["fallback_calls"]
    retrieval_rate = _pct(retrieval_correct, retrieval_total)

    lines = [
        "SIMULATED LEARNER",
        "",
        "## Assumptions",
        "",
        (
            "- **75/25:** for each skill, one of the two drills works 75% of the "
            "time and the other works 25% of the time. The better drill is "
            "picked at random for each seed."
        ),
        (
            f"- **{int(LAB_FLIP_RATE * 100)}% flip:** after the 30 practice "
            f"sessions, each seed gets {LAB_SESSIONS} unseen `{LAB_TASK}` "
            "sessions. In 20% of seeds the better drill flips for "
            f"`{LAB_TASK}` (for every skill, the 75% drill becomes the 25% "
            f"drill and vice versa). {flipped_seeds}/{total_seeds} seeds "
            "flipped in this run."
        ),
        (
            f"- **Run:** {total_seeds} seeds × {PRACTICE_SESSIONS} practice "
            f"sessions + {LAB_SESSIONS} `{LAB_TASK}` sessions; practice uses "
            "only `self_intro` and `seminar`, alternating tasks. Skills cycle "
            "`pace → fillers → pauses`; memory on/off is a random 50/50 "
            "choice for every session."
        ),
        (
            "- **Real code:** every session calls `agent.diagnose` and "
            "`agent.verify_experience` against a temporary SQLite database. "
            "Memory off skips recall and picks a drill at random, while still "
            "recording outcomes and lessons, exactly as the app does."
        ),
        (
            "- **Repeated-mistake rate:** among practice attempts where the "
            "previous attempt for the same skill failed, the share of next "
            "attempts that chose that same failed drill. Grouped by the "
            "current session's memory setting."
        ),
        "",
        "## Results: memory on vs memory off",
        "",
        "| Metric | Memory on | Memory off |",
        "| --- | --- | --- |",
        (
            "| 1. Repeated-mistake rate (after a same-skill failure) | "
            f"{_pct(on['repeat_numerator'], on['repeat_denominator'])} | "
            f"{_pct(off['repeat_numerator'], off['repeat_denominator'])} |"
        ),
    ]

    for block in BLOCKS:
        start, end = block
        on_block = on["blocks"][block]
        off_block = off["blocks"][block]
        lines.append(
            f"| 2. Success rate, sessions {start}-{end} | "
            f"{_pct(on_block[0], on_block[1])} | "
            f"{_pct(off_block[0], off_block[1])} |"
        )

    lines.extend(
        [
            (
                "| 3. `lab_viva` success rate (unseen task) | "
                f"{_pct(on['lab_success'], on['lab_total'])} | "
                f"{_pct(off['lab_success'], off['lab_total'])} |"
            ),
            (
                "| 4. Retrieval relevance, top-1 on 10 labelled situations | "
                f"{retrieval_rate} | n/a (memory off skips recall) |"
            ),
            f"| 5a. Average recall time | {_avg_recall(on)} | {_avg_recall(off)} |",
            (
                "| 5b. LLM calls per loop | "
                f"{_llm_per_loop(on)} | {_llm_per_loop(off)} |"
            ),
            (
                "| 5c. Tokens and time from real LLM runs | "
                f"{_real_llm_summary(on)} | {_real_llm_summary(off)} |"
            ),
            "",
            "## Overhead notes",
            "",
            (
                f"- Total loops: {total_loops}. Each loop invokes two LLM "
                "stages through the real agent: `judge_clarity` in diagnose "
                "and `explain_outcome` in verify."
            ),
            (
                f"- Real LLM calls returning `source=\"llm\"`: {total_real_calls}. "
                f"Stage calls using rule-based fallback: {total_fallback_calls}. "
                + (
                    "No real Groq tokens or latency are reported because no "
                    "real LLM runs occurred; tokens/time from real runs: none yet."
                    if total_real_calls == 0
                    else "Tokens and time above are summed from the real LLM "
                    "responses recorded during this run."
                )
            ),
            (
                "- Recall timing is measured with `time.perf_counter()` around "
                "the real `agent.recall_lessons` calls during memory-on "
                "sessions; memory-off sessions make no recall calls."
            ),
            "",
            "## Retrieval relevance labels",
            "",
            "Each case stores two target-skill lessons plus a strong recent "
            "same-task lesson for another skill (mixed memory). "
            f"Top-1 accuracy: {retrieval_rate}.",
            "",
            "| # | Skill | Task | Expected top lesson | Top recalled | Correct | Label |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    for row in retrieval_results:
        lines.append(
            f"| {row['case']} | `{row['skill']}` | `{row['task_type']}` | "
            f"`{_drill_label(row['expected'])}` | "
            f"`{_drill_label(row['top']) if row['top'] else 'none'}` | "
            f"{'yes' if row['correct'] else 'no'} | {row['why']} |"
        )

    lines.append("")
    return "\n".join(lines)


def _temp_dir_parent() -> str | None:
    """Prefer RAM-backed /dev/shm when present: SQLite commits are much faster."""
    shm = Path("/dev/shm")
    if shm.is_dir() and os.access(shm, os.W_OK):
        return str(shm)
    return None


def run_simulation() -> str:
    with tempfile.TemporaryDirectory(
        prefix="orateloop-sim-", dir=_temp_dir_parent()
    ) as temp_dir:
        db_path = Path(temp_dir) / "simulation.db"
        stats = {True: _new_bucket(), False: _new_bucket()}
        recall_times_ms: list[float] = []
        llm_events: list[dict[str, Any]] = []

        original_recall = agent.recall_lessons
        original_judge = llm.judge_clarity
        original_explain = llm.explain_outcome

        def timed_recall(*args: Any, **kwargs: Any) -> Any:
            started = time.perf_counter()
            result = original_recall(*args, **kwargs)
            recall_times_ms.append((time.perf_counter() - started) * 1000.0)
            return result

        def timed_judge(*args: Any, **kwargs: Any) -> dict[str, Any]:
            result = original_judge(*args, **kwargs)
            llm_events.append(result)
            return result

        def timed_explain(*args: Any, **kwargs: Any) -> dict[str, Any]:
            result = original_explain(*args, **kwargs)
            llm_events.append(result)
            return result

        agent.recall_lessons = timed_recall
        llm.judge_clarity = timed_judge
        llm.explain_outcome = timed_explain
        try:
            flipped_seeds = 0
            for seed in range(SEEDS):
                user_id = f"sim-seed-{seed:04d}"
                if _run_seed(
                    seed,
                    user_id,
                    db_path,
                    stats,
                    recall_times_ms,
                    llm_events,
                ):
                    flipped_seeds += 1
        finally:
            agent.recall_lessons = original_recall
            llm.judge_clarity = original_judge
            llm.explain_outcome = original_explain

        retrieval_results = run_retrieval_evaluation(db_path)
        report = build_report(stats, retrieval_results, SEEDS, flipped_seeds)
        RESULTS_PATH.write_text(report, encoding="utf-8")
        return report


def main() -> None:
    report = run_simulation()
    print(report)
    print(f"Saved to {RESULTS_PATH}")


if __name__ == "__main__":
    main()
