# Setup and local development

This guide covers local installation for the v0.1.0 prototype. The quickest route on every platform is the cross-platform launcher in `scripts/run_local.py`.

**Requirements**

- Python 3.11 or newer
- Git
- Chrome or Edge for live microphone capture (sample mode works in other modern browsers)
- Optional: a Groq API key for clarity tips and lesson wording; the app works without one

No Docker, Node build step, local model, vector database or paid service is required.

## One-command launcher

Clone the repository and start the application from its root:

```bash
git clone https://github.com/souryacodes/orateloop.git
cd orateloop
```

| Platform | Command |
| --- | --- |
| Linux / macOS | `python3 scripts/run_local.py` |
| Windows PowerShell or cmd | `py -3 scripts\run_local.py` |
| Android Termux | `python scripts/run_local.py` (Termux is detected automatically) |

The launcher checks Python 3.11+, creates or repairs `.venv`, installs the pinned dependencies (cached by a requirements hash), copies `.env.example` to `.env` if it is missing, checks the port and starts <http://127.0.0.1:8000>. It never overwrites an existing `.env`.

Open <http://127.0.0.1:8000> in Chrome or Edge, accept the consent screen and allow microphone access. Press `Ctrl+C` in the terminal to stop the server.

| Flag | Purpose |
| --- | --- |
| `--dev` | Install `requirements-dev.txt` (pytest, Ruff and simulator tools) |
| `--port 8001` | Use another port when 8000 is busy |
| `--host 0.0.0.0` | Listen on a trusted LAN only (microphone still needs localhost or HTTPS) |
| `--reinstall` | Force a fresh dependency install |
| `--setup-only` | Prepare `.venv`, dependencies and `.env`, then exit |
| `--no-venv` | Use the current Python interpreter instead of `.venv` (automatic on Termux) |

## Linux and macOS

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

Then run the one-command launcher, or set up manually:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt   # or requirements.txt for runtime only
cp .env.example .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

With `make` on Linux or macOS: `make install` (or `make install-runtime`), `make run`, `make check`. `make run` also uses the launcher, so it repairs a missing `.venv` and installs dependencies when needed.

## Windows 10/11 (PowerShell)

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

If PowerShell blocks `Activate.ps1`, allow scripts for this window only with `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, or skip activation and call `.\.venv\Scripts\python.exe` directly. The launcher avoids activation entirely. On Windows, replace `python3` with `py -3` and `cp` with `Copy-Item` for other commands in this repository.

Verify the server from a second PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

## Android

OrateLoop works on Android in two ways. Use **Option A** for a live microphone session with the backend on a laptop; use **Option B** to run everything on the phone.

### Option A — Android phone + laptop over USB

`adb reverse` maps the phone's `localhost:8000` to the laptop's local FastAPI server over USB, so no Wi-Fi or firewall rule is needed and Chrome keeps a secure `localhost` context for speech recognition.

1. On the phone, enable **Developer options** (tap **Build number** seven times), turn on **USB debugging**, connect the USB cable and approve the RSA prompt.
2. Install `adb` on the laptop:
   - **Ubuntu / Debian:** `sudo apt install -y adb`
   - **Fedora:** `sudo dnf install -y android-tools`
   - **macOS:** `brew install android-platform-tools`
   - **Windows PowerShell:** `winget install -e --id Google.PlatformTools`, then reopen PowerShell (or download [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) and add the folder to `PATH`).
3. Start the server on port 8000 with the launcher.
4. Confirm the phone is connected and forward the port:

```bash
adb devices
adb reverse tcp:8000 tcp:8000
adb reverse --list
```

5. On the phone, open <http://localhost:8000> in Chrome. Use Chrome's menu → **Add to Home screen** to install the PWA. The phone still needs internet for Chrome's Google speech recognition.
6. Remove the forwarding when finished:

```bash
adb reverse --remove tcp:8000
```

If port 8000 is busy on the laptop, start OrateLoop with `--port 8001`, run `adb reverse tcp:8001 tcp:8001`, then open `http://localhost:8001` on the phone. If `adb devices` shows `unauthorized`, replug the cable and approve the prompt; if it shows `offline`, run `adb kill-server` then `adb start-server`.

### Option B — On-device with Termux

Install [Termux](https://f-droid.org/packages/com.termux/) from F-Droid or GitHub Releases, then run:

```bash
pkg update && pkg upgrade -y
pkg install -y python python-pip git
git clone https://github.com/souryacodes/orateloop.git
cd orateloop
python scripts/run_local.py
```

The launcher detects Termux (via `TERMUX_VERSION` or the Termux `PREFIX`) and uses the current Python interpreter directly, equivalent to `--no-venv`. Open <http://127.0.0.1:8000> in Chrome on the same phone. Keep Termux in the foreground, or run `termux-wake-lock`, so Android does not pause the server. The first install may compile `pydantic-core`; if it fails, install the toolchain once with `pkg install -y rust clang binutils pkg-config` and rerun the launcher.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | empty | Optional Groq key. Empty means rule-based fallback only. |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model used for clarity and outcome text. |
| `MOCK_LLM` | `1` in `.env.example` | `1` forces rules; set `0` to allow Groq calls when a key is present. |
| `ORATELOOP_DB` | `orateloop.db` | SQLite file path. The default is created in the project root and ignored by git. |

A Groq key belongs only in `.env`, which is ignored by git. `.env.example` contains no real key. The app works with no key and never computes scores with the LLM.

## Verify and troubleshoot

Check the health endpoint after startup:

- **Linux, macOS, Termux:** `curl -s http://127.0.0.1:8000/api/health` returns `{"status":"ok"}`.
- **Windows PowerShell:** `Invoke-RestMethod http://127.0.0.1:8000/api/health`.

| Symptom | Fix |
| --- | --- |
| `python3` not found on Linux | Install it with `sudo apt install -y python3 python3-venv python3-pip` (Ubuntu/Debian) or `sudo dnf install -y python3 python3-pip` (Fedora) |
| `python3` not found on Windows | Use `py -3 ...`, or install Python 3.11+ with **Add python.exe to PATH** |
| `ensurepip` is not available or `.venv` creation fails on Ubuntu/Debian | Install the venv package: `sudo apt install -y python3-venv`, then rerun the launcher |
| `Activate.ps1` cannot be loaded | Use the launcher, or run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` for this window only |
| `uvicorn` not recognized | Activate `.venv` and run `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` |
| Port 8000 already in use | Add `--port 8001` to the launcher (and forward 8001 with `adb reverse` when using USB) |
| Microphone is blocked or unavailable | Use Chrome/Edge on `http://127.0.0.1:8000` or `http://localhost:8000`; on Android check Chrome's microphone permission and internet connection, or use sample mode on the live prototype |
| Termux dependency build is slow or fails | Install build tools with `pkg install -y rust clang binutils pkg-config`, or use Option A |
| Termux does not use `.venv` as expected | The launcher detects Termux automatically; pass `--no-venv` explicitly to force the current interpreter |
| `adb` not found or phone unauthorized | Install platform-tools, replug the cable, approve the RSA prompt, or run `adb kill-server && adb start-server` |
