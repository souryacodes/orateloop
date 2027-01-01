# OrateLoop

**An early-stage speaking coach prototype that learns from verified practice.**

[![CI](https://github.com/souryacodes/orateloop/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/souryacodes/orateloop/actions/workflows/ci.yml)
[![Pages](https://github.com/souryacodes/orateloop/actions/workflows/pages.yml/badge.svg?branch=main)](https://github.com/souryacodes/orateloop/actions/workflows/pages.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](requirements.txt)
[![Version](https://img.shields.io/badge/version-0.1.0-6b7280.svg)](CHANGELOG.md)

<p align="center">
  <a href="https://souryacodes.github.io/orateloop/"><img src="docs/badges/live-demo.svg" alt="Live prototype: try OrateLoop" width="224" height="40"></a>
</p>

> **Project status: v0.1.0 — early prototype.** The core loop, tests and simulated evaluation are in place. No classroom pilot has been run, and the API, data schema and interface may change.

OrateLoop is a lightweight AI speaking coach for diploma and college students preparing for self-introductions, seminar talks and laboratory vivas. It measures three observable speaking behaviours, diagnoses one priority skill, recalls relevant lessons from structured memory, prescribes a short drill, verifies whether the next attempt improved, and updates what it remembers.

Assessment and decisions are deterministic. An optional language model writes coaching text only; it never computes a score, outcome or drill choice.

<p align="center">
  <img src="docs/screenshots/live-demo.png" alt="OrateLoop verdict screen with before/after metrics and the Agent Decision Trace" width="820">
</p>

| 3 | 6 | 71 | 0 |
| --- | --- | --- | --- |
| **observed skills:** pace, fillers, pauses | **targeted drills:** two per skill | **automated tests** passing in CI | **audio or transcript columns** in SQLite |

## Contents

- [Overview](#overview)
- [The learning loop](#the-learning-loop)
- [Prototype scope](#prototype-scope)
- [Evaluation](#evaluation)
- [Quick start](#quick-start)
- [API](#api)
- [Architecture](#architecture)
- [Testing and quality](#testing-and-quality)
- [Privacy and security](#privacy-and-security)
- [Limitations and roadmap](#limitations-and-roadmap)
- [Contributing and license](#contributing-and-license)

## Overview

Students preparing for oral assessments often receive a score or generic advice, but not a reliable answer to a more useful question: **did the practice drill improve the next attempt, and can that lesson be reused on another task?**

OrateLoop treats each practice attempt as a small experiment:

1. **Measure** the attempt in code.
2. **Diagnose** the most important weakness.
3. **Recall** a lesson from earlier attempts.
4. **Prescribe** one short drill.
5. **Verify** whether the next attempt improved.
6. **Learn** from the result.

The prototype is intentionally small: FastAPI, SQLite and vanilla HTML/CSS/JavaScript, with no build step, vector database or required API key. It works locally in Chrome or Edge and also runs its Python engine in the browser through Pyodide on GitHub Pages.

## The learning loop

```mermaid
flowchart LR
    O["OBSERVE<br/>measure the attempt"] --> D["DIAGNOSE<br/>find the weakest skill"]
    D --> R["RECALL<br/>rank relevant lessons"]
    R --> DR["DRILL<br/>choose the best active drill"]
    DR --> V["VERIFY<br/>check the next attempt"]
    V --> L["LEARN<br/>save the outcome and update the lesson"]
    L --> O
```

| Stage | What happens |
| --- | --- |
| **Observe** | Reject attempts under 20 s or 30 words; compute words per minute, filler rate and long-pause rate. |
| **Diagnose** | Convert metrics to severities, select the weakest skill and optionally request clarity feedback. |
| **Recall** | With memory on, rank active lessons for the same skill by task match, evidence and recency; flag cross-task transfers. |
| **Drill** | Choose the highest-scoring active drill; retire weak drills while retaining at least one per skill. |
| **Verify** | Compare before and after attempts in code; require a meaningful gain with no new weakness, or success within the pace target. |
| **Learn** | Record wins and losses, create or update the lesson, and rewrite stale lessons with an archived version history. |

With memory off, recall is skipped and the drill is chosen at random; outcomes are still recorded. The **Agent Decision Trace** in the app exposes each stage, the metrics behind it and the chosen drill. Full formulas and data flow are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Prototype scope

| Area | Implementation | Status in v0.1.0 |
| --- | --- | --- |
| **Measurement** | `app/metrics.py` | Implemented for three observable skills. The filler list is fixed and pauses are estimated from browser signals. |
| **Decision loop** | `app/agent.py`, `app/drills.py` | Implemented as six deterministic stages. Lesson rewrites occur after two contradicted outcomes. |
| **Structured memory** | `app/db.py` | Implemented in SQLite: experiences, lessons and version history. No embedding model or vector store. |
| **Coaching text** | `app/llm.py` | Optional Groq calls for clarity tips and lesson wording, with a deterministic rule fallback. |
| **Interface** | `static/` | Phone-first PWA with consent gate, Agent Decision Trace, deletion and sample mode. No accounts or instructor view. |
| **Browser demo** | `scripts/build_pages.py`, `scripts/demo-bridge.js` | The Python engine runs through Pyodide with SQLite in `localStorage`; Groq is disabled. |
| **Evaluation** | `simulate.py`, `RESULTS.md` | Reproducible simulation only. No student cohort or classroom trial has been run. |

## Evaluation

`simulate.py` runs the real `agent.diagnose` and `agent.verify_experience` functions against a temporary SQLite database. The learner is **simulated**: each skill has one drill that works 75% of the time and one that works 25% of the time, and 39 of 200 seeds flip the better drill for the unseen task. Memory is randomly on or off for each session.

**Run:** 200 seeds × 30 practice sessions + 6 unseen `lab_viva` sessions; 7,200 loops in total.

| Metric | Memory on | Memory off |
| --- | --- | --- |
| Repeated-mistake rate (lower is better) | 32.8% (363 / 1,106) | 49.7% (546 / 1,098) |
| Success, sessions 1–10 | 58.8% (576 / 980) | 57.3% (584 / 1,020) |
| Success, sessions 11–20 | 68.1% (708 / 1,039) | 49.8% (479 / 961) |
| Success, sessions 21–30 | 70.1% (696 / 993) | 51.9% (523 / 1,007) |
| Success, unseen `lab_viva` | 63.4% (387 / 610) | 49.0% (289 / 590) |
| Retrieval relevance, top-1 on 10 labelled situations | 100.0% (10 / 10) | Not applicable |
| Mean recall latency | 0.916 ms over 3,622 calls | Not applicable |

**How to read these results**

- These are **simulated** results, not evidence of student learning gains. The full assumptions and retrieval labels are in [`RESULTS.md`](RESULTS.md).
- The 10 retrieval cases are hand-labelled and were written alongside the ranking rules; 10/10 is a sanity check, not an independent benchmark.
- Recall timing was measured on a temporary, memory-backed SQLite database where available; disk-backed storage will be slower.
- No real LLM calls occurred: all 14,400 optional LLM stages used the rule-based fallback. Real latency and token cost remain unmeasured.

Regenerate the results with:

```bash
.venv/bin/python simulate.py
```

## Quick start

**Live prototype:** <https://souryacodes.github.io/orateloop/> — no install or API key. It includes a labelled sample mode for browsers without a microphone.

For the full FastAPI backend and local SQLite memory, Python 3.11+ is required:

```bash
git clone https://github.com/souryacodes/orateloop.git
cd orateloop
python3 scripts/run_local.py
```

| Platform | Command |
| --- | --- |
| Linux / macOS | `python3 scripts/run_local.py` |
| Windows PowerShell | `py -3 scripts\run_local.py` |
| Android Termux | `python scripts/run_local.py` |

The launcher creates `.venv`, installs pinned dependencies, copies `.env.example` to `.env` if needed and starts <http://127.0.0.1:8000>. Open the app in Chrome or Edge for microphone capture.

<details>
<summary>Manual setup and configuration</summary>

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
cp .env.example .env               # Windows: Copy-Item .env.example .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | empty | Optional Groq key. Empty means deterministic rule-based coaching only. |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model used for optional clarity and outcome text. |
| `MOCK_LLM` | `1` in `.env.example` | `1` forces rules; set `0` to allow Groq calls when a key is present. |
| `ORATELOOP_DB` | `orateloop.db` | SQLite file path. The default is created in the project root and ignored by git. |

The app works with no key. API keys belong only in `.env`, which is ignored by git.

</details>

Detailed Linux, Windows, Android, Termux and troubleshooting instructions are in [`docs/SETUP.md`](docs/SETUP.md).

## API

Interactive documentation is available at <http://127.0.0.1:8000/docs> while the server is running.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness check |
| `POST` | `/api/score` | Compute metrics, validity, weakest skill and severity without writing to the database |
| `POST` | `/api/diagnose` | Validate a baseline, recall lessons, choose a drill and start an unverified experience |
| `POST` | `/api/verify` | Score the post-drill attempt, record the outcome and update the lesson |
| `DELETE` | `/api/user/{user_id}` | Delete that user's experiences, lessons and lesson history |
| `GET` | `/docs` | OpenAPI documentation generated from the schema |

`/api/verify` returns `404` for a missing or wrong-user experience and `409` if the experience was already verified. An invalid attempt leaves the experience unverified so the learner can retry.

## Architecture

```text
orateloop/
├── app/
│   ├── main.py       # FastAPI routes and static serving
│   ├── agent.py      # observe → diagnose → recall → drill → verify → learn
│   ├── metrics.py    # deterministic metrics, validity and outcome logic
│   ├── drills.py     # drill catalogue, scoring and retirement
│   ├── db.py         # SQLite schema, lessons and version history
│   └── llm.py        # optional Groq calls and rule fallback
├── static/           # phone-first PWA frontend
├── scripts/          # local launcher, Pyodide bridge and Pages build
├── tests/            # 71 unit and API tests
├── docs/             # architecture, setup guide and screenshots
├── simulate.py       # reproducible simulation harness
├── RESULTS.md        # measured simulation output
└── .github/          # CI, Pages deployment, Dependabot and templates
```

Design notes, scoring formulas, database schema and privacy boundaries are documented in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Testing and quality

```bash
make check        # Ruff, compileall, JavaScript syntax, innerHTML guard, pytest
make test         # pytest -q (71 tests)
make simulate     # rewrites RESULTS.md using the real agent loop
```

The frontend guard rejects `innerHTML` under `static/`. CI runs the same checks on Python 3.11, 3.12 and 3.13, and smoke-tests the launcher on Ubuntu and Windows. The Pages workflow rebuilds the browser prototype from `main`.

Browser speech capture is exercised manually through `static/speech-test.html` and the API/UI contract tests; there is no complete browser end-to-end test suite yet.

## Privacy and security

- Before the first recording, the consent gate states that the user must be 18+, that Chrome sends audio to Google for transcription, that transcript text may be sent to Groq when enabled, and that only scores and lessons are stored.
- Audio remains in the browser for speech recognition. Transcript text is sent in the request for scoring/feedback, but it is never written to SQLite.
- SQLite stores metrics, drill choices, outcomes, lesson text and version history. Browser `localStorage` stores the random user ID, consent flag, memory preference and the last failed-drill note.
- **Delete my data** removes the user's experiences, lessons and lesson history from SQLite and clears local browser state. Deletion is not authenticated and the app is intended for local or trusted use.
- The app works without an API key; `.env` is ignored by git and `.env.example` contains no secrets.

Report vulnerabilities privately as described in [`SECURITY.md`](SECURITY.md). Do not open a public issue containing exploit details, transcripts, keys or personal data.

## Limitations and roadmap

**Current limitations**

- **Simulated evidence only.** There has been no classroom or student pilot; learning gains remain unproven.
- **Narrow measurement.** Only pace, filler words and long pauses are observed. Filler detection uses a fixed list, and long pauses are estimated rather than measured from raw audio.
- **Browser dependency.** Live speech capture uses the Chrome/Edge Web Speech API and may require an internet connection. Firefox and Safari are not supported for capture.
- **Lightweight identity.** The user ID is a random value in `localStorage`; the delete endpoint trusts it. There are no accounts or roles.
- **Not an offline PWA.** The app has a manifest and icons but no service worker. The hosted browser build also requires a network connection for Pyodide on first use.
- **Unbenchmarked optional LLM path.** Real Groq latency, cost and output quality have not been measured.

**Next steps**

1. **Validate** — run a supervised pre/post pilot with diploma or college students, collect independent relevance ratings, and benchmark optional LLM latency and cost.
2. **Extend** — add richer coaching signals, configurable filler lists and additional practice tasks while keeping assessment deterministic.
3. **Scale** — add secure accounts, an instructor view, offline support and exportable progress reports if a pilot justifies them.
4. **Research** — compare memory ranking, forgetting and transfer policies against larger labelled datasets and real learner outcomes.

## Contributing and license

- Read [`CONTRIBUTING.md`](CONTRIBUTING.md) for setup, invariants and the pull-request checklist.
- Report security issues privately using [`SECURITY.md`](SECURITY.md).
- Participation follows the [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
- Release history is in [`CHANGELOG.md`](CHANGELOG.md).

FastAPI, SQLite and the Python standard library form the runtime. Chrome Web Speech API / Google speech recognition and the Groq API are third-party services subject to their own terms and privacy policies.

MIT License © 2026 Sourya Goteti. See [`LICENSE`](LICENSE).
