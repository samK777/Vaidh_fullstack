import os
import tempfile
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp.name) / 'test.db'}"
os.environ["VAIDH_SECRET"] = "vaidh-automated-test-secret"

from fastapi.testclient import TestClient
from app.main import app

def login(client, email, password):
    response = client.post("/auth/login", json={
        "email": email, "password": password
    })
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}

with TestClient(app) as client:
    maya = login(client, "maya@vaidh.demo", "maya123")
    arjun = login(client, "arjun@vaidh.demo", "arjun123")
    kabir = login(client, "kabir@vaidh.demo", "kabir123")
    nisha = login(client, "nisha@vaidh.demo", "nisha123")

    cases = client.get("/cases", headers=maya).json()
    sahyadri = next(c for c in cases if "Sahyadri" in c["name"])
    case_id = sahyadri["id"]

    response = client.post(
        f"/cases/{case_id}/drafts",
        headers=maya,
        json={"title": "Automated Collaboration Test",
              "content": "Original agreement wording."}
    )
    assert response.status_code == 200, response.text
    draft = response.json()
    draft_id = draft["id"]
    print("PASS: Draft creation")

    response = client.post(
        f"/drafts/{draft_id}/branches",
        headers=arjun,
        json={"name": "Arjun Revision"}
    )
    assert response.status_code == 200, response.text
    branch = response.json()
    branch_id = branch["id"]
    print("PASS: Branch creation")

    response = client.put(
        f"/branches/{branch_id}",
        headers=arjun,
        json={"content": "Revised agreement wording.",
              "expected_version": 1}
    )
    assert response.status_code == 200, response.text
    assert response.json()["version"] == 2
    print("PASS: Branch update and version increment")

    response = client.put(
        f"/branches/{branch_id}",
        headers=arjun,
        json={"content": "Stale overwrite attempt.",
              "expected_version": 1}
    )
    assert response.status_code == 409, response.text
    print("PASS: Stale edit rejected with HTTP 409")

    response = client.post(
        f"/branches/{branch_id}/comments",
        headers=kabir,
        json={"body": "Please review this clause.",
              "anchor_text": "Revised agreement wording."}
    )
    assert response.status_code == 200, response.text
    print("PASS: Reviewer comment")

    response = client.put(
        f"/branches/{branch_id}",
        headers=kabir,
        json={"content": "Reviewer must not edit.",
              "expected_version": 2}
    )
    assert response.status_code == 403, response.text
    print("PASS: Reviewer edit blocked")

    response = client.post(
        f"/branches/{branch_id}/approve",
        headers=maya
    )
    assert response.status_code == 200, response.text
    print("PASS: Partner approval")

    response = client.get(
        f"/branches/{branch_id}/approval",
        headers=maya
    )
    assert response.json()["status"] == "approved"
    print("PASS: Approval status verified")

    response = client.put(
        f"/branches/{branch_id}",
        headers=arjun,
        json={"content": "Further revised wording.",
              "expected_version": 2}
    )
    assert response.status_code == 200, response.text

    response = client.get(
        f"/branches/{branch_id}/approval",
        headers=maya
    )
    assert response.json()["status"] == "stale"
    print("PASS: Editing branch invalidates old approval")

    aravali = next(c for c in cases if "Aravali" in c["name"])
    response = client.get(
        f"/cases/{aravali['id']}/drafts",
        headers=nisha
    )
    assert response.status_code == 403, response.text
    print("PASS: Restricted case access denied")

print("\nALL 9 COLLABORATION API CHECKS PASSED")
tmp.cleanup()
