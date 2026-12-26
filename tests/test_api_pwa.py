import struct
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


def test_testclient_import_has_no_deprecated_httpx_fallback():
    result = subprocess.run(
        [
            sys.executable,
            "-W",
            "error::starlette.exceptions.StarletteDeprecationWarning",
            "-c",
            "from fastapi.testclient import TestClient; print(TestClient.__name__)",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "TestClient" in result.stdout


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ORATELOOP_DB", str(tmp_path / "api-test.db"))
    return TestClient(app)


def test_delete_user_endpoint_removes_only_that_users_data(client, tmp_path):
    db_path = tmp_path / "api-test.db"
    first_id = db.start_experience(
        "user-delete", "self_intro", "pace", "d1", {"wpm": 80}, db_path=db_path
    )
    db.finish_experience(first_id, {"wpm": 120}, True, "ok", db_path=db_path)
    db.record_outcome(
        "user-delete", "pace", "d1", True, "Lesson", "self_intro", db_path=db_path
    )
    keep_id = db.start_experience(
        "user-keep", "viva", "pauses", "d2", {"wpm": 100}, db_path=db_path
    )
    db.finish_experience(keep_id, {"wpm": 120}, True, "ok", db_path=db_path)
    db.record_outcome(
        "user-keep", "pauses", "d2", True, "Keep lesson", "viva", db_path=db_path
    )

    response = client.delete("/api/user/user-delete")
    assert response.status_code == 200
    assert response.json() == {
        "status": "deleted",
        "user_id": "user-delete",
        "deleted": {"experiences": 1, "lessons": 1, "lesson_history": 0},
    }
    assert db.get_experience(first_id, db_path=db_path) is None
    assert db.get_lessons("user-delete", db_path=db_path) == []
    assert db.get_experience(keep_id, db_path=db_path) is not None
    assert len(db.get_lessons("user-keep", db_path=db_path)) == 1

    again = client.delete("/api/user/user-delete")
    assert again.status_code == 200
    assert again.json()["deleted"] == {
        "experiences": 0,
        "lessons": 0,
        "lesson_history": 0,
    }


def test_consent_gate_manifest_and_icons_are_served(client):
    index = client.get("/")
    assert index.status_code == 200
    html = index.text
    assert 'rel="manifest" href="/manifest.webmanifest"' in html
    assert 'id="consent-screen"' in html
    assert 'id="consent-checkbox"' in html
    assert 'id="delete-data-btn"' in html
    assert 'id="delete-confirm"' in html
    assert "18+ only" in html
    assert "Chrome sends audio to Google for transcription" in html
    assert "When Groq feedback is enabled, transcript text is sent to Groq" in html
    assert "The app stores only scores and lessons" in html
    assert "OrateLoop" in html

    manifest_response = client.get("/manifest.webmanifest")
    assert manifest_response.status_code == 200
    assert manifest_response.headers["content-type"].startswith(
        "application/manifest+json"
    )
    manifest = manifest_response.json()
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "/"
    icons_by_size = {icon["sizes"]: icon for icon in manifest["icons"]}
    assert {"192x192", "512x512"} <= set(icons_by_size)

    for size in (192, 512):
        icon = icons_by_size[f"{size}x{size}"]
        assert icon["type"] == "image/png"
        image_response = client.get(icon["src"])
        assert image_response.status_code == 200
        assert image_response.headers["content-type"] == "image/png"
        payload = image_response.content
        assert payload[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", payload[16:24])
        assert (width, height) == (size, size)
