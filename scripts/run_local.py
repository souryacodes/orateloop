#!/usr/bin/env python3
"""Cross-platform one-command launcher for OrateLoop.

Works on Linux, macOS, Windows (PowerShell or cmd) and Android Termux.

    python3 scripts/run_local.py
    py -3 scripts\\run_local.py
    python scripts/run_local.py              # Android Termux (auto-detected)

The launcher checks Python 3.11+, creates ``.venv`` when needed, installs the
requirements (cached by a hash of the requirements files), creates ``.env``
from ``.env.example`` if missing, checks that the port is free and starts the
FastAPI server on http://127.0.0.1:8000.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = ROOT / ".venv"
MARKER_NAME = ".orateloop-requirements.sha256"


def is_termux() -> bool:
    """Return True when running inside Android Termux."""
    return (
        "com.termux" in os.environ.get("PREFIX", "")
        or "TERMUX_VERSION" in os.environ
    )


def venv_python(venv_dir: Path = VENV_DIR, *, windows: bool | None = None) -> Path:
    """Return the Python executable inside a virtual environment."""
    if windows is None:
        windows = os.name == "nt"
    if windows:
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Set up OrateLoop and start the local FastAPI server.",
        epilog="Open http://127.0.0.1:8000 in Chrome or Edge after startup.",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind address (default: 127.0.0.1, local only).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for the local server (default: 8000).",
    )
    parser.add_argument(
        "--dev",
        action="store_true",
        help="Install requirements-dev.txt (tests, Ruff and the simulator).",
    )
    parser.add_argument(
        "--no-venv",
        action="store_true",
        help="Use the current Python interpreter instead of .venv (Termux default).",
    )
    parser.add_argument(
        "--reinstall",
        action="store_true",
        help="Force pip to reinstall dependencies.",
    )
    parser.add_argument(
        "--setup-only",
        action="store_true",
        help="Prepare the environment and .env, then exit without starting the server.",
    )
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    return args


def requirements_digest(dev: bool) -> str:
    """Hash the relevant requirements files so dependency installs can be cached."""
    paths = [ROOT / "requirements.txt"]
    if dev:
        paths.append(ROOT / "requirements-dev.txt")
    digest = hashlib.sha256()
    for path in paths:
        if not path.is_file():
            raise RuntimeError(f"Missing {path.name} in {ROOT}")
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    digest.update(b"dev=1" if dev else b"dev=0")
    return digest.hexdigest()


def _imports_ok(python: Path, dev: bool) -> bool:
    modules = ["fastapi", "groq", "dotenv", "uvicorn"]
    if dev:
        modules.append("pytest")
    code = "import " + ", ".join(modules)
    try:
        result = subprocess.run(
            [str(python), "-c", code],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _python_works(python: Path) -> bool:
    """Check that a Python executable runs and is version 3.11 or newer."""
    check = "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
    try:
        result = subprocess.run(
            [str(python), "-c", check],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def ensure_env_file() -> None:
    env_file = ROOT / ".env"
    template = ROOT / ".env.example"
    if env_file.exists():
        print("[ok] .env already present")
        return
    if not template.exists():
        print("[warn] .env.example not found; continuing with environment defaults")
        return
    shutil.copy2(template, env_file)
    print("[ok] Created .env from .env.example (rule-based fallback by default)")


def ensure_venv() -> Path:
    python = venv_python(VENV_DIR)
    if python.exists() and _python_works(python):
        print(f"[ok] Virtual environment ready: {VENV_DIR.name}")
        return python
    if VENV_DIR.exists():
        print("[info] Replacing incomplete or outdated .venv ...")
        shutil.rmtree(VENV_DIR)
    print(f"[1/3] Creating virtual environment in {VENV_DIR.name} ...")
    try:
        venv.EnvBuilder(with_pip=True).create(VENV_DIR)
    except Exception as exc:  # pragma: no cover - platform-specific failure path
        raise RuntimeError(
            "Could not create .venv. On Ubuntu/Debian install python3-venv "
            "(`sudo apt install -y python3-venv`), or retry with --no-venv "
            f"to use the current Python interpreter. ({exc})"
        ) from exc
    if not python.exists() or not _python_works(python):
        raise RuntimeError(
            "Virtual environment was created without a working Python 3.11+ executable. "
            "Retry with --no-venv after checking `python3 --version`."
        )
    return python


def install_dependencies(python: Path, *, dev: bool, no_venv: bool) -> None:
    requirements = ROOT / ("requirements-dev.txt" if dev else "requirements.txt")
    if not requirements.is_file():
        raise RuntimeError(f"Missing {requirements.name} in {ROOT}")

    label = "development " if dev else ""
    print(f"[2/3] Installing {label}dependencies from {requirements.name} ...")
    command = [
        str(python),
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "-r",
        str(requirements),
    ]
    try:
        subprocess.run(command, cwd=ROOT, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = (
            f"exit code {exc.returncode}"
            if isinstance(exc, subprocess.CalledProcessError)
            else str(exc)
        )
        message = (
            f"Dependency installation failed ({detail}). Check your internet connection "
            "and retry, or inspect the pip output above."
        )
        if no_venv or is_termux():
            message += (
                "\nOn Android Termux, install the build tools first: "
                "pkg install -y rust clang binutils pkg-config"
            )
        raise RuntimeError(message) from exc

    if not no_venv:
        marker = VENV_DIR / MARKER_NAME
        marker.write_text(requirements_digest(dev), encoding="utf-8")


def ensure_dependencies(python: Path, *, dev: bool, no_venv: bool, reinstall: bool) -> None:
    digest = requirements_digest(dev)
    marker = None if no_venv else VENV_DIR / MARKER_NAME
    cached = (
        marker is not None
        and marker.exists()
        and marker.read_text(encoding="utf-8").strip() == digest
    )
    if not reinstall and _imports_ok(python, dev) and (no_venv or cached):
        print("[ok] Python dependencies already installed")
        return
    install_dependencies(python, dev=dev, no_venv=no_venv)
    # Verify the install actually made the pinned imports available.
    if not _imports_ok(python, dev):
        raise RuntimeError(
            "Dependencies were installed but cannot be imported. "
            "Retry with --reinstall, or use a fresh .venv."
        )


def _check_host(host: str) -> str:
    if host in {"", "0.0.0.0"}:
        return "127.0.0.1"
    if host == "::":
        return "::1"
    return host


def port_in_use(host: str, port: int) -> bool:
    """Best-effort check for an existing listener on the requested port."""
    try:
        with socket.create_connection((_check_host(host), port), timeout=0.5):
            return True
    except OSError:
        return False


def busy_port_message(host: str, port: int) -> str:
    suggestion = port + 1 if port < 65535 else 8000
    return (
        f"Error: port {port} is already in use on {_check_host(host)}. "
        f"Stop the other process or rerun with --port {suggestion}."
    )


def run_server(python: Path, host: str, port: int) -> int:
    url_host = _check_host(host)
    url = f"http://{url_host}:{port}" if ":" not in url_host else f"http://[{url_host}]:{port}"
    if port_in_use(host, port):
        print(busy_port_message(host, port), file=sys.stderr)
        return 1

    print()
    print("[3/3] Starting OrateLoop")
    print(f"  Open in Chrome or Edge: {url}")
    if host not in {"127.0.0.1", "localhost", "::1"}:
        print(f"  Listening on {host}:{port} (trusted local networks only).")
    print("  Press Ctrl+C to stop.")
    print()
    command = [
        str(python),
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        host,
        "--port",
        str(port),
    ]
    try:
        process = subprocess.Popen(command, cwd=ROOT)
    except OSError as exc:
        print(f"Error: could not start the server: {exc}", file=sys.stderr)
        return 1

    previous_handlers = {}

    def forward_stop(_signum, _frame):
        if process.poll() is None:
            process.terminate()

    for sig in (signal.SIGTERM, getattr(signal, "SIGHUP", None)):
        if sig is None:
            continue
        with contextlib.suppress(ValueError, OSError):
            previous_handlers[sig] = signal.getsignal(sig)
            signal.signal(sig, forward_stop)

    try:
        code = process.wait()
        return 128 - code if code < 0 else code
    except KeyboardInterrupt:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        print("\nStopped.")
        return 130
    finally:
        for sig, handler in previous_handlers.items():
            with contextlib.suppress(ValueError, OSError):
                signal.signal(sig, handler)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace", line_buffering=True)
    args = parse_args(argv)
    if sys.version_info < (3, 11):  # noqa: UP036 - helpful message for unsupported runtimes
        print(
            f"OrateLoop needs Python 3.11 or newer; found {sys.version.split()[0]}.",
            file=sys.stderr,
        )
        return 1

    if not args.setup_only and port_in_use(args.host, args.port):
        print(busy_port_message(args.host, args.port), file=sys.stderr)
        return 1

    termux = is_termux()
    no_venv = args.no_venv or termux
    try:
        ensure_env_file()
        if no_venv:
            python = Path(sys.executable)
            if termux and not args.no_venv:
                print("[ok] Android Termux detected; using the current Python interpreter")
            else:
                print("[ok] Using the current Python interpreter (--no-venv)")
        else:
            python = ensure_venv()
        ensure_dependencies(
            python,
            dev=args.dev,
            no_venv=no_venv,
            reinstall=args.reinstall,
        )
    except (RuntimeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.setup_only:
        print("[ok] Setup complete. Start OrateLoop with the same command without --setup-only.")
        return 0
    return run_server(python, args.host, args.port)


if __name__ == "__main__":
    raise SystemExit(main())
