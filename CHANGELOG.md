# Changelog

All notable changes to OrateLoop are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2027-01-01

Initial public prototype.

### Added

- Six-stage learning loop: observe, diagnose, recall, drill, verify and learn.
- Deterministic metrics for pace, filler words and long pauses, computed in code.
- SQLite memory for experiences, lessons and versioned lesson history.
- Lesson recall using same-task, evidence and recency scores, including same-skill transfer to an unseen task.
- Drill selection with smoothed win/loss scoring and retirement of weak drills.
- Rule-based coaching fallback, with optional Groq clarity and outcome text.
- Phone-first PWA with consent gate, Agent Decision Trace, sample mode and one-action data deletion.
- Reproducible simulation harness in `simulate.py` with results recorded in `RESULTS.md`.
- 71 tests covering metrics, drills, database operations, the agent loop, LLM fallback, the API and PWA assets.
- Cross-platform local launcher, Linux/Windows/Android setup notes and an architecture guide.
- GitHub Actions CI, Pages deployment of the browser prototype, Dependabot and community files.

### Notes

- This is an early prototype. The API, database schema and interface may change.
- Evaluation uses a simulated learner only; no student pilot has been conducted.
- Real Groq latency and token cost have not been measured.

[Unreleased]: https://github.com/souryacodes/orateloop/compare/v0.1.0...main
[0.1.0]: https://github.com/souryacodes/orateloop/releases/tag/v0.1.0
