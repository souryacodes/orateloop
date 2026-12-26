# Demo video script (2–3 minutes)

The hackathon requires a 2–3 minute demo video submitted with the public repository. Use real screens and real output; do not add invented numbers. Record on the Android phone over USB if possible, because it shows the intended student experience.

## Before recording

```bash
# Terminal 1: start the server
source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2: forward the port to the phone
adb reverse tcp:8000 tcp:8000
```

- On the phone, open `http://localhost:8000` in Chrome.
- Use a quiet room and a microphone you can hear clearly.
- Optionally clear site data first so the consent screen appears in the recording.
- Have `RESULTS.md` open in a second tab or editor for the evaluation section.

## Suggested beats

### 0:00–0:20 — Problem and promise

**Say:** "Students get generic speaking advice but no way to see whether a drill actually worked on their next attempt. OrateLoop is a self-improving speaking coach for self-introductions, seminars and lab vivas. It runs a real learning loop: observe, diagnose, recall, drill, verify, learn."

### 0:20–0:40 — Privacy-first consent

Show the consent screen.

**Say:** "Before recording, the app explains exactly what happens: 18+ only, Chrome sends audio to Google for transcription, transcript text goes to Groq only when feedback is enabled, and only scores and lessons are stored. There is no audio or transcript storage, and there is a delete-my-data control."

Optionally switch **Agent memory** off and on to show that the comparison mode exists. Keep it on for the main demo.

### 0:40–1:20 — Baseline and diagnosis

1. Choose **Self introduction** (or **Lab viva**).
2. Tap **Start baseline recording** and speak for at least 20 seconds and 30 words, using one or two filler words naturally.
3. Stop and show the diagnosis.

**Say:** "The server computes words per minute, filler rate and long pauses in code. It picks the weakest skill, recalls any active lessons for that skill, and prescribes one drill. The Agent Decision Trace shows each stage, including whether the clarity tip came from Groq or the rule fallback."

### 1:20–1:55 — Drill, re-record and verify

Show the drill card, then re-record after attempting the drill.

**Say:** "The agent verifies the second attempt with the same code. Success requires a 15% improvement; pace also succeeds when it reaches the target range. It also checks whether another skill got worse."

Show the verdict and the lesson card.

**Say:** "The outcome is saved, the drill's win/loss record is updated, and the lesson is stored. If the next two results contradict that lesson, it is rewritten and the old version is archived."

### 1:55–2:25 — Evidence and the learning loop

Open `RESULTS.md` or run the simulation if time allows.

**Say:** "This is a simulated learner, not real student data. Every simulated session calls the real agent and a temporary SQLite database. With memory on versus off, the repeated-mistake rate is 32.8% versus 49.7%, and the unseen lab-viva success rate is 63.4% versus 49.0%. Retrieval was 10 out of 10 on hand-labelled cases, and no real Groq LLM calls have been run yet, so token and latency figures are marked none yet."

Point to the Mermaid loop in the README or `docs/ARCHITECTURE.md`.

### 2:25–2:45 — Wrap-up

**Say:** "All scores are computed in code, never by the LLM. The app works without an API key using rule-based fallback, stores only metrics and lessons, and is built with FastAPI, SQLite and plain HTML/CSS/JS. The code, tests and PS07 mapping are in the public repository."

## Final checks before upload

- [ ] Video is 2–3 minutes and shows real app behavior.
- [ ] Simulated results are labelled simulated.
- [ ] No API keys, transcripts, names or personal data are visible.
- [ ] Repository link is visible in the description: <https://github.com/souryacodes/orateloop>.
