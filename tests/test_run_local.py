import importlib.util
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load_run_local():
    path = ROOT / "scripts" / "run_local.py"
    spec = importlib.util.spec_from_file_location("run_local", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def run_local():
    return load_run_local()


def test_venv_python_uses_platform_layout(run_local):
    venv_dir = Path("/repo/.venv")
    assert run_local.venv_python(venv_dir, windows=False) == venv_dir / "bin" / "python"
    assert run_local.venv_python(venv_dir, windows=True) == venv_dir / "Scripts" / "python.exe"


def test_parse_args_defaults_and_port_validation(run_local):
    args = run_local.parse_args([])
    assert args.host == "127.0.0.1"
    assert args.port == 8000
    assert not args.dev and not args.no_venv and not args.setup_only

    custom = run_local.parse_args(["--port", "8001", "--dev", "--setup-only"])
    assert custom.port == 8001 and custom.dev and custom.setup_only

    with pytest.raises(SystemExit):
        run_local.parse_args(["--port", "70000"])


def test_requirements_digest_tracks_content_dev_flag_and_missing_files(
    run_local, tmp_path, monkeypatch
):
    monkeypatch.setattr(run_local, "ROOT", tmp_path)
    (tmp_path / "requirements.txt").write_text("fastapi==1\n", encoding="utf-8")
    (tmp_path / "requirements-dev.txt").write_text("-r requirements.txt\n", encoding="utf-8")

    runtime = run_local.requirements_digest(dev=False)
    assert runtime == run_local.requirements_digest(dev=False)
    assert runtime != run_local.requirements_digest(dev=True)

    (tmp_path / "requirements.txt").write_text("fastapi==2\n", encoding="utf-8")
    assert run_local.requirements_digest(dev=False) != runtime

    (tmp_path / "requirements.txt").unlink()
    with pytest.raises(RuntimeError, match="Missing requirements.txt"):
        run_local.requirements_digest(dev=False)


def test_ensure_env_file_copies_template_without_overwriting(run_local, tmp_path, monkeypatch):
    monkeypatch.setattr(run_local, "ROOT", tmp_path)
    (tmp_path / ".env.example").write_text("MOCK_LLM=1\n", encoding="utf-8")

    run_local.ensure_env_file()
    env_file = tmp_path / ".env"
    assert env_file.read_text(encoding="utf-8") == "MOCK_LLM=1\n"

    env_file.write_text("MOCK_LLM=0\n", encoding="utf-8")
    run_local.ensure_env_file()
    assert env_file.read_text(encoding="utf-8") == "MOCK_LLM=0\n"


def test_install_dependencies_uses_current_interpreter_and_reports_termux_hint(
    run_local, tmp_path, monkeypatch
):
    monkeypatch.setattr(run_local, "ROOT", tmp_path)
    monkeypatch.setattr(run_local, "VENV_DIR", tmp_path / ".venv")
    (tmp_path / "requirements.txt").write_text("fastapi==1\n", encoding="utf-8")
    calls = {}

    def fake_run(command, cwd, check):
        calls["command"] = command
        calls["cwd"] = cwd
        calls["check"] = check
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(run_local.subprocess, "run", fake_run)
    run_local.install_dependencies(Path(sys.executable), dev=False, no_venv=True)
    assert calls["command"] == [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "-r",
        str(tmp_path / "requirements.txt"),
    ]
    assert calls["cwd"] == tmp_path
    assert calls["check"] is True
    assert not (tmp_path / ".venv" / run_local.MARKER_NAME).exists()

    def failing_run(command, cwd, check):
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(run_local.subprocess, "run", failing_run)
    monkeypatch.setattr(run_local, "is_termux", lambda: True)
    with pytest.raises(RuntimeError, match="rust clang binutils pkg-config"):
        run_local.install_dependencies(Path(sys.executable), dev=False, no_venv=True)


def test_ensure_venv_replaces_broken_environment(run_local, tmp_path, monkeypatch):
    venv_dir = tmp_path / ".venv"
    broken = run_local.venv_python(venv_dir)
    broken.parent.mkdir(parents=True)
    broken.write_text("not executable", encoding="utf-8")
    monkeypatch.setattr(run_local, "VENV_DIR", venv_dir)

    works = iter([False, True])

    def fake_python_works(python):
        return next(works)

    class FakeBuilder:
        def __init__(self, with_pip):
            assert with_pip is True

        def create(self, path):
            target = run_local.venv_python(path)
            target.parent.mkdir(parents=True)
            target.write_text("fresh", encoding="utf-8")

    monkeypatch.setattr(run_local, "_python_works", fake_python_works)
    monkeypatch.setattr(run_local.venv, "EnvBuilder", FakeBuilder)
    assert run_local.ensure_venv() == broken
    assert broken.read_text(encoding="utf-8") == "fresh"


def test_termux_detection(run_local, monkeypatch):
    monkeypatch.delenv("PREFIX", raising=False)
    monkeypatch.delenv("TERMUX_VERSION", raising=False)
    assert run_local.is_termux() is False
    monkeypatch.setenv("TERMUX_VERSION", "0.118.1")
    assert run_local.is_termux() is True
    monkeypatch.delenv("TERMUX_VERSION")
    monkeypatch.setenv("PREFIX", "/data/data/com.termux/files/usr")
    assert run_local.is_termux() is True


def test_main_rejects_old_python(run_local, monkeypatch, capsys):
    class OldVersion(tuple):
        def split(self):
            return "3.10.0"

    monkeypatch.setattr(run_local.sys, "version_info", OldVersion((3, 10, 0)))
    assert run_local.main(["--setup-only"]) == 1
    assert "Python 3.11 or newer" in capsys.readouterr().err


def test_main_setup_only_auto_uses_current_python_on_termux(run_local, monkeypatch, capsys):
    monkeypatch.setattr(run_local, "is_termux", lambda: True)
    monkeypatch.setattr(run_local, "ensure_env_file", lambda: None)
    monkeypatch.setattr(run_local, "ensure_venv", lambda: pytest.fail("venv should be skipped"))
    seen = {}

    def fake_ensure_dependencies(python, *, dev, no_venv, reinstall):
        seen.update(python=python, dev=dev, no_venv=no_venv, reinstall=reinstall)

    monkeypatch.setattr(run_local, "ensure_dependencies", fake_ensure_dependencies)
    assert run_local.main(["--setup-only", "--dev"]) == 0
    assert seen == {
        "python": Path(sys.executable),
        "dev": True,
        "no_venv": True,
        "reinstall": False,
    }
    assert "Termux detected" in capsys.readouterr().out


def test_main_returns_clean_error_for_setup_failures(run_local, monkeypatch, capsys):
    def fail():
        raise RuntimeError("broken setup")

    monkeypatch.setattr(run_local, "ensure_env_file", fail)
    assert run_local.main(["--setup-only"]) == 1
    assert "Error: broken setup" in capsys.readouterr().err


def test_port_checking_and_host_normalization(run_local):
    assert run_local._check_host("0.0.0.0") == "127.0.0.1"
    assert run_local._check_host("::") == "::1"
    assert run_local._check_host("localhost") == "localhost"

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        assert run_local.port_in_use("127.0.0.1", port) is True
        assert run_local.port_in_use("0.0.0.0", port) is True
    assert run_local.port_in_use("127.0.0.1", port) is False


def test_run_server_reports_busy_port(run_local, monkeypatch, capsys):
    monkeypatch.setattr(run_local, "port_in_use", lambda host, port: True)
    assert run_local.run_server(Path(sys.executable), "127.0.0.1", 8000) == 1
    assert "--port 8001" in capsys.readouterr().err


def test_main_checks_busy_port_before_setup(run_local, monkeypatch, capsys):
    monkeypatch.setattr(run_local, "port_in_use", lambda host, port: True)
    monkeypatch.setattr(
        run_local, "ensure_env_file", lambda: pytest.fail("setup should not run on a busy port")
    )
    assert run_local.main(["--port", "65535"]) == 1
    assert "--port 8000" in capsys.readouterr().err


class FakeProcess:
    def __init__(self, code=0, poll_value=0):
        self.code = code
        self.poll_value = poll_value
        self.terminated = False
        self.killed = False

    def poll(self):
        return self.poll_value

    def wait(self, timeout=None):
        return self.code

    def terminate(self):
        self.terminated = True
        self.poll_value = -15

    def kill(self):
        self.killed = True
        self.poll_value = -9


def test_run_server_starts_uvicorn(run_local, monkeypatch):
    monkeypatch.setattr(run_local, "port_in_use", lambda host, port: False)
    calls = {}
    process = FakeProcess()

    def fake_popen(command, cwd):
        calls["command"] = command
        calls["cwd"] = cwd
        return process

    monkeypatch.setattr(run_local.subprocess, "Popen", fake_popen)
    assert run_local.run_server(Path(sys.executable), "127.0.0.1", 8000) == 0
    assert calls["command"] == [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
    ]
    assert calls["cwd"] == run_local.ROOT


def test_run_server_normalizes_signal_exit_code(run_local, monkeypatch):
    monkeypatch.setattr(run_local, "port_in_use", lambda host, port: False)
    process = FakeProcess(code=-15, poll_value=None)
    monkeypatch.setattr(run_local.subprocess, "Popen", lambda command, cwd: process)
    assert run_local.run_server(Path(sys.executable), "127.0.0.1", 8000) == 143


def test_run_server_stops_child_on_keyboard_interrupt(run_local, monkeypatch, capsys):
    monkeypatch.setattr(run_local, "port_in_use", lambda host, port: False)

    class InterruptProcess(FakeProcess):
        def wait(self, timeout=None):
            if timeout is None:
                raise KeyboardInterrupt
            return self.code

    process = InterruptProcess(code=-15, poll_value=None)
    monkeypatch.setattr(run_local.subprocess, "Popen", lambda command, cwd: process)
    assert run_local.run_server(Path(sys.executable), "127.0.0.1", 8000) == 130
    assert process.terminated is True
    assert "Stopped." in capsys.readouterr().out


def test_readme_documents_linux_windows_and_android_run_paths():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    setup = (ROOT / "docs" / "SETUP.md").read_text(encoding="utf-8")
    assert "## Quick start" in readme
    assert "docs/SETUP.md" in readme
    assert "## Linux and macOS" in setup
    assert "## Windows 10/11 (PowerShell)" in setup
    assert "## Android" in setup
    assert "quick-start-on-linux" not in readme
    assert "android-tools" in setup
    assert "Termux" in setup
