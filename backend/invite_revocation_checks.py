import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp.name) / 'access.db'}"
os.environ["VAIDH_SECRET"] = "vaidh-access-test-secret"

from fastapi.testclient import TestClient
from app.main import app, CaseInvitation, SessionLocal


def login(client, email, password):
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


with TestClient(app) as client:
    maya = login(client, "maya@vaidh.demo", "maya123")
    arjun = login(client, "arjun@vaidh.demo", "arjun123")
    nisha = login(client, "nisha@vaidh.demo", "nisha123")
    cases = client.get("/cases", headers=maya).json()
    case_id = next(c["id"] for c in cases if "Sahyadri" in c["name"])

    invite_response = client.post(f"/cases/{case_id}/invites", headers=maya, json={
        "email": "new.editor@example.test", "role": "editor", "expires_in_hours": 2
    })
    assert invite_response.status_code == 200, invite_response.text
    token = invite_response.json()["invite_token"]
    accepted = client.post("/invites/accept", json={
        "token": token, "name": "New Editor", "password": "editor-pass-123"
    })
    assert accepted.status_code == 200, accepted.text
    invited = login(client, "new.editor@example.test", "editor-pass-123")
    assert case_id in {c["id"] for c in client.get("/cases", headers=invited).json()}
    assert client.post("/invites/accept", json={
        "token": token, "name": "New Editor", "password": "editor-pass-123"
    }).status_code == 409

    denied_invite = client.post(f"/cases/{case_id}/invites", headers=arjun, json={
        "email": "blocked@example.test", "role": "editor"
    })
    assert denied_invite.status_code == 403
    expiring = client.post(f"/cases/{case_id}/invites", headers=maya, json={
        "email": "expired@example.test", "role": "reviewer"
    }).json()
    db = SessionLocal()
    try:
        row = db.query(CaseInvitation).filter_by(id=expiring["id"]).first()
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()
    assert client.post("/invites/accept", json={
        "token": expiring["invite_token"], "name": "Expired User", "password": "expired-pass-123"
    }).status_code == 410

    phrase = "This wording is selected for a safe rewrite."
    draft = client.post(f"/cases/{case_id}/drafts", headers=maya, json={
        "title": "Revocation test", "content": phrase
    }).json()
    branch = client.post(f"/drafts/{draft['id']}/branches", headers=maya, json={"name": "Offline edit"}).json()
    rewrite = client.post("/ai/rewrite", headers=nisha, json={
        "request_id": "nisha-offline", "attempt_number": 1,
        "case_id": case_id, "branch_id": branch["id"], "branch_version": 1,
        "selected_text": phrase, "instruction": "Clarify", "context": phrase,
    })
    assert rewrite.status_code == 200
    assert client.post(f"/branches/{branch['id']}/presence", headers=nisha).status_code == 200
    nisha_id = client.get("/auth/me", headers=nisha).json()["id"]
    assert client.delete(f"/cases/{case_id}/access/{nisha_id}", headers=maya).status_code == 200
    assert client.get(f"/cases/{case_id}", headers=nisha).status_code == 403
    assert client.get(f"/branches/{branch['id']}", headers=nisha).status_code == 403
    assert client.get(f"/branches/{branch['id']}/presence", headers=nisha).status_code == 403
    assert client.put(f"/branches/{branch['id']}", headers=nisha, json={
        "content": "Nisha's unsent offline edit.", "expected_version": 1
    }).status_code == 403
    assert client.post("/ai/rewrite/nisha-offline/1/accept", headers=nisha).status_code == 403

tmp.cleanup()
