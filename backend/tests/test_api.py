import os
from datetime import timedelta
from uuid import uuid4
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from backend.app.main import create_app
from backend.app.config import Settings
from backend.app.database import Entry, SessionToken, User, Mutation, utcnow


@pytest.fixture
def client(tmp_path):
    url = os.environ.get("PFA_TEST_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    settings = Settings(
        database_url=url, data_key=Fernet.generate_key().decode(), _env_file=None
    )
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


def account(client, name="one"):
    body = {
        "email": f"{name}-{uuid4().hex}@example.org",
        "password": "ExamplePassword42",
        "display_name": name,
    }
    response = client.post("/auth/register", json=body)
    assert response.status_code == 201, response.text
    session = response.json()
    return {"Authorization": "Bearer " + session["access_token"]}, session, body


def enable(client, headers, analysis=False, sync=True):
    assert (
        client.put(
            "/me/consents",
            headers=headers,
            json={"analysis_enabled": analysis, "sync_enabled": sync},
        ).status_code
        == 200
    )


def entry(text="Private diary content"):
    return {
        "id": str(uuid4()),
        "mutation_id": str(uuid4()),
        "data": {
            "text": text,
            "journal_date": "2026-11-19",
            "language": "fr",
            "self_rating": 4,
            "tags": ["study"],
        },
    }


def test_consent_defaults_and_required(client):
    h, s, _ = account(client)
    assert not s["user"]["sync_enabled"] and not s["user"]["analysis_enabled"]
    assert client.post("/entries", headers=h, json=entry()).status_code == 403
    assert client.post("/analysis", headers=h, json=entry()["data"]).status_code == 403


def test_chosen_entry_share_revocation_and_edited_versions(client):
    owner, _, _ = account(client)
    other, _, _ = account(client, "other")
    enable(client, owner)
    first, second = entry("chosen entry"), entry("excluded entry")
    for item in (first, second):
        assert client.post("/entries", headers=owner, json=item).status_code == 201
    selection = {"entries": [{"id": first["id"], "version": 1}]}
    share = client.post("/shares", headers=owner, json=selection).json()
    link = {"token": share["token"]}
    response = client.post("/shares/read-link", json=link)
    assert response.headers["cache-control"] == "no-store"
    assert [row["text"] for row in response.json()["entries"]] == ["chosen entry"]
    assert client.delete(f"/shares/{share['id']}", headers=other).status_code == 404
    updated = {**first["data"], "text": "a later private edit"}
    assert client.put(f"/entries/{first['id']}", headers=owner,
                      json={"data": updated, "expected_version": 1}).status_code == 200
    assert client.post("/shares/read-link", json=link).json() == {"entries": []}
    assert client.post("/shares", headers=owner, json=selection).status_code == 409
    assert client.delete(f"/shares/{share['id']}", headers=owner).status_code == 204
    assert client.post("/shares/read-link", json=link).status_code == 404


def test_professional_share_restricts_recipient_and_returns_only_measures(client):
    owner, _, _ = account(client)
    recipient, invite, _ = account(client, "recipient")
    other, _, _ = account(client, "other")
    enable(client, owner)
    item = entry("private body")
    item["data"]["sleep_hours"] = 7
    assert client.post("/entries", headers=owner, json=item).status_code == 201
    share = client.post("/shares", headers=owner, json={
        "entries": [{"id": item["id"], "version": 1}], "recipient_id": invite["user"]["id"],
    }).json()
    assert share["token"] is None
    endpoint = f"/shares/received/{share['id']}"
    assert client.get(endpoint, headers=other).status_code == 404
    assert client.get(endpoint).status_code == 401
    assert client.get(endpoint, headers=recipient).json() == {"trends": [{
        "journal_date": "2026-11-19", "self_rating": 4, "stress": None, "energy": None, "sleep_hours": 7,
    }]}
    enable(client, owner, sync=False)
    assert client.get(endpoint, headers=recipient).status_code == 404
    enable(client, owner)
    assert client.get(endpoint, headers=recipient).status_code == 404


def test_login_logout_and_password_not_stored(client):
    h, s, body = account(client)
    assert (
        client.post(
            "/auth/login", json={"email": body["email"], "password": body["password"]}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/auth/login", json={"email": body["email"], "password": "WrongPassword42"}
        ).status_code
        == 401
    )
    with client.app.state.sessions() as db:
        u = db.get(User, s["user"]["id"])
        assert body["password"] not in u.password_hash
        sessions = db.scalars(
            select(SessionToken).where(SessionToken.owner_id == u.id)
        ).all()
        assert all(x.token_hash != s["access_token"] for x in sessions)
    assert client.post("/auth/logout", headers=h).status_code == 204
    assert client.get("/me", headers=h).status_code == 401


def test_expired_session(client):
    h, s, _ = account(client)
    with client.app.state.sessions() as db:
        row = db.scalar(
            select(SessionToken).where(SessionToken.owner_id == s["user"]["id"])
        )
        row.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert client.get("/me", headers=h).status_code == 401


