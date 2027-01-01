# Repository guide for coding agents

## Project

OrateLoop is a **v0.1.0 early prototype** of a speaking coach for self-introductions, seminar talks and laboratory vivas. The core loop is:

`observe → diagnose → recall → drill → verify → learn`

The learner model is simulated for evaluation; there is no classroom pilot yet. Keep claims and version numbers consistent with that status.

## Stack

- Python 3.11+ and FastAPI
- SQLite through the standard library
- Vanilla HTML, CSS and JavaScript
- Optional Groq API for coaching text, with a deterministic rule fallback
- No Docker, Node build step, local model or vector database

## Commands

```bash
make check       # lint, compile, JS syntax, innerHTML guard, tests
make test        # pytest
make simulate    # regenerate RESULTS.md
make run         # local launcher
```

## Core invariants

1. Scores, validity, outcomes, causes and drill choices are computed in code, never by an LLM.
2. Never store audio or transcripts in SQLite; store metrics and lessons only.
3. The app must work without an API key through deterministic fallbacks.
4. API keys belong only in `.env`; never commit secrets or personal data.
5. Render user-controlled text with `textContent`, never `innerHTML`.
6. Do not invent results. Simulation results stay labelled as simulated.
7. Do not add Docker, React, a Node build step, a local model or a vector database without an explicit decision.

## Change checklist

- Run `make check`.
- Update tests for behaviour changes.
- Update `docs/ARCHITECTURE.md` or `docs/SETUP.md` when behaviour, setup or design changes.
- Update `CHANGELOG.md` for user-visible changes.
- Keep `README.md` claims aligned with evidence in `RESULTS.md`.
- Regenerate screenshots when the interface changes.
