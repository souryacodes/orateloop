# OrateLoop

**A self-improving AI speaking coach that learns from every attempt.**
Built for the **LearningPanda National AI Agents Hackathon 2026** — **Track 2: Agent Memory, Continual Learning and Orchestration**, problem statement **PS07: AI Agents That Learn From Experience and Mistakes** ([official problem statements](https://www.learningpanda.ai/hackathon)).

<p align="center">
  <a href="https://souryacodes.github.io/orateloop/"><img src="docs/badges/live-demo.svg" alt="Live demo: try OrateLoop" width="224" height="40"></a>
  &nbsp;
  <a href="https://souryacodes.github.io/orateloop/demo/"><img src="docs/badges/demo-video.svg" alt="Demo video: watch 2:00" width="224" height="40"></a>
</p>

<p align="center">
  <a href="https://github.com/souryacodes/orateloop/actions/workflows/ci.yml"><img src="https://github.com/souryacodes/orateloop/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="https://github.com/souryacodes/orateloop/actions/workflows/pages.yml"><img src="https://github.com/souryacodes/orateloop/actions/workflows/pages.yml/badge.svg?branch=main" alt="Pages deployment"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="MIT license"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.11+"></a>
  <a href="https://www.learningpanda.ai/hackathon"><img src="https://img.shields.io/badge/LearningPanda-PS07-0f766e" alt="LearningPanda PS07"></a>
</p>

<p align="center">
  <img src="docs/screenshots/consent.png" alt="OrateLoop consent screen on a phone" width="300">
  &nbsp;&nbsp;
  <img src="docs/screenshots/app.png" alt="OrateLoop task selection screen on a phone" width="300">
</p>

OrateLoop helps diploma and college students practise **self-introductions, seminar talks and lab vivas**. It measures an attempt, diagnoses one weak skill, recalls relevant lessons, prescribes a drill, verifies the next attempt and learns from the result — with **no model retraining**. Memory lives as structured, versioned lessons in SQLite. The backend works without any API key using deterministic rule-based coaching.

FastAPI · SQLite · vanilla HTML/CSS/JS · Chrome Web Speech API · Groq (optional, with rule-based fallback)

**Try it:** [Live app](https://souryacodes.github.io/orateloop/) · [Demo video (2:00)](https://souryacodes.github.io/orateloop/demo/) · [Run locally](#run-locally)

## Highlights

- **Scores are computed in code, never by an LLM.** Pace, filler rate, pause rate, success, failure cause, lesson recall and drill choice are deterministic.
- **A real memory loop, not a chat transcript.** Outcomes create lessons with win/loss records, version history, automatic retirement of weak drills and rewrites when evidence contradicts a lesson.
- **Transfer to unseen tasks.** Lessons for a skill transfer from `self_intro` and `seminar` to `lab_viva` using same-task, evidence and recency scoring.
- **Privacy by design.** Consent gate, no stored audio or transcripts, and one-action deletion of all stored metrics, lessons and history.
- **Phone-first PWA.** Works on a Linux/Windows/macOS laptop, on an Android phone over USB port forwarding or on-device with Termux, with an Agent Decision Trace showing every stage.
- **Measured like an experiment.** `simulate.py` runs the real agent loop against a temporary SQLite database, with memory on/off comparison and five PS07 metrics.

## Contents

- [Live demo](#live-demo)
- [Problem and solution](#problem-and-solution)
- [The loop](#the-loop)
- [Run locally](#run-locally)
- [PS07 expected capabilities](#ps07-expected-capabilities)
- [Evaluation results](#evaluation-results)
- [API](#api)
- [Architecture and repository layout](#architecture-and-repository-layout)
- [Testing and quality checks](#testing-and-quality-checks)
- [Privacy](#privacy)
- [Limitations](#limitations)
- [Contributing, security and licence](#contributing-security-and-licence)
- [Hackathon submission notes](#hackathon-submission-notes)
- [AI tools used](#ai-tools-used)

## Live demo

**Open the app:** <https://souryacodes.github.io/orateloop/> — no install, sign-up or API key.

The GitHub Pages build serves the same phone-first PWA frontend and runs this repository's own Python engine (`app/metrics.py`, `app/drills.py`, `app/db.py`, `app/llm.py`, `app/agent.py`) directly in the browser with [Pyodide](https://pyodide.org/). A small bridge replaces FastAPI and answers the same `/api/health`, `/api/score`, `/api/diagnose`, `/api/verify` and `DELETE /api/user/{user_id}` calls, so the live demo is the real agent loop rather than a mock-up.

- **Real loop, real code.** Scores, drill selection, outcome classification, lesson updates and every Agent Decision Trace step come from the Python modules in this repository.
- **No microphone? Use sample mode.** One click switches speech capture to two built-in example attempts (about 20 s each) so anyone can watch the full observe → diagnose → recall → drill → verify → learn loop. It is clearly labelled as sample mode, and the scores still come from the real engine.
- **Local and disposable.** The demo SQLite database lives in browser `localStorage`; **Delete my data** removes that user's rows and clears local storage. Groq is disabled in the browser build, so coaching text uses the deterministic rule-based fallback.
- **Best with a microphone in Chrome or Edge** on desktop or Android. Speech recognition is a browser feature (see [Limitations](#limitations)); sample mode needs only a modern browser with WebAssembly and `sqlite3`.

The site is rebuilt from `main` by [`.github/workflows/pages.yml`](.github/workflows/pages.yml) whenever the repository changes. Prefer your own machine, the FastAPI backend or Groq feedback? Follow [Run locally](#run-locally) on Linux, Windows or Android.

<p align="center">
  <img src="docs/screenshots/live-demo.png" alt="OrateLoop live demo: verdict screen with before/after metrics and Agent Decision Trace" width="820">
</p>

## Problem and solution

**Problem.** Students preparing for self-introductions, seminars and lab vivas get generic speaking advice and have no reliable way to see whether a practice drill actually improved their next attempt. A one-off score does not remember what was tried, what failed or what worked for that student on another task.

**Solution.** OrateLoop runs an explicit **observe → diagnose → recall → drill → verify → learn** loop. Scores (words per minute, filler-word rate and long-pause rate) are computed in code, never by an LLM. The app records each outcome, identifies a cause, writes or updates a lesson, and uses that structured memory on the next attempt. Memory can be switched off to compare against random drill selection. The same loop transfers lessons between self-intro, seminar and lab-viva tasks. It works without any API key using deterministic rule-based coaching text; only optional clarity tips, explanations and lesson wording use Groq.

## The loop

```mermaid
flowchart LR
    O["OBSERVE<br/>record attempt, compute metrics in code"] --> D["DIAGNOSE<br/>find weakest skill"]
    D --> R["RECALL<br/>rank active lessons for skill and task"]
    R --> DR["DRILL<br/>choose best active drill"]
    DR --> V["VERIFY<br/>compute outcome and cause in code"]
    V --> L["LEARN<br/>save outcome, write/update lesson, archive old version"]
    L --> O
```

| Stage | What happens in the app |
| --- | --- |
| **OBSERVE** | Reject attempts under 20 s or 30 words; compute WPM, filler rate and long-pause rate. |
| **DIAGNOSE** | Pick the skill with the highest severity; get an optional clarity/structure tip. |
| **RECALL** | If memory is on, rank active lessons for the weakest skill. Memory off skips recall. |
| **DRILL** | Select the highest-scoring active drill; retire weak drills while always keeping one active. |
| **VERIFY** | Compare before/after in code; require at least 15% improvement (or hitting the pace target) and check for a new weakness. |
| **LEARN** | Save the outcome, update wins/losses, create or rewrite the lesson and archive old versions. |

The **Agent Decision Trace** panel in the app shows these same six stages with the real metrics, scores and chosen drill. Detailed formulas and data flow are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Run locally

Prefer not to install anything? [Open the live demo](https://souryacodes.github.io/orateloop/) first. The steps below run the full FastAPI backend, SQLite memory and PWA locally. **Python 3.11+** is required; Chrome or Edge is recommended for speech recognition. No Docker, Node build step, local model, vector database or paid service is needed.

| Platform | Recommended path | One-command start |
| --- | --- | --- |
| [Linux](#linux-and-macos) | Terminal + Python 3.11+ | `python3 scripts/run_local.py` |
| [Windows 10/11](#windows-1011-powershell) | PowerShell + Python 3.11+ | `py -3 scripts\run_local.py` |
| [macOS](#linux-and-macos) | Terminal + Python 3.11+ | `python3 scripts/run_local.py` |
| [Android](#android) | Phone + laptop over USB (recommended) or Termux on-device | `python scripts/run_local.py` (auto-detects Termux) |

### One-command setup (all platforms)

Clone once:

```bash
git clone https://github.com/souryacodes/orateloop.git
cd orateloop
```

The same launcher works on every platform, with or without `make`. It checks Python 3.11+, creates or repairs `.venv`, installs the pinned dependencies (cached by a requirements hash), copies `.env.example` to `.env` if it is missing (never overwriting an existing `.env`), checks that the port is free and starts <http://127.0.0.1:8000>:

| Shell | Command |
| --- | --- |
| Linux / macOS | `python3 scripts/run_local.py` |
| Windows PowerShell or cmd | `py -3 scripts\run_local.py` |
| Android Termux | `python scripts/run_local.py` (Termux is detected automatically) |

Open <http://127.0.0.1:8000> in Chrome or Edge, accept the consent screen and allow microphone access. Press `Ctrl+C` in the terminal to stop the server.

| Flag | Purpose |
| --- | --- |
| `--dev` | Install `requirements-dev.txt` (pytest, Ruff and simulator tools) |
| `--port 8001` | Use another port when 8000 is busy |
| `--host 0.0.0.0` | Listen on a trusted LAN only (microphone still needs localhost or HTTPS) |
| `--reinstall` | Force a fresh dependency install |
| `--setup-only` | Prepare `.venv`, dependencies and `.env`, then exit |
| `--no-venv` | Use the current Python interpreter instead of `.venv` (automatic on Termux) |

### Linux and macOS

**macOS (Homebrew)**

```bash
brew install python git
```

**Ubuntu / Debian**

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git
```

**Fedora**

```bash
sudo dnf install -y python3 python3-pip git
```

Then run the [one-command launcher](#one-command-setup-all-platforms), or set up manually:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt   # or requirements.txt for runtime only
cp .env.example .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

With `make` on Linux/macOS: `make install` (or `make install-runtime`), `make run`, `make check`. `make run` also uses the launcher, so it repairs a missing `.venv` and installs dependencies when needed.

### Windows 10/11 (PowerShell)

Install Python 3.11+ and Git, then reopen PowerShell so `py` is on `PATH`:

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Git.Git
```

Clone and run the launcher:

```powershell
git clone https://github.com/souryacodes/orateloop.git
cd orateloop
py -3 scripts\run_local.py
```

Manual equivalent without the launcher:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

If PowerShell blocks `Activate.ps1`, either allow scripts for this window only (`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`) or skip activation and call `.\.venv\Scripts\python.exe` directly. The [one-command launcher](#one-command-setup-all-platforms) avoids activation entirely. On Windows, replace `python3` with `py -3` and `cp` with `Copy-Item` for any other README commands.

Verify from a second PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

### Android

OrateLoop works on Android in two ways. Use **Option A** for the smoothest live microphone session (the backend runs on a laptop and the phone opens it over USB); use **Option B** when you want to run everything on the phone with no laptop.

#### Option A - Android phone + laptop over USB (Linux, macOS or Windows)

`adb reverse` maps the phone's `localhost:8000` to the laptop's local FastAPI server over the USB cable, so no Wi-Fi or firewall rule is needed and Chrome keeps a secure `localhost` context for speech recognition.

1. On the phone, enable **Developer options** (tap **Build number** seven times), turn on **USB debugging**, connect the USB cable and approve the RSA debugging prompt.
2. Install `adb` on the laptop:
   - **Ubuntu / Debian:** `sudo apt install -y adb`
   - **Fedora:** `sudo dnf install -y android-tools`
   - **macOS:** `brew install android-platform-tools`
   - **Windows PowerShell:** `winget install -e --id Google.PlatformTools`, then reopen PowerShell (or download [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) and add the folder to `PATH`).
3. Start the server on port 8000 with the [one-command launcher](#one-command-setup-all-platforms): `python3 scripts/run_local.py` on Linux/macOS or `py -3 scripts\run_local.py` on Windows.
4. Confirm the phone is connected and forward the port:

```bash
adb devices
adb reverse tcp:8000 tcp:8000
adb reverse --list
```

5. On the phone, open <http://localhost:8000> in Chrome. Use Chrome's menu -> **Add to Home screen** to install the PWA. The phone still needs internet for Chrome's Google speech recognition.
6. Remove the forwarding when finished:

```bash
adb reverse --remove tcp:8000
```

If port 8000 is busy on the laptop, start OrateLoop with `--port 8001` and run `adb reverse tcp:8001 tcp:8001`, then open `http://localhost:8001` on the phone. If `adb devices` shows `unauthorized`, unplug and replug the cable and approve the prompt; if it shows `offline`, run `adb kill-server` then `adb start-server`.

#### Option B - On-device with Termux (no laptop)

Install [Termux](https://f-droid.org/packages/com.termux/) from F-Droid or GitHub Releases (the Play Store build is outdated), then run:

```bash
pkg update && pkg upgrade -y
pkg install -y python python-pip git
git clone https://github.com/souryacodes/orateloop.git
cd orateloop
python scripts/run_local.py
```

The launcher detects Termux (via `TERMUX_VERSION` or the Termux `PREFIX`) and uses the current Python interpreter directly, equivalent to passing `--no-venv`; add `--no-venv` explicitly if you use a custom Termux setup. Open <http://127.0.0.1:8000> in Chrome on the same phone. Keep Termux in the foreground (or run `termux-wake-lock`) so Android does not pause the server. The first install may compile `pydantic-core`; if it fails, install the toolchain once with `pkg install -y rust clang binutils pkg-config` and rerun the launcher. Termux works well for trying the loop, but Option A is faster and more reliable for a full live speaking session.

### Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | empty | Optional Groq key. Empty means rule-based fallback only. |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model used for clarity and outcome text. |
| `MOCK_LLM` | `1` in `.env.example` | `1` forces rules; set `0` to allow Groq calls when a key is present. |
| `ORATELOOP_DB` | `orateloop.db` | SQLite file path. The default is created in the project root and ignored by git. |

A Groq key belongs only in `.env`, which is ignored by git. `.env.example` contains no real key. The app works with no key and never computes scores with the LLM.

### Verify and troubleshoot

Check the health endpoint after startup:

- **Linux, macOS, Termux:** `curl -s http://127.0.0.1:8000/api/health` returns `{"status":"ok"}`.
- **Windows PowerShell:** `Invoke-RestMethod http://127.0.0.1:8000/api/health`.

| Symptom | Fix |
| --- | --- |
| `python3` not found on Linux | Install it with `sudo apt install -y python3 python3-venv python3-pip` (Ubuntu/Debian) or `sudo dnf install -y python3 python3-pip` (Fedora) |
| `python3` not found on Windows | Use `py -3 ...`, or install Python 3.11+ with **Add python.exe to PATH** |
| `ensurepip is not available` or `.venv` creation fails on Ubuntu/Debian | Install the venv package: `sudo apt install -y python3-venv`, then rerun the launcher |
| `Activate.ps1 cannot be loaded` | Use the launcher, or run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` for this window only |
| `uvicorn` not recognized | Activate `.venv` and run `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` |
| Port 8000 already in use | Add `--port 8001` to the launcher (and forward 8001 with `adb reverse` when using USB) |
| Microphone is blocked or unavailable | Use Chrome/Edge on `http://127.0.0.1:8000` or `http://localhost:8000`; on Android check Chrome's microphone permission and internet connection, or use sample mode on the live demo |
| Termux dependency build is slow or fails | Install build tools with `pkg install -y rust clang binutils pkg-config`, or use Option A |
| Termux does not use `.venv` as expected | The launcher detects Termux automatically; pass `--no-venv` explicitly to force the current interpreter |
| `adb` not found or phone unauthorized | Install platform-tools, replug the cable, approve the RSA prompt, or run `adb kill-server && adb start-server` |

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

## Evaluation results

Official PS07 evaluation metrics are mapped to the values copied from [`RESULTS.md`](RESULTS.md). The learner is **simulated** (each skill has a better drill that works 75% of the time and a worse drill that works 25%, with a 20% `lab_viva` flip), but every session calls the real `agent.diagnose` and `agent.verify_experience` against a temporary SQLite database.

| # | PS07 evaluation metric | `RESULTS.md` metric | Memory on | Memory off | Type |
| --- | --- | --- | --- | --- | --- |
| 1 | Reduction in repeated mistakes | Repeated-mistake rate (after a same-skill failure) | 32.8% (363/1106) | 49.7% (546/1098) | Simulated learner |
| 2 | Improvement in task completion rate over time | Success rate | Sessions 1-10: 58.8% (576/980)<br>Sessions 11-20: 68.1% (708/1039)<br>Sessions 21-30: 70.1% (696/993) | Sessions 1-10: 57.3% (584/1020)<br>Sessions 11-20: 49.8% (479/961)<br>Sessions 21-30: 51.9% (523/1007) | Simulated learner |
| 3 | Generalization to unseen tasks | `lab_viva` success rate (unseen task) | 63.4% (387/610) | 49.0% (289/590) | Simulated learner |
| 4 | Memory retrieval relevance | Retrieval relevance, top-1 on 10 labelled situations | 100.0% (10/10) | n/a (memory off skips recall) | Simulated cases, hand-labelled |
| 5 | Additional computational overhead | Overhead | 5a. Average recall time: 0.916 ms (3622 calls)<br>5b. LLM calls per loop: 2.00 stage calls/loop (7244 / 3622 loops)<br>5c. Tokens and time from real LLM runs: none yet (0 real LLM calls; 7244 rule-fallback stage calls) | 5a. Average recall time: n/a (0 calls)<br>5b. LLM calls per loop: 2.00 stage calls/loop (7156 / 3578 loops)<br>5c. Tokens and time from real LLM runs: none yet (0 real LLM calls; 7156 rule-fallback stage calls) | Real measurements during the simulation run; no real LLM run yet |

The 10 retrieval labels are in [`RESULTS.md`](RESULTS.md) and `simulate.py` (`RETRIEVAL_CASES`) so the labels can be checked independently. Regenerate with:

```bash
.venv/bin/python simulate.py
```

## API

Interactive docs are available at <http://127.0.0.1:8000/docs> while the server is running.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness check |
| `POST` | `/api/score` | Compute metrics, validity, weakest skill and severities without writing to the database |
| `POST` | `/api/diagnose` | Validate a baseline, diagnose the weakest skill, recall lessons, choose a drill and start an unverified experience |
| `POST` | `/api/verify` | Score a post-drill attempt, record the outcome and create/update/rewrite the lesson |
| `DELETE` | `/api/user/{user_id}` | Delete that user's experiences, lessons and lesson history |
| `GET` | `/docs` | Swagger UI generated from the OpenAPI schema |

`/api/verify` returns `404` for a missing or wrong-user experience and `409` if the experience was already verified. An invalid attempt leaves the experience unverified so the learner can retry. Full design notes and formulas are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Architecture and repository layout

```text
orateloop/
├── app/
│   ├── main.py       # FastAPI routes and static serving
│   ├── agent.py      # observe → diagnose → recall → drill → verify → learn
│   ├── metrics.py    # pure scoring and validation functions
│   ├── drills.py     # drill catalogue, selection and retirement
│   ├── db.py         # SQLite schema, lessons and history
│   └── llm.py        # optional Groq calls + rule fallback
├── static/           # phone-first PWA frontend (HTML/CSS/JS + icons)
├── tests/            # 71 unit and API tests
├── demo/             # hosted 2:00 demo video watch page, captions, poster and MP4s
├── docs/
│   ├── ARCHITECTURE.md
│   ├── badges/           # README live-demo and demo-video badges
│   └── screenshots
├── scripts/
│   ├── make_icons.py     # PWA icon generator (stdlib only)
│   ├── build_pages.py    # builds the static browser demo and hosted video page for GitHub Pages
│   ├── demo-bridge.js    # Pyodide API bridge + labelled sample mode for the live demo
│   └── run_local.py      # cross-platform one-command launcher (Linux, macOS, Windows, Termux)
├── simulate.py       # reproducible evaluation harness
├── RESULTS.md        # measured simulation output
└── .github/          # CI, Pages deployment, Dependabot, issue/PR templates
```

## Testing and quality checks

```bash
make check        # ruff, compileall, JS syntax, no-innerHTML guard, pytest
make test         # pytest -q (71 tests)
make simulate     # rewrites RESULTS.md using the real agent loop
```

Or run the tools directly:

```bash
.venv/bin/ruff check .
.venv/bin/python -m compileall -q app tests scripts simulate.py
node --check static/app.js
node --check static/speech.js
node --check scripts/demo-bridge.js
.venv/bin/pytest -q
.venv/bin/python scripts/build_pages.py   # builds the browser demo into site/
```

GitHub Actions runs the same checks on Python 3.11, 3.12 and 3.13 for pushes and pull requests, plus a launcher smoke job on Ubuntu and Windows that exercises `scripts/run_local.py --dev --setup-only`. On Windows without `make`, run `.\.venv\Scripts\python.exe -m pytest -q` and `.\.venv\Scripts\python.exe -m ruff check .` (see [Run locally](#run-locally)). The frontend guard fails CI if `innerHTML` appears under `static/` or in `scripts/demo-bridge.js`. The Pages workflow rebuilds the live demo and the `/demo/` video page from `main` with `scripts/build_pages.py`. That build was verified end-to-end in Chromium: Pyodide engine boot, sample-mode baseline and post-drill attempts, verdict, lesson save and data deletion. Browser speech capture is exercised through `static/speech-test.html` and the API/UI contract tests; there is no full automated browser test suite.

## Privacy

- Before the first recording, the consent screen requires the user to confirm **18+ only**, that Chrome sends audio to Google for transcription, that transcript text goes to Groq when feedback is enabled, and that only scores and lessons are stored.
- Recordings are processed in the browser for the live transcript. The app never sends or stores audio on the server. Transcript text arrives in the request payload for scoring/feedback, is not written to SQLite, and is not persisted. Groq receives transcript text only when configured; Google receives audio through Chrome speech recognition.
- SQLite stores only experiences (metrics, skill, drill, success, cause, timestamps, LLM usage counts), lessons (drill, skill, lesson text, wins/losses, active flag, source task, version, updated time) and lesson history (old text versions and reasons). Browser `localStorage` stores the random user ID, consent flag, memory preference and the last failed drill note.
- The footer **Delete my data** action calls `DELETE /api/user/{user_id}`, deletes that user's experiences, lessons and lesson history, and clears `localStorage`. Deletion is not authenticated, so deploy behind authentication or on a trusted local network.
- On the GitHub Pages demo, the SQLite database stays in the browser's `localStorage`, Groq is disabled, no server receives data, and sample mode records no audio. Clearing site data removes the demo database.
- The Groq API key belongs only in `.env`, which is ignored by git; `.env.example` has no real key. The app works with no key.

## Limitations

- **Small data.** `RESULTS.md` comes from a synthetic learner (200 seeds × 30 practice sessions + 6 `lab_viva` sessions, 75/25 drill success and 20% task flip), not from real students. The 10 retrieval cases are hand-labelled and were authored alongside the ranking rules, so 10/10 is a sanity check, not an independent benchmark. There are no real LLM token or latency measurements yet; the simulation used the rule-based fallback (`0 real LLM calls`). Recall timing used a temporary database in `/dev/shm` when available, so the 0.916 ms figure is optimistic relative to HDD-backed storage.
- **Filler detection.** Only the fixed list in `app/metrics.py` is detected: `um`, `uh`, `hmm`, `basically`, `actually`, `literally`, `like`, `you know`, `i mean`. Matching is whole-word/case-insensitive and transcript-based; other fillers are missed, and words such as "like" or "actually" can be false positives when used with their literal meaning.
- **Browser speech.** `static/speech.js` uses the browser Web Speech API, which is supported in Chrome/Edge and may require an internet connection because audio goes to Google. Firefox/Safari and some embedded browsers are not supported. On Android, `continuous` is off and recognition restarts between segments; transcript accuracy affects every metric. Only metrics and lesson text are persisted, never audio or transcripts.
- **Browser demo.** The GitHub Pages build runs the Python engine through Pyodide, which downloads Pyodide and the `sqlite3` package from jsDelivr on first visit and needs a modern browser with WebAssembly. It uses a local demo database in `localStorage`, disables Groq (rule-based coaching text only), and offers a clearly labelled sample mode with built-in transcripts instead of a microphone. It is a convenience demo; the FastAPI server is the reference deployment and the only one that supports real Groq feedback.
- **Phone pause estimate.** On Android, long pauses are estimated from gaps between final recognition results (`pauseSource="gaps"`, 2-second threshold), not from raw audio. On laptop, an analyser estimates silence with RMS threshold `0.02` over 2 seconds (`pauseSource="analyser"`), with gap estimation as fallback. Both are approximations affected by microphone level, background noise and recognition timing.
- **Other scope gaps.** Only pace, filler words and long pauses are measured; scores are coaching heuristics, not clinical or exam certification. "Changing plans" is next-drill selection, not a multi-session curriculum. Stale-lesson rewrite triggers after 2 consecutive failures for a drill. There is no semantic embedding model or vector database by design. The PWA has a manifest and icons but no service worker, so it is not an offline app. There is no account login; user identity is a random ID in `localStorage`, and the delete endpoint trusts that `user_id`. Browser speech capture is exercised through `static/speech-test.html`, not a full automated browser test suite. A lesson's `source_task` tracks its latest task rather than per-task history.

## Contributing, security and licence

- Read [`CONTRIBUTING.md`](CONTRIBUTING.md) for setup, invariants and the pull-request checklist.
- Report vulnerabilities privately using [`SECURITY.md`](SECURITY.md); do not open a public issue with exploit details or secrets.
- Participation follows the [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) (Contributor Covenant 2.1).
- Release history is in [`CHANGELOG.md`](CHANGELOG.md).

### Third-party notices

Direct dependencies and their licences (from package metadata):

- FastAPI — MIT
- Starlette — BSD-3-Clause
- Uvicorn — BSD-3-Clause
- Pydantic — MIT
- Groq Python SDK — Apache-2.0
- python-dotenv — BSD-3-Clause
- httpx2 / httpcore2 — BSD-3-Clause (development/test transport)
- pytest — MIT (development)
- Ruff — MIT (development)

Transitive dependencies remain under their own licences. Chrome Web Speech API / Google speech recognition and the Groq API are third-party services subject to their own terms and privacy policies. PWA icons are generated locally by `scripts/make_icons.py` using only the Python standard library.

### Licence

MIT Licence © 2026 Sourya Goteti. See [`LICENSE`](LICENSE).

## Hackathon submission notes

- **Event:** LearningPanda National AI Agents Hackathon 2026 (21–27 Dec 2026).
- **Selected problem statement:** Track 2, PS07 — AI Agents That Learn From Experience and Mistakes.
- **Public GitHub repository:** <https://github.com/souryacodes/orateloop>.
- **Live app:** <https://souryacodes.github.io/orateloop/>.
- **Demo video:** [Watch the 2:00 product demo](https://souryacodes.github.io/orateloop/demo/).
- **AI coding tools:** declared under [AI tools used](#ai-tools-used).

## AI tools used

- **OpenCode** (DeepSeek V4.1 Flash 1214 Free) — implementation, tests, simulation, documentation and repository setup.
- **Nemotron 3.5 Super VL** (NVIDIA via OpenRouter) — this agent's reasoning and tool use for code edits and fixes.
- **GLM 5.3 Flash** — demo-video production and GitHub sync.
- **Claude** — planning and prompts.
