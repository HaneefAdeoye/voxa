"""API tests covering the real upload, storage, and validation pipeline."""

from __future__ import annotations

import io

import pytest

pytestmark = pytest.mark.api


def _upload(client, path, name: str | None = None):
    with path.open("rb") as handle:
        return client.post(
            "/api/voices/analyze",
            files={"file": (name or path.name, handle, "audio/wav")},
        )


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_system_reports_this_machine(client):
    response = client.get("/api/system")
    assert response.status_code == 200
    body = response.json()
    assert body["hardware"]["total_ram_gb"] > 0
    assert body["hardware"]["logical_cores"] >= 1
    assert body["runtime"]["python"]
    assert body["paths"]["data"]
    assert {engine["id"] for engine in body["engines"]} == {"nano", "turbo"}


def test_english_text_is_accepted(client):
    response = client.post(
        "/api/text/validate",
        json={"text": "The quiet harbour woke slowly, one lamp at a time."},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["language"] == "en"
    assert body["word_count"] == 10
    assert body["chunks"] >= 1


def test_non_english_text_is_rejected(client):
    response = client.post(
        "/api/text/validate",
        json={"text": "Bonjour, merci beaucoup. Je voudrais vous parler de ce projet."},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert body["language"] == "fr"
    assert "English" in body["reason"]


def test_unsupported_script_is_rejected(client):
    response = client.post("/api/text/validate", json={"text": "こんにちは、これはテストです。"})
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert "Japanese" in body["reason"]


def test_text_over_limit_is_rejected(client):
    # 40,001 words is just over the 200,000-character ceiling.
    response = client.post("/api/text/validate", json={"text": "word " * 40_001})
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert "limit" in body["reason"].lower()


def test_long_script_is_accepted(client):
    # Comfortably past the old 5,000-character ceiling: 120,000 characters.
    paragraph = (
        "The harbour lights came on one by one, and the last ferry eased into the pier. "
        "A gull complained overhead, and the night felt briefly kind. "
    )
    text = (paragraph * (120_000 // len(paragraph) + 1))[:120_000].strip()
    response = client.post("/api/text/validate", json={"text": text})
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["char_count"] > 100_000
    assert body["chunks"] > 40


def test_upload_rejects_unknown_extension(client):
    response = client.post(
        "/api/voices/analyze",
        files={"file": ("notes.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_analyze_reference_audio(client, reference_wav):
    response = _upload(client, reference_wav)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["duration"] >= 5
    assert len(body["waveform"]) == 96
    assert 0 <= body["metrics"]["quality_score"] <= 100
    assert body["metrics"]["quality_label"] in {"Excellent", "Good", "Fair", "Needs attention"}

    preview = client.get(body["preview_url"])
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("audio/")


def test_consent_is_required(client):
    response = client.post(
        "/api/voices",
        json={"name": "Test", "upload_id": "a" * 32, "consent": False},
    )
    assert response.status_code == 400
    assert "permission" in response.json()["detail"].lower()


@pytest.fixture(scope="module")
def saved_voice(client, reference_wav):
    analyzed = _upload(client, reference_wav)
    assert analyzed.status_code == 200, analyzed.text
    upload = analyzed.json()
    response = client.post(
        "/api/voices",
        json={"name": "Benchmark Voice", "upload_id": upload["upload_id"], "consent": True},
    )
    assert response.status_code == 201, response.text
    voice = response.json()
    yield voice
    client.delete(f"/api/voices/{voice['id']}")


def test_saved_voice_appears_in_library(client, saved_voice):
    response = client.get("/api/voices")
    assert response.status_code == 200
    names = [voice["name"] for voice in response.json()]
    assert "Benchmark Voice" in names


def test_saved_voice_sample_is_downloadable(client, saved_voice):
    response = client.get(saved_voice["download_url"])
    assert response.status_code == 200
    assert "attachment" in response.headers.get("content-disposition", "")
    assert len(response.content) > 1000


def test_generation_rejects_missing_voice(client):
    response = client.post(
        "/api/generations",
        json={"voice_id": "does-not-exist", "text": "This should not run."},
    )
    assert response.status_code == 404


def test_generation_rejects_non_english(client, saved_voice):
    response = client.post(
        "/api/generations",
        json={
            "voice_id": saved_voice["id"],
            "text": "Bonjour, merci beaucoup pour votre temps aujourd hui.",
        },
    )
    assert response.status_code == 400
    assert "English" in response.json()["detail"]


def test_settings_round_trip(client):
    original = client.get("/api/settings").json()
    response = client.patch("/api/settings", json={"default_speed": 1.1, "confirm_delete": False})
    assert response.status_code == 200
    assert response.json()["default_speed"] == 1.1
    assert response.json()["confirm_delete"] is False

    client.patch(
        "/api/settings",
        json={
            "default_speed": original["default_speed"],
            "confirm_delete": original["confirm_delete"],
        },
    )


def test_settings_validation(client):
    response = client.patch("/api/settings", json={"default_speed": 9.0})
    assert response.status_code == 422
    assert "detail" in response.json()
