# Architecture

This document describes the v0.1.0 prototype. OrateLoop is a single-process FastAPI application that serves a phone-first static PWA and a small JSON API. One SQLite file stores structured memory. The LLM is optional and never computes scores.

## System overview

```mermaid
flowchart TB
    subgraph Browser["Browser (Chrome / Edge)"]
        UI["static/index.html + app.js"]
        Speech["static/speech.js<br/>Web Speech API + pause estimate"]
        Local["localStorage<br/>user_id, consent, memory preference"]
        UI --> Speech
        UI --> Local
    end

    subgraph Server["FastAPI server (127.0.0.1)"]
        API["app/main.py<br/>/api/score, /api/diagnose, /api/verify, /api/user/{id}"]
        Agent["app/agent.py<br/>six-stage learning loop"]
        Metrics["app/metrics.py<br/>metrics, validity, severity, success"]
        Drills["app/drills.py<br/>catalogue, scoring, retirement"]
        LLM["app/llm.py<br/>optional Groq client + rule fallback"]
        DB[("SQLite<br/>orateloop.db")]
        API --> Agent
        Agent --> Metrics
        Agent --> Drills
        Agent --> LLM
        Agent --> DB
    end

    Speech -->|"transcript + duration + pause count"| UI
    UI -->|"JSON requests"| API
    LLM -.->|"optional coaching text"| Groq["Groq API"]
    Speech -.->|"audio for transcription"| Google["Google speech recognition"]
```

- **Audio** stays in the browser for speech recognition.
- **Transcripts** are sent to the server for scoring/feedback but are never written to SQLite.
- **Groq** only writes clarity tips, explanations and lesson wording. It never computes scores, success, causes or drill choices.
- **No API key** means every LLM stage uses deterministic rules.
- **No build step**: plain HTML, CSS and ES modules are served directly.

## The six-stage loop

| Stage | What happens | Code |
| --- | --- | --- |
| OBSERVE | Reject attempts under 20 s or 30 words; compute words per minute, filler rate and long-pause rate. | `app/metrics.py` `compute_metrics`, `attempt_issues` |
| DIAGNOSE | Pick the skill with the highest severity; get an optional clarity/structure rating and tip. | `agent.diagnose`, `metrics.weakest_skill`, `llm.judge_clarity` |
| RECALL | If memory is on, fetch active lessons for the weakest skill and rank them. | `agent.recall_lessons`, `db.get_lessons` |
| DRILL | Choose the best active drill by smoothed win/loss score, retiring weak drills while keeping at least one active. | `drills.choose_drill`, `drills.drill_score` |
| VERIFY | Re-record after the drill; compute the outcome and cause in code. | `agent.verify_experience`, `agent.classify_outcome` |
| LEARN | Save the outcome, create/update the lesson, rewrite stale lessons and archive old versions. | `db.record_outcome`, `db.get_recent_results`, `db.update_lesson_text`, `db.get_lesson_history` |

With memory off, recall is skipped and the drill is chosen at random from the weakest skill's drills. Outcomes and lessons are still recorded, matching the app's comparison mode.

## Scoring in code

All scoring lives in `app/metrics.py`; no prompt can change a score.

### Validity

An attempt is valid only when it is at least **20 seconds** and at least **30 words**.

### Metrics

For a valid attempt with duration `t` seconds:

- `wpm = word_count / (t / 60)`
- `fillers_per_min = filler_total / (t / 60)`
- `long_pauses_per_min = long_pauses / (t / 60)`

Filler matching is whole-word, case-insensitive and transcript-based. Phrases `you know` and `i mean` are matched before single tokens. The fixed list is defined by `FILLER_KEYS`.

### Severity and weakest skill

Each skill gets a severity from 0 to 1:

- **Pace:** distance outside the **110–160 wpm** target divided by 50, clamped to `[0, 1]`.
- **Fillers:** `(fillers_per_min - 3) / 10`, clamped to `[0, 1]`.
- **Pauses:** `(long_pauses_per_min - 2) / 6`, clamped to `[0, 1]`.

