import os
import tempfile
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp.name) / 'versions.db'}"
os.environ["VAIDH_SECRET"] = "vaidh-versions-test-secret"

from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as client:
    def login(email, password):
        response = client.post("/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    maya = login("maya@vaidh.demo", "maya123")
    arjun = login("arjun@vaidh.demo", "arjun123")
    case_id = next(c["id"] for c in client.get("/cases", headers=maya).json() if "Sahyadri" in c["name"])
    draft = client.post(f"/cases/{case_id}/drafts", headers=maya, json={
        "title": "Immutable branch", "content": "Version one text."
    }).json()
    branch = client.post(f"/drafts/{draft['id']}/branches", headers=arjun, json={
        "name": "Revision history", "change_note": "Initial branch"
    }).json()
    assert client.post(f"/branches/{branch['id']}/presence", headers=arjun).status_code == 200
    present = client.get(f"/branches/{branch['id']}/presence", headers=maya).json()
    assert any(member["name"] == "Arjun Rao" for member in present)
    first = client.get(f"/branches/{branch['id']}/versions", headers=maya).json()
    assert len(first) == 1 and first[0]["content"] == "Version one text."
    save_data = {"content": "Version two text.", "expected_version": 1,
                 "change_note": "Changed wording", "save_id": "lost-response-save"}
    saved = client.put(f"/branches/{branch['id']}", headers=arjun, json=save_data)
    assert saved.status_code == 200 and saved.json()["version"] == 2
    retry = client.put(f"/branches/{branch['id']}", headers=arjun, json=save_data)
    assert retry.status_code == 200 and retry.json()["retry"] is True
    versions = client.get(f"/branches/{branch['id']}/versions", headers=maya).json()
    assert len(versions) == 2
    assert versions[0]["parent_version"] == 1 and versions[0]["author_id"]
    saved_three = client.put(f"/branches/{branch['id']}", headers=arjun, json={
        "content": "Version three text.", "expected_version": 2, "change_note": "Third version"
    })
    assert saved_three.status_code == 200
    restored = client.post(f"/branches/{branch['id']}/restore", headers=arjun, json={
        "revision_id": versions[-1]["id"], "expected_version": 3,
        "change_note": "Restore first wording"
    })
    assert restored.status_code == 200 and restored.json()["version"] == 4
    assert restored.json()["content"] == "Version one text."
    final_versions = client.get(f"/branches/{branch['id']}/versions", headers=maya).json()
    assert len(final_versions) == 4
    assert {v["version"]: v["content"] for v in final_versions}[1] == "Version one text."
    assert {v["version"]: v["content"] for v in final_versions}[2] == "Version two text."

with TestClient(app) as restarted_client:
    token_response = restarted_client.post("/auth/login", json={"email": "maya@vaidh.demo", "password": "maya123"}).json()
    maya_after_restart = {"Authorization": f"Bearer {token_response['access_token']}"}
    recovered = restarted_client.get(f"/branches/{branch['id']}", headers=maya_after_restart).json()
    assert recovered["version"] == 4 and recovered["content"] == "Version one text."

tmp.cleanup()
