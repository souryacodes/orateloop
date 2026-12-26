# orateloop: rules for every task

GOAL
AI speaking coach for diploma/college students (self-intro, seminar, viva).
Hackathon statement PS07: the AGENT must learn from its own successes and mistakes.
Loop: OBSERVE -> DIAGNOSE -> RECALL -> DRILL -> VERIFY -> LEARN
Theme: autonomous, reliable, adaptive, self-improving.
PS07 needs: record outcomes, find causes, write lessons, keep structured memory,
recall relevant lessons, change plans, update stale lessons, transfer to unseen tasks.
No model retraining.

HARDWARE AND STACK
- Laptop: i3-2328M, 6 GB RAM, HDD, no GPU, Linux Mint Xfce.
- Phone: Samsung Galaxy M05, 4 GB RAM, Android 16, Chrome.
- Python FastAPI, SQLite (stdlib sqlite3), plain HTML/CSS/JS, Groq free API.
- No Docker, React, npm build step, local models, vector DB or paid service.

LAYOUT
app/ (main.py, db.py, metrics.py, drills.py, agent.py, llm.py)
static/ (index.html, speech.js, app.js, styles.css)
tests/, simulate.py, README.md, requirements.txt, .env.example

HARD RULES
- Write all code fresh.
- Scores are computed in code, never by the LLM.
- Never store audio or transcripts. Store only metrics and lessons.
- API key only in .env, and .env is in .gitignore.
- The app must work with no API key (rule-based fallback).
- Show user text with textContent, never innerHTML.
- Never invent results or demo numbers.
- Do only the current task. Run it, show me how to test it, list changed files, then stop.
