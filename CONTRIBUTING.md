# Contributing to OrateLoop

Thanks for helping improve OrateLoop. The project is deliberately small: a FastAPI server, SQLite, and vanilla HTML/CSS/JS, with no build step.

## Set up

Use the cross-platform launcher from the repository root. It creates `.venv`, installs the development requirements and copies `.env.example` to `.env` if needed:

```bash
# Linux / macOS
python3 scripts/run_local.py --dev --setup-only

# Windows PowerShell
py -3 scripts\run_local.py --dev --setup-only
```

Windows developers without `make` can run `.\.venv\Scripts\python.exe -m pytest -q` and `.\.venv\Scripts\python.exe -m ruff check .`. See the [setup guide](docs/SETUP.md) for Linux, Windows and Android instructions.

`requirements.txt` contains runtime-only dependencies. `requirements-dev.txt` adds `pytest`, `ruff`, and the `httpx2` transport used by FastAPI's `TestClient`. Development requires Python 3.11+.

## Run checks before opening a pull request

```bash
make check
```

`make check` runs:

- `ruff check .`
- `python -m compileall -q app tests scripts simulate.py`
- `node --check static/app.js` and `node --check static/speech.js` and `node --check scripts/demo-bridge.js`
- a guard that rejects `innerHTML` under `static/` and in `scripts/demo-bridge.js`
- `pytest -q` (71 tests)

You can also run individual targets:

```bash
make test
make lint
make run
make simulate
```

`make simulate` calls the real agent loop against a temporary SQLite database and rewrites `RESULTS.md`. Only commit regenerated results from an actual run, and keep the **SIMULATED LEARNER** label unless real user data was collected with consent.

## Project invariants

These are not style preferences; they are the core contract of the project:

1. **Scores are computed in code.** The LLM may write a clarity tip, explanation or lesson wording, but it never computes `wpm`, filler rate, pause rate, success, cause or drill choice.
2. **No audio or transcripts are stored.** Audio stays in the browser for speech recognition. Transcript text may be sent in a request for scoring/feedback and to Groq when configured, but it is never written to SQLite.
3. **The app works without an API key.** Every LLM call must have a deterministic rule-based fallback.
4. **API keys stay in `.env`.** `.env` is ignored by git; `.env.example` contains no secrets.
5. **User text is rendered with `textContent`.** Never use `innerHTML` for transcripts, lessons, diagnostics or any user-controlled text.
6. **Results are never invented.** If a number comes from a simulation, label it simulated. If a real LLM run has not happened, say so.
7. **No Docker, React, npm build step, local models, vector database or paid service** is required.

## Where things live

| Path | Purpose |
| --- | --- |
| `app/metrics.py` | Pure scoring and validity functions |
| `app/db.py` | SQLite schema, experiences, lessons, lesson history, deletion |
| `app/drills.py` | Drill catalogue and drill selection/retirement |
| `app/agent.py` | Observe → diagnose → recall → drill → verify → learn loop |
| `app/llm.py` | Optional Groq calls with rule fallback |
| `app/main.py` | FastAPI routes and static file serving |
| `static/` | Phone-first PWA frontend |
| `scripts/` | Local launcher, Pyodide bridge and Pages build |
| `simulate.py` | Reproducible simulation harness |
| `tests/` | Unit and API tests |
| `docs/ARCHITECTURE.md` | Design, scoring and data-flow notes |
| `docs/SETUP.md` | Platform setup and troubleshooting |

## Pull requests

- Keep changes focused and update tests for bug fixes or behaviour changes.
- Update the README or capability notes if behaviour or evidence changes.
- Regenerate screenshots if the visible UI changes.
- Describe the problem, the change, and how you tested it.
- Do not add generated files, `.env`, database files or `__pycache__` artifacts.

By contributing, you agree that your contributions are licensed under the MIT License.