def test_private_storage_and_ownership(client):
    h, s, _ = account(client)
    other, _, _ = account(client, "other")
    enable(client, h)
    enable(client, other)
    body = entry()
    assert client.post("/entries", headers=h, json=body).status_code == 201
    with client.app.state.sessions() as db:
        encrypted = db.get(Entry, body["id"]).encrypted_payload
        assert body["data"]["text"] not in encrypted and "study" not in encrypted
    assert (
        client.get("/entries/" + body["id"], headers=h).json()["data"]["text"]
        == body["data"]["text"]
    )
    assert client.get("/entries/" + body["id"], headers=other).status_code == 404
    assert (
        client.put(
            "/entries/" + body["id"],
            headers=other,
            json={"data": body["data"], "expected_version": 1},
        ).status_code
        == 404
    )
    assert client.get("/me/export", headers=other).json()["entries"] == []


def test_idempotence_and_version_conflict(client):
    h, _, _ = account(client)
    enable(client, h)
    body = entry()
    a = client.post("/entries", headers=h, json=body)
    b = client.post("/entries", headers=h, json=body)
    assert a.json() == b.json()
    legacy_retry = {**body, "data": {**body["data"], "sleep_hours": None}}
    assert client.post("/entries", headers=h, json=legacy_retry).json() == a.json()
    changed = {**body, "data": {**body["data"], "text": "Changed", "sleep_hours": 8}}
    assert client.post("/entries", headers=h, json=changed).status_code == 409
    update = {
        "expected_version": 1,
        "mutation_id": str(uuid4()),
        "data": changed["data"],
    }
    assert (
        client.put("/entries/" + body["id"], headers=h, json=update).json()["version"]
        == 2
    )
    assert (
        client.put(
            "/entries/" + body["id"],
            headers=h,
            json={**update, "mutation_id": str(uuid4())},
        ).status_code
        == 409
    )
    assert (
        client.get("/entries/" + body["id"], headers=h).json()["data"]["text"]
        == "Changed"
    )
    assert client.get("/entries/" + body["id"], headers=h).json()["data"]["sleep_hours"] == 8


def test_offline_device_recovers_from_sync_conflict_without_overwriting(client):
    online, _, credentials = account(client)
    enable(client, online)
    login = client.post(
        "/auth/login",
        json={key: credentials[key] for key in ("email", "password")},
    )
    assert login.status_code == 200
    offline = {"Authorization": "Bearer " + login.json()["access_token"]}

    original = entry("Initial journal text")
    assert client.post("/entries", headers=online, json=original).status_code == 201
    snapshot = client.post("/sync", headers=offline, json={}).json()
    assert snapshot["changes"][0]["version"] == 1

    url = "/entries/" + original["id"]
    online_edit = {
        "mutation_id": str(uuid4()),
        "expected_version": 1,
        "data": {**original["data"], "text": "Edited on the online device"},
    }
    assert client.put(url, headers=online, json=online_edit).json()["version"] == 2

    offline_edit = {
        "entry_id": original["id"],
        "operation": "update",
        "mutation_id": str(uuid4()),
        "expected_version": 1,
        "data": {**original["data"], "text": "Edited while offline"},
    }
    response = client.post(
        "/sync",
        headers=offline,
        json={"after": snapshot["cursor"], "changes": [offline_edit]},
    )
    assert response.status_code == 200
    conflict = response.json()
    assert conflict["results"][0]["status"] == "rejected"
    assert conflict["results"][0]["error"]["code"] == "version_conflict"
    (current,) = conflict["changes"]
    assert current["version"] == 2
    assert current["data"]["text"] == online_edit["data"]["text"]
    assert client.get(url, headers=online).json()["data"] == current["data"]

    resolved = {
        **offline_edit,
        "mutation_id": str(uuid4()),
        "expected_version": current["version"],
    }
    payload = {"after": conflict["cursor"], "changes": [resolved]}
    accepted = client.post("/sync", headers=offline, json=payload).json()
    replay = client.post("/sync", headers=offline, json=payload).json()
    assert accepted["results"][0]["status"] == "applied"
    assert accepted["results"][0]["version"] == 3
    assert replay == accepted
    saved = client.get(url, headers=online).json()
    assert saved["version"] == 3
    assert saved["data"]["text"] == resolved["data"]["text"]


