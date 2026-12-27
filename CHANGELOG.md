# Changelog

All notable changes to OrateLoop are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Static browser demo for GitHub Pages (`scripts/build_pages.py`, `scripts/demo-bridge.js`): runs the repository's Python engine in the browser with Pyodide and SQLite, answers the same `/api/*` calls, and keeps the demo database in `localStorage`.
- Cross-platform local launcher (`scripts/run_local.py`) for Linux, macOS, Windows and Android Termux, with cached dependency setup, broken-venv recovery, port preflight, `.env` bootstrapping, optional `--setup-only` mode and 17 unit tests. CI smoke-tests the launcher on Ubuntu and Windows.
- Labelled sample mode in the browser demo with built-in example attempts for visitors without a microphone.
- Pages deployment workflow, README live-app links and screenshots.

### Changed

- Demo video compressed to a strict 2:00 runtime and all repository/video-page references, chapters and captions updated to match.
- Demo video watch page moved into the main GitHub Pages site at `/demo/`; the standalone `orateloop-demo` repository was removed.
- Local-run documentation expanded into a platform guide with Linux, Windows, Android over USB and Android Termux paths, configuration flags and troubleshooting.

## [1.0.0] - 2026-12-26

### Added

- Six-stage learning loop: observe, diagnose, recall, drill, verify, learn.
- Deterministic speech metrics for pace, filler words and long pauses, all computed in code.
- SQLite memory for experiences, lessons and versioned lesson history.
- Lesson recall with same-task, evidence and recency scoring, including same-skill transfer to unseen tasks.
- Drill selection with smoothed win/loss scoring and automatic retirement of weak drills.
- Rule-based coaching fallback that works without any API key, plus optional Groq clarity tips and lesson wording.
- Phone-first PWA interface with consent gate, light/dark themes, Agent Decision Trace and data deletion.
- Linux and Android USB port-forwarding setup instructions.
- Reproducible simulation harness (`simulate.py`) and results in `RESULTS.md`.
- 54 tests covering metrics, drills, database, agent loop, LLM fallback, API, PWA assets and data deletion.
- GitHub Actions CI, Ruff linting, contribution/security/community files and architecture/demo docs.

[Unreleased]: https://github.com/souryacodes/orateloop/compare/v1.0.0...main
[1.0.0]: https://github.com/souryacodes/orateloop/releases/tag/v1.0.0
