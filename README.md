# OrateLoop

AI speaking coach built for the **LearningPanda National AI Agents Hackathon 2026** — **Track 2: Agent Memory, Continual Learning and Orchestration**, problem statement **PS07: AI Agents That Learn From Experience and Mistakes** ([official problem statements](https://www.learningpanda.ai/hackathon)).

Self-introduction, seminar talk and lab viva practice for diploma and college students. The agent measures a recording, diagnoses one weak skill, recalls relevant lessons, prescribes a drill, verifies the next attempt and learns from the result. No model retraining: feedback is stored as structured lessons in SQLite.

FastAPI · SQLite · vanilla HTML/CSS/JS · Chrome Web Speech API · Groq (optional, with rule-based fallback)

## Problem and solution

**Problem.** Students preparing for self-introductions, seminars and lab vivas get generic speaking advice and have no reliable way to see whether a practice drill actually improved their next attempt. A one-off score does not remember what was tried, what failed or what worked for that student on another task.

**Solution.** orateloop runs an explicit observe → diagnose → recall → drill → verify → learn loop. Scores (words per minute, filler-word rate, long-pause rate) are computed in code, never by an LLM. The app records each outcome, identifies a cause, writes or updates a lesson, and uses that structured memory on the next attempt. Memory can be switched off to compare against random drill selection. The same loop transfers lessons between self-intro, seminar and lab-viva tasks. It works without any API key using deterministic rule-based coaching text; only optional clarity tips, explanations and lesson wording use Groq.

## PS07 expected capabilities

Official PS07 wording is quoted in the first column.

| PS07 expected capability | File and function | Status | Evidence (test or result) |
| --- | --- | --- | --- |
| Record successful and unsuccessful task executions | `app/agent.py` `verify_experience`, `classify_outcome`; `app/metrics.py` `is_success`; `app/db.py` `finish_experience` | Done | `tests/test_agent.py::test_diagnose_and_verify_api`, `test_agent_uses_llm_results_and_saves_time_and_tokens`; `tests/test_db.py::test_start_and_finish_experience`, `test_finish_experience_failure_stores_zero` |
| Identify mistakes and their underlying causes | `app/agent.py` `classify_outcome`, `_improved`, `_worsened` | Done (heuristic: `no_change`, `got_worse`, `small_gain`, `new_weakness`) | `tests/test_agent.py::test_failure_cause_classification`, `test_verify_new_weakness_cause_in_experience_and_response` |
| Generate reusable lessons from previous experiences | `app/llm.py` `explain_outcome`, `_rule_outcome`; `app/agent.py` `verify_experience`, `_distinct_lesson_text` | Done | `tests/test_llm.py::test_explain_outcome_accepts_valid_llm_json`, `test_explain_outcome_rejects_long_lesson_and_uses_rules`, `test_explain_outcome_forced_error_uses_rules`; `tests/test_agent.py::test_agent_loop_uses_rule_fallback_when_groq_fails` |
| Maintain a structured experience memory | `app/db.py` `_connection`, `start_experience`, `finish_experience`, `record_outcome`, `get_lessons`, `update_lesson_text`, `get_lesson_history` | Done | `tests/test_db.py::test_schema_columns`, `test_record_outcome_upserts_unique_lesson`, `test_get_lessons_filters_by_user_skill_and_active`, `test_update_lesson_text_bumps_version_and_archives_history`, `test_delete_user_removes_only_that_users_data` |
| Retrieve relevant lessons for new tasks | `app/agent.py` `recall_lessons`; `app/db.py` `get_lessons` | Done (skill filter + task/evidence/recency score) | `tests/test_agent.py::test_recall_ranking_transfer_and_trace_scores`, `test_lessons_transfer_to_unseen_task_type`, `test_memory_false_skips_recall_and_chooses_random_drill`; `RESULTS.md` retrieval relevance 100.0% (10/10) |
| Modify future plans based on previous outcomes | `app/drills.py` `choose_drill`, `drill_score`, `set_lesson_active`; `app/agent.py` `diagnose`; `static/app.js` `renderDiagnosis` (next-session note) | Done (next-drill choice only) | `tests/test_agent.py::test_after_one_failure_next_diagnose_chooses_other_drill`; `tests/test_drills.py::test_choose_drill_retires_low_score_drill`, `test_choose_drill_never_leaves_skill_without_active_drill`; `RESULTS.md` repeated-mistake rate 32.8% vs 49.7% |
| Update outdated or incorrect lessons | `app/agent.py` `verify_experience`, `_distinct_lesson_text`; `app/db.py` `get_recent_results`, `update_lesson_text`, `get_lesson_history` | Done (rewrites after 2 contradicted results) | `tests/test_agent.py::test_contradicted_lesson_gets_new_version_and_history`; `tests/test_db.py::test_update_lesson_text_bumps_version_and_archives_history` |
| Transfer learned strategies to related but unseen tasks | `app/agent.py` `recall_lessons` (`same_task`, `transferred`), `diagnose`; `static/app.js` `renderRecalled` | Done (same-skill transfer heuristic) | `tests/test_agent.py::test_recall_ranking_transfer_and_trace_scores`, `test_lessons_transfer_to_unseen_task_type`; `RESULTS.md` `lab_viva` success rate 63.4% vs 49.0% |

## Metrics

Official PS07 evaluation metrics are mapped to the values copied from [`RESULTS.md`](RESULTS.md). The learner is **simulated** (each skill has a better drill that works 75% of the time and a worse drill that works 25%, with a 20% `lab_viva` flip), but every session calls the real `agent.diagnose` and `agent.verify_experience` against a temporary SQLite database.

| # | PS07 evaluation metric | `RESULTS.md` metric | Memory on | Memory off | Type |
| --- | --- | --- | --- | --- | --- |
| 1 | Reduction in repeated mistakes | Repeated-mistake rate (after a same-skill failure) | 32.8% (363/1106) | 49.7% (546/1098) | Simulated learner |
| 2 | Improvement in task completion rate over time | Success rate | Sessions 1-10: 58.8% (576/980)<br>Sessions 11-20: 68.1% (708/1039)<br>Sessions 21-30: 70.1% (696/993) | Sessions 1-10: 57.3% (584/1020)<br>Sessions 11-20: 49.8% (479/961)<br>Sessions 21-30: 51.9% (523/1007) | Simulated learner |
| 3 | Generalization to unseen tasks | `lab_viva` success rate (unseen task) | 63.4% (387/610) | 49.0% (289/590) | Simulated learner |
| 4 | Memory retrieval relevance | Retrieval relevance, top-1 on 10 labelled situations | 100.0% (10/10) | n/a (memory off skips recall) | Simulated cases, hand-labelled |
| 5 | Additional computational overhead | Overhead | 5a. Average recall time: 0.916 ms (3622 calls)<br>5b. LLM calls per loop: 2.00 stage calls/loop (7244 / 3622 loops)<br>5c. Tokens and time from real LLM runs: none yet (0 real LLM calls; 7244 rule-fallback stage calls) | 5a. Average recall time: n/a (0 calls)<br>5b. LLM calls per loop: 2.00 stage calls/loop (7156 / 3578 loops)<br>5c. Tokens and time from real LLM runs: none yet (0 real LLM calls; 7156 rule-fallback stage calls) | Real measurements during the simulation run; no real LLM run yet |

The 10 retrieval labels are in `RESULTS.md` and `simulate.py` (`RETRIEVAL_CASES`) so the labels can be checked independently.

## Loop

```mermaid
flowchart LR
    O["OBSERVE<br/>record attempt, compute metrics in code"] --> D["DIAGNOSE<br/>find weakest skill"]
    D --> R["RECALL<br/>rank active lessons for skill and task"]
    R --> DR["DRILL<br/>choose best active drill"]
    DR --> V["VERIFY<br/>compute outcome and cause in code"]
    V --> L["LEARN<br/>save outcome, write/update lesson, archive old version"]
    L --> O
```

The **Agent Decision Trace** panel in the app shows these same six stages with the real metrics, scores and chosen drill.

## Setup on Linux

Tested with Python 3 and SQLite from the standard library; no Docker, Node build step, local model or vector database.

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip adb

cd ~/orateloop
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Optional: create local settings. .env is ignored by git.
cp .env.example .env
# Without a key (or with MOCK_LLM=1) the app uses the rule-based fallback.
# To use Groq, set GROQ_API_KEY=your_key and MOCK_LLM=0 in .env.

uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000> in Chrome or Edge, accept the consent screen and allow microphone access. Chrome's speech recognition sends audio to Google; transcript text is sent to Groq for feedback only when Groq is configured. The app stores only metrics, drills and lessons; no audio or transcripts are stored.

Run the checks:

```bash
.venv/bin/pytest -q          # 54 tests
.venv/bin/python simulate.py # regenerates RESULTS.md
```

### Phone over USB port forwarding

USB port forwarding lets the phone open the laptop server at its own `localhost` (a secure context for Chrome speech recognition) without exposing the server on Wi-Fi.

1. On the Android phone, enable **Developer options** (tap **Build number** seven times), turn on **USB debugging**, connect the USB cable and approve the RSA debugging prompt.
2. On the laptop, keep the server running on port 8000 (`uvicorn app.main:app --host 127.0.0.1 --port 8000`).
3. Forward the port over USB:

```bash
adb devices
adb reverse tcp:8000 tcp:8000
adb reverse --list
```

4. On the phone, open <http://localhost:8000> in Chrome. Use **Add to Home screen** to install the PWA shell (`manifest.webmanifest` and 192/512 px icons).
5. Remove the forwarding when finished:

```bash
adb reverse --remove tcp:8000
```

If `adb devices` shows `unauthorized`, unplug/replug and approve the prompt; if it shows `offline`, run `adb kill-server` then `adb start-server`. The phone still needs an internet connection for Chrome's Google speech recognition.

## Limitations

- **Small data.** `RESULTS.md` comes from a synthetic learner (200 seeds × 30 practice sessions + 6 `lab_viva` sessions, 75/25 drill success and 20% task flip), not from real students. The 10 retrieval cases are hand-labelled and were authored alongside the ranking rules, so 10/10 is a sanity check, not an independent benchmark. There are no real LLM token or latency measurements yet; the simulation used the rule-based fallback (`0 real LLM calls`).
- **Filler detection.** Only the fixed list in `app/metrics.py` is detected: `um`, `uh`, `hmm`, `basically`, `actually`, `literally`, `like`, `you know`, `i mean`. Matching is whole-word/case-insensitive and transcript-based; other fillers are missed, and words such as "like" or "actually" can be false positives when used with their literal meaning.
- **Browser speech.** `static/speech.js` uses the browser Web Speech API, which is supported in Chrome/Edge and may require an internet connection because audio goes to Google. Firefox/Safari and some embedded browsers are not supported. On Android, `continuous` is off and recognition restarts between segments; transcript accuracy affects every metric. Only metrics and lesson text are persisted, never audio or transcripts.
- **Phone pause estimate.** On Android, long pauses are estimated from gaps between final recognition results (`pauseSource="gaps"`, 2-second threshold), not from raw audio. On laptop, an analyser estimates silence with RMS threshold `0.02` over 2 seconds (`pauseSource="analyser"`), with gap estimation as fallback. Both are approximations affected by microphone level, background noise and recognition timing.
- **Other scope gaps.** Only pace, filler words and long pauses are measured; scores are coaching heuristics, not clinical or exam certification. "Changing plans" is next-drill selection, not a multi-session curriculum. Stale-lesson rewrite triggers after 2 consecutive failures for a drill. There is no semantic embedding model or vector database by design. The PWA has a manifest and icons but no service worker, so it is not an offline app. There is no account login; user identity is a random ID in `localStorage`, and the delete endpoint trusts that `user_id`. Browser speech capture is exercised through `static/speech-test.html`, not a full automated browser test suite.

## Privacy

- Before the first recording, the consent screen requires the user to confirm **18+ only**, that Chrome sends audio to Google for transcription, that transcript text goes to Groq for feedback, and that only scores and lessons are stored.
- Recordings are processed in the browser for the live transcript. The app never sends or stores audio on the server. Transcript text arrives in the request payload for scoring/feedback, is not written to SQLite, and is not persisted. Groq receives transcript text when configured; Google receives audio through Chrome speech recognition.
- SQLite stores only experiences (metrics, skill, drill, success, cause, timestamps, LLM usage counts), lessons (drill, skill, lesson text, wins/losses, active flag, source task, version, updated time) and lesson history (old text versions and reasons). Browser `localStorage` stores the random user ID, consent flag, memory preference and the last failed drill note.
- The footer **Delete my data** action calls `DELETE /api/user/{user_id}`, deletes that user's experiences, lessons and lesson history, and clears `localStorage`. Deletion is not authenticated, so deploy behind authentication or on a trusted local network.
- The Groq API key belongs only in `.env`, which is ignored by git; `.env.example` has no real key. The app works with no key.

## Third-party notices

Direct dependencies and their licences (from package metadata):

- FastAPI — MIT
- Starlette — BSD-3-Clause
- Uvicorn — BSD-3-Clause
- Pydantic — MIT
- Groq Python SDK — Apache-2.0
- python-dotenv — BSD-3-Clause
- httpx2 / httpcore2 — BSD-3-Clause
- pytest — MIT

Transitive dependencies remain under their own licences. Chrome Web Speech API / Google speech recognition and the Groq API are third-party services subject to their own terms and privacy policies. PWA icons are generated locally by `scripts/make_icons.py` using only the Python standard library.

## Licence

MIT Licence © 2026 Sourya Goteti. See [`LICENSE`](LICENSE).

## Hackathon submission notes

- **Event:** LearningPanda National AI Agents Hackathon 2026 (21–27 Dec 2026).
- **Selected problem statement:** Track 2, PS07 — AI Agents That Learn From Experience and Mistakes.
- **Public GitHub repository:** <https://github.com/souryacodes/orateloop>.
- **AI coding tools:** declared under "AI tools used".
- **Demo video:** the hackathon requires a 2–3 minute demo video submitted with the public repository; it is uploaded separately from this repo.

## AI tools used

- **OpenCode** (DeepSeek V4.1 Flash 1214 Free) — implementation, tests, simulation and README.
- **Claude** — planning and prompts.
