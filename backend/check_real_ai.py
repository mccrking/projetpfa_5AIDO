"""Explicit local integration check using model weights; no training, no user data."""

import sys, time, tempfile
from pathlib import Path
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.config import Settings

if __name__ == "__main__":
    source = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as folder:
        settings = Settings(
            database_url="sqlite:///" + str(Path(folder) / "check.db"),
            data_key=Fernet.generate_key().decode(),
            enable_ai=True,
            ai_module_root=str(source),
            ai_device="cuda",
            _env_file=None,
        )
        with TestClient(create_app(settings)) as client:
            deadline = time.monotonic() + 600
            while (
                client.app.state.ai.state == "starting" and time.monotonic() < deadline
            ):
                time.sleep(0.5)
            assert client.app.state.ai.state == "ready", client.app.state.ai.state
            result = client.post(
                "/auth/register",
                json={
                    "email": "integration@example.org",
                    "password": "IntegrationOnly42",
                    "display_name": "Integration",
                },
            )
            assert result.status_code == 201, result.status_code
            headers = {"Authorization": "Bearer " + result.json()["access_token"]}
            assert (
                client.put(
                    "/me/consents",
                    headers=headers,
                    json={"analysis_enabled": True, "sync_enabled": True},
                ).status_code
                == 200
            )
            for language in ["fr", "en", "ar"]:
                data = {
                    "text": "Journal entry for integration testing.",
                    "journal_date": "2026-11-19",
                    "language": language,
                    "self_rating": 4,
                }
                analysis = client.post("/analysis", headers=headers, json=data)
                assert analysis.status_code == 200, analysis.text
                assert "scores" in analysis.json(), analysis.json()
                assert (
                    client.post(
                        "/entries", headers=headers, json={"data": data}
                    ).status_code
                    == 201
                )
                print("analysis", language, analysis.json().get("status"))
            review = client.post(
                "/review",
                headers=headers,
                json={"start": "2026-11-19", "end": "2026-11-19"},
            )
            assert review.status_code == 200, review.text
            assert len(review.json()["entries"]) == 3
            assistant = client.post(
                "/assistant",
                headers=headers,
                json={
                    "query": "Show my mood statistics.",
                    "language": "en",
                    "period": {"start": "2026-11-19", "end": "2026-11-19"},
                },
            )
            assert assistant.status_code == 200, assistant.text
            print("review and assistant: passed; temporary test database removed")