def test_sync_partial_failure_pagination_and_tombstone(client):
    h, _, _ = account(client)
    enable(client, h)
    a, b = entry("first"), entry("second")
    changes = [
        {
            "mutation_id": x["mutation_id"],
            "entry_id": x["id"],
            "operation": "create",
            "expected_version": 0,
            "data": x["data"],
        }
        for x in [a, b]
    ]
    changes.insert(
        1,
        {
            "mutation_id": str(uuid4()),
            "entry_id": str(uuid4()),
            "operation": "delete",
            "expected_version": 1,
        },
    )
    result = client.post(
        "/sync", headers=h, json={"changes": changes, "page_size": 1}
    ).json()
    assert [r["status"] for r in result["results"]] == [
        "applied",
        "rejected",
        "applied",
    ]
    assert result["has_more"] and len(result["changes"]) == 1
    second = client.post("/sync", headers=h, json={"after": result["cursor"]}).json()
    assert len(second["changes"]) == 1 and not second["has_more"]
    response = client.request(
        "DELETE", "/entries/" + a["id"], headers=h, json={"expected_version": 1}
    )
    assert response.status_code == 200
    tomb = client.post("/sync", headers=h, json={"after": second["cursor"]}).json()[
        "changes"
    ][0]
    assert tomb["deleted"] and tomb["data"] is None
    with client.app.state.sessions() as db:
        assert db.get(Entry, a["id"]).encrypted_payload is None
    assert client.get("/entries/" + a["id"], headers=h).status_code == 404


def test_account_erasure_cascades(client):
    h, s, _ = account(client)
    enable(client, h)
    client.post("/entries", headers=h, json=entry())
    assert (
        client.request(
            "DELETE", "/me", headers=h, json={"password": "WrongPassword42"}
        ).status_code
        == 401
    )
    assert (
        client.request(
            "DELETE", "/me", headers=h, json={"password": "ExamplePassword42"}
        ).status_code
        == 204
    )
    assert client.get("/me", headers=h).status_code == 401
    with client.app.state.sessions() as db:
        for model in [Entry, SessionToken, Mutation]:
            assert (
                db.scalar(
                    select(func.count())
                    .select_from(model)
                    .where(model.owner_id == s["user"]["id"])
                )
                == 0
            )


def test_validation_redacts_input(client):
    secret = "VeryPrivateValue"
    response = client.post(
        "/auth/register",
        json={
            "email": secret,
            "password": "bad",
            "display_name": "test",
            "unexpected": secret,
        },
    )
    assert (
        response.status_code == 422
        and secret not in response.text
        and '"input"' not in response.text
    )


def test_ai_disabled_is_explicit(client):
    h, _, _ = account(client)
    enable(client, h, analysis=True)
    response = client.post("/analysis", headers=h, json=entry()["data"])
    assert (
        response.status_code == 503
        and response.json()["detail"]["code"] == "ai_unavailable"
    )


def test_revoking_sync_preserves_export_and_erasure(client):
    h, _, _ = account(client)
    enable(client, h)
    client.post("/entries", headers=h, json=entry())
    enable(client, h, sync=False)
    assert client.post("/sync", headers=h, json={}).status_code == 403
    assert len(client.get("/me/export", headers=h).json()["entries"]) == 1


def test_analysis_has_no_implicit_persistence(client):
    h, s, _ = account(client)
    enable(client, h, analysis=True, sync=False)

    class FakeAI:
        state = "ready"

        def analyze(self, data, entry_id):
            return {"entry_id": entry_id, "status": "fixture"}

    client.app.state.ai = FakeAI()
    assert client.post("/analysis", headers=h, json=entry()["data"]).status_code == 200
    assert client.get("/me/export", headers=h).json()["entries"] == []


def test_failed_update_blocks_later_changes_on_same_entry(client):
    h, _, _ = account(client)
    enable(client, h)
    body = entry("initial")
    assert client.post("/entries", headers=h, json=body).status_code == 201
    assert (
        client.put(
            "/entries/" + body["id"],
            headers=h,
            json={
                "expected_version": 1,
                "data": {**body["data"], "text": "Changed on another device"},
            },
        ).status_code
        == 200
    )
    changes = [
        {
            "mutation_id": str(uuid4()),
            "entry_id": body["id"],
            "operation": "update",
            "expected_version": version,
            "data": {**body["data"], "text": f"Offline edit {version}"},
        }
        for version in [1, 2]
    ]
    result = client.post("/sync", headers=h, json={"changes": changes}).json()
    assert [r["status"] for r in result["results"]] == ["rejected", "rejected"]
    assert result["results"][1]["error"]["code"] == "dependency_conflict"
    assert (
        client.get("/entries/" + body["id"], headers=h).json()["data"]["text"]
        == "Changed on another device"
    )


def test_model_failure_does_not_expose_journal_text(client, caplog):
    h, _, _ = account(client)
    enable(client, h, analysis=True, sync=False)
    private = "Secret text embedded in a library exception"

    class BrokenTools:
        def run(self, request):
            raise ValueError(private)

    client.app.state.ai.state = "ready"
    client.app.state.ai.tools = BrokenTools()
    response = client.post("/analysis", headers=h, json=entry(private)["data"])
    assert response.status_code == 503
    assert private not in response.text and private not in caplog.text
    assert "ai_request_failed type=ValueError" in caplog.text