The weakest skill is the one with the highest severity. If every severity is zero, no weak skill exists and no experience is created.

### Success and cause

A skill succeeds when it improves by at least **15%**, except pace, which also succeeds immediately if it reaches the 110–160 wpm target range. `classify_outcome` returns a failure cause:

- `no_change` — no improvement on the target skill,
- `small_gain` — improved, but by less than 15%,
- `got_worse` — the target skill got worse,
- `new_weakness` — the target skill improved, but another skill worsened.

### Drill selection

Each drill has a smoothed score:

```text
(wins + 1) / (wins + losses + 2)
```

Higher scores win, with fewer attempts and catalogue order breaking ties. A drill is retired when it has at least 3 losses and a score below 0.3, but the logic never leaves a skill without an active drill.

### Lesson recall

Recall only considers active lessons for the **same skill**, then ranks them by:

```text
2.0 * same_task + min(wins + losses, 10) / 10 + recency
```

`recency` is `1.0` for a lesson updated now and decreases linearly to `0.0` at 30 days old. Lessons from a different task are marked `transferred`. There is no embedding model or vector database.

### Lesson lifecycle

- The first verified experience for a drill creates its lesson text.
- Every verified outcome increments `wins` or `losses`.
- If the two newest verified results for the drill are both failures, the lesson is rewritten, its version is bumped, and the old text plus the reason are archived in `lesson_history`.
- `source_task` stores the latest task for the lesson.

## Data model

SQLite schema (`app/db.py`):

| Table | Purpose |
| --- | --- |
| `experiences` | One row per diagnosed attempt: user, task, weakest skill, drill, before/after metrics, success, cause, timestamps and LLM timing/token counters. |
| `lessons` | One row per `(user, skill, drill)`: lesson text, wins, losses, active flag, latest task, updated time and version. |
| `lesson_history` | Archived lesson versions with the reason and time of each rewrite. |

`experiences.success` stays `NULL` until verification. Invalid attempts never create or modify rows. There is no transcript or audio column.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness check |
| `POST` | `/api/score` | Compute metrics, validity and weakest skill without writing to the database |
| `POST` | `/api/diagnose` | Validate a baseline, pick a drill, recall lessons and start an unverified experience |
| `POST` | `/api/verify` | Score a post-drill attempt, record the outcome and update the lesson |
| `DELETE` | `/api/user/{user_id}` | Delete all experiences, lessons and lesson history for one user |
| `GET` | `/docs` | Interactive OpenAPI documentation |

`/api/verify` returns `404` if the experience is missing or belongs to another user, and `409` if it was already verified. An invalid re-record returns `valid: false` and leaves the experience unverified so the user can retry.

## LLM boundary and failure handling

- Model: `openai/gpt-oss-120b` by default, configurable with `GROQ_MODEL`.
- Timeout: 15 seconds; no retries.
- Prompts treat transcripts and metrics as untrusted data and request strict JSON.
- Scores are validated to integers 1–5; lesson wording must be under 25 words.
- Any error, timeout, missing key, mock mode or invalid JSON falls back to deterministic rules.
- Each stage records milliseconds and total tokens on the experience row.
- The key is read from `.env` / the environment and is never logged or returned.

## Privacy boundaries

| Data | Where it goes | Stored in SQLite? |
| --- | --- | --- |
| Audio | Browser to Google speech recognition | No |
| Transcript | Browser to server for metrics; to Groq when enabled | No |
| Metrics, drill, outcome, cause | Server → SQLite | Yes |
| Lesson text, wins/losses, versions | Server → SQLite | Yes |
| Random user ID, consent flag, memory preference | Browser `localStorage` | No (ID scopes rows) |

## Extension points

- Add a drill in `app/drills.py`; scoring and retirement work automatically.
- Add a metric or skill by extending `app/metrics.py` and `SKILL_METRIC_KEYS`; update prompt payloads and tests.
- Replace the rule-based recall score with another ranker while keeping the `recall_lessons` contract and `transferred` flags.
- Keep the core invariants: no LLM scores, no stored audio/transcripts, no-key fallback, and `textContent` for user text.
