import os
import tempfile
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp.name) / 'ai.db'}"
os.environ["VAIDH_SECRET"] = "vaidh-ai-test-secret"

from fastapi.testclient import TestClient
from app.main import app


def login(client, email, password):
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


with TestClient(app) as client:
    maya = login(client, "maya@vaidh.demo", "maya123")
    arjun = login(client, "arjun@vaidh.demo", "arjun123")
    case_id = next(c["id"] for c in client.get("/cases", headers=maya).json() if "Sahyadri" in c["name"])
    draft = client.post(f"/cases/{case_id}/drafts", headers=maya, json={
        "title": "AI review", "content": "The Seller’s aggregate liability under this agreement shall not exceed INR 3,000,000."
    }).json()
    branch = client.post(f"/drafts/{draft['id']}/branches", headers=arjun, json={"name": "AI branch"}).json()
    selected = "The Seller’s aggregate liability under this agreement shall not exceed INR 3,000,000."
    base = {"case_id": case_id, "branch_id": branch["id"], "branch_version": 1,
            "selected_text": selected, "instruction": "Make this clause clearer without changing the liability amount.",
            "context": selected, "demo_behavior": "normal"}

    delayed = client.post("/ai/rewrite", headers=arjun, json={**base, "request_id": "cancel-me", "attempt_number": 1, "demo_behavior": "delayed"})
    assert delayed.status_code == 200, delayed.text
    assert client.get("/ai/rewrite/cancel-me/1", headers=arjun).json()["status"] == "pending"
    cancelled = client.post("/ai/rewrite/cancel-me/1/cancel", headers=arjun)
    assert cancelled.json()["status"] == "cancelled"
    assert client.post("/ai/rewrite/cancel-me/1/accept", headers=arjun).status_code == 409

    failed = client.post("/ai/rewrite", headers=arjun, json={**base, "request_id": "retry-me", "attempt_number": 1, "demo_behavior": "failed"})
    assert failed.json()["status"] == "failed"
    retry = client.post("/ai/rewrite", headers=arjun, json={**base, "request_id": "retry-me", "attempt_number": 2})
    assert retry.status_code == 200
    duplicate = client.post("/ai/rewrite", headers=arjun, json={**base, "request_id": "retry-me", "attempt_number": 2})
    assert duplicate.json()["suggestion"] == retry.json()["suggestion"]
    assert client.post("/ai/rewrite/retry-me/1/accept", headers=arjun).status_code == 409
    accepted = client.post("/ai/rewrite/retry-me/2/accept", headers=arjun)
    assert accepted.status_code == 200 and accepted.json()["branch_version"] == 2
    assert client.post("/ai/rewrite/retry-me/2/accept", headers=arjun).json()["status"] == "already_accepted"
    content = client.get(f"/branches/{branch['id']}", headers=arjun).json()["content"]
    assert "total liability" in content and "INR 3,000,000" in content

    stale_branch = client.post(f"/drafts/{draft['id']}/branches", headers=arjun, json={"name": "Stale AI branch"}).json()
    stale_body = {**base, "branch_id": stale_branch["id"], "request_id": "stale-context"}
    assert client.post("/ai/rewrite", headers=arjun, json=stale_body).status_code == 200
    assert client.put(f"/branches/{stale_branch['id']}", headers=arjun, json={
        "content": "A newer sentence was saved.", "expected_version": 1
    }).status_code == 200
    assert client.post("/ai/rewrite/stale-context/1/accept", headers=arjun).status_code == 409

tmp.cleanup()
